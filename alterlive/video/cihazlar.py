"""Kamera girişi ve sanal kamera çıkışı."""
from __future__ import annotations

import logging
import sys
import time
from dataclasses import dataclass

import cv2
import numpy as np

log = logging.getLogger(__name__)

SANAL_KAMERA_ADI = "AlterLive Camera"
_SANAL_ADLAR = (SANAL_KAMERA_ADI.lower(), "yuz degistir kamera", "unity video capture", "obs virtual")
_ARKA_UC = cv2.CAP_MSMF if sys.platform == "win32" else cv2.CAP_ANY


@dataclass
class Kamera:
    indeks: int
    ad: str


def kameralar() -> list[Kamera]:
    """Sistemdeki kameralar (kendi sanal kameramız hariç — döngü olmasın)."""
    try:
        from cv2_enumerate_cameras import enumerate_cameras
        liste = [Kamera(c.index, c.name) for c in enumerate_cameras(_ARKA_UC)]
    except Exception:  # noqa: BLE001 — listeleme yoksa ilk 4 indeksi dene
        liste = [Kamera(i, f"Kamera {i}") for i in range(4)
                 if cv2.VideoCapture(i, _ARKA_UC).isOpened()]
    return [k for k in liste if not any(s in k.ad.lower() for s in _SANAL_ADLAR)]


_EN_BUYUK = (1080, 1920, 3)
_YUVA = 3  # üçlü tampon: okuyucu yazılmakta olan yuvayı asla okumaz


def _kamera_sureci(indeks, genislik, yukseklik, fps, shm_ad, sayac, zaman, dur, bilgi):
    """Ayrı süreç: kamerayı okur, kareleri paylaşımlı belleğe yazar.

    Kamera okuma aynı süreçte DirectML çıkarımıyla eşzamanlı çalışınca bazı sürücülerde
    erişim ihlali (çökme) oluşuyor; ayrı süreç bunu tamamen yalıtır ve GIL'i de rahatlatır.
    """
    from multiprocessing import shared_memory
    cap = cv2.VideoCapture(indeks, _ARKA_UC)
    if not cap.isOpened():
        bilgi.put(None)
        return
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, genislik)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, yukseklik)
    cap.set(cv2.CAP_PROP_FPS, fps)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    w = min(int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), _EN_BUYUK[1])
    h = min(int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)), _EN_BUYUK[0])
    bilgi.put((w, h, cap.get(cv2.CAP_PROP_FPS) or fps))
    import multiprocessing as mp
    ebeveyn = mp.parent_process()
    shm = shared_memory.SharedMemory(name=shm_ad)
    tampon = np.ndarray((_YUVA, h, w, 3), np.uint8, buffer=shm.buf)
    try:
        while not dur.is_set() and (ebeveyn is None or ebeveyn.is_alive()):  # ebeveyn çökerse kamerayı bırak
            ok, kare = cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            if kare.shape[:2] != (h, w):
                kare = cv2.resize(kare, (w, h))
            yuva = (sayac.value + 1) % _YUVA
            tampon[yuva] = kare
            zaman.value = time.perf_counter()   # QPC: süreçler arası karşılaştırılabilir
            sayac.value += 1
    finally:
        cap.release()
        del tampon
        shm.close()


class Yakalayici:
    """Kamerayı ayrı süreçte okur; her zaman en son kareyi verir (birikme yok)."""

    def __init__(self, indeks: int = 0, genislik: int = 1280, yukseklik: int = 720, fps: int = 30):
        import multiprocessing as mp
        from multiprocessing import shared_memory
        ctx = mp.get_context("spawn")
        self._shm = shared_memory.SharedMemory(create=True, size=_YUVA * int(np.prod(_EN_BUYUK)))
        self._sayac = ctx.Value("q", 0, lock=False)
        self._zaman = ctx.Value("d", 0.0, lock=False)
        self._dur = ctx.Event()
        bilgi = ctx.Queue()
        self._surec = ctx.Process(target=_kamera_sureci, name="kamera", daemon=True,
                                  args=(indeks, genislik, yukseklik, fps, self._shm.name,
                                        self._sayac, self._zaman, self._dur, bilgi))
        self._surec.start()
        sonuc = bilgi.get(timeout=20)
        if sonuc is None:
            self._shm.close()
            self._shm.unlink()
            raise RuntimeError(f"Kamera açılamadı (no {indeks}). Takılı olduğundan ve başka bir uygulamanın kullanmadığından emin ol.")
        self.genislik, self.yukseklik, self.fps = sonuc
        self._tampon = np.ndarray((_YUVA, self.yukseklik, self.genislik, 3), np.uint8, buffer=self._shm.buf)

    def yeni_kare(self, son_sayac: int, zaman_asimi: float = 1.0) -> tuple[int, float, np.ndarray | None]:
        """`son_sayac`tan daha yeni bir kare gelene kadar bekler → (sayaç, yakalama zamanı, kare kopyası)."""
        bitis = time.perf_counter() + zaman_asimi
        while self._sayac.value == son_sayac:
            if time.perf_counter() > bitis or not self._surec.is_alive():
                return son_sayac, 0.0, None
            time.sleep(0.002)
        n = self._sayac.value
        return n, self._zaman.value, self._tampon[n % _YUVA].copy()

    def kapat(self) -> None:
        self._dur.set()
        self._surec.join(timeout=3)
        if self._surec.is_alive():
            self._surec.terminate()
        del self._tampon
        self._shm.close()
        self._shm.unlink()


class SanalKamera:
    """Kareleri sistem geneli sanal kameraya gönderir (Zoom, Discord, Teams, Meet, OBS...)."""

    def __init__(self, genislik: int, yukseklik: int, fps: float):
        import pyvirtualcam
        self.cam = None
        hatalar = []
        for arka_uc, cihaz in (("unitycapture", SANAL_KAMERA_ADI), ("unitycapture", None), ("obs", None)):
            try:
                self.cam = pyvirtualcam.Camera(genislik, yukseklik, fps, backend=arka_uc, device=cihaz,
                                               fmt=pyvirtualcam.PixelFormat.BGR, print_fps=False)
                break
            except Exception as e:  # noqa: BLE001
                hatalar.append(f"{arka_uc}/{cihaz}: {e}")
        if self.cam is None:
            raise RuntimeError("Sanal kamera bulunamadı. 'kurulum/sanal_kamera_kur.bat' dosyasını çalıştırın.\n"
                               + "\n".join(hatalar))
        self.ad = self.cam.device
        log.info("Sanal kamera: %s", self.ad)

    def gonder(self, kare: np.ndarray) -> None:
        if kare.shape[1] != self.cam.width or kare.shape[0] != self.cam.height:
            kare = cv2.resize(kare, (self.cam.width, self.cam.height))
        self.cam.send(kare)

    def kapat(self) -> None:
        if self.cam is not None:
            self.cam.close()
