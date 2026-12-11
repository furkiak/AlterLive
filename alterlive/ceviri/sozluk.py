"""Terim sözlüğü: çevirinin yanlış bildiği sözcükleri kullanıcı düzeltir.

Her satır bir kural:
    müdür = manager          Türkçe terim (ekleriyle) çeviriden önce İngilizcesiyle değiştirilir
    en: principal = manager  İngilizce çıktıda sözcük değiştirir (yanlış kalıplar için son düzeltme)
    # açıklama

Çeviri modeli cümleye gömülü İngilizce terimi korur ("manager ile konuştum" → "I talked to the manager").
"""
from __future__ import annotations

import re
from pathlib import Path

from ..core.profiller import PROFIL_KLASORU

DOSYA = PROFIL_KLASORU / "ceviri_sozluk.txt"
ORNEK = """# Her satır: türkçe = english
# Terim ekleriyle bulunur: "müdür" kuralı "müdürle", "müdüre" kelimelerini de değiştirir.
# "en:" ile başlayan satır İngilizce çıktıyı düzeltir.
# müdür = manager
# en: principal = manager
"""
_TR_KUCUK = str.maketrans({"I": "ı", "İ": "i"})


def _kucult(s: str) -> str:
    return "".join(c.translate(_TR_KUCUK).lower()[:1] or c for c in s)      # uzunluk korunur (konumlar geçerli kalır)


class Sozluk:
    def __init__(self, metin: str = ""):
        self.tr: list[tuple[str, str]] = []
        self.en: list[tuple[re.Pattern, str]] = []
        for satir in metin.splitlines():
            s = satir.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            sol, sag = (p.strip() for p in s.split("=", 1))
            if not sol or not sag:
                continue
            if sol.lower().startswith("en:"):
                if sol[3:].strip():
                    self.en.append((re.compile(rf"(?<!\w){re.escape(sol[3:].strip())}(?!\w)", re.IGNORECASE), sag))
            else:
                self.tr.append((_kucult(sol), sag))
        self.tr.sort(key=lambda k: -len(k[0]))      # uzun terim önce

    def once(self, metin: str) -> str:
        """Çeviriden önce: Türkçe terimleri İngilizcesiyle değiştirir; ek kesme işaretiyle ayrılır (Manager'la)."""
        for terim, karsilik in self.tr:
            kucuk = _kucult(metin)
            cikti, i = [], 0
            for m in re.finditer(rf"(?<!\w){re.escape(terim)}(\w*)", kucuk):
                ek = metin[m.start(1):m.end(1)]
                cikti += [metin[i:m.start()], karsilik + (f"'{ek}" if ek else "")]
                i = m.end()
            metin = "".join(cikti) + metin[i:]
        return metin

    def sonra(self, metin: str) -> str:
        for desen, karsilik in self.en:
            metin = desen.sub(lambda _m: karsilik, metin)
        return metin


def oku() -> str:
    try:
        return Path(DOSYA).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ORNEK


def yaz(metin: str) -> None:
    Path(DOSYA).parent.mkdir(parents=True, exist_ok=True)
    Path(DOSYA).write_text(metin, encoding="utf-8")
