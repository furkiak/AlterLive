"""Dil tablosu: konuşma hedef dilleri, altyazıda tanınan diller ve çeviri modellerinin kaynağı.

Çeviri, dil çiftine özel opus-mt modelleriyle yapılır (CC-BY 4.0). Doğrudan modeli olmayan çiftler İngilizce üzerinden
zincirlenir. Seslendirme Supertonic 3 ile (hedef dillerin hepsini destekler), konuşma tanıma Whisper ile.
"""
from __future__ import annotations

# Türkçe adlar
ADLAR = {
    "tr": "Türkçe", "en": "İngilizce", "ru": "Rusça", "de": "Almanca", "fr": "Fransızca", "es": "İspanyolca",
    "it": "İtalyanca", "ar": "Arapça", "uk": "Ukraynaca", "hi": "Hintçe", "nl": "Felemenkçe", "sv": "İsveççe",
    "da": "Danca", "fi": "Fince", "cs": "Çekçe", "hu": "Macarca", "ro": "Rumence", "id": "Endonezce", "vi": "Vietnamca",
    "pl": "Lehçe", "ja": "Japonca", "ko": "Korece", "zh": "Çince", "th": "Tayca", "pt": "Portekizce", "el": "Yunanca",
    "bg": "Bulgarca", "he": "İbranice", "fa": "Farsça", "no": "Norveççe",
}

# İngilizceden hedefe modeller (konuşma çevirisi ve İngilizce dışı altyazı hedefleri)
_EN_HEDEF = {
    "ru": "onnx-community", "de": "onnx-community", "fr": "onnx-community", "es": "onnx-community", "ar": "onnx-community",
    "nl": "onnx-community", "it": "Xenova", "uk": "Xenova", "hi": "Xenova", "sv": "Xenova", "da": "Xenova", "fi": "Xenova",
    "cs": "Xenova", "hu": "Xenova", "ro": "Xenova", "id": "Xenova", "vi": "Xenova",
}
# Kaynaktan İngilizceye modeller (altyazıda duyulan dil)
_KAYNAK_EN = {
    "de": "onnx-community", "es": "onnx-community", "fr": "onnx-community", "it": "onnx-community", "ru": "onnx-community",
    "pl": "onnx-community", "nl": "onnx-community", "sv": "onnx-community", "da": "onnx-community", "fi": "onnx-community",
    "ar": "onnx-community", "ja": "onnx-community", "zh": "onnx-community", "vi": "onnx-community", "uk": "Xenova",
    "cs": "Xenova", "hu": "Xenova", "hi": "Xenova", "ko": "Xenova", "id": "Xenova", "th": "Xenova",
}

CEVIRI_DEPOLARI: dict[tuple[str, str], str] = {
    ("tr", "en"): "onnx-community/opus-mt-tc-big-tr-en",
    ("en", "tr"): "onnx-community/opus-mt-tc-big-en-tr",
    ("mul", "en"): "onnx-community/opus-mt-mul-en",       # özel modeli olmayan diller için yedek (kalitesi düşük)
    **{("en", d): f"{o}/opus-mt-en-{d}" for d, o in _EN_HEDEF.items()},
    **{(d, "en"): f"{o}/opus-mt-{d}-en" for d, o in _KAYNAK_EN.items()},
}

# Konuşma çevirisinin hedefleri: İngilizce + İngilizceden modeli olanlar (hepsini Supertonic seslendirir)
KONUSMA_HEDEFLERI = ["en", "ru", "de", "fr", "es", "it", "ar", "uk", "nl", "sv", "da", "fi", "cs", "hu", "ro", "hi", "id", "vi"]
# Altyazı hedefleri: Türkçe (varsayılan), İngilizce ve İngilizceden modeli olanlar
ALTYAZI_HEDEFLERI = ["tr", "en", *[d for d in KONUSMA_HEDEFLERI if d != "en"]]


def ad(kod: str) -> str:
    return ADLAR.get(kod, kod)


def dogrudan_var(kaynak: str) -> bool:
    """Bu dilin dile özel çeviri modeli var mı (yoksa düşük kaliteli çok dilli yedek kullanılır)."""
    return kaynak == "en" or (kaynak, "en") in CEVIRI_DEPOLARI


def ceviri_zinciri(kaynak: str, hedef: str) -> list[tuple[str, str]]:
    """kaynak → hedef için sırayla kullanılacak model çiftleri."""
    if kaynak == hedef:
        return []
    if (kaynak, hedef) in CEVIRI_DEPOLARI:
        return [(kaynak, hedef)]
    ilk = kaynak if (kaynak, "en") in CEVIRI_DEPOLARI else "mul"
    if kaynak == "en":
        return [("en", hedef)]
    return [(ilk, "en")] + ([] if hedef == "en" else [("en", hedef)])
