"""İşçi Stüdyo servisi giriş noktası.

Dosya yoluyla çalışır: python <py/isci>/studyo/servis.py
stdin'den satır başına bir JSON istek okur, stdout'a yanıt/olay yazar (UTF-8).
"""
import sys
from pathlib import Path

_UST = str(Path(__file__).resolve().parents[1])
if _UST not in sys.path:
    sys.path.insert(0, _UST)

from studyo import SURUM  # noqa: E402
from studyo.protokol import Servis  # noqa: E402


def yontemleri_kaydet(servis: Servis) -> None:
    """Sonraki görevler yöntemlerini buraya ekler."""
    servis.kaydet("servis.ping", lambda p: {"tamam": True})


def _utf8_yap() -> None:
    for akis, ek in ((sys.stdin, {}), (sys.stdout, {"newline": "\n"})):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace", **ek)
        except (AttributeError, ValueError):
            pass


def main(argv=None, kayitlar=()) -> int:
    _utf8_yap()

    def yaz(satir: str) -> None:
        sys.stdout.write(satir + "\n")
        sys.stdout.flush()

    servis = Servis(yaz)
    yontemleri_kaydet(servis)
    for kayit in kayitlar:
        kayit(servis)
    v = sys.version_info
    servis.yayinla("servis.hazir", {"surum": SURUM, "python": f"{v.major}.{v.minor}.{v.micro}"})
    try:
        for satir in sys.stdin:
            satir = satir.strip()
            if satir:
                servis.isle(satir)
    finally:
        servis.kapat()
    return 0


if __name__ == "__main__":
    sys.exit(main())
