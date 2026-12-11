# Güvenlik ve kötüye kullanım

## Güvenlik açığı bildirmek

Güvenlik açıklarını herkese açık bir "issue" olarak **yazma**. GitHub'ın **Security → Report a vulnerability** (özel güvenlik bildirimi) özelliğini kullan. Açığın ne olduğunu, nasıl yeniden üretileceğini ve etkisini yaz.

Özellikle ilgilendiğimiz konular:
- `.alprofil` profil paketlerinin içe aktarılırken kod çalıştırması veya klasör dışına dosya yazması;
- indirilen modellerin veya profil dosyalarının güvensiz yüklenmesi;
- sesin, görüntünün ya da dökümün kullanıcı istemeden bilgisayar dışına çıkması;
- filigranın uygulama ayarlarıyla kapatılabilmesi (görünmez filigran her zaman açık olmalıdır).

## Kötüye kullanım

Bu yazılım yalnızca kendi yüzün ve sesin, açık rızası olan kişilerinki ve kurgusal karakterler için tasarlandı. Uygulama sözleşme onayı, profil başına rıza beyanı ve filigran zorunlu tutar ([Rıza ve Sorumluluk Sözleşmesi](docs/RIZA_SOZLESMESI.md)).

Bu korumaları kaldıran çatallar (fork), rızasız taklidi kolaylaştıran değişiklikler ve dolandırıcılık veya taciz amaçlı kullanım bu projenin amacıyla bağdaşmaz. Seslendirme modelinin lisansı da bu kullanımları yasaklar ([Model lisansları](docs/MODEL_LISANSLARI.md)).

Bir kaydın bu araçla üretilip üretilmediğini uygulamadaki **Filigran doğrula** sayfası denetler.
