"""Cấu hình đọc từ biến môi trường. Mọi đường dẫn đều có giá trị mặc định
tương đối với thư mục gốc của project (vad-demo/)."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _path(name: str, default: Path) -> Path:
    return Path(os.getenv(name, str(default))).expanduser().resolve()


# Repo VadCLIP gốc (https://github.com/nwpu-zxr/VadCLIP) — dùng lại model.py và clip/
VADCLIP_ROOT = _path("VADCLIP_ROOT", PROJECT_ROOT / "third_party" / "VadCLIP")
# Thư mục chứa các file .pth (+ models.json tuỳ chọn)
CHECKPOINT_DIR = _path("CHECKPOINT_DIR", PROJECT_ROOT / "checkpoints")
# Thư mục ghi: file upload tạm, cache kết quả
DATA_DIR = _path("DATA_DIR", PROJECT_ROOT / "data")
# Video mẫu + manifest.json + kết quả tính sẵn
SAMPLES_DIR = _path("SAMPLES_DIR", PROJECT_ROOT / "samples")
FRONTEND_DIR = _path("FRONTEND_DIR", PROJECT_ROOT / "frontend")

# "cuda" | "cpu" | "" (tự chọn)
DEVICE = os.getenv("DEVICE", "")
# VAD_MOCK=1: không cần checkpoint/GPU, sinh điểm giả từ chuyển động — để phát triển giao diện
MOCK = os.getenv("VAD_MOCK", "0") == "1"

SNIPPET_LEN = 16          # số khung hình / snippet, giống VadCLIP
VISUAL_LENGTH = 256       # độ dài khối khi suy luận, giống VadCLIP
# Cách lấy khung trong mỗi snippet: "first" | "middle" | "mean" (mean chậm gấp 16 lần)
FRAME_SAMPLING = os.getenv("FRAME_SAMPLING", "first")
# Crop giống src/crop.py: "center" (type 0) hoặc "center_flip" (type 5 – tập test dùng file __5.npy).
# Chạy scripts/validate_features.py để chọn đúng.
CROP = os.getenv("CROP", "center")
CLIP_BATCH = int(os.getenv("CLIP_BATCH", "64"))

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "300"))
MAX_DURATION_S = int(os.getenv("MAX_DURATION_S", "900"))
DEFAULT_THRESHOLD = float(os.getenv("DEFAULT_THRESHOLD", "0.5"))
# Giới hạn tổng dung lượng video tải lên (GB). Vượt thì xoá file video cũ nhất,
# vẫn giữ kết quả và chỉ số trong CSDL.
MAX_STORAGE_GB = float(os.getenv("MAX_STORAGE_GB", "5"))
# CSDL: mặc định SQLite trong DATA_DIR. Đổi sang PostgreSQL chỉ cần đặt DB_URL.
DB_URL = os.getenv("DB_URL", f"sqlite:///{DATA_DIR / 'vad.db'}")

UPLOADS_DIR = DATA_DIR / "uploads"
RESULTS_DIR = DATA_DIR / "results"

for d in (UPLOADS_DIR, RESULTS_DIR):
    d.mkdir(parents=True, exist_ok=True)
