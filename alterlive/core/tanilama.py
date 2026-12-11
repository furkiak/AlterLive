"""Tanılama: hata bildirimine eklenecek sistem raporu ve uygulama günlüğü.

Rapor kişisel bilgi içermez: profil adları, rıza kaydındaki ad, kullanıcı klasörü yolu ve seçilen görsel yolu
çıkarılır. Altyazı ve çeviri metinleri zaten günlüğe yazılmaz.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import re
import sys
from dataclasses import asdict
from datetime import datetime
from importlib import metadata
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .modeller import KOK, MODELLER

GUNLUK_KLASORU = KOK / "logs"
GUNLUK = GUNLUK_KLASORU / "uygulama.log"
GIZLI_AYARLAR = {"sozlesme_onayi", "yuz_profili", "ses_profili", "arka_plan_gorsel"}
PAKETLER = ("numpy", "opencv-python", "onnxruntime", "onnxruntime-directml", "onnxruntime-gpu", "PySide6",
            "sounddevice", "pyvirtualcam", "PyAudioWPatch", "soxr", "sentencepiece", "torch", "torch-directml")


def gunluk_kur(seviye: int = logging.INFO) -> Path | None:
    """Konsola ve logs/uygulama.log dosyasına yazar (1 MB × 3 dosya). pythonw ile açılınca konsol yoktur."""
    bicim = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    kok = logging.getLogger()
    kok.setLevel(seviye)
    if sys.stderr is not None and not any(type(h) is logging.StreamHandler for h in kok.handlers):
        h = logging.StreamHandler()
        h.setFormatter(bicim)
        kok.addHandler(h)
    try:
        GUNLUK_KLASORU.mkdir(parents=True, exist_ok=True)
        if not any(isinstance(h, RotatingFileHandler) for h in kok.handlers):
            d = RotatingFileHandler(GUNLUK, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
            d.setFormatter(bicim)
            kok.addHandler(d)
        return GUNLUK
    except OSError:                # salt okunur klasör: günlüksüz devam
        return None


def gizle(metin: str) -> str:
    """Kullanıcı klasörü yolunu ve kullanıcı adını "~" / "<kullanıcı>" ile değiştirir."""
    ev = str(Path.home())
    for yol in {ev, ev.replace("\\", "/")}:
        metin = re.sub(re.escape(yol), "~", metin, flags=re.IGNORECASE)
    kullanici = os.environ.get("USERNAME") or os.environ.get("USER")
    if kullanici and len(kullanici) >= 3:
        metin = re.sub(rf"\b{re.escape(kullanici)}\b", "<kullanıcı>", metin, flags=re.IGNORECASE)
    return metin


def _surum(paket: str) -> str | None:
    try:
        return metadata.version(paket)
    except metadata.PackageNotFoundError:
        return None


def _bellek_gb() -> float | None:
    if sys.platform != "win32":
        return None
    import ctypes

    class _Durum(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    d = _Durum()
    d.dwLength = ctypes.sizeof(d)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(d)):
        return None
    return d.ullTotalPhys / 2 ** 30


def _guvenli(fn, varsayilan="?"):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 — rapor her durumda üretilsin
        return f"{varsayilan} ({type(e).__name__}: {e})"


def ayarlar_ozeti() -> dict:
    from .ayarlar import Ayarlar
    a = asdict(Ayarlar.yukle())
    for k in GIZLI_AYARLAR:
        if k in a:
            a[k] = "(gizlendi)" if a[k] else a[k]
    return a


def rapor(gunluk_satir: int = 300) -> str:
    from .. import __version__
    from . import kurulum
    from .egitim_ortami import egitim_ortami_adi
    s: list[str] = [f"# AlterLive tanılama raporu — {datetime.now():%Y-%m-%d %H:%M}", ""]
    s.append("## Sistem")
    s.append(f"- Sürüm: {__version__}")
    s.append(f"- Python: {sys.version.split()[0]} ({platform.architecture()[0]})")
    s.append(f"- İşletim sistemi: {platform.platform()}")
    s.append(f"- İşlemci: {platform.processor() or '?'} · {os.cpu_count()} mantıksal çekirdek")
    gb = _guvenli(_bellek_gb, None)
    s.append(f"- Bellek: {gb:.0f} GB" if isinstance(gb, float) else f"- Bellek: {gb}")
    s.append(f"- Ekran kartları: {', '.join(_guvenli(kurulum.ekran_kartlari, ())) or '?'}")

    def onnx():
        from ..runtime.onnx import kurulu_saglayicilar, secili_saglayici
        return f"kurulu: {', '.join(kurulu_saglayicilar())} · seçili: {secili_saglayici()}"
    s.append(f"- ONNX Runtime sağlayıcıları: {_guvenli(onnx)}")
    s.append(f"- Eğitim ortamı: {_guvenli(egitim_ortami_adi)}")
    s += ["", "## Paketler"]
    s += [f"- {p}: {v}" for p in PAKETLER if (v := _surum(p))]
    s += ["", "## Kurulum durumu"]
    for ad, fn in (("Sanal kamera", kurulum.sanal_kamera_durumu), ("Sanal mikrofon", kurulum.sanal_mikrofon_durumu),
                   ("Modeller", kurulum.model_durumu)):
        d = _guvenli(fn)
        s.append(f"- {ad}: {('hazır — ' if d.hazir else 'eksik — ') + d.ozet if hasattr(d, 'hazir') else d}")
    gerekli = [m for m in MODELLER.values() if not m.istege_bagli]
    eksik = [m.ad for m in gerekli if not m.yol.exists()]
    yarim = sorted(p.name for p in (KOK / "models").rglob("*.part")) if (KOK / "models").exists() else []
    istege = [m for m in MODELLER.values() if m.istege_bagli and m.yol.exists()]
    s.append(f"- Gerekli modeller: {len(gerekli) - len(eksik)}/{len(gerekli)}" + (f" · eksik: {', '.join(eksik)}" if eksik else ""))
    s.append(f"- İsteğe bağlı modeller (çeviri, altyazı): {len(istege)} dosya")
    if yarim:
        s.append(f"- Yarım inmiş dosyalar: {', '.join(yarim[:20])}")

    def cihazlar():
        from ..ses.motor import cihazlar as ses_cihazlari
        c = ses_cihazlari()
        return f"{sum(x.giris for x in c)} giriş, {sum(x.cikis for x in c)} çıkış"
    s.append(f"- Ses cihazları: {_guvenli(cihazlar)}")
    s += ["", "## Ayarlar (kişisel alanlar gizlendi)", "```json",
          gizle(json.dumps(_guvenli(ayarlar_ozeti, {}), ensure_ascii=False, indent=1)), "```"]
    s += ["", f"## Günlük (son {gunluk_satir} satır)", "```"]
    if GUNLUK.exists():
        satirlar = GUNLUK.read_text(encoding="utf-8", errors="replace").splitlines()[-gunluk_satir:]
        s += [gizle(x) for x in satirlar]
    else:
        s.append("(günlük dosyası yok)")
    s.append("```")
    return "\n".join(s) + "\n"


def kaydet(yol: Path | str) -> Path:
    yol = Path(yol)
    yol.write_text(rapor(), encoding="utf-8")
    return yol
