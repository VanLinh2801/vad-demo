@echo off
REM ============================================================
REM  Day ma nguon len GitHub va tai checkpoint, video mau len Releases.
REM  Chi can chay MOT LAN tren may dang co day du checkpoint va video mau.
REM  Yeu cau: Git va GitHub CLI (gh). Script se tu cai gh neu chua co.
REM ============================================================
setlocal
cd /d "%~dp0"
set REMOTE=https://github.com/VanLinh2801/vad-demo.git
set TAG=v1.0

where gh >nul 2>&1
if errorlevel 1 (
  echo Dang cai GitHub CLI...
  winget install -e --id GitHub.cli --accept-source-agreements --accept-package-agreements
  echo Cai xong. Hay dong cua so nay va chay lai day-len-github.bat.
  pause & exit /b 1
)
gh auth status >nul 2>&1
if errorlevel 1 (
  echo Dang nhap GitHub ^(chon GitHub.com, HTTPS, Login with a web browser^)...
  gh auth login -h github.com -p https -w || (pause & exit /b 1)
)
gh auth setup-git

REM ---- 1. Day ma nguon --------------------------------------------
if not exist ".git" git init -b main
git config user.name >nul 2>&1 || git config user.name "VanLinh2801"
git config user.email >nul 2>&1 || git config user.email "VanLinh2801@users.noreply.github.com"
git remote get-url origin >nul 2>&1 || git remote add origin %REMOTE%
git add -A
git commit -m "Web demo phat hien bat thuong VadCLIP" >nul 2>&1
git branch -M main
git fetch origin >nul 2>&1
git rev-parse --verify origin/main >nul 2>&1
if not errorlevel 1 git merge origin/main --allow-unrelated-histories -X ours -m "Gop voi repo tren GitHub" >nul 2>&1
git push -u origin main || (echo Day ma nguon that bai. & pause & exit /b 1)

REM ---- 2. Dong goi video mau ---------------------------------------
if not exist samples.zip (
  echo Dang nen video mau...
  powershell -NoProfile -Command "Compress-Archive -Path 'samples\*.mp4' -DestinationPath 'samples.zip' -Force"
)

REM ---- 3. Tao Release va tai file nang len --------------------------
set FILES=checkpoints\model_ucf.pth checkpoints\vadclip_p5_weighted_prompts.pth checkpoints\vadclip_temporal_cnn_k3.pth samples.zip
gh release view %TAG% >nul 2>&1
if errorlevel 1 (
  echo Dang tao Release %TAG% va tai len checkpoint, video mau ^(khoang 2,4 GB, co the mat mot luc^)...
  gh release create %TAG% %FILES% --title "Checkpoint va video mau %TAG%" --notes "Checkpoint VadCLIP goc, P5 va Temporal CNN k=3; samples.zip chua video mau UCF-Crime. Duoc tai tu dong boi cai-dat.bat."
) else (
  echo Release %TAG% da co, dang tai lai cac file...
  gh release upload %TAG% %FILES% --clobber
)
if errorlevel 1 (echo Tai file len that bai, hay chay lai script. & pause & exit /b 1)
del samples.zip
echo.
echo Xong! Ma nguon: https://github.com/VanLinh2801/vad-demo
echo Nguoi khac chi can tai cai-dat.bat ve va chay.
pause
