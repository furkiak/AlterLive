"""Eşzamanlı çeviri: Türkçe konuşma → metin → İngilizce → seslendirme → seçilen ses profiline dönüşüm.

Tasarım ve ölçümler: docs/SIMULTANE_CEVIRI_ARASTIRMA.md
"""
from __future__ import annotations

import os


def cpu_is_parcacigi(agir: bool = False) -> int:
    """ONNX Runtime'ın CPU iş parçacığı sayısı.

    Varsayılan ayar hibrit işlemcilerde tüm çekirdekleri kullanmaya çalışıp çok yavaşlıyor: i9-14900K'de
    6 iş parçacığı, varsayılana göre çeviriyi ~7 kat hızlandırdı; küçük çeviri modeli 8'den sonra yavaşlıyor.
    `agir`: Whisper çözücüsü gibi büyük modeller daha çok çekirdekten yararlanır (6 → 12: 343 → 252 ms).
    """
    return max(2, min(12 if agir else 6, (os.cpu_count() or 4) // 2))
