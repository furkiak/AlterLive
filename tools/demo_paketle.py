"""Eğitilmiş demo profillerini uygulamayla dağıtılacak paketlere dönüştürür (geliştirici aracı).

python tools/demo_paketle.py "Nova (kurgusal demo)" [yuz|ses]
Yüz ve ses profilinden varliklar/demo/<ad>_yuz.alprofil ve <ad>_ses.alprofil üretir; profil bilgisine
demo açıklaması eklenir. Paketler ilk açılışta core/demo.py tarafından profillere kurulur.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from alterlive.core import paket, profiller  # noqa: E402
from alterlive.core.demo import DEMO_KLASORU  # noqa: E402

ACIKLAMA = {
    "yuz": "Tamamen kurgusal demo karakter. Yüz, üç sentetik (StyleGAN, gerçek olmayan) yüzün kimlik vektörlerinin "
           "ortalamasıdır; gerçek bir kişiye ait değildir. Kişiye özel model Detaylı kademede eğitildi.",
    "ses": "Tamamen kurgusal demo ses. Kokoro-82M (Apache 2.0) TTS modelinin üç hazır sesinin karışımıyla kamu malı "
           "metinlerden üretilen 45 dk konuşmayla Profesyonel kademede eğitildi; gerçek bir kişiye ait değildir.",
}


def main():
    ad = sys.argv[1]
    DEMO_KLASORU.mkdir(parents=True, exist_ok=True)
    for tur in sys.argv[2:] or ("yuz", "ses"):
        d = profiller.klasor(tur, ad)
        meta = profiller.meta_oku(d)
        meta["aciklama"] = ACIKLAMA[tur]
        profiller.meta_yaz(d, meta)
        hedef = paket.disa_aktar(meta | {"klasor": str(d), "tur": tur},
                                 DEMO_KLASORU / f"{profiller.guvenli_ad(ad).replace(' ', '_')}_{tur}")
        print(f"{tur}: {hedef} ({hedef.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
