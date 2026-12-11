"""Đọc video và cắt khung theo đúng tiền xử lý của VadCLIP (src/crop.py, crop type 0):
resize về 340x256 -> BGR->RGB -> crop giữa 224x224."""
from dataclasses import dataclass
from typing import Iterator, List, Tuple

import cv2
import numpy as np


@dataclass
class VideoInfo:
    fps: float
    frame_count: int
    width: int
    height: int

    @property
    def duration(self) -> float:
        return self.frame_count / self.fps if self.fps else 0.0


class VideoError(Exception):
    pass


def probe(path: str) -> VideoInfo:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise VideoError("Không đọc được video (định dạng hoặc codec không hỗ trợ).")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    if n <= 0:  # một số container không ghi số khung -> đếm thủ công
        n = 0
        while cap.grab():
            n += 1
    cap.release()
    if fps <= 0 or fps > 240:
        fps = 30.0
    if n == 0:
        raise VideoError("Video không có khung hình nào.")
    return VideoInfo(fps=float(fps), frame_count=n, width=w, height=h)


def center_crop_224(frame_bgr: np.ndarray, flip: bool = False) -> np.ndarray:
    img = cv2.resize(frame_bgr, dsize=(340, 256))
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    img = img[16:240, 58:282, :]
    return np.ascontiguousarray(img[:, ::-1]) if flip else img


def iter_snippets(path: str, snippet_len: int = 16, mode: str = "first",
                  flip: bool = False) -> Iterator[Tuple[int, List[np.ndarray]]]:
    """Duyệt video tuần tự, trả về (chỉ số snippet, danh sách khung đã crop).
    mode="first": khung đầu snippet; "middle": khung giữa; "mean": cả 16 khung
    (đặc trưng sẽ được lấy trung bình)."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise VideoError("Không đọc được video.")
    pick = {"first": 0, "middle": snippet_len // 2}.get(mode)
    idx = 0
    buf: List[np.ndarray] = []
    last_frame = None
    try:
        while True:
            pos = idx % snippet_len
            need = mode == "mean" or pos == pick
            ok = cap.grab()
            if not ok:
                break
            if need:
                ok, frame = cap.retrieve()
                if ok:
                    last_frame = frame
                    buf.append(center_crop_224(frame, flip))
            idx += 1
            if idx % snippet_len == 0:
                if not buf and last_frame is not None:
                    buf.append(center_crop_224(last_frame, flip))
                yield idx // snippet_len - 1, buf
                buf = []
        # snippet cuối chưa đủ 16 khung
        if idx % snippet_len != 0:
            if not buf and last_frame is not None:
                buf.append(center_crop_224(last_frame, flip))
            if buf:
                yield idx // snippet_len, buf
    finally:
        cap.release()
