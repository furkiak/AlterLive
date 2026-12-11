"""Geliştirici testi: altyazı sayfası ve katmanı gerçek pencerede, sanal çıkıştan çalınan sesle.

Geçici ayar dosyası kullanır, gerçek ayarları ve rıza kaydını değiştirmez. Katman görüntüsünü belirtilen klasöre yazar.
ALTERLIVE_AYAR_DOSYASI=gecici.json python tools/altyazi_arayuz_test.py cikti_klasoru ses1.wav ses2.wav
"""
import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CIKIS = "VoiceMeeter Aux Input (VB-Audio VoiceMeeter AUX VAIO)"


def main():
    import numpy as np
    import sounddevice as sd
    import soundfile as sf
    import soxr
    from PySide6.QtWidgets import QApplication
    from alterlive.arayuz import tema
    from alterlive.arayuz.altyazi_sayfa import AltyaziSayfasi
    from alterlive.core.ayarlar import Ayarlar
    from alterlive.ses.motor import cihazlar

    app = QApplication([])
    ay = Ayarlar.yukle()
    ay.altyazi_cihaz = CIKIS
    ay.altyazi_ozgun = True
    ay.altyazi_kaybolma_sn = 8.0
    tema.uygula(app, "koyu", 0.5)
    s = AltyaziSayfasi(ay)
    s.resize(900, 800)
    s.show()
    cikti = Path(sys.argv[1])
    cikti.mkdir(parents=True, exist_ok=True)
    c = next(c for c in cihazlar() if CIKIS.lower() in c.ad.lower() and c.cikis)
    g = int(c.ornek_hizi)

    def bekle(sn, kosul=None):
        t = time.perf_counter()
        while time.perf_counter() - t < sn:
            app.processEvents()
            if kosul and kosul():
                return True
            time.sleep(0.02)
        return False

    t = time.perf_counter()
    s.degistir()
    print("başladı:", bekle(120, s.calisiyor), f"{time.perf_counter() - t:.1f} sn", flush=True)
    bekle(1.5)
    print("katman görünür:", s.katman.isVisible(), "durum:", s.durum.text(), flush=True)
    u = ctypes.windll.user32
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    print("tıklama geçirgen:", bool(u.GetWindowLongPtrW(ctypes.c_void_p(int(s.katman.winId())), -20) & 0x20), flush=True)

    for i, f in enumerate(sys.argv[2:]):
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        y = soxr.resample(x.mean(1), sr, g).astype(np.float32)
        sd.play(y, g, device=c.indeks)
        goruldu = []
        t = time.perf_counter()
        while time.perf_counter() - t < len(y) / g + 2.5:
            app.processEvents()
            d = [a.metin for a in s.katman._satirlar]
            if d and (not goruldu or goruldu[-1] != d[-1]):
                goruldu.append(d[-1])
            time.sleep(0.03)
        sd.stop()
        print(f"\n{Path(f).name}: katmanda {len(goruldu)} güncelleme", flush=True)
        for m in goruldu[:2] + goruldu[-2:]:
            print("   ", m[:100], flush=True)
        print("  sayfa:", s.son.text()[:130], flush=True)
        s.katman.grab().save(str(cikti / f"katman_{i}.png"))
    s.grab().save(str(cikti / "sayfa.png"))

    # ayar değişiklikleri ve hızlı aç/kapa
    s.boyut.setValue(40)
    s.satir.setValue(3)
    s.hedef.setCurrentIndex(s.hedef.findData("en"))
    s._dil_degisti()
    print("\nhedef en:", s.surec is not None, flush=True)
    bekle(0.5)
    s.degistir()
    s.degistir()                     # kapanırken ikinci basış yok sayılmalı
    print("kapanıyor; bitti:", bekle(15, lambda: not s.calisiyor() and s._isci is None), flush=True)
    print("katman gizli:", not s.katman.isVisible(), flush=True)
    s.degistir()
    print("yeniden açıldı:", bekle(60, s.calisiyor), flush=True)
    s.kapanirken()
    print("kapandı", flush=True)


if __name__ == "__main__":
    main()
