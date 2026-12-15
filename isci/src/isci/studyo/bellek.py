"""Stüdyo belleği: bir işin kalıcı notları (kararlar, bilgiler, kurallar).

İki gerçekleme, aynı arayüz:
- `BeyinBellek`: işin Beyin projesi altındaki `Bellek.md` / `Kurallar.md` ve diğer proje notları. Yazma yolu
  Beyin `note-read` + `note-edit`'tir; var olan nota tam içerik yazılamaz, `expected_sha256` + hedefli
  `edits: [{old, new}]` gerekir (bkz. isler._beyin_kural_yaz). Beyin'de not silme komutu yoktur.
- `YerelBellek`: `<klasor>/.isci/bellek/bellek.md` (+ `.isci/Kurallar.md`); kod işinde `.isci/` git'ten hariç.

Metin satırı düz bir madde (`- ...`) olarak türün başlığı altına eklenir. Geri alma, yazılan sürümün sha'sı
hâlâ geçerliyse yapılır; not arada değiştiyse `HataYanit("cakisma")` (ezme yok).
"""
import hashlib
import json
import posixpath
import re
import secrets
import threading
import time
from pathlib import Path

from studyo.isler import _isci_dislat, _isci_yonet, _proje_kaynagi, lf_atomik_yaz
from studyo.protokol import HataYanit

BELLEK_DOSYASI = "Bellek.md"
BASLIKLAR = {"karar": "Kararlar", "bilgi": "Bilgiler"}
ISKELET = "# Bellek\n\n## Kararlar\n\n## Bilgiler\n"
KURAL_ISKELETI = "# Kurallar\n"
LISTE_UST = 50
_BASLIK = re.compile(r"^#{1,2}\s")
# isci_yonet.gizle Türkçe adlandırılmış sırları (parola=..., şifre: ...) yakalamaz; bellek önerisi için ek kalıplar.
_TR_SIR = re.compile(r"(?i)(?<![\w])(?:parola|şifre|sifre|password|passwd|pwd|token|jeton|secret|api[_ -]?key|apikey)\w*"
                     r"[\"']?\s*[=:]\s*[\"']?(?![\$<*{%(\[])[^\s\"'\\&,;]{3,}")
GIZLI = "[GIZLENDI]"


# ---------------------------------------------------------------- metin işleri

def sir_iceriyor(metin) -> bool:
    """Metin bilinen gizli bilgi biçimlerinden (jeton, anahtar, parola=...) birini içeriyor mu."""
    if not isinstance(metin, str) or not metin:
        return False
    return _isci_yonet().gizle(metin) != metin or bool(_TR_SIR.search(metin))


def sha_uyar(icerik: str, sha, beklenen) -> bool:
    """Not yazdığımız hâlde mi: ham sha eşit, ya da fark yalnız satır sonu (Windows/git CRLF'ye çevirmiş;
    LF içeriğin sha'sı beklenenle aynı). Başka her değişiklik çakışmadır."""
    if sha == beklenen:
        return True
    if not isinstance(icerik, str) or not isinstance(beklenen, str):
        return False
    lf = icerik.replace("\r\n", "\n").encode("utf-8")
    return hashlib.sha256(lf).hexdigest() == beklenen


def sir_temizle(metin: str) -> str:
    """Günlüğe yazılacak metinden sırları [GIZLENDI] ile değiştirir."""
    if not isinstance(metin, str):
        return metin
    return _TR_SIR.sub(GIZLI, _isci_yonet().gizle(metin))


def tek_satir(metin: str) -> str:
    return " ".join(str(metin).split())


def normalize(metin: str) -> str:
    return tek_satir(metin).casefold()


def _sha(icerik: str) -> str:
    return hashlib.sha256(icerik.encode("utf-8")).hexdigest()


def madde_ekle(icerik: str, tur: str, metin: str) -> str:
    """`karar`/`bilgi` maddesini türün `## Başlık`ının altına (bölümün son satırından sonra) ekler; başlık yoksa
    dosya sonuna başlıkla ekler. `kural` maddesi dosya sonuna eklenir."""
    madde = "- " + tek_satir(metin)
    if tur == "kural":
        if not icerik.strip():
            return KURAL_ISKELETI + "\n" + madde + "\n"
        satirlar = icerik.rstrip("\n").split("\n")
        son = satirlar[-1].lstrip()
        ayrac = [] if son.startswith(("-", "*")) or re.match(r"\d+[.)]\s", son) else [""]
        return "\n".join(satirlar + ayrac + [madde]) + "\n"
    baslik = "## " + BASLIKLAR[tur]
    satirlar = icerik.split("\n")
    bas = next((i for i, s in enumerate(satirlar) if s.strip().casefold() == baslik.casefold()), None)
    if bas is None:
        govde = icerik.rstrip("\n")
        return (govde + "\n\n" if govde else "# Bellek\n\n") + baslik + "\n" + madde + "\n"
    son = bas + 1
    while son < len(satirlar) and not _BASLIK.match(satirlar[son]):
        son += 1
    ekle_yeri = bas + 1
    for i in range(bas + 1, son):
        if satirlar[i].strip():
            ekle_yeri = i + 1
    satirlar.insert(ekle_yeri, madde)
    yeni = "\n".join(satirlar)
    return yeni if yeni.endswith("\n") else yeni + "\n"


def madde_sil(icerik: str, metin: str) -> str:
    """`- metin` satırını (ilk eşleşme) siler; yoksa ValueError."""
    hedef = "- " + tek_satir(metin)
    satirlar = icerik.split("\n")
    for i, s in enumerate(satirlar):
        if s.rstrip() == hedef:
            del satirlar[i]
            return "\n".join(satirlar)
    raise ValueError("madde bulunamadı")


def madde_var_mi(icerik: str, metin: str) -> bool:
    hedef = normalize(metin)
    for s in icerik.split("\n"):
        s = s.strip()
        if s[:1] in ("-", "*") and normalize(s[1:]) == hedef:
            return True
    return False


# ---------------------------------------------------------------- ortak arayüz

class BellekDeposu:
    """Alt sınıflar `_okuma`, `_yazma`, `_olusturma`, `_bellek_kaynagi`, `_kural_kaynagi`, `_kaynaklar` sağlar."""
    ad = ""

    # -- alt sınıf
    def _okuma(self, kaynak: str) -> tuple:
        """(var_mi, icerik, sha256)"""
        raise NotImplementedError

    def _yazma(self, kaynak: str, eski: str, yeni: str, sha: str) -> str:
        """Var olan notu `eski`->`yeni` yazar (sha uyuşmazsa HataYanit("cakisma")); yeni sha döner."""
        raise NotImplementedError

    def _olusturma(self, kaynak: str, icerik: str) -> str:
        raise NotImplementedError

    def _bellek_kaynagi(self) -> str:
        raise NotImplementedError

    def _kural_kaynagi(self) -> str:
        raise NotImplementedError

    def _kaynaklar(self) -> list:
        """[(kaynak, boyut)]"""
        raise NotImplementedError

    def _denetle(self, kaynak) -> str:
        raise NotImplementedError

    # -- ortak
    def liste(self) -> list:
        sonuc = []
        for kaynak, boyut in self._kaynaklar()[:LISTE_UST]:
            ad = posixpath.basename(kaynak)
            sonuc.append({"kaynak": kaynak, "baslik": ad[:-3] if ad.lower().endswith(".md") else ad,
                          "boyut": boyut, "depo": self.ad})
        sonuc.sort(key=lambda n: (posixpath.basename(n["kaynak"]) != BELLEK_DOSYASI, n["baslik"].casefold()))
        return sonuc

    def oku(self, kaynak: str) -> dict:
        kaynak = self._denetle(kaynak)
        var, icerik, sha = self._okuma(kaynak)
        if not var:
            raise HataYanit("not_yok", f"Not bulunamadı: {kaynak}")
        return {"kaynak": kaynak, "icerik": icerik, "sha256": sha, "depo": self.ad}

    def duzenle(self, kaynak: str, icerik: str, beklenen_sha: str) -> dict:
        kaynak = self._denetle(kaynak)
        if not isinstance(icerik, str):
            raise HataYanit("gecersiz_icerik", "İçerik metin olmalı")
        var, mevcut, sha = self._okuma(kaynak)
        if not var:
            raise HataYanit("not_yok", f"Not bulunamadı: {kaynak}")
        if sha != beklenen_sha:
            raise HataYanit("cakisma", "Not başka yerde değişmiş; yeniden okuyun")
        if icerik == mevcut:
            return {"sha256": sha}
        return {"sha256": self._yazma(kaynak, mevcut, icerik, sha)}

    def ekle(self, tur: str, metin: str) -> dict:
        """Maddeyi yazar. Not yoksa önce iskelet oluşturulur (geri alınmaz); madde ayrı bir düzenlemedir."""
        if tur not in ("karar", "kural", "bilgi"):
            raise HataYanit("gecersiz_tur", f"Geçersiz tür: {tur}")
        kaynak = self._kural_kaynagi() if tur == "kural" else self._bellek_kaynagi()
        var, icerik, sha = self._okuma(kaynak)
        if not var:
            icerik = KURAL_ISKELETI if tur == "kural" else ISKELET
            sha = self._olusturma(kaynak, icerik)
        yeni = madde_ekle(icerik, tur, metin)
        sha_sonra = self._yazma(kaynak, icerik, yeni, sha)
        return {"kaynak": kaynak, "onceki_icerik": icerik, "sha_once": sha, "sha_sonra": sha_sonra}

    def geri_yaz(self, kaynak: str, onceki_icerik: str, beklenen_sha: str) -> dict:
        kaynak = self._denetle(kaynak)
        var, icerik, sha = self._okuma(kaynak)
        if not var:
            raise HataYanit("not_yok", f"Not bulunamadı: {kaynak}")
        if not sha_uyar(icerik, sha, beklenen_sha):
            raise HataYanit("cakisma", "Not değişmiş; geri alınamadı")
        if icerik == onceki_icerik.replace("\r\n", "\n"):
            return {"sha256": sha}
        return {"sha256": self._yazma(kaynak, icerik, onceki_icerik, sha)}

    def sil_madde(self, kaynak: str, madde_metni: str, beklenen_sha: str | None = None) -> dict:
        kaynak = self._denetle(kaynak)
        var, icerik, sha = self._okuma(kaynak)
        if not var:
            raise HataYanit("not_yok", f"Not bulunamadı: {kaynak}")
        if beklenen_sha is not None and not sha_uyar(icerik, sha, beklenen_sha):
            raise HataYanit("cakisma", "Not değişmiş; geri alınamadı")
        try:
            yeni = madde_sil(icerik, madde_metni)
        except ValueError:
            raise HataYanit("madde_yok", "Madde notta bulunamadı") from None
        return {"sha256": self._yazma(kaynak, icerik, yeni, sha)}

    def metin_var_mi(self, tur: str, metin: str) -> bool:
        kaynak = self._kural_kaynagi() if tur == "kural" else self._bellek_kaynagi()
        var, icerik, _ = self._okuma(kaynak)
        return bool(var and madde_var_mi(icerik, metin))

    def ara(self, sorgu: str, limit: int = 10) -> list:
        """Notlarda satır araması: sorgudaki sözcüklerden en az biri geçen satırlar, çok eşleşen önce."""
        sozcukler = [s for s in normalize(sorgu).split() if s]
        if not sozcukler:
            return []
        bulunan = []
        for kaynak, _boyut in self._kaynaklar():
            try:
                var, icerik, _ = self._okuma(kaynak)
            except HataYanit:
                continue
            if not var:
                continue
            for no, satir in enumerate(icerik.split("\n"), 1):
                kucuk = satir.casefold()
                puan = sum(1 for s in sozcukler if s in kucuk)
                if puan and satir.strip() and not satir.lstrip().startswith("#"):
                    bulunan.append((puan, kaynak, no, satir.strip()))
        bulunan.sort(key=lambda b: (-b[0], b[1], b[2]))
        return [{"kaynak": k, "satir": n, "metin": m[:300]} for _p, k, n, m in bulunan[:max(1, min(int(limit), 10))]]


# ---------------------------------------------------------------- Beyin

class BeyinBellek(BellekDeposu):
    ad = "beyin"

    def __init__(self, is_: dict):
        beyin = is_.get("beyin") or {}
        self.kasa = str(beyin.get("kasa") or "")
        self.proje = beyin.get("proje")
        self._dizin = None

    @staticmethod
    def uygun_mu(is_: dict) -> bool:
        beyin = is_.get("beyin")
        return bool(isinstance(beyin, dict) and beyin.get("kasa") and _isci_yonet()._beyin_kasasi_mi(beyin["kasa"]))

    def _proje_dizini(self) -> str:
        if self._dizin is None:
            try:
                kaynak, _var = _proje_kaynagi(self.kasa, self.proje)
            except ValueError as e:
                raise HataYanit("proje_gecersiz", str(e)) from None
            self._kural_yolu = kaynak
            self._dizin = posixpath.dirname(kaynak)
        return self._dizin

    def _bellek_kaynagi(self) -> str:
        return posixpath.join(self._proje_dizini(), BELLEK_DOSYASI)

    def _kural_kaynagi(self) -> str:
        self._proje_dizini()
        return self._kural_yolu

    def _denetle(self, kaynak) -> str:
        if not isinstance(kaynak, str) or not kaynak.lower().endswith(".md") or "\\" in kaynak or ".." in kaynak.split("/") \
                or kaynak.startswith("/") or posixpath.dirname(kaynak) != self._proje_dizini():
            raise HataYanit("kaynak_gecersiz", "Geçersiz not yolu")
        return kaynak

    def _kaynaklar(self) -> list:
        klasor = Path(self.kasa) / self._proje_dizini()
        sonuc = []
        try:
            for p in sorted(klasor.glob("*.md")):
                if p.name.startswith(".") or p.is_symlink() or not p.is_file():
                    continue
                sonuc.append((posixpath.join(self._proje_dizini(), p.name), p.stat().st_size))
        except OSError:
            pass
        return sonuc

    def _cagir(self, args, girdi=None):
        kod, veri, hata = _isci_yonet()._beyin_cagir(self.kasa, args, girdi=girdi)
        if kod is None:
            raise HataYanit("beyin_hatasi", _isci_yonet().gizle(str(hata)))
        return kod, veri if isinstance(veri, dict) else {}, hata

    def _okuma(self, kaynak: str) -> tuple:
        kod, veri, hata = self._cagir(["note-read", kaynak])
        if kod != 0:
            raise HataYanit("beyin_hatasi", _isci_yonet().gizle(f"note-read başarısız: {hata}"))
        if not veri.get("exists"):
            return False, "", None
        icerik = veri.get("content")
        if not isinstance(icerik, str):
            raise HataYanit("beyin_hatasi", "note-read içerik döndürmedi")
        # Windows'ta Beyin notu CRLF yazar/döndürür. İçerik LF'ye çevrilir (madde işlemleri, geri al); sha ham
        # baytındır. note-edit eski metni satır sonundan bağımsız eşleştirir, yeni metni dosyanın satır sonuna çevirir.
        return True, icerik.replace("\r\n", "\n"), veri.get("sha256")

    def _yaz(self, istek: dict) -> str:
        # ASCII kaçışlı (varsayılan): beyin.py stdin'i yerel kodlamayla okuyabilir (Windows cp1252).
        kod, veri, hata = self._cagir(["note-edit", "--file", "-"], json.dumps(istek))
        if kod == 2 or veri.get("status") == "conflict":
            raise HataYanit("cakisma", "Not başka yerde değişmiş; yeniden okuyun")
        if kod != 0:
            raise HataYanit("beyin_hatasi", _isci_yonet().gizle(f"note-edit başarısız: {hata}"))
        return veri.get("sha256")

    def _yazma(self, kaynak, eski, yeni, sha):
        return self._yaz({"source": kaynak, "expected_sha256": sha, "edits": [{"old": eski, "new": yeni}]})

    def _olusturma(self, kaynak, icerik):
        return self._yaz({"source": kaynak, "expected_sha256": None, "content": icerik})


# ---------------------------------------------------------------- yerel

class YerelBellek(BellekDeposu):
    ad = "yerel"
    BELLEK = "bellek/bellek.md"
    KURAL = "Kurallar.md"

    def __init__(self, is_: dict):
        self.klasor = Path(is_["klasor"])
        self.kod_isi = is_.get("tur") == "kod"
        self.taban = self.klasor / ".isci"

    def _bellek_kaynagi(self) -> str:
        return self.BELLEK

    def _kural_kaynagi(self) -> str:
        return self.KURAL

    def _denetle(self, kaynak) -> str:
        if not isinstance(kaynak, str) or not kaynak.lower().endswith(".md") or "\\" in kaynak or ".." in kaynak.split("/") \
                or kaynak.startswith("/") or (kaynak != self.KURAL and posixpath.dirname(kaynak) != "bellek"):
            raise HataYanit("kaynak_gecersiz", "Geçersiz not yolu")
        return kaynak

    def _yol(self, kaynak: str) -> Path:
        return self.taban / kaynak

    def _kaynaklar(self) -> list:
        sonuc = []
        adaylar = [self._yol(self.KURAL)]
        try:
            adaylar += sorted((self.taban / "bellek").glob("*.md"))
        except OSError:
            pass
        for p in adaylar:
            try:
                if p.is_file() and not p.is_symlink() and not p.name.startswith("."):
                    sonuc.append((p.relative_to(self.taban).as_posix(), p.stat().st_size))
            except OSError:
                continue
        return sonuc

    def _okuma(self, kaynak: str) -> tuple:
        yol = self._yol(kaynak)
        try:
            if yol.is_symlink() or not yol.is_file():
                return False, "", None
            ham = yol.read_bytes()
        except OSError as e:
            raise HataYanit("not_okunamadi", f"Not okunamadı: {e.strerror or e}") from None
        return True, ham.decode("utf-8", errors="replace"), hashlib.sha256(ham).hexdigest()

    def _yaz_dosya(self, kaynak: str, icerik: str) -> str:
        yol = self._yol(kaynak)
        try:
            yol.parent.mkdir(parents=True, exist_ok=True)
            lf_atomik_yaz(yol, icerik)
            if self.kod_isi:
                _isci_dislat(self.klasor)
        except OSError as e:
            raise HataYanit("not_yazilamadi", f"Not yazılamadı: {e.strerror or e}") from None
        return hashlib.sha256(yol.read_bytes()).hexdigest()

    def _yazma(self, kaynak, eski, yeni, sha):
        var, mevcut, simdiki = self._okuma(kaynak)
        if not var or simdiki != sha or mevcut != eski:
            raise HataYanit("cakisma", "Not başka yerde değişmiş; yeniden okuyun")
        return self._yaz_dosya(kaynak, yeni)

    def _olusturma(self, kaynak, icerik):
        if self._okuma(kaynak)[0]:
            raise HataYanit("cakisma", "Not zaten var")
        return self._yaz_dosya(kaynak, icerik)


# ---------------------------------------------------------------- seçim

def beyin_hatasi(is_: dict):
    """Beyin bağlı ama kasa bulunamıyorsa hata metni, değilse None."""
    beyin = is_.get("beyin")
    if isinstance(beyin, dict) and beyin.get("kasa") and not BeyinBellek.uygun_mu(is_):
        return "Beyin kasası bulunamadı"
    return None


def depo_ac(is_: dict, depo: str | None = None) -> BellekDeposu:
    """`depo` belirtilmezse: Beyin bağlı ve kasa sağlamsa Beyin, değilse yerel."""
    if depo == "yerel":
        return YerelBellek(is_)
    if depo == "beyin":
        if not BeyinBellek.uygun_mu(is_):
            raise HataYanit("kasa_yok", "Beyin kasası bulunamadı")
        return BeyinBellek(is_)
    return BeyinBellek(is_) if BeyinBellek.uygun_mu(is_) else YerelBellek(is_)


# ---------------------------------------------------------------- geçmiş

_KIMLIK = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class Gecmis:
    """`<KOK>/studyo/bellek_gecmis/<is>.jsonl`: yazılan her madde bir kayıt; sonraki satırlar durumu günceller."""

    def __init__(self, kok):
        self.dizin = Path(kok) / "studyo" / "bellek_gecmis"
        self._kilit = threading.Lock()

    def _yol(self, is_kimlik: str) -> Path:
        if not isinstance(is_kimlik, str) or not _KIMLIK.match(is_kimlik):
            raise HataYanit("is_gecersiz", "Geçersiz iş kimliği")
        return self.dizin / f"{is_kimlik}.jsonl"

    def _yaz(self, is_kimlik: str, kayit: dict) -> None:
        yol = self._yol(is_kimlik)
        with self._kilit:
            yol.parent.mkdir(parents=True, exist_ok=True)
            with open(yol, "a", encoding="utf-8") as f:
                f.write(json.dumps(kayit, ensure_ascii=False) + "\n")

    def _hepsi(self, is_kimlik: str) -> dict:
        try:
            satirlar = self._yol(is_kimlik).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return {}
        sonuc: dict = {}
        for s in satirlar:
            try:
                k = json.loads(s)
            except ValueError:
                continue
            if isinstance(k, dict) and isinstance(k.get("gecmis"), str):
                sonuc.setdefault(k["gecmis"], {}).update(k)
        return sonuc

    def ekle(self, is_kimlik: str, *, oturum, oneri, tur, depo, kaynak, madde, sha_once, sha_sonra, onceki_icerik) -> str:
        gid = "g-" + secrets.token_hex(5)
        # Günlüğe yazılan her metin süzgeçten geçer; süzgeç içeriği değiştiriyorsa geri yazım için
        # içerik saklanmaz (geri alma maddeyi silerek yapılır).
        onceki = None if sir_iceriyor(onceki_icerik) else onceki_icerik
        self._yaz(is_kimlik, {"gecmis": gid, "zaman": round(time.time(), 3), "oturum": oturum, "oneri": oneri,
                              "tur": tur, "depo": depo, "kaynak": kaynak, "madde": sir_temizle(madde),
                              "sha_once": sha_once, "sha_sonra": sha_sonra, "onceki_icerik": onceki,
                              "durum": "yazildi"})
        return gid

    def durum(self, is_kimlik: str, gid: str, durum: str) -> None:
        self._yaz(is_kimlik, {"gecmis": gid, "durum": durum, "zaman_durum": round(time.time(), 3)})

    def al(self, is_kimlik: str, gid: str) -> dict:
        k = self._hepsi(is_kimlik).get(gid)
        if not k or "tur" not in k:
            raise HataYanit("gecmis_yok", "Geçmiş kaydı bulunamadı")
        return k

    def liste(self, is_kimlik: str, limit: int = 50) -> list:
        # Aynı zaman damgası (Windows saat çözünürlüğü ~15 ms) olsa da yeni kayıt önce: günlük sırası ikinci anahtar.
        kayitlar = [(k.get("zaman", 0), i, k) for i, k in enumerate(self._hepsi(is_kimlik).values()) if "tur" in k]
        kayitlar.sort(key=lambda x: (x[0], x[1]), reverse=True)
        kayitlar = [k for _z, _i, k in kayitlar]
        return [{a: v for a, v in k.items() if a not in ("onceki_icerik", "sha_once", "sha_sonra")}
                for k in kayitlar[:limit]]
