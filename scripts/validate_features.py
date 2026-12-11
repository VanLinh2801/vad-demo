"""Kiểm tra đặc trưng do demo tự trích có khớp với đặc trưng CLIP tác giả công bố không.

Chạy trên Colab/Modal (cần GPU cho nhanh), ví dụ:
  python scripts/validate_features.py \
      --video /content/UCF/Robbery050_x264.mp4 \
      --features-dir /content/UCFClipFeatures \
      --checkpoint checkpoints/model_ucf.pth

Script thử 4 cấu hình (khung đầu/giữa snippet × crop giữa/crop giữa+lật) và so với
mọi file <tên>__k.npy tìm thấy, in cosine trung bình theo snippet. Cấu hình có cosine
cao nhất (kỳ vọng > 0,95) là cấu hình nên đặt cho FRAME_SAMPLING / CROP khi deploy.
Ghi kết quả này vào mục 6.3 của khóa luận.
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--features-dir", required=True, help="thư mục UCFClipFeatures (có thư mục con theo lớp)")
    ap.add_argument("--checkpoint", default=str(ROOT / "checkpoints" / "model_ucf.pth"))
    ap.add_argument("--device", default="")
    args = ap.parse_args()

    os.environ.setdefault("PRELOAD", "0")
    from app.detectors.registry import resolve_device
    from app.detectors.vadclip import VadCLIPDetector
    from app.video_io import iter_snippets

    name = Path(args.video).stem
    refs = sorted(Path(args.features_dir).rglob(f"{name}__*.npy"))
    if not refs:
        sys.exit(f"Không thấy file {name}__*.npy trong {args.features_dir}")
    ref = {p.stem.split("__")[-1]: np.load(p) for p in refs}
    print(f"Đặc trưng gốc: {', '.join(f'__{k}: {v.shape}' for k, v in ref.items())}")

    det = VadCLIPDetector("validate", Path(args.checkpoint))
    det.load(args.device or resolve_device())

    def l2n(x):
        return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-8)

    print(f"\n{'cấu hình':<22}{'T demo':>8}" + "".join(f"{'__' + k:>9}" for k in ref))
    best = None
    for mode in ("first", "middle"):
        for flip in (False, True):
            frames = [f[0] for _, f in iter_snippets(args.video, 16, mode, flip=flip)]
            feats = np.concatenate([det.extract(np.stack(frames[i:i + 64]))
                                    for i in range(0, len(frames), 64)])
            row = f"{mode + ('/center_flip' if flip else '/center'):<22}{len(feats):>8}"
            for k, r in ref.items():
                T = min(len(r), len(feats))
                cos = float((l2n(feats[:T]) * l2n(r[:T])).sum(1).mean())
                row += f"{cos:>9.4f}"
                if best is None or cos > best[0]:
                    best = (cos, mode, "center_flip" if flip else "center", k)
            print(row)
    print(f"\nKhớp nhất: FRAME_SAMPLING={best[1]} CROP={best[2]} (so với __{best[3]}, cosine {best[0]:.4f})")
    if best[0] < 0.9:
        print("⚠ Cosine thấp: có thể đặc trưng gốc lấy trung bình 16 khung — thử FRAME_SAMPLING=mean.")


if __name__ == "__main__":
    main()
