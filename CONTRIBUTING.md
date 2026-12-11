# Katkı rehberi

Katkın için teşekkürler. Bu sayfa hata bildirmeyi, öneri sunmayı ve kod göndermeyi anlatır.

## Hata bildirmek

1. Uygulamada **Ayarlar → Destek → Tanılama raporu oluştur** ile raporu kaydet. Uygulama açılmıyorsa komut satırından al:

   ```powershell
   .venv\Scripts\python.exe -m alterlive --tanilama rapor.txt
   ```

2. Raporu gönder öncesinde aç ve göz at. Profil adları, adın ve kişisel klasör yolların rapordan çıkarılır, ama son günlük satırları da rapora girer.
3. Yeni bir "Hata bildirimi" aç: ne yaptın, ne bekliyordun, ne oldu. Raporu ekle.

Kişilerin yüzünü veya sesini içeren dosyaları **ekleme**. Sorunu göstermek gerekiyorsa demo karakter Nova'yla veya kendi kaydınla yeniden üret.

## Öneri sunmak

"Özellik önerisi" şablonunu kullan. Gizlilik ve sorumlu kullanım ilkelerine uymayan öneriler kabul edilmez. Bunlar gerçek bir kişiyi rızası olmadan taklit etmeyi kolaylaştıran, filigranı kaldıran ya da sesi buluta gönderen özelliklerdir.

## Geliştirme ortamı

```powershell
kurulum\kur.bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Göndermeden önce:

```powershell
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m pytest
```

`tests/` modelsiz çalışır, birkaç saniye sürer ve GitHub Actions'ta da koşar. Modellerle ve gerçek cihazlarla çalışan daha uzun testler `tools/` altındadır:

| Komut | Ne test eder | Süre |
|---|---|---|
| `python tools/hata_test.py` | Bozuk dosya, kopan internet, olmayan cihaz, üst üste basılan düğme | ~5 dk |
| `python tools/uctan_uca_test.py` | Arayüz, profiller, canlı motorlar | ~5 dk |
| `python tools/altyazi_test.py` | Altyazı hattı | ~1 dk |
| `python tools/dil_kontrol.py` | 18 dilin çeviri dosyaları ve seslendirmesi | ~3 dk |

Bu testler gerçek ayarlarına dokunmaz (geçici ayar dosyası kullanır) ve sesi yalnızca sanal cihazlara gönderir.

## Kod düzeni

- Kod, açıklamalar ve arayüz metinleri **Türkçedir**. Değişken ve işlev adları da Türkçe ve ASCII'dir (`yuz_profili`, `ceviri_zinciri`).
- Kod ile arayüz metnini ayrı tut, kullanıcıya teknik hata metni gösterme. Kullanıcının yapabileceği bir şey söyle (`arayuz/ortak.py: anlasilir_ses_hatasi`).
- DirectML oturumları tek bir GPU iş parçacığında çalışmalıdır: `runtime.onnx.Model` bunu senin yerine yapar.
- Güvenilmeyen dosya yüklenmez: `torch.load(..., weights_only=True)`, `np.load(..., allow_pickle=False)`.
- Yeni bir model eklerken lisansını `docs/MODEL_LISANSLARI.md`'ye yaz. Ticari olmayan lisanslı modeller kabul edilir; lisansı belirsiz olanlar edilmez.
- Satır uzunluğu 120.

## Lisans

Gönderdiğin kod MIT lisansıyla yayımlanır.
