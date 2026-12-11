# Eşzamanlı Çeviri: Araştırma ve Tasarım Önerisi

> **Son durum için önce [10. bölüm](#10-son-durum-çok-dilli-sürüm)e bak.** 1–9. bölümler kararların nasıl alındığını gösteren tarihsel kayıttır: Kokoro'nun yerini Supertonic aldı, karşı taraf altyazısı ayrı Altyazı özelliğine dönüştü.

**Hedef:** Mikrofona Türkçe konuşulur; karşı taraf aynı konuşmayı, seçilen ses profiliyle (kendi eğitilmiş sesin), mümkün olduğunca aynı tonla İngilizce duyar. Her şey yerelde çalışır ve çıkış, mevcut sanal mikrofona gider.

**Durum:** Aşama 1–3 ve Aşama 4'ün altyazı kısmı uygulandı: `alterlive/ceviri/`, Canlı sayfasında "Eşzamanlı çeviri" bölümü. Başka dil çiftleri yok. Tüm testler Windows TTS sesleriyle; gerçek insan sesiyle denenmedi. Sonuçlar 8. ve 9. bölümlerde.

## 1. Özet

- **Yapılabilir.** Parçalar bu makinede çalıştı: Türkçe konuşma → metin → İngilizce → seslendirme → ses dönüşümü.
- **Beklenen gecikme:** Türkçe ifade bittikten yaklaşık **1.5–2 saniye** sonra İngilizce başlar. Karşı taraf seni her zaman **bir ifade geriden** duyar.
- **Kelimesi kelimesine aynı anda çeviri Türkçede mümkün görünmüyor.** Fiil sonda geldiği için anlam cümle sonunda netleşiyor. Aşağıdaki ölçüm bunu destekliyor.
- **Ton:** Perde yüksekliği, perde genişliği, enerji, konuşma hızı ve duraklar ifade düzeyinde aktarılabilir. Tonlama eğrisinin birebir kopyası gerçekçi değil; sebebi 4. bölümde.
- **Önerilen yapı:** Whisper turbo → opus-mt-tc-big → Kokoro → mevcut ses dönüşüm motorumuz. Ek indirme yaklaşık 3.4 GB.

## 2. Hazır çözüm var mı?

| Aday | Sonuç | Gerekçe |
|---|---|---|
| [Hibiki-Zero](https://github.com/kyutai-labs/hibiki-zero) (Kyutai) | Kullanılamaz | Sesi korur ama yalnızca Fransızca, İspanyolca, Portekizce ve Almanca→İngilizce çevirir; NVIDIA GPU ister. Türkçe için modeli yeniden eğitmek gerekir. |
| [SeamlessStreaming](https://arxiv.org/abs/2312.05187) (Meta) | Önerilmez | ~2 sn gecikme bildiriliyor, ama çıkış kendi ses modelinin sesi ve [ikincil kaynağa göre](https://www.promptlayer.com/models/seamless-streaming) ticari olmayan lisanslı. Kendi sesimizle birleştirmek ek iş; Türkçe girişi kaynakta açıkça doğrulayamadım. |
| [LocalVoiceTranslate](https://github.com/abdulwahab89/LocalVoiceTranslate) | Yalnızca fikir | Aynı parçalı mantık, ama deneysel; gecikme bildirilmemiş. |
| [my-translator](https://github.com/phuc-nt/my-translator) | Kullanılamaz | Yerel modu Apple Silicon'da ~10 sn; hızlı modları bulut tabanlı. |
| [UniSS](https://arxiv.org/abs/2509.21144) | Değerlendirilemedi | "Kendi sesinle" ifade korumalı çeviri iddiası var; dil desteği ve donanım gereksinimini kaynaktan okuyamadım. |

Sonuç: Parçalı boru hattını kendimiz kuruyoruz. Bu, "kendi mimarimiz" tercihiyle de uyumlu. Ses dönüşüm motorumuz zaten var; özelliğin en zor parçasını o çözüyor.

## 3. Bu makinede yapılan ölçümler

Ortam: RX 9070 XT (DirectML), i9-14900K. Test verisi: Windows'un Türkçe Tolga sesiyle üretilmiş 14 cümle (~5 sn). Ek deyim testi için 5 elle yazılmış cümle. Aşamalar tek tek ve GPU boşken ölçüldü.

| Aşama | Model | Nerede | Süre (~5 sn'lik cümle) |
|---|---|---|---|
| Konuşma tanıma | Whisper large-v3-turbo | Kodlayıcı GPU, çözücü CPU | 19 + 127 + 319 = **~465 ms** |
| Çeviri | opus-mt-tc-big-tr-en (int8) | CPU, 6 iş parçacığı | **~125 ms** |
| Seslendirme | Kokoro-82M | CPU | **~825 ms** (ses süresinin ~0.2'si) |
| Ses dönüşümü | Mevcut motor (Nova modeli) | GPU | 120 ms'lik blok başına **~13 ms** |

Whisper'ın kelime hata oranı bu testte **%2.1**. Ama test sesi temiz bir TTS sesi; gerçek konuşma için geçerli değil. Karşılaştırma olarak [BuzzASR](https://huggingface.co/BuzzASR/turkish), Türkçe için ince ayarlı large-v3 modelinde gerçek konuşma verisinde %8–14 bildiriyor.

### Önemli bulgular

1. **CPU iş parçacığı ayarı kritik.** Varsayılan ayar i9'un tüm çekirdeklerini kullanmaya çalışıp yavaşlıyor. Çeviri 842 ms'den 123 ms'ye, Whisper çözücüsü 28.6'dan 12.7 ms/jetona indi. Kokoro'da fark görülmedi.
2. **Türkçe başlangıcı erken vermiyor.** Kısmi Türkçe metni çevirip son çeviriyle başlangıçlarının ne kadar aynı olduğuna baktım (14 cümle, birebir kelime eşleşmesi, yani katı bir ölçü):

   | Duyulan Türkçe | Kararlı İngilizce başlangıç |
   |---|---|
   | %25 | %4 |
   | %50 | %9 |
   | %75 | %18 |
   | %90 | %24 |

   Bu, [insan çevirmenler üzerine çalışmada](https://erudit.org/fr/revues/meta/2024-v69-n1-meta09627/1113949ar) anlatılan yapısal sorunla uyumlu: Türkçede fiil sondadır, İngilizceye çevirirken cümle yeniden kurulur. Bu yüzden İngilizceye ifade bitince başlıyoruz.
3. **Çeviri modeli sonucu:** opus-mt-tc-big, NLLB-200'den yaklaşık 2.5 kat hızlı (aynı varsayılan iş parçacığı ayarıyla 1164 ms'ye 2931 ms). NLLB bazı cümlelerde anlamı düşürdü ("son söylediğiniz kısmı" gibi). Lisans da daha uygun: [CC-BY 4.0](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-tr-en), NLLB ise CC-BY-NC. Birleşik cümleyi tek seferde verince ikinci cümleyi düşürebiliyor, bu yüzden girdi cümlelere bölünmeli.
4. **Çevirinin bilinen zayıflığı: günlük dil ve deyimler.** "Yetiştireceğiz" → "grow it"; "işi kafaya taktık" → "got the job done" gibi hatalar çıktı. Bu, karşı tarafa yanlış söz söylenmesi demek. Çözüm için altyazı paneli ve terim sözlüğü öneriliyor; daha iyi model adayları 7. bölümde.
5. **AMD'de Whisper:** Kodlayıcı, projedeki sabit şekil yöntemiyle DirectML'de çalıştı. Çözücüyü CPU'da tuttum; DirectML dinamik şekillerle daha önce çökmüştü.

Dinlenebilir örnek: `test_verisi/ceviri/nova_ingilizce.wav` (Tolga'nın Türkçesi → Whisper → opus → Kokoro → Nova). Kokoro sesi Nova'ya zaten yakın olduğundan bu **kendi sesine dönüşümün testi değil**, boru hattının çalıştığının gösterimidir. Ton aktarımı burada yok.

### Gecikme bütçesi (ifade bitiminden ilk İngilizce sese)

| Adım | Süre |
|---|---|
| Sessizlikten ifade sonunu anlama (tasarım seçimi, ölçülmedi) | ~300 ms |
| Konuşma tanıma | ~465 ms |
| Çeviri | ~125 ms |
| Seslendirme (ilk parça kısa ise ~400 ms; tüm cümle ~825 ms) | 400–825 ms |
| Ses dönüşümü + cihaz çıkışı (kestirim) | ~230 ms |
| **Toplam** | **~1.5–1.95 sn** |

Bu bir hesaptır; canlı akışta ölçülmedi. Yüz değiştirme aynı anda çalışırken süreler uzayabilir.

## 4. "Aynı ton" ne kadar mümkün?

[Profesyonel dublajlar üzerine 2026 tarihli çalışma](https://arxiv.org/html/2608.27848) (İngilizce ile Almanca, İspanyolca, Fransızca arasında) şunu ölçüyor:

- Hizalanmış kelime gruplarında perde korelasyonu ~0.23–0.25, enerji ~0.17–0.18. Karıştırılmış veride ~0'a yakın; yani ortak bir yapı var ama zayıf.
- Cümle süresi korelasyonu ~0.89.
- Çalışma Türkçeyi kapsamıyor ve dil yapısı uzak dillere genellenemeyebileceğini söylüyor.

Yani usta insan dublajcılar bile tonlama eğrisini kopyalamıyor; Türkçede sözcük sırası da değişiyor. Bu yüzden aktarımı **ifade düzeyinde** yapmayı öneriyorum:

| Türkçeden ölçülecek | İngilizceye uygulanması | Taşıdığı şey |
|---|---|---|
| Ortalama perde (kendi aralığına göre) | Ses dönüşümünde perde kaydırma | Heyecan / sakinlik |
| Perde genişliği | F0 eğrisini ortalama etrafında ölçekleme | Canlı / tekdüze konuşma |
| Enerji | Çıkış zarfı | Vurgu, yüksek / alçak ses |
| Konuşma hızı | Kokoro `speed` | Acele / yavaş konuşma |
| Duraklar | İfadeler arası sessizlik | Ritim |
| Noktalama (`?`, `!`) | Whisper noktalaması TTS'e aktarılır | Soru / ünlem tonlaması |

**Aktarılamayacaklar:** Tek tek kelime vurgusu, kahkaha, iç çekme, ironi. Bunlar için [Chatterbox](https://github.com/resemble-ai/chatterbox) (MIT) ileride değerlendirilebilir; özgün modelinde `exaggeration` ayarı var. Ama daha ağır bir model ve bu makinede ölçmedim.

**Bu tablo henüz test edilmedi.** Faydası gerçek, duygulu konuşmayla dinleyerek değerlendirilmeli; elimde yalnızca tekdüze TTS sesi var.

## 5. Önerilen mimari

```
Mikrofon → Silero VAD → ifade kesici → Whisper → cümle bölücü → opus-mt → Kokoro → Ses dönüşümü → filigran → CABLE Input
                              └───── ton ölçümü (F0, enerji, hız, duraklar) ───────────┘
                                         altyazı paneli + terim sözlüğü
```

- **Ayrı süreç:** Mevcut `SesSureci` gibi. Whisper kodlayıcısının 127 ms'si görüntü iş parçacığındaki GPU sırasını bloke etmemeli.
- **İfade kesme:** ~300 ms sessizlik veya en fazla ~8 sn. Sessizlikte Whisper'a veri gönderilmez (Whisper sessizlikte uydurma metin üretebilir).
- **Birikme kontrolü:** Sen konuşmayı sürdürürken İngilizce sıraya girer. Sıra uzadıkça seslendirme hızı en fazla ~1.25 katına çıkar; yine de birikirse kullanıcı uyarılır.
- **Mod seçenekleri:**
  - *Yalnızca çeviri* (varsayılan): Karşı taraf sadece İngilizceyi duyar.
  - *Çevirmen modu:* Türkçen arkada kısık duyulur; canlı konferans çevirisi gibi. Gecikmeyi daha az rahatsız edici yapabilir.
- **Altyazı paneli:** Türkçe ve İngilizce metin canlı gösterilir. Yanlış çeviriyi fark edebilmen için gerekli.
- **Filigran ve rıza:** Mevcut ses filigranı çıkışa eklenir. Yalnızca rıza beyanı olan profillerle çalışır.
- **Görüntü:** İngilizce ses Türkçe ağız hareketinden ~2+ sn geç gelir, dudak uyumu mümkün değil. Bu modda otomatik dudak senkronu kapatılır.
- **Lisans:** Kokoro'nun `kokoro-onnx` üzerinden kullandığı espeak-ng GPL'dir. Kokoro'nun [misaki](https://github.com/hexgrad/misaki) metin işleyicisine geçmek veya kendi işleyicimizi yazmak uygulama sırasında kontrol edilmeli.

### Kendi sesin için

- Ses modeli içerik özelliklerinden çalışır ve Kokoro İngilizceyi ana dili gibi söyler. Bu yüzden Türk aksanı yerine **kendi tınında akıcı bir İngilizce** beklenir. Bu seni tam olarak "senin İngilizcen" gibi göstermez.
- Yalnızca Türkçeyle eğitilmiş model, Türkçede olmayan sesleri (`th`, `w`) zayıf üretebilir. Bu test edilmedi. Önlem olarak Kayıt stüdyosuna **İngilizce okuma cümleleri** eklenmesini öneriyorum.
- Kokoro'nun erkek/kadın temel sesi, kullanıcının perdesine göre otomatik seçilmeli.

## 6. Uygulama aşamaları

1. **Temel çeviri:** VAD, Whisper, opus, Kokoro, ses dönüşümü; ayrı süreç; altyazı paneli; Canlı sayfasında anahtar. *Çıkış kriteri:* Kendi kaydınla ilk İngilizce sese kadar ≤ 2.5 sn, takılmasız.
2. **Ton aktarımı:** 4. bölümdeki tablo; dinleme testiyle değerlendirme.
3. **Akıcılık:** Birikme kontrolü, çevirmen modu, terim sözlüğü, Kayıt stüdyosuna İngilizce cümleler.
4. **İsteğe bağlı:** Karşı tarafı Türkçe altyazıyla okuma (İngilizce→Türkçe), başka dil çiftleri.

## 7. Açık riskler ve değerlendirilmemiş seçenekler

- **Gerçek sesle doğruluk bilinmiyor:** Oda gürültüsü, ağız kayması ve aksanla Whisper hata oranı artacak. Her hata çeviriye yansır. Gerçek kayıtla ölçülmesi gerekiyor.
- **Whisper Türkçe ince ayarları:** [BuzzASR](https://huggingface.co/BuzzASR/turkish) (MIT) doğruluğu artırabilir ama turbo değil, daha ağır, ONNX sürümü yok. Gerçek ses testinden sonra karar verilmeli.
- **Daha iyi çeviri:** TranslateGemma adayı, ama lisans koşullarını ve Türkçe sonuçlarını doğrulamadım; ölçmedim. [Töz-Çevir-1](https://huggingface.co/TozAI/Toz-Cevir-1) (Apache-2.0) tr→en'de tc-big'den düşük skor bildiriyor (BLEU 35.5 / 38.0) ama daha küçük.
- **Whisper için başka çalışma ortamı:** [whisper.cpp Vulkan](https://github.com/ggml-org/whisper.cpp) DirectML yoluna yedek olabilir; denemedim.
- **Disk:** ~3.4 GB ek model; özellik açılınca iner.
- **Kapsam:** İlk sürüm için yalnızca Türkçe→İngilizce planlanıyor.

## 8. Aşama 1 sonuçları

Ölçüm: Gerçek ayrı süreç ve gerçek ses cihazları, Tolga TTS'i sanal kablodan "mikrofon" olarak verildi, çıktı ikinci sanal cihazdan kaydedildi (`tools/ceviri_cihaz_test.py`). Süre, konuşmanın bitiminden çıktıda ses başlangıcınadır; test dosyalarının sonundaki ~860 ms sessizlik düşülmüştür. Yüz değiştirme kapalı, GPU boş.

| Ölçüm | Sonuç |
|---|---|
| Medyan gecikme (7 ifade) | **2.07 sn** |
| En kötü gecikme | **2.44 sn** (hedef ≤ 2.5 sn) |
| Yüz değiştirme açıkken motorun ölçtüğü gecikme (kablo/cihaz hariç) | ~1.4–1.6 sn, görüntü ~16–18 fps (kamera sınırlı) |
| Ses filigranı çıkışta | z = 65.6 (eşik 7) |
| Sessizlikte sahte altyazı | Yok (3 sn sessizlik) |

Araştırmadaki 1.5–1.95 sn hesabı iyimser çıktı; aradaki fark cihaz/kablo tamponları ve konuşma algılamanın kapanma süresinden geliyor olabilir, ayrıştırılmadı.

Tasarımdan sapmalar:

- **Metin işleyici:** misaki'nin Apache 2.0 sözlükleri kullanıldı, kod kendimiz yazıldı (`ceviri/g2p.py`). spaCy ve GPL'li espeak gerekmiyor. Sözlük dışı kelimeler (özel adlar) basit harf kurallarıyla okunur; telaffuzları zayıf olabilir. Çift okunuşlu kelimelerde ("read") önceki kelimeye bakan basit bir kural var, dil çözümleyici yok.
- **Kokoro DirectML'de çöktü**, CPU'da kalıyor. İlk ses gecikmesini azaltmak için metin virgül ve bağlaçlardan bölünüyor; parça geçişlerinde tonlama kırılması olabilir, dinleyerek kontrol edilmedi.
- **Seslendirme sesi otomatik:** Hedef profilin perdesi 165 Hz üstündeyse kadın, altındaysa erkek karışımı. Perde farkı bir kez ölçülüp otomatik kaydırılıyor.

**Doğrulanmayanlar:** Gerçek insan sesi ve mikrofonuyla doğruluk; kendi eğitilmiş sesinle kalite; kulakla dinleme testi; uzun kesintisiz konuşmada birikme (sıra büyürse kullanıcıya yalnızca "bekleyen" süresi gösterilir, Aşama 3'e kadar hızlandırma yok).

## 9. Aşama 2–4 sonuçları

### Ton aktarımı (`ceviri/ton.py`)

Her ifade konuşmacının oturum ortalamasıyla karşılaştırılır. Perde yüksekliği, perde genişliği, enerji ve konuşma hızı İngilizceye taşınır. Duraklar, önceki ifade hâlâ çalarken korunur. "Ton aktarımı" kaydırıcısı (varsayılan %70) etkinin gücünü belirler.

Nesnel ölçüm (`tools/ton_test.py`): aynı Türkçe cümle değiştirilerek verildi, İngilizce çıktı ölçüldü.

| Türkçe değişiklik | Perde | Süre | Düzey |
|---|---|---|---|
| +4 yarım ton, %26 hızlı | +2.1 st | -%9 | -0.1 dB |
| -3 yarım ton, %19 yavaş | -2.2 st | +%10 | -0.5 dB |
| +8 dB | +0.2 st | +%1 | +5.3 dB |
| -8 dB | +0.2 st | +%1 | -6.2 dB |
| Ton gücü %0 iken yukarıdakilerin hepsi | 0.0 st | ±%0 | ≤0.1 dB |

Perde genişliği ölçeği (0.7 / 1.0 / 1.4) çıktı aralığını 5.0 / 7.4 / 9.9 yarım ton yaptı.

Bu sayılar mekanizmanın doğru yönde çalıştığını gösterir; **sonucun doğal ya da "aynı duyguda" duyulduğunu göstermez**. Test girdisi yapay olarak değiştirilmiş TTS sesidir. Dinleme testi ve gerçek duygulu konuşma gerekir. Tonlama eğrisi, kelime vurgusu, kahkaha ve ironi aktarılmaz.

### Akıcılık

- **Birikme kontrolü:** Bekleyen süre 1.5 sn'yi geçince seslendirme hızlanır (en fazla ×1.25, ton hızıyla birlikte en fazla ×1.35). 12 sn'yi geçerse arayüz uyarır. 14 cümle aralıksız, 71 sn konuşmada en çok 6.2 sn geride kaldı, sonra sıfırlandı. Daha hızlı ya da uzun konuşmada ses düşürülmez, sıra büyür.
- **Çevirmen modu:** Türkçe çıkışta -18.4 dB (hedef -18); kapalıyken -41.7 dB. Bu modda gerçek sesin dönüştürülmeden gider.
- **Terim sözlüğü (`ceviri/sozluk.py`):** Türkçe terim ekleriyle bulunur, çeviriden önce İngilizcesi konur. "Müdürle konuştum" → "principal" yerine "I talked to the manager". Kısa terimler başka kelimelerin içinde de eşleşebilir (`müdür` → `müdürlük`); uzun terim yazılmalı.
- **Kayıt stüdyosu:** 20 İngilizce okuma cümlesi (th, w, r sesleri) eklendi. Faydası kendi sesinle test edilmedi.
- **Kararlılık:** Motor açılışta modelleri ısıtır (ilk ifadede 5 sn'ye varan yavaşlık görüldü). Perde ölçümü 2 iş parçacığına sınırlandı. Ses süreçlerine yüksek öncelik verildi ve güç kısıtlaması kapatıldı; pencere arka plandayken yavaşlamasın diye. Son koşuda sıçrama görülmedi; ama tek koşu bunun nedenini kanıtlamaz.

### Son gecikme ölçümü

Tüm özellikler açıkken, 21 ifade, gerçek cihazlar, yüz değiştirme kapalı: **medyan 2.06 sn, en kötü 2.57 sn** (bir ifade 2.5 sn hedefini 70 ms aştı). Düzeltmelerden önceki bir koşuda tek ifadede 5.1 sn görülmüştü, nedeni kesin belirlenemedi.

### Karşı taraf altyazısı (Aşama 4, `ceviri/karsi.py`)

İngilizce ses → Whisper → opus-mt-tc-big-en-tr → Türkçe altyazı (ek ~0.9 GB, ilk kullanımda iner). Sanal cihazdan İngilizce TTS ile denendi: "The quick brown fox jumps over the lazy dog." → "Hızlı kahverengi tilki tembel köpeğin üzerinden atlar."

**Sınır:** `sounddevice` sistem sesini doğrudan yakalayamıyor. Görüşme uygulamasının hoparlörünü bir sanal cihaza yönlendirmen ve Canlı sayfasında onun çıkışını seçmen gerekir. Sesi duymak için "Kulaklıkta dinle" de seçilmeli. Bu yönlendirme gerçek bir görüşme uygulamasıyla denenmedi.

### Yapılmayanlar

- **Başka dil çiftleri:** Metin işleyici yalnızca İngilizce, çeviri modelleri tr↔en. Her dil için ayrı model ve test sesi gerekir.
- **Kelime vurgusu ve duygu sınıflandırması:** Yapılmadı.
- **Sistem sesini doğrudan yakalama:** Ek kütüphane ister.

## 10. Son durum: çok dilli sürüm

| Aşama | İlk tasarım | Şimdi | Neden |
|---|---|---|---|
| Seslendirme | Kokoro + kendi İngilizce telaffuz kodumuz | **Supertonic 3** (CPU, 5 adım, ~0.125 RTF) | Tek modelle çok dil, telaffuz kodu gerekmez, ölçümde daha hızlı |
| Çeviri | opus-mt tr→en | **opus-mt zinciri** tr→en→X | NLLB'den hızlı (301 ms / 2.5 sn) ve cümle düşürmüyor |
| Karşı taraf | Sanal cihazdan EN→TR | **Altyazı özelliği** (sistem sesi) | Her uygulama ve her dil için çalışır |

`ceviri/karsi.py` ve `ceviri/g2p.py` silindi. Kokoro yalnızca Nova demo verisini üreten geliştirici aracında kaldı.

### TranslateGemma denemesi

EchoSub'ın kullandığı TranslateGemma deyimlerde belirgin daha iyi çevirdi. Ancak:

- **ONNX, CPU:** Jeton başına 400–500 ms, cümle başına 7–13 sn. Canlı kullanım için fazla yavaş.
- **llama-server (Vulkan):** Çalıştırılması bu geliştirme oturumunda izin denetimine takıldı, ölçülemedi. Karar proje sahibinde. EchoSub tarafındaki ölçüm yaklaşık 223 ms'dir.

opus zinciri varsayılan kaldı. Bilinen zayıflık deyimlerdir: "yetiştireceğiz" (işi bitirmek anlamında) "grow" olabiliyor.

### Altyazı (`alterlive/altyazi`)

EchoSub'ın mantığı Python'a taşındı: bölütleme, kısmi sonuçlar, son gelen kazanır kuyrukları, kararlı dil algılama, tekrar daraltma, süre sınırında en sessiz yerden kesme. Farklar:

- Bölütleme enerjiye değil Silero VAD'a dayanır; "Müzikli içerik" seçeneği enerjiye döner.
- Yakalama **ayrı süreçtedir**. Python'da model yüklemek yorumlayıcıyı 1.4 sn'ye kadar kilitledi ve aynı süreçteki yakalamada kelimeler kayboldu. Ayrı süreçle kayıp kalmadı.
- Vokal ayırma (UVR) taşınmadı. Müzik baskın içerikte kalite düşer.

### Seslendirme ekran kartında (0.6.0)

DirectML her yeni girdi şekli için grafiği yeniden derliyor (~350 ms). Bu yüzden Supertonic GPU'da CPU'dan yavaş görünüyordu. Çözüm: metin gömmesi 160'a, gizli dizi 192 çerçeveye maskeli dolgu yapılır. Böylece tek şekil kalır ve derleme bir kez, ısınmada olur. Çıktı gerçek süreye kırpılır. 140 karakterden uzun parçalar bölünür.

| Ölçüm (10 Türkçe cümle) | GPU (orta / en kötü) | CPU (orta / en kötü) |
|---|---|---|
| Konuşma sonu → ilk ses, İngilizce | 1102 / 1267 ms | 1767 / 2091 ms |
| Konuşma sonu → ilk ses, Rusça | 1337 / 1571 ms | 2093 / 3443 ms |

Whisper geri okuma benzerliği 1.00'da kaldı. Geri dönüş: `ALTERLIVE_TTS_CPU=1`.
