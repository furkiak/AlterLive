"""Kalıcı kullanıcı ayarları (proje kökünde ayarlar.json — taşınabilir kurulum)."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .modeller import KOK

DOSYA = Path(os.environ.get("ALTERLIVE_AYAR_DOSYASI", KOK / "ayarlar.json"))   # testler ayrı dosya kullanabilir
log = logging.getLogger(__name__)
_UYGUN_DEGIL = object()


def _uygun(v, varsayilan):
    """Elle bozulmuş dosyadaki yanlış türlü değer arayüzü düşürmesin: varsayılanla aynı türde değilse kullanılmaz."""
    if varsayilan is None:      # int | None, dict | None alanları
        return v if v is None or (isinstance(v, (int, dict)) and not isinstance(v, bool)) else _UYGUN_DEGIL
    if isinstance(varsayilan, bool):
        return v if isinstance(v, bool) else _UYGUN_DEGIL
    if isinstance(varsayilan, float):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else _UYGUN_DEGIL
    if isinstance(varsayilan, int):
        return v if isinstance(v, int) and not isinstance(v, bool) else _UYGUN_DEGIL
    return v if isinstance(v, type(varsayilan)) else _UYGUN_DEGIL


@dataclass
class Ayarlar:
    sozlesme_onayi: dict | None = None        # {"ad_soyad", "tarih", "surum"}
    saglayici: str = "otomatik"
    kamera: int = 0
    kamera_cozunurluk: list = field(default_factory=lambda: [1280, 720])
    mikrofon: int | None = None
    ses_cikisi: int | None = None             # varsayılan: VB-Cable "CABLE Input"
    izleme_cikisi: int | None = None          # kulaklıkta kendini duyma (isteğe bağlı)
    # Cihaz numaraları Windows'ta cihaz eklenip çıkınca değişir: seçim adla geri yüklenir
    mikrofon_adi: str = ""
    ses_cikisi_adi: str = ""
    izleme_cikisi_adi: str = ""
    on_ayar: str = "dengeli"                  # ultra | dengeli | kaliteli
    yuz_profili: str = ""
    ses_profili: str = ""
    yari_ton: float = 0.0
    kullanici_f0_medyan: float = 0.0          # kalibrasyonla ölçülen kendi perde medyanın
    senkron_otomatik: bool = True
    senkron_ms: float = 0.0
    gorunur_filigran: bool = True
    maske_yumusaklik: float = 0.3
    renk_esleme: float = 0.0
    iyilestirme: float = 0.0
    ortulme_maskesi: bool = False
    arka_plan: str = "kapali"                 # kapali | bulanik | gorsel | renk
    arka_plan_bulaniklik: float = 0.6
    arka_plan_gorsel: str = ""
    ceviri_modu: bool = False                 # Türkçe konuşma → seçili sesle İngilizce
    ton_gucu: float = 0.7                     # 0 kapalı … 1 tam: konuşmanın heyecanı İngilizceye ne kadar taşınır
    cevirmen_modu: bool = False               # Türkçe ses İngilizcenin altında kısık duyulur
    hedef_dil: str = "en"                     # konuşma çevirisinin dili
    # altyazı (dinlenen her ses)
    altyazi_hedef: str = "tr"
    altyazi_kaynak: str = "auto"              # auto | dil kodu
    altyazi_cihaz: str = ""                   # boş: varsayılan hoparlör
    altyazi_muzik: bool = False               # konuşma algılama yerine ses düzeyi
    altyazi_ozgun: bool = False               # çevirinin altında özgün metin
    altyazi_yazi_boyut: int = 26
    altyazi_yazi_renk: str = "#ffffff"
    altyazi_kenar_renk: str = "#000000"
    altyazi_arka_opak: int = 45               # %
    altyazi_satir: int = 2
    altyazi_kaybolma_sn: float = 6.0
    altyazi_konum: list = field(default_factory=list)      # [x, y, g, y] boş: ekranın altı
    # görünüm
    gorunum: str = "koyu"                     # koyu | acik | sistem
    saydamlik: float = 0.5                    # 0 buzlu … 1 çok şeffaf (macOS 27 saydamlık ayarı gibi)
    masaustu_bulaniklik: bool = False         # Windows 11 Acrylic: masaüstü camın arkasından görünür
    # davranış
    tepsiye_kucult: bool = True               # çalışırken pencereyi kapatmak uygulamayı tepsiye indirir
    kisayollar: bool = True                   # sistem geneli kısayol tuşları

    @classmethod
    def yukle(cls) -> Ayarlar:
        if not DOSYA.exists():
            return cls()
        try:
            veri = json.loads(DOSYA.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("ayar dosyası okunamadı, varsayılanlar kullanılıyor: %s", DOSYA)
            return cls()
        if not isinstance(veri, dict):
            return cls()
        varsayilan = cls()
        temiz = {}
        for f in fields(cls):
            if f.name in veri:
                v = _uygun(veri[f.name], getattr(varsayilan, f.name))
                if v is not _UYGUN_DEGIL:
                    temiz[f.name] = v
        a = cls(**temiz)
        if len(a.kamera_cozunurluk) != 2 or not all(isinstance(x, int) and x > 0 for x in a.kamera_cozunurluk):
            a.kamera_cozunurluk = varsayilan.kamera_cozunurluk
        return a

    def kaydet(self) -> None:
        # önce geçici dosyaya: yazarken elektrik kesilirse eski ayarlar (ve rıza kaydı) kaybolmasın
        gecici = DOSYA.with_name(DOSYA.name + ".tmp")
        gecici.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        gecici.replace(DOSYA)


# Ön ayarlar: hız ↔ kalite
ON_AYARLAR = {
    "ultra": {"ad": "Ultra düşük gecikme", "degistirici": "inswapper_128", "iyilestirme": 0.0,
              "blok_sn": 0.06, "capraz_sn": 0.03, "baglam_sn": 0.6},
    "dengeli": {"ad": "Dengeli", "degistirici": "inswapper_128", "iyilestirme": 0.0,
                "blok_sn": 0.10, "capraz_sn": 0.04, "baglam_sn": 0.8},
    "kaliteli": {"ad": "Kaliteli", "degistirici": "hyperswap_1a_256", "iyilestirme": 0.6,
                 "blok_sn": 0.16, "capraz_sn": 0.05, "baglam_sn": 1.2},
}
