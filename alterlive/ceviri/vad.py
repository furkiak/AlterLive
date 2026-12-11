"""Konuşma algılama (Silero VAD, MIT) ve ifade kesici: akan sesi konuşma ifadelerine böler."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
import onnxruntime as ort

from ..core import modeller

SR = 16000
PENCERE = 512           # 32 ms
BAGLAM = 64


class SileroVad:
    def __init__(self):
        o = ort.SessionOptions()
        o.intra_op_num_threads = 1
        o.inter_op_num_threads = 1
        self.oturum = ort.InferenceSession(str(modeller.yol("silero_vad.onnx")), o, providers=["CPUExecutionProvider"])
        self.sifirla()

    def sifirla(self) -> None:
        self.durum = np.zeros((2, 1, 128), np.float32)
        self.baglam = np.zeros(BAGLAM, np.float32)

    def __call__(self, pencere: np.ndarray) -> float:
        x = np.concatenate([self.baglam, pencere])[None].astype(np.float32)
        cikti, self.durum = self.oturum.run(None, {"input": x, "state": self.durum, "sr": np.array(SR, np.int64)})
        self.baglam = pencere[-BAGLAM:].copy()
        return float(np.asarray(cikti).reshape(-1)[0])


@dataclass
class Ifade:
    ses: np.ndarray
    bitis: float = field(default_factory=time.perf_counter)     # konuşmanın bittiği an (gecikme ölçümü)
    kesildi: bool = False                                       # sessizlik gelmeden süre sınırından kesildi
    ara_sn: float = 0.0                                         # önceki ifadeden sonraki sessizlik (ritim)


class IfadeKesici:
    """Konuşma başlayınca toplar; yeterli sessizlikte veya süre sınırında bir `Ifade` üretir."""

    def __init__(self, sessizlik_sn: float = 0.3, en_uzun_sn: float = 8.0, en_kisa_sn: float = 0.3,
                 on_pay_sn: float = 0.2, esik: float = 0.5, bitis_esigi: float = 0.35):
        self.vad = SileroVad()
        self.sessiz_pencere = round(sessizlik_sn * SR / PENCERE)
        self.en_uzun = round(en_uzun_sn * SR / PENCERE)
        self.en_kisa = round(en_kisa_sn * SR / PENCERE)
        self.on_pay = round(on_pay_sn * SR / PENCERE)
        self.esik, self.bitis_esigi = esik, bitis_esigi
        self._kalan = np.zeros(0, np.float32)
        self._on: list[np.ndarray] = []
        self._ifade: list[np.ndarray] = []
        self._konusma_pencere = 0
        self._sessiz = 0
        self._son_ses = 0.0
        self._bas = 0.0
        self._onceki_bitis = 0.0

    @property
    def konusuyor(self) -> bool:
        return bool(self._ifade)

    def _bitir(self, kesildi: bool) -> Ifade | None:
        pay = 0 if kesildi else max(0, self._sessiz - 3)           # sondaki sessizliğin çoğunu at (~100 ms kalsın)
        parcalar = self._ifade[:-pay] if pay else self._ifade
        yeterli = self._konusma_pencere >= self.en_kisa
        ifade = None
        if yeterli and parcalar:
            ara = self._bas - self._onceki_bitis if self._onceki_bitis else 0.0
            ifade = Ifade(np.concatenate(parcalar), self._son_ses, kesildi, max(0.0, ara))
            self._onceki_bitis = self._son_ses
        self._ifade, self._konusma_pencere, self._sessiz = [], 0, 0
        return ifade

    def besle(self, x16: np.ndarray) -> list[Ifade]:
        self._kalan = np.concatenate([self._kalan, x16])
        cikti = []
        while len(self._kalan) >= PENCERE:
            p, self._kalan = self._kalan[:PENCERE], self._kalan[PENCERE:]
            olasilik = self.vad(p)
            if not self._ifade:
                if olasilik >= self.esik:
                    self._ifade = self._on + [p]
                    self._on = []
                    self._konusma_pencere, self._sessiz = 1, 0
                    self._son_ses = self._bas = time.perf_counter()
                else:
                    self._on = (self._on + [p])[-self.on_pay:]
                continue
            self._ifade.append(p)
            if olasilik >= self.bitis_esigi:
                self._konusma_pencere += 1
                self._sessiz = 0
                self._son_ses = time.perf_counter()
            else:
                self._sessiz += 1
            if self._sessiz >= self.sessiz_pencere:
                i = self._bitir(False)
                if i:
                    cikti.append(i)
            elif len(self._ifade) >= self.en_uzun:
                i = self._bitir(True)
                if i:
                    cikti.append(i)
        return cikti
