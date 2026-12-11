"""Yüz profili eğitimi diyaloğu (Hızlı / Detaylı kişiye özel model)."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QRadioButton, QVBoxLayout)

from ..core import profiller
from ..core.egitim_ortami import egitim_ortami_adi, egitim_python
from ..core.modeller import KOK
from ..egitim.yuz_egitimi import KADEMELER
from .yuz_sekme import DOSYA_FILTRESI

ACIKLAMA = {
    "hizli": "~5–15 dk · hedefin cilt dokusu ve detaylarını öğrenir",
    "detayli": "~30–90 dk · daha büyük ağ + çekişmeli (GAN) eğitim, en keskin sonuç",
}


class YuzEgitimDiyalogu(QDialog):
    def __init__(self, meta: dict, ayarlar, parent=None):
        super().__init__(parent)
        self.meta = meta
        self.surec: QProcess | None = None
        self.ek_dosyalar: list[str] = []
        self.setWindowTitle(f"Eğit — {meta['ad']}")
        self.resize(640, 460)
        k = QVBoxLayout(self)
        egitim = meta.get("egitim", {})
        k.addWidget(QLabel(
            "Kişiye özel model, hedefin kendi görüntülerinden öğrenip canlı görüntüye hedefe özgü detayları ekler.<br>"
            f"Mevcut durum: <b>{egitim.get('durum', 'eğitilmedi')}</b>"
            + (f" · {egitim.get('adim', 0)} adım" if egitim else "")))
        self.grup = QButtonGroup(self)
        for i, (a, kd) in enumerate(KADEMELER.items()):
            r = QRadioButton(f"{kd.ad} — {ACIKLAMA[a]}")
            r.setProperty("anahtar", a)
            r.setChecked(i == 0)
            self.grup.addButton(r)
            k.addWidget(r)
        kaynak = sum(1 for x in meta.get("kaynaklar", []) if x.get("yol") and Path(x["yol"]).exists())
        self.dosya_etiket = QLabel(f"Profildeki erişilebilir kaynak dosya: {kaynak}")
        k.addWidget(self.dosya_etiket)
        ekle = QPushButton("Daha fazla resim/video ekle (önerilir: video)…")
        ekle.clicked.connect(self._ekle)
        k.addWidget(ekle)
        self.ilerleme = QProgressBar()
        k.addWidget(self.ilerleme)
        self.durum = QLabel("")
        self.durum.setWordWrap(True)
        k.addWidget(self.durum)
        self.gunluk = QPlainTextEdit()
        self.gunluk.setReadOnly(True)
        self.gunluk.setMaximumHeight(100)
        k.addWidget(self.gunluk)
        dug = QHBoxLayout()
        self.basla = QPushButton("Eğitimi başlat")
        self.basla.setObjectName("birincil")
        self.basla.clicked.connect(lambda: self._baslat(False))
        self.devam = QPushButton("Devam et / daha fazla eğit")
        self.devam.setEnabled(bool(egitim))
        self.devam.clicked.connect(lambda: self._baslat(True))
        self.durdur = QPushButton("Durdur")
        self.durdur.setEnabled(False)
        self.durdur.clicked.connect(self._durdur)
        kapat = QPushButton("Kapat")
        kapat.clicked.connect(self.close)
        for w in (self.basla, self.devam, self.durdur):
            dug.addWidget(w)
        dug.addStretch()
        dug.addWidget(kapat)
        k.addLayout(dug)

    def _ekle(self):
        d, _ = QFileDialog.getOpenFileNames(self, "Hedefin ek resim/videoları", "", DOSYA_FILTRESI)
        self.ek_dosyalar += d
        self.dosya_etiket.setText(self.dosya_etiket.text().split(" + ")[0] + f" + {len(self.ek_dosyalar)} yeni dosya")

    def _baslat(self, devam: bool):
        kademe = self.grup.checkedButton().property("anahtar")
        arg = ["-m", "alterlive.egitim.yuz_egitimi", "--ad", self.meta["ad"], "--kademe", kademe]
        arg += ["--devam"] if devam else self.ek_dosyalar
        self.surec = QProcess(self)
        self.surec.setWorkingDirectory(str(KOK))
        ortam = self.surec.processEnvironment()
        ortam.insert("PYTHONIOENCODING", "utf-8")
        self.surec.setProcessEnvironment(ortam)
        self.surec.readyReadStandardOutput.connect(self._oku)
        self.surec.readyReadStandardError.connect(
            lambda: [self.gunluk.appendPlainText(s) for s in bytes(self.surec.readAllStandardError()).decode(
                "utf-8", "replace").splitlines() if "Error" in s or "Traceback" in s])
        self.surec.finished.connect(self._bitti)
        self.basla.setEnabled(False)
        self.devam.setEnabled(False)
        self.durdur.setEnabled(True)
        self.durum.setText(f"Başlatılıyor… ({egitim_ortami_adi()})")
        self.surec.start(egitim_python(), arg)

    def _oku(self):
        while self.surec and self.surec.canReadLine():
            satir = bytes(self.surec.readLine()).decode("utf-8", "replace").strip()
            if not satir.startswith("{"):
                continue
            v = json.loads(satir)
            if v.get("ilerleme") is not None:
                self.ilerleme.setValue(int(100 * v["ilerleme"]))
            asama = {"veri": "1/2 Eğitim çiftleri üretiliyor", "egitim": "2/2 Eğitim"}.get(v.get("asama"), v.get("asama"))
            ek = f" · kalan ~{v['kalan_dk']:.0f} dk" if v.get("kalan_dk") else ""
            self.durum.setText(f"{asama}: {v.get('mesaj', '')}{ek}")
            if v.get("asama") == "hata":
                self.gunluk.appendPlainText("HATA: " + v.get("mesaj", ""))

    def _durdur(self):
        (profiller.klasor("yuz", self.meta["ad"]) / "model" / "DURDUR").touch()
        self.durum.setText("Durduruluyor…")

    def _bitti(self, kod, _):
        self.surec = None
        self.basla.setEnabled(True)
        self.devam.setEnabled(True)
        self.durdur.setEnabled(False)
        if kod == 0:
            self.durum.setText(self.durum.text() + "  ✓ Model kaydedildi; Canlı sekmesinde bu profil seçilince kullanılır.")

    def closeEvent(self, olay):
        if self.surec is not None:
            if QMessageBox.question(self, "Eğitim sürüyor", "Eğitim durdurulup kaydedilsin mi?") != \
                    QMessageBox.StandardButton.Yes:
                olay.ignore()
                return
            self._durdur()
            self.surec.waitForFinished(30000)
        super().closeEvent(olay)
