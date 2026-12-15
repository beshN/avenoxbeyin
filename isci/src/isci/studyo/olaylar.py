"""Ortak olay modeli: üç sürücünün de ürettiği olay sözlükleri için kurucular ve doğrulayıcı."""
from typing import Any

ARAC_ADLARI = ("oku", "yaz", "duzenle", "komut", "ara", "web", "mcp", "diger")
ARAC_DURUMLARI = ("basladi", "bitti", "hata")
ONAY_SECENEKLERI = ("izin", "oturum_boyu", "red")
TUR_DURUMLARI = ("tamam", "durduruldu", "hata")
HATA_TURLERI = ("kota", "giris", "kurulu_degil", "ag", "protokol", "diger")
METIN_ASAMALARI = ("yanit", "ara")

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


def onay_iste(kimlik, ad, ozet, ayrinti, secenekler) -> dict:
    for s in secenekler:
        _secim(s, ONAY_SECENEKLERI, "secenek")
    return {"tur": "onay_iste", "kimlik": kimlik, "ad": ad, "ozet": ozet, "ayrinti": ayrinti,
            "secenekler": list(secenekler)}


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
