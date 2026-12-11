"""Luồng xử lý một video: đọc khung -> trích đặc trưng CLIP -> VadCLIP -> JSON kết quả."""
import time
from typing import Callable, List, Optional

import numpy as np

from . import config
from .detectors.base import Detector
from .labels import LABELS_VI
from .metrics import find_segments
from .video_io import VideoError, iter_snippets, probe

ProgressFn = Callable[[str, float, str], None]  # (stage, 0..1, message)


def _class_summary(class_probs: np.ndarray, score: np.ndarray, labels: List[str],
                   idx: Optional[np.ndarray] = None, top: int = 5) -> List[dict]:
    """Phân bố loại bất thường: trung bình softmax nhánh A trên các snippet nghi bất
    thường nhất (top-k theo điểm, k = T//16 + 1 như MIL của VadCLIP), bỏ lớp Normal
    rồi chuẩn hoá lại."""
    if idx is None:
        k = len(score) // 16 + 1
        idx = np.argsort(-score)[:k]
    p = class_probs[idx].mean(axis=0)
    p_abn = p[1:] / max(p[1:].sum(), 1e-8)
    order = np.argsort(-p_abn)[:top]
    return [{"label": labels[i + 1], "label_vi": LABELS_VI.get(labels[i + 1], labels[i + 1]),
             "prob": round(float(p_abn[i]), 4)} for i in order]


def analyze(video_path: str, detector: Detector, progress: ProgressFn,
            threshold: float = config.DEFAULT_THRESHOLD) -> dict:
    t0 = time.perf_counter()
    info = probe(video_path)
    if info.duration > config.MAX_DURATION_S:
        raise VideoError(f"Video dài {info.duration:.0f}s, vượt giới hạn {config.MAX_DURATION_S}s.")
    n_snip = max(1, -(-info.frame_count // config.SNIPPET_LEN))
    progress("extract", 0.0, f"Đang trích đặc trưng CLIP ({n_snip} snippet)…")

    feats: List[np.ndarray] = []
    batch: List[np.ndarray] = []
    owners: List[int] = []  # snippet mà mỗi khung trong batch thuộc về (cho mode=mean)

    def flush():
        if not batch:
            return
        f = detector.extract(np.stack(batch))
        for snip in sorted(set(owners)):
            rows = [r for r, o in enumerate(owners) if o == snip]
            feats.append(f[rows].mean(axis=0))
        batch.clear()
        owners.clear()

    done = 0
    for snip_idx, frames in iter_snippets(video_path, config.SNIPPET_LEN, config.FRAME_SAMPLING,
                                             flip=config.CROP == "center_flip"):
        if len(batch) + len(frames) > config.CLIP_BATCH:
            flush()
        batch.extend(frames)
        owners.extend([snip_idx] * len(frames))
        done += 1
        if done % 8 == 0:
            progress("extract", min(done / n_snip, 0.99), f"Trích đặc trưng {done}/{n_snip} snippet")
    flush()
    if not feats:
        raise VideoError("Không trích được khung hình nào từ video.")
    t1 = time.perf_counter()

    progress("model", 0.0, "Đang chạy VadCLIP…")
    features = np.stack(feats).astype(np.float32)
    pred = detector.predict(features)
    t2 = time.perf_counter()

    T = len(features)
    snippet_sec = config.SNIPPET_LEN / info.fps
    times = [round(i * snippet_sec, 3) for i in range(T)]
    score_c = pred.score_c.astype(float)
    result = {
        "video": {"fps": info.fps, "frames": info.frame_count, "duration": round(info.duration, 2),
                  "width": info.width, "height": info.height},
        "model": {"key": detector.key, "name": detector.display_name},
        "snippet_len": config.SNIPPET_LEN,
        "snippet_sec": round(snippet_sec, 4),
        "frame_sampling": f"{config.FRAME_SAMPLING}/{config.CROP}",
        "times": times,
        "scores": {"c": [round(x, 4) for x in score_c.tolist()]},
        "threshold": threshold,
        "segments": find_segments(score_c.tolist(), times, snippet_sec, threshold),
        "labels": detector.labels,
        "labels_vi": [LABELS_VI.get(l, l) for l in detector.labels],
    }
    if pred.score_a is not None:
        result["scores"]["a"] = [round(x, 4) for x in pred.score_a.astype(float).tolist()]
    if pred.class_probs is not None:
        cp = pred.class_probs
        result["class_probs"] = np.round(cp, 3).tolist()
        result["top_classes"] = _class_summary(cp, score_c, detector.labels)
        for seg in result["segments"]:
            idx = np.arange(seg["start_idx"], seg["end_idx"] + 1)
            seg["top_class"] = _class_summary(cp, score_c, detector.labels, idx=idx, top=1)[0]
    result["timing"] = {
        "extract_s": round(t1 - t0, 2),
        "model_s": round(t2 - t1, 3),
        "total_s": round(t2 - t0, 2),
        "sec_per_min_video": round((t2 - t0) / max(info.duration / 60, 1e-6), 2),
    }
    progress("done", 1.0, "Hoàn tất")
    return result
