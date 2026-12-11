"""Donanımdan bağımsız ONNX Runtime oturum fabrikası.

Aynı kod NVIDIA (TensorRT/CUDA), AMD/Intel/NVIDIA (DirectML), AMD (MIGraphX/ROCm),
macOS (CoreML) ve CPU üzerinde çalışır. Sağlayıcı seçimi tek yerden yapılır.
"""
from __future__ import annotations

import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import onnxruntime as ort

log = logging.getLogger(__name__)

# Tercih sırası: listede önce gelen ve kurulu olan seçilir.
OTOMATIK_SIRA = [
    "TensorrtExecutionProvider",
    "CUDAExecutionProvider",
    "MIGraphXExecutionProvider",
    "ROCMExecutionProvider",
    "DmlExecutionProvider",
    "CoreMLExecutionProvider",
    "CPUExecutionProvider",
]

KISA_AD = {
    "TensorrtExecutionProvider": "tensorrt",
    "CUDAExecutionProvider": "cuda",
    "MIGraphXExecutionProvider": "migraphx",
    "ROCMExecutionProvider": "rocm",
    "DmlExecutionProvider": "directml",
    "CoreMLExecutionProvider": "coreml",
    "CPUExecutionProvider": "cpu",
}
UZUN_AD = {v: k for k, v in KISA_AD.items()}

_tercih: str = os.environ.get("ALTERLIVE_SAGLAYICI", "otomatik")

# DirectML oturumları iş parçacığına bağlı davranıyor: bir oturum A iş parçacığında çalıştıktan sonra
# B'de çalıştırılınca erişim ihlaliyle çökebiliyor. Bu yüzden tüm DirectML oturum oluşturma ve
# çalıştırma işleri tek, sabit bir "gpu" iş parçacığında yürütülür (çağıran için şeffaf).
_gpu_yurutucu: ThreadPoolExecutor | None = None
_gpu_is: threading.Thread | None = None
_gpu_kilit = threading.Lock()


def _gpu_baslat() -> None:
    global _gpu_is
    _gpu_is = threading.current_thread()


def gpu_calistir(fn, *args, **kwargs):
    """`fn`'i GPU iş parçacığında çalıştırır ve sonucu döndürür."""
    global _gpu_yurutucu
    if threading.current_thread() is _gpu_is:
        return fn(*args, **kwargs)
    with _gpu_kilit:
        if _gpu_yurutucu is None:
            _gpu_yurutucu = ThreadPoolExecutor(1, thread_name_prefix="gpu", initializer=_gpu_baslat)
    return _gpu_yurutucu.submit(fn, *args, **kwargs).result()
_cihaz_no: int = int(os.environ.get("ALTERLIVE_GPU", "0"))


def kurulu_saglayicilar() -> list[str]:
    return [KISA_AD.get(p, p) for p in ort.get_available_providers()]


def saglayici_ayarla(ad: str = "otomatik", cihaz_no: int = 0) -> None:
    """Uygulama genelinde tercih edilen sağlayıcıyı ayarlar ('otomatik', 'directml', 'cuda', 'cpu'...)."""
    global _tercih, _cihaz_no
    _tercih, _cihaz_no = ad, cihaz_no


def secili_saglayici() -> str:
    mevcut = ort.get_available_providers()
    if _tercih != "otomatik" and UZUN_AD.get(_tercih) in mevcut:
        return _tercih
    for p in OTOMATIK_SIRA:
        if p in mevcut:
            return KISA_AD[p]
    return "cpu"


def _saglayici_listesi(ad: str, fp16: bool) -> list:
    uzun = UZUN_AD[ad]
    if ad == "cpu":
        return ["CPUExecutionProvider"]
    if ad == "tensorrt":
        onbellek = Path(__file__).resolve().parents[2] / "models" / "trt_cache"
        onbellek.mkdir(parents=True, exist_ok=True)
        ayar = {"device_id": _cihaz_no, "trt_fp16_enable": fp16,
                "trt_engine_cache_enable": True, "trt_engine_cache_path": str(onbellek)}
        return [(uzun, ayar), ("CUDAExecutionProvider", {"device_id": _cihaz_no}), "CPUExecutionProvider"]
    if ad in ("cuda", "rocm", "migraphx"):
        return [(uzun, {"device_id": _cihaz_no}), "CPUExecutionProvider"]
    if ad == "directml":
        return [(uzun, {"device_id": _cihaz_no}), "CPUExecutionProvider"]
    return [uzun, "CPUExecutionProvider"]


def sabit_sekil(yol: Path | str, sekiller: dict[str, list[int]]) -> Path:
    """Dinamik girişli bir modelin verilen sabit şekilli kopyasını üretir (bir kez, diskte önbellek).

    DirectML dinamik şekilli bazı grafiklerde (ör. SCRFD) erişim ihlaliyle çökebiliyor; sabit şekil
    hem kararlı hem daha hızlı (grafik bir kez derlenir).
    """
    yol = Path(yol)
    ek = "_".join("x".join(map(str, s)) for s in sekiller.values())
    hedef = yol.with_name(f"{yol.stem}__{ek}.onnx")
    if hedef.exists():
        return hedef
    import onnx
    from onnxruntime.tools.onnx_model_utils import make_input_shape_fixed
    m = onnx.load(str(yol))
    for ad, sekil in sekiller.items():
        make_input_shape_fixed(m.graph, ad, sekil)
    for cikis in m.graph.output:   # çıktı boyutları şekil çıkarımıyla yeniden hesaplanır
        for d in cikis.type.tensor_type.shape.dim:
            if d.dim_param:
                d.Clear()
    m = onnx.shape_inference.infer_shapes(m)
    gecici = hedef.with_suffix(".tmp")
    onnx.save(m, str(gecici))
    gecici.replace(hedef)
    return hedef


def oturum(model_yolu: Path | str, saglayici: str | None = None, fp16: bool = True,
           is_parcacigi: int = 0) -> ort.InferenceSession:
    """Bir ONNX modeli için çıkarım oturumu açar."""
    ad = saglayici or secili_saglayici()
    secenek = ort.SessionOptions()
    secenek.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    secenek.log_severity_level = 3
    if is_parcacigi:
        secenek.intra_op_num_threads = is_parcacigi
    if ad == "directml":
        # DirectML bellek desenini ve paralel yürütmeyi desteklemez.
        secenek.enable_mem_pattern = False
        secenek.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    s = ort.InferenceSession(str(model_yolu), sess_options=secenek,
                             providers=_saglayici_listesi(ad, fp16))
    log.info("%s → %s", Path(model_yolu).name, s.get_providers()[0])
    return s


class Model:
    """Tek girişli/çok girişli ONNX modelini saran ince katman (girdi tipini otomatik uydurur)."""

    def __init__(self, model_yolu: Path | str, saglayici: str | None = None, **kw):
        self._gpu = (saglayici or secili_saglayici()) == "directml"
        if self._gpu:
            self.oturum = gpu_calistir(oturum, model_yolu, saglayici, **kw)
        else:
            self.oturum = oturum(model_yolu, saglayici, **kw)
        self.girdiler = self.oturum.get_inputs()
        self.ciktilar = [o.name for o in self.oturum.get_outputs()]
        self._tipler = {g.name: (np.float16 if "float16" in g.type else np.float32) for g in self.girdiler}

    @property
    def saglayici(self) -> str:
        return KISA_AD.get(self.oturum.get_providers()[0], "?")

    def __call__(self, *args: np.ndarray, **kwargs: np.ndarray) -> list[np.ndarray]:
        besle = dict(zip((g.name for g in self.girdiler), args))
        besle.update(kwargs)
        hazir = {k: np.ascontiguousarray(v, dtype=self._tipler.get(k, v.dtype)) if v.dtype.kind == "f" else v
                 for k, v in besle.items()}
        if self._gpu:
            return gpu_calistir(self.oturum.run, None, hazir)
        return self.oturum.run(None, hazir)
