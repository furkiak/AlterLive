"""Kurgusal demo karakterin yüz fotoğraflarını üretir (geliştirici aracı).

1) Sentetik (StyleGAN, gerçek olmayan) yüz fotoğrafları indirilir.
2) Karakterin kimliği, birbirine benzeyen KARISIM_SAYISI sentetik yüzün ArcFace kimlik vektörlerinin
   ortalamasıdır: ortaya çıkan yüz ne gerçek bir kişiye ne de tek bir sentetik yüze aittir.
3) Bu kimlik, kalan sentetik yüzlere (farklı ışık, yaş, ifade, açı) kaliteli boru hattıyla
   (hyperswap 256 + GPEN) uygulanır; sonuçlar karakterin "fotoğrafları" olarak kaydedilir.
   Bu fotoğraflar hem yüz profilini hem de kişiye özel modelin eğitimini besler.

python tools/demo_yuz_uret.py <cikti_klasoru> [kaynak_sayisi] [karisim_sirasi, ör. 8,9,38]
Karışım verilmezse ilk yüz ve ona en benzeyen iki yüz kullanılır. Demo "Nova" için 8,9,38 (yetişkin kadın
görünümlü üç sentetik yüz) seçildi; sesi de kadın sesi olduğundan yüzle uyumlu olsun diye.
"""
from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

KAYNAK_URL = "https://thispersondoesnotexist.com/random-person.jpeg"   # StyleGAN ile üretilmiş, gerçek olmayan yüzler
KARISIM_SAYISI = 3
KAYNAK_UST = 100          # karaktere en benzer bu kadar kaynak kullanılır (tutarlı yaş/görünüm)
ESIK_BENZERLIK = 0.60     # sonuç karaktere bu kadar benzemiyorsa (uyumsuz kaynak) atılır
# (karakter vektörü bir ortalama olduğu için değiştirilmiş yüzlerin ona benzerliği ~0.6–0.75 aralığındadır)


def kaynak_indir(klasor: Path, n: int) -> list[Path]:
    klasor.mkdir(parents=True, exist_ok=True)
    mevcut = sorted(klasor.glob("*.jpg"))
    for i in range(len(mevcut), n):
        istek = urllib.request.Request(KAYNAK_URL, headers={"User-Agent": "Mozilla/5.0 (AlterLive demo)"})
        veri = urllib.request.urlopen(istek, timeout=30).read()
        if veri[:2] == b"\xff\xd8":
            (klasor / f"sentetik_{i:04d}.jpg").write_bytes(veri)
        time.sleep(1.2)                                    # siteyi yormamak için
        if i % 25 == 0:
            print(f"indirilen {i}/{n}", flush=True)
    return sorted(klasor.glob("*.jpg"))


def main():
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    from alterlive.video.isleyici import GoruntuAyar, YuzIsleyici
    from alterlive.video.kimlik import KimlikCikarici, normalize

    cikti = Path(sys.argv[1])
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 260
    secim = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else None
    kaynaklar = kaynak_indir(cikti / "kaynak", n)
    isleyici = YuzIsleyici(GoruntuAyar(degistirici="hyperswap_1a_256", iyilestirme=1.0, renk_esleme=0.0,
                                       tespit_boyutu=320, titreme_filtresi=False,
                                       gorunur_filigran=False, gorunmez_filigran=False))
    kimlikci = KimlikCikarici()

    # Her sentetik yüzün kimliği
    kimlikler = {}
    for k in kaynaklar:
        img = cv2.imread(str(k))
        yuzler = isleyici.tespit(img) if img is not None else []
        if yuzler:                     # StyleGAN görsellerinde kenarda yarım ikinci yüz olabilir: en büyüğü
            y = max(yuzler, key=lambda f: (f.kutu[2] - f.kutu[0]) * (f.kutu[3] - f.kutu[1]))
            kimlikler[k] = normalize(kimlikci(img, y.noktalar))
    adlar = sorted(kimlikler)
    if len(adlar) < KARISIM_SAYISI + 10:
        raise SystemExit(f"Yeterli sentetik yüz yok ({len(adlar)}); indirmeyi kontrol edin.")
    # tutarlı bir yüz için: ilk yüz + ona en çok benzeyen (ama farklı kişi olan) iki yüz
    if secim:
        karisim = [kaynaklar[i] for i in secim if kaynaklar[i] in kimlikler]
    else:
        tohum = adlar[0]
        adaylar = sorted(adlar[1:], key=lambda a: -float(kimlikler[a] @ kimlikler[tohum]))
        karisim = [tohum] + adaylar[:KARISIM_SAYISI - 1]
    karakter = normalize(np.mean([kimlikler[a] for a in karisim], axis=0))
    np.save(cikti / "karakter_kimlik.npy", karakter.astype(np.float32))
    print("karışım:", [a.name for a in karisim],
          "| karakterin karışım yüzlerine benzerliği:", [round(float(karakter @ kimlikler[a]), 3) for a in karisim])

    isleyici.profil_ayarla(karakter)
    foto = cikti / "fotograflar"
    foto.mkdir(exist_ok=True)
    tutulan = []
    kaynaklar = sorted((a for a in adlar if a not in karisim), key=lambda a: -float(kimlikler[a] @ karakter))[:KAYNAK_UST]
    benzerlikler = []
    for a in kaynaklar:
        img = cv2.imread(str(a))
        sonuc = isleyici(img.copy())
        y = isleyici.tespit(sonuc)
        if not y:
            continue
        y = max(y, key=lambda f: (f.kutu[2] - f.kutu[0]) * (f.kutu[3] - f.kutu[1]))
        b = float(normalize(kimlikci(sonuc, y.noktalar)) @ karakter)
        benzerlikler.append(b)
        if b < ESIK_BENZERLIK:
            continue
        cv2.imwrite(str(foto / f"karakter_{len(tutulan):04d}.jpg"), cv2.resize(sonuc, (768, 768), interpolation=cv2.INTER_AREA),
                    [cv2.IMWRITE_JPEG_QUALITY, 95])
        tutulan.append(b)
    print("benzerlik dağılımı (tümü):", np.percentile(benzerlikler, [10, 50, 90]).round(3))
    print(f"{len(tutulan)} karakter fotoğrafı (kaynak {len(kaynaklar)}); "
          f"karaktere benzerlik ort {np.mean(tutulan):.3f} min {np.min(tutulan):.3f}")


if __name__ == "__main__":
    main()
