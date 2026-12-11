""""Sıvı cam" (Liquid Glass) görünümü: macOS 26/27 tasarım dilinden esinlenen tema.

- Pencere arka planı: yumuşak renk lekelerinden oluşan canlı bir degrade (camın altında "kıran" bir şey olsun).
- Paneller: yarı saydam, yuvarlak köşeli, üst kenarı parlak (speküler) cam yüzeyler.
- Düğmeler hap biçiminde; anahtarlar macOS tarzı açma/kapama; kaydırıcılar ince iz + beyaz düğme.
- macOS 27'deki gibi bir "saydamlık" ayarı: camın ne kadar şeffaf olacağını belirler.
- Windows 11'de başlık çubuğu koyu/yuvarlak köşeli; isteğe bağlı masaüstü bulanıklığı (Acrylic).
"""
from __future__ import annotations

import ctypes
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QLinearGradient, QPainter, QPalette, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget

VURGU = "#0a84ff"          # macOS sistem mavisi
YESIL = "#30d158"
KIRMIZI = "#ff453a"
TURUNCU = "#ff9f0a"


@dataclass
class Palet:
    koyu: bool
    metin: str
    ikincil: str
    zemin: tuple            # degrade zemin renkleri
    lekeler: tuple          # (renk, x, y, yarıçap) — 0..1 göreli
    cam: tuple              # cam dolgu rengi (r, g, b)
    kenar: tuple            # cam kenar rengi (r, g, b)


KOYU = Palet(True, "#f5f5f7", "rgba(235,235,245,0.62)", ("#0b1020", "#141a33", "#1a1030"),
             (("#2a5bd7", 0.15, 0.10, 0.55), ("#8e3bd1", 0.85, 0.20, 0.50), ("#0f9d8f", 0.70, 0.95, 0.55),
              ("#d1406b", 0.05, 0.90, 0.40)), (255, 255, 255), (255, 255, 255))
ACIK = Palet(False, "#1d1d1f", "rgba(60,60,67,0.62)", ("#eef2ff", "#f6efff", "#eafaf6"),
             (("#7aa7ff", 0.15, 0.10, 0.55), ("#c79bff", 0.85, 0.20, 0.50), ("#7fe0cf", 0.70, 0.95, 0.55),
              ("#ffb3c7", 0.05, 0.90, 0.40)), (255, 255, 255), (255, 255, 255))


def palet(gorunum: str) -> Palet:
    if gorunum == "acik":
        return ACIK
    if gorunum == "koyu":
        return KOYU
    try:                                       # "sistem": Windows uygulama teması
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return ACIK if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else KOYU
    except OSError:
        return KOYU


# ------------------------------------------------------------------ küçük vektör çizimler (QSS url() için)
def _svg_klasoru(p: Palet) -> Path:
    d = Path(tempfile.gettempdir()) / "alterlive_tema" / ("koyu" if p.koyu else "acik")
    d.mkdir(parents=True, exist_ok=True)
    kapali_iz = "#3a3a3c" if p.koyu else "#d1d1d6"
    oku = "#ebebf5" if p.koyu else "#3c3c43"
    dosyalar = {
        "anahtar_acik.svg": f'<svg xmlns="http://www.w3.org/2000/svg" width="38" height="22"><rect width="38" height="22" '
                            f'rx="11" fill="{YESIL}"/><circle cx="27" cy="11" r="9" fill="#fff"/></svg>',
        "anahtar_kapali.svg": f'<svg xmlns="http://www.w3.org/2000/svg" width="38" height="22"><rect width="38" height="22" '
                              f'rx="11" fill="{kapali_iz}"/><circle cx="11" cy="11" r="9" fill="#fff"/></svg>',
        "anahtar_pasif.svg": f'<svg xmlns="http://www.w3.org/2000/svg" width="38" height="22"><rect width="38" height="22" '
                             f'rx="11" fill="{kapali_iz}" opacity="0.4"/><circle cx="11" cy="11" r="9" fill="#fff" '
                             f'opacity="0.5"/></svg>',
        "ok.svg": f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12"><path d="M2.5 4.5 6 8l3.5-3.5" '
                  f'stroke="{oku}" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>',
        "secim.svg": '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><circle cx="5" cy="5" r="3.2" '
                     'fill="#fff"/></svg>',
    }
    for ad, icerik in dosyalar.items():
        yol = d / ad
        if not yol.exists() or yol.read_text(encoding="utf-8") != icerik:
            yol.write_text(icerik, encoding="utf-8")
    return d


def _rgba(r: tuple, a: float) -> str:
    return f"rgba({r[0]},{r[1]},{r[2]},{max(0.0, min(1.0, a)):.3f})"


def qss(p: Palet, saydamlik: float) -> str:
    """saydamlik: 0 (buzlu, daha opak) .. 1 (çok şeffaf)."""
    t = max(0.0, min(1.0, saydamlik))
    if p.koyu:
        cam1, cam2 = 0.16 - 0.10 * t, 0.07 - 0.05 * t
        kenar, parlak = 0.14, 0.34
        alan = _rgba((255, 255, 255), 0.08 - 0.04 * t)
        alan_hover = _rgba((255, 255, 255), 0.14)
    else:
        cam1, cam2 = 0.78 - 0.40 * t, 0.55 - 0.35 * t
        kenar, parlak = 0.55, 0.95
        alan = _rgba((255, 255, 255), 0.70 - 0.30 * t)
        alan_hover = _rgba((255, 255, 255), 0.90)
    c, k = p.cam, p.kenar
    d = _svg_klasoru(p).as_posix()
    ince_kenar = _rgba((0, 0, 0), 0.10) if not p.koyu else _rgba(k, 0.12)
    return f"""
    * {{ color: {p.metin}; font-size: 10pt; }}
    QWidget#zemin {{ background: transparent; }}
    QLabel {{ background: transparent; }}
    QLabel#ikincil, QLabel#olcum {{ color: {p.ikincil}; }}
    QLabel#olcum {{ font-family: "Cascadia Mono", Consolas, monospace; font-size: 9pt; }}
    QLabel#baslik {{ font-size: 20pt; font-weight: 700; }}
    QLabel#altbaslik {{ color: {p.ikincil}; font-size: 10.5pt; }}
    QLabel#uyari {{ color: {TURUNCU}; }}
    QLabel#onizleme {{ background: {_rgba((0, 0, 0), 0.38 if p.koyu else 0.10)}; border-radius: 20px;
                       border: 1px solid {_rgba(k, kenar)}; border-top-color: {_rgba(k, parlak)}; color: {p.ikincil}; }}
    QSlider {{ min-height: 26px; }}
    QLabel#iyi {{ color: {YESIL}; }}
    QLabel#kotu {{ color: {KIRMIZI}; }}

    /* cam kartlar */
    QGroupBox, QFrame#kart {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {_rgba(c, cam1)}, stop:1 {_rgba(c, cam2)});
        border: 1px solid {_rgba(k, kenar)}; border-top-color: {_rgba(k, parlak)};
        border-radius: 18px; margin-top: 22px; padding: 14px 12px 12px 12px;
    }}
    QFrame#kart {{ margin-top: 0; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 16px; top: 2px; padding: 0 2px; color: {p.ikincil};
                        font-weight: 600; }}

    /* kenar çubuğu */
    QListWidget#kenar {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {_rgba(c, cam1 + 0.02)}, stop:1 {_rgba(c, cam2)});
        border: 1px solid {_rgba(k, kenar)}; border-top-color: {_rgba(k, parlak)};
        border-radius: 22px; padding: 10px 8px; outline: none;
    }}
    QListWidget#kenar::item {{ padding: 9px 12px; margin: 2px 0; border-radius: 12px; }}
    QListWidget#kenar::item:hover {{ background: {alan_hover}; }}
    QListWidget#kenar::item:selected {{ background: {_rgba((10, 132, 255), 0.85)}; color: white; }}

    /* düğmeler: hap */
    QPushButton {{
        background: {alan}; border: 1px solid {ince_kenar}; border-top-color: {_rgba(k, parlak * 0.7)};
        border-radius: 14px; padding: 7px 16px; min-height: 18px;
    }}
    QPushButton:hover {{ background: {alan_hover}; }}
    QPushButton:pressed {{ background: {_rgba((128, 128, 128), 0.25)}; }}
    QPushButton:disabled {{ color: {p.ikincil}; }}
    QPushButton:checked {{ background: {_rgba((48, 209, 88), 0.85)}; border-color: {_rgba((48, 209, 88), 0.9)};
                           color: white; }}
    QPushButton#birincil {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3b9bff, stop:1 {VURGU});
                            border: 1px solid {_rgba((255, 255, 255), 0.35)}; color: white; font-weight: 600; }}
    QPushButton#birincil:hover {{ background: #3b9bff; }}
    QPushButton#tehlike {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ff6961, stop:1 {KIRMIZI});
                           border: 1px solid {_rgba((255, 255, 255), 0.35)}; color: white; font-weight: 600; }}
    QToolButton {{ background: transparent; border: none; border-radius: 10px; padding: 4px; }}
    QToolButton:hover {{ background: {alan_hover}; }}

    /* giriş alanları */
    QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit, QTextBrowser, QListWidget {{
        background: {alan}; border: 1px solid {ince_kenar}; border-radius: 10px; padding: 5px 9px;
        selection-background-color: {VURGU}; selection-color: white;
    }}
    QListWidget#kenar {{ padding: 10px 8px; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox::down-arrow {{ image: url({d}/ok.svg); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {"#2c2c2e" if p.koyu else "#ffffff"}; border-radius: 10px;
                                   border: 1px solid {ince_kenar}; padding: 4px; outline: none; }}

    /* anahtarlar (onay kutuları macOS tarzı) */
    QCheckBox {{ spacing: 10px; background: transparent; }}
    QCheckBox::indicator {{ width: 38px; height: 22px; }}
    QCheckBox::indicator:unchecked {{ image: url({d}/anahtar_kapali.svg); }}
    QCheckBox::indicator:checked {{ image: url({d}/anahtar_acik.svg); }}
    QCheckBox::indicator:disabled {{ image: url({d}/anahtar_pasif.svg); }}
    QRadioButton {{ spacing: 8px; background: transparent; }}
    QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 1px solid {ince_kenar};
                               background: {alan}; }}
    QRadioButton::indicator:checked {{ background: {VURGU}; border-color: {VURGU}; image: url({d}/secim.svg); }}

    /* kaydırıcılar */
    QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {_rgba((128, 128, 128), 0.35)}; }}
    QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {VURGU}; }}
    QSlider::handle:horizontal {{ width: 20px; height: 20px; margin: -8px 0; border-radius: 10px; background: #ffffff;
                                  border: 1px solid {_rgba((0, 0, 0), 0.15)}; }}
    QProgressBar {{ background: {_rgba((128, 128, 128), 0.25)}; border: none; border-radius: 4px; height: 8px;
                    text-align: center; color: transparent; }}
    QProgressBar::chunk {{ background: {VURGU}; border-radius: 4px; }}

    /* kaydırma */
    QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
    QScrollBar::handle:vertical {{ background: {_rgba((128, 128, 128), 0.45)}; border-radius: 3px; min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
    QScrollBar::handle:horizontal {{ background: {_rgba((128, 128, 128), 0.45)}; border-radius: 3px; min-width: 30px; }}

    QToolTip {{ background: {"#2c2c2e" if p.koyu else "#ffffff"}; color: {p.metin}; border: 1px solid {ince_kenar};
                border-radius: 8px; padding: 6px; }}
    QMenu {{ background: {"#2c2c2e" if p.koyu else "#ffffff"}; border: 1px solid {ince_kenar}; border-radius: 10px;
             padding: 5px; }}
    QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {VURGU}; color: white; }}
    QDialog, QMessageBox {{ background: {"#1e1e22" if p.koyu else "#f5f5f7"}; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ background: {alan}; padding: 6px 16px; border-radius: 12px; margin: 2px; }}
    QTabBar::tab:selected {{ background: {VURGU}; color: white; }}
    """


def uygula(app: QApplication, gorunum: str = "koyu", saydamlik: float = 0.5) -> Palet:
    p = palet(gorunum)
    app.setStyle("Fusion")
    yazi = "Segoe UI Variable Text" if "Segoe UI Variable Text" in QFontDatabase.families() else "Segoe UI"
    app.setFont(QFont(yazi, 10))
    pal = QPalette()
    zemin = QColor("#1e1e22" if p.koyu else "#f5f5f7")
    for rol, renk in {
        QPalette.ColorRole.Window: zemin, QPalette.ColorRole.WindowText: QColor(p.metin),
        QPalette.ColorRole.Base: QColor("#2c2c2e" if p.koyu else "#ffffff"),
        QPalette.ColorRole.AlternateBase: QColor("#3a3a3c" if p.koyu else "#f2f2f7"),
        QPalette.ColorRole.Text: QColor(p.metin), QPalette.ColorRole.Button: QColor("#3a3a3c" if p.koyu else "#ffffff"),
        QPalette.ColorRole.ButtonText: QColor(p.metin), QPalette.ColorRole.Highlight: QColor(VURGU),
        QPalette.ColorRole.HighlightedText: QColor("#ffffff"),
        QPalette.ColorRole.PlaceholderText: QColor("#8e8e93"), QPalette.ColorRole.Link: QColor(VURGU),
    }.items():
        pal.setColor(rol, renk)
    app.setPalette(pal)
    app.setStyleSheet(qss(p, saydamlik))
    return p


class CamZemin(QWidget):
    """Camın arkasındaki canlı degrade zemin (renk lekeleri + hafif ışık)."""

    def __init__(self, p: Palet, parent=None):
        super().__init__(parent)
        self.setObjectName("zemin")
        self.p = p
        self.masaustu_saydam = False      # Acrylic açıkken zemin yarı saydam boyanır
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def palet_ayarla(self, p: Palet):
        self.p = p
        self.update()

    def paintEvent(self, _):
        p = self.p
        w, h = self.width(), self.height()
        boya = QPainter(self)
        boya.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, w, h)
        for i, renk in enumerate(p.zemin):
            r = QColor(renk)
            if self.masaustu_saydam:
                r.setAlphaF(0.55)
            g.setColorAt(i / (len(p.zemin) - 1), r)
        boya.fillRect(self.rect(), g)
        for renk, x, y, yari in p.lekeler:
            merkez = QPointF(x * w, y * h)
            rg = QRadialGradient(merkez, yari * max(w, h))
            c = QColor(renk)
            c.setAlphaF(0.55 if p.koyu else 0.65)
            rg.setColorAt(0, c)
            c2 = QColor(renk)
            c2.setAlphaF(0.0)
            rg.setColorAt(1, c2)
            boya.fillRect(QRectF(0, 0, w, h), rg)
        boya.end()


# ------------------------------------------------------------------ Windows 11 pencere süsleri
def pencere_suslesi(pencere: QWidget, koyu: bool, masaustu_bulaniklik: bool = False) -> bool:
    """Koyu başlık çubuğu, yuvarlak köşe ve isteğe bağlı Acrylic arka plan. Desteklenmezse sessizce geçer."""
    if sys.platform != "win32":
        return False
    try:
        hwnd = int(pencere.winId())
        dwm = ctypes.windll.dwmapi

        def ayarla(nitelik, deger):
            v = ctypes.c_int(deger)
            return dwm.DwmSetWindowAttribute(hwnd, nitelik, ctypes.byref(v), ctypes.sizeof(v)) == 0

        ayarla(20, 1 if koyu else 0)        # DWMWA_USE_IMMERSIVE_DARK_MODE
        ayarla(33, 2)                       # DWMWA_WINDOW_CORNER_PREFERENCE = DWMWCP_ROUND
        if masaustu_bulaniklik:
            class MARGINS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]
            dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))
            return ayarla(38, 3)            # DWMWA_SYSTEMBACKDROP_TYPE = DWMSBT_TRANSIENTWINDOW (Acrylic)
        ayarla(38, 1)                       # DWMSBT_NONE
        return False
    except Exception:  # noqa: BLE001
        return False


def ikon_yazisi() -> QFont:
    """Windows 11 simge yazı tipi (yoksa Windows 10'unki)."""
    for ad in ("Segoe Fluent Icons", "Segoe MDL2 Assets"):
        if ad in QFontDatabase.families():
            f = QFont(ad)
            f.setPixelSize(16)
            return f
    return QFont()
