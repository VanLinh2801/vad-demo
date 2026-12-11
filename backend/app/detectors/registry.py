"""Tìm và quản lý các mô hình.

Mặc định: mọi file checkpoints/*.pth được coi là checkpoint VadCLIP.
Tuỳ chọn checkpoints/models.json để đặt tên hiển thị / mô tả / loại mô hình:

[
  {"key": "vadclip_goc", "file": "model_ucf.pth", "name": "VadCLIP gốc (AUC 88,02)",
   "kind": "vadclip"},
  {"key": "topk_suppr", "file": "normal_topk.pth", "name": "Normal top-k suppression",
   "kind": "vadclip", "strict": false}
]
"""
import json
import threading
from pathlib import Path
from typing import Dict, Optional

from .. import config
from .base import Detector
from .mock import MockDetector

# kind -> hàm tạo detector. Thêm phương pháp mới của nhóm vào đây.
def _make_vadclip(**kw):
    from .vadclip import VadCLIPDetector
    return VadCLIPDetector(**kw)


def _make_multi_prompt(**kw):
    from .vadclip import MultiPromptDetector
    return MultiPromptDetector(**kw)


def _make_cnn(**kw):
    from .vadclip import TemporalCNNDetector
    return TemporalCNNDetector(**kw)


KINDS = {"vadclip": _make_vadclip, "multi_prompt": _make_multi_prompt, "temporal_cnn": _make_cnn}


def resolve_device() -> str:
    if config.DEVICE:
        return config.DEVICE
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


class Registry:
    def __init__(self) -> None:
        self.detectors: Dict[str, Detector] = {}
        self.errors: Dict[str, str] = {}
        self.device = "cpu" if config.MOCK else resolve_device()
        self._lock = threading.Lock()
        self.scan()

    def scan(self) -> None:
        dets: Dict[str, Detector] = {}
        ckpt_dir = Path(config.CHECKPOINT_DIR)
        manifest = ckpt_dir / "models.json"
        if not config.MOCK and ckpt_dir.exists():
            entries = []
            if manifest.exists():
                entries = json.loads(manifest.read_text(encoding="utf-8"))
            listed = {e["file"] for e in entries}
            for p in sorted(ckpt_dir.glob("*.pth")):
                if p.name not in listed:
                    entries.append({"key": p.stem, "file": p.name, "name": p.stem, "kind": "vadclip"})
            for e in entries:
                path = ckpt_dir / e["file"]
                if not path.exists():
                    self.errors[e["key"]] = f"Thiếu file {e['file']}"
                    continue
                kind = e.get("kind", "vadclip")
                extra = {k: v for k, v in e.items() if k not in ("key", "file", "name", "kind", "description")}
                dets[e["key"]] = KINDS[kind](key=e["key"], checkpoint=path,
                                             display_name=e.get("name", e["key"]),
                                             description=e.get("description", ""), **extra)
        if not dets:  # không có checkpoint nào -> dùng mock để web vẫn chạy
            dets["mock"] = MockDetector()
            # biến thể thứ hai để thử chức năng so sánh khi chưa có checkpoint
            dets["mock_b"] = MockDetector("mock_b", "Mock B (giả lập)", smooth=9, gain=1.2, bias=0.4)
        self.detectors = dets

    @property
    def default_key(self) -> str:
        return next(iter(self.detectors))

    @property
    def is_mock(self) -> bool:
        return all(k.startswith("mock") for k in self.detectors)

    def get(self, key: Optional[str]) -> Detector:
        key = key or self.default_key
        if key not in self.detectors:
            raise KeyError(key)
        det = self.detectors[key]
        if not det.loaded:
            with self._lock:
                if not det.loaded:
                    try:
                        det.load(self.device)
                        self.errors.pop(key, None)
                    except Exception as exc:  # báo lỗi rõ ràng lên giao diện
                        self.errors[key] = str(exc)
                        raise
        return det

    def list(self) -> list:
        out = []
        for k, d in self.detectors.items():
            info = d.info()
            info["error"] = self.errors.get(k)
            out.append(info)
        return out
