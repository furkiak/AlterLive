"""Kare başına yüz değiştirme boru hattı."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import cv2
import numpy as np

from ..core import filigran
from ..runtime.onnx import Model
from .degistirici import KimlikDegistirici
from .geometri import geri_yapistir, hizala, kutu_maskesi
from .iyilestir import OneEuro, OrtulmeMaskesi, YuzIyilestirici, renk_esle
from .tespit import YuzTespit


@dataclass
class GoruntuAyar:
    degistirici: str = "inswapper_128"      # "inswapper_128" (hızlı) | "hyperswap_1a_256" (kaliteli)
    tespit_boyutu: int = 320
    tum_yuzler: bool = False                # False: sadece en büyük yüz
    maske_yumusaklik: float = 0.3
    maske_kenar: tuple = (0.0, 0.0, 0.0, 0.0)
    ortulme_maskesi: bool = False
    renk_esleme: float = 0.0                # 0 = kapalı, 1 = tam
    iyilestirme: float = 0.0                # 0 = kapalı, 0..1 karışım
    titreme_filtresi: bool = True
    gorunur_filigran: bool = True
    gorunmez_filigran: bool = True
    arka_plan: str = "kapali"               # "kapali" | "bulanik" | "gorsel" | "renk"
    arka_plan_bulaniklik: float = 0.6
    arka_plan_gorsel: str = ""
    saglayici: str | None = None


@dataclass
class Olcum:
    toplam_ms: float = 0.0
    adimlar: dict = field(default_factory=dict)


class YuzIsleyici:
    def __init__(self, ayar: GoruntuAyar | None = None):
        self.ayar = ayar or GoruntuAyar()
        a = self.ayar
        self.tespit = YuzTespit(a.tespit_boyutu, saglayici=a.saglayici)
        self.degistirici = KimlikDegistirici(a.degistirici, a.saglayici)
        self._ortulme = OrtulmeMaskesi(a.saglayici) if a.ortulme_maskesi else None
        self._iyilestirici = YuzIyilestirici(a.saglayici) if a.iyilestirme > 0 else None
        self._maske = kutu_maskesi(self.degistirici.boyut, a.maske_yumusaklik, a.maske_kenar)
        self._kimlik: np.ndarray | None = None
        self._ozel: Model | None = None
        self._filtre = OneEuro()
        self._arka = None
        self._arka_hazirla()
        self.olcum = Olcum()

    def _arka_hazirla(self) -> None:
        a = self.ayar
        if a.arka_plan == "kapali":
            return
        if self._arka is None:
            from .arka_plan import ArkaPlan
            self._arka = ArkaPlan(a.saglayici)
        self._arka.mod = a.arka_plan
        self._arka.bulaniklik = a.arka_plan_bulaniklik
        self._arka.gorsel_ayarla(a.arka_plan_gorsel or None)

    def profil_ayarla(self, kimlik: np.ndarray | None, ozel_iyilestirici=None) -> None:
        """kimlik: profilin ArcFace vektörü; ozel_iyilestirici: eğitilmiş kişiye özel model (.onnx) veya None."""
        self._ozel = Model(ozel_iyilestirici, self.ayar.saglayici) if ozel_iyilestirici else None
        self._kimlik = None if kimlik is None else self.degistirici.kimlik_hazirla(kimlik)

    def _ozel_iyilestir(self, yuz: np.ndarray, kirpinti: np.ndarray, maske: np.ndarray, m: np.ndarray):
        """Swapper çıktısını kişiye özel ağla 256 px'e, hedefe özgü detaylarla taşır."""
        b = 256
        olcek = b / yuz.shape[0]
        if yuz.shape[0] != b:
            yuz = cv2.resize(yuz, (b, b), interpolation=cv2.INTER_CUBIC)
            kirpinti = cv2.resize(kirpinti, (b, b), interpolation=cv2.INTER_LINEAR)
            maske = cv2.resize(maske, (b, b), interpolation=cv2.INTER_LINEAR)
        x = (yuz[..., ::-1].astype(np.float32) / 127.5 - 1).transpose(2, 0, 1)[None]
        y = ((np.asarray(self._ozel(x)[0][0], np.float32).transpose(1, 2, 0) + 1) * 127.5)[..., ::-1]
        # detay aktarımı: renk/ışık (düşük frekans) sahneye uygun swapper çıktısından, ince detay
        # (yüksek frekans) kişiye özel ağdan alınır → eğitim fotoğraflarının ışığı sahneye taşınmaz.
        s = 4.0
        taban = cv2.GaussianBlur(yuz.astype(np.float32), (0, 0), s)
        detay = y - cv2.GaussianBlur(y, (0, 0), s)
        yuz = (taban + detay).clip(0, 255).astype(np.uint8)
        return yuz, kirpinti, maske, m * olcek

    def ayar_guncelle(self, **degisiklik) -> None:
        """Model yüklemeden değiştirilebilen ayarlar (canlıyken slider'lar)."""
        for k, v in degisiklik.items():
            setattr(self.ayar, k, v)
        a = self.ayar
        if "maske_yumusaklik" in degisiklik or "maske_kenar" in degisiklik:
            self._maske = kutu_maskesi(self.degistirici.boyut, a.maske_yumusaklik, a.maske_kenar)
        if a.ortulme_maskesi and self._ortulme is None:
            self._ortulme = OrtulmeMaskesi(a.saglayici)
        if a.iyilestirme > 0 and self._iyilestirici is None:
            self._iyilestirici = YuzIyilestirici(a.saglayici)
        if {"arka_plan", "arka_plan_bulaniklik", "arka_plan_gorsel"} & degisiklik.keys():
            if a.arka_plan == "kapali" and self._arka is not None:
                self._arka.mod = "kapali"
            else:
                self._arka_hazirla()

    def __call__(self, kare: np.ndarray) -> np.ndarray:
        a = self.ayar
        t0 = time.perf_counter()
        adim = {}
        if self._kimlik is not None:
            yuzler = self.tespit(kare, en_fazla=0 if a.tum_yuzler else 1)
            adim["tespit"] = time.perf_counter() - t0
            if not yuzler:
                self._filtre.sifirla()
            for i, yuz in enumerate(yuzler):
                noktalar = yuz.noktalar
                if a.titreme_filtresi and i == 0:
                    noktalar = self._filtre(noktalar)
                t = time.perf_counter()
                kirpinti, m = hizala(kare, noktalar, self.degistirici.sablon, self.degistirici.boyut)
                yeni, model_maskesi = self.degistirici(kirpinti, self._kimlik)
                adim["degistir"] = adim.get("degistir", 0) + time.perf_counter() - t
                t = time.perf_counter()
                maske = self._maske
                if model_maskesi is not None:
                    maske = np.minimum(maske, model_maskesi)
                if self._ozel is not None:
                    t2 = time.perf_counter()
                    yeni, kirpinti, maske, m = self._ozel_iyilestir(yeni, kirpinti, maske, m)
                    adim["ozel"] = adim.get("ozel", 0) + time.perf_counter() - t2
                if self._ortulme is not None and a.ortulme_maskesi:
                    maske = np.minimum(maske, self._ortulme(kirpinti))
                if a.renk_esleme > 0:
                    yeni = renk_esle(yeni, kirpinti, maske, a.renk_esleme)
                geri_yapistir(kare, yeni, maske, m)
                adim["yapistir"] = adim.get("yapistir", 0) + time.perf_counter() - t
                if self._iyilestirici is not None and a.iyilestirme > 0:
                    t = time.perf_counter()
                    self._iyilestirici(kare, noktalar, a.iyilestirme)
                    adim["iyilestir"] = adim.get("iyilestir", 0) + time.perf_counter() - t
        if self._arka is not None and a.arka_plan != "kapali":
            t = time.perf_counter()
            self._arka(kare)
            adim["arka_plan"] = time.perf_counter() - t
        if a.gorunmez_filigran:
            filigran.gorunmez_ekle(kare)
        if a.gorunur_filigran:
            filigran.gorunur_ekle(kare)
        self.olcum = Olcum((time.perf_counter() - t0) * 1000, {k: v * 1000 for k, v in adim.items()})
        return kare
