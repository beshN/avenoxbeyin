"""Geri sarma noktaları: iş klasörünün tam hâlinin (yeni/silinen dosyalar dahil) ucuz anlık görüntüsü ve o hâle dönüş.

Her iş klasörü için Stüdyo'nun kendi gölge git deposu (<KOK>/studyo/geri_sarma/<özet>/) tutulur; iş klasörü bu
deponun çalışma ağacıdır (GIT_DIR + GIT_WORK_TREE). Böylece klasör git deposu olsa da olmasa da aynı yol işler ve
kullanıcının deposuna (index, stash, ref, ayar) hiç dokunulmaz. Nokta = `git add -A` + `write-tree` ağacı; ağaçlar
`refs/noktalar/*` ile korunur. Git aynı içeriği bir kez sakladığından adım başına nokta ucuzdur.

Kapsam: klasörün .gitignore'u ve aşağıdaki DISLANAN kalıpları dışındaki dosyalar; BUYUK_DOSYA'dan büyük yeni
dosyalar noktaya alınmaz. Dönüşte yalnız noktadaki ve şimdiki (dışlanmamış) dosyalar değişir: dışlanan/yok sayılan
dosyalara ve klasör dışına asla dokunulmaz.
"""
import hashlib
import os
import subprocess
import threading
from pathlib import Path

from studyo import anlik
from studyo.protokol import HataYanit

DISLANAN = (".git/", ".isci/", "node_modules/", ".venv/", "venv/", "__pycache__/", "*.pyc", ".DS_Store",
            ".mypy_cache/", ".pytest_cache/", ".tox/", ".gradle/", ".next/", "target/debug/", "target/release/")
BUYUK_DOSYA = 20 * 1024 * 1024
BOS_AGAC = anlik.BOS_AGAC
_KILITLER: dict = {}
_KILITLER_KILIT = threading.Lock()


def _kilit(anahtar: str) -> threading.Lock:
    with _KILITLER_KILIT:
        return _KILITLER.setdefault(anahtar, threading.Lock())


def _gercek(klasor) -> str:
    return os.path.realpath(str(klasor))


def golge_dizini(kok, klasor) -> Path:
    ozet = hashlib.sha1(os.path.normcase(_gercek(klasor)).encode("utf-8")).hexdigest()[:16]
    return Path(kok) / "studyo" / "geri_sarma" / ozet


def _git_yolu() -> str | None:
    return anlik._yonet().arac_yolu("git")


def _calistir(golge: Path, klasor: str, args: list, girdi: bytes | None = None) -> tuple:
    git = _git_yolu()
    if not git:
        raise HataYanit("git_yok", "Geri sarma için git gerekli (bulunamadı)")
    y = anlik._yonet()
    ortam = y.cocuk_ortami({"GIT_DIR": str(golge), "GIT_WORK_TREE": klasor, "GIT_INDEX_FILE": str(golge / "index"),
                            "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C"})
    for ad in ("GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_CEILING_DIRECTORIES"):
        ortam.pop(ad, None)
    ayar = ["-c", "core.bare=false", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false",
            "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={anlik._bos_kanca_dizini()}", "-c", "gc.auto=0",
            "-c", "core.quotepath=false", "-c", "user.name=isci", "-c", "user.email=isci@yerel",
            "-c", "advice.addEmbeddedRepo=false", "-c", "core.longpaths=true"]
    bayrak = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        r = subprocess.run([git, "-C", klasor, *ayar, *args], input=girdi, capture_output=True, env=ortam,
                           timeout=300, **bayrak)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise HataYanit("geri_sarma_hatasi", f"git çalıştırılamadı: {type(e).__name__}") from None
    return r.returncode, r.stdout, r.stderr


def _hazirla(kok, klasor: str) -> Path:
    golge = golge_dizini(kok, klasor)
    if not (golge / "HEAD").is_file():
        golge.mkdir(parents=True, exist_ok=True)
        git = _git_yolu()
        if not git:
            raise HataYanit("git_yok", "Geri sarma için git gerekli (bulunamadı)")
        bayrak = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        r = subprocess.run([git, "init", "-q", "--bare", str(golge)], capture_output=True, timeout=60,
                           env=anlik._yonet().cocuk_ortami({"GIT_CONFIG_NOSYSTEM": "1"}), **bayrak)
        if r.returncode != 0:
            raise HataYanit("geri_sarma_hatasi", "Geri sarma deposu oluşturulamadı")
        (golge / "info").mkdir(exist_ok=True)
        (golge / "info" / "exclude").write_text("\n".join(DISLANAN) + "\n", encoding="utf-8")
        (golge / "klasor.txt").write_text(_gercek(klasor), encoding="utf-8")
    return golge


def _buyukleri_dislat(golge: Path, klasor: str) -> None:
    """Henüz noktaya girmemiş büyük dosyaları dışlama listesine ekler (git onları kopyalamasın)."""
    kod, cikti, _ = _calistir(golge, klasor, ["ls-files", "--others", "--exclude-standard", "-z"])
    if kod != 0:
        return
    yeni = []
    for p in cikti.split(b"\0"):
        if not p:
            continue
        rel = p.decode("utf-8", errors="surrogateescape")
        try:
            if os.lstat(os.path.join(klasor, rel)).st_size > BUYUK_DOSYA:
                yeni.append("/" + "".join("\\" + c if c in "*?[]\\!# " else c for c in rel))
        except OSError:
            continue
    if yeni:
        with open(golge / "info" / "exclude", "a", encoding="utf-8", errors="surrogateescape") as f:
            f.write("\n".join(yeni) + "\n")


def nokta_al(kok, klasor) -> str:
    """Klasörün şimdiki hâlinin ağaç kimliği (değişmemişse öncekiyle aynı kimlik)."""
    klasor = _gercek(klasor)
    if not os.path.isdir(klasor):
        raise HataYanit("klasor_yok", f"Klasör yok: {klasor}")
    with _kilit(klasor):
        golge = _hazirla(kok, klasor)
        _buyukleri_dislat(golge, klasor)
        # --ignore-errors: okunamayan tek dosya noktayı düşürmesin (o dosya noktada eski hâliyle kalır)
        _calistir(golge, klasor, ["add", "-A", "--ignore-errors", "--", "."])
        kod, cikti, hata = _calistir(golge, klasor, ["write-tree"])
        agac = cikti.decode("ascii", errors="replace").strip()
        if kod != 0 or not agac:
            raise HataYanit("geri_sarma_hatasi", "Geri sarma noktası alınamadı: "
                            + hata.decode("utf-8", errors="replace")[:200])
        _calistir(golge, klasor, ["update-ref", f"refs/noktalar/{agac}", agac])
        return agac


def _fark(golge: Path, klasor: str, a: str, b: str) -> list:
    """[(durum, yol)]: a → b farkı (A: b'de yeni, D: b'de yok, M/T: değişti)."""
    kod, cikti, _ = _calistir(golge, klasor, ["diff-tree", "-r", "-z", "--no-renames", "--name-status", a, b])
    if kod != 0:
        raise HataYanit("geri_sarma_hatasi", "Noktalar karşılaştırılamadı")
    parca = [p.decode("utf-8", errors="surrogateescape") for p in cikti.split(b"\0")]
    return [(parca[i][:1], parca[i + 1]) for i in range(0, len(parca) - 1, 2) if parca[i]]


def degisen_dosyalar(kok, klasor, a: str, b: str) -> list:
    klasor = _gercek(klasor)
    if not a or not b or a == b:
        return []
    golge = _hazirla(kok, klasor)
    return [{"durum": {"A": "yeni", "D": "silindi"}.get(d, "degisti"), "yol": y} for d, y in _fark(golge, klasor, a, b)]


def _icerde(klasor: str, yol: str) -> str | None:
    """Klasör içindeki mutlak yol; üst klasörü (sembolik bağlar çözülerek) klasör dışına çıkıyorsa None."""
    tam = os.path.join(klasor, *yol.split("/"))
    ust = os.path.realpath(os.path.dirname(tam))
    if ust != klasor and not ust.startswith(klasor.rstrip(os.sep) + os.sep):
        return None
    return tam


def geri_don(kok, klasor, hedef: str) -> dict:
    """Klasörü `hedef` ağacındaki hâle getirir. {"once": şimdiki hâlin ağacı, "yazilan": [...], "silinen": [...]}.
    `once` noktası dönüşü geri almaya yarar (aynı işlevle ona dönülebilir)."""
    klasor = _gercek(klasor)
    if not isinstance(hedef, str) or len(hedef) not in (40, 64) or not all(c in "0123456789abcdef" for c in hedef):
        raise HataYanit("gecersiz_nokta", "Geçersiz geri sarma noktası")
    once = nokta_al(kok, klasor)
    with _kilit(klasor):
        golge = _hazirla(kok, klasor)
        kod, _, _ = _calistir(golge, klasor, ["cat-file", "-e", f"{hedef}^{{tree}}"])
        if kod != 0:
            raise HataYanit("gecersiz_nokta", "Geri sarma noktası bulunamadı")
        fark = _fark(golge, klasor, once, hedef)
        silinecek = [y for d, y in fark if d == "D"]
        yazilacak = [y for d, y in fark if d in ("A", "M", "T")]
        silinen = []
        for y in silinecek:
            tam = _icerde(klasor, y)
            if tam is None:
                continue
            try:
                if os.path.islink(tam) or os.path.isfile(tam):
                    os.unlink(tam)
                    silinen.append(y)
            except OSError:
                continue
            ust = os.path.dirname(tam)
            while ust != klasor and ust.startswith(klasor + os.sep):  # boş kalan klasörleri topla
                try:
                    os.rmdir(ust)
                except OSError:
                    break
                ust = os.path.dirname(ust)
        kod, _, hata = _calistir(golge, klasor, ["read-tree", hedef])
        if kod != 0:
            raise HataYanit("geri_sarma_hatasi", "Nokta okunamadı: " + hata.decode("utf-8", errors="replace")[:200])
        yazilan = []
        if yazilacak:
            guvenli = [y for y in yazilacak if _icerde(klasor, y) is not None]
            girdi = b"".join(y.encode("utf-8", errors="surrogateescape") + b"\0" for y in guvenli)
            kod, _, hata = _calistir(golge, klasor, ["checkout-index", "-f", "-z", "--stdin"], girdi=girdi)
            if kod != 0:
                raise HataYanit("geri_sarma_hatasi", "Dosyalar geri yazılamadı: "
                                + hata.decode("utf-8", errors="replace")[:200])
            yazilan = guvenli
        return {"once": once, "yazilan": yazilan, "silinen": silinen}
