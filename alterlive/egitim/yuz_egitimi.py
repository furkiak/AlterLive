"""Yüz Profili eğitimi — kişiye özel iyileştirici (Hızlı / Detaylı kademeler).

Fikir: Kimlik tabanlı swapper (inswapper, 128 px) hedef kişiyi genel bir yüz modeliyle çizer; ince
detaylar (cilt dokusu, ben, kırışıklık, diş, göz çevresi) kaybolur. Hedefin kendi görüntülerinden
  girdi  = swapper(hedef yüz + kamera benzeri bozulmalar, hedef kimliği)   [128 → 256]
  hedef  = hedefin gerçek yüzü (256)
çiftleri üretilir ve küçük bir U-Net bu eşlemeyi öğrenir. Canlıda swapper çıktısı bu ağdan geçirilip
256 piksele, hedefe özgü detaylarla yükseltilir. Eğitim için yalnızca hedefin görüntüleri gerekir.

python -m alterlive.egitim.yuz_egitimi --ad "Profil" --kademe hizli [ek dosyalar...]
python -m alterlive.egitim.yuz_egitimi --ad "Profil" --devam
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from ..core import profiller

BOYUT = 256


@dataclass
class Kademe:
    ad: str
    adim: int
    toplu: int
    kanal: int
    en_fazla_yuz: int
    gan: bool


KADEMELER = {
    "hizli": Kademe("Hızlı eğitim", 4000, 8, 32, 1500, False),
    "detayli": Kademe("Detaylı eğitim", 20000, 8, 48, 5000, True),
}


def _resim_yaz(yol: Path, kare: np.ndarray) -> None:
    """cv2.imwrite Windows'ta Türkçe yolda sessizce başarısız olur ("Ayşe" adlı profil)."""
    cv2.imencode(".jpg", kare, [cv2.IMWRITE_JPEG_QUALITY, 97])[1].tofile(str(yol))


def _resim_oku(yol) -> np.ndarray:
    return cv2.imdecode(np.fromfile(str(yol), np.uint8), cv2.IMREAD_COLOR)


def bildir(**k):
    print(json.dumps(k, ensure_ascii=False), flush=True)


# ===================================================================== 1) eğitim çiftleri
def _bozulma(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Kamera/ışık farkını taklit eden fotometrik bozulmalar (geometri değişmez → çift hizalı kalır)."""
    x = img.astype(np.float32)
    x = x * rng.uniform(0.8, 1.2) + rng.uniform(-20, 20)                  # parlaklık/kontrast
    x = x * rng.uniform(0.92, 1.08, size=3)                                # beyaz dengesi
    g = rng.uniform(0.8, 1.25)
    x = 255 * (np.clip(x, 0, 255) / 255) ** g                              # gama
    x = np.clip(x, 0, 255).astype(np.uint8)
    if rng.random() < 0.5:
        x = cv2.GaussianBlur(x, (0, 0), rng.uniform(0.3, 1.2))
    if rng.random() < 0.5:
        x = np.clip(x.astype(np.int16) + rng.normal(0, rng.uniform(1, 5), x.shape), 0, 255).astype(np.uint8)
    if rng.random() < 0.6:
        x = cv2.imdecode(cv2.imencode(".jpg", x, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(40, 90))])[1], 1)
    return x


def cift_uret(profil: Path, dosyalar: list[Path], en_fazla: int, hedef: Path) -> int:
    from ..egitim.yuz_profili import YuzToplayici, _kareler
    from ..video.degistirici import KimlikDegistirici
    from ..video.geometri import hizala
    from ..video.kimlik import normalize

    hedef.mkdir(parents=True, exist_ok=True)
    kimlik = profiller.yuz_kimligi(profil)
    kn = normalize(kimlik)
    top = YuzToplayici()
    deg = KimlikDegistirici("inswapper_128")
    hazir = deg.kimlik_hazirla(kimlik)
    rng = np.random.default_rng(0)
    sayac = 0
    for di, yol in enumerate(dosyalar):
        for _, kare in _kareler(Path(yol), fps_ornek=5.0, en_fazla=max(50, en_fazla // max(1, len(dosyalar)))):
            for y in top.tespit(kare):
                if y.boyut < 110:
                    continue
                if float(normalize(top.kimlik(kare, y.noktalar)) @ kn) < 0.45:   # başka kişi
                    continue
                gercek, _ = hizala(kare, y.noktalar, "arcface_128", BOYUT)
                for _ in range(2):                                              # her yüzden 2 farklı bozulma
                    girdi128 = cv2.resize(_bozulma(gercek, rng), (128, 128), interpolation=cv2.INTER_AREA)
                    cikti, _ = deg(girdi128, hazir)
                    _resim_yaz(hedef / f"{sayac:05d}_x.jpg", cikti)
                    _resim_yaz(hedef / f"{sayac:05d}_y.jpg", gercek)
                    sayac += 1
                if sayac >= en_fazla * 2:
                    return sayac
        bildir(asama="veri", ilerleme=(di + 1) / len(dosyalar), mesaj=f"{Path(yol).name}: {sayac} çift")
    return sayac


# ===================================================================== 2) model
def model_olustur(kanal: int):
    import torch
    from torch import nn

    def blok(a, b):
        return nn.Sequential(nn.Conv2d(a, b, 3, padding=1), nn.LeakyReLU(0.2, True),
                             nn.Conv2d(b, b, 3, padding=1), nn.LeakyReLU(0.2, True))

    class KisiyeOzelIyilestirici(nn.Module):
        """128'lik swapper çıktısını (256'ya büyütülmüş) hedefe özgü detaylarla düzelten U-Net (artık çıkışlı)."""

        def __init__(self, k: int):
            super().__init__()
            self.e1, self.e2, self.e3, self.e4 = blok(3, k), blok(k, 2 * k), blok(2 * k, 4 * k), blok(4 * k, 8 * k)
            self.orta = blok(8 * k, 8 * k)
            self.d4, self.d3, self.d2, self.d1 = blok(16 * k, 4 * k), blok(8 * k, 2 * k), blok(4 * k, k), blok(2 * k, k)
            self.cikis = nn.Conv2d(k, 3, 1)
            self.havuz = nn.AvgPool2d(2)
            self.buyut = nn.Upsample(scale_factor=2, mode="bilinear", align_corners=False)
            nn.init.zeros_(self.cikis.weight)
            nn.init.zeros_(self.cikis.bias)

        def forward(self, x):                     # x: [-1, 1], 256x256
            e1 = self.e1(x)
            e2 = self.e2(self.havuz(e1))
            e3 = self.e3(self.havuz(e2))
            e4 = self.e4(self.havuz(e3))
            o = self.orta(self.havuz(e4))
            d = self.d4(torch.cat([self.buyut(o), e4], 1))
            d = self.d3(torch.cat([self.buyut(d), e3], 1))
            d = self.d2(torch.cat([self.buyut(d), e2], 1))
            d = self.d1(torch.cat([self.buyut(d), e1], 1))
            return torch.clamp(x + self.cikis(d), -1, 1)

    return KisiyeOzelIyilestirici(kanal)


def ayirt_edici():
    from torch import nn
    katman = []
    k = 3
    for c in (64, 128, 256):
        katman += [nn.Conv2d(k, c, 4, 2, 1), nn.LeakyReLU(0.2, True)]
        k = c
    katman += [nn.Conv2d(k, 1, 3, 1, 1)]
    return nn.Sequential(*katman)


def ssim_kaybi(a, b):
    import torch.nn.functional as F
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    mu_a, mu_b = F.avg_pool2d(a, 7, 1, 3), F.avg_pool2d(b, 7, 1, 3)
    s_a = F.avg_pool2d(a * a, 7, 1, 3) - mu_a ** 2
    s_b = F.avg_pool2d(b * b, 7, 1, 3) - mu_b ** 2
    s_ab = F.avg_pool2d(a * b, 7, 1, 3) - mu_a * mu_b
    ssim = ((2 * mu_a * mu_b + c1) * (2 * s_ab + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (s_a + s_b + c2))
    return 1 - ssim.mean()


def egit(veri: Path, kademe: Kademe, cikis: Path, devam: bool) -> dict:
    import torch
    import torch.nn.functional as F
    from .ses_egitimi import cihaz_sec

    cihaz, cihaz_adi = cihaz_sec()
    bildir(asama="egitim", ilerleme=0, mesaj=f"Cihaz: {cihaz_adi}")
    xs = sorted(veri.glob("*_x.jpg"))
    if len(xs) < 20:
        raise RuntimeError("Eğitim için yeterli yüz bulunamadı (en az ~10 net yüz gerekli).")
    X = np.stack([_resim_oku(p) for p in xs])
    Y = np.stack([_resim_oku(str(p).replace("_x.jpg", "_y.jpg")) for p in xs])
    X = np.stack([cv2.resize(x, (BOYUT, BOYUT), interpolation=cv2.INTER_CUBIC) for x in X])
    G = model_olustur(kademe.kanal).to(cihaz)
    D = ayirt_edici().to(cihaz) if kademe.gan else None
    oG = torch.optim.Adam(G.parameters(), 2e-4, betas=(0.5, 0.999))
    oD = torch.optim.Adam(D.parameters(), 2e-4, betas=(0.5, 0.999)) if D is not None else None
    ckpt = cikis.parent / "egitim_durumu.pth"
    adim0 = 0
    if devam and ckpt.exists():
        ck = torch.load(str(ckpt), map_location="cpu", weights_only=True)
        G.load_state_dict(ck["G"])
        if D is not None and "D" in ck:
            D.load_state_dict(ck["D"])
        adim0 = int(ck["adim"])
        if adim0 >= kademe.adim:
            kademe.adim = adim0 + kademe.adim
    rng = np.random.default_rng(adim0)

    def tensor(a):
        return torch.from_numpy(a[..., ::-1].copy()).permute(0, 3, 1, 2).float().div(127.5).sub(1).to(cihaz)

    t0 = time.time()
    ort_l1 = 0.0
    for adim in range(adim0, kademe.adim):
        i = rng.choice(len(X), kademe.toplu)
        x, y = X[i], Y[i]
        if rng.random() < 0.5:   # yatay çevirme: çift birlikte çevrilir
            x, y = x[:, :, ::-1], y[:, :, ::-1]
        x, y = tensor(np.ascontiguousarray(x)), tensor(np.ascontiguousarray(y))
        tahmin = G(x)
        kayip = F.l1_loss(tahmin, y) + 0.5 * ssim_kaybi(tahmin, y)
        # kenar/doku kaybı: yüksek frekans ayrıntıyı ödüllendir
        kayip = kayip + 0.5 * F.l1_loss(tahmin[:, :, 1:] - tahmin[:, :, :-1], y[:, :, 1:] - y[:, :, :-1]) \
                      + 0.5 * F.l1_loss(tahmin[:, :, :, 1:] - tahmin[:, :, :, :-1], y[:, :, :, 1:] - y[:, :, :, :-1])
        gan_aktif = D is not None and adim > 2000
        if gan_aktif:
            kayip = kayip + 0.02 * torch.mean((1 - D(tahmin)) ** 2)
        oG.zero_grad()
        kayip.backward()
        oG.step()
        if gan_aktif:
            kd = torch.mean((1 - D(y)) ** 2) + torch.mean(D(tahmin.detach()) ** 2)
            oD.zero_grad()
            kd.backward()
            oD.step()
        l1 = float(F.l1_loss(tahmin.detach(), y).item()) if adim % 10 == 0 else ort_l1
        ort_l1 = l1 if adim == adim0 else 0.95 * ort_l1 + 0.05 * l1
        if adim % 20 == 0 or adim == kademe.adim - 1:
            hiz = (adim - adim0 + 1) / max(time.time() - t0, 1e-6)
            bildir(asama="egitim", ilerleme=(adim + 1) / kademe.adim, adim=adim + 1, toplam=kademe.adim,
                   kalan_dk=round((kademe.adim - adim - 1) / hiz / 60, 1),
                   mesaj=f"adım {adim + 1}/{kademe.adim} · L1 {ort_l1:.4f} · {hiz:.1f} adım/s")
        durdur = (cikis.parent / "DURDUR").exists()
        if (adim + 1) % 1000 == 0 or adim == kademe.adim - 1 or durdur:
            torch.save({"G": G.state_dict(), **({"D": D.state_dict()} if D is not None else {}), "adim": adim + 1,
                        "kanal": kademe.kanal}, str(ckpt))
            onnx_aktar(G, cikis)
        if durdur:
            (cikis.parent / "DURDUR").unlink()
            bildir(asama="durduruldu", mesaj="Durduruldu; 'Devam et' ile sürdürülebilir.")
            return {"adim": adim + 1, "tamamlandi": False, "l1": ort_l1}
    return {"adim": kademe.adim, "tamamlandi": True, "l1": ort_l1}


def onnx_aktar(G, yol: Path) -> None:
    import copy
    import inspect

    import torch
    m = copy.deepcopy(G).to("cpu").eval()
    gecici = yol.with_suffix(".tmp")
    # torch ≥ 2.9 varsayılan olarak onnxscript isteyen dynamo dışa aktarıcısını kullanır (ROCm ortamı);
    # klasik dışa aktarıcı her iki sürümde de aynı grafiği üretir.
    ek = {"dynamo": False} if "dynamo" in inspect.signature(torch.onnx.export).parameters else {}
    with torch.no_grad():
        torch.onnx.export(m, torch.zeros(1, 3, BOYUT, BOYUT), str(gecici), opset_version=17,
                          input_names=["girdi"], output_names=["cikti"], **ek)
    gecici.replace(yol)


# ===================================================================== ana akış
def calistir(ad: str, kademe_adi: str, ek_dosyalar: list[Path], devam: bool) -> Path:
    d = profiller.klasor("yuz", ad)
    meta = profiller.meta_oku(d)
    if devam:
        kademe_adi = meta.get("egitim", {}).get("kademe", kademe_adi)
    kademe = KADEMELER[kademe_adi]
    (d / "model").mkdir(exist_ok=True)
    veri = d / "egitim_verisi"
    if not devam:
        dosyalar = [Path(k["yol"]) for k in meta.get("kaynaklar", []) if k.get("yol") and Path(k["yol"]).exists()]
        dosyalar += ek_dosyalar
        if not dosyalar:
            raise RuntimeError("Eğitim için kaynak dosya bulunamadı; resim/video dosyalarını tekrar seç.")
        for eski in veri.glob("*.jpg"):
            eski.unlink()
        n = cift_uret(d, dosyalar, kademe.en_fazla_yuz, veri)
        bildir(asama="veri", ilerleme=1.0, mesaj=f"{n} eğitim çifti hazır")
        meta["egitim"] = {"kademe": kademe_adi, "durum": "egitiliyor", "cift": n,
                          "baslangic": datetime.now().isoformat(timespec="seconds")}
        profiller.meta_yaz(d, meta)
    sonuc = egit(veri, kademe, d / "model" / "iyilestirici.onnx", devam)
    meta = profiller.meta_oku(d)
    meta.setdefault("egitim", {}).update(durum="hazir" if sonuc["tamamlandi"] else "durduruldu",
                                         adim=sonuc["adim"], l1=round(sonuc["l1"], 4), kademe=kademe_adi,
                                         bitis=datetime.now().isoformat(timespec="seconds"))
    if sonuc["tamamlandi"]:
        meta["kademe"] = kademe_adi
    profiller.meta_yaz(d, meta)
    bildir(asama="bitti" if sonuc["tamamlandi"] else "durduruldu", ilerleme=1.0 if sonuc["tamamlandi"] else None,
           mesaj="Eğitim tamamlandı." if sonuc["tamamlandi"] else "Durduruldu.")
    return d


def main(argv=None):
    p = argparse.ArgumentParser(description="AlterLive — yüz profili eğitimi")
    p.add_argument("--ad", required=True)
    p.add_argument("--kademe", choices=list(KADEMELER), default="hizli")
    p.add_argument("--devam", action="store_true")
    p.add_argument("--adim", type=int, default=0, help="adım sayısını geçersiz kıl (test için)")
    p.add_argument("dosyalar", nargs="*")
    a = p.parse_args(argv)
    if a.adim:
        KADEMELER[a.kademe].adim = a.adim
    try:
        calistir(a.ad, a.kademe, [Path(f) for f in a.dosyalar], a.devam)
    except Exception as e:  # noqa: BLE001
        bildir(asama="hata", mesaj=f"{type(e).__name__}: {e}")
        raise


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
