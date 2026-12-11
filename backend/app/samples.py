"""Đọc samples/manifest.json (do scripts/prepare_samples.py sinh ra):
[{"id": "Robbery050", "title": "Robbery050_x264", "file": "Robbery050_x264.mp4",
  "label": "Robbery", "fps": 30, "gt_frames": [[1260, 1500]], "split": "test"}]
gt_frames = [] nghĩa là video bình thường; null nghĩa là không có ground truth (video tập train).
Kết quả tính sẵn (tuỳ chọn): samples/results/<id>__<model_key>.json
"""
import json
from pathlib import Path
from typing import List

from . import config


def manifest_entries() -> List[dict]:
    p = Path(config.SAMPLES_DIR) / "manifest.json"
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8"))
