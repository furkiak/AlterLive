"""Döküm kutusu: biten cümleleri listeler; SRT / metin olarak kaydeder, panoya kopyalar."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import (QApplication, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QVBoxLayout)

from ..core.dokum import Dokum, saat_yazisi
from .ortak import hata_goster


class DokumKutusu(QGroupBox):
    def __init__(self, baslik: str, dosya_onek: str, parent=None):
        super().__init__(baslik, parent)
        self.dokum = Dokum()
        self.dosya_onek = dosya_onek
        k = QVBoxLayout(self)
        self.liste = QPlainTextEdit()
        self.liste.setReadOnly(True)
        self.liste.setMaximumBlockCount(1000)
        self.liste.setMinimumHeight(90)
        self.liste.setMaximumHeight(160)
        self.liste.setPlaceholderText("Biten cümleler burada birikir. Döküm yalnızca bellekte tutulur; "
                                      "sen kaydetmedikçe diske yazılmaz.")
        k.addWidget(self.liste)
        s = QHBoxLayout()
        self.kaydet = QPushButton("Kaydet…")
        self.kaydet.setToolTip("SRT (videoya altyazı) veya zaman damgalı düz metin")
        self.kaydet.clicked.connect(self._kaydet)
        self.kopyala = QPushButton("Kopyala")
        self.kopyala.clicked.connect(lambda: QApplication.clipboard().setText(self.dokum.duz_metin()))
        self.temizle_d = QPushButton("Temizle")
        self.temizle_d.clicked.connect(self.temizle)
        self.sayi = QLabel("")
        self.sayi.setObjectName("ikincil")
        for w in (self.kaydet, self.kopyala, self.temizle_d):
            s.addWidget(w)
        s.addStretch(1)
        s.addWidget(self.sayi)
        k.addLayout(s)
        self._dugmeler()

    def _dugmeler(self):
        var = len(self.dokum) > 0
        for d in (self.kaydet, self.kopyala, self.temizle_d):
            d.setEnabled(var)
        self.sayi.setText(f"{len(self.dokum)} cümle" if var else "")

    def ekle(self, metin: str, ozgun: str = "", dil: str = "", sure_sn: float = 0.0, gecikme_sn: float = 0.0):
        s = self.dokum.ekle(metin, ozgun, dil, sure_sn, gecikme_sn)
        if s is None:
            return
        self.liste.appendPlainText(f"[{saat_yazisi(s.bas)}] {s.metin}" + (f"\n           {s.ozgun}" if s.ozgun else ""))
        self._dugmeler()

    def temizle(self):
        self.dokum.temizle()
        self.liste.clear()
        self._dugmeler()

    def _kaydet(self):
        klasor = Path.home() / "Documents"
        oneri = (klasor if klasor.exists() else Path.home()) / f"{self.dosya_onek}_{datetime.now():%Y-%m-%d_%H%M}.srt"
        yol, filtre = QFileDialog.getSaveFileName(self, "Dökümü kaydet", str(oneri),
                                                  "Altyazı dosyası (*.srt);;Metin dosyası (*.txt)")
        if not yol:
            return
        p = Path(yol)
        if p.suffix.lower() not in (".srt", ".txt"):
            p = p.with_suffix(".txt" if "txt" in filtre else ".srt")
        try:
            self.dokum.kaydet(p)
        except OSError as e:
            hata_goster(self, "Kaydedilemedi", f"{p}\n\n{e}")
