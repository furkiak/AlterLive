"""Geliştirici testi: wav dosyasını gerçek zamanlı akış çekirdeğinden blok blok geçirir.

python tools/akis_test.py girdi.wav cikti.wav [agirlik.pth] [blok_sn] [saglayici]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import soxr  # noqa: E402

from alterlive.ses.akis import AkisAyar, SesAkisi  # noqa: E402
from alterlive.ses.disa_aktar import onnx_uret  # noqa: E402
from alterlive.ses.ozellik import Rmvpe, f0_istatistik  # noqa: E402

girdi, cikti = sys.argv[1:3]
agirlik = sys.argv[3] if len(sys.argv) > 3 else "models/egitim/f0G40k.pth"
blok = float(sys.argv[4]) if len(sys.argv) > 4 else 0.12
saglayici = sys.argv[5] if len(sys.argv) > 5 else None

ayar = AkisAyar(blok_sn=blok, saglayici=saglayici)
c = ayar.cerceveler()
onnx = onnx_uret(agirlik, c["T"], c["T"] - c["R"])
akis = SesAkisi(onnx, ayar)
ses, sr = sf.read(girdi, dtype="float32", always_2d=True)
ses16 = soxr.resample(ses.mean(1), sr, SR := 16000).astype(np.float32)
ses16 = np.concatenate([ses16, np.zeros(SR, np.float32)])
b = akis.blok_ornek16
parcalar, sureler = [], []
for i in range(0, len(ses16) - b, b):
    parcalar.append(akis(ses16[i:i + b]))
    if not akis.sessiz:
        sureler.append(akis.olcum)
y = np.concatenate(parcalar)
sf.write(cikti, y, 40000)
ort = {k: round(float(np.mean([s[k] for s in sureler[3:]])), 1) for k in sureler[-1]}
en_kotu = round(float(np.max([s["toplam_ms"] for s in sureler[3:]])), 1)
print(f"blok {blok*1000:.0f} ms | T={c['T']} R={c['R']} | ortalama {ort} | en kötü {en_kotu} ms | "
      f"algoritmik gecikme {ayar.algoritmik_gecikme_ms:.0f} ms | sağlayıcı {akis.sentez.saglayici}")
rm = Rmvpe()
f_in = rm(ses16)
f_out = rm(soxr.resample(y, 40000, 16000).astype(np.float32))
en_iyi = (-1.0, 0)
for gecikme in range(0, 60):
    a, bb = f_in[:len(f_out) - gecikme], f_out[gecikme:gecikme + len(f_in)]
    m = min(len(a), len(bb))
    a, bb = a[:m], bb[:m]
    s = (a > 0) & (bb > 0)
    if s.sum() > 50:
        r = float(np.corrcoef(np.log(a[s]), np.log(bb[s]))[0, 1])
        en_iyi = max(en_iyi, (r, gecikme))
print(f"perde korelasyonu {en_iyi[0]:.3f} (ölçülen akış gecikmesi {en_iyi[1] * 10} ms)", f0_istatistik(f_out))
