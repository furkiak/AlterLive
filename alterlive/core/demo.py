"""Uygulamayla gelen kurgusal demo profiller (varliklar/demo/*.alprofil).

Demo karakter "Nova" tamamen yapaydır: yüzü birkaç sentetik (StyleGAN) yüzün kimlik karışımı, sesi Kokoro-82M
(Apache 2.0) hazır seslerinin karışımıdır; hiçbir gerçek kişiye ait değildir. Üretim araçları:
tools/demo_yuz_uret.py ve tools/demo_ses_uret.py.

Paketler depoda Git LFS ile tutulur; depo LFS olmadan klonlanırsa dosyalar küçük metin işaretçileri olarak
gelir (bunlar atlanır, "git lfs pull" önerilir).

Paketler ilk açılışta bir kez profillere eklenir. Kullanıcı bir demoyu silerse tekrar eklenmez
(profiles/.demolar.json); "geri_yukle" ile yeniden kurulabilir.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import paket, profiller
from .modeller import KOK

DEMO_KLASORU = KOK / "varliklar" / "demo"
_KAYIT = profiller.PROFIL_KLASORU / ".demolar.json"
DEMO_RIZA = profiller.RizaKaydi(ad_soyad="AlterLive projesi (demo içeriği)", beyan="kurgusal")


def _lfs_isaretcisi(yol: Path) -> bool:
    with open(yol, "rb") as f:
        return f.read(40).startswith(b"version https://git-lfs")


def _tum() -> list[Path]:
    return sorted(DEMO_KLASORU.glob(f"*{paket.UZANTI}")) if DEMO_KLASORU.exists() else []


def paketler() -> list[Path]:
    """Kullanılabilir (indirilmiş) demo paketleri."""
    return [p for p in _tum() if not _lfs_isaretcisi(p)]


def indirilmemis() -> list[Path]:
    """Git LFS olmadan klonlandığı için yalnızca işaretçisi bulunan paketler."""
    return [p for p in _tum() if _lfs_isaretcisi(p)]


def _kurulanlar() -> set[str]:
    try:
        return set(json.loads(_KAYIT.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def kur() -> list[str]:
    """Henüz kurulmamış demo paketlerini profillere ekler; eklenenlerin adlarını döner."""
    kurulan = _kurulanlar()
    eklenen = []
    for p in paketler():
        if p.name in kurulan:
            continue
        b = paket.bilgi(p)
        if not profiller.klasor(b["paket"]["tur"], b["paket"]["ad"]).exists():
            meta = paket.ice_aktar(p, DEMO_RIZA)
            d = Path(meta.pop("klasor"))
            meta["demo"] = True
            profiller.meta_yaz(d, meta)
            eklenen.append(meta["ad"])
        kurulan.add(p.name)
    if eklenen or kurulan != _kurulanlar():
        _KAYIT.parent.mkdir(parents=True, exist_ok=True)
        _KAYIT.write_text(json.dumps(sorted(kurulan), ensure_ascii=False), encoding="utf-8")
    return eklenen


def ses_demosu_var() -> bool:
    return any(paket.bilgi(p)["paket"]["tur"] == "ses" for p in paketler())


def geri_yukle() -> list[str]:
    """Silinmiş demoları yeniden ekler."""
    _KAYIT.unlink(missing_ok=True)
    return kur()
