"""Kiểm tra wrapper VadCLIP cho kết quả trùng vòng lặp suy luận gốc (src/ucf_test.py).
Dùng CLIP ViT-B/16 trọng số ngẫu nhiên nên không cần tải checkpoint. Bỏ qua nếu thiếu repo hoặc torch."""
import os
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
ROOT = Path(os.getenv("VADCLIP_ROOT", Path(__file__).resolve().parents[2] / "third_party" / "VadCLIP"))
if not (ROOT / "src" / "model.py").exists():
    pytest.skip("chưa clone repo VadCLIP", allow_module_level=True)


@pytest.fixture(scope="module")
def detector(tmp_path_factory):
    os.environ["VADCLIP_ROOT"] = str(ROOT)
    sys.path.insert(0, str(ROOT / "src"))
    from clip import clip as clipmod
    from clip.model import CLIP
    clipmod.load = lambda name, device="cpu", **k: (CLIP(512, 224, 12, 768, 16, 77, 49408, 512, 8, 12).eval(), None)
    from app import config
    config.VADCLIP_ROOT = ROOT
    from app.detectors.vadclip import VadCLIPDetector, _import_vadclip
    vad_model, _ = _import_vadclip()
    torch.manual_seed(0)
    ck = tmp_path_factory.mktemp("ck") / "rand.pth"
    torch.save(vad_model.CLIPVAD(14, 512, 256, 512, 1, 2, 8, 10, 10, "cpu").state_dict(), ck)
    d = VadCLIPDetector("rand", ck)
    d.load("cpu")
    return d


@pytest.mark.parametrize("T", [100, 256, 300, 600])
def test_matches_original_loop(detector, T):
    from utils.tools import get_batch_mask, process_split
    from app.labels import LABELS
    feats = np.random.default_rng(T).standard_normal((T, 512)).astype(np.float32)
    p = detector.predict(feats)
    maxlen = 256
    visual, length = process_split(feats, maxlen)
    visual = torch.tensor(visual)
    len_cur = length
    if len_cur < maxlen:
        visual = visual.unsqueeze(0)
    lengths = torch.zeros(int(length / maxlen) + 1)
    for j in range(int(length / maxlen) + 1):     # sao chép nguyên văn từ ucf_test.py
        if j == 0 and length < maxlen:
            lengths[j] = length
        elif j == 0 and length > maxlen:
            lengths[j] = maxlen; length -= maxlen
        elif length > maxlen:
            lengths[j] = maxlen; length -= maxlen
        else:
            lengths[j] = length
    lengths = lengths.to(int)
    with torch.no_grad():
        _, l1, l2 = detector.model(visual, get_batch_mask(lengths, maxlen), LABELS, lengths)
    p1 = torch.sigmoid(l1.reshape(-1, 1)[:len_cur].squeeze(-1)).numpy()
    p2 = (1 - l2.reshape(-1, 14)[:len_cur].softmax(-1)[:, 0]).numpy()
    assert np.abs(p1 - p.score_c).max() < 1e-5
    assert np.abs(p2 - p.score_a).max() < 1e-5
