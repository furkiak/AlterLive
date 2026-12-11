"""Ses özellikleri: ContentVec içerik vektörleri, RMVPE perde (F0) ve yardımcı dönüşümler.

Hepsi 16 kHz mono float32 girdi alır. Çerçeve hızları:
  ContentVec → 50 Hz (320 örnek), RMVPE → 100 Hz (160 örnek).
"""
from __future__ import annotations

import numpy as np

from ..core import modeller
from ..runtime.onnx import Model

ORNEK_HIZI = 16000


# ---------------------------------------------------------------- mel spektrogram (RMVPE girdisi)
def _hz_mel(f):
    return 2595.0 * np.log10(1.0 + np.asarray(f, np.float64) / 700.0)


def _mel_hz(m):
    return 700.0 * (10.0 ** (np.asarray(m, np.float64) / 2595.0) - 1.0)


def mel_filtre(sr: int, n_fft: int, n_mel: int, fmin: float, fmax: float) -> np.ndarray:
    """HTK ölçekli, Slaney normalizasyonlu üçgen mel filtreleri (n_mel x (n_fft/2+1))."""
    fftf = np.linspace(0, sr / 2, n_fft // 2 + 1)
    melf = _mel_hz(np.linspace(_hz_mel(fmin), _hz_mel(fmax), n_mel + 2))
    fark = np.diff(melf)
    rampa = melf[:, None] - fftf[None, :]
    alt = -rampa[:-2] / fark[:-1, None]
    ust = rampa[2:] / fark[1:, None]
    w = np.maximum(0, np.minimum(alt, ust))
    w *= (2.0 / (melf[2:n_mel + 2] - melf[:n_mel]))[:, None]
    return w.astype(np.float32)


class MelSpektrogram:
    def __init__(self, sr=16000, n_fft=1024, hop=160, n_mel=128, fmin=30.0, fmax=8000.0):
        self.n_fft, self.hop = n_fft, hop
        self.pencere = np.hanning(n_fft + 1)[:-1].astype(np.float32)   # periyodik Hann
        self.filtre = mel_filtre(sr, n_fft, n_mel, fmin, fmax)

    def __call__(self, ses: np.ndarray) -> np.ndarray:
        p = self.n_fft // 2
        x = np.pad(ses.astype(np.float32), (p, p), mode="reflect")
        n = 1 + (len(x) - self.n_fft) // self.hop
        cerceve = np.lib.stride_tricks.as_strided(
            x, shape=(n, self.n_fft), strides=(x.strides[0] * self.hop, x.strides[0]))
        genlik = np.abs(np.fft.rfft(cerceve * self.pencere, axis=1)).astype(np.float32)
        return np.log(np.maximum(self.filtre @ genlik.T, 1e-5))          # (n_mel, T)


# ---------------------------------------------------------------- RMVPE
class Rmvpe:
    """Gürültüye dayanıklı perde çıkarıcı. Çıktı: Hz cinsinden F0 (sessiz = 0), 100 Hz."""

    _CENT = (20 * np.arange(360) + 1997.3794084376191).astype(np.float32)
    _CENT_PAD = np.pad(_CENT, (4, 4))

    def __init__(self, saglayici: str | None = None, esik: float = 0.03, is_parcacigi: int = 0):
        self.model = Model(modeller.yol("rmvpe.onnx"), saglayici, is_parcacigi=is_parcacigi)
        self.mel = MelSpektrogram()
        self.esik = esik

    def __call__(self, ses16k: np.ndarray) -> np.ndarray:
        mel = self.mel(ses16k)
        n = mel.shape[1]
        dolgu = 32 * ((n - 1) // 32 + 1) - n
        mel = np.pad(mel, ((0, 0), (0, dolgu)))[None]
        tuz = np.asarray(self.model(mel)[0], np.float32)[0, :n]         # (T, 360)
        return self._coz(tuz)

    def _coz(self, tuz: np.ndarray) -> np.ndarray:
        merkez = np.argmax(tuz, axis=1)
        tuz_p = np.pad(tuz, ((0, 0), (4, 4)))
        idx = merkez[:, None] + np.arange(9)[None, :]
        agirlik = np.take_along_axis(tuz_p, idx, axis=1)
        cent = (agirlik * self._CENT_PAD[idx]).sum(1) / (agirlik.sum(1) + 1e-9)
        cent[tuz.max(1) <= self.esik] = 0
        f0 = 10 * 2 ** (cent / 1200)
        f0[f0 == 10] = 0
        return f0.astype(np.float32)


# ---------------------------------------------------------------- ContentVec
class ContentVec:
    """Konuşmacıdan bağımsız içerik özellikleri (T x 768, 50 Hz)."""

    def __init__(self, saglayici: str | None = None):
        self.model = Model(modeller.yol("vec-768-layer-12.onnx"), saglayici)

    def __call__(self, ses16k: np.ndarray) -> np.ndarray:
        x = ses16k.astype(np.float32)[None, None]
        return np.asarray(self.model(x)[0], np.float32)[0]


# ---------------------------------------------------------------- F0 yardımcıları
F0_MIN, F0_MAX = 50.0, 1100.0
_MEL_MIN = 1127 * np.log(1 + F0_MIN / 700)
_MEL_MAX = 1127 * np.log(1 + F0_MAX / 700)


def f0_kaba(f0: np.ndarray) -> np.ndarray:
    """F0 (Hz) → 1..255 arası mel ölçekli tamsayı (RVC üreticisinin perde gömme girdisi)."""
    mel = 1127 * np.log(1 + f0 / 700)
    pozitif = mel > 0
    mel[pozitif] = (mel[pozitif] - _MEL_MIN) * 254 / (_MEL_MAX - _MEL_MIN) + 1
    return np.clip(np.rint(mel), 1, 255).astype(np.int64)


def f0_kaydir(f0: np.ndarray, yarim_ton: float) -> np.ndarray:
    return f0 * (2 ** (yarim_ton / 12))


def f0_istatistik(f0: np.ndarray) -> dict:
    sesli = f0[f0 > 0]
    if len(sesli) < 10:
        return {"medyan": 0.0, "p5": 0.0, "p95": 0.0, "sesli_oran": 0.0}
    return {"medyan": float(np.median(sesli)), "p5": float(np.percentile(sesli, 5)),
            "p95": float(np.percentile(sesli, 95)), "sesli_oran": float(len(sesli) / len(f0))}


def otomatik_kaydirma(kaynak_medyan: float, hedef_medyan: float) -> float:
    """Kullanıcının perde medyanını hedefin medyanına taşıyan yarım ton sayısı."""
    if kaynak_medyan <= 0 or hedef_medyan <= 0:
        return 0.0
    return float(np.round(12 * np.log2(hedef_medyan / kaynak_medyan)))
