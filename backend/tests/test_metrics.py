import numpy as np

from app.metrics import compute, find_segments, frame_labels


def _result(scores, fps=30.0, snip=16):
    T = len(scores)
    return {"scores": {"c": list(scores), "a": list(scores)}, "times": [i * snip / fps for i in range(T)],
            "snippet_sec": snip / fps, "snippet_len": snip,
            "video": {"fps": fps, "frames": T * snip, "duration": T * snip / fps}}


def test_find_segments_merges_and_drops_short():
    s = [0, .9, 0, 0, 0, 0, .9, .9, 0, .9, .9, 0]
    t = list(range(len(s)))
    segs = find_segments(s, t, 1.0, .5, min_len=2, merge_gap=1)
    assert [(x["start_idx"], x["end_idx"]) for x in segs] == [(6, 10)]


def test_frame_labels():
    y = frame_labels([[1.0, 2.0]], 90, 30)
    assert y.sum() == 30 and y[30] == 1 and y[60] == 0


def test_perfect_detector():
    scores = [0.0] * 20 + [1.0] * 10 + [0.0] * 20
    res = _result(scores)
    dt = res["snippet_sec"]
    gt = [[20 * dt, 30 * dt]]
    m = compute(res, gt, 0.5)
    assert m["auc_c"] == 1.0 and m["iou"] == 1.0
    assert m["n_false_alarm"] == 0 and m["n_missed"] == 0 and abs(m["delay_s"]) < 1e-6


def test_false_alarm_and_missed():
    scores = [0.9] * 5 + [0.0] * 45
    res = _result(scores)
    m = compute(res, [[30 * res["snippet_sec"], 40 * res["snippet_sec"]]], 0.5)
    assert m["n_false_alarm"] == 1 and m["n_missed"] == 1


def test_normal_video_has_no_auc():
    res = _result(list(np.linspace(0, .3, 30)))
    m = compute(res, [], 0.5)
    assert m["has_gt"] and m["auc_c"] is None and m["false_alarm_rate"] == 0.0
