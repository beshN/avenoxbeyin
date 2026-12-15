"""Video/ses önizleme eki: `dosya.bilgi` (boyut, mime, süre, çözünürlük, kodek).

Dosya içeriği hiçbir zaman buradan geçmez; oynatıcı dosyayı yerel yoldan (`dosya.oku` → `yol`) açar.
`ffprobe` PATH'te varsa süre/çözünürlük/kodek okunur, yoksa yalnız boyut ve mime döner.
"""
import json
import mimetypes
import shutil
import subprocess
import sys

from studyo import dosyalar
from studyo.protokol import HataYanit
from studyo.surec import isci_yonet

FFPROBE_ZAMAN_ASIMI = 10
_MIME = {".mp4": "video/mp4", ".m4v": "video/x-m4v", ".mov": "video/quicktime", ".webm": "video/webm",
         ".mkv": "video/x-matroska", ".avi": "video/x-msvideo", ".mp3": "audio/mpeg", ".wav": "audio/wav",
         ".ogg": "audio/ogg", ".m4a": "audio/mp4", ".flac": "audio/flac", ".aac": "audio/aac"}
_UTF8 = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}


def _mime(p) -> str:
    uz = p.suffix.lower()
    return _MIME.get(uz) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"


def _sayi(v, tur):
    try:
        s = tur(float(v)) if tur is int else float(v)
    except (TypeError, ValueError):
        return None
    return s if s == s and s >= 0 else None  # NaN ve eksi değerler yok


def _ffprobe(p) -> dict | None:
    """ffprobe sonucu ya da None (ffprobe yok/hata/zaman aşımı/bozuk çıktı)."""
    exe = shutil.which("ffprobe")
    if not exe:
        return None
    bayrak = {}
    if sys.platform == "win32":
        bayrak["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run([exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(p)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=FFPROBE_ZAMAN_ASIMI, env=isci_yonet().cocuk_ortami(_UTF8), **bayrak)
    except (OSError, subprocess.SubprocessError):
        return {}
    try:
        veri = json.loads(r.stdout or "")
    except ValueError:
        return {}
    return veri if isinstance(veri, dict) else {}


def bilgi(is_: dict, yol: str) -> dict:
    p = dosyalar._coz(is_, yol)  # iş klasörü dışına çıkış reddedilir
    if not p.is_file():
        raise HataYanit("dosya_yok", f"Dosya yok: {yol}")
    try:
        boyut = p.stat().st_size
    except OSError as e:
        raise HataYanit("okunamadi", f"Dosya okunamadı: {e}")
    tur = dosyalar._tur(p)
    sonuc = {"tur": tur, "boyut": boyut, "mime": _mime(p), "sure": None, "genislik": None, "yukseklik": None,
             "kodek": None, "ffprobe": shutil.which("ffprobe") is not None, "mutlak": str(p)}
    if tur not in ("video", "ses") or not boyut or not sonuc["ffprobe"]:
        return sonuc
    veri = _ffprobe(p) or {}
    akimlar = [a for a in (veri.get("streams") or []) if isinstance(a, dict)]
    gorsel = next((a for a in akimlar if a.get("codec_type") == "video" and a.get("disposition", {}).get("attached_pic") != 1), None)
    ses = next((a for a in akimlar if a.get("codec_type") == "audio"), None)
    sonuc["sure"] = _sayi((veri.get("format") or {}).get("duration"), float)
    if gorsel and tur == "video":
        sonuc["genislik"] = _sayi(gorsel.get("width"), int)
        sonuc["yukseklik"] = _sayi(gorsel.get("height"), int)
        sonuc["kodek"] = gorsel.get("codec_name")
    elif ses:
        sonuc["kodek"] = ses.get("codec_name")
    return sonuc


def kaydet(ctx) -> None:
    ctx.yontem("dosya.bilgi", lambda p: bilgi(ctx.depo.al(_al(p, "is")), _al(p, "yol")), arka_plan=True)


def _al(p: dict, ad: str) -> str:
    v = (p or {}).get(ad)
    if not isinstance(v, str) or not v:
        raise HataYanit("eksik_param", f"'{ad}' gerekli")
    return v
