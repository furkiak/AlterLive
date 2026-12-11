<p align="center">
  <img src="docs/gorseller/kapak.png" alt="AlterLive: real-time face and voice, live speech translation and subtitles, all on your PC" width="100%">
</p>

<p align="center">
  <a href="https://github.com/furkiak/AlterLive/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/furkiak/AlterLive/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/furkiak/AlterLive/releases"><img alt="Sürüm" src="https://img.shields.io/github/v/release/furkiak/AlterLive?label=s%C3%BCr%C3%BCm&color=8e3bd1"></a>
  <a href="LICENSE"><img alt="Lisans: MIT" src="https://img.shields.io/badge/lisans-MIT-blue"></a>
  <img alt="Python 3.10–3.12" src="https://img.shields.io/badge/python-3.10%E2%80%933.12-3776AB?logo=python&logoColor=white">
  <img alt="Windows 10/11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white">
  <img alt="AMD, NVIDIA, Intel, CPU" src="https://img.shields.io/badge/GPU-AMD%20%7C%20NVIDIA%20%7C%20Intel%20%7C%20CPU-555">
  <img alt="İnternetsiz çalışır" src="https://img.shields.io/badge/bulut-yok-2ea44f">
  <a href="#english"><img alt="English" src="https://img.shields.io/badge/README-English-lightgrey"></a>
</p>

<p align="center">
  <b>Yerel, gerçek zamanlı yüz ve ses dönüştürme · anında konuşma çevirisi · dinlediğin her şeye Türkçe altyazı</b><br>
  Hepsi bilgisayarında çalışır. Hesap, bulut ve telemetri yoktur; internet yalnızca modeller inerken gerekir.
</p>

<p align="center">
  <a href="#kurulum">Kurulum</a> ·
  <a href="#kullanım">Kullanım</a> ·
  <a href="docs/KULLANIM_KILAVUZU.md">Kullanım kılavuzu</a> ·
  <a href="#performans">Performans</a> ·
  <a href="CHANGELOG.md">Değişiklikler</a> ·
  <a href="#english">English</a>
</p>

> [!IMPORTANT]
> **Sorumlu kullanım:** Yalnızca kendi yüzünü ve sesini, açık rızası olan kişilerinkini veya kurgusal karakterleri kullan. Uygulama ilk açılışta [Rıza ve Sorumluluk Sözleşmesi](docs/RIZA_SOZLESMESI.md)'ni onaylatır, her profil için rıza beyanı alır ve çıktıya görünür ("AI") ve görünmez filigran ekler. Bir dosyanın bu araçla üretilip üretilmediği **Filigran doğrula** sayfasından denetlenir.

## Ne yapar?

| | |
|---|---|
| 🧑 **Yüz modeli eğit** | Fotoğraf ve videolardan bir yüz profili çıkar, istersen kişiye özel modelle keskinleştir. Nasıl yapılacağı uygulamanın içindeki **Rehber**'de. |
| 🎙️ **Ses modeli eğit** | Uygulamanın gösterdiği 125 maddelik metni oku (~12 dk), sesini Hızlı, Standart veya Profesyonel kademede eğit. |
| 🎥 **Canlı dönüştür** | Kameran ve mikrofonun seçtiğin yüze ve sese döner. Zoom, Discord, Teams, Meet ve OBS'te sanal kamera ve sanal mikrofon olarak görünür. |
| 🌍 **Başka dilde konuş** | Türkçe konuş, 18 dilden birinde **eğittiğin sesle ve kendi tonunla** duyul. Kendi sesini eğittiysen kendi sesinle Rusça konuşursun. |
| 💬 **Dinlediğini oku** | Hoparlörden çıkan her konuşmanın Türkçe altyazısı ekranda: video, toplantı, yayın, oyun. Döküm SRT olarak kaydedilebilir. |

<table>
  <tr>
    <td width="50%"><img src="docs/gorseller/ekran_canli.png" alt="Canlı sayfası: kurgusal Nova yüzüne dönüşüm ve İngilizce çeviri"><br><sub><b>Canlı:</b> yüz ve ses dönüşümü, Türkçe konuşmanın İngilizce çevirisi ve dökümü</sub></td>
    <td width="50%"><img src="docs/gorseller/ekran_altyazi.png" alt="Altyazı sayfası: İngilizce videonun Türkçe altyazısı ve dökümü"><br><sub><b>Altyazı:</b> bilgisayardan çıkan sesin Türkçe altyazısı, SRT olarak kaydedilebilen döküm</sub></td>
  </tr>
  <tr>
    <td><img src="docs/gorseller/ekran_ses_profilleri.png" alt="Ses profilleri sayfası"><br><sub><b>Ses profilleri:</b> eğitim kademeleri, durdur ve devam et, profil paketleri</sub></td>
    <td><img src="docs/gorseller/ekran_rehber.png" alt="Uygulama içi rehber"><br><sub><b>Rehber:</b> model eğitimi, kayıt rehberi ve okuma metni uygulamanın içinde</sub></td>
  </tr>
</table>

<sub>Görsellerdeki "kamera" yüzü StyleGAN ile üretilmiş, gerçek olmayan bir kişidir; dönüştüğü yüz kurgusal demo karakter Nova'dır. Çeviri ve altyazı metinleri uygulamanın kendi modellerinin çıktısıdır. Görseller `tools/tanitim_gorselleri.py` ile üretilir.</sub>

## Nasıl çalışır?

```mermaid
flowchart LR
    subgraph Görüntü
        K[Kamera] --> T[Yüz tespiti<br>SCRFD] --> D[Yüz değiştirme<br>inswapper / hyperswap] --> O[Kişiye özel<br>iyileştirici] --> F1[Filigran] --> SK[Sanal kamera]
    end
    subgraph Ses
        M[Mikrofon] --> I[İçerik + perde<br>ContentVec, RMVPE] --> S[Ses modeli<br>RVC uyumlu] --> F2[Filigran] --> SM[Sanal mikrofon]
    end
    subgraph Çeviri
        M --> W[Whisper turbo] --> MT[opus-mt<br>TR→EN→hedef] --> TTS[Supertonic 3<br>GPU] --> TON[Ton aktarımı] --> S
    end
    subgraph Altyazı
        H[Hoparlör<br>WASAPI loopback] --> V[Silero VAD] --> W2[Whisper<br>dil algılama] --> MT2[opus-mt] --> KT[Ekran katmanı<br>+ döküm]
    end
```

Her parça ayrı süreçte çalışır: kamera, ses, çeviri ve altyazı birbirini bekletmez. Modeller ONNX Runtime ile ekran kartında çalışır. AMD, NVIDIA ve Intel kartlarda DirectML, NVIDIA'da isteğe bağlı CUDA/TensorRT kullanılır; ekran kartı yoksa işlemci kullanılır.

## Özellikler

| | |
|---|---|
| **Yüz profili (Anında)** | Resim ve videolardaki yüzleri bulur, kişilere göre kümeler, bulanık ve kötü açılı kareleri eler, kaliteye göre ağırlıklı kimlik vektörü çıkarır. Saniyeler sürer. |
| **Yüz eğitimi (Hızlı / Detaylı)** | Hedefin kendi görüntülerinden kişiye özel bir iyileştirici öğrenir: cilt dokusu, ben, sakal. Işık sahneden, detay modelden alınır. |
| **Ses eğitimi (Hızlı / Standart / Profesyonel)** | Kayıtları temizler, böler, özellikleri çıkarır, temel modelden ince ayar yapar. İstediğin an durdurup devam ettirebilirsin. AMD RX 7000/9000'de ROCm ile ~3 kat hızlı. |
| **Kayıt stüdyosu** | Bölüm bölüm yönergeli okuma metni: doğal okuma, günlük konuşma, sevinç, üzüntü, öfke, fısıltı, perde aralığı. Görüntü için sırayla poz yönergeleri. |
| **Duygu ve tonlama korunur** | Canlı dönüşümde içerik, vurgu ve perde eğrisi senden gelir, yalnızca ses rengi değişir. Perde hedefin aralığına otomatik taşınabilir. |
| **Anında çeviri (18 dil)** | İngilizce, Rusça, Almanca, Fransızca, İspanyolca, İtalyanca, Arapça, Ukraynaca, Felemenkçe, İsveççe, Danca, Fince, Çekçe, Macarca, Romence, Hintçe, Endonezce, Vietnamca. Perde, enerji ve hız çeviriye taşınır. Çevirmen modu ve terim sözlüğü vardır. |
| **Altyazı** | Sistem sesini yakalar, dili algılar, konuşma sürerken canlı gösterir. Tıklamaları geçiren, sürüklenip boyutlanan şeffaf katman. Kulaklık takılınca kendisi geçer. Kökeni: [EchoSub](https://github.com/furkiak/EchoSub). |
| **Döküm** | Altyazı ve çeviri cümleleri zamanlarıyla birikir; SRT ya da metin olarak kaydedilir. Yalnızca bellekte tutulur, sen kaydetmedikçe diske yazılmaz. |
| **Arka plan** | Bulanıklaştır, görselle veya düz renkle değiştir (MODNet portre maskesi). |
| **Kısayollar ve tepsi** | Ctrl+Alt+F görüntü, Ctrl+Alt+V ses, Ctrl+Alt+O tümü, Ctrl+Alt+S başlat/durdur, Ctrl+Alt+A altyazı. Pencere kapatılınca tepside sürer. |
| **Profil paketleri** | Profilleri `.alprofil` olarak dışa ve içe aktar. İçe aktaran kişi kendi rıza beyanını verir. |
| **Filigran** | Görünür "AI" işareti ve her zaman açık, sıkıştırmaya dayanıklı görünmez imza; seste de. |
| **Demo karakter Nova** | Tamamen kurgusal yüz ve ses: kayıt yapmadan hemen dene. |
| **Tanılama raporu** | Hata bildirimine eklenecek rapor. Kişisel bilgiler (profil adları, adın, klasör yolların) çıkarılır. |
| **Sıvı cam arayüz** | Yarı saydam paneller, koyu ve açık tema, saydamlık ayarı. |

## Performans

AMD RX 9070 XT (DirectML), i9-14900K, 720p kamera:

| İşlem | Süre |
|---|---|
| Görüntü, kare başına (Dengeli / Kaliteli) | ~16 ms / ~25–30 ms |
| Ses dönüşümü, uçtan uca (Ultra / Dengeli / Kaliteli) | ~170 / ~220 / ~300 ms |
| Çeviri: konuşma bitişinden çeviri sesinin başlamasına, İngilizce | **medyan 1,10 sn**, en kötü 1,27 sn (0.5.0: 1,77 sn)¹ |
| Çeviri: aynı ölçüm, Rusça (TR→EN→RU) | **medyan 1,34 sn**, en kötü 1,57 sn (0.5.0: 2,09 sn, en kötü 3,44 sn)¹ |
| Altyazı: konuşma bitişinden son altyazıya | ~0,75–1,4 sn; konuşma sürerken ~0,7 sn'de bir kısmi sonuç |
| Seslendirme (Supertonic, cümle parçası başına) | ~90–120 ms GPU (CPU'da 200–800 ms) |
| Uygulamanın açılışı | ~1,2 sn (0.5.0: ~9 sn) |
| Yüz eğitimi | Hızlı ~5–15 dk, Detaylı ~30–90 dk |
| Ses eğitimi (ROCm 7.2) | Hızlı ~30 dk, Standart ~1,7 sa, Profesyonel ~4 sa |

<sub>¹ Süreç içi ölçüm, 10 Türkçe cümle, demo ses profili. Sanal ses kablosunun tamponu eklenmez; 0.5.0'da gerçek cihaz yolu bu ölçüme ~0,25 sn ekliyordu. Türkçede fiil sonda olduğu için çeviri cümle bitince başlar.</sub>

## Kurulum

**Gereksinimler:** Windows 10/11, Python 3.10–3.12, ~10 GB boş disk (sanal ortam, temel modeller ve bir çeviri dili). Ekran kartı önerilir: AMD, NVIDIA veya Intel.

1. **Depoyu indir.** Demo karakterin paketleri (~110 MB) Git LFS ile tutulur:

   ```powershell
   git lfs install
   git clone https://github.com/furkiak/AlterLive.git
   cd AlterLive
   ```

   LFS olmadan klonladıysan proje klasöründe `git lfs pull` yeterli. Paketler eksikse uygulama yine çalışır.

2. **Kur:** `kurulum\kur.bat`. Ekran kartını algılar, uygun paketleri sanal ortama kurar.
3. **Aç:** `baslat.bat`. İlk açılışta sözleşme onayı istenir ve temel modeller iner (~2 GB, bir kez).
4. **Sanal kamera:** Uygulamada **Kurulum → Sanal kamera → Kur** (Windows bir kez yönetici izni sorar). Kamera listesinde **AlterLive Camera** görünür.
5. **Sanal mikrofon:** [VB-Audio Virtual Cable](https://vb-audio.com/Cable/) kur (ücretsiz). Yalnızca ses dönüşümü ve çeviri için gerekir; altyazı için gerekmez.
6. *İsteğe bağlı, AMD RX 7000/9000:* **Kurulum → Hızlı eğitim (AMD ROCm) → Kur.** Eğitimi AMD'nin resmi ROCm PyTorch'u ile çalıştırır (~4 GB indirme, Adrenalin 26.2.2+).

Çeviri ve altyazı modelleri ilk kullanımda iner (~3,5 GB, dil başına +0,4 GB).

## Kullanım

**Hemen denemek için:** Canlı sayfasında yüz ve ses profili olarak **Nova (kurgusal demo)** seç, **▶ Başlat**'a bas.

1. **Yüz profili:** Yüz profilleri → **+ Yeni** → resim/video seç → rıza beyanı → kişiyi seç. İsteğe bağlı: **Eğit**.
2. **Ses profili:** Kayıt stüdyosunda okuma metnini oku ya da kayıt seç → rıza beyanı → kademe → eğitim.
3. **Canlı:** profilleri ve cihazları seç → **Başlat**. Görüşme uygulamasında kamera **AlterLive Camera**, mikrofon **CABLE Output** olmalı.
4. **Başka dilde konuş:** Canlı sayfasında **Eşzamanlı çeviri**'yi aç, hedef dili seç.
5. **Altyazı:** Altyazı sayfasında başlat veya **Ctrl+Alt+A**.

Adım adım anlatım uygulamadaki **Rehber**'de ve [Kullanım Kılavuzu](docs/KULLANIM_KILAVUZU.md)'nda. Kayıt ipuçları: [ses](docs/KAYIT_REHBERI_SES.md), [görüntü](docs/KAYIT_REHBERI_GORUNTU.md).

### Komut satırı

```powershell
.venv\Scripts\python.exe -m alterlive --surum
.venv\Scripts\python.exe -m alterlive --tanilama rapor.txt
```

## Demo karakter: Nova

Nova, kendi kaydın olmadan uygulamayı denemen için hazırlanmış **tamamen kurgusal** bir karakterdir.

- **Yüz:** Üç sentetik (StyleGAN ile üretilmiş, gerçek olmayan) yüzün kimlik vektörlerinin ortalaması. Bu kimlik 100 farklı sentetik yüze uygulanarak 96 "fotoğraf" üretildi, Detaylı kademede eğitildi (`tools/demo_yuz_uret.py`).
- **Ses:** Kokoro-82M (Apache 2.0) seslerinin karışımıyla kamu malı kitaplardan 45 dk konuşma üretildi, Profesyonel kademede eğitildi (`tools/demo_ses_uret.py`).

## Gizlilik

- Görüntü, ses, altyazı ve çeviri **bilgisayardan çıkmaz**. İnternet yalnızca model indirmek için kullanılır.
- Altyazı ve çeviri metinleri günlüğe yazılmaz. Döküm yalnızca sen **Kaydet** dersen diske yazılır.
- Tanılama raporu otomatik gönderilmez; kişisel alanlar rapordan çıkarılır.

## Bilinen sınırlamalar

- Yüz değiştirme kimlik tabanlıdır: çok farklı yüz şekli ve saç çizgisi tam taşınmaz. Başın 60°'den fazla dönmesi ve yüzün önünden geçen el kısa bozulmalara yol açabilir.
- Çeviri cümle bitince başlar ve dudak uyumu yoktur. Deyimler kelimesi kelimesine çevrilebilir. Türkçe dışındaki diller İngilizce üzerinden iki aşamalıdır.
- Ton aktarımı cümle bütününde çalışır, tek tek kelime vurgularını taşımaz.
- Altyazıda müziği konuşmadan ayırma yoktur. Tam ekran özel modda çalışan oyunlar katmanı örter. Sistem sesi yakalama yalnızca Windows'ta vardır.
- Sanal mikrofon için VB-Cable gerekir (sürücü imzalama nedeniyle kendi ses sürücümüz yok).
- Tüm ölçümler tek bir makinede (AMD RX 9070 XT) yapıldı. Gerçek insan sesiyle geniş ölçekli dinleme testi henüz yapılmadı.

## Geliştirme

```
alterlive/
  runtime/   donanımdan bağımsız ONNX Runtime katmanı (sağlayıcı seçimi, sabit şekil, tek GPU iş parçacığı)
  video/     tespit, kimlik, değiştirici, maske ve renk, kamera süreci, sanal kamera
  ses/       ContentVec + RMVPE, sentezleyici (RVC v2 uyumlu), akış çekirdeği (SOLA), cihaz motoru
  ceviri/    konuşma algılama, Whisper, opus-mt zinciri, Supertonic, ton aktarımı
  altyazi/   sistem sesi yakalama, bölütleme, dil algılama, çeviri kuyrukları
  egitim/    yüz profili, yüz eğitimi, ses eğitimi
  core/      modeller, profiller, ayarlar, filigran, döküm, tanılama, kurulum
  arayuz/    PySide6 arayüz
tests/       modelsiz birim testleri (pytest, CI'da çalışır)
tools/       modellerle ve cihazlarla çalışan geliştirici testleri, demo ve görsel üreticileri
docs/        kılavuz, tasarım dokümanı, kayıt rehberleri, rıza sözleşmesi, model lisansları
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe tools\hata_test.py
```

Boru hatlarının tamamı bu projede yazıldı: tespit çıktısının çözülmesi, hizalama, yapıştırma, maskeler, ses akışı, eğitim döngüleri, sentezleyici ve iyileştirici mimarileri. Dışarıdan yalnızca önceden eğitilmiş ağırlıklar gelir. Tasarım ayrıntıları: [docs/TASARIM_DOKUMANI.md](docs/TASARIM_DOKUMANI.md), çeviri araştırması: [docs/SIMULTANE_CEVIRI_ARASTIRMA.md](docs/SIMULTANE_CEVIRI_ARASTIRMA.md).

Katkı: [CONTRIBUTING.md](CONTRIBUTING.md) · Güvenlik: [SECURITY.md](SECURITY.md)

## Lisans

Kod [MIT](LICENSE) lisanslıdır. Model ağırlıkları kendi lisanslarına tabidir ve çoğu **ticari olmayan** kullanım içindir. Seslendirme modelinin lisansı (OpenRAIL-M) bir kişinin rızasız taklit edilmesini ve üretilen içeriğin makine ürünü olduğunun gizlenmesini yasaklar. Ayrıntılar: [docs/MODEL_LISANSLARI.md](docs/MODEL_LISANSLARI.md).

---

<a id="english"></a>
## English

**AlterLive** is a local, real-time face and voice changer for Windows with live speech translation and subtitles. Everything runs on your machine: no account, no cloud, no telemetry.

- **Train a face model** from photos and videos, and **train a voice model** by reading the built-in script.
- **Live face and voice conversion** exposed as a virtual camera and a virtual microphone for Zoom, Discord, Teams, Meet and OBS.
- **Speak another language:** speak Turkish and be heard in one of 18 languages, in your trained voice, with your pitch, energy and pace carried over. The median delay from the end of a sentence to translated speech is about 1.1 s for English and 1.3 s for Russian.
- **Subtitles for everything you hear:** system audio is transcribed and translated into an always-on-top, click-through overlay. Transcripts can be saved as SRT.
- Runs on AMD, NVIDIA and Intel GPUs (DirectML, CUDA, TensorRT), or on the CPU.

Consent and watermarking are mandatory: users accept a consent agreement and declare consent for each profile. Every output carries a visible "AI" mark and an invisible, compression-robust watermark. The user interface and documentation are in Turkish. Code is MIT-licensed; model weights keep their own (mostly non-commercial) licenses.

### Quick start

```powershell
git lfs install
git clone https://github.com/furkiak/AlterLive.git
cd AlterLive
kurulum\kur.bat     # creates the virtual environment, picks the right GPU packages
baslat.bat          # first launch downloads the base models (~2 GB, once)
```

To try it without recording anything, open the **Canlı** (Live) page, choose **Nova (kurgusal demo)**, a fully fictional demo character, as both face and voice profile and press **▶ Başlat** (Start). The virtual camera is installed from **Kurulum → Sanal kamera** (one admin prompt) and appears as **AlterLive Camera**. The virtual microphone needs the free [VB-Audio Virtual Cable](https://vb-audio.com/Cable/).

AlterLive was called *Yüz Değiştir* before version 0.6.0. Profile packages from that time (`.ydprofil`) can still be imported.
