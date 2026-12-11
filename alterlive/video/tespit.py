"""SCRFD yüz tespiti (çıktı çözümleme kendi kodumuz)."""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ..core import modeller
from ..runtime.onnx import Model, sabit_sekil


@dataclass
class Yuz:
    kutu: np.ndarray            # x0, y0, x1, y1
    noktalar: np.ndarray        # 5x2 (gözler, burun, ağız köşeleri)
    skor: float
    kimlik: np.ndarray | None = field(default=None, repr=False)   # 512-d normalize ArcFace

    @property
    def boyut(self) -> float:
        return float(max(self.kutu[2] - self.kutu[0], self.kutu[3] - self.kutu[1]))


class YuzTespit:
    ADIMLAR = (8, 16, 32)
    CAPA = 2  # her konumda iki çapa

    def __init__(self, giris_boyutu: int = 320, esik: float = 0.5, saglayici: str | None = None):
        yol = sabit_sekil(modeller.yol("scrfd_2.5g.onnx"), {"input": [1, 3, giris_boyutu, giris_boyutu]})
        self.model = Model(yol, saglayici)
        self.boyut = giris_boyutu
        self.esik = esik
        self._merkezler = {}
        for adim in self.ADIMLAR:
            n = self.boyut // adim
            yx = np.stack(np.mgrid[:n, :n][::-1], -1).reshape(-1, 2).astype(np.float32) * adim
            self._merkezler[adim] = np.repeat(yx, self.CAPA, axis=0)

    def __call__(self, kare: np.ndarray, en_fazla: int = 0) -> list[Yuz]:
        h, w = kare.shape[:2]
        olcek = self.boyut / max(h, w)
        kucuk = cv2.resize(kare, (int(round(w * olcek)), int(round(h * olcek))))
        tuval = np.zeros((self.boyut, self.boyut, 3), np.uint8)
        tuval[:kucuk.shape[0], :kucuk.shape[1]] = kucuk
        girdi = ((tuval[..., ::-1].astype(np.float32) - 127.5) / 128.0).transpose(2, 0, 1)[None]
        cikti = self.model(girdi)

        kutular, noktalar, skorlar = [], [], []
        for i, adim in enumerate(self.ADIMLAR):
            skor = cikti[i][:, 0]
            sec = np.where(skor >= self.esik)[0]
            if not len(sec):
                continue
            c = self._merkezler[adim][sec]
            d = cikti[i + 3][sec] * adim
            k = cikti[i + 6][sec].reshape(-1, 5, 2) * adim
            kutular.append(np.concatenate([c - d[:, :2], c + d[:, 2:]], 1))
            noktalar.append(k + c[:, None, :])
            skorlar.append(skor[sec])
        if not skorlar:
            return []
        kutular = np.concatenate(kutular) / olcek
        noktalar = np.concatenate(noktalar) / olcek
        skorlar = np.concatenate(skorlar)
        xywh = np.concatenate([kutular[:, :2], kutular[:, 2:] - kutular[:, :2]], 1)
        tut = cv2.dnn.NMSBoxes(xywh.tolist(), skorlar.tolist(), self.esik, 0.4)
        tut = np.array(tut).reshape(-1)
        yuzler = [Yuz(kutular[i], noktalar[i], float(skorlar[i])) for i in tut]
        yuzler.sort(key=lambda y: y.boyut, reverse=True)
        return yuzler[:en_fazla] if en_fazla else yuzler
