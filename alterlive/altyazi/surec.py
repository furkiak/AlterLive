"""Altyazıyı ayrı süreçlerde çalıştırır: yüz ve ses motorlarını yavaşlatmasın, kapanırken onları etkilemesin.

Yakalama kendi sürecindedir: Python'da model yüklemek yorumlayıcıyı saniyelerce kilitleyebilir (1.4 sn ölçüldü), aynı
süreçte olsa o sırada gelen ses geri çağrıda bekler ve kelimeler kaybolabilirdi.
"""
from __future__ import annotations

import logging
import multiprocessing as mp
import threading
from collections import deque


def _yakala_cocuk(baglanti, cihaz: str):
    from ..ses.surec import oncelik_yukselt
    oncelik_yukselt()
    from .yakalama import SistemSesi
    kilit = threading.Lock()

    def gonder(tur, deger):
        try:
            with kilit:
                baglanti.send((tur, deger))
        except (OSError, ValueError, EOFError):
            pass                     # karşı taraf kapandı: ana döngü de çıkacak

    ses = SistemSesi(lambda x: gonder("ses", x.tobytes()), cihaz, lambda m: gonder("durum", m))
    ses.baslat()
    ebeveyn = mp.parent_process()
    try:
        while not baglanti.poll(0.5):
            if ebeveyn is not None and not ebeveyn.is_alive():
                break
    except (OSError, EOFError):
        pass
    ses.kapat()


def _cocuk(baglanti, ses_ucu, hedef: str, kaynak: str, muzik: bool):
    import numpy as np
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    logging.basicConfig(level=logging.WARNING)
    from ..ses.surec import oncelik_yukselt
    oncelik_yukselt()
    from .hat import AltyaziHatti
    olaylar: deque = deque(maxlen=256)
    cihaz = {"ad": ""}
    try:
        hat = AltyaziHatti(hedef, kaynak, muzik, olay=olaylar.append)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("altyazı başlatılamadı")
        baglanti.send(("hata", f"{type(e).__name__}: {e}"))
        return

    def oku():
        while True:
            try:
                tur, deger = ses_ucu.recv()
            except (EOFError, OSError):
                return
            if tur == "ses":
                hat.besle(np.frombuffer(deger, np.float32))
            else:
                if deger.startswith("Dinleniyor: "):
                    cihaz["ad"] = deger[12:]
                olaylar.append({"tur": "durum", "metin": deger})

    threading.Thread(target=oku, name="altyazi-oku", daemon=True).start()
    baglanti.send(("hazir", None))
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
        if komut == "ayar":
            hat.ayar(**deger)
        elif komut == "durum":
            liste = []
            while olaylar:
                liste.append(olaylar.popleft())
            baglanti.send(("durum", {"olaylar": liste, **hat.olcum, "cihaz": cihaz["ad"]}))
    ses_ucu.close()
    hat.kapat()


class AltyaziSureci:
    def __init__(self, hedef: str = "tr", kaynak: str = "auto", muzik: bool = False, cihaz: str = "",
                 zaman_asimi: float = 300):
        ctx = mp.get_context("spawn")
        self._baglanti, cocuk_ucu = ctx.Pipe()
        ses_a, ses_b = ctx.Pipe()
        self._kilit = threading.Lock()
        self._surec = ctx.Process(target=_cocuk, name="altyazi", daemon=True,
                                  args=(cocuk_ucu, ses_a, hedef, kaynak, muzik))
        self._yakalayici = ctx.Process(target=_yakala_cocuk, name="altyazi-yakala", daemon=True, args=(ses_b, cihaz))
        self._surec.start()
        self._yakalayici.start()
        # kopyalar burada açık kalırsa yakalama süreci karşı tarafın kapandığını anlayamaz
        cocuk_ucu.close()
        ses_a.close()
        ses_b.close()
        try:
            hazir = self._baglanti.poll(zaman_asimi)
        except (EOFError, OSError):
            hazir = True
        if not hazir:
            self.kapat()
            raise RuntimeError("Altyazı başlatılamadı (zaman aşımı).")
        try:
            tur, deger = self._baglanti.recv()
        except (EOFError, OSError):
            self.kapat()
            raise RuntimeError("Altyazı süreci başlarken kapandı.") from None
        if tur == "hata":
            self.kapat()
            raise RuntimeError(deger)

    def _gonder(self, komut, deger=None):
        with self._kilit:
            if self._surec.is_alive():
                try:
                    self._baglanti.send((komut, deger))
                except OSError:
                    pass

    def ayar(self, **d):
        self._gonder("ayar", d)

    def durum(self) -> dict:
        with self._kilit:
            if not self._surec.is_alive():
                return {"olaylar": [{"tur": "hata", "metin": "Altyazı süreci durdu."}], "bitti": True}
            try:
                self._baglanti.send(("durum", None))
                if self._baglanti.poll(2):
                    return self._baglanti.recv()[1]
            except (EOFError, OSError):
                return {"olaylar": [{"tur": "hata", "metin": "Altyazı süreci durdu."}], "bitti": True}
        return {}

    def kapat(self):
        self._gonder("kapat")
        self._surec.join(5)
        self._yakalayici.join(5)
        for s in (self._surec, self._yakalayici):
            if s.is_alive():
                s.terminate()
