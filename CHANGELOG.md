# Değişiklik günlüğü

## 0.6.0 — 2026-12-12

### Değişti
- **Yeni ad: AlterLive** (önceden *Yüz Değiştir*). Python paketi `alterlive`, sanal kamera **AlterLive Camera**, profil paketleri `.alprofil`. Eski adla kurulmuş sanal kamera çalışmaya devam eder; eski `.ydprofil` paketleri içe aktarılabilir. Ortam değişkenleri `ALTERLIVE_` önekini aldı (`ALTERLIVE_TTS_CPU`).

### Eklendi
- **Döküm:** Altyazı ve çeviri cümleleri zamanlarıyla birlikte listelenir. **SRT** (videoya altyazı) veya zaman damgalı **metin** olarak kaydedilir, panoya kopyalanır. Döküm yalnızca bellekte tutulur; sen kaydetmedikçe diske yazılmaz.
- **Tanılama raporu:** Ayarlar → Destek. Hata bildirimine eklenecek rapor; sürümler, ekran kartı, kurulum durumu ve son günlük. Profil adları, rıza kaydındaki ad ve kişisel klasör yolları çıkarılır.
- **Uygulama günlüğü:** `logs/uygulama.log` (1 MB × 3). Önceden konsolsuz açılışta günlük kayboluyordu.
- **Komut satırı:** `python -m alterlive --surum` ve `--tanilama [dosya]`.
- **Birim testleri ve CI:** `tests/` (modelsiz, saniyeler sürer), `pyproject.toml` içinde ruff ayarı, GitHub Actions iş akışı.
- README görselleri: kapak, örnek dönüşüm ve ekran görüntüleri (`tools/tanitim_gorselleri.py`).

### Hızlandı
- **Seslendirme ekran kartında:** Supertonic'in ağır iki modeli GPU'da tek bir sabit şekille çalışıyor. Parça başına süre ~90–120 ms; CPU'da 200–800 ms idi. Anlaşılırlık değişmedi (Whisper geri okuması 1.00). Sorun olursa `ALTERLIVE_TTS_CPU=1` ile CPU'ya dönülür.
- **Açılış 9,4 sn'den 1,2 sn'ye indi:** Ses sekmesi, yalnızca eğitimde gereken `scipy.signal`'i açılışta yüklüyordu.
- **Whisper çözücüsü** daha çok çekirdek kullanıyor (343 → 252 ms). Küçük çeviri modeli 6 iş parçacığında kaldı: daha fazlası onu yavaşlatıyor.
- Ekran kartı algılama powershell yerine Windows API ile yapılıyor (0,3 sn → anlık).

### Düzeltildi
- **Ses profilleri:** "Dışa aktar" ve "İçe aktar" düğmeleri hiçbir şey yapmıyordu (`paket_islem` içe aktarılmamıştı).
- **Altyazıda sayılar:** Tekrar daraltma "1000000" gibi sayıları "10"a indiriyordu.
- Statik denetimde bulunan kullanılmayan içe aktarmalar ve değişkenler temizlendi.

## 0.5.0 — 2026-11-02
- Dinlenen her sese **Türkçe altyazı** (EchoSub'dan taşındı): sistem sesi yakalama ayrı süreçte, dil algılama, tıklamaları geçiren katman.
- Konuşma çevirisinde **18 hedef dil** (opus-mt zinciri + Supertonic 3).
- Uygulama içi **Rehber**, 125 maddelik **okuma metni**, kullanım kılavuzu.
- Hata testi paketi (`tools/hata_test.py`). Yarım inen model, bozuk ayar dosyası, bozuk profil ve başlatma sırasında kapatma gibi durumlar düzeltildi.

## 0.4.0 — 2026-10-31
- **Eşzamanlı çeviri:** Türkçe konuşma → İngilizce, seçili sesle ve ton aktarımıyla. Çevirmen modu, terim sözlüğü, birikme denetimi.

## 0.2.0 — 2026-10-28
- Sıvı cam arayüz, uygulama içi Kurulum sayfası, arka plan bulanıklaştırma ve değiştirme, kısayollar ve sistem tepsisi, kayıt stüdyosu, filigran doğrulama, `.alprofil` profil paketleri.
- Kurgusal demo karakter **Nova** (yüz ve ses).
- AMD RX 7000/9000 için ROCm eğitim ortamı.

## 0.1.0 — 2026-10-28
- İlk çalışan sürüm: canlı yüz değiştirme (sanal kamera), canlı ses dönüştürme (sanal mikrofon), yüz profili ve ses eğitimi, rıza sözleşmesi ve filigran.
