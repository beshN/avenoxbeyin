"""Kota dolunca / hata olunca yedek model önerisi ve kullanıcı onaylı geçiş (Faz 2, Görev 7).

Akış: ana oturumda `tur_bitti(durum="hata")` gelince bir `yedek_oneri` olayı yazılır (yedek model + adaylar +
son kullanıcı isteği). Model kendiliğinden DEĞİŞMEZ (Otonom dahil); yalnız "tam" modda yedek önerisi kendiliğinden kabul edilir. Kullanıcı `yedek.karar` ile cevap verir:
`kabul` / `baska` modeli değiştirir (Faz 1 özet aktarımıyla) ve son isteği tam bir kez yeniden gönderir,
`bekle` yalnız kartı kapatır. Öneri durumu günlüktedir (yeniden başlatmaya dayanıklı); eşzamanlı çift tıklama
bir kilit ve "işleniyor" kümesiyle tek geçişe indirilir.
"""
import sys
import threading
import time
from datetime import datetime

from studyo import olaylar
from studyo.protokol import HataYanit
from studyo.surucu import MODELLER, hata_siniflandir

KARARLAR = ("kabul", "bekle", "baska")
DOLU_SURE = 3600.0   # kota hatası alındı ama sıfırlanma bilinmiyor: model bu kadar süre dolu sayılır


class _Durum:
    def __init__(self):
        self.kilit = threading.Lock()
        self.dolu: dict = {}           # model -> dolu sayılma bitişi (epoch sn); kota penceresi bilinmediğinde
        self.isleniyor: set = set()    # cevabı işlenmekte olan ya da işlenmiş öneri kimlikleri
        self.sustur: set = set()       # yedek.karar'ın kendi açma denemesi süren oturumlar: yeni öneri üretilmez


def _durum(ctx) -> _Durum:
    d = getattr(ctx, "_yedek_durum", None)
    if d is None:
        d = _Durum()
        ctx._yedek_durum = d
    return d


def _sn(deger):
    """Epoch saniye / milisaniye ya da ISO metni -> epoch saniye (float) | None."""
    if isinstance(deger, bool) or deger is None:
        return None
    if isinstance(deger, (int, float)):
        return float(deger) / 1000.0 if deger > 1e12 else float(deger)
    if isinstance(deger, str):
        s = deger.strip()
        try:
            return _sn(float(s))
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _dolu_pencereler(ctx, model: str, simdi: float) -> list:
    """Kotası %100+ dolu ve sıfırlanması gelecekte olan pencerelerin sıfırlanma zamanları."""
    try:
        k = ctx.kota.hepsi().get(model)
    except Exception:
        return []
    sonuc = []
    for ad in ("bes_saat", "haftalik"):
        p = (k or {}).get(ad)
        if not isinstance(p, dict):
            continue
        kullanilan, sifirla = p.get("kullanilan"), _sn(p.get("sifirlanma"))
        if isinstance(kullanilan, (int, float)) and kullanilan >= 100 and sifirla is not None and sifirla > simdi:
            sonuc.append(sifirla)
    return sonuc


def dolu_modeller(ctx) -> dict:
    """{model: dolu sayılma bitişi}: kotası dolu pencereler + bu modülün işaretledikleri (süresi geçenler atılır)."""
    simdi = time.time()
    d = _durum(ctx)
    sonuc = {}
    with d.kilit:
        for m, bitis in list(d.dolu.items()):
            if bitis > simdi:
                sonuc[m] = bitis
            else:
                del d.dolu[m]
    for m in MODELLER:
        pencereler = _dolu_pencereler(ctx, m, simdi)
        if pencereler:
            sonuc[m] = max(sonuc.get(m, 0.0), max(pencereler))
    return sonuc


def _adaylar(ctx, izinli: list, basarisiz: str, hata_turu: str | None = None) -> list:
    """İzinli model sırasında, başarısız model dışında; kurulu, girişi reddedilmemiş ve kotası dolu olmayanlar.
    Claude/Codex kotası dolunca OpenCode (Kimi K3.1 Pro ile) izinliyse ilk adaydır."""
    try:
        ortam = (ctx.ortam_oku() or {}).get("modeller") or {}
    except Exception:
        ortam = {}
    dolu = dolu_modeller(ctx)
    sonuc = []
    for m in izinli:
        bilgi = ortam.get(m)
        if m == basarisiz or m in sonuc or not isinstance(bilgi, dict):
            continue
        if bilgi.get("kurulu") is not True or bilgi.get("giris") is False or m in dolu:
            continue
        sonuc.append(m)
    if hata_turu == "kota" and basarisiz in ("claude", "codex") and "opencode" in sonuc:
        sonuc.remove("opencode")
        sonuc.insert(0, "opencode")
    return sonuc


def yedek_alt_model(onceki: str | None, yeni: str) -> str | None:
    """Yedek olarak OpenCode'a geçilirken kullanılacak OpenCode modeli (Claude/Codex yerine: Kimi K3.1 Pro)."""
    if yeni != "opencode" or onceki not in ("claude", "codex"):
        return None
    from studyo import opencode as oc
    return oc.YEDEK_MODEL


def _son_istek(yonetici, oturum: str) -> str:
    for e in reversed(yonetici.olaylar(oturum)):
        if e.get("tur") == "kullanici" and isinstance(e.get("metin"), str):
            return e["metin"]
    return ""


def _oneri_uret(ctx, oturum: str, olay: dict) -> None:
    yonetici = ctx.yonetici
    meta = yonetici.meta(oturum)
    if meta.get("ust"):
        return  # alt ajan hatası ana oturumun işidir; yedek önerisi yalnız ana oturumda
    model = meta.get("model")
    hata_turu = olay.get("hata_turu") or hata_siniflandir(olay.get("mesaj"))
    if hata_turu not in olaylar.HATA_TURLERI:
        hata_turu = "diger"
    izinli = [m for m in (ctx.depo.al(meta["is"]).get("izinli_modeller") or []) if isinstance(m, str)]
    sifirlanma = None
    if hata_turu == "kota":
        pencereler = _dolu_pencereler(ctx, model, time.time())
        if pencereler:
            sifirlanma = max(pencereler)
        else:
            d = _durum(ctx)
            with d.kilit:
                d.dolu[model] = time.time() + DOLU_SURE
    adaylar = _adaylar(ctx, izinli, model, hata_turu)
    ev = olaylar.yedek_oneri("y-" + _kimlik(), model, hata_turu, adaylar[0] if adaylar else None, adaylar,
                             sifirlanma=sifirlanma, son_istek=_son_istek(yonetici, oturum))
    yonetici.olay_ekle(oturum, ev)
    return ev


def _kimlik() -> str:
    import uuid
    return uuid.uuid4().hex[:10]


def _oneri_kayitlari(yonetici, oturum: str, kimlik: str) -> list:
    return [e for e in yonetici.olaylar(oturum) if e.get("tur") == "yedek_oneri" and e.get("kimlik") == kimlik]


def _cevap_olayi(ilk: dict, durum: str, yedek) -> dict:
    return olaylar.yedek_oneri(ilk["kimlik"], ilk["model"], ilk["hata_turu"], yedek, ilk.get("adaylar") or [],
                               sifirlanma=ilk.get("sifirlanma"), son_istek=ilk.get("son_istek") or "", durum=durum)


def kaydet(ctx) -> None:
    yonetici = ctx.yonetici
    if yonetici is None:
        return
    d = _durum(ctx)

    def dinle(oturum: str, olay: dict) -> None:
        if olay.get("tur") != "tur_bitti" or olay.get("durum") != "hata":
            return
        with d.kilit:
            if oturum in d.sustur:  # karar eski modeli yeniden açmayı deniyor; başarısızlığı ikinci kart olmasın
                return

        def calis() -> None:
            try:
                ev = _oneri_uret(ctx, oturum, olay)
                # Tam yetki: kullanıcıya sormadan yedek modele geç ve son isteği orada sürdür
                if ev and ev.get("yedek") and yonetici.meta(oturum).get("mod") == "tam":
                    karar({"oturum": oturum, "oneri": ev["kimlik"], "karar": "kabul"})
            except HataYanit:
                pass  # oturum kapandı / silindi
            except Exception as e:
                print(f"[ek_yedek] öneri üretilemedi: {type(e).__name__}", file=sys.stderr)

        # ortam okuması (CLI sorguları) yavaş olabilir: sürücünün okuyucu iş parçacığını bekletme
        threading.Thread(target=calis, daemon=True, name="yedek-oneri").start()

    yonetici.olay_dinle(dinle)

    def karar(p: dict) -> dict:
        eksik = [a for a in ("oturum", "oneri", "karar") if a not in p]
        if eksik:
            raise HataYanit("eksik_param", "Eksik parametre: " + ", ".join(eksik))
        oturum, oneri, secim = p["oturum"], p["oneri"], p["karar"]
        if secim not in KARARLAR:
            raise HataYanit("gecersiz_karar", f"Geçersiz karar: {secim!r}")
        if not isinstance(oneri, str):
            raise HataYanit("oneri_yok", "Öneri bulunamadı")
        with d.kilit:
            if oneri in d.isleniyor:
                return {"durum": "zaten_cevaplandi"}
            kayitlar = _oneri_kayitlari(yonetici, oturum, oneri)
            if not kayitlar:
                raise HataYanit("oneri_yok", "Öneri bulunamadı")
            ilk, son = kayitlar[0], kayitlar[-1]
            if son.get("durum") != "bekliyor":
                return {"durum": "zaten_cevaplandi"}
            if secim == "bekle":
                d.isleniyor.add(oneri)
            else:
                if yonetici.meta(oturum).get("model") != ilk.get("model"):
                    return {"durum": "zaten_cevaplandi"}  # model bu arada değişti: öneri bayat
                adaylar = ilk.get("adaylar") or []
                yeni = ilk.get("yedek") if secim == "kabul" else p.get("model")
                if secim == "kabul" and not yeni:
                    raise HataYanit("yedek_yok", "Yedek model yok")
                if yeni not in adaylar:
                    raise HataYanit("gecersiz_model", "Model önerilen adaylar arasında değil")
                d.isleniyor.add(oneri)
        try:
            if secim == "bekle":
                yonetici.olay_ekle(oturum, _cevap_olayi(ilk, "bekle", ilk.get("yedek")))
                return {"durum": "tamam"}
            alt = {"alt_model": a} if (a := yedek_alt_model(ilk.get("model"), yeni)) else {}
            # Geçiş sırasında (eski modeli yeniden açma, yeni modeli başlatma) oluşan başlatma hataları yeni bir öneri
            # kartı doğurmaz: sonuç bu çağrının yanıtıdır ("gonderildi": false) ve hata günlükte görünür.
            with d.kilit:
                d.sustur.add(oturum)
            try:
                try:
                    yonetici.model(oturum, yeni, "yedek", **alt)
                except HataYanit as e:
                    if e.kod != "oturum_kapali":
                        raise
                    meta = yonetici.meta(oturum)  # servis yeniden başlamış olabilir: eski modelle aç, sonra geç
                    yonetici.ac(meta["is"], meta["model"], oturum=oturum)
                    try:
                        yonetici.model(oturum, yeni, "yedek", **alt)
                    except HataYanit as e2:
                        if e2.kod != "oturum_kapali":
                            raise
                        # Eski model hiç başlamıyor (CLI yok/bozuk): oturumu doğrudan yedek modelle aç.
                        yonetici.ac(meta["is"], yeni, oturum=oturum, **alt)
                        yonetici.olay_ekle(oturum, olaylar.model_gecisi(meta["model"], yeni, "yedek"))
            finally:
                with d.kilit:
                    d.sustur.discard(oturum)
            yonetici.olay_ekle(oturum, _cevap_olayi(ilk, "kabul", yeni))
            istek = ilk.get("son_istek") or ""
            if istek.strip():
                try:
                    yonetici.gonder(oturum, istek)
                except HataYanit:
                    return {"durum": "tamam", "gonderildi": False}  # yeni model açılamadı: günlükte hata var
            return {"durum": "tamam"}
        except BaseException:
            with d.kilit:
                d.isleniyor.discard(oneri)
            raise

    ctx.yontem("yedek.karar", karar, arka_plan=True)
