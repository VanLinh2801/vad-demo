@echo off
REM ============================================================
REM  Cai dat va chay web demo VadCLIP chi voi mot lenh.
REM  Tai file nay ve, nhap dup de chay. Script se tu:
REM   1. Clone ma nguon web demo va ma nguon VadCLIP
REM   2. Tao moi truong Python, cai thu vien (tu chon ban GPU neu may co card NVIDIA)
REM   3. Tai checkpoint va video mau
REM   4. Khoi dong web va mo trinh duyet
REM  Lan sau chi can chay lai file nay (hoac chay-web.bat trong thu muc vad-demo).
REM ============================================================
setlocal
set REPO=https://github.com/VanLinh2801/vad-demo.git
set RELEASE=https://github.com/VanLinh2801/vad-demo/releases/download/v1.0

REM ---- 0. Kiem tra Git va Python --------------------------------
where git >nul 2>&1
if errorlevel 1 (
  echo [!] Chua co Git. Dang cai Git bang winget...
  winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements
  echo Cai xong Git. Hay dong cua so nay va chay lai cai-dat.bat.
  pause & exit /b 1
)
where python >nul 2>&1
if errorlevel 1 (
  echo [!] Chua co Python. Dang cai Python 3.11 bang winget...
  winget install -e --id Python.Python.3.11 --accept-source-agreements --accept-package-agreements
  echo Cai xong Python. Hay dong cua so nay va chay lai cai-dat.bat.
  pause & exit /b 1
)

REM ---- 1. Lay ma nguon --------------------------------------------
if exist "%~dp0backend\app\main.py" (
  cd /d "%~dp0"
) else (
  cd /d "%~dp0"
  if exist "vad-demo\backend\app\main.py" (
    echo [1/5] Da co thu muc vad-demo, cap nhat ma nguon...
    git -C vad-demo pull --ff-only
  ) else (
    echo [1/5] Dang clone ma nguon web demo...
    git clone %REPO% vad-demo || (echo Clone that bai. & pause & exit /b 1)
  )
  cd /d "%~dp0vad-demo"
)
if not exist "third_party\VadCLIP\src" (
  echo [1/5] Dang clone ma nguon VadCLIP...
  git clone --depth 1 https://github.com/nwpu-zxr/VadCLIP third_party\VadCLIP || (echo Clone VadCLIP that bai. & pause & exit /b 1)
)

REM ---- 2. Moi truong Python va thu vien ---------------------------
if not exist ".venv\Scripts\activate.bat" (
  echo [2/5] Dang tao moi truong Python...
  python -m venv .venv || (echo Tao moi truong that bai. & pause & exit /b 1)
)
call .venv\Scripts\activate.bat
python -m pip install -q --upgrade pip
python -c "import torch" >nul 2>&1
if errorlevel 1 (
  nvidia-smi >nul 2>&1
  if errorlevel 1 (
    echo [2/5] Khong thay GPU NVIDIA, cai PyTorch ban CPU...
    pip install torch torchvision
  ) else (
    echo [2/5] Thay GPU NVIDIA, cai PyTorch ban CUDA...
    pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
  )
)
echo [2/5] Dang cai cac thu vien con lai...
pip install -q -r requirements.txt "setuptools<81" || (echo Cai thu vien that bai. & pause & exit /b 1)

REM ---- 3. Checkpoint ---------------------------------------------
for %%f in (model_ucf.pth vadclip_p5_weighted_prompts.pth vadclip_temporal_cnn_k3.pth) do (
  if not exist "checkpoints\%%f" (
    echo [3/5] Dang tai checkpoint %%f ^(khoang 650 MB^)...
    curl -L --fail --retry 3 -o "checkpoints\%%f.part" "%RELEASE%/%%f" && move /y "checkpoints\%%f.part" "checkpoints\%%f" >nul
  )
)

REM ---- 4. Video mau ----------------------------------------------
if not exist "samples\Arson010_x264.mp4" (
  echo [4/5] Dang tai video mau ^(khoang 500 MB^)...
  curl -L --fail --retry 3 -o samples.zip "%RELEASE%/samples.zip" && tar -xf samples.zip -C samples && del samples.zip
)

REM ---- 5. Chay web -----------------------------------------------
echo [5/5] Cai dat xong. Dang khoi dong web...
call chay-web.bat
