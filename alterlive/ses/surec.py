"""Ses motorunu ayrı bir süreçte çalıştırır ve basit komutlarla yönetir."""
from __future__ import annotations

import logging
import multiprocessing as mp
import sys
import threading
import time
from dataclasses import asdict


def oncelik_yukselt() -> None:
    """Ses süreçleri pencere arka plandayken de (kullanıcı Zoom'dayken) yavaşlamasın.

    Windows arka plan süreçlerini güç tasarrufu için verimli çekirdeklere (E-core) atabiliyor; bu, çeviride ifade
    başına saniyeler süren takılmalara yol açabiliyor. Başarısızlık önemsiz: süreç normal öncelikle sürer.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class Kisitlama(ctypes.Structure):       # PROCESS_POWER_THROTTLING_STATE
            _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        surec = k.GetCurrentProcess()
        k.SetPriorityClass(surec, 0x00008000)    # ABOVE_NORMAL_PRIORITY_CLASS
        d = Kisitlama(1, 1, 0)                   # EXECUTION_SPEED denetimi bizde, kısıtlama kapalı
        k.SetProcessInformation(surec, 4, ctypes.byref(d), ctypes.sizeof(d))     # ProcessPowerThrottling
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).debug("öncelik yükseltilemedi", exc_info=True)


def _cocuk(baglanti, sentez_pth: str, ayar_sozluk: dict, giris, cikis, izleme, index_yolu, filigran):
    import numpy as np
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    logging.basicConfig(level=logging.WARNING)
    oncelik_yukselt()
    from .akis import AkisAyar, IcerikIndeksi
    from .disa_aktar import onnx_uret
    from .motor import SesMotoru
    try:
        ayar = AkisAyar(**ayar_sozluk)
        c = ayar.cerceveler()
        onnx = onnx_uret(sentez_pth, c["T"], c["T"] - c["R"])
        index = IcerikIndeksi(np.load(index_yolu)) if index_yolu else None
        motor = SesMotoru(str(onnx), ayar, giris, cikis, izleme, index, filigran)
        motor.baslat()
        baglanti.send(("hazir", None))
    except Exception as e:  # noqa: BLE001
        baglanti.send(("hata", f"{type(e).__name__}: {e}"))
        return
    ebeveyn = mp.parent_process()
    while True:
        if not baglanti.poll(0.5):
            if ebeveyn is not None and not ebeveyn.is_alive():
                break
            continue
        try:
            komut, deger = baglanti.recv()
        except EOFError:
            break
        if komut == "kapat":
            break
        if komut == "aktif":
            motor.aktif = bool(deger)
        elif komut == "ayar":
            motor.ayar_guncelle(**deger)
        elif komut == "durum":
            baglanti.send(("durum", asdict(motor.durum)))
    motor.kapat()


class SesSureci:
    def __init__(self, sentez_pth: str, ayar, giris=None, cikis=None, izleme=None, index_yolu=None,
                 filigran: bool = True, zaman_asimi: float = 120, _hedef=_cocuk, _ek: tuple = ()):
        ctx = mp.get_context("spawn")
        self._baglanti, cocuk_ucu = ctx.Pipe()
        self._kilit = threading.Lock()
        self._surec = ctx.Process(target=_hedef, name="ses-motoru", daemon=True,
                                  args=(cocuk_ucu, str(sentez_pth), asdict(ayar), giris, cikis, izleme,
                                        index_yolu, filigran, *_ek))
        self._surec.start()
        son = time.monotonic() + zaman_asimi
        while not self._baglanti.poll(0.25):
            if not self._surec.is_alive():
                raise RuntimeError("Ses motoru başlarken beklenmedik şekilde kapandı "
                                   f"(çıkış kodu {self._surec.exitcode}). Ses profili bozuk olabilir.")
            if time.monotonic() > son:
                self.kapat()
                raise RuntimeError("Ses motoru başlatılamadı (zaman aşımı).")
        tur, deger = self._baglanti.recv()
        if tur == "hata":
            self._surec.join(2)
            raise RuntimeError(deger)

    def _gonder(self, komut, deger=None):
        with self._kilit:
            if self._surec.is_alive():
                try:
                    self._baglanti.send((komut, deger))
                except OSError:
                    pass

    def aktif(self, acik: bool):
        self._gonder("aktif", acik)

    def ayar(self, **degisiklik):
        self._gonder("ayar", degisiklik)

    def durum(self) -> dict:
        with self._kilit:
            if not self._surec.is_alive():
                return {"calisiyor": False, "hata": "Ses motoru durdu."}
            try:
                self._baglanti.send(("durum", None))
                if self._baglanti.poll(2):
                    return self._baglanti.recv()[1]
            except (EOFError, OSError):
                return {"calisiyor": False, "hata": "Ses motoru durdu."}
        return {}

    def kapat(self):
        self._gonder("kapat")
        self._surec.join(3)
        if self._surec.is_alive():
            self._surec.terminate()
