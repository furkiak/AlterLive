"""Geliştirici testi: canlı görüntü motorunu webcam ile N saniye çalıştırıp ölçüm yazar (kare kaydetmez).

python tools/canli_test.py [hedef.jpg] [saniye] [sanal_kamera:0/1]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    import cv2
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    from alterlive.video.isleyici import GoruntuAyar
    from alterlive.video.kimlik import KimlikCikarici
    from alterlive.video.motor import GoruntuMotoru

    hedef = sys.argv[1] if len(sys.argv) > 1 else "test_verisi/yapay_a.jpg"
    saniye = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    sanal = len(sys.argv) > 3 and sys.argv[3] == "1"
    m = GoruntuMotoru(0, 1280, 720, 30, GoruntuAyar(), sanal_kamera=sanal)
    h = cv2.imread(hedef)
    kimlik = KimlikCikarici()(h, m.isleyici.tespit(h)[0].noktalar)
    m.profil_ayarla(kimlik)
    print("kamera", m.yakalayici.genislik, m.yakalayici.yukseklik, m.yakalayici.fps, "| sanal:", m.durum.sanal_kamera or "-")
    for _ in range(saniye):
        time.sleep(1)
        d = m.durum
        print(f"fps={d.fps:.1f} isleme={d.isleme_ms:.1f}ms uctan_uca={d.uctan_uca_ms:.1f}ms "
              f"adimlar={ {k: round(v, 1) for k, v in (d.adimlar or {}).items()} } {d.hata[:60]}")
    m.kapat()


if __name__ == "__main__":
    main()
