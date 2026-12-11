"""Altyazı sayfası: dinlenen her şeyin çevirisini ekranda gösterir, görünümünü ayarlar."""
from __future__ import annotations

import html
import logging

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QProgressBar, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget)
from PySide6.QtCore import Qt

from ..core import diller, modeller
from ..core.ayarlar import Ayarlar
from .altyazi_katman import AltyaziKatmani
from .dokum_kutusu import DokumKutusu
from .ortak import Isci, hata_goster

log = logging.getLogger(__name__)


class _Dinleyici(QThread):
    """Süreç durumunu arayüzü bekletmeden okur: model yüklenirken yanıt saniyeler sürebilir."""
    geldi = Signal(dict)

    def __init__(self, surec, parent=None):
        super().__init__(parent)
        self.surec = surec
        self._dur = False

    def run(self):
        while not self._dur:
            d = self.surec.durum()
            if d:
                self.geldi.emit(d)
                if d.get("bitti"):
                    return
            self.msleep(80)

    def durdur(self):
        self._dur = True
        self.wait(4000)


class AltyaziSayfasi(QWidget):
    durum_degisti = Signal()

    def __init__(self, ayarlar: Ayarlar, parent=None):
        super().__init__(parent)
        self.ay = ayarlar
        self.surec = None
        self._dinleyici: _Dinleyici | None = None
        self._isci: Isci | None = None
        self._kapaniyor = False
        self.katman = AltyaziKatmani(ayarlar)
        self.katman.durdur_istendi.connect(self.durdur)
        self.katman.ayar_istendi.connect(self._ayar_istendi)
        self.ayar_ac = None      # ana pencere bağlar

        k = QVBoxLayout(self)
        k.setSpacing(10)
        ust = QHBoxLayout()
        self.dugme = QPushButton("Altyazıyı başlat")
        self.dugme.setObjectName("birincil")
        self.dugme.clicked.connect(self.degistir)
        ust.addWidget(self.dugme)
        self.durum = QLabel("Kapalı")
        self.durum.setObjectName("ikincil")
        self.durum.setWordWrap(True)
        ust.addWidget(self.durum, 1)
        k.addLayout(ust)
        self.ilerleme = QProgressBar()
        self.ilerleme.setVisible(False)
        k.addWidget(self.ilerleme)
        self.son = QLabel("Video, toplantı, müzik ya da oyun: hoparlörden çıkan konuşma burada ve ekrandaki katmanda görünür.")
        self.son.setObjectName("kart")
        self.son.setWordWrap(True)
        self.son.setTextFormat(Qt.TextFormat.RichText)
        self.son.setContentsMargins(14, 10, 14, 10)
        self.son.setMinimumHeight(70)
        k.addWidget(self.son)
        self.dokum = DokumKutusu("Döküm", "altyazi")
        k.addWidget(self.dokum)

        g = QGroupBox("Dil ve kaynak")
        f = QFormLayout(g)
        self.hedef = QComboBox()
        for kod in diller.ALTYAZI_HEDEFLERI:
            self.hedef.addItem(diller.ad(kod), kod)
        self.hedef.setCurrentIndex(max(0, self.hedef.findData(self.ay.altyazi_hedef)))
        self.hedef.activated.connect(self._dil_degisti)
        f.addRow("Altyazı dili", self.hedef)
        self.kaynak = QComboBox()
        self.kaynak.addItem("Otomatik algıla", "auto")
        for kod in sorted({k_ for k_, _ in diller.CEVIRI_DEPOLARI if k_ != "mul"} | {"pt"}, key=diller.ad):
            self.kaynak.addItem(diller.ad(kod), kod)
        self.kaynak.setCurrentIndex(max(0, self.kaynak.findData(self.ay.altyazi_kaynak)))
        self.kaynak.activated.connect(self._dil_degisti)
        f.addRow("Dinlenen dil", self.kaynak)
        self.cihaz = QComboBox()
        self.cihaz.addItem("Varsayılan hoparlör (değişince takip eder)", "")
        try:
            from ..altyazi.yakalama import cikis_cihazlari
            for ad in cikis_cihazlari():
                self.cihaz.addItem(ad, ad)
        except Exception as e:  # noqa: BLE001 — Windows dışı veya ses sistemi yok
            log.warning("çıkış cihazları okunamadı: %s", e)
        i = self.cihaz.findData(self.ay.altyazi_cihaz)
        if i < 0 and self.ay.altyazi_cihaz:      # takılı olmayan cihaz seçimi kaybolmasın
            self.cihaz.addItem(f"{self.ay.altyazi_cihaz} (takılı değil)", self.ay.altyazi_cihaz)
            i = self.cihaz.count() - 1
        self.cihaz.setCurrentIndex(max(0, i))
        self.cihaz.activated.connect(self._cihaz_degisti)
        f.addRow("Dinlenen çıkış", self.cihaz)
        self.muzik = QCheckBox("Müzikli içerik (şarkı, fon müziği olan film): konuşma algılamayı ses düzeyiyle değiştir")
        self.muzik.setChecked(self.ay.altyazi_muzik)
        self.muzik.toggled.connect(self._muzik_degisti)
        f.addRow(self.muzik)
        k.addWidget(g)

        g = QGroupBox("Görünüm")
        f = QFormLayout(g)
        self.ozgun = QCheckBox("Özgün metni de göster")
        self.ozgun.setChecked(self.ay.altyazi_ozgun)
        self.ozgun.toggled.connect(lambda v: self._gorunum(altyazi_ozgun=v))
        f.addRow(self.ozgun)
        self.boyut = QSlider(Qt.Orientation.Horizontal)
        self.boyut.setRange(14, 72)
        self.boyut.setValue(self.ay.altyazi_yazi_boyut)
        self.boyut.valueChanged.connect(lambda v: self._gorunum(altyazi_yazi_boyut=v))
        f.addRow("Yazı boyutu", self.boyut)
        renkler = QHBoxLayout()
        self.yazi_renk = QPushButton("Yazı rengi")
        self.yazi_renk.clicked.connect(lambda: self._renk_sec("altyazi_yazi_renk"))
        self.kenar_renk = QPushButton("Kenar rengi")
        self.kenar_renk.clicked.connect(lambda: self._renk_sec("altyazi_kenar_renk"))
        renkler.addWidget(self.yazi_renk)
        renkler.addWidget(self.kenar_renk)
        renkler.addStretch(1)
        f.addRow("Renkler", renkler)
        self.arka = QSlider(Qt.Orientation.Horizontal)
        self.arka.setRange(0, 100)
        self.arka.setValue(self.ay.altyazi_arka_opak)
        self.arka.valueChanged.connect(lambda v: self._gorunum(altyazi_arka_opak=v))
        f.addRow("Arka plan koyuluğu", self.arka)
        self.satir = QSpinBox()
        self.satir.setRange(1, 5)
        self.satir.setValue(self.ay.altyazi_satir)
        self.satir.valueChanged.connect(lambda v: self._gorunum(altyazi_satir=v))
        f.addRow("Aynı anda cümle", self.satir)
        self.kaybolma = QDoubleSpinBox()
        self.kaybolma.setRange(1.0, 60.0)
        self.kaybolma.setSuffix(" sn")
        self.kaybolma.setValue(self.ay.altyazi_kaybolma_sn)
        self.kaybolma.valueChanged.connect(lambda v: self._gorunum(altyazi_kaybolma_sn=v))
        f.addRow("Ekranda kalma süresi", self.kaybolma)
        d = QPushButton("Katmanı varsayılan konuma al")
        d.clicked.connect(self.katman.konumu_sifirla)
        f.addRow(d)
        k.addWidget(g)
        ipucu = QLabel("Katman tıklamaları altındaki pencereye geçirir. Taşımak veya boyutlandırmak için fareyi katmanın üst "
                       "kenarına getir. Sesler bu bilgisayardan çıkmaz; tüm işlem yereldir. Tam ekran özel modda çalışan bazı "
                       "oyunlarda katman görünmez; pencereli tam ekran kullan.")
        ipucu.setObjectName("ikincil")
        ipucu.setWordWrap(True)
        k.addWidget(ipucu)
        k.addStretch(1)
        self._renkleri_boya()

    # ------------------------------------------------------------ ayarlar
    def _ayar_istendi(self):
        if self.ayar_ac:
            self.ayar_ac()

    def _kaydet(self, **d):
        for a, v in d.items():
            setattr(self.ay, a, v)
        self.ay.kaydet()

    def _gorunum(self, **d):
        self._kaydet(**d)
        self._renkleri_boya()
        if self.surec is None:
            self.katman.show()
        self.katman.onizle()
        if self.surec is None:
            QTimer.singleShot(4200, self._onizleme_bitti)

    def _onizleme_bitti(self):
        if self.surec is None and not self.katman._onizleme_son:
            self.katman.hide()

    def _renkleri_boya(self):
        for d, r in ((self.yazi_renk, self.ay.altyazi_yazi_renk), (self.kenar_renk, self.ay.altyazi_kenar_renk)):
            koyu = QColor(r).lightness() < 128
            d.setStyleSheet(f"background: {r}; color: {'white' if koyu else 'black'};")

    def _renk_sec(self, alan: str):
        r = QColorDialog.getColor(QColor(getattr(self.ay, alan)), self)
        if r.isValid():
            self._gorunum(**{alan: r.name()})

    def _dil_degisti(self, *_):
        self._kaydet(altyazi_hedef=self.hedef.currentData(), altyazi_kaynak=self.kaynak.currentData())
        if self.surec is not None:
            self.katman.temizle()
            self.surec.ayar(hedef=self.ay.altyazi_hedef, kaynak=self.ay.altyazi_kaynak)

    def _muzik_degisti(self, v: bool):
        self._kaydet(altyazi_muzik=v)
        if self.surec is not None:
            self.surec.ayar(muzik=v)

    def _cihaz_degisti(self, *_):
        self._kaydet(altyazi_cihaz=self.cihaz.currentData())
        if self.surec is not None:          # yakalama süreci yeni cihazla açılmalı
            self.durdur(sonra=self.baslat)

    # ------------------------------------------------------------ başlat / durdur
    def calisiyor(self) -> bool:
        return self.surec is not None

    def degistir(self):
        if self._isci is not None:
            return
        if self.surec is not None:
            self.durdur()
        else:
            self.baslat()

    def baslat(self):
        if self._isci is not None or self.surec is not None:
            return
        from ..altyazi.surec import AltyaziSureci
        hedef, kaynak, cihaz, muzik = (self.ay.altyazi_hedef, self.ay.altyazi_kaynak, self.ay.altyazi_cihaz,
                                       self.ay.altyazi_muzik)
        eksik = [m for m in modeller.altyazi_modelleri(kaynak, hedef) if not m.yol.exists()]

        def is_(ilerleme, iptal):
            if eksik:
                modeller.toplu_indir(eksik, lambda i, n, m: ilerleme(i / n, f"Model indiriliyor: {m.aciklama}"))
            ilerleme(1.0, "Modeller yükleniyor…")
            return AltyaziSureci(hedef, kaynak, muzik, cihaz)

        self.dugme.setEnabled(False)
        self.durum.setText("Başlatılıyor…")
        self.ilerleme.setVisible(bool(eksik))
        self.ilerleme.setValue(0)
        self._isci = Isci(is_, self)
        self._isci.ilerleme.connect(self._ilerleme)
        self._isci.bitti.connect(self._basladi)
        self._isci.hata.connect(self._baslamadi)
        self._isci.start()

    def _ilerleme(self, p: float, m: str):
        self.ilerleme.setValue(int(p * 100))
        self.durum.setText(m)

    def _basladi(self, surec):
        self._isci = None
        self.ilerleme.setVisible(False)
        self.dugme.setEnabled(True)
        if self._kapaniyor:
            surec.kapat()
            return
        self.surec = surec
        self.dugme.setText("Altyazıyı durdur")
        self.durum.setText("Dinleniyor…")
        self.katman.show()
        self._dinleyici = _Dinleyici(surec, self)
        self._dinleyici.geldi.connect(self._durum_geldi)
        self._dinleyici.start()
        self.durum_degisti.emit()

    def _baslamadi(self, m: str):
        self._isci = None
        self.ilerleme.setVisible(False)
        self.dugme.setEnabled(True)
        self.durum.setText("Kapalı")
        if not self._kapaniyor:
            hata_goster(self, "Altyazı başlatılamadı",
                        f"{m}\n\nModeller inmediyse internet bağlantını kontrol edip yeniden dene; ses bu sırada "
                        "bilgisayarda kalır, dışarı gönderilmez.")

    def durdur(self, sonra=None):
        if self.surec is None or self._isci is not None:
            return
        surec, self.surec = self.surec, None
        if self._dinleyici:
            self._dinleyici.durdur()
            self._dinleyici = None
        self.katman.temizle()
        self.katman.hide()
        self.dugme.setEnabled(False)
        self.dugme.setText("Altyazıyı başlat")
        self.durum.setText("Kapatılıyor…")
        self._isci = Isci(lambda i, p: surec.kapat(), self)

        def bitti(*_):
            self._isci = None
            self.dugme.setEnabled(True)
            self.durum.setText("Kapalı")
            self.durum_degisti.emit()
            if sonra:
                sonra()

        self._isci.bitti.connect(bitti)
        self._isci.hata.connect(bitti)
        self._isci.start()

    def _durum_geldi(self, d: dict):
        if self.surec is None:
            return
        for o in d.get("olaylar", []):
            tur = o["tur"]
            if tur in ("kismi", "son"):
                self.katman.olay(o)
                if tur == "son":
                    self.dokum.ekle(o["metin"], o.get("ozgun", ""), o.get("dil", ""), o.get("sure_sn", 0.0),
                                    o.get("gecikme_ms", 0.0) / 1000)
                if tur == "son" or not self.son.text().startswith("<b>"):
                    self.son.setText(f"<b>{html.escape(o['metin'])}</b><br><span style='color:#9a9aa5'>"
                                     f"{diller.ad(o['dil'])}: {html.escape(o['ozgun'])}</span>")
            elif tur == "durum":
                self.durum.setText(o["metin"])
            elif tur == "hata":
                self.durum.setText(f"Hata: {o['metin']}")
        if d.get("asr_ms"):
            dil = diller.ad(d["dil"]) if d.get("dil") else "—"
            self.setToolTip(f"Çıkış: {d.get('cihaz', '')} · dil: {dil} · yazıya dökme {d['asr_ms']:.0f} ms · "
                            f"çeviri {d.get('mt_ms', 0):.0f} ms · atlanan {d.get('atlanan', 0)}")
        if d.get("bitti"):
            surec, self.surec = self.surec, None
            self.katman.temizle()
            self.katman.hide()
            self.dugme.setText("Altyazıyı başlat")
            self.durum.setText("Altyazı süreci beklenmedik şekilde kapandı. Yeniden başlatabilirsin.")
            surec.kapat()
            self.durum_degisti.emit()

    def kapanirken(self):
        self._kapaniyor = True
        if self._dinleyici:
            self._dinleyici.durdur()
        if self.surec is not None:
            self.surec.kapat()
            self.surec = None
        if self._isci is not None:
            self._isci.wait(15000)
        self.katman.close()
