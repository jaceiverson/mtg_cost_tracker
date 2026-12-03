@echo off
rem Reads new Telegram bot commands. Schedule every minute with Task Scheduler (see README).
cd /d "%~dp0.."
if not exist outputs mkdir outputs
set PYTHONUTF8=1
venv\Scripts\python.exe -m mtg_product.bot >> outputs\bot.log 2>&1
