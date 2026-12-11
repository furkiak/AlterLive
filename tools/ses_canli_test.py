"""Geliştirici testi: canlı ses motorunu N saniye çalıştırır (mikrofon → sanal mikrofon) ve ölçüm yazar.

python tools/ses_canli_test.py [saniye] [blok_sn]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    from alterlive.ses.akis import AkisAyar
    from alterlive.ses.disa_aktar import onnx_uret
    from alterlive.ses.motor import SesMotoru, cihazlar, sanal_mikrofon_bul

    saniye = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    blok = float(sys.argv[2]) if len(sys.argv) > 2 else 0.12
    ayar = AkisAyar(blok_sn=blok)
    c = ayar.cerceveler()
    onnx = onnx_uret("models/egitim/f0G40k.pth", c["T"], c["T"] - c["R"])
    sanal = sanal_mikrofon_bul()
    giris = next(x for x in cihazlar() if x.giris and "cable" not in x.ad.lower())
    print("giriş:", giris.ad, "| çıkış:", sanal.ad if sanal else "varsayılan")
    m = SesMotoru(str(onnx), ayar, giris.indeks, sanal.indeks if sanal else None)
    m.baslat()
    for _ in range(saniye):
        time.sleep(1)
        d = m.durum
        print(f"giriş {d.giris_db:6.1f} dB | işleme {d.isleme_ms:5.1f} ms (en kötü {d.en_kotu_ms:5.1f}) | "
              f"tahmini gecikme {d.tahmini_gecikme_ms:5.0f} ms | takılma {d.eksik_besleme} {d.hata[:60]}")
    m.kapat()


if __name__ == "__main__":
    main()
