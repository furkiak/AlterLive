"""Geliştirici testi: listelenen her dil gerçekten çalışıyor mu?

1) Tüm çeviri model dosyalarının adresi yanıt veriyor mu (indirmeden, HEAD ile).
2) Her hedef dilde seslendirme anlaşılır mı: örnek cümle seslendirilir, Whisper geri okur, benzerlik ölçülür.
python tools/dil_kontrol.py
"""
import difflib
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ORNEK = {
    "en": "We will finish this work by next Friday.",
    "ru": "Мы закончим эту работу к следующей пятнице.",
    "de": "Wir werden diese Arbeit bis nächsten Freitag beenden.",
    "fr": "Nous terminerons ce travail d'ici vendredi prochain.",
    "es": "Terminaremos este trabajo para el próximo viernes.",
    "it": "Finiremo questo lavoro entro venerdì prossimo.",
    "ar": "سننهي هذا العمل بحلول يوم الجمعة القادم.",
    "uk": "Ми закінчимо цю роботу до наступної п'ятниці.",
    "nl": "We zullen dit werk volgende week vrijdag afmaken.",
    "sv": "Vi kommer att avsluta det här arbetet till nästa fredag.",
    "da": "Vi afslutter dette arbejde inden næste fredag.",
    "fi": "Saamme tämän työn valmiiksi ensi perjantaihin mennessä.",
    "cs": "Tuto práci dokončíme do příštího pátku.",
    "hu": "Ezt a munkát jövő péntekig befejezzük.",
    "ro": "Vom termina această lucrare până vinerea viitoare.",
    "hi": "हम यह काम अगले शुक्रवार तक पूरा कर लेंगे।",
    "id": "Kami akan menyelesaikan pekerjaan ini sebelum Jumat depan.",
    "vi": "Chúng tôi sẽ hoàn thành công việc này trước thứ Sáu tuần sau.",
}


def sade(s: str) -> str:
    return re.sub(r"[^\w ]+", "", s.lower()).strip()


def main():
    import numpy as np
    import soxr
    from alterlive.ceviri.asr import Whisper
    from alterlive.ceviri.tts import Seslendirici
    from alterlive.core import diller, modeller

    def bak(m):
        try:
            r = urllib.request.Request(m.url, method="HEAD")
            with urllib.request.urlopen(r, timeout=30) as y:
                return m, y.status
        except urllib.error.HTTPError as e:
            return m, e.code
        except OSError as e:
            return m, str(e)

    mt = [m for a, m in modeller.MODELLER.items() if a.startswith("mt_")]
    with ThreadPoolExecutor(8) as h:
        sonuc = list(h.map(bak, mt))
    kotu = [(m.ad, d) for m, d in sonuc if d != 200]
    print(f"çeviri dosyaları: {len(mt)} adres, {len(kotu)} sorunlu", flush=True)
    for a, d in kotu:
        print("  ", a, d, flush=True)

    for k in diller.KONUSMA_HEDEFLERI:
        z = [m for c in diller.ceviri_zinciri("tr", k) for m in modeller.mt_modelleri(*c)]
        assert z, k
    w = Whisper()
    t = Seslendirici("M1")
    print("\nseslendirme, Whisper geri okuması:", flush=True)
    dusuk = []
    for dil in diller.KONUSMA_HEDEFLERI:
        cumle = ORNEK[dil]
        try:
            y = np.concatenate(list(t(cumle, dil, 1.0)))
            x = soxr.resample(y, t.sr, 16000).astype(np.float32)
            geri = w(x, dil)
            oran = difflib.SequenceMatcher(None, sade(cumle), sade(geri)).ratio()
            algilanan = w.dil_bul(w.kodla(x))[0]
            print(f"  {dil}: benzerlik {oran:.2f}, algılanan dil {algilanan}, {len(y) / t.sr:.1f} sn — {geri[:60]}", flush=True)
            if oran < 0.7:
                dusuk.append(dil)
        except Exception as e:  # noqa: BLE001
            print(f"  {dil}: HATA {type(e).__name__}: {str(e)[:110]}", flush=True)
            dusuk.append(dil)
    print(f"\nsorunlu çeviri dosyası {len(kotu)}, sorunlu seslendirme: {dusuk or 'yok'}", flush=True)


if __name__ == "__main__":
    main()
