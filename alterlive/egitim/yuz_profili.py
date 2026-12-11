"""Yüz Profili oluşturucu ('Anında' kademe — eğitim gerektirmez).

Resim ve videolardaki tüm yüzleri bulur, kişilere göre kümeler, kalitesiz örnekleri eler ve
hedef kişinin kaliteyle ağırlıklandırılmış ortalama kimlik vektörünü çıkarır.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from ..core import profiller
from ..video.geometri import hizala
from ..video.kimlik import KimlikCikarici, normalize
from ..video.tespit import YuzTespit

log = logging.getLogger(__name__)

RESIM_UZANTI = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_UZANTI = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv"}

Ilerleme = Callable[[float, str], None]   # (0..1, mesaj)


@dataclass
class YuzOrnek:
    kaynak: str
    zaman: float                 # video içindeki saniye (resimde 0)
    kimlik: np.ndarray           # ham 512-d
    kalite: float                # 0..1
    boyut: float
    netlik: float
    yaw: float                   # yaklaşık baş dönüşü (derece)
    kirpinti: np.ndarray = field(repr=False)   # 256x256 hizalı yüz (galeri için)


@dataclass
class Kume:
    ornekler: list[YuzOrnek]
    merkez: np.ndarray           # normalize ortalama

    @property
    def sayi(self) -> int:
        return len(self.ornekler)

    def kapaklar(self, n: int = 6) -> list[np.ndarray]:
        return [o.kirpinti for o in sorted(self.ornekler, key=lambda o: -o.kalite)[:n]]


def _yaw_tahmini(n: np.ndarray) -> float:
    """5 noktadan kaba yaw: burnun göz ortasına göre yatay kayması / göz arası mesafe."""
    goz_orta = (n[0] + n[1]) / 2
    goz_arasi = np.linalg.norm(n[1] - n[0]) + 1e-6
    return float(np.degrees(np.arcsin(np.clip((n[2, 0] - goz_orta[0]) / goz_arasi * 1.2, -1, 1))))


def _kareler(yol: Path, fps_ornek: float, en_fazla: int):
    """Dosyadan (zaman, kare) üretir. Videolarda ~fps_ornek hızında örnekler."""
    if yol.suffix.lower() in RESIM_UZANTI:
        try:
            veri = np.fromfile(str(yol), np.uint8)              # Türkçe yol desteği
            kare = cv2.imdecode(veri, cv2.IMREAD_COLOR) if veri.size else None
        except (OSError, cv2.error) as e:                       # okunamayan dosya diğerlerini engellemesin
            log.warning("%s okunamadı: %s", yol, e)
            return
        if kare is not None:
            yield 0.0, kare
        return
    cap = cv2.VideoCapture(str(yol), cv2.CAP_FFMPEG)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    toplam = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    adim = max(1, int(round(fps / fps_ornek)))
    if toplam and toplam / adim > en_fazla:
        adim = max(1, toplam // en_fazla)
    i = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % adim == 0:
            ok, kare = cap.retrieve()
            if ok:
                yield i / fps, kare
        i += 1
    cap.release()


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    kesisim = max(0, x1 - x0) * max(0, y1 - y0)
    alan = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - kesisim
    return kesisim / (alan + 1e-6)


class YuzToplayici:
    """Çok ölçekli tespit: 320 girdi yakın çekim büyük yüzleri, 640 girdi uzak/küçük yüzleri yakalar."""

    def __init__(self, saglayici: str | None = None):
        self.tespitler = [YuzTespit(320, esik=0.55, saglayici=saglayici),
                          YuzTespit(640, esik=0.55, saglayici=saglayici)]
        self.kimlik = KimlikCikarici(saglayici)

    def tespit(self, kare: np.ndarray):
        hepsi = [y for t in self.tespitler for y in t(kare)]
        hepsi.sort(key=lambda y: -y.skor)
        secilen = []
        for y in hepsi:
            if all(_iou(y.kutu, s.kutu) < 0.4 for s in secilen):
                secilen.append(y)
        return secilen

    def topla(self, dosyalar: list[Path], ilerleme: Ilerleme | None = None, fps_ornek: float = 3.0,
              video_basina: int = 400, iptal: Callable[[], bool] | None = None) -> list[YuzOrnek]:
        ornekler: list[YuzOrnek] = []
        for di, yol in enumerate(dosyalar):
            yol = Path(yol)
            for zaman, kare in _kareler(yol, fps_ornek, video_basina):
                if iptal and iptal():
                    return ornekler
                for y in self.tespit(kare):
                    if y.boyut < 64:
                        continue
                    kim = self.kimlik(kare, y.noktalar)
                    k112, _ = hizala(kare, y.noktalar, "arcface_112", 112)
                    netlik = float(cv2.Laplacian(cv2.cvtColor(k112, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
                    yaw = _yaw_tahmini(y.noktalar)
                    kalite = (min(y.skor / 0.8, 1.0) * min(y.boyut / 220, 1.0) * min(netlik / 120, 1.0)
                              * max(math.cos(math.radians(yaw)), 0.2))
                    kirpinti, _ = hizala(kare, y.noktalar, "ffhq_512", 256)
                    ornekler.append(YuzOrnek(str(yol), zaman, kim, float(kalite), y.boyut, netlik, yaw, kirpinti))
                if ilerleme:
                    ilerleme((di + 0.5) / len(dosyalar), f"{yol.name}: {len(ornekler)} yüz")
            if ilerleme:
                ilerleme((di + 1) / len(dosyalar), f"{yol.name} tamam — toplam {len(ornekler)} yüz")
        return ornekler


def kumele(ornekler: list[YuzOrnek], esik: float = 0.42) -> list[Kume]:
    """Kaliteye göre sıralı açgözlü kümeleme (aynı kişi ArcFace'te genelde cos > 0.45)."""
    kumeler: list[list[YuzOrnek]] = []
    merkezler: list[np.ndarray] = []
    for o in sorted(ornekler, key=lambda o: -o.kalite):
        v = normalize(o.kimlik)
        if merkezler:
            benzerlik = np.array([m @ v for m in merkezler])
            i = int(benzerlik.argmax())
            if benzerlik[i] >= esik:
                kumeler[i].append(o)
                toplam = sum(normalize(x.kimlik) * max(x.kalite, 0.05) for x in kumeler[i])
                merkezler[i] = normalize(toplam)
                continue
        kumeler.append([o])
        merkezler.append(v)
    sonuc = [Kume(k, m) for k, m in zip(kumeler, merkezler)]
    return sorted(sonuc, key=lambda k: -k.sayi)


@dataclass
class ProfilSonucu:
    kimlik: np.ndarray
    guc: float                   # 0..1, üyelerin merkeze ortalama benzerliği
    kullanilan: int
    elenen: int
    uyarilar: list[str]


def kimlik_hesapla(kume: Kume) -> ProfilSonucu:
    uyarilar = []
    v = np.stack([normalize(o.kimlik) for o in kume.ornekler])
    w = np.array([max(o.kalite, 0.02) for o in kume.ornekler])
    merkez = normalize((v * w[:, None]).sum(0))
    benz = v @ merkez
    # aykırı değer atma: merkeze çok uzak olanlar (yanlış eşleşme / çok kötü açı)
    sinir = max(0.35, float(benz.mean() - 2 * benz.std()))
    tut = benz >= sinir
    v, w, benz = v[tut], w[tut], benz[tut]
    merkez = normalize((v * w[:, None]).sum(0))
    ortalama_norm = float(np.mean([np.linalg.norm(o.kimlik) for o, t in zip(kume.ornekler, tut) if t]))
    guc = float((v @ merkez).mean())
    n = int(tut.sum())
    if n < 3:
        uyarilar.append("Çok az yüz örneği var; farklı açılardan daha fazla fotoğraf eklemen benzerliği artırır.")
    yaws = [abs(o.yaw) for o, t in zip(kume.ornekler, tut) if t]
    if yaws and max(yaws) < 12:
        uyarilar.append("Neredeyse tüm görüntüler tam önden; birkaç hafif yan açılı görüntü ekle.")
    if guc < 0.6:
        uyarilar.append("Profil tutarlılığı düşük; bulanık/filtreli görüntüleri çıkarmayı dene.")
    return ProfilSonucu(merkez * ortalama_norm, guc, n, int((~tut).sum()), uyarilar)


def profil_kaydet(ad: str, kume: Kume, riza: profiller.RizaKaydi, dosyalar: list[Path]) -> Path:
    if not riza.gecerli_mi():
        raise ValueError("Rıza ve Sorumluluk Sözleşmesi onaylanmadan profil oluşturulamaz.")
    sonuc = kimlik_hesapla(kume)
    d = profiller.klasor("yuz", ad)
    (d / "galeri").mkdir(parents=True, exist_ok=True)
    np.save(d / "kimlik.npy", sonuc.kimlik.astype(np.float32))
    kapaklar = kume.kapaklar(12)
    for i, k in enumerate(kapaklar):
        cv2.imencode(".jpg", k)[1].tofile(str(d / "galeri" / f"{i:02d}.jpg"))
    if kapaklar:
        cv2.imencode(".jpg", kapaklar[0])[1].tofile(str(d / "kapak.jpg"))
    profiller.meta_yaz(d, {
        "tur": "yuz", "ad": ad, "kademe": "aninda",
        "olusturma": datetime.now().isoformat(timespec="seconds"),
        "guc": round(sonuc.guc, 3), "ornek": sonuc.kullanilan, "elenen": sonuc.elenen,
        "uyarilar": sonuc.uyarilar,
        "kaynaklar": [{"dosya": Path(f).name, "yol": str(Path(f).resolve()), "sha256": profiller.dosya_ozeti(Path(f))}
                      for f in dosyalar],
        "riza": profiller.riza_sozlugu(riza),
    })
    return d
