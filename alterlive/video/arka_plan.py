"""Arka plan bulanıklaştırma / değiştirme (MODNet portre maskesi, Apache 2.0).

Maske düşük çözünürlükte (512 px genişlik) hesaplanır, kare boyutuna büyütülür. Titremeyi azaltmak için
zamansal yumuşatma uygulanır. Arka plan bulanıklığı da küçültülmüş karede hesaplanır (ucuz).
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from ..core import modeller
from ..runtime.onnx import Model, sabit_sekil

MODLAR = ("kapali", "bulanik", "gorsel", "renk")


class ArkaPlan:
    def __init__(self, saglayici: str | None = None):
        m = modeller.MODELLER["modnet.onnx"]
        modeller.indir(m, sessiz=True)
        self._yol = m.yol
        self._saglayici = saglayici
        self._modeller: dict[tuple[int, int], Model] = {}
        self._onceki: np.ndarray | None = None
        self.mod = "bulanik"
        self.bulaniklik = 0.6                 # 0..1
        self.renk = (40, 40, 40)              # BGR
        self._gorsel_kaynak: np.ndarray | None = None
        self._gorsel: np.ndarray | None = None

    def gorsel_ayarla(self, yol: str | Path | None) -> None:
        self._gorsel = None
        self._gorsel_kaynak = None
        if yol:
            veri = np.fromfile(str(yol), np.uint8)
            img = cv2.imdecode(veri, cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError("Görsel okunamadı.")
            self._gorsel_kaynak = img

    def _model(self, h: int, w: int) -> tuple[Model, tuple[int, int]]:
        mw = 512
        mh = max(32, int(round(mw * h / w / 32)) * 32)
        if (mh, mw) not in self._modeller:
            self._modeller[(mh, mw)] = Model(sabit_sekil(self._yol, {"input": [1, 3, mh, mw]}), self._saglayici)
        return self._modeller[(mh, mw)], (mh, mw)

    def maske(self, kare: np.ndarray) -> np.ndarray:
        h, w = kare.shape[:2]
        model, (mh, mw) = self._model(h, w)
        # (x/255 - 0.5) / 0.5, BGR→RGB, NCHW: tek çağrıda
        x = cv2.dnn.blobFromImage(kare, 1 / 127.5, (mw, mh), (127.5, 127.5, 127.5), swapRB=True)
        a = np.asarray(model(x)[0][0, 0], np.float32).clip(0, 1)
        if self._onceki is not None and self._onceki.shape == a.shape:
            a = cv2.addWeighted(a, 0.6, self._onceki, 0.4, 0)   # zamansal yumuşatma (kenar titremesi)
        self._onceki = a
        return cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR)

    def _arka(self, kare: np.ndarray) -> np.ndarray:
        h, w = kare.shape[:2]
        if self.mod == "bulanik":
            k = 8
            kucuk = cv2.resize(kare, (w // k, h // k), interpolation=cv2.INTER_AREA)
            s = 1 + 7 * self.bulaniklik
            return cv2.resize(cv2.GaussianBlur(kucuk, (0, 0), s), (w, h), interpolation=cv2.INTER_LINEAR)
        if self.mod == "gorsel" and self._gorsel_kaynak is not None:
            if self._gorsel is None or self._gorsel.shape[:2] != (h, w):
                g = self._gorsel_kaynak
                o = max(w / g.shape[1], h / g.shape[0])            # "kapla": oranı koru, taşanı kırp
                g = cv2.resize(g, (int(np.ceil(g.shape[1] * o)), int(np.ceil(g.shape[0] * o))),
                               interpolation=cv2.INTER_AREA)
                y0, x0 = (g.shape[0] - h) // 2, (g.shape[1] - w) // 2
                self._gorsel = np.ascontiguousarray(g[y0:y0 + h, x0:x0 + w])
            return self._gorsel
        return np.full_like(kare, self.renk)

    def __call__(self, kare: np.ndarray) -> np.ndarray:
        """Kareyi yerinde değiştirir."""
        if self.mod == "kapali":
            return kare
        a = self.maske(kare)
        arka = self._arka(kare)
        kare[:] = cv2.blendLinear(kare, arka, a, cv2.subtract(1.0, a))   # float karışımdan ~10 kat hızlı
        return kare
