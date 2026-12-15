"""Geri sarma: tur başında ve dosya değiştiren her araç adımından sonra çalışma klasörünün noktası alınır; sohbet
akışında zaman çizelgesi olarak görünür ve tek tıkla "Buraya geri dön" (`geri_sarma.don`) klasörü o hâle getirir.

- Nokta motoru `studyo.geri_sarma`dır (gölge git deposu; git ve gitsiz klasörlerde aynı, yeni/silinen dosyalar dahil).
- Adım noktası, aracın bittiği an alınır (yazma/düzenleme/komut): "tam" modda da çalışır, onay kapısı gerekmez.
  Bir adımın bitişindeki hâl, bir sonraki adımın öncesidir.
- Dönmeden önce şimdiki hâl de bir nokta olarak saklanır: geri sarma da geri alınabilir.
- Dönüşten sonraki ilk turda modele "dosyalar X noktasına geri alındı" notu gider (günlükteki mesaj değişmez).
- Yalnız kod işlerinin ana oturumlarında (alt ajan değil) çalışır; tur sürerken geri dönülemez.

Kayıt: <oturum>/noktalar.json. Akış olayları: `geri_nokta` (kimlik, etiket, cesit: tur_basi|adim|once, dosyalar) ve
`geri_sarma` (nokta, etiket, yazilan, silinen, once).
"""
import json
import sys
import threading
import time
import uuid

from studyo import geri_sarma as motor
from studyo.protokol import HataYanit
from studyo.surec import isci_yonet

ADIM_ARACLARI = ("yaz", "duzenle", "komut", "mcp", "diger")
NOKTA_SINIRI = 500       # oturum başına saklanan nokta (en eskiler düşer; gölge depodaki ağaçlar kalır)
DOSYA_ONIZLEME = 8
_NOT_ONEKI = "[Not] "


def _kimlik() -> str:
    return "n-" + uuid.uuid4().hex[:10]


def not_metni(etiket: str, zaman: float) -> str:
    saat = time.strftime("%H:%M:%S", time.localtime(zaman))
    return (_NOT_ONEKI + f"Kullanıcı çalışma klasöründeki dosyaları \"{etiket}\" noktasına ({saat}) geri aldı. "
            "O noktadan sonra yapılan dosya değişiklikleri artık yok; önceki adımlarında yaptığını sandığın "
            "değişikliklere güvenme, dosyaların şimdiki hâlini esas al.\n\n")


def kaydet(ctx) -> None:
    y = ctx.yonetici
    if y is None:
        return
    kilit = threading.RLock()

    def _dosya(oturum: str):
        return y._yol(oturum) / "noktalar.json"

    def _oku(oturum: str) -> list:
        try:
            veri = json.loads(_dosya(oturum).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return veri if isinstance(veri, list) else []

    def _yaz(oturum: str, noktalar: list) -> None:
        d = y._yol(oturum)
        d.mkdir(parents=True, exist_ok=True)
        isci_yonet()._atomik_yaz(_dosya(oturum), json.dumps(noktalar[-NOKTA_SINIRI:], ensure_ascii=False))

    def _klasor(oturum: str, meta: dict | None = None) -> str | None:
        """Geri sarma yapılabilen oturumun iş klasörü; değilse None."""
        try:
            meta = meta or y._meta_oku(oturum)
        except HataYanit:
            return None
        if meta.get("ust"):
            return None
        o = y._acik.get(oturum)
        is_ = o.is_ if o is not None else None
        if is_ is None:
            try:
                is_ = y.depo.al(meta.get("is"))
            except Exception:
                return None
        if not isinstance(is_, dict) or is_.get("tur") != "kod" or not is_.get("klasor"):
            return None
        return is_["klasor"]

    def _nokta_ekle(oturum: str, klasor: str, cesit: str, etiket: str, *, zorla: bool = False, yayinla=True):
        """Nokta alır; ağaç son noktayla aynıysa (zorla değilse) yenisi yazılmaz. Eklenen nokta ya da None."""
        try:
            agac = motor.nokta_al(ctx.kok, klasor)
        except HataYanit as e:
            print(f"[geri_sarma] nokta alınamadı: {e.mesaj}", file=sys.stderr)
            return None
        with kilit:
            noktalar = _oku(oturum)
            son = noktalar[-1] if noktalar else None
            if son is not None and son.get("agac") == agac and not zorla:
                return None
            try:
                dosyalar = motor.degisen_dosyalar(ctx.kok, klasor, son["agac"], agac) if son else []
            except HataYanit:
                dosyalar = []
            n = {"kimlik": _kimlik(), "agac": agac, "zaman": round(time.time(), 3), "cesit": cesit,
                 "etiket": etiket[:120], "dosyalar": dosyalar[:DOSYA_ONIZLEME], "dosya_sayisi": len(dosyalar)}
            noktalar.append(n)
            _yaz(oturum, noktalar)
        if yayinla:
            y._kaydet(oturum, {"tur": "geri_nokta", **{k: v for k, v in n.items() if k != "agac"}})
        return n

    # -- tur başı: nokta + (varsa) geri sarma notu
    def tur_metni(oturum: str, metin: str):
        try:
            meta = y._meta_oku(oturum)
        except HataYanit:
            return None
        klasor = _klasor(oturum, meta)
        if klasor is None:
            return None
        ilk = (metin or "").strip().splitlines()[0] if (metin or "").strip() else ""
        bos = not _oku(oturum)
        _nokta_ekle(oturum, klasor, "tur_basi", "Tur başı: " + ilk[:60], zorla=bos)
        notu = meta.get("geri_sarma_notu")
        if isinstance(notu, str) and notu:
            y._meta_guncelle(oturum, geri_sarma_notu=None)
            return notu + metin
        return None

    # -- adım sonu: dosya değiştirmiş olabilecek araç bitince
    def olay(oturum: str, o: dict) -> None:
        if o.get("tur") != "arac" or o.get("ad") not in ADIM_ARACLARI or o.get("durum") not in ("bitti", "hata"):
            return
        klasor = _klasor(oturum)
        if klasor is None:
            return
        ozet = str(o.get("ozet") or "").replace("\n", " ")
        ad = {"yaz": "Yazma", "duzenle": "Düzenleme", "komut": "Komut", "mcp": "MCP aracı"}.get(o.get("ad"), "Araç")
        _nokta_ekle(oturum, klasor, "adim", f"{ad}: {ozet[:80]}" if ozet else ad)

    def liste(p: dict) -> dict:
        oturum = p.get("oturum")
        y._meta_oku(oturum)  # yoksa oturum_yok
        destek = _klasor(oturum) is not None
        return {"destek": destek, "noktalar": [{k: v for k, v in n.items() if k != "agac"} for n in _oku(oturum)]}

    def don(p: dict) -> dict:
        oturum, kimlik = p.get("oturum"), p.get("nokta")
        meta = y._meta_oku(oturum)
        klasor = _klasor(oturum, meta)
        if klasor is None:
            raise HataYanit("desteklenmiyor", "Bu sohbette geri sarma yok (yalnız kod işlerinde)")
        if meta.get("durum") == "calisiyor":
            raise HataYanit("tur_suruyor", "Model çalışırken geri dönülemez; önce durdurun")
        with kilit:
            hedef = next((n for n in _oku(oturum) if n.get("kimlik") == kimlik), None)
            if hedef is None:
                raise HataYanit("nokta_yok", "Geri sarma noktası bulunamadı")
            once = _nokta_ekle(oturum, klasor, "once", f"Geri dönmeden önce ({hedef['etiket'][:60]})", zorla=True,
                               yayinla=False)
            sonuc = motor.geri_don(ctx.kok, klasor, hedef["agac"])
            # dönüş sonrası hâl hedefle aynı ağaçtır: sonraki nokta karşılaştırması buna göre yapılsın
            noktalar = _oku(oturum)
            noktalar.append({**hedef, "kimlik": _kimlik(), "zaman": round(time.time(), 3), "cesit": "donus",
                             "etiket": "Geri dönüldü: " + hedef["etiket"][:80], "dosyalar": [], "dosya_sayisi": 0,
                             "gizli": True})
            _yaz(oturum, noktalar)
        zaman = time.time()
        y._meta_guncelle(oturum, geri_sarma_notu=not_metni(hedef["etiket"], hedef.get("zaman") or zaman))
        olay_ = {"tur": "geri_sarma", "kimlik": "gs-" + uuid.uuid4().hex[:10], "nokta": kimlik,
                 "etiket": hedef["etiket"], "nokta_zaman": hedef.get("zaman"),
                 "yazilan": len(sonuc["yazilan"]), "silinen": len(sonuc["silinen"]),
                 "dosyalar": (sonuc["yazilan"] + sonuc["silinen"])[:DOSYA_ONIZLEME],
                 "once": once["kimlik"] if once else None}
        y._kaydet(oturum, olay_)
        return {"durum": "tamam", **{k: v for k, v in olay_.items() if k != "tur"}}

    y.tur_metni_isle(tur_metni)
    y.olay_dinle(olay)
    ctx.yontem("geri_sarma.liste", liste)
    ctx.yontem("geri_sarma.don", don, arka_plan=True)
