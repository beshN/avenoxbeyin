"""Stüdyo oturum yöneticisi: sürücü yaşam döngüsü, olay günlüğü, kuyruk, onay kapısı, yarıda/devam.

Kayıt: <KOK>/studyo/oturumlar/<oturum>/{meta.json, olaylar.jsonl}
"""
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from studyo import anlik as anlik_mod
from studyo import olaylar
from studyo.isler import IsDeposu
from studyo.protokol import HataYanit
from studyo.surec import isci_yonet
from studyo.surucu import MODLAR, MODELLER, SurucuHatasi, surucu_olustur

YAZMA_ARACLARI = ("yaz", "duzenle", "komut")
SALT_OKUR = ("ls", "cat", "pwd", "git status", "git diff", "git log", "grep", "rg", "find")
YASAK_KARAKTER = set(";&|`$<>\n\r")
OZET_MESAJ_SAYISI = 20


def _simdi() -> float:
    return round(time.time(), 3)


def _gizle_hepsi(deger):
    gizle = isci_yonet().gizle
    if isinstance(deger, str):
        return gizle(deger)
    if isinstance(deger, list):
        return [_gizle_hepsi(d) for d in deger]
    if isinstance(deger, dict):
        return {k: _gizle_hepsi(v) for k, v in deger.items()}
    return deger


def _komut_izinli(komut: str, onekler: list) -> bool:
    komut = (komut or "").strip()
    if not komut or any(c in YASAK_KARAKTER for c in komut):
        return False
    for onek in onekler:
        onek = (onek or "").strip()
        if not onek:
            continue
        if komut == onek or komut.startswith(onek + " "):
            return True
    return False


class _Oturum:
    def __init__(self, kimlik: str, is_: dict):
        self.kimlik = kimlik
        self.is_ = is_
        self.surucu = None
        self.kuyruk: list = []
        self.bekleyen: dict = {}      # onay kimliği -> (ad, ozet)
        self.boyu_izinli: set = set()
        self.hata_goruldu = False
        self.model = None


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
        if o is None or o.surucu is None:
            raise HataYanit("oturum_kapali", f"Oturum açık değil: {oturum}")
        return o

    def _surucu_baslat(self, o: _Oturum, model: str, mod: str, devam, ek_onsoz="") -> bool:
        onsoz, _ = _baglam().onsoz_kur(o.is_)
        if ek_onsoz:
            onsoz = onsoz + "\n" + ek_onsoz
        o.hata_goruldu = False
        o.model = model
        s = self.fabrika(model, cwd=o.is_["klasor"], mod=mod, onsoz=onsoz,
                         olay=lambda olay, k=o.kimlik: self._olay(k, olay), devam=devam)
        try:
            s.baslat()
        except SurucuHatasi as e:
            if not o.hata_goruldu:
                self._kaydet(o.kimlik, olaylar.hata(e.mesaj, e.hata_turu))
            self._kaydet(o.kimlik, olaylar.tur_bitti("hata", hata_turu=e.hata_turu, mesaj=e.mesaj))
            try:
                s.kapat()
            except Exception:
                pass
            return False
        o.surucu = s
        return True

    # -- genel yöntemler ----------------------------------------------------
    def ac(self, is_: str, model: str, mod: str = "onayli", oturum: str | None = None) -> dict:
        if model not in MODELLER:
            raise HataYanit("gecersiz_model", f"Geçersiz model: {model}")
        if mod not in MODLAR:
            raise HataYanit("gecersiz_mod", f"Geçersiz mod: {mod}")
        is_kaydi = self.depo.al(is_)
        with self._kilit:
            if oturum:
                meta = self._meta_oku(oturum)
                mevcut = self._acik.get(oturum)
                if mevcut is not None and mevcut.surucu is not None:
                    return meta
                devam = meta.get("model_oturumu") if meta.get("model") == model else None
                meta.update(model=model, mod=mod)
                if meta.get("durum") == "yarida":
                    meta["durum"] = "bos"
            else:
                meta = {"kimlik": "o-" + uuid.uuid4().hex[:10], "is": is_, "model": model, "mod": mod,
                        "baslik": "", "olusturma": _simdi(), "model_oturumu": None, "durum": "bos",
                        "anlikler": []}
                devam = None
            self._meta_yaz(meta)
            o = _Oturum(meta["kimlik"], is_kaydi)
            self._acik[o.kimlik] = o
        if not self._surucu_baslat(o, model, mod, devam):
            with self._kilit:
                self._acik.pop(o.kimlik, None)
            return self._meta_oku(o.kimlik)
        return self._meta_oku(o.kimlik)

    def gonder(self, oturum: str, metin: str) -> dict:
        o = self._al(oturum)
        self._kaydet(oturum, {"tur": "kullanici", "metin": metin})
        with self._kilit:
            meta = self._meta_oku(oturum)
            if not meta.get("baslik"):
                meta["baslik"] = metin.strip().splitlines()[0][:60] if metin.strip() else ""
                self._meta_yaz(meta)
            if meta["durum"] == "calisiyor":
                o.kuyruk.append(metin)
                return {"durum": "sirada"}
        self._tur_baslat(o, metin)
        return {"durum": "gonderildi"}

    def _tur_baslat(self, o: _Oturum, metin: str) -> None:
        with self._kilit:
            meta = self._meta_oku(o.kimlik)
            if o.is_.get("tur") == "kod":
                try:
                    meta.setdefault("anlikler", []).append(
                        {"zaman": _simdi(), "anlik": anlik_mod.al(o.is_["klasor"])})
                except Exception:
                    pass
            meta["durum"] = "calisiyor"
            self._meta_yaz(meta)
        try:
            o.surucu.gonder(metin)
        except SurucuHatasi as e:
            self._kaydet(o.kimlik, olaylar.hata(e.mesaj, e.hata_turu))
            self._kaydet(o.kimlik, olaylar.tur_bitti("hata", hata_turu=e.hata_turu, mesaj=e.mesaj))

    def durdur(self, oturum: str) -> None:
        self._al(oturum).surucu.durdur()

    def mod(self, oturum: str, mod: str) -> None:
        if mod not in MODLAR:
            raise HataYanit("gecersiz_mod", f"Geçersiz mod: {mod}")
        o = self._al(oturum)
        o.surucu.mod_degistir(mod)
        self._meta_guncelle(oturum, mod=mod)

    def model(self, oturum: str, model: str) -> None:
        if model not in MODELLER:
            raise HataYanit("gecersiz_model", f"Geçersiz model: {model}")
        o = self._al(oturum)
        meta = self._meta_oku(oturum)
        mesajlar = []
        for e in self.olaylar(oturum):
            if e.get("tur") == "kullanici":
                mesajlar.append(f"Kullanıcı: {e.get('metin', '')}")
            elif e.get("tur") == "metin" and e.get("asama") == "yanit":
                mesajlar.append(f"Yanıt: {e.get('metin', '')}")
        ozet = (f"--- ÖNCEKİ KONUŞMA ---\nönceki model: {meta['model']}\n"
                + "\n".join(mesajlar[-OZET_MESAJ_SAYISI:]) + "\n")
        eski = o.surucu
        o.surucu = None
        try:
            eski.kapat()
        except Exception:
            pass
        with self._kilit:
            o.kuyruk.clear()
            o.bekleyen.clear()
            meta.update(model=model, model_oturumu=None, durum="bos")
            self._meta_yaz(meta)
        if not self._surucu_baslat(o, model, meta["mod"], None, ozet):
            with self._kilit:
                self._acik.pop(oturum, None)

    def onay(self, oturum: str, onay: str, karar: str) -> dict:
        o = self._al(oturum)
        with self._kilit:
            bilgi = o.bekleyen.pop(onay, None)
            if bilgi is None:
                return {"durum": "zaten_cevaplandi"}
            if karar == "oturum_boyu":
                o.boyu_izinli.add(bilgi)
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
                if m.get("is") == is_:
                    sonuc.append(m)
        return sorted(sonuc, key=lambda m: m.get("olusturma", 0), reverse=True)

    def kapat(self, oturum: str) -> None:
        with self._kilit:
            o = self._acik.pop(oturum, None)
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
        if tur == "hata":
            o.hata_goruldu = True
        if tur == "metin_parca":
            self.yayinla("oturum.olay", {"oturum": oturum, "olay": olay})
            return
        if tur == "onay_iste":
            self._onay_kapisi(o, olay)
            return
        self._kaydet(oturum, olay)
        if tur == "kota":
            self._kota_kaydet(olay)
        elif tur == "model_oturumu":
            self._meta_guncelle(oturum, model_oturumu=olay["kimlik"])
        elif tur == "tur_bitti":
            self._tur_bitti(o, olay)

    def _tur_bitti(self, o: _Oturum, olay: dict) -> None:
        with self._kilit:
            sonraki = None
            if olay.get("durum") == "tamam" and o.kuyruk:
                sonraki = o.kuyruk.pop(0)
            else:
                o.kuyruk.clear()
            o.bekleyen.clear()
            self._meta_guncelle(o.kimlik, durum="bitti")
        if sonraki is not None and o.surucu is not None:
            self._tur_baslat(o, sonraki)

    def _onay_kapisi(self, o: _Oturum, olay: dict) -> None:
        meta = self._meta_oku(o.kimlik)
        mod, ad, ozet = meta["mod"], olay["ad"], olay["ozet"]
        karar = None
        if mod == "plan" and ad in YAZMA_ARACLARI:
            karar = "red"
        elif (ad, ozet) in o.boyu_izinli:
            karar = "izin"
        elif mod == "otonom" and ad == "komut":
            ayrinti = olay.get("ayrinti")
            komut = ayrinti.get("command") if isinstance(ayrinti, dict) and ayrinti.get("command") else ozet
            onekler = list(o.is_.get("izinli_komutlar") or []) + list(SALT_OKUR)
            if o.is_.get("test_komutu"):
                onekler.append(o.is_["test_komutu"])
            if _komut_izinli(str(komut), onekler):
                karar = "izin"
        if karar is not None:
            self._kaydet(o.kimlik, {**olay, "onay_otomatik": karar}, yayinla=False)
            o.surucu.onay_cevapla(olay["kimlik"], karar)
            return
        with self._kilit:
            o.bekleyen[olay["kimlik"]] = (ad, ozet)
        self._kaydet(o.kimlik, olay)


def _baglam():
    from studyo import baglam
    return baglam
