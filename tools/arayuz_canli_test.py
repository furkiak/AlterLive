"""Geliştirici testi: Canlı sekmesini ekran dışında açar, profilleri seçip motorları başlatır, ölçümleri yazar.

python tools/arayuz_canli_test.py "Yüz profil adı" "Ses profil adı" [saniye]
"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ["ALTERLIVE_AYAR_DOSYASI"] = str(Path(tempfile.gettempdir()) / "al_test_ayarlar.json")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    from PySide6.QtWidgets import QApplication
    from alterlive.arayuz.canli import CanliSekme
    from alterlive.core.ayarlar import Ayarlar

    yuz_ad, ses_ad = sys.argv[1], sys.argv[2]
    saniye = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    app = QApplication(sys.argv)
    ay = Ayarlar.yukle()
    ay.yuz_profili, ay.ses_profili = yuz_ad, ses_ad
    s = CanliSekme(ay)
    s.resize(1300, 800)
    s.show()
    print("seçili:", s.yuz_profil.currentText(), "|", s.ses_profil.currentText())
    s._baslat()
    bitis = time.time() + 120
    while (s._isci is None or s._isci.isRunning()) and time.time() < bitis:
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()
    print("çalışıyor:", s.calisiyor(), "| görüntü:", bool(s.goruntu), "| ses:", bool(s.ses), "|", s.uyari.text())
    t = time.time()
    while time.time() - t < saniye:
        app.processEvents()
        time.sleep(0.03)
    print("ölçüm:", s.olcum.text())
    s.durdur()
    print("durduruldu:", not s.calisiyor())


if __name__ == "__main__":
    main()
