"""Kimlik vektörü tabanlı yüz değiştiriciler (eğitimsiz 'Anında' kademe).

Her değiştirici: hizalı yüz kırpıntısı (BGR uint8) + hedef kimlik → değiştirilmiş kırpıntı (BGR uint8).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import onnx
from onnx import numpy_helper

from ..core import modeller
from ..runtime.onnx import Model
from .kimlik import normalize


@dataclass(frozen=True)
class DegistiriciAyar:
    model: str
    boyut: int
    ortalama: float     # girdi = (rgb01 - ortalama) / sapma
    sapma: float
    kimlik_turu: str    # "emap" | "normalize"


AYARLAR = {
    "inswapper_128": DegistiriciAyar("inswapper_128_fp16.onnx", 128, 0.0, 1.0, "emap"),
    "hyperswap_1a_256": DegistiriciAyar("hyperswap_1a_256.onnx", 256, 0.5, 0.5, "normalize"),
}


class KimlikDegistirici:
    sablon = "arcface_128"

    def __init__(self, ad: str = "inswapper_128", saglayici: str | None = None):
        self.ayar = AYARLAR[ad]
        yol = modeller.yol(self.ayar.model)
        self.model = Model(yol, saglayici)
        self.boyut = self.ayar.boyut
        self._emap = None
        if self.ayar.kimlik_turu == "emap":
            # inswapper, ArcFace vektörünü grafiğin son başlatıcısındaki matrisle kendi uzayına taşır.
            self._emap = numpy_helper.to_array(onnx.load(str(yol)).graph.initializer[-1]).astype(np.float32)
        adlar = [g.name for g in self.model.girdiler]
        self._kimlik_adi = "source" if "source" in adlar else adlar[1]
        self._hedef_adi = "target" if "target" in adlar else adlar[0]

    def kimlik_hazirla(self, kimlik: np.ndarray) -> np.ndarray:
        """Profildeki ham ArcFace vektörünü modelin beklediği forma çevirir (profil seçilince bir kez)."""
        v = normalize(kimlik.reshape(1, -1).astype(np.float32))
        if self._emap is not None:
            v = v @ self._emap
            v = v / np.linalg.norm(v)
        return v.astype(np.float32)

    def __call__(self, kirpinti: np.ndarray, hazir_kimlik: np.ndarray) -> tuple[np.ndarray, np.ndarray | None]:
        """→ (değiştirilmiş yüz BGR uint8, modelin kendi yüz maskesi [0..1] veya None)."""
        a = self.ayar
        x = (kirpinti[..., ::-1].astype(np.float32) / 255.0 - a.ortalama) / a.sapma
        x = x.transpose(2, 0, 1)[None]
        cikti = self.model(**{self._hedef_adi: x, self._kimlik_adi: hazir_kimlik})
        y = (np.asarray(cikti[0][0], np.float32).transpose(1, 2, 0) * a.sapma + a.ortalama).clip(0, 1)
        maske = np.asarray(cikti[1][0, 0], np.float32).clip(0, 1) if len(cikti) > 1 else None
        return (y[..., ::-1] * 255.0 + 0.5).astype(np.uint8), maske
