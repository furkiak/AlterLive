"""Sistem geneli kısayol tuşları (Windows RegisterHotKey) — uygulama arka plandayken de çalışır.

Görüntülü görüşme sırasında pencereye dönmeden dönüşümü açıp kapatmak için.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000

# eylem → (açıklama, Qt gösterimi, değiştirici, sanal tuş kodu)
KISAYOLLAR = {
    "goruntu": ("Görüntü dönüşümünü aç/kapat", "Ctrl+Alt+F", MOD_CONTROL | MOD_ALT, ord("F")),
    "ses": ("Ses dönüşümünü aç/kapat", "Ctrl+Alt+V", MOD_CONTROL | MOD_ALT, ord("V")),
    "orijinal": ("Tümünü kapat / aç (gerçek görüntü ve ses)", "Ctrl+Alt+O", MOD_CONTROL | MOD_ALT, ord("O")),
    "baslat": ("Başlat / Durdur", "Ctrl+Alt+S", MOD_CONTROL | MOD_ALT, ord("S")),
    "altyazi": ("Altyazıyı aç/kapat", "Ctrl+Alt+A", MOD_CONTROL | MOD_ALT, ord("A")),
}


class KisayolYoneticisi(QObject, QAbstractNativeEventFilter):
    tetiklendi = Signal(str)

    def __init__(self, app):
        QObject.__init__(self)
        QAbstractNativeEventFilter.__init__(self)
        self._kimlikler: dict[int, str] = {}
        self.basarisiz: list[str] = []
        if sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        for i, (eylem, (_, gosterim, mod, vk)) in enumerate(KISAYOLLAR.items(), start=0xB000):
            if user32.RegisterHotKey(None, i, mod | MOD_NOREPEAT, vk):
                self._kimlikler[i] = eylem
            else:                                   # başka bir uygulama aynı tuşu almış
                self.basarisiz.append(gosterim)
        app.installNativeEventFilter(self)

    def nativeEventFilter(self, olay_turu, mesaj):
        if olay_turu == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(mesaj))
            if msg.message == WM_HOTKEY and msg.wParam in self._kimlikler:
                self.tetiklendi.emit(self._kimlikler[msg.wParam])
                return True, 0
        return False, 0

    def kapat(self):
        if sys.platform == "win32":
            for i in self._kimlikler:
                ctypes.windll.user32.UnregisterHotKey(None, i)
        self._kimlikler.clear()
