"""Hai biến thể (P5 multi-prompt, Temporal CNN) nạp được checkpoint và cho cùng kết quả
với gọi mô hình trực tiếp. Dùng CLIP trọng số ngẫu nhiên, bỏ qua nếu thiếu repo hoặc torch."""
import os
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
ROOT = Path(os.getenv("VADCLIP_ROOT", Path(__file__).resolve().parents[2] / "third_party" / "VadCLIP"))
if not (ROOT / "src" / "model.py").exists():
    pytest.skip("chưa clone repo VadCLIP", allow_module_level=True)

HP = (14, 512, 256, 512, 1, 2, 8, 10, 10, "cpu")


@pytest.fixture(scope="module")
def env():
    os.environ["VADCLIP_ROOT"] = str(ROOT)
    sys.path.insert(0, str(ROOT / "src"))
    from clip import clip as clipmod
    from clip.model import CLIP
    clipmod.load = lambda name, device="cpu", **k: (CLIP(512, 224, 12, 768, 16, 77, 49408, 512, 8, 12).eval(), None)
    from app import config
    config.VADCLIP_ROOT = ROOT
    from app.detectors import vadclip
    vadclip._import_vadclip()
    return vadclip


def _ref(model, feats, text, **kw):
    from utils.tools import get_batch_mask
    T = len(feats)
    v = torch.zeros(1, 256, 512)
    v[0, :T] = torch.tensor(feats)
    lengths = torch.tensor([T])
    with torch.no_grad():
        _, l1, l2 = model(v, get_batch_mask(lengths, 256), text, lengths, **kw)[:3]
    return torch.sigmoid(l1[0, :T, 0]).numpy(), (1 - l2[0, :T].softmax(-1)[:, 0]).numpy()


def test_multi_prompt(env, tmp_path):
    from model_multi_prompt import CLIPVADMultiPrompt
    torch.manual_seed(1)
    ck = tmp_path / "p5.pth"
    torch.save(CLIPVADMultiPrompt(*HP).state_dict(), ck)
    d = env.MultiPromptDetector("p5", ck)
    d.load("cpu")
    assert len(d.prompt_groups) == 14 and all(len(g) == 5 for g in d.prompt_groups)
    assert d.prompt_groups[6][0].startswith("explosion ")
    feats = np.random.default_rng(0).standard_normal((150, 512)).astype(np.float32)
    p = d.predict(feats)
    c, a = _ref(d.model, feats, d.prompt_groups, prompt_weights=d.prompt_weights)
    assert np.abs(c - p.score_c).max() < 1e-5 and np.abs(a - p.score_a).max() < 1e-5


@pytest.mark.parametrize("cfg", [
    dict(cnn_architecture="two_block", kernel_size=3, score_mode="kernel_response"),
    dict(cnn_architecture="single_conv", kernel_size=5, score_mode="scoring_head"),
])
def test_temporal_cnn(env, tmp_path, cfg):
    from model_cnn_vadclip import CLIPVADCNN
    torch.manual_seed(2)
    ck = tmp_path / "cnn.pth"
    torch.save(CLIPVADCNN(*HP, hidden_width=128, projection_width=128, **cfg).state_dict(), ck)
    d = env.TemporalCNNDetector("cnn", ck, **cfg)
    d.load("cpu")
    feats = np.random.default_rng(3).standard_normal((200, 512)).astype(np.float32)
    p = d.predict(feats)
    from app.labels import LABELS
    c, a = _ref(d.model, feats, LABELS)
    assert np.abs(c - p.score_c).max() < 1e-5 and np.abs(a - p.score_a).max() < 1e-5
