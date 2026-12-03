"""
Telegram bot commands for the MTG price tracker.

Run on a schedule (cron, every minute). Each run reads any new messages sent to the
bot, acts on the commands, and replies. Only messages from TELEGRAM_CHAT_ID are acted on.

Commands
--------
/add <TCGplayer link or product ID>   track a product
/remove <product ID>                  stop tracking a product
/list                                 show tracked products, with a /remove button for each
/check                                pull fresh prices and send the update now
/help                                 show these commands
"""

import json
import os
import re

import requests
from dotenv import load_dotenv
from rich import print

from messaging.send_msg import send_telegram
from mtg_product.tcg import process_products, read_in_products

load_dotenv()

PRODUCTS_FILE = "mtg_product/products.json"
OFFSET_FILE = "outputs/telegram_offset.txt"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"

HELP = (
    "MTG price bot\n"
    "/add <TCGplayer link or product ID> - track a product\n"
    "/remove <product ID> - stop tracking\n"
    "/list - tracked products, with remove buttons\n"
    "/check - send a price update now\n"
    "/help - show these commands"
)


def api_url(method: str) -> str:
    return f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}"


def read_offset() -> int:
    if not os.path.exists(OFFSET_FILE):
        return 0
    with open(OFFSET_FILE, encoding="utf-8") as f:
        return int(f.read().strip() or 0)


def write_offset(offset: int) -> None:
    os.makedirs(os.path.dirname(OFFSET_FILE), exist_ok=True)
    with open(OFFSET_FILE, "w", encoding="utf-8") as f:
        f.write(str(offset))


def get_updates(offset: int) -> list[dict]:
    response = requests.get(
        api_url("getUpdates"),
        params={"offset": offset, "timeout": 0, "allowed_updates": '["message"]'},
        timeout=30,
    )
    data = response.json()
    if not data.get("ok"):
        raise RuntimeError(f"getUpdates failed: {data.get('description')}")
    return data["result"]


def save_products(products: dict) -> None:
    with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
        json.dump(products, f, indent=4, ensure_ascii=False)
        f.write("\n")


def parse_product_id(text: str) -> str | None:
    """
    Accepts a bare product ID or any TCGplayer product link, e.g.
    https://www.tcgplayer.com/product/644286/magic-...?page=1
    """
    match = re.search(r"/product/(\d+)", text) or re.match(r"\s*(\d+)\b", text)
    return match.group(1) if match else None


def fetch_product_name(product_id: str) -> str | None:
    url = f"https://mp-search-api.tcgplayer.com/v2/product/{product_id}/details"
    response = requests.get(url, headers={"user-agent": USER_AGENT}, timeout=30)
    if response.status_code != 200:
        return None
    try:
        return response.json().get("productName")
    except ValueError:
        return None


def cmd_add(arg: str) -> str:
    product_id = parse_product_id(arg)
    if not product_id:
        return "Send a TCGplayer link or product ID, e.g.\n/add https://www.tcgplayer.com/product/644286"
    products = read_in_products()
    if product_id in products:
        return f"Already tracking {products[product_id]} ({product_id})"
    name = fetch_product_name(product_id)
    if not name:
        return f"Couldn't find TCGplayer product {product_id}"
    products[product_id] = name
    save_products(products)
    return f"Added {name} ({product_id})\nhttps://www.tcgplayer.com/product/{product_id}"


def cmd_remove(arg: str) -> str:
    product_id = parse_product_id(arg)
    products = read_in_products()
    if not product_id or product_id not in products:
        return "Send the product ID to remove (see /list)"
    name = products.pop(product_id)
    save_products(products)
    return f"Removed {name} ({product_id})"


def cmd_list() -> None:
    """
    Sends the tracked list with a reply keyboard: one button per product. Tapping a
    button sends "/remove <id> <name>" into the chat as your own message, so you can see
    what it did; the bot confirms on its next run.
    """
    products = read_in_products()
    if not products:
        send_telegram("Not tracking anything yet. /add a TCGplayer link.")
        return
    lines = [f"{pid} - {name}" for pid, name in products.items()]
    text = "Tracking:\n" + "\n".join(lines) + "\n\nTap a button below to stop tracking that product."
    keyboard = [[{"text": f"/remove {pid} {name[:50]}"}] for pid, name in products.items()]
    send_telegram(
        text,
        reply_markup={"keyboard": keyboard, "one_time_keyboard": True, "resize_keyboard": True},
    )


def handle(text: str) -> str | None:
    """Returns the reply for a message, or None when the reply is sent another way."""
    command, _, arg = text.strip().partition(" ")
    command = command.split("@")[0].lower()  # "/add@MyBot" in groups
    if command == "/add":
        return cmd_add(arg)
    if command == "/remove":
        send_telegram(cmd_remove(arg), reply_markup={"remove_keyboard": True})
        return None
    if command == "/list":
        cmd_list()
        return None
    if command in ("/help", "/start"):
        return HELP
    if command == "/check":
        send_telegram("Pulling fresh prices...")
        process_products(pull_fresh=True)
        return None
    # A bare TCGplayer link counts as /add
    if "tcgplayer.com/product/" in text:
        return cmd_add(text)
    return HELP


def main() -> None:
    allowed_chat = str(os.environ["TELEGRAM_CHAT_ID"])
    offset = read_offset()
    updates = get_updates(offset)
    for update in updates:
        # Move past this update before acting, so a failing command isn't retried forever
        write_offset(update["update_id"] + 1)
        message = update.get("message") or {}
        chat_id = str(message.get("chat", {}).get("id"))
        text = message.get("text")
        if chat_id != allowed_chat:
            print(f"[yellow]Ignoring message from chat {chat_id}[/yellow]")
            continue
        if not text:
            continue
        print(f"[blue]Command:[/blue] {text}")
        try:
            reply = handle(text)
        except Exception as e:  # report to the chat instead of failing silently in cron
            reply = f"Error: {e}"
        if reply:
            send_telegram(reply)


if __name__ == "__main__":
    main()
