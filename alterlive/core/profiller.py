"""Yüz ve ses profillerinin diskte saklanması.

profiles/
  yuz/<ad>/profil.json   kimlik.npy   galeri/*.jpg   kapak.jpg   [model/ (eğitimli kademe)]
  ses/<ad>/profil.json   model.onnx   index.npy     kapak.wav ...
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from .modeller import KOK

PROFIL_KLASORU = KOK / "profiles"
RIZA_SURUMU = "1.0"


@dataclass
class RizaKaydi:
    """Rıza ve Sorumluluk Sözleşmesi onayı (docs/RIZA_SOZLESMESI.md)."""
    ad_soyad: str
    beyan: str                    # "kendim" | "rizali_kisi" | "kurgusal"
    tarih: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    sozlesme_surumu: str = RIZA_SURUMU
    rizali_kisi: str = ""         # beyan == "rizali_kisi" ise rıza veren kişinin adı

    def gecerli_mi(self) -> bool:
        return bool(self.ad_soyad.strip()) and self.beyan in ("kendim", "rizali_kisi", "kurgusal") and \
            (self.beyan != "rizali_kisi" or bool(self.rizali_kisi.strip()))


def guvenli_ad(ad: str) -> str:
    ad = re.sub(r"[^\w\- ]+", "", ad, flags=re.UNICODE).strip()
    return ad[:60] or "profil"


def dosya_ozeti(yol: Path) -> str:
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        while blok := f.read(1 << 20):
            h.update(blok)
    return h.hexdigest()


def klasor(tur: str, ad: str) -> Path:
    return PROFIL_KLASORU / tur / guvenli_ad(ad)


def listele(tur: str) -> list[dict]:
    """tur: 'yuz' | 'ses' → profil.json içerikleri (+ 'klasor')."""
    sonuc = []
    kok = PROFIL_KLASORU / tur
    if not kok.exists():
        return sonuc
    for d in sorted(kok.iterdir()):
        meta = d / "profil.json"
        if meta.exists():
            try:
                v = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):       # bozuk tek profil diğerlerini göstermeye engel olmasın
                continue
            if not isinstance(v, dict):
                continue
            v.setdefault("ad", d.name)
            v["klasor"] = str(d)
            sonuc.append(v)
    return sonuc


def meta_yaz(d: Path, meta: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / "profil.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def meta_oku(d: Path) -> dict:
    return json.loads((Path(d) / "profil.json").read_text(encoding="utf-8"))


def sil(tur: str, ad: str) -> None:
    shutil.rmtree(klasor(tur, ad), ignore_errors=True)


def yuz_kimligi(d: Path) -> np.ndarray:
    return np.load(Path(d) / "kimlik.npy")


def riza_sozlugu(r: RizaKaydi) -> dict:
    return asdict(r)


def yuz_ozel_model(meta: dict) -> Path | None:
    """Eğitimi tamamlanmış (veya durdurulmuş ama kaydedilmiş) kişiye özel iyileştirici."""
    yol = Path(meta["klasor"]) / "model" / "iyilestirici.onnx"
    return yol if yol.exists() and meta.get("egitim", {}).get("durum") in ("hazir", "durduruldu") else None
