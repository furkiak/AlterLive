"""Ton aktarımı: Türkçe ifadenin ölçülen karakterini İngilizce seslendirmeye taşır.

Tonlama eğrisi kopyalanmaz: profesyonel dublajlarda bile kelime düzeyinde perde korelasyonu ~0.24'tür ve Türkçede
sözcük sırası değişir (docs/SIMULTANE_CEVIRI_ARASTIRMA.md, 4. bölüm). Bunun yerine her ifade konuşmacının kendi
ortalamasıyla karşılaştırılır; heyecanlıysa (ortalamadan tiz, geniş perdeli, yüksek sesli, hızlı) İngilizcesi de öyle olur.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SR = 16000
_UNLULER = set("aeıioöuüâîûAEIİOÖUÜÂÎÛ")


@dataclass
class TonOzet:
    f0_medyan: float      # Hz (sesli kısım yoksa 0)
    aralik_st: float      # p5–p95 arası yarım ton
    enerji_db: float
    hece_hizi: float      # hece/sn (Türkçede hece ≈ ünlü)


@dataclass
class TonAyari:
    yari_ton: float = 0.0
    perde_olcek: float = 1.0
    kazanc_db: float = 0.0
    hiz: float = 1.0


def f0_olc(ses16: np.ndarray, rmvpe) -> np.ndarray:
    return np.asarray(rmvpe(ses16), np.float32)


def ozetle(ses16: np.ndarray, f0: np.ndarray, metin: str) -> TonOzet:
    sesli = f0[f0 > 0]
    if len(sesli) < 10:
        return TonOzet(0.0, 0.0, -120.0, 0.0)
    p5, p95 = np.percentile(sesli, [5, 95])
    konum = np.nonzero(f0 > 0)[0]
    n = min(len(f0), len(ses16) // 160)
    kare = ses16[:n * 160].reshape(n, 160)
    secili = (f0[:n] > 0)
    enerji = 20 * np.log10(np.sqrt(np.mean(kare[secili] ** 2)) + 1e-9) if secili.any() else -120.0
    sure = max(0.3, (konum[-1] - konum[0]) / 100)
    hece = sum(c in _UNLULER for c in metin)
    return TonOzet(float(np.median(sesli)), float(12 * np.log2(p95 / max(p5, 1.0))), float(enerji), hece / sure)


class TonHaritasi:
    """Konuşmacının ortalamasını oturum boyunca öğrenir, ifadeyi ona göre yorumlar."""

    SINIR_YARI_TON = 3.0
    SINIR_OLCEK = (0.7, 1.5)
    SINIR_KAZANC_DB = 6.0
    SINIR_HIZ = (0.85, 1.2)
    ANI_KISALTMA = 0.08      # taban yavaş değişir: tek bir heyecanlı cümle ortalamayı kaydırmasın

    def __init__(self, guc: float = 0.7):
        self.guc = guc
        self.n = 0
        self.taban: TonOzet | None = None

    def __call__(self, oz: TonOzet) -> TonAyari:
        if oz.f0_medyan <= 0:
            return TonAyari()
        if self.taban is None:
            self.taban = TonOzet(oz.f0_medyan, max(oz.aralik_st, 1.0), oz.enerji_db, max(oz.hece_hizi, 1.0))
            self.n = 1
            return TonAyari()
        g, t = self.guc, self.taban
        ayar = TonAyari(
            yari_ton=float(np.clip(12 * np.log2(oz.f0_medyan / t.f0_medyan) * g, -self.SINIR_YARI_TON, self.SINIR_YARI_TON)),
            perde_olcek=float(np.clip((max(oz.aralik_st, 0.5) / t.aralik_st) ** g, *self.SINIR_OLCEK)),
            kazanc_db=float(np.clip((oz.enerji_db - t.enerji_db) * g, -self.SINIR_KAZANC_DB, self.SINIR_KAZANC_DB)),
            hiz=float(np.clip((max(oz.hece_hizi, 0.5) / t.hece_hizi) ** g, *self.SINIR_HIZ)))
        # ilk ifadelerde hızlı, sonra yavaş öğren
        self.n += 1
        a = max(self.ANI_KISALTMA, 1 / self.n)
        t.f0_medyan = float(np.exp((1 - a) * np.log(t.f0_medyan) + a * np.log(oz.f0_medyan)))
        t.aralik_st += a * (max(oz.aralik_st, 1.0) - t.aralik_st)
        t.enerji_db += a * (oz.enerji_db - t.enerji_db)
        t.hece_hizi += a * (max(oz.hece_hizi, 1.0) - t.hece_hizi)
        return ayar
