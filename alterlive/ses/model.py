"""Ses dönüştürme üretici/ayırt edici ağları (PyTorch) — eğitim ve ONNX dışa aktarma için.

Mimari, VITS tabanlı "geri getirme destekli ses dönüştürme" (RVC v2) yaklaşımıdır:
  içerik (ContentVec 768) + perde → metin kodlayıcı → akış (flow) → NSF-HiFiGAN üretici.
Katman adları RVC v2 temel ağırlıklarıyla (f0G40k / f0D40k, MIT) birebir uyumludur, böylece
ince ayar sıfırdan değil, bu temel ağırlıklardan başlar (az veriyle hızlı eğitim).
"""
from __future__ import annotations

import math

import torch
import torch.nn.functional as F
from torch import nn
from torch.nn.utils import weight_norm

EGIM = 0.1  # leaky ReLU eğimi

# 40 kHz yapılandırması (temel ağırlıklarla aynı olmalı)
YAPI_40K = dict(
    ornek_hizi=40000, n_fft=2048, hop=400, pencere=2048, n_mel=125,
    ara_kanal=192, gizli_kanal=192, filtre_kanal=768, n_bas=2, n_katman=6, cekirdek=3,
    resblock_cekirdek=[3, 7, 11], resblock_genisleme=[[1, 3, 5]] * 3,
    yukselt_oran=[10, 10, 2, 2], yukselt_kanal=512, yukselt_cekirdek=[16, 16, 4, 4],
    konusmaci_sayisi=109, kosul_kanal=256, segment_cerceve=32,
)


def dolgu(cekirdek: int, genisleme: int = 1) -> int:
    return (cekirdek * genisleme - genisleme) // 2


def sifir_dolgu(x: torch.Tensor, sol: int, sag: int) -> torch.Tensor:
    """Son eksende sıfır dolgu (F.pad yerine): DirectML'de ConstantPadNd geri yayılımı hatalı çalışıyor."""
    parcalar = []
    if sol:
        parcalar.append(x.new_zeros(*x.shape[:-1], sol))
    parcalar.append(x)
    if sag:
        parcalar.append(x.new_zeros(*x.shape[:-1], sag))
    return torch.cat(parcalar, dim=-1) if len(parcalar) > 1 else x


def dizi_maskesi(uzunluk: torch.Tensor, en_uzun: int) -> torch.Tensor:
    return torch.arange(en_uzun, device=uzunluk.device)[None, :] < uzunluk[:, None]


def agirlik_baslat(m: nn.Module, ort: float = 0.0, std: float = 0.01) -> None:
    if "Conv" in m.__class__.__name__:
        m.weight.data.normal_(ort, std)


# ------------------------------------------------------------------ temel bloklar
class KanalNorm(nn.Module):
    """Kanal ekseninde LayerNorm ([B, C, T] girdi)."""

    def __init__(self, kanal: int, eps: float = 1e-5):
        super().__init__()
        self.kanal, self.eps = kanal, eps
        self.gamma = nn.Parameter(torch.ones(kanal))
        self.beta = nn.Parameter(torch.zeros(kanal))

    def forward(self, x):
        x = F.layer_norm(x.transpose(1, -1), (self.kanal,), self.gamma, self.beta, self.eps)
        return x.transpose(1, -1)


class GoreceliDikkat(nn.Module):
    """Göreli konum gömmeli çok başlı öz-dikkat (pencere = 10)."""

    def __init__(self, kanal: int, cikis: int, n_bas: int, pencere: int = 10):
        super().__init__()
        self.n_bas, self.pencere = n_bas, pencere
        self.k_kanal = kanal // n_bas
        self.conv_q = nn.Conv1d(kanal, kanal, 1)
        self.conv_k = nn.Conv1d(kanal, kanal, 1)
        self.conv_v = nn.Conv1d(kanal, kanal, 1)
        self.conv_o = nn.Conv1d(kanal, cikis, 1)
        std = self.k_kanal ** -0.5
        self.emb_rel_k = nn.Parameter(torch.randn(1, pencere * 2 + 1, self.k_kanal) * std)
        self.emb_rel_v = nn.Parameter(torch.randn(1, pencere * 2 + 1, self.k_kanal) * std)
        for c in (self.conv_q, self.conv_k, self.conv_v):
            nn.init.xavier_uniform_(c.weight)

    def _goreli_gomme(self, gomme, uzunluk: int):
        p = self.pencere
        dolgu_u = max(uzunluk - (p + 1), 0)
        bas = max((p + 1) - uzunluk, 0)
        if dolgu_u > 0:
            # F.pad yerine cat: DirectML'de parametre üzerindeki pad'in geri yayılımı hatalı
            sifir = gomme.new_zeros(gomme.size(0), dolgu_u, gomme.size(2))
            gomme = torch.cat([sifir, gomme, sifir], dim=1)
        return gomme[:, bas:bas + 2 * uzunluk - 1].contiguous()

    # Not: .contiguous() çağrıları DirectML'de geri yayılımdaki görünüm (view) hatalarını önler.
    @staticmethod
    def _goreliden_mutlaga(x):
        b, h, n, _ = x.size()
        x = sifir_dolgu(x, 0, 1).contiguous().view(b, h, n * 2 * n)
        x = sifir_dolgu(x, 0, n - 1)
        return x.view(b, h, n + 1, 2 * n - 1)[:, :, :n, n - 1:].contiguous()

    @staticmethod
    def _mutlaktan_goreliye(x):
        b, h, n, _ = x.size()
        x = sifir_dolgu(x, 0, n - 1).contiguous().view(b, h, n * n + n * (n - 1))
        x = sifir_dolgu(x, n, 0)
        return x.view(b, h, n, 2 * n)[:, :, :, 1:].contiguous()

    def forward(self, x, maske):
        q, k, v = self.conv_q(x), self.conv_k(x), self.conv_v(x)
        b, d, t = k.size()
        q = q.view(b, self.n_bas, self.k_kanal, t).transpose(2, 3) / math.sqrt(self.k_kanal)
        k = k.view(b, self.n_bas, self.k_kanal, t).transpose(2, 3)
        v = v.view(b, self.n_bas, self.k_kanal, t).transpose(2, 3)
        skor = q @ k.transpose(-2, -1)
        rel_k = self._goreli_gomme(self.emb_rel_k, t)
        skor = skor + self._goreliden_mutlaga(q @ rel_k.unsqueeze(0).transpose(-2, -1))
        skor = skor.masked_fill(maske == 0, -1e4)
        p = F.softmax(skor, dim=-1)
        y = p @ v
        rel_v = self._goreli_gomme(self.emb_rel_v, t)
        y = y + self._mutlaktan_goreliye(p) @ rel_v.unsqueeze(0)
        return self.conv_o(y.transpose(2, 3).contiguous().view(b, d, t))


class FFN(nn.Module):
    def __init__(self, kanal: int, filtre: int, cekirdek: int):
        super().__init__()
        self.conv_1 = nn.Conv1d(kanal, filtre, cekirdek)
        self.conv_2 = nn.Conv1d(filtre, kanal, cekirdek)
        self.d = ((cekirdek - 1) // 2, cekirdek // 2)

    def forward(self, x, maske):
        x = torch.relu(self.conv_1(sifir_dolgu(x * maske, *self.d)))
        return self.conv_2(sifir_dolgu(x * maske, *self.d)) * maske


class DikkatKodlayici(nn.Module):
    def __init__(self, kanal, filtre, n_bas, n_katman, cekirdek):
        super().__init__()
        self.attn_layers = nn.ModuleList(GoreceliDikkat(kanal, kanal, n_bas) for _ in range(n_katman))
        self.norm_layers_1 = nn.ModuleList(KanalNorm(kanal) for _ in range(n_katman))
        self.ffn_layers = nn.ModuleList(FFN(kanal, filtre, cekirdek) for _ in range(n_katman))
        self.norm_layers_2 = nn.ModuleList(KanalNorm(kanal) for _ in range(n_katman))

    def forward(self, x, maske):
        dikkat_maske = maske.unsqueeze(2) * maske.unsqueeze(-1)
        x = x * maske
        for a, n1, f, n2 in zip(self.attn_layers, self.norm_layers_1, self.ffn_layers, self.norm_layers_2):
            x = n1(x + a(x, dikkat_maske))
            x = n2(x + f(x, maske))
        return x * maske


class WN(nn.Module):
    """Koşullu WaveNet yığını (geçitli genişletilmiş evrişimler)."""

    def __init__(self, gizli: int, cekirdek: int, genisleme_orani: int, n_katman: int, kosul: int = 0):
        super().__init__()
        self.gizli, self.n_katman = gizli, n_katman
        self.in_layers = nn.ModuleList()
        self.res_skip_layers = nn.ModuleList()
        if kosul:
            self.cond_layer = weight_norm(nn.Conv1d(kosul, 2 * gizli * n_katman, 1), name="weight")
        for i in range(n_katman):
            g = genisleme_orani ** i
            self.in_layers.append(weight_norm(nn.Conv1d(gizli, 2 * gizli, cekirdek, dilation=g,
                                                        padding=(cekirdek * g - g) // 2), name="weight"))
            cikis = 2 * gizli if i < n_katman - 1 else gizli
            self.res_skip_layers.append(weight_norm(nn.Conv1d(gizli, cikis, 1), name="weight"))

    def forward(self, x, maske, g=None):
        cikti = torch.zeros_like(x)
        if g is not None:
            g = self.cond_layer(g)
        h = self.gizli
        for i in range(self.n_katman):
            x_in = self.in_layers[i](x)
            if g is not None:
                x_in = x_in + g[:, i * 2 * h:(i + 1) * 2 * h, :]
            akt = torch.tanh(x_in[:, :h]) * torch.sigmoid(x_in[:, h:])
            rs = self.res_skip_layers[i](akt)
            if i < self.n_katman - 1:
                x = (x + rs[:, :h]) * maske
                cikti = cikti + rs[:, h:]
            else:
                cikti = cikti + rs
        return cikti * maske

    def agirlik_normu_kaldir(self):
        if hasattr(self, "cond_layer"):
            torch.nn.utils.remove_weight_norm(self.cond_layer)
        for l in list(self.in_layers) + list(self.res_skip_layers):
            torch.nn.utils.remove_weight_norm(l)


# ------------------------------------------------------------------ kodlayıcılar ve akış
class IcerikKodlayici(nn.Module):
    """ContentVec (768) + perde → önsel dağılım (m, log σ)."""

    def __init__(self, cikis, gizli, filtre, n_bas, n_katman, cekirdek, girdi=768):
        super().__init__()
        self.cikis, self.gizli = cikis, gizli
        self.emb_phone = nn.Linear(girdi, gizli)
        self.emb_pitch = nn.Embedding(256, gizli)
        self.encoder = DikkatKodlayici(gizli, filtre, n_bas, n_katman, cekirdek)
        self.proj = nn.Conv1d(gizli, cikis * 2, 1)

    def forward(self, icerik, perde, uzunluk):
        x = (self.emb_phone(icerik) + self.emb_pitch(perde)) * math.sqrt(self.gizli)
        x = F.leaky_relu(x, 0.1).transpose(1, -1)
        maske = dizi_maskesi(uzunluk, x.size(2)).unsqueeze(1).to(x.dtype)
        x = self.encoder(x * maske, maske)
        m, logs = torch.split(self.proj(x) * maske, self.cikis, dim=1)
        return m, logs, maske


class SonsalKodlayici(nn.Module):
    """Doğrusal spektrogram → gizil z (yalnızca eğitimde)."""

    def __init__(self, girdi, cikis, gizli, cekirdek, genisleme, n_katman, kosul):
        super().__init__()
        self.cikis = cikis
        self.pre = nn.Conv1d(girdi, gizli, 1)
        self.enc = WN(gizli, cekirdek, genisleme, n_katman, kosul)
        self.proj = nn.Conv1d(gizli, cikis * 2, 1)

    def forward(self, x, uzunluk, g):
        maske = dizi_maskesi(uzunluk, x.size(2)).unsqueeze(1).to(x.dtype)
        x = self.enc(self.pre(x) * maske, maske, g)
        m, logs = torch.split(self.proj(x) * maske, self.cikis, dim=1)
        z = (m + torch.randn_like(m) * torch.exp(logs)) * maske
        return z, m, logs, maske


class ArtikBaglantiKatmani(nn.Module):
    def __init__(self, kanal, gizli, cekirdek, genisleme, n_katman, kosul):
        super().__init__()
        self.yarim = kanal // 2
        self.pre = nn.Conv1d(self.yarim, gizli, 1)
        self.enc = WN(gizli, cekirdek, genisleme, n_katman, kosul)
        self.post = nn.Conv1d(gizli, self.yarim, 1)
        self.post.weight.data.zero_()
        self.post.bias.data.zero_()

    def forward(self, x, maske, g=None, ters=False):
        x0, x1 = torch.split(x, [self.yarim, self.yarim], 1)
        m = self.post(self.enc(self.pre(x0) * maske, maske, g)) * maske
        x1 = (x1 - m) * maske if ters else m + x1 * maske
        return torch.cat([x0, x1], 1)


class Cevir(nn.Module):
    def forward(self, x, *a, **k):
        return torch.flip(x, [1])


class AkisBlogu(nn.Module):
    def __init__(self, kanal, gizli, cekirdek, genisleme, n_katman, n_akis=4, kosul=0):
        super().__init__()
        self.flows = nn.ModuleList()
        for _ in range(n_akis):
            self.flows.append(ArtikBaglantiKatmani(kanal, gizli, cekirdek, genisleme, n_katman, kosul))
            self.flows.append(Cevir())

    def forward(self, x, maske, g=None, ters=False):
        for f in (reversed(self.flows) if ters else self.flows):
            x = f(x, maske, g=g, ters=ters) if isinstance(f, ArtikBaglantiKatmani) else f(x)
        return x


# ------------------------------------------------------------------ NSF-HiFiGAN üretici
class SinusKaynak(nn.Module):
    """F0'dan harmonik kaynak sinyali üretir (nöral kaynak-filtre modeli)."""

    def __init__(self, ornek_hizi: int, genlik: float = 0.1, gurultu: float = 0.003):
        super().__init__()
        self.sr, self.genlik, self.gurultu = ornek_hizi, genlik, gurultu
        self.l_linear = nn.Linear(1, 1)

    def forward(self, f0, upp: int):
        # f0: [B, T] (Hz). Faz önce çerçeve düzeyinde biriktirilir → uzun dizilerde hassasiyet kaybı yok.
        rad = f0 / self.sr
        artis = rad * upp
        bas = torch.remainder(torch.cumsum(artis, 1) - artis, 1.0)
        k = torch.arange(1, upp + 1, device=f0.device, dtype=f0.dtype)
        faz = bas.unsqueeze(-1) + rad.unsqueeze(-1) * k
        sinus = torch.sin(2 * math.pi * faz).flatten(1) * self.genlik
        uv = (f0 > 0).to(f0.dtype).repeat_interleave(upp, dim=1)
        gurultu_genlik = uv * self.gurultu + (1 - uv) * self.genlik / 3
        sinus = sinus * uv + gurultu_genlik * torch.randn_like(sinus)
        return torch.tanh(self.l_linear(sinus.unsqueeze(-1))).transpose(1, 2)   # [B, 1, T*upp]


class ResBlock(nn.Module):
    def __init__(self, kanal, cekirdek=3, genisleme=(1, 3, 5)):
        super().__init__()
        self.convs1 = nn.ModuleList(weight_norm(nn.Conv1d(kanal, kanal, cekirdek, 1, dilation=d, padding=dolgu(cekirdek, d)))
                                    for d in genisleme)
        self.convs2 = nn.ModuleList(weight_norm(nn.Conv1d(kanal, kanal, cekirdek, 1, dilation=1, padding=dolgu(cekirdek, 1)))
                                    for _ in genisleme)
        self.convs1.apply(agirlik_baslat)
        self.convs2.apply(agirlik_baslat)

    def forward(self, x):
        for c1, c2 in zip(self.convs1, self.convs2):
            x = x + c2(F.leaky_relu(c1(F.leaky_relu(x, EGIM)), EGIM))
        return x

    def agirlik_normu_kaldir(self):
        for l in list(self.convs1) + list(self.convs2):
            torch.nn.utils.remove_weight_norm(l)


class NSFUretici(nn.Module):
    def __init__(self, girdi, resblock_cekirdek, resblock_genisleme, yukselt_oran, yukselt_kanal,
                 yukselt_cekirdek, kosul, ornek_hizi):
        super().__init__()
        self.n_cekirdek = len(resblock_cekirdek)
        self.upp = math.prod(yukselt_oran)
        self.m_source = SinusKaynak(ornek_hizi)
        self.conv_pre = nn.Conv1d(girdi, yukselt_kanal, 7, 1, padding=3)
        self.ups = nn.ModuleList()
        self.noise_convs = nn.ModuleList()
        for i, (u, k) in enumerate(zip(yukselt_oran, yukselt_cekirdek)):
            c = yukselt_kanal // (2 ** (i + 1))
            self.ups.append(weight_norm(nn.ConvTranspose1d(yukselt_kanal // (2 ** i), c, k, u, padding=(k - u) // 2)))
            if i + 1 < len(yukselt_oran):
                s = math.prod(yukselt_oran[i + 1:])
                self.noise_convs.append(nn.Conv1d(1, c, kernel_size=s * 2, stride=s, padding=s // 2))
            else:
                self.noise_convs.append(nn.Conv1d(1, c, kernel_size=1))
        self.resblocks = nn.ModuleList()
        for i in range(len(self.ups)):
            c = yukselt_kanal // (2 ** (i + 1))
            for k, d in zip(resblock_cekirdek, resblock_genisleme):
                self.resblocks.append(ResBlock(c, k, d))
        self.conv_post = nn.Conv1d(c, 1, 7, 1, padding=3, bias=False)
        self.ups.apply(agirlik_baslat)
        self.cond = nn.Conv1d(kosul, yukselt_kanal, 1)

    def forward(self, x, f0, g):
        kaynak = self.m_source(f0, self.upp)
        x = self.conv_pre(x) + self.cond(g)
        for i, (up, nc) in enumerate(zip(self.ups, self.noise_convs)):
            x = up(F.leaky_relu(x, EGIM)) + nc(kaynak)
            xs = sum(self.resblocks[i * self.n_cekirdek + j](x) for j in range(self.n_cekirdek))
            x = xs / self.n_cekirdek
        return torch.tanh(self.conv_post(F.leaky_relu(x)))

    def agirlik_normu_kaldir(self):
        for l in self.ups:
            torch.nn.utils.remove_weight_norm(l)
        for r in self.resblocks:
            r.agirlik_normu_kaldir()


# ------------------------------------------------------------------ tam sentezleyici
class SesSentezleyici(nn.Module):
    def __init__(self, yapi: dict = YAPI_40K):
        super().__init__()
        y = yapi
        self.yapi = dict(yapi)
        self.segment = y["segment_cerceve"]
        self.enc_p = IcerikKodlayici(y["ara_kanal"], y["gizli_kanal"], y["filtre_kanal"], y["n_bas"], y["n_katman"], y["cekirdek"])
        self.dec = NSFUretici(y["ara_kanal"], y["resblock_cekirdek"], y["resblock_genisleme"], y["yukselt_oran"],
                              y["yukselt_kanal"], y["yukselt_cekirdek"], y["kosul_kanal"], y["ornek_hizi"])
        self.enc_q = SonsalKodlayici(y["n_fft"] // 2 + 1, y["ara_kanal"], y["gizli_kanal"], 5, 1, 16, y["kosul_kanal"])
        self.flow = AkisBlogu(y["ara_kanal"], y["gizli_kanal"], 5, 1, 3, kosul=y["kosul_kanal"])
        self.emb_g = nn.Embedding(y["konusmaci_sayisi"], y["kosul_kanal"])

    def forward(self, icerik, icerik_uzunluk, perde, perde_f, spek, spek_uzunluk, konusmaci):
        """Eğitim ileri geçişi: rastgele bir segmenti üretir."""
        g = self.emb_g(konusmaci).unsqueeze(-1)
        m_p, logs_p, x_maske = self.enc_p(icerik, perde, icerik_uzunluk)
        z, m_q, logs_q, y_maske = self.enc_q(spek, spek_uzunluk, g)
        z_p = self.flow(z, y_maske, g)
        ust = (spek_uzunluk - self.segment + 1).clamp(min=1)
        bas = (torch.rand(z.size(0), device=z.device) * ust).long()
        idx = bas[:, None] + torch.arange(self.segment, device=z.device)[None]
        z_dilim = torch.gather(z, 2, idx[:, None, :].expand(-1, z.size(1), -1))
        f0_dilim = torch.gather(perde_f, 1, idx)
        ses = self.dec(z_dilim, f0_dilim, g)
        return ses, bas, x_maske, y_maske, (z, z_p, m_p, logs_p, m_q, logs_q)

    @torch.no_grad()
    def cikar(self, icerik, icerik_uzunluk, perde, perde_f, konusmaci, rnd, atla: int = 0):
        """Çıkarım: `atla` çerceveden sonrasını ses olarak üretir (akışta sadece kuyruk çözülür)."""
        g = self.emb_g(konusmaci).unsqueeze(-1)
        m_p, logs_p, maske = self.enc_p(icerik, perde, icerik_uzunluk)
        z_p = (m_p + torch.exp(logs_p) * rnd * 0.66666) * maske
        z = self.flow(z_p, maske, g, ters=True)
        return self.dec((z * maske)[:, :, atla:], perde_f[:, atla:], g)

    def agirlik_normu_kaldir(self):
        self.dec.agirlik_normu_kaldir()
        for f in self.flow.flows:
            if isinstance(f, ArtikBaglantiKatmani):
                f.enc.agirlik_normu_kaldir()


# ------------------------------------------------------------------ ayırt ediciler
class AyirtEdiciP(nn.Module):
    def __init__(self, periyot, cekirdek=5, adim=3):
        super().__init__()
        self.periyot = periyot
        kanallar = [1, 32, 128, 512, 1024]
        self.convs = nn.ModuleList(
            weight_norm(nn.Conv2d(kanallar[i], kanallar[i + 1], (cekirdek, 1), (adim, 1), padding=(dolgu(cekirdek), 0)))
            for i in range(4))
        self.convs.append(weight_norm(nn.Conv2d(1024, 1024, (cekirdek, 1), 1, padding=(dolgu(cekirdek), 0))))
        self.conv_post = weight_norm(nn.Conv2d(1024, 1, (3, 1), 1, padding=(1, 0)))

    def forward(self, x):
        fmap = []
        b, c, t = x.shape
        if t % self.periyot:
            n = self.periyot - t % self.periyot
            x = F.pad(x, (0, n), "reflect")
            t += n
        x = x.view(b, c, t // self.periyot, self.periyot)
        for l in self.convs:
            x = F.leaky_relu(l(x), EGIM)
            fmap.append(x)
        x = self.conv_post(x)
        fmap.append(x)
        return torch.flatten(x, 1, -1), fmap


class AyirtEdiciS(nn.Module):
    def __init__(self):
        super().__init__()
        self.convs = nn.ModuleList([
            weight_norm(nn.Conv1d(1, 16, 15, 1, padding=7)),
            weight_norm(nn.Conv1d(16, 64, 41, 4, groups=4, padding=20)),
            weight_norm(nn.Conv1d(64, 256, 41, 4, groups=16, padding=20)),
            weight_norm(nn.Conv1d(256, 1024, 41, 4, groups=64, padding=20)),
            weight_norm(nn.Conv1d(1024, 1024, 41, 4, groups=256, padding=20)),
            weight_norm(nn.Conv1d(1024, 1024, 5, 1, padding=2)),
        ])
        self.conv_post = weight_norm(nn.Conv1d(1024, 1, 3, 1, padding=1))

    def forward(self, x):
        fmap = []
        for l in self.convs:
            x = F.leaky_relu(l(x), EGIM)
            fmap.append(x)
        x = self.conv_post(x)
        fmap.append(x)
        return torch.flatten(x, 1, -1), fmap


class CokluAyirtEdici(nn.Module):
    def __init__(self):
        super().__init__()
        self.discriminators = nn.ModuleList([AyirtEdiciS()] + [AyirtEdiciP(p) for p in (2, 3, 5, 7, 11, 17, 23, 37)])

    def forward(self, gercek, sahte):
        r, s, fr, fs = [], [], [], []
        for d in self.discriminators:
            a, fa = d(gercek)
            b, fb = d(sahte)
            r.append(a); s.append(b); fr.append(fa); fs.append(fb)
        return r, s, fr, fs


# ------------------------------------------------------------------ ONNX dışa aktarım sarmalayıcısı
class OnnxSarmal(nn.Module):
    """Akış çıkarımı için sabit arayüz: (icerik, perde, perde_f, rnd, konusmaci, atla) → ses."""

    def __init__(self, sentez: SesSentezleyici):
        super().__init__()
        self.s = sentez

    def forward(self, icerik, perde, perde_f, rnd, konusmaci, atla):
        uzunluk = torch.full((icerik.size(0),), icerik.size(1), dtype=torch.long, device=icerik.device)
        g = self.s.emb_g(konusmaci).unsqueeze(-1)
        m_p, logs_p, maske = self.s.enc_p(icerik, perde, uzunluk)
        z_p = (m_p + torch.exp(logs_p) * rnd * 0.66666) * maske
        z = self.s.flow(z_p, maske, g, ters=True)
        a = atla[0]
        return self.s.dec(z[:, :, a:], perde_f[:, a:], g)
