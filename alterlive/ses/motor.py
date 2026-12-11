"""Canlı ses motoru: mikrofon → dönüşüm → sanal mikrofon (VB-Cable) [+ isteğe bağlı kulaklık izleme].

`SesMotoru` aynı süreçte çalışır; arayüz `SesSureci` ile motoru ayrı bir süreçte çalıştırır
(GIL ve GPU paylaşımı görüntü motorunu etkilemesin diye).
"""
from __future__ import annotations

import logging
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np
import sounddevice as sd
import soxr

from ..core.filigran import SesFiligran
from .akis import CIKIS_SR, SR16, AkisAyar, SesAkisi

log = logging.getLogger(__name__)
SANAL_MIKROFON_ANAHTAR = ("cable input", "vb-audio virtual cable")


@dataclass
class SesCihazi:
    indeks: int
    ad: str
    giris: int
    cikis: int
    ornek_hizi: float


def cihazlar() -> list[SesCihazi]:
    """Düşük gecikmeli API'deki (Windows'ta WASAPI) cihazlar."""
    apiler = sd.query_hostapis()
    tercih = next((i for i, a in enumerate(apiler) if "WASAPI" in a["name"]), None)
    sonuc = []
    for i, d in enumerate(sd.query_devices()):
        if tercih is not None and d["hostapi"] != tercih:
            continue
        sonuc.append(SesCihazi(i, d["name"], d["max_input_channels"], d["max_output_channels"], d["default_samplerate"]))
    return sonuc


def varsayilan_mikrofon() -> int | None:
    """Sistemin varsayılan mikrofonu (cihazlar() ile aynı API'de)."""
    apiler = sd.query_hostapis()
    api = next((a for a in apiler if "WASAPI" in a["name"]), None)
    i = api["default_input_device"] if api else sd.default.device[0]
    return i if i is not None and i >= 0 else None


def sanal_mikrofon_bul() -> SesCihazi | None:
    for c in cihazlar():
        if c.cikis and any(a in c.ad.lower() for a in SANAL_MIKROFON_ANAHTAR):
            return c
    return None


def izleme_akisi(cihaz: int, sr: int, geri_cagri) -> sd.OutputStream:
    """Kulaklık akışı: cihazın kendi örnekleme hızı çıkıştan farklı olabilir (ör. 44.1 kHz kulaklık, 48 kHz kablo)."""
    ayar = None
    if sd.query_devices(cihaz)["default_samplerate"] != sr and sys.platform == "win32":
        ayar = sd.WasapiSettings(auto_convert=True)
    return sd.OutputStream(device=cihaz, samplerate=sr, channels=1, dtype="float32", blocksize=0, latency="low",
                           callback=geri_cagri, extra_settings=ayar)


class HalkaTampon:
    def __init__(self):
        self._parcalar: deque[np.ndarray] = deque()
        self._n = 0
        self._kilit = threading.Lock()

    def yaz(self, x: np.ndarray) -> None:
        with self._kilit:
            self._parcalar.append(x)
            self._n += len(x)

    def __len__(self) -> int:
        return self._n

    def oku(self, n: int) -> np.ndarray | None:
        with self._kilit:
            if self._n < n:
                return None
            cikti = np.empty(n, np.float32)
            i = 0
            while i < n:
                p = self._parcalar[0]
                al = min(n - i, len(p))
                cikti[i:i + al] = p[:al]
                if al == len(p):
                    self._parcalar.popleft()
                else:
                    self._parcalar[0] = p[al:]
                i += al
            self._n -= n
            return cikti

    def temizle(self) -> None:
        with self._kilit:
            self._parcalar.clear()
            self._n = 0


@dataclass
class SesDurum:
    calisiyor: bool = False
    aktif: bool = True
    isleme_ms: float = 0.0
    en_kotu_ms: float = 0.0
    tahmini_gecikme_ms: float = 0.0
    giris_db: float = -120.0
    eksik_besleme: int = 0          # çıkış tamponu boşaldı (takılma)
    hata: str = ""
    olcum: dict = field(default_factory=dict)


class SesMotoru:
    def __init__(self, sentez_onnx: str, ayar: AkisAyar, giris: int | None, cikis: int | None,
                 izleme: int | None = None, index=None, filigran: bool = True):
        self.ayar = ayar
        self.akis = SesAkisi(sentez_onnx, ayar, index)
        self.durum = SesDurum()
        self.aktif = True                       # False: ses değişmeden geçer
        gd = sd.query_devices(giris if giris is not None else sd.default.device[0])
        self.giris_sr = int(gd["default_samplerate"])
        cikis_dev = cikis if cikis is not None else sd.default.device[1]
        cd = sd.query_devices(cikis_dev)
        self.cikis_sr = int(cd["default_samplerate"])
        self.filigran = SesFiligran(self.cikis_sr) if filigran else None
        self.blok_giris = int(round(self.akis.blok_ornek16 * self.giris_sr / SR16))
        self._giris_tampon = HalkaTampon()
        self._cikis_tampon = HalkaTampon()
        self._izleme_tampon = HalkaTampon() if izleme is not None else None
        self._yeniden_16 = soxr.ResampleStream(self.giris_sr, SR16, 1, dtype="float32")
        self._yeniden_cikis = soxr.ResampleStream(CIKIS_SR, self.cikis_sr, 1, dtype="float32")
        self._yeniden_dogrudan = soxr.ResampleStream(self.giris_sr, self.cikis_sr, 1, dtype="float32")
        self._ust = threading.Event()
        self._olay = threading.Event()
        self._ilk_yazildi = False   # ilk blok gelmeden önceki boşluklar takılma sayılmaz
        self._pay_gerekli = True
        self.titresim_payi_ms = 30.0
        self._akis_giris = sd.InputStream(device=giris, samplerate=self.giris_sr, channels=1, dtype="float32",
                                          blocksize=0, latency="low", callback=self._giris_cb)
        self._akis_cikis = sd.OutputStream(device=cikis_dev, samplerate=self.cikis_sr, channels=1, dtype="float32",
                                           blocksize=0, latency="low", callback=self._cikis_cb)
        self._akis_izleme = None
        if izleme is not None:
            self._akis_izleme = izleme_akisi(izleme, self.cikis_sr, self._izleme_cb)
        self._is = threading.Thread(target=self._dongu, name="ses", daemon=True)

    # --- ses sürücüsü geri çağrıları (gerçek zamanlı iş parçacığı: kısa tut)
    def _giris_cb(self, veri, n, zaman, durum):
        self._giris_tampon.yaz(veri[:, 0].copy())
        self._olay.set()

    def _cikis_cb(self, veri, n, zaman, durum):
        x = self._cikis_tampon.oku(n)
        if x is None:
            # tampon boşaldı: elde kalanı çal, gerisini sustur; bir sonraki bloğun önüne pay eklenecek
            kalan = self._cikis_tampon.oku(len(self._cikis_tampon))
            veri.fill(0)
            if kalan is not None and len(kalan):
                veri[:len(kalan), 0] = kalan
            if self._ilk_yazildi and not self._pay_gerekli:
                self.durum.eksik_besleme += 1
            self._pay_gerekli = True
        else:
            veri[:, 0] = x

    def _izleme_cb(self, veri, n, zaman, durum):
        x = self._izleme_tampon.oku(n)
        if x is None:
            veri.fill(0)
        else:
            veri[:, 0] = x

    # --- işleme iş parçacığı
    def _dongu(self):
        sureler: deque = deque(maxlen=50)
        tampon16 = HalkaTampon()
        b16 = self.akis.blok_ornek16
        while not self._ust.is_set():
            self._olay.wait(0.1)
            self._olay.clear()
            ham = self._giris_tampon.oku(len(self._giris_tampon))
            if ham is None or not len(ham):
                continue
            self.durum.giris_db = float(20 * np.log10(np.sqrt(np.mean(ham ** 2)) + 1e-9))
            if not self.aktif:   # doğrudan geçiş (dönüşüm kapalı)
                tampon16.temizle()
                self._yaz(self._yeniden_dogrudan.resample_chunk(ham))
                continue
            tampon16.yaz(self._yeniden_16.resample_chunk(ham))
            while (blok := tampon16.oku(b16)) is not None:
                t = time.perf_counter()
                try:
                    y = self._yeniden_cikis.resample_chunk(self.akis(blok))
                except Exception as e:  # noqa: BLE001 — ses akışı durmamalı
                    log.exception("ses bloğu işlenemedi")
                    self.durum.hata = str(e)
                    y = np.zeros(int(b16 * self.cikis_sr / SR16), np.float32)
                self._yaz(y)
                sureler.append((time.perf_counter() - t) * 1000)
                self.durum.isleme_ms = float(np.mean(sureler))
                self.durum.en_kotu_ms = float(np.max(sureler))
                self.durum.olcum = dict(self.akis.olcum)
                self.durum.tahmini_gecikme_ms = (self.ayar.algoritmik_gecikme_ms + self.durum.isleme_ms
                                                 + self.titresim_payi_ms
                                                 + (self._akis_giris.latency + self._akis_cikis.latency) * 1000)

    def _yaz(self, y: np.ndarray) -> None:
        if self.filigran is not None:
            y = self.filigran(y)
        y = np.clip(y, -1, 1).astype(np.float32)
        if self._pay_gerekli:
            # titreşim payı: işleme süresi dalgalansa da çıkış boşalmasın diye önüne kısa sessizlik
            self._cikis_tampon.yaz(np.zeros(int(self.cikis_sr * self.titresim_payi_ms / 1000), np.float32))
            self._pay_gerekli = False
        self._cikis_tampon.yaz(y)
        self._ilk_yazildi = True
        if self._izleme_tampon is not None:
            self._izleme_tampon.yaz(y)
        # birikmeyi önle: çıkışta ~3 bloktan fazlası bekliyorsa en eskisini at (gecikme büyümesin)
        fazla = len(self._cikis_tampon) - 3 * max(len(y), 1)
        if fazla > 0:
            self._cikis_tampon.oku(fazla)

    def baslat(self):
        self._is.start()
        self._akis_cikis.start()
        if self._akis_izleme:
            self._akis_izleme.start()
        self._akis_giris.start()
        self.durum.calisiyor = True

    def ayar_guncelle(self, **degisiklik):
        """Canlı değiştirilebilen ayarlar: yari_ton, hacim_karisim, gurultu_esigi_db, index_orani."""
        for k, v in degisiklik.items():
            setattr(self.ayar, k, v)

    def kapat(self):
        self._ust.set()
        for a in (self._akis_giris, self._akis_cikis, self._akis_izleme):
            if a is not None:
                a.stop()
                a.close()
        if self._is.is_alive():
            self._is.join(timeout=2)
        self.durum.calisiyor = False
