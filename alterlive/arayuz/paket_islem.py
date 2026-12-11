"""Profil paketlerini (.alprofil) dışa/içe aktarma diyalogları (yüz ve ses sekmeleri ortak)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

from ..core import paket, profiller
from .diyaloglar import ProfilRizaDiyalogu
from .ortak import hata_goster

FILTRE = f"AlterLive profili (*{paket.UZANTI})"
ACMA_FILTRE = f"AlterLive profili (*{paket.UZANTI} *{paket.ESKI_UZANTI})"


def disa_aktar(parent, meta: dict | None) -> None:
    if not meta:
        QMessageBox.information(parent, "Profil seç", "Önce dışa aktarılacak profili seç.")
        return
    if meta.get("kademe") == "demo" and meta.get("tur") == "ses" and not Path(meta["klasor"], "model.pth").exists():
        QMessageBox.information(parent, "Demo", "Bu demo profil uygulamayla birlikte gelir; dışa aktarmaya gerek yok.")
        return
    yol, _ = QFileDialog.getSaveFileName(parent, "Profili dışa aktar", f"{profiller.guvenli_ad(meta['ad'])}{paket.UZANTI}",
                                         FILTRE)
    if not yol:
        return
    try:
        hedef = paket.disa_aktar(meta, Path(yol))
    except Exception as e:  # noqa: BLE001
        hata_goster(parent, "Dışa aktarılamadı", str(e))
        return
    QMessageBox.information(parent, "Dışa aktarıldı",
                            f"{hedef.name} oluşturuldu ({hedef.stat().st_size / 1e6:.1f} MB).\n\n"
                            "Paylaşırken unutma: profildeki kişinin rızası yalnızca onun izin verdiği kullanımlar için "
                            "geçerlidir (Sözleşme madde 2).")


def ice_aktar(parent, ayarlar, tur: str) -> dict | None:
    yol, _ = QFileDialog.getOpenFileName(parent, "Profil içe aktar", "", ACMA_FILTRE)
    if not yol:
        return None
    try:
        b = paket.bilgi(Path(yol))
    except Exception as e:  # noqa: BLE001
        hata_goster(parent, "Geçersiz paket", str(e))
        return None
    if b["paket"]["tur"] != tur:
        ad = {"yuz": "yüz", "ses": "ses"}[b["paket"]["tur"]]
        QMessageBox.warning(parent, "Farklı tür", f"Bu bir {ad} profili; ilgili sekmeden içe aktar.")
        return None
    r = b["profil"].get("riza") or {}
    beyan = {"kendim": "kendi yüzü/sesi", "rizali_kisi": f"rızalı kişi ({r.get('rizali_kisi', '')})",
             "kurgusal": "kurgusal/yapay"}.get(r.get("beyan"), "belirtilmemiş")
    if QMessageBox.question(parent, "Profili içe aktar",
                            f"Profil: {b['paket']['ad']}\nOluşturanın beyanı: {beyan} — {r.get('ad_soyad', '?')}\n\n"
                            "Devam edersen bu profili kullanma hakkın olduğunu ayrıca beyan etmen istenecek.") \
            != QMessageBox.StandardButton.Yes:
        return None
    rd = ProfilRizaDiyalogu(tur, (ayarlar.sozlesme_onayi or {}).get("ad_soyad", ""), parent)
    if rd.exec() != QDialog.DialogCode.Accepted:
        return None
    try:
        meta = paket.ice_aktar(Path(yol), rd.kayit())
    except Exception as e:  # noqa: BLE001
        hata_goster(parent, "İçe aktarılamadı", str(e))
        return None
    QMessageBox.information(parent, "İçe aktarıldı", f"\"{meta['ad']}\" profili eklendi.")
    return meta
