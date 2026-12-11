"""Çeviri boru hattı (cihazdan bağımsız).

Akış: besle(16 kHz) → ifade kesici → Whisper + ton ölçümü → sözlük + çeviri → Supertonic → ses dönüşümü → cikis(40 kHz)

Üç iş parçacığı kullanılır; böylece konuşman sürerken önceki ifade seslendirilmeye devam eder.
Çıkış gerçek zamandan hızlı üretilir; oynatma hızını motor belirler. Sıra birikirse seslendirme hızlanır.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable

import numpy as np
import soxr

from ..ses.akis import SR16, AkisAyar, SesAkisi
from ..ses.ozellik import Rmvpe, f0_istatistik, otomatik_kaydirma
from .asr import Whisper
from .mt import Zincir
from .sozluk import Sozluk
from .ton import TonAyari, TonHaritasi, f0_olc, ozetle
from .tts import Seslendirici, ses_turu
from .vad import Ifade, IfadeKesici

log = logging.getLogger(__name__)
_KALIBRASYON = "Bugün hava çok güzel, biraz yürüyüp sonra arkadaşlarımla kahve içmeye gideceğim."

BIRIKME_BASLANGIC_SN = 1.5     # bu kadar bekleyen varsa seslendirme hızlanmaya başlar
BIRIKME_TAM_SN = 7.5           # bu kadar bekleyende en yüksek hızlanma
BIRIKME_EN_HIZ = 1.25
BIRIKME_UYARI_SN = 12.0
EN_YUKSEK_HIZ = 1.35           # ton hızı × birikme hızı üst sınırı (anlaşılırlık)
RITIM_EN_ARA_SN = 0.8          # kaynaktaki duraklar en fazla bu kadar korunur


@dataclass
class HatOlcum:
    asr_ms: float = 0.0
    mt_ms: float = 0.0
    tts_ms: float = 0.0
    gecikme_ms: float = 0.0        # konuşmanın bitişinden ilk dönüştürülmüş sesin üretilmesine
    hiz: float = 1.0               # son ifadenin seslendirme hızı
    birikme: bool = False
    hata: str = ""


@dataclass
class _Parca:
    y16: np.ndarray
    ifade: Ifade | None            # ifadenin ilk parçasında dolu (gecikme ölçümü ve ritim)
    ton: TonAyari


class CeviriHatti:
    def __init__(self, sentez_onnx: str, ayar: AkisAyar, index, hedef_f0: float, cikis: Callable[[np.ndarray], None],
                 ton_gucu: float = 0.7, sozluk: str = "", dis_bekleyen: Callable[[], float] | None = None,
                 hedef_dil: str = "en"):
        self.ayar = ayar
        self.hedef_dil = hedef_dil
        self.cikis = cikis
        self.dis_bekleyen = dis_bekleyen or (lambda: 0.0)
        self.kesici = IfadeKesici()
        self.whisper = Whisper(ayar.saglayici)
        self.cevirmen = Zincir("tr", hedef_dil)
        self.tts = Seslendirici(ses_turu(hedef_f0))
        self.akis = SesAkisi(sentez_onnx, ayar, index)
        # konuşma tanımayla paralel çalışır: çekirdek kapışmasın diye sınırlı (sınırsızken Whisper belirgin yavaşlıyor)
        self.rmvpe = Rmvpe(saglayici="cpu", is_parcacigi=2)
        self.ton_haritasi = TonHaritasi(ton_gucu)
        self.sozluk = Sozluk(sozluk)
        self.kullanici_ton = ayar.yari_ton
        self.oto_ton, self.tts_f0 = self._kalibre_et(hedef_f0)
        ayar.yari_ton = self.kullanici_ton + self.oto_ton
        ayar.perde_merkez = self.tts_f0
        self._isit()
        self.olcum = HatOlcum()
        self.altyazilar: deque[dict] = deque(maxlen=64)
        self._ifadeler: queue.Queue[Ifade | None] = queue.Queue()
        self._sesler: queue.Queue[_Parca | None] = queue.Queue()
        self._bekleyen_sn = 0.0
        self._kazanc = 1.0
        self._kilit = threading.Lock()
        self._havuz = ThreadPoolExecutor(1, thread_name_prefix="ton")
        self._isler = [threading.Thread(target=self._ceviri_dongusu, name="ceviri", daemon=True),
                       threading.Thread(target=self._sentez_dongusu, name="ceviri-sentez", daemon=True)]
        for t in self._isler:
            t.start()

    def _ornek_ses(self) -> np.ndarray:
        """Hedef dilde örnek konuşma (perde ölçümü ve ısınma için; çeviriyi de ısıtır)."""
        y = np.concatenate(list(self.tts(self.cevirmen(_KALIBRASYON), self.hedef_dil)))
        return soxr.resample(y, self.tts.sr, SR16).astype(np.float32)

    def _kalibre_et(self, hedef_f0: float) -> tuple[float, float]:
        """Seslendirme sesinin perdesi ve onu hedef profilin perdesine taşıyan yarım ton (bir kez ölçülür)."""
        y16 = self._ornek_ses()
        medyan = f0_istatistik(self.rmvpe(y16))["medyan"]
        return (otomatik_kaydirma(medyan, hedef_f0) if hedef_f0 > 0 else 0.0), medyan

    def _isit(self) -> None:
        """İlk çağrılar çok yavaş olabiliyor (5 sn'ye varan ölçüm): kullanıcının ilk cümlesi bunu yaşamasın."""
        y16 = self._ornek_ses()
        self.whisper(y16[:SR16 * 3], dil=self.hedef_dil)
        n = self.akis.blok_ornek16
        for i in range(0, min(len(y16) - n, 6 * n), n):
            self.akis(y16[i:i + n])
        for _ in range(3):
            self.akis(np.zeros(n, np.float32))

    # --- giriş
    def besle(self, x16: np.ndarray) -> None:
        for ifade in self.kesici.besle(x16):
            self._ifadeler.put(ifade)

    def ton_ayarla(self, yari_ton: float) -> None:
        self.kullanici_ton = yari_ton

    def bekleyen_sn(self) -> float:
        """Üretilmeyi bekleyen seslendirme + çevrilmeyi bekleyen konuşma + çıkış tamponundaki süre."""
        with self._kilit:
            bekleyen = self._bekleyen_sn
        return bekleyen + sum(len(i.ses) for i in list(self._ifadeler.queue) if i) / SR16 + self.dis_bekleyen()

    def _birikme_hizi(self) -> float:
        b = self.bekleyen_sn()
        self.olcum.birikme = b > BIRIKME_UYARI_SN
        oran = np.clip((b - BIRIKME_BASLANGIC_SN) / (BIRIKME_TAM_SN - BIRIKME_BASLANGIC_SN), 0.0, 1.0)
        return float(1.0 + oran * (BIRIKME_EN_HIZ - 1.0))

    # --- 1. iş parçacığı: metin ve seslendirme
    def _ceviri_dongusu(self) -> None:
        while (ifade := self._ifadeler.get()) is not None:
            try:
                t0 = time.perf_counter()
                f0_is = self._havuz.submit(f0_olc, ifade.ses, self.rmvpe)     # konuşma tanımayla paralel: gecikme eklemez
                tr = self.whisper(ifade.ses)
                f0 = f0_is.result()
                t1 = time.perf_counter()
                self.olcum.asr_ms = (t1 - t0) * 1000
                if not tr:
                    continue
                ceviri = self.cevirmen(self.sozluk.once(tr), ara=self.sozluk.sonra)
                t2 = time.perf_counter()
                self.olcum.mt_ms = (t2 - t1) * 1000
                if not ceviri:
                    continue
                self.altyazilar.append({"tr": tr, "ceviri": ceviri, "dil": self.hedef_dil, "sure_sn": len(ifade.ses) / SR16,
                                        "gecikme_sn": time.perf_counter() - ifade.bitis})
                ton = self.ton_haritasi(ozetle(ifade.ses, f0, tr))
                hiz = float(min(EN_YUKSEK_HIZ, ton.hiz * self._birikme_hizi()))
                self.olcum.hiz = hiz
                ilk = True
                for y in self.tts(ceviri, self.hedef_dil, hiz):
                    if ilk:
                        self.olcum.tts_ms = (time.perf_counter() - t2) * 1000
                    y16 = soxr.resample(y, self.tts.sr, SR16).astype(np.float32)
                    with self._kilit:
                        self._bekleyen_sn += len(y16) / SR16
                    self._sesler.put(_Parca(y16, ifade if ilk else None, ton))
                    ilk = False
            except Exception as e:  # noqa: BLE001 — bir ifadenin hatası akışı durdurmasın
                log.exception("ifade çevrilemedi")
                self.olcum.hata = f"{type(e).__name__}: {e}"

    # --- 2. iş parçacığı: ses dönüşümü
    def _blok(self, x: np.ndarray) -> None:
        self.cikis(self.akis(x) * self._kazanc)

    def _tonu_uygula(self, ton: TonAyari) -> None:
        self.ayar.yari_ton = self.kullanici_ton + self.oto_ton + ton.yari_ton
        self.ayar.perde_olcek = ton.perde_olcek
        self._kazanc = float(10 ** (ton.kazanc_db / 20))

    def _sentez_dongusu(self) -> None:
        n = self.akis.blok_ornek16
        kalan = np.zeros(0, np.float32)
        while (p := self._sesler.get()) is not None:
            self._tonu_uygula(p.ton)
            ilk_blok = p.ifade is not None
            y16 = p.y16
            if ilk_blok and self.dis_bekleyen() > 0.05 and not self.olcum.birikme:
                # önceki ifade hâlâ çalıyor: kaynaktaki durağı koru (ritim). Sıra boşsa zaten doğal bir ara oluşur.
                y16 = np.concatenate([np.zeros(int(min(p.ifade.ara_sn, RITIM_EN_ARA_SN) * SR16), np.float32), y16])
            x = np.concatenate([kalan, y16])
            try:
                i = 0
                while i + n <= len(x):
                    self._blok(x[i:i + n])
                    if ilk_blok:
                        self.olcum.gecikme_ms = (time.perf_counter() - p.ifade.bitis) * 1000
                        ilk_blok = False
                    i += n
                kalan = x[i:]
                if self._sesler.empty():
                    # sıra boş: kalan sesi ve modelin kuyruğunu sessizlikle boşalt
                    x = np.concatenate([kalan, np.zeros(n - len(kalan) + 2 * n, np.float32)])
                    kalan = np.zeros(0, np.float32)
                    for j in range(0, len(x), n):
                        self._blok(x[j:j + n])
            except Exception as e:  # noqa: BLE001
                log.exception("ses dönüşümü hatası")
                self.olcum.hata = f"{type(e).__name__}: {e}"
                kalan = np.zeros(0, np.float32)
            with self._kilit:
                self._bekleyen_sn = max(0.0, self._bekleyen_sn - len(p.y16) / SR16)

    def kapat(self) -> None:
        self._ifadeler.put(None)
        self._sesler.put(None)
        for t in self._isler:
            t.join(2)
        self._havuz.shutdown(wait=False)
