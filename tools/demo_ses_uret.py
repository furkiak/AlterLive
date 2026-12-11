"""Kurgusal demo sesi için eğitim verisi üretir (geliştirici aracı).

Ses, Kokoro-82M (Apache 2.0) TTS modelinin birkaç hazır sesinin ağırlıklı karışımıdır: ortaya çıkan tını
hiçbir gerçek kişiye ya da tek bir hazır sese ait değildir. Metinler Project Gutenberg'deki telifsiz
(kamu malı) kitaplardan alınır.

Ana uygulamanın ortamına kurulmaz (kokoro-onnx, onnxruntime-directml ile çakışır). Ayrı bir ortamda çalıştırın:
    uv venv tts --python 3.12 && uv pip install --python tts kokoro-onnx soundfile
    tts\\Scripts\\python tools/demo_ses_uret.py <model_klasoru> <cikti_klasoru> [dakika]
model_klasoru: kokoro-v1.0.onnx + voices-v1.0.bin
(https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0)
"""
from __future__ import annotations

import re
import sys
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

KARISIM = {"af_heart": 0.5, "af_bella": 0.3, "bf_emma": 0.2}
KITAPLAR = {   # Project Gutenberg kimlikleri (kamu malı)
    "alice": 11,
    "sherlock": 1661,
    "pride": 1342,
    "oz": 55,
    "peter_pan": 16,
}
SR = 24000


def metin_indir(kimlik: int, onbellek: Path) -> str:
    yol = onbellek / f"pg{kimlik}.txt"
    if not yol.exists():
        url = f"https://www.gutenberg.org/cache/epub/{kimlik}/pg{kimlik}.txt"
        yol.write_bytes(urllib.request.urlopen(url, timeout=60).read())
    metin = yol.read_text(encoding="utf-8", errors="ignore")
    bas = metin.find("*** START OF")
    son = metin.find("*** END OF")
    return metin[metin.find("\n", bas) + 1: son] if bas >= 0 and son > bas else metin


def cumleler(metin: str) -> list[str]:
    metin = re.sub(r"\s+", " ", metin.replace("_", ""))
    adaylar = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", metin)
    secilen = []
    for c in adaylar:
        c = c.strip().strip('"').strip()
        kelime = len(c.split())
        if 5 <= kelime <= 32 and not re.search(r"[0-9\[\]{}#*@/\\|<>]|CHAPTER|Chapter", c) and c[-1] in ".!?":
            secilen.append(c)
    return secilen


def main():
    model, cikti = Path(sys.argv[1]), Path(sys.argv[2])
    dakika = float(sys.argv[3]) if len(sys.argv) > 3 else 45
    cikti.mkdir(parents=True, exist_ok=True)
    from kokoro_onnx import Kokoro
    k = Kokoro(str(model / "kokoro-v1.0.onnx"), str(model / "voices-v1.0.bin"))
    ses = sum(k.get_voice_style(ad) * w for ad, w in KARISIM.items())

    rng = np.random.default_rng(26)
    havuz = []
    for kitap, kimlik in KITAPLAR.items():
        c = cumleler(metin_indir(kimlik, cikti))
        rng.shuffle(c)
        havuz += c[:400]
    rng.shuffle(havuz)

    hedef = dakika * 60 * SR
    toplam, dosya_no, parca = 0, 0, []
    for i, c in enumerate(havuz):
        hiz = float(rng.uniform(0.9, 1.08))
        y, sr = k.create(c, voice=ses, speed=hiz, lang="en-gb" if rng.random() < 0.3 else "en-us")
        assert sr == SR
        parca += [y.astype(np.float32), np.zeros(int(SR * rng.uniform(0.35, 0.7)), np.float32)]
        toplam += len(y)
        if sum(len(p) for p in parca) > SR * 90:          # ~1.5 dk'lık dosyalar
            sf.write(cikti / f"demo_ses_{dosya_no:03d}.wav", np.concatenate(parca), SR, subtype="PCM_16")
            dosya_no, parca = dosya_no + 1, []
            print(f"{dosya_no} dosya, {toplam / SR / 60:.1f} dk", flush=True)
        if toplam >= hedef:
            break
    if parca:
        sf.write(cikti / f"demo_ses_{dosya_no:03d}.wav", np.concatenate(parca), SR, subtype="PCM_16")
    print(f"bitti: {toplam / SR / 60:.1f} dk konuşma, {i + 1} cümle")


if __name__ == "__main__":
    main()
