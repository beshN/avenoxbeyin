"""Stüdyo iş deposu: iş kayıtları, klasör düzeni, kurallar ve Beyin bağlama.

Depo: <KOK>/studyo/isler.json  {"surum": 1, "isler": [Is, ...]}
"""
import importlib.util
import json
import time
import os
import shlex
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from studyo import anlik as _anlik  # Stüdyo'nun sertleştirilmiş git'i (depo ayarı kod çalıştıramaz)
from studyo.protokol import HataYanit

TURLER = ("kod", "uretim")
MODELLER = ("claude", "codex", "agy", "opencode")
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
    if not _anlik.git_mi(klasor):
        return None
    yol = _anlik.git_metin(klasor, "rev-parse", "--git-path", "info/exclude")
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


def lf_atomik_yaz(yol, metin: str) -> None:
    """isci_yonet._atomik_yaz gibi, ama satır sonlarını çevirmez: Windows'ta da LF yazar.
    Okuma tarafı ham bayttan sha256 hesapladığı için yazılan ile okunan aynı olmalı."""
    yol = Path(yol)
    gecici = yol.with_name(f".{yol.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    gecici.write_bytes(metin.encode("utf-8"))
    for _ in range(20):
        try:
            os.replace(gecici, yol)
            return
        except PermissionError:  # Windows: hedefi o an açık tutan bir okuyucu var
            time.sleep(0.05)
    try:
        os.replace(gecici, yol)
    except OSError:
        gecici.unlink(missing_ok=True)
        raise


def _yerel_kural_yaz(is_: dict, metin: str) -> Path:
    klasor = Path(is_["klasor"])
    yol = klasor / KURAL_YOLU
    yol.parent.mkdir(parents=True, exist_ok=True)
    lf_atomik_yaz(yol, metin)
    if is_.get("tur") == "kod":
        _isci_dislat(klasor)
    return yol


def _proje_adi(proje) -> str:
    proje = str(proje or "")
    if not proje or "/" in proje or "\\" in proje or ".." in proje:
        raise ValueError(f"geçersiz proje adı: {proje!r}")
    return proje


# Kasada çalışır (ayrı süreç, -I): proje Kurallar.md'sini okuyucuyla (isci_yonet._KURAL_YARDIMCISI) aynı
# sırayla arar; yoksa var olan ilk proje üst klasörünü seçer. Çıktı: {"var": yol|None, "yeni": yol|None}.
_YOL_YARDIMCISI = r'''
import importlib.util, json, sys
from pathlib import Path
sys.dont_write_bytecode = True
girdi = json.loads(sys.stdin.read())
kasa = Path(girdi["kasa"]).resolve()
proje = girdi["proje"]
betikler = kasa / ".claude" / "scripts"
spec = importlib.util.spec_from_file_location("isci_studyo_beyin_giris", kasa / "beyin.py")
giris = importlib.util.module_from_spec(spec)
spec.loader.exec_module(giris)
giris._guard_scripts_folder(betikler)
giris.load_cli(betikler)
import beyin_v3_companion as comp
from beyin_v3 import _path_redirected
from beyin_v3_projects import candidate_project_folders, read_project_scopes, _scope_key
cikti = {"var": None, "yeni": None}
proje_klasorleri, ust_klasorler, kapsam_klasorleri = [], [], []
try:
    kapsam = read_project_scopes(kasa)
    for klasor, ad in (kapsam or {}).get("folders", []):
        if _scope_key(ad) == _scope_key(proje):
            proje_klasorleri.append(comp.project_rule_directory(kasa, klasor))
            kapsam_klasorleri.append(proje_klasorleri[-1])
except Exception:
    pass
for ust in ("projects", "Projeler", "projeler", *candidate_project_folders(kasa)):
    ust_klasorler.append(comp.project_rule_directory(kasa, ust))
    proje_klasorleri.append(comp.project_rule_directory(kasa, ust + "/" + proje))

def gorece(yol):
    return yol.resolve().relative_to(kasa).as_posix()

def yonlendirilmis(yol):
    return any(_path_redirected(p) for p in (yol, *yol.parents) if p != kasa and p.is_relative_to(kasa))

for klasor in proje_klasorleri:
    if klasor is None:
        continue
    for ad in ("Kurallar.md", ".rules.md", "rules.md"):
        yol = klasor / ad
        if not yonlendirilmis(yol) and yol.is_file() and not yol.is_symlink():
            cikti["var"] = gorece(yol)
            break
    if cikti["var"]:
        break
if not cikti["var"]:
    for klasor in kapsam_klasorleri:
        if klasor is not None and not yonlendirilmis(klasor):
            cikti["yeni"] = gorece(klasor) + "/Kurallar.md"
            break
    for ust in ([] if cikti["yeni"] else ust_klasorler):
        if ust is not None and not yonlendirilmis(ust):
            cikti["yeni"] = gorece(ust) + "/" + proje + "/Kurallar.md"
            break
print(json.dumps(cikti))
'''


def _proje_kaynagi(kasa, proje) -> tuple:
    """(kaynak, var_mi). Okuyucunun baktığı yerlerde Kurallar.md varsa o; yoksa var olan ilk proje üst
    klasörü altında yeni dosya. Kasa yardımcısı çalışmazsa eski varsayılan: projects/<proje>/Kurallar.md."""
    proje = _proje_adi(proje)
    iy = _isci_yonet()
    try:
        r = subprocess.run([sys.executable, "-I", "-c", _YOL_YARDIMCISI], cwd=str(kasa),
                           input=json.dumps({"kasa": str(kasa), "proje": proje}), capture_output=True,
                           env=iy.cocuk_ortami(_UTF8), text=True, encoding="utf-8", errors="replace", timeout=120)
        veri = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        veri = None
    if isinstance(veri, dict):
        if veri.get("var"):
            return veri["var"], True
        if veri.get("yeni"):
            return veri["yeni"], False
    return f"projects/{proje}/Kurallar.md", False


def _beyin_kural_yaz(beyin: dict, metin: str) -> str:
    """Beyin'in proje Kurallar.md'sine yazar (note-edit): var olan dosya expected_sha256 + {old,new} düzenlemesiyle,
    yoksa expected_sha256: null + content ile. Başarısızlıkta ValueError."""
    iy = _isci_yonet()
    kasa = beyin.get("kasa")
    if not kasa or not iy._beyin_kasasi_mi(kasa):
        raise ValueError("Beyin kasası bulunamadı")
    kaynak, _var = _proje_kaynagi(kasa, beyin.get("proje"))
    kod, veri, hata = iy._beyin_cagir(kasa, ["note-read", kaynak])  # sha256 için (yarış/yanlış tahmine karşı)
    if kod != 0:
        raise ValueError(f"note-read başarısız: {hata}")
    veri = veri if isinstance(veri, dict) else {}
    if veri.get("exists"):
        # Var olan not tam metin değil, hedefli düzenleme ister: eski içerik -> yeni içerik.
        eski = veri.get("content")
        if not isinstance(eski, str):
            raise ValueError("note-read içerik döndürmedi")
        eski = eski.replace("\r\n", "\n")  # Windows'ta CRLF; note-edit satır sonundan bağımsız eşleştirir
        if eski == metin.replace("\r\n", "\n"):
            return kaynak
        istek = {"source": kaynak, "expected_sha256": veri.get("sha256"), "edits": [{"old": eski, "new": metin}]}
    else:
        istek = {"source": kaynak, "expected_sha256": None, "content": metin}
    # ASCII kaçışlı: beyin.py stdin'i yerel kodlamayla okuyabilir (Windows cp1252).
    kod, _veri, hata = iy._beyin_cagir(kasa, ["note-edit", "--file", "-"], girdi=json.dumps(istek))
    if kod != 0:
        raise ValueError(f"note-edit başarısız: {hata}")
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
        lf_atomik_yaz(self._yol, metin)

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

    @staticmethod
    def _komutlar(test_komutu, izinli_komutlar) -> tuple:
        """Onay kapısı bu alanları okur (sürücü okuyucu iş parçacığında): tür bozuk kayıt hiç yazılmaz."""
        if not isinstance(test_komutu, str):
            raise HataYanit("gecersiz_alan", "test_komutu bir metin olmalı")
        if not isinstance(izinli_komutlar, list) or not all(isinstance(k, str) for k in izinli_komutlar):
            raise HataYanit("gecersiz_alan", "izinli_komutlar metin listesi olmalı")
        return test_komutu, list(izinli_komutlar)

    # -- yazma
    def olustur(self, *, ad, tur, klasor, varsayilan_model="claude", izinli_modeller=None, test_komutu="",
                izinli_komutlar=None, codex_ag=False, kurallar=None) -> dict:
        ad = self._ad(ad)
        if tur not in TURLER:
            raise HataYanit("gecersiz_tur", f"Geçersiz iş türü: {tur}")
        izinli = self._modeller(varsayilan_model, izinli_modeller)
        test_komutu, izinli_komutlar = self._komutlar(test_komutu or "", [] if izinli_komutlar is None
                                                       else izinli_komutlar)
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
        if tur == "kod" and not _anlik.git_mi(yol):
            uyarilar.append("git_yok")
        is_ = {
            "kimlik": "is-" + uuid.uuid4().hex[:8],
            "ad": ad,
            "tur": tur,
            "klasor": str(yol),
            "varsayilan_model": varsayilan_model,
            "izinli_modeller": izinli,
            "test_komutu": test_komutu,
            "izinli_komutlar": izinli_komutlar,
            "codex_ag": bool(codex_ag),
            "beyin": None,
            "olusturma": _simdi(),
        }
        with self._kilit:
            isler = self._oku()
            for var in isler:
                # Yeniden deneme (UI zaman aşımı) çift kayıt açmasın: aynı ad + tür + klasör → mevcut iş.
                if (var.get("ad"), var.get("tur"), var.get("klasor")) == (ad, tur, str(yol)):
                    return dict(var, zaten=True)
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
                    if "test_komutu" in alanlar or "izinli_komutlar" in alanlar:
                        yeni["test_komutu"], yeni["izinli_komutlar"] = self._komutlar(
                            yeni.get("test_komutu", ""), yeni.get("izinli_komutlar", []))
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
