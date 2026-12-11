"""Canlı çeviri motoru: mikrofon → çeviri boru hattı → sanal mikrofon [+ kulaklık izleme]."""
from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass

import numpy as np
import sounddevice as sd
import soxr

from ..core.filigran import SesFiligran
from ..ses.akis import CIKIS_SR, SR16, AkisAyar
from ..ses.motor import HalkaTampon, izleme_akisi
from .hat import CeviriHatti
from .sozluk import Sozluk

log = logging.getLogger(__name__)
CEVIRMEN_KAZANC = 0.12          # çevirmen modunda Türkçe sesin düzeyi (~-18 dB)


@dataclass
class CeviriDurum:
    ceviri: bool = True
    calisiyor: bool = True
    giris_db: float = -120.0
    isleme_ms: float = 0.0
    tahmini_gecikme_ms: float = 0.0     # ifade bitişinden ilk İngilizce sese (son ifade)
    asr_ms: float = 0.0
    mt_ms: float = 0.0
    tts_ms: float = 0.0
    hiz: float = 1.0
    bekleyen_sn: float = 0.0            # henüz söylenmemiş İngilizce + çevrilmemiş Türkçe
    birikme: bool = False
    eksik_besleme: int = 0
    hata: str = ""


class CeviriMotoru:
    def __init__(self, sentez_onnx: str, ayar: AkisAyar, giris: int | None, cikis: int | None,
                 izleme: int | None = None, index=None, filigran: bool = True, hedef_f0: float = 0.0,
                 ton_gucu: float = 0.7, cevirmen_modu: bool = False, sozluk: str = "", hedef_dil: str = "en"):
        self.aktif = True                      # False: Türkçe doğrudan geçer (çeviri kapalı)
        self.cevirmen_modu = cevirmen_modu
        self.durum = CeviriDurum()
        gd = sd.query_devices(giris if giris is not None else sd.default.device[0])
        self.giris_sr = int(gd["default_samplerate"])
        cikis_dev = cikis if cikis is not None else sd.default.device[1]
        self.cikis_sr = int(sd.query_devices(cikis_dev)["default_samplerate"])
        self.filigran = SesFiligran(self.cikis_sr) if filigran else None
        self._giris = HalkaTampon()
        self._cikis = HalkaTampon()
        self._arka = HalkaTampon()             # çevirmen modu: kısık Türkçe
        self._izleme = HalkaTampon() if izleme is not None else None
        self._yeniden_16 = soxr.ResampleStream(self.giris_sr, SR16, 1, dtype="float32")
        self._yeniden_cikis = soxr.ResampleStream(CIKIS_SR, self.cikis_sr, 1, dtype="float32")
        self._yeniden_dogrudan = soxr.ResampleStream(self.giris_sr, self.cikis_sr, 1, dtype="float32")
        self._ust = threading.Event()
        self._olay = threading.Event()
        self._cikis_gecikme = 0.0
        self.hat = CeviriHatti(sentez_onnx, ayar, index, hedef_f0, self._hat_cikis, ton_gucu, sozluk,
                               lambda: len(self._cikis) / self.cikis_sr, hedef_dil)
        self._akis_giris = sd.InputStream(device=giris, samplerate=self.giris_sr, channels=1, dtype="float32",
                                          blocksize=0, latency="low", callback=self._giris_cb)
        self._akis_cikis = sd.OutputStream(device=cikis_dev, samplerate=self.cikis_sr, channels=1, dtype="float32",
                                           blocksize=0, latency="low", callback=self._cikis_cb)
        self._akis_izleme = None
        if izleme is not None:
            self._akis_izleme = izleme_akisi(izleme, self.cikis_sr, self._izleme_cb)
        self._is = threading.Thread(target=self._dongu, name="ceviri-giris", daemon=True)

    # --- ses sürücüsü geri çağrıları (kısa tut)
    def _giris_cb(self, veri, n, zaman, durum):
        self._giris.yaz(veri[:, 0].copy())
        self._olay.set()

    def _cikis_cb(self, veri, n, zaman, durum):
        x = self._cikis.oku(n)
        if x is None:      # söylenecek ses yok ya da tampon kısa: elde kalan + sessizlik (filigran sürer)
            x = np.zeros(n, np.float32)
            kalan = self._cikis.oku(len(self._cikis))
            if kalan is not None and len(kalan):
                x[:len(kalan)] = kalan
        arka = self._arka.oku(n)
        if arka is not None:
            x = x + arka
        if self.filigran is not None:
            x = self.filigran(x)
        veri[:, 0] = np.clip(x, -1, 1)

    def _izleme_cb(self, veri, n, zaman, durum):
        x = self._izleme.oku(n)
        if x is None:
            veri.fill(0)
        else:
            veri[:, 0] = x

    # --- boru hattından ve mikrofondan gelenler
    def _yaz(self, y: np.ndarray) -> None:
        self._cikis.yaz(y)
        if self._izleme is not None:
            self._izleme.yaz(y)

    def _hat_cikis(self, y40: np.ndarray) -> None:
        if self.aktif:
            self._yaz(self._yeniden_cikis.resample_chunk(y40))

    def _dongu(self) -> None:
        while not self._ust.is_set():
            self._olay.wait(0.1)
            self._olay.clear()
            ham = self._giris.oku(len(self._giris))
            if ham is None or not len(ham):
                continue
            self.durum.giris_db = float(20 * np.log10(np.sqrt(np.mean(ham ** 2)) + 1e-9))
            if not self.aktif:
                self._yaz(self._yeniden_dogrudan.resample_chunk(ham))
                continue
            self.hat.besle(self._yeniden_16.resample_chunk(ham))
            if self.cevirmen_modu:
                self._arka.yaz(self._yeniden_dogrudan.resample_chunk(ham) * CEVIRMEN_KAZANC)
                fazla = len(self._arka) - self.cikis_sr // 5      # gecikme büyümesin
                if fazla > 0:
                    self._arka.oku(fazla)

    # --- yönetim
    def baslat(self) -> None:
        self._is.start()
        self._akis_cikis.start()
        if self._akis_izleme:
            self._akis_izleme.start()
        self._akis_giris.start()
        self._cikis_gecikme = float(self._akis_cikis.latency)

    def ayar_guncelle(self, **d) -> None:
        if "yari_ton" in d:
            self.hat.ton_ayarla(float(d["yari_ton"]))
        if "ton_gucu" in d:
            self.hat.ton_haritasi.guc = float(d["ton_gucu"])
        if "cevirmen_modu" in d:
            self.cevirmen_modu = bool(d["cevirmen_modu"])
            if not self.cevirmen_modu:
                self._arka.temizle()
        if "sozluk" in d:
            self.hat.sozluk = Sozluk(str(d["sozluk"]))

    def durum_al(self) -> dict:
        o = self.hat.olcum
        d = self.durum
        d.asr_ms, d.mt_ms, d.tts_ms, d.hiz, d.birikme = o.asr_ms, o.mt_ms, o.tts_ms, o.hiz, o.birikme
        d.tahmini_gecikme_ms = o.gecikme_ms + self._cikis_gecikme * 1000 if o.gecikme_ms else 0.0
        d.isleme_ms = float(self.hat.akis.olcum.get("toplam_ms", 0.0))
        d.bekleyen_sn = self.hat.bekleyen_sn()
        d.hata = o.hata
        altyazi = []
        while self.hat.altyazilar:
            altyazi.append(self.hat.altyazilar.popleft())
        return {**asdict(d), "altyazi": altyazi}

    def kapat(self) -> None:
        self._ust.set()
        self._olay.set()
        for a in (self._akis_giris, self._akis_cikis, self._akis_izleme):
            if a is not None:
                try:
                    a.stop()
                    a.close()
                except Exception:  # noqa: BLE001
                    pass
        self.hat.kapat()
