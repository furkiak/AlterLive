"""Geliştirici aracı: ONNX modellerinin giriş/çıkışlarını listeler."""
import sys

import onnxruntime as ort

ort.set_default_logger_severity(3)
for yol in sys.argv[1:]:
    s = ort.InferenceSession(yol, providers=["CPUExecutionProvider"])
    print(yol)
    for i in s.get_inputs():
        print("  GİRİŞ", i.name, i.shape, i.type)
    for o in s.get_outputs():
        print("  ÇIKIŞ", o.name, o.shape, o.type)
