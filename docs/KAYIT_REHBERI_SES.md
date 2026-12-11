# Ses Kayıt Rehberi — Eğitim Verisi Nasıl Kaydedilir?

Bu rehber, AlterLive'da **Ses Profili** oluşturmak için kaydedilecek sesin nasıl alınacağını anlatır. Modelin kalitesi büyük ölçüde kaydın kalitesine bağlıdır: **temiz 10 dakika, gürültülü 1 saatten iyidir.**

> ⚠️ **Rıza:** Sadece kendi sesini veya sesini kullanmak için **yazılı/açık rızasını aldığın** kişinin sesini kaydet. Uygulama profil oluştururken rıza sözleşmesini onaylatır.

---

## 1. Hangi eğitim kademesi ne kadar kayıt ister?

| Kademe | Gerekli temiz konuşma | Eğitim süresi (ROCm ile RX 9070 XT; karta göre değişir) | Sonuç |
|---|---|---|---|
| **Hızlı** | 3–10 dakika | ~30 dakika | Tanınabilir ses, bazı kelimelerde metalik/bulanık olabilir |
| **Standart** | 10–30 dakika | ~2 saat | Günlük kullanım için iyi |
| **Profesyonel** | 30–60+ dakika | ~4 saat | En doğal sonuç, duygusal geçişler ve nefesler dahil |

"Temiz konuşma" = sessizlikler çıkarıldıktan sonra kalan süre. 15 dakikalık bir kayıtta genelde 10–11 dakika konuşma çıkar.

---

## 2. Ekipman

| | Minimum | Önerilen |
|---|---|---|
| Mikrofon | Kulaklık mikrofonu / iyi bir telefon | USB kondenser veya dinamik mikrofon (ör. 1.000–3.000 TL sınıfı) |
| Ortam | Sessiz oda | Halı, perde, dolu kitaplık olan oda; gardırop önü bile işe yarar |
| Kayıt programı | Telefon ses kaydedici (WAV/yüksek kalite modu) | **Audacity** (ücretsiz) |
| Format | 44.1 kHz, 16 bit | **48 kHz, 24 bit, WAV, mono** |

**Kullanma:** MP3 düşük bit hızı (128 kbps altı), Bluetooth kulaklık mikrofonu, WhatsApp sesli mesajı, otomatik gürültü engelleme/“ses iyileştirme” filtreleri (Windows ses geliştirmeleri, NVIDIA Broadcast, Krisp vb. — kayıt sırasında kapat).

---

## 3. Ortamı hazırla

1. Klimayı, vantilatörü, buzdolabı yakınlığını, saatin tik takını kapat/uzaklaş.
2. Pencereyi kapat; trafik/köpek/inşaat saatlerinden kaçın.
3. Çıplak duvarlar yankı yapar. Arkana ve karşına battaniye/yorgan asmak çok etkilidir.
4. Telefonu sessize al (titreşim de mikrofona geçer).
5. 10 saniye **sessizlik** kaydet ve dinle: uğultu duyuyorsan ortamı düzelt.

---

## 4. Mikrofon ayarı

- Mikrofon ağzından **15–25 cm** uzakta, hafif yandan (ağzın tam karşısında değil — “p”, “b” patlamalarını önler). Varsa pop filtresi kullan.
- Kazancı (gain) öyle ayarla ki **normal konuşmada tepe seviye −12 dB civarında**, en yüksek kahkaha/bağırışta bile **−3 dB'yi geçmesin**. Kırpılma (clipping) geri döndürülemez.
- Kayıt boyunca mikrofon mesafesini ve ayarları **değiştirme**.

---

## 5. Ne okumalı / konuşmalı? (en önemli kısım)

Model, **kayıtta duyduğu ses çeşitliliğini** öğrenir. Sadece düz okuma kaydedersen model de düz konuşur.

**Kayıt stüdyosu sayfası bu metni cümle cümle, nasıl okunacağıyla birlikte gösterir;** okuma metninin tamamı Rehber'dedir (125 madde, serbest konuşma hariç okuması yaklaşık 12 dakika). Başka bir programla kaydedeceksen bölümler şöyle dağılmalı:

| Bölüm | Süre (Standart için) | İçerik |
|---|---|---|
| A. Doğal okuma | %35 | Haber metni, makale, hikâye — normal hızda |
| B. Serbest konuşma | %25 | Bir anını anlat, bir filmi özetle, tarif ver. Doğallık için en değerli kısım |
| C. Duygular | %20 | Aynı cümleleri **neşeli, üzgün, sinirli, heyecanlı, sakin, fısıltı, yüksek sesle** söyle |
| D. Soru / ünlem | %10 | Soru cümleleri, şaşırma, gülme, “hmm”, “ee” gibi doğal sesler |
| E. Perde aralığı | %10 | En kalın sesinden en ince sesine yavaşça “aaa” kaydırma; sayıları farklı tonlarda sayma |

İpuçları:
- Türkçe'nin tüm seslerini kapsamak için örnek cümleler: “Pijamalı hasta yağız şoföre çabucak güvendi.”, “Fahiş bluz güvencesi yağdırma ölçüsü.”, “Öğlen çay içip şöyle bir gezindik.”
- Hangi dilde kullanılacaksa o dilde kaydet; iki dil kullanılacaksa ikisini de kaydet.
- Kullanımda nasıl konuşacaksan kayıtta da öyle konuş (oyun yayını = enerjik, toplantı = sakin).
- Su iç; ağız şapırtısı ve boğaz sesleri modele geçer.
- Hata yapınca durma: 2 saniye bekle, cümleyi baştan söyle. Hatalı kısmı sonra kesersin ya da uygulama otomatik ayıklar.

---

## 6. Dosyaları teslim etme

- Her bölümü ayrı dosya olarak kaydedebilirsin: `ses_A_okuma.wav`, `ses_B_serbest.wav` …
- 1 dosya 1–20 dakika arası olsun (çok uzun tek dosya da olur, uygulama böler).
- Dosya içinde **başka bir konuşmacı, müzik, TV sesi olmasın.** Uygulama sessizlikleri ayıklar ama başka sesleri ayıramaz; duyduğu her şeyi öğrenir.
- Uygulamada: **Ses profilleri → + Yeni ses profili (eğit) → dosyaları seç → rıza beyanı → kademe ve ad → Eğitimi başlat.**

---

## 7. Video veya mevcut kayıtlardan ses

Video dosyaları da seçilebilir, sesi otomatik alınır. Uygulama müziği ayırmaz ve konuşmacıları birbirinden ayırmaz, bu yüzden:
- Dosyada **tek konuşmacı** olmalı; diğerlerini önceden kes.
- Müzikli kayıtlar kullanma; model müziği de sese karıştırır.
- Telefon görüşmesi kalitesindeki (8 kHz) kayıtlar sadece **Hızlı** kademe için uygundur.

---

## 8. Kontrol listesi

- [ ] 48 kHz / 24 bit / mono WAV
- [ ] Sessizlik testinde uğultu yok
- [ ] Tepe seviye −3 dB altında, kırpılma yok
- [ ] Tüm ses geliştirme/gürültü engelleme filtreleri kapalı
- [ ] A–E bölümlerinin hepsi var
- [ ] Kayıtta yalnızca tek konuşmacı
- [ ] Rıza sözleşmesi hazır
