# Model Ağırlıkları ve Lisansları

Bu depo **ağırlık dosyası içermez**. Uygulama ilk açılışta aşağıdaki dosyaları `models/` klasörüne indirir. Her ağırlık kendi lisansına tabidir. Kod (MIT) ile ağırlık lisansları ayrı şeylerdir.

| Dosya | Görev | Kaynak | Lisans (özet) |
|---|---|---|---|
| `scrfd_2.5g.onnx` | Yüz tespiti | InsightFace (FaceFusion varlık deposu üzerinden) | InsightFace ağırlıkları: ticari olmayan araştırma |
| `arcface_w600k_r50.onnx` | Kimlik vektörü | InsightFace | Ticari olmayan araştırma |
| `inswapper_128_fp16.onnx` | Yüz değiştirme (hızlı) | InsightFace | Ticari olmayan araştırma (ticari lisans InsightFace'ten) |
| `hyperswap_1a_256.onnx` | Yüz değiştirme (kaliteli) | FaceFusion Labs | Ticari olmayan araştırma |
| `xseg_1.onnx` | Örtülme maskesi | DeepFaceLab XSeg (FaceFusion dönüşümü) | GPL-3.0 kaynaklı; modeli kullanırken kontrol edin |
| `gpen_bfr_256.onnx` | Yüz iyileştirme | GPEN (yangxy) | Ticari olmayan kullanım |
| `2dfan4.onnx` | 68 nokta landmark | 2D-FAN (FaceFusion dönüşümü) | BSD-3 kaynaklı |
| `vec-768-layer-12.onnx` | İçerik özellikleri | ContentVec (auspicious3000) ONNX dönüşümü | MIT |
| `rmvpe.onnx` | Perde (F0) | RMVPE / RVC-Project | MIT |
| `f0G40k.pth`, `f0D40k.pth` | Ses eğitimi temel ağırlıkları | RVC-Project pretrained_v2 | MIT |
| `modnet.onnx` (isteğe bağlı) | Arka plan maskesi | MODNet (ZHKKKe), Xenova ONNX dönüşümü | Apache-2.0 |
| `whisper_*` (isteğe bağlı) | Konuşma tanıma ve dil algılama | OpenAI Whisper large-v3-turbo, onnx-community dönüşümü | MIT (Whisper) |
| `mt_*` (isteğe bağlı) | Çeviri: her dil çifti ayrı iner | Helsinki-NLP opus-mt ve opus-mt-tc-big, onnx-community ve Xenova dönüşümleri | CC-BY-4.0 (ayrıntı aşağıda) |
| `st_*` (isteğe bağlı) | Çok dilli seslendirme | Supertone Supertonic 3 | Ağırlıklar OpenRAIL-M (kısıtlar aşağıda) |
| `silero_vad.onnx` (isteğe bağlı) | Konuşma algılama | snakers4 Silero VAD | MIT |
| Unity Capture DLL (kurulumda) | Sanal kamera sürücüsü | schellingb/UnityCapture | MIT |

## Seslendirme modeli (Supertonic) kullanım kısıtları

Supertonic ağırlıkları OpenRAIL-M lisanslıdır; örnek kodu MIT'tir (projeye kod alınmadı). Lisansın kullanım kısıtları bu uygulamayı kullanan herkesi bağlar. Özellikle:

- Bir kişiyi **rızası olmadan taklit etmek** için kullanılamaz.
- Üretilen içeriğin **makine ürünü olduğu gizlenemez**.

Uygulamadaki rıza beyanı ve filigran bu iki kuralla uyumludur. Tam metin için modelin [Hugging Face sayfasına](https://huggingface.co/Supertone/supertonic-3) bak.

## Çeviri modelleri (opus-mt)

CC-BY-4.0, yani atıf ister: **Helsinki-NLP / OPUS-MT, Language Technology Research Group at the University of Helsinki.** ONNX dönüşümleri onnx-community ve Xenova'dan indirilir. Hangi dil için hangi depo kullanıldığı `alterlive/core/diller.py` içindedir. Bir kaynak dilin doğrudan modeli yoksa çok dilli `opus-mt-mul-en` devreye girer; kalitesi daha düşüktür.

## Kod bağımlılıkları ve kökenler

| Bileşen | Kullanım | Lisans |
|---|---|---|
| [EchoSub](https://github.com/furkiak/EchoSub) (aynı proje sahibi) | Altyazı bölütleme, kuyruk ve katman mantığı Rust'tan Python'a taşındı | MIT |
| PyAudioWPatch | Sistem sesini (WASAPI loopback) yakalama | Apache-2.0 |
| ONNX Runtime, PySide6, sentencepiece, soxr | Çıkarım, arayüz, jeton ayırma, örnekleme hızı dönüşümü | Kendi lisansları (`requirements.txt`) |

PySide6 LGPL-3.0'dır; uygulama onu değiştirmeden paket olarak kullanır.

## Sonuç

Proje kişisel/araştırma amaçlı ve ticari olmayan kullanım içindir. Ticari kullanım isteyen biri yüz tarafındaki ağırlıklar için ilgili sahiplerden lisans almalı veya kendi eğittiği ağırlıkları kullanmalıdır.

## Demo karakter (Nova) için kullanılan kaynaklar

Bu kaynaklar uygulama çalışırken kullanılmaz; yalnızca `varliklar/demo` paketlerini üretmek için geliştirici araçlarında (`tools/demo_*.py`) kullanıldı.

| Kaynak | Kullanım | Lisans / durum |
|---|---|---|
| Kokoro-82M (hexgrad) + kokoro-onnx | Kurgusal sesin eğitim verisi (3 hazır sesin karışımı) | Apache-2.0 (model), MIT (kokoro-onnx) |
| Project Gutenberg kitapları (Alice, Sherlock Holmes, Pride and Prejudice, The Wizard of Oz, Peter Pan) | Okunan metin | Kamu malı |
| thispersondoesnotexist.com görselleri | Kurgusal yüzün karışımı ve kaynak yüzler | StyleGAN ile üretilmiş, gerçek kişilere ait olmayan görseller (üretici model NVIDIA'nın ticari olmayan lisansıyla) |
