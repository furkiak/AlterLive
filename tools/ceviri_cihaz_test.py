"""Geliştirici testi: çeviri motorunu gerçek süreç ve gerçek ses cihazlarıyla, hoparlörsüz ölçer.

Türkçe wav → CABLE Input → (CABLE Output = "mikrofon") → çeviri motoru → sanal çıkış cihazı → kayıt.
Her dosya tek bir ifade olmalıdır. Ölçülen: Türkçe konuşmanın bitiminden (dosya sonundaki sessizlik hariç)
çıktıda ses başlangıcına kadar geçen süre.

python tools/ceviri_cihaz_test.py "Ses profili adı" cikti.wav girdi1.wav [girdi2.wav ...]
ALTERLIVE_CEVIRMEN=1: çevirmen modunu açar ve Türkçe konuşulurken çıkış düzeyini girişle karşılaştırır.
ALTERLIVE_HEDEF_DIL=ru: hedef dil (varsayılan en).
"""
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CIKIS_ADI = "VoiceMeeter Aux Input"
KAYIT_ADI = "VoiceMeeter Aux Output"


def main():
    import numpy as np
    import sounddevice as sd
    import soundfile as sf
    import soxr
    from alterlive.ceviri.surec import CeviriSureci
    from alterlive.core import filigran, profiller, ses_profilleri
    from alterlive.ses.akis import AkisAyar
    from alterlive.ses.motor import cihazlar

    cs = cihazlar()
    bul = lambda ad, g: next(c for c in cs if ad.lower() in c.ad.lower() and (c.giris if g else c.cikis))
    mik, gonder = bul("CABLE Output", True), bul("CABLE Input", False)
    cikis, kayit = bul(CIKIS_ADI, False), bul(KAYIT_ADI, True)
    meta = next(m for m in profiller.listele("ses") if m["ad"] == sys.argv[1])

    # kayıt: zaman damgalı bloklar
    ksr = int(kayit.ornek_hizi)
    bloklar, t_blok = [], []

    def kayit_cb(veri, n, z, d):
        bloklar.append(veri[:, 0].copy())
        t_blok.append(time.perf_counter())
    akis = sd.InputStream(device=kayit.indeks, samplerate=ksr, channels=1, dtype="float32", callback=kayit_cb)
    akis.start()

    # düzenek sınaması: çıkış → kayıt döngüsü gerçekten ses taşıyor mu?
    t = np.arange(int(0.5 * cikis.ornek_hizi)) / cikis.ornek_hizi
    sd.play(0.1 * np.sin(2 * np.pi * 440 * t).astype(np.float32), int(cikis.ornek_hizi), device=cikis.indeks, blocking=True)
    time.sleep(0.3)
    tepe = float(np.abs(np.concatenate(bloklar)).max()) if bloklar else 0.0
    if tepe < 0.01:
        raise SystemExit(f"{CIKIS_ADI} → {KAYIT_ADI} döngüsü ses taşımıyor (tepe {tepe:.4f}). VoiceMeeter açık mı?")
    print(f"düzenek tamam (döngü tepe {tepe:.3f})", flush=True)
    bloklar.clear()
    t_blok.clear()

    ayar = AkisAyar(blok_sn=0.12, capraz_sn=0.04, baglam_sn=0.8, index_orani=0.5 if meta.get("index") else 0.0)
    idx = ses_profilleri.index_yolu(meta)
    t0 = time.perf_counter()
    motor = CeviriSureci(str(ses_profilleri.model_yolu(meta)), ayar, mik.indeks, cikis.indeks, None,
                         str(idx) if idx else None, hedef_f0=float(meta.get("f0_medyan", 0.0)),
                         cevirmen_modu=bool(os.environ.get("ALTERLIVE_CEVIRMEN")), hedef_dil=os.environ.get("ALTERLIVE_HEDEF_DIL", "en"))
    print(f"motor hazır: {time.perf_counter() - t0:.1f} sn", flush=True)
    time.sleep(1)

    altyazilar = []
    dur = threading.Event()

    def yokla():
        while not dur.is_set():
            d = motor.durum() or {}
            altyazilar.extend(d.get("altyazi", []))
            if d.get("hata"):
                print("HATA:", d["hata"], flush=True)
            son["d"] = d
            time.sleep(0.25)
    son = {}
    threading.Thread(target=yokla, daemon=True).start()

    sonuclar, tr_duzey, giris_duzey = [], [], []
    gsr = int(gonder.ornek_hizi)
    for f in sys.argv[3:]:
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        x = soxr.resample(x.mean(1), sr, gsr).astype(np.float32)
        zarf = np.sqrt(np.convolve(x ** 2, np.ones(gsr // 50) / (gsr // 50), "same"))
        son_sessizlik = (len(x) - np.nonzero(zarf > 0.01)[0][-1]) / gsr
        n = len(bloklar)
        sd.play(x, gsr, device=gonder.indeks, blocking=True)
        bitis = time.perf_counter()
        if len(bloklar) > n:                 # Türkçe çalarken çıkış: normalde ~sessiz, çevirmen modunda kısık Türkçe
            tr_duzey.append(np.sqrt(np.mean(np.concatenate(bloklar[n:]) ** 2)))
            giris_duzey.append(np.sqrt(np.mean(x ** 2)))
        ilk = None
        sinir = bitis + 9
        i = n
        while time.perf_counter() < sinir:
            while i < len(bloklar):
                if t_blok[i] > bitis and ilk is None and np.sqrt(np.mean(bloklar[i] ** 2)) > 0.003:
                    ilk = t_blok[i]
                i += 1
            if ilk is not None and time.perf_counter() > ilk + 7:
                break
            time.sleep(0.02)
        sonuclar.append((ilk - bitis + son_sessizlik) * 1000 if ilk else None)
        print(f"{Path(f).name}: İngilizce, konuşma bitiminden {sonuclar[-1] and round(sonuclar[-1])} ms sonra başladı "
              f"(asr {son.get('d', {}).get('asr_ms', 0):.0f}, mt {son.get('d', {}).get('mt_ms', 0):.0f}, "
              f"tts {son.get('d', {}).get('tts_ms', 0):.0f} ms)", flush=True)
    time.sleep(1)
    d = son.get("d", {})
    dur.set()
    motor.kapat()
    akis.stop()
    akis.close()

    y = np.concatenate(bloklar)
    sf.write(sys.argv[2], y, ksr)
    gecer = [s for s in sonuclar if s is not None]
    for a in altyazilar:
        print(f"  TR: {a['tr']}\n  EN: {a['ceviri']}")
    print(f"\nifade {len(sonuclar)}, çıktı üretilen {len(gecer)} | konuşma bitişinden İngilizce başlangıca: medyan "
          f"{np.median(gecer):.0f} ms, en kötü {np.max(gecer):.0f} ms")
    print(f"Türkçe konuşulurken çıkış düzeyi, girişe göre: {20 * np.log10(np.median(tr_duzey) / np.median(giris_duzey)):.1f} dB")
    print(f"altyazı {len(altyazilar)} | ses filigranı z={filigran.ses_filigran_var_mi(y, ksr):.1f} (eşik {filigran.SES_ESIK:g}) "
          f"| son durum: bekleyen {d.get('bekleyen_sn', 0):.1f} sn, hata: {d.get('hata') or '-'}")


if __name__ == "__main__":
    main()
