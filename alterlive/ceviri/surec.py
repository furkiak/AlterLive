"""Çeviri motorunu ayrı süreçte çalıştırır: Whisper kodlayıcısı görüntü motorunun GPU sırasını bekletmesin."""
from __future__ import annotations

import multiprocessing as mp

from ..ses.surec import SesSureci, oncelik_yukselt


def _cocuk(baglanti, sentez_pth: str, ayar_sozluk: dict, giris, cikis, izleme, index_yolu, filigran, secenekler):
    import logging

    import numpy as np
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    logging.basicConfig(level=logging.WARNING)
    oncelik_yukselt()
    from ..ses.akis import AkisAyar, IcerikIndeksi
    from ..ses.disa_aktar import onnx_uret
    from .motor import CeviriMotoru
    try:
        ayar = AkisAyar(**ayar_sozluk)
        c = ayar.cerceveler()
        onnx = onnx_uret(sentez_pth, c["T"], c["T"] - c["R"])
        index = IcerikIndeksi(np.load(index_yolu)) if index_yolu else None
        motor = CeviriMotoru(str(onnx), ayar, giris, cikis, izleme, index, filigran, **secenekler)
        motor.baslat()
        baglanti.send(("hazir", None))
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("çeviri motoru başlatılamadı")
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
            baglanti.send(("durum", motor.durum_al()))
    motor.kapat()


class CeviriSureci(SesSureci):
    """SesSureci ile aynı arayüz; `durum()` ayrıca yeni altyazıları ("altyazi") döndürür."""

    def __init__(self, sentez_pth: str, ayar, giris=None, cikis=None, izleme=None, index_yolu=None,
                 filigran: bool = True, zaman_asimi: float = 300, **secenekler):
        """secenekler: CeviriMotoru'nun hedef_f0, ton_gucu, cevirmen_modu, sozluk, hedef_dil parametreleri."""
        super().__init__(sentez_pth, ayar, giris, cikis, izleme, index_yolu, filigran, zaman_asimi,
                         _hedef=_cocuk, _ek=(secenekler,))
