"""ArcFace kimlik vektörü çıkarıcı."""
from __future__ import annotations

import numpy as np

from ..core import modeller
from ..runtime.onnx import Model, sabit_sekil
from .geometri import hizala


class KimlikCikarici:
    def __init__(self, saglayici: str | None = None):
        self.model = Model(sabit_sekil(modeller.yol("arcface_w600k_r50.onnx"), {"input": [1, 3, 112, 112]}), saglayici)

    def __call__(self, kare: np.ndarray, noktalar5: np.ndarray) -> np.ndarray:
        """Normalize edilmemiş 512-d kimlik vektörü (uzunluğu da bilgi taşır, swapper'lar bunu bekler)."""
        kirpinti, _ = hizala(kare, noktalar5, "arcface_112", 112)
        girdi = ((kirpinti[..., ::-1].astype(np.float32) - 127.5) / 127.5).transpose(2, 0, 1)[None]
        return self.model(girdi)[0][0].astype(np.float32)


def normalize(v: np.ndarray) -> np.ndarray:
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)
