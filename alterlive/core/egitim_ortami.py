"""Eğitim süreçlerinin hangi Python ile başlatılacağı.

Canlı motorlar ONNX Runtime ile her kartta çalışır; eğitim ise PyTorch'un arka ucuna bağlıdır. AMD kartlarda
DirectML ile eğitim yavaştır. AMD'nin resmi ROCm PyTorch'u yalnızca Python 3.12 ile gelir, bu yüzden ayrı bir
ortama (`.venv-rocm`, kurulum/egitim_rocm_kur.bat) kurulur. Kurulum betiği GPU'yu doğrulayınca `alterlive_hazir`
işaretini bırakır; işaret varsa eğitim o ortamda başlatılır (yoksa ROCm kartı göremeyip CPU'ya düşebilirdi).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .modeller import KOK

ROCM_ORTAMI = KOK / ".venv-rocm"


def egitim_python() -> str:
    """Öncelik: ALTERLIVE_EGITIM_PYTHON ortam değişkeni → .venv-rocm → uygulamanın kendi Python'u."""
    ozel = os.environ.get("ALTERLIVE_EGITIM_PYTHON")
    if ozel and Path(ozel).exists():
        return ozel
    # Arayüz pythonw ile açıldıysa eğitim de konsol penceresi açmadan çalışsın
    ad = "pythonw.exe" if Path(sys.executable).name.lower() == "pythonw.exe" else "python.exe"
    rocm = ROCM_ORTAMI / "Scripts" / ad
    if rocm.exists() and (ROCM_ORTAMI / "alterlive_hazir").exists():
        return str(rocm)
    return sys.executable


def egitim_ortami_adi() -> str:
    yol = Path(egitim_python())
    if yol.is_relative_to(ROCM_ORTAMI):
        return "ROCm (PyTorch, Python 3.12)"
    return "uygulama ortamı"
