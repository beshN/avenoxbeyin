"""Stüdyo oturum yöneticisi: sürücü yaşam döngüsü, olay günlüğü, kuyruk, onay kapısı, yarıda/devam.

Kayıt: <KOK>/studyo/oturumlar/<oturum>/{meta.json, olaylar.jsonl}
"""
import json
import os
import shlex
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from studyo import anlik as anlik_mod
from studyo import olaylar
from studyo.isler import IsDeposu
from studyo.protokol import HataYanit
from studyo.surec import gizle as _sir_gizle
from studyo.surec import isci_yonet
from studyo.surucu import MODLAR, VARSAYILAN_MOD, MODELLER, SurucuHatasi, surucu_olustur

YAZMA_ARACLARI = ("yaz", "duzenle", "komut")
OKUMA_ARACLARI = ("oku", "ara", "web")
SALT_OKUR = ("ls", "cat", "pwd", "git status", "git diff", "git log", "grep", "rg", "find")
# ( ) : PowerShell alt ifadesi `ls (Remove-Item …)`; geri kalanı kabuk birleştirme/yönlendirme/genişletme.
# Tırnak ve ters bölü: denetim POSIX shlex ile ayrıştırır, ama agy Windows'ta komutu PowerShell'de çalıştırır:
# orada `\` kaçış değildir ve " dizgisi akıllı tırnakla (U+2018–U+201F) da kapanır; iki ayrıştırma ayrışınca
# yasak bayrak tırnak içinde gizlenebilir. Bu karakterleri (ve her ASCII dışı karakteri) içeren komut
# otomatik izin almaz, kullanıcıya sorulur.
YASAK_KARAKTER = set(";&|`$<>()\n\r\"'\\") | {chr(c) for c in range(0x2018, 0x2020)}
# Salt okur görünen programların yan etkili (yazan, komut çalıştıran) argümanları.
YASAK_BAYRAK = {
    "find": ("-exec", "-execdir", "-delete", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"),
    "rg": ("--pre", "--pre-glob", "--hostname-bin"),
    "git": ("--output", "-o", "--ext-diff", "--textconv", "--exec", "--upload-pack", "--receive-pack"),
}
YOL_ALANLARI = ("file_path", "notebook_path", "path", "AbsolutePath", "TargetFile")
OZET_MESAJ_SAYISI = 20
BASLATMA_BEKLEME = 300.0  # sn: başlamakta olan sürücüyü bekleme üst sınırı


def _simdi() -> float:
    return round(time.time(), 3)


def _gizle_hepsi(deger):
    gizle = _sir_gizle
    if isinstance(deger, str):
        return gizle(deger)
    if isinstance(deger, list):
        return [_gizle_hepsi(d) for d in deger]
    if isinstance(deger, dict):
        return {k: _gizle_hepsi(v) for k, v in deger.items()}
    return deger


def _yan_etkili(komut: str) -> bool:
    try:
        parca = shlex.split(komut)
    except ValueError:
        return True  # kapanmamış tırnak: güvenli ayrıştırılamaz
    if not parca:
        return True
    program = os.path.basename(parca[0].replace("\\", "/")).lower().removesuffix(".exe")
    yasak = YASAK_BAYRAK.get(program, ())
    return any(p == b or p.startswith(b + "=") for p in parca[1:] for b in yasak)


def _komut_izinli(komut: str, onekler: list) -> bool:
    komut = (komut or "").strip() if isinstance(komut, str) else ""
    if not komut or not komut.isascii() or any(c in YASAK_KARAKTER for c in komut) or _yan_etkili(komut):
        return False
    for onek in onekler:
        onek = onek.strip() if isinstance(onek, str) else ""
        if not onek:
            continue
        if komut == onek or komut.startswith(onek + " "):
            return True
    return False


def _alt_model_dogrula(model: str, alt_model):
    """Yalnız OpenCode'da anlamlı; geçersiz biçim HataYanit. Diğer sağlayıcılarda yok sayılır."""
    if alt_model in (None, ""):
        return None
    if model != "opencode":
        return None
    from studyo import opencode as _oc
    if not _oc.model_gecerli(alt_model):
        raise HataYanit("gecersiz_model", f"Geçersiz OpenCode modeli: {alt_model}")
    return alt_model


def _onay_komutu(olay: dict) -> str | None:
    """Onaylanacak tam komut: yalnız yapısal alandan (sürücünün `komut`u ya da girdi sözlüğü). Özete düşülmez."""
    k = olay.get("komut")
    if isinstance(k, str) and k.strip():
        return k
    a = olay.get("ayrinti")
    if isinstance(a, dict):
        for alan in ("command", "CommandLine"):
            if isinstance(a.get(alan), str) and a[alan].strip():
                return a[alan]
    return None


def _onay_yollari(olay: dict) -> list:
    y = olay.get("yollar")
    if isinstance(y, list):
        return [p for p in y if isinstance(p, str) and p]
    a = olay.get("ayrinti")
    if isinstance(a, dict):
        return [a[k] for k in YOL_ALANLARI if isinstance(a.get(k), str) and a[k]]
    return []


class _Oturum:
    def __init__(self, kimlik: str, is_: dict):
        self.kimlik = kimlik
        self.is_ = is_
        self.surucu = None
        self.kuyruk: list = []
        self.bekleyen: dict = {}      # onay kimliği -> oturum boyu anahtarı | None
        self.boyu_izinli: set = set()
        self.hata_goruldu = False
        self.model = None
        self.cwd = None
        self.ek_onsoz = ""
        # Sürücü başlatma bitti (başarılı ya da değil). Başlatma sürerken (ac, model geçişi) temiz: o sırada gelen
        # ac/gonder bekler, aynı oturum için ikinci bir sürücü başlatılmaz.
        self.hazir = threading.Event()
        self.kapali = False  # kapat() çağrıldı: başlamakta olan sürücü ve sıradaki tur iptal


class OturumYoneticisi:
    def __init__(self, kok: Path, depo: IsDeposu, yayinla: Callable[[str, dict], None],
                 surucu_fabrikasi=surucu_olustur):
        self.kok = Path(kok)
        self.dizin = self.kok / "studyo" / "oturumlar"
        self.depo = depo
        self.yayinla = yayinla
        self.fabrika = surucu_fabrikasi
        self._kilit = threading.RLock()
        self._acik: dict = {}
        self._son_kota: dict = {}     # model -> son `kota` olayı (canlı sorgu / sürücü bildirimi)
        self._dinleyiciler: list = []   # fn(oturum, olay): sürücü olayları işlendikten sonra
        self._onisleyiciler: list = []  # fn(oturum, metin) -> dict | None: gonder ön süzgeci
        self._tur_metinleri: list = []  # fn(oturum, metin) -> str | None: tur başlarken modele giden metni değiştirir
        self._onay_kurallari: list = []  # fn(oturum, olay) -> "izin" | "red" | None
        self._kapat_dinleyiciler: list = []  # fn(oturum): oturum kapatıldıktan sonra
        self._gecis_kancalari: list = []  # fn(oturum, meta, yeni, neden, alt_model) -> {"onsoz", "olay"} | None
        self._mcp_araclar: dict = {}    # ad -> (fn, tanim)
        self.mcp_saglayici = None       # fn(oturum, model, ust) -> {"ad","command","args","env"} | None
        self._yarida_isaretle()

    # -- depolama -----------------------------------------------------------
    def _yol(self, oturum: str) -> Path:
        if not isinstance(oturum, str) or not oturum or "/" in oturum or "\\" in oturum or oturum.startswith("."):
            raise HataYanit("oturum_yok", f"Oturum bulunamadı: {oturum}")
        return self.dizin / oturum

    def _meta_oku(self, oturum: str) -> dict:
        try:
            return json.loads((self._yol(oturum) / "meta.json").read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            raise HataYanit("oturum_yok", f"Oturum bulunamadı: {oturum}") from None

    def _meta_yaz(self, meta: dict) -> None:
        d = self._yol(meta["kimlik"])
        d.mkdir(parents=True, exist_ok=True)
        isci_yonet()._atomik_yaz(d / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2))

    def _meta_guncelle(self, oturum: str, **alanlar) -> dict:
        with self._kilit:
            meta = self._meta_oku(oturum)
            meta.update(alanlar)
            self._meta_yaz(meta)
            return meta

    def _yarida_isaretle(self) -> None:
        if not self.dizin.is_dir():
            return
        for d in self.dizin.iterdir():
            try:
                meta = json.loads((d / "meta.json").read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                continue
            if meta.get("durum") == "calisiyor":
                meta["durum"] = "yarida"
                self._meta_yaz(meta)

    def _kaydet(self, oturum: str, olay: dict, yayinla=True) -> None:
        kayit = {"zaman": _simdi(), **_gizle_hepsi(olay)}
        with self._kilit:
            d = self._yol(oturum)
            d.mkdir(parents=True, exist_ok=True)
            with open(d / "olaylar.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        if yayinla:
            self.yayinla("oturum.olay", {"oturum": oturum, "olay": olay})

    # -- yardımcılar --------------------------------------------------------
    def _al(self, oturum: str) -> _Oturum:
        with self._kilit:
            o = self._acik.get(oturum)
        if o is not None and not o.hazir.is_set():
            o.hazir.wait(BASLATMA_BEKLEME)  # sürücü başlıyor (ac ya da model geçişi): bitmesini bekle
            with self._kilit:
                o = self._acik.get(oturum)
        if o is not None and o.surucu is not None and not self._canli(o.surucu):
            self._olu_surucuyu_birak(o)
            o = None
        if o is None or o.surucu is None:
            raise HataYanit("oturum_kapali", f"Oturum açık değil: {oturum}")
        return o

    @staticmethod
    def _canli(s) -> bool:
        try:
            return bool(s.canli())
        except Exception:
            return True

    def _olu_surucuyu_birak(self, o: _Oturum) -> None:
        """Süreci ölmüş sürücüyü kapatır ve oturumu kapalı sayar: sonraki `ac` aynı model oturumundan sürdürür."""
        with self._kilit:
            s, o.surucu = o.surucu, None
            if self._acik.get(o.kimlik) is o:
                self._acik.pop(o.kimlik, None)
        if s is not None:
            try:
                s.kapat()
            except Exception:
                pass

    def _acik_birak(self, o: _Oturum) -> None:
        """Başlatılamayan oturumu açıklardan çıkarır; yalnız kayıt hâlâ bu nesneyse."""
        with self._kilit:
            if self._acik.get(o.kimlik) is o:
                self._acik.pop(o.kimlik, None)

    def _surucu_baslat(self, o: _Oturum, model: str, mod: str, devam, ek_onsoz="") -> bool:
        onsoz, _ = _baglam().onsoz_kur(o.is_)
        for ek in (o.ek_onsoz, ek_onsoz):
            if ek:
                onsoz = onsoz + "\n" + ek
        o.hata_goruldu = False
        o.model = model
        kw = {}
        try:
            alt_model = self._meta_oku(o.kimlik).get("alt_model")
        except HataYanit:
            alt_model = None
        if model == "opencode" and isinstance(alt_model, str) and alt_model:
            kw["alt_model"] = alt_model  # OpenCode üzerinden seçilen model (GLM, Kimi, DeepSeek...)
        if self.mcp_saglayici is not None:
            try:
                ust = self._meta_oku(o.kimlik).get("ust")
                mcp = self.mcp_saglayici(o.kimlik, model, ust)
            except Exception:
                mcp = None
            if isinstance(mcp, dict):
                kw["mcp"] = mcp
        s = self.fabrika(model, cwd=o.cwd or o.is_["klasor"], mod=mod, onsoz=onsoz,
                         olay=lambda olay, k=o.kimlik: self._olay(k, olay), devam=devam, **kw)
        try:
            s.baslat()
        except SurucuHatasi as e:
            bitis = olaylar.tur_bitti("hata", hata_turu=e.hata_turu, mesaj=e.mesaj)
            if not o.hata_goruldu:
                self._kaydet(o.kimlik, olaylar.hata(e.mesaj, e.hata_turu))
            self._kaydet(o.kimlik, bitis)
            # CLI hiç başlamadı (PATH'te yok, giriş yok, bozuk): eklentiler (ör. yedek model önerisi) bunu da görür.
            self._dinleyicilere(o.kimlik, bitis)
            try:
                s.kapat()
            except Exception:
                pass
            return False
        with self._kilit:
            gecerli = not o.kapali and self._acik.get(o.kimlik) is o
            if gecerli:
                o.surucu = s
        if not gecerli:  # başlarken kapatıldı: yeni sürücü yetim kalmasın
            try:
                s.kapat()
            except Exception:
                pass
            return False
        return True

    # -- genel yöntemler ----------------------------------------------------
    def ac(self, is_: str, model: str, mod: str | None = None, oturum: str | None = None, *,
           ust: str | None = None, cwd: str | None = None, ek_onsoz: str = "", baslik: str | None = None,
           ek_meta: dict | None = None, alt_model: str | None = None) -> dict:
        """`mod` verilmezse: var olan oturumda kayıtlı mod, yeni oturumda VARSAYILAN_MOD ("tam").
        `alt_model`: OpenCode içindeki model (verilmezse kayıtlı olan ya da OpenCode varsayılanı)."""
        if model not in MODELLER:
            raise HataYanit("gecersiz_model", f"Geçersiz model: {model}")
        alt_model = _alt_model_dogrula(model, alt_model)
        if alt_model:
            ek_meta = {**(ek_meta or {}), "alt_model": alt_model}
        if mod is not None and mod not in MODLAR:
            raise HataYanit("gecersiz_mod", f"Geçersiz mod: {mod}")
        is_kaydi = self.depo.al(is_)
        son = time.monotonic() + BASLATMA_BEKLEME
        while True:
            with self._kilit:
                mevcut = self._acik.get(oturum) if oturum else None
                if mevcut is None or mevcut.hazir.is_set():
                    meta, o, mod, devam = self._ac_hazirla(is_, is_kaydi, model, mod, oturum, ust, cwd, ek_onsoz,
                                                           baslik, ek_meta)
                    break
            # aynı oturum için sürücü başlatılıyor (başka bir `ac` ya da model geçişi): ikinci sürücü açılmaz
            kalan = son - time.monotonic()
            if kalan <= 0 or not mevcut.hazir.wait(kalan):
                raise HataYanit("oturum_basliyor", f"Oturum hâlâ başlatılıyor: {oturum}")
        if o is None:
            return meta  # zaten açık ve canlı
        try:
            if not self._surucu_baslat(o, model, mod, devam):
                self._acik_birak(o)
        finally:
            o.hazir.set()
        return self._meta_oku(o.kimlik)

    def _ac_hazirla(self, is_, is_kaydi, model, mod, oturum, ust, cwd, ek_onsoz, baslik, ek_meta):
        """Kilit altında çağrılır. (meta, o, mod, devam): oturum zaten açık ve canlıysa o None; değilse o,
        başlatılacak yeni `_Oturum`dur (hazir temiz, açıklara eklenmiş: eşzamanlı ac/gonder onu bekler)."""
        if oturum:
            meta = self._meta_oku(oturum)
            mevcut = self._acik.get(oturum)
            if mevcut is not None and mevcut.surucu is not None:
                if self._canli(mevcut.surucu):
                    return meta, None, None, None
                self._olu_surucuyu_birak(mevcut)
            mod = mod or (meta.get("mod") if meta.get("mod") in MODLAR else VARSAYILAN_MOD)
            devam = meta.get("model_oturumu") if meta.get("model") == model else None
            if meta.get("model") != model:
                meta.pop("alt_model", None)  # alt model önceki sağlayıcıya aitti
            meta.update(model=model, mod=mod)
            if ek_meta:
                meta.update(ek_meta)
            if meta.get("durum") == "yarida":
                meta["durum"] = "bos"
        else:
            mod = mod or VARSAYILAN_MOD
            meta = {"kimlik": "o-" + uuid.uuid4().hex[:10], "is": is_, "model": model, "mod": mod,
                    "baslik": "", "olusturma": _simdi(), "model_oturumu": None, "durum": "bos",
                    "anlikler": []}
            if ust:
                meta["ust"] = ust
            if cwd:
                meta["cwd"] = str(cwd)
            if baslik:
                meta["baslik"] = baslik
            if ek_meta:
                meta.update(ek_meta)
            devam = None
        if ek_onsoz:
            # Kalıcı: kapatıp yeniden açınca (agy devamında önsöz yeniden gider) ve model geçişinde kaybolmaz.
            meta["ek_onsoz"] = _sir_gizle(ek_onsoz)
        self._meta_yaz(meta)
        o = _Oturum(meta["kimlik"], is_kaydi)
        o.cwd = cwd or meta.get("cwd")
        o.ek_onsoz = ek_onsoz or meta.get("ek_onsoz") or ""
        self._acik[o.kimlik] = o
        return meta, o, mod, devam

    def gonder(self, oturum: str, metin: str) -> dict:
        o = self._al(oturum)
        self._kaydet(oturum, {"tur": "kullanici", "metin": metin})
        for fn in list(self._onisleyiciler):
            try:
                sonuc = fn(oturum, metin)
            except Exception as e:
                print(f"[oturum] gonder_onisle hatası: {type(e).__name__}", file=sys.stderr)
                continue
            if isinstance(sonuc, dict):
                return sonuc
        with self._kilit:
            meta = self._meta_oku(oturum)
            if not meta.get("baslik"):
                ilk = metin.strip().splitlines()[0] if metin.strip() else ""
                meta["baslik"] = _sir_gizle(ilk)[:60]
                self._meta_yaz(meta)
            if meta["durum"] == "calisiyor":
                o.kuyruk.append(metin)
                return {"durum": "sirada"}
        if not self._tur_baslat(o, metin):
            raise HataYanit("oturum_kapali", f"Oturum açık değil: {oturum}")
        return {"durum": "gonderildi"}

    def _tur_baslat(self, o: _Oturum, metin: str) -> bool:
        """False: oturum kapatılmış, tur başlatılmadı (sıradaki tur kapat'tan sonra durumu ezmesin)."""
        with self._kilit:
            if o.kapali or self._acik.get(o.kimlik) is not o:
                return False
            meta = self._meta_oku(o.kimlik)
            if o.is_.get("tur") == "kod" and not meta.get("ust"):
                anlikler = meta.setdefault("anlikler", [])
                ilk = anlikler[0].get("anlik") if anlikler and isinstance(anlikler[0], dict) else None
                # Gitsiz (kopya) anlık oturum boyu tektir: dosyalar ilk dokunuşta kopyalanır, ilk hâl korunur.
                if not (isinstance(ilk, dict) and ilk.get("tur") == "kopya"):
                    try:
                        anlikler.append({"zaman": _simdi(), "anlik": anlik_mod.al(o.is_["klasor"],
                                                                         izlenmeyen_kopya=not anlikler)})
                    except Exception:
                        pass
            meta["durum"] = "calisiyor"
            self._meta_yaz(meta)
        for fn in list(self._tur_metinleri):
            try:
                yeni = fn(o.kimlik, metin)
            except Exception as e:
                print(f"[oturum] tur_metni_isle hatası: {type(e).__name__}", file=sys.stderr)
                continue
            if isinstance(yeni, str) and yeni:
                metin = yeni
        s = o.surucu
        try:
            if s is None:
                raise SurucuHatasi("protokol", "Oturum kapandı")
            s.gonder(metin)
        except SurucuHatasi as e:
            # _olay üzerinden: _tur_bitti çalışır, durum "calisiyor"da takılı kalmaz.
            self._olay(o.kimlik, olaylar.hata(e.mesaj, e.hata_turu))
            self._olay(o.kimlik, olaylar.tur_bitti("hata", hata_turu=e.hata_turu, mesaj=e.mesaj))
            if s is not None and not self._canli(s):
                self._olu_surucuyu_birak(o)
        return True

    def durdur(self, oturum: str) -> None:
        self._al(oturum).surucu.durdur()

    def mod(self, oturum: str, mod: str) -> None:
        if mod not in MODLAR:
            raise HataYanit("gecersiz_mod", f"Geçersiz mod: {mod}")
        o = self._al(oturum)
        o.surucu.mod_degistir(mod)
        self._meta_guncelle(oturum, mod=mod)

    def model(self, oturum: str, model: str, neden: str = "kullanici", alt_model: str | None = None) -> None:
        """Model (sağlayıcı) geçişi. `alt_model`: OpenCode içindeki model; aynı sağlayıcıda yalnız alt model
        değişiyorsa oturum kapanmaz, sürücü sonraki tur için modeli değiştirir."""
        if model not in MODELLER:
            raise HataYanit("gecersiz_model", f"Geçersiz model: {model}")
        alt_model = _alt_model_dogrula(model, alt_model)
        o = self._al(oturum)
        meta = self._meta_oku(oturum)
        if model == meta.get("model") and alt_model and callable(getattr(o.surucu, "alt_model_sec", None)):
            try:
                o.surucu.alt_model_sec(alt_model)
            except SurucuHatasi as e:
                raise HataYanit("gecersiz_model", e.mesaj) from None
            self._meta_guncelle(oturum, alt_model=alt_model)
            return
        mesajlar = []
        for e in self.olaylar(oturum):
            if e.get("tur") == "kullanici":
                mesajlar.append(f"Kullanıcı: {e.get('metin', '')}")
            elif e.get("tur") == "metin" and e.get("asama") == "yanit":
                mesajlar.append(f"Yanıt: {e.get('metin', '')}")
        ozet = (f"--- ÖNCEKİ KONUŞMA ---\nönceki model: {meta['model']}\n"
                + "\n".join(mesajlar[-OZET_MESAJ_SAYISI:]) + "\n")
        ozet, ek_olay = self._gecis_kancalarina(oturum, meta, model, neden, alt_model, ozet)
        with self._kilit:
            if o.kapali or self._acik.get(oturum) is not o or not o.hazir.is_set():
                raise HataYanit("oturum_kapali", f"Oturum açık değil: {oturum}")
            # Başlatma sürerken eşzamanlı ac/gonder bekler: aynı oturum için ikinci sürücü açılmaz.
            o.hazir.clear()
            eski, o.surucu = o.surucu, None
        try:
            self._model_gec(o, oturum, model, meta, ozet, eski, neden, alt_model, ek_olay)
        finally:
            o.hazir.set()

    def _gecis_kancalarina(self, oturum: str, meta: dict, model: str, neden: str, alt_model, ozet: str) -> tuple:
        """Model geçişi kancaları (ör. ek_devir): yeni modelin ön sözünü ve model_gecisi olayına ek alanları verir.
        Kanca hata verirse varsayılan (son mesajlar) özet kullanılır."""
        ek_olay: dict = {}
        for fn in list(self._gecis_kancalari):
            try:
                r = fn(oturum, dict(meta), model, neden, alt_model)
            except Exception as e:
                print(f"[oturum] model geçişi kancası hatası: {type(e).__name__}", file=sys.stderr)
                continue
            if isinstance(r, dict):
                if isinstance(r.get("onsoz"), str) and r["onsoz"].strip():
                    ozet = r["onsoz"]
                if isinstance(r.get("olay"), dict):
                    ek_olay.update(r["olay"])
        return ozet, ek_olay

    def _model_gec(self, o: _Oturum, oturum: str, model: str, meta: dict, ozet: str, eski, neden: str,
                   alt_model: str | None = None, ek_olay: dict | None = None) -> None:
        try:
            eski.kapat()
        except Exception:
            pass
        with self._kilit:
            o.kuyruk.clear()
            o.bekleyen.clear()
            o.boyu_izinli.clear()  # izinler önceki modele verildi
            onceki = meta["model"]
            meta.update(model=model, model_oturumu=None, durum="bos", alt_model=alt_model)
            self._meta_yaz(meta)
        self._kaydet(oturum, {**(ek_olay or {}), **olaylar.model_gecisi(onceki, model, neden)})
        if not self._surucu_baslat(o, model, meta["mod"], None, ozet):
            self._acik_birak(o)

    def onay(self, oturum: str, onay: str, karar: str) -> dict:
        o = self._al(oturum)
        with self._kilit:
            if onay not in o.bekleyen:
                return {"durum": "zaten_cevaplandi"}
            anahtar = o.bekleyen.pop(onay)
            if karar == "oturum_boyu" and anahtar is not None:
                o.boyu_izinli.add(anahtar)
        o.surucu.onay_cevapla(onay, karar)
        self._kaydet(oturum, {"tur": "onay_cevap", "kimlik": onay, "karar": karar}, yayinla=False)
        return {"durum": "gonderildi"}

    def olaylar(self, oturum: str) -> list:
        yol = self._yol(oturum) / "olaylar.jsonl"
        self._meta_oku(oturum)
        try:
            satirlar = yol.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        sonuc = []
        for s in satirlar:
            try:
                sonuc.append(json.loads(s))
            except ValueError:
                pass
        return sonuc

    def liste(self, is_: str) -> list:
        sonuc = []
        if self.dizin.is_dir():
            for d in self.dizin.iterdir():
                try:
                    m = json.loads((d / "meta.json").read_text(encoding="utf-8", errors="replace"))
                except (OSError, ValueError):
                    continue
                if m.get("is") == is_ and not m.get("ust"):
                    sonuc.append(m)
        return sorted(sonuc, key=lambda m: m.get("olusturma", 0), reverse=True)

    def alt_oturumlar(self, ust: str) -> list:
        sonuc = []
        if self.dizin.is_dir():
            for d in self.dizin.iterdir():
                try:
                    m = json.loads((d / "meta.json").read_text(encoding="utf-8", errors="replace"))
                except (OSError, ValueError):
                    continue
                if isinstance(m, dict) and m.get("ust") == ust:
                    sonuc.append(m)
        return sorted(sonuc, key=lambda m: m.get("olusturma", 0))

    def meta(self, oturum: str) -> dict:
        return self._meta_oku(oturum)

    def meta_guncelle(self, oturum: str, **alanlar) -> dict:
        return self._meta_guncelle(oturum, **alanlar)

    def kapat(self, oturum: str) -> None:
        kapananlar: list = []
        self._kapat(oturum, kapananlar)
        # Dinleyiciler üstten alta: önce ana oturum (alt ajan kaydı "ana oturum kapatıldı" olur), sonra alt oturumlar.
        for k in reversed(kapananlar):
            for fn in list(self._kapat_dinleyiciler):
                try:
                    fn(k)
                except Exception as e:
                    print(f"[oturum] kapat dinleyicisi hatası: {type(e).__name__}", file=sys.stderr)

    def _kapat(self, oturum: str, kapananlar: list) -> None:
        try:
            cocuklar = [m["kimlik"] for m in self.alt_oturumlar(oturum)]
        except Exception:
            cocuklar = []
        for c in cocuklar:
            self._kapat(c, kapananlar)
        with self._kilit:
            o = self._acik.pop(oturum, None)
            if o is not None:
                o.kapali = True  # başlamakta olan sürücü ve sıradaki tur iptal
                o.kuyruk.clear()
        if o is not None and o.surucu is not None:
            try:
                o.surucu.kapat()
            except Exception:
                pass
            try:
                if self._meta_oku(oturum).get("durum") == "calisiyor":
                    self._meta_guncelle(oturum, durum="bitti")
            except HataYanit:
                pass
        kapananlar.append(oturum)

    def _kota_kaydet(self, olay: dict) -> None:
        with self._kilit:
            self._son_kota[olay.get("model")] = olay
        self.yayinla("kota.guncellendi", olay)

    def kota_oku(self) -> dict:
        """{"claude"|"codex"|"agy": son kota olayı | "bilinmiyor"}. Codex için canlı `account/rateLimits/read`:
        açık bir codex sürücüsü varsa o, yoksa kısa ömürlü (tur başlatmayan, ≤ 10 sn) bir sürücü kullanılır.
        Başarısızlıkta son bilinen değer döner; claude/agy için canlı sorgu yoktur."""
        with self._kilit:
            acik = [o.surucu for o in self._acik.values()
                    if o.model == "codex" and o.surucu is not None and callable(getattr(o.surucu, "kota_oku", None))]
        canli = False
        for s in acik:
            try:
                s.kota_oku()  # sürücü `kota` olayını _olay üzerinden yayımlar
                canli = True
                break
            except Exception:
                continue
        if not canli:
            self._gecici_codex_kotasi()
        with self._kilit:
            return {m: self._son_kota.get(m, "bilinmiyor") for m in MODELLER}

    def _gecici_codex_kotasi(self, zaman: float = 10.0) -> None:
        def olay(o: dict) -> None:
            if o.get("tur") == "kota":
                self._kota_kaydet(o)

        self.kok.mkdir(parents=True, exist_ok=True)
        try:
            s = self.fabrika("codex", cwd=str(self.kok), mod="plan", onsoz="", olay=olay, devam=None)
        except Exception:
            return

        def calis() -> None:
            try:
                s.baslat()
                s.kota_oku()
            except Exception:
                pass

        t = threading.Thread(target=calis, daemon=True)
        t.start()
        t.join(zaman)
        try:
            s.kapat()  # zaman aşımında da süreci öldürür; bekleyen istek serbest kalır
        except Exception:
            pass
        t.join(2)

    def hepsini_kapat(self) -> None:
        with self._kilit:
            kimlikler = list(self._acik)
        for k in kimlikler:
            self.kapat(k)

    # -- sürücü olayları ----------------------------------------------------
    def _olay(self, oturum: str, olay: dict) -> None:
        with self._kilit:
            o = self._acik.get(oturum)
        if o is None:
            return
        tur = olay.get("tur")
        if tur in ("arac", "onay_iste"):
            olay = self._yollari_duzelt(o, olay)
            if olay.get("ad") in ("yaz", "duzenle") and (tur == "onay_iste" or olay.get("durum") == "basladi"):
                self._yazmadan_once_kopyala(o, olay)  # onay kapısı izin vermeden önce
        if tur == "hata":
            o.hata_goruldu = True
        if tur == "metin_parca":
            self.yayinla("oturum.olay", {"oturum": oturum, "olay": olay})
            return
        if tur == "onay_iste":
            self._onay_kapisi(o, olay)
        else:
            self._kaydet(oturum, olay)
            if tur == "kota":
                self._kota_kaydet(olay)
            elif tur == "model_oturumu":
                self._meta_guncelle(oturum, model_oturumu=olay["kimlik"])
            elif tur == "tur_bitti":
                self._tur_bitti(o, olay)
        self._dinleyicilere(oturum, olay)

    def _dinleyicilere(self, oturum: str, olay: dict) -> None:
        for fn in list(self._dinleyiciler):
            try:
                fn(oturum, olay)
            except Exception as e:
                print(f"[oturum] olay dinleyici hatası: {type(e).__name__}", file=sys.stderr)

    def _is_yolu(self, o: _Oturum, yol: str) -> tuple:
        """(gösterilecek yol, iş klasörü dışında mı). İçerideyse iş klasörüne göre POSIX göreli yol; göreli
        sürücü yolları sürücünün cwd'sine göre çözülür. Dışarıdaysa mutlak kalır."""
        taban = o.cwd or o.is_["klasor"]
        mutlak = os.path.abspath(os.path.join(taban, yol))
        try:
            rel = Path(os.path.realpath(mutlak)).relative_to(os.path.realpath(o.is_["klasor"]))
        except (ValueError, OSError):
            return mutlak, True
        return (rel.as_posix() if rel.parts else "."), False

    def _yollari_duzelt(self, o: _Oturum, olay: dict) -> dict:
        """Araç/onay olaylarındaki yollar tek yerde iş klasörüne göre göreli yapılır (UI ve servis göreli bekler).
        Klasör dışı yollar mutlak kalır ve `klasor_disi`nde listelenir. `girdi`/`ayrinti`/`yollar` olduğu gibi."""
        eslesme = {}
        disari = []
        for yol in olay.get("dosyalar") or []:
            if isinstance(yol, str) and yol:
                yeni, dis = self._is_yolu(o, yol)
                eslesme[yol] = yeni
                if dis:
                    disari.append(yeni)
        if olay.get("tur") == "onay_iste":
            for yol in olay.get("yollar") or []:
                if isinstance(yol, str) and yol and yol not in eslesme:
                    eslesme[yol] = self._is_yolu(o, yol)[0]
        if not eslesme:
            return olay
        olay = dict(olay)
        if olay.get("dosyalar"):
            olay["dosyalar"] = [eslesme.get(y, y) for y in olay["dosyalar"]]
        if isinstance(olay.get("ozet"), str) and olay["ozet"] in eslesme:
            olay["ozet"] = eslesme[olay["ozet"]]
        if disari:
            olay["klasor_disi"] = disari
        return olay

    def _yazmadan_once_kopyala(self, o: _Oturum, olay: dict) -> None:
        """Gitsiz kod işinde dosyanın tur öncesi hâlini oturumun (ilk) kopya anlığına alır; Değişiklikler ve
        Geri al bunu kullanır. Git deposunda anlık zaten commit'tir: bir şey yapılmaz."""
        if o.is_.get("tur") != "kod":
            return
        try:
            anlikler = self._meta_oku(o.kimlik).get("anlikler") or []
        except HataYanit:
            return
        a = anlikler[0].get("anlik") if anlikler and isinstance(anlikler[0], dict) else None
        if not isinstance(a, dict) or a.get("tur") != "kopya":
            return
        yollar = list(olay.get("dosyalar") or [])
        if olay.get("tur") == "onay_iste":
            yollar += [self._is_yolu(o, y)[0] for y in _onay_yollari(olay)]
        for yol in dict.fromkeys(y for y in yollar if isinstance(y, str) and y):
            try:
                anlik_mod.kopyala(a, yol)
            except Exception:
                pass  # klasör dışı ya da okunamayan yol

    def _tur_bitti(self, o: _Oturum, olay: dict) -> None:
        with self._kilit:
            sonraki = None
            if olay.get("durum") == "tamam" and o.kuyruk and o.surucu is not None:
                sonraki = o.kuyruk.pop(0)
            else:
                o.kuyruk.clear()
            o.bekleyen.clear()
            if sonraki is None:
                self._meta_guncelle(o.kimlik, durum="bitti")
            # sıradaki varsa durum "calisiyor" kalır: araya giren yeni mesaj sıraya girer, sıra bozulmaz
        if sonraki is not None:
            # Bu çağrı sürücünün okuyucu iş parçacığında: gonder() yanıtı aynı okuyucudan bekleyebilir (codex
            # turn/start). Okuyucuyu kilitlememek için sıradaki tur ayrı iş parçacığında başlar.
            threading.Thread(target=self._tur_baslat, args=(o, sonraki), daemon=True).start()

    def _boyu_anahtari(self, o: _Oturum, olay: dict):
        """Oturum boyu iznin anahtarı: tam komut ya da araç + çözülmüş mutlak yollar. Model yazımı metin değil.
        Yapısal girdi yoksa None: izin önbelleğe alınmaz."""
        ad = olay.get("ad")
        if ad == "komut":
            komut = _onay_komutu(olay)
            return ("komut", komut.strip()) if komut else None
        yollar = _onay_yollari(olay)
        if not yollar:
            return None
        taban = o.cwd or o.is_["klasor"]
        return (ad, tuple(sorted(os.path.realpath(os.path.join(taban, y)) for y in yollar)))

    def _onay_kapisi(self, o: _Oturum, olay: dict) -> None:
        meta = self._meta_oku(o.kimlik)
        mod, ad = meta["mod"], olay["ad"]
        anahtar = self._boyu_anahtari(o, olay)
        karar = None
        if mod == "tam":
            karar = "izin"  # tam yetki: kullanıcı onay istemiyor; kurallar da sorulmaz
        elif mod == "plan" and (ad in YAZMA_ARACLARI or (o.model == "agy" and ad not in OKUMA_ARACLARI)):
            karar = "red"  # agy'nin plan modu salt okur değil: okuma dışı her araç reddedilir
        else:
            for kural in list(self._onay_kurallari):
                try:
                    r = kural(o.kimlik, olay)
                except Exception as e:
                    print(f"[oturum] onay kuralı hatası: {type(e).__name__}", file=sys.stderr)
                    continue
                if r in ("izin", "red"):
                    karar = r
                    break
        if karar is not None:
            pass
        elif anahtar is not None and anahtar in o.boyu_izinli:
            karar = "izin"
        elif mod == "otonom" and ad == "komut":
            komut = _onay_komutu(olay)
            izinli = o.is_.get("izinli_komutlar")
            onekler = [k for k in (izinli if isinstance(izinli, list) else []) if isinstance(k, str)]
            onekler += list(SALT_OKUR)
            if isinstance(o.is_.get("test_komutu"), str) and o.is_["test_komutu"]:
                onekler.append(o.is_["test_komutu"])
            if komut is not None and _komut_izinli(komut, onekler):
                karar = "izin"
        if karar is not None:
            self._kaydet(o.kimlik, {**olay, "onay_otomatik": karar}, yayinla=False)
            o.surucu.onay_cevapla(olay["kimlik"], karar)
            return
        with self._kilit:
            o.bekleyen[olay["kimlik"]] = anahtar
        self._kaydet(o.kimlik, olay)

    # -- eklenti kancaları ----------------------------------------------------
    def olay_ekle(self, oturum: str, olay: dict, *, kaydet: bool = True, yayinla: bool = True) -> None:
        """Eklentilerin ürettiği olay. `kaydet=False` günlüğe yazılmaz, yalnız yayınlanır. Dinleyicilere gitmez."""
        olaylar.dogrula(olay)
        if kaydet:
            self._meta_oku(oturum)
            self._kaydet(oturum, olay, yayinla=yayinla)
        elif yayinla:
            self.yayinla("oturum.olay", {"oturum": oturum, "olay": olay})

    def olay_dinle(self, fn) -> None:
        self._dinleyiciler.append(fn)

    def kapat_dinle(self, fn) -> None:
        """fn(oturum): `kapat` bittikten sonra (alt oturumlar dahil) çağrılır."""
        self._kapat_dinleyiciler.append(fn)

    def gonder_onisle(self, fn) -> None:
        self._onisleyiciler.append(fn)

    def tur_metni_isle(self, fn) -> None:
        """fn(oturum, metin) -> str | None: her tur başında (sıradakiler dahil) modele giden metin; günlük değişmez."""
        self._tur_metinleri.append(fn)

    def onay_kurali_ekle(self, fn) -> None:
        self._onay_kurallari.append(fn)

    def model_gecis_kancasi(self, fn) -> None:
        """fn(oturum, meta, yeni_model, neden, alt_model) -> {"onsoz": str, "olay": dict} | None; geçişten önce."""
        self._gecis_kancalari.append(fn)

    # -- MCP araçları ---------------------------------------------------------
    def mcp_arac_kaydet(self, ad: str, fn, tanim: dict) -> None:
        if ad in self._mcp_araclar:
            raise ValueError(f"MCP aracı zaten kayıtlı: {ad}")
        self._mcp_araclar[ad] = (fn, dict(tanim))

    def mcp_araclari(self) -> list:
        return [{"name": ad, "description": t.get("description", ""),
                 "inputSchema": t.get("inputSchema") or {"type": "object", "properties": {}}}
                for ad, (_, t) in self._mcp_araclar.items()]

    def mcp_cagri(self, oturum: str, ad: str, arg: dict) -> dict:
        kayit = self._mcp_araclar.get(ad)
        if kayit is None:
            raise HataYanit("arac_yok", f"Bilinmeyen araç: {ad}")
        try:
            return kayit[0](oturum, arg or {})
        except HataYanit:
            raise
        except Exception as e:
            raise HataYanit("arac_hatasi", isci_yonet().gizle(f"{type(e).__name__}: {e}")) from None

    # -- geçici tek turluk model çağrısı ---------------------------------------
    def gecici_tur(self, is_: dict, model: str, metin: str, *, mod: str = "plan", zaman: float = 120.0) -> str:
        """Günlüğe yazmayan, tek turluk geçici sürücü oturumu; kipli yanıt metinlerini birleştirip döner."""
        if model not in MODELLER:
            raise HataYanit("gecersiz_model", f"Geçersiz model: {model}")
        parcalar: list = []
        bitti = threading.Event()
        durum: dict = {}
        s_ref: list = []

        def olay(o: dict) -> None:
            tur = o.get("tur")
            if tur == "metin" and o.get("asama") == "yanit":
                parcalar.append(o.get("metin", ""))
            elif tur == "hata":
                durum["hata"] = o.get("mesaj")
            elif tur == "onay_iste" and s_ref:
                try:
                    s_ref[0].onay_cevapla(o["kimlik"], "red")
                except Exception:
                    pass
            elif tur == "tur_bitti":
                durum["bitti"] = o
                bitti.set()

        onsoz, _ = _baglam().onsoz_kur(is_)
        s = self.fabrika(model, cwd=is_["klasor"], mod=mod, onsoz=onsoz, olay=olay, devam=None)
        s_ref.append(s)
        try:
            try:
                s.baslat()
                s.gonder(metin)
            except SurucuHatasi as e:
                raise HataYanit("model_hatasi", isci_yonet().gizle(e.mesaj)) from None
            if not bitti.wait(zaman):
                raise HataYanit("zaman_asimi", f"Model {zaman:g} sn içinde yanıt vermedi")
            son = durum["bitti"]
            if son.get("durum") != "tamam":
                mesaj = son.get("mesaj") or durum.get("hata") or f"tur {son.get('durum')}"
                raise HataYanit("model_hatasi", isci_yonet().gizle(str(mesaj)))
            return "\n".join(p for p in parcalar if p)
        finally:
            try:
                s.kapat()
            except Exception:
                pass


def _baglam():
    from studyo import baglam
    return baglam
