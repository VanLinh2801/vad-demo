"""Deploy backend + frontend lên Modal (GPU T4, tự tắt khi không dùng).

Dữ liệu (CSDL SQLite, kết quả, video tải lên) nằm trong Volume "vad-demo-data" tại /vol/data.

Lần đầu:
  pip install modal && modal setup
  modal volume create vad-demo-data
  modal volume put vad-demo-data checkpoints/model_ucf.pth /checkpoints/model_ucf.pth
  modal volume put vad-demo-data samples /samples          # (tuỳ chọn) video mẫu + manifest

Chạy thử (URL tạm, tự cập nhật khi sửa code):   modal serve deploy/modal_app.py
Deploy cố định:                                  modal deploy deploy/modal_app.py
Ngày bảo vệ (giữ 1 container luôn ấm):           MIN_CONTAINERS=1 modal deploy deploy/modal_app.py
  -> nhớ deploy lại không có MIN_CONTAINERS sau buổi bảo vệ để không bị tính tiền liên tục.

Biến môi trường tuỳ chọn khi deploy: GPU (mặc định T4, đặt "none" để chạy CPU),
FRAME_SAMPLING, CROP (lấy theo kết quả scripts/validate_features.py).
"""
import os
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
GPU = os.getenv("GPU", "T4")
MIN_CONTAINERS = int(os.getenv("MIN_CONTAINERS", "0"))

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "ffmpeg", "libgl1", "libglib2.0-0")
    .pip_install(
        "torch==2.4.1", "torchvision==0.19.1",
        "fastapi[standard]==0.115.6", "python-multipart",
        "opencv-python-headless==4.10.0.84", "numpy<2", "scipy",
        "ftfy", "regex", "tqdm", "pandas", "packaging",
        "sqlmodel==0.0.50", "scikit-learn==1.5.2",
    )
    .run_commands(
        "git clone --depth 1 https://github.com/nwpu-zxr/VadCLIP /opt/VadCLIP",
        # Tải sẵn trọng số CLIP ViT-B/16 vào image để container khởi động nhanh hơn
        "cd /opt/VadCLIP/src && python -c \"from clip import clip; clip.load('ViT-B/16', device='cpu')\"",
    )
    .env({
        "VADCLIP_ROOT": "/opt/VadCLIP",
        "CHECKPOINT_DIR": "/vol/checkpoints",
        "SAMPLES_DIR": "/vol/samples",
        "DATA_DIR": "/vol/data",
        "FRONTEND_DIR": "/app/frontend",
        "FRAME_SAMPLING": os.getenv("FRAME_SAMPLING", "first"),
        "CROP": os.getenv("CROP", "center"),
        "PYTHONPATH": "/app/backend",
    })
    .add_local_dir(ROOT / "backend", "/app/backend", ignore=["**/__pycache__"])
    .add_local_dir(ROOT / "frontend", "/app/frontend")
)

app = modal.App("vadclip-demo", image=image)
volume = modal.Volume.from_name("vad-demo-data", create_if_missing=True)


@app.function(
    gpu=None if GPU.lower() == "none" else GPU,
    volumes={"/vol": volume},
    min_containers=MIN_CONTAINERS,
    max_containers=1,          # job store nằm trong bộ nhớ -> chỉ 1 container
    scaledown_window=300,      # rảnh 5 phút thì tắt để không tốn credit
    timeout=1800,
)
@modal.concurrent(max_inputs=32)
@modal.asgi_app()
def web():
    for d in ("/vol/checkpoints", "/vol/samples", "/vol/data"):
        Path(d).mkdir(parents=True, exist_ok=True)
    from app import hooks
    from app.main import app as fastapi_app  # noqa: WPS433
    # CSDL SQLite, kết quả JSON và video tải lên đều nằm trên Volume:
    # commit sau mỗi lần ghi để dữ liệu được lưu bền khi container tắt.
    hooks.after_write = volume.commit
    return fastapi_app
