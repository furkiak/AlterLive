"""Uygulama giriş noktası ve ana pencere (sıvı cam görünümü, kenar çubuğu, sistem tepsisi, kısayollar)."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QScrollArea, QSlider, QStackedWidget, QSystemTrayIcon, QTextBrowser,
                               QVBoxLayout, QWidget)

from .. import __version__
from ..core.ayarlar import Ayarlar
from ..core.modeller import KOK, MODELLER, toplu_indir
from . import tema
from .kisayol import KISAYOLLAR, KisayolYoneticisi
from .ortak import Isci

log = logging.getLogger(__name__)


def uygulama_ikonu(boyut: int = 256) -> QIcon:
    """Gradyan "squircle" üzerinde iki yarım yüz: biri dolu, biri çizgi (dönüşüm)."""
    pm = QPixmap(boyut, boyut)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = QRectF(boyut * 0.04, boyut * 0.04, boyut * 0.92, boyut * 0.92)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, QColor("#3b9bff"))
    g.setColorAt(1, QColor("#8e3bd1"))
    yol = QPainterPath()
    yol.addRoundedRect(r, boyut * 0.24, boyut * 0.24)
    p.fillPath(yol, g)
    parlak = QLinearGradient(0, r.top(), 0, r.center().y())
    parlak.setColorAt(0, QColor(255, 255, 255, 90))
    parlak.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillPath(yol, parlak)
    yuz = QRectF(boyut * 0.27, boyut * 0.22, boyut * 0.46, boyut * 0.56)
    sol = QPainterPath()
    sol.moveTo(yuz.center().x(), yuz.top())
    sol.arcTo(yuz, 90, 180)
    sol.closeSubpath()
    p.fillPath(sol, QColor("white"))
    p.setPen(QPen(QColor("white"), boyut * 0.045))
    p.drawArc(yuz, -90 * 16, 180 * 16)
    p.end()
    return QIcon(pm)


def _glif_ikonu(kod: str, renk: str, boyut: int = 20) -> QIcon:
    pm = QPixmap(boyut * 2, boyut * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    f = tema.ikon_yazisi()
    f.setPixelSize(int(boyut * 1.5))
    p.setFont(f)
    p.setPen(QColor(renk))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, kod)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


class Sayfa(QWidget):
    """Başlık + alt başlık + içerik."""

    def __init__(self, baslik: str, alt: str, icerik: QWidget, kaydir: bool = False):
        super().__init__()
        k = QVBoxLayout(self)
        k.setContentsMargins(8, 4, 8, 4)
        b = QLabel(baslik)
        b.setObjectName("baslik")
        k.addWidget(b)
        if alt:
            a = QLabel(alt)
            a.setObjectName("altbaslik")
            a.setWordWrap(True)
            k.addWidget(a)
        k.addSpacing(6)
        if kaydir:
            alan = QScrollArea()
            alan.setWidgetResizable(True)
            alan.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            alan.setWidget(icerik)
            k.addWidget(alan, 1)
        else:
            k.addWidget(icerik, 1)
        self.icerik = icerik


class AyarlarSekme(QWidget):
    def __init__(self, ayarlar: Ayarlar, pencere: AnaPencere, parent=None):
        super().__init__(parent)
        from ..core.egitim_ortami import egitim_ortami_adi
        from ..runtime.onnx import kurulu_saglayicilar, secili_saglayici
        self.ay = ayarlar
        self.pencere = pencere
        k = QVBoxLayout(self)
        k.setSpacing(4)

        g = QGroupBox("Görünüm")
        f = QFormLayout(g)
        self.gorunum = QComboBox()
        for anahtar, ad in (("koyu", "Koyu"), ("acik", "Açık"), ("sistem", "Sistemle aynı")):
            self.gorunum.addItem(ad, anahtar)
        self.gorunum.setCurrentIndex(max(0, self.gorunum.findData(self.ay.gorunum)))
        self.gorunum.currentIndexChanged.connect(self._gorunum)
        f.addRow("Tema", self.gorunum)
        saydam = QHBoxLayout()
        buzlu = QLabel("Buzlu")
        buzlu.setObjectName("ikincil")
        net = QLabel("Şeffaf")
        net.setObjectName("ikincil")
        self.saydamlik = QSlider(Qt.Orientation.Horizontal)
        self.saydamlik.setRange(0, 100)
        self.saydamlik.setValue(int(self.ay.saydamlik * 100))
        self._saydam_zaman = QTimer(self)
        self._saydam_zaman.setSingleShot(True)
        self._saydam_zaman.timeout.connect(self._saydamlik_uygula)
        self.saydamlik.valueChanged.connect(lambda _: self._saydam_zaman.start(90))
        saydam.addWidget(buzlu)
        saydam.addWidget(self.saydamlik, 1)
        saydam.addWidget(net)
        f.addRow("Cam saydamlığı", saydam)
        self.masaustu = QCheckBox("Masaüstü camın arkasından görünsün (Windows 11, yeniden başlatınca)")
        self.masaustu.setChecked(self.ay.masaustu_bulaniklik)
        self.masaustu.toggled.connect(self._masaustu)
        f.addRow(self.masaustu)
        k.addWidget(g)

        g = QGroupBox("Donanım")
        f = QFormLayout(g)
        self.saglayici = QComboBox()
        self.saglayici.addItem("Otomatik (en hızlısı)", "otomatik")
        for s in kurulu_saglayicilar():
            self.saglayici.addItem({"directml": "DirectML (AMD / NVIDIA / Intel)", "cuda": "CUDA (NVIDIA)",
                                    "tensorrt": "TensorRT (NVIDIA, en hızlı)", "cpu": "CPU (yavaş)"}.get(s, s), s)
        self.saglayici.setCurrentIndex(max(0, self.saglayici.findData(self.ay.saglayici)))
        self.saglayici.currentIndexChanged.connect(self._saglayici)
        f.addRow("Çıkarım motoru", self.saglayici)
        f.addRow("Şu an kullanılan", QLabel(secili_saglayici()))
        f.addRow("Eğitim ortamı", QLabel(egitim_ortami_adi()))
        self.cozunurluk = QComboBox()
        for w, h in ((640, 480), (1280, 720), (1920, 1080)):
            self.cozunurluk.addItem(f"{w}×{h}", [w, h])
        self.cozunurluk.setCurrentIndex(max(0, self.cozunurluk.findData(self.ay.kamera_cozunurluk)))
        self.cozunurluk.currentIndexChanged.connect(self._cozunurluk)
        f.addRow("Kamera çözünürlüğü", self.cozunurluk)
        k.addWidget(g)

        g = QGroupBox("Davranış")
        f = QFormLayout(g)
        self.tepsi = QCheckBox("Çalışırken pencere kapatılınca sistem tepsisinde çalışmaya devam et")
        self.tepsi.setChecked(self.ay.tepsiye_kucult)
        self.tepsi.toggled.connect(lambda v: self._kaydet(tepsiye_kucult=v))
        f.addRow(self.tepsi)
        self.kisayol = QCheckBox("Sistem geneli kısayol tuşları (yeniden başlatınca)")
        self.kisayol.setChecked(self.ay.kisayollar)
        self.kisayol.toggled.connect(lambda v: self._kaydet(kisayollar=v))
        f.addRow(self.kisayol)
        liste = "<br>".join(f"<b>{g_}</b> — {a}" for a, g_, _, _ in KISAYOLLAR.values())
        kl = QLabel(liste)
        kl.setObjectName("ikincil")
        f.addRow(kl)
        k.addWidget(g)

        g = QGroupBox("Sözleşme ve lisans")
        f = QFormLayout(g)
        o = self.ay.sozlesme_onayi or {}
        f.addRow("Onaylayan", QLabel(o.get("ad_soyad", "—")))
        f.addRow("Tarih / sürüm", QLabel(f"{o.get('tarih', '—')} / {o.get('surum', '—')}"))
        surum = QLabel(f"AlterLive {__version__} — kod MIT; model ağırlıkları kendi lisanslarına tabi "
                       "(docs/MODEL_LISANSLARI.md)")
        surum.setWordWrap(True)
        f.addRow("Sürüm", surum)
        k.addWidget(g)

        g = QGroupBox("Destek")
        f = QFormLayout(g)
        dl = QHBoxLayout()
        rapor = QPushButton("Tanılama raporu oluştur…")
        rapor.clicked.connect(self._tanilama)
        gunluk = QPushButton("Günlük klasörünü aç")
        gunluk.clicked.connect(self._gunluk_ac)
        dl.addWidget(rapor)
        dl.addWidget(gunluk)
        dl.addStretch(1)
        f.addRow(dl)
        a = QLabel("Hata bildirirken raporu ekle. Rapor sürümleri, ekran kartını, kurulum durumunu ve son günlüğü içerir; "
                   "profil adları, adın ve kişisel klasör yolların çıkarılır. Hiçbir şey otomatik gönderilmez.")
        a.setObjectName("ikincil")
        a.setWordWrap(True)
        f.addRow(a)
        k.addWidget(g)
        k.addStretch()

    def _tanilama(self):
        from datetime import datetime
        from pathlib import Path
        from ..core import tanilama
        klasor = Path.home() / "Desktop"
        oneri = (klasor if klasor.exists() else Path.home()) / f"alterlive_tanilama_{datetime.now():%Y%m%d_%H%M}.txt"
        yol, _ = QFileDialog.getSaveFileName(self, "Tanılama raporunu kaydet", str(oneri), "Metin dosyası (*.txt)")
        if not yol:
            return
        try:
            tanilama.kaydet(yol)
        except OSError as e:
            QMessageBox.critical(self, "Kaydedilemedi", f"{yol}\n\n{e}")
            return
        QMessageBox.information(self, "Rapor hazır", f"Rapor kaydedildi:\n{yol}\n\nGöndermeden önce açıp göz atabilirsin.")

    def _gunluk_ac(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from ..core.tanilama import GUNLUK_KLASORU
        GUNLUK_KLASORU.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(GUNLUK_KLASORU)))

    def _kaydet(self, **d):
        for a, v in d.items():
            setattr(self.ay, a, v)
        self.ay.kaydet()

    def _gorunum(self):
        self._kaydet(gorunum=self.gorunum.currentData())
        self.pencere.tema_uygula()

    def _saydamlik_uygula(self):
        self._kaydet(saydamlik=self.saydamlik.value() / 100)
        self.pencere.tema_uygula()

    def _masaustu(self, v: bool):
        self._kaydet(masaustu_bulaniklik=v)
        QMessageBox.information(self, "Yeniden başlat", "Bu değişiklik uygulama yeniden başlatılınca geçerli olur.")

    def _saglayici(self):
        self._kaydet(saglayici=self.saglayici.currentData())
        QMessageBox.information(self, "Yeniden başlat", "Değişiklik uygulama yeniden başlatılınca geçerli olur.")

    def _cozunurluk(self):
        self._kaydet(kamera_cozunurluk=self.cozunurluk.currentData())


SAYFALAR = [
    # anahtar, kenar adı, glif (Segoe Fluent Icons), başlık, alt başlık
    ("canli", "Canlı", "", "Canlı", "Kamera ve mikrofonunu seçtiğin profillere dönüştür; sonuç sanal kamera ve "
                                          "sanal mikrofon olarak tüm uygulamalarda görünür."),
    ("altyazi", "Altyazı", "\uE7F0", "Altyazı", "Hoparlörden çıkan her konuşmanın çevirisini ekranda gör: video, "
                                                  "toplantı, yayın. Her şey bu bilgisayarda çalışır."),
    ("yuz", "Yüz profilleri", "", "Yüz profilleri", "Resim ve videolardan yüz profili oluştur; istersen kişiye "
                                                          "özel modelle eğit."),
    ("ses", "Ses profilleri", "", "Ses profilleri", "Kayıtlardan ses profili eğit: Hızlı, Standart veya "
                                                          "Profesyonel."),
    ("studyo", "Kayıt stüdyosu", "", "Kayıt stüdyosu", "Eğitim için doğru kaydı buradan al: okuma metni, seviye "
                                                             "göstergesi ve poz yönergeleri."),
    ("rehber", "Rehber", "\uE82D", "Rehber", "Modeller nasıl eğitilir, kayıt nasıl alınır, özellikler nasıl kullanılır."),
    ("dogrula", "Filigran doğrula", "", "Filigran doğrula", "Bir dosyanın bu araçla üretilip üretilmediğini "
                                                                  "görünmez imzadan kontrol et."),
    ("kurulum", "Kurulum", "", "Kurulum", "Sanal kamera, sanal mikrofon, modeller ve hızlı eğitim ortamı."),
    ("ayarlar", "Ayarlar", "", "Ayarlar", ""),
    ("sozlesme", "Sözleşme", "", "Rıza ve Sorumluluk Sözleşmesi", ""),
]


class AnaPencere(QMainWindow):
    def __init__(self, ayarlar: Ayarlar, palet: tema.Palet):
        super().__init__()
        from .altyazi_sayfa import AltyaziSayfasi
        from .canli import CanliSekme
        from .dogrula import DogrulaSayfasi
        from .kurulum_sayfa import KurulumSayfasi
        from .rehber import RehberSayfasi
        from .ses_sekme import SesSekme
        from .studyo import StudyoSayfasi
        from .yuz_sekme import YuzSekme
        self.ay = ayarlar
        self.palet = palet
        self._cikiyor = False
        self.setWindowTitle("AlterLive")
        self.setWindowIcon(uygulama_ikonu())
        self.resize(1460, 900)
        if ayarlar.masaustu_bulaniklik:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.zemin = tema.CamZemin(palet)
        self.zemin.masaustu_saydam = ayarlar.masaustu_bulaniklik
        ana = QHBoxLayout(self.zemin)
        ana.setContentsMargins(14, 14, 14, 14)
        ana.setSpacing(14)

        kenar = QVBoxLayout()
        logo = QHBoxLayout()
        ikon = QLabel()
        ikon.setPixmap(uygulama_ikonu().pixmap(34, 34))
        ad = QLabel(f"<b style='font-size:12.5pt'>AlterLive</b><br><span style='font-size:8.5pt'>sürüm "
                    f"{__version__}</span>")
        logo.addWidget(ikon)
        logo.addWidget(ad, 1)
        kenar.addLayout(logo)
        kenar.addSpacing(6)
        self.kenar = QListWidget()
        self.kenar.setObjectName("kenar")
        self.kenar.setFixedWidth(232)
        self.kenar.setIconSize(QSize(20, 20))
        self.kenar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        kenar.addWidget(self.kenar, 1)
        self.durum_hap = QLabel("●  Kapalı")
        self.durum_hap.setObjectName("ikincil")
        self.durum_hap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        kenar.addWidget(self.durum_hap)
        ana.addLayout(kenar)

        self.yigin = QStackedWidget()
        ana.addWidget(self.yigin, 1)
        self.setCentralWidget(self.zemin)

        self.canli = CanliSekme(ayarlar, kurulum_ac=lambda: self.git("kurulum"))
        self.yuz = YuzSekme(ayarlar, self.canli.yenile)
        self.ses = SesSekme(ayarlar, self.canli.yenile)
        self.studyo = StudyoSayfasi()
        self.studyo.ses_hazir.connect(lambda d: (self.git("ses"), self.ses.yeni_dosyalarla(d)))
        self.studyo.yuz_hazir.connect(lambda d: (self.git("yuz"), self.yuz.yeni_dosyalarla(d)))
        self.kurulum = KurulumSayfasi(ayarlar)
        self.altyazi = AltyaziSayfasi(ayarlar)
        self.altyazi.ayar_ac = lambda: self.git("altyazi")
        self.rehber = RehberSayfasi()
        self.rehber.git.connect(self.git)
        sozlesme = QTextBrowser()
        sozlesme.setOpenExternalLinks(True)
        sozlesme.setMarkdown((KOK / "docs" / "RIZA_SOZLESMESI.md").read_text(encoding="utf-8"))
        icerikler = {"canli": (self.canli, False), "yuz": (self.yuz, False), "ses": (self.ses, False),
                     "studyo": (self.studyo, False), "altyazi": (self.altyazi, True), "rehber": (self.rehber, False),
                     "dogrula": (DogrulaSayfasi(), True),
                     "kurulum": (self.kurulum, True), "ayarlar": (AyarlarSekme(ayarlar, self), True),
                     "sozlesme": (sozlesme, False)}
        self._sira = []
        for anahtar, kenar_ad, glif, baslik, alt in SAYFALAR:
            w, kaydir = icerikler[anahtar]
            self.yigin.addWidget(Sayfa(baslik, alt, w, kaydir))
            it = QListWidgetItem(kenar_ad)
            it.setData(Qt.ItemDataRole.UserRole, glif)
            self.kenar.addItem(it)
            self._sira.append(anahtar)
        self._ikonlari_boya()
        self.kenar.currentRowChanged.connect(self.yigin.setCurrentIndex)
        self.kenar.setCurrentRow(0)

        self._tepsi_kur()
        self._kisayollar = None
        if ayarlar.kisayollar:
            self._kisayollar = KisayolYoneticisi(QApplication.instance())
            self._kisayollar.tetiklendi.connect(self._kisayol)
        self._durum_zaman = QTimer(self)
        self._durum_zaman.timeout.connect(self._durum_guncelle)
        self._durum_zaman.start(700)

    # ------------------------------------------------------------ gezinme / tema
    def git(self, anahtar: str):
        self.kenar.setCurrentRow(self._sira.index(anahtar))
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _ikonlari_boya(self):
        renk = "#f5f5f7" if self.palet.koyu else "#1d1d1f"
        for i in range(self.kenar.count()):
            it = self.kenar.item(i)
            it.setIcon(_glif_ikonu(it.data(Qt.ItemDataRole.UserRole), renk))

    def tema_uygula(self):
        self.palet = tema.uygula(QApplication.instance(), self.ay.gorunum, self.ay.saydamlik)
        self.zemin.palet_ayarla(self.palet)
        tema.pencere_suslesi(self, self.palet.koyu, self.ay.masaustu_bulaniklik)
        self._ikonlari_boya()

    def showEvent(self, e):
        super().showEvent(e)
        tema.pencere_suslesi(self, self.palet.koyu, self.ay.masaustu_bulaniklik)

    # ------------------------------------------------------------ tepsi ve kısayollar
    def _tepsi_kur(self):
        self.tepsi = QSystemTrayIcon(uygulama_ikonu(), self)
        self.tepsi.setToolTip("AlterLive")
        menu = QMenu()
        menu.addAction("Pencereyi göster", lambda: self.git(self._sira[self.kenar.currentRow()]))
        menu.addSeparator()
        self._t_baslat = menu.addAction("Başlat", lambda: self.canli.kisayol("baslat"))
        self._t_goruntu = QAction("Görüntü dönüşümü", menu, checkable=True)
        self._t_goruntu.triggered.connect(lambda v: self.canli.goruntu_ac.setChecked(v))
        self._t_ses = QAction("Ses dönüşümü", menu, checkable=True)
        self._t_ses.triggered.connect(lambda v: self.canli.ses_ac.setChecked(v))
        menu.addAction(self._t_goruntu)
        menu.addAction(self._t_ses)
        self._t_altyazi = QAction("Altyazı", menu, checkable=True)
        self._t_altyazi.triggered.connect(lambda _: self.altyazi.degistir())
        menu.addAction(self._t_altyazi)
        menu.addSeparator()
        menu.addAction("Çıkış", self.cik)
        menu.aboutToShow.connect(self._tepsi_menusu_guncelle)
        self.tepsi.setContextMenu(menu)
        self.tepsi.activated.connect(
            lambda neden: self.git(self._sira[self.kenar.currentRow()])
            if neden == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self._tepsi_menu = menu
        self.tepsi.show()

    def _tepsi_menusu_guncelle(self):
        self._t_baslat.setText("Durdur" if self.canli.calisiyor() else "Başlat")
        self._t_goruntu.setChecked(self.canli.goruntu_ac.isChecked())
        self._t_ses.setChecked(self.canli.ses_ac.isChecked())
        self._t_altyazi.setChecked(self.altyazi.calisiyor())

    def _kisayol(self, eylem: str):
        if eylem == "altyazi":
            self.altyazi.degistir()
            return
        self.canli.kisayol(eylem)
        g, s = self.canli.goruntu_ac.isChecked(), self.canli.ses_ac.isChecked()
        metin = {"baslat": "Başlatılıyor / durduruluyor",
                 "goruntu": f"Görüntü dönüşümü {'açık' if g else 'kapalı'}",
                 "ses": f"Ses dönüşümü {'açık' if s else 'kapalı'}",
                 "orijinal": "Dönüşümler " + ("açık" if g or s else "kapalı (gerçek görüntü ve ses)")}[eylem]
        self.tepsi.showMessage("AlterLive", metin, QSystemTrayIcon.MessageIcon.Information, 1500)

    def _durum_guncelle(self):
        if self.canli.calisiyor() or self.altyazi.calisiyor():
            g, s = self.canli.goruntu_ac.isChecked(), self.canli.ses_ac.isChecked()
            parca = [x for x, acik in (("görüntü", g), ("ses", s)) if acik] if self.canli.calisiyor() else []
            if self.altyazi.calisiyor():
                parca.append("altyazı")
            self.durum_hap.setText("●  Canlı: " + (" + ".join(parca) if parca else "dönüşüm kapalı"))
            self.durum_hap.setStyleSheet(f"color: {tema.YESIL if parca else tema.TURUNCU};")
        else:
            self.durum_hap.setText("●  Kapalı")
            self.durum_hap.setStyleSheet("")

    # ------------------------------------------------------------ kapanış
    def closeEvent(self, olay):
        if not self._cikiyor and self.ay.tepsiye_kucult and (self.canli.calisiyor() or self.altyazi.calisiyor()) \
                and QSystemTrayIcon.isSystemTrayAvailable():
            olay.ignore()
            self.hide()
            self.tepsi.showMessage("AlterLive arka planda çalışıyor",
                                   "Dönüşüm veya altyazı sürüyor. Tepsi simgesinden açabilir veya çıkabilirsin.",
                                   QSystemTrayIcon.MessageIcon.Information, 3000)
            return
        self.canli.kapanirken()
        self.ses.kapanirken()
        self.altyazi.kapanirken()
        self.studyo.kapat()
        if self._kisayollar:
            self._kisayollar.kapat()
        self.tepsi.hide()
        super().closeEvent(olay)
        QApplication.instance().quit()

    def cik(self):
        self._cikiyor = True
        self.close()


def _modelleri_hazirla(app) -> bool:
    eksik = [m for m in MODELLER.values() if not m.istege_bagli and not m.yol.exists()]
    if not eksik:
        return True
    toplam = len(eksik)
    pencere = QDialog()
    pencere.setWindowTitle("İlk kurulum")
    pencere.setWindowIcon(uygulama_ikonu())
    k = QVBoxLayout(pencere)
    etiket = QLabel(f"Gerekli {toplam} model indiriliyor (yaklaşık 2 GB, bir kez)…")
    k.addWidget(etiket)
    pencere.resize(460, 120)
    sonuc = {"ok": False}

    def is_(ilerleme, iptal):
        ilerleme(0.0, "başlıyor")
        toplu_indir(eksik, lambda i, n, m: ilerleme(i / n, m.aciklama))
        return True

    isci = Isci(is_)
    isci.ilerleme.connect(lambda p, m: etiket.setText(f"İndiriliyor ({int(p * 100)}%): {m}"))
    isci.bitti.connect(lambda _: (sonuc.update(ok=True), pencere.accept()))
    isci.hata.connect(lambda m: (QMessageBox.critical(None, "İndirme hatası", m), pencere.reject()))
    isci.start()
    pencere.exec()
    return sonuc["ok"]


def main():
    from ..core.tanilama import gunluk_kur
    gunluk_kur()
    log.info("AlterLive %s başlıyor", __version__)
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    if sys.platform == "win32":                      # görev çubuğunda kendi simgemiz (python.exe'nin değil)
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AlterLive.Uygulama")
    app = QApplication(sys.argv)
    app.setApplicationName("AlterLive")
    app.setWindowIcon(uygulama_ikonu())
    app.setQuitOnLastWindowClosed(False)             # tepsiye küçülünce uygulama kapanmasın
    ayarlar = Ayarlar.yukle()
    palet = tema.uygula(app, ayarlar.gorunum, ayarlar.saydamlik)
    from ..runtime.onnx import saglayici_ayarla
    saglayici_ayarla(ayarlar.saglayici)
    if not ayarlar.sozlesme_onayi:
        from .diyaloglar import SozlesmeDiyalogu
        d = SozlesmeDiyalogu()
        if d.exec() != QDialog.DialogCode.Accepted:
            return 0
        ayarlar.sozlesme_onayi = d.onay()
        ayarlar.kaydet()
    if not _modelleri_hazirla(app):
        return 1
    p = AnaPencere(ayarlar, palet)
    p.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
