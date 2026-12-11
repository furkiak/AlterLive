"""Ses profili yardımcıları (model/indeks yolları, demo profil)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from . import profiller
from .modeller import KOK, MODELLER

DEMO_AD = "Demo - Temel Model (eğitimsiz)"


def demo_olustur() -> None:
    """Demo profilleri hazırlar: uygulamayla gelen kurgusal demolar (core/demo.py) varsa onları kurar;
    ses demosu yoksa eğitimsiz temel modeli 'demo' profil olarak ekler (motor testi ve ilk deneme için)."""
    from . import demo
    try:
        demo.kur()
    except Exception:  # noqa: BLE001 — bozuk bir demo paketi uygulamayı durdurmasın
        import logging
        logging.getLogger(__name__).exception("demo profilleri kurulamadı")
    d = profiller.klasor("ses", DEMO_AD)
    if demo.ses_demosu_var():
        if (d / "profil.json").exists() and profiller.meta_oku(d).get("kademe") == "demo":
            profiller.sil("ses", DEMO_AD)          # gerçek demo varken eğitimsiz yer tutucuya gerek yok
        return
    if (d / "profil.json").exists():
        return
    profiller.meta_yaz(d, {
        "tur": "ses", "ad": DEMO_AD, "kademe": "demo",
        "olusturma": datetime.now().isoformat(timespec="seconds"),
        "model": str(MODELLER["f0G40k.pth"].yol.relative_to(KOK)),
        "konusmaci": 0, "f0_medyan": 0.0,
        "aciklama": "Eğitimsiz temel model. Dönüşüm motorunu denemek içindir; belirli bir kişinin sesi değildir.",
    })


def model_yolu(meta: dict) -> Path:
    p = Path(meta["model"])
    return p if p.is_absolute() else (Path(meta["klasor"]) / p if (Path(meta["klasor"]) / p).exists() else KOK / p)


def index_yolu(meta: dict) -> Path | None:
    if not meta.get("index"):
        return None
    p = Path(meta["klasor"]) / meta["index"]
    return p if p.exists() else None
