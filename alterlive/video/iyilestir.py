"""Yardımcı yüz işlemleri: örtülme maskesi, renk eşleme, yüz iyileştirme, titreşim filtresi."""
from __future__ import annotations

import math
import time

import cv2
import numpy as np

from ..core import modeller
from ..runtime.onnx import Model, sabit_sekil
from .geometri import geri_yapistir, hizala


class OrtulmeMaskesi:
    """XSeg: yüzün önündeki el, gözlük, saç gibi nesneleri bulur (1 = yüz, 0 = örtülü)."""

    def __init__(self, saglayici: str | None = None):
        self.model = Model(sabit_sekil(modeller.yol("xseg_1.onnx"), {"input": [1, 256, 256, 3]}), saglayici)
        self.nhwc = True
        self.boyut = 256

    def __call__(self, kirpinti: np.ndarray) -> np.ndarray:
        x = cv2.resize(kirpinti, (self.boyut, self.boyut)).astype(np.float32) / 255.0
        x = x[None] if self.nhwc else x.transpose(2, 0, 1)[None]
        m = np.asarray(self.model(x)[0], np.float32).reshape(self.boyut, self.boyut)
        m = cv2.resize(m.clip(0, 1), kirpinti.shape[1::-1])
        return ((cv2.GaussianBlur(m, (0, 0), 5).clip(0.5, 1) - 0.5) * 2).astype(np.float32)


def renk_esle(kaynak: np.ndarray, referans: np.ndarray, maske: np.ndarray, oran: float = 1.0) -> np.ndarray:
    """`kaynak`ın LAB ortalama/sapmasını maske içinde `referans`a uydurur (ışık tutarlılığı)."""
    w = maske.reshape(-1) > 0.5
    if w.sum() < 64:
        return kaynak
    k = cv2.cvtColor(kaynak, cv2.COLOR_BGR2LAB).astype(np.float32)
    r = cv2.cvtColor(referans, cv2.COLOR_BGR2LAB).astype(np.float32)
    kv, rv = k.reshape(-1, 3)[w], r.reshape(-1, 3)[w]
    km, ks = kv.mean(0), kv.std(0) + 1e-6
    rm, rs = rv.mean(0), rv.std(0) + 1e-6
    yeni = (k - km) * (1 + oran * (rs / ks - 1)) + km + oran * (rm - km)
    return cv2.cvtColor(yeni.clip(0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)


class YuzIyilestirici:
    """GPEN-BFR-256: değiştirilmiş yüzün dokusunu keskinleştirir."""

    def __init__(self, saglayici: str | None = None):
        self.model = Model(modeller.yol("gpen_bfr_256.onnx"), saglayici)
        self.boyut = 256
        from .geometri import kutu_maskesi
        self._maske = kutu_maskesi(self.boyut, 0.3)

    def __call__(self, kare: np.ndarray, noktalar5: np.ndarray, oran: float = 0.8) -> np.ndarray:
        kirpinti, m = hizala(kare, noktalar5, "ffhq_512", self.boyut)
        x = ((kirpinti[..., ::-1].astype(np.float32) / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)[None]
        y = np.asarray(self.model(x)[0][0], np.float32).transpose(1, 2, 0)
        y = ((y.clip(-1, 1) + 1) / 2 * 255.0)[..., ::-1]
        y = (kirpinti * (1 - oran) + y * oran).astype(np.uint8)
        return geri_yapistir(kare, y, self._maske, m)


class OneEuro:
    """Landmark titremesini azaltan uyarlanabilir alçak geçiren filtre (Casiez ve ark., 2012)."""

    def __init__(self, min_kesim: float = 1.5, beta: float = 0.02, d_kesim: float = 1.0):
        self.min_kesim, self.beta, self.d_kesim = min_kesim, beta, d_kesim
        self.x = self.dx = self.t = None

    @staticmethod
    def _alfa(kesim: float, dt: float) -> float:
        r = 2 * math.pi * kesim * dt
        return r / (r + 1)

    def __call__(self, x: np.ndarray, t: float | None = None) -> np.ndarray:
        t = time.perf_counter() if t is None else t
        if self.x is None or self.x.shape != x.shape:
            self.x, self.dx, self.t = x.astype(np.float32), np.zeros_like(x, np.float32), t
            return x
        dt = max(t - self.t, 1e-3)
        dx = (x - self.x) / dt
        a_d = self._alfa(self.d_kesim, dt)
        self.dx = a_d * dx + (1 - a_d) * self.dx
        kesim = self.min_kesim + self.beta * np.abs(self.dx)
        r = 2 * math.pi * kesim * dt
        a = r / (r + 1)
        self.x = a * x + (1 - a) * self.x
        self.t = t
        return self.x

    def sifirla(self) -> None:
        self.x = None
