@echo off
setlocal
cd /d "%~dp0"
if not exist logs mkdir logs
python main.py --mode forum --pages 10 --once >> logs\run.log 2>> logs\errors.log
endlocal
