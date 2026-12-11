"""Sistem sesi yakalama (WASAPI loopback): hoparlöre giden ses 16 kHz mono olarak verilir.

WASAPI hiçbir şey çalmıyorsa hiç veri göndermez. Bölütleyici bunu sessizlik olarak görmeli, yoksa son altyazı bir sonraki
sese kadar beklerdi; bu yüzden veri gelmeyen süre sessizlikle doldurulur. Varsayılan çıkış değişirse (kulaklık takılınca)
akış yeniden açılır.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable

import numpy as np
import soxr

log = logging.getLogger(__name__)
SR = 16000
DOLGU_SN = 0.1


def _pa():
    try:
        import pyaudiowpatch as pa
    except ImportError as e:
        raise RuntimeError("Sistem sesi yakalama yalnızca Windows'ta destekleniyor (pyaudiowpatch gerekli).") from e
    return pa


def cikis_cihazlari() -> list[str]:
    """Yakalanabilecek hoparlörlerin adları."""
    pa = _pa()
    p = pa.PyAudio()
    try:
        return [d["name"].replace(" [Loopback]", "") for d in p.get_loopback_device_info_generator()]
    finally:
        p.terminate()


class SistemSesi:
    """`alici(x16)` ayrı bir iş parçacığından düzenli çağrılır. cihaz boşsa varsayılan hoparlör izlenir."""

    def __init__(self, alici: Callable[[np.ndarray], None], cihaz: str = "", durum: Callable[[str], None] | None = None):
        self.alici = alici
        self.cihaz = cihaz
        self.durum = durum or (lambda m: None)
        self.ad = ""
        self._ham: queue.Queue = queue.Queue()
        self._ust = threading.Event()
        self._isler = [threading.Thread(target=self._yonet, name="altyazi-yakala", daemon=True),
                       threading.Thread(target=self._ilet, name="altyazi-ilet", daemon=True)]

    def baslat(self) -> None:
        for t in self._isler:
            t.start()

    def _bul(self, p) -> dict:
        if not self.cihaz:
            return p.get_default_wasapi_loopback()
        for d in p.get_loopback_device_info_generator():
            if d["name"].replace(" [Loopback]", "") == self.cihaz:
                return d
        raise RuntimeError(f"Çıkış cihazı bulunamadı: {self.cihaz}")

    def _yonet(self) -> None:
        pa = _pa()
        son_hata = ""
        while not self._ust.is_set():
            p = pa.PyAudio()
            akis = None
            try:
                d = self._bul(p)
                sr, kanal = int(d["defaultSampleRate"]), max(1, int(d["maxInputChannels"]))
                yeni = soxr.ResampleStream(sr, SR, 1, dtype="float32")

                def geri(veri, n, z, b):
                    x = np.frombuffer(veri, np.float32).reshape(-1, kanal).mean(1)
                    self._ham.put(yeni.resample_chunk(x))
                    return None, pa.paContinue

                akis = p.open(format=pa.paFloat32, channels=kanal, rate=sr, input=True,
                              input_device_index=d["index"], stream_callback=geri)
                self.ad = d["name"].replace(" [Loopback]", "")
                son_hata = ""
                self.durum(f"Dinleniyor: {self.ad}")
                while not self._ust.wait(2.0) and akis.is_active():
                    if not self.cihaz:          # PyAudio cihaz listesini açılışta alır: değişimi yakalamak için
                        q = pa.PyAudio()
                        try:
                            if q.get_default_wasapi_loopback()["name"] != d["name"]:
                                break
                        finally:
                            q.terminate()
                self._ust.wait(0.5)
            except Exception as e:  # noqa: BLE001 — cihaz çıkarılınca akış düşer: yeniden dene
                m = f"Ses yakalanamadı: {e}"
                if m != son_hata:
                    log.warning(m)
                    self.durum(m)
                    son_hata = m
                self._ust.wait(3.0)
            finally:
                if akis is not None:
                    try:
                        akis.stop_stream()
                        akis.close()
                    except Exception:  # noqa: BLE001
                        pass
                p.terminate()

    def _ilet(self) -> None:
        son = time.perf_counter()
        while not self._ust.is_set():
            try:
                x = self._ham.get(timeout=DOLGU_SN)
            except queue.Empty:
                # veri yok: hiçbir şey çalmıyor, geçen süre kadar sessizlik
                simdi = time.perf_counter()
                self.alici(np.zeros(int((simdi - son) * SR), np.float32))
                son = simdi
                continue
            son = time.perf_counter()
            if len(x):
                self.alici(x)

    def kapat(self) -> None:
        self._ust.set()
        for t in self._isler:
            t.join(3)
