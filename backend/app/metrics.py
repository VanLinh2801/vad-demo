"""Chỉ số theo video và phân tích lỗi, dựa trên ground truth dạng đoạn [start_s, end_s].

Nhãn mức khung được dựng giống make_gt_ucf.py; điểm snippet lặp 16 lần (như ucf_test.py)
rồi tính roc_auc_score / average_precision_score của scikit-learn.
"""
from typing import List, Optional

import numpy as np

from .labels import LABELS_VI


def find_segments(scores, times, snippet_sec: float, threshold: float,
                  min_len: int = 2, merge_gap: int = 2) -> List[dict]:
    """Các đoạn liên tiếp có điểm >= ngưỡng (gộp khoảng hở ngắn, bỏ đoạn quá ngắn)."""
    above = np.asarray(scores) >= threshold
    segs: List[List[int]] = []
    i, T = 0, len(above)
    while i < T:
        if above[i]:
            j = i
            while j + 1 < T and above[j + 1]:
                j += 1
            if segs and i - segs[-1][1] - 1 <= merge_gap:
                segs[-1][1] = j
            else:
                segs.append([i, j])
            i = j + 1
        else:
            i += 1
    out = []
    for a, b in segs:
        if b - a + 1 < min_len:
            continue
        s = np.asarray(scores[a:b + 1])
        out.append({"start": round(times[a], 2), "end": round(times[b] + snippet_sec, 2),
                    "start_idx": a, "end_idx": b,
                    "max_score": round(float(s.max()), 4), "mean_score": round(float(s.mean()), 4)})
    return out


def frame_labels(gt: List[List[float]], n_frames: int, fps: float) -> np.ndarray:
    y = np.zeros(n_frames, dtype=np.int8)
    for s, e in gt:
        a, b = max(0, int(round(s * fps))), min(n_frames, int(round(e * fps)))
        y[a:b] = 1
    return y


def frame_scores(scores, n_frames: int, snippet_len: int) -> np.ndarray:
    f = np.repeat(np.asarray(scores, dtype=np.float32), snippet_len)
    if len(f) < n_frames:
        f = np.pad(f, (0, n_frames - len(f)), mode="edge")
    return f[:n_frames]


def _overlap(a, b) -> float:
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def _auc_ap(y: np.ndarray, s: np.ndarray):
    if y.min() == y.max():   # chỉ một lớp (vd video Normal) -> không xác định
        return None, None
    from sklearn.metrics import average_precision_score, roc_auc_score
    return float(roc_auc_score(y, s)), float(average_precision_score(y, s))


def _segment_class(result: dict, a: int, b: int) -> Optional[dict]:
    cp = result.get("class_probs")
    if not cp:
        return None
    p = np.asarray(cp[a:b + 1]).mean(axis=0)
    p_abn = p[1:] / max(p[1:].sum(), 1e-8)
    k = int(np.argmax(p_abn))
    lab = result["labels"][k + 1]
    return {"label": lab, "label_vi": LABELS_VI.get(lab, lab), "prob": round(float(p_abn[k]), 4)}


def compute(result: dict, gt: Optional[List[List[float]]], threshold: float,
            branch: str = "c") -> dict:
    """Trả về chỉ số + phân tích lỗi cho một lần chạy ở ngưỡng và nhánh cho trước."""
    scores = result["scores"].get(branch) or result["scores"]["c"]
    times, dt = result["times"], result["snippet_sec"]
    fps = result["video"]["fps"]
    n_frames = result["video"]["frames"]
    snip = result.get("snippet_len", 16)

    segs = find_segments(scores, times, dt, threshold)
    for s in segs:
        s["top_class"] = _segment_class(result, s["start_idx"], s["end_idx"])

    out = {
        "branch": branch, "threshold": threshold, "has_gt": gt is not None,
        "segments": segs, "n_segments": len(segs),
        "max_score": round(float(np.max(scores)), 4),
        "mean_score": round(float(np.mean(scores)), 4),
        "alarm_seconds": round(sum(s["end"] - s["start"] for s in segs), 2),
    }
    if gt is None:
        return out

    y = frame_labels(gt, n_frames, fps)
    pred = frame_scores(scores, n_frames, snip) >= threshold
    # chỉ số không phụ thuộc ngưỡng, cho cả hai nhánh
    for br in ("c", "a"):
        sc = result["scores"].get(br)
        if sc is not None:
            auc, ap = _auc_ap(y, frame_scores(sc, n_frames, snip))
            out[f"auc_{br}"] = None if auc is None else round(auc, 4)
            out[f"ap_{br}"] = None if ap is None else round(ap, 4)

    inter, union = int((pred & (y == 1)).sum()), int((pred | (y == 1)).sum())
    out["iou"] = round(inter / union, 4) if union else None
    normal = y == 0
    out["false_alarm_rate"] = round(float(pred[normal].mean()), 4) if normal.any() else None
    out["recall_frames"] = round(float(pred[y == 1].mean()), 4) if (y == 1).any() else None

    # Phân tích lỗi mức đoạn
    false_alarms = [dict(s, kind="false_alarm") for s in segs
                    if not any(_overlap((s["start"], s["end"]), g) > 0 for g in gt)]
    missed, delays, detected = [], [], []
    for g in gt:
        hits = [s for s in segs if _overlap((s["start"], s["end"]), g) > 0]
        if not hits:
            missed.append({"start": g[0], "end": g[1], "kind": "missed"})
            continue
        first = min(h["start"] for h in hits)
        delay = round(first - g[0], 2)
        cover = sum(_overlap((h["start"], h["end"]), g) for h in hits) / max(g[1] - g[0], 1e-6)
        delays.append(delay)
        detected.append({"start": g[0], "end": g[1], "kind": "detected",
                         "delay_s": delay, "coverage": round(min(cover, 1.0), 4)})
    out.update({
        "gt": gt, "false_alarms": false_alarms, "missed": missed, "detected": detected,
        "n_false_alarm": len(false_alarms), "n_missed": len(missed),
        "delay_s": round(float(np.mean(delays)), 2) if delays else None,
    })
    return out
