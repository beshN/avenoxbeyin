"""Eklenti altyapısı: `studyo/ek_*.py` dosyaları servis açılışında otomatik yüklenir.

Her ek, `kaydet(ctx: EkBaglam) -> None` işlevini sağlar; yöntemlerini (`ctx.yontem`), MCP araçlarını
(`ctx.arac`) ve oturum kancalarını (`ctx.yonetici.olay_dinle` vb.) orada kaydeder. Bozuk bir ek yalnız
kendisini düşürür.
"""
import importlib
import importlib.util
import pkgutil
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from studyo.protokol import Servis


@dataclass
class EkBaglam:
    servis: Servis
    yonetici: Any            # OturumYoneticisi | None
    depo: Any                # IsDeposu
    kok: Path
    kota: Any                # Kota
    yayinla: Callable[[str, dict], None]
    ortam_oku: Callable[[], dict]   # servis._ortam_oku sonucu, 60 sn önbellekli

    def yontem(self, ad: str, fn: Callable[[dict], Any], *, arka_plan: bool = False) -> None:
        if ad in self.servis._yontemler:
            raise ValueError(f"yöntem zaten kayıtlı: {ad}")
        self.servis.kaydet(ad, fn, arka_plan=arka_plan)

    def arac(self, ad: str, fn: Callable[[str, dict], dict], tanim: dict) -> None:
        """MCP aracı kaydeder. `fn(oturum, arg)` → {"metin", "guvensiz", "yapi", "hata"}."""
        if self.yonetici is None:
            raise RuntimeError("oturum yöneticisi yok: MCP aracı kaydedilemez")
        self.yonetici.mcp_arac_kaydet(ad, fn, tanim)


def _ek_modulleri(paket) -> list:
    """[(ad, yükleyici)] sıralı. `paket`: içe aktarılabilir paket adı (ör. "studyo") ya da klasör yolu."""
    if isinstance(paket, str) and not Path(paket).is_dir():
        pk = importlib.import_module(paket)
        adlar = sorted(m.name for m in pkgutil.iter_modules(pk.__path__) if m.name.startswith("ek_"))
        return [(a, lambda a=a: importlib.import_module(f"{paket}.{a}")) for a in adlar]
    sonuc = []
    for yol in sorted(Path(paket).glob("ek_*.py")):
        def yukle_(yol=yol):
            spec = importlib.util.spec_from_file_location(f"_ek_{yol.stem}_{abs(hash(str(yol)))}", yol)
            m = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = m
            spec.loader.exec_module(m)
            return m
        sonuc.append((yol.stem, yukle_))
    return sonuc


def yukle(ctx: EkBaglam, paket="studyo") -> list[str]:
    """`ek_*` modüllerini sıralı yükler, her birinin `kaydet(ctx)`ini çağırır; yüklenenlerin adlarını döner."""
    yuklenen = []
    for ad, yukleyici in _ek_modulleri(paket):
        try:
            yukleyici().kaydet(ctx)
        except Exception:
            print(f"[eklentiler] {ad} yüklenemedi:", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            continue
        yuklenen.append(ad)
    return yuklenen
