"""Uygulama içinden kurulum: sanal kamera sürücüsü, sanal mikrofon kontrolü, ROCm eğitim ortamı, modeller.

Sanal kamera, Unity Capture DirectShow filtresidir (MIT, github.com/schellingb/UnityCapture). Kayıt için
regsvr32 yönetici olarak çalıştırılır; Windows bir kez yönetici izni (UAC) sorar.
"""
from __future__ import annotations

import ctypes
import functools
import os
import subprocess
import sys
import tempfile
import urllib.request
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from .egitim_ortami import ROCM_ORTAMI
from .diller import ad
from .modeller import KOK, MODELLER, altyazi_modelleri, ceviri_modelleri

SANAL_KAMERA_ADI = "AlterLive Camera"
ESKI_KAMERA_ADI = "Yuz Degistir Kamera"  # 0.6 öncesi kurulumların adı
UNITY_KLASOR = KOK / "kurulum" / "unitycapture"
UNITY_URL = "https://github.com/schellingb/UnityCapture/raw/master/Install"
UNITY_DLL = ("UnityCaptureFilter32.dll", "UnityCaptureFilter64.dll")
VB_CABLE_SAYFA = "https://vb-audio.com/Cable/"
_VIDEO_GIRIS_KATEGORI = r"CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance"


@dataclass
class Durum:
    hazir: bool
    ozet: str


# ------------------------------------------------------------------ sanal kamera
def sanal_kamera_durumu() -> Durum:
    if sys.platform != "win32":
        return Durum(False, "Yalnızca Windows'ta (macOS/Linux'ta OBS Virtual Camera kullanılır)")
    import winreg
    bulunan = []
    eski = False
    for gorunum in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, _VIDEO_GIRIS_KATEGORI, 0,
                                winreg.KEY_READ | gorunum) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    with winreg.OpenKey(k, winreg.EnumKey(k, i)) as alt:
                        try:
                            ad = winreg.QueryValueEx(alt, "FriendlyName")[0]
                        except OSError:
                            continue
                        if ad == SANAL_KAMERA_ADI:
                            bulunan.append("64 bit" if gorunum == winreg.KEY_WOW64_64KEY else "32 bit")
                        eski = eski or ad == ESKI_KAMERA_ADI
        except OSError:
            pass
    if len(bulunan) == 2:
        return Durum(True, f"Kurulu: \"{SANAL_KAMERA_ADI}\" (64 ve 32 bit uygulamalar)")
    if not bulunan and eski:
        return Durum(True, f"Eski adıyla kurulu (\"{ESKI_KAMERA_ADI}\"). Çalışır; yeni ad için yeniden kur.")
    if bulunan:
        return Durum(True, f"Kısmen kurulu ({bulunan[0]}). Tüm uygulamalar için yeniden kurun.")
    return Durum(False, "Kurulu değil: görüntü yalnızca önizlemede kalır")


def _yonetici_calistir(komutlar: list[str]) -> int:
    """Komutları tek bir yönetici izniyle (tek UAC penceresi) çalıştırır, bitmesini bekler, çıkış kodunu döner."""
    bat = Path(tempfile.gettempdir()) / "alterlive_kurulum.bat"
    bat.write_text("@echo off\r\n" + "\r\n".join(f"{k} || exit /b 1" for k in komutlar) + "\r\nexit /b 0\r\n",
                   encoding="ascii")

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    bilgi = SHELLEXECUTEINFOW()
    bilgi.cbSize = ctypes.sizeof(bilgi)
    bilgi.fMask = 0x00000040                                # SEE_MASK_NOCLOSEPROCESS
    bilgi.lpVerb = "runas"
    bilgi.lpFile = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
    bilgi.lpParameters = f'/c "{bat}"'
    bilgi.nShow = 0                                         # SW_HIDE
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(bilgi)):
        hata = ctypes.GetLastError()
        if hata == 1223:                                    # ERROR_CANCELLED: kullanıcı UAC'yi reddetti
            raise PermissionError("Yönetici izni verilmedi.")
        raise OSError(f"Yönetici olarak çalıştırılamadı (hata {hata}).")
    ctypes.windll.kernel32.WaitForSingleObject(bilgi.hProcess, 0xFFFFFFFF)
    kod = wintypes.DWORD()
    ctypes.windll.kernel32.GetExitCodeProcess(bilgi.hProcess, ctypes.byref(kod))
    ctypes.windll.kernel32.CloseHandle(bilgi.hProcess)
    return int(kod.value)


def _unity_indir() -> None:
    UNITY_KLASOR.mkdir(parents=True, exist_ok=True)
    for dll in UNITY_DLL:
        hedef = UNITY_KLASOR / dll
        if hedef.exists() and hedef.stat().st_size > 50_000:
            continue
        gecici = hedef.with_suffix(".part")
        with urllib.request.urlopen(f"{UNITY_URL}/{dll}", timeout=60) as yanit:
            gecici.write_bytes(yanit.read())
        if gecici.read_bytes()[:2] != b"MZ":
            gecici.unlink()
            raise RuntimeError(f"{dll} indirilemedi (beklenmeyen içerik).")
        gecici.replace(hedef)


def sanal_kamera_kur() -> Durum:
    _unity_indir()
    komutlar = [f'regsvr32 /s "{UNITY_KLASOR / ad}" "/i:UnityCaptureName={SANAL_KAMERA_ADI}"' for ad in UNITY_DLL]
    if _yonetici_calistir(komutlar) != 0:
        raise RuntimeError("regsvr32 başarısız oldu.")
    return sanal_kamera_durumu()


def sanal_kamera_kaldir() -> Durum:
    komutlar = [f'regsvr32 /u /s "{UNITY_KLASOR / ad}"' for ad in UNITY_DLL if (UNITY_KLASOR / ad).exists()]
    if komutlar and _yonetici_calistir(komutlar) != 0:
        raise RuntimeError("regsvr32 başarısız oldu.")
    return sanal_kamera_durumu()


# ------------------------------------------------------------------ sanal mikrofon
def sanal_mikrofon_durumu() -> Durum:
    try:
        from ..ses.motor import sanal_mikrofon_bul
        s = sanal_mikrofon_bul()
    except Exception as e:  # noqa: BLE001
        return Durum(False, f"Ses cihazları okunamadı: {e}")
    if s:
        return Durum(True, f"Kurulu: {s.ad}. Uygulamalarda mikrofon olarak \"CABLE Output\" seçilir")
    return Durum(False, "VB-Audio Virtual Cable bulunamadı (ücretsiz, sürücü imzası nedeniyle ayrıca kurulur)")


# ------------------------------------------------------------------ ROCm eğitim ortamı
@functools.lru_cache(maxsize=1)
def ekran_kartlari() -> tuple[str, ...]:
    """Takılı ekran kartlarının adları. Windows API ile anında okunur (powershell ~0.3 sn sürüyordu)."""
    if sys.platform != "win32":
        return ()
    adlar: list[str] = []
    try:
        class _Aygit(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32),
                        ("DeviceString", wintypes.WCHAR * 128), ("StateFlags", wintypes.DWORD),
                        ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]
        i = 0
        while True:
            d = _Aygit()
            d.cb = ctypes.sizeof(d)
            if not ctypes.windll.user32.EnumDisplayDevicesW(None, i, ctypes.byref(d), 0):
                break
            if d.DeviceString and d.DeviceString not in adlar:
                adlar.append(d.DeviceString)
            i += 1
    except Exception:  # noqa: BLE001
        pass
    if not adlar:
        try:
            cikti = subprocess.run(["powershell", "-NoProfile", "-Command",
                                    "(Get-CimInstance Win32_VideoController).Name -join ';'"],
                                   capture_output=True, text=True, timeout=15,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            adlar = [a.strip() for a in cikti.strip().split(";") if a.strip()]
        except Exception:  # noqa: BLE001
            pass
    return tuple(adlar)


def amd_ekran_karti() -> str | None:
    return next((a for a in ekran_kartlari() if "radeon" in a.lower() or "amd" in a.lower()), None)


def rocm_durumu(kart: str | None) -> Durum:
    if (ROCM_ORTAMI / "alterlive_hazir").exists():
        return Durum(True, "Kurulu: eğitimler AMD ROCm ile çalışır (DirectML'den ~3 kat hızlı)")
    if (ROCM_ORTAMI / "Scripts").exists():
        return Durum(False, "Yarım kalmış kurulum: GPU doğrulanamadı. Yeniden kurun")
    if not kart:
        return Durum(False, "AMD ekran kartı yok: eğitim CUDA / DirectML ile çalışır")
    return Durum(False, f"Kurulu değil ({kart}). RX 7000 / 9000 için önerilir, ~4 GB indirir")


ROCM_BETIGI = KOK / "kurulum" / "egitim_rocm_kur.bat"


# ------------------------------------------------------------------ modeller
def model_durumu() -> Durum:
    eksik = [m for m in MODELLER.values() if not m.istege_bagli and not m.yol.exists()]
    toplam = sum(1 for m in MODELLER.values() if not m.istege_bagli)
    if not eksik:
        return Durum(True, f"Tüm modeller hazır ({toplam})")
    return Durum(False, f"{len(eksik)} model eksik")


def ceviri_durumu(hedef: str = "en") -> Durum:
    eksik = [m for m in ceviri_modelleri(hedef) if not m.yol.exists()]
    if not eksik:
        return Durum(True, f"Hazır ({ad(hedef)}): Canlı sayfasından açılabilir")
    return Durum(False, f"{ad(hedef)} için {len(eksik)} dosya eksik. İlk kullanımda otomatik de iner")


def altyazi_durumu(kaynak: str = "auto", hedef: str = "tr") -> Durum:
    eksik = [m for m in altyazi_modelleri(kaynak, hedef) if not m.yol.exists()]
    if not eksik:
        return Durum(True, "Hazır: Altyazı sayfasından açılabilir")
    return Durum(False, f"{len(eksik)} dosya eksik. İlk kullanımda otomatik de iner")
