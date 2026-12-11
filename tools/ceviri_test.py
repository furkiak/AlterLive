"""Geliştirici testi: Türkçe wav dosyalarını çeviri hattından gerçek zaman hızında geçirir, süreleri ölçer.

python tools/ceviri_test.py "Ses profili adı" cikti.wav girdi1.wav [girdi2.wav ...]
ALTERLIVE_HEDEF_DIL=ru: hedef dil (varsayılan en). ALTERLIVE_TTS_CPU=1: seslendirme CPU'da (karşılaştırma için).
Dosyalar arasına 1 sn sessizlik konur (konuşmacının ara vermesi gibi). Çıktı 40 kHz wav'dır.
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    import numpy as np
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    import soundfile as sf
    import soxr
    from alterlive.ceviri.hat import CeviriHatti
    from alterlive.core import filigran, profiller, ses_profilleri
    from alterlive.ses.akis import CIKIS_SR, SR16, AkisAyar, IcerikIndeksi
    from alterlive.ses.disa_aktar import onnx_uret

    meta = next(m for m in profiller.listele("ses") if m["ad"] == sys.argv[1])
    cikti_yol, girdiler = sys.argv[2], sys.argv[3:]
    ayar = AkisAyar(blok_sn=0.12, capraz_sn=0.04, baglam_sn=0.8, index_orani=0.5 if meta.get("index") else 0.0)
    c = ayar.cerceveler()
    onnx = onnx_uret(str(ses_profilleri.model_yolu(meta)), c["T"], c["T"] - c["R"])
    idx = ses_profilleri.index_yolu(meta)
    uretilen = []
    t0 = time.perf_counter()
    hat = CeviriHatti(str(onnx), ayar, IcerikIndeksi(np.load(idx)) if idx else None, meta.get("f0_medyan", 0.0),
                      uretilen.append, hedef_dil=os.environ.get("ALTERLIVE_HEDEF_DIL", "en"))
    print(f"yükleme {time.perf_counter() - t0:.1f} sn | oto ton {hat.oto_ton:+.0f}", flush=True)
    gecikmeler = []
    for f in girdiler:
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        x = np.concatenate([soxr.resample(x.mean(1), sr, SR16).astype(np.float32), np.zeros(SR16, np.float32)])
        onceki = hat.olcum.gecikme_ms
        for i in range(0, len(x), 480):                          # 30 ms'lik mikrofon blokları, gerçek zaman hızında
            hat.besle(x[i:i + 480])
            time.sleep(0.03)
        bas = time.perf_counter()
        while (hat.bekleyen_sn() > 0 or hat.olcum.gecikme_ms == onceki) and time.perf_counter() - bas < 10:
            time.sleep(0.02)
        o = hat.olcum
        if o.gecikme_ms != onceki:
            gecikmeler.append(o.gecikme_ms)
        a = hat.altyazilar.popleft() if hat.altyazilar else {"tr": "", "ceviri": ""}
        print(f"[ilk ses {o.gecikme_ms:5.0f} ms | asr {o.asr_ms:4.0f} mt {o.mt_ms:4.0f} tts {o.tts_ms:4.0f}] "
              f"{a['tr']} => {a['ceviri']}", flush=True)
    time.sleep(0.5)
    hat.kapat()
    y = np.concatenate(uretilen)
    isaretci = filigran.SesFiligran(CIKIS_SR)
    y = isaretci(y)
    sf.write(cikti_yol, np.clip(y, -1, 1), CIKIS_SR)
    print(f"\nifade {len(gecikmeler)} | ilk ses gecikmesi medyan {np.median(gecikmeler):.0f} ms, en kötü {np.max(gecikmeler):.0f} ms "
          f"| çıktı {len(y) / CIKIS_SR:.1f} sn | hata: {hat.olcum.hata or '-'}")


if __name__ == "__main__":
    main()
