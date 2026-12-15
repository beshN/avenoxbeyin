"""Skill'ler ekranı: Beyin kasasındaki kurulu skill'ler + uygulamayla gelen isteğe bağlı paketler (`extras/`).

Yöntemler (hepsi arka planda; Beyin alt süreci ya da dosya taraması yavaş olabilir):
  skill.liste {}                 -> {kasa, kurulu, paketler}
  skill.plan {paket}             -> {ozet, dosyalar}      (`skill-import --plan`, salt okur)
  skill.kur {paket, onay: true}  -> `skill-import --source`
  skill.guncelle {ad}            -> paket içeriğini kurulu skill'in üstüne yazar, `skill-sync` çalıştırır

Kasa yoksa hata değil boş durum döner (`kasa: None`). Skill kaldırma Beyin'de yok: kapsam dışı.
"""
import hashlib
import os
import re
import shutil
import threading
import time
from pathlib import Path

from studyo.protokol import HataYanit
from studyo.surec import isci_yonet

_AD = re.compile(r"^[a-z0-9-]+$")
_ISTEMCILER = ("agents", "claude", "kiro")
_KILIT = threading.Lock()
_ATLA_ADLAR = {"__pycache__", ".git", ".DS_Store"}


# ---------------------------------------------------------------- dizinler
def extras_dizini() -> Path | None:
    """`ISCI_EXTRAS` ortamı, sonra paketli uygulama (`py/isci/studyo/`nun 3 üstü), sonra depo kökü `extras/`."""
    env = os.environ.get("ISCI_EXTRAS")
    if env:
        yol = Path(env).expanduser()
        return yol if yol.is_dir() else None
    burasi = Path(__file__).resolve()
    for ust in (3, 4):
        try:
            aday = burasi.parents[ust] / "extras"
        except IndexError:
            continue
        if aday.is_dir():
            return aday
    return None


def _kasa() -> str | None:
    try:
        return isci_yonet()._beyin_kasa()
    except Exception:
        return None


def _paket_dizini(paket) -> Path:
    """Paket adı yalnız `[a-z0-9-]+` ve `extras_dizini()` içinde; yol kaçışı reddedilir."""
    if not isinstance(paket, str) or not _AD.match(paket):
        raise HataYanit("gecersiz_paket", "Paket adı geçersiz.")
    kok = extras_dizini()
    if kok is None:
        raise HataYanit("paket_yok", "Paket dizini bulunamadı.")
    dizin = kok / paket
    try:
        if dizin.is_symlink() or not (dizin / "SKILL.md").is_file() \
                or dizin.resolve().parent != kok.resolve():
            raise HataYanit("paket_yok", "Paket bulunamadı.")
    except OSError:
        raise HataYanit("paket_yok", "Paket bulunamadı.")
    return dizin


def _kurulu_dizin(kasa: str, ad: str) -> Path:
    return Path(kasa) / ".agents" / "skills" / ad


# ---------------------------------------------------------------- SKILL.md
def _on_yuz(yol: Path) -> dict:
    """SKILL.md baştaki `---` bloğundan name/description (basit, bağımlılıksız)."""
    try:
        metin = yol.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    satirlar = metin.splitlines()
    if not satirlar or satirlar[0].strip() != "---":
        return {}
    sonuc: dict = {}
    anahtar = None
    for satir in satirlar[1:]:
        if satir.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", satir)
        if m and not satir.startswith((" ", "\t")):
            anahtar, deger = m.group(1).lower(), m.group(2).strip()
            if deger in (">", "|", ">-", "|-", ">+", "|+"):
                deger = ""
            sonuc[anahtar] = deger.strip("'\"")
        elif anahtar and satir.strip():
            sonuc[anahtar] = (sonuc.get(anahtar, "") + " " + satir.strip()).strip()
    return sonuc


def _aciklama(yol: Path) -> str:
    return " ".join(str(_on_yuz(yol).get("description", "")).split())[:400]


# ---------------------------------------------------------------- içerik özeti
def _agac(dizin: Path) -> dict[str, str]:
    """{göreli yol: sha256}. Yalnız düz dosyalar; sembolik bağ, gizli ve önbellek girdileri atlanır."""
    sonuc: dict[str, str] = {}
    for kok, altlar, dosyalar in os.walk(dizin):
        altlar[:] = sorted(a for a in altlar if a not in _ATLA_ADLAR and not a.startswith("."))
        for d in sorted(dosyalar):
            if d.startswith(".") or d.endswith(".pyc"):
                continue
            yol = Path(kok) / d
            if yol.is_symlink() or not yol.is_file():
                continue
            try:
                ozet = hashlib.sha256(yol.read_bytes()).hexdigest()
            except OSError:
                continue
            sonuc[yol.relative_to(dizin).as_posix()] = ozet
    return sonuc


def _guncelleme_var(paket: Path, kurulu: Path) -> bool:
    """Paketteki bir dosya kurulu kopyada yok ya da farklıysa True (kullanıcının eklediği dosyalar sayılmaz)."""
    if not kurulu.is_dir():
        return False
    yeni, eski = _agac(paket), _agac(kurulu)
    return any(eski.get(y) != s for y, s in yeni.items())


# ---------------------------------------------------------------- Beyin çağrıları
def _beyin(kasa: str, args: list, zaman_asimi: int = 180):
    kod, veri, hata = isci_yonet()._beyin_cagir(kasa, args, zaman_asimi=zaman_asimi)
    return kod, veri, hata


def _plan_oku(kasa: str, dizin: Path) -> dict:
    kod, veri, hata = _beyin(kasa, ["skill-import", "--source", str(dizin), "--plan"])
    if kod != 0 or not isinstance(veri, dict):
        raise HataYanit("plan_yok", f"Paket incelenemedi: {hata or 'beklenmeyen çıktı'}"[:300])
    return veri


def _ozet(plan: dict) -> dict:
    kimlik = plan.get("id") if isinstance(plan.get("id"), dict) else {}
    toplam = plan.get("totals") if isinstance(plan.get("totals"), dict) else {}
    bulgular = [b for b in (plan.get("findings") or []) if isinstance(b, dict)]
    calisan = sorted({str(b.get("path")) for b in bulgular if b.get("code") == "executable" and b.get("path")})
    kodlar = sorted({str(b.get("code")) for b in bulgular if b.get("code")})
    return {
        "ad": kimlik.get("name"),
        "kurulabilir": bool(plan.get("importable")),
        "ad_alinmis": bool(kimlik.get("taken")),
        "duzen": plan.get("layout"),
        "dosya_sayisi": toplam.get("files"),
        "bayt": toplam.get("bytes"),
        "calistirilabilir": calisan,
        "bulgular": kodlar,
        "yazilacak": [str(y) for y in (plan.get("writes") or [])],
    }


def _dosyalar(plan: dict) -> list[dict]:
    return [{"yol": str(f.get("path")), "boyut": f.get("size"), "calistirilabilir": bool(f.get("executable"))}
            for f in (plan.get("files") or []) if isinstance(f, dict) and f.get("path")]


# ---------------------------------------------------------------- yöntemler
def _paketleri_oku(kok: Path | None) -> list[tuple[str, Path]]:
    if kok is None:
        return []
    sonuc = []
    try:
        for d in sorted(kok.iterdir()):
            if _AD.match(d.name) and d.is_dir() and not d.is_symlink() and (d / "SKILL.md").is_file():
                sonuc.append((d.name, d))
    except OSError:
        return []
    return sonuc


def liste(_p: dict) -> dict:
    kasa = _kasa()
    paketler = _paketleri_oku(extras_dizini())
    paket_adlari = {a for a, _ in paketler}
    if not kasa:
        return {"kasa": None, "kurulu": [], "paketler": []}
    kurulu = []
    kok = Path(kasa)
    ana = kok / ".agents" / "skills"
    try:
        adlar = sorted(d.name for d in ana.iterdir() if not d.name.startswith(".") and (d / "SKILL.md").is_file())
    except OSError:
        adlar = []
    for ad in adlar:
        kurulu.append({
            "ad": ad,
            "aciklama": _aciklama(ana / ad / "SKILL.md"),
            "istemciler": [i for i in _ISTEMCILER if (kok / f".{i}" / "skills" / ad / "SKILL.md").is_file()],
            "kaynak": "paket" if ad in paket_adlari else None,
        })
    kurulu_adlar = {k["ad"] for k in kurulu}
    sonuc = []
    for ad, dizin in paketler:
        var = ad in kurulu_adlar
        sonuc.append({"ad": ad, "aciklama": _aciklama(dizin / "SKILL.md"), "kurulu": var,
                      "guncelleme": var and _guncelleme_var(dizin, ana / ad)})
    return {"kasa": kasa, "kurulu": kurulu, "paketler": sonuc}


def _kasa_gerekli() -> str:
    kasa = _kasa()
    if not kasa:
        raise HataYanit("kasa_yok", "Beyin kasası bağlı değil.")
    return kasa


def plan(p: dict) -> dict:
    kasa = _kasa_gerekli()
    plan_ = _plan_oku(kasa, _paket_dizini(p.get("paket")))
    return {"ozet": _ozet(plan_), "dosyalar": _dosyalar(plan_)}


def kur(p: dict) -> dict:
    if p.get("onay") is not True:
        raise HataYanit("onay_yok", "Kurulum için kullanıcı onayı gerekir.")
    kasa = _kasa_gerekli()
    dizin = _paket_dizini(p.get("paket"))
    with _KILIT:
        ozet = _ozet(_plan_oku(kasa, dizin))
        if ozet["ad_alinmis"]:
            raise HataYanit("zaten_kurulu", "Bu skill zaten kurulu; güncelleme için Güncelle'yi kullanın.")
        if not ozet["kurulabilir"]:
            raise HataYanit("kurulamaz", "Paket Beyin incelemesinden geçmedi: " + ", ".join(ozet["bulgular"]))
        kod, veri, hata = _beyin(kasa, ["skill-import", "--source", str(dizin)])
        if kod != 0:
            raise HataYanit("kurulamadi", f"Kurulamadı: {hata or 'bilinmeyen hata'}"[:300])
    cakisma = (veri or {}).get("conflicts") if isinstance(veri, dict) else None
    return {"ad": ozet["ad"], "kuruldu": True, "cakisma": cakisma or []}


def _yedek_dizini(kasa: str) -> Path:
    yedek = Path(kasa) / ".agents" / ".skill-backups"
    yedek.mkdir(parents=True, exist_ok=True)
    gi = yedek / ".gitignore"
    if not gi.exists():
        try:
            gi.write_text("*\n", encoding="utf-8")
        except OSError:
            pass
    return yedek


def guncelle(p: dict) -> dict:
    kasa = _kasa_gerekli()
    ad = p.get("ad")
    dizin = _paket_dizini(ad)  # ad doğrulaması da burada
    hedef = _kurulu_dizin(kasa, ad)
    if hedef.is_symlink() or not hedef.is_dir():
        raise HataYanit("kurulu_degil", "Skill kurulu değil; önce Kur'u kullanın.")
    with _KILIT:
        plan_ = _plan_oku(kasa, dizin)
        dosyalar = _dosyalar(plan_)
        if not dosyalar or not plan_.get("totals", {}).get("complete", True):
            raise HataYanit("plan_yok", "Paket içeriği okunamadı.")
        gecici = hedef.with_name(f".guncelle-{ad}")
        if gecici.exists():
            shutil.rmtree(gecici, ignore_errors=True)
        try:
            for d in dosyalar:
                goreli = Path(d["yol"])
                if goreli.is_absolute() or ".." in goreli.parts:
                    raise HataYanit("gecersiz_paket", "Paket yolu geçersiz.")
                kaynak = dizin / goreli
                if kaynak.is_symlink() or not kaynak.is_file():
                    raise HataYanit("gecersiz_paket", "Paket yalnız düz dosya içermeli.")
                cikis = gecici / goreli
                cikis.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(kaynak, cikis)
            yedek = _yedek_dizini(kasa) / f"{ad}-guncelleme-{time.strftime('%Y%m%d-%H%M%S')}"
            os.replace(hedef, yedek)
            try:
                os.replace(gecici, hedef)
            except OSError:
                os.replace(yedek, hedef)
                raise
        finally:
            if gecici.exists():
                shutil.rmtree(gecici, ignore_errors=True)
        kod, veri, hata = _beyin(kasa, ["skill-sync"])
    if kod != 0:
        raise HataYanit("senkron_hatasi", f"Güncellendi ama eşitleme başarısız: {hata or 'bilinmeyen hata'}"[:300])
    cakisma = (veri or {}).get("conflicts") if isinstance(veri, dict) else None
    return {"ad": ad, "guncellendi": True, "cakisma": cakisma or [], "yedek": yedek.name}


def kaydet(ctx) -> None:
    ctx.yontem("skill.liste", liste, arka_plan=True)
    ctx.yontem("skill.plan", plan, arka_plan=True)
    ctx.yontem("skill.kur", kur, arka_plan=True)
    ctx.yontem("skill.guncelle", guncelle, arka_plan=True)
