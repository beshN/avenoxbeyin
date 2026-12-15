"""Tur başı anlık görüntü: değişiklik listesi ve dosya başına geri al.

Git deposunda anlık, `git stash create` ile üretilen (ya da HEAD) commit kimliğidir; çalışma ağacı ve
index değişmez. Git o anki izlenmeyen dosyaları saklamaz: onların kopyası alınır (boyut sınırlı). İş klasörü
deponun alt klasörü olabilir: tüm git yolları klasöre göredir (--relative, `taban:./yol`).
Git yoksa yalnız `kopyala(...)` ile eklenen dosyaların kopyası tutulur.
"""
import atexit
import difflib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from studyo.protokol import HataYanit

DIFF_SINIRI = 200 * 1024
IZLENMEYEN_DOSYA_SINIRI = 5 * 1024 * 1024
IZLENMEYEN_TOPLAM_SINIR = 100 * 1024 * 1024
BOS_AGAC = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
_MANIFEST = "manifest.json"
_YONET = None
_BOS_KANCA = None
_BOS_KANCA_KILIT = threading.Lock()


def _yonet():
    """isci_yonet.py'yi (studyo/surec.py gelene dek) bir kez yükler."""
    global _YONET
    if _YONET is None:
        mevcut = sys.modules.get("isci_yonet")
        if mevcut is None:
            yol = Path(__file__).resolve().parents[1] / "isci_yonet.py"
            spec = importlib.util.spec_from_file_location("isci_yonet", yol)
            mevcut = importlib.util.module_from_spec(spec)
            sys.modules["isci_yonet"] = mevcut
            spec.loader.exec_module(mevcut)
        _YONET = mevcut
    return _YONET


def _bos_kanca_dizini() -> str:
    """core.hooksPath için süreç boyu boş, özel geçici dizin (Windows'ta da çalışır; çıkışta silinir)."""
    global _BOS_KANCA
    with _BOS_KANCA_KILIT:
        if _BOS_KANCA is None or not os.path.isdir(_BOS_KANCA):
            _BOS_KANCA = tempfile.mkdtemp(prefix="isci-kancasiz-")
            atexit.register(shutil.rmtree, _BOS_KANCA, True)
        return _BOS_KANCA


def _guvenli_ayarlar() -> list:
    """İş klasöründeki deponun ayarlarıyla (ajan .git/config'e yazabilir) kod çalıştırılmasını kapatan -c'ler."""
    return ["-c", "core.quotepath=false", "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={_bos_kanca_dizini()}",
            "-c", "diff.external=", "-c", "core.pager=cat"]


def _ham_git(git, klasor, args, girdi=None, ortam=None):
    bayrak = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    return subprocess.run([git, "-C", str(klasor), *_guvenli_ayarlar(), *args], input=girdi, capture_output=True,
                          env=ortam, timeout=120, **bayrak)


def _filtre_kapat(git, klasor, ortam) -> list:
    """Deponun kendi (local/worktree) ayarında tanımlı filtre sürücülerini (clean/smudge/process) boşaltan -c'ler:
    .gitattributes ile seçilen bu sürücüler diff/stash/restore sırasında çalışır. Kullanıcının genel ayarındaki
    filtreler (ör. git-lfs) korunur."""
    try:
        r = _ham_git(git, klasor, ["config", "--show-scope", "--includes", "--get-regexp", r"^filter\."], ortam=ortam)
    except (OSError, subprocess.TimeoutExpired):
        return []
    adlar = []
    for satir in _metin(r.stdout).splitlines():
        parca = satir.split(None, 2)
        if len(parca) < 2 or parca[0] not in ("local", "worktree", "command"):
            continue
        anahtar = parca[1]  # filter.<ad>.<alt>; <ad> nokta içerebilir
        ad = anahtar[len("filter."):].rsplit(".", 1)[0]
        if ad and ad not in adlar:
            adlar.append(ad)
    ek = []
    for ad in adlar:
        for alt, deger in (("clean", ""), ("smudge", ""), ("process", ""), ("required", "false")):
            ek += ["-c", f"filter.{ad}.{alt}={deger}"]
    return ek


def _git(klasor, *args, girdi=None):
    """(cikis_kodu, bayt cikti). Git yoksa/başlamazsa (None, b'').

    Stüdyo'nun iş klasöründe çalıştırdığı her git buradan geçer: depo ayarındaki fsmonitor, kancalar, harici
    diff, sayfalayıcı ve filtre sürücüleri kapalıdır (ajanın yazdığı .git/config Stüdyo'ya kod çalıştıramaz)."""
    y = _yonet()
    git = y.arac_yolu("git")
    if not git:
        return None, b""
    ortam = y.cocuk_ortami({"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    try:
        r = _ham_git(git, klasor, [*_filtre_kapat(git, klasor, ortam), *args], girdi=girdi, ortam=ortam)
    except (OSError, subprocess.TimeoutExpired):
        return None, b""
    return r.returncode, r.stdout


def git_mi(klasor) -> bool:
    return _git_mi(klasor)


def git_metin(klasor, *args) -> str | None:
    """Sertleştirilmiş git; başarıda kırpılmış metin çıktı, değilse None."""
    kod, cikti = _git(klasor, *args)
    return _metin(cikti).strip() if kod == 0 else None


def _metin(b: bytes) -> str:
    return b.decode("utf-8", errors="replace")


def _git_mi(klasor) -> bool:
    kod, cikti = _git(klasor, "rev-parse", "--is-inside-work-tree")
    return kod == 0 and cikti.strip() == b"true"


def _izlenmeyen(klasor) -> list:
    kod, cikti = _git(klasor, "ls-files", "--others", "--exclude-standard", "-z")
    if kod != 0:
        return []
    return [_metin(p) for p in cikti.split(b"\0") if p]


def _goreli(klasor, yol) -> str:
    """Yolu klasöre göre POSIX göreli yola çevirir; klasör dışına çıkarsa HataYanit."""
    kok = Path(os.path.realpath(klasor))
    p = Path(str(yol))
    aday = p if p.is_absolute() else kok / p
    # realpath yoksa da çalışır; sembolik bağ kaçışlarını da yakalar.
    cozulen = Path(os.path.realpath(aday))
    try:
        rel = cozulen.relative_to(kok)
    except ValueError:
        raise HataYanit("gecersiz_yol", f"Yol klasörün dışında: {yol}") from None
    if not rel.parts:
        raise HataYanit("gecersiz_yol", "Yol bir dosya olmalı")
    return rel.as_posix()


def al(klasor: str, izlenmeyen_kopya: bool = True) -> dict:
    """`izlenmeyen_kopya=False`: izlenmeyen dosyalar kopyalanmaz (oturumun ilk anlığı dışındakiler için)."""
    if _git_mi(klasor):
        kod, cikti = _git(klasor, "stash", "create")
        sha = _metin(cikti).strip() if kod == 0 else ""
        if not sha:
            kod, cikti = _git(klasor, "rev-parse", "--verify", "-q", "HEAD")
            sha = _metin(cikti).strip() if kod == 0 else ""
        if not sha:
            sha = BOS_AGAC  # henüz commit yok: boş ağaca göre karşılaştır
        izlenmeyen = _izlenmeyen(klasor)
        a = {"tur": "git", "taban": sha, "izlenmeyen": izlenmeyen}
        if izlenmeyen and izlenmeyen_kopya:
            a.update(dizin=str(_yeni_dizin()), klasor=str(klasor))
            _izlenmeyenleri_kopyala(a, izlenmeyen)
        return a
    return {"tur": "kopya", "dizin": str(_yeni_dizin()), "klasor": str(klasor)}


def _yeni_dizin() -> Path:
    kimlik = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
    dizin = _yonet().KOK / "studyo" / "anlik" / kimlik
    (dizin / "dosya").mkdir(parents=True, exist_ok=True)
    (dizin / _MANIFEST).write_text("{}", encoding="utf-8")
    return dizin


def _izlenmeyenleri_kopyala(anlik: dict, yollar: list) -> None:
    """Tur başında zaten izlenmeyen dosyaların kopyası (git bunları saklamaz). Büyükler atlanır."""
    klasor = Path(anlik["klasor"])
    manifest, toplam = {}, 0
    for rel in yollar:
        kaynak = klasor / rel
        try:
            boyut = kaynak.stat().st_size
        except OSError:
            continue
        if not kaynak.is_file() or boyut > IZLENMEYEN_DOSYA_SINIRI or toplam + boyut > IZLENMEYEN_TOPLAM_SINIR:
            continue
        hedef = Path(anlik["dizin"]) / "dosya" / rel
        try:
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(kaynak, hedef)
        except OSError:
            continue
        toplam += boyut
        manifest[rel] = "var"
    (Path(anlik["dizin"]) / _MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")


# ---------------------------------------------------------------- kopya türü

def _manifest(anlik) -> dict:
    try:
        return json.loads((Path(anlik["dizin"]) / _MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def kopyala(anlik: dict, yol: str) -> None:
    if anlik.get("tur") != "kopya":
        return
    klasor = anlik["klasor"]
    rel = _goreli(klasor, yol)
    manifest = _manifest(anlik)
    if rel in manifest:
        return  # ilk kopya tur başındaki hâlidir
    kaynak = Path(klasor) / rel
    if kaynak.is_file():
        hedef = Path(anlik["dizin"]) / "dosya" / rel
        hedef.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(kaynak, hedef)
        manifest[rel] = "var"
    elif not kaynak.exists():
        manifest[rel] = "yok"
    else:
        return
    (Path(anlik["dizin"]) / _MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")


def _birlesik_fark(rel, eski: bytes, yeni: bytes) -> str:
    if b"\0" in eski[:8192] or b"\0" in yeni[:8192]:
        return f"Binary files a/{rel} and b/{rel} differ\n"
    a = _metin(eski).splitlines(keepends=True)
    b = _metin(yeni).splitlines(keepends=True)
    return "".join(difflib.unified_diff(a, b, f"a/{rel}", f"b/{rel}"))


def _kes(diff: str) -> dict:
    if len(diff.encode("utf-8")) > DIFF_SINIRI:
        return {"diff": diff.encode("utf-8")[:DIFF_SINIRI].decode("utf-8", errors="ignore"), "kesildi": True}
    return {"diff": diff}


def _kopya_degisiklikler(klasor, anlik) -> list:
    if not anlik.get("dizin"):
        return []
    sonuc = []
    for rel, durum in sorted(_manifest(anlik).items()):
        simdiki = Path(klasor) / rel
        var_mi = simdiki.is_file()
        eski_yol = Path(anlik["dizin"]) / "dosya" / rel
        if durum == "yok":
            if var_mi:
                sonuc.append({"yol": rel, "durum": "yeni", **_kes(_birlesik_fark(rel, b"", simdiki.read_bytes()))})
        elif not var_mi:
            sonuc.append({"yol": rel, "durum": "silindi", **_kes(_birlesik_fark(rel, eski_yol.read_bytes(), b""))})
        else:
            eski, yeni = eski_yol.read_bytes(), simdiki.read_bytes()
            if eski != yeni:
                sonuc.append({"yol": rel, "durum": "degisti", **_kes(_birlesik_fark(rel, eski, yeni))})
    return sonuc


# ---------------------------------------------------------------- git türü

def _git_diff(klasor, taban, rel) -> dict:
    kod, cikti = _git(klasor, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative", taban,
                     "--", rel)
    return _kes(_metin(cikti) if kod in (0, 1) else "")


def _yeni_diff(klasor, rel) -> dict:
    # Yeni dosya: /dev/null'a karşı fark (çıkış kodu 1 = fark var). git Windows'ta da "/dev/null"u tanır;
    # os.devnull ("nul") orada gerçek bir dosya yolu sanılır.
    kod, cikti = _git(klasor, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-index", "--",
                     "/dev/null", rel)
    return _kes(_metin(cikti) if kod in (0, 1) else "")


def degisiklikler(klasor: str, anlik: dict) -> list:
    if anlik.get("tur") == "kopya":
        return _kopya_degisiklikler(klasor, anlik)
    taban = anlik["taban"]
    onceki = set(anlik.get("izlenmeyen") or [])
    sonuc = {}
    # --relative: iş klasörü deponun alt klasörüyse yalnız onun altı, ona göre yollarla.
    kod, cikti = _git(klasor, "diff", "--name-status", "-z", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative",
                     taban)
    if kod == 0:
        parcalar = [_metin(p) for p in cikti.split(b"\0")]
        for i in range(0, len(parcalar) - 1, 2):
            durum, rel = parcalar[i], parcalar[i + 1]
            ad = {"A": "yeni", "D": "silindi"}.get(durum[:1], "degisti")
            sonuc[rel] = {"yol": rel, "durum": ad, **_git_diff(klasor, taban, rel)}
    for rel in _izlenmeyen(klasor):
        if rel in onceki or rel in sonuc:
            continue
        sonuc[rel] = {"yol": rel, "durum": "yeni", **_yeni_diff(klasor, rel)}
    for d in _kopya_degisiklikler(klasor, anlik):  # tur başında izlenmeyen dosyalardaki değişiklikler
        sonuc.setdefault(d["yol"], d)
    return [sonuc[k] for k in sorted(sonuc)]


def geri_al(klasor: str, anlik: dict, yol: str) -> None:
    rel = _goreli(klasor, yol)
    hedef = Path(klasor) / rel
    if anlik.get("tur") == "kopya":
        durum = _manifest(anlik).get(rel)
        if durum == "var":
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(anlik["dizin"]) / "dosya" / rel, hedef)
        elif durum == "yok" and hedef.is_file():
            hedef.unlink()
        return
    taban = anlik["taban"]
    if anlik.get("dizin") and _manifest(anlik).get(rel) == "var":  # tur başında izlenmeyen, kopyası var
        hedef.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(anlik["dizin"]) / "dosya" / rel, hedef)
        return
    kod, _ = _git(klasor, "cat-file", "-e", f"{taban}:./{rel}")  # ./ : klasöre göre (alt klasör deposu)
    if kod == 0:
        kod, _ = _git(klasor, "restore", f"--source={taban}", "--worktree", "--", rel)
        if kod != 0:
            raise HataYanit("geri_al_basarisiz", f"Geri alınamadı: {rel}")
        return
    if rel in set(anlik.get("izlenmeyen") or []):
        return  # tur başında zaten izlenmeyen kullanıcı dosyası: dokunma
    if hedef.is_file() or hedef.is_symlink():
        hedef.unlink()
    _git(klasor, "rm", "--cached", "-q", "--ignore-unmatch", "--", rel)
