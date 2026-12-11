"""Gerçek zamanlı ses dönüştürme çekirdeği (cihazdan bağımsız, blok blok çalışır).

Her blokta:
  16 kHz kayan tampon [bağlam | kenar | blok | çapraz geçiş | arama]
  → ContentVec (tüm tampon) + RMVPE (sadece kuyruk, önbellekli)
  → sentezleyici sadece son R çerçeveyi çözer (sabit şekilli ONNX)
  → SOLA (en iyi kaydırma + çapraz geçiş) → hacim zarfı eşleme → çıkış
Duygu, vurgu ve tonlama korunur: içerik ve perde eğrisi konuşandan gelir, yalnızca tını değişir.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..core import modeller
from ..runtime.onnx import Model, sabit_sekil
from .ozellik import MelSpektrogram, Rmvpe, f0_kaba, f0_kaydir

SR16 = 16000
CERCEVE = 160          # 10 ms @ 16 kHz
CIKIS_SR = 40000
CIKIS_CERCEVE = 400    # 10 ms @ 40 kHz


@dataclass
class AkisAyar:
    blok_sn: float = 0.12
    baglam_sn: float = 0.8
    capraz_sn: float = 0.04
    arama_sn: float = 0.01
    kenar_cerceve: int = 2
    f0_baglam_cerceve: int = 24
    yari_ton: float = 0.0
    perde_olcek: float = 1.0           # perde eğrisini perde_merkez çevresinde genişletir/daraltır (ton aktarımı)
    perde_merkez: float = 0.0          # Hz; 0 = kapalı
    hacim_karisim: float = 0.25        # 1 = modelin kendi hacmi, 0 = girdinin hacim zarfı
    gurultu_esigi_db: float = -55.0
    index_orani: float = 0.0
    konusmaci: int = 0
    saglayici: str | None = None

    def cerceveler(self) -> dict:
        blok = max(2, round(self.blok_sn * 100))
        capraz = max(1, round(self.capraz_sn * 100))
        arama = max(1, round(self.arama_sn * 100))
        kenar = self.kenar_cerceve
        R = kenar + blok + capraz + arama
        T = max(R + 10, round(self.baglam_sn * 100) + R)
        T += T % 2                                    # ContentVec 20 ms çerçeve hizası
        return dict(blok=blok, capraz=capraz, arama=arama, kenar=kenar, R=R, T=T)

    @property
    def algoritmik_gecikme_ms(self) -> float:
        c = self.cerceveler()
        return (c["blok"] + c["capraz"] + c["arama"]) * 10.0


class IcerikModeli:
    """Sabit uzunluklu ContentVec (DirectML için statik şekil)."""

    def __init__(self, ornek: int, saglayici: str | None):
        yol = sabit_sekil(modeller.yol("vec-768-layer-12.onnx"), {"source": [1, 1, ornek]})
        self.model = Model(yol, saglayici)

    def __call__(self, ses16: np.ndarray) -> np.ndarray:
        return np.asarray(self.model(ses16[None, None])[0], np.float32)[0]


class SabitRmvpe(Rmvpe):
    """Sabit pencere uzunluklu RMVPE."""

    def __init__(self, ornek: int, saglayici: str | None):
        n = 1 + ornek // CERCEVE
        self.pad_n = 32 * ((n - 1) // 32 + 1)
        yol = sabit_sekil(modeller.yol("rmvpe.onnx"), {"input": [1, 128, self.pad_n]})
        self.model = Model(yol, saglayici)
        self.mel = MelSpektrogram()
        self.esik = 0.03


class SesAkisi:
    def __init__(self, sentez_onnx: Path | str, ayar: AkisAyar, index: IcerikIndeksi | None = None):
        self.ayar = ayar
        c = ayar.cerceveler()
        self.c = c
        self.T, self.R = c["T"], c["R"]
        self.sentez = Model(sentez_onnx, ayar.saglayici)
        self.icerik = IcerikModeli(self.T * CERCEVE, ayar.saglayici)
        self.f0_pencere = c["R"] + ayar.f0_baglam_cerceve
        self.rmvpe = SabitRmvpe(self.f0_pencere * CERCEVE, ayar.saglayici)
        self.index = index
        self.tampon = np.zeros(self.T * CERCEVE, np.float32)
        self.f0 = np.zeros(self.T, np.float32)
        cf = c["capraz"] * CIKIS_CERCEVE
        self.sola_tampon = np.zeros(cf, np.float32)
        t = np.linspace(0, 1, cf, dtype=np.float32)
        self.giris_egri = np.sin(0.5 * np.pi * t) ** 2
        self.cikis_egri = 1 - self.giris_egri
        self.olcum = {"toplam_ms": 0.0}
        self.sessiz = True

    @property
    def blok_ornek16(self) -> int:
        return self.c["blok"] * CERCEVE

    @property
    def blok_ornek40(self) -> int:
        return self.c["blok"] * CIKIS_CERCEVE

    def __call__(self, blok16: np.ndarray) -> np.ndarray:
        """blok_ornek16 uzunluğunda 16 kHz girdi → blok_ornek40 uzunluğunda 40 kHz çıktı."""
        a, c = self.ayar, self.c
        t0 = time.perf_counter()
        n = len(blok16)
        self.tampon[:-n] = self.tampon[n:]
        self.tampon[-n:] = blok16
        self.f0[:-c["blok"]] = self.f0[c["blok"]:]
        self.f0[-c["blok"]:] = 0

        rms_db = 20 * np.log10(np.sqrt(np.mean(blok16 ** 2)) + 1e-9)
        if rms_db < a.gurultu_esigi_db:
            # sessizlik: model çalıştırılmaz, önceki kuyruk yumuşakça söndürülür
            cikis = np.zeros(self.blok_ornek40, np.float32)
            cikis[:len(self.sola_tampon)] = self.sola_tampon * self.cikis_egri
            self.sola_tampon[:] = 0
            self.sessiz = True
            self.olcum = {"toplam_ms": (time.perf_counter() - t0) * 1000, "sessiz": 1}
            return cikis
        self.sessiz = False

        # --- içerik (50 Hz) → 100 Hz
        t = time.perf_counter()
        ic = self.icerik(self.tampon)
        if self.index is not None and a.index_orani > 0:
            son = c["R"] // 2 + 2
            ic[-son:] = self.index.karistir(ic[-son:], a.index_orani)
        ic = np.repeat(ic, 2, axis=0)
        if len(ic) < self.T:
            ic = np.concatenate([ic, np.repeat(ic[-1:], self.T - len(ic), axis=0)])
        ic = ic[:self.T]
        t_icerik = time.perf_counter() - t

        # --- perde (sadece kuyruk penceresi yeniden hesaplanır)
        t = time.perf_counter()
        w = self.f0_pencere
        f0_yeni = self.rmvpe(self.tampon[-w * CERCEVE:])[:w]
        self.f0[-w:] = f0_yeni
        f0 = self.f0.copy()
        if a.perde_olcek != 1.0 and a.perde_merkez > 0:
            sesli = f0 > 0
            f0[sesli] = a.perde_merkez * (f0[sesli] / a.perde_merkez) ** a.perde_olcek
        f0 = f0_kaydir(f0, a.yari_ton)
        t_f0 = time.perf_counter() - t

        # --- sentez (son R çerçeve)
        t = time.perf_counter()
        rnd = np.random.randn(1, 192, self.T).astype(np.float32)
        ses = np.asarray(self.sentez(ic[None], f0_kaba(f0.copy())[None], f0[None], rnd,
                                     np.array([a.konusmaci], np.int64))[0], np.float32).reshape(-1)
        t_sentez = time.perf_counter() - t
        ses = ses[c["kenar"] * CIKIS_CERCEVE:]                      # kenar etkisini at

        # --- hacim zarfı eşleme (girdinin dinamiklerini taşı: fısıltı fısıltı, bağırış bağırış kalır)
        if a.hacim_karisim < 1:
            giris = self.tampon[-(len(ses) // CIKIS_CERCEVE) * CERCEVE:]
            r_in = np.sqrt(np.mean(giris.reshape(-1, CERCEVE) ** 2, axis=1) + 1e-8)
            r_out = np.sqrt(np.mean(ses[:len(r_in) * CIKIS_CERCEVE].reshape(-1, CIKIS_CERCEVE) ** 2, axis=1) + 1e-8)
            kazanc = np.repeat((r_in / np.maximum(r_out, 1e-3)) ** (1 - a.hacim_karisim), CIKIS_CERCEVE)
            ses[:len(kazanc)] *= np.minimum(kazanc, 8.0)

        # --- SOLA: önceki kuyrukla en uyumlu kaydırmayı bul, çapraz geçiş yap
        cf = len(self.sola_tampon)
        arama = c["arama"] * CIKIS_CERCEVE
        parca = ses[:cf + arama]
        pay = np.correlate(parca, self.sola_tampon, mode="valid")
        enerji = np.sqrt(np.convolve(parca ** 2, np.ones(cf, np.float32), mode="valid") + 1e-8)
        kayma = int(np.argmax(pay / enerji)) if np.any(self.sola_tampon) else 0
        ses = ses[kayma:]
        cikis = ses[:self.blok_ornek40].copy()
        cikis[:cf] = cikis[:cf] * self.giris_egri + self.sola_tampon * self.cikis_egri
        self.sola_tampon = ses[self.blok_ornek40:self.blok_ornek40 + cf].copy()
        if len(self.sola_tampon) < cf:
            self.sola_tampon = np.pad(self.sola_tampon, (0, cf - len(self.sola_tampon)))

        self.olcum = {"toplam_ms": (time.perf_counter() - t0) * 1000, "icerik_ms": t_icerik * 1000,
                      "f0_ms": t_f0 * 1000, "sentez_ms": t_sentez * 1000}
        return cikis


class IcerikIndeksi:
    """Eğitim verisinin içerik vektörlerinden k-en yakın komşu karışımı (tınıyı hedefe yaklaştırır)."""

    def __init__(self, vektorler: np.ndarray, k: int = 8):
        import faiss
        self.k = k
        self.vektorler = vektorler.astype(np.float32)
        self.idx = faiss.IndexFlatL2(self.vektorler.shape[1])
        self.idx.add(self.vektorler)

    def karistir(self, ic: np.ndarray, oran: float) -> np.ndarray:
        d, i = self.idx.search(ic.astype(np.float32), self.k)
        w = 1.0 / np.maximum(d, 1e-6) ** 2
        w /= w.sum(1, keepdims=True)
        bulunan = (self.vektorler[i] * w[..., None]).sum(1)
        return oran * bulunan + (1 - oran) * ic
