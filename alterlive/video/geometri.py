"""Yüz hizalama şablonları, afin dönüşümler ve yüzü kareye geri yapıştırma."""
from __future__ import annotations

import cv2
import numpy as np

# 5 nokta: sol göz, sağ göz, burun ucu, sol ağız köşesi, sağ ağız köşesi (birim kare içinde)
SABLON_ARCFACE_112 = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                               [41.5493, 92.3655], [70.7299, 92.2041]], np.float32) / 112.0
# ArcFace şablonunun 128'lik tuvale 8px sağa kaydırılmış hali (inswapper/hyperswap bunu bekler)
SABLON_ARCFACE_128 = (SABLON_ARCFACE_112 * 112.0 + np.array([8.0, 0.0], np.float32)) / 128.0
# Yüzün tamamını (alın + çene) içeren daha geniş şablon — iyileştirici ve eğitim için
SABLON_FFHQ_512 = np.array([[192.98138, 239.94708], [318.90277, 240.19366], [256.63416, 314.01935],
                            [201.26117, 371.41043], [313.08905, 371.15118]], np.float32) / 512.0

SABLONLAR = {"arcface_112": SABLON_ARCFACE_112, "arcface_128": SABLON_ARCFACE_128, "ffhq_512": SABLON_FFHQ_512}


def hizalama_matrisi(noktalar5: np.ndarray, sablon: str, boyut: int) -> np.ndarray:
    """Kare koordinatlarından `boyut`x`boyut` hizalı yüz koordinatlarına 2x3 benzerlik dönüşümü."""
    hedef = SABLONLAR[sablon] * boyut
    m, _ = cv2.estimateAffinePartial2D(noktalar5.astype(np.float32), hedef, method=cv2.LMEDS)
    return m


def hizala(kare: np.ndarray, noktalar5: np.ndarray, sablon: str, boyut: int) -> tuple[np.ndarray, np.ndarray]:
    m = hizalama_matrisi(noktalar5, sablon, boyut)
    kirpinti = cv2.warpAffine(kare, m, (boyut, boyut), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return kirpinti, m


def kutu_maskesi(boyut: int, yumusaklik: float = 0.3, kenar: tuple[float, float, float, float] = (0, 0, 0, 0)) -> np.ndarray:
    """Kenarları yumuşatılmış dikdörtgen maske. kenar = (üst, sağ, alt, sol) oranları."""
    bulanik = max(1, int(boyut * 0.5 * yumusaklik))
    m = np.ones((boyut, boyut), np.float32)
    ust, sag, alt, sol = (int(boyut * k) for k in kenar)
    m[:max(bulanik // 2, ust), :] = 0
    m[boyut - max(bulanik // 2, alt):, :] = 0
    m[:, :max(bulanik // 2, sol)] = 0
    m[:, boyut - max(bulanik // 2, sag):] = 0
    if bulanik > 1:
        m = cv2.GaussianBlur(m, (0, 0), bulanik * 0.25)
    return m


def geri_yapistir(kare: np.ndarray, yuz: np.ndarray, maske: np.ndarray, m: np.ndarray) -> np.ndarray:
    """Hizalı `yuz` görüntüsünü `m` dönüşümünün tersiyle kareye karıştırır (yerinde, sadece ilgili bölge)."""
    h, w = kare.shape[:2]
    boyut = yuz.shape[0]
    ters = cv2.invertAffineTransform(m)
    koseler = np.array([[0, 0, 1], [boyut, 0, 1], [0, boyut, 1], [boyut, boyut, 1]], np.float32) @ ters.T
    x0, y0 = np.floor(koseler.min(0)).astype(int)
    x1, y1 = np.ceil(koseler.max(0)).astype(int)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w), min(y1, h)
    if x1 <= x0 or y1 <= y0:
        return kare
    ters_bolge = ters.copy()
    ters_bolge[:, 2] -= (x0, y0)
    bw, bh = x1 - x0, y1 - y0
    yuz_b = cv2.warpAffine(yuz, ters_bolge, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    maske_b = cv2.warpAffine(maske, ters_bolge, (bw, bh), flags=cv2.INTER_LINEAR, borderValue=0)
    bolge = kare[y0:y1, x0:x1]
    bolge[:] = cv2.blendLinear(yuz_b, bolge, maske_b, 1.0 - maske_b)
    return kare
