"""Geliştirici aracı: ana pencerenin her sayfasının ekran görüntüsünü PNG olarak kaydeder (ekrana çizmeden).

python tools/arayuz_goruntu.py cikti_klasoru [koyu|acik] [saydamlik]
Gerçek ayarlar.json'a dokunmaz: geçici bir test ayar dosyası kullanır.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ["ALTERLIVE_AYAR_DOSYASI"] = str(Path(tempfile.gettempdir()) / "al_test_ayarlar.json")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    from PySide6.QtWidgets import QApplication
    from alterlive.arayuz import tema
    from alterlive.arayuz.ana import SAYFALAR, AnaPencere
    from alterlive.core.ayarlar import Ayarlar

    hedef = Path(sys.argv[1] if len(sys.argv) > 1 else "test_verisi/arayuz")
    hedef.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    ay = Ayarlar.yukle()
    ay.gorunum = sys.argv[2] if len(sys.argv) > 2 else "koyu"
    ay.saydamlik = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
    ay.kisayollar = False
    ay.sozlesme_onayi = {"ad_soyad": "Geliştirici Testi", "tarih": "-", "surum": "1.0"}
    palet = tema.uygula(app, ay.gorunum, ay.saydamlik)
    p = AnaPencere(ay, palet)
    p.resize(1460, 900)
    p.show()
    for i, (anahtar, *_rest) in enumerate(SAYFALAR):
        p.git(anahtar)
        for _ in range(5):
            app.processEvents()
        p.grab().save(str(hedef / f"{i}_{anahtar}_{ay.gorunum}.png"))
    print("kaydedildi:", hedef)
    p.cik()


if __name__ == "__main__":
    main()
