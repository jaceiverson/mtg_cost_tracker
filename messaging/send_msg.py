import json
import os

import requests
from dotenv import load_dotenv
from rich import print
from twilio.rest import Client

load_dotenv()


def send_text(message: str) -> bool:
    # Create Twilio client
    client = Client(
        os.getenv("TWILIO_ACCOUNT_SID"),
        os.getenv("TWILIO_AUTH_TOKEN"),
    )

    # Send SMS
    # in body part you have to write your message
    sent_message = client.messages.create(
        body=message,
        from_=os.getenv("TWILIO_PHONE_NUMBER"),
        to=os.getenv("RECIPIENT_PHONE_NUMBER"),
    )

    print(f"[green]Message sent with SID: {sent_message.sid}[/green]")

    return True


def send_whats_app(message: str) -> bool:
    url = "https://messages-sandbox.nexmo.com/v1/messages"

    payload = json.dumps(
        {
            "from": os.environ["WHATS_APP_PHONE_NUMBER"],
            "to": os.environ["RECIPIENT_PHONE_NUMBER"],
            "message_type": "text",
            "text": message,
            "channel": "whatsapp",
        }
    )
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": os.environ["WHATS_APP_AUTH_TOKEN_FROM_POSTMAN"],
    }

    response = requests.post(url, headers=headers, data=payload)

    print(f"[blue]Message sent: {response.json()['message_uuid']}[/blue]")
    return True


TELEGRAM_MAX_LENGTH = 4096


def send_telegram(message: str, reply_markup: dict | None = None) -> bool:
    """
    Send a message through a Telegram bot via the Bot API.
    Needs TELEGRAM_BOT_TOKEN (from @BotFather) and TELEGRAM_CHAT_ID in .env.
    Messages longer than Telegram's 4096-character limit are split on line breaks.
    reply_markup (e.g. inline buttons) is attached to the last chunk.
    """
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    url = f"https://api.telegram.org/bot{token}/sendMessage"

    chunks, current = [], ""
    for line in message.splitlines(keepends=True):
        if len(current) + len(line) > TELEGRAM_MAX_LENGTH and current:
            chunks.append(current)
            current = ""
        current += line
    if current:
        chunks.append(current)

    for i, chunk in enumerate(chunks):
        payload = {
            "chat_id": chat_id,
            "text": chunk,
            "disable_web_page_preview": True,
        }
        if reply_markup and i == len(chunks) - 1:
            payload["reply_markup"] = reply_markup
        response = requests.post(url, json=payload, timeout=30)
        data = response.json()
        if not data.get("ok"):
            print(f"[red]Telegram send failed: {data.get('description')}[/red]")
            return False
        print(f"[blue]Telegram message sent: {data['result']['message_id']}[/blue]")
    return True
