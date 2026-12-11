"""Türkçe konuşma tanıma: Whisper large-v3-turbo (kodlayıcı GPU'da, çözücü CPU'da).

Çözücü önbellekli (dinamik şekilli) olduğu için CPU'da kalır: DirectML dinamik şekillerde çökebiliyor,
üstelik işin ağır kısmı kodlayıcıdadır. Kodlayıcı projenin sabit şekil yöntemiyle çalışır.
"""
from __future__ import annotations

import json
import re

import numpy as np
import onnxruntime as ort

from ..core import modeller
from ..runtime.onnx import Model, sabit_sekil
from . import cpu_is_parcacigi

SR, N_FFT, HOP, N_MEL, N_KARE = 16000, 400, 160, 128, 3000
# Whisper'ın sessizlik/gürültüde sık uydurduğu altyazı kalıpları
_UYDURMA = re.compile(r"altyazı m\.?k|altyazı|abone ol|izlediğiniz için|kanalıma|amara\.org|thanks? (?:you )?for watching|subscribe|"
                      r"подпишись|подписывайтесь|продолжение следует|субтитры|ご視聴ありがとう|チャンネル登録|字幕|♪",
                      re.IGNORECASE)


def uydurma_mi(metin: str) -> bool:
    """Boş, yalnızca işaret, köşeli parantezli açıklama, bilinen uydurma ya da döngü."""
    t = metin.strip()
    if not t or not any(c.isalnum() for c in t):
        return True
    if t[0] in "[(" and t[-1] in "])":
        return True
    if _UYDURMA.search(t):
        return True
    kelimeler = t.split()
    if len(kelimeler) >= 6 and len(set(kelimeler)) / len(kelimeler) < 0.25:
        return True
    harfler = [c for c in t if not c.isspace()]
    return len(harfler) >= 12 and len(set(harfler)) <= 3


def _slaney(f):
    f = np.asanyarray(f, float)
    return np.where(f < 1000, 3 * f / 200, 15 + 27 * np.log(np.maximum(f, 1e-9) / 1000) / np.log(6.4))


def _slaney_ters(m):
    m = np.asanyarray(m, float)
    return np.where(m < 15, 200 * m / 3, 1000 * 6.4 ** ((m - 15) / 27))


def _mel_filtre() -> np.ndarray:
    fft = np.linspace(0, SR / 2, N_FFT // 2 + 1)
    n = _slaney_ters(np.linspace(_slaney(0), _slaney(SR / 2), N_MEL + 2))
    w = np.zeros((N_MEL, len(fft)))
    for i in range(N_MEL):
        a, b, c = n[i:i + 3]
        w[i] = np.maximum(0, np.minimum((fft - a) / (b - a), (c - fft) / (c - b)))
    return (w * (2 / (n[2:] - n[:-2]))[:, None]).astype(np.float32)


def bayt_cozucu() -> dict[str, int]:
    """GPT-2 tarzı sözlüğün karakter → bayt tablosu."""
    b = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    c = b[:]
    n = 0
    for i in range(256):
        if i not in b:
            b.append(i)
            c.append(256 + n)
            n += 1
    return {chr(k): v for k, v in zip(c, b)}


class Whisper:
    def __init__(self, saglayici: str | None = None, dil: str = "tr"):
        y = modeller.yol
        self.kodlayici = Model(sabit_sekil(y("whisper_encoder_fp16.onnx"), {"input_features": [1, N_MEL, N_KARE]}),
                               saglayici)
        o = ort.SessionOptions()
        o.intra_op_num_threads = cpu_is_parcacigi(agir=True)
        self.ilk = ort.InferenceSession(str(y("whisper_decoder_int8.onnx")), o, providers=["CPUExecutionProvider"])
        self.sonra = ort.InferenceSession(str(y("whisper_decoder_past_int8.onnx")), o, providers=["CPUExecutionProvider"])
        self._ilk_ad = [c.name for c in self.ilk.get_outputs()]
        self._son_ad = [c.name for c in self.sonra.get_outputs()]
        self._son_giris = {g.name for g in self.sonra.get_inputs()}
        t = json.loads(y("whisper_tokenizer.json").read_text(encoding="utf-8"))
        ek = {a["content"]: a["id"] for a in t["added_tokens"]}
        self._ters = {v: k for k, v in t["model"]["vocab"].items()}
        self._ozel = set(ek.values())
        self._baytlar = bayt_cozucu()
        g = json.loads(y("whisper_generation_config.json").read_text(encoding="utf-8"))
        self.bitis = g["eos_token_id"]
        self._ek = ek
        self._bas_jeton = g["decoder_start_token_id"]
        self.dil = dil
        adlar = {a: i for a, i in ek.items() if re.fullmatch(r"<\|[a-z]{2,3}\|>", a) and i < self._ek["<|transcribe|>"]}
        self._dil_jetonlari = np.array(sorted(adlar.values()), int)
        ters = {i: a[2:-2] for a, i in adlar.items()}
        self._dil_kodlari = [ters[i] for i in self._dil_jetonlari]
        self.konusma_yok = ek.get("<|nospeech|>", ek.get("<|nocaptions|>"))
        self.yasak = np.array(sorted(set(g.get("suppress_tokens", []))), int)
        self.ilk_yasak = np.array(sorted(set(g.get("begin_suppress_tokens", []))), int)
        self._mel = _mel_filtre()
        self._pencere = np.hanning(N_FFT + 1)[:-1].astype(np.float32)

    def log_mel(self, x: np.ndarray) -> np.ndarray:
        x = np.pad(x[:N_KARE * HOP], (0, max(0, N_KARE * HOP - len(x))))
        x = np.pad(x, N_FFT // 2, mode="reflect")
        kare = np.lib.stride_tricks.sliding_window_view(x, N_FFT)[::HOP][:N_KARE]
        g = np.abs(np.fft.rfft(kare * self._pencere, axis=1)) ** 2
        m = np.log10(np.maximum(self._mel @ g.T, 1e-10))
        return ((np.maximum(m, m.max() - 8) + 4) / 4).astype(np.float32)

    def _metin(self, jetonlar: list[int]) -> str:
        s = "".join(self._ters.get(j, "") for j in jetonlar if j not in self._ozel)
        return bytes(self._baytlar.get(c, 32) for c in s).decode("utf-8", "replace").strip()

    def kodla(self, ses16: np.ndarray) -> np.ndarray:
        return self.kodlayici(self.log_mel(ses16)[None])[0]

    def dil_bul(self, durum: np.ndarray) -> tuple[str, float]:
        """Konuşulan dil ve olasılığı (kod, 0..1)."""
        c = dict(zip(self._ilk_ad, self.ilk.run(None, {"input_ids": np.array([[self._bas_jeton]], np.int64),
                                                       "encoder_hidden_states": durum})))
        lg = c["logits"][0, -1][self._dil_jetonlari]
        lg = lg - lg.max()
        p = np.exp(lg)
        i = int(p.argmax())
        return self._dil_kodlari[i], float(p[i] / p.sum())

    def coz(self, durum: np.ndarray, dil: str, sure_sn: float) -> str:
        """Kodlanmış sesi metne çevirir. Konuşma yoksa veya uydurma görünüyorsa boş metin döner."""
        bas = [self._bas_jeton, self._ek[f"<|{dil}|>"], self._ek["<|transcribe|>"], self._ek["<|notimestamps|>"]]
        c = dict(zip(self._ilk_ad, self.ilk.run(None, {"input_ids": np.array([bas], np.int64),
                                                       "encoder_hidden_states": durum})))
        if self.konusma_yok is not None:
            lg = c["logits"][0, 0]
            p = np.exp(lg - lg.max())
            if p[self.konusma_yok] / p.sum() > 0.6:
                return ""
        gecmis = {k.replace("present", "past_key_values"): v for k, v in c.items() if k.startswith("present")}
        lg = c["logits"][0, -1]
        lg[self.ilk_yasak] = -np.inf
        cikti: list[int] = []
        for _ in range(int(12 * sure_sn) + 12):      # konuşma süresine göre üst sınır (uydurma döngülerini keser)
            lg[self.yasak] = -np.inf
            j = int(lg.argmax())
            if j == self.bitis:
                break
            cikti.append(j)
            if len(cikti) >= 12 and len(set(cikti[-12:])) <= 2:      # aynı jetonu tekrar eden döngü
                return ""
            g = {"input_ids": np.array([[j]], np.int64)}
            g.update({k: v for k, v in gecmis.items() if k in self._son_giris})
            c = dict(zip(self._son_ad, self.sonra.run(None, g)))
            gecmis.update({k.replace("present", "past_key_values"): v for k, v in c.items() if k.startswith("present")})
            lg = c["logits"][0, -1]
        metin = self._metin(cikti)
        return "" if uydurma_mi(metin) else metin

    def __call__(self, ses16: np.ndarray, dil: str | None = None) -> str:
        return self.coz(self.kodla(ses16), dil or self.dil, len(ses16) / SR)
