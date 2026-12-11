"""Kurulum sayfası: sanal kamera, sanal mikrofon, modeller ve ROCm eğitim ortamı — tek yerden, tek tıkla."""
from __future__ import annotations

import webbrowser

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
                               QWidget)

from ..core import kurulum, profiller
from ..core.ayarlar import Ayarlar
from ..core.modeller import KOK, MODELLER, altyazi_modelleri, ceviri_modelleri, toplu_indir
from .ortak import Isci, hata_goster


class _Satir(QFrame):
    """Bir kurulum öğesi: başlık + durum göstergesi + açıklama + eylem düğmeleri."""

    def __init__(self, baslik: str, aciklama: str, parent=None):
        super().__init__(parent)
        self.setObjectName("kart")
        k = QHBoxLayout(self)
        k.setContentsMargins(16, 12, 16, 12)
        self.isaret = QLabel("●")
        self.isaret.setFixedWidth(22)
        self.isaret.setStyleSheet("font-size: 15pt;")
        sol = QVBoxLayout()
        b = QLabel(f"<b>{baslik}</b>")
        self.durum = QLabel("denetleniyor…")
        self.durum.setObjectName("ikincil")
        self.durum.setWordWrap(True)
        a = QLabel(aciklama)
        a.setObjectName("ikincil")
        a.setWordWrap(True)
        sol.addWidget(b)
        sol.addWidget(self.durum)
        sol.addWidget(a)
        k.addWidget(self.isaret, 0, Qt.AlignmentFlag.AlignTop)
        k.addLayout(sol, 1)
        self.dugmeler = QHBoxLayout()
        k.addLayout(self.dugmeler)

    def dugme(self, metin: str, fn, birincil: bool = False) -> QPushButton:
        d = QPushButton(metin)
        if birincil:
            d.setObjectName("birincil")
        d.clicked.connect(fn)
        self.dugmeler.addWidget(d)
        return d

    def goster(self, durum: kurulum.Durum):
        self.durum.setText(durum.ozet)
        self.isaret.setObjectName("iyi" if durum.hazir else "uyari")
        self.isaret.style().unpolish(self.isaret)      # objectName değişince QSS'i yeniden uygula
        self.isaret.style().polish(self.isaret)


class KurulumSayfasi(QWidget):
    def __init__(self, ayarlar: Ayarlar, parent=None):
        super().__init__(parent)
        self.ay = ayarlar
        self._isci: Isci | None = None
        self._surec: QProcess | None = None
        self._amd: str | None = None
        k = QVBoxLayout(self)
        k.setSpacing(12)

        self.kamera = _Satir("Sanal kamera", "Zoom, Discord, Teams, Meet, OBS ve tarayıcılarda kamera listesinde "
                                             "\"AlterLive Camera\" olarak görünür. Bir kez kurulur; Windows yönetici "
                                             "izni sorar. Sürücü: Unity Capture (MIT).")
        self.kamera_kur = self.kamera.dugme("Kur", self._kamera_kur, birincil=True)
        self.kamera_kaldir = self.kamera.dugme("Kaldır", self._kamera_kaldir)
        k.addWidget(self.kamera)

        self.mikrofon = _Satir("Sanal mikrofon", "Dönüştürülmüş ses \"CABLE Input\"a gönderilir; uygulamalarda mikrofon "
                                                 "olarak \"CABLE Output\" seçilir. VB-Audio Virtual Cable ücretsizdir; "
                                                 "sürücü imzası gerektirdiği için kendi sitesinden kurulur.")
        self.mikrofon.dugme("İndirme sayfası", lambda: webbrowser.open(kurulum.VB_CABLE_SAYFA))
        self.mikrofon.dugme("Ses ayarları", lambda: QDesktopServices.openUrl(QUrl("ms-settings:sound")))
        k.addWidget(self.mikrofon)

        self.modeller = _Satir("Yapay zekâ modelleri", "Yüz tespiti, kimlik, yüz değiştirme, ses içeriği ve perde "
                                                       "modelleri (~2 GB). İlk açılışta inerler; eksik varsa buradan "
                                                       "tamamlanır. Arka plan modeli (26 MB) isteğe bağlıdır.")
        self.model_indir = self.modeller.dugme("Eksikleri indir", self._model_indir)
        self.modeller.dugme("Klasörü aç", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(KOK / "models"))))
        k.addWidget(self.modeller)

        self.rocm = _Satir("Hızlı eğitim (AMD ROCm)", "AMD RX 7000 / 9000 kartlarda ses ve yüz eğitimini AMD'nin resmi "
                                                      "ROCm PyTorch'u ile çalıştırır. Python 3.12 proje klasörüne kurulur, "
                                                      "sistemdeki Python'a dokunulmaz. NVIDIA'da gerekmez (CUDA).")
        self.rocm_kur = self.rocm.dugme("Kur", self._rocm_kur)
        k.addWidget(self.rocm)
        self.ceviri = _Satir("Eşzamanlı çeviri", "Türkçe konuşmanı Canlı sayfasında seçtiğin dile çevirip eğittiğin sesle "
                                                 "seslendirir: Whisper, opus-mt ve Supertonic modelleri. Başka hedef diller "
                                                 "seçilince iner. Hepsi bu bilgisayarda çalışır.")
        self.ceviri_indir = self.ceviri.dugme("İndir", self._ceviri_indir)
        k.addWidget(self.ceviri)
        self.altyazi = _Satir("Altyazı", "Hoparlörden çıkan konuşmayı seçili dile çevirip ekranda gösterir. Whisper ve "
                                         "opus-mt modellerini kullanır; duyulan dilin modeli ilk duyulduğunda iner.")
        self.altyazi_indir = self.altyazi.dugme("İndir", self._altyazi_indir)
        k.addWidget(self.altyazi)
        self.demo = _Satir("Demo karakter", "\"Nova\": tamamen kurgusal bir karakter. Yüzü sentetik yüzlerin kimlik "
                                            "karışımı, sesi açık lisanslı TTS seslerinin karışımıdır; gerçek bir kişiye "
                                            "ait değildir. Uygulamayı kendi kaydın olmadan denemek içindir.")
        self.demo.dugme("Geri yükle", self._demo_geri)
        k.addWidget(self.demo)
        self.gunluk = QPlainTextEdit()
        self.gunluk.setReadOnly(True)
        self.gunluk.setMaximumHeight(160)
        self.gunluk.setVisible(False)
        k.addWidget(self.gunluk)
        k.addStretch()
        self.yenile()

    # ------------------------------------------------------------ durum
    def yenile(self):
        kd = kurulum.sanal_kamera_durumu()
        self.kamera.goster(kd)
        self.kamera_kur.setText("Yeniden kur" if kd.hazir else "Kur")
        self.kamera_kur.setObjectName("" if kd.hazir else "birincil")
        self.kamera_kur.style().unpolish(self.kamera_kur)
        self.kamera_kur.style().polish(self.kamera_kur)
        self.kamera_kaldir.setEnabled(kd.hazir)
        self.mikrofon.goster(kurulum.sanal_mikrofon_durumu())
        md = kurulum.model_durumu()
        self.modeller.goster(md)
        self.model_indir.setEnabled(not md.hazir or not MODELLER["modnet.onnx"].yol.exists())
        cd = kurulum.ceviri_durumu(self.ay.hedef_dil)
        self.ceviri.goster(cd)
        self.ceviri_indir.setEnabled(not cd.hazir)
        ad = kurulum.altyazi_durumu(self.ay.altyazi_kaynak, self.ay.altyazi_hedef)
        self.altyazi.goster(ad)
        self.altyazi_indir.setEnabled(not ad.hazir)
        from ..core import demo
        adlar = sorted({demo.paket.bilgi(p)["paket"]["ad"] for p in demo.paketler()})
        var = [a for a in adlar if all(any(m["ad"] == a for m in profiller.listele(t))
                                       for t in {demo.paket.bilgi(p)["paket"]["tur"] for p in demo.paketler()
                                                 if demo.paket.bilgi(p)["paket"]["ad"] == a})]
        eksik = demo.indirilmemis()
        if eksik:
            ozet = (f"{len(eksik)} demo paketi indirilmemiş: depo Git LFS olmadan klonlanmış. Proje klasöründe "
                    "\"git lfs install\" ve \"git lfs pull\" çalıştırın.")
        elif var:
            ozet = f"Kurulu: {', '.join(var)}"
        else:
            ozet = "Silinmiş; geri yüklenebilir" if adlar else "Demo paketi bulunamadı"
        self.demo.goster(kurulum.Durum(bool(adlar) and len(var) == len(adlar) and not eksik, ozet))
        self.demo.setVisible(bool(adlar) or bool(eksik))
        if self._amd is None:
            self._amd = kurulum.amd_ekran_karti() or ""
        rd = kurulum.rocm_durumu(self._amd or None)
        self.rocm.goster(rd)
        self.rocm_kur.setEnabled(bool(self._amd) and not rd.hazir and self._surec is None)
        self.rocm_kur.setText("Yeniden kur" if (kurulum.ROCM_ORTAMI / "Scripts").exists() and not rd.hazir else "Kur")

    def showEvent(self, e):
        super().showEvent(e)
        self.yenile()

    # ------------------------------------------------------------ eylemler
    def _arka(self, fn, satir: _Satir, mesaj: str, bitince):
        if self._isci is not None:
            return
        satir.durum.setText(mesaj)
        self._isci = Isci(lambda i, p: fn(), self)

        def tamam(sonuc):
            self._isci = None
            bitince(sonuc)
            self.yenile()

        def hata(m):
            self._isci = None
            self.yenile()
            if "izni verilmedi" in m:
                QMessageBox.information(self, "İptal edildi", "Yönetici izni verilmediği için kurulum yapılmadı.")
            else:
                hata_goster(self, "Kurulum hatası", m)

        self._isci.bitti.connect(tamam)
        self._isci.hata.connect(hata)
        self._isci.start()

    def _kamera_kur(self):
        self._arka(kurulum.sanal_kamera_kur, self.kamera, "Kuruluyor… (Windows yönetici izni soracak)",
                   lambda d: QMessageBox.information(
                       self, "Sanal kamera", f"{d.ozet}\n\nAçık olan görüntülü görüşme uygulamalarını yeniden başlatın; "
                                             "kamera listesinde \"AlterLive Camera\" görünecek.")
                   if d.hazir else hata_goster(self, "Sanal kamera", d.ozet))

    def _kamera_kaldir(self):
        if QMessageBox.question(self, "Sanal kamerayı kaldır",
                                "Sanal kamera sürücüsü kaldırılsın mı?") != QMessageBox.StandardButton.Yes:
            return
        self._arka(kurulum.sanal_kamera_kaldir, self.kamera, "Kaldırılıyor…", lambda d: None)

    def _model_indir(self):
        eksik = [m for m in MODELLER.values() if m.grup != "ceviri" and not m.yol.exists()]

        def is_():
            toplu_indir(eksik)
            return len(eksik)
        self._arka(is_, self.modeller, f"{len(eksik)} model indiriliyor…", lambda n: None)

    def _ceviri_indir(self):
        eksik = [m for m in ceviri_modelleri(self.ay.hedef_dil) if not m.yol.exists()]

        def is_():
            toplu_indir(eksik)
            return len(eksik)
        self._arka(is_, self.ceviri, f"{len(eksik)} dosya indiriliyor…", lambda n: None)

    def _altyazi_indir(self):
        eksik = [m for m in altyazi_modelleri(self.ay.altyazi_kaynak, self.ay.altyazi_hedef) if not m.yol.exists()]

        def is_():
            toplu_indir(eksik)
            return len(eksik)
        self._arka(is_, self.altyazi, f"{len(eksik)} dosya indiriliyor…", lambda n: None)

    def _demo_geri(self):
        from ..core import demo
        eklenen = demo.geri_yukle()
        self.yenile()
        QMessageBox.information(self, "Demo", "Eklendi: " + ", ".join(eklenen) if eklenen else
                                "Demo profilleri zaten yüklü.")

    def _rocm_kur(self):
        if QMessageBox.question(
                self, "ROCm eğitim ortamı",
                "AMD'nin ROCm PyTorch paketleri indirilecek (~4 GB) ve proje klasörüne ayrı bir eğitim ortamı kurulacak.\n"
                "Adrenalin 26.2.2 veya daha yeni sürücü gerekir. Devam edilsin mi?") != QMessageBox.StandardButton.Yes:
            return
        self.gunluk.clear()
        self.gunluk.setVisible(True)
        self._surec = QProcess(self)
        self._surec.setWorkingDirectory(str(KOK))
        self._surec.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._surec.readyReadStandardOutput.connect(
            lambda: self.gunluk.appendPlainText(bytes(self._surec.readAllStandardOutput()).decode("utf-8", "replace")
                                                .rstrip()))
        self._surec.finished.connect(self._rocm_bitti)
        self._surec.start("cmd.exe", ["/c", str(kurulum.ROCM_BETIGI)])
        self.rocm.durum.setText("Kuruluyor… (birkaç dakika sürebilir)")
        self.rocm_kur.setEnabled(False)

    def _rocm_bitti(self, kod: int, _durum):
        self._surec = None
        self.yenile()
        if kod == 0:
            QMessageBox.information(self, "ROCm", "Eğitim ortamı hazır. Yeni eğitimler otomatik olarak ROCm ile çalışacak.")
        else:
            hata_goster(self, "ROCm", "Kurulum tamamlanamadı; ayrıntılar günlükte. Eğitim DirectML ile çalışmaya devam eder.")
