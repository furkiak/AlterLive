"""Kayıt stüdyosu: eğitim için doğru kaydı uygulamanın içinden almak.

Ses: okuma metni (teleprompter), seviye göstergesi, kırpılma/gürültü uyarıları, kademe hedef süresi.
Görüntü: kamera önizlemesi + sırayla poz yönergeleri (önden, sağa-sola, yukarı-aşağı, ifadeler), tek video dosyası.
Kayıt bitince doğrudan ilgili "yeni profil" akışına (rıza beyanı dahil) geçilir.
"""
from __future__ import annotations

import queue
import time
from datetime import datetime

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QMessageBox,
                               QProgressBar, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from ..core import okuma_metni
from ..core.modeller import KOK
from .ortak import bgr_pixmap, hata_goster

KAYIT_KLASORU = KOK / "kayitlar"

SES_HEDEF_DK = {"Hızlı": 3, "Standart": 10, "Profesyonel": 30}

POZLAR = [
    ("Kameraya düz bak, rahat ol", 5),
    ("Başını yavaşça sola çevir, sonra ortaya dön", 6),
    ("Başını yavaşça sağa çevir, sonra ortaya dön", 6),
    ("Hafifçe yukarı, sonra aşağı bak", 6),
    ("Gülümse", 4),
    ("Yüksek sesle say: bir, iki, üç, dört, beş", 6),
    ("Kaşlarını kaldır, sonra kaşlarını çat", 5),
    ("Gözlerini birkaç kez kırp", 4),
    ("Konuşur gibi ağzını aç-kapa: a, e, i, o, u", 6),
    ("Başını küçük daireler çizerek çevir", 6),
]


class SesKayitPanel(QWidget):
    hazir = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._akis = None
        self._dosya = None
        self._kuyruk: queue.Queue = queue.Queue()
        self._dosyalar: list[str] = []
        self._sure = 0.0
        self._kirpilma = 0
        self._sira = 0
        k = QVBoxLayout(self)
        ust = QGroupBox("Hazırlık")
        f = QFormLayout(ust)
        self.mikrofon = QComboBox()
        self.kademe = QComboBox()
        for ad, dk in SES_HEDEF_DK.items():
            self.kademe.addItem(f"{ad} (en az {dk} dk)", dk)
        self.kademe.setCurrentIndex(1)
        f.addRow("Mikrofon", self.mikrofon)
        f.addRow("Hedef", self.kademe)
        self.metin_dili = QComboBox()
        self.metin_dili.addItem("Türkçe", okuma_metni.sirali(okuma_metni.TURKCE))
        self.metin_dili.addItem("İngilizce (çeviri modunda İngilizce konuşacaksan bir kısmını da böyle oku)",
                                okuma_metni.sirali(okuma_metni.INGILIZCE))
        self.metin_dili.currentIndexChanged.connect(lambda _: self._git(0, bastan=True))
        f.addRow("Okuma metni", self.metin_dili)
        ipucu = QLabel("Sessiz bir oda, ağza 15–25 cm mesafe, doğal konuşma. Duygulu bölümleri atlama: model kayıtta "
                       "duymadığı tonu üretemez. Ayrıntılar Rehber sayfasında.")
        ipucu.setObjectName("ikincil")
        ipucu.setWordWrap(True)
        f.addRow(ipucu)
        k.addWidget(ust)

        okuma = QFrame()
        okuma.setObjectName("kart")
        ov = QVBoxLayout(okuma)
        self.sayac = QLabel()
        self.sayac.setObjectName("ikincil")
        self.cumle = QLabel()
        self.cumle.setWordWrap(True)
        self.cumle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cumle.setStyleSheet("font-size: 19pt; font-weight: 600; padding: 18px;")
        self.cumle.setMinimumHeight(140)
        gezin = QHBoxLayout()
        onceki = QPushButton("◀  Önceki")
        onceki.clicked.connect(lambda: self._git(-1))
        sonraki = QPushButton("Sonraki  ▶")
        sonraki.clicked.connect(lambda: self._git(1))
        gezin.addWidget(onceki)
        gezin.addStretch()
        gezin.addWidget(sonraki)
        ov.addWidget(self.sayac)
        ov.addWidget(self.cumle, 1)
        ov.addLayout(gezin)
        k.addWidget(okuma, 1)

        alt = QHBoxLayout()
        self.kaydet = QPushButton("●  Kaydı başlat")
        self.kaydet.setObjectName("birincil")
        self.kaydet.clicked.connect(self._kayit_ac_kapa)
        self.seviye = QProgressBar()
        self.seviye.setRange(0, 100)
        self.durum = QLabel("0:00 kaydedildi")
        self.durum.setObjectName("olcum")
        self.bitir = QPushButton("Ses profili oluştur →")
        self.bitir.setEnabled(False)
        self.bitir.clicked.connect(self._bitir)
        alt.addWidget(self.kaydet)
        alt.addWidget(self.seviye, 1)
        alt.addWidget(self.durum)
        alt.addWidget(self.bitir)
        k.addLayout(alt)
        self.uyari = QLabel("")
        self.uyari.setObjectName("uyari")
        k.addWidget(self.uyari)
        self._zaman = QTimer(self)
        self._zaman.timeout.connect(self._bosalt)
        self._git(0)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.mikrofon.count():
            from ..ses.motor import cihazlar
            for c in cihazlar():
                if c.giris and "cable output" not in c.ad.lower():
                    self.mikrofon.addItem(c.ad, c.indeks)

    def _git(self, d: int, bastan: bool = False):
        metin = self.metin_dili.currentData()
        self._sira = 0 if bastan else (self._sira + d) % len(metin)
        bolum, cumle = metin[self._sira]
        self.sayac.setText(f"Cümle {self._sira + 1} / {len(metin)} · {bolum.ad}: {bolum.yonerge}")
        self.cumle.setText(cumle)

    def _kayit_ac_kapa(self):
        if self._akis is None:
            self._basla()
        else:
            self._durdur()

    def _basla(self):
        import sounddevice as sd
        import soundfile as sf
        cihaz = self.mikrofon.currentData()
        try:
            sr = int(sd.query_devices(cihaz if cihaz is not None else sd.default.device[0])["default_samplerate"])
            KAYIT_KLASORU.mkdir(parents=True, exist_ok=True)
            yol = KAYIT_KLASORU / f"ses_{datetime.now():%Y%m%d_%H%M%S}.wav"
            self._dosya = sf.SoundFile(str(yol), "w", samplerate=sr, channels=1, subtype="PCM_24")
            self._akis = sd.InputStream(device=cihaz, samplerate=sr, channels=1, dtype="float32",
                                        callback=lambda veri, n, z, d: self._kuyruk.put(veri[:, 0].copy()))
            self._akis.start()
        except Exception as e:  # noqa: BLE001
            self._akis = None
            hata_goster(self, "Kayıt başlatılamadı", str(e))
            return
        self._sr = sr
        self._dosyalar.append(str(yol))
        self.kaydet.setText("■  Kaydı durdur")
        self.kaydet.setObjectName("tehlike")
        self.kaydet.style().unpolish(self.kaydet)
        self.kaydet.style().polish(self.kaydet)
        self._zaman.start(50)

    def _durdur(self):
        self._zaman.stop()
        if self._akis is not None:
            self._akis.stop()
            self._akis.close()
            self._akis = None
        self._bosalt()
        if self._dosya is not None:
            self._dosya.close()
            self._dosya = None
        self.kaydet.setText("●  Kayda devam et")
        self.kaydet.setObjectName("birincil")
        self.kaydet.style().unpolish(self.kaydet)
        self.kaydet.style().polish(self.kaydet)
        self.bitir.setEnabled(self._sure > 20)

    def _bosalt(self):
        tepe, rms = 0.0, []
        while True:
            try:
                x = self._kuyruk.get_nowait()
            except queue.Empty:
                break
            if self._dosya is not None:
                self._dosya.write(x)
            self._sure += len(x) / self._sr
            tepe = max(tepe, float(np.abs(x).max()) if len(x) else 0.0)
            rms.append(float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0)
        if rms:
            db = 20 * np.log10(max(rms) + 1e-9)
            self.seviye.setValue(int(np.clip((db + 60) / 60 * 100, 0, 100)))
            if tepe > 0.98:
                self._kirpilma += 1
        hedef = self.kademe.currentData() * 60
        self.durum.setText(f"{int(self._sure // 60)}:{int(self._sure % 60):02d} / {hedef // 60:.0f}:00")
        if self._kirpilma > 3:
            self.uyari.setText("Ses çok yüksek (kırpılma): mikrofonu biraz uzaklaştır veya giriş seviyesini düşür.")
        elif rms and self.seviye.value() < 25 and self._sure > 3:
            self.uyari.setText("Ses çok kısık: mikrofona biraz yaklaş.")
        else:
            self.uyari.setText("")

    def _bitir(self):
        if self._akis is not None:
            self._durdur()
        if self._sure < self.kademe.currentData() * 60 * 0.5:
            if QMessageBox.question(self, "Kayıt kısa", "Kayıt, seçilen hedefin yarısından kısa; sonuç zayıf olabilir. "
                                                        "Yine de profil oluşturulsun mu?") != QMessageBox.StandardButton.Yes:
                return
        self.hazir.emit(list(self._dosyalar))
        self._dosyalar, self._sure, self._kirpilma = [], 0.0, 0
        self.bitir.setEnabled(False)
        self.kaydet.setText("●  Kaydı başlat")

    def kapat(self):
        if self._akis is not None:
            self._durdur()


class GoruntuKayitPanel(QWidget):
    hazir = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._yakalayici = None
        self._yazici = None
        self._sayac = 0
        self._poz = -1
        self._poz_bas = 0.0
        self._son_yol: str | None = None
        k = QVBoxLayout(self)
        ust = QHBoxLayout()
        self.kamera = QComboBox()
        ac = QPushButton("Kamerayı aç")
        ac.clicked.connect(self._kamera_ac)
        ust.addWidget(QLabel("Kamera"))
        ust.addWidget(self.kamera, 1)
        ust.addWidget(ac)
        k.addLayout(ust)
        self.onizleme = QLabel("Kamerayı aç")
        self.onizleme.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.onizleme.setMinimumSize(560, 315)
        self.onizleme.setObjectName("onizleme")
        k.addWidget(self.onizleme, 1)
        self.yonerge = QLabel("Yüzün iyi aydınlatılmış olsun (ışık önden), arka plan sade, kamera göz hizasında.")
        self.yonerge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.yonerge.setWordWrap(True)
        self.yonerge.setStyleSheet("font-size: 16pt; font-weight: 600; padding: 8px;")
        k.addWidget(self.yonerge)
        self.ilerleme = QProgressBar()
        self.ilerleme.setRange(0, sum(s for _, s in POZLAR) * 10)
        k.addWidget(self.ilerleme)
        alt = QHBoxLayout()
        self.basla = QPushButton("●  Rehberli kaydı başlat")
        self.basla.setObjectName("birincil")
        self.basla.setEnabled(False)
        self.basla.clicked.connect(self._kayit_basla)
        self.bitir = QPushButton("Yüz profili oluştur →")
        self.bitir.setEnabled(False)
        self.bitir.clicked.connect(lambda: self._son_yol and self.hazir.emit([self._son_yol]))
        alt.addWidget(self.basla)
        alt.addStretch()
        alt.addWidget(self.bitir)
        k.addLayout(alt)
        self._zaman = QTimer(self)
        self._zaman.timeout.connect(self._kare)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.kamera.count():
            from ..video.cihazlar import kameralar
            for c in kameralar():
                self.kamera.addItem(c.ad, c.indeks)

    def hideEvent(self, e):
        super().hideEvent(e)
        if self._yazici is None:
            self.kapat()

    def _kamera_ac(self):
        from ..video.cihazlar import Yakalayici
        self.kapat()
        try:
            self._yakalayici = Yakalayici(self.kamera.currentData() or 0, 1280, 720, 30)
        except Exception as e:  # noqa: BLE001
            hata_goster(self, "Kamera açılamadı", str(e))
            return
        self._sayac = 0
        self.basla.setEnabled(True)
        self._zaman.start(15)

    def _kayit_basla(self):
        import cv2
        KAYIT_KLASORU.mkdir(parents=True, exist_ok=True)
        y = self._yakalayici
        self._son_yol = str(KAYIT_KLASORU / f"yuz_{datetime.now():%Y%m%d_%H%M%S}.mp4")
        self._yazici = cv2.VideoWriter(self._son_yol, cv2.VideoWriter_fourcc(*"mp4v"), float(y.fps or 30),
                                       (y.genislik, y.yukseklik))
        self._poz, self._poz_bas = 0, time.time()
        self.basla.setEnabled(False)
        self.bitir.setEnabled(False)

    def _kare(self):
        if self._yakalayici is None:
            return
        self._sayac, _, kare = self._yakalayici.yeni_kare(self._sayac, 0.0)
        if kare is None:
            return
        if self._yazici is not None:
            self._yazici.write(kare)
            ad, sure = POZLAR[self._poz]
            gecen = time.time() - self._poz_bas
            self.yonerge.setText(f"{self._poz + 1}/{len(POZLAR)} — {ad}  ({max(0, sure - gecen):.0f})")
            self.ilerleme.setValue(int((sum(s for _, s in POZLAR[:self._poz]) + min(gecen, sure)) * 10))
            if gecen >= sure:
                self._poz += 1
                self._poz_bas = time.time()
                if self._poz >= len(POZLAR):
                    self._yazici.release()
                    self._yazici = None
                    self.yonerge.setText("Bitti! Kaydı yüz profiline dönüştürebilirsin.")
                    self.basla.setEnabled(True)
                    self.basla.setText("●  Yeniden kaydet")
                    self.bitir.setEnabled(True)
        g = kare.copy()
        if self._yazici is not None:
            import cv2
            cv2.circle(g, (30, 30), 10, (48, 69, 255), -1)
        self.onizleme.setPixmap(bgr_pixmap(g, self.onizleme.width(), self.onizleme.height()))

    def kapat(self):
        self._zaman.stop()
        if self._yazici is not None:
            self._yazici.release()
            self._yazici = None
        if self._yakalayici is not None:
            self._yakalayici.kapat()
            self._yakalayici = None


class StudyoSayfasi(QWidget):
    ses_hazir = Signal(list)
    yuz_hazir = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        k = QVBoxLayout(self)
        k.setContentsMargins(0, 0, 0, 0)
        self.sekmeler = QTabWidget()
        self.ses = SesKayitPanel()
        self.goruntu = GoruntuKayitPanel()
        self.sekmeler.addTab(self.ses, "Ses kaydı")
        self.sekmeler.addTab(self.goruntu, "Görüntü kaydı")
        k.addWidget(self.sekmeler)
        self.ses.hazir.connect(self.ses_hazir)
        self.goruntu.hazir.connect(self.yuz_hazir)

    def kapat(self):
        self.ses.kapat()
        self.goruntu.kapat()
