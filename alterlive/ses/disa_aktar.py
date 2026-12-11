"""Ses sentezleyicisini akış yapılandırmasına özel, tamamen sabit şekilli ONNX'e aktarır.

Her (çerçeve sayısı T, atlanan çerçeve) çifti için ayrı dosya üretilir ve diskte önbelleğe alınır;
böylece DirectML/TensorRT grafiği bir kez derler ve dinamik şekil sorunları yaşanmaz.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import torch

from .model import YAPI_40K, OnnxSarmal, SesSentezleyici

log = logging.getLogger(__name__)


def agirlik_yukle(yol: Path | str) -> tuple[SesSentezleyici, dict]:
    sd = torch.load(str(yol), map_location="cpu", weights_only=True)
    yapi = dict(YAPI_40K)
    if isinstance(sd, dict) and "yapi" in sd:
        yapi.update(sd["yapi"])
    agirlik = sd.get("model", sd) if isinstance(sd, dict) else sd
    model = SesSentezleyici(yapi)
    eksik = model.load_state_dict({k: v.float() for k, v in agirlik.items()}, strict=False).missing_keys
    eksik = [k for k in eksik if not k.startswith("enc_q.")]   # sonsal kodlayıcı çıkarımda gerekmez
    if eksik:
        raise ValueError(f"Model ağırlıkları eksik: {eksik[:5]}…")
    model.eval()
    model.agirlik_normu_kaldir()
    return model, yapi


def onnx_uret(agirlik_yolu: Path | str, cerceve: int, atla: int, klasor: Path | str | None = None) -> Path:
    agirlik_yolu = Path(agirlik_yolu)
    klasor = Path(klasor or agirlik_yolu.parent / "onnx_onbellek")
    ozet = hashlib.sha1(f"{agirlik_yolu.stat().st_mtime_ns}:{agirlik_yolu.stat().st_size}".encode()).hexdigest()[:10]
    hedef = klasor / f"sentez_{ozet}_T{cerceve}_A{atla}.onnx"
    if hedef.exists():
        return hedef
    klasor.mkdir(parents=True, exist_ok=True)
    model, yapi = agirlik_yukle(agirlik_yolu)
    sarmal = OnnxSarmal(model)
    ornek = (
        torch.zeros(1, cerceve, 768),
        torch.ones(1, cerceve, dtype=torch.long),
        torch.full((1, cerceve), 150.0),
        torch.zeros(1, yapi["ara_kanal"], cerceve),
        torch.zeros(1, dtype=torch.long),
        torch.tensor([atla], dtype=torch.long),
    )
    gecici = hedef.with_suffix(".tmp")
    with torch.no_grad():
        torch.onnx.export(sarmal, ornek, str(gecici), opset_version=17,
                          input_names=["icerik", "perde", "perde_f", "rnd", "konusmaci", "atla"],
                          output_names=["ses"], do_constant_folding=True)
    # 'atla' girdisini sabite çevir → tüm dilimleme sabit, grafik tamamen statik olur
    import onnx
    from onnx import numpy_helper
    import numpy as np
    m = onnx.load(str(gecici))
    for g in list(m.graph.input):
        if g.name == "atla":
            m.graph.input.remove(g)
            m.graph.initializer.append(numpy_helper.from_array(np.array([atla], np.int64), "atla"))
    m = onnx.shape_inference.infer_shapes(m)
    onnx.save(m, str(hedef))
    gecici.unlink(missing_ok=True)
    log.info("ses ONNX üretildi: %s", hedef.name)
    return hedef
