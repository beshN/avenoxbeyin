"""Stüdyo dosya ağacı, önizleme okuma ve çıktılara kaydetme (iş klasörü dışına çıkılamaz)."""
import base64
import mimetypes
import shutil
from pathlib import Path

from studyo.protokol import HataYanit

LISTE_SINIRI = 2000
GIZLI = {".git", "node_modules", "__pycache__", ".isci"}
METIN_SINIRI = 2 * 1024 * 1024
BUYUK_SINIR = 25 * 1024 * 1024
MARKDOWN = {".md", ".markdown"}
GORSEL = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico"}
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
SES = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac"}
IKILI = {".zip", ".gz", ".tar", ".7z", ".rar", ".exe", ".dll", ".so", ".bin", ".psd", ".docx", ".xlsx",
         ".pptx", ".sqlite", ".db", ".woff", ".woff2", ".ttf", ".otf", ".pyc"}
MIME = {".svg": "image/svg+xml", ".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def _kok(is_: dict) -> Path:
    return Path(is_["klasor"]).resolve()


def _coz(is_: dict, yol: str) -> Path:
    """Göreli yolu iş klasörü içinde çözer; dışına çıkan ya da mutlak yol reddedilir."""
    kok = _kok(is_)
    if not isinstance(yol, str) or "\0" in yol:
        raise HataYanit("gecersiz_yol", "Geçersiz yol")
    ham = Path(yol) if yol else Path(".")
    if ham.is_absolute() or ham.drive:
        raise HataYanit("gecersiz_yol", f"Yol iş klasörünün dışında: {yol}")
    hedef = (kok / ham).resolve()
    try:
        hedef.relative_to(kok)
    except ValueError:
        raise HataYanit("gecersiz_yol", f"Yol iş klasörünün dışında: {yol}")
    return hedef


def _goreli(kok: Path, yol: Path) -> str:
    return yol.relative_to(kok).as_posix()


def liste(is_: dict, alt: str = "") -> list:
    kok = _kok(is_)
    dizin = _coz(is_, alt)
    if not dizin.is_dir():
        raise HataYanit("dosya_yok", f"Klasör yok: {alt}")
    taban = _goreli(kok, dizin)
    girdiler = []
    kesildi = False
    try:
        adaylar = sorted(dizin.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold()))
    except OSError as e:
        raise HataYanit("okunamadi", f"Klasör okunamadı: {e}")
    for p in adaylar:
        if p.name in GIZLI:
            continue
        if len(girdiler) >= LISTE_SINIRI:
            kesildi = True
            break
        try:
            st = p.stat()
        except OSError:
            continue
        klasor = p.is_dir()
        girdiler.append({"ad": p.name, "yol": p.name if taban == "." else f"{taban}/{p.name}",
                         "klasor": klasor, "boyut": 0 if klasor else st.st_size, "degisme": st.st_mtime})
    if kesildi:
        girdiler.append({"kesildi": True})
    return girdiler


def _ikili_mi(p: Path) -> bool:
    try:
        with open(p, "rb") as f:
            return b"\0" in f.read(8192)
    except OSError:
        return True


def _tur(p: Path) -> str:
    uz = p.suffix.lower()
    if uz in MARKDOWN:
        return "markdown"
    if uz in GORSEL:
        return "gorsel"
    if uz == ".pdf":
        return "pdf"
    if uz in VIDEO:
        return "video"
    if uz in SES:
        return "ses"
    if uz in IKILI:
        return "ikili"
    return "ikili" if _ikili_mi(p) else "metin"


def oku(is_: dict, yol: str) -> dict:
    p = _coz(is_, yol)
    if not p.is_file():
        raise HataYanit("dosya_yok", f"Dosya yok: {yol}")
    try:
        boyut = p.stat().st_size
    except OSError as e:
        raise HataYanit("okunamadi", f"Dosya okunamadı: {e}")
    if boyut > BUYUK_SINIR:
        return {"tur": "buyuk", "boyut": boyut}
    tur = _tur(p)
    if tur in ("metin", "markdown"):
        if boyut > METIN_SINIRI:
            return {"tur": "buyuk", "boyut": boyut}
        return {"tur": tur, "boyut": boyut, "icerik": p.read_text(encoding="utf-8", errors="replace")}
    if tur in ("gorsel", "pdf"):
        mime = MIME.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return {"tur": tur, "boyut": boyut, "mime": mime, "base64": base64.b64encode(p.read_bytes()).decode("ascii")}
    if tur in ("video", "ses"):
        return {"tur": tur, "boyut": boyut, "yol": str(p)}
    return {"tur": "ikili", "boyut": boyut}


def cikti_kaydet(is_: dict, yol: str) -> dict:
    if is_.get("tur") != "uretim":
        raise HataYanit("uretim_degil", "Çıktıya kaydetme yalnız üretim işlerinde")
    kok = _kok(is_)
    kaynak = _coz(is_, yol)
    if not kaynak.is_file():
        raise HataYanit("dosya_yok", f"Dosya yok: {yol}")
    ciktilar = kok / "ciktilar"
    rel = _goreli(kok, kaynak)
    if kaynak.parent == ciktilar or ciktilar in kaynak.parents:
        return {"hedef": rel, "zaten": True}
    ciktilar.mkdir(exist_ok=True)
    hedef = ciktilar / kaynak.name
    n = 2
    while hedef.exists():
        hedef = ciktilar / f"{kaynak.stem}-{n}{kaynak.suffix}"
        n += 1
    shutil.copy2(kaynak, hedef)
    return {"hedef": _goreli(kok, hedef)}
