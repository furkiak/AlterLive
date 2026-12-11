"""Geliştirici testi: altyazıyı gerçek süreç ve gerçek sistem sesi yakalamayla, hoparlörsüz ölçer.

Ses dosyaları sanal bir çıkışa (VoiceMeeter Aux Input) çalınır, o çıkış loopback ile dinlenir.
python tools/altyazi_test.py [hedef] dosya1.wav[:dil] dosya2.wav ...
"""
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
    from alterlive.altyazi.surec import AltyaziSureci
    from alterlive.altyazi.yakalama import cikis_cihazlari
    from alterlive.core import modeller
    from alterlive.ses.motor import cihazlar

    hedef = sys.argv[1]
    print("yakalanabilir:", len(cikis_cihazlari()), "cihaz", flush=True)
    modeller.toplu_indir(modeller.altyazi_modelleri("auto", hedef))
    cikis = next(c for c in cihazlar() if CIKIS.lower() in c.ad.lower() and c.cikis)
    t0 = time.perf_counter()
    s = AltyaziSureci(hedef, "auto", False, CIKIS)
    print(f"hazır: {time.perf_counter() - t0:.1f} sn", flush=True)
    time.sleep(1.5)
    print(" ", s.durum(), flush=True)
    bosta = s.durum().get("olaylar", [])
    time.sleep(3)
    print("sessizlikte olaylar:", s.durum().get("olaylar", []), bosta, flush=True)
    gsr = int(cikis.ornek_hizi)
    for f in sys.argv[2:]:
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        x = x.mean(1)
        k = np.nonzero(np.abs(x) > 0.005)[0]
        x = x[:k[-1] + int(0.05 * sr)]
        x = soxr.resample(x, sr, gsr).astype(np.float32)
        t = time.perf_counter()
        sd.play(x, gsr, device=cikis.indeks, blocking=True)
        bitis = time.perf_counter()
        kismi, son, son_t = 0, [], None
        while time.perf_counter() - bitis < 8:
            for o in s.durum().get("olaylar", []):
                if o["tur"] == "kismi":
                    kismi += 1
                elif o["tur"] == "son":
                    son.append(o)
                    son_t = time.perf_counter()
                else:
                    print("  olay:", o, flush=True)
            if son_t and time.perf_counter() - son_t > 1.2:
                break
            time.sleep(0.05)
        print(f"\n{Path(f).name}: {len(x) / gsr:.1f} sn, kısmi {kismi}, son altyazı {len(son)}, "
              f"konuşma bitişinden son altyazıya {((son_t or bitis) - bitis) * 1000:.0f} ms", flush=True)
        for o in son:
            print(f"  [{o['dil']}] {o['ozgun'][:80]}\n   → {o['metin'][:95]}", flush=True)
    d = s.durum()
    print("olcum:", {k: (round(v, 1) if isinstance(v, float) else v) for k, v in d.items() if k != "olaylar"}, flush=True)
    s.kapat()


if __name__ == "__main__":
    main()
