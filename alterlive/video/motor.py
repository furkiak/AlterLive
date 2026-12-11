"""Canlı görüntü motoru: kamera → yüz değiştirme → (senkron gecikmesi) → sanal kamera + önizleme."""
from __future__ import annotations

import collections
import logging
import threading
import time
from dataclasses import dataclass

import numpy as np

from .cihazlar import SanalKamera, Yakalayici
from .isleyici import GoruntuAyar, YuzIsleyici

log = logging.getLogger(__name__)


@dataclass
class GoruntuDurum:
    fps: float = 0.0
    isleme_ms: float = 0.0
    uctan_uca_ms: float = 0.0      # yakalama → sanal kameraya gönderim
    adimlar: dict | None = None
    sanal_kamera: str = ""
    hata: str = ""


class GoruntuMotoru:
    def __init__(self, kamera: int = 0, genislik: int = 1280, yukseklik: int = 720, fps: int = 30,
                 ayar: GoruntuAyar | None = None, sanal_kamera: bool = True):
        self.isleyici = YuzIsleyici(ayar)
        self.yakalayici = Yakalayici(kamera, genislik, yukseklik, fps)
        self.sanal: SanalKamera | None = None
        self.durum = GoruntuDurum()
        if sanal_kamera:
            try:
                self.sanal = SanalKamera(self.yakalayici.genislik, self.yakalayici.yukseklik, self.yakalayici.fps)
                self.durum.sanal_kamera = self.sanal.ad
            except RuntimeError as e:
                self.durum.hata = str(e)
                log.warning("%s", e)
        self.aktif = True                  # False: kamera görüntüsü değişmeden geçer
        self.senkron_gecikme_ms = 0.0      # sesle dudak senkronu için görüntüyü geciktir
        self.onizleme: tuple[np.ndarray, np.ndarray] | None = None   # (orijinal, işlenmiş)
        self._calisiyor = True
        self._is = threading.Thread(target=self._dongu, name="goruntu", daemon=True)
        self._is.start()

    def profil_ayarla(self, kimlik: np.ndarray | None, ozel_iyilestirici=None) -> None:
        self.isleyici.profil_ayarla(kimlik, ozel_iyilestirici)

    def _dongu(self) -> None:
        sayac = 0
        bekleyen: collections.deque = collections.deque()
        son_zamanlar: collections.deque = collections.deque(maxlen=30)
        while self._calisiyor:
            sayac, t_yakalama, kare = self.yakalayici.yeni_kare(sayac)
            if kare is None:
                continue
            orijinal = kare.copy()
            try:
                islenmis = self.isleyici(kare) if self.aktif else kare
            except Exception as e:  # noqa: BLE001 — canlı akış durmamalı
                log.exception("kare işlenemedi")
                self.durum.hata = str(e)
                islenmis = orijinal
            bekleyen.append((t_yakalama, islenmis))
            simdi = time.perf_counter()
            # senkron: yakalamadan bu yana en az `senkron_gecikme_ms` geçmiş en yeni kareyi gönder
            gonderilecek = None
            while bekleyen and (simdi - bekleyen[0][0]) * 1000 >= self.senkron_gecikme_ms:
                gonderilecek = bekleyen.popleft()
            if gonderilecek is not None and self.sanal is not None:
                self.sanal.gonder(gonderilecek[1])
                self.durum.uctan_uca_ms = (time.perf_counter() - gonderilecek[0]) * 1000
            self.onizleme = (orijinal, islenmis)
            son_zamanlar.append(simdi)
            if len(son_zamanlar) > 1:
                self.durum.fps = (len(son_zamanlar) - 1) / (son_zamanlar[-1] - son_zamanlar[0])
            self.durum.isleme_ms = self.isleyici.olcum.toplam_ms
            self.durum.adimlar = self.isleyici.olcum.adimlar

    def kapat(self) -> None:
        self._calisiyor = False
        self._is.join(timeout=2)
        self.yakalayici.kapat()
        if self.sanal:
            self.sanal.kapat()
