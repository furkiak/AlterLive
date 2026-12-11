"""Önceden eğitilmiş model ağırlıklarının listesi ve indirici.

Ağırlıklar `models/` altına iner, git'e girmez. Lisanslar için docs/MODEL_LISANSLARI.md.
"""
from __future__ import annotations

import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .diller import CEVIRI_DEPOLARI, ceviri_zinciri

KOK = Path(__file__).resolve().parents[2]
MODEL_KLASORU = KOK / "models"

_FF = "https://huggingface.co/facefusion/{repo}/resolve/main/{ad}"


@dataclass(frozen=True)
class Model:
    ad: str
    url: str
    grup: str          # "yuz" | "ses" | "egitim"
    aciklama: str
    istege_bagli: bool = False   # ilk açılışta indirilmez; özellik açılınca indirilir

    @property
    def yol(self) -> Path:
        return MODEL_KLASORU / self.grup / self.ad


_WHISPER = "https://huggingface.co/onnx-community/whisper-large-v3-turbo/resolve/main"
_SUPERTONIC = "https://huggingface.co/Supertone/supertonic-3/resolve/main"
_MT_DOSYALARI = (("encoder_int8.onnx", "onnx/encoder_model_int8.onnx"), ("decoder_int8.onnx", "onnx/decoder_model_int8.onnx"),
                 ("decoder_past_int8.onnx", "onnx/decoder_with_past_model_int8.onnx"), ("source.spm", "source.spm"),
                 ("vocab.json", "vocab.json"), ("config.json", "config.json"))

MODELLER: dict[str, Model] = {m.ad: m for m in [
    # --- yüz ---
    Model("scrfd_2.5g.onnx", _FF.format(repo="models-3.0.0", ad="scrfd_2.5g.onnx"), "yuz",
          "SCRFD yüz tespiti (hızlı)"),
    Model("arcface_w600k_r50.onnx", _FF.format(repo="models-3.0.0", ad="arcface_w600k_r50.onnx"), "yuz",
          "ArcFace kimlik vektörü (512-d)"),
    Model("inswapper_128_fp16.onnx", _FF.format(repo="models-3.0.0", ad="inswapper_128_fp16.onnx"), "yuz",
          "Yüz değiştirici 128px (hızlı)"),
    Model("hyperswap_1a_256.onnx", _FF.format(repo="models-3.3.0", ad="hyperswap_1a_256.onnx"), "yuz",
          "Yüz değiştirici 256px (kaliteli)"),
    Model("xseg_1.onnx", _FF.format(repo="models-3.1.0", ad="xseg_1.onnx"), "yuz",
          "Örtülme maskesi (el, gözlük, saç)"),
    Model("gpen_bfr_256.onnx", _FF.format(repo="models-3.0.0", ad="gpen_bfr_256.onnx"), "yuz",
          "Yüz iyileştirici 256px"),
    Model("2dfan4.onnx", _FF.format(repo="models-3.0.0", ad="2dfan4.onnx"), "yuz",
          "68 noktalı yüz landmark modeli (profil oluşturma / eğitim hizalama)"),
    Model("modnet.onnx", "https://huggingface.co/Xenova/modnet/resolve/main/onnx/model.onnx", "yuz",
          "MODNet portre maskesi (arka plan bulanıklaştırma / değiştirme, Apache 2.0)", istege_bagli=True),
    # --- çeviri ve altyazı ortak (isteğe bağlı; özellik açılınca iner) ---
    *[Model(f"whisper_{hedef}", f"{_WHISPER}/{kaynak}", "ceviri", aciklama, istege_bagli=True) for hedef, kaynak, aciklama in (
        ("encoder_fp16.onnx", "onnx/encoder_model_fp16.onnx", "Whisper turbo kodlayıcı (konuşma tanıma)"),
        ("decoder_int8.onnx", "onnx/decoder_model_int8.onnx", "Whisper turbo çözücü"),
        ("decoder_past_int8.onnx", "onnx/decoder_with_past_model_int8.onnx", "Whisper turbo çözücü (önbellekli)"),
        ("tokenizer.json", "tokenizer.json", "Whisper sözlüğü"),
        ("generation_config.json", "generation_config.json", "Whisper ayarları"),
    )],
    Model("silero_vad.onnx", "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx",
          "ceviri", "Silero konuşma algılama (MIT)", istege_bagli=True),
    # --- çok dilli seslendirme (Supertonic 3: 31 dil, ayrı telaffuz motoru gerektirmez) ---
    *[Model(f"st_{Path(k).name}", f"{_SUPERTONIC}/{k}", "ceviri", "Supertonic 3 seslendirme", istege_bagli=True) for k in (
        "onnx/duration_predictor.onnx", "onnx/text_encoder.onnx", "onnx/vector_estimator.onnx", "onnx/vocoder.onnx",
        "onnx/tts.json", "onnx/unicode_indexer.json", "voice_styles/F1.json", "voice_styles/M1.json")],
    # --- dil çiftine özel çeviri modelleri (yalnızca seçilen dil iner) ---
    *[Model(f"mt_{k}_{h}_{hedef}", f"https://huggingface.co/{depo}/resolve/main/{kaynak}", "ceviri",
            f"Çeviri {k}→{h}", istege_bagli=True)
      for (k, h), depo in CEVIRI_DEPOLARI.items() for hedef, kaynak in _MT_DOSYALARI],
    # --- ses ---
    Model("vec-768-layer-12.onnx",
          "https://huggingface.co/NaruseMioShirakana/MoeSS-SUBModel/resolve/main/vec-768-layer-12.onnx", "ses",
          "ContentVec içerik özellikleri (konuşmanın 'ne' söylendiği, konuşmacıdan bağımsız)"),
    Model("rmvpe.onnx", "https://huggingface.co/lj1995/VoiceConversionWebUI/resolve/main/rmvpe.onnx", "ses",
          "RMVPE perde (F0) çıkarıcı"),
    # --- eğitim temel ağırlıkları (RVC v2, 40 kHz, MIT) ---
    Model("f0G40k.pth", "https://huggingface.co/lj1995/VoiceConversionWebUI/resolve/main/pretrained_v2/f0G40k.pth",
          "egitim", "Ses üretici temel ağırlığı (ince ayar başlangıcı)"),
    Model("f0D40k.pth", "https://huggingface.co/lj1995/VoiceConversionWebUI/resolve/main/pretrained_v2/f0D40k.pth",
          "egitim", "Ses ayırt edici temel ağırlığı (ince ayar başlangıcı)"),
]}


def indir(model: Model, sessiz: bool = False) -> Path:
    """Model yoksa indirir (yarım kalan .part dosyasından devam eder)."""
    hedef = model.yol
    if hedef.exists():
        return hedef
    hedef.parent.mkdir(parents=True, exist_ok=True)
    parca = hedef.with_suffix(hedef.suffix + ".part")
    mevcut = parca.stat().st_size if parca.exists() else 0
    istek = urllib.request.Request(model.url, headers={"Range": f"bytes={mevcut}-"} if mevcut else {})
    try:
        with urllib.request.urlopen(istek, timeout=60) as yanit:
            if mevcut and yanit.status != 206:  # sunucu devam etmeyi desteklemiyor
                mevcut = 0
            uzunluk = int(yanit.headers.get("Content-Length", 0))
            toplam = mevcut + uzunluk
            with open(parca, "ab" if mevcut else "wb") as f:
                alinan = mevcut
                while blok := yanit.read(1 << 20):
                    f.write(blok)
                    alinan += len(blok)
                    if not sessiz and toplam:
                        print(f"\r  {model.ad}: {alinan / toplam:6.1%} ({alinan >> 20} MB)", end="", flush=True)
            # bağlantı kopunca read() hata vermeden bitebilir: yarım dosya model sayılmasın, .part sonra devam eder
            if uzunluk and alinan != toplam:
                raise OSError(f"{model.ad}: indirme yarım kaldı ({alinan}/{toplam} bayt). Yeniden denenince kaldığı yerden sürer.")
    except urllib.error.HTTPError as e:
        if e.code != 416 or not mevcut:     # 416: parça zaten tamam, yalnızca adı değişmemiş
            raise
    if not sessiz:
        print()
    parca.replace(hedef)
    return hedef


def toplu_indir(modeller, ilerleme=None, es_zamanli: int = 4) -> None:
    """Eksik modelleri paralel indirir (Hugging Face sıralı büyük indirmelerde belirgin yavaşlıyor).

    ilerleme(tamamlanan, toplam, model) her dosya bitince çağrılır.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    eksik = [m for m in modeller if not m.yol.exists()]
    with ThreadPoolExecutor(es_zamanli) as h:
        isler = {h.submit(indir, m, True): m for m in eksik}
        for i, g in enumerate(as_completed(isler), 1):
            g.result()
            if ilerleme:
                ilerleme(i, len(eksik), isler[g])


def yol(ad: str) -> Path:
    """Modelin diskteki yolu; yoksa indirir."""
    return indir(MODELLER[ad])


def mt_modelleri(k: str, h: str) -> list[Model]:
    return [MODELLER[f"mt_{k}_{h}_{d}"] for d, _ in _MT_DOSYALARI]


def _temel_ceviri() -> list[Model]:
    return [m for m in MODELLER.values() if m.ad.startswith(("whisper_", "silero_"))]


def ceviri_modelleri(hedef: str = "en") -> list[Model]:
    """Konuşma çevirisi için gerekenler: Türkçe → hedef dil + seslendirme."""
    ciftler = [m for c in ceviri_zinciri("tr", hedef) for m in mt_modelleri(*c)]
    return _temel_ceviri() + [m for m in MODELLER.values() if m.ad.startswith("st_")] + ciftler


def altyazi_modelleri(kaynak: str = "en", hedef: str = "tr") -> list[Model]:
    """Altyazı için gerekenler. kaynak "auto" ise yedek çok dilli model ile İngilizce→hedef iner; dile özel
    model o dil ilk duyulduğunda iner."""
    ciftler = ceviri_zinciri("mul" if kaynak == "auto" else kaynak, hedef)
    return _temel_ceviri() + [m for c in ciftler for m in mt_modelleri(*c)]


if __name__ == "__main__":
    adlar = sys.argv[1:] or list(MODELLER)
    for ad in adlar:
        print(f"[{MODELLER[ad].grup}] {ad} — {MODELLER[ad].aciklama}")
        indir(MODELLER[ad])
