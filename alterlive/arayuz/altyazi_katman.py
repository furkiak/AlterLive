"""Ekrandaki altyazı katmanı: çerçevesiz, saydam, her şeyin üstünde ve tıklamaları altındaki pencereye geçirir.

Fare üst şeride gelince katman tıklanabilir olur: oradan sürüklenir, köşesinden boyutlanır; fare çıkınca yine geçirgendir.
"""
from __future__ import annotations

import ctypes
import sys
import time
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizeGrip, QVBoxLayout, QWidget

from ..core.ayarlar import Ayarlar

SERIT = 34
GWL_EXSTYLE, WS_EX_TRANSPARENT, WS_EX_LAYERED = -20, 0x20, 0x80000
SOLMA_SN = 0.6


@dataclass
class _Satir:
    parca: int
    metin: str
    ozgun: str
    son: bool
    t: float


class AltyaziKatmani(QWidget):
    durdur_istendi = Signal()
    ayar_istendi = Signal()

    def __init__(self, ayarlar: Ayarlar):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.ay = ayarlar
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("AlterLive Altyazı")
        self.setMinimumSize(320, 110)
        self._satirlar: list[_Satir] = []
        self._onizleme_son = 0.0
        self._etkin = False
        self._gecirgen_mi: bool | None = None
        self._surukle: QPoint | None = None

        k = QVBoxLayout(self)
        k.setContentsMargins(0, 0, 0, 0)
        self.serit = QWidget()
        self.serit.setFixedHeight(SERIT)
        s = QHBoxLayout(self.serit)
        s.setContentsMargins(10, 3, 6, 3)
        ipucu = QLabel("Sürükleyerek taşı")
        ipucu.setStyleSheet("color: white; background: transparent;")
        s.addWidget(ipucu, 1)
        for metin, sinyal in (("Ayarlar", self.ayar_istendi), ("Durdur", self.durdur_istendi)):
            d = QPushButton(metin)
            d.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            d.setStyleSheet("QPushButton { color: white; background: rgba(255,255,255,40); border: none; border-radius: 6px;"
                            " padding: 3px 10px; } QPushButton:hover { background: rgba(255,255,255,80); }")
            d.clicked.connect(sinyal)
            s.addWidget(d)
        k.addWidget(self.serit)
        k.addStretch(1)
        self.tutamac = QSizeGrip(self)
        self.tutamac.setFixedSize(18, 18)
        self._etkinlestir(False)

        self._konumu_yukle()
        self._zaman = QTimer(self)
        self._zaman.timeout.connect(self._tik)
        self._zaman.start(100)
        self._kayit = QTimer(self)
        self._kayit.setSingleShot(True)
        self._kayit.timeout.connect(self._konumu_kaydet)

    # ------------------------------------------------------------ konum
    def varsayilan_konum(self) -> QRect:
        e = QGuiApplication.primaryScreen().availableGeometry()
        g, y = int(e.width() * 0.62), max(170, int(e.height() * 0.2))
        return QRect(e.center().x() - g // 2, e.bottom() - y - 50, g, y)

    def _konumu_yukle(self):
        d = self.varsayilan_konum()
        k = self.ay.altyazi_konum
        if len(k) == 4 and all(isinstance(v, (int, float)) for v in k):
            r = QRect(*[int(v) for v in k])
            # ekran söküldüyse katman görünmez bir yerde kalmasın
            if any(e.availableGeometry().intersected(r).width() >= 100 and
                   e.availableGeometry().intersected(r).height() >= 50 for e in QGuiApplication.screens()):
                d = r
        self.setGeometry(d)

    def konumu_sifirla(self):
        self.setGeometry(self.varsayilan_konum())
        self.ay.altyazi_konum = []
        self.ay.kaydet()

    def _konumu_kaydet(self):
        g = self.geometry()
        self.ay.altyazi_konum = [g.x(), g.y(), g.width(), g.height()]
        self.ay.kaydet()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.tutamac.move(self.width() - 18, self.height() - 18)
        if self.isVisible():
            self._kayit.start(400)

    def moveEvent(self, e):
        super().moveEvent(e)
        if self.isVisible():
            self._kayit.start(400)

    # ------------------------------------------------------------ fare ve geçirgenlik
    def _gecirgen(self, acik: bool):
        if self._gecirgen_mi == acik or sys.platform != "win32":
            return
        self._gecirgen_mi = acik
        u = ctypes.windll.user32
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        h = ctypes.c_void_p(int(self.winId()))
        s = u.GetWindowLongPtrW(h, GWL_EXSTYLE) | WS_EX_LAYERED
        s = s | WS_EX_TRANSPARENT if acik else s & ~WS_EX_TRANSPARENT
        u.SetWindowLongPtrW(h, GWL_EXSTYLE, s)

    def _etkinlestir(self, acik: bool):
        self._etkin = acik
        self.serit.setVisible(acik)
        self.tutamac.setVisible(acik)
        self._gecirgen(not acik)
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self._gecirgen_mi = None
        self._gecirgen(not self._etkin)

    def _fare_denetle(self):
        p = QCursor.pos() - self.geometry().topLeft()
        icinde = self.rect().contains(p)
        if not self._etkin and icinde and p.y() < SERIT:
            self._etkinlestir(True)
        elif self._etkin and not icinde and self._surukle is None:
            self._etkinlestir(False)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._surukle = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._surukle is not None:
            self.move(e.globalPosition().toPoint() - self._surukle)

    def mouseReleaseEvent(self, e):
        self._surukle = None

    # ------------------------------------------------------------ içerik
    def olay(self, o: dict):
        """Boru hattından gelen kısmi veya son altyazı."""
        s = _Satir(o["parca"], o["metin"], o.get("ozgun", ""), o["tur"] == "son", time.monotonic())
        for i in range(len(self._satirlar) - 1, -1, -1):
            if self._satirlar[i].parca == s.parca:
                self._satirlar[i] = s
                break
        else:
            self._satirlar.append(s)
        self._satirlar = self._satirlar[-max(1, self.ay.altyazi_satir):]
        self.update()

    def temizle(self):
        self._satirlar = []
        self.update()

    def onizle(self):
        """Görünüm ayarlanırken örnek metin."""
        self._onizleme_son = time.monotonic() + 4.0
        self.update()

    def _tik(self):
        self._fare_denetle()
        simdi = time.monotonic()
        kalan = [s for s in self._satirlar if simdi - s.t < self.ay.altyazi_kaybolma_sn]
        degisti = len(kalan) != len(self._satirlar)
        self._satirlar = kalan
        solan = any(simdi - s.t > self.ay.altyazi_kaybolma_sn - SOLMA_SN for s in kalan)
        if degisti or solan or (self._onizleme_son and simdi > self._onizleme_son):
            if self._onizleme_son and simdi > self._onizleme_son:
                self._onizleme_son = 0.0
            self.update()

    def _gorunen(self) -> list[_Satir]:
        if self._onizleme_son:
            t = time.monotonic()
            return [_Satir(-1, "Altyazı böyle görünecek", "This is how subtitles will look", True, t)]
        return self._satirlar

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if self._etkin:
            p.setPen(QPen(QColor(255, 255, 255, 110), 1, Qt.PenStyle.DashLine))
            p.setBrush(QColor(0, 0, 0, 50))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 170))
            p.drawRoundedRect(QRectF(1, 1, self.width() - 2, SERIT), 11, 11)
        ay = self.ay
        boyut = max(10, int(ay.altyazi_yazi_boyut))
        f = QFont(QGuiApplication.font())
        f.setPixelSize(boyut)
        f.setWeight(QFont.Weight.DemiBold)
        ko = QFont(f)
        ko.setPixelSize(max(10, int(boyut * 0.68)))
        ko.setWeight(QFont.Weight.Normal)
        bayrak = int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom | Qt.TextFlag.TextWordWrap)
        genislik = self.width() - 40
        alt = self.height() - 10
        ust_sinir = SERIT + 2 if self._etkin else 4
        simdi = time.monotonic()
        # en yeni satır altta: yer biterse eski satırlar sığmaz
        for s in reversed(self._gorunen()):
            kalan = ay.altyazi_kaybolma_sn - (simdi - s.t)
            saydam = 1.0 if s.parca < 0 else min(1.0, max(0.0, kalan / SOLMA_SN))
            parcalar = [(s.metin, f, QColor(ay.altyazi_yazi_renk))]
            if ay.altyazi_ozgun and s.ozgun and s.ozgun != s.metin:
                parcalar.append((s.ozgun, ko, QColor(ay.altyazi_yazi_renk)))
            kutular, h, g = [], 0, 0
            for metin, yazi, _ in parcalar:
                r = QFontMetrics(yazi).boundingRect(QRect(0, 0, genislik, 10000), bayrak, metin)
                kutular.append(r)
                h += r.height()
                g = max(g, r.width())
            if alt - h - 12 < ust_sinir:
                break
            arka = QColor(0, 0, 0, int(255 * ay.altyazi_arka_opak / 100 * saydam))
            if arka.alpha():
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(arka)
                p.drawRoundedRect(QRectF((self.width() - g) / 2 - 14, alt - h - 6, g + 28, h + 12), 10, 10)
            y = alt - h
            for (metin, yazi, renk), r in zip(parcalar, kutular):
                alan = QRect(20, y, genislik, r.height())
                self._yaz(p, alan, bayrak, metin, yazi, renk, saydam, 0.72 if yazi is ko else 1.0)
                y += r.height()
            alt -= h + 18
        p.end()

    def _yaz(self, p: QPainter, alan: QRect, bayrak: int, metin: str, yazi: QFont, renk: QColor, saydam: float, oran: float):
        p.setFont(yazi)
        kenar = QColor(self.ay.altyazi_kenar_renk)
        kenar.setAlphaF(saydam)
        k = max(1, round(yazi.pixelSize() / 16))
        p.setPen(kenar)
        for dx, dy in ((-k, 0), (k, 0), (0, -k), (0, k), (-k, -k), (k, k), (-k, k), (k, -k)):
            p.drawText(alan.translated(dx, dy), bayrak, metin)
        r = QColor(renk)
        r.setAlphaF(saydam * oran)
        p.setPen(r)
        p.drawText(alan, bayrak, metin)
