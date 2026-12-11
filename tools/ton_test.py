"""Geliştirici testi: ton aktarımı, terim sözlüğü ve birikme kontrolünü nesnel ölçer (dinlemeden).

python tools/ton_test.py "Ses profili adı" klasor_turkce_wav
Aynı Türkçe cümlenin tiz+hızlı, kalın+yavaş ve yüksek sesli sürümleri verilir; İngilizce çıktının perde, süre ve
düzeyi aynı yönde değişmeli. Ton gücü 0 iken değişmemeli.
"""
import glob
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
    from alterlive.ceviri.sozluk import Sozluk
    from alterlive.core import profiller, ses_profilleri
    from alterlive.ses.akis import CIKIS_SR, SR16, AkisAyar, IcerikIndeksi
    from alterlive.ses.disa_aktar import onnx_uret
    from alterlive.ses.ozellik import Rmvpe, f0_istatistik

    meta = next(m for m in profiller.listele("ses") if m["ad"] == sys.argv[1])
    dosyalar = sorted(glob.glob(str(Path(sys.argv[2]) / "*.wav")))

    def yukle(f):
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        return soxr.resample(x.mean(1), sr, SR16).astype(np.float32)

    ayar = AkisAyar(blok_sn=0.12, capraz_sn=0.04, baglam_sn=0.8, index_orani=0.5 if meta.get("index") else 0.0)
    c = ayar.cerceveler()
    onnx = onnx_uret(str(ses_profilleri.model_yolu(meta)), c["T"], c["T"] - c["R"])
    idx = ses_profilleri.index_yolu(meta)
    uretilen = []
    hat = CeviriHatti(str(onnx), ayar, IcerikIndeksi(np.load(idx)) if idx else None, meta.get("f0_medyan", 0.0),
                      uretilen.append)
    rm = Rmvpe(saglayici="cpu")

    def calistir(x, bekle=8.0):
        uretilen.clear()
        hat.altyazilar.clear()
        hat.besle(np.concatenate([x, np.zeros(SR16, np.float32)]))
        bas = time.perf_counter()
        while time.perf_counter() - bas < bekle and not (hat.altyazilar and hat.bekleyen_sn() == 0 and uretilen):
            time.sleep(0.02)
        time.sleep(0.4)
        y = np.concatenate(uretilen) if uretilen else np.zeros(1, np.float32)
        z = np.sqrt(np.convolve(y ** 2, np.ones(400) / 400, "same"))
        konum = np.nonzero(z > 0.005)[0]
        if len(konum) == 0:
            return {"f0": 0.0, "sure": 0.0, "db": -120.0, "aralik": 0.0, "en": ""}
        y = y[konum[0]:konum[-1]]
        ist = f0_istatistik(rm(soxr.resample(y, CIKIS_SR, SR16).astype(np.float32)))
        return {"f0": ist["medyan"], "sure": len(y) / CIKIS_SR, "db": 20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-9),
                "aralik": 12 * np.log2(max(ist["p95"], 1) / max(ist["p5"], 1)), "en": hat.altyazilar[-1]["ceviri"] if hat.altyazilar else ""}

    print("--- taban öğrenme", flush=True)
    for f in dosyalar[1:6]:
        r = calistir(yukle(f))
        print(f"  f0 {r['f0']:5.0f} Hz, {r['sure']:4.1f} sn, {r['db']:5.1f} dB: {r['en'][:60]}", flush=True)
    a = yukle(dosyalar[1])
    tiz = soxr.resample(a, SR16, int(SR16 / 2 ** (4 / 12))).astype(np.float32)        # +4 yarım ton, %26 hızlı
    kalin = soxr.resample(a, SR16, int(SR16 * 2 ** (3 / 12))).astype(np.float32)      # -3 yarım ton, %19 yavaş

    def tablo(baslik, guc):
        hat.ton_haritasi.guc = guc
        n = calistir(a)
        print(f"--- {baslik}: nötr f0 {n['f0']:.0f} Hz, süre {n['sure']:.1f} sn, {n['db']:.1f} dB, aralık {n['aralik']:.1f} st", flush=True)
        for ad, x in (("tiz + hızlı", tiz), ("kalın + yavaş", kalin), ("yüksek ses (+8 dB)", a * 2.5), ("alçak ses (-8 dB)", a * 0.4)):
            r = calistir(x)
            print(f"  {ad:20s}: perde {12 * np.log2(max(r['f0'], 1) / max(n['f0'], 1)):+5.1f} st | süre {r['sure'] / max(n['sure'], .01) * 100 - 100:+4.0f}% | "
                  f"düzey {r['db'] - n['db']:+5.1f} dB | {r['en'][:45]}", flush=True)

    tablo("ton gücü %70", 0.7)
    tablo("ton gücü %0 (kapalı)", 0.0)
    hat.ton_haritasi.guc = 0.7

    print("--- perde genişliği (doğrudan)", flush=True)
    hat.ton_haritasi.guc = 0.0
    for olcek in (0.7, 1.0, 1.4):
        hat._tonu_uygula = lambda ton, o=olcek: (setattr(ayar, "perde_olcek", o))     # yalnızca bu ölçüm için
        r = calistir(a)
        print(f"  ölçek {olcek}: aralık {r['aralik']:.1f} st", flush=True)
    del hat._tonu_uygula
    hat.ton_haritasi.guc = 0.7

    print("--- terim sözlüğü", flush=True)
    s = Sozluk("müdür = manager\nçarşamba günü = Wednesday\nen: gonna = going to\n# açıklama\n")
    for tr in ("Müdürle konuştum, o da olur dedi.", "Müdüre söyledim ama cevap vermedi.", "Toplantıyı çarşamba günü yapalım."):
        once = s.once(tr)
        print(f"  {tr}\n    → {once}\n    → {s.sonra(hat.cevirmen(once))}\n    (sözlüksüz: {hat.cevirmen(tr)})", flush=True)

    print("--- birikme: 14 cümle aralıksız, gerçek zaman hızında", flush=True)
    uretilen.clear()
    cikan_sn = {"n": 0.0}
    t0 = time.perf_counter()
    hat.dis_bekleyen = lambda: max(0.0, sum(len(u) for u in uretilen) / CIKIS_SR - (time.perf_counter() - t0))
    en_cok, hizlar = 0.0, []
    for f in dosyalar:
        x = yukle(f)
        k = np.nonzero(np.abs(x) > 0.01)[0]
        x = x[:k[-1] + 1600]                                   # dosya sonu sessizliği at: gerçek aralıksız konuşma
        for i in range(0, len(x), 480):
            hat.besle(x[i:i + 480])
            time.sleep(0.03)
        en_cok = max(en_cok, hat.bekleyen_sn())
        hizlar.append(hat.olcum.hiz)
    print(f"  konuşma {time.perf_counter() - t0:.0f} sn | en çok bekleyen {en_cok:.1f} sn | son bekleyen {hat.bekleyen_sn():.1f} sn | "
          f"hızlar {min(hizlar):.2f}–{max(hizlar):.2f} | hata: {hat.olcum.hata or '-'}", flush=True)
    hat.kapat()


if __name__ == "__main__":
    main()
