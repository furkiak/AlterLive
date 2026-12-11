"""Metin işleme: altyazı tekrar daraltma, uydurma süzgeci, seslendirme parçalama, terim sözlüğü, okuma metni."""
from alterlive.altyazi.hat import tekrar_daralt
from alterlive.ceviri.asr import uydurma_mi
from alterlive.ceviri.sozluk import Sozluk
from alterlive.ceviri.tts import EN_UZUN_PARCA, Seslendirici
from alterlive.core import okuma_metni


def test_tekrar_daralt_dongu():
    assert tekrar_daralt("ha " * 20) == "ha "
    assert tekrar_daralt("aaaaaaaaaaaa") == "a"


def test_tekrar_daralt_normal_metne_dokunmaz():
    for s in ("Merhaba, nasılsın?", "We will finish this by Friday.", "", "çok çok güzel", "1000000", "2000000000 dolar"):
        assert tekrar_daralt(s) == s


def test_tekrar_daralt_uzun_metin_hizli():
    import time
    t = time.perf_counter()
    tekrar_daralt("Bu uzun bir cümle, içinde tekrar yok. " * 40)
    assert time.perf_counter() - t < 1.0


def test_uydurma_kaliplari():
    for s in ("", "...", "[Müzik]", "(alkış)", "Altyazı M.K.", "Thanks for watching!", "Abone olmayı unutmayın",
              "evet evet evet evet evet evet evet evet"):
        assert uydurma_mi(s), s
    for s in ("Toplantı yarın saat üçte.", "Bu altyapı yeterli mi?", "Bütçe hazır.", "Hello, how are you?"):
        assert not uydurma_mi(s), s


def test_parcala_kisa_parcalari_birlestirir():
    p = Seslendirici.parcala("Hi, I would like to talk to you today about the latest state of our new project.", "en")
    assert p and all(len(x) >= 3 for x in p)
    assert " ".join(p).replace("  ", " ") == "Hi, I would like to talk to you today about the latest state of our new project."


def test_parcala_cok_uzun_metni_sabit_sekle_sigdirir():
    uzun = ("word " * 200).strip()
    p = Seslendirici.parcala(uzun, "en")
    assert all(len(x) <= EN_UZUN_PARCA for x in p)
    assert " ".join(p) == uzun
    p = Seslendirici.parcala("а" * 400, "ru")             # boşluksuz metin de bölünür
    assert all(len(x) <= EN_UZUN_PARCA for x in p) and "".join(p) == "а" * 400


def test_sozluk_turkce_ekleriyle():
    s = Sozluk("müdür = manager\n# açıklama\nen: principal = manager\n= boş\nen: = yok\n")
    assert s.once("Müdürle konuştum") == "manager'le konuştum"
    assert s.once("İSTANBUL'da müdür yok") == "İSTANBUL'da manager yok"
    assert s.sonra("The principal said") == "The manager said"


def test_okuma_metni():
    t = okuma_metni.sirali(okuma_metni.TURKCE)
    assert len(t) == 125
    assert len({c for _, c in t}) == len(t), "tekrar eden cümle var"
    assert "## " in okuma_metni.markdown()
