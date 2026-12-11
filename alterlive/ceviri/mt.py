"""Çeviri: dil çiftine özel opus-mt modelleri (CC-BY 4.0, CPU int8). Doğrudan çifti olmayan diller İngilizce üzerinden
zincirlenir: Türkçe→İngilizce→Rusça ~300 ms. Modeller yalnızca seçilen dil için iner.

Model birleşik girdide sonraki cümleleri düşürebildiği için metin önce cümlelere bölünür.
"""
from __future__ import annotations

import json
import re

import numpy as np
import onnxruntime as ort
import sentencepiece as spm

from ..core import modeller
from ..core.diller import ceviri_zinciri
from . import cpu_is_parcacigi

_CUMLE = re.compile(r"(?<=[.!?…])\s+")


class Cevirmen:
    def __init__(self, kaynak: str, hedef: str):
        y = lambda ad: modeller.yol(f"mt_{kaynak}_{hedef}_{ad}")     # noqa: E731
        o = ort.SessionOptions()
        o.intra_op_num_threads = cpu_is_parcacigi()
        cpu = ["CPUExecutionProvider"]
        self.kodlayici = ort.InferenceSession(str(y("encoder_int8.onnx")), o, providers=cpu)
        self.ilk = ort.InferenceSession(str(y("decoder_int8.onnx")), o, providers=cpu)
        self.sonra = ort.InferenceSession(str(y("decoder_past_int8.onnx")), o, providers=cpu)
        self._ilk_ad = [c.name for c in self.ilk.get_outputs()]
        self._son_ad = [c.name for c in self.sonra.get_outputs()]
        self._son_giris = {g.name for g in self.sonra.get_inputs()}
        self.kaynak = spm.SentencePieceProcessor(model_file=str(y("source.spm")))
        self.sozluk = json.loads(y("vocab.json").read_text(encoding="utf-8"))
        self.ters = {v: k for k, v in self.sozluk.items()}
        cfg = json.loads(y("config.json").read_text(encoding="utf-8"))
        self.bitis = cfg["eos_token_id"]
        self.bas = cfg.get("decoder_start_token_id", cfg["pad_token_id"])
        self.bilinmeyen = self.sozluk.get("<unk>", 1)

    def _cumle(self, metin: str) -> str:
        ids = [self.sozluk.get(p, self.bilinmeyen) for p in self.kaynak.encode(metin, out_type=str)] + [self.bitis]
        x = np.array([ids], np.int64)
        m = np.ones_like(x)
        d = self.kodlayici.run(None, {"input_ids": x, "attention_mask": m})[0]
        c = dict(zip(self._ilk_ad, self.ilk.run(None, {"input_ids": np.array([[self.bas]], np.int64),
                                                       "encoder_hidden_states": d, "encoder_attention_mask": m})))
        gecmis = {k.replace("present", "past_key_values"): v for k, v in c.items() if k.startswith("present")}
        lg = c["logits"][0, -1]
        cikti: list[int] = []
        for _ in range(3 * len(ids) + 16):
            lg[self.bas] = -np.inf
            j = int(lg.argmax())
            if j == self.bitis:
                break
            cikti.append(j)
            g = {"input_ids": np.array([[j]], np.int64), "encoder_attention_mask": m}
            g.update({k: v for k, v in gecmis.items() if k in self._son_giris})
            c = dict(zip(self._son_ad, self.sonra.run(None, g)))
            gecmis.update({k.replace("present", "past_key_values"): v for k, v in c.items() if k.startswith("present")})
            lg = c["logits"][0, -1]
        s = "".join(self.ters.get(j, "") for j in cikti if j != self.bilinmeyen).replace("▁", " ").strip()
        return s if any(c.isalnum() for c in s) else ""     # tanınmayan alfabe <unk> üretir: ekrana ve sese gitmesin

    def __call__(self, metin: str) -> str:
        return " ".join(c for c in (self._cumle(p) for p in _CUMLE.split(metin.strip()) if p.strip()) if c)


class Zincir:
    """kaynak → (İngilizce →) hedef. Aynı çiftler için model bir kez yüklenir."""

    def __init__(self, kaynak: str, hedef: str, onbellek: dict | None = None):
        self.kaynak, self.hedef = kaynak, hedef
        self._onbellek = {} if onbellek is None else onbellek
        for c in ceviri_zinciri(kaynak, hedef):
            if c not in self._onbellek:
                self._onbellek[c] = Cevirmen(*c)
        self.adimlar = [self._onbellek[c] for c in ceviri_zinciri(kaynak, hedef)]

    def __call__(self, metin: str, ara=None) -> str:
        """ara: İngilizce ara metne uygulanacak işlev (terim sözlüğü)."""
        for i, adim in enumerate(self.adimlar):
            metin = adim(metin)
            if ara is not None and i < len(self.adimlar) - 1:
                metin = ara(metin)
        return metin if len(self.adimlar) > 1 or ara is None else ara(metin)
