"""Altyazı boru hattı: bölütleme → Whisper (dil + metin) → çeviri → olay.

Üç iş parçacığı sırayla çalışır, böylece çeviri sürerken Whisper sonraki parçayı işleyebilir. Kuyruklar "son gelen
kazanır": bayatlayan kısmi sonuçlar atılır, son cümleler korunur. Yetişemeyen makinede en eski son cümle düşer; altyazı
giderek geride kalmak yerine cümle atlar.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import Counter, deque
from dataclasses import dataclass
from typing import Callable

import numpy as np

from ..ceviri.asr import Whisper
from ..ceviri.mt import Zincir
from ..ceviri.vad import PENCERE, SileroVad
from ..core import diller, modeller

log = logging.getLogger(__name__)
SR = 16000
SON_SESSIZLIK_SN = 0.4
EN_UZUN_SN = 7.0
EN_AZ_SES_SN = 0.4
KISMI_ARALIK_SN = 0.7
KISMI_EN_AZ_SN = 0.8
ON_PAY_SN = 0.3
YENIDEN_KULLAN_SN = 0.1      # son kısmiden sonra bundan az yeni konuşma varsa Whisper'a tekrar gidilmez
EN_FAZLA_SON = 3             # bekleyen son cümle sınırı
KISMI_ATLA_SN = 1.5          # Whisper bir parçayı bundan yavaş işliyorsa kısmiler atlanır
ENERJI_ESIK = 0.003          # "müzikte de dene": konuşma algılama yerine ses düzeyi


@dataclass
class _Is:
    parca: int
    ses: np.ndarray
    son: bool
    yeniden: int = 0         # son kısmi bu uzunluktaysa onun metni kullanılabilir
    t: float = 0.0


@dataclass
class _Ceviri:
    parca: int
    metin: str
    dil: str
    son: bool
    t: float
    sure: float = 0.0        # konuşmanın süresi (döküm zamanı)


class Bolutleyici:
    """Akan sesi parçalara böler; `gonder` kısmi ve son işleri alır."""

    def __init__(self, gonder: Callable[[_Is], None], muzik: bool = False):
        self.gonder = gonder
        self.muzik = muzik
        self.vad = SileroVad()
        self._kalan = np.zeros(0, np.float32)
        self._on: deque = deque(maxlen=round(ON_PAY_SN * SR / PENCERE))
        self._parca: list[np.ndarray] = []
        self._aktif = False
        self._sessiz = 0
        self._sesli = 0
        self._no = 0
        self._son_kismi = 0.0
        self._kismi_sesli = 0
        self._kismi_uzunluk = 0

    @property
    def _uzunluk(self) -> int:
        return len(self._parca) * PENCERE

    def _sesli_mi(self, p: np.ndarray) -> bool:
        olasilik = self.vad(p)                  # müzikte de durumu ilerlesin
        if self.muzik:
            return float(np.sqrt(np.mean(p ** 2))) > ENERJI_ESIK
        return olasilik >= (0.35 if self._aktif else 0.5)

    def _en_sessiz_kesim(self) -> int:
        """Süre sınırında kelime ortasından kesmemek için son yarıdaki en sessiz pencere."""
        y = len(self._parca) // 2
        enerji = [float(np.mean(p ** 2)) for p in self._parca[y:]]
        return y + int(np.argmin(enerji)) + 1

    def besle(self, x16: np.ndarray) -> None:
        x16 = np.nan_to_num(x16, nan=0.0, posinf=1.0, neginf=-1.0)       # bozuk bir örnek VAD durumunu kalıcı bozmasın
        self._kalan = np.concatenate([self._kalan, x16]) if len(self._kalan) else x16
        i = 0
        while len(self._kalan) - i >= PENCERE:
            self._pencere(self._kalan[i:i + PENCERE])
            i += PENCERE
        self._kalan = self._kalan[i:]

    def _pencere(self, p: np.ndarray) -> None:
        sesli = self._sesli_mi(p)
        if not self._aktif:
            self._on.append(p)
            if sesli:
                self._aktif = True
                self._no += 1
                self._parca = list(self._on)
                self._on.clear()
                self._sessiz, self._sesli, self._kismi_sesli = 0, PENCERE, 0
                self._son_kismi = time.perf_counter()
            return
        self._parca.append(p)
        if sesli:
            self._sessiz = 0
            self._sesli += PENCERE
        else:
            self._sessiz += PENCERE
        bitti = self._sessiz >= SON_SESSIZLIK_SN * SR
        if bitti or self._uzunluk >= EN_UZUN_SN * SR:
            self._kapat(bitti)
        elif (time.perf_counter() - self._son_kismi >= KISMI_ARALIK_SN and self._uzunluk >= KISMI_EN_AZ_SN * SR
              and self._sesli >= EN_AZ_SES_SN * SR):
            self.gonder(_Is(self._no, np.concatenate(self._parca), False, t=time.perf_counter()))
            self._kismi_sesli, self._kismi_uzunluk = self._sesli, self._uzunluk
            self._son_kismi = time.perf_counter()

    def _kapat(self, bitti: bool) -> None:
        yeniden = self._kismi_uzunluk if (bitti and self._kismi_sesli and
                                          self._sesli - self._kismi_sesli < YENIDEN_KULLAN_SN * SR) else 0
        artan: list[np.ndarray] = []
        if bitti:
            kirp = max(0, self._sessiz - int(0.2 * SR)) // PENCERE      # sondaki sessizlik (200 ms kalsın)
            parca = self._parca[:-kirp] if kirp else self._parca
        else:
            k = self._en_sessiz_kesim()
            parca, artan = self._parca[:k], self._parca[k:]
        if self._sesli >= EN_AZ_SES_SN * SR and parca:
            self.gonder(_Is(self._no, np.concatenate(parca), True, yeniden, time.perf_counter()))
        self._parca, self._kismi_sesli, self._sessiz = artan, 0, 0
        if artan:
            self._no += 1
            self._sesli = len(artan) * PENCERE
            self._son_kismi = time.perf_counter()
        else:
            self._aktif = False


def tekrar_daralt(s: str) -> str:
    """Çevirinin döngüye girdiği çıktılar ("ha ha ha ha ...") tek tekrara iner."""
    c, i, cikti = s, 0, []
    while i < len(c):
        for n in range(1, min(30, (len(c) - i) // 2) + 1):
            k = 1
            while i + (k + 1) * n <= len(c) and c[i:i + n] == c[i + k * n:i + (k + 1) * n]:
                k += 1
            if k >= (6 if n <= 2 else 4) and not c[i:i + n].isdigit():     # "1000000" sayıdır, döngü değil
                cikti.append(c[i:i + n])
                i += k * n
                break
        else:
            cikti.append(c[i])
            i += 1
    return "".join(cikti)


class AltyaziHatti:
    def __init__(self, hedef: str = "tr", kaynak: str = "auto", muzik: bool = False, saglayici: str | None = None,
                 olay: Callable[[dict], None] | None = None):
        self.hedef, self.kaynak = hedef, kaynak
        self.olay = olay or (lambda d: None)
        self.whisper = Whisper(saglayici)
        self.bolutleyici = Bolutleyici(self._is_ekle, muzik)
        self._isler: deque[_Is] = deque()
        self._ceviriler: deque[_Ceviri] = deque()
        self._k1, self._k2 = threading.Condition(), threading.Condition()
        self._ust = threading.Event()
        self._son_diller: deque[str] = deque(maxlen=5)
        self._mt_onbellek: dict = {}
        self._zincirler: dict[tuple[str, str], Zincir] = {}
        self._inen: set[str] = set()
        self._asr_sn = 0.0
        self._son_kismi: dict | None = None
        self.olcum = {"asr_ms": 0.0, "mt_ms": 0.0, "dil": "", "atlanan": 0}
        self.whisper(np.zeros(SR, np.float32))                       # ısıtma
        if hedef != "en" and all(m.yol.exists() for c in diller.ceviri_zinciri("en", hedef)
                                 for m in modeller.mt_modelleri(*c)):
            self._zincir("en", hedef)                                # en sık gelen dil: ilk cümle beklemesin
        self._iscler = [threading.Thread(target=self._asr_dongusu, name="altyazi-asr", daemon=True),
                        threading.Thread(target=self._mt_dongusu, name="altyazi-mt", daemon=True)]
        for t in self._iscler:
            t.start()

    def besle(self, x16: np.ndarray) -> None:
        self.bolutleyici.besle(x16)

    def ayar(self, hedef: str | None = None, kaynak: str | None = None, muzik: bool | None = None) -> None:
        if hedef:
            self.hedef = hedef
        if kaynak:
            self.kaynak = kaynak
            self._son_diller.clear()
        if muzik is not None:
            self.bolutleyici.muzik = muzik

    # --- kuyruklar
    def _is_ekle(self, j: _Is) -> None:
        with self._k1:
            if j.son:
                self._isler = deque(x for x in self._isler if x.son or x.parca != j.parca)
                while sum(x.son for x in self._isler) >= EN_FAZLA_SON:
                    eski = next(x for x in self._isler if x.son)
                    self._isler.remove(eski)
                    self.olcum["atlanan"] += 1
            else:
                self._isler = deque(x for x in self._isler if x.son)     # yalnızca en yeni kısmi
                if self._asr_sn > KISMI_ATLA_SN:
                    return
            self._isler.append(j)
            self._k1.notify()

    def _ceviri_ekle(self, c: _Ceviri) -> None:
        with self._k2:
            self._ceviriler = deque(x for x in self._ceviriler if x.son)
            while sum(x.son for x in self._ceviriler) >= EN_FAZLA_SON:
                self._ceviriler.popleft()
            self._ceviriler.append(c)
            self._k2.notify()

    # --- konuşma tanıma
    def _kararli_dil(self, durum: np.ndarray) -> str:
        if self.kaynak != "auto":
            return self.kaynak
        dil, p = self.whisper.dil_bul(durum)
        self._son_diller.append(dil)
        enler = Counter(self._son_diller).most_common(1)[0]
        return enler[0] if enler[1] >= 3 and p < 0.9 else dil

    def _asr_dongusu(self) -> None:
        while not self._ust.is_set():
            with self._k1:
                while not self._isler and not self._ust.is_set():
                    self._k1.wait(0.2)
                if self._ust.is_set():
                    return
                j = next((x for x in self._isler if x.son), self._isler[0])     # önce son cümleler
                self._isler.remove(j)
            try:
                k = self._son_kismi
                if j.son and j.yeniden and k and k["parca"] == j.parca and k["uzunluk"] == j.yeniden:
                    metin, dil = k["metin"], k["dil"]
                else:
                    t = time.perf_counter()
                    durum = self.whisper.kodla(j.ses)
                    dil = self._kararli_dil(durum)
                    metin = self.whisper.coz(durum, dil, len(j.ses) / SR)
                    self._asr_sn = time.perf_counter() - t
                    self.olcum["asr_ms"] = self._asr_sn * 1000
                    self.olcum["dil"] = dil
                self._son_kismi = {"parca": j.parca, "uzunluk": len(j.ses), "metin": metin, "dil": dil} if not j.son else None
                if metin:
                    self._ceviri_ekle(_Ceviri(j.parca, metin, dil, j.son, j.t, len(j.ses) / SR))
            except Exception as e:  # noqa: BLE001
                log.exception("altyazı tanıma hatası")
                self.olay({"tur": "hata", "metin": f"{type(e).__name__}: {e}"})

    # --- çeviri
    def _zincir(self, dil: str, hedef: str) -> Zincir | None:
        """Hazır zincir. Dile özel model eksikse indirmeyi başlatır; o sırada varsa çok dilli yedeği kullanır."""
        anahtar = (dil, hedef)
        if anahtar in self._zincirler:
            return self._zincirler[anahtar]
        gerekli = [m for c in diller.ceviri_zinciri(dil, hedef) for m in modeller.mt_modelleri(*c)]
        if any(not m.yol.exists() for m in gerekli):
            ad = f"{dil}-{hedef}"
            if ad not in self._inen:
                self._inen.add(ad)
                self.olay({"tur": "durum", "metin": f"{diller.ad(dil)} için çeviri modeli iniyor…"})
                threading.Thread(target=self._indir, args=(gerekli, dil), daemon=True).start()
            yedek = ("mul", hedef)
            return self._zincirler.get(yedek) or self._yedek(hedef)
        self._zincirler[anahtar] = Zincir(dil, hedef, self._mt_onbellek)
        return self._zincirler[anahtar]

    def _yedek(self, hedef: str) -> Zincir | None:
        gerekli = [m for c in diller.ceviri_zinciri("mul", hedef) for m in modeller.mt_modelleri(*c)]
        if any(not m.yol.exists() for m in gerekli):
            return None
        self._zincirler[("mul", hedef)] = Zincir("mul", hedef, self._mt_onbellek)
        return self._zincirler[("mul", hedef)]

    def _indir(self, gerekli: list, dil: str) -> None:
        try:
            modeller.toplu_indir(gerekli)
            self.olay({"tur": "durum", "metin": f"{diller.ad(dil)} modeli hazır."})
        except Exception as e:  # noqa: BLE001 — internet yoksa özgün metin gösterilmeye devam eder
            log.warning("model indirilemedi: %s", e)
            self.olay({"tur": "durum", "metin": f"{diller.ad(dil)} modeli indirilemedi; özgün metin gösteriliyor."})

    def _mt_dongusu(self) -> None:
        while not self._ust.is_set():
            with self._k2:
                while not self._ceviriler and not self._ust.is_set():
                    self._k2.wait(0.2)
                if self._ust.is_set():
                    return
                c = self._ceviriler.popleft()
            try:
                t = time.perf_counter()
                hedef = self.hedef
                if c.dil == hedef:
                    metin = c.metin
                else:
                    z = self._zincir(c.dil, hedef)
                    metin = tekrar_daralt(z(c.metin)) if z is not None else c.metin
                self.olcum["mt_ms"] = (time.perf_counter() - t) * 1000
                self.olay({"tur": "son" if c.son else "kismi", "parca": c.parca, "metin": metin, "ozgun": c.metin,
                           "dil": c.dil, "gecikme_ms": (time.perf_counter() - c.t) * 1000, "sure_sn": c.sure})
            except Exception as e:  # noqa: BLE001
                log.exception("altyazı çeviri hatası")
                self.olay({"tur": "son" if c.son else "kismi", "parca": c.parca, "metin": c.metin, "ozgun": c.metin,
                           "dil": c.dil, "gecikme_ms": (time.perf_counter() - c.t) * 1000, "sure_sn": c.sure})
                self.olay({"tur": "hata", "metin": f"Çeviri: {type(e).__name__}: {e}"})

    def kapat(self) -> None:
        self._ust.set()
        with self._k1:
            self._k1.notify_all()
        with self._k2:
            self._k2.notify_all()
        for t in self._iscler:
            t.join(3)
