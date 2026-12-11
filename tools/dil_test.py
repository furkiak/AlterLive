"""Geliştirici testi: Türkçe konuşma → hedef dil → seçili ses. Çıktı Whisper'a geri okutulup anlaşılırlık ölçülür.

python tools/dil_test.py "Ses profili adı" klasor_turkce_wav en ru de ar
"""
import difflib
import glob
import re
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
    from alterlive.core import modeller, profiller, ses_profilleri
    from alterlive.ses.akis import CIKIS_SR, SR16, AkisAyar, IcerikIndeksi
    from alterlive.ses.disa_aktar import onnx_uret

    meta = next(m for m in profiller.listele("ses") if m["ad"] == sys.argv[1])
    dosyalar = sorted(glob.glob(str(Path(sys.argv[2]) / "*.wav")))[1:6]
    idx = ses_profilleri.index_yolu(meta)
    index = IcerikIndeksi(np.load(idx)) if idx else None
    cikti = Path("test_verisi/ceviri")
    cikti.mkdir(parents=True, exist_ok=True)
    temiz = lambda t: re.sub(r"\W", "", t.lower())      # noqa: E731
    for dil in sys.argv[3:]:
        modeller.toplu_indir(modeller.ceviri_modelleri(dil))
        ayar = AkisAyar(blok_sn=0.12, capraz_sn=0.04, baglam_sn=0.8, index_orani=0.5 if meta.get("index") else 0.0)
        c = ayar.cerceveler()
        onnx = onnx_uret(str(ses_profilleri.model_yolu(meta)), c["T"], c["T"] - c["R"])
        uretilen = []
        t0 = time.perf_counter()
        hat = CeviriHatti(str(onnx), ayar, index, meta.get("f0_medyan", 0.0), uretilen.append, hedef_dil=dil)
        print(f"--- {dil}: yükleme {time.perf_counter() - t0:.1f} sn, otomatik ton {hat.oto_ton:+.0f}", flush=True)
        benzer, gecikme, hepsi = [], [], []
        for f in dosyalar:
            x, sr = sf.read(f, dtype="float32", always_2d=True)
            x = soxr.resample(x.mean(1), sr, SR16).astype(np.float32)
            uretilen.clear()
            hat.altyazilar.clear()
            k = np.nonzero(np.abs(x) > 0.01)[0][-1] + 1600
            x = np.concatenate([x[:k], np.zeros(SR16, np.float32)])
            for i in range(0, len(x), 480):                          # gerçek zaman hızında
                hat.besle(x[i:i + 480])
                time.sleep(0.03)
            bas = time.perf_counter()
            son, son_t = 0, bas
            while time.perf_counter() - bas < 20:                    # çıktı 1.5 sn durunca ifadeler bitmiştir
                if len(uretilen) != son:
                    son, son_t = len(uretilen), time.perf_counter()
                if son and time.perf_counter() - son_t > 1.5:
                    break
                time.sleep(0.05)
            metin = " ".join(a["ceviri"] for a in hat.altyazilar)
            y = np.concatenate(uretilen) if uretilen else np.zeros(1, np.float32)
            hepsi.append(y)
            geri = hat.whisper(soxr.resample(y, CIKIS_SR, SR16).astype(np.float32), dil=dil)
            b = difflib.SequenceMatcher(None, temiz(metin), temiz(geri)).ratio()
            benzer.append(b)
            gecikme.append(hat.olcum.gecikme_ms)
            print(f"  [{hat.olcum.gecikme_ms:5.0f} ms, mt {hat.olcum.mt_ms:3.0f}, tts {hat.olcum.tts_ms:4.0f}, anlaşılırlık {b:.2f}] {metin[:88]}", flush=True)
        hat.kapat()
        sf.write(cikti / f"cikti_{dil}.wav", np.concatenate(hepsi), CIKIS_SR)
        print(f"  {dil}: anlaşılırlık ort {np.mean(benzer):.2f}, gecikme medyan {np.median(gecikme):.0f} ms, hata: {hat.olcum.hata or '-'}", flush=True)


if __name__ == "__main__":
    main()
