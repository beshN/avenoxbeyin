"""Hazır ajan kütüphanesi: profilleri yükler, doğrular, bir işçide çalıştırır ve istemcilerin yerel
alt ajan biçimlerine aktarır. Yalnız stdlib; isci_yonet.py bu dosyayı yolundan yükler (`baglan`).

Profil: `ajanlar/<ad>.md` = basit YAML ön bilgisi + Markdown yöntem metni. Katmanlar (sonraki öncekini ezer):
  1. paketle gelen hazır ajanlar  (bu dosyanın yanındaki ajanlar/)
  2. kullanıcı ajanları           (~/.isci-yonet/ajanlar/ ya da ISCI_YONET_HOME/ajanlar)
  3. proje ajanları               (<dizin>/.isci/ajanlar/)
Ajanın hangi işçide çalışacağı: `ajan ata` kaydı > profilin `isci` sırasındaki ilk kurulu, zincirde olmayan işçi.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

PAKET_AJANLARI = Path(__file__).resolve().parent / "ajanlar"
AD_DESENI = r"[a-z0-9][a-z0-9-]{1,48}"
TEMEL_ROLLER = ("uygulayici", "inceleyici", "testci", "arastirmaci", "planlayici")
SALT_OKUR = ("inceleyici", "arastirmaci", "planlayici")
CIKTILAR = ("serbest", "inceleme")
RENKLER = ("red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan")
ZORUNLU = ("ad", "baslik", "aciklama", "temel_rol", "kip", "isci")
LISTE_ALANLARI = ("isci", "izin", "etiketler", "claude_araclar")
IZINLI_ALANLAR = (*ZORUNLU, "worktree", "cikti", "izin", "zaman_asimi", "etiketler", "claude_araclar", "renk",
                  "model_claude", "model_codex", "model_agy", "surum")

IY = None  # isci_yonet modülü (baglan ile)
BEN = None  # bu modül (yükleyici atar; aktar.py'ye verilir)


def baglan(modul):
    global IY
    IY = modul


class ProfilHatasi(Exception):
    pass


def _hata(metin):
    return IY.Hata(metin) if IY else ProfilHatasi(metin)


# ---------------------------------------------------------------- ayrıştırma

def _deger(ham):
    ham = ham.strip()
    if ham.startswith("[") and ham.endswith("]"):
        ic = ham[1:-1].strip()
        return [_deger(x) for x in ic.split(",")] if ic else []
    if len(ham) >= 2 and ham[0] == ham[-1] and ham[0] in "\"'":
        return ham[1:-1]
    if ham in ("true", "false"):
        return ham == "true"
    if re.fullmatch(r"-?\d+", ham):
        return int(ham)
    return ham


def ayristir(metin, kaynak="?"):
    """(ön bilgi sözlüğü, gövde) döndürür. Ön bilgi basit YAML alt kümesidir (bkz. modül belgesi)."""
    metin = metin.replace("\r\n", "\n").lstrip("﻿")
    if not metin.startswith("---\n"):
        raise ProfilHatasi(f"{kaynak}: '---' ön bilgisiyle başlamıyor")
    try:
        on, govde = metin[4:].split("\n---\n", 1)
    except ValueError:
        raise ProfilHatasi(f"{kaynak}: ön bilgi '---' ile kapanmıyor") from None
    veri = {}
    for no, satir in enumerate(on.splitlines(), 2):
        if not satir.strip() or satir.lstrip().startswith("#"):
            continue
        if ":" not in satir:
            raise ProfilHatasi(f"{kaynak}:{no}: 'anahtar: değer' bekleniyordu")
        k, v = satir.split(":", 1)
        veri[k.strip()] = _deger(v)
    return veri, govde.strip() + "\n"


def denetle(veri, govde, kaynak="?"):
    """Hata listesi (boşsa geçerli)."""
    h = []
    for k in ZORUNLU:
        if veri.get(k) in (None, "", []):
            h.append(f"'{k}' eksik")
    for k in veri:
        if k not in IZINLI_ALANLAR:
            h.append(f"bilinmeyen alan '{k}'")
    ad = veri.get("ad") or ""
    if ad and not re.fullmatch(AD_DESENI, str(ad)):
        h.append(f"ad '{ad}' geçersiz (küçük harf, rakam, tire; 2-49 karakter)")
    if veri.get("temel_rol") and veri["temel_rol"] not in TEMEL_ROLLER:
        h.append(f"temel_rol '{veri['temel_rol']}' geçersiz ({', '.join(TEMEL_ROLLER)})")
    if veri.get("kip") and veri["kip"] not in ("read-only", "workspace-write"):
        h.append(f"kip '{veri['kip']}' geçersiz (read-only, workspace-write)")
    if veri.get("temel_rol") in SALT_OKUR and veri.get("kip") == "workspace-write":
        h.append(f"temel_rol {veri['temel_rol']} salt okurdur; kip read-only olmalı")
    for k in LISTE_ALANLARI:
        if k in veri and not isinstance(veri[k], list):
            h.append(f"'{k}' liste olmalı: [a, b]")
    for a in veri.get("isci") or []:
        if a not in ("claude", "codex", "agy"):
            h.append(f"isci '{a}' geçersiz (claude, codex, agy)")
    if veri.get("cikti", "serbest") not in CIKTILAR:
        h.append(f"cikti '{veri.get('cikti')}' geçersiz ({', '.join(CIKTILAR)})")
    if "worktree" in veri and not isinstance(veri["worktree"], bool):
        h.append("worktree true/false olmalı")
    if "zaman_asimi" in veri and (not isinstance(veri["zaman_asimi"], int) or veri["zaman_asimi"] < 0):
        h.append("zaman_asimi saniye (tam sayı) olmalı")
    if veri.get("renk") and veri["renk"] not in RENKLER:
        h.append(f"renk '{veri['renk']}' geçersiz ({', '.join(RENKLER)})")
    if len(str(veri.get("aciklama") or "")) > 1000:
        h.append("aciklama 1000 karakteri aşıyor")
    for k in ("model_claude", "model_codex", "model_agy"):
        if veri.get(k) and not re.fullmatch(r"[A-Za-z0-9._:/\[\]-]+", str(veri[k])):
            h.append(f"{k} geçersiz model adı")
    for izin in veri.get("izin") or []:
        if not isinstance(izin, str) or not izin.strip() or re.search(r"[;&|`$<>\n]", izin):
            h.append(f"izin '{izin}' geçersiz (tek komut öneki; ; & | ` $ < > olamaz)")
    if len(govde.strip()) < 20:
        h.append("gövde (yöntem metni) çok kısa")
    return [f"{kaynak}: {x}" for x in h]


# ---------------------------------------------------------------- yükleme

def kullanici_klasoru():
    return (IY.KOK if IY else Path(os.environ.get("ISCI_YONET_HOME") or Path.home() / ".isci-yonet")) / "ajanlar"


def katmanlar(dizin=None):
    k = [("hazir", PAKET_AJANLARI), ("kullanici", kullanici_klasoru())]
    if dizin:
        k.append(("proje", Path(dizin).expanduser().resolve() / ".isci" / "ajanlar"))
    return k


def _profil(dosya, katman):
    veri, govde = ayristir(dosya.read_text(encoding="utf-8"), str(dosya))
    hatalar = denetle(veri, govde, str(dosya))
    if not hatalar and veri["ad"] != dosya.stem:
        hatalar.append(f"{dosya}: ad '{veri['ad']}' dosya adıyla ({dosya.stem}) aynı olmalı")
    p = {"cikti": "serbest", "worktree": veri.get("kip") == "workspace-write", "izin": [], "etiketler": [],
         "zaman_asimi": 1800, "claude_araclar": [], "renk": "", **veri}
    p.update(govde=govde, katman=katman, dosya=str(dosya), hatalar=hatalar)
    return p


def yukle(dizin=None, hatalilar=False):
    """{ad: profil}. Katmanlar sırayla birleşir; geçersiz profiller atlanır (hatalilar=True: onlar da gelir)."""
    sonuc = {}
    for katman, klasor in katmanlar(dizin):
        if not klasor.is_dir():
            continue
        for dosya in sorted(klasor.glob("*.md")):
            if dosya.is_symlink() or not dosya.is_file():
                continue
            try:
                p = _profil(dosya, katman)
            except (OSError, UnicodeDecodeError, ProfilHatasi) as e:
                p = {"ad": dosya.stem, "katman": katman, "dosya": str(dosya), "hatalar": [str(e)]}
            if p["hatalar"] and not hatalilar:
                print(f"Uyarı: ajan atlandı: {p['hatalar'][0]}", file=sys.stderr)
                continue
            ad = dosya.stem  # geçerli profilde ad == dosya adı
            if ad in sonuc:
                p["ezdigi"] = sonuc[ad]["katman"]
            sonuc[ad] = p
    return sonuc


def bul(ad, dizin=None):
    ajanlar = yukle(dizin)
    if ad not in ajanlar:
        yakin = [x for x in ajanlar if ad in x or x in ad]
        raise _hata(f"ajan yok: '{ad}'." + (f" Bunu mu demek istedin: {', '.join(yakin)}?" if yakin else "")
                    + " Liste: `isci ajan liste`")
    return ajanlar[ad]


# ---------------------------------------------------------------- atama ve işçi seçimi

def atamalar():
    return dict((IY._ayar_oku().get("ajan_atama") or {})) if IY else {}


def ata(ad, isci=None, model=None, sil=False):
    ayar = IY._ayar_oku()
    tablo = dict(ayar.get("ajan_atama") or {})
    if sil:
        tablo.pop(ad, None)
    else:
        if isci and isci not in IY.ARACLAR:
            raise _hata(f"bilinmeyen işçi '{isci}'. Seçenekler: {', '.join(IY.ARACLAR)}")
        kayit = dict(tablo.get(ad) or {})
        if isci:
            kayit["isci"] = isci
        if model is not None:
            kayit["model"] = IY.model_dogrula(model)
            if not kayit["model"]:
                kayit.pop("model")
        tablo[ad] = kayit
    ayar["ajan_atama"] = {k: v for k, v in tablo.items() if v}
    IY.KOK.mkdir(parents=True, exist_ok=True)
    IY._atomik_yaz(IY.AYAR, json.dumps(ayar, ensure_ascii=False, indent=2))
    return ayar["ajan_atama"].get(ad)


def isci_sec(p, istenen=None):
    """(isci, model, neden). istenen > atama > profil sırası (kurulu, zincirde değil, kota beklemesinde değil)."""
    atama = atamalar().get(p["ad"]) or {}
    if istenen:
        return istenen, None, "açıkça istendi"
    if atama.get("isci"):
        return atama["isci"], atama.get("model"), "ajan ata kaydı"
    zincir = IY._zincir()
    atlanan = []
    for a in p.get("isci") or []:
        if a in zincir:
            atlanan.append(f"{a}: zincirde")
        elif not IY._kurulu(a):
            atlanan.append(f"{a}: kurulu değil")
        elif IY.bekleme(a):
            atlanan.append(f"{a}: kota/giriş beklemesinde")
        else:
            return a, None, "profil sırası" + (f" ({'; '.join(atlanan)})" if atlanan else "")
    raise _hata(f"'{p['ad']}' için uygun işçi yok ({'; '.join(atlanan) or 'liste boş'}). "
                "`isci kontrol` ile kurulu işçilere bak ya da --isci ver.")


def izinler(p, isci):
    """Profilin genel komut öneklerini işçinin biçimine çevirir (codex sandbox'ı komutları zaten sınırlar)."""
    if isci == "claude":
        return [f"Bash({k}:*)" if not k.startswith("Bash(") else k for k in p.get("izin") or []]
    if isci == "agy":
        return list(p.get("izin") or [])
    return []


def brief(p, gorev):
    return (f"=== AJAN: {p['baslik']} ({p['ad']}) ===\n{p['govde'].strip()}\n=== AJAN SONU ===\n\n"
            f"{gorev.strip()}\n")


# ---------------------------------------------------------------- komutlar

def _ozet(p, atama=None):
    atama = atama or {}
    return {"ad": p["ad"], "baslik": p.get("baslik"), "aciklama": p.get("aciklama"), "temel_rol": p.get("temel_rol"),
            "kip": p.get("kip"), "isci": p.get("isci"), "atanan_isci": atama.get("isci"),
            "atanan_model": atama.get("model"), "worktree": p.get("worktree"), "cikti": p.get("cikti"),
            "izin": p.get("izin"), "zaman_asimi": p.get("zaman_asimi"), "etiketler": p.get("etiketler"),
            "renk": p.get("renk"), "katman": p.get("katman"), "dosya": p.get("dosya"),
            "ezdigi": p.get("ezdigi"), "hatalar": p.get("hatalar") or []}


def cmd_liste(a):
    ajanlar = yukle(a.dizin, hatalilar=True)
    tablo = atamalar()
    veri = [_ozet(p, tablo.get(ad)) for ad, p in sorted(ajanlar.items())]
    if getattr(a, "json", False):
        print(json.dumps({"ajanlar": veri}, ensure_ascii=False))
        return 0
    if not veri:
        print("Ajan yok.")
        return 0
    gen = max(len(x["ad"]) for x in veri)
    for x in veri:
        isci = x["atanan_isci"] or "/".join(x["isci"] or ["?"])
        bayrak = "  [HATALI]" if x["hatalar"] else (f"  [{x['katman']}]" if x["katman"] != "hazir" else "")
        kip = "yazar" if x["kip"] == "workspace-write" else "okur "
        print(f"{x['ad']:<{gen}}  {kip}  {isci:<17} {x['baslik'] or ''}{bayrak}")
    print("\nAyrıntı: isci ajan goster AD   Çalıştır: isci ajan calistir AD --dizin . --istek '...'")
    return 0


def cmd_goster(a):
    p = bul(a.ad, a.dizin)
    o = _ozet(p, atamalar().get(p["ad"]))
    if getattr(a, "json", False):
        print(json.dumps({**o, "govde": p["govde"]}, ensure_ascii=False))
        return 0
    print(f"{p['baslik']} ({p['ad']})  [{p['katman']}: {p['dosya']}]")
    print(f"  {p['aciklama']}")
    print(f"  rol: {p['temel_rol']}  kip: {p['kip']}  worktree: {'evet' if p['worktree'] else 'hayır'}  "
          f"çıktı: {p['cikti']}  zaman aşımı: {p['zaman_asimi']} sn")
    print(f"  işçi sırası: {', '.join(p['isci'])}" + (f"  (atanan: {o['atanan_isci']}"
          + (f", model {o['atanan_model']}" if o['atanan_model'] else "") + ")" if o["atanan_isci"] else ""))
    if p["izin"]:
        print(f"  izinli komutlar: {', '.join(p['izin'])}")
    print()
    print(p["govde"])
    return 0


def cmd_denetle(a):
    hatalar = []
    for _, klasor in katmanlar(a.dizin):
        if klasor.is_dir():
            for dosya in sorted(klasor.glob("*.md")):
                try:
                    hatalar += _profil(dosya, "?")["hatalar"]
                except (OSError, UnicodeDecodeError, ProfilHatasi) as e:
                    hatalar.append(str(e))
    if getattr(a, "json", False):
        print(json.dumps({"gecerli": not hatalar, "hatalar": hatalar}, ensure_ascii=False))
    else:
        print("\n".join(hatalar) if hatalar else "Tüm ajan profilleri geçerli.")
    return 1 if hatalar else 0


def cmd_ata(a):
    bul(a.ad, a.dizin)
    kayit = ata(a.ad, a.isci, a.model, sil=a.sil)
    if getattr(a, "json", False):
        print(json.dumps({"ad": a.ad, "atama": kayit}, ensure_ascii=False))
    else:
        print(f"{a.ad}: " + (f"işçi {kayit.get('isci', '(profil sırası)')}"
                             + (f", model {kayit['model']}" if kayit.get("model") else "") if kayit
                             else "atama kaldırıldı; profil sırası geçerli"))
    return 0


SABLON = """---
ad: {ad}
baslik: {baslik}
aciklama: "Bu ajanı ne zaman kullanmalı? Tetikleyen durumları yaz. ... için kullan."
temel_rol: {rol}
kip: {kip}
isci: [codex, claude, agy]
worktree: {worktree}
cikti: serbest
izin: []
zaman_asimi: 1800
etiketler: []
claude_araclar: [Read, Grep, Glob, Bash{yazar}]
renk: blue
---
## Görev
Kimsin, neyi teslim edersin, başarı neye bakılarak ölçülür.

## Yöntem
1. Önce ilgili kodu ve kuralları oku.
2. ...

## Kontrol listesi
- [ ] ...

## Yapma
- Kapsam dışına çıkma.

## Çıktı
Raporun başlıkları.
"""


def cmd_yeni(a):
    if not re.fullmatch(AD_DESENI, a.ad):
        raise _hata(f"ad '{a.ad}' geçersiz (küçük harf, rakam, tire)")
    klasor = (Path(a.dizin).expanduser().resolve() / ".isci" / "ajanlar") if a.proje else kullanici_klasoru()
    hedef = klasor / f"{a.ad}.md"
    if hedef.exists():
        raise _hata(f"zaten var: {hedef}")
    klasor.mkdir(parents=True, exist_ok=True)
    if a.kopya:
        kaynak = bul(a.kopya, a.dizin)
        metin = Path(kaynak["dosya"]).read_text(encoding="utf-8")
        metin = re.sub(r"(?m)^ad:.*$", f"ad: {a.ad}", metin, count=1)
    else:
        yazar = a.rol not in SALT_OKUR
        metin = SABLON.format(ad=a.ad, baslik=a.ad.replace("-", " ").title(), rol=a.rol,
                              kip="workspace-write" if yazar else "read-only",
                              worktree="true" if yazar else "false", yazar=", Edit, Write" if yazar else "")
    hedef.write_text(metin, encoding="utf-8")
    if getattr(a, "json", False):
        print(json.dumps({"dosya": str(hedef)}, ensure_ascii=False))
    else:
        print(f"Oluşturuldu: {hedef}\nDüzenle, sonra: isci ajan denetle")
    return 0


def calistir_argv(p, a):
    """`ajan calistir` seçeneklerini `calistir` argv'sine çevirir: (argv, isci, neden, geçici brief dosyası)."""
    isci, atanan_model, neden = isci_sec(p, a.isci)
    if a.istek is not None:
        gorev = a.istek
    else:
        gorev = IY._metin_al(a.brief, "brief")
    if not gorev.strip():
        raise _hata("görev boş: --istek METİN, --brief DOSYA ya da stdin ver.")
    IY.KOK.mkdir(parents=True, exist_ok=True)
    fd, gecici = tempfile.mkstemp(prefix="ajan-", suffix=".md", dir=str(IY.KOK))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(brief(p, gorev))
    kip = p["kip"] if p["temel_rol"] not in SALT_OKUR else "read-only"
    argv = ["calistir", "--dizin", a.dizin, "--brief", gecici, "--arac", isci, "--rol", p["temel_rol"],
            "--kip", kip, "--etiket", a.etiket or p["ad"],
            "--zaman-asimi", str(a.zaman_asimi if a.zaman_asimi is not None else p["zaman_asimi"])]
    model = a.model or atanan_model or p.get(f"model_{isci}")
    if model:
        argv += ["--model", str(model)]
    if p["worktree"] and kip == "workspace-write" and not a.worktree_yok:
        argv.append("--worktree")
    if p["cikti"] == "inceleme":
        argv += ["--sema", str(IY.INCELEME_SEMA_DOSYASI)]
    for k in izinler(p, isci):
        argv += ["--izin", k]
    if a.arka:
        argv.append("--arka")
    if a.yedek:
        argv += ["--yedek", a.yedek]
    elif not a.isci and not (atamalar().get(p["ad"]) or {}).get("isci"):
        yedekler = [x for x in p["isci"] if x != isci and IY._kurulu(x) and x not in IY._zincir()]
        if yedekler:
            argv += ["--yedek", ",".join(yedekler)]
    if a.dogrula is not None:
        argv += ["--dogrula", a.dogrula]
    if getattr(a, "gorev", None):
        argv += ["--gorev", a.gorev]
    if getattr(a, "json", False):
        argv.append("--json")
    return argv, isci, neden, gecici


def cmd_calistir(a):
    p = bul(a.ad, a.dizin)
    argv, isci, neden, gecici = calistir_argv(p, a)
    try:
        print(f"ajan: {p['ad']} -> {isci} ({neden})", file=sys.stderr)
        alt = IY.parser().parse_args(argv)
        alt.ajan = p["ad"]
        return alt.f(alt)
    finally:
        try:
            os.unlink(gecici)
        except OSError:
            pass


# ---------------------------------------------------------------- argparse

def altkomutlar(alt, js):
    ust = alt.add_parser("ajan", help="hazır ajanlar: liste, goster, calistir, ata, aktar, yeni, denetle")
    ajan = ust.add_subparsers(dest="ajan_komut", required=True, metavar="ALT")

    def dizinli(s, zorunlu=False):
        s.add_argument("--dizin", default=None if not zorunlu else None, required=zorunlu,
                       help="proje klasörü (proje ajanları .isci/ajanlar/ buradan okunur)")
        return s

    s = dizinli(js(ajan.add_parser("liste", help="ajanları ve atandıkları işçileri listele")))
    s.set_defaults(f=cmd_liste)

    s = dizinli(js(ajan.add_parser("goster", help="ajanın ayarları ve yöntem metni")))
    s.add_argument("ad")
    s.set_defaults(f=cmd_goster)

    s = dizinli(js(ajan.add_parser("calistir", help="ajanı bir işçide çalıştır (calistir'in tüm güvenceleriyle)")),
                zorunlu=True)
    s.add_argument("ad")
    s.add_argument("--istek", help="görev metni (yoksa --brief DOSYA ya da stdin)")
    s.add_argument("--brief", help="görev dosyası")
    s.add_argument("--isci", choices=("claude", "codex", "agy"), help="atamayı ve profil sırasını ez")
    s.add_argument("--model")
    s.add_argument("--etiket")
    s.add_argument("--zaman-asimi", type=int)
    s.add_argument("--arka", action="store_true", help="arka planda başlat, iş kimliğini yazıp dön")
    s.add_argument("--worktree-yok", action="store_true", help="yazan ajanı ana klasörde çalıştır")
    s.add_argument("--yedek", metavar="A,B", help="kota/giriş hatasında sırayla denenecek işçiler "
                                                  "(varsayılan: profil sırasındaki öteki kurulu işçiler)")
    s.add_argument("--dogrula", metavar="KOMUT", help="işçi bitince çalışacak doğrulama komutu")
    s.add_argument("--gorev", help="Beyin görev kimliği (Beyin kuruluysa)")
    s.set_defaults(f=cmd_calistir)

    s = js(ajan.add_parser("ata", help="ajanın hangi işçide (ve modelde) çalışacağını kaydet"))
    s.add_argument("ad")
    s.add_argument("--isci", choices=("claude", "codex", "agy"))
    s.add_argument("--model", help="bu ajan için model ('' = kaldır)")
    s.add_argument("--sil", action="store_true", help="atamayı kaldır")
    s.add_argument("--dizin")
    s.set_defaults(f=cmd_ata)

    s = dizinli(js(ajan.add_parser("yeni", help="yeni ajan profili oluştur (şablondan ya da kopyalayarak)")))
    s.add_argument("ad")
    s.add_argument("--rol", choices=TEMEL_ROLLER, default="uygulayici")
    s.add_argument("--kopya", metavar="AD", help="var olan bir ajanı temel al")
    s.add_argument("--proje", action="store_true", help="kullanıcı yerine projenin .isci/ajanlar/ klasörüne yaz")
    s.set_defaults(f=cmd_yeni)

    s = dizinli(js(ajan.add_parser("denetle", help="profilleri doğrula (çıkış 1: hata var)")))
    s.set_defaults(f=cmd_denetle)

    aktar_altkomutu(ajan, js)
    return ust


def aktar_altkomutu(ajan, js):
    """Yerel biçimlere aktarma (aktar.py)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("isci_aktar", Path(__file__).resolve().parent / "aktar.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.baglan(IY, BEN)
    m.altkomut(ajan, js)
