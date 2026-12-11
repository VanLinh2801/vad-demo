@echo off
REM Tat server dang chay o cong 8000 roi khoi dong lai web demo.
cd /d "%~dp0"
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8000" ^| findstr "LISTENING"') do taskkill /F /PID %%p >nul 2>&1
timeout /t 2 /nobreak >nul
call chay-web.bat
