"""Geliştirici testi: hedef yüz resmi + kaynak resim → değiştirilmiş resim ve süre ölçümü.

python tools/yuz_test.py hedef.jpg kaynak.jpg cikti.jpg [inswapper_128|hyperswap_1a_256] [iyilestirme]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from alterlive.video.isleyici import GoruntuAyar, YuzIsleyici  # noqa: E402
from alterlive.video.kimlik import KimlikCikarici, normalize  # noqa: E402

hedef, kaynak, cikti = sys.argv[1:4]
model = sys.argv[4] if len(sys.argv) > 4 else "inswapper_128"
iyilestirme = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0

isl = YuzIsleyici(GoruntuAyar(degistirici=model, iyilestirme=iyilestirme, titreme_filtresi=False))
kim = KimlikCikarici()
h = cv2.imread(hedef)
y = isl.tespit(h)[0]
kimlik = kim(h, y.noktalar)
isl.profil_ayarla(kimlik)

k = cv2.imread(kaynak)
# webcam benzeri 1280x720 kare, yüz ~ 380 px
kamera = np.full((720, 1280, 3), 90, np.uint8)
kamera[120:620, 390:890] = cv2.resize(k, (500, 500))
for _ in range(3):
    isl(kamera.copy())
n = 30
s = time.perf_counter()
for _ in range(n):
    isl(kamera.copy())
print(f"{model}: kare başına {(time.perf_counter() - s) / n * 1000:.1f} ms  adımlar={ {a: round(b, 1) for a, b in isl.olcum.adimlar.items()} }")

sonuc = isl(k.copy())
cv2.imwrite(cikti, np.hstack([cv2.resize(h, (512, 512)), cv2.resize(k, (512, 512)), cv2.resize(sonuc, (512, 512))]))
ys = isl.tespit(sonuc)[0]
print("benzerlik  sonuç↔hedef:", float(normalize(kim(sonuc, ys.noktalar)) @ normalize(kimlik)),
      " kaynak↔hedef:", float(normalize(kim(k, isl.tespit(k)[0].noktalar)) @ normalize(kimlik)))
