"""Ses modeli eğitimi için okuma metni (bu proje için yazıldı; serbestçe kullanılabilir).

Model kayıtta duyduğu çeşitliliği öğrenir: düz okuma kaydedilirse düz konuşur. Bu yüzden metin bölümlere ayrılmıştır ve her
bölümün nasıl okunacağı yazılıdır. Türkçe metnin okuması aralarla yaklaşık 12 dakikadır, serbest konuşma bunun üstüne eklenir.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Bolum:
    ad: str
    yonerge: str
    cumleler: tuple[str, ...]


TURKCE = (
    Bolum("Doğal okuma", "Normal hızında, birine anlatır gibi oku.", (
        "Merhaba, bugün sesimi kaydediyorum ve her cümleyi doğal bir şekilde okumaya çalışıyorum.",
        "Sabah erkenden kalkıp pencereyi açtım; serin rüzgâr odanın içine doldu.",
        "Bu akşam ne yemek istersin? Makarna mı, yoksa sebze çorbası mı?",
        "Harika! Sonunda beklediğimiz haber geldi, hepimiz çok sevindik.",
        "Kütüphanedeki eski kitapların sayfaları sararmış, kenarları yıpranmıştı.",
        "Lütfen kapıyı kapatır mısın? İçerisi biraz soğumaya başladı.",
        "Güneş batarken deniz kıyısında yürümek bana her zaman iyi gelir.",
        "Üç yüz yirmi beş kilometrelik yolu dört saatte tamamladık.",
        "Çocuklar bahçede top oynarken kedi ağacın dalında uyuyordu.",
        "Şu an tam olarak ne demek istediğini anlayamadım, tekrar anlatır mısın?",
        "Böyle bir şeyi asla beklemiyordum, gerçekten çok şaşırdım!",
        "Öğretmenimiz derste yıldızların nasıl oluştuğunu anlattı.",
        "Yağmur yağınca sokaklar ıslak toprak kokusuyla doldu.",
        "Ğ harfi kelimenin başında kullanılmaz; ama dağ, yağmur, öğle gibi kelimelerde vardır.",
        "Fırından yeni çıkmış ekmeğin kokusu bütün mahalleyi sardı.",
        "Telefonum çaldığında toplantıdaydım, bu yüzden açamadım.",
        "Hafta sonu dağa çıkıp kamp kurmayı ve yıldızları izlemeyi planlıyoruz.",
        "Gerçekten üzgünüm, bu kadar geç kalacağımı tahmin etmemiştim.",
        "Pazardan domates, biber, salatalık ve biraz da peynir aldım.",
        "Işıkları kapatmayı unutma; çıkarken kapıyı da kilitle.",
        "Vapurun düdüğü duyulunca martılar havalanıp gökyüzüne dağıldı.",
        "Bu proje için en az altı ay çalışmamız gerekecek gibi görünüyor.",
        "Çay mı içersin, kahve mi? Ben şekersiz Türk kahvesi alacağım.",
        "Eyvah! Anahtarlarımı arabanın içinde unuttum galiba.",
        "Jüri üyeleri yarışmacıların performansını dikkatle değerlendirdi.",
        "Kış geldiğinde kalın montlarımızı, atkılarımızı ve eldivenlerimizi çıkarırız.",
        "Yavaşça nefes al, birkaç saniye tut ve sonra rahatça bırak.",
        "Ödevini bitirdiysen biraz dışarı çıkıp hava alabilirsin.",
        "Müzeyi gezerken eski çağlardan kalma çömleklere hayran kaldık.",
        "Zamanında yola çıkarsak trafiğe takılmadan varırız.",
        "Hiç düşündün mü, okyanusun en derin noktasında neler yaşıyor?",
        "Sevgili dostum, mektubunu aldım ve çok mutlu oldum.",
        "Bilgisayarı yeniden başlatınca sorun kendiliğinden düzeldi.",
        "Kuşlar sonbaharda sıcak ülkelere göç etmek için toplanır.",
        "Ne kadar güzel bir gün! Hadi parka gidip piknik yapalım.",
        "Doktor, ilacı günde iki kez tok karnına almamı söyledi.",
        "Bu şarkıyı her duyduğumda çocukluğum aklıma gelir.",
        "Haritaya göre köprüyü geçtikten sonra sola dönmemiz gerekiyor.",
        "Sessiz ol, bebek yeni uyudu; uyanmasını istemeyiz.",
        "Yıllar sonra eski arkadaşımla karşılaşınca ikimiz de gülmeye başladık.",
    )),
    Bolum("Uzun anlatım", "Nefesini doğal yerlerde al, acele etme. Bir hikâye anlatıyorsun.", (
        "Küçük kasabamızın meydanında, her cumartesi sabahı köylülerin taze sebze ve meyve getirdiği bir pazar kurulurdu.",
        "Dedem o pazara giderken beni de yanına alır, dönüşte mutlaka bir simit ve bir bardak ayran ısmarlardı.",
        "Yıllar geçti, kasaba büyüdü, meydanın yerine yüksek binalar yapıldı ama o sabahların kokusunu hâlâ hatırlıyorum.",
        "Geçen ay eski mahalleme gittiğimde, çocukken oynadığımız sokağın ne kadar küçük olduğunu görüp şaşırdım.",
        "Bir fincan kahve yapmak basit görünür; oysa suyun sıcaklığı ve çekirdeğin tazeliği tadı tamamen değiştirir.",
        "Yeni bir dil öğrenirken en zor kısım kelimeleri ezberlemek değil, yanlış yapmaktan korkmamayı öğrenmektir.",
        "Ormanın derinliklerine ilerledikçe kuş sesleri azaldı ve ayaklarımızın altındaki yapraklardan başka ses duyulmaz oldu.",
        "Gökyüzünün neden mavi göründüğünü merak edenlere, güneş ışığının havada farklı renklere saçıldığını anlatırız.",
        "Şehrin en eski köprüsü yüzlerce yıldır ayakta duruyor ve üzerinden her gün binlerce insan geçiyor.",
        "Toplantının sonunda herkes kendi görevini aldı ve bir sonraki buluşma için önümüzdeki perşembe günü kararlaştırıldı.",
        "Evde ekmek yapmak için una su, tuz ve maya ekleyip hamuru yoğurun, sonra üzerini örtüp bir saat dinlendirin.",
        "Bisikletin zincirini değiştirdikten sonra frenleri de kontrol ettim, çünkü uzun bir yokuştan inmem gerekiyordu.",
        "Tren istasyonuna vardığımızda son sefer çoktan gitmişti, biz de sabaha kadar bekleme salonunda oturduk.",
        "Arkadaşım geçen yıl küçük bir fırın açtı; şimdi her sabah gün doğmadan kalkıp ilk ekmekleri kendisi pişiriyor.",
        "Bahçedeki yaşlı ceviz ağacı, büyükbabamın gençliğinde diktiği fidandan bugünkü dev gövdesine ulaşmış.",
        "Kitabın sonunu okuyunca bütün olayların aslında en başından beri birbirine bağlı olduğunu anladım.",
        "Fotoğraf çekerken ışığın geldiği yönü ve arka planı düşünmek, pahalı bir makineden çok daha fazla işe yarar.",
        "Sabahları yürüyüşe çıkmaya başladığımdan beri hem daha iyi uyuyorum hem de gün içinde daha az yoruluyorum.",
        "Deprem çantasında su, el feneri, pil, düdük, ilk yardım malzemesi ve önemli belgelerin kopyaları bulunmalıdır.",
        "Müzik dinlerken yolculuğun nasıl geçtiğini anlamadım; bir de baktım ki otobüs terminale girmiş bile.",
        "Çocuklar okuldan dönünce önce ellerini yıkadı, sonra mutfaktaki sıcak çorbanın başına toplandı.",
        "Eskiden mektup yazar, cevabını haftalarca beklerdik; şimdi bir mesajın iletilmesi saniyeden kısa sürüyor.",
        "Üniversitede öğrendiğim en değerli şey, bilmediğim bir konuyu nasıl araştıracağımı öğrenmek oldu.",
        "Yaz tatilinde gittiğimiz koyda suyun dibi öyle berraktı ki yüzerken balıkları rahatça görebiliyorduk.",
        "Hava kararmadan kampa dönmek istiyorsak şu tepeyi aşıp dere boyunca aşağı doğru yürümeliyiz.",
    )),
    Bolum("Günlük konuşma", "Okuyor gibi değil, karşındakiyle konuşuyor gibi söyle. Toplantıda veya telefonda nasılsan öyle.", (
        "Selam, nasılsın? Uzun zamandır görüşemedik, neler yapıyorsun bakalım?",
        "Tamam, anladım. Yarın sabah ilk iş buna bakıp sana dönerim.",
        "Bir saniye, sesin biraz kesik geliyor, tekrar söyler misin?",
        "Yok canım, o kadar da önemli değil, sonra hallederiz.",
        "Bence bu fikir fena değil ama bütçeyi bir daha gözden geçirmemiz lazım.",
        "Ekranımı paylaşıyorum şimdi, görebiliyor musunuz? Şu tabloya bir bakalım.",
        "Kusura bakma, geç kaldım; yolda inanılmaz bir trafik vardı.",
        "Aslında ben de tam bunu söyleyecektim, aklımdan okudun resmen.",
        "Şöyle yapalım: sen ilk kısmı hazırla, ben de sunumu toparlayayım.",
        "Evet evet, doğru diyorsun, ben onu hiç öyle düşünmemiştim.",
        "Hmm, emin değilim açıkçası. Biraz düşünüp sana yazsam olur mu?",
        "Sağ ol, çok yardımcı oldun. Bir ihtiyacın olursa haber ver, tamam mı?",
        "Oyunu bu akşam açıyoruz, sen de gelsene, bir el atarız.",
        "Bugünlük bu kadar yeter bence, herkese iyi akşamlar, görüşürüz.",
        "Ne diyorsun, öğle yemeğine dışarı çıkalım mı yoksa sipariş mi verelim?",
    )),
    Bolum("Sevinçle", "Gülümseyerek, enerjik söyle.", (
        "İnanamıyorum, sınavı geçmişim! Bu akşam kutlamamız lazım!",
        "Çok teşekkür ederim, bu hediye harika olmuş, tam istediğim gibi!",
        "Tatile çıkıyoruz! Bavulları hazırlayın, yarın sabah yola düşüyoruz!",
        "Bak gördün mü, başaracağımızı söylemiştim, işte oldu!",
    )),
    Bolum("Üzgün", "Yavaş ve kısık, içinden gelmiyormuş gibi söyle.", (
        "Keşke o gün gitmeseydim, her şey çok farklı olabilirdi.",
        "Evde onsuz her şey çok sessiz, alışmak zor olacak.",
        "Elimden geleni yaptım ama yine de yetmedi galiba.",
        "Artık eskisi gibi görüşemiyoruz, zaman nasıl da geçti.",
    )),
    Bolum("Sinirli", "Sert ve vurgulu söyle; bağırmadan, kırpılma olmadan.", (
        "Bunu sana kaç kere söyledim, neden hâlâ aynı hatayı yapıyorsun?",
        "Yeter artık! Bu kadar saygısızlığa katlanmak zorunda değilim.",
        "Söz vermiştin, şimdi kalkmış bana bahane mi anlatıyorsun?",
        "Bir daha sormadan eşyalarıma dokunma, çok net söylüyorum.",
    )),
    Bolum("Heyecanlı", "Hızlı ve nefes nefese, bir şey olmuş gibi söyle.", (
        "Çabuk gel, çabuk, buraya bak, kimi gördüm tahmin edemezsin!",
        "Son dakika geldi, top ağlarda, stadyum yerinden oynuyor!",
        "Dur dur dur, bir fikrim var, bu kesinlikle işe yarayacak!",
        "Sahneye çıkmama beş dakika kaldı, kalbim yerinden çıkacak!",
    )),
    Bolum("Sakin", "Çok yavaş ve yumuşak, birini rahatlatır gibi söyle.", (
        "Merak etme, her şey yoluna girecek; şimdi derin bir nefes al.",
        "Acelemiz yok, istediğin kadar düşünebilirsin, ben buradayım.",
        "Gözlerini kapat ve dalgaların sesini dinlediğini hayal et.",
        "Bugün çok çalıştın, biraz dinlenmeyi hak ettin.",
    )),
    Bolum("Fısıltı", "Fısıldayarak söyle; mikrofona yaklaşma.", (
        "Sessiz ol, biri geliyor, kapının arkasına saklan.",
        "Sana bir sır vereceğim ama kimseye söylemeyeceksin.",
        "Şşş, film başlıyor, sonra konuşuruz.",
        "Herkes uyuyor, ayakkabılarını çıkarıp içeri öyle gir.",
    )),
    Bolum("Soru ve ünlem", "Tonlamayı abart: soruda sesin yükselsin, ünlemde şaşır.", (
        "Gerçekten mi? Sen de mi oradaydın?",
        "Nasıl yani, her şeyi baştan mı yapacağız?",
        "Vay canına! Bunu tek başına mı hazırladın?",
        "Aa, sen buralarda ne arıyorsun böyle?",
        "Peki ya işe yaramazsa, o zaman ne yapacağız?",
        "Hayır! Olamaz! Bunu nasıl unuturum ben?",
        "Sahi, geçen gün bana ne anlatacaktın?",
        "Ha ha ha, bu çok komikti, dur bir daha anlat!",
        "Off, ne kadar sıcak bir gün, dayanılacak gibi değil.",
        "Ee, sonra ne oldu? Anlatsana, merak ettim!",
    )),
    Bolum("Perde aralığı", "Sesini zorlamadan kalından inceye kaydır. Boğazını yorma; sayıları farklı tonlarda say.", (
        "Aaaaa: en kalın sesinden en ince sesine yavaşça çık, sonra geri in.",
        "Bir, iki, üç, dört, beş: her sayıda sesini biraz daha incelt.",
        "Altı, yedi, sekiz, dokuz, on: her sayıda sesini biraz daha kalınlaştır.",
        "Bu cümleyi olabildiğince kalın bir sesle söylüyorum.",
        "Bu cümleyi olabildiğince ince bir sesle söylüyorum.",
        "Ooooo, eeeee, iiiii, uuuuu: her birini rahat bir tonda uzat.",
    )),
    Bolum("Serbest konuşma", "En değerli bölüm. Metni okuma: konuyu gördükten sonra bir iki dakika kendi sözlerinle anlat.", (
        "Serbest konuş: Çocukluğundan aklında kalan bir anıyı anlat.",
        "Serbest konuş: En son izlediğin film veya diziyi özetle.",
        "Serbest konuş: En iyi yaptığın yemeğin tarifini adım adım ver.",
        "Serbest konuş: İşini veya bugün yaptıklarını birine anlatır gibi anlat.",
        "Serbest konuş: Gitmek istediğin bir yeri ve nedenini anlat.",
    )),
)

INGILIZCE = (
    Bolum("İngilizce", "Türkçede olmayan sesleri (th, w) içerir. Çeviri modunda İngilizce çıkış için bir kısmını da böyle oku.", (
        "The weather was warm on Thursday, so we walked through the quiet park together.",
        "Would you like some water, or would you rather have a cup of tea with me?",
        "I think three of those thin wooden boards will be enough for the whole shelf.",
        "What a wonderful surprise! I really wasn't expecting to see you here this week.",
        "They thought about the theory for a while, and then they wrote it all down.",
        "Why would anyone want to work on the weekend when the weather is this good?",
        "The red car turned right at the corner and drove over the old river bridge.",
        "Could you please send me the report before the meeting starts this afternoon?",
        "This is the third time this month that the machine has stopped working.",
        "Her brother bought a beautiful leather bag for their mother's birthday.",
        "We should think about whether this is really worth the time and the money.",
        "The children were laughing while their father tried to catch the little white dog.",
        "I'm sorry, I didn't quite catch that. Could you say it one more time, please?",
        "Everyone agreed that the new design looks much better than the previous version.",
        "She usually wakes up early, makes breakfast, and reads the news on her phone.",
        "There are thousands of stars in the sky tonight, and the moon is very bright.",
        "Honestly, I wasn't sure it would work, but the results were better than we hoped.",
        "Please remember to wash your hands and turn off the lights when you leave.",
        "With a little more practice, you'll speak with much more confidence than before.",
        "Let's take a short break, and then we can go through the rest of the plan.",
    )),
)


def sirali(bolumler: tuple[Bolum, ...]) -> list[tuple[Bolum, str]]:
    return [(b, c) for b in bolumler for c in b.cumleler]


def markdown(bolumler: tuple[Bolum, ...] = TURKCE) -> str:
    """Rehberde gösterilen okunabilir metin."""
    s = []
    for b in bolumler:
        s.append(f"### {b.ad}\n\n*{b.yonerge}*\n")
        s.extend(f"{i}. {c}" for i, c in enumerate(b.cumleler, 1))
        s.append("")
    return "\n".join(s)
