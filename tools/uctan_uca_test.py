"""Uçtan uca test: yeni özellikler + arayüz + canlı motorlar (ekrana çizmeden).

python tools/uctan_uca_test.py [canli_saniye] [yalnızca çalışacak testler...]
Çeviri testi için ALTERLIVE_CEVIRI_SES: Türkçe wav'lar için glob deseni (çıkış VoiceMeeter Aux'a gider, hoparlöre değil).
Gerçek ayarlara dokunmaz (geçici ayar dosyası). Test profilleri iş bitince silinir.
Her satır: OK / HATA + ölçüm. Çıkış kodu: hata sayısı.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ["ALTERLIVE_AYAR_DOSYASI"] = str(Path(tempfile.gettempdir()) / "al_uctan_uca_ayarlar.json")
Path(os.environ["ALTERLIVE_AYAR_DOSYASI"]).unlink(missing_ok=True)
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

HATALAR = []


def kontrol(ad: str, kosul: bool, ayrinti: str = ""):
    print(f"{'OK  ' if kosul else 'HATA'} {ad}" + (f" — {ayrinti}" if ayrinti else ""), flush=True)
    if not kosul:
        HATALAR.append(ad)


def test_paket(gecici: Path):
    from alterlive.core import paket, profiller
    from alterlive.egitim.yuz_profili import YuzToplayici, kumele, profil_kaydet
    d = [KOK / "test_verisi" / "profil_girdi" / f"a{i}.jpg" for i in range(1, 5)]
    k = sorted(kumele(YuzToplayici().topla(d)), key=lambda x: -x.sayi)[0]
    riza = profiller.RizaKaydi(ad_soyad="Test", beyan="kurgusal")
    kl = profil_kaydet("UU Test Yuz", k, riza, d)
    meta = profiller.meta_oku(kl) | {"klasor": str(kl)}
    zip_ = paket.disa_aktar(meta, gecici / "uu_test")
    kontrol("paket: dışa aktarma", zip_.exists() and zip_.suffix == ".alprofil", f"{zip_.stat().st_size / 1e3:.0f} KB")
    yeni = paket.ice_aktar(zip_, profiller.RizaKaydi(ad_soyad="Alıcı", beyan="kurgusal"))
    k1, k2 = profiller.yuz_kimligi(kl), profiller.yuz_kimligi(yeni["klasor"])
    kontrol("paket: içe aktarma (kimlik aynı, yeni ad, rıza geçmişi)",
            np.allclose(k1, k2) and yeni["ad"] != "UU Test Yuz" and yeni["onceki_rizalar"][0]["ad_soyad"] == "Test",
            yeni["ad"])
    kontrol("paket: kaynak yolları paylaşılmıyor",
            all("yol" not in x for x in paket.bilgi(zip_)["profil"].get("kaynaklar", [])))
    profiller.sil("yuz", "UU Test Yuz")
    profiller.sil("yuz", yeni["ad"])


def test_filigran(gecici: Path):
    import soundfile as sf
    from alterlive.core import filigran
    img = cv2.resize(cv2.imread(str(KOK / "test_verisi" / "yapay_a.jpg")), (1280, 720))
    temiz = gecici / "temiz.jpg"
    imzali = gecici / "imzali.jpg"
    cv2.imwrite(str(temiz), img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    cv2.imwrite(str(imzali), filigran.gorunmez_ekle(img.copy()), [cv2.IMWRITE_JPEG_QUALITY, 80])
    s1, s2 = filigran.dosyayi_incele(str(temiz)), filigran.dosyayi_incele(str(imzali))
    kontrol("filigran: resim", not s1["goruntu_var"] and s2["goruntu_var"],
            f"temiz {s1['goruntu']:.1f} / imzalı {s2['goruntu']:.1f}")
    video = gecici / "imzali.mp4"
    w = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 25, (1280, 720))
    for i in range(50):
        w.write(filigran.gorunmez_ekle(np.roll(img, i * 3, axis=1).copy()))
    w.release()
    sv = filigran.dosyayi_incele(str(video))
    kontrol("filigran: video (mp4v sıkıştırma)", sv["goruntu_var"], f"skor {sv['goruntu']:.1f}, {sv['kare']} kare")
    konusma, sr = sf.read(str(KOK / "test_verisi" / "ses" / "zira_1.wav"), dtype="float32")
    f = filigran.SesFiligran(sr)
    isaretli = np.concatenate([f(konusma[i:i + 1024]) for i in range(0, len(konusma), 1024)])
    sf.write(gecici / "imzali.wav", isaretli, sr)
    sf.write(gecici / "temiz.wav", konusma, sr)
    a, b = filigran.dosyayi_incele(str(gecici / "temiz.wav")), filigran.dosyayi_incele(str(gecici / "imzali.wav"))
    kontrol("filigran: ses", not a["ses_var"] and b["ses_var"], f"temiz {a['ses']:.1f} / imzalı {b['ses']:.1f}")


def test_arka_plan():
    from alterlive.video.isleyici import GoruntuAyar, YuzIsleyici
    img = cv2.imread(str(KOK / "test_verisi" / "yapay_a.jpg"))
    t = np.full((720, 1280, 3), 200, np.uint8)
    t[:, 280:1000] = cv2.resize(img, (720, 720))
    i = YuzIsleyici(GoruntuAyar(arka_plan="bulanik", gorunmez_filigran=False, gorunur_filigran=False))
    gorsel = tempfile.mktemp(suffix=".png")
    cv2.imwrite(gorsel, np.full((300, 500, 3), (10, 200, 30), np.uint8))
    sonuc = {}
    for mod, ek in (("bulanik", {}), ("renk", {}), ("gorsel", {"arka_plan_gorsel": gorsel}), ("kapali", {})):
        i.ayar_guncelle(arka_plan=mod, **ek)
        for _ in range(3):
            o = i(t.copy())
        sonuc[mod] = (o[360, 40].tolist(), o[360, 640].tolist(), i.olcum.adimlar.get("arka_plan", 0))
    kontrol("arka plan: renk modu", sonuc["renk"][0] == [40, 40, 40], str(sonuc["renk"][0]))
    kontrol("arka plan: görsel modu", sonuc["gorsel"][0] == [10, 200, 30], str(sonuc["gorsel"][0]))
    kontrol("arka plan: kapalı modu", sonuc["kapali"][0] == [200, 200, 200],
            str(sonuc["kapali"][0]))
    kontrol("arka plan: yüz korunuyor", abs(int(sonuc["renk"][1][1]) - int(t[360, 640, 1])) < 12,
            f"{sonuc['renk'][1]} ~ {t[360, 640].tolist()}")
    kontrol("arka plan: süre < 15 ms", sonuc["bulanik"][2] < 15, f"{sonuc['bulanik'][2]:.1f} ms")


def test_kisayol(app):
    import ctypes
    from alterlive.arayuz.kisayol import WM_HOTKEY, KisayolYoneticisi
    y = KisayolYoneticisi(app)
    gelen = []
    y.tetiklendi.connect(gelen.append)
    kimlik = next(i for i, e in y._kimlikler.items() if e == "ses") if y._kimlikler else None
    if kimlik is None:
        kontrol("kısayol: kayıt", False, f"kaydedilemedi: {y.basarisiz}")
        return
    ctypes.windll.user32.PostThreadMessageW(ctypes.windll.kernel32.GetCurrentThreadId(), WM_HOTKEY, kimlik, 0)
    for _ in range(20):
        app.processEvents()
        time.sleep(0.01)
    kontrol("kısayol: kayıt + mesaj yolu", gelen == ["ses"], f"kayıtlı {len(y._kimlikler)}, gelen {gelen}")
    y.kapat()


def test_kurulum():
    from alterlive.core import kurulum
    kd = kurulum.sanal_kamera_durumu()
    kontrol("kurulum: sanal kamera durumu", kd.hazir, kd.ozet)
    md = kurulum.sanal_mikrofon_durumu()
    kontrol("kurulum: sanal mikrofon durumu", md.hazir, md.ozet)
    kontrol("kurulum: modeller", kurulum.model_durumu().hazir, kurulum.model_durumu().ozet)
    kart = kurulum.amd_ekran_karti()
    kontrol("kurulum: ROCm durumu", kurulum.rocm_durumu(kart).hazir, f"{kart}: {kurulum.rocm_durumu(kart).ozet}")


def test_demo():
    from alterlive.core import demo, profiller, ses_profilleri
    pk = demo.paketler()
    if not pk:
        kontrol("demo: paketler", False, "varliklar/demo boş")
        return
    ses_profilleri.demo_olustur()
    adlar = {(m["tur"], m["ad"]) for t in ("yuz", "ses") for m in profiller.listele(t) if m.get("demo")}
    kontrol("demo: profiller kuruldu", len(adlar) == len(pk), str(sorted(adlar)))
    kontrol("demo: eğitimsiz yer tutucu kaldırıldı",
            not profiller.klasor("ses", ses_profilleri.DEMO_AD).exists() or not demo.ses_demosu_var())
    tur, ad = sorted(adlar)[0]
    profiller.sil(tur, ad)
    ses_profilleri.demo_olustur()
    kontrol("demo: silinen demo geri gelmiyor", not profiller.klasor(tur, ad).exists())
    demo.geri_yukle()
    kontrol("demo: geri yükleme", profiller.klasor(tur, ad).exists())


def _bekle(app, sn: float, kosul=None):
    t0 = time.time()
    while time.time() - t0 < sn and not (kosul and kosul()):
        app.processEvents()
        time.sleep(0.02)


def test_studyo(app, gecici: Path):
    import soundfile as sf
    from alterlive.arayuz import studyo
    st = studyo.StudyoSayfasi()
    st.show()
    _bekle(app, 0.3)
    ses = st.ses
    gelen = []
    ses.hazir.connect(gelen.extend)
    ses._basla()
    _bekle(app, 3.0)
    ses._durdur()
    kontrol("stüdyo: ses kaydı", ses._dosyalar and sf.info(ses._dosyalar[-1]).duration > 2.5,
            f"{sf.info(ses._dosyalar[-1]).duration:.1f} sn, seviye çubuğu {ses.seviye.value()}" if ses._dosyalar else "-")
    st.sekmeler.setCurrentIndex(1)
    g = st.goruntu
    studyo.POZLAR[:] = [("test 1", 1), ("test 2", 1)]
    g.ilerleme.setRange(0, 20)
    g._kamera_ac()
    _bekle(app, 15, lambda: g.basla.isEnabled() and g._sayac > 5)
    g._kayit_basla()
    _bekle(app, 10, lambda: g._yazici is None)
    yol = g._son_yol
    n = int(cv2.VideoCapture(yol).get(cv2.CAP_PROP_FRAME_COUNT)) if yol else 0
    kontrol("stüdyo: rehberli görüntü kaydı", yol and Path(yol).exists() and n > 10 and g.bitir.isEnabled(),
            f"{Path(yol).name if yol else '-'}: {n} kare")
    st.kapat()
    for f in ses._dosyalar + ([yol] if yol else []):
        Path(f).unlink(missing_ok=True)


def test_dogrula_sayfasi(app, gecici: Path):
    from alterlive.arayuz.dogrula import DogrulaSayfasi
    d = DogrulaSayfasi()
    d.incele(str(gecici / "imzali.jpg"))
    _bekle(app, 20, lambda: d._isci is None)
    kontrol("doğrula sayfası: sonuç gösteriliyor", "imzası bulundu" in d.sonuc.text(), d.bilgi.text())


def test_ceviri(app):
    """Çeviri modu arayüzden, yüz değiştirme ve arka plan açıkken, sanal cihazlardan sesle."""
    import glob

    import sounddevice as sd
    import soundfile as sf
    import soxr
    from alterlive.arayuz import tema
    from alterlive.arayuz.ana import AnaPencere
    from alterlive.core.ayarlar import Ayarlar
    from alterlive.ses.motor import cihazlar
    ay = Ayarlar.yukle()
    ay.kisayollar = False
    ay.sozlesme_onayi = {"ad_soyad": "Uçtan uca test", "tarih": "-", "surum": "1.0"}
    p = AnaPencere(ay, tema.uygula(app, "koyu", 0.5))
    p.show()
    c = p.canli
    cs = cihazlar()
    mik = next(x for x in cs if "cable output" in x.ad.lower() and x.giris)
    cikis = next(x for x in cs if "voicemeeter aux input" in x.ad.lower() and x.cikis)
    gonder = next(x for x in cs if "cable input" in x.ad.lower() and x.cikis)
    c.mikrofon.addItem(mik.ad, mik.indeks)
    c.mikrofon.setCurrentIndex(c.mikrofon.findData(mik.indeks))
    c.cikis.setCurrentIndex(c.cikis.findData(cikis.indeks))
    c.ses_profil.setCurrentIndex(0)                       # önce: ses profili yokken uyarı vermeli
    c.ceviri.setChecked(True)
    uyarilar = []
    import alterlive.arayuz.canli as canli_mod
    canli_mod.hata_goster = lambda _p, _b, m: uyarilar.append(m)
    c._baslat()
    _bekle(app, 60, lambda: c.calisiyor() or uyarilar)
    _bekle(app, 1)
    kontrol("çeviri: profilsiz uyarı", any("ses profili" in u for u in uyarilar) and c.ses is None, str(uyarilar)[:90])
    c.durdur()
    i = next((j for j in range(c.ses_profil.count()) if (c.ses_profil.itemData(j) or {}).get("demo")), None)
    y = next((j for j in range(c.yuz_profil.count()) if (c.yuz_profil.itemData(j) or {}).get("demo")), None)
    c.ses_profil.setCurrentIndex(i)
    c.yuz_profil.setCurrentIndex(y)
    c.arka_mod.setCurrentIndex(c.arka_mod.findData("bulanik"))
    c._baslat()
    _bekle(app, 120, lambda: c.calisiyor())
    kontrol("çeviri: motorlar başladı", c.ses is not None and c.goruntu is not None and type(c.ses).__name__ == "CeviriSureci")
    _bekle(app, 3)
    kontrol("çeviri: sessizlikte altyazı yok", not c._altyazilar, str(c._altyazilar)[:80])
    wavlar = sorted(glob.glob(os.environ.get("ALTERLIVE_CEVIRI_SES", "*.wav")))
    if not wavlar:
        print("ATLA çeviri: test sesi — ALTERLIVE_CEVIRI_SES ile Türkçe wav ver (çıkış VoiceMeeter Aux'a gider)")
    else:
        gsr = int(gonder.ornek_hizi)
        for f in wavlar:
            x, sr = sf.read(f, dtype="float32", always_2d=True)
            sd.play(soxr.resample(x.mean(1), sr, gsr).astype(np.float32), gsr, device=gonder.indeks)
            _bekle(app, len(x) / sr)
        _bekle(app, 20, lambda: len(c._altyazilar) >= 2 and c._ses_durum.get("bekleyen_sn", 1) < 0.2)
        d = c._ses_durum
        print("   ölçüm:", c.olcum.text(), flush=True)
        kontrol("çeviri: altyazı geldi", c.altyazi.isVisible() and "EN:" in c.altyazi.text(), c.altyazi.text()[:120])
        kontrol("çeviri: gecikme ölçüldü", 0 < d.get("tahmini_gecikme_ms", 0) < 4000, f"{d.get('tahmini_gecikme_ms', 0):.0f} ms")
        kontrol("çeviri: hata yok", not d.get("hata"), d.get("hata", ""))
        fps = c.goruntu.durum.fps
        kontrol("çeviri: görüntü akıyor", fps > 10, f"{fps:.1f} fps")
        kontrol("çeviri: dudak senkronu kapalı", c.goruntu.senkron_gecikme_ms == 0)
    # canlı ayarlar süreci bozmamalı
    c.ton_gucu.setValue(30)
    c.cevirmen.setChecked(True)
    _bekle(app, 1)
    c.cevirmen.setChecked(False)
    c.ses_ac.setChecked(False)
    _bekle(app, 0.5)
    c.ses_ac.setChecked(True)
    _bekle(app, 1)
    kontrol("çeviri: canlı ayar değişimleri", c.ses is not None and not c._ses_durum.get("hata"), c._ses_durum.get("hata", ""))
    c.ceviri.setChecked(False)                            # çalışırken kapatınca normal ses motoruna dönmeli
    _bekle(app, 60, lambda: c.calisiyor() and type(c.ses).__name__ == "SesSureci")
    kontrol("çeviri: kapatınca normal moda döner", type(c.ses).__name__ == "SesSureci")
    p.cik()
    kontrol("çeviri: temiz kapanış", not c.calisiyor())


def test_arayuz(app, saniye: int):
    from PySide6.QtWidgets import QApplication
    from alterlive.arayuz import tema
    from alterlive.arayuz.ana import SAYFALAR, AnaPencere
    from alterlive.core import profiller
    from alterlive.core.ayarlar import Ayarlar
    ay = Ayarlar.yukle()
    ay.kisayollar = False
    ay.sozlesme_onayi = {"ad_soyad": "Uçtan uca test", "tarih": "-", "surum": "1.0"}
    p = AnaPencere(ay, tema.uygula(app, "koyu", 0.5))
    p.show()
    for anahtar, *_ in SAYFALAR:
        p.git(anahtar)
        for _ in range(3):
            app.processEvents()
    kontrol("arayüz: tüm sayfalar açıldı", p.yigin.count() == len(SAYFALAR))
    for g, s in (("acik", 0.9), ("koyu", 0.1), ("koyu", 0.5)):
        ay.gorunum, ay.saydamlik = g, s
        p.tema_uygula()
        app.processEvents()
    kontrol("arayüz: tema/saydamlık değişimi", p.palet.koyu and "rgba" in QApplication.instance().styleSheet())

    c = p.canli
    c.yenile()
    demo_yuz = next((i for i in range(c.yuz_profil.count()) if (c.yuz_profil.itemData(i) or {}).get("demo")), None)
    demo_ses = next((i for i in range(c.ses_profil.count()) if (c.ses_profil.itemData(i) or {}).get("demo")
                     or (c.ses_profil.itemData(i) or {}).get("kademe") == "demo"), None)
    kontrol("canlı: demo profiller listede", demo_yuz is not None and demo_ses is not None)
    if demo_yuz is not None:
        c.yuz_profil.setCurrentIndex(demo_yuz)
    if demo_ses is not None:
        c.ses_profil.setCurrentIndex(demo_ses)
    c.arka_mod.setCurrentIndex(c.arka_mod.findData("bulanik"))
    c._baslat()
    t0 = time.time()
    while not c.calisiyor() and time.time() - t0 < 120:
        app.processEvents()
        time.sleep(0.05)
    kontrol("canlı: motorlar başladı", c.goruntu is not None and c.ses is not None)
    t0 = time.time()
    while time.time() - t0 < saniye:
        app.processEvents()
        time.sleep(0.03)
    c._olcum_guncelle()
    print("   ölçüm:", c.olcum.text())
    d = c.goruntu.durum if c.goruntu else None
    kontrol("canlı: görüntü akıyor", d is not None and d.fps > 10, f"{d.fps:.1f} fps" if d else "-")
    kontrol("canlı: sanal kamera", d is not None and not d.hata, (d.sanal_kamera or d.hata) if d else "-")
    kontrol("canlı: arka plan adımı ölçülüyor", d is not None and "arka_plan" in (d.adimlar or {}),
            str({k: round(v, 1) for k, v in (d.adimlar or {}).items()}) if d else "-")
    s = c._ses_durum
    kontrol("canlı: ses akıyor", bool(s) and s.get("isleme_ms", 0) > 0 and not s.get("hata"),
            f"işleme {s.get('isleme_ms', 0):.1f} ms, gecikme ~{s.get('tahmini_gecikme_ms', 0):.0f} ms" if s else "-")
    p._kisayol("orijinal")                      # ikisi de açık → ikisi de kapanır
    ara = (c.goruntu_ac.isChecked(), c.ses_ac.isChecked(), c.goruntu.aktif if c.goruntu else None)
    for eylem in ("goruntu", "ses"):            # tek tek geri aç
        p._kisayol(eylem)
    kontrol("canlı: kısayol eylemleri", ara == (False, False, False) and c.goruntu_ac.isChecked()
            and c.ses_ac.isChecked() and (c.goruntu is None or c.goruntu.aktif), str(ara))
    p.cik()
    kontrol("canlı: temiz kapanış", not c.calisiyor())
    for t in ("yuz", "ses"):
        for m in profiller.listele(t):
            if m["ad"].startswith("UU "):
                profiller.sil(t, m["ad"])


def main():
    import onnxruntime
    onnxruntime.set_default_logger_severity(3)
    from PySide6.QtWidgets import QApplication
    saniye = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    app = QApplication(sys.argv)
    gecici = Path(tempfile.mkdtemp(prefix="al_uu_"))
    testler = [("paket", lambda: test_paket(gecici)), ("filigran", lambda: test_filigran(gecici)),
                   ("arka plan", test_arka_plan), ("kısayol", lambda: test_kisayol(app)), ("kurulum", test_kurulum),
                   ("demo", test_demo), ("kayıt stüdyosu", lambda: test_studyo(app, gecici)),
                   ("doğrula sayfası", lambda: test_dogrula_sayfasi(app, gecici)),
                   ("arayüz + canlı", lambda: test_arayuz(app, saniye)), ("çeviri", lambda: test_ceviri(app))]
    secim = sys.argv[2:]                                  # ör. uctan_uca_test.py 8 çeviri
    for ad, fn in testler:
        if secim and ad not in secim:
            continue
        print(f"--- {ad}", flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            kontrol(f"{ad}: istisna", False, f"{type(e).__name__}: {e}")
    print(f"\n{'TÜM TESTLER GEÇTİ' if not HATALAR else f'{len(HATALAR)} HATA: ' + ', '.join(HATALAR)}", flush=True)
    os._exit(len(HATALAR))


if __name__ == "__main__":
    main()
