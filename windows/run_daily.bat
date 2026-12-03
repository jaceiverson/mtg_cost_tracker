@echo off
rem Daily price update. Schedule with Task Scheduler (see README).
cd /d "%~dp0.."
if not exist outputs mkdir outputs
set PYTHONUTF8=1
venv\Scripts\python.exe -m mtg_product.tcg -f >> outputs\daily.log 2>&1
