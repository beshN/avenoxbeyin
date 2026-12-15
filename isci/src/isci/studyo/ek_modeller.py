"""Modeller ekranı: kurulu/sürüm/giriş/kota durumu ve terminalde giriş komutu.

Yalnız resmi CLI'ların kendi durum sorguları çalıştırılır (kimlik dosyası ya da jeton okunmaz); çıktıdan
yalnız "girişli mi" ve "abonelik girişi mi" yorumlanır, e-posta gibi ayrıntılar yanıta ya da günlüğe girmez.
API anahtarıyla giriş abonelik sayılmaz: Stüdyo API'ye geçmez, "Giriş yap" der.

OpenCode istisnadır: kendi aboneliği (OpenCode Go) API anahtarıyla çalışır. Anahtar yalnız bu ekrandan kullanıcının
makinesine (<KOK>/studyo/opencode.json, 0600) yazılır; yanıtlar yalnız "kayıtlı mı" bilgisini taşır.
"""
import json
import os
import re
import subprocess
import threading

from studyo.protokol import HataYanit

MODELLER = ("claude", "codex", "agy", "opencode")

# Faz 1'de doğrulanan CLI sürümleri (ana.küçük uyumu denetlenir).
DOGRULANAN_SURUM = {"claude": "2.1.346", "codex": "0.177.4", "agy": "1.5.30", "opencode": "1.19.6"}

# CLI'nın kendi giriş komutu; Rust tarafındaki izinli komut tablosuyla aynı olmalıdır (terminal.rs).
# Claude: abonelik girişi (`--claudeai`, Console/API değil). Codex: ChatGPT girişi (`--with-api-key` yok).
GIRIS_KOMUTU = {
    "claude": ["claude", "auth", "login", "--claudeai"],
    "codex": ["codex", "login"],
    "agy": ["agy", "login"],
}

# Giriş durumu sorguları (salt okur). agy'de yalnız çıkış kodu yorumlanır (çıktıda e-posta bulunur).
DURUM_SORGUSU = {
    "claude": ["claude", "auth", "status"],
    "codex": ["codex", "login", "status"],
    "agy": ["agy", "login", "--status"],
}

SORGU_ZAMAN_ASIMI = 20.0
_SURUM = re.compile(r"\d+\.\d+\.\d+")


def _calistir(model: str, argv: list) -> tuple:
    """Sabit argv'yi çalıştırır: (çıkış kodu, çıktı). Hata/zaman aşımında OSError/TimeoutExpired."""
    from studyo.surec import isci_yonet
    yonet = isci_yonet()
    yol = yonet.arac_yolu(argv[0])
    if not yol:
        raise OSError(f"{argv[0]} bulunamadı")
    ortam = yonet.cocuk_ortami({"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "NO_COLOR": "1"})
    ek = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
    r = subprocess.run([yol, *argv[1:]], stdin=subprocess.DEVNULL, capture_output=True, env=ortam, text=True,
                       encoding="utf-8", errors="replace", timeout=SORGU_ZAMAN_ASIMI, **ek)
    return r.returncode, (r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")


def _giris_yorumla(model: str, kod: int, cikti: str) -> tuple:
    """(giris: bool|None, not|None). Yalnız abonelik girişi `True` sayılır."""
    cikti = cikti or ""
    if model == "claude":
        try:
            ilk = cikti.index("{")
            veri = json.loads(cikti[ilk:cikti.rindex("}") + 1])
        except ValueError:
            return (False, None) if kod != 0 else (None, None)
        if not isinstance(veri, dict) or "loggedIn" not in veri:
            return None, None
        if not veri.get("loggedIn"):
            return False, None
        yontem = str(veri.get("authMethod") or "").lower()
        saglayici = str(veri.get("apiProvider") or "firstParty")
        if "api" in yontem or saglayici != "firstParty":
            return False, "Abonelik girişi yok (API anahtarı ya da bulut sağlayıcı); Claude aboneliğinizle giriş yapın."
        return True, None
    if model == "codex":
        kucuk = cikti.lower()
        if kod != 0 or "not logged in" in kucuk:
            return False, None
        if "chatgpt" in kucuk:
            return True, None
        if "api key" in kucuk or "api-key" in kucuk:
            return False, "Abonelik girişi yok (API anahtarı); ChatGPT aboneliğinizle giriş yapın."
        return None, None
    if model == "agy":
        return (True, None) if kod == 0 else (False, None) if kod == 1 else (None, None)
    return None, None


def _surum_temiz(metin) -> str | None:
    m = _SURUM.search(str(metin or ""))
    return m.group(0) if m else None


def _uyumlu(model: str, surum: str | None):
    if not surum:
        return None
    return surum.split(".")[:2] == DOGRULANAN_SURUM[model].split(".")[:2]


def kaydet(ctx) -> None:
    from studyo import opencode as oc

    def giris_sorgula(model: str, sonuc: dict) -> None:
        if model not in DURUM_SORGUSU:  # OpenCode: CLI sorgusu yok, anahtar durumu
            sonuc[model] = (True, None) if oc.etkin_anahtar(ctx.kok) else (
                None, "OpenCode anahtarı kayıtlı değil: aşağıdan ekleyin (ya da `opencode auth login`).")
            return
        try:
            kod, cikti = _calistir(model, DURUM_SORGUSU[model])
            sonuc[model] = _giris_yorumla(model, kod, cikti)
        except Exception:  # CLI yok/takıldı/bozuk çıktı: "bilinmiyor"
            sonuc[model] = (None, None)

    def durum(_p: dict) -> dict:
        try:
            ortam = ctx.ortam_oku().get("modeller") or {}
        except Exception:
            ortam = {}
        kurulu = {m: bool((ortam.get(m) or {}).get("kurulu")) for m in MODELLER}
        sorgular: dict = {}
        is_parcaciklari = [threading.Thread(target=giris_sorgula, args=(m, sorgular), daemon=True)
                           for m in MODELLER if kurulu[m]]
        for t in is_parcaciklari:
            t.start()
        for t in is_parcaciklari:
            t.join(SORGU_ZAMAN_ASIMI + 5)
        try:
            kota = ctx.kota.hepsi()
        except Exception:
            kota = {}
        sonuc = {}
        for m in MODELLER:
            bilgi = ortam.get(m) or {}
            surum = _surum_temiz(bilgi.get("surum")) if kurulu[m] else None
            giris, giris_notu = sorgular.get(m, (None, None))
            k = kota.get(m) if m in ("claude", "codex") else None
            sonuc[m] = {"kurulu": kurulu[m], "surum": surum, "dogrulanan_surum": DOGRULANAN_SURUM[m],
                        "surum_uyumlu": _uyumlu(m, surum), "giris": giris if kurulu[m] else None,
                        "giris_notu": giris_notu,
                        "kota": k if isinstance(k, dict) else "bilinmiyor",
                        "giris_komutu": list(GIRIS_KOMUTU[m]) if m in GIRIS_KOMUTU else None}
        sonuc["opencode"]["anahtar"] = oc.anahtar_durumu(ctx.kok)
        sonuc["opencode"]["alt_modeller"] = oc.model_listesi()
        return {"modeller": sonuc}

    def anahtar_kaydet(p: dict) -> dict:
        anahtar = p.get("anahtar") if isinstance(p, dict) else None
        try:
            oc.anahtar_kaydet(ctx.kok, anahtar)
        except ValueError as e:
            raise HataYanit("anahtar_gecersiz", str(e)) from None
        except OSError as e:
            raise HataYanit("anahtar_yazilamadi", f"Anahtar kaydedilemedi: {type(e).__name__}") from None
        return oc.anahtar_durumu(ctx.kok)

    def anahtar_sil(_p: dict) -> dict:
        oc.anahtar_sil(ctx.kok)
        return oc.anahtar_durumu(ctx.kok)

    def alt_modeller(_p: dict) -> dict:
        return {"opencode": oc.model_listesi(), "varsayilan": {"opencode": oc.VARSAYILAN_MODEL}}

    def giris(p: dict) -> dict:
        model = p.get("model") if isinstance(p, dict) else None
        if not isinstance(model, str) or model not in GIRIS_KOMUTU:
            raise HataYanit("model_gecersiz", "Bilinmeyen model.")
        return {"komut": list(GIRIS_KOMUTU[model])}

    ctx.yontem("modeller.durum", durum, arka_plan=True)
    ctx.yontem("modeller.giris", giris)
    ctx.yontem("modeller.opencode_anahtar_kaydet", anahtar_kaydet)
    ctx.yontem("modeller.opencode_anahtar_sil", anahtar_sil)
    ctx.yontem("modeller.alt_modeller", alt_modeller)
