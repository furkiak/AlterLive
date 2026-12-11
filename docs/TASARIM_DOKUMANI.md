# AlterLive — Gerçek Zamanlı Yerel Yüz & Ses Dönüştürücü

**Tasarım ve Araştırma Dokümanı — v0.1 (taslak)**
Tarih: 2026-10-28

---

## 0. Özet

Kamera görüntüsündeki yüzü ve mikrofondaki sesi, önceden hazırlanmış bir **Yüz Profili** ve **Ses Profili**'ne gerçek zamanlı, tamamen yerel (internetsiz) olarak dönüştüren bir masaüstü uygulaması.

| Adım | İstek | Teknik karşılığı |
|---|---|---|
| 1 | Resim/videodan hedef yüzün "anatomisini" çıkar | Yüz tespiti → kimlik kümeleme → kalite filtresi → **ArcFace kimlik vektörü** (+ ten rengi, poz galerisi, landmark istatistikleri) = `Yüz Profili` |
| 2 | Ses dosyalarından sesin "anatomisini" çıkar | Vokal ayırma → konuşmacı ayrıştırma → temiz veri seti → **RVC model eğitimi** (veya sıfır-atış konuşmacı vektörü) + F0 istatistikleri = `Ses Profili` |
| 3 | Mikrofondaki sesi aynı duygu/tonla hedef sese çevir; kameradaki yüzü hedef yüze çevir | Ses: içerik (ContentVec) + perde eğrisi (RMVPE) korunur, yalnızca **tını** değişir → VB-Cable sanal mikrofon. Görüntü: yüz değiştirme (inswapper/hyperswap) → sanal kamera |
| 4 | Gecikme minimum | Hedef: görüntü ≈ 60–90 ms, ses ≈ 120–200 ms, A/V senkron ayarlı |
| 5 | Tamamen yerel | Tüm modeller ONNX olarak diskte, ağ erişimi yok, telemetri yok |

---

## 0.0 Uygulama durumu (v0.1.0)

Bu dokümandaki tasarımın uygulanmış hâli ve tasarımdan sapmalar:

- **Çalışıyor:** Yüz profili (Anında), canlı yüz değiştirme + sanal kamera, ses eğitimi (3 kademe), canlı ses dönüştürme + VB-Cable, yüz eğitimi (2 kademe), arayüz, rıza akışı, görünür ve görünmez filigran, dudak senkronu.
- **DirectML bulguları** (kod içinde açıklamalı):
  - Dinamik giriş boyutlu modeller (ör. SCRFD) ONNX Runtime içinde erişim ihlaliyle çöküyor. Bu yüzden tüm modellerin sabit şekilli kopyaları otomatik üretiliyor (`runtime/onnx.py: sabit_sekil`).
  - Ses sentezleyici her blok yapılandırması için sabit şekilli ONNX'e aktarılıyor.
  - DirectML işleri tek bir GPU iş parçacığından yürütülüyor. Kamera ayrı bir süreçte okunuyor.
  - PyTorch-DirectML'de `ConstantPadNd` geri yayılımı hatalı. Modeldeki tüm sabit dolgular `cat` tabanlı.
- **AMD ROCm eğitimi** (`kurulum/egitim_rocm_kur.bat`, `core/egitim_ortami.py`):
  - AMD'nin resmi ROCm 7.2.1 PyTorch'u yalnızca Python 3.12 ile geliyor. Bu yüzden eğitim ayrı bir ortamda (`.venv-rocm`) çalışıyor; canlı uygulama DirectML/ONNX Runtime ile kalıyor. Arayüz, ortam doğrulanmışsa (`alterlive_hazir` işareti) eğitim süreçlerini otomatik olarak orada başlatıyor.
  - MIOpen her yeni evrişim şekli için çekirdek arıyor ve derliyor. Bu yüzden ses eğitimi her adımda sabit 4 sn'lik girdiyle çalışıyor; ilk eğitimdeki ~10–15 dk'lık derleme önbelleğe yazılıyor.
  - CUDA/ROCm'da karışık hassasiyet kullanılıyor (fp16 ileri geçiş, fp32 kayıplar). RX 9070 XT'de ses eğitimi DirectML'de 4 sn/adım, ROCm'da 1.6 sn/adım, AMP ile 1.23 sn/adım.
  - `cudnn.benchmark` (MIOpen Find) ölçülebilir fayda sağlamadı ve ilk adımı ~17 dk uzattı; kapalı.
- **Yüz eğitimi tasarımdan farklı:** DeepFaceLab tarzı tam model yerine *kişiye özel iyileştirici* (U-Net, swapper çıktısı → hedefin gerçek yüzü) yapıldı. Sadece hedefin görüntüsünü istiyor ve dakikalar içinde eğitiliyor. Canlıda "detay aktarımı" ile uygulanıyor. Tam model gelecek sürüm.
- **Sıfır-atış ses (MeanVC2)** henüz eklenmedi. Hızlı kademe şimdilik kısa bir ince ayar.

## 0.0.1 v0.2.0 eklemeleri

Araştırma (Deep-Live-Cam, w-okada voice changer, FaceFusion, görüntülü görüşme araçları) sonrası eklenenler:

| Özellik | Uygulama | Not |
|---|---|---|
| Sıvı cam arayüz | `arayuz/tema.py`, `arayuz/ana.py` | macOS 26/27 Liquid Glass'tan esinlenme: canlı degrade zemin, yarı saydam kartlar (üst kenar parlak), hap düğmeler, macOS anahtarları, kenar çubuğu. macOS 27'deki saydamlık kaydırıcısı "Cam saydamlığı" olarak var. Windows 11'de koyu başlık, yuvarlak köşe, isteğe bağlı Acrylic. |
| Uygulama içi kurulum | `core/kurulum.py`, `arayuz/kurulum_sayfa.py` | Sanal kamera: Unity Capture DLL indirilir, `regsvr32` tek UAC penceresiyle (ShellExecuteEx runas) çalıştırılır, sonuç beklenir. Durumlar kayıt defterinden okunur. ROCm kurulumu QProcess ile, çıktısı sayfada. |
| Arka plan | `video/arka_plan.py` | MODNet (Apache 2.0) sabit şekil 288×512, `blobFromImage` ön işleme, zamansal yumuşatma, `blendLinear` birleştirme: ~10 ms/kare. Bulanık / görsel / düz renk. |
| Kısayollar + tepsi | `arayuz/kisayol.py` | `RegisterHotKey` + Qt yerel olay süzgeci: pencere arka plandayken de çalışır. Çalışırken kapatılan pencere tepsiye iner. |
| Kayıt stüdyosu | `arayuz/studyo.py` | 40 Türkçe okuma cümlesi (bu proje için yazıldı), seviye/kırpılma uyarıları, kademe hedef süresi; görüntüde 10 adımlı poz dizisi tek MP4. Bitince profil akışı. |
| Filigran doğrulama | `core/filigran.py: dosyayi_incele`, `arayuz/dogrula.py` | Resim, video (40 kare medyanı) ve ses (ilk 30 sn). Ses imzası v0.2'de zamana bağlı hâle getirildi (VB-Cable'ın 44.1 kHz dönüşümüne dayanıklı). |
| Profil paketleri | `core/paket.py` | `.alprofil` zip: kullanım dosyaları + profil.json; eğitim ara dosyaları ve kaynak yollar hariç. İçe aktaran yeni rıza beyanı verir, önceki beyan `onceki_rizalar`da kalır. Zip-slip korumalı. |
| Demo karakter | `core/demo.py`, `tools/demo_*.py` | Kurgusal "Nova": yüz = 3 sentetik yüzün kimlik ortalaması (100 kaynağa uygulanıp 96 foto), ses = Kokoro-82M 3 ses karışımı, 45 dk. Ses Profesyonel, yüz Detaylı kademe. |

Bu sürümde düzeltilenler: ses indeksleme uzun kayıtlarda k-means++ yüzünden onlarca dakika sürüyordu (rastgele başlangıç + alt örnekleme ile ~1 dk). Yarıda kalan eğitim `--devam` ile indekssiz sürüyordu (artık eksikse oluşturuluyor).

## 0.1 v0.2 Kararları (kullanıcı geri bildirimi sonrası — diğer bölümlerden önceliklidir)

1. **Tüm donanımda çalışma.** Çıkarım katmanı (`alterlive/runtime`) ONNX Runtime üzerinde bir "sağlayıcı seçici"dir:
   `TensorRT → CUDA (NVIDIA)` · `DirectML (AMD / NVIDIA / Intel, Windows)` · `MIGraphX/ROCm (AMD, ileride)` · `CoreML (macOS, ileride)` · `CPU (her yerde)`.
   Uygulama açılışta kartı tanır, en hızlı uygun sağlayıcıyı seçer; Ayarlar'dan elle değiştirilebilir. Eğitim katmanı PyTorch'tur ve aynı mantıkla `cuda → rocm → directml → cpu` sırasıyla cihaz seçer. Böylece **aynı kod AMD'de de NVIDIA'da da çalışır**; NVIDIA'da CUDA/TensorRT ile daha da hızlı olur.
2. **Kendi mimarimiz.** Tüm boru hattı kodu (tespit çıktısının çözülmesi, hizalama, yapıştırma, maskeler, ses akışı, SOLA, eğitim döngüleri, model mimarileri) bu projede yazılır. Referans projelerden yalnızca **mantık** alınır. Dışarıdan sadece **önceden eğitilmiş ağırlıklar** gelir (yüz tespiti, ArcFace, swapper, ContentVec, RMVPE, RVC temel ağırlıkları) — bunları sıfırdan eğitmek milyonlarca örnek ve aylar ister. Kod lisansı: MIT (öneri), ağırlık lisansları `docs/MODEL_LISANSLARI.md`'de ayrıca listelenir.
3. **Eğitim kademeleri.**

   | | Yüz | Ses |
   |---|---|---|
   | Kademe 1 | **Anında** — eğitim yok; çoklu fotoğraftan kimlik profili (saniyeler) | **Hızlı** — 3–10 dk ses, kısa ince ayar (15–40 dk) |
   | Kademe 2 | **Hızlı eğitim** — kişiye özel model, 128px, 1–3 saat | **Standart** — 10–30 dk ses (1–3 saat) |
   | Kademe 3 | **Detaylı eğitim** — kişiye özel model, 224/256px, maske eğitimi, 8–24+ saat | **Profesyonel** — 30–60+ dk ses, sıkı temizlik, uzun eğitim (4–12 saat) |

   Kademeler aynı kodun farklı ön ayarlarıdır (veri miktarı, çözünürlük, epoch/iterasyon, artırma, temizlik eşikleri). Kullanıcı "Gelişmiş" altında tek tek değerleri de değiştirebilir. Eğitim her an durdurulup devam ettirilebilir (checkpoint).
4. **Uygulamadan bağımsız sanal cihazlar.** Çıktı sisteme **sanal kamera** ve **sanal mikrofon** olarak verilir; Zoom, Discord, Teams, Meet, OBS vb. her uygulamada kamera/mikrofon listesinden seçilir.
   - Sanal kamera: DirectShow sanal kamera sürücüsü (MIT lisanslı Unity Capture filtresi, kendi cihaz adımızla kayıtlı) — OBS kuruluysa OBS Virtual Camera da kullanılabilir. İleride: Windows 11'in yerleşik `MFCreateVirtualCamera` API'si ile kendi sürücüsüz kameramız.
   - Sanal mikrofon: VB-Audio Virtual Cable (ücretsiz). Sürücü imzalama gerektiği için kendi ses sürücümüzü yazmıyoruz.
5. **Rıza ve filigran.** Profil oluşturmadan ve eğitimden önce kullanıcı **Rıza ve Sorumluluk Sözleşmesi**'ni okuyup adını yazarak onaylar; onay (ad, tarih, profil, dosya özetleri) profille birlikte saklanır. Görünür filigran varsayılan açıktır; görünmez filigran her zaman açıktır. Görüntüde 160x90 bloklu parlaklık deseni kullanılır. Seste zamana bağlı (saniyede 3000 parça) yayılmış spektrumlu imza kullanılır; genliği sessizlikte -60 dBFS, konuşmada sesin ~36 dB altıdır. Ses tespiti kaydı 12 kHz'e çevirir ve tüm kaymaları FFT ile tarar; bu sayede VB-Cable'ın 44.1 kHz dönüşümü ve Opus 32 kbps sonrasında da imza bulunur.
6. **Kayıt rehberleri:** `docs/KAYIT_REHBERI_SES.md`, `docs/KAYIT_REHBERI_GORUNTU.md`.

---

## 1. Mevcut Donanım (otomatik tespit edildi)

| Bileşen | Değer | Etkisi |
|---|---|---|
| GPU | **AMD Radeon RX 9070 XT, 16 GB** (RDNA4, gfx1201) | **CUDA yok.** Çıkarım için ONNX Runtime + **DirectML** (veya Windows ML / MIGraphX EP). Eğitim için PyTorch-ROCm (Windows) veya WSL2. |
| CPU | Intel i9-14900K (24 çekirdek) | Ses modelini CPU'da çalıştırmak bile mümkün → GPU'yu görüntüye bırakabiliriz |
| RAM | 96 GB | Eğitim/ön işleme için bol |
| Kamera | Microsoft LifeCam HD-3000 (720p @ 30fps) | 30 fps → kare aralığı 33 ms, gecikmenin taban sınırı |
| Sanal ses | **VB-Audio Cable + VoiceMeeter kurulu** | Sanal mikrofon hazır: çıktı → `CABLE Input`, uygulamalar `CABLE Output`'u mikrofon seçer |
| Python | 3.10.6 | Uygun (3.10/3.11 hedeflenecek) |

> **Kritik not:** Açık kaynak projelerin neredeyse tamamı NVIDIA/CUDA + TensorRT varsayıyor. Bizim tasarım baştan **AMD/DirectML öncelikli** olacak. İlk iş, bu kartta gerçek FPS/gecikme ölçümü yapmak (Faz 0).

---

## 2. Açık Kaynak Araştırması

### 2.1 Görüntü — Gerçek zamanlı yüz değiştirme

| Proje | Yaklaşım | Gerçek zamanlı | AMD | Lisans | Değerlendirme |
|---|---|---|---|---|---|
| [Deep-Live-Cam](https://github.com/hacksider/deep-live-cam) | Tek resim → inswapper_128 + opsiyonel GFPGAN | Evet (webcam) | DirectML | AGPL-3.0 (kod) | En popüler. Tek resim kullanır, çok resimden "ortalama kimlik" çıkarmaz. Enhancer açıkken FPS ciddi düşer (bir raporda ~15 fps → ~5 fps). Referans mimari olarak çok değerli. |
| [FaceFusion](https://github.com/facefusion/facefusion) | Modüler: tespit, landmark, swapper (inswapper, **hyperswap_1a/1b/1c_256**, simswap…), enhancer, maske | Webcam önizleme var, asıl odak dosya işleme | DirectML | OpenRAIL-AS (kod) | En kaliteli ve en temiz model zinciri. Hyperswap 256px → inswapper'dan keskin. Model seçimi için referans alacağız. |
| [DeepFaceLive](https://github.com/iperov/DeepFaceLive) + DeepFaceLab | **Kişiye özel eğitilmiş model** (DFM) | Evet | DX12 sürümü var (NVIDIA sürümünden yavaş) | GPL-3.0 | En yüksek benzerlik; ama iyi model için **3–10 gün eğitim** gerekir. Faz 7 (opsiyonel yüksek kalite modu) için aday. |
| [LivePortrait](https://github.com/KwaiVGI/LivePortrait) / [FasterLivePortrait](https://github.com/warmshao/FasterLivePortrait) | Yüz değiştirme değil: **hedefin fotoğrafını senin mimiklerinle canlandırma** | RTX 3090 + TensorRT'de 30+ fps; ONNX'te çok daha yavaş | Zor (TensorRT bağımlı) | MIT (kod) | Saç/kafa şekli dahil "tüm kafa" hedefe ait olur. Fakat kafa hareketi/arka plan sınırlı, AMD'de hızlı değil. Alternatif mod olarak not edildi. |
| [ReSwapper](https://github.com/somanchiu/ReSwapper) | inswapper'ın açık yeniden üretimi (eğitim kodu dahil) | Evet | ONNX | Lisansı belirsiz | İleride kendi swapper'ımızı eğitmek/ince ayar yapmak için temel olabilir. |

**Lisans uyarısı:** `inswapper_128` ve `hyperswap` ağırlıkları **yalnızca ticari olmayan araştırma** kullanımına açık (InsightFace ticari lisans satıyor). Kişisel/yerel kullanımda sorun değil; **ticari ürün** olacaksa farklı yol gerekir (bkz. Soru 3).

**Sonuç (görüntü):** Deep-Live-Cam/FaceFusion'ın **kanıtlanmış model zincirini** (SCRFD → 2dfan/106 landmark → inswapper/hyperswap → maske → yapıştırma) sıfırdan, düşük gecikme için yeniden yazacağız. Farkımız: (a) çoklu resim/videodan **sağlam kimlik profili**, (b) AMD/DirectML'e göre optimize edilmiş, kare düşüren boru hattı, (c) ses ile senkron.

### 2.2 Ses — Gerçek zamanlı ses dönüştürme

| Proje | Yaklaşım | Gecikme | Veri ihtiyacı | Lisans | Değerlendirme |
|---|---|---|---|---|---|
| [RVC](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) / [Applio](https://github.com/IAHispano/Applio) | Hedef kişiye **eğitilen** model; ContentVec içerik + RMVPE/FCPE perde + FAISS indeks | ~150–250 ms (blok boyutuna bağlı) | 10–30+ dk temiz ses (önerilen ~30 dk) | MIT | **Ana yol.** Topluluk standardı, en iyi kalite/hız dengesi. Perde eğrisi, ritim, duygu kaynaktan (senden) gelir → "aynı duygu ve tonla" isteği doğal olarak karşılanır. ONNX'e aktarılabilir. |
| [w-okada voice-changer](https://github.com/w-okada/voice-changer) | RVC vb. modelleri gerçek zamanlı çalıştıran istemci | Gecikme = buffer + chunk | — | MIT | Gerçek zamanlı ses G/Ç, SOLA çapraz geçiş, chunk ayarı için **referans uygulama**. |
| [Seed-VC](https://github.com/Plachtaa/seed-vc) | **Sıfır-atış** (eğitimsiz), 1–30 sn referans ses, difüzyon | ~300 ms algoritma + ~100 ms cihaz (RTX 3060 laptop'ta ~430 ms toplam) | 1–30 sn | GPL-3.0 | Eğitimsiz hızlı mod için iyi; ama gecikmesi yüksek ve CUDA odaklı. |
| [MeanVC2](https://github.com/ASLP-lab/MeanVC2) (2026) | Sıfır-atış, akışlı (streaming), flow-matching | **40 ms chunk ile ~110 ms ilk paket**; tek CPU çekirdeğinde RTF < 0.63; 18M parametre | Kısa referans | Apache-2.0 | **Çok umut verici:** düşük gecikme + CPU'da çalışır + ticari kullanıma uygun lisans. Yeni olduğu için bizim kartta/Türkçe ile test edilmeli. |
| [LLVC](https://github.com/KoeAI/LLVC) | Çok küçük, CPU'da <20 ms | <20 ms | Hedefe eğitim gerekir | MIT | Gecikme rekoru ama kalite/benzerlik RVC'nin gerisinde. |

**Sonuç (ses):** İki katmanlı motor:
- **Hızlı Profil (sıfır-atış):** MeanVC2 (ilk aday) — dosyaları verir vermez dakikalar içinde kullanılabilir.
- **Kaliteli Profil (eğitimli):** RVC v2 (Applio eğitim hattı), ONNX'e aktarılıp kendi gerçek zamanlı motorumuzda çalıştırılır.

### 2.3 Altyapı bileşenleri

| İhtiyaç | Seçim | Not |
|---|---|---|
| Çıkarım motoru | `onnxruntime-directml` (FP16) | DirectML "bakım modunda" ama kararlı ve RX 9070 XT'de çalışıyor. Yedek: Windows ML + AMD **MIGraphX EP** (aktif geliştiriliyor). Soyutlama katmanı ile ikisi de takılabilir. |
| Eğitim (RVC) | PyTorch ROCm (AMD'nin Windows tekerlekleri, ROCm 7.2 RX 9070 XT'yi listeliyor) → yedek: WSL2 + ROCm → yedek: CPU | RDNA4 Windows kurulumunda sorun raporları var; Faz 0'da doğrulanacak. |
| Kamera girişi | OpenCV (MSMF/DSHOW, MJPG) ayrı iş parçacığı | |
| Sanal kamera | `pyvirtualcam` → OBS Virtual Camera (OBS 28+) veya Unity Capture | |
| Ses G/Ç | `sounddevice` (WASAPI, düşük gecikme) | Giriş: gerçek mikrofon; çıkış: `CABLE Input` (VB-Cable) |
| Arayüz | PySide6 (Qt) | |
| Vektör arama | `faiss-cpu` | RVC indeksi |
| Ön işleme | Demucs/UVR (vokal ayırma), Silero VAD, ECAPA konuşmacı vektörü, SCRFD/ArcFace | Hepsi yerel |

---

## 3. "Anatomi Çıkarma" — Teknik olarak ne demek?

### 3.1 Yüz Profili (Adım 1)

Modern yüz değiştiriciler hedef yüzü bir **kimlik vektörü** (ArcFace, 512 boyutlu) olarak alır. "Anatomi" = bu vektör + yüzü doğal oturtmak için yardımcı istatistikler. Tek resim yerine çok resim/video kullanmak kimliği **çok daha kararlı ve benzer** yapar.

```
Girdi: resimler + videolar
  │
  ├─ Video → kare örnekleme (ör. 2–5 fps, sahne değişimi algılama)
  ├─ Yüz tespiti (SCRFD-10g)           → tüm yüzler
  ├─ Kimlik vektörü (ArcFace w600k_r50) → her yüz için 512-d
  ├─ Kümeleme (cosine + DBSCAN)         → kişileri ayır; kullanıcı hedef kümeyi seçer
  ├─ Kalite filtresi                    → bulanıklık (Laplacian), boyut, poz (yaw/pitch),
  │                                       göz kapalı/örtülü yüz, aşırı ışık
  ├─ Aykırı değer atma                  → kümenin merkezine uzak olanlar
  └─ Profil üretimi
       • identity.npy  : kaliteyle ağırlıklı, normalize ortalama kimlik vektörü
       • pose_bank/    : farklı pozlardan en iyi hizalı yüz kırpıntıları (önizleme / gelecekte eğitim)
       • skin.json     : LAB uzayında ten rengi ortalama/sapma (renk eşleme için)
       • landmarks.json: ortalama yüz geometrisi (106 nokta)
       • meta.json     : kaynak dosyalar, örnek sayısı, kalite skoru, rıza kaydı
```

Kalite göstergesi: profildeki yüzlerin kimlik vektörlerinin merkeze ortalama cosine benzerliği. Arayüzde "Profil gücü: %87" gibi gösterilir; düşükse kullanıcıdan daha fazla/daha net görüntü istenir.

**İleri seviye (Faz 7):** `pose_bank` + video karelerinden kişiye özel model eğitimi (DeepFaceLab tarzı veya swapper ince ayarı) → benzerlik belirgin artar, ama saatler/günler sürer.

### 3.2 Ses Profili (Adım 2)

Ses dönüştürmede "anatomi" = **tını** (ses rengi: gırtlak/ağız boşluğu rezonansları) + **perde aralığı**. Kelimeler, ritim, vurgu, duygu **senin konuşmandan** alınır; sadece tını hedefe çevrilir ve perde hedefin aralığına kaydırılır. Bu, "aynı duygu ve tonla" isteğini karşılar.

```
Girdi: ses dosyaları (mp3/wav/m4a, video sesleri de olabilir)
  │
  ├─ Dönüştürme: mono, 48 kHz → 40 kHz/16 kHz
  ├─ Vokal ayırma (Demucs / MDX)        → müzik/gürültü temizliği
  ├─ Gürültü azaltma (opsiyonel)
  ├─ VAD ile bölme (Silero)             → 2–12 sn'lik konuşma parçaları
  ├─ Konuşmacı ayrıştırma (ECAPA + kümeleme) → sadece hedef konuşmacı
  ├─ Ses seviyesi normalizasyonu (LUFS)
  ├─ Analiz → voice_stats.json
  │     • F0 medyanı, aralığı (yarı ton), vibrato
  │     • konuşmacı vektörü (ECAPA) – benzerlik ölçümü için
  │     • toplam temiz süre, SNR tahmini
  ├─ Mod A (Hızlı): en iyi 10–30 sn referans → MeanVC2 tını vektörü
  └─ Mod B (Kaliteli): RVC v2 eğitimi (ContentVec + RMVPE)
        → model.onnx + index.faiss  (40k, ~200–400 epoch)
```

**Otomatik perde kaydırma:** Kullanıcı bir kere 20–30 sn konuşarak kendi sesini kalibre eder. Kaydırma = `12 · log2(F0_hedef_medyan / F0_kullanıcı_medyan)` yarı ton. Böylece erkek→kadın gibi dönüşümlerde ton doğal kalır; elle ince ayar slider'ı olur.

---

## 4. Sistem Mimarisi

### 4.1 Süreç yapısı

Python GIL'i ses ve görüntüyü birbirine kilitlemesin diye **ayrı süreçler**:

```
┌───────────────────────── Ana Süreç (PySide6 UI + Orkestratör) ─────────────────────────┐
│  Profil yönetimi · Cihaz seçimi · Aç/Kapa · Metrikler · A/V senkron ayarı               │
└───────────────┬───────────────────────────────────────────────┬─────────────────────────┘
                │ kontrol (Queue)  /  önizleme (shared memory)  │ kontrol (Queue)
┌───────────────▼──────────────── Görüntü Süreci ──────┐ ┌─────▼──────────── Ses Süreci ─────────────┐
│ T1 Yakalama → T2 Çıkarım (GPU) → T3 Çıkış (vcam)     │ │ WASAPI giriş callback → halka tampon      │
│   kuyruk boyutu = 1, eski kare atılır                │ │ İşçi: blok → F0 + içerik → model → SOLA   │
│                                                       │ │ WASAPI çıkış → CABLE Input (sanal mik.)   │
└──────────────────────────────────────────────────────┘ └───────────────────────────────────────────┘
```

Profil oluşturucular (yüz/ses) ayrı arka plan işleri olarak çalışır; canlı moddan bağımsızdır.

### 4.2 Görüntü boru hattı (kare başına)

```
Kamera (720p MJPG)
  → [Tespit] SCRFD-2.5g @320px — her N karede bir (ör. 3), arada takip
  → [Takip]  landmark tabanlı + One-Euro filtresi (titreme önleme)
  → [Hizalama] 5 nokta → afin dönüşüm → 128/256px yüz
  → [Değiştirme] inswapper_128 (hızlı) | hyperswap_1x_256 (kaliteli)  ← identity.npy
  → [Maske] oval/feather maske + opsiyonel yüz ayrıştırıcı (BiSeNet/XSeg: el, gözlük, saç)
  → [Renk] LAB renk eşleme (kaynak kare ↔ profil teni karışımı)
  → [Opsiyonel İyileştirme] GPEN-BFR-256 / GFPGAN 1.4 — her karede değil, bütçe izin verirse
  → [Yapıştırma] ters afin + alfa karıştırma (GPU'da mümkünse)
  → Sanal kamera + önizleme
```

**Gecikme bütçesi (hedef, 720p):**

| Aşama | Hedef |
|---|---|
| Kamera pozlama + aktarım | ~33 ms (30 fps'de 1 kare) |
| Tespit (her 3 karede) / takip | ~2–5 ms |
| Değiştirme (inswapper FP16, DirectML) | ~8–15 ms |
| Maske + renk + yapıştırma | ~3–6 ms |
| İyileştirme (açıksa) | +10–25 ms |
| Sanal kameraya yazma + tüketici uygulama | ~10–33 ms |
| **Toplam (iyileştirme kapalı)** | **≈ 60–90 ms** |

İlkeler: kuyrukta asla birikme olmaz (her zaman **en yeni kare** işlenir), GPU bellek kopyaları IO binding ile azaltılır, model girişleri sabit boyutlu (DirectML grafik derlemesi bir kez yapılır).

### 4.3 Ses boru hattı (blok başına)

```
Mikrofon (WASAPI, 48 kHz)
  → Gürültü kapısı / VAD (sessizlikte model çalıştırılmaz → sessizlikte uğultu yok)
  → Yeniden örnekleme 16 kHz
  → [Blok] 80–160 ms yeni ses + sol bağlam (geçmiş) penceresi
  → [Perde] RMVPE (kaliteli) | FCPE (hızlı) → F0 + otomatik yarı ton kaydırma
  → [İçerik] ContentVec/HuBERT (ONNX)
  → [İndeks] FAISS ile hedef tını özellikleri karıştırma (index_rate)
  → [Sentez] RVC üretici (ONNX)  |  Mod A: MeanVC2 akışlı model
  → [SOLA] çapraz geçiş (~20–40 ms) → blok sınırlarında çatırtı yok
  → Hacim zarfı eşleme (giriş enerjisini taklit eder → vurgu/duygu korunur)
  → CABLE Input (VB-Cable) → Discord/Zoom/OBS'de "CABLE Output" mikrofon
```

**Gecikme bütçesi (hedef):**

| Aşama | RVC modu | MeanVC2 modu |
|---|---|---|
| Blok boyutu | 80–160 ms | 40 ms |
| Model çıkarımı | 20–50 ms | ~25 ms (CPU) |
| SOLA / sağ bağlam | ~20–40 ms | ~40 ms |
| Cihaz tamponları (WASAPI) | ~20 ms | ~20 ms |
| **Toplam** | **≈ 150–250 ms** | **≈ 110–130 ms** |

**GPU paylaşımı:** Görüntü ve ses aynı GPU'yu kullanırsa ses takılabilir. Çözüm sırası: (1) ses modelini CPU'da çalıştırma seçeneği (i9-14900K yeterli olabilir), (2) ses sürecine ayrı DirectML cihazı ve yüksek öncelik, (3) ölçüm tabanlı otomatik seçim.

### 4.4 A/V senkronizasyon

Ses (~150 ms) görüntüden (~80 ms) yavaş olacağı için dudak senkronu kayar. Çözüm: **görüntüyü ses gecikmesine eşitlemek** için ayarlanabilir kare geciktirme tamponu (varsayılan: ölçülen ses gecikmesi − görüntü gecikmesi). Arayüzde "Senkron ofseti (ms)" slider'ı + "otomatik" seçeneği.

---

## 5. Kullanıcı Arayüzü

**Sekme 1 — Profiller**
- *Yeni Yüz Profili:* dosya/klasör sürükle-bırak → işleme → bulunan kişiler küçük resimlerle listelenir → hedef seçilir → kalite skoru + örnek yüzler → kaydet.
- *Yeni Ses Profili:* ses dosyaları → temizleme önizlemesi (dinle) → konuşmacı seçimi → "Hızlı Profil oluştur" (dakikalar) / "Eğit (kaliteli)" (saatler, ilerleme çubuğu, epoch, kayıp grafiği).
- Her profil için zorunlu **rıza beyanı** alanı (bkz. Bölüm 8).

**Sekme 2 — Canlı**
- Açılır listeler: Yüz Profili, Ses Profili, Kamera, Mikrofon, Ses çıkışı.
- Büyük düğmeler: **[Görüntü AÇ/KAPA]** **[Ses AÇ/KAPA]** + kısayol tuşları.
- Önizleme (orijinal / dönüştürülmüş yan yana).
- Kalite ↔ Hız ön ayarları: *Ultra Düşük Gecikme / Dengeli / Kalite*.
- Ayarlar: perde kaydırma, index oranı, maske yumuşaklığı, iyileştirme, senkron ofseti.
- Canlı metrikler: FPS, görüntü gecikmesi (ms), ses gecikmesi (ms), GPU/CPU kullanımı.

**Sekme 3 — Ayarlar:** çalışma motoru (DirectML / MIGraphX / CPU), model yolları, filigran, kayıt.

---

## 6. Proje Yapısı

```
AlterLive/
├─ docs/                     # bu doküman, kararlar, benchmark sonuçları
├─ app/
│  ├─ main.py                # giriş noktası
│  ├─ ui/                    # PySide6 pencereleri
│  ├─ core/                  # config, profil depolama, IPC, zamanlama/metrik, log
│  ├─ runtime/               # ONNX oturum fabrikası (DirectML/MIGraphX/CPU soyutlaması)
│  ├─ video/
│  │  ├─ capture.py  detector.py  tracker.py  aligner.py
│  │  ├─ swapper.py  masker.py  color.py  enhancer.py  blender.py
│  │  ├─ vcam.py     pipeline.py
│  ├─ audio/
│  │  ├─ devices.py  vad.py  resample.py  f0.py  content.py
│  │  ├─ rvc.py  meanvc.py  sola.py  pipeline.py
│  └─ builders/
│     ├─ face_profile.py     # Adım 1
│     ├─ voice_dataset.py    # Adım 2 - veri hazırlama
│     └─ voice_train.py      # Adım 2 - RVC eğitimi (Applio çekirdeği)
├─ models/                   # indirilen ONNX ağırlıkları (git'e girmez)
├─ profiles/                 # face/<ad>/, voice/<ad>/
├─ tools/                    # model indirme, benchmark, ONNX dönüştürme
└─ tests/
```

---

## 7. Yol Haritası

| Faz | İçerik | Çıktı / Kabul kriteri |
|---|---|---|
| **0** | Ortam: venv, onnxruntime-directml, model indirme; **benchmark** (inswapper/hyperswap/RVC ONNX bu GPU'da); PyTorch-ROCm Windows kurulum denemesi | Ölçüm tablosu: model başına ms. Hangi modelin bütçeye sığdığı kesinleşir |
| **1** | Görüntü MVP: webcam → tek resimle değiştirme → sanal kamera | Zoom/OBS'de 25+ fps, < 100 ms |
| **2** | Yüz Profili oluşturucu (çoklu resim/video, kümeleme, kalite, ortalama kimlik, ten rengi) | Profil gücü skoru; tek resme göre daha kararlı benzerlik |
| **3** | Ses MVP: hazır bir RVC ONNX modeli ile gerçek zamanlı dönüşüm → VB-Cable, SOLA | Çatırtısız, < 250 ms |
| **4** | Ses Profili oluşturucu: veri temizleme + RVC eğitimi + MeanVC2 hızlı mod + otomatik perde | Kendi verinle eğitilmiş model canlıda çalışıyor |
| **5** | Arayüz (PySide6), profil yönetimi, A/V senkron, ön ayarlar | Uçtan uca tek uygulama |
| **6** | Optimizasyon: FP16, IO binding, tespit atlama, takip, CPU/GPU dağılımı, enhancer kadansı | Ölçülmüş gecikme düşüşü |
| **7** *(ops.)* | Kişiye özel yüz modeli eğitimi (yüksek benzerlik modu), LivePortrait "tüm kafa" modu | — |

---

## 8. Sorumlu Kullanım ve Hukuk (tasarıma gömülü)

Bu teknoloji (deepfake) dolandırıcılık ve kimliğe bürünme için yaygın şekilde kötüye kullanılıyor. Uygulamaya şu güvenceleri koyacağım:

1. **Rıza kaydı:** Her profil oluşturulurken "Bu kişinin açık rızası var / bu benim kendi yüzüm-sesim / bu kurgusal bir karakter" beyanı ve profil meta verisine kaydı.
2. **Görünür filigran** (varsayılan açık, köşede küçük "AI" etiketi) ve görünmez filigran (ses + görüntü).
3. **Yerel ve kapalı:** Ağ erişimi yok, telemetri yok, profiller yalnızca diskte.

Türkiye'de ilgili mevzuat: yüz ve ses biyometrik veri → **KVKK md. 6** (özel nitelikli kişisel veri, açık rıza gerekir); başkasının kimliğine bürünerek menfaat sağlama → **TCK 158** (nitelikli dolandırıcılık, bilişim sistemleri aracılığıyla); kişilik hakları → **TMK 24**. Kendi yüzün/sesin, rızası alınmış kişiler veya kurgusal/üretilmiş karakterler için sorun yok; **rızası olmayan gerçek bir kişiyi taklit etmek için bu yazılımı geliştirmeye yardım etmeyeceğim.**

---

## 9. Riskler

| Risk | Olasılık | Önlem |
|---|---|---|
| DirectML'de modeller beklenenden yavaş | Orta | Faz 0 benchmark; MIGraphX EP denemesi; daha küçük modeller; çözünürlük düşürme |
| RX 9070 XT'de PyTorch-ROCm Windows kurulumu sorunlu (RDNA4 tekerlek raporları var) | Orta-Yüksek | WSL2 + ROCm; olmazsa RVC eğitimi CPU'da (yavaş) veya sadece sıfır-atış mod |
| GPU paylaşımında ses takılması | Orta | Ses modelini CPU'ya alma; süreç önceliği |
| Tek açıdan resimler → profil zayıf | Orta | Kalite skoru + kullanıcıya eksik poz uyarısı |
| Türkçe'de sıfır-atış ses kalitesi düşük | Orta | RVC eğitimli mod (dilden bağımsız içerik özellikleri) |
| Model lisansları (inswapper/hyperswap ticari değil) | Kesin | Kişisel kullanım; ticari ise lisans/alternatif |

---

## 10. Kaynaklar

- Deep-Live-Cam — https://github.com/hacksider/deep-live-cam
- FaceFusion — https://github.com/facefusion/facefusion
- DeepFaceLive — https://github.com/iperov/DeepFaceLive
- FasterLivePortrait — https://github.com/warmshao/FasterLivePortrait
- ReSwapper — https://github.com/somanchiu/ReSwapper
- InsightFace model lisansı — https://www.insightface.ai/services/models-commercial-licensing
- RVC WebUI — https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI
- Applio — https://github.com/IAHispano/Applio
- w-okada voice-changer — https://github.com/w-okada/voice-changer
- Seed-VC — https://github.com/Plachtaa/seed-vc
- MeanVC2 — https://huggingface.co/ASLP-lab/MeanVC2
- LLVC (Low-latency Real-time VC on CPU) — https://arxiv.org/pdf/2311.00873
- AMD PyTorch on Windows (ROCm 7.2) — https://www.amd.com/en/resources/support-articles/release-notes/RN-AMDGPU-WINDOWS-PYTORCH-7-2.html
- ROCm Windows uyumluluk — https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/windows/windows_compatibility.html
- ONNX Runtime MIGraphX EP — https://onnxruntime.ai/docs/execution-providers/MIGraphX-ExecutionProvider.html
- Windows ML — https://learn.microsoft.com/windows/ai/new-windows-ml/overview
- pyvirtualcam — https://github.com/letmaik/pyvirtualcam
