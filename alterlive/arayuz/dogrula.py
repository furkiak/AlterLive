"""Filigran doğrulama sayfası: bir resim/video/ses dosyasının bu araçla üretilip üretilmediğini gösterir."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from ..core import filigran
from .ortak import Isci, hata_goster


class DogrulaSayfasi(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._isci: Isci | None = None
        self.setAcceptDrops(True)
        k = QVBoxLayout(self)
        k.setSpacing(12)
        kutu = QFrame()
        kutu.setObjectName("kart")
        kutu.setMinimumHeight(180)
        kv = QVBoxLayout(kutu)
        self.bilgi = QLabel("Dosyayı buraya sürükle ya da seç\n\nResim, video veya ses dosyası")
        self.bilgi.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bilgi.setObjectName("ikincil")
        kv.addWidget(self.bilgi)
        sec = QPushButton("Dosya seç…")
        sec.setObjectName("birincil")
        sec.clicked.connect(self._sec)
        kv.addWidget(sec, 0, Qt.AlignmentFlag.AlignCenter)
        k.addWidget(kutu)
        self.sonuc = QLabel("")
        self.sonuc.setWordWrap(True)
        self.sonuc.setTextFormat(Qt.TextFormat.RichText)
        k.addWidget(self.sonuc)
        not_ = QLabel("Bu araç ürettiği her görüntüye ve sese gözle/kulakla fark edilmeyen bir imza ekler. İmza "
                      "sıkıştırmaya (JPEG, H.264, Opus), yeniden boyutlandırmaya ve örnekleme hızı dönüşümüne dayanıklıdır; "
                      "ancak yoğun düzenleme, kırpma veya çok düşük kalite onu silebilir. \"Bulunamadı\" sonucu, dosyanın "
                      "gerçek olduğunu kanıtlamaz.")
        not_.setObjectName("ikincil")
        not_.setWordWrap(True)
        k.addWidget(not_)
        k.addStretch()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.incele(urls[0])

    def _sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "İncelenecek dosya", "",
                                             "Medya (*.jpg *.jpeg *.png *.webp *.bmp *.mp4 *.mkv *.mov *.webm *.avi "
                                             "*.wav *.mp3 *.m4a *.ogg *.opus *.flac);;Tüm dosyalar (*)")
        if yol:
            self.incele(yol)

    def incele(self, yol: str):
        if self._isci is not None:
            return
        self.bilgi.setText(f"İnceleniyor: {Path(yol).name}")
        self.sonuc.setText("")
        self._isci = Isci(lambda i, p: filigran.dosyayi_incele(yol), self)
        self._isci.bitti.connect(lambda s: self._goster(yol, s))
        self._isci.hata.connect(lambda m: (setattr(self, "_isci", None), hata_goster(self, "İncelenemedi", m)))
        self._isci.start()

    def _goster(self, yol: str, s: dict):
        self._isci = None
        self.bilgi.setText(Path(yol).name)
        satirlar = []
        if s["goruntu"] is not None:
            satirlar.append(self._satir("Görüntü", s["goruntu_var"], s["goruntu"], filigran.GORUNTU_ESIK,
                                        f"{s['kare']} kare incelendi"))
        if s["ses"] is not None:
            satirlar.append(self._satir("Ses", s["ses_var"], s["ses"], filigran.SES_ESIK, "ilk 30 sn incelendi"))
        var = s.get("goruntu_var") or s.get("ses_var")
        ozet = ("<span style='font-size:15pt; font-weight:700; color:#ff9f0a'>AlterLive imzası bulundu</span><br>"
                "Bu içerik büyük olasılıkla bu araçla yapay olarak değiştirilmiştir." if var else
                "<span style='font-size:15pt; font-weight:700'>İmza bulunamadı</span>")
        self.sonuc.setText(ozet + "<br><br>" + "<br>".join(satirlar))

    @staticmethod
    def _satir(ad: str, var: bool, skor: float, esik: float, ek: str) -> str:
        renk = "#30d158" if not var else "#ff9f0a"
        return (f"<b>{ad}:</b> <span style='color:{renk}'>{'imza var' if var else 'imza yok'}</span> "
                f"(skor {skor:.1f}, eşik {esik:g}; {ek})")
