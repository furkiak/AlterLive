"""Çok dilli seslendirme: Supertonic 3 (31 dil, CPU, OpenRAIL-M). Çıktısı sonra seçili ses profiline dönüştürülür.

Metin doğrudan işlenir, ayrı bir telaffuz motoru gerekmez. Metin kısa parçalara bölünür: ilk parça hazır olur olmaz
çalmaya başlanır, cümlenin tamamı beklenmez.

Ekran kartı varsa ağır iki model (vektör kestirici, vocoder) GPU'da tek bir sabit şekille çalışır: girdiler maskeli
dolguyla aynı boyuta getirilir. DirectML her yeni şekilde grafiği yeniden derlediği için (~350 ms) dinamik şekilde
kazanç yoktu; sabit şekilde parça başına ~90 ms (CPU'da 200–800 ms, RX 9070 XT / i9-14900K). Anlaşılırlık değişmez
(Whisper geri okuması 1.00).
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Iterator
from unicodedata import normalize

import numpy as np
import onnxruntime as ort

from ..core import modeller
from ..runtime.onnx import Model, secili_saglayici
from . import cpu_is_parcacigi

log = logging.getLogger(__name__)

ADIM = 5                # çıkarım adımı: 3–8 arası denendi, 5'te anlaşılırlık ve hız dengeli
TEMEL_HIZ = 1.1         # model yavaşça okur; çeviri geride kalmasın
HIZ_ARALIGI = (0.7, 2.0)
_PARCA = re.compile(r"(?<=[.!?…;:,،؛。，！？])\s+")
_BAGLAC = re.compile(r"\s+(?=(?:and|but|because|so|which|when|while|if|after|before|although|though)\s)", re.IGNORECASE)
_KISA_PARCA = 24        # bu kadar karakterden kısa parçalar sonrakiyle birleşir (doğal söyleyiş)
_UZUN_PARCA = 60        # noktalamasız uzun İngilizce parçalar bağlaçtan bölünür (ilk ses daha erken gelsin)
_SONU_NOKTALI = re.compile(r"[.!?;:,'\")\]}…。」』】〉》›»،؛]$")
_DEGISTIR = {"–": "-", "‑": "-", "—": "-", "¯": " ", "_": " ", "“": '"', "”": '"', "‘": "'", "’": "'", "´": "'", "`": "'",
             "[": " ", "]": " ", "|": " ", "/": " ", "#": " ", "→": " ", "←": " "}
KADIN_F0_SINIRI = 165.0        # Hz
KALIP_METIN = 160       # GPU'daki sabit şekil: metin jetonu (karakter) …
KALIP_GIZLI = 192       # … ve gizli kare (~70 ms/kare → ~13 sn ses)
EN_UZUN_PARCA = 140     # karakter: parçalar sabit şekle sığsın


def ses_turu(hedef_f0: float) -> str:
    """Hedef profilin perdesine yakın temel ses: dönüşüm daha doğal olur."""
    return "F1" if hedef_f0 >= KADIN_F0_SINIRI else "M1"


def _calistir(oturum, girdi: dict) -> np.ndarray:
    return oturum(**girdi)[0] if isinstance(oturum, Model) else oturum.run(None, girdi)[0]


class Seslendirici:
    def __init__(self, ses: str = "M1", saglayici: str | None = None):
        y = modeller.yol
        o = ort.SessionOptions()
        o.intra_op_num_threads = cpu_is_parcacigi()
        cpu = ["CPUExecutionProvider"]
        self._sure = ort.InferenceSession(str(y("st_duration_predictor.onnx")), o, providers=cpu)
        self._metin = ort.InferenceSession(str(y("st_text_encoder.onnx")), o, providers=cpu)
        self._vektor = ort.InferenceSession(str(y("st_vector_estimator.onnx")), o, providers=cpu)
        self._ses = ort.InferenceSession(str(y("st_vocoder.onnx")), o, providers=cpu)
        c = json.loads(y("st_tts.json").read_text(encoding="utf-8"))
        self.sr = int(c["ae"]["sample_rate"])
        self._parca_ornek = c["ae"]["base_chunk_size"] * c["ttl"]["chunk_compress_factor"]
        self._gizli = c["ttl"]["latent_dim"] * c["ttl"]["chunk_compress_factor"]
        self._indeks = json.loads(y("st_unicode_indexer.json").read_text(encoding="utf-8"))
        j = json.loads(y(f"st_{ses}.json").read_text(encoding="utf-8"))
        self._stil = {k: np.array(j[f"style_{k}"]["data"], np.float32).reshape(j[f"style_{k}"]["dims"]) for k in ("ttl", "dp")}
        self.gpu = False
        ad = saglayici or ("cpu" if os.environ.get("ALTERLIVE_TTS_CPU") else secili_saglayici())   # ALTERLIVE_TTS_CPU=1: sorun giderme
        if ad != "cpu":
            cpu_vektor, cpu_ses = self._vektor, self._ses
            try:
                ad = "cuda" if ad == "tensorrt" else ad          # TensorRT motor derlemesi burada değmez
                self._vektor = Model(y("st_vector_estimator.onnx"), ad)
                self._ses = Model(y("st_vocoder.onnx"), ad)
                self.gpu = self._vektor.saglayici != "cpu"
                if self.gpu:
                    self.uret("Hello.", "en")                    # sabit şekil bir kez derlenir
            except Exception as e:  # noqa: BLE001 — sürücü sorunu: CPU'da devam
                log.warning("seslendirme GPU'da açılamadı, CPU kullanılacak: %s", e)
                self._vektor, self._ses, self.gpu = cpu_vektor, cpu_ses, False
            if not self.gpu:
                self._vektor, self._ses = cpu_vektor, cpu_ses

    def _jetonlar(self, metin: str, dil: str) -> np.ndarray:
        t = normalize("NFKD", metin)
        for a, b in _DEGISTIR.items():
            t = t.replace(a, b)
        t = re.sub(r"\s+", " ", t).strip()
        if not _SONU_NOKTALI.search(t):
            t += "."
        t = f"<{dil}>{t}</{dil}>"
        n = len(self._indeks)
        ids = [self._indeks[ord(c)] if ord(c) < n else -1 for c in t]
        return np.array([[i for i in ids if i >= 0]], np.int64)     # desteklenmeyen karakterler atlanır

    def uret(self, metin: str, dil: str, hiz: float = 1.0) -> np.ndarray:
        ids = self._jetonlar(metin, dil)
        m = np.ones((1, 1, ids.shape[1]), np.float32)
        s = self._stil
        sure = self._sure.run(None, {"text_ids": ids, "style_dp": s["dp"], "text_mask": m})[0].reshape(-1)[0]
        sure = sure / float(np.clip(hiz * TEMEL_HIZ, *HIZ_ARALIGI))
        gom = self._metin.run(None, {"text_ids": ids, "style_ttl": s["ttl"], "text_mask": m})[0]
        n = max(1, int((sure * self.sr + self._parca_ornek - 1) // self._parca_ornek))
        N = max(n, KALIP_GIZLI) if self.gpu else n
        x = np.random.randn(1, self._gizli, N).astype(np.float32)
        lm = np.zeros((1, 1, N), np.float32)
        lm[..., :n] = 1.0
        if self.gpu and gom.shape[2] < KALIP_METIN:           # maskeli dolgu: şekil hep aynı kalsın
            ek = KALIP_METIN - gom.shape[2]
            gom = np.pad(gom, ((0, 0), (0, 0), (0, ek)))
            m = np.pad(m, ((0, 0), (0, 0), (0, ek)))
        toplam = np.array([ADIM], np.float32)
        for i in range(ADIM):
            x = _calistir(self._vektor, {"noisy_latent": x, "text_emb": gom, "style_ttl": s["ttl"], "text_mask": m,
                                         "latent_mask": lm, "current_step": np.array([i], np.float32),
                                         "total_step": toplam})
        y = _calistir(self._ses, {"latent": x}).reshape(-1)
        return np.asarray(y[:int(sure * self.sr)], np.float32)

    @staticmethod
    def parcala(metin: str, dil: str) -> list[str]:
        parcalar, birikim, adaylar = [], "", []
        for p in _PARCA.split(metin.strip()):
            for q in (_BAGLAC.split(p) if dil == "en" and len(p) > _UZUN_PARCA else [p]):
                while len(q) > EN_UZUN_PARCA:                 # noktalamasız çok uzun metin: kelime sınırından böl
                    k = q.rfind(" ", 0, EN_UZUN_PARCA)
                    k = k if k > 0 else EN_UZUN_PARCA
                    adaylar.append(q[:k].strip())
                    q = q[k:].strip()
                adaylar.append(q)
        for p in adaylar:
            birikim = f"{birikim} {p}".strip()
            if len(birikim) >= _KISA_PARCA:
                parcalar.append(birikim)
                birikim = ""
        if birikim:
            if parcalar and len(birikim) < _KISA_PARCA // 2:
                parcalar[-1] += " " + birikim
            else:
                parcalar.append(birikim)
        return parcalar

    def __call__(self, metin: str, dil: str, hiz: float = 1.0) -> Iterator[np.ndarray]:
        for p in self.parcala(metin, dil):
            if not any(c.isalnum() for c in p):      # yalnız işaretten anlamsız ses üretilmesin
                continue
            y = self.uret(p, dil, hiz)
            if len(y):
                yield y
