#!/usr/bin/env bash
# Cài môi trường local. Dùng:  bash scripts/setup_local.sh        (đầy đủ)
#                               bash scripts/setup_local.sh mock   (chỉ giao diện)
set -e
cd "$(dirname "$0")/.."
python -m venv .venv
source .venv/bin/activate 2>/dev/null || source .venv/Scripts/activate
if [ "$1" = "mock" ]; then
  pip install -r requirements-mock.txt
else
  pip install -r requirements.txt
  [ -d third_party/VadCLIP ] || git clone --depth 1 https://github.com/nwpu-zxr/VadCLIP third_party/VadCLIP
fi
echo "Xong. Chạy:  source .venv/bin/activate && uvicorn app.main:app --app-dir backend --reload"
