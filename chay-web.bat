@echo off
REM Chay web demo VadCLIP tren may (CPU hoac GPU neu co).
cd /d "%~dp0"
set VAD_MOCK=
call .venv\Scripts\activate.bat
echo Dang kiem tra thu vien...
pip install -q -r requirements.txt
echo Dang khoi dong server, trinh duyet se tu mo sau khoang 15 giay...
start "" cmd /c "timeout /t 15 /nobreak >nul & start http://localhost:8000"
uvicorn app.main:app --app-dir backend --port 8000
pause
