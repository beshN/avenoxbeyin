"""Ortak olay modeli: üç sürücünün de ürettiği olay sözlükleri için kurucular ve doğrulayıcı."""
from typing import Any

ARAC_ADLARI = ("oku", "yaz", "duzenle", "komut", "ara", "web", "mcp", "diger")
ARAC_DURUMLARI = ("basladi", "bitti", "hata")
ONAY_SECENEKLERI = ("izin", "oturum_boyu", "red")
TUR_DURUMLARI = ("tamam", "durduruldu", "hata")
HATA_TURLERI = ("kota", "giris", "kurulu_degil", "ag", "protokol", "diger")
METIN_ASAMALARI = ("yanit", "ara")
ALT_AJAN_DURUMLARI = ("basladi", "adim", "bitti", "hata", "durduruldu", "alindi", "reddedildi")
BELLEK_DURUMLARI = ("bekliyor", "eklendi", "yazildi", "reddedildi", "engellendi", "geri_alindi",
                    "geri_alinamaz")
BELLEK_TURLERI = ("karar", "kural", "bilgi")
YEDEK_DURUMLARI = ("bekliyor", "kabul", "bekle")
OZET_DURUMLARI = ("hazirlaniyor", "hazir", "kaydedildi", "hata")
DEVIR_DURUMLARI = ("hazirlaniyor", "hazir", "hata")
YARIS_DURUMLARI = ("calisiyor", "secim", "uygulaniyor", "secildi", "atildi")

# tur -> zorunlu alanlar
_ZORUNLU = {
    "metin_parca": ("metin",),
    "metin": ("metin", "asama"),
    "arac": ("kimlik", "ad", "ozet", "durum"),
    "onay_iste": ("kimlik", "ad", "ozet", "ayrinti", "secenekler"),
    "kota": ("model",),
    "model_oturumu": ("kimlik",),
    "tur_bitti": ("durum",),
    "hata": ("mesaj", "hata_turu"),
    "alt_ajan": ("kimlik", "durum", "model", "gorev"),
    "bellek_oneri": ("kimlik", "durum", "oneri_tur", "metin"),
    "yedek_oneri": ("kimlik", "model", "hata_turu", "yedek", "adaylar"),
    "ozet": ("kimlik", "durum"),
    "model_gecisi": ("onceki", "yeni"),
    "devir": ("kimlik", "durum"),
    "yaris": ("kimlik", "durum", "gorev", "yarismacilar"),
}


def _secim(deger: Any, gecerli: tuple, ad: str) -> None:
    if deger not in gecerli:
        raise ValueError(f"{ad} geçersiz: {deger!r} (olabilir: {gecerli})")


def metin_parca(metin: str) -> dict:
    return {"tur": "metin_parca", "metin": metin}


def metin(metin: str, asama: str = "yanit") -> dict:
    _secim(asama, METIN_ASAMALARI, "asama")
    return {"tur": "metin", "metin": metin, "asama": asama}


def arac(kimlik, ad, ozet, durum, girdi=None, cikti=None, dosyalar=None) -> dict:
    _secim(ad, ARAC_ADLARI, "ad")
    _secim(durum, ARAC_DURUMLARI, "durum")
    return {"tur": "arac", "kimlik": kimlik, "ad": ad, "ozet": ozet, "durum": durum,
            "girdi": girdi, "cikti": cikti, "dosyalar": list(dosyalar) if dosyalar else []}


def onay_iste(kimlik, ad, ozet, ayrinti, secenekler, *, komut=None, yollar=None) -> dict:
    """`komut` / `yollar`: sürücünün yapısal girdiden çıkardığı tam komut dizesi ve dosya yolları. Onay kapısı
    (izin listesi, oturum boyu izin) yalnız bunlara bakar; model yazımı `ozet`e asla güvenmez."""
    for s in secenekler:
        _secim(s, ONAY_SECENEKLERI, "secenek")
    olay = {"tur": "onay_iste", "kimlik": kimlik, "ad": ad, "ozet": ozet, "ayrinti": ayrinti,
            "secenekler": list(secenekler)}
    if komut is not None:
        olay["komut"] = komut
    if yollar:
        olay["yollar"] = [str(y) for y in yollar]
    return olay


def kota(model, bes_saat=None, haftalik=None) -> dict:
    return {"tur": "kota", "model": model, "bes_saat": bes_saat, "haftalik": haftalik}


def model_oturumu(kimlik) -> dict:
    return {"tur": "model_oturumu", "kimlik": kimlik}


def tur_bitti(durum, kullanim=None, hata_turu=None, mesaj=None) -> dict:
    _secim(durum, TUR_DURUMLARI, "durum")
    if hata_turu is not None:
        _secim(hata_turu, HATA_TURLERI, "hata_turu")
    return {"tur": "tur_bitti", "durum": durum, "kullanim": kullanim, "hata_turu": hata_turu, "mesaj": mesaj}


def hata(mesaj, hata_turu) -> dict:
    _secim(hata_turu, HATA_TURLERI, "hata_turu")
    return {"tur": "hata", "mesaj": mesaj, "hata_turu": hata_turu}


def alt_ajan(kimlik, durum, model, gorev, *, ajan=None, oturum=None, adim=None, baslangic=None,
             sure=None, sonuc=None, neden=None, mod=None, salt_okur=False, onay_gerekli=False,
             degisiklik=None, dogrulama=None) -> dict:
    _secim(durum, ALT_AJAN_DURUMLARI, "durum")
    olay = {"tur": "alt_ajan", "kimlik": kimlik, "durum": durum, "model": model, "gorev": gorev,
            "ajan": ajan, "oturum": oturum, "adim": adim, "baslangic": baslangic, "sure": sure,
            "sonuc": sonuc, "neden": neden, "mod": mod, "salt_okur": bool(salt_okur),
            "onay_gerekli": bool(onay_gerekli), "degisiklik": degisiklik}
    if dogrulama is not None:  # ek_dogrulama kanıtı (durum, ozet, kontroller)
        olay["dogrulama"] = dogrulama
    return olay


def bellek_oneri(kimlik, durum, oneri_tur, metin, neden="", *, kaynak=None, geri_al=None) -> dict:
    _secim(durum, BELLEK_DURUMLARI, "durum")
    _secim(oneri_tur, BELLEK_TURLERI, "oneri_tur")
    return {"tur": "bellek_oneri", "kimlik": kimlik, "durum": durum, "oneri_tur": oneri_tur,
            "metin": metin, "neden": neden, "kaynak": kaynak, "geri_al": geri_al}


def yedek_oneri(kimlik, model, hata_turu, yedek, adaylar, *, sifirlanma=None, son_istek="",
                durum="bekliyor") -> dict:
    _secim(durum, YEDEK_DURUMLARI, "durum")
    return {"tur": "yedek_oneri", "kimlik": kimlik, "model": model, "hata_turu": hata_turu,
            "yedek": yedek, "adaylar": list(adaylar), "sifirlanma": sifirlanma,
            "son_istek": son_istek, "durum": durum}


def ozet(kimlik, durum, ozet="", *, yeni_oturum=None, mesaj=None) -> dict:
    _secim(durum, OZET_DURUMLARI, "durum")
    return {"tur": "ozet", "kimlik": kimlik, "durum": durum, "ozet": ozet,
            "yeni_oturum": yeni_oturum, "mesaj": mesaj}


def devir(kimlik, durum, **alanlar) -> dict:
    """Devir noktası (model geçişinde yeni modele aktarılan yapılandırılmış bağlam) kartı."""
    _secim(durum, DEVIR_DURUMLARI, "durum")
    return {"tur": "devir", "kimlik": kimlik, "durum": durum, **alanlar}


def model_gecisi(onceki, yeni, neden="kullanici") -> dict:
    return {"tur": "model_gecisi", "onceki": onceki, "yeni": yeni, "neden": neden}


def yaris(kimlik, durum, gorev, yarismacilar, *, baslangic=None, kazanan=None, neden=None, uyari=None,
          uygulama=None, test_komutu=None) -> dict:
    """Aynı görevi birden çok modele yarıştırma (ek_yaris). `yarismacilar`: her yarışmacının anlık durumu."""
    _secim(durum, YARIS_DURUMLARI, "durum")
    return {"tur": "yaris", "kimlik": kimlik, "durum": durum, "gorev": gorev, "yarismacilar": list(yarismacilar),
            "baslangic": baslangic, "kazanan": kazanan, "neden": neden, "uyari": uyari, "uygulama": uygulama,
            "test_komutu": test_komutu}


def dogrula(olay: dict) -> None:
    """Bilinmeyen `tur`, eksik zorunlu alan ya da geçersiz sabit değer → ValueError."""
    if not isinstance(olay, dict):
        raise ValueError("olay bir sözlük olmalı")
    tur = olay.get("tur")
    if tur not in _ZORUNLU:
        raise ValueError(f"bilinmeyen olay türü: {tur!r}")
    for alan in _ZORUNLU[tur]:
        if alan not in olay:
            raise ValueError(f"{tur} olayında eksik alan: {alan}")
    if tur == "metin":
        _secim(olay["asama"], METIN_ASAMALARI, "asama")
    elif tur == "arac":
        _secim(olay["ad"], ARAC_ADLARI, "ad")
        _secim(olay["durum"], ARAC_DURUMLARI, "durum")
    elif tur == "onay_iste":
        for s in olay["secenekler"]:
            _secim(s, ONAY_SECENEKLERI, "secenek")
    elif tur == "tur_bitti":
        _secim(olay["durum"], TUR_DURUMLARI, "durum")
        if olay.get("hata_turu") is not None:
            _secim(olay["hata_turu"], HATA_TURLERI, "hata_turu")
    elif tur == "hata":
        _secim(olay["hata_turu"], HATA_TURLERI, "hata_turu")
    elif tur == "alt_ajan":
        _secim(olay["durum"], ALT_AJAN_DURUMLARI, "durum")
    elif tur == "bellek_oneri":
        _secim(olay["durum"], BELLEK_DURUMLARI, "durum")
        _secim(olay["oneri_tur"], BELLEK_TURLERI, "oneri_tur")
    elif tur == "yedek_oneri":
        if olay.get("durum") is not None:
            _secim(olay["durum"], YEDEK_DURUMLARI, "durum")
    elif tur == "ozet":
        _secim(olay["durum"], OZET_DURUMLARI, "durum")
    elif tur == "devir":
        _secim(olay["durum"], DEVIR_DURUMLARI, "durum")
    elif tur == "yaris":
        _secim(olay["durum"], YARIS_DURUMLARI, "durum")
