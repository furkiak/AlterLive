"""Ses Profili eğitimi (Hızlı / Standart / Profesyonel kademeler).

Komut satırı (arayüz bunu ayrı süreçte çalıştırır, ilerlemeyi JSON satırlarıyla okur):
  python -m alterlive.egitim.ses_egitimi --ad "Profil" --kademe hizli --riza riza.json dosya1.wav dosya2.mp3 ...
  python -m alterlive.egitim.ses_egitimi --ad "Profil" --devam      # yarım kalan eğitimi sürdür

Aşamalar:
  1) veri: yüksek geçiren süzgeç, sessizlikten bölme, seviye normalizasyonu, 40k/16k örnekleme
  2) özellik: ContentVec (içerik) + RMVPE (perde)
  3) eğitim: RVC v2 temel ağırlıklarından (f0G40k/f0D40k) ince ayar — VITS kayıpları
  4) indeks: içerik vektörlerinden örnek seçimi (canlıda tınıyı hedefe yaklaştırır)
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr

from ..core import modeller, profiller

SES_UZANTI = {".wav", ".flac", ".ogg", ".mp3", ".m4a", ".aac", ".opus", ".wma",
              ".mp4", ".mov", ".mkv", ".webm", ".avi"}
SEGMENT_SN = 3.7
SEGMENT_ORTUSME = 0.3
SABIT_ORNEK16 = int(4.0 * 16000)     # özellik çıkarımında sabit şekil (DirectML için)


@dataclass
class Kademe:
    ad: str
    adim: int             # toplam eğitim adımı (üst sınır)
    toplu: int            # batch boyutu
    en_az_dk: float       # önerilen en az temiz konuşma süresi
    esik_db: float        # sessizlik eşiği
    en_kisa_sn: float     # bundan kısa parçalar atılır


KADEMELER = {
    "hizli": Kademe("Hızlı", 1500, 6, 3, -42, 0.6),
    "standart": Kademe("Standart", 5000, 8, 10, -42, 0.8),
    "profesyonel": Kademe("Profesyonel", 12000, 8, 30, -40, 1.0),
}


def bildir(**k):
    """Arayüzün okuduğu ilerleme satırı."""
    print(json.dumps(k, ensure_ascii=False), flush=True)


# ===================================================================== 1) veri hazırlama
def ses_oku(yol: Path) -> tuple[np.ndarray, int]:
    try:
        x, sr = sf.read(str(yol), dtype="float32", always_2d=True)
        return x.mean(1), sr
    except Exception:  # noqa: BLE001 — sıkıştırılmış/video biçimler için ffmpeg
        cikti = subprocess.run(["ffmpeg", "-v", "error", "-i", str(yol), "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                               capture_output=True, check=True).stdout
        return np.frombuffer(cikti, np.float32).copy(), 48000


def bolumle(x16: np.ndarray, esik_db: float, en_kisa_sn: float) -> list[tuple[int, int]]:
    """Sessizliklerden bölüp ≤ SEGMENT_SN parçalara ayırır (16 kHz örnek indeksleri)."""
    cer = 160
    n = len(x16) // cer
    rms = 20 * np.log10(np.sqrt(np.mean(x16[:n * cer].reshape(n, cer) ** 2, axis=1)) + 1e-9)
    tepe = np.percentile(rms, 95)
    sesli = rms > max(esik_db, tepe - 45)
    # kısa boşlukları (< 0.3 s) doldur
    bosluk = 0
    for i in range(n):
        if sesli[i]:
            if 0 < bosluk < 30:
                sesli[i - bosluk:i] = True
            bosluk = 0
        else:
            bosluk += 1
    parcalar = []
    i = 0
    while i < n:
        if not sesli[i]:
            i += 1
            continue
        j = i
        while j < n and sesli[j]:
            j += 1
        b, s = max(0, i - 5), min(n, j + 5)       # 50 ms pay
        uzun, ortus = int(SEGMENT_SN * 100), int(SEGMENT_ORTUSME * 100)
        k = b
        while k < s:
            son = min(k + uzun, s)
            if (son - k) / 100 >= en_kisa_sn:
                parcalar.append((k * cer, son * cer))
            if son == s:
                break
            k = son - ortus
        i = j
    return parcalar


def veri_hazirla(dosyalar: list[Path], kademe: Kademe, hedef: Path) -> dict:
    hedef.mkdir(parents=True, exist_ok=True)
    from scipy import signal          # arayüz açılışını ~3 sn yavaşlatıyordu: yalnızca eğitimde yüklenir
    yuksek_gecir = signal.butter(5, 48, btype="high", fs=16000, output="sos")
    yuksek_gecir40 = signal.butter(5, 48, btype="high", fs=40000, output="sos")
    sayac, toplam_sn = 0, 0.0
    for di, yol in enumerate(dosyalar):
        x, sr = ses_oku(yol)
        x16 = signal.sosfiltfilt(yuksek_gecir, soxr.resample(x, sr, 16000)).astype(np.float32)
        x40 = signal.sosfiltfilt(yuksek_gecir40, soxr.resample(x, sr, 40000)).astype(np.float32)
        for b, s in bolumle(x16, kademe.esik_db, kademe.en_kisa_sn):
            p16 = x16[b:s]
            p40 = x40[b * 40000 // 16000: s * 40000 // 16000]
            tepe = np.abs(p16).max()
            if tepe > 2.5 or tepe < 1e-3:       # kırpılmış/boş parça
                continue
            # seviye normalizasyonu (RVC ile aynı karışım: tepe 0.9'a yakın, dinamik kısmen korunur)
            p16 = p16 / tepe * 0.9 * 0.75 + p16 * 0.25
            p40 = p40 / np.abs(p40).max() * 0.9 * 0.75 + p40 * 0.25
            np.save(hedef / f"{sayac:05d}_16k.npy", p16.astype(np.float32))
            np.save(hedef / f"{sayac:05d}_40k.npy", p40.astype(np.float32))
            sayac += 1
            toplam_sn += len(p16) / 16000
        bildir(asama="veri", ilerleme=(di + 1) / len(dosyalar), mesaj=f"{yol.name}: toplam {toplam_sn / 60:.1f} dk konuşma")
    return {"parca": sayac, "sure_sn": toplam_sn}


# ===================================================================== 2) özellik çıkarma
def ozellik_cikar(klasor: Path, saglayici: str | None) -> dict:
    from ..ses.akis import IcerikModeli, SabitRmvpe
    icerik = IcerikModeli(SABIT_ORNEK16, saglayici)
    perde = SabitRmvpe(SABIT_ORNEK16, saglayici)
    dosyalar = sorted(klasor.glob("*_16k.npy"))
    tum_f0 = []
    for i, d in enumerate(dosyalar):
        x = np.load(d)
        n = len(x)
        dolgu = np.zeros(SABIT_ORNEK16, np.float32)
        dolgu[:min(n, SABIT_ORNEK16)] = x[:SABIT_ORNEK16]
        ic = icerik(dolgu)[: max(1, n // 320)]
        f0 = perde(dolgu)[: n // 160]
        np.save(d.with_name(d.name.replace("_16k", "_icerik")), ic.astype(np.float16))
        np.save(d.with_name(d.name.replace("_16k", "_f0")), f0.astype(np.float32))
        tum_f0.append(f0[f0 > 0])
        if i % 20 == 0 or i == len(dosyalar) - 1:
            bildir(asama="ozellik", ilerleme=(i + 1) / len(dosyalar), mesaj=f"{i + 1}/{len(dosyalar)} parça")
    sesli = np.concatenate(tum_f0) if tum_f0 else np.zeros(0)
    return {"f0_medyan": float(np.median(sesli)) if len(sesli) else 0.0,
            "f0_p5": float(np.percentile(sesli, 5)) if len(sesli) else 0.0,
            "f0_p95": float(np.percentile(sesli, 95)) if len(sesli) else 0.0}


# ===================================================================== 3) eğitim
def cihaz_sec():
    import torch
    if torch.cuda.is_available():                     # NVIDIA CUDA veya AMD ROCm
        return torch.device("cuda"), torch.cuda.get_device_name(0)
    try:
        import torch_directml
        if torch_directml.device_count():
            return torch_directml.device(), torch_directml.device_name(0) + " (DirectML)"
    except ImportError:
        pass
    return torch.device("cpu"), "CPU"


class StftKonv:
    """Evrişim tabanlı STFT (torch.stft karmaşık sayı desteği olmayan arka uçlarda da çalışır)."""

    def __init__(self, n_fft: int, hop: int, cihaz):
        import torch
        n = torch.arange(n_fft, dtype=torch.float64)
        k = torch.arange(n_fft // 2 + 1, dtype=torch.float64)[:, None]
        pencere = torch.hann_window(n_fft, periodic=True, dtype=torch.float64)
        aci = 2 * math.pi * k * n / n_fft
        self.agirlik = torch.cat([pencere * torch.cos(aci), -pencere * torch.sin(aci)]).float()[:, None, :].to(cihaz)
        self.n_fft, self.hop, self.yarim = n_fft, hop, n_fft // 2 + 1

    def __call__(self, y):
        import torch
        import torch.nn.functional as F
        y = F.pad(y, ((self.n_fft - self.hop) // 2, (self.n_fft - self.hop) // 2), mode="reflect")
        c = F.conv1d(y, self.agirlik, stride=self.hop)
        return torch.sqrt(c[:, :self.yarim] ** 2 + c[:, self.yarim:] ** 2 + 1e-6)


def egit(klasor: Path, kademe: Kademe, cikti_pth: Path, devam: bool = False) -> dict:
    import torch
    import torch.nn.functional as F
    from ..ses.model import YAPI_40K, CokluAyirtEdici, SesSentezleyici
    from ..ses.ozellik import f0_kaba, mel_filtre

    torch.manual_seed(1234)
    cihaz, cihaz_adi = cihaz_sec()
    bildir(asama="egitim", ilerleme=0, mesaj=f"Cihaz: {cihaz_adi}")
    if getattr(torch.version, "hip", None):
        bildir(asama="egitim", ilerleme=0, mesaj="ROCm ilk eğitimde GPU çekirdeklerini derler (10–15 dk sürebilir); "
                                                 "sonuç önbelleğe yazılır, sonraki eğitimlerde tekrarlanmaz.")
    y = YAPI_40K
    hop, seg = y["hop"], y["segment_cerceve"]

    # --- veri belleğe
    parcalar = []
    for d in sorted(klasor.glob("*_40k.npy")):
        on = d.name[:5]
        ses = np.load(d)
        ic = np.load(klasor / f"{on}_icerik.npy").astype(np.float32)
        f0 = np.load(klasor / f"{on}_f0.npy")
        T = min(len(ic) * 2, len(f0), len(ses) // hop)
        if T < seg + 2:
            continue
        parcalar.append((np.repeat(ic, 2, axis=0)[:T], f0[:T], f0_kaba(f0[:T].copy()), ses[:T * hop]))
    if not parcalar:
        raise RuntimeError("Eğitim için yeterli konuşma parçası bulunamadı.")

    G = SesSentezleyici().to(cihaz)
    D = CokluAyirtEdici().to(cihaz)
    ckpt_yolu = cikti_pth.parent / "egitim_durumu.pth"
    oG = torch.optim.AdamW(G.parameters(), 1e-4, betas=(0.8, 0.99), eps=1e-9)
    oD = torch.optim.AdamW(D.parameters(), 1e-4, betas=(0.8, 0.99), eps=1e-9)
    adim0 = 0
    if devam and ckpt_yolu.exists():
        ck = torch.load(str(ckpt_yolu), map_location="cpu", weights_only=True)
        G.load_state_dict({k: v.float() for k, v in ck["G"].items()})
        D.load_state_dict({k: v.float() for k, v in ck["D"].items()})
        if "oG" in ck:   # tamamlanmış eğitimlerde optimizasyon durumu saklanmaz (disk tasarrufu)
            oG.load_state_dict(ck["oG"])
            oD.load_state_dict(ck["oD"])
        adim0 = int(ck["adim"])
        if adim0 >= kademe.adim:          # tamamlanmış profil "daha fazla eğit": kademe kadar daha
            kademe.adim = adim0 + kademe.adim
    else:
        G.load_state_dict(torch.load(str(modeller.yol("f0G40k.pth")), map_location="cpu", weights_only=True)["model"])
        D.load_state_dict(torch.load(str(modeller.yol("f0D40k.pth")), map_location="cpu", weights_only=True)["model"])
    G.train()
    D.train()
    stft = StftKonv(y["n_fft"], hop, cihaz)
    mel_w = torch.from_numpy(mel_filtre(y["ornek_hizi"], y["n_fft"], y["n_mel"], 0.0, y["ornek_hizi"] / 2)).to(cihaz)

    def log_mel(spek):
        return torch.log(torch.clamp(torch.matmul(mel_w, spek), min=1e-5))

    # Karışık hassasiyet (yalnızca CUDA/ROCm): ileri geçişler fp16, kayıplar fp32. RX 9070 XT'de fp16 matris çarpımı
    # fp32'nin ~7 katı hızlı. DirectML'de autocast desteklenmediği için kapalı.
    amp = getattr(cihaz, "type", "") == "cuda"
    olcek = torch.amp.GradScaler("cuda", enabled=amp)

    def oto():
        return torch.autocast("cuda", dtype=torch.float16, enabled=amp)

    rng = np.random.default_rng(adim0)
    en_uzun = 400                                 # 4 s
    adim_sayisi = kademe.adim
    t_bas = time.time()
    kayip_g = kayip_mel = 0.0
    for adim in range(adim0, adim_sayisi):
        # --- toplu veri
        secim = rng.choice(len(parcalar), size=min(kademe.toplu, len(parcalar)), replace=len(parcalar) < kademe.toplu)
        topl = []
        for i in secim:
            ic, f0, kaba, ses = parcalar[i]
            T = len(f0)
            if T > en_uzun:
                b = int(rng.integers(0, T - en_uzun))
                ic, f0, kaba, ses = ic[b:b + en_uzun], f0[b:b + en_uzun], kaba[b:b + en_uzun], ses[b * hop:(b + en_uzun) * hop]
            topl.append((ic, f0, kaba, ses))
        # Her adımda aynı şekil: kısa parçalar en_uzun'a sıfırla doldurulur (uzunluk maskesi dolguyu dışarıda
        # bırakır). Değişken şekil ROCm/MIOpen'da her yeni boyut için çekirdek arama/derleme demektir.
        Tm = en_uzun
        B = len(topl)
        ic_t = np.zeros((B, Tm, 768), np.float32)
        f0_t = np.zeros((B, Tm), np.float32)
        kaba_t = np.ones((B, Tm), np.int64)
        ses_t = np.zeros((B, 1, Tm * hop), np.float32)
        uz = np.zeros(B, np.int64)
        for j, (ic, f0, kaba, ses) in enumerate(topl):
            n = len(f0)
            ic_t[j, :n], f0_t[j, :n], kaba_t[j, :n], ses_t[j, 0, :n * hop], uz[j] = ic, f0, kaba, ses, n
        ic_t, f0_t, kaba_t, ses_t, uz_t = (torch.from_numpy(a).to(cihaz) for a in (ic_t, f0_t, kaba_t, ses_t, uz))
        konusmaci = torch.zeros(B, dtype=torch.long, device=cihaz)
        spek = stft(ses_t)[:, :, :Tm]

        # --- üretici ileri
        with oto():
            y_hat, bas, x_maske, z_maske, (z, z_p, m_p, logs_p, m_q, logs_q) = G(ic_t, uz_t, kaba_t, f0_t, spek, uz_t,
                                                                                konusmaci)
        y_hat = y_hat.float()
        idx = (bas[:, None] * hop + torch.arange(seg * hop, device=cihaz)[None]).unsqueeze(1)
        y_gercek = torch.gather(ses_t, 2, idx)

        # --- ayırt edici adımı
        with oto():
            r, s, _, _ = D(y_gercek, y_hat.detach())
        kd = sum(torch.mean((1 - a.float()) ** 2) + torch.mean(b.float() ** 2) for a, b in zip(r, s))
        oD.zero_grad()
        olcek.scale(kd).backward()
        olcek.unscale_(oD)
        torch.nn.utils.clip_grad_norm_(D.parameters(), 1000)
        olcek.step(oD)

        # --- üretici adımı (kayıplar fp32)
        with oto():
            r, s, fr, fs = D(y_gercek, y_hat)
        k_mel = F.l1_loss(log_mel(stft(y_gercek)), log_mel(stft(y_hat))) * 45
        z_p, m_p, logs_p, logs_q = z_p.float(), m_p.float(), logs_p.float(), logs_q.float()
        kl = logs_p - logs_q - 0.5 + 0.5 * ((z_p - m_p) ** 2) * torch.exp(-2.0 * logs_p)
        k_kl = torch.sum(kl * z_maske) / torch.sum(z_maske)
        k_fm = 2 * sum(torch.mean(torch.abs(a.detach().float() - b.float())) for fa, fb in zip(fr, fs)
                       for a, b in zip(fa, fb))
        k_adv = sum(torch.mean((1 - b.float()) ** 2) for b in s)
        kg = k_adv + k_fm + k_mel + k_kl
        oG.zero_grad()
        olcek.scale(kg).backward()
        olcek.unscale_(oG)
        torch.nn.utils.clip_grad_norm_(G.parameters(), 1000)
        olcek.step(oG)
        olcek.update()

        kayip_g = 0.98 * kayip_g + 0.02 * float(kg.item()) if adim > adim0 else float(kg.item())
        kayip_mel = 0.98 * kayip_mel + 0.02 * float(k_mel.item()) if adim > adim0 else float(k_mel.item())
        if adim % 10 == 0 or adim == adim_sayisi - 1:
            gecen = time.time() - t_bas
            hiz = (adim - adim0 + 1) / max(gecen, 1e-6)
            bildir(asama="egitim", ilerleme=(adim + 1) / adim_sayisi, adim=adim + 1, toplam=adim_sayisi,
                   kayip=round(kayip_g, 3), mel=round(kayip_mel, 3), kalan_dk=round((adim_sayisi - adim - 1) / hiz / 60, 1),
                   mesaj=f"adım {adim + 1}/{adim_sayisi} · mel kaybı {kayip_mel:.2f} · {hiz:.2f} adım/s")
        if (adim + 1) % 500 == 0 or adim == adim_sayisi - 1:
            torch.save({"G": G.state_dict(), "D": D.state_dict(), "oG": oG.state_dict(), "oD": oD.state_dict(),
                        "adim": adim + 1}, str(ckpt_yolu))
            cikarim_kaydet(G, cikti_pth)
        if (cikti_pth.parent / "DURDUR").exists():
            (cikti_pth.parent / "DURDUR").unlink()
            torch.save({"G": G.state_dict(), "D": D.state_dict(), "oG": oG.state_dict(), "oD": oD.state_dict(),
                        "adim": adim + 1}, str(ckpt_yolu))
            cikarim_kaydet(G, cikti_pth)
            bildir(asama="durduruldu", ilerleme=(adim + 1) / adim_sayisi, mesaj="Eğitim durduruldu; 'Devam et' ile sürdürülebilir.")
            return {"adim": adim + 1, "tamamlandi": False, "mel": kayip_mel}
    # tamamlandı: optimizasyon durumunu at, ağırlıkları yarım duyarlıkta tut (~1.9 GB → ~0.25 GB)
    torch.save({"G": {k: v.detach().cpu().half() for k, v in G.state_dict().items()},
                "D": {k: v.detach().cpu().half() for k, v in D.state_dict().items()},
                "adim": adim_sayisi}, str(ckpt_yolu))
    return {"adim": adim_sayisi, "tamamlandi": True, "mel": kayip_mel}


def cikarim_kaydet(G, yol: Path) -> None:
    """Sadece çıkarımda gereken ağırlıklar (sonsal kodlayıcı hariç), yarım duyarlıkta (~55 MB)."""
    import torch
    sd = {k: v.detach().to("cpu").half() for k, v in G.state_dict().items() if not k.startswith("enc_q.")}
    gecici = yol.with_suffix(".tmp")
    torch.save({"model": sd, "yapi": {}}, str(gecici))
    gecici.replace(yol)


# ===================================================================== 4) indeks
def indeks_olustur(klasor: Path, hedef: Path, en_fazla: int = 20000) -> int:
    vek = [np.load(d).astype(np.float32) for d in sorted(klasor.glob("*_icerik.npy"))]
    v = np.concatenate(vek) if vek else np.zeros((0, 768), np.float32)
    if len(v) > en_fazla:
        from sklearn.cluster import MiniBatchKMeans
        # Uzun kayıtlarda (Profesyonel: 30+ dk → 100 bin+ vektör) k-means++ başlangıcı CPU'da onlarca dakika
        # sürüyor: en fazla 4 × küme sayısı kadar rastgele örnek + rastgele başlangıç yeterli (~1 dk).
        rng = np.random.default_rng(0)
        if len(v) > 4 * en_fazla:
            v = v[rng.choice(len(v), 4 * en_fazla, replace=False)]
        v = MiniBatchKMeans(en_fazla, init="random", batch_size=8192, n_init=1, max_iter=20,
                            random_state=0).fit(v).cluster_centers_.astype(np.float32)
    np.save(hedef, v.astype(np.float16))
    return len(v)


# ===================================================================== ana akış
def calistir(ad: str, kademe_adi: str, dosyalar: list[Path], riza: profiller.RizaKaydi | None,
             saglayici: str | None = None, devam: bool = False) -> Path:
    d = profiller.klasor("ses", ad)
    veri = d / "egitim_verisi"
    if devam:
        meta = profiller.meta_oku(d)
        kademe_adi = meta["kademe"]
    else:
        if riza is None or not riza.gecerli_mi():
            raise ValueError("Rıza ve Sorumluluk Sözleşmesi beyanı olmadan eğitim başlatılamaz.")
        meta = {"tur": "ses", "ad": ad, "kademe": kademe_adi, "durum": "hazirlaniyor",
                "olusturma": datetime.now().isoformat(timespec="seconds"), "model": "model.pth",
                "konusmaci": 0, "riza": asdict(riza),
                "kaynaklar": [{"dosya": f.name, "sha256": profiller.dosya_ozeti(f)} for f in dosyalar]}
        profiller.meta_yaz(d, meta)
    kademe = KADEMELER[kademe_adi]

    if not devam:
        bilgi = veri_hazirla(dosyalar, kademe, veri)
        meta.update(veri_sure_dk=round(bilgi["sure_sn"] / 60, 2), parca=bilgi["parca"])
        if bilgi["sure_sn"] / 60 < kademe.en_az_dk:
            bildir(asama="uyari", mesaj=f"{kademe.ad} kademe için en az {kademe.en_az_dk:g} dk temiz konuşma önerilir; "
                                         f"bulunan {bilgi['sure_sn'] / 60:.1f} dk. Sonuç zayıf olabilir.")
        meta.update(ozellik_cikar(veri, saglayici))
        meta["durum"] = "egitiliyor"
        profiller.meta_yaz(d, meta)
    if not (d / "index.npy").exists() and any(veri.glob("*_icerik.npy")):   # devamda da: yarıda kalmışsa
        bildir(asama="indeks", ilerleme=0, mesaj="indeks oluşturuluyor")
        meta["index"] = "index.npy"
        meta["index_boyut"] = indeks_olustur(veri, d / "index.npy")
        profiller.meta_yaz(d, meta)

    sonuc = egit(veri, kademe, d / "model.pth", devam=devam)
    meta = profiller.meta_oku(d)
    meta.update(adim=sonuc["adim"], son_mel_kaybi=round(sonuc["mel"], 3),
                durum="hazir" if sonuc["tamamlandi"] else "durduruldu",
                egitim_bitis=datetime.now().isoformat(timespec="seconds"))
    profiller.meta_yaz(d, meta)
    bildir(asama="bitti" if sonuc["tamamlandi"] else "durduruldu", ilerleme=1.0 if sonuc["tamamlandi"] else None,
           mesaj="Eğitim tamamlandı." if sonuc["tamamlandi"] else "Durduruldu.")
    return d


def main(argv=None):
    p = argparse.ArgumentParser(description="AlterLive — ses profili eğitimi")
    p.add_argument("--ad", required=True)
    p.add_argument("--kademe", choices=list(KADEMELER), default="hizli")
    p.add_argument("--riza", help="RizaKaydi JSON dosyası")
    p.add_argument("--saglayici", default=None, help="özellik çıkarımı için: directml|cuda|cpu")
    p.add_argument("--devam", action="store_true")
    p.add_argument("--adim", type=int, default=0, help="kademe adım sayısını geçersiz kıl (test için)")
    p.add_argument("dosyalar", nargs="*")
    a = p.parse_args(argv)
    if a.adim:
        KADEMELER[a.kademe].adim = a.adim
    riza = None
    if a.riza:
        riza = profiller.RizaKaydi(**json.loads(Path(a.riza).read_text(encoding="utf-8")))
    try:
        calistir(a.ad, a.kademe, [Path(f) for f in a.dosyalar], riza, a.saglayici, a.devam)
    except Exception as e:  # noqa: BLE001
        bildir(asama="hata", mesaj=f"{type(e).__name__}: {e}")
        raise


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
