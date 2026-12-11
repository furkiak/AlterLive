"""Hata testleri: bozuk dosya, eksik cihaz, kopan internet, garip girdi, üst üste basılan düğme.

Beklenti "hiç hata olmaması" değil: uygulama çökmemeli, kilitlenmemeli, anlaşılır bir hata vermeli ve sonra çalışmaya devam
etmeli. Gerçek ayarlara, profillere, kameraya ve mikrofona dokunmaz; ses yalnızca sanal cihazlara gider.

python tools/hata_test.py [grup adları...]
Çıkış kodu: hata sayısı.
"""
import http.server
import json
import multiprocessing
import os
import shutil
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
GECICI = Path(tempfile.mkdtemp(prefix="al_hata_"))
os.environ["ALTERLIVE_AYAR_DOSYASI"] = str(GECICI / "ayarlar.json")
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

SANAL_CIKIS = "VoiceMeeter Aux Input (VB-Audio VoiceMeeter AUX VAIO)"
DEMO_SES = "Nova (kurgusal demo)"
HATALAR = []


def kontrol(ad: str, kosul, ayrinti: str = ""):
    print(f"{'OK  ' if kosul else 'HATA'} {ad}" + (f" — {ayrinti}" if ayrinti else ""), flush=True)
    if not kosul:
        HATALAR.append(ad)


def anlasilir_hata(ad: str, fn, *tur):
    """fn anlaşılır bir istisna vermeli (veya hiç vermemeli); süreç düşmemeli."""
    izinli = tuple(t for t in tur if t != ()) if tur else (Exception,)      # () : hiç hata vermemeli
    try:
        s = fn()
        kontrol(ad, True, f"hata vermedi: {str(s)[:70]}")
        return s
    except izinli as e:
        kontrol(ad, True, f"{type(e).__name__}: {str(e)[:90]}")
    except Exception as e:  # noqa: BLE001
        kontrol(ad, False, f"beklenmeyen {type(e).__name__}: {str(e)[:120]}")
    return None


# ------------------------------------------------------------------ ayarlar
def test_ayarlar():
    from alterlive.core import ayarlar as A
    d = Path(A.DOSYA)
    for ad, icerik in (("bozuk json", "{bozuk"), ("boş dosya", ""), ("liste", "[1,2,3]"), ("sayı", "42"),
                       ("yanlış tür", json.dumps({"altyazi_satir": "abc", "ton_gucu": [1], "altyazi_konum": "x",
                                                  "kamera_cozunurluk": 5, "altyazi_yazi_boyut": None})),
                       ("bilinmeyen alan", json.dumps({"yok_boyle": 1, "ton_gucu": 0.3}))):
        d.write_text(icerik, encoding="utf-8")
        try:
            a = A.Ayarlar.yukle()
            tur_ok = isinstance(a.altyazi_satir, int) and isinstance(a.ton_gucu, float) and isinstance(a.altyazi_konum, list) \
                and isinstance(a.kamera_cozunurluk, list) and isinstance(a.altyazi_yazi_boyut, int)
            kontrol(f"ayarlar: {ad}", tur_ok)
        except Exception as e:  # noqa: BLE001
            kontrol(f"ayarlar: {ad}", False, f"{type(e).__name__}: {e}")
    d.write_bytes(b"\xff\xfe\x00bozuk")
    anlasilir_hata("ayarlar: geçersiz UTF-8", A.Ayarlar.yukle, ())
    # yazma yarıda kalırsa eski dosya sağlam kalmalı
    d.unlink()
    a = A.Ayarlar()
    a.ton_gucu = 0.25
    a.kaydet()
    kontrol("ayarlar: kayıt ve okuma", A.Ayarlar.yukle().ton_gucu == 0.25)
    kontrol("ayarlar: geçici dosya kalmıyor", not list(d.parent.glob(d.name + ".*")))


# ------------------------------------------------------------------ indirme
class _Sunucu(http.server.BaseHTTPRequestHandler):
    veri = b"x" * 200_000
    kes = False

    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path.endswith("/yok"):
            self.send_error(404)
            return
        bas = 0
        r = self.headers.get("Range")
        if r:
            bas = int(r.split("=")[1].split("-")[0])
            if bas >= len(self.veri):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{len(self.veri)}")
                self.end_headers()
                return
        self.send_response(206 if r else 200)
        self.send_header("Content-Length", str(len(self.veri) - bas))
        self.end_headers()
        v = self.veri[bas:]
        if _Sunucu.kes:
            self.wfile.write(v[:len(v) // 2])
            self.wfile.flush()
            self.connection.close()
            return
        self.wfile.write(v)


def test_indirme():
    from alterlive.core import kurulum, modeller as M
    eski = M.MODEL_KLASORU
    M.MODEL_KLASORU = GECICI / "modeller"
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Sunucu)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    u = f"http://127.0.0.1:{s.server_port}"
    try:
        tam = M.Model("tam.bin", f"{u}/tam", "t", "tam")
        M.indir(tam, True)
        kontrol("indirme: normal", tam.yol.stat().st_size == len(_Sunucu.veri))

        _Sunucu.kes = True
        kesik = M.Model("kesik.bin", f"{u}/kesik", "t", "kesik")
        anlasilir_hata("indirme: bağlantı koptu", lambda: M.indir(kesik, True))
        kontrol("indirme: yarım dosya model sayılmıyor", not kesik.yol.exists())
        parca = kesik.yol.with_suffix(".bin.part")
        kontrol("indirme: yarım parça duruyor", parca.exists(), f"{parca.stat().st_size if parca.exists() else 0} bayt")
        _Sunucu.kes = False
        M.indir(kesik, True)
        kontrol("indirme: kaldığı yerden tamamlandı", kesik.yol.exists() and kesik.yol.stat().st_size == len(_Sunucu.veri))

        tamam = M.Model("hazir.bin", f"{u}/hazir", "t", "parca tam")
        tamam.yol.with_suffix(".bin.part").write_bytes(_Sunucu.veri)
        anlasilir_hata("indirme: parça zaten tamamsa (416)", lambda: M.indir(tamam, True))
        kontrol("indirme: tam parça model oldu", tamam.yol.exists())

        yok = M.Model("yok.bin", f"{u}/yok", "t", "yok")
        anlasilir_hata("indirme: 404", lambda: M.indir(yok, True))
        kontrol("indirme: 404 dosya bırakmıyor", not yok.yol.exists())
        olu = M.Model("olu.bin", "http://127.0.0.1:9/olu", "t", "kapalı sunucu")
        t = time.perf_counter()
        anlasilir_hata("indirme: internet yok", lambda: M.toplu_indir([olu]))
        kontrol("indirme: internet yokken takılmıyor", time.perf_counter() - t < 70, f"{time.perf_counter() - t:.1f} sn")
        kontrol("indirme: toplu_indir boş liste", M.toplu_indir([]) is None)
        kontrol("kurulum: modeller yokken durum bildiriyor", not kurulum.altyazi_durumu("auto", "tr").hazir)
    finally:
        s.shutdown()
        M.MODEL_KLASORU = eski


# ------------------------------------------------------------------ profiller ve paketler
def test_profiller():
    from alterlive.core import paket, profiller as P
    eski = P.PROFIL_KLASORU
    P.PROFIL_KLASORU = GECICI / "profiller"
    riza = P.RizaKaydi(ad_soyad="Test", beyan="kurgusal")
    try:
        k = P.PROFIL_KLASORU / "yuz"
        for ad, icerik in (("bozuk", "{bozuk"), ("liste", "[1]"), ("sayi", "3"), ("bos", "{}"), ("utf", None)):
            (k / ad).mkdir(parents=True)
            if icerik is None:
                (k / ad / "profil.json").write_bytes(b"\xff\xfe\x00")
            else:
                (k / ad / "profil.json").write_text(icerik, encoding="utf-8")
        (k / "dosya_degil_klasor.txt").write_text("x", encoding="utf-8")
        try:
            liste = P.listele("yuz")
            kontrol("profil: bozuk profil.json listeyi düşürmüyor", all(isinstance(m, dict) and m.get("ad") for m in liste),
                    f"{len(liste)} profil")
        except Exception as e:  # noqa: BLE001
            kontrol("profil: bozuk profil.json listeyi düşürmüyor", False, f"{type(e).__name__}: {e}")
        kontrol("profil: tehlikeli ad", P.guvenli_ad("../../etc/passwd") == "etcpasswd", P.guvenli_ad("../../etc/passwd"))
        kontrol("profil: boş ad", P.guvenli_ad("...///") == "profil")
        kontrol("profil: Türkçe ad korunuyor", P.guvenli_ad("Ayşe Çağrı") == "Ayşe Çağrı")

        bos = GECICI / "bos.alprofil"
        bos.write_bytes(b"")
        rastgele = GECICI / "rastgele.alprofil"
        rastgele.write_bytes(os.urandom(4096))
        for ad, f in (("boş dosya", bos), ("rastgele bayt", rastgele), ("olmayan dosya", GECICI / "yok.alprofil")):
            anlasilir_hata(f"paket: {ad}", lambda f=f: paket.bilgi(f), ValueError, zipfile.BadZipFile, OSError, KeyError)

        z = GECICI / "eksik.alprofil"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("baska.txt", "x")
        anlasilir_hata("paket: paket.json yok", lambda: paket.bilgi(z), ValueError, KeyError)
        z2 = GECICI / "tur.alprofil"
        with zipfile.ZipFile(z2, "w") as zf:
            zf.writestr("paket.json", json.dumps({"tur": "virus", "ad": "x"}))
            zf.writestr("profil/profil.json", "{}")
        anlasilir_hata("paket: geçersiz tür", lambda: paket.bilgi(z2), ValueError)
        z3 = GECICI / "bozuk_json.alprofil"
        with zipfile.ZipFile(z3, "w") as zf:
            zf.writestr("paket.json", "{bozuk")
            zf.writestr("profil/profil.json", "{}")
        anlasilir_hata("paket: bozuk paket.json", lambda: paket.bilgi(z3), ValueError)

        kacis = GECICI / "kacis.alprofil"
        with zipfile.ZipFile(kacis, "w") as zf:
            zf.writestr("paket.json", json.dumps({"tur": "yuz", "ad": "Kaçış"}))
            zf.writestr("profil/profil.json", json.dumps({"ad": "Kaçış"}))
            zf.writestr("profil/../../../kacan.txt", "kötü")
            zf.writestr("profil/..\\..\\kacan2.txt", "kötü")
            zf.writestr("profil/C:/kacan3.txt", "kötü")
        anlasilir_hata("paket: zip-slip", lambda: paket.ice_aktar(kacis, riza), ValueError)
        kaciklar = [p for p in GECICI.rglob("kacan*") if P.PROFIL_KLASORU / "yuz" / "Kaçış" not in p.parents]
        kontrol("paket: zip-slip dışarı yazamadı", not kaciklar, str(kaciklar[:2]))

        rizasiz = P.RizaKaydi(ad_soyad="", beyan="yok")
        anlasilir_hata("paket: rızasız içe aktarma reddedilir", lambda: paket.ice_aktar(kacis, rizasiz), ValueError)
        bozuk_zip = GECICI / "yarim.alprofil"
        demo = next(iter((KOK / "varliklar" / "demo").glob("*yuz.alprofil")), None)
        if demo and demo.stat().st_size > 10_000:
            bozuk_zip.write_bytes(demo.read_bytes()[: demo.stat().st_size // 2])
            once = len(list((P.PROFIL_KLASORU / "yuz").iterdir()))
            anlasilir_hata("paket: yarım inmiş paket", lambda: paket.ice_aktar(bozuk_zip, riza), ValueError, zipfile.BadZipFile)
            kontrol("paket: başarısız içe aktarma klasör bırakmıyor",
                    len(list((P.PROFIL_KLASORU / "yuz").iterdir())) == once)
        kok = P.PROFIL_KLASORU / "yuz" / "kimliksiz"
        kok.mkdir()
        (kok / "kimlik.npy").write_bytes(b"bozuk veri")
        anlasilir_hata("profil: bozuk kimlik.npy", lambda: P.yuz_kimligi(kok), ValueError, OSError)
    finally:
        P.PROFIL_KLASORU = eski


# ------------------------------------------------------------------ yüz girdileri
def test_yuz_girdisi():
    from alterlive.egitim.yuz_profili import YuzToplayici, kumele
    d = GECICI / "Türkçe şğüıöç klasör"
    d.mkdir()
    img = cv2.imread(str(KOK / "test_verisi" / "profil_girdi" / "a1.jpg"))
    shutil.copy(KOK / "test_verisi" / "profil_girdi" / "a1.jpg", d / "fotoğraf çğş.jpg")
    t = YuzToplayici()
    o = t.topla([d / "fotoğraf çğş.jpg"])
    kontrol("yüz: Türkçe yol ve dosya adı (resim)", len(o) >= 1, f"{len(o)} yüz")
    gecici_v = GECICI / "v.mp4"
    y = cv2.VideoWriter(str(gecici_v), cv2.VideoWriter_fourcc(*"mp4v"), 10, (img.shape[1], img.shape[0]))
    for _ in range(12):
        y.write(img)
    y.release()
    tv = d / "vidyo çğş.mp4"
    shutil.move(gecici_v, tv)
    o = t.topla([tv])
    kontrol("yüz: Türkçe yol ve dosya adı (video)", len(o) >= 1, f"{len(o)} yüz")

    yuzsuz = GECICI / "yuzsuz.jpg"
    cv2.imwrite(str(yuzsuz), np.full((512, 512, 3), 128, np.uint8))
    kucuk = GECICI / "kucuk.jpg"
    cv2.imwrite(str(kucuk), np.full((4, 4, 3), 200, np.uint8))
    metin = GECICI / "metin.jpg"
    metin.write_text("bu bir resim değil", encoding="utf-8")
    bos = GECICI / "bos.png"
    bos.write_bytes(b"")
    kotu_v = GECICI / "kotu.mp4"
    kotu_v.write_bytes(os.urandom(2048))
    for ad, f in (("yüzsüz resim", yuzsuz), ("4x4 resim", kucuk), ("resim olmayan .jpg", metin), ("boş dosya", bos),
                  ("bozuk video", kotu_v), ("olmayan dosya", GECICI / "yok.jpg")):
        try:
            o = t.topla([f])
            kontrol(f"yüz: {ad}", len(o) == 0 and kumele(o) == [], f"{len(o)} yüz")
        except Exception as e:  # noqa: BLE001
            kontrol(f"yüz: {ad}", False, f"{type(e).__name__}: {e}")
    o = t.topla([yuzsuz, metin, KOK / "test_verisi" / "profil_girdi" / "a1.jpg"])
    kontrol("yüz: bozuklar sağlamları engellemiyor", len(o) >= 1)


# ------------------------------------------------------------------ çeviri metinleri
def test_metin():
    from alterlive.altyazi.hat import tekrar_daralt
    from alterlive.ceviri import sozluk as Z
    from alterlive.ceviri.asr import uydurma_mi
    from alterlive.ceviri.mt import Zincir
    from alterlive.ceviri.tts import Seslendirici
    from alterlive.core import diller
    s = Z.Sozluk("\n".join(["", "#yorum", "eşittir yok", "= boş sol", "boş sağ =", "en: = hiçbir şey", "en:   = x", "a=b=c", "müdür = manager",
                            "(parantez = bracket", "en: [köşeli = duz", "+ = artı", "   =   "]))
    kontrol("sözlük: bozuk satırlar", s.once("müdürle konuştum") == "manager'le konuştum", s.once("müdürle konuştum"))
    kontrol("sözlük: boş İngilizce kural metni bozmuyor", s.sonra("Hello there") == "Hello there", s.sonra("Hello there"))
    anlasilir_hata("sözlük: özel karakter", lambda: s.once("(parantez [köşeli + var"), ())
    (GECICI / "sozluk.txt").write_bytes(b"\xff\xfe\x00")
    es = Z.DOSYA
    Z.DOSYA = GECICI / "sozluk.txt"
    anlasilir_hata("sözlük: geçersiz UTF-8 dosya", Z.oku, ())
    Z.DOSYA = es

    z = Zincir("tr", "en")
    for ad, m in (("boş", ""), ("boşluk", "   "), ("yalnız işaret", "?!..."), ("emoji", "😀😀😀"), ("rakam", "1234567"),
                  ("Kiril", "Привет, как дела"), ("Çince", "你好世界"), ("çok uzun", "Bu cümle çok uzun bir cümledir. " * 80),
                  ("tek kelime tekrar", "evet " * 300), ("satır sonu", "bir\nsatır\n\niki")):
        t = time.perf_counter()
        try:
            c = z(m)
            kontrol(f"çeviri: {ad}", isinstance(c, str) and time.perf_counter() - t < 60,
                    f"{time.perf_counter() - t:.1f} sn, {c[:50]!r}")
        except Exception as e:  # noqa: BLE001
            kontrol(f"çeviri: {ad}", False, f"{type(e).__name__}: {e}")
    for dil in ("en", "ru"):
        tts = Seslendirici("M1")
        for ad, m in (("boş", ""), ("yalnız işaret", "...!?"), ("emoji", "😀"), ("rakam", "12345"),
                      ("başka alfabe", "你好世界 مرحبا"), ("uzun", "This is a long sentence for speech. " * 40),
                      ("tek harf", "a")):
            t = time.perf_counter()
            try:
                par = list(tts(m, dil, 1.0))
                n = sum(len(p) for p in par)
                gecerli = all(np.isfinite(p).all() for p in par)
                kontrol(f"seslendirme {dil}: {ad}", gecerli, f"{n / tts.sr:.1f} sn ses, {time.perf_counter() - t:.1f} sn")
            except Exception as e:  # noqa: BLE001
                kontrol(f"seslendirme {dil}: {ad}", False, f"{type(e).__name__}: {str(e)[:100]}")
    kontrol("altyazı: döngü daraltma", tekrar_daralt("ha " * 500).count("ha") == 1 and tekrar_daralt("") == "")
    t = time.perf_counter()
    tekrar_daralt("abcdefghij" * 2000)
    tekrar_daralt("".join(chr(65 + i % 57) for i in range(20000)))
    kontrol("altyazı: uzun metinde daraltma hızlı", time.perf_counter() - t < 2, f"{time.perf_counter() - t:.2f} sn")
    kontrol("altyazı: uydurma filtresi", uydurma_mi("") and uydurma_mi("...") and uydurma_mi("[Müzik]")
            and not uydurma_mi("Bugün hava çok güzel."))
    kontrol("diller: bilinmeyen dil zinciri", diller.ceviri_zinciri("xx", "tr") == [("mul", "en"), ("en", "tr")],
            str(diller.ceviri_zinciri("xx", "tr")))
    kontrol("diller: aynı dil", diller.ceviri_zinciri("tr", "tr") == [], str(diller.ceviri_zinciri("tr", "tr")))
    kontrol("diller: bilinmeyen ad", isinstance(diller.ad("xx"), str))


# ------------------------------------------------------------------ altyazı bölütleme ve hat
def test_bolutleme():
    from alterlive.altyazi.hat import EN_UZUN_SN, Bolutleyici
    sr = 16000
    konusma = sf.read(KOK / "test_verisi" / "ses" / "zira_1.wav", dtype="float32", always_2d=True)
    import soxr
    k = soxr.resample(konusma[0].mean(1), konusma[1], sr).astype(np.float32)
    rng = np.random.default_rng(1)

    def calistir(x, parca=512, muzik=False):
        isler = []
        b = Bolutleyici(isler.append, muzik)
        for i in range(0, len(x), parca):
            b.besle(x[i:i + parca])
        return isler

    kontrol("bölütleme: sessizlik iş üretmiyor", not calistir(np.zeros(sr * 10, np.float32)))
    kontrol("bölütleme: düşük gürültü iş üretmiyor",
            not [j for j in calistir(rng.normal(0, 0.002, sr * 10).astype(np.float32)) if j.son])
    for ad, x in (("sıfır uzunluk", np.zeros(0, np.float32)), ("NaN", np.full(sr, np.nan, np.float32)),
                  ("sonsuz", np.full(sr, np.inf, np.float32)), ("tam kırpılmış", np.ones(sr * 3, np.float32)),
                  ("beyaz gürültü", rng.normal(0, 0.8, sr * 3).astype(np.float32))):
        anlasilir_hata(f"bölütleme: {ad}", lambda x=x: len(calistir(x)), ())
    for parca, ad in ((1, "1 örneklik"), (7, "7 örneklik"), (16000, "1 saniyelik")):
        if parca == 1:
            x = k[:sr]
        else:
            x = k
        kontrol(f"bölütleme: {ad} parçalar", isinstance(calistir(x, parca), list))
    uzun = np.concatenate([k] * 8)
    kesilmis = [j for j in calistir(uzun, muzik=True) if j.son]
    en_uzun = max((len(j.ses) / sr for j in kesilmis), default=0)
    kontrol("bölütleme: durmadan süren ses kesiliyor", kesilmis and en_uzun <= EN_UZUN_SN + 0.5,
            f"{len(kesilmis)} parça, en uzun {en_uzun:.1f} sn")
    toplam = sum(len(j.ses) for j in kesilmis) / len(uzun)
    kontrol("bölütleme: kesimde ses kaybı yok", toplam > 0.85, f"%{toplam * 100:.0f} ses korundu")


def test_altyazi_surec():
    from alterlive.altyazi.surec import AltyaziSureci

    def cocuklar():
        return multiprocessing.active_children()

    t = time.perf_counter()
    s = AltyaziSureci("tr", "auto", False, "Olmayan Hoparlör 123")
    time.sleep(2.5)
    d = s.durum()
    mesaj = [o["metin"] for o in d.get("olaylar", []) if o["tur"] == "durum"]
    kontrol("altyazı: olmayan çıkış cihazı anlaşılır mesaj veriyor", any("bulunamadı" in m for m in mesaj), str(mesaj)[:110])
    d = s.durum()
    kontrol("altyazı: cihaz yokken süreç ayakta", "bitti" not in d)
    s.ayar(hedef="en", kaynak="de", muzik=True)
    s.ayar(hedef="xx")          # desteklenmeyen hedef süreci düşürmemeli
    time.sleep(0.2)
    kontrol("altyazı: garip ayarlar süreci düşürmüyor", "bitti" not in s.durum())
    s.kapat()
    time.sleep(0.5)
    k = cocuklar()
    kontrol("altyazı: kapanınca süreç kalmıyor", not k, str([c.pid for c in k]))
    d = s.durum()
    kontrol("altyazı: kapalı süreçte durum sorulabilir", d.get("bitti") is True)
    s.ayar(hedef="tr")          # kapalı sürece komut: sessizce yok sayılır
    s.kapat()                   # ikinci kapatma
    kontrol("altyazı: iki kez kapatma", True)

    s = AltyaziSureci("tr", "auto", False, SANAL_CIKIS)
    s._surec.terminate()        # süreç beklenmedik şekilde öldü
    s._surec.join(5)
    d = s.durum()
    kontrol("altyazı: süreç ölünce fark ediliyor", d.get("bitti") is True)
    s.kapat()
    time.sleep(3)
    k = cocuklar()
    kontrol("altyazı: süreç ölünce yakalama süreci de kapanıyor", not k, str([c.pid for c in k]))


# ------------------------------------------------------------------ motorlar
def test_motor():
    from alterlive.ceviri.surec import CeviriSureci
    from alterlive.core import ses_profilleri
    from alterlive.core.profiller import listele
    from alterlive.ses.akis import AkisAyar
    from alterlive.ses.surec import SesSureci
    from alterlive.video.motor import GoruntuMotoru
    from alterlive.video.isleyici import GoruntuAyar

    t = time.perf_counter()
    bozuk = GECICI / "bozuk.pth"
    bozuk.write_bytes(os.urandom(1024))
    ayar = AkisAyar(blok_sn=0.1, capraz_sn=0.04, baglam_sn=0.8)
    anlasilir_hata("ses: bozuk model", lambda: SesSureci(str(bozuk), ayar, zaman_asimi=60), RuntimeError)
    kontrol("ses: bozuk model takılmıyor", time.perf_counter() - t < 60, f"{time.perf_counter() - t:.1f} sn")
    anlasilir_hata("ses: olmayan model", lambda: SesSureci(str(GECICI / "yok.pth"), ayar, zaman_asimi=60), RuntimeError)
    meta = next((m for m in listele("ses") if m["ad"] == DEMO_SES), None)
    if meta:
        pth = str(ses_profilleri.model_yolu(meta))
        t = time.perf_counter()
        anlasilir_hata("ses: olmayan mikrofon indeksi", lambda: SesSureci(pth, ayar, 987, None, None, zaman_asimi=120), RuntimeError)
        anlasilir_hata("ses: olmayan çıkış indeksi", lambda: SesSureci(pth, ayar, None, 987, None, zaman_asimi=120), RuntimeError)
        print(f"     ses hataları {time.perf_counter() - t:.1f} sn", flush=True)
        bozuk_index = GECICI / "bozuk.npy"
        bozuk_index.write_bytes(b"bozuk")
        anlasilir_hata("ses: bozuk index", lambda: SesSureci(pth, ayar, None, None, None, str(bozuk_index), zaman_asimi=120), RuntimeError)
        anlasilir_hata("çeviri: olmayan mikrofon",
                       lambda: CeviriSureci(pth, AkisAyar(blok_sn=0.12, capraz_sn=0.04, baglam_sn=0.8), 987, None, None, None,
                                            zaman_asimi=180, hedef_dil="en"), RuntimeError)
    # kamera: yalnızca olmayan indeks denenir, gerçek kamera açılmaz
    t = time.perf_counter()
    g = anlasilir_hata("görüntü: olmayan kamera", lambda: GoruntuMotoru(77, 640, 480, 30, GoruntuAyar(), sanal_kamera=False))
    if g:
        time.sleep(1.5)
        kontrol("görüntü: kamera yok durumu", True, f"hata={g.durum.hata!r}")
        g.profil_ayarla(np.zeros(512, np.float32))
        anlasilir_hata("görüntü: bozuk kimlik boyutu", lambda: g.profil_ayarla(np.zeros(3, np.float32)))
        g.profil_ayarla(None)
        g.kapat()
        g.kapat()
        kontrol("görüntü: iki kez kapatma", True)


# ------------------------------------------------------------------ arayüz
def test_arayuz():
    from PySide6.QtWidgets import QApplication, QMessageBox
    from alterlive.arayuz import ana, tema
    from alterlive.core.ayarlar import Ayarlar

    kutular = []

    def yakala(baslik):
        def f(parent, b, m, *a, **k):
            kutular.append(f"{baslik}: {b}: {m}"[:400])
            return QMessageBox.StandardButton.Yes
        return f

    for tur in ("critical", "warning", "information", "question"):
        setattr(QMessageBox, tur, staticmethod(yakala(tur)))

    app = QApplication.instance() or QApplication([])
    Path(os.environ["ALTERLIVE_AYAR_DOSYASI"]).unlink(missing_ok=True)
    ay = Ayarlar()
    ay.kisayollar = False
    ay.sozlesme_onayi = {"ad_soyad": "Test", "tarih": "2026-01-01", "surum": "1.0"}
    ay.altyazi_cihaz = SANAL_CIKIS
    # gerçek kamera ve mikrofon açılmasın
    ay.kamera = 77
    ay.kaydet()
    palet = tema.uygula(app, ay.gorunum, ay.saydamlik)
    p = ana.AnaPencere(ay, palet)
    p.show()

    def bekle(sn, kosul=None):
        t = time.perf_counter()
        while time.perf_counter() - t < sn:
            app.processEvents()
            if kosul and kosul():
                return True
            time.sleep(0.02)
        return False

    for anahtar, *_ in ana.SAYFALAR:
        p.git(anahtar)
        bekle(0.15)
    kontrol("arayüz: tüm sayfalar açıldı", True, f"{p.yigin.count()} sayfa")
    kontrol("arayüz: rehber içerik", p.rehber.liste.count() >= 8 and len(p.rehber.metin.toPlainText()) > 200)
    c = p.canli
    # mikrofon ve çıkış sanal cihazlardan seçilsin; gerçek mikrofon açılmasın
    for kutu, ara in ((c.mikrofon, "voicemeeter aux output"), (c.cikis, "voicemeeter aux input")):
        i = next((i for i in range(kutu.count()) if ara in kutu.itemText(i).lower()), -1)
        if i >= 0:
            kutu.setCurrentIndex(i)
    kontrol("arayüz: mikrofon sanal cihaz", "voicemeeter" in c.mikrofon.currentText().lower(), c.mikrofon.currentText()[:40])

    # kamera seçimi: kamerası olan makinede combobox gerçek indeksi yükler, sahte indekse zorla
    c.kamera.clear()
    c.kamera.addItem("yok", 77)

    # profilsiz başlat, çeviri açık
    c.yuz_profil.setCurrentIndex(c.yuz_profil.findData(None) if c.yuz_profil.findData(None) >= 0 else 0)
    bas = {"yuz": c.yuz_profil.currentData(), "ses": c.ses_profil.currentData()}
    c.ceviri.setChecked(True)
    i = c.ses_profil.findData(None)
    if i >= 0:
        c.ses_profil.setCurrentIndex(i)
    kutular.clear()
    c._baslat_durdur()
    # başlatma sürerken: kısayol ve tekrar basış ikinci motor açmamalı
    c.kisayol("baslat")
    c._baslat_durdur()
    isci_ilk = c._isci
    kontrol("arayüz: başlarken ikinci basış ikinci iş açmıyor", isci_ilk is not None and isci_ilk.isRunning())
    bekle(90, lambda: not isci_ilk.isRunning())
    bekle(1.0)
    kontrol("arayüz: profilsiz çeviri uyarısı", any("ses profili" in k for k in kutular), str(kutular)[:150])
    kontrol("arayüz: düğme kullanılabilir kaldı", c.baslat.isEnabled())
    if c.calisiyor():
        c._baslat_durdur()
        bekle(1.0)
    kontrol("arayüz: durdu", not c.calisiyor())

    # altyazı: hızlı aç/kapa
    a = p.altyazi
    a.degistir()
    a.degistir()
    a.degistir()
    kontrol("altyazı arayüz: başlıyor", bekle(120, a.calisiyor))
    a.degistir()
    a.degistir()
    kontrol("altyazı arayüz: durdu", bekle(20, lambda: not a.calisiyor() and a._isci is None))
    kontrol("altyazı arayüz: hata kutusu yok", not [k for k in kutular if "Altyazı" in k], str(kutular)[-150:])
    a.katman.olay({"tur": "kismi", "parca": 1, "metin": "<b>html</b> & 'tırnak' " * 50, "ozgun": "x"})
    a.katman.olay({"tur": "son", "parca": 1, "metin": "😀 مرحبا 你好", "ozgun": ""})
    a.katman.grab()
    a.katman.temizle()
    kontrol("altyazı katman: garip metin çizildi", True)
    ay.altyazi_konum = [99999, 99999, 400, 200]
    a.katman._konumu_yukle()
    kontrol("altyazı katman: ekran dışı konum geri alınıyor", a.katman.geometry().x() < 99000, str(a.katman.geometry()))
    ay.altyazi_konum = ["a", None, 1, 2]
    anlasilir_hata("altyazı katman: bozuk konum", a.katman._konumu_yukle, ())
    ay.altyazi_konum = []
    ay.altyazi_yazi_renk = "renk değil"
    a._renkleri_boya()
    a.katman.onizle()
    a.katman.grab()
    ay.altyazi_yazi_renk = "#ffffff"
    a._gorunum(altyazi_yazi_boyut=30)
    bekle(0.2)
    kontrol("altyazı: önizleme katmanı gösterdi", a.katman.isVisible())

    # başlarken pencereyi kapat
    a.baslat()
    p._cikiyor = True
    t = time.perf_counter()
    p.close()
    kontrol("arayüz: altyazı başlarken kapatma", time.perf_counter() - t < 40, f"{time.perf_counter() - t:.1f} sn")
    bekle(0.5)
    k = multiprocessing.active_children()
    kontrol("arayüz: kapanınca süreç kalmıyor", not k, str([x.pid for x in k]))
    print("     kutular:", kutular[-4:], flush=True)


def test_kapanis_canli():
    """Motorlar başlarken kapanış: ayrı testte, çünkü pencereyi kapatır."""
    from PySide6.QtWidgets import QApplication, QMessageBox
    from alterlive.arayuz import ana, tema
    from alterlive.core.ayarlar import Ayarlar
    QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
    app = QApplication.instance() or QApplication([])
    ay = Ayarlar()
    ay.kisayollar = False
    ay.sozlesme_onayi = {"ad_soyad": "Test", "tarih": "2026-01-01", "surum": "1.0"}
    ay.kamera = 77
    p = ana.AnaPencere(ay, tema.uygula(app, ay.gorunum, ay.saydamlik))
    p.show()
    c = p.canli
    c.kamera.clear()
    c.kamera.addItem("yok", 77)
    for kutu, ara in ((c.mikrofon, "voicemeeter aux output"), (c.cikis, "voicemeeter aux input")):
        i = next((i for i in range(kutu.count()) if ara in kutu.itemText(i).lower()), -1)
        if i >= 0:
            kutu.setCurrentIndex(i)
    i = next((i for i in range(c.ses_profil.count()) if (c.ses_profil.itemData(i) or {}).get("ad") == DEMO_SES), -1)
    if i >= 0 and "voicemeeter" in c.mikrofon.currentText().lower():      # gerçek mikrofon açılmasın
        c.ses_profil.setCurrentIndex(i)
    c.ceviri.setChecked(False)
    c._baslat_durdur()
    time.sleep(0.3)
    p._cikiyor = True
    t = time.perf_counter()
    p.close()
    kontrol("arayüz: motorlar başlarken kapatma", time.perf_counter() - t < 90, f"{time.perf_counter() - t:.1f} sn")
    kontrol("arayüz: kapanışta motor kalmadı", not c.calisiyor())
    app.processEvents()


def test_egitim():
    """Türkçe adlı profil ve Türkçe yollu dosya ile kısa gerçek eğitimler (Windows'ta cv2 yollarıyla ilgili hatalar burada çıkar)."""
    import subprocess
    from alterlive.core import profiller as P
    from alterlive.core.egitim_ortami import egitim_python
    from alterlive.egitim.yuz_profili import YuzToplayici, kumele, profil_kaydet
    ort = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    riza = P.RizaKaydi(ad_soyad="Test", beyan="kurgusal")
    yuz_ad, ses_ad = "HT Ayşe Çağrı", "HT Şükrü Öğüt"
    d = GECICI / "eğitim çğş"
    d.mkdir()
    for f in (KOK / "test_verisi" / "profil_girdi").glob("a*.jpg"):
        shutil.copy(f, d / f"resim_ş_{f.name}")
    try:
        # yeterli yüz için kısa video (videoda kareler eğitim verisine dönüşür); yol Türkçe
        kareler = [cv2.imread(str(f)) for f in sorted((KOK / "test_verisi" / "profil_girdi").glob("a*.jpg"))]
        g, y = kareler[0].shape[1], kareler[0].shape[0]
        ascii_v = GECICI / "v2.mp4"
        v = cv2.VideoWriter(str(ascii_v), cv2.VideoWriter_fourcc(*"mp4v"), 10, (g, y))
        for i in range(160):
            v.write(cv2.resize(kareler[i // 10 % len(kareler)], (g, y)))
        v.release()
        shutil.move(ascii_v, d / "vidyo_ç.mp4")
        dosyalar = sorted(d.glob("*.jpg")) + [d / "vidyo_ç.mp4"]
        k = sorted(kumele(YuzToplayici().topla(dosyalar)), key=lambda x: -x.sayi)[0]
        kl = profil_kaydet(yuz_ad, k, riza, dosyalar)
        kontrol("eğitim: Türkçe adlı yüz profili kaydedildi", (kl / "kimlik.npy").exists())
        t = time.perf_counter()
        r = subprocess.run([egitim_python(), "-m", "alterlive.egitim.yuz_egitimi", "--ad", yuz_ad, "--kademe", "hizli", "--adim", "40"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=KOK, env=ort, timeout=1200)
        kontrol("eğitim: Türkçe adlı yüz eğitimi", r.returncode == 0 and (kl / "model" / "iyilestirici.onnx").exists(),
                f"{time.perf_counter() - t:.0f} sn, kod {r.returncode}: {r.stderr.strip()[-200:] if r.returncode else ''}")

        wav = d / "kayıt_ş.wav"
        x, sr = sf.read(KOK / "test_verisi" / "ses" / "zira_1.wav", dtype="float32")
        sf.write(wav, np.tile(x, 24 if x.ndim == 1 else (24, 1)), sr)
        rj = d / "rıza.json"
        rj.write_text(json.dumps(P.riza_sozlugu(riza), ensure_ascii=False), encoding="utf-8")
        t = time.perf_counter()
        r = subprocess.run([egitim_python(), "-m", "alterlive.egitim.ses_egitimi", "--ad", ses_ad, "--kademe", "hizli", "--adim", "4",
                            "--riza", str(rj), str(wav)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=KOK, env=ort, timeout=1200)
        sk = P.klasor("ses", ses_ad)
        kontrol("eğitim: Türkçe adlı ses eğitimi", r.returncode == 0 and (sk / "profil.json").exists(),
                f"{time.perf_counter() - t:.0f} sn, kod {r.returncode}: {r.stderr.strip()[-300:] if r.returncode else ''}")
    finally:
        P.sil("yuz", yuz_ad)
        P.sil("ses", ses_ad)


def test_hedef_dil():
    """Arayüzden hedef dil: Rusçaya çevirir, çalışırken dil değişince motor yeni dille yeniden başlar. Ses sanal cihazlarda."""
    import sounddevice as sd
    import soxr
    from PySide6.QtWidgets import QApplication
    import alterlive.arayuz.canli as canli_mod
    from alterlive.arayuz import ana, tema
    from alterlive.core.ayarlar import Ayarlar
    from alterlive.ses.motor import cihazlar
    eski_hata = canli_mod.hata_goster
    canli_mod.hata_goster = lambda *a: None         # kamera yok uyarısı beklenir
    app = QApplication.instance() or QApplication([])
    ay = Ayarlar()
    ay.kisayollar = False
    ay.sozlesme_onayi = {"ad_soyad": "Test", "tarih": "-", "surum": "1.0"}
    ay.kamera = 77
    p = ana.AnaPencere(ay, tema.uygula(app, ay.gorunum, ay.saydamlik))
    p.show()
    c = p.canli
    c.kamera.clear()
    c.kamera.addItem("yok", 77)
    cs = cihazlar()
    mik = next(x for x in cs if "cable output" in x.ad.lower() and x.giris)
    cikis = next(x for x in cs if "voicemeeter aux input" in x.ad.lower() and x.cikis)
    gonder = next(x for x in cs if "cable input" in x.ad.lower() and x.cikis)
    c.mikrofon.addItem(mik.ad, mik.indeks)
    c.mikrofon.setCurrentIndex(c.mikrofon.findData(mik.indeks))
    c.cikis.setCurrentIndex(c.cikis.findData(cikis.indeks))
    c.ses_profil.setCurrentIndex(next(j for j in range(c.ses_profil.count()) if (c.ses_profil.itemData(j) or {}).get("demo")))
    c.ceviri.setChecked(True)

    def bekle(sn, kosul=None):
        t = time.perf_counter()
        while time.perf_counter() - t < sn:
            app.processEvents()
            if kosul and kosul():
                return True
            time.sleep(0.02)
        return False

    def konus(f):
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        g = int(gonder.ornek_hizi)
        sd.play(soxr.resample(x.mean(1), sr, g).astype(np.float32), g, device=gonder.indeks)
        bekle(len(x) / sr)

    ses = os.environ.get("ALTERLIVE_CEVIRI_SES_DOSYA")
    for dil, etiket in (("ru", "RU:"), ("de", "DE:")):
        i = c.hedef_dil.findData(dil)
        kontrol(f"hedef dil: {dil} listede", i >= 0)
        c.hedef_dil.setCurrentIndex(i)
        if c.calisiyor():
            c._hedef_dil_degisti()        # çalışırken değişim: motor yeniden başlar
            kontrol(f"hedef dil: {dil} için yeniden başlatıldı", bekle(180, lambda: c.calisiyor() and c.baslat.isEnabled()))
        else:
            c._baslat()
            kontrol(f"hedef dil: {dil} başladı", bekle(180, lambda: c.calisiyor() and c.baslat.isEnabled()))
        kontrol("hedef dil: çeviri motoru", type(c.ses).__name__ == "CeviriSureci")
        bekle(2)
        konus(ses)
        kontrol(f"hedef dil: {dil} altyazısı", bekle(25, lambda: etiket in c.altyazi.text()), c.altyazi.text()[-90:])
    c.durdur()
    p._cikiyor = True
    p.close()
    app.processEvents()
    canli_mod.hata_goster = eski_hata


GRUPLAR = {"hedef_dil": test_hedef_dil, "egitim": test_egitim, "ayarlar": test_ayarlar, "indirme": test_indirme, "profiller": test_profiller, "yuz": test_yuz_girdisi,
           "metin": test_metin, "bolutleme": test_bolutleme, "altyazi": test_altyazi_surec, "motor": test_motor,
           "arayuz": test_arayuz, "kapanis": test_kapanis_canli}


def main():
    secili = sys.argv[1:] or [g for g in GRUPLAR if g not in ("egitim", "hedef_dil")]     # uzun sürenler adıyla istenir
    for ad in secili:
        print(f"\n=== {ad}", flush=True)
        try:
            GRUPLAR[ad]()
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            kontrol(f"{ad}: test tamamlanamadı", False, f"{type(e).__name__}: {str(e)[:150]}")
    shutil.rmtree(GECICI, ignore_errors=True)
    print(f"\nSonuç: {len(HATALAR)} hata")
    for h in HATALAR:
        print("  -", h)
    return len(HATALAR)


if __name__ == "__main__":
    sys.exit(main())
