"""Geliştirici testi: bir wav dosyasını PyTorch sentezleyiciyle (çevrimdışı) dönüştürür.

python tools/ses_test.py girdi.wav cikti.wav [uretici.pth] [yari_ton] [konusmaci]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import soxr  # noqa: E402
import torch  # noqa: E402

from alterlive.ses.model import SesSentezleyici  # noqa: E402
from alterlive.ses.ozellik import ContentVec, Rmvpe, f0_istatistik, f0_kaba, f0_kaydir  # noqa: E402

girdi, cikti = sys.argv[1:3]
agirlik = sys.argv[3] if len(sys.argv) > 3 else "models/egitim/f0G40k.pth"
yari_ton = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
konusmaci = int(sys.argv[5]) if len(sys.argv) > 5 else 0

ses, sr = sf.read(girdi, dtype="float32", always_2d=True)
ses16 = soxr.resample(ses.mean(1), sr, 16000).astype(np.float32)
cv, rm = ContentVec(), Rmvpe()
t = time.perf_counter()
icerik = cv(ses16)
f0 = rm(ses16)
print(f"özellik: içerik {icerik.shape} f0 {f0.shape} ({(time.perf_counter() - t) * 1000:.0f} ms)", f0_istatistik(f0))

icerik = np.repeat(icerik, 2, axis=0)
n = min(len(icerik), len(f0))
icerik, f0 = icerik[:n], f0_kaydir(f0[:n], yari_ton)

model = SesSentezleyici()
sd = torch.load(agirlik, map_location="cpu", weights_only=True)
model.load_state_dict(sd.get("model", sd), strict=False)
model.eval()
model.agirlik_normu_kaldir()
with torch.no_grad():
    t = time.perf_counter()
    y = model.cikar(torch.from_numpy(icerik)[None], torch.tensor([n]), torch.from_numpy(f0_kaba(f0.copy()))[None],
                    torch.from_numpy(f0)[None], torch.tensor([konusmaci]), torch.randn(1, 192, n))
    print(f"sentez: {(time.perf_counter() - t) * 1000:.0f} ms, süre {n / 100:.2f} s")
y = y[0, 0].numpy()
sf.write(cikti, y, 40000)
f0_cikti = rm(soxr.resample(y, 40000, 16000).astype(np.float32))
m = min(len(f0_cikti), len(f0))
a, b = f0[:m], f0_cikti[:m]
sesli = (a > 0) & (b > 0)
print("çıktı f0", f0_istatistik(f0_cikti), "| perde uyumu (sesli kareler):",
      f"korelasyon {np.corrcoef(np.log(a[sesli]), np.log(b[sesli]))[0, 1]:.3f}" if sesli.sum() > 10 else "yetersiz",
      f"sesli oran girdi {np.mean(a > 0):.2f} çıktı {np.mean(b > 0):.2f}")
