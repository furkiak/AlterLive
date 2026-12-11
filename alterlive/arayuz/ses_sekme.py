"""Ses profilleri sekmesi: listeleme, yeni profil eğitimi (kademeli), devam/durdur, silme."""
from __future__ import annotations

import json
import tempfile
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QRadioButton, QVBoxLayout, QWidget)

from ..core import profiller, ses_profilleri
from ..core.egitim_ortami import egitim_ortami_adi, egitim_python
from ..core.modeller import KOK
from ..egitim.ses_egitimi import KADEMELER
from . import paket_islem
from .diyaloglar import ProfilRizaDiyalogu

SES_FILTRESI = "Ses/video dosyaları (*.wav *.flac *.ogg *.mp3 *.m4a *.aac *.opus *.wma *.mp4 *.mov *.mkv *.webm *.avi)"

KADEME_ACIKLAMA = {
    "hizli": "3–10 dk temiz konuşma · en hızlı · tanınabilir ses",
    "standart": "10–30 dk temiz konuşma · günlük kullanım için iyi",
    "profesyonel": "30–60+ dk temiz konuşma · en doğal sonuç · en uzun eğitim",
}


class KademeDiyalogu(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Yeni ses profili")
        self.resize(520, 300)
        k = QVBoxLayout(self)
        k.addWidget(QLabel("Eğitim kademesi:"))
        self.grup = QButtonGroup(self)
        for i, (anahtar, kd) in enumerate(KADEMELER.items()):
            r = QRadioButton(f"{kd.ad} — {KADEME_ACIKLAMA[anahtar]}")
            r.setProperty("anahtar", anahtar)
            r.setChecked(i == 0)
            self.grup.addButton(r)
            k.addWidget(r)
        bilgi = QLabel("Kayıt ipuçları Rehber sayfasında. Eğitim GPU'ya göre birkaç dakikadan saatlere sürebilir; "
                       "istediğin an durdurup sonra devam edebilirsin.")
        bilgi.setWordWrap(True)
        k.addWidget(bilgi)
        self.ad = QLineEdit()
        self.ad.setPlaceholderText("Profil adı")
        k.addWidget(self.ad)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        b.button(QDialogButtonBox.StandardButton.Ok).setText("Eğitimi başlat")
        b.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.ad.textChanged.connect(lambda t: b.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(t.strip())))
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        k.addWidget(b)

    def kademe(self) -> str:
        return self.grup.checkedButton().property("anahtar")


class SesSekme(QWidget):
    def __init__(self, ayarlar, profil_degisti, parent=None):
        super().__init__(parent)
        self.ay = ayarlar
        self.profil_degisti = profil_degisti
        self.surec: QProcess | None = None
        self._egitilen = ""
        k = QHBoxLayout(self)
        sol = QVBoxLayout()
        self.liste = QListWidget()
        self.liste.currentItemChanged.connect(self._secildi)
        sol.addWidget(self.liste, 1)
        dug = QHBoxLayout()
        yeni = QPushButton("+ Yeni ses profili (eğit)")
        yeni.setObjectName("birincil")
        yeni.clicked.connect(self._yeni)
        self.devam = QPushButton("Devam et / daha fazla eğit")
        self.devam.clicked.connect(self._devam)
        self.durdur = QPushButton("Eğitimi durdur")
        self.durdur.clicked.connect(self._durdur)
        self.durdur.setEnabled(False)
        self.sil = QPushButton("Sil")
        self.sil.clicked.connect(self._sil)
        for w in (yeni, self.devam, self.durdur, self.sil):
            dug.addWidget(w)
        dug.addStretch()
        disari = QPushButton("Dışa aktar…")
        disari.clicked.connect(lambda: paket_islem.disa_aktar(
            self, self.liste.currentItem().data(Qt.ItemDataRole.UserRole) if self.liste.currentItem() else None))
        iceri = QPushButton("İçe aktar…")
        iceri.clicked.connect(self._ice_aktar)
        dug.addWidget(iceri)
        dug.addWidget(disari)
        sol.addLayout(dug)
        self.ilerleme = QProgressBar()
        self.ilerleme.setVisible(False)
        sol.addWidget(self.ilerleme)
        self.durum = QLabel("")
        self.durum.setWordWrap(True)
        sol.addWidget(self.durum)
        self.gunluk = QPlainTextEdit()
        self.gunluk.setReadOnly(True)
        self.gunluk.setMaximumHeight(140)
        self.gunluk.setVisible(False)
        sol.addWidget(self.gunluk)
        k.addLayout(sol, 3)
        self.detay = QLabel("Bir profil seç.")
        self.detay.setWordWrap(True)
        self.detay.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.detay.setMinimumWidth(320)
        self.detay.setObjectName("kart")              # cam kart
        self.detay.setContentsMargins(16, 14, 16, 14)
        k.addWidget(self.detay, 1)
        self.yenile()

    def showEvent(self, e):
        super().showEvent(e)
        self.yenile()        # başka sayfadan (stüdyo, kurulum, demo) eklenen profiller görünsün

    def _ice_aktar(self):
        if paket_islem.ice_aktar(self, self.ay, "ses"):
            self.yenile()
            self.profil_degisti()

    def yenile(self):
        ses_profilleri.demo_olustur()
        secili = self.liste.currentItem().text() if self.liste.currentItem() else None
        self.liste.clear()
        for m in profiller.listele("ses"):
            durum = m.get("durum", "hazir")
            etiket = m["ad"] + {"hazir": "", "egitiliyor": "  (eğitiliyor…)", "hazirlaniyor": "  (hazırlanıyor…)",
                                "durduruldu": "  (yarım — devam ettirilebilir)"}.get(durum, f"  ({durum})")
            it = QListWidgetItem(etiket)
            it.setData(Qt.ItemDataRole.UserRole, m)
            self.liste.addItem(it)
            if etiket == secili:
                self.liste.setCurrentItem(it)

    def _secildi(self, it, _=None):
        if not it:
            self.detay.setText("Bir profil seç.")
            return
        m = it.data(Qt.ItemDataRole.UserRole)
        r = m.get("riza", {})
        beyan = {"kendim": "kendi sesi", "rizali_kisi": f"rızalı kişi ({r.get('rizali_kisi', '')})",
                 "kurgusal": "kurgusal/yapay"}.get(r.get("beyan"), "—")
        f0 = m.get("f0_medyan", 0)
        self.detay.setText(
            f"<h3>{m['ad']}</h3>"
            f"<b>Kademe:</b> {KADEMELER[m['kademe']].ad if m.get('kademe') in KADEMELER else m.get('kademe')}<br>"
            f"<b>Durum:</b> {m.get('durum', 'hazir')}<br>"
            + (f"<b>Eğitim verisi:</b> {m.get('veri_sure_dk', 0)} dk ({m.get('parca', 0)} parça)<br>" if "parca" in m else "")
            + (f"<b>Adım:</b> {m.get('adim', 0)} · mel kaybı {m.get('son_mel_kaybi', '—')}<br>" if "adim" in m else "")
            + (f"<b>Ses perdesi (medyan):</b> {f0:.0f} Hz<br>" if f0 else "")
            + (f"<b>Rıza beyanı:</b> {beyan} — {r.get('ad_soyad', '')} ({r.get('tarih', '')})<br>" if r else "")
            + (f"<br>{m['aciklama']}" if m.get("aciklama") else ""))

    # ------------------------------------------------------------ eğitim süreci
    def _surec_baslat(self, argumanlar: list[str], ad: str):
        if self.surec is not None:
            QMessageBox.information(self, "Eğitim sürüyor", "Aynı anda tek eğitim çalıştırılabilir.")
            return
        self._egitilen = ad
        self.surec = QProcess(self)
        self.surec.setWorkingDirectory(str(KOK))
        self.surec.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        ortam = self.surec.processEnvironment()
        ortam.insert("PYTHONIOENCODING", "utf-8")
        self.surec.setProcessEnvironment(ortam)
        self.surec.readyReadStandardOutput.connect(self._cikti_oku)
        self.surec.readyReadStandardError.connect(self._hata_oku)
        self.surec.finished.connect(self._bitti)
        self.ilerleme.setVisible(True)
        self.ilerleme.setValue(0)
        self.gunluk.setVisible(True)
        self.gunluk.clear()
        self.durdur.setEnabled(True)
        self.durum.setText(f"Eğitim başlatılıyor… ({egitim_ortami_adi()})")
        self.surec.start(egitim_python(), ["-m", "alterlive.egitim.ses_egitimi", *argumanlar])
        self.yenile()

    def _yeni(self):
        dosyalar, _ = QFileDialog.getOpenFileNames(self, "Hedef sesin kayıtlarını seç", "", SES_FILTRESI)
        if dosyalar:
            self.yeni_dosyalarla(dosyalar)

    def yeni_dosyalarla(self, dosyalar: list[str]):
        """Verilen dosyalarla yeni profil akışı (Kayıt stüdyosu da bunu kullanır)."""
        riza_d = ProfilRizaDiyalogu("ses", (self.ay.sozlesme_onayi or {}).get("ad_soyad", ""), self)
        if riza_d.exec() != QDialog.DialogCode.Accepted:
            return
        kd = KademeDiyalogu(self)
        if kd.exec() != QDialog.DialogCode.Accepted:
            return
        ad = kd.ad.text().strip()
        if profiller.klasor("ses", ad).exists() and QMessageBox.question(
                self, "Üzerine yaz", f"'{ad}' zaten var. Silinip yeniden eğitilsin mi?") != QMessageBox.StandardButton.Yes:
            return
        profiller.sil("ses", ad)
        riza_dosya = Path(tempfile.gettempdir()) / f"al_riza_{profiller.guvenli_ad(ad)}.json"
        riza_dosya.write_text(json.dumps(asdict(riza_d.kayit()), ensure_ascii=False), encoding="utf-8")
        self._surec_baslat(["--ad", ad, "--kademe", kd.kademe(), "--riza", str(riza_dosya), *dosyalar], ad)

    def _devam(self):
        it = self.liste.currentItem()
        if not it:
            return
        m = it.data(Qt.ItemDataRole.UserRole)
        if m.get("kademe") == "demo":
            QMessageBox.information(self, "Demo", "Demo profil eğitilemez.")
            return
        self._surec_baslat(["--ad", m["ad"], "--devam"], m["ad"])

    def _durdur(self):
        if self.surec is None:
            return
        (profiller.klasor("ses", self._egitilen) / "DURDUR").touch()
        self.durum.setText("Durduruluyor (mevcut adım bitince kaydedilip kapanacak)…")

    def _cikti_oku(self):
        while self.surec and self.surec.canReadLine():
            satir = bytes(self.surec.readLine()).decode("utf-8", "replace").strip()
            if not satir.startswith("{"):
                continue
            try:
                v = json.loads(satir)
            except json.JSONDecodeError:
                continue
            asama = {"veri": "1/4 Veri hazırlanıyor", "ozellik": "2/4 Özellikler çıkarılıyor", "indeks": "3/4 İndeks",
                     "egitim": "4/4 Eğitim"}.get(v.get("asama"), v.get("asama", ""))
            if v.get("ilerleme") is not None:
                self.ilerleme.setValue(int(100 * v["ilerleme"]))
            ek = f" · kalan ~{v['kalan_dk']:.0f} dk" if v.get("kalan_dk") else ""
            self.durum.setText(f"{asama}: {v.get('mesaj', '')}{ek}")
            if v.get("asama") in ("uyari", "hata"):
                self.gunluk.appendPlainText(("UYARI: " if v["asama"] == "uyari" else "HATA: ") + v.get("mesaj", ""))

    def _hata_oku(self):
        metin = bytes(self.surec.readAllStandardError()).decode("utf-8", "replace")
        for s in metin.splitlines():
            if "Traceback" in s or "Error" in s:
                self.gunluk.appendPlainText(s)

    def _bitti(self, kod, _durum):
        self.surec = None
        self.durdur.setEnabled(False)
        if kod != 0:
            self.durum.setText("Eğitim hatayla bitti; ayrıntılar aşağıda.")
        self.yenile()
        self.profil_degisti()

    def _sil(self):
        it = self.liste.currentItem()
        if not it:
            return
        m = it.data(Qt.ItemDataRole.UserRole)
        if self.surec is not None and m["ad"] == self._egitilen:
            QMessageBox.information(self, "Sil", "Eğitilmekte olan profil silinemez; önce durdur.")
            return
        if QMessageBox.question(self, "Sil", f"'{m['ad']}' profili ve tüm eğitim dosyaları silinsin mi?") == \
                QMessageBox.StandardButton.Yes:
            profiller.sil("ses", m["ad"])
            self.yenile()
            self.profil_degisti()

    def kapanirken(self):
        if self.surec is not None:
            self._durdur()
            self.surec.waitForFinished(15000)
