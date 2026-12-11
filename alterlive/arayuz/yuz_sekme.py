"""Yüz profilleri sekmesi: listeleme, yeni profil sihirbazı, silme, eğitim."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressDialog,
                               QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from ..core import profiller
from .diyaloglar import ProfilRizaDiyalogu
from . import paket_islem
from .ortak import Isci, bgr_pixmap, hata_goster

DOSYA_FILTRESI = "Resim ve videolar (*.jpg *.jpeg *.png *.webp *.bmp *.mp4 *.mov *.mkv *.avi *.webm *.m4v *.wmv)"


class KumeSecDiyalogu(QDialog):
    """Bulunan kişileri gösterir; kullanıcı hedef kişiyi seçip profile ad verir."""

    def __init__(self, kumeler, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Hedef kişiyi seç")
        self.resize(900, 600)
        k = QVBoxLayout(self)
        k.addWidget(QLabel(f"{sum(x.sayi for x in kumeler)} yüz bulundu, {len(kumeler)} kişiye ayrıldı. "
                           "Profilini oluşturmak istediğin kişiyi seç:"))
        alan = QScrollArea()
        alan.setWidgetResizable(True)
        ic = QWidget()
        izgara = QVBoxLayout(ic)
        self.grup = QButtonGroup(self)
        for i, kume in enumerate(kumeler[:12]):
            satir = QHBoxLayout()
            r = QRadioButton(f"Kişi {i + 1}  ({kume.sayi} görüntü)")
            r.setChecked(i == 0)
            self.grup.addButton(r, i)
            satir.addWidget(r)
            for kapak in kume.kapaklar(8):
                l = QLabel()
                l.setPixmap(bgr_pixmap(kapak, 80, 80))
                satir.addWidget(l)
            satir.addStretch()
            izgara.addLayout(satir)
        izgara.addStretch()
        alan.setWidget(ic)
        k.addWidget(alan, 1)
        self.ad = QLineEdit()
        self.ad.setPlaceholderText("Profil adı")
        k.addWidget(self.ad)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        b.button(QDialogButtonBox.StandardButton.Ok).setText("Profili oluştur")
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        self.ad.textChanged.connect(lambda t: b.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(t.strip())))
        b.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        k.addWidget(b)

    def secim(self) -> int:
        return self.grup.checkedId()


class YuzSekme(QWidget):
    def __init__(self, ayarlar, profil_degisti, parent=None):
        super().__init__(parent)
        self.ay = ayarlar
        self.profil_degisti = profil_degisti
        k = QHBoxLayout(self)
        sol = QVBoxLayout()
        self.liste = QListWidget()
        self.liste.setViewMode(QListWidget.ViewMode.IconMode)
        self.liste.setIconSize(QSize(128, 128))
        self.liste.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.liste.setSpacing(10)
        self.liste.currentItemChanged.connect(self._secildi)
        sol.addWidget(self.liste, 1)
        dug = QHBoxLayout()
        yeni = QPushButton("+ Yeni yüz profili")
        yeni.setObjectName("birincil")
        yeni.clicked.connect(self._yeni)
        self.egit = QPushButton("Eğit (kişiye özel model)…")
        self.egit.clicked.connect(self._egit)
        self.sil = QPushButton("Sil")
        self.sil.clicked.connect(self._sil)
        for w in (yeni, self.egit, self.sil):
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
        if paket_islem.ice_aktar(self, self.ay, "yuz"):
            self.yenile()
            self.profil_degisti()

    def yenile(self):
        self.liste.clear()
        for m in profiller.listele("yuz"):
            kapak = Path(m["klasor"]) / "kapak.jpg"
            it = QListWidgetItem(QIcon(QPixmap(str(kapak))) if kapak.exists() else QIcon(), m["ad"])
            it.setData(Qt.ItemDataRole.UserRole, m)
            self.liste.addItem(it)

    def _secildi(self, it, _=None):
        if not it:
            self.detay.setText("Bir profil seç.")
            return
        m = it.data(Qt.ItemDataRole.UserRole)
        r = m.get("riza", {})
        beyan = {"kendim": "kendi yüzü", "rizali_kisi": f"rızalı kişi ({r.get('rizali_kisi', '')})",
                 "kurgusal": "kurgusal/yapay"}.get(r.get("beyan"), "—")
        uyarilar = "".join(f"<li>{u}</li>" for u in m.get("uyarilar", []))
        self.detay.setText(
            f"<h3>{m['ad']}</h3>"
            f"<b>Kademe:</b> {m.get('kademe', 'aninda')}<br>"
            f"<b>Profil gücü:</b> %{100 * m.get('guc', 0):.0f} ({m.get('ornek', 0)} örnek, {m.get('elenen', 0)} elendi)<br>"
            f"<b>Oluşturma:</b> {m.get('olusturma', '')}<br>"
            f"<b>Rıza beyanı:</b> {beyan} — {r.get('ad_soyad', '')} ({r.get('tarih', '')})<br>"
            f"<b>Kaynak dosya:</b> {len(m.get('kaynaklar', []))}"
            + (f"<br><br><b>Öneriler:</b><ul>{uyarilar}</ul>" if uyarilar else ""))

    def _yeni(self):
        dosyalar, _ = QFileDialog.getOpenFileNames(self, "Hedef yüzün resim ve videolarını seç", "", DOSYA_FILTRESI)
        if dosyalar:
            self.yeni_dosyalarla(dosyalar)

    def yeni_dosyalarla(self, dosyalar: list[str]):
        """Verilen dosyalarla yeni profil akışı (Kayıt stüdyosu da bunu kullanır)."""
        riza_d = ProfilRizaDiyalogu("yuz", (self.ay.sozlesme_onayi or {}).get("ad_soyad", ""), self)
        if riza_d.exec() != QDialog.DialogCode.Accepted:
            return
        riza = riza_d.kayit()
        ilerleme = QProgressDialog("Yüzler aranıyor…", "İptal", 0, 100, self)
        ilerleme.setWindowTitle("Yüz profili")
        ilerleme.setWindowModality(Qt.WindowModality.WindowModal)
        ilerleme.setMinimumDuration(0)

        def is_(ilerle, iptal):
            from ..egitim.yuz_profili import YuzToplayici, kumele
            ornekler = YuzToplayici().topla([Path(d) for d in dosyalar], ilerle, iptal=iptal)
            return kumele(ornekler)

        isci = Isci(is_, self)
        ilerleme.canceled.connect(isci.iptal_et)
        isci.ilerleme.connect(lambda p, m: (ilerleme.setValue(int(p * 100)), ilerleme.setLabelText(m)))
        isci.hata.connect(lambda m: (ilerleme.close(), hata_goster(self, "Hata", m)))
        isci.bitti.connect(lambda kumeler: (ilerleme.close(), self._kume_sec(kumeler, riza, dosyalar)))
        self._isci = isci
        isci.start()

    def _kume_sec(self, kumeler, riza, dosyalar):
        if not kumeler:
            QMessageBox.warning(self, "Yüz bulunamadı", "Seçilen dosyalarda yeterince büyük ve net yüz bulunamadı.")
            return
        d = KumeSecDiyalogu(kumeler, self)
        if d.exec() != QDialog.DialogCode.Accepted:
            return
        from ..egitim.yuz_profili import profil_kaydet
        ad = d.ad.text().strip()
        if profiller.klasor("yuz", ad).exists():
            if QMessageBox.question(self, "Üzerine yaz", f"'{ad}' zaten var. Üzerine yazılsın mı?") != \
                    QMessageBox.StandardButton.Yes:
                return
        profil_kaydet(ad, kumeler[d.secim()], riza, [Path(x) for x in dosyalar])
        self.yenile()
        self.profil_degisti()

    def _sil(self):
        it = self.liste.currentItem()
        if not it:
            return
        m = it.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self, "Sil", f"'{m['ad']}' profili ve tüm dosyaları silinsin mi?") == \
                QMessageBox.StandardButton.Yes:
            profiller.sil("yuz", m["ad"])
            self.yenile()
            self.profil_degisti()

    def _egit(self):
        it = self.liste.currentItem()
        if not it:
            QMessageBox.information(self, "Eğitim", "Önce bir yüz profili seç.")
            return
        from .egitim_diyalog import YuzEgitimDiyalogu
        d = YuzEgitimDiyalogu(it.data(Qt.ItemDataRole.UserRole), self.ay, self)
        d.exec()
        self.yenile()
        self.profil_degisti()
