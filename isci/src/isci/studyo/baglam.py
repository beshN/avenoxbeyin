"""Stüdyo bağlam kurucu: işin kuralları + bellek özeti + tür yönergesinden sistem önsözü.

Yalnız OKUR: kuralları yazmak isler.py'nin işidir. İş, düz bir sözlüktür (ad, tur, klasor, beyin).
Hata olursa iş durmaz: ilgili bölüm atlanır, `bilgi` nedenini taşır.
"""
import importlib.util
import sys
from pathlib import Path

_IY = None

TUR_YONERGESI = {
    "uretim": "Ürettiğin dosyaları `ciktilar/` altına yaz; referanslar `referanslar/`te.",
    "kod": "Değişiklikleri doğrudan bu klasörde yap; commit atma.",
}
BELLEK_SINIRI = 6000
_BELLEK_SORGU_LIMITI = "8"
_YEREL_BELLEK_SATIR = 3


def isci_yonet():
    """isci_yonet.py'yi dosya yoluyla bir kez yükler."""
    global _IY
    if _IY is None:
        yol = Path(__file__).resolve().parents[1] / "isci_yonet.py"
        spec = importlib.util.spec_from_file_location("isci_yonet_studyo_baglam", yol)
        modul = importlib.util.module_from_spec(spec)
        eski = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec.loader.exec_module(modul)
        finally:
            sys.dont_write_bytecode = eski
        _IY = modul
    return _IY


def _oku(yol: Path) -> str:
    return yol.read_text(encoding="utf-8", errors="replace")


def _kes(metin: str, sinir: int) -> str:
    if sinir is None or len(metin) <= sinir:
        return metin
    not_ = "\n[... kısaltıldı]"
    return metin[:max(0, sinir - len(not_))] + not_ if sinir > len(not_) else metin[:max(0, sinir)]


def _yerel_kural_ek(iy, klasor: str, kalan: int):
    """Beyin bağlıyken ek bölüm: yerel .isci/Kurallar.md (varsa, içeriği varsa). (metin, yol) ya da ("", None)."""
    yol = Path(klasor) / ".isci" / "Kurallar.md"
    try:
        if not yol.is_file():
            return "", None
        govde = iy.gizle(_oku(yol)).strip()
    except OSError:
        return "", None
    baslik = "--- YEREL KURALLAR (.isci/Kurallar.md) ---\n"
    if not govde or kalan <= len(baslik) + 40:
        return "", None
    return baslik + _kes(govde, kalan - len(baslik) - 1) + "\n", yol


def _kurallar(is_: dict, kural_siniri):
    """(metin, bilgi). Beyin bağlıysa kural_onsozu, değilse <klasor>/.isci/Kurallar.md."""
    iy = isci_yonet()
    beyin = is_.get("beyin") or None
    klasor = str(is_.get("klasor") or "")
    if beyin and beyin.get("kasa"):
        try:
            sinir = kural_siniri or iy.KURAL_SINIRI
            metin, bilgi = iy.kural_onsozu(beyin["kasa"], klasor, sinir)
        except Exception as e:  # kurallar okunamadı diye iş durmaz
            return "", {"kasa": beyin.get("kasa"), "hata": f"kurallar okunamadı ({type(e).__name__})"}
        bilgi = dict(bilgi)
        bilgi["kaynak"] = "beyin"
        # Beyin'e yazılamayıp <klasor>/.isci/Kurallar.md'ye düşen kurallar da kaybolmasın.
        yerel, yol = _yerel_kural_ek(iy, klasor, sinir - len(metin))
        if yerel:
            metin += yerel
            bilgi["yerel_kurallar"] = str(yol)
        bilgi["karakter"] = len(metin)
        return metin, bilgi
    yol = Path(klasor) / ".isci" / "Kurallar.md"
    bilgi = {"kaynak": "yerel", "kaynaklar": [], "karakter": 0, "hata": None}
    try:
        if not yol.is_file():
            return "", bilgi
        govde = iy.gizle(_oku(yol)).strip()
    except OSError as e:
        bilgi["hata"] = f"kurallar okunamadı ({type(e).__name__})"
        return "", bilgi
    if not govde:
        return "", bilgi
    baslik = "--- KURALLAR ---\n"
    metin = baslik + _kes(govde, (kural_siniri or iy.KURAL_SINIRI) - len(baslik)) + "\n"
    bilgi["kaynaklar"] = [str(yol)]
    bilgi["karakter"] = len(metin)
    return metin, bilgi


def _beyin_bellegi(is_: dict):
    beyin = is_["beyin"]
    iy = isci_yonet()
    args = ["context", str(is_.get("ad") or ""), "--compact-json", "--limit", _BELLEK_SORGU_LIMITI]
    if beyin.get("proje"):
        args[2:2] = ["--project", str(beyin["proje"])]
    kod, veri, hata = iy._beyin_cagir(beyin["kasa"], args, zaman_asimi=60)
    if kod != 0 or not isinstance(veri, dict):
        return "", f"bellek okunamadı: {hata or 'beklenmeyen çıktı'}"[:300]
    satirlar = []
    for kayit in veri.get("records") or []:
        if not isinstance(kayit, dict):
            continue
        baslik = " ".join(str(kayit.get("title") or kayit.get("source") or "").split())
        ozet = " ".join(str(kayit.get("text") or "").split())[:200]
        satir = f"- {baslik}: {ozet}" if baslik and ozet else f"- {baslik or ozet}"
        if satir.strip("- "):
            satirlar.append(satir)
    return "\n".join(satirlar), None


def _yerel_bellek(is_: dict):
    klasor = Path(str(is_.get("klasor") or "")) / ".isci" / "bellek"
    satirlar = []
    try:
        dosyalar = sorted(klasor.glob("*.md")) if klasor.is_dir() else []
        for d in dosyalar:
            ilk = [s.strip() for s in _oku(d).splitlines() if s.strip()][:_YEREL_BELLEK_SATIR]
            if ilk:
                satirlar.append(f"- {d.stem}: " + " / ".join(s.lstrip("# ").strip() for s in ilk))
    except OSError as e:
        return "", f"bellek okunamadı ({type(e).__name__})"
    return isci_yonet().gizle("\n".join(satirlar)), None


def _bellek(is_: dict, sinir: int):
    """(metin, bilgi). Metin başlıksız gövdedir; sınırı aşarsa kesilir."""
    bilgi = {"kaynak": None, "karakter": 0, "hata": None}
    beyin = is_.get("beyin") or None
    if beyin and beyin.get("kasa"):
        bilgi["kaynak"] = "beyin"
        try:
            govde, hata = _beyin_bellegi(is_)
        except Exception as e:
            govde, hata = "", f"bellek okunamadı ({type(e).__name__})"
        bilgi["hata"] = hata
    else:
        govde, hata = _yerel_bellek(is_)
        bilgi["hata"] = hata
        bilgi["kaynak"] = "yerel" if govde else None
    if not govde.strip():
        return "", bilgi
    govde = _kes(govde.strip(), sinir)
    bilgi["karakter"] = len(govde)
    return govde, bilgi


def onsoz_kur(is_: dict, *, bellek_siniri=BELLEK_SINIRI, kural_siniri=None) -> tuple:
    """(metin, bilgi). Bölümler: İŞ, kurallar, BELLEK, İŞ TÜRÜ."""
    tur = is_.get("tur")
    parcalar = [f"--- İŞ ---\nAd: {is_.get('ad', '')}\nTür: {tur}\nKlasör: {is_.get('klasor', '')}\n"]
    kural_metni, kural_bilgi = _kurallar(is_, kural_siniri)
    if kural_metni:
        parcalar.append(kural_metni if kural_metni.endswith("\n") else kural_metni + "\n")
    bellek_metni, bellek_bilgi = _bellek(is_, bellek_siniri)
    if bellek_metni:
        parcalar.append("--- BELLEK ---\n" + bellek_metni + "\n")
    yonerge = TUR_YONERGESI.get(tur)
    if yonerge:
        parcalar.append("--- İŞ TÜRÜ ---\n" + yonerge + "\n")
    return "\n".join(parcalar), {"kurallar": kural_bilgi, "bellek": bellek_bilgi}
