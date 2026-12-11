"""Konuşma dökümü: altyazı ve çeviri cümlelerini zamanıyla bellekte tutar, istenince SRT veya düz metin kaydeder.

Döküm yalnızca kullanıcı "Kaydet" dediğinde diske yazılır; uygulama kapanınca kaybolur.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

EN_AZ_GORUNME_SN = 1.2       # SRT'de çok kısa cümleler okunabilsin


@dataclass
class Satir:
    bas: float               # dökümün başından saniye
    bit: float
    metin: str               # gösterilen metin (çeviri)
    ozgun: str = ""          # duyulan / söylenen metin
    dil: str = ""            # özgün metnin dili


def _srt_zaman(sn: float) -> str:
    ms = max(0, round(sn * 1000))
    s, ms = divmod(ms, 1000)
    d, s = divmod(s, 60)
    sa, d = divmod(d, 60)
    return f"{sa:02d}:{d:02d}:{s:02d},{ms:03d}"


def saat_yazisi(sn: float) -> str:
    s = max(0, int(sn))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


class Dokum:
    def __init__(self, en_fazla: int = 5000, saat=time.monotonic):
        self.satirlar: deque[Satir] = deque(maxlen=en_fazla)
        self._saat = saat
        self._t0: float | None = None

    def __len__(self) -> int:
        return len(self.satirlar)

    def temizle(self) -> None:
        self.satirlar.clear()
        self._t0 = None

    def ekle(self, metin: str, ozgun: str = "", dil: str = "", sure_sn: float = 0.0, gecikme_sn: float = 0.0) -> Satir | None:
        """Biten bir cümle. sure_sn: konuşmanın süresi; gecikme_sn: konuşma bitişinden bu ana geçen süre."""
        metin, ozgun = metin.strip(), ozgun.strip()
        if not metin:
            return None
        simdi = self._saat()
        bit_mutlak = simdi - max(0.0, gecikme_sn)
        if self._t0 is None:
            self._t0 = bit_mutlak - max(0.0, sure_sn)
        bit = bit_mutlak - self._t0
        bas = max(0.0, bit - max(0.0, sure_sn))
        if self.satirlar and bas < self.satirlar[-1].bit:      # sıra bozulmasın (ölçüm payı)
            bas = self.satirlar[-1].bit
            bit = max(bit, bas)
        s = Satir(bas, bit, metin, ozgun if ozgun != metin else "", dil)
        self.satirlar.append(s)
        return s

    def srt(self, ozgun_da: bool = False) -> str:
        satirlar = list(self.satirlar)
        parcalar = []
        for i, s in enumerate(satirlar):
            sonraki = satirlar[i + 1].bas if i + 1 < len(satirlar) else float("inf")
            bit = min(max(s.bit, s.bas + EN_AZ_GORUNME_SN), max(s.bit, sonraki))
            yazi = s.metin + (f"\n{s.ozgun}" if ozgun_da and s.ozgun else "")
            parcalar.append(f"{i + 1}\n{_srt_zaman(s.bas)} --> {_srt_zaman(bit)}\n{yazi}\n")
        return "\n".join(parcalar)

    def duz_metin(self, ozgun_da: bool = True) -> str:
        satirlar = []
        for s in self.satirlar:
            satirlar.append(f"[{saat_yazisi(s.bas)}] {s.metin}")
            if ozgun_da and s.ozgun:
                satirlar.append(f"           {s.dil.upper() + ': ' if s.dil else ''}{s.ozgun}")
        return "\n".join(satirlar) + ("\n" if satirlar else "")

    def kaydet(self, yol: Path | str, ozgun_da: bool = True) -> Path:
        """Uzantı .srt ise altyazı dosyası, değilse zaman damgalı düz metin. UTF-8 (BOM'lu: Windows oynatıcıları için)."""
        yol = Path(yol)
        icerik = self.srt(ozgun_da) if yol.suffix.lower() == ".srt" else self.duz_metin(ozgun_da)
        gecici = yol.with_name(yol.name + ".tmp")
        gecici.write_text(icerik, encoding="utf-8-sig")
        gecici.replace(yol)
        return yol
