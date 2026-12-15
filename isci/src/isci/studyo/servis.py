"""İşçi Stüdyo servisi giriş noktası.

Dosya yoluyla çalışır: python <py/isci>/studyo/servis.py
stdin'den satır başına bir JSON istek okur, stdout'a yanıt/olay yazar (UTF-8).
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

_UST = str(Path(__file__).resolve().parents[1])
if _UST not in sys.path:
    sys.path.insert(0, _UST)

from studyo import SURUM  # noqa: E402
from studyo import anlik  # noqa: E402
from studyo.protokol import HataYanit, Servis  # noqa: E402


def _surum_satiri(metin) -> str | None:
    for satir in str(metin or "").splitlines():
        if satir.strip():
            return satir.strip()
    return None


def _ortam_oku(kok: Path) -> dict:
    """`isci_yonet.py kontrol --json` alt sürecinden model kurulum/sürüm/giriş bilgisi."""
    from studyo.surec import isci_yonet
    yonet = isci_yonet()
    ortam = yonet.cocuk_ortami({"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "ISCI_YONET_HOME": str(kok)})
    ek = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
    veri = {}
    try:
        r = subprocess.run([sys.executable, str(_UST + "/isci_yonet.py"), "kontrol", "--json"],
                           stdin=subprocess.DEVNULL, capture_output=True, env=ortam, text=True,
                           encoding="utf-8", errors="replace", timeout=180, **ek)
        veri = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        veri = {}
    araclar = veri.get("araclar") if isinstance(veri, dict) else None
    araclar = araclar if isinstance(araclar, dict) else {}
    modeller = {}
    for m in ("claude", "codex", "agy"):
        bilgi = araclar.get(m) or {}
        kurulu = bool(bilgi.get("yol"))
        sorgular = bilgi.get("sorgular") or {}
        giris = None
        if kurulu and m == "codex" and "login status" in sorgular:
            giris = "logged in" in str(sorgular["login status"]).lower()
        modeller[m] = {"kurulu": kurulu, "surum": _surum_satiri(sorgular.get("--version")) if kurulu else None,
                       "giris": giris}
    try:
        from studyo import opencode
        modeller["opencode"] = opencode.ortam_bilgisi(kok)  # isci_yonet işçisi değil: Stüdyo'ya özgü sağlayıcı
    except Exception:
        modeller["opencode"] = {"kurulu": False, "surum": None, "giris": None}
    try:
        kasa = yonet._beyin_kasa()
    except Exception:
        kasa = None
    return {"modeller": modeller, "kasa": kasa, "surum": SURUM}


def _oturum_anlik(kok: Path, oturum: str):
    """(iş kimliği, oturumun ilk anlık görüntüsü). Task 8 her tur başında meta["anlikler"] listesine
    {"zaman", "anlik"} ekler; oturum boyunca yapılan tüm değişiklikler ilk anlığa göre hesaplanır."""
    oturum = str(oturum)
    if not oturum or "/" in oturum or "\\" in oturum or oturum.startswith("."):
        return None, None
    try:
        meta = json.loads((kok / "studyo" / "oturumlar" / oturum / "meta.json")
                          .read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None, None
    if not isinstance(meta, dict):
        return None, None
    liste = meta.get("anlikler")
    ilk = None
    if isinstance(liste, list):
        for g in liste:
            if isinstance(g, dict) and isinstance(g.get("anlik"), dict):
                ilk = g["anlik"]
                break
    return meta.get("is"), ilk


def _ortam_onbellekli(kok: Path, sure: float = 60.0):
    """`_ortam_oku` sonucunu `sure` sn önbellekler (eklentiler için; ayrı iş parçacıklarından güvenli)."""
    kilit = threading.Lock()
    durum = {"zaman": 0.0, "veri": None}

    def oku() -> dict:
        with kilit:
            if durum["veri"] is None or time.monotonic() - durum["zaman"] > sure:
                durum["veri"] = _ortam_oku(kok)
                durum["zaman"] = time.monotonic()
            return durum["veri"]
    return oku


def yontemleri_kaydet(servis: Servis, *, yonetici=None, yonetici_fabrikasi=None, depo=None, kok=None,
                      ek_paket="studyo") -> list:
    """Tüm yöntemleri bağlar. `yonetici` hazır bir OturumYoneticisi örneği; `yonetici_fabrikasi(yayinla, depo)`
    ise yayınlayıcı (kota süzgeçli) hazır olunca çağrılır. İkisi de yoksa studyo.oturum yüklenir."""
    from studyo import dosyalar
    from studyo.isler import IsDeposu
    from studyo.kota import Kota
    if kok is None:
        from studyo.surec import isci_yonet
        kok = isci_yonet().KOK
    kok = Path(kok)
    depo = depo or IsDeposu(kok)
    kota = Kota(kok)

    ham_yayinla = servis.yayinla

    def yayinla(olay: str, veri: dict) -> None:
        if olay == "kota.guncellendi" and isinstance(veri, dict):
            kota.guncelle(veri)
        ham_yayinla(olay, veri)

    servis.yayinla = yayinla  # sürücü kota olayları da Kota'ya düşsün
    servis.kaydet("servis.ping", lambda p: {"tamam": True})
    servis.kaydet("ortam.oku", lambda p: _ortam_oku(kok), arka_plan=True)

    def al(p: dict, *adlar):
        eksik = [a for a in adlar if a not in p]
        if eksik:
            raise HataYanit("eksik_param", "Eksik parametre: " + ", ".join(eksik))
        return [p[a] for a in adlar]

    # --- işler
    servis.kaydet("is.liste", lambda p: depo.liste())

    def is_olustur(p):
        alanlar = {k: v for k, v in p.items() if k != "beyin"}
        is_ = depo.olustur(**alanlar)
        if p.get("beyin"):
            sonuc = depo.beyin_bagla(is_["kimlik"])
            is_ = dict(depo.al(is_["kimlik"]), **({"uyari": is_["uyari"]} if is_.get("uyari") else {}))
            if sonuc.get("durum") != "bagli":
                is_["beyin_durum"] = sonuc
        return is_

    def is_guncelle(p):
        kimlik, = al(p, "kimlik")
        return depo.guncelle(kimlik, **{k: v for k, v in p.items() if k != "kimlik"})

    # Beyin bağlama ≤ 600 sn sürebilir: okuma döngüsünü (onay.ver, durdur) bekletmesin.
    servis.kaydet("is.olustur", is_olustur, arka_plan=True)
    servis.kaydet("is.guncelle", is_guncelle)
    servis.kaydet("is.kaldir", lambda p: depo.kaldir(al(p, "kimlik")[0]) or {"tamam": True})

    # --- dosyalar
    servis.kaydet("dosya.liste", lambda p: dosyalar.liste(depo.al(al(p, "is")[0]), p.get("alt") or ""))
    servis.kaydet("dosya.oku", lambda p: dosyalar.oku(depo.al(al(p, "is")[0]), al(p, "yol")[0]))
    servis.kaydet("cikti.kaydet", lambda p: dosyalar.cikti_kaydet(depo.al(al(p, "is")[0]), al(p, "yol")[0]))

    # --- oturumlar
    if yonetici is None:
        if yonetici_fabrikasi is not None:
            yonetici = yonetici_fabrikasi(yayinla, depo)
        else:
            try:
                from studyo.oturum import OturumYoneticisi
            except ModuleNotFoundError as e:
                if e.name != "studyo.oturum":
                    raise
                OturumYoneticisi = None  # Task 8 henüz yok: oturum yöntemleri kaydedilmez
            if OturumYoneticisi is not None:
                yonetici = OturumYoneticisi(kok, depo, yayinla)
    if yonetici is not None:
        y = yonetici
        servis.kaydet("oturum.liste", lambda p: y.liste(al(p, "is")[0]))

        def _alt(p) -> dict:
            """OpenCode alt modeli (ör. opencode-go/glm-5.3) yalnız verildiyse iletilir."""
            a = p.get("alt_model") if isinstance(p, dict) else None
            return {"alt_model": a} if isinstance(a, str) and a else {}

        def oturum_ac(p):
            is_, model = al(p, "is", "model")
            return y.ac(is_, model, p.get("mod") or None, p.get("oturum"), **_alt(p))  # mod yoksa kayıtlı mod

        # Sürücü başlatma (agy ≤ 120 sn + Beyin bağlamı) ve model geçişi yavaştır: arka planda.
        servis.kaydet("oturum.ac", oturum_ac, arka_plan=True)
        servis.kaydet("oturum.gonder", lambda p: y.gonder(*al(p, "oturum", "metin")))
        servis.kaydet("oturum.durdur", lambda p: y.durdur(al(p, "oturum")[0]) or {"tamam": True})
        servis.kaydet("oturum.mod", lambda p: y.mod(*al(p, "oturum", "mod")) or {"tamam": True})
        servis.kaydet("oturum.model", lambda p: y.model(*al(p, "oturum", "model"), **_alt(p)) or {"tamam": True},
                      arka_plan=True)
        servis.kaydet("oturum.olaylar", lambda p: y.olaylar(al(p, "oturum")[0]))
        servis.kaydet("oturum.kapat", lambda p: y.kapat(al(p, "oturum")[0]) or {"tamam": True})
        servis.kaydet("onay.ver", lambda p: y.onay(*al(p, "oturum", "onay", "karar")))
        servis.kapanista(y.hepsini_kapat)

        def degisiklik_liste(p):
            is_kimlik, a = _oturum_anlik(kok, al(p, "oturum")[0])
            if not a:
                return []
            return anlik.degisiklikler(depo.al(is_kimlik)["klasor"], a)

        def degisiklik_geri_al(p):
            oturum, yol = al(p, "oturum", "yol")
            is_kimlik, a = _oturum_anlik(kok, oturum)
            if not a:
                raise HataYanit("anlik_yok", "Bu oturumda geri alınacak anlık görüntü yok")
            anlik.geri_al(depo.al(is_kimlik)["klasor"], a, yol)
            return {"tamam": True}

        servis.kaydet("degisiklik.liste", degisiklik_liste)
        servis.kaydet("degisiklik.geri_al", degisiklik_geri_al)

        def kota_oku(p):
            tetikle = getattr(y, "kota_oku", None)
            if callable(tetikle):
                try:
                    tetikle()
                except Exception:
                    pass  # canlı sorgu en iyi çaba; son bilinen değer döner
            return kota.hepsi()
    else:
        def kota_oku(p):
            return kota.hepsi()
    servis.kaydet("kota.oku", kota_oku, arka_plan=True)

    # --- eklentiler (studyo/ek_*.py): her biri kaydet(ctx) ile kendi yöntemlerini ekler
    from studyo import eklentiler
    ctx = eklentiler.EkBaglam(servis=servis, yonetici=yonetici, depo=depo, kok=kok, kota=kota,
                              yayinla=yayinla, ortam_oku=_ortam_onbellekli(kok))
    return eklentiler.yukle(ctx, ek_paket)


GECICI_ONEKLERI = (("isci-onsoz-", ".md"), ("isci-mcp-", ".json"))
GECICI_ESKIME = 10 * 60  # sn


def eski_gecicileri_temizle(eskime: float = GECICI_ESKIME) -> None:
    """Sürücülerin geçici önsöz/MCP dosyalarından (CLI başlarken okur) çöken servislerden kalanları siler:
    yalnız bu kullanıcının, `eskime` sn'den eski düz dosyaları. Hata sessizce yok sayılır."""
    try:
        dizin = Path(tempfile.gettempdir())
        adaylar = list(dizin.iterdir())
    except OSError:
        return
    sinir = time.time() - eskime
    for yol in adaylar:
        if not any(yol.name.startswith(on) and yol.name.endswith(son) for on, son in GECICI_ONEKLERI):
            continue
        try:
            st = os.lstat(yol)
            if not stat.S_ISREG(st.st_mode) or st.st_mtime > sinir:
                continue
            if hasattr(os, "getuid") and st.st_uid != os.getuid():
                continue  # Windows'ta geçici dizin zaten kullanıcıya özeldir
            yol.unlink()
        except OSError:
            continue


def _utf8_yap() -> None:
    for akis, ek in ((sys.stdin, {}), (sys.stdout, {"newline": "\n"})):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace", **ek)
        except (AttributeError, ValueError):
            pass


def main(argv=None, kayitlar=()) -> int:
    _utf8_yap()
    eski_gecicileri_temizle()

    def yaz(satir: str) -> None:
        sys.stdout.write(satir + "\n")
        sys.stdout.flush()

    servis = Servis(yaz)
    ekler = yontemleri_kaydet(servis)
    for kayit in kayitlar:
        kayit(servis)
    v = sys.version_info
    servis.yayinla("servis.hazir", {"surum": SURUM, "python": f"{v.major}.{v.minor}.{v.micro}", "ekler": ekler})
    try:
        for satir in sys.stdin:
            satir = satir.strip()
            if satir:
                servis.isle(satir)
    finally:
        servis.kapat()
    return 0


if __name__ == "__main__":
    sys.exit(main())
