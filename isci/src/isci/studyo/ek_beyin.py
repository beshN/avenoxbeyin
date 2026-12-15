"""Beyin ekranları (Kokpit, Görevler, Arama, Gözden geçir) ve Kurallar düzenleyici için servis yöntemleri.

Yavaş yöntemlerin hepsi `arka_plan=True`'dur (Beyin CLI'sı alt süreç başlatır). Kasa yoksa ya da komut
başarısızsa istisna atılmaz: `{"kasa": None | yol, "bagli": bool, "hata": str | None, ...}` boş durum
yanıtı döner; ekran "Kasa bağla" yönlendirmesi gösterir. Yerel bellek (`.isci/bellek/`) bu yöntemlere bağlı değildir.

Görev listesi için Beyin CLI'sında komut yoktur (web arayüzü kayıt deposunu doğrudan okur): görevler
`<kasa>/tasks/**/*.md` dosyalarından salt-okur ayrıştırılır (JSON ya da basit YAML ön bilgisi: id, status,
owner, project, revision; başlık ilk `# ` satırı). Yazma her zaman CLI ile (`task-create`, `task-update`).
"""
import hashlib
import json
import re
import subprocess
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from studyo import isler
from studyo.protokol import HataYanit

GOREV_DURUMLARI = ("inbox", "active", "waiting", "blocked", "done", "cancelled")
_DURUM_SIRASI = {d: i for i, d in enumerate(("active", "blocked", "waiting", "inbox", "done", "cancelled"))}
_KIMLIK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,80}$")
_GOREV_SINIRI = 500
_LISTE_SINIRI = 50
_DOSYA_SINIRI = 64 * 1024
_KURAL_SINIRI = 200_000
_UTF8 = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
_KURAL_KILIDI = threading.Lock()


def _iy():
    return isler._isci_yonet()


def _gizle(metin) -> str:
    return _iy().gizle(str(metin if metin is not None else ""))


def _cagir(kasa, args, girdi=None, sure=120):
    """(kod, veri, hata). Hiç istisna atmaz (isci_yonet._beyin_cagir)."""
    return _iy()._beyin_cagir(kasa, list(args), girdi=girdi, zaman_asimi=sure)


def _kes(metin, sinir):
    metin = " ".join(str(metin or "").split())
    return metin if len(metin) <= sinir else metin[:sinir - 1] + "…"


# ---------------------------------------------------------------- kasa çözümleme

def _coz(depo, p: dict):
    """(kasa | None, proje | None, is | None). İş Beyin'e bağlıysa onun kasası; bağlı kasa yoksa None (başka kasaya
    düşülmez). Bağsız işte/işsiz çağrıda genel kasa (ISCI_YONET_KASA, ayar, kurulu olduğu kasa)."""
    is_ = depo.al(p["is"]) if p.get("is") else None
    beyin = (is_ or {}).get("beyin")
    iy = _iy()
    if beyin:
        kasa, proje = beyin.get("kasa"), beyin.get("proje")
        if kasa and iy._beyin_kasasi_mi(kasa):
            return str(Path(kasa)), (proje or None), is_
        return None, (proje or None), is_
    try:
        kasa = iy._beyin_kasa(dizin=(is_ or {}).get("klasor"))
    except Exception:
        kasa = None
    return kasa, None, is_


def _yanit(kasa, hata=None, **ek) -> dict:
    """Ortak yanıt: kasa yoksa `bagli: False` ve açıklayıcı hata."""
    if not kasa:
        return {"kasa": None, "bagli": False, "hata": "Beyin kasası bağlı değil", **ek}
    return {"kasa": str(kasa), "bagli": True, "hata": hata, **ek}


def _hata_metni(hata) -> str:
    return _kes(_gizle(hata), 400) or "Beyin komutu başarısız"


# ---------------------------------------------------------------- kokpit

def _sayi(deger) -> int:
    try:
        return max(0, int(deger or 0))
    except (TypeError, ValueError):
        return 0


def _sozluk(deger) -> dict:
    return deger if isinstance(deger, dict) else {}


def _kokpit_ozeti(doctor: dict, triage: dict) -> dict:
    doctor, triage = _sozluk(doctor), _sozluk(triage)
    bekleyen = _sayi(doctor.get("pending_events"))
    karantina = _sayi(doctor.get("quarantined_hook_events"))
    kancalar = str(_sozluk(doctor.get("hook_paths")).get("status") or "bilinmiyor")
    senkron = str(doctor.get("sync_status") or "bilinmiyor")
    guncelleme = str(_sozluk(doctor.get("updates")).get("status") or "unknown")
    gorev_sorunu = _sayi(_sozluk(doctor.get("task_completion")).get("strict_issue_count"))
    tasma = [str(x) for x in (_sozluk(doctor.get("companion_hygiene")).get("over_limit") or [])][:_LISTE_SINIRI]
    gelen = _sayi(_sozluk(triage.get("inbox")).get("count"))
    eskimis = _sayi(_sozluk(triage.get("tasks")).get("stale_count"))
    acik = _sayi(_sozluk(triage.get("tasks")).get("open_count"))

    def madde(ad, etiket, deger, durum, ayrinti=""):
        return {"ad": ad, "etiket": etiket, "deger": deger, "durum": durum, "ayrinti": ayrinti}

    maddeler = [
        madde("bekleyen_olay", "Bekleyen olay", bekleyen, "dikkat" if bekleyen else "iyi",
              "Henüz işlenmemiş kanca olayları"),
        madde("karantina", "Karantinadaki olay", karantina, "sorun" if karantina else "iyi",
              "Okunamadığı için ayrılan kanca olayları"),
        madde("kancalar", "Kanca yolları", kancalar, "iyi" if kancalar == "ok" else "sorun",
              "Kurulu kancaların yolları geçerli mi"),
        madde("senkron", "Eşitleme", senkron, "iyi" if senkron in ("succeeded", "ok") else "dikkat",
              "Son Markdown → dizin eşitlemesi"),
        madde("guncelleme", "Güncelleme", guncelleme, "dikkat" if guncelleme == "available" else "iyi",
              "Beyin sürümü"),
        madde("gorev_sorunu", "Görev sorunu", gorev_sorunu, "dikkat" if gorev_sorunu else "iyi",
              "Katı tamamlama kuralına uymayan görevler"),
        madde("hafiza_tasmasi", "Hafıza taşması", len(tasma), "dikkat" if tasma else "iyi",
              ", ".join(tasma) if tasma else "Companion dosyaları sınır içinde"),
        madde("gelen_kutusu", "Gelen kutusu", gelen, "dikkat" if gelen else "iyi", "İşlenmemiş notlar"),
        madde("eskimis_gorev", "Eskiyen görev", eskimis, "dikkat" if eskimis else "iyi",
              "Uzun süredir güncellenmeyen açık görevler"),
    ]
    sorun = any(m["durum"] == "sorun" for m in maddeler)
    dikkat = any(m["durum"] == "dikkat" for m in maddeler)
    return {
        "durum": "sorun" if sorun else ("dikkat" if dikkat else "iyi"),
        "bekleyen_olay": bekleyen, "karantina": karantina, "kancalar": kancalar, "senkron": senkron,
        "guncelleme": guncelleme, "gorev_sorunu": gorev_sorunu, "hafiza_tasmasi": tasma,
        "gelen_kutusu": gelen, "eskimis_gorev": eskimis, "acik_gorev": acik,
        "oneriler": [_kes(_gizle(o), 300) for o in (triage.get("recommendations") or [])[:10] if isinstance(o, str)],
        "maddeler": maddeler,
    }


# ---------------------------------------------------------------- görevler

def _on_bilgi_ayristir(ham: str):
    """(üstveri sözlüğü, gövde) ya da None. JSON ön bilgisi ya da basit `anahtar: değer` YAML'ı."""
    if not ham.startswith("---"):
        return None
    ilk = ham.find("\n", 3)
    if ilk < 0:
        return None
    kalan = ham[ilk + 1:]
    m = re.search(r"(?m)^---[ \t]*$", kalan)
    if not m:
        return None
    bas, govde = kalan[:m.start()], kalan[m.end():].lstrip("\n")
    try:
        meta = json.loads(bas)
    except ValueError:
        meta = {}
        for satir in bas.splitlines():
            ad, ayrac, deger = satir.partition(":")
            if ayrac and ad.strip() and not ad.startswith((" ", "\t", "#", "-")):
                meta[ad.strip()] = deger.strip().strip("\"'")
    return (meta, govde) if isinstance(meta, dict) and meta else None


def _baslik(govde: str, yedek: str) -> str:
    for satir in govde.splitlines():
        s = satir.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return yedek


def _aciklama(govde: str) -> str:
    satirlar = [s.strip() for s in govde.splitlines()]
    satirlar = [s for s in satirlar if s and not s.startswith("# ")]
    return _kes(_gizle(" ".join(satirlar)), 300)


def _gorev_kaydi(meta: dict, govde: str, kaynak: str) -> dict:
    return {
        "id": str(meta.get("id") or ""), "baslik": _kes(_gizle(meta.get("title") or _baslik(govde, Path(kaynak).stem)), 200),
        "durum": str(meta.get("status") or ""), "sahip": str(meta.get("owner") or ""),
        "proje": str(meta.get("project") or ""), "revizyon": meta.get("revision") if isinstance(meta.get("revision"), int) else None,
        "kaynak": kaynak, "guncelleme": str(meta.get("updated_at") or ""), "olusturma": str(meta.get("created_at") or ""),
        "aciklama": _aciklama(govde),
    }


def _gorevleri_oku(kasa: str, proje: str | None) -> list:
    klasor = Path(kasa) / "tasks"
    if not klasor.is_dir():
        return []
    sonuc = []
    for yol in sorted(klasor.rglob("*.md")):
        if len(sonuc) >= 5000:
            break
        try:
            if yol.is_symlink() or not yol.is_file() or yol.stat().st_size > _DOSYA_SINIRI:
                continue
            ayri = _on_bilgi_ayristir(yol.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if not ayri:
            continue
        meta, govde = ayri
        if not meta.get("id") or (meta.get("kind") not in (None, "task")):
            continue
        g = _gorev_kaydi(meta, govde, yol.relative_to(kasa).as_posix())
        if proje and g["proje"] != proje:
            continue
        sonuc.append(g)
    sonuc.sort(key=lambda g: g["guncelleme"], reverse=True)
    sonuc.sort(key=lambda g: _DURUM_SIRASI.get(g["durum"], len(_DURUM_SIRASI)))
    return sonuc[:_GOREV_SINIRI]


def _slug(baslik: str) -> str:
    s = re.sub(r"[^\w]+", "-", baslik.casefold(), flags=re.UNICODE).strip("-_")
    return s[:40] or "gorev"


def _revizyon_oku(kasa: str, gorev_id: str):
    """(revizyon | None, hata | None): görevin kasadaki güncel revizyonu (`history`)."""
    kod, veri, hata = _cagir(kasa, ["history", gorev_id])
    if kod != 0:
        return None, _hata_metni(hata)
    if not isinstance(veri, list) or not veri or not isinstance(veri[-1], dict) or not isinstance(veri[-1].get("record"), dict):
        return None, "Görev kasada yok ya da görünür değil"
    kayit = veri[-1]["record"]
    if kayit.get("kind") != "task" or not isinstance(kayit.get("revision"), int):
        return None, "Kayıt bir görev değil"
    return kayit["revision"], None


def _kayittan_gorev(kayit: dict) -> dict:
    metin = str(kayit.get("text") or "")
    kaynak = str(kayit.get("source") or "")
    return _gorev_kaydi(
        {"id": kayit.get("id"), "status": kayit.get("status"), "owner": kayit.get("owner"),
         "project": kayit.get("project"), "revision": kayit.get("revision"), "title": kayit.get("title"),
         "updated_at": kayit.get("updated_at"), "created_at": kayit.get("created_at")}, metin, kaynak)


# ---------------------------------------------------------------- kurallar

def _sha(ham: bytes) -> str:
    return hashlib.sha256(ham).hexdigest()


def _genel_kurallar(kasa: str, klasor: str) -> list:
    """Salt-okur genel (Companion) kuralları: [{kaynak, metin}]. Okunamazsa boş liste."""
    iy = _iy()
    try:
        r = subprocess.run([sys.executable, "-I", "-c", iy._KURAL_YARDIMCISI], cwd=str(kasa),
                           input=json.dumps({"kasa": str(kasa), "dizin": str(klasor)}), capture_output=True,
                           env=iy.cocuk_ortami(_UTF8), text=True, encoding="utf-8", errors="replace", timeout=120)
        veri = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return []
    if not isinstance(veri, dict):
        return []
    return [{"kaynak": str(p.get("kaynak") or ""), "metin": _gizle(p.get("metin"))}
            for p in (veri.get("parcalar") or []) if isinstance(p, dict) and p.get("tur") == "genel"]


def _kural_modu(depo, p: dict):
    """(is, kasa | None, proje | None, uyari | None): Beyin kasası geçerliyse beyin kipi, değilse yerel."""
    if not p.get("is"):
        raise HataYanit("eksik_param", "Eksik parametre: is")
    is_ = depo.al(p["is"])
    beyin = is_.get("beyin")
    if not beyin:
        return is_, None, None, None
    kasa, proje = beyin.get("kasa"), beyin.get("proje")
    if kasa and proje and _iy()._beyin_kasasi_mi(kasa):
        return is_, str(Path(kasa)), proje, None
    return is_, None, None, "beyin_yok"


def _yerel_yol(is_: dict) -> Path:
    return Path(is_["klasor"]) / isler.KURAL_YOLU


def _yerel_oku(is_: dict):
    """(icerik, sha256 | None)."""
    try:
        ham = _yerel_yol(is_).read_bytes()
    except FileNotFoundError:
        return "", None
    except OSError as e:
        raise HataYanit("okunamadi", f"Kurallar okunamadı: {e}") from None
    return ham.decode("utf-8", errors="replace"), _sha(ham)


def _beyin_oku(kasa: str, kaynak: str):
    kod, veri, hata = _cagir(kasa, ["note-read", kaynak])
    if kod != 0 or not isinstance(veri, dict):
        raise HataYanit("okunamadi", f"Kurallar okunamadı: {_hata_metni(hata)}")
    if not veri.get("exists"):
        return "", None
    icerik = veri.get("content")
    # Windows'ta not CRLF olabilir; arayüz ve karşılaştırma LF ile çalışır. sha ham baytındır (çakışma denetimi);
    # note-edit eski metni satır sonundan bağımsız eşleştirir ve yeni metni dosyanın satır sonuna çevirir.
    return (_lf(icerik) if isinstance(icerik, str) else ""), veri.get("sha256")


def _lf(metin: str) -> str:
    return metin.replace("\r\n", "\n")


def kaydet(ctx) -> None:
    depo = ctx.depo

    def al(p, *adlar):
        eksik = [a for a in adlar if a not in p]
        if eksik:
            raise HataYanit("eksik_param", "Eksik parametre: " + ", ".join(eksik))
        return [p[a] for a in adlar]

    # ---- durum, kokpit
    def durum(p):
        kasa, proje, _ = _coz(depo, p)
        return _yanit(kasa, proje=proje)

    def kokpit(p):
        kasa, proje, _ = _coz(depo, p)
        if not kasa:
            return _yanit(None, proje=proje, **_kokpit_ozeti({}, {}))
        with ThreadPoolExecutor(max_workers=2) as havuz:
            d = havuz.submit(_cagir, kasa, ["doctor"])
            t = havuz.submit(_cagir, kasa, ["triage"])
            (kd, doctor, hd), (kt, triage, ht) = d.result(), t.result()
        hatalar = []
        if kd != 0 or not isinstance(doctor, dict):
            hatalar.append("doctor: " + _hata_metni(hd))
            doctor = {}
        if kt != 0 or not isinstance(triage, dict):
            hatalar.append("triage: " + _hata_metni(ht))
            triage = {}
        ozet = _kokpit_ozeti(doctor, triage)
        if hatalar:
            ozet["durum"] = "sorun"
        return _yanit(kasa, "; ".join(hatalar) or None, proje=proje, **ozet)

    # ---- görevler
    def gorevler(p):
        kasa, proje, _ = _coz(depo, p)
        if not kasa:
            return _yanit(None, gorevler=[], proje=proje)
        liste = _gorevleri_oku(kasa, None if p.get("hepsi") else proje)
        return _yanit(kasa, gorevler=liste, proje=proje)

    def gorev_olustur(p):
        baslik = " ".join(str(p.get("baslik") or "").split())
        if not baslik or len(baslik) > 200:
            raise HataYanit("gecersiz_baslik", "Görev başlığı 1-200 karakter olmalı")
        aciklama = str(p.get("aciklama") or "").strip()
        if len(aciklama) > 20_000:
            raise HataYanit("gecersiz_aciklama", "Açıklama en çok 20000 karakter olabilir")
        kasa, proje, _ = _coz(depo, p)
        if not kasa:
            return _yanit(None, gorev=None)
        slug = _slug(baslik)
        kaynak = f"tasks/{slug}.md"
        n = 2
        while (Path(kasa) / kaynak).exists():
            kaynak = f"tasks/{slug}-{n}.md"
            n += 1
        meta = {"id": f"t-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}", "status": "active",
                "owner": "isci-studyo"}
        if proje:
            meta["project"] = proje
        metin = f"# {baslik}\n" + (f"\n{aciklama}\n" if aciklama else "")
        istek = json.dumps({"source": kaynak, "text": metin, "metadata": meta})
        kod, veri, hata = _cagir(kasa, ["task-create", "--file", "-"], girdi=istek)
        if kod != 0 or not isinstance(veri, dict):
            return _yanit(kasa, _hata_metni(hata), gorev=None)
        return _yanit(kasa, gorev=_kayittan_gorev(veri))

    def gorev_durum(p):
        gorev_id, durum_ = al(p, "id", "durum")
        if not isinstance(gorev_id, str) or not _KIMLIK.match(gorev_id):
            raise HataYanit("gecersiz_id", "Geçersiz görev kimliği")
        if durum_ not in GOREV_DURUMLARI:
            raise HataYanit("gecersiz_durum", "Geçersiz görev durumu: " + str(durum_))
        kasa, _proje, _ = _coz(depo, p)
        if not kasa:
            return _yanit(None, gorev=None)
        revizyon, hata = _revizyon_oku(kasa, gorev_id)
        if hata:
            return _yanit(kasa, hata, gorev=None)
        istek = json.dumps({"id": gorev_id, "expected_revision": revizyon, "changes": {"status": durum_}})
        kod, veri, hata = _cagir(kasa, ["task-update", "--file", "-"], girdi=istek)
        if kod != 0 or not isinstance(veri, dict):
            metin = _hata_metni(hata)
            ek = {"cakisma": True} if re.search(r"revision|conflict", str(hata), re.I) else {}
            return _yanit(kasa, metin, gorev=None, **ek)
        return _yanit(kasa, gorev=_kayittan_gorev(veri))

    # ---- arama
    def ara(p):
        sorgu = " ".join(str(p.get("sorgu") or "").split())
        if not sorgu or len(sorgu) > 500:
            raise HataYanit("gecersiz_sorgu", "Arama metni 1-500 karakter olmalı")
        kasa, proje, _ = _coz(depo, p)
        if not kasa:
            return _yanit(None, sonuclar=[], bos=True)
        args = ["context", "--list", "--compact-json", "--limit", "20"]
        if proje and p.get("proje_sinirla"):
            args += ["--project", proje]
        args += ["--", sorgu]
        kod, veri, hata = _cagir(kasa, args)
        if kod != 0 or not isinstance(veri, dict):
            return _yanit(kasa, _hata_metni(hata), sonuclar=[], bos=True)
        sonuclar = []
        for k in veri.get("records") or []:
            if not isinstance(k, dict):
                continue
            kaynak = str(k.get("source") or "")
            sonuclar.append({
                "id": str(k.get("id") or ""), "baslik": _kes(_gizle(k.get("title") or Path(kaynak).stem), 200),
                "kaynak": kaynak, "tur": str(k.get("kind") or "not"), "durum": str(k.get("status") or ""),
                "proje": str(k.get("project") or ""), "parca": _kes(_gizle(k.get("text")), 400),
            })
        return _yanit(kasa, sonuclar=sonuclar, bos=not sonuclar, kesildi=bool(veri.get("truncated")))

    # ---- gözden geçir
    def gozden_gecir(p):
        kasa, _proje, _ = _coz(depo, p)
        if not kasa:
            return _yanit(None, gelen_kutusu={"sayi": 0, "en_eski_gun": None, "dikkat": False, "klasorler": []},
                          eskimis_gorevler=[], tarihsiz_gorevler=[], acik_gorev=0, son_notlar=[], konular=[],
                          vadesi_gelen=[], oneriler=[])
        kod, t, hata = _cagir(kasa, ["triage"])
        if kod != 0 or not isinstance(t, dict):
            return _yanit(kasa, _hata_metni(hata), gelen_kutusu={"sayi": 0, "en_eski_gun": None, "dikkat": False, "klasorler": []},
                          eskimis_gorevler=[], tarihsiz_gorevler=[], acik_gorev=0, son_notlar=[], konular=[],
                          vadesi_gelen=[], oneriler=[])

        def satirlar(liste, **alanlar):
            cikti = []
            for k in (liste or [])[:_LISTE_SINIRI]:
                if isinstance(k, dict):
                    cikti.append({ad: (_kes(_gizle(k.get(src)), 200) if isinstance(k.get(src), str) else k.get(src))
                                  for ad, src in alanlar.items()})
            return cikti

        gelen = _sozluk(t.get("inbox"))
        gorevler_ = _sozluk(t.get("tasks"))
        return _yanit(
            kasa,
            gelen_kutusu={"sayi": _sayi(gelen.get("count")), "en_eski_gun": gelen.get("oldest_days"),
                          "dikkat": bool(gelen.get("attention")),
                          "klasorler": [str(x) for x in (gelen.get("folders") or [])[:_LISTE_SINIRI]]},
            eskimis_gorevler=satirlar(gorevler_.get("stale_tasks"), yol="path", baslik="title", gun="age_days", durum="status"),
            tarihsiz_gorevler=satirlar(gorevler_.get("undated_tasks"), yol="path", baslik="title", durum="status"),
            acik_gorev=_sayi(gorevler_.get("open_count")), esik_gun=gorevler_.get("stale_days_threshold"),
            son_notlar=satirlar(_sozluk(t.get("digest")).get("items"), yol="path", baslik="title", gun="age_days"),
            konular=satirlar(_sozluk(t.get("threads")).get("stale_threads"), yol="path", baslik="title",
                             gun="age_days", son_tarih="last_date"),
            vadesi_gelen=satirlar(_sozluk(t.get("review")).get("due"), yol="source", tarih="review_at", gecikme_gun="days_overdue"),
            oneriler=[_kes(_gizle(o), 300) for o in (t.get("recommendations") or [])[:10] if isinstance(o, str)],
        )

    # ---- kasa bağlama (Beyin'in kendi onay penceresi açılır; ≤ 600 sn sürebilir)
    def bagla(p):
        kimlik, = al(p, "is")
        kasa = p.get("kasa")
        if kasa is not None and (not isinstance(kasa, str) or not kasa.strip()):
            raise HataYanit("gecersiz_kasa", "Kasa yolu metin olmalı")
        return depo.beyin_bagla(kimlik, kasa.strip() if kasa else None)

    # ---- kurallar
    def kural_oku(p):
        is_, kasa, proje, uyari = _kural_modu(depo, p)
        if kasa:
            kaynak, _var = isler._proje_kaynagi(kasa, proje)
            icerik, sha = _beyin_oku(kasa, kaynak)
            return {"icerik": icerik, "sha256": sha, "yer": "beyin", "kaynak": kaynak, "proje": proje,
                    "genel": _genel_kurallar(kasa, is_["klasor"])}
        icerik, sha = _yerel_oku(is_)
        sonuc = {"icerik": icerik, "sha256": sha, "yer": "yerel", "kaynak": isler.KURAL_YOLU.as_posix(), "genel": []}
        if uyari:
            sonuc["uyari"] = uyari
        return sonuc

    def kural_yaz(p):
        icerik, sha = al(p, "icerik", "sha256")
        if not isinstance(icerik, str):
            raise HataYanit("gecersiz_icerik", "İçerik metin olmalı")
        if len(icerik) > _KURAL_SINIRI:
            raise HataYanit("cok_buyuk", "Kurallar en çok 200000 karakter olabilir")
        if sha is not None and not isinstance(sha, str):
            raise HataYanit("gecersiz_icerik", "sha256 metin ya da null olmalı")
        is_, kasa, proje, uyari = _kural_modu(depo, p)
        with _KURAL_KILIDI:
            if kasa:
                kaynak, _var = isler._proje_kaynagi(kasa, proje)
                eski, guncel = _beyin_oku(kasa, kaynak)
                if (sha or None) != (guncel or None):
                    raise HataYanit("cakisma", "Dosya değişti, yeniden yükle")
                if guncel is None:
                    if not icerik.strip():
                        return {"sha256": None, "yer": "beyin", "kaynak": kaynak}
                    istek = {"source": kaynak, "expected_sha256": None, "content": icerik}
                elif eski == icerik:
                    return {"sha256": guncel, "yer": "beyin", "kaynak": kaynak}
                elif not eski:
                    raise HataYanit("yazilamadi", "Boş Beyin dosyası düzenlenemedi; Beyin'de elle doldurun")
                else:
                    istek = {"source": kaynak, "expected_sha256": guncel, "edits": [{"old": eski, "new": icerik}]}
                kod, veri, hata = _cagir(kasa, ["note-edit", "--file", "-"], girdi=json.dumps(istek))
                if kod != 0:
                    if isinstance(veri, dict) and (veri.get("status") == "conflict" or veri.get("error") == "NoteConflict"):
                        raise HataYanit("cakisma", "Dosya değişti, yeniden yükle")
                    raise HataYanit("yazilamadi", f"Kurallar yazılamadı: {_hata_metni(hata)}")
                yeni = veri.get("sha256") if isinstance(veri, dict) else None
                if not yeni:
                    _, yeni = _beyin_oku(kasa, kaynak)
                return {"sha256": yeni, "yer": "beyin", "kaynak": kaynak}
            _eski, guncel = _yerel_oku(is_)
            if (sha or None) != (guncel or None):
                raise HataYanit("cakisma", "Dosya değişti, yeniden yükle")
            if guncel is None and not icerik.strip():
                return {"sha256": None, "yer": "yerel", "kaynak": isler.KURAL_YOLU.as_posix()}
            try:
                isler._yerel_kural_yaz(is_, icerik)
            except OSError as e:
                raise HataYanit("yazilamadi", f"Kurallar yazılamadı: {e}") from None
            _, yeni = _yerel_oku(is_)
            sonuc = {"sha256": yeni, "yer": "yerel", "kaynak": isler.KURAL_YOLU.as_posix()}
            if uyari:
                sonuc["uyari"] = uyari
            return sonuc

    for ad, fn in (("beyin.durum", durum), ("beyin.kokpit", kokpit), ("beyin.gorevler", gorevler),
                   ("beyin.gorev_olustur", gorev_olustur), ("beyin.gorev_durum", gorev_durum),
                   ("beyin.ara", ara), ("beyin.gozden_gecir", gozden_gecir), ("beyin.bagla", bagla),
                   ("kural.oku", kural_oku), ("kural.yaz", kural_yaz)):
        ctx.yontem(ad, fn, arka_plan=True)
