"""Canlı sekmesi: kamera + mikrofon dönüşümü, cihaz/profil seçimi, ayarlar ve ölçümler."""
from __future__ import annotations

import html
import logging
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSlider,
                               QVBoxLayout, QWidget)

from ..core import profiller, ses_profilleri
from ..core.ayarlar import ON_AYARLAR, Ayarlar
from ..ceviri import sozluk
from ..core import diller
from ..core.diller import KONUSMA_HEDEFLERI
from ..core.modeller import MODELLER, ceviri_modelleri, toplu_indir
from .dokum_kutusu import DokumKutusu
from .ortak import Isci, anlasilir_ses_hatasi, bgr_pixmap, hata_goster

log = logging.getLogger(__name__)


def _kaydirici(en_az: int, en_cok: int, deger: float, olcek: float = 1.0) -> QSlider:
    s = QSlider(Qt.Orientation.Horizontal)
    s.setRange(en_az, en_cok)
    s.setValue(int(round(deger * olcek)))
    return s


class CanliSekme(QWidget):
    def __init__(self, ayarlar: Ayarlar, kurulum_ac=None, parent=None):
        super().__init__(parent)
        self.ay = ayarlar
        self._kurulum_ac = kurulum_ac
        self.goruntu = None       # GoruntuMotoru
        self.ses = None           # SesSureci
        self._ses_durum: dict = {}
        self._isci: Isci | None = None
        self._kapaniyor = False

        ana = QHBoxLayout(self)
        # ---------------- sol: önizleme + ana düğmeler
        sol = QVBoxLayout()
        self.onizleme = QLabel("Başlat'a bas — kamera önizlemesi burada görünecek")
        self.onizleme.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.onizleme.setMinimumSize(640, 360)
        self.onizleme.setObjectName("onizleme")
        sol.addWidget(self.onizleme, 1)
        dugmeler = QHBoxLayout()
        self.baslat = QPushButton("▶  Başlat")
        self.baslat.setObjectName("birincil")
        self.baslat.clicked.connect(self._baslat_durdur)
        self.goruntu_ac = QPushButton("Görüntü dönüşümü")
        self.goruntu_ac.setCheckable(True)
        self.goruntu_ac.setChecked(True)
        self.goruntu_ac.toggled.connect(self._goruntu_ac_kapa)
        self.ses_ac = QPushButton("Ses dönüşümü")
        self.ses_ac.setCheckable(True)
        self.ses_ac.setChecked(True)
        self.ses_ac.toggled.connect(lambda v: self.ses and self.ses.aktif(v))
        self.orijinal = QCheckBox("Orijinali göster")
        for w in (self.baslat, self.goruntu_ac, self.ses_ac, self.orijinal):
            dugmeler.addWidget(w)
        dugmeler.addStretch()
        sol.addLayout(dugmeler)
        self.olcum = QLabel("—")
        self.olcum.setObjectName("olcum")
        sol.addWidget(self.olcum)
        self.altyazi = QLabel()
        self.altyazi.setObjectName("kart")
        self.altyazi.setWordWrap(True)
        self.altyazi.setTextFormat(Qt.TextFormat.RichText)
        self.altyazi.setContentsMargins(14, 10, 14, 10)
        self.altyazi.setVisible(False)
        self._altyazilar: list[dict] = []
        sol.addWidget(self.altyazi)
        self.dokum = DokumKutusu("Çeviri dökümü", "ceviri")
        self.dokum.setVisible(False)          # ilk çeviriyle görünür, durdurunca kaydedilebilsin diye kalır
        sol.addWidget(self.dokum)
        self.uyari = QLabel("")
        self.uyari.setObjectName("uyari")
        self.uyari.setWordWrap(True)
        sol.addWidget(self.uyari)
        self.sanal_kur = QPushButton("Sanal kamerayı kur…")
        self.sanal_kur.setVisible(False)
        self.sanal_kur.clicked.connect(self._sanal_kamera_kur)
        sol.addWidget(self.sanal_kur, 0, Qt.AlignmentFlag.AlignLeft)
        ana.addLayout(sol, 3)

        # ---------------- sağ: profiller, cihazlar, ayarlar
        sag_ic = QWidget()
        sag = QVBoxLayout(sag_ic)
        g = QGroupBox("Profiller")
        f = QFormLayout(g)
        self.yuz_profil = QComboBox()
        self.ses_profil = QComboBox()
        f.addRow("Yüz", self.yuz_profil)
        f.addRow("Ses", self.ses_profil)
        self.yuz_profil.currentIndexChanged.connect(self._yuz_profili_degisti)
        self.ses_profil.currentIndexChanged.connect(self._ses_profili_degisti)
        sag.addWidget(g)

        g = QGroupBox("Eşzamanlı çeviri")
        v = QVBoxLayout(g)
        self.ceviri = QCheckBox("Türkçe konuşmamı seçili sesle hedef dilde seslendir")
        self.ceviri.setChecked(self.ay.ceviri_modu)
        self.ceviri.toggled.connect(self._ceviri_degisti)
        v.addWidget(self.ceviri)
        self.ceviri_bilgi = QLabel("Her ifaden bittikten yaklaşık 1,5 sn sonra çevirisi duyulur. Yanlış çeviriyi altyazıdan "
                                   "takip et. Modeller ilk kullanımda iner (~3.5 GB, dil başına +0.4 GB).")
        self.ceviri_bilgi.setObjectName("ikincil")
        self.ceviri_bilgi.setWordWrap(True)
        v.addWidget(self.ceviri_bilgi)
        fc = QFormLayout()
        self.ton_gucu = _kaydirici(0, 100, self.ay.ton_gucu, 100)
        self.ton_gucu.setToolTip("Heyecan, ses yüksekliği ve konuşma hızı İngilizceye ne kadar taşınsın. 0: kapalı.")
        self.ton_gucu.valueChanged.connect(self._ton_gucu_degisti)
        fc.addRow("Ton aktarımı", self.ton_gucu)
        self.hedef_dil = QComboBox()
        for kod in KONUSMA_HEDEFLERI:
            self.hedef_dil.addItem(diller.ad(kod), kod)
        self.hedef_dil.setCurrentIndex(max(0, self.hedef_dil.findData(self.ay.hedef_dil)))
        self.hedef_dil.activated.connect(self._hedef_dil_degisti)
        fc.insertRow(0, "Hedef dil", self.hedef_dil)
        v.addLayout(fc)
        self.cevirmen = QCheckBox("Çevirmen modu: Türkçem çevirinin altında kısık duyulsun")
        self.cevirmen.setToolTip("Gerçek sesin dönüştürülmeden, kısık olarak iletilir.")
        self.cevirmen.setChecked(self.ay.cevirmen_modu)
        self.cevirmen.toggled.connect(self._cevirmen_degisti)
        v.addWidget(self.cevirmen)
        sozluk_d = QPushButton("Terim sözlüğü…")
        sozluk_d.clicked.connect(self._sozluk_ac)
        v.addWidget(sozluk_d, 0, Qt.AlignmentFlag.AlignLeft)
        sag.addWidget(g)

        g = QGroupBox("Cihazlar")
        f = QFormLayout(g)
        self.kamera = QComboBox()
        self.mikrofon = QComboBox()
        self.cikis = QComboBox()
        self.izleme = QComboBox()
        f.addRow("Kamera", self.kamera)
        f.addRow("Mikrofon", self.mikrofon)
        f.addRow("Ses çıkışı", self.cikis)
        f.addRow("Kulaklıkta dinle", self.izleme)
        bilgi = QLabel("Zoom/Discord/Teams/Meet/OBS'de kamera olarak <b>AlterLive Camera</b>, "
                       "mikrofon olarak <b>CABLE Output</b> seç.")
        bilgi.setWordWrap(True)
        f.addRow(bilgi)
        sag.addWidget(g)

        g = QGroupBox("Ayarlar")
        f = QFormLayout(g)
        self.on_ayar = QComboBox()
        for k, v in ON_AYARLAR.items():
            self.on_ayar.addItem(v["ad"], k)
        self.on_ayar.setCurrentIndex(max(0, self.on_ayar.findData(self.ay.on_ayar)))
        self.on_ayar.currentIndexChanged.connect(self._on_ayar_degisti)
        f.addRow("Ön ayar", self.on_ayar)
        perde = QHBoxLayout()
        self.perde = _kaydirici(-24, 24, self.ay.yari_ton)
        self.perde_etiket = QLabel()
        self.perde.valueChanged.connect(self._perde_degisti)
        oto = QPushButton("Otomatik")
        oto.setToolTip("Kendi ses perdeni hedef sesin perdesine taşır (önce 'Sesimi ölç').")
        oto.clicked.connect(self._otomatik_perde)
        olc = QPushButton("Sesimi ölç")
        olc.setToolTip("6 saniye normal konuş; kendi perde aralığın ölçülür.")
        olc.clicked.connect(self._sesimi_olc)
        perde.addWidget(self.perde, 1)
        perde.addWidget(self.perde_etiket)
        perde.addWidget(oto)
        perde.addWidget(olc)
        f.addRow("Perde (yarım ton)", perde)
        self.maske = _kaydirici(5, 100, self.ay.maske_yumusaklik, 100)
        self.maske.valueChanged.connect(lambda v: self._goruntu_ayar(maske_yumusaklik=v / 100))
        f.addRow("Maske yumuşaklığı", self.maske)
        self.renk = _kaydirici(0, 100, self.ay.renk_esleme, 100)
        self.renk.valueChanged.connect(lambda v: self._goruntu_ayar(renk_esleme=v / 100))
        f.addRow("Renk eşleme", self.renk)
        self.iyilestir = _kaydirici(0, 100, self.ay.iyilestirme, 100)
        self.iyilestir.valueChanged.connect(lambda v: self._goruntu_ayar(iyilestirme=v / 100))
        f.addRow("Yüz iyileştirme", self.iyilestir)
        self.ortulme = QCheckBox("El/gözlük/saç önünde kalsın (örtülme maskesi)")
        self.ortulme.setChecked(self.ay.ortulme_maskesi)
        self.ortulme.toggled.connect(lambda v: self._goruntu_ayar(ortulme_maskesi=v))
        f.addRow(self.ortulme)
        senk = QHBoxLayout()
        self.senk_oto = QCheckBox("Otomatik")
        self.senk_oto.setChecked(self.ay.senkron_otomatik)
        self.senk = _kaydirici(0, 500, self.ay.senkron_ms)
        self.senk_etiket = QLabel()
        self.senk.valueChanged.connect(self._senkron_degisti)
        self.senk_oto.toggled.connect(lambda v: (self.senk.setEnabled(not v), self._senkron_degisti()))
        senk.addWidget(self.senk_oto)
        senk.addWidget(self.senk, 1)
        senk.addWidget(self.senk_etiket)
        f.addRow("Dudak senkronu", senk)
        self.filigran = QCheckBox("Görünür 'AI' işareti")
        self.filigran.setChecked(self.ay.gorunur_filigran)
        self.filigran.toggled.connect(self._filigran_degisti)
        f.addRow(self.filigran)
        sag.addWidget(g)

        g = QGroupBox("Arka plan")
        f = QFormLayout(g)
        self.arka_mod = QComboBox()
        for anahtar, ad in (("kapali", "Kapalı"), ("bulanik", "Bulanıklaştır"), ("gorsel", "Görsel ile değiştir"),
                            ("renk", "Düz renk")):
            self.arka_mod.addItem(ad, anahtar)
        self.arka_mod.setCurrentIndex(max(0, self.arka_mod.findData(self.ay.arka_plan)))
        self.arka_mod.currentIndexChanged.connect(self._arka_degisti)
        f.addRow("Mod", self.arka_mod)
        self.arka_bulanik = _kaydirici(0, 100, self.ay.arka_plan_bulaniklik, 100)
        self.arka_bulanik.valueChanged.connect(lambda v: self._goruntu_ayar(arka_plan_bulaniklik=v / 100))
        f.addRow("Bulanıklık", self.arka_bulanik)
        gs = QHBoxLayout()
        self.arka_gorsel = QLabel(Path(self.ay.arka_plan_gorsel).name if self.ay.arka_plan_gorsel else "—")
        self.arka_gorsel.setObjectName("ikincil")
        sec = QPushButton("Seç…")
        sec.clicked.connect(self._arka_gorsel_sec)
        gs.addWidget(self.arka_gorsel, 1)
        gs.addWidget(sec)
        f.addRow("Görsel", gs)
        sag.addWidget(g)
        sag.addStretch()
        kaydir = QScrollArea()
        kaydir.setWidgetResizable(True)
        kaydir.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        kaydir.setWidget(sag_ic)
        kaydir.setMinimumWidth(470)
        for combo in (self.yuz_profil, self.ses_profil, self.kamera, self.mikrofon, self.cikis, self.izleme):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(18)
        ana.addWidget(kaydir, 2)

        self._perde_degisti(self.perde.value())
        self._senkron_degisti()
        self.senk.setEnabled(not self.senk_oto.isChecked())
        self.yenile()
        self._kare_zaman = QTimer(self)
        self._kare_zaman.timeout.connect(self._onizleme_guncelle)
        self._olcum_zaman = QTimer(self)
        self._olcum_zaman.timeout.connect(self._olcum_guncelle)

    # ================================================================ listeler
    def yenile(self):
        """Profil ve cihaz listelerini yeniden doldurur."""
        from ..ses.motor import cihazlar, sanal_mikrofon_bul, varsayilan_mikrofon
        from ..video.cihazlar import kameralar
        ses_profilleri.demo_olustur()
        for combo, tur, secili in ((self.yuz_profil, "yuz", self.ay.yuz_profili),
                                   (self.ses_profil, "ses", self.ay.ses_profili)):
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("— Yok (dönüşüm yok) —", None)
            for m in profiller.listele(tur):
                etiket = m["ad"] + ("  [demo]" if m.get("demo") else
                                    "" if m.get("kademe") in (None, "aninda", "demo") else f"  [{m['kademe']}]")
                combo.addItem(etiket, m)
            i = next((j for j in range(combo.count()) if combo.itemData(j) and combo.itemData(j)["ad"] == secili), 0)
            combo.setCurrentIndex(i)
            combo.blockSignals(False)
        self.kamera.clear()
        for k in kameralar():
            self.kamera.addItem(k.ad, k.indeks)
        self.kamera.setCurrentIndex(max(0, self.kamera.findData(self.ay.kamera)))
        self.mikrofon.clear()
        self.cikis.clear()
        self.izleme.clear()
        self.izleme.addItem("— Kapalı —", None)
        for c in cihazlar():
            if c.giris and "cable output" not in c.ad.lower():
                self.mikrofon.addItem(c.ad, c.indeks)
            if c.cikis:
                self.cikis.addItem(c.ad, c.indeks)
                if "cable" not in c.ad.lower():
                    self.izleme.addItem(c.ad, c.indeks)
        def sec(combo, ad, varsayilan):
            k = combo.findText(ad) if ad else -1
            if k < 0 and varsayilan is not None:
                k = combo.findData(varsayilan)
            if k >= 0:
                combo.setCurrentIndex(k)

        sanal = sanal_mikrofon_bul()
        sec(self.mikrofon, self.ay.mikrofon_adi, varsayilan_mikrofon())
        sec(self.cikis, self.ay.ses_cikisi_adi, sanal.indeks if sanal else None)
        sec(self.izleme, self.ay.izleme_cikisi_adi, None)
        if sanal is None:
            self.uyari.setText("VB-Audio Virtual Cable bulunamadı: sanal mikrofon için https://vb-audio.com/Cable/ "
                               "adresinden ücretsiz kurulmalı.")

    # ================================================================ başlat / durdur
    def calisiyor(self) -> bool:
        return self.goruntu is not None or self.ses is not None

    def _baslat_durdur(self):
        if not self.baslat.isEnabled():      # başlatma sürerken kısayol ikinci motor açmasın
            return
        if self.calisiyor():
            self.durdur()
        else:
            self._baslat()

    def _ayarlari_kaydet(self):
        a = self.ay
        a.kamera = self.kamera.currentData() if self.kamera.count() else 0
        a.mikrofon = self.mikrofon.currentData()
        a.ses_cikisi = self.cikis.currentData()
        a.izleme_cikisi = self.izleme.currentData()
        a.mikrofon_adi = self.mikrofon.currentText()
        a.ses_cikisi_adi = self.cikis.currentText()
        a.izleme_cikisi_adi = self.izleme.currentText() if self.izleme.currentData() is not None else ""
        a.on_ayar = self.on_ayar.currentData()
        y, s = self.yuz_profil.currentData(), self.ses_profil.currentData()
        a.yuz_profili = y["ad"] if y else ""
        a.ses_profili = s["ad"] if s else ""
        a.yari_ton = self.perde.value()
        a.maske_yumusaklik = self.maske.value() / 100
        a.renk_esleme = self.renk.value() / 100
        a.iyilestirme = self.iyilestir.value() / 100
        a.ortulme_maskesi = self.ortulme.isChecked()
        a.senkron_otomatik = self.senk_oto.isChecked()
        a.senkron_ms = self.senk.value()
        a.gorunur_filigran = self.filigran.isChecked()
        a.arka_plan = self.arka_mod.currentData()
        a.arka_plan_bulaniklik = self.arka_bulanik.value() / 100
        a.ceviri_modu = self.ceviri.isChecked()
        a.ton_gucu = self.ton_gucu.value() / 100
        a.cevirmen_modu = self.cevirmen.isChecked()
        a.hedef_dil = self.hedef_dil.currentData()
        a.kaydet()

    def _baslat(self):
        self._ayarlari_kaydet()
        a = self.ay
        on = ON_AYARLAR[a.on_ayar]
        yuz_meta, ses_meta = self.yuz_profil.currentData(), self.ses_profil.currentData()
        kamera, giris, cikis, izleme = a.kamera, a.mikrofon, a.ses_cikisi, a.izleme_cikisi
        ceviri = a.ceviri_modu
        hedef_dil = a.hedef_dil
        self.baslat.setEnabled(False)
        self.baslat.setText("Başlatılıyor…")
        self.uyari.setText("")

        def is_(ilerleme, iptal):
            from ..ses.akis import AkisAyar
            from ..ses.surec import SesSureci
            from ..video.isleyici import GoruntuAyar
            from ..video.motor import GoruntuMotoru
            sonuc = {"goruntu": None, "ses": None, "hatalar": []}
            ilerleme(0.1, "görüntü motoru")
            try:
                gm = GoruntuMotoru(kamera, a.kamera_cozunurluk[0], a.kamera_cozunurluk[1], 30, GoruntuAyar(
                    degistirici=on["degistirici"], iyilestirme=max(a.iyilestirme, on["iyilestirme"]),
                    maske_yumusaklik=a.maske_yumusaklik, renk_esleme=a.renk_esleme,
                    ortulme_maskesi=a.ortulme_maskesi, gorunur_filigran=a.gorunur_filigran,
                    arka_plan=a.arka_plan, arka_plan_bulaniklik=a.arka_plan_bulaniklik,
                    arka_plan_gorsel=a.arka_plan_gorsel))
                sonuc["goruntu"] = gm
                if yuz_meta:
                    gm.profil_ayarla(profiller.yuz_kimligi(yuz_meta["klasor"]), profiller.yuz_ozel_model(yuz_meta))
            except Exception as e:  # noqa: BLE001
                log.exception("görüntü motoru")
                sonuc["hatalar"].append(f"Görüntü: {e}" + (" (yüz profili bozuk olabilir, başka profil seç)"
                                                           if sonuc["goruntu"] else ""))
                if sonuc["goruntu"]:             # kamera açık kalmasın
                    sonuc["goruntu"].kapat()
                    sonuc["goruntu"] = None
            if ceviri and not ses_meta:
                sonuc["hatalar"].append("Çeviri: Önce bir ses profili seç. Çeviri o sesle seslendirilir.")
            if ses_meta:
                ilerleme(0.5, "ses motoru")
                try:
                    idx = ses_profilleri.index_yolu(ses_meta)
                    idx = str(idx) if idx else None
                    pth = str(ses_profilleri.model_yolu(ses_meta))
                    index_orani = 0.5 if ses_meta.get("index") else 0.0
                    konusmaci = int(ses_meta.get("konusmaci", 0))
                    if ceviri:
                        from ..ceviri.surec import CeviriSureci
                        gereken = ceviri_modelleri(hedef_dil)
                        if any(not m.yol.exists() for m in gereken):
                            ilerleme(0.5, "çeviri modelleri indiriliyor")
                            toplu_indir(gereken, lambda i, n, m: ilerleme(0.5, f"çeviri modelleri iniyor {i}/{n}"))
                        ilerleme(0.7, "çeviri motoru")
                        # ön ayardan bağımsız: seslendirme gerçek zamandan hızlı, küçük blok gerekmez
                        ayar = AkisAyar(blok_sn=0.12, capraz_sn=0.04, baglam_sn=0.8, yari_ton=a.yari_ton,
                                        konusmaci=konusmaci, index_orani=index_orani)
                        sonuc["ses"] = CeviriSureci(pth, ayar, giris, cikis, izleme, idx,
                                                    hedef_f0=float(ses_meta.get("f0_medyan", 0.0)),
                                                    ton_gucu=a.ton_gucu, cevirmen_modu=a.cevirmen_modu,
                                                    sozluk=sozluk.oku(), hedef_dil=hedef_dil)
                    else:
                        ayar = AkisAyar(blok_sn=on["blok_sn"], capraz_sn=on["capraz_sn"], baglam_sn=on["baglam_sn"],
                                        yari_ton=a.yari_ton, konusmaci=konusmaci, index_orani=index_orani)
                        sonuc["ses"] = SesSureci(pth, ayar, giris, cikis, izleme, idx)
                except Exception as e:  # noqa: BLE001
                    log.exception("ses motoru")
                    sonuc["hatalar"].append(f"Ses: {anlasilir_ses_hatasi(e)}")
            return sonuc

        self._isci = Isci(is_, self)
        self._isci.ilerleme.connect(lambda p, m: self.baslat.setText(f"Başlatılıyor: {m}…"))
        self._isci.bitti.connect(self._baslatildi)
        self._isci.hata.connect(lambda m: (hata_goster(self, "Başlatılamadı", m), self._dugmeleri_sifirla()))
        self._isci.start()

    def _baslatildi(self, sonuc):
        self.goruntu, self.ses = sonuc["goruntu"], sonuc["ses"]
        if self.goruntu:
            self.goruntu.aktif = self.goruntu_ac.isChecked()
            if self.goruntu.durum.hata:
                self.uyari.setText("Sanal kamera yok: görüntü sadece önizlemede. "
                                   "Uygulamalarda görünmesi için sürücüyü kur.")
                self.sanal_kur.setVisible(True)
            else:
                self.sanal_kur.setVisible(False)
        if self.ses:
            self.ses.aktif(self.ses_ac.isChecked())
        if sonuc["hatalar"] and not self._kapaniyor:
            hata_goster(self, "Bazı parçalar başlatılamadı", "\n".join(sonuc["hatalar"]))
        self.baslat.setEnabled(True)
        if self.calisiyor():
            self.baslat.setText("■  Durdur")
            self.baslat.setObjectName("tehlike")
            self.baslat.setStyleSheet("")
            self._kare_zaman.start(33)
            self._olcum_zaman.start(500)
        else:
            self._dugmeleri_sifirla()

    def _dugmeleri_sifirla(self):
        self.baslat.setEnabled(True)
        self.baslat.setText("▶  Başlat")
        self.baslat.setObjectName("birincil")
        self.baslat.setStyleSheet("")

    def durdur(self):
        self._kare_zaman.stop()
        self._olcum_zaman.stop()
        if self.goruntu:
            self.goruntu.kapat()
            self.goruntu = None
        if self.ses:
            self.ses.kapat()
            self.ses = None
        self._dugmeleri_sifirla()
        self.olcum.setText("—")
        self.altyazi.setVisible(False)
        self._altyazilar = []

    def _yeniden_baslat(self):
        if self.calisiyor():
            self.durdur()
            self._baslat()

    # ================================================================ canlı değişiklikler
    def _goruntu_ac_kapa(self, acik: bool):
        if self.goruntu:
            self.goruntu.aktif = acik

    def _goruntu_ayar(self, **d):
        if self.goruntu:
            self.goruntu.isleyici.ayar_guncelle(**d)

    def _filigran_degisti(self, acik: bool):
        if not acik:
            cevap = QMessageBox.question(
                self, "Görünür işareti kapat",
                "Görünür 'AI' işareti, izleyenlerin görüntünün değiştirildiğini anlamasını sağlar.\n"
                "Kapatırsan karşı tarafa ayrıca bildirmen gerekir (Sözleşme madde 3). Görünmez imza açık kalır.\n\n"
                "Yine de kapatılsın mı?")
            if cevap != QMessageBox.StandardButton.Yes:
                self.filigran.blockSignals(True)
                self.filigran.setChecked(True)
                self.filigran.blockSignals(False)
                return
        self._goruntu_ayar(gorunur_filigran=acik)

    def _yuz_profili_degisti(self):
        m = self.yuz_profil.currentData()
        if self.goruntu:
            self.goruntu.profil_ayarla(profiller.yuz_kimligi(m["klasor"]) if m else None,
                                       profiller.yuz_ozel_model(m) if m else None)

    def _ses_profili_degisti(self):
        if self.calisiyor():
            self._ayarlari_kaydet()
            self._yeniden_baslat()

    def _ceviri_degisti(self, acik: bool):
        if self.calisiyor():
            self._ayarlari_kaydet()
            self._yeniden_baslat()
        else:
            self.ay.ceviri_modu = acik
            self.ay.kaydet()

    def _ceviri_calisiyor(self) -> bool:
        return self.ses is not None and self.ay.ceviri_modu

    def _ton_gucu_degisti(self, v: int):
        self.ay.ton_gucu = v / 100
        if self._ceviri_calisiyor():
            self.ses.ayar(ton_gucu=v / 100)

    def _cevirmen_degisti(self, acik: bool):
        self.ay.cevirmen_modu = acik
        self.ay.kaydet()
        if self._ceviri_calisiyor():
            self.ses.ayar(cevirmen_modu=acik)

    def _hedef_dil_degisti(self, *_):
        if self._ceviri_calisiyor():
            self._ayarlari_kaydet()
            self._yeniden_baslat()

    def _sozluk_ac(self):
        d = QDialog(self)
        d.setWindowTitle("Terim sözlüğü")
        d.resize(560, 420)
        k = QVBoxLayout(d)
        yardim = QLabel("Çevirinin yanlış bildiği sözcükleri buraya yaz: <b>müdür = manager</b>. Terim ekleriyle de bulunur "
                        "(müdürle, müdüre). <b>en:</b> ile başlayan satır İngilizce çıktıyı düzeltir: "
                        "<b>en: principal = manager</b>. Değişiklik hemen uygulanır.")
        yardim.setWordWrap(True)
        k.addWidget(yardim)
        metin = QPlainTextEdit(sozluk.oku())
        k.addWidget(metin, 1)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        b.button(QDialogButtonBox.StandardButton.Save).setText("Kaydet")
        b.button(QDialogButtonBox.StandardButton.Cancel).setText("Vazgeç")
        b.accepted.connect(d.accept)
        b.rejected.connect(d.reject)
        k.addWidget(b)
        if d.exec() == QDialog.DialogCode.Accepted:
            sozluk.yaz(metin.toPlainText())
            if self._ceviri_calisiyor():
                self.ses.ayar(sozluk=metin.toPlainText())

    def _altyazi_guncelle(self, yeni: list[dict]):
        for a in yeni:
            self.dokum.ekle(a["ceviri"], a["tr"], "tr", a.get("sure_sn", 0.0), a.get("gecikme_sn", 0.0))
        if yeni:
            self.dokum.setVisible(True)
        self._altyazilar = (self._altyazilar + yeni)[-2:]
        if not self._altyazilar:
            self.altyazi.setText("Konuşmaya başla; çeviri burada görünecek.")
        else:
            self.altyazi.setText("<br>".join(
                f"<span style='color:#9a9aa5'>TR: {html.escape(a['tr'])}</span><br>"
                f"<b>{a['dil'].upper()}: {html.escape(a['ceviri'])}</b>"
                for a in self._altyazilar))
        self.altyazi.setVisible(True)

    def _on_ayar_degisti(self):
        if self.calisiyor():
            self._ayarlari_kaydet()
            self._yeniden_baslat()

    def _perde_degisti(self, v: int):
        self.perde_etiket.setText(f"{v:+d}")
        if self.ses:
            self.ses.ayar(yari_ton=float(v))

    def _otomatik_perde(self):
        from ..ses.ozellik import otomatik_kaydirma
        m = self.ses_profil.currentData()
        hedef = (m or {}).get("f0_medyan", 0.0)
        if not self.ay.kullanici_f0_medyan:
            QMessageBox.information(self, "Önce ölçüm", "Önce 'Sesimi ölç' ile kendi perdeni ölç.")
            return
        if not hedef:
            QMessageBox.information(self, "Bilgi yok", "Bu ses profilinde perde bilgisi yok (demo profil).")
            return
        self.perde.setValue(int(otomatik_kaydirma(self.ay.kullanici_f0_medyan, hedef)))

    def _sesimi_olc(self):
        import sounddevice as sd
        cihaz = self.mikrofon.currentData()
        QMessageBox.information(self, "Sesimi ölç", "Tamam'a bastıktan sonra 6 saniye normal sesinle konuş.")

        def is_(ilerleme, iptal):
            import soxr
            from ..ses.ozellik import Rmvpe, f0_istatistik
            sr = int(sd.query_devices(cihaz if cihaz is not None else sd.default.device[0])["default_samplerate"])
            kayit = sd.rec(int(6 * sr), samplerate=sr, channels=1, dtype="float32", device=cihaz, blocking=True)
            ses16 = soxr.resample(kayit[:, 0], sr, 16000).astype(np.float32)
            return f0_istatistik(Rmvpe(saglayici="cpu")(ses16))

        def bitti(ist):
            if ist["sesli_oran"] < 0.15:
                QMessageBox.warning(self, "Ölçülemedi", "Yeterince konuşma algılanmadı, tekrar dene.")
                return
            self.ay.kullanici_f0_medyan = ist["medyan"]
            self.ay.kaydet()
            QMessageBox.information(self, "Ölçüldü", f"Perde medyanın: {ist['medyan']:.0f} Hz "
                                                     f"(aralık {ist['p5']:.0f}–{ist['p95']:.0f} Hz)")
        self._olcum_isci = Isci(is_, self)
        self._olcum_isci.bitti.connect(bitti)
        self._olcum_isci.hata.connect(lambda m: hata_goster(self, "Ölçüm hatası", m))
        self._olcum_isci.start()

    def _senkron_degisti(self, *_):
        self.senk_etiket.setText("oto" if self.senk_oto.isChecked() else f"{self.senk.value()} ms")
        if self.goruntu and not self.senk_oto.isChecked():
            self.goruntu.senkron_gecikme_ms = float(self.senk.value())

    def _sanal_kamera_kur(self):
        if self._kurulum_ac:
            self._kurulum_ac()

    def _arka_degisti(self):
        mod = self.arka_mod.currentData()
        if mod == "gorsel" and not self.ay.arka_plan_gorsel:
            self._arka_gorsel_sec()
            if not self.ay.arka_plan_gorsel:
                self.arka_mod.setCurrentIndex(self.arka_mod.findData("bulanik"))
                return
        self.ay.arka_plan = mod
        self.ay.kaydet()
        if not self.goruntu:
            return
        if mod != "kapali" and not MODELLER["modnet.onnx"].yol.exists():
            # ilk kullanım: arka plan modeli iner (26 MB) — arayüz donmasın
            self._arka_isci = Isci(lambda i, p: self._goruntu_ayar(arka_plan=mod), self)
            self._arka_isci.hata.connect(lambda m: hata_goster(self, "Arka plan", m))
            self._arka_isci.start()
        else:
            self._goruntu_ayar(arka_plan=mod)

    def _arka_gorsel_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Arka plan görseli", "", "Görseller (*.jpg *.jpeg *.png *.webp *.bmp)")
        if not yol:
            return
        self.ay.arka_plan_gorsel = yol
        self.ay.kaydet()
        self.arka_gorsel.setText(Path(yol).name)
        if self.arka_mod.currentData() == "gorsel":
            self._goruntu_ayar(arka_plan_gorsel=yol)

    # ================================================================ kısayollar
    def kisayol(self, eylem: str):
        if eylem == "baslat":
            self._baslat_durdur()
        elif eylem == "goruntu":
            self.goruntu_ac.toggle()
        elif eylem == "ses":
            self.ses_ac.toggle()
        elif eylem == "orijinal":
            acik = not (self.goruntu_ac.isChecked() or self.ses_ac.isChecked())
            self.goruntu_ac.setChecked(acik)
            self.ses_ac.setChecked(acik)

    # ================================================================ zamanlayıcılar
    def _onizleme_guncelle(self):
        if not self.goruntu or self.goruntu.onizleme is None:
            return
        orijinal, islenmis = self.goruntu.onizleme
        kare = orijinal if self.orijinal.isChecked() else islenmis
        self.onizleme.setPixmap(bgr_pixmap(kare, self.onizleme.width(), self.onizleme.height()))

    def _olcum_guncelle(self):
        parcalar = []
        g_ms = 0.0
        if self.goruntu:
            d = self.goruntu.durum
            g_ms = d.isleme_ms + 33
            parcalar.append(f"Görüntü {d.fps:4.1f} fps · işleme {d.isleme_ms:4.1f} ms")
        if self.ses:
            self._ses_durum = self.ses.durum() or self._ses_durum
            s = self._ses_durum
            if s.get("ceviri"):
                parcalar.append(f"Çeviri: son gecikme {s.get('tahmini_gecikme_ms', 0) / 1000:.1f} sn · bekleyen "
                                f"{s.get('bekleyen_sn', 0):.1f} sn · hız ×{s.get('hiz', 1):.2f} · "
                                f"giriş {s.get('giris_db', -120):5.1f} dB")
                self._altyazi_guncelle(s.pop("altyazi", []))
                if s.get("hata"):
                    self.uyari.setText(f"Çeviri: {s['hata']}")
                elif s.get("birikme"):
                    self.uyari.setText(f"Çeviri {s.get('bekleyen_sn', 0):.0f} sn geride kaldı: kısa bir ara ver, "
                                       "sıra kendiliğinden boşalır.")
                elif self.uyari.text().startswith("Çeviri "):
                    self.uyari.setText("")
            elif s:
                parcalar.append(f"Ses işleme {s.get('isleme_ms', 0):4.1f} ms · gecikme ~{s.get('tahmini_gecikme_ms', 0):.0f} ms"
                                f" · giriş {s.get('giris_db', -120):5.1f} dB · takılma {s.get('eksik_besleme', 0)}")
                if s.get("hata"):
                    self.uyari.setText(f"Ses: {s['hata']}")
            if self.goruntu and s.get("ceviri"):
                # İngilizce ses Türkçe ağızdan zaten geç gelir; dudak uyumu mümkün değil, görüntüyü geciktirmeyiz
                self.goruntu.senkron_gecikme_ms = 0.0
                self.senk_etiket.setText("çeviride kapalı")
            elif self.goruntu and self.senk_oto.isChecked():
                hedef = max(0.0, s.get("tahmini_gecikme_ms", 0) - g_ms)
                self.goruntu.senkron_gecikme_ms = hedef
                self.senk_etiket.setText(f"oto {hedef:.0f} ms")
        self.olcum.setText("   |   ".join(parcalar) or "—")

    def kapanirken(self):
        self._kapaniyor = True
        self._ayarlari_kaydet()
        isci = getattr(self, "_isci", None)
        if isci is not None and isci.isRunning():      # başlatma bitmeden motorlar kapatılamaz
            isci.wait(120000)
            QApplication.processEvents()
        self.durdur()
