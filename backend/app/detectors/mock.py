"""Mô hình giả để phát triển giao diện khi chưa có checkpoint / GPU.
Điểm bất thường được suy ra từ mức chuyển động giữa các snippet, nên đồ thị vẫn
"có hình dạng" theo nội dung video. KHÔNG dùng số liệu này trong khóa luận."""
import time

import numpy as np

from ..labels import LABELS
from .base import Detector, Prediction


class MockDetector(Detector):
    key = "mock"
    display_name = "Mock (giả lập)"
    description = "Điểm giả từ chuyển động – chỉ để thử giao diện"
    labels = LABELS

    def __init__(self, key: str = "mock", display_name: str = "Mock (giả lập)",
                 smooth: int = 5, gain: float = 1.6, bias: float = 1.0) -> None:
        super().__init__()
        self.key, self.display_name = key, display_name
        self.smooth, self.gain, self.bias = smooth, gain, bias

    def load(self, device: str) -> None:
        time.sleep(0.2)
        self.loaded = True

    def extract(self, frames: np.ndarray) -> np.ndarray:
        # "Đặc trưng" = ảnh thu nhỏ 16x16 xám, đủ để đo chuyển động
        small = frames[:, ::14, ::14, :].mean(axis=-1).reshape(len(frames), -1)
        time.sleep(0.002 * len(frames))
        return small.astype(np.float32) / 255.0

    def predict(self, features: np.ndarray) -> Prediction:
        T = len(features)
        diff = np.zeros(T, dtype=np.float32)
        if T > 1:
            diff[1:] = np.abs(np.diff(features, axis=0)).mean(axis=1)
        k = np.ones(self.smooth) / self.smooth
        diff = np.convolve(diff, k, mode="same")
        z = (diff - diff.mean()) / (diff.std() + 1e-6)
        score_c = 1 / (1 + np.exp(-(z * self.gain - self.bias)))
        score_a = np.clip(score_c * 0.9 + 0.03, 0, 1)
        rng = np.random.default_rng(int(features.sum() * 1000) % (2**32))
        base = rng.dirichlet(np.ones(len(LABELS) - 1) * 0.4)
        probs = np.zeros((T, len(LABELS)), dtype=np.float32)
        probs[:, 0] = 1 - score_a
        probs[:, 1:] = score_a[:, None] * base[None, :]
        return Prediction(score_c=score_c.astype(np.float32),
                          score_a=score_a.astype(np.float32), class_probs=probs)
