"""Profil paketleri (.alprofil): bir yüz/ses profilini başka bilgisayara taşımak veya yedeklemek için.

Pakete yalnızca kullanım için gerekenler girer (kimlik, model, indeks, kapak, profil bilgisi). Eğitim ara
dosyaları (egitim_verisi, egitim_durumu.pth) ve kaynak dosya yolları dışarıda kalır. İçe aktaran kişi kendi
rıza beyanını verir; paketi oluşturanın beyanı "onceki_rizalar" altında saklanır.
"""
from __future__ import annotations

import json
import shutil
import zipfile
from dataclasses import asdict
from datetime import datetime
from pathlib import Path, PurePosixPath

from . import profiller

UZANTI = ".alprofil"
ESKI_UZANTI = ".ydprofil"  # 0.6 öncesi adı; içe aktarmada hâlâ kabul edilir
PAKET_SURUMU = 1
_HARIC_KLASOR = {"egitim_verisi", "onnx_onbellek", "kaynak"}
_HARIC_DOSYA = {"egitim_durumu.pth", "DURDUR"}


def disa_aktar(meta: dict, hedef: Path) -> Path:
    d = Path(meta["klasor"])
    hedef = Path(hedef)
    if hedef.suffix != UZANTI:
        hedef = hedef.with_suffix(UZANTI)
    ic_meta = {k: v for k, v in profiller.meta_oku(d).items() if k != "klasor"}
    for k in ic_meta.get("kaynaklar", []):
        k.pop("yol", None)                          # bu bilgisayardaki dosya yolları paylaşılmaz
    with zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("paket.json", json.dumps({"surum": PAKET_SURUMU, "tur": meta.get("tur"), "ad": meta["ad"],
                                             "tarih": datetime.now().isoformat(timespec="seconds")},
                                            ensure_ascii=False, indent=2))
        z.writestr("profil/profil.json", json.dumps(ic_meta, ensure_ascii=False, indent=2))
        for f in sorted(d.rglob("*")):
            goreli = f.relative_to(d)
            if f.is_dir() or f.name == "profil.json" or f.name in _HARIC_DOSYA or \
                    (goreli.parts and goreli.parts[0] in _HARIC_KLASOR) or f.suffix in (".tmp", ".part"):
                continue
            z.write(f, f"profil/{goreli.as_posix()}")
    return hedef


def bilgi(yol: Path) -> dict:
    """Paketin üst bilgisi ve profil.json'u (içe aktarmadan önce göstermek için)."""
    try:
        with zipfile.ZipFile(yol) as z:
            p = json.loads(z.read("paket.json"))
            m = json.loads(z.read("profil/profil.json"))
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise ValueError("Bu dosya geçerli bir profil paketi değil veya yarım inmiş.") from e
    if not isinstance(p, dict) or not isinstance(m, dict) or p.get("tur") not in ("yuz", "ses") or not p.get("ad"):
        raise ValueError("Geçersiz profil paketi.")
    return {"paket": p, "profil": m}


def ice_aktar(yol: Path, riza: profiller.RizaKaydi, yeni_ad: str | None = None) -> dict:
    if not riza.gecerli_mi():
        raise ValueError("Rıza beyanı olmadan profil içe aktarılamaz.")
    b = bilgi(yol)
    tur = b["paket"]["tur"]
    ad = (yeni_ad or b["paket"]["ad"]).strip()       # görünen ad korunur; klasör adı profiller.klasor'da güvenli
    taban, i = ad, 2
    while profiller.klasor(tur, ad).exists():
        ad = f"{taban} ({i})"
        i += 1
    d = profiller.klasor(tur, ad)
    d.mkdir(parents=True)
    try:
        with zipfile.ZipFile(yol) as z:
            for uye in z.infolist():
                yol_ = PurePosixPath(uye.filename.replace("\\", "/"))
                if uye.is_dir() or not yol_.parts or yol_.parts[0] != "profil" or ".." in yol_.parts or yol_.is_absolute():
                    continue
                hedef = d.joinpath(*yol_.parts[1:])
                if d.resolve() not in hedef.resolve().parents:       # zip-slip koruması
                    continue
                hedef.parent.mkdir(parents=True, exist_ok=True)
                hedef.write_bytes(z.read(uye))
        meta = profiller.meta_oku(d)
    except Exception as e:  # noqa: BLE001 — yarım paket kullanılamaz bir profil bırakmasın
        shutil.rmtree(d, ignore_errors=True)
        raise ValueError(f"Paket açılamadı: {e}") from e
    onceki = meta.get("onceki_rizalar", [])
    if meta.get("riza"):
        onceki.append(meta["riza"])
    meta.update(ad=ad, riza=asdict(riza), onceki_rizalar=onceki,
                ice_aktarma=datetime.now().isoformat(timespec="seconds"))
    profiller.meta_yaz(d, meta)
    meta["klasor"] = str(d)
    return meta
