"""Rıza sözleşmesi ve profil rıza beyanı diyalogları."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QLabel, QLineEdit,
                               QRadioButton, QTextBrowser, QVBoxLayout)

from ..core.modeller import KOK
from ..core.profiller import RIZA_SURUMU, RizaKaydi


def sozlesme_metni() -> str:
    yol = KOK / "docs" / "RIZA_SOZLESMESI.md"
    return yol.read_text(encoding="utf-8") if yol.exists() else "Rıza ve Sorumluluk Sözleşmesi bulunamadı."


class SozlesmeDiyalogu(QDialog):
    """İlk açılışta gösterilir; okunmadan ve ad yazılmadan uygulama kullanılamaz."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Rıza ve Sorumluluk Sözleşmesi")
        self.resize(720, 640)
        k = QVBoxLayout(self)
        metin = QTextBrowser()
        metin.setMarkdown(sozlesme_metni())
        k.addWidget(metin)
        self.okudum = QCheckBox("Sözleşmeyi okudum, anladım ve kabul ediyorum.")
        self.ad = QLineEdit()
        self.ad.setPlaceholderText("Adın ve soyadın (imza yerine geçer)")
        k.addWidget(self.okudum)
        k.addWidget(self.ad)
        self.butonlar = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.butonlar.button(QDialogButtonBox.StandardButton.Ok).setText("Kabul ediyorum")
        self.butonlar.button(QDialogButtonBox.StandardButton.Cancel).setText("Reddet ve çık")
        self.butonlar.accepted.connect(self.accept)
        self.butonlar.rejected.connect(self.reject)
        k.addWidget(self.butonlar)
        for s in (self.okudum.toggled, self.ad.textChanged):
            s.connect(self._guncelle)
        self._guncelle()

    def _guncelle(self):
        self.butonlar.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            self.okudum.isChecked() and len(self.ad.text().strip()) >= 3)

    def onay(self) -> dict:
        return {"ad_soyad": self.ad.text().strip(), "tarih": datetime.now().isoformat(timespec="seconds"),
                "surum": RIZA_SURUMU}


class ProfilRizaDiyalogu(QDialog):
    """Her yeni profil/eğitim öncesi: bu yüz/ses kime ait?"""

    def __init__(self, tur: str, varsayilan_ad: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Rıza beyanı")
        self.resize(520, 340)
        k = QVBoxLayout(self)
        ne = "yüz" if tur == "yuz" else "ses"
        k.addWidget(QLabel(f"Bu profilde kullanacağın {ne} kime ait?"))
        self.grup = QButtonGroup(self)
        self.secenekler = {}
        for anahtar, metin in (("kendim", f"Benim kendi {ne}m"),
                               ("rizali_kisi", f"Açık rızasını aldığım başka bir kişinin {ne}i"),
                               ("kurgusal", f"Kurgusal / yapay olarak üretilmiş bir {ne}")):
            r = QRadioButton(metin)
            self.grup.addButton(r)
            self.secenekler[anahtar] = r
            k.addWidget(r)
        self.kisi = QLineEdit()
        self.kisi.setPlaceholderText("Rıza veren kişinin adı soyadı")
        self.kisi.setVisible(False)
        k.addWidget(self.kisi)
        self.secenekler["rizali_kisi"].toggled.connect(self.kisi.setVisible)
        self.ad = QLineEdit(varsayilan_ad)
        self.ad.setPlaceholderText("Senin adın soyadın")
        k.addWidget(QLabel("Beyanı veren:"))
        k.addWidget(self.ad)
        uyari = QLabel("Rızası olmayan gerçek bir kişinin yüzünü/sesini kullanmak yasaktır ve "
                       "suç teşkil edebilir (Rıza ve Sorumluluk Sözleşmesi, madde 1-2).")
        uyari.setObjectName("uyari")
        uyari.setWordWrap(True)
        k.addWidget(uyari)
        self.butonlar = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.butonlar.button(QDialogButtonBox.StandardButton.Ok).setText("Beyan ediyorum")
        self.butonlar.button(QDialogButtonBox.StandardButton.Cancel).setText("Vazgeç")
        self.butonlar.accepted.connect(self.accept)
        self.butonlar.rejected.connect(self.reject)
        k.addWidget(self.butonlar)
        for s in [r.toggled for r in self.secenekler.values()] + [self.ad.textChanged, self.kisi.textChanged]:
            s.connect(self._guncelle)
        self._guncelle()

    def kayit(self) -> RizaKaydi:
        beyan = next((k for k, r in self.secenekler.items() if r.isChecked()), "")
        return RizaKaydi(self.ad.text().strip(), beyan, rizali_kisi=self.kisi.text().strip())

    def _guncelle(self):
        self.butonlar.button(QDialogButtonBox.StandardButton.Ok).setEnabled(self.kayit().gecerli_mi())
