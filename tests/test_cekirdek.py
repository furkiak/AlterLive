"""Çekirdek: ayarlar, döküm, tanılama gizliliği, diller, filigran, profil paketleri."""
import json
import zipfile

import numpy as np
import pytest

from alterlive.core import ayarlar, diller, filigran, paket, tanilama
from alterlive.core.dokum import Dokum


@pytest.fixture
def ayar_dosyasi(tmp_path, monkeypatch):
    d = tmp_path / "ayarlar.json"
    monkeypatch.setattr(ayarlar, "DOSYA", d)
    return d


def test_ayarlar_bozuk_dosya_varsayilana_doner(ayar_dosyasi):
    for icerik in ("{bozuk", "[1, 2]", "null", ""):
        ayar_dosyasi.write_text(icerik, encoding="utf-8")
        assert ayarlar.Ayarlar.yukle() == ayarlar.Ayarlar()
    ayar_dosyasi.write_bytes(b"\xff\xfe\x00bozuk")
    assert ayarlar.Ayarlar.yukle() == ayarlar.Ayarlar()


def test_ayarlar_yanlis_tur_alanlari_atlanir(ayar_dosyasi):
    ayar_dosyasi.write_text(json.dumps({"kamera": "sıfır", "saydamlik": True, "altyazi_satir": 3, "gorunum": "acik",
                                        "kamera_cozunurluk": ["a", 1], "bilinmeyen": 1}), encoding="utf-8")
    a = ayarlar.Ayarlar.yukle()
    v = ayarlar.Ayarlar()
    assert (a.kamera, a.saydamlik, a.kamera_cozunurluk) == (v.kamera, v.saydamlik, v.kamera_cozunurluk)
    assert (a.altyazi_satir, a.gorunum) == (3, "acik")


def test_ayarlar_kaydet_ve_yukle(ayar_dosyasi):
    a = ayarlar.Ayarlar(hedef_dil="ru", altyazi_muzik=True)
    a.kaydet()
    assert not ayar_dosyasi.with_name(ayar_dosyasi.name + ".tmp").exists()
    assert ayarlar.Ayarlar.yukle() == a


def test_dokum_srt_ve_metin(tmp_path):
    t = [100.0]
    d = Dokum(saat=lambda: t[0])
    d.ekle("Hello world", "Merhaba dünya", "tr", sure_sn=2.0, gecikme_sn=0.5)
    t[0] = 104.0
    d.ekle("Second", "İkinci", "tr", sure_sn=1.0, gecikme_sn=0.3)
    assert d.ekle("   ") is None
    srt = d.srt(ozgun_da=True)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:02,000\nHello world\nMerhaba dünya\n")
    assert "2\n00:00:05,200 --> 00:00:06,400\nSecond\nİkinci" in srt
    assert "[00:00:05] Second" in d.duz_metin()
    yol = d.kaydet(tmp_path / "a.srt")
    assert yol.read_text(encoding="utf-8-sig") == srt
    assert "[00:00:00] Hello world" in d.kaydet(tmp_path / "a.txt").read_text(encoding="utf-8-sig")


def test_dokum_zaman_sirasi_bozulmaz():
    t = [10.0]
    d = Dokum(saat=lambda: t[0])
    d.ekle("bir", sure_sn=3.0)
    t[0] = 10.5
    d.ekle("iki", sure_sn=3.0)               # önceki bitmeden başlıyor görünse de sıra korunur
    a, b = d.satirlar
    assert b.bas >= a.bit and b.bit >= b.bas


def test_tanilama_kisisel_bilgiyi_gizler(monkeypatch, tmp_path):
    ev = str(tmp_path / "Ayse")
    monkeypatch.setattr(tanilama.Path, "home", classmethod(lambda cls: tanilama.Path(ev)))
    monkeypatch.setenv("USERNAME", "Ayse")
    s = tanilama.gizle(f"{ev}\\Desktop\\x.wav ve ayse kullanıcısı")
    assert "Ayse" not in s and "ayse" not in s and "~" in s


def test_tanilama_ayar_ozeti_gizli_alanlar(ayar_dosyasi):
    ayarlar.Ayarlar(sozlesme_onayi={"ad_soyad": "Gerçek Ad"}, yuz_profili="Gerçek Ad", ses_profili="Biri").kaydet()
    o = tanilama.ayarlar_ozeti()
    assert "Gerçek Ad" not in json.dumps(o, ensure_ascii=False)
    assert o["ses_profili"] == "(gizlendi)"


def test_ceviri_zinciri():
    assert diller.ceviri_zinciri("tr", "tr") == []
    assert diller.ceviri_zinciri("tr", "en") == [("tr", "en")]
    assert diller.ceviri_zinciri("tr", "ru") == [("tr", "en"), ("en", "ru")]
    assert diller.ceviri_zinciri("en", "tr") == [("en", "tr")]
    assert diller.ceviri_zinciri("xx", "tr")[0] == ("mul", "en")
    for d in diller.KONUSMA_HEDEFLERI:
        assert diller.ceviri_zinciri("tr", d), d
        assert diller.ad(d) != d, f"{d} için Türkçe ad yok"


def test_gorunmez_filigran_bulunur():
    rng = np.random.default_rng(0)
    kare = cv2_bulanik(rng.integers(60, 200, (720, 1280, 3), dtype=np.uint8))
    temiz = filigran.goruntu_filigran_var_mi(kare.copy())
    isaretli = filigran.goruntu_filigran_var_mi(filigran.gorunmez_ekle(kare.copy()))
    assert isaretli > 3 > abs(temiz)


def cv2_bulanik(x):
    import cv2
    return cv2.GaussianBlur(x, (0, 0), 6)


def test_ses_filigrani_bulunur():
    sr = 48000
    rng = np.random.default_rng(1)
    ses = (rng.standard_normal(sr * 6) * 0.05).astype(np.float32)
    isaretli = filigran.SesFiligran(sr)(ses.copy())
    assert filigran.ses_filigran_var_mi(isaretli, sr) > filigran.SES_ESIK
    assert filigran.ses_filigran_var_mi(ses, sr) < filigran.SES_ESIK


def test_paket_bilgi_gecersiz_dosyalar(tmp_path):
    bos = tmp_path / "bos.alprofil"
    bos.write_bytes(b"")
    yarim = tmp_path / "yarim.alprofil"
    yarim.write_bytes(b"PK\x03\x04yarim")
    eksik = tmp_path / "eksik.alprofil"
    with zipfile.ZipFile(eksik, "w") as z:
        z.writestr("paket.json", json.dumps({"tur": "yuz", "ad": "x"}))
    tur = tmp_path / "tur.alprofil"
    with zipfile.ZipFile(tur, "w") as z:
        z.writestr("paket.json", json.dumps({"tur": "kedi", "ad": "x"}))
        z.writestr("profil/profil.json", "{}")
    for f in (bos, yarim, eksik, tur):
        with pytest.raises(ValueError):
            paket.bilgi(f)
