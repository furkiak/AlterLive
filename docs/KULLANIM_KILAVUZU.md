# AlterLive — Kullanım Kılavuzu

Bu kılavuz uygulama içinde **Rehber** sayfasında da görünür.

## Başlarken

AlterLive beş iş yapar ve hepsini bu bilgisayarda yapar; görüntün, sesin ve konuşmaların hiçbir yere gönderilmez:

1. **Yüz modeli eğitir.** Fotoğraf ve videolardan bir yüz profili çıkarır, istersen kişiye özel modelle keskinleştirir.
2. **Ses modeli eğitir.** Okuma metnini okuyarak aldığın kayıttan ses profili eğitir.
3. **Canlı dönüştürür.** Kameranı ve mikrofonunu seçtiğin yüz ve sese çevirir; Zoom, Discord, Teams, Meet ve OBS'te sanal kamera ve sanal mikrofon olarak görünür.
4. **Konuşmanı çevirir.** Türkçe konuşursun; seçtiğin dile çevrilip eğittiğin sesle, tonunla seslendirilir.
5. **Dinlediğini yazıya döker.** Hoparlörden çıkan her konuşmanın Türkçe altyazısı ekranda görünür.

### İlk kurulum

İlk açılışta rıza sözleşmesi onaylanır ve temel modeller iner (yaklaşık 2 GB, bir kez). Sonra [Kurulum](uygulama:kurulum) sayfasından:

- **Sanal kamera:** "Kur" düğmesi; Windows yönetici izni sorar.
- **Sanal mikrofon:** VB-Audio Virtual Cable kendi sitesinden kurulur, düğme indirme sayfasını açar. Kurunca bilgisayarı yeniden başlat.
- **Hızlı eğitim:** AMD RX 7000 / 9000 kartlarda "Kur" eğitimi belirgin hızlandırır. NVIDIA'da gerekmez.
- **Eşzamanlı çeviri ve Altyazı:** Modeller ilk kullanımda da iner; önceden indirmek istersen buradan.

### Hemen denemek için

Kendi kaydın olmadan denemek için hazır **Nova** demo karakteri vardır: tamamen kurgusaldır, gerçek bir kişiye ait değildir. [Canlı](uygulama:canli) sayfasında profil olarak seçip "Başlat"a bas.

## Yüz modeli eğitimi

Yüz modeli iki aşamalıdır. İlk aşama her zaman gerekir ve saniyeler sürer; ikincisi isteğe bağlıdır.

### 1. Yüz profili oluştur (Anında)

1. [Yüz profilleri](uygulama:yuz) sayfasında **+ Yeni yüz profili**'ne bas.
2. Fotoğraf ve videoları seç: **10–30 net fotoğraf** veya kısa bir video yeterlidir. Kendini kaydetmek istersen [Kayıt stüdyosu](uygulama:studyo) poz poz yönlendirir.
3. Rıza beyanını doldur.
4. Dosyalarda birden çok kişi varsa uygulama kişileri gruplar; hedefi seç, ad ver.

Profil hemen kullanılabilir.

### 2. Kişiye özel model eğit (isteğe bağlı)

Benzerlik yetmezse profili seçip **Eğit (kişiye özel model)…** düğmesine bas.

| Kademe | Süre (orta/üst GPU) | Ne kazandırır |
|---|---|---|
| **Hızlı eğitim** | 5–15 dk | Hedefin cilt dokusu ve detayları |
| **Detaylı eğitim** | 30–90 dk | Daha büyük ağ, en keskin sonuç |

- **Daha fazla resim/video ekle:** Eğitim için en değerli şey videodur. Farklı açı, ifade ve ışık ne kadar çoksa sonuç o kadar iyidir.
- **Durdur / Devam et:** Eğitimi istediğin an durdurabilir, sonra kaldığı yerden sürdürebilirsin. Sonucu beğenmezsen "Devam et" ile daha fazla eğitirsin.

Nasıl kayıt alınacağı [Görüntü kayıt rehberi](konu:Görüntü kayıt rehberi)'nde adım adım anlatılır.

## Ses modeli eğitimi

### 1. Kaydı al

1. [Kayıt stüdyosu](uygulama:studyo) sayfasında **Ses kaydı** sekmesini aç, mikrofonunu seç.
2. **Kaydı başlat**'a bas ve ekrandaki cümleleri oku. Her cümlenin üstünde nasıl okunacağı yazar: sevinçle, fısıldayarak, sinirli...
3. Bitince **Ses profili oluştur →**.

Metnin tamamı [Okuma metni](konu:Okuma metni) bölümündedir. Uygulama seviye göstergesiyle kırpılma ve gürültü konusunda uyarır.

### 2. Kademeyi seç ve eğit

| Kademe | Temiz konuşma | Süre (ROCm ile RX 9070 XT) | Sonuç |
|---|---|---|---|
| **Hızlı** | 3–10 dk | ~30 dk | Tanınabilir ses |
| **Standart** | 10–30 dk | ~2 saat | Günlük kullanım için iyi |
| **Profesyonel** | 30–60+ dk | ~4 saat | En doğal sonuç |

Süreler karta ve kayıt uzunluğuna göre değişir. Hazır kayıtların varsa [Ses profilleri](uygulama:ses) sayfasında **+ Yeni ses profili (eğit)** ile doğrudan dosya seçebilirsin.

**Eğitimi durdur** ve **Devam et / daha fazla eğit** düğmeleri eğitimi parça parça yapmanı sağlar.

### En çok ne fark yaratır?

- **Temiz kayıt:** Temiz 10 dakika, gürültülü bir saatten iyidir.
- **Çeşitlilik:** Model kayıtta duymadığı tonu üretemez. Düz okursan düz konuşur.
- **Kullanım gibi konuşmak:** Toplantıda kullanacaksan sakin, yayında kullanacaksan enerjik kaydet.

Ayrıntılar: [Ses kayıt rehberi](konu:Ses kayıt rehberi).

## Canlı kullanım

1. [Canlı](uygulama:canli) sayfasında **Profiller** grubundan yüz ve sesi seç.
2. **Cihazlar** grubundan kamera ve mikrofonu seç. Ses çıkışı "CABLE Input" olmalıdır.
3. **▶ Başlat**'a bas.
4. Görüşme uygulamasında kamera olarak **AlterLive Camera**, mikrofon olarak **CABLE Output**'u seç.

### Sık kullanılan ayarlar

- **Perde:** Hedef sesin perdesi seninkinden çok farklıysa **Otomatik** veya **Sesimi ölç** kullan.
- **Kulaklıkta dinle:** Dönüşmüş sesini duymak için. Hoparlörde açma, mikrofona geri döner.
- **Yüz iyileştirme, maske, renk eşleme:** Görüntü kalitesi. Yüz iyileştirme GPU'yu en çok yoran ayardır.
- **Dudak senkronu:** Ses gecikmesini görüntüyle eşitler; **Otomatik** önerilir.
- **Arka plan:** Bulanıklaştırma veya görsel. İlk kullanımda 26 MB'lık model iner.
- **Orijinali göster:** Dönüşümsüz görüntüyle karşılaştırma.

### Kısayollar (uygulama arka plandayken de çalışır)

| Tuş | İş |
|---|---|
| Ctrl+Alt+S | Başlat / Durdur |
| Ctrl+Alt+F | Görüntü dönüşümünü aç/kapat |
| Ctrl+Alt+V | Ses dönüşümünü aç/kapat |
| Ctrl+Alt+O | Tümünü kapat / aç |
| Ctrl+Alt+A | Altyazıyı aç/kapat |

Pencere kapatılınca uygulama çalışıyorsa sistem tepsisinde sürer; tepsi simgesinden açılır veya kapatılır.

## Anında çeviri

Türkçe konuşursun, karşı taraf seçtiğin dilde, **eğittiğin sesle** duyar. Kendi sesini eğittiysen kendi sesinle Rusça konuşmuş olursun.

1. [Canlı](uygulama:canli) sayfasında bir ses profili seç.
2. **Eşzamanlı çeviri** grubunda kutuyu işaretle, **Hedef dil**'i seç.
3. **▶ Başlat**. İlk kullanımda modeller iner.
4. Konuşmaya başla. Söylediklerin ve çevirileri ekranda yazılı görünür.

Seçilebilen diller: İngilizce, Rusça, Almanca, Fransızca, İspanyolca, İtalyanca, Arapça, Ukraynaca, Felemenkçe, İsveççe, Danca, Fince, Çekçe, Macarca, Romence, Hintçe, Endonezce, Vietnamca.

Çevrilen cümleler sol taraftaki **Çeviri dökümü** kutusunda da birikir; Altyazı sayfasındaki gibi SRT veya metin olarak kaydedilebilir.

### Gecikmeyi anlamak

Çeviri **cümlen bitince** başlar; ekran kartı olan bir bilgisayarda sesin duyulması İngilizcede yaklaşık 1,5 saniye sürer, İngilizce üzerinden çevrilen dillerde (Rusça gibi) biraz daha uzun. Bunun nedeni modeller değil, Türkçedir: fiil sonda olduğu için cümlenin %90'ı duyulduğunda bile çevirinin ancak dörtte biri kesinleşir. Bu yüzden:

- Kısa cümleler kur, cümle aralarında kısa bir nefes al.
- Çok uzun konuşursan çeviri geride kalır. Uygulama birikmeyi hafifçe hızlanarak eritir; geride kalma büyürse uyarır.
- Görüşmede karşıdakine bir tercüman kullandığını söylemek iletişimi kolaylaştırır.

### Ton aktarımı

Hedef dildeki ses makinede üretilir, sonra sesin perdesi, enerjisi ve hızı senin o cümledeki konuşmana göre ayarlanır, en son eğittiğin sese dönüştürülür. Heyecanlanınca çeviri de yükselir, kısık konuşunca kısılır. **Ton aktarımı** kaydırıcısı bunun gücüdür (varsayılan %70). Sıfırda ton aktarılmaz.

Bu aktarım birebir taklit değildir: tonu cümle bütününde taşır, tek tek kelime vurgularını taşımaz.

### Diğer ayarlar

- **Çevirmen modu:** Türkçe sesin, çevirinin altında kısık olarak duyulur. Doğal konferans tercümesi hissi verir.
- **Terim sözlüğü:** Çevirinin sürekli yanlış yaptığı terimleri düzeltir. Satır başına `türkçe = english` yazılır. Şirket adı, teknik terim, kısaltma için kullan.

### Bilinen sınırlar

- Deyim ve mecazlarda çeviri kelimesi kelimesine kalabilir ("yetiştirmek" işi anlamında dururken "büyütmek" olabilir). Sade cümleler daha iyi çevrilir.
- Birden çok çeviri aşaması olduğu için özel adlar ve sayılar bazen değişebilir. Önemli rakamları yazılı da paylaş.

## Altyazı

Hoparlörden çıkan her konuşmanın çevirisi ekranda görünür: video, film, toplantı, yayın, oyun. Bilgisayarında ne çalıyorsa ona bakar; mikrofonu dinlemez.

1. [Altyazı](uygulama:altyazi) sayfasında **Altyazıyı başlat**'a bas (veya **Ctrl+Alt+A**). İlk kullanımda modeller iner.
2. Katman ekranın altında belirir. Bir şey çalmaya başlayınca yazı görünür.

Konuşma sürerken yazı canlı güncellenir, cümle bitince son haline gelir; bu yaklaşık 1 saniye sürer.

### Seçenekler

- **Altyazı dili:** Varsayılan Türkçe.
- **Dinlenen dil:** Otomatik algılanır. Algılama şaşıyorsa dili sabitle. Bir dili ilk duyduğunda modeli iner; inene kadar yaklaşık çeviri veya özgün metin görünür.
- **Dinlenen çıkış:** Varsayılan hoparlörü izler, kulaklık takınca kendisi geçer.
- **Müzikli içerik:** Fon müziği olan filmde konuşma algılama cümleleri kaçırıyorsa aç. Müziğin kendisini ayırmaz; müzik çok baskınsa kalite düşer.

### Döküm

Biten her cümle sayfadaki **Döküm** kutusunda zamanıyla birikir. **Kaydet…** ile iki biçimde saklanır:

- **SRT:** Video oynatıcıların ve düzenleyicilerin açtığı altyazı dosyası. Dinlediğin videoyla aynı anda kaydedersen zamanlar yaklaşık olarak uyar.
- **Metin:** `[00:01:23] çeviri` satırları ve altında özgün metin. Toplantı notu için uygun.

**Kopyala** dökümü panoya alır, **Temizle** baştan başlatır. Döküm yalnızca bellekte tutulur: sen kaydetmedikçe diske yazılmaz, uygulama kapanınca silinir.

### Katmanı taşımak

Katman tıklamaları altındaki pencereye geçirir, yani videonun kontrollerine basmana engel olmaz. Taşımak için fareyi katmanın **üst kenarına** getir: şerit belirir, oradan sürükle, sağ alt köşesinden boyutlandır. Yazı boyutu, renk, kenar, arka plan ve ekranda kalma süresi sayfadan ayarlanır.

Tam ekran özel modda çalışan bazı oyunlar katmanı örter; oyunda "pencereli tam ekran" seç.

### Eşzamanlı çeviriyle birlikte

İkisi aynı anda çalışabilir: görüşmede karşındakini Türkçe altyazıyla okur, kendin Türkçe konuşup onun dilinde duyulursun. Karşı tarafın sesini altyazıya almak için görüşme uygulamasının sesi varsayılan hoparlörden çıkmalıdır. GPU'yu paylaştıkları için aynı anda yüz dönüşümü de açıksa kare hızı düşebilir.

## Sorun giderme

| Belirti | Ne yapmalı |
|---|---|
| Sanal kamera görünmüyor | [Kurulum](uygulama:kurulum)'dan kur, görüşme uygulamasını yeniden başlat |
| "CABLE" görünmüyor | VB-Cable kurulu değil veya kurulumdan sonra yeniden başlatılmadı |
| Karşı taraf sesimi duymuyor | Görüşme uygulamasında mikrofon "CABLE Output" mu? Uygulamada "Ses dönüşümü" açık mı? |
| Kendi sesimi yankılı duyuyorum | "Kulaklıkta dinle"yi hoparlöre verme |
| Yüz bulunamadı | Yüz büyük ve net olmalı; ışığı artır, kameraya yaklaş |
| Görüntü takılıyor | Yüz iyileştirmeyi kapat, kamera çözünürlüğünü 720p'ye indir |
| Ses metalik | Daha temiz ve daha uzun kayıtla daha yüksek kademede eğit; perdeyi **Otomatik** yap |
| Çeviri geride kalıyor | Kısa cümleler kur, ara ver |
| Altyazı çıkmıyor | Sayfada dinlenen çıkış doğru mu? Ses o cihazdan mı çıkıyor? |
| Altyazı yanlış dil sanıyor | **Dinlenen dil**'i sabitle |
| Model inmiyor | İnternet bağlantısını kontrol et; yarım kalan iniş yeniden denenince kaldığı yerden sürer |
| Her şey yavaş | Ayarlar'da "Çıkarım motoru" CPU'da mı kalmış? "Otomatik" yap, yeniden başlat |
| Çeviri sesi çıkmıyor ya da bozuk, ekran kartı sürücüsü hata veriyor | Seslendirme ekran kartında çalışır. Sürücüyü güncelle; olmazsa `ALTERLIVE_TTS_CPU=1` ortam değişkeniyle seslendirmeyi işlemciye al (daha yavaş) |

### Hata bildirmek

**Ayarlar → Destek → Tanılama raporu oluştur** bir metin dosyası kaydeder. Dosyada sürümler, ekran kartı, kurulum durumu ve son günlük satırları bulunur. Profil adları, adın ve kişisel klasör yolların rapordan çıkarılır; hiçbir şey otomatik gönderilmez. Hata bildirirken bu dosyayı ekle.

Uygulama açılmıyorsa raporu komut satırından al:

```powershell
.venv\Scripts\python.exe -m alterlive --tanilama rapor.txt
```

Uygulamanın günlüğü `logs\uygulama.log` dosyasındadır (**Günlük klasörünü aç**).

## Gizlilik ve sorumluluk

- **Her şey yereldir.** Modeller yalnızca indirilirken internet kullanılır. Görüntü, ses, altyazı ve çeviriler dışarı gönderilmez.
- **Rıza zorunludur.** Yalnızca kendi yüzünü ve sesini veya açık rızasını aldığın kişininkini kullan. Her profil rıza beyanı ister. Ayrıntılar [Sözleşme](uygulama:sozlesme) sayfasındadır.
- **Filigran kapatılamaz.** Üretilen görüntü ve seste görünmez imza bulunur. Görünür "AI" işareti kapatılırsa karşı tarafa ayrıca bildirmek gerekir. Bir dosyanın bu araçla üretilip üretilmediği [Filigran doğrula](uygulama:dogrula) ile kontrol edilir.
- **Ticari değildir.** Kullanılan modellerin bazıları ticari kullanımı kısıtlar; `docs/MODEL_LISANSLARI.md` dosyasına bak. Seslendirme modelinin lisansı, başkasının taklit edilmesini ve üretilen içeriğin makine ürünü olduğunun gizlenmesini yasaklar.
