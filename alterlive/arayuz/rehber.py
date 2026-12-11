"""Uygulama içi rehber: kullanım kılavuzunu, kayıt rehberlerini ve okuma metnini tek yerde gösterir."""
from __future__ import annotations

import re
import webbrowser

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QTextBrowser, QWidget

from ..core import okuma_metni
from ..core.modeller import KOK

DOCS = KOK / "docs"
OKUMA_GIRIS = ("Bu metni **Kayıt stüdyosu** sayfası cümle cümle gösterir; orada okuman yeterli. Çıktı almak veya başka bir "
               "programla kaydetmek isteyenler için tamamı aşağıdadır.\n\n"
               "Sıralamaya uyman şart değil, ama duygulu bölümleri atlama: model kayıtta duymadığı tonu üretemez.\n\n")


def _oku(ad: str) -> str:
    try:
        return (DOCS / ad).read_text(encoding="utf-8")
    except OSError as e:
        return f"Belge okunamadı: {ad}\n\n{e}"


def konular() -> list[tuple[str, str]]:
    """(başlık, markdown). Kılavuzun her ana bölümü ayrı konudur."""
    kilavuz = _oku("KULLANIM_KILAVUZU.md")
    parcalar = re.split(r"^## ", kilavuz, flags=re.MULTILINE)[1:]
    sonuc = [(p.split("\n", 1)[0].strip(), "## " + p) for p in parcalar] or [("Kullanım kılavuzu", kilavuz)]
    # eğitim konularının hemen ardından, ayrıntıları
    ek = {"Ses modeli eğitimi": [("Okuma metni", OKUMA_GIRIS + okuma_metni.markdown()),
                                 ("Ses kayıt rehberi", _oku("KAYIT_REHBERI_SES.md"))],
          "Yüz modeli eğitimi": [("Görüntü kayıt rehberi", _oku("KAYIT_REHBERI_GORUNTU.md"))]}
    cikti = []
    for baslik, md in sonuc:
        cikti.append((baslik, md))
        cikti.extend(ek.get(baslik, []))
    return cikti


class RehberSayfasi(QWidget):
    """Metindeki `uygulama:anahtar` bağlantıları ilgili sayfayı açar."""
    git = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        k = QHBoxLayout(self)
        k.setContentsMargins(0, 0, 0, 0)
        self.liste = QListWidget()
        self.liste.setObjectName("kenar")
        self.liste.setFixedWidth(230)
        self.metin = QTextBrowser()
        self.metin.setOpenLinks(False)
        self.metin.anchorClicked.connect(self._baglanti)
        k.addWidget(self.liste)
        k.addWidget(self.metin, 1)
        self._konular = konular()
        for baslik, _ in self._konular:
            self.liste.addItem(baslik)
        self.liste.currentRowChanged.connect(self._goster)
        self.liste.setCurrentRow(0)

    def _goster(self, i: int):
        if 0 <= i < len(self._konular):
            self.metin.setMarkdown(self._konular[i][1])

    def konu_ac(self, baslik: str):
        items = self.liste.findItems(baslik, Qt.MatchFlag.MatchExactly)
        if items:
            self.liste.setCurrentItem(items[0])

    def _baglanti(self, url):
        if url.scheme() == "uygulama":
            self.git.emit(url.path())
        elif url.scheme() == "konu":
            self.konu_ac(url.path())
        elif url.scheme() in ("http", "https"):
            webbrowser.open(url.toString())
