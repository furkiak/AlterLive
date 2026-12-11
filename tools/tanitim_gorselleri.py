"""README görselleri: kapak, örnek dönüşüm ve sayfaların ekran görüntüleri → docs/gorseller/

python tools/tanitim_gorselleri.py
Yalnızca kurgusal ve sentetik yüzler kullanılır: kamera karesi StyleGAN ile üretilmiş (gerçek olmayan) bir yüzdür,
dönüşüm hedefi kurgusal demo karakter Nova'dır. Çeviri ve altyazı metinleri uygulamanın kendi modellerinin çıktısıdır.
Cihaz adları genel adlarla değiştirilir. Gerçek ayarlara dokunmaz.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ["ALTERLIVE_AYAR_DOSYASI"] = str(Path(tempfile.mkdtemp(prefix="al_gorsel_")) / "ayarlar.json")
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

HEDEF = KOK / "docs" / "gorseller"
KAMERA_YUZU = KOK / "test_verisi" / "yapay_a.jpg"          # StyleGAN, gerçek olmayan kişi
CEVIRI_TR = "Geçen hafta yaptığımız toplantıda aldığımız kararların çoğunu uygulamaya koyduk."
ALTYAZI_EN = ["Welcome back, everyone. Today we're going to look at how the new update works.",
              "First, open the settings menu and choose your language.",
              "That's it. It takes less than a minute."]


def kamera_karesi() -> np.ndarray:
    """Sentetik yüzü 16:9 bir kamera karesine yerleştirir."""
    y = cv2.imread(str(KAMERA_YUZU))
    zemin = cv2.GaussianBlur(cv2.resize(y, (1280, 1280))[280:1000], (0, 0), 25).astype(np.float32)   # yanlar bulanık
    on = np.zeros_like(zemin)
    on[:, 280:1000] = cv2.resize(y, (720, 720), interpolation=cv2.INTER_AREA)
    x = np.arange(1280, dtype=np.float32)
    a = np.clip(np.minimum(x - 280, 1000 - x) / 60.0, 0, 1)[None, :, None]           # kenarlar yumuşak geçsin
    return (on * a + zemin * (1 - a)).astype(np.uint8)


def donustur(kare: np.ndarray) -> tuple[np.ndarray, float]:
    from alterlive.core import profiller
    from alterlive.video.isleyici import GoruntuAyar, YuzIsleyici
    nova = next(m for m in profiller.listele("yuz") if "Nova" in m["ad"])
    isl = YuzIsleyici(GoruntuAyar(degistirici="hyperswap_1a_256", titreme_filtresi=False, renk_esleme=0.3))
    isl.profil_ayarla(profiller.yuz_kimligi(Path(nova["klasor"])), profiller.yuz_ozel_model(nova))
    for _ in range(3):
        isl(kare.copy())
    sonuc = isl(kare.copy())
    return sonuc, isl.olcum.toplam_ms


def cevir(metinler: list[str], kaynak: str, hedef: str) -> list[str]:
    from alterlive.ceviri.mt import Zincir
    z = Zincir(kaynak, hedef)
    return [z(m) for m in metinler]


def qimg(bgr: np.ndarray):
    from PySide6.QtGui import QImage
    bgr = np.ascontiguousarray(bgr)
    return QImage(bgr.data, bgr.shape[1], bgr.shape[0], bgr.strides[0], QImage.Format.Format_BGR888).copy()


def kapak(once: np.ndarray, sonra: np.ndarray, tr: str, en: str, yol: Path):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
    from alterlive.arayuz.ana import uygulama_ikonu
    G, Y = 1280, 640
    img = QImage(G, Y, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform |
                     QPainter.RenderHint.TextAntialiasing)
    zemin = QLinearGradient(0, 0, G, Y)
    zemin.setColorAt(0, QColor("#0b1020"))
    zemin.setColorAt(0.5, QColor("#141a33"))
    zemin.setColorAt(1, QColor("#1a1030"))
    p.fillRect(img.rect(), zemin)
    for renk, x, y, r in (("#2a5bd7", 0.12, 0.05, 0.55), ("#8e3bd1", 0.9, 0.15, 0.5), ("#0f9d8f", 0.7, 1.0, 0.5),
                          ("#d1406b", 0.0, 0.95, 0.4)):
        g = QRadialGradient(QPointF(G * x, Y * y), G * r)
        c = QColor(renk)
        c.setAlpha(120)
        g.setColorAt(0, c)
        c.setAlpha(0)
        g.setColorAt(1, c)
        p.fillRect(img.rect(), g)

    yazi = "Segoe UI Variable Display" if "Segoe UI Variable Display" in __import__("PySide6.QtGui").QtGui.QFontDatabase.families() \
        else "Segoe UI"
    p.drawPixmap(64, 66, uygulama_ikonu(256).pixmap(92, 92))
    f = QFont(yazi)
    f.setPixelSize(70)
    f.setWeight(QFont.Weight.Bold)
    p.setFont(f)
    # kelime işareti: "Alter" beyaz, "Live" mavi→mor gradyan, yanında canlı yayın noktası
    p.setPen(QColor("#f5f5f7"))
    p.drawText(QRectF(174, 60, 400, 100), Qt.AlignmentFlag.AlignVCenter, "Alter")
    x_live = 174 + p.fontMetrics().horizontalAdvance("Alter") + 2
    w_live = p.fontMetrics().horizontalAdvance("Live")
    gl = QLinearGradient(x_live, 0, x_live + w_live, 0)
    gl.setColorAt(0, QColor("#5ab0ff"))
    gl.setColorAt(1, QColor("#c46bff"))
    p.setPen(QPen(gl, 1))
    p.drawText(QRectF(x_live, 60, 300, 100), Qt.AlignmentFlag.AlignVCenter, "Live")
    nokta = QPointF(x_live + w_live + 20, 88)
    hale = QRadialGradient(nokta, 18)
    hale.setColorAt(0, QColor(255, 69, 58, 150))
    hale.setColorAt(1, QColor(255, 69, 58, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(hale)
    p.drawEllipse(nokta, 18, 18)
    p.setBrush(QColor("#ff453a"))
    p.drawEllipse(nokta, 7, 7)
    p.setBrush(Qt.BrushStyle.NoBrush)
    f.setPixelSize(29)
    f.setWeight(QFont.Weight.DemiBold)
    p.setFont(f)
    p.setPen(QColor("#f5f5f7"))
    p.drawText(QRectF(66, 178, 590, 80), Qt.TextFlag.TextWordWrap,
               "Real-time face & voice, live speech translation and subtitles. All on your PC.")
    f.setPixelSize(19)
    f.setWeight(QFont.Weight.Normal)
    p.setFont(f)
    p.setPen(QColor(235, 235, 245, 165))
    p.drawText(QRectF(66, 262, 590, 56), Qt.TextFlag.TextWordWrap,
               "Yerel, gerçek zamanlı yüz ve ses · 18 dilde konuşma · canlı altyazı")
    rozetler = ["Face training", "Voice training", "Live face + voice", "Speak 18 languages", "Live subtitles",
                "Offline · no cloud"]
    f.setPixelSize(17)
    f.setWeight(QFont.Weight.DemiBold)
    p.setFont(f)
    x, y = 66.0, 340.0
    for r in rozetler:
        w = p.fontMetrics().horizontalAdvance(r) + 34
        if x + w > 640:
            x, y = 66.0, y + 50
        yol_r = QPainterPath()
        yol_r.addRoundedRect(QRectF(x, y, w, 38), 19, 19)
        p.fillPath(yol_r, QColor(255, 255, 255, 30))
        p.setPen(QPen(QColor(255, 255, 255, 70), 1))
        p.drawPath(yol_r)
        p.setPen(QColor("#f5f5f7"))
        p.drawText(QRectF(x, y, w, 38), Qt.AlignmentFlag.AlignCenter, r)
        x += w + 12
    f.setPixelSize(14)
    f.setWeight(QFont.Weight.DemiBold)
    p.setFont(f)
    p.setPen(QColor(235, 235, 245, 120))
    p.drawText(QRectF(66, 452, 600, 24), Qt.AlignmentFlag.AlignVCenter, "SPEAK TURKISH, BE HEARD IN")
    f.setPixelSize(17)
    f.setWeight(QFont.Weight.Normal)
    p.setFont(f)
    p.setPen(QColor(235, 235, 245, 200))
    p.drawText(QRectF(66, 478, 600, 56), Qt.TextFlag.TextWordWrap,
               "EN · RU · DE · FR · ES · IT · AR · UK · NL · SV · DA · FI · CS · HU · RO · HI · ID · VI")
    f.setPixelSize(16)
    f.setWeight(QFont.Weight.Normal)
    p.setFont(f)
    p.setPen(QColor(235, 235, 245, 150))
    p.drawText(QRectF(66, 560, 640, 30), Qt.AlignmentFlag.AlignVCenter,
               "Open source · AMD, NVIDIA, Intel or CPU · Windows · consent + watermark built in")

    def kart(bgr, rect: QRectF, etiket: str):
        yol_k = QPainterPath()
        yol_k.addRoundedRect(rect, 22, 22)
        p.save()
        p.setClipPath(yol_k)
        kaynak = qimg(bgr)
        oran = max(rect.width() / kaynak.width(), rect.height() / kaynak.height())
        kw, kh = rect.width() / oran, rect.height() / oran
        p.drawImage(rect, kaynak, QRectF((kaynak.width() - kw) / 2, (kaynak.height() - kh) * 0.35, kw, kh))
        alt = QLinearGradient(0, rect.bottom() - 70, 0, rect.bottom())
        alt.setColorAt(0, QColor(0, 0, 0, 0))
        alt.setColorAt(1, QColor(0, 0, 0, 170))
        p.fillRect(rect, alt)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 90), 1.5))
        p.drawPath(yol_k)
        p.setPen(QColor("white"))
        f2 = QFont(yazi)
        f2.setPixelSize(17)
        f2.setWeight(QFont.Weight.DemiBold)
        p.setFont(f2)
        p.drawText(rect.adjusted(16, 0, -16, -12), Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft, etiket)

    kart(once, QRectF(690, 70, 250, 330), "Your camera")
    kart(sonra, QRectF(980, 70, 250, 330), "Virtual cam: Nova (fictional)")
    # çıktıdaki görünür "AI" işareti
    ai = QRectF(1180, 84, 38, 24)
    yol_ai = QPainterPath()
    yol_ai.addRoundedRect(ai, 7, 7)
    p.fillPath(yol_ai, QColor(0, 0, 0, 150))
    p.setPen(QColor("white"))
    f3 = QFont(yazi)
    f3.setPixelSize(13)
    f3.setWeight(QFont.Weight.Bold)
    p.setFont(f3)
    p.drawText(ai, Qt.AlignmentFlag.AlignCenter, "AI")
    p.setPen(QPen(QColor("#f5f5f7"), 3))
    p.drawLine(QPointF(948, 235), QPointF(972, 235))
    p.drawLine(QPointF(964, 227), QPointF(972, 235))
    p.drawLine(QPointF(964, 243), QPointF(972, 235))

    alan = QRectF(690, 428, 540, 134)
    yol_a = QPainterPath()
    yol_a.addRoundedRect(alan, 18, 18)
    p.fillPath(yol_a, QColor(0, 0, 0, 120))
    p.setPen(QPen(QColor(255, 255, 255, 60), 1))
    p.drawPath(yol_a)
    f.setPixelSize(15)
    p.setFont(f)
    p.setPen(QColor(235, 235, 245, 170))
    p.drawText(alan.adjusted(18, 12, -18, 0), Qt.TextFlag.TextWordWrap, f"You say (TR): {tr}")
    f.setPixelSize(19)
    f.setWeight(QFont.Weight.DemiBold)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(alan.adjusted(18, 62, -18, -10), Qt.TextFlag.TextWordWrap, f"They hear (EN): {en}")
    p.end()
    img.save(str(yol))


def ekran_goruntuleri(sonra: np.ndarray, ms: float, tr: str, en: str, altyazi: list[tuple[str, str]]):
    from PySide6.QtWidgets import QApplication
    from alterlive.arayuz import tema
    from alterlive.arayuz.ana import AnaPencere
    from alterlive.arayuz.ortak import bgr_pixmap
    from alterlive.core.ayarlar import Ayarlar
    app = QApplication.instance() or QApplication(sys.argv)
    ay = Ayarlar.yukle()
    ay.kisayollar = False
    ay.sozlesme_onayi = {"ad_soyad": "Demo", "tarih": "-", "surum": "1.0"}
    p = AnaPencere(ay, tema.uygula(app, "koyu", 0.5))
    p.resize(1460, 900)
    p.show()

    def bekle():
        for _ in range(6):
            app.processEvents()

    c = p.canli
    for combo in (c.yuz_profil, c.ses_profil):
        i = next((j for j in range(combo.count()) if "Nova" in combo.itemText(j)), 0)
        combo.setCurrentIndex(i)
    for combo, ad in ((c.kamera, "USB web kamerası"), (c.mikrofon, "Mikrofon (USB)")):
        combo.clear()
        combo.addItem(ad, 0)
    p.git("canli")
    c.ceviri.blockSignals(True)
    c.ceviri.setChecked(True)
    c.ceviri.blockSignals(False)
    c.baslat.setText("■  Durdur")
    c.baslat.setObjectName("tehlike")
    c.baslat.setStyleSheet("")

    def calisiyor(metin):
        p.durum_hap.setText(metin)
        p.durum_hap.setStyleSheet(f"color: {tema.YESIL};")
    calisiyor("●  Canlı: görüntü + ses")
    bekle()
    c.onizleme.setPixmap(bgr_pixmap(sonra, c.onizleme.width(), c.onizleme.height()))
    c.olcum.setText(f"Görüntü 30.0 fps · işleme {ms:4.1f} ms")
    c._altyazi_guncelle([{"tr": tr, "ceviri": en, "dil": "en", "sure_sn": 5.1, "gecikme_sn": 1.0}])
    bekle()
    p.grab().save(str(HEDEF / "ekran_canli.png"))

    a = p.altyazi
    p.git("altyazi")
    bekle()
    import html
    saat = [100.0]
    a.dokum.dokum._saat = lambda: saat[0]
    for ozgun, ceviri in altyazi:
        a.dokum.ekle(ceviri, ozgun, "en", sure_sn=3.0)
        saat[0] += 4.5
    ozgun, ceviri = altyazi[-1]
    a.son.setText(f"<b>{html.escape(ceviri)}</b><br><span style='color:#9a9aa5'>İngilizce: {html.escape(ozgun)}</span>")
    a.durum.setText("Dinleniyor: Hoparlör")
    a.dugme.setText("Altyazıyı durdur")
    calisiyor("●  Canlı: altyazı")
    bekle()
    p.grab().save(str(HEDEF / "ekran_altyazi.png"))
    p._durum_guncelle()

    # tanıtım görüntüsünde geliştirme makinesine özgü bilgi görünmesin: genel cihaz adı, temiz kurulum durumu
    from alterlive.core import kurulum
    kurulum.sanal_kamera_durumu = lambda: kurulum.Durum(
        True, f"Kurulu: \"{kurulum.SANAL_KAMERA_ADI}\" (64 ve 32 bit uygulamalar)")
    p.kurulum.yenile()
    from alterlive.arayuz.studyo import SesKayitPanel
    for panel in p.studyo.findChildren(SesKayitPanel):
        panel.mikrofon.clear()
        panel.mikrofon.addItem("Mikrofon (USB)", 0)
    for anahtar, ad in (("ses", "ekran_ses_profilleri"), ("studyo", "ekran_kayit_studyosu"), ("rehber", "ekran_rehber"),
                        ("kurulum", "ekran_kurulum")):
        p.git(anahtar)
        bekle()
        p.grab().save(str(HEDEF / f"{ad}.png"))
    p.cik()


def main():
    HEDEF.mkdir(parents=True, exist_ok=True)
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication(sys.argv)
    once = kamera_karesi()
    sonra, ms = donustur(once)
    cv2.imwrite(str(HEDEF / "ornek_donusum.jpg"), np.hstack([once, sonra])[::2, ::2], [cv2.IMWRITE_JPEG_QUALITY, 90])
    en = cevir([CEVIRI_TR], "tr", "en")[0]
    tr_altyazi = cevir(ALTYAZI_EN, "en", "tr")
    kapak(once, sonra, CEVIRI_TR, en, HEDEF / "kapak.png")
    ekran_goruntuleri(sonra, ms, CEVIRI_TR, en, list(zip(ALTYAZI_EN, tr_altyazi)))
    print("kaydedildi:", HEDEF, "| çeviri:", en, "|", tr_altyazi)


if __name__ == "__main__":
    main()
