"""Görünür ve görünmez filigran (görüntü + ses).

Görünmez filigran, sabit bir anahtarla üretilen düşük genlikli sözde rastgele desendir;
`goruntu_filigran_var_mi` / `ses_filigran_var_mi` ile korelasyon üzerinden tespit edilir.
Amaç, üretilmiş içeriğin sonradan bu araçla yapıldığının gösterilebilmesidir.
"""
from __future__ import annotations

import cv2
import numpy as np

ANAHTAR = 0x59_44_32_36  # "YD26"
# Desen, karenin boyutundan bağımsız 160x90'lık bir ızgarada tanımlanır (1280x720'de 8x8 px bloklar).
# Blok ortalamaları JPEG/H.264 sıkıştırmasından ve yeniden ölçeklemeden büyük ölçüde sağ çıkar.
IZGARA = (160, 90)
_IZGARA_DESEN = np.random.default_rng(ANAHTAR).choice(np.array([-1, 1], np.int8), size=IZGARA[::-1])
_arti_eksi: dict[tuple[int, int, int], tuple[np.ndarray, np.ndarray]] = {}


def gorunmez_ekle(kare: np.ndarray, guc: int = 2) -> np.ndarray:
    """Tüm kanallara blok düzeyinde ±guc parlaklık deseni ekler (gözle görülmez, ~1 ms)."""
    h, w = kare.shape[:2]
    if (h, w, guc) not in _arti_eksi:
        d = cv2.resize(_IZGARA_DESEN, (w, h), interpolation=cv2.INTER_NEAREST)
        arti = np.repeat(((d > 0) * guc).astype(np.uint8)[..., None], 3, axis=2)
        eksi = np.repeat(((d < 0) * guc).astype(np.uint8)[..., None], 3, axis=2)
        _arti_eksi[(h, w, guc)] = (arti, eksi)
    arti, eksi = _arti_eksi[(h, w, guc)]
    cv2.add(kare, arti, dst=kare)
    cv2.subtract(kare, eksi, dst=kare)
    return kare


def goruntu_filigran_var_mi(kare: np.ndarray) -> float:
    """Korelasyon skoru: ~0 = yok, > 3 = filigran var (yüksek güven)."""
    gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY).astype(np.float32)
    blok = cv2.resize(gri, IZGARA, interpolation=cv2.INTER_AREA)
    yuksek = blok - cv2.blur(blok, (3, 3))
    d = _IZGARA_DESEN.astype(np.float32)
    return float((yuksek * d).sum() / (np.linalg.norm(yuksek) * np.sqrt(d.size) + 1e-6) * np.sqrt(d.size) / 3)


def gorunur_ekle(kare: np.ndarray, metin: str = "AI") -> np.ndarray:
    h, w = kare.shape[:2]
    olcek = max(h / 720, 0.5)
    kalinlik = max(1, int(2 * olcek))
    (tw, th), _ = cv2.getTextSize(metin, cv2.FONT_HERSHEY_SIMPLEX, 0.7 * olcek, kalinlik)
    x, y = w - tw - int(14 * olcek), h - int(14 * olcek)
    bolge = kare[y - th - 8:y + 8, x - 8:x + tw + 8]
    if bolge.size:
        bolge[:] = (bolge * 0.55).astype(np.uint8)
    cv2.putText(kare, metin, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7 * olcek, (255, 255, 255), kalinlik, cv2.LINE_AA)
    return kare


# --- ses ---


# Ses imzası örnek sayısına değil zamana bağlıdır: saniyede SES_CIP_HZ adet ±1 "parça", SES_DONEM parçada bir
# tekrarlanır. Böylece sanal kablonun / uygulamanın yaptığı örnekleme hızı dönüşümünden ve kaydın rastgele
# başlangıç noktasından etkilenmez.
SES_CIP_HZ = 3000
SES_DONEM = 3 * SES_CIP_HZ            # 3 sn
_SES_DESEN = np.random.default_rng(ANAHTAR + 1).choice(np.array([-1.0, 1.0], np.float32), size=SES_DONEM)
_SES_ALT = 4                          # tespitte parça başına örnek (12 kHz)
SES_ESIK = 7.0                        # bu z-skorunun üstü: imza var (imzasız seste ortalama ~4.5, 42 örnekte en yüksek 5.9)


class SesFiligran:
    """Akış halinde sese yayılmış spektrumlu imza ekler (sr: bloğun örnekleme hızı).

    Genlik sessizlikte -60 dBFS'dir; konuşma sırasında sesin `bagil` katına (~-36 dB) çıkar ve konuşma
    tarafından maskelenir. Böylece yüksek sesli konuşmada da tespit edilebilir kalır.
    """

    def __init__(self, sr: int, genlik: float = 0.001, bagil: float = 0.016):
        self.sr = sr
        self.genlik = genlik
        self.bagil = bagil
        self.konum = 0
        self._tur = sr * SES_DONEM // SES_CIP_HZ   # bir dönemin örnek sayısı (tam sayı: 3 * sr)

    def __call__(self, blok: np.ndarray) -> np.ndarray:
        cip = ((self.konum + np.arange(len(blok))) * SES_CIP_HZ // self.sr) % SES_DONEM
        self.konum = (self.konum + len(blok)) % self._tur
        g = max(self.genlik, self.bagil * float(np.sqrt(np.mean(np.square(blok))))) if len(blok) else 0.0
        return blok + _SES_DESEN[cip] * g


def _beyazlat(x: np.ndarray, yumusatma: int) -> np.ndarray:
    """Konuşmanın güçlü harmonikleri imzayı bastırmasın diye genlik spektrumunu düzleştirir."""
    f = np.fft.rfft(x)
    g = np.abs(f)
    if yumusatma > 1:
        g = np.convolve(g, np.ones(yumusatma) / yumusatma, mode="same")
    return np.fft.irfft(f / (g + 1e-9), len(x))


def ses_filigran_var_mi(ses: np.ndarray, sr: int = 48000) -> float:
    """İmzanın z-skoru (SES_ESIK üstü: var). Herhangi bir hız, başlangıç noktası ve kısa kopmalar tolere edilir.

    Kayıt 12 kHz'e çevrilir, 1 sn'lik pencerelere bölünür; her pencerede tüm dönem kaymaları için korelasyon
    FFT ile tek seferde hesaplanır. Pencereler kayma hizasıyla toplanır (sürekli kayıtta kazanç büyür),
    ayrıca tek tek de bakılır (araya kopma girmişse). Yalnızca ilk 30 sn incelenir: daha uzun kayıtta
    denenen kayma sayısı arttıkça imzasız seste de rastlantısal yüksek skor çıkma olasılığı büyür.
    """
    import soxr

    x = soxr.resample(np.asarray(ses[:sr * 30], np.float32), sr, SES_CIP_HZ * _SES_ALT).astype(np.float64)
    pencere = SES_CIP_HZ * _SES_ALT
    if len(x) < pencere // 2:
        return 0.0
    L = 1 << int(np.ceil(np.log2(SES_DONEM + SES_CIP_HZ)))
    desen_f = np.fft.rfft(np.concatenate([_SES_DESEN, _SES_DESEN[:SES_CIP_HZ]]), L)

    def _z(c):
        return float((c.max() - c.mean()) / (c.std() + 1e-12))

    en_iyi = 0.0
    for faz in range(_SES_ALT):
        toplam = np.zeros(SES_DONEM)
        for b in range(faz, len(x) - _SES_ALT, pencere):
            seg = x[b:b + pencere]
            seg = seg[:len(seg) // _SES_ALT * _SES_ALT]
            if len(seg) < pencere // 2:
                break
            cipler = _beyazlat(seg - seg.mean(), 5).reshape(-1, _SES_ALT).sum(1)
            # c[k] = Σ_i cip[i] * desen[(i + k) % DONEM]
            c = np.fft.irfft(desen_f * np.conj(np.fft.rfft(cipler, L)), L)[:SES_DONEM]
            c /= np.linalg.norm(cipler) + 1e-12
            en_iyi = max(en_iyi, _z(c))
            toplam += np.roll(c, -((b - faz) // _SES_ALT) % SES_DONEM)
        en_iyi = max(en_iyi, _z(toplam))
    return en_iyi


# --- dosya doğrulama ---
GORUNTU_ESIK = 3.0
RESIM_UZANTILARI = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
SES_UZANTILARI = {".wav", ".flac", ".ogg", ".mp3", ".m4a", ".aac", ".opus", ".wma"}


def _ses_oku(yol: str, sn: int = 30) -> tuple[np.ndarray, int] | None:
    try:
        import soundfile as sf
        x, sr = sf.read(yol, dtype="float32", always_2d=True, frames=sn * 192000)
        return x.mean(1)[: sn * sr], sr
    except Exception:  # noqa: BLE001 — sıkıştırılmış biçimler / videolar: ffmpeg
        import subprocess
        try:
            cikti = subprocess.run(["ffmpeg", "-v", "error", "-t", str(sn), "-i", yol, "-vn", "-ac", "1", "-ar", "48000",
                                    "-f", "f32le", "-"], capture_output=True, timeout=120,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        x = np.frombuffer(cikti, np.float32)
        return (x.copy(), 48000) if len(x) > 4800 else None


def dosyayi_incele(yol: str) -> dict:
    """Bir resim/video/ses dosyasında bu uygulamanın görünmez imzasını arar."""
    from pathlib import Path
    uz = Path(yol).suffix.lower()
    sonuc = {"goruntu": None, "ses": None, "kare": 0}
    if uz in RESIM_UZANTILARI:
        img = cv2.imdecode(np.fromfile(yol, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Resim okunamadı.")
        sonuc["goruntu"], sonuc["kare"] = goruntu_filigran_var_mi(img), 1
    elif uz not in SES_UZANTILARI:
        cap = cv2.VideoCapture(yol, cv2.CAP_FFMPEG)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        skorlar = []
        for i in np.linspace(0, max(n - 1, 0), num=min(40, max(n, 1))).astype(int):
            if n:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, kare = cap.read()
            if ok:
                skorlar.append(goruntu_filigran_var_mi(kare))
        cap.release()
        if skorlar:
            sonuc["goruntu"], sonuc["kare"] = float(np.median(skorlar)), len(skorlar)
    ses = _ses_oku(yol)
    if ses is not None:
        sonuc["ses"] = ses_filigran_var_mi(*ses)
    if sonuc["goruntu"] is None and sonuc["ses"] is None:
        raise ValueError("Dosyada incelenecek görüntü ya da ses bulunamadı.")
    sonuc["goruntu_var"] = sonuc["goruntu"] is not None and sonuc["goruntu"] > GORUNTU_ESIK
    sonuc["ses_var"] = sonuc["ses"] is not None and sonuc["ses"] > SES_ESIK
    return sonuc
