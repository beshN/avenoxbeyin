"""Stüdyo iş deposu: iş kayıtları, klasör düzeni, kurallar ve Beyin bağlama.

Depo: <KOK>/studyo/isler.json  {"surum": 1, "isler": [Is, ...]}
"""
import importlib.util
import json
import os
import shlex
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from studyo.protokol import HataYanit

TURLER = ("kod", "uretim")
MODELLER = ("claude", "codex", "agy")
URETIM_ALT = ("referanslar", "ciktilar", "notlar")
GUNCELLENEBILIR = ("ad", "varsayilan_model", "izinli_modeller", "test_komutu", "izinli_komutlar",
                   "codex_ag", "beyin")
KURAL_YOLU = Path(".isci") / "Kurallar.md"
_UTF8 = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}


def _isci_yonet():
    """isci_yonet.py'yi (üst klasörde) tembelce yükler; studyo.surec varsa onun yükleyicisini kullanır."""
    try:
        from studyo.surec import isci_yonet as yukleyici  # type: ignore
        return yukleyici()
    except (ImportError, AttributeError):
        pass
    mod = sys.modules.get("isci_yonet")
    if mod is not None:
        return mod
    yol = Path(__file__).resolve().parents[1] / "isci_yonet.py"
    spec = importlib.util.spec_from_file_location("isci_yonet", yol)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["isci_yonet"] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop("isci_yonet", None)
        raise
    return mod


def _simdi() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _gizli_pencere() -> dict:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


# ---------------------------------------------------------------- kurallar

def _git_dislama_yolu(klasor: Path):
    """Klasör bir git deposundaysa .git/info/exclude yolu, değilse None."""
    iy = _isci_yonet()
    if not iy._git_mi(klasor):
        return None
    yol = iy._git(klasor, "rev-parse", "--git-path", "info/exclude")
    if not yol:
        return None
    yol = Path(yol)
    return yol if yol.is_absolute() else (klasor / yol)


def _isci_dislat(klasor: Path) -> None:
    yol = _git_dislama_yolu(klasor)
    if yol is None:
        return
    try:
        mevcut = yol.read_text(encoding="utf-8", errors="replace") if yol.exists() else ""
        if ".isci/" in mevcut.splitlines():
            return
        yol.parent.mkdir(parents=True, exist_ok=True)
        with yol.open("a", encoding="utf-8", newline="\n") as f:
            f.write(("" if not mevcut or mevcut.endswith("\n") else "\n") + ".isci/\n")
    except OSError:
        pass


def _yerel_kural_yaz(is_: dict, metin: str) -> Path:
    klasor = Path(is_["klasor"])
    yol = klasor / KURAL_YOLU
    yol.parent.mkdir(parents=True, exist_ok=True)
    _isci_yonet()._atomik_yaz(yol, metin)
    if is_.get("tur") == "kod":
        _isci_dislat(klasor)
    return yol


def _proje_kaynagi(proje) -> str:
    proje = str(proje or "")
    if not proje or "/" in proje or "\\" in proje or ".." in proje:
        raise ValueError(f"geçersiz proje adı: {proje!r}")
    return f"projects/{proje}/Kurallar.md"


def _beyin_kural_yaz(beyin: dict, metin: str) -> str:
    """Beyin'in proje Kurallar.md'sine yazar (yoksa note-create, varsa note-edit). Başarısızlıkta ValueError."""
    iy = _isci_yonet()
    kasa = beyin.get("kasa")
    if not kasa or not iy._beyin_kasasi_mi(kasa):
        raise ValueError("Beyin kasası bulunamadı")
    kaynak = _proje_kaynagi(beyin.get("proje"))
    kod, veri, hata = iy._beyin_cagir(kasa, ["note-read", kaynak])
    if kod != 0:
        raise ValueError(f"note-read başarısız: {hata}")
    veri = veri if isinstance(veri, dict) else {}
    if veri.get("exists"):
        istek = {"source": kaynak, "expected_sha256": veri.get("sha256"), "content": metin}
        komut = "note-edit"
    else:
        istek = {"source": kaynak, "text": metin}
        komut = "note-create"
    # ASCII kaçışlı: beyin.py stdin'i yerel kodlamayla okuyabilir (Windows cp1252).
    kod, _veri, hata = iy._beyin_cagir(kasa, [komut, "--file", "-"], girdi=json.dumps(istek))
    if kod != 0:
        raise ValueError(f"{komut} başarısız: {hata}")
    return kaynak


def kural_yaz(is_: dict, metin: str) -> dict:
    """İşin kurallarını yazar. Beyin bağlıysa projenin Kurallar.md'sine (note-create/note-edit); yazılamazsa
    ya da bağ yoksa <klasor>/.isci/Kurallar.md'ye. Dönüş: {"yer": "beyin"|"yerel", "yol"|"kaynak", "uyari"?}."""
    beyin = is_.get("beyin")
    uyari = None
    if beyin:
        try:
            return {"yer": "beyin", "kaynak": _beyin_kural_yaz(beyin, metin)}
        except ValueError as e:
            uyari = {"uyari": "beyin_yazilamadi", "ayrinti": str(e)}
    sonuc = {"yer": "yerel", "yol": str(_yerel_kural_yaz(is_, metin))}
    if uyari:
        sonuc.update(uyari)
    return sonuc


# ---------------------------------------------------------------- Beyin bağlama

def beyin_bagla(is_: dict, kasa) -> dict:
    """`beyin.py bagla --ad <ad>` iş klasöründe (Beyin'in kendi onay penceresi açılır). Çıkış 0 ise
    is_["beyin"] doldurulur ve {"durum": "bagli"} döner; değilse {"durum": "elle", "komut": ...}."""
    iy = _isci_yonet()
    klasor = str(is_["klasor"])
    kasa = iy._beyin_kasa(acik=kasa, dizin=klasor) if kasa else iy._beyin_kasa(dizin=klasor)
    if not kasa:
        return {"durum": "kasa_yok"}
    betik = str(Path(kasa) / "beyin.py")
    argv = [sys.executable, betik, "bagla", "--ad", is_["ad"]]
    if os.name == "nt":
        komut = f'cd /d "{klasor}" && ' + subprocess.list2cmdline(argv)
    else:
        komut = f"cd {shlex.quote(klasor)} && " + shlex.join(argv)
    try:
        r = subprocess.run(argv, cwd=klasor, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=iy.cocuk_ortami(_UTF8), timeout=600, **_gizli_pencere())
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"durum": "elle", "komut": komut, "hata": str(e)}
    if r.returncode != 0:
        return {"durum": "elle", "komut": komut, "hata": (r.stderr or r.stdout).strip()[-400:]}
    proje = is_["ad"]
    try:
        veri = json.loads(r.stdout)
        if isinstance(veri, dict) and isinstance(veri.get("project"), str) and veri["project"]:
            proje = veri["project"]
    except ValueError:
        pass
    is_["beyin"] = {"kasa": str(kasa), "proje": proje}
    return {"durum": "bagli", "beyin": is_["beyin"]}


# ---------------------------------------------------------------- depo

class IsDeposu:
    def __init__(self, kok: Path):
        self._yol = Path(kok) / "studyo" / "isler.json"
        self._kilit = threading.RLock()

    # -- depolama
    def _oku(self) -> list:
        try:
            veri = json.loads(self._yol.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            return []
        isler = veri.get("isler") if isinstance(veri, dict) else None
        return [i for i in isler if isinstance(i, dict)] if isinstance(isler, list) else []

    def _yaz(self, isler: list) -> None:
        self._yol.parent.mkdir(parents=True, exist_ok=True)
        metin = json.dumps({"surum": 1, "isler": isler}, ensure_ascii=False, indent=2)
        _isci_yonet()._atomik_yaz(self._yol, metin)

    # -- sorgu
    def liste(self) -> list:
        with self._kilit:
            return self._oku()

    def al(self, kimlik: str) -> dict:
        with self._kilit:
            for i in self._oku():
                if i.get("kimlik") == kimlik:
                    return i
        raise HataYanit("is_yok", f"İş bulunamadı: {kimlik}")

    # -- doğrulama
    @staticmethod
    def _ad(ad) -> str:
        if not isinstance(ad, str) or not (1 <= len(ad.strip()) <= 80) or len(ad) > 80:
            raise HataYanit("gecersiz_ad", "İş adı 1-80 karakter olmalı")
        return ad.strip()

    @staticmethod
    def _modeller(varsayilan, izinli):
        if varsayilan not in MODELLER:
            raise HataYanit("gecersiz_model", f"Geçersiz model: {varsayilan}")
        izinli = list(MODELLER if izinli is None else izinli)
        if not izinli or any(m not in MODELLER for m in izinli):
            raise HataYanit("gecersiz_model", "izinli_modeller geçersiz")
        if varsayilan not in izinli:
            raise HataYanit("gecersiz_model", "Varsayılan model izinli modellerde olmalı")
        return izinli

    # -- yazma
    def olustur(self, *, ad, tur, klasor, varsayilan_model="claude", izinli_modeller=None, test_komutu="",
                izinli_komutlar=None, codex_ag=False, kurallar=None) -> dict:
        ad = self._ad(ad)
        if tur not in TURLER:
            raise HataYanit("gecersiz_tur", f"Geçersiz iş türü: {tur}")
        izinli = self._modeller(varsayilan_model, izinli_modeller)
        if not isinstance(klasor, str) or not klasor.strip():
            raise HataYanit("klasor_yok", "Klasör verilmedi")
        yol = Path(klasor).expanduser()
        uyarilar = []
        try:
            if tur == "uretim":
                yol.mkdir(parents=True, exist_ok=True)
                for alt in URETIM_ALT:
                    (yol / alt).mkdir(exist_ok=True)
            elif not yol.is_dir():
                raise HataYanit("klasor_yok", f"Klasör yok: {yol}")
        except OSError as e:
            raise HataYanit("klasor_yok", f"Klasör hazırlanamadı: {e}")
        yol = yol.resolve()
        if tur == "kod" and not _isci_yonet()._git_mi(yol):
            uyarilar.append("git_yok")
        is_ = {
            "kimlik": "is-" + uuid.uuid4().hex[:8],
            "ad": ad,
            "tur": tur,
            "klasor": str(yol),
            "varsayilan_model": varsayilan_model,
            "izinli_modeller": izinli,
            "test_komutu": str(test_komutu or ""),
            "izinli_komutlar": [str(k) for k in (izinli_komutlar or [])],
            "codex_ag": bool(codex_ag),
            "beyin": None,
            "olusturma": _simdi(),
        }
        with self._kilit:
            isler = self._oku()
            isler.append(is_)
            self._yaz(isler)
        yanit = dict(is_)
        if kurallar:
            sonuc = kural_yaz(is_, str(kurallar))
            if sonuc.get("uyari"):
                uyarilar.append(sonuc["uyari"])
        if uyarilar:
            yanit["uyari"] = uyarilar[0]
            yanit["uyarilar"] = uyarilar
        return yanit

    def guncelle(self, kimlik: str, /, **alanlar) -> dict:
        for k in alanlar:
            if k not in GUNCELLENEBILIR:
                raise HataYanit("gecersiz_alan", f"Güncellenemez alan: {k}")
        with self._kilit:
            isler = self._oku()
            for i in isler:
                if i.get("kimlik") == kimlik:
                    yeni = dict(i)
                    yeni.update(alanlar)
                    yeni["ad"] = self._ad(yeni["ad"])
                    yeni["izinli_modeller"] = self._modeller(yeni["varsayilan_model"], yeni["izinli_modeller"])
                    i.clear()
                    i.update(yeni)
                    self._yaz(isler)
                    return dict(i)
        raise HataYanit("is_yok", f"İş bulunamadı: {kimlik}")

    def kaldir(self, kimlik: str) -> None:
        with self._kilit:
            isler = self._oku()
            kalan = [i for i in isler if i.get("kimlik") != kimlik]
            if len(kalan) == len(isler):
                raise HataYanit("is_yok", f"İş bulunamadı: {kimlik}")
            self._yaz(kalan)

    def kurallar_yaz(self, kimlik: str, metin: str) -> dict:
        return kural_yaz(self.al(kimlik), metin)

    def beyin_bagla(self, kimlik: str, kasa=None) -> dict:
        is_ = self.al(kimlik)
        sonuc = beyin_bagla(is_, kasa)
        if sonuc.get("durum") == "bagli":
            self.guncelle(kimlik, beyin=is_["beyin"])
        return sonuc
