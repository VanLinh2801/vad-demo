"""Interface chung cho mọi mô hình hiển thị trên demo.

Muốn thêm mô hình mới (ví dụ phương pháp ở Chương 4, 5): viết một lớp con của
Detector, cài đặt load(), extract() và predict(), rồi đăng ký `kind` của nó trong
registry.py. Không cần sửa API hay giao diện.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

import numpy as np


@dataclass
class Prediction:
    # Điểm bất thường theo snippet, từ nhánh phân loại C (sigmoid(logits1)) — khớp AUC1
    score_c: np.ndarray          # [T]
    # 1 - P(Normal) từ nhánh căn chỉnh A (softmax(logits2)) — khớp AUC2
    score_a: Optional[np.ndarray]  # [T] hoặc None
    # Phân bố xác suất 14 lớp theo snippet (softmax logits2)
    class_probs: Optional[np.ndarray]  # [T, C] hoặc None


class Detector(ABC):
    key: str = "base"
    display_name: str = "Base"
    description: str = ""
    labels: List[str] = []

    def __init__(self) -> None:
        self.loaded = False

    @abstractmethod
    def load(self, device: str) -> None:
        ...

    @abstractmethod
    def extract(self, frames: np.ndarray) -> np.ndarray:
        """frames: uint8 [N, 224, 224, 3] RGB -> đặc trưng [N, D]"""

    @abstractmethod
    def predict(self, features: np.ndarray) -> Prediction:
        """features: [T, D] (một vector / snippet) -> Prediction"""

    def info(self) -> dict:
        return {
            "key": self.key,
            "name": self.display_name,
            "description": self.description,
            "loaded": self.loaded,
            "has_classes": bool(self.labels),
        }
