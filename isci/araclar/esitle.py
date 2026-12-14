"""Tek kaynak isci/src/isci/: AvenoxBeyin paketi extras/isci-yonet/ buradan eşitlenir.

  python3 isci/araclar/esitle.py            # kopyala
  python3 isci/araclar/esitle.py --denetle  # fark varsa listele, çıkış 1 (test bunu kullanır)
"""
import filecmp
import shutil
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
KAYNAK = KOK / "isci" / "src" / "isci"
HEDEF = KOK / "extras" / "isci-yonet"
DOSYALAR = ("isci_yonet.py", "isci_mcp.py", "ajanlar.py", "aktar.py", "inceleme.schema.json", "SKILL.md")


def farklar():
    f = [ad for ad in DOSYALAR if not (HEDEF / ad).is_file() or not filecmp.cmp(KAYNAK / ad, HEDEF / ad, shallow=False)]
    kaynak = {p.name for p in (KAYNAK / "ajanlar").glob("*.md")}
    hedef = {p.name for p in (HEDEF / "ajanlar").glob("*.md")} if (HEDEF / "ajanlar").is_dir() else set()
    f += [f"ajanlar/{ad}" for ad in sorted(kaynak ^ hedef)]
    f += [f"ajanlar/{ad}" for ad in sorted(kaynak & hedef)
          if not filecmp.cmp(KAYNAK / "ajanlar" / ad, HEDEF / "ajanlar" / ad, shallow=False)]
    return f


def esitle():
    for ad in DOSYALAR:
        shutil.copyfile(KAYNAK / ad, HEDEF / ad)
    if (HEDEF / "ajanlar").is_dir():
        shutil.rmtree(HEDEF / "ajanlar")
    shutil.copytree(KAYNAK / "ajanlar", HEDEF / "ajanlar")


if __name__ == "__main__":
    if "--denetle" in sys.argv:
        f = farklar()
        print("\n".join(f) if f else "eşit")
        sys.exit(1 if f else 0)
    esitle()
    print(f"eşitlendi: {HEDEF}")
