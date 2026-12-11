"""Môi trường test: chế độ mock, thư mục dữ liệu tạm, một video tổng hợp có đoạn "bất thường"."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="vadtest_"))
os.environ.update(VAD_MOCK="1", PRELOAD="0", DATA_DIR=str(TMP / "data"), SAMPLES_DIR=str(TMP / "samples"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def make_video(path: Path, seconds: int = 20, burst=(8, 12), fps: int = 30) -> Path:
    import cv2
    import numpy as np
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (160, 120))
    rng = np.random.default_rng(0)
    for i in range(seconds * fps):
        f = np.full((120, 160, 3), 60, np.uint8)
        x = 20 + (i // 3) % 100
        if burst[0] * fps <= i < burst[1] * fps:
            x = int(rng.integers(0, 140))
        f[50:70, x:x + 20] = (0, 200, 255)
        w.write(f)
    w.release()
    return path


@pytest.fixture(scope="session")
def video_file() -> Path:
    return make_video(TMP / "clip.mp4")


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c
