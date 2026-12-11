import argparse
import multiprocessing
import sys


def _komut_satiri() -> int | None:
    """Arayüzsüz komutlar. None: arayüz açılsın."""
    p = argparse.ArgumentParser(prog="python -m alterlive", description="AlterLive — yerel yüz ve ses dönüştürme")
    p.add_argument("--surum", action="store_true", help="sürümü yaz ve çık")
    p.add_argument("--tanilama", nargs="?", const="-", metavar="DOSYA",
                   help="tanılama raporunu dosyaya (verilmezse ekrana) yaz ve çık")
    a, _ = p.parse_known_args()
    if a.surum:
        from . import __version__
        print(__version__)
        return 0
    if a.tanilama:
        from .core import tanilama
        if a.tanilama == "-":
            sys.stdout.reconfigure(encoding="utf-8")
            print(tanilama.rapor())
        else:
            print(tanilama.kaydet(a.tanilama))
        return 0
    return None


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sonuc = _komut_satiri()
    if sonuc is not None:
        sys.exit(sonuc)
    from .arayuz.ana import main
    sys.exit(main())
