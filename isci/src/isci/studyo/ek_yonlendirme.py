"""Tur içi yönlendirme: çalışan tura, turu durdurmadan kullanıcı mesajı eklemek (`oturum.yonlendir`).

Sürücü yeteneği (`Surucu.YONLENDIRME`):
- "yerel": CLI çalışan tura mesaj ekleyebilir. Claude: stream-json girdisine `priority: "next"` kullanıcı mesajı;
  Codex: app-server `turn/steer` (expectedTurnId ile). Tur kesilmez.
- "kes_gonder": ACP (agy, OpenCode) çalışan tura mesaj eklemeyi desteklemez. Tur `session/cancel` ile durdurulur,
  durunca aynı model oturumuna "[Yönlendirme] ..." mesajı hemen gönderilir: model aynı bağlamla işe devam eder.
  Bu arada gelen normal mesajlar kaybolmaz: yönlendirmeli turun ardından sırayla işlenir.

Günlükte yönlendirme, `{"tur": "kullanici", "metin", "yonlendirme": True, "yontem"}` olarak görünür.
Tur sürmüyorsa yönlendirme sıradan bir mesaj olarak gönderilir.
"""
import sys
import threading

from studyo.protokol import HataYanit
from studyo.surucu import SurucuHatasi

ONEK = "[Yönlendirme] "
KES_GONDER_ZAMAN_ASIMI = 20.0  # sn: durdurma sonrası tur sonu gelmezse yönlendirme yine de gönderilir


def yerel_metin(metin: str) -> str:
    return (ONEK + "Kullanıcı sen çalışırken araya girdi. İşi durdurma; şu yönlendirmeyi hesaba katarak "
            "sürdür:\n\n" + metin)


def kes_gonder_metni(metin: str) -> str:
    return (ONEK + "Kullanıcı sen çalışırken araya girdi; yönlendirmeyi iletebilmek için az önceki adımın "
            "kesildi. Yarım kalan işe kaldığın yerden devam et (dosyaların şimdiki hâlini esas al) ve şu "
            "yönlendirmeyi hesaba kat:\n\n" + metin)


class _Bekleyen:
    """kes_gonder sürerken oturumun durumu: gönderilecek yönlendirmeler ve araya giren normal mesajlar."""

    def __init__(self):
        self.yonlendirmeler: list = []
        self.kuyruk: list = []
        self.zamanlayici = None
        self.basladi = False   # yönlendirmeli tur başlatılıyor: sonraki mesajlar normal sıraya


class _Durum:
    def __init__(self):
        self.kilit = threading.Lock()
        self.bekleyen: dict = {}   # oturum -> _Bekleyen


def kaydet(ctx) -> None:
    y = ctx.yonetici
    if y is None:
        return
    d = _Durum()

    def yonlendir(p: dict) -> dict:
        oturum, metin = p.get("oturum"), p.get("metin")
        if not isinstance(oturum, str) or not oturum:
            raise HataYanit("gecersiz_istek", "oturum gerekli")
        if not isinstance(metin, str) or not metin.strip():
            raise HataYanit("gecersiz_istek", "metin gerekli")
        o = y._al(oturum)
        with d.kilit:
            b = d.bekleyen.get(oturum)
            if b is not None and not b.basladi:  # zaten durduruluyor: bu yönlendirme de aynı tura eklenir
                b.yonlendirmeler.append(metin)
                return {"durum": "yonlendiriliyor", "yontem": "kes_gonder"}
        if y._meta_oku(oturum).get("durum") != "calisiyor":
            sonuc = y.gonder(oturum, metin)  # çalışan tur yok: sıradan mesaj
            return {**(sonuc or {}), "yontem": "gonder"}
        s = o.surucu
        if getattr(s, "YONLENDIRME", "kes_gonder") == "yerel":
            try:
                if s.yonlendir(yerel_metin(metin)):
                    y._kaydet(oturum, {"tur": "kullanici", "metin": metin, "yonlendirme": True, "yontem": "yerel"})
                    return {"durum": "yonlendirildi", "yontem": "yerel"}
            except SurucuHatasi:
                pass
            # CLI kabul etmedi (tur tam o an bitti ya da steer edilemeyen bir tur): sıraya
            if y._meta_oku(oturum).get("durum") != "calisiyor":
                return {**(y.gonder(oturum, metin) or {}), "yontem": "gonder"}
        # kes_gonder: turu durdur, tur sonu gelince yönlendirmeyi hemen gönder
        with d.kilit:
            b = d.bekleyen.get(oturum)
            yeni = b is None or b.basladi
            if yeni:
                b = _Bekleyen()
                d.bekleyen[oturum] = b
            b.yonlendirmeler.append(metin)
            with y._kilit:
                b.kuyruk.extend(o.kuyruk)  # durdurma sırayı temizler: sıradakiler korunur
                o.kuyruk.clear()
            if yeni:
                b.zamanlayici = threading.Timer(KES_GONDER_ZAMAN_ASIMI, lambda: _zaman_asimi(oturum, b))
                b.zamanlayici.daemon = True
                b.zamanlayici.start()
        try:
            s.durdur()
        except Exception as e:
            print(f"[yonlendirme] durdurulamadı: {type(e).__name__}", file=sys.stderr)
        return {"durum": "yonlendiriliyor", "yontem": "kes_gonder"}

    def _zaman_asimi(oturum: str, b: _Bekleyen) -> None:
        try:
            durum = y._meta_oku(oturum).get("durum")
        except HataYanit:
            durum = None
        if durum != "calisiyor":
            _gonder(oturum, b)

    def _gonder(oturum: str, b: _Bekleyen) -> None:
        with d.kilit:
            if d.bekleyen.get(oturum) is not b or b.basladi:
                return
            b.basladi = True
            if b.zamanlayici is not None:
                b.zamanlayici.cancel()
            metinler = list(b.yonlendirmeler)
        with y._kilit:
            o = y._acik.get(oturum)
        if o is None or o.surucu is None:
            with d.kilit:
                d.bekleyen.pop(oturum, None)
            return
        for m in metinler:
            y._kaydet(oturum, {"tur": "kullanici", "metin": m, "yonlendirme": True, "yontem": "kes_gonder"})
        with d.kilit:
            with y._kilit:
                o.kuyruk[:0] = b.kuyruk  # araya girenler yönlendirmeli turdan sonra
            d.bekleyen.pop(oturum, None)
        try:
            y._tur_baslat(o, kes_gonder_metni("\n\n".join(metinler)))
        except Exception as e:
            print(f"[yonlendirme] gönderilemedi: {type(e).__name__}", file=sys.stderr)

    def tur_bitti(oturum: str, olay: dict) -> None:
        if olay.get("tur") != "tur_bitti":
            return
        with d.kilit:
            b = d.bekleyen.get(oturum)
        if b is None or b.basladi:
            return
        # okuyucu iş parçacığındayız: yeni tur ayrı iş parçacığında başlar (bkz. OturumYoneticisi._tur_bitti)
        threading.Thread(target=_gonder, args=(oturum, b), daemon=True).start()

    def onisle(oturum: str, metin: str):
        """Durdurma sürerken gelen normal mesaj, yönlendirmeli turdan sonra işlenmek üzere sıraya alınır."""
        with d.kilit:
            b = d.bekleyen.get(oturum)
            if b is None or b.basladi:
                return None
            b.kuyruk.append(metin)
        return {"durum": "sirada"}

    def kapandi(oturum: str) -> None:
        with d.kilit:
            b = d.bekleyen.pop(oturum, None)
        if b is not None and b.zamanlayici is not None:
            b.zamanlayici.cancel()

    def yetenek(p: dict) -> dict:
        """{"yontem": "yerel" | "kes_gonder"}: açık oturumun sürücüsünün yönlendirme yeteneği."""
        o = y._al(p.get("oturum"))
        return {"yontem": getattr(o.surucu, "YONLENDIRME", "kes_gonder")}

    y.olay_dinle(tur_bitti)
    y.gonder_onisle(onisle)
    y.kapat_dinle(kapandi)
    ctx.yontem("oturum.yonlendir", yonlendir)
    ctx.yontem("oturum.yonlendirme_yetenegi", yetenek)
