"""Arayüz ortak parçaları: arka plan işçisi, görüntü dönüşümü, hata kutusu."""
from __future__ import annotations

import traceback

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QMessageBox


class Isci(QThread):
    """Uzun süren bir işi arka planda çalıştırır. fn(ilerleme_cb, iptal_cb) imzası beklenir."""
    ilerleme = Signal(float, str)
    bitti = Signal(object)
    hata = Signal(str)

    def __init__(self, fn, parent: QObject | None = None):
        super().__init__(parent)
        self._fn = fn
        self._iptal = False

    def iptal_et(self):
        self._iptal = True

    def run(self):
        try:
            sonuc = self._fn(lambda p, m="": self.ilerleme.emit(float(p), str(m)), lambda: self._iptal)
            self.bitti.emit(sonuc)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.hata.emit(f"{type(e).__name__}: {e}")


def bgr_pixmap(kare: np.ndarray, genislik: int | None = None, yukseklik: int | None = None) -> QPixmap:
    h, w = kare.shape[:2]
    kare = np.ascontiguousarray(kare)
    img = QImage(kare.data, w, h, kare.strides[0], QImage.Format.Format_BGR888).copy()
    pm = QPixmap.fromImage(img)
    if genislik and yukseklik:
        from PySide6.QtCore import Qt
        pm = pm.scaled(genislik, yukseklik, Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
    return pm


def anlasilir_ses_hatasi(e: Exception) -> str:
    """Motorun teknik hatasını kullanıcının yapabileceği bir şeye çevirir; teknik metin parantezde kalır."""
    m = str(e)
    if "PortAudio" in m or "querying device" in m or "Invalid device" in m:
        return f"Ses cihazı açılamadı. Cihaz çıkarılmış olabilir; Cihazlar bölümünden mikrofon ve çıkışı yeniden seç. ({m[:80]})"
    if any(k in m for k in ("Unpickling", "Weights only", "pickled", "FileNotFound", "PytorchStreamReader", "Invalid model")):
        return f"Ses profili bozuk veya eksik. Başka profil seç ya da profili yeniden eğit. ({m[:80]})"
    return m


def hata_goster(parent, baslik: str, mesaj: str):
    QMessageBox.critical(parent, baslik, mesaj)
