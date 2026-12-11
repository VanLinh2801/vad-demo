"""Bọc mô hình VadCLIP gốc (CLIPVAD trong src/model.py) để suy luận trên video bất kỳ.

Logic suy luận sao chép từ src/ucf_test.py:
  - chia đặc trưng thành các khối 256 snippet (process_split), đệm 0 khối cuối
  - padding_mask + lengths như get_batch_mask
  - prob1 = sigmoid(logits1), prob2 = 1 - softmax(logits2)[:, 0]
"""
import math
import sys
import threading
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from .. import config
from ..labels import LABELS
from .base import Detector, Prediction

# Chuẩn hoá ảnh của CLIP (clip/clip.py::_transform)
_CLIP_MEAN = torch.tensor([0.48145466, 0.4578275, 0.40821073]).view(1, 3, 1, 1)
_CLIP_STD = torch.tensor([0.26862954, 0.26130258, 0.27577711]).view(1, 3, 1, 1)

_import_lock = threading.Lock()
_vadclip_modules = None


def _ensure_pkg_resources() -> None:
    """clip/clip.py của VadCLIP dùng `from pkg_resources import packaging`. pkg_resources thuộc
    setuptools và không còn trong các bản setuptools mới / venv Python 3.12+, nên tạo module
    thay thế tối thiểu nếu thiếu."""
    try:
        import pkg_resources  # noqa: F401
    except ImportError:
        import types
        import packaging.version  # noqa: F401
        shim = types.ModuleType("pkg_resources")
        shim.packaging = sys.modules["packaging"]
        sys.modules["pkg_resources"] = shim


def _import_vadclip():
    """Import model.py, utils/ và clip/ từ repo VadCLIP gốc."""
    global _vadclip_modules
    with _import_lock:
        if _vadclip_modules is not None:
            return _vadclip_modules
        src = Path(config.VADCLIP_ROOT) / "src"
        if not (src / "model.py").exists():
            raise RuntimeError(
                f"Không thấy repo VadCLIP tại {config.VADCLIP_ROOT}. "
                "Chạy: git clone https://github.com/nwpu-zxr/VadCLIP third_party/VadCLIP "
                "hoặc đặt biến VADCLIP_ROOT."
            )
        if str(src) not in sys.path:
            sys.path.insert(0, str(src))
        ext = Path(__file__).resolve().parent / "ext"
        if str(ext) not in sys.path:
            sys.path.append(str(ext))
        _ensure_pkg_resources()
        import model as vad_model  # noqa: E402  (src/model.py)
        from utils import layers as vad_layers  # noqa: E402
        from utils.tools import get_batch_mask  # noqa: E402

        # Vá DistanceAdj: bản gốc gắn cứng .to('cuda') -> lỗi khi chạy CPU.
        # Công thức giữ nguyên: exp(-|i-j| / e)
        def _dist_forward(self, batch_size, max_seqlen):
            dev = self.sigma.device
            ar = torch.arange(max_seqlen, dtype=torch.float32, device=dev)
            dist = (ar[:, None] - ar[None, :]).abs()
            dist = torch.exp(-dist / math.e)
            return dist.unsqueeze(0).repeat(batch_size, 1, 1)

        vad_layers.DistanceAdj.forward = _dist_forward
        _vadclip_modules = (vad_model, get_batch_mask)
        return _vadclip_modules


class VadCLIPDetector(Detector):
    labels = LABELS

    def __init__(self, key: str, checkpoint: Path, display_name: str = "",
                 description: str = "", strict: bool = True, **hparams) -> None:
        super().__init__()
        self.key = key
        self.checkpoint = Path(checkpoint)
        self.display_name = display_name or key
        self.description = description
        self.strict = strict
        # Siêu tham số mặc định của ucf_option.py
        self.hp = dict(num_class=14, embed_dim=512, visual_length=config.VISUAL_LENGTH,
                       visual_width=512, visual_head=1, visual_layers=2, attn_window=8,
                       prompt_prefix=10, prompt_postfix=10)
        self.hp.update(hparams)
        self.model = None
        self.device = "cpu"
        self._get_batch_mask = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ load
    def load(self, device: str) -> None:
        if self.loaded:
            return
        vad_model, get_batch_mask = _import_vadclip()
        self._get_batch_mask = get_batch_mask
        self.device = device
        # CLIPVAD.__init__ tự gọi clip.load("ViT-B/16") (tải ~350MB lần đầu, cache ở ~/.cache/clip)
        state = torch.load(self.checkpoint, map_location=device)
        state = self._unwrap_state(state)
        model = self._build_model(vad_model, device)
        missing, unexpected = model.load_state_dict(state, strict=self.strict)
        if missing or unexpected:
            print(f"[{self.key}] missing={len(missing)} unexpected={len(unexpected)}")
        model.to(device).eval()
        self.model = model
        self._after_load(device)
        self.loaded = True

    # --- các điểm mở rộng cho biến thể kiến trúc ---------------------------------
    def _unwrap_state(self, state):
        if isinstance(state, dict):
            for k in ("model_state_dict", "state_dict", "model"):
                if k in state and isinstance(state[k], dict):
                    cfg = state.get("config") or state.get("args")
                    if isinstance(cfg, dict):
                        self.saved_config = cfg
                    return state[k]
        return state

    def _build_model(self, vad_model, device):
        return vad_model.CLIPVAD(device=device, **self.hp)

    def _after_load(self, device):
        pass

    def _text(self):
        return self.labels

    def _forward(self, visual_t, padding_mask, lengths_t):
        return self.model(visual_t, padding_mask, self._text(), lengths_t)

    # --------------------------------------------------------------- extract
    @torch.no_grad()
    def extract(self, frames: np.ndarray) -> np.ndarray:
        clip_model = self.model.clipmodel
        x = torch.from_numpy(frames).to(self.device).permute(0, 3, 1, 2).float() / 255.0
        x = (x - _CLIP_MEAN.to(x.device)) / _CLIP_STD.to(x.device)
        feats = clip_model.encode_image(x.to(clip_model.dtype))
        return feats.float().cpu().numpy()

    # --------------------------------------------------------------- predict
    @torch.no_grad()
    def predict(self, features: np.ndarray) -> Prediction:
        with self._lock:
            return self._predict(features)

    def _predict(self, features: np.ndarray) -> Prediction:
        maxlen = self.hp["visual_length"]
        T, D = features.shape
        n_chunks = max(1, math.ceil(T / maxlen))
        visual = np.zeros((n_chunks, maxlen, D), dtype=np.float32)
        lengths = []
        for j in range(n_chunks):
            part = features[j * maxlen:(j + 1) * maxlen]
            visual[j, :len(part)] = part
            lengths.append(len(part))
        lengths_t = torch.tensor(lengths, dtype=torch.int64)
        padding_mask = self._get_batch_mask(lengths_t, maxlen).to(self.device)
        visual_t = torch.from_numpy(visual).to(self.device)

        _, logits1, logits2 = self._forward(visual_t, padding_mask, lengths_t)[:3]
        logits1 = logits1.reshape(-1, logits1.shape[-1])[:T]
        logits2 = logits2.reshape(-1, logits2.shape[-1])[:T]
        probs = logits2.softmax(dim=-1)
        score_c = torch.sigmoid(logits1.squeeze(-1))
        score_a = 1 - probs[:, 0]
        return Prediction(
            score_c=score_c.float().cpu().numpy(),
            score_a=score_a.float().cpu().numpy(),
            class_probs=probs.float().cpu().numpy(),
        )


# ============================================================================ biến thể
LOWER_LABELS = ["normal", "abuse", "arrest", "arson", "assault", "burglary", "explosion", "fighting",
                "roadAccidents", "robbery", "shooting", "shoplifting", "stealing", "vandalism"]


class MultiPromptDetector(VadCLIPDetector):
    kind = "multi_prompt"
    """Năm prompt có trọng số (P5 / Hướng 2a): mỗi lớp có 5 prompt, logits2 gộp bằng
    weighted log-sum-exp. Prompt và trọng số lấy từ prompt bank lúc huấn luyện."""

    def __init__(self, key, checkpoint, prompt_bank: str = "ucf_weighted_class_prompts.json",
                 prompt_mode: str = "manual_caption", **kw):
        super().__init__(key, checkpoint, **kw)
        p = Path(prompt_bank)
        self.prompt_bank = p if p.is_absolute() else Path(__file__).resolve().parent / "ext" / p
        self.prompt_mode = prompt_mode

    def _build_model(self, vad_model, device):
        import json
        from model_multi_prompt import CLIPVADMultiPrompt
        bank = json.loads(self.prompt_bank.read_text(encoding="utf-8"))
        groups, weights = [], []
        for raw, text in zip(LABELS, LOWER_LABELS):   # label_map lúc train: giá trị viết thường
            prompts = [x.strip() for x in bank["classes"][raw] if x.strip()]
            if self.prompt_mode == "manual_caption":
                groups.append([f"{text} {x}" for x in prompts])
            elif self.prompt_mode == "prototype_only":
                groups.append(prompts)
            else:
                groups.append([f"{text} involving {x}" for x in prompts])
            w = [float(v) for v in bank["prompt_weights"][raw]]
            weights.append([v / sum(w) for v in w])
        self.prompt_groups = groups
        self.prompt_weights = torch.tensor(weights, dtype=torch.float32)
        return CLIPVADMultiPrompt(device=device, **self.hp)

    def _after_load(self, device):
        self.prompt_weights = self.prompt_weights.to(device)

    def _forward(self, visual_t, padding_mask, lengths_t):
        return self.model(visual_t, padding_mask, self.prompt_groups, lengths_t, prompt_weights=self.prompt_weights)


class TemporalCNNDetector(VadCLIPDetector):
    kind = "temporal_cnn"
    """Temporal CNN thay bộ phân loại theo điểm của VadCLIP (mục 3.3)."""

    def __init__(self, key, checkpoint, kernel_size: int = 3, score_mode: str = "kernel_response",
                 hidden_width: int = 128, projection_width: int = 128, use_residual: bool = True,
                 cnn_architecture: str = "two_block", **kw):
        super().__init__(key, checkpoint, **kw)
        self.cnn = dict(kernel_size=kernel_size, score_mode=score_mode, hidden_width=hidden_width,
                        projection_width=projection_width, use_residual=use_residual,
                        cnn_architecture=cnn_architecture)

    def _build_model(self, vad_model, device):
        from model_cnn_vadclip import CLIPVADCNN
        cfg = getattr(self, "saved_config", None) or {}
        cnn = dict(self.cnn)
        for k in ("kernel_size", "score_mode", "projection_width", "cnn_architecture"):
            if k in cfg:
                cnn[k] = cfg[k]
        if "cnn_channels" in cfg:
            cnn["hidden_width"] = cfg["cnn_channels"]
        if "residual_mode" in cfg:
            cnn["use_residual"] = cfg["residual_mode"] == "on"
        self.cnn = cnn
        return CLIPVADCNN(device=device, **self.hp, **cnn)
