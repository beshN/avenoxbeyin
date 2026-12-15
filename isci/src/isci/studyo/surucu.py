"""Sürücü tabanı: her modelin (Claude, Codex, agy, OpenCode) ortak arayüzü, hata sınıfı ve fabrika."""
import re
from typing import Callable

# "tam": kullanıcı isteğiyle tam yetki: onay sorulmaz, CLI'lar izin sormadan çalışır (varsayılan)
MODLAR = ("plan", "onayli", "otonom", "tam")
VARSAYILAN_MOD = "tam"
MODELLER = ("claude", "codex", "agy", "opencode")


class SurucuHatasi(Exception):
    def __init__(self, hata_turu: str, mesaj: str):
        super().__init__(mesaj)
        self.hata_turu = hata_turu
        self.mesaj = mesaj


# Sıra önemli: ilk eşleşen kazanır.
_HATA_KALIPLARI = (
    (re.compile(r"rate.?limit|usage limit|limit reached|quota|429", re.I), "kota"),
    (re.compile(r"login|auth|401|403|not logged", re.I), "giris"),
    (re.compile(r"ENOTFOUND|ECONN|network|timed out", re.I), "ag"),
)


def hata_siniflandir(metin: str) -> str:
    """CLI hata/stderr metnini hata_turu'ne çevirir: kota, giris, ag, diger."""
    metin = metin or ""
    for kalip, tur in _HATA_KALIPLARI:
        if kalip.search(metin):
            return tur
    return "diger"


MCP_VARSAYILAN_AD = "isci-studyo"


def mcp_nesne(mcp: dict | None) -> dict | None:
    """Nötr MCP tanımını ({"ad","command","args","env"}) doğrular; (ad, command, args, env) sözlüğü döner."""
    if not mcp:
        return None
    return {"ad": str(mcp.get("ad") or MCP_VARSAYILAN_AD), "command": str(mcp["command"]),
            "args": [str(a) for a in (mcp.get("args") or [])],
            "env": {str(k): str(v) for k, v in (mcp.get("env") or {}).items()}}


class Surucu:
    def __init__(self, *, cwd: str, mod: str, onsoz: str, olay: Callable[[dict], None],
                 model: str | None = None, devam: str | None = None, mcp: dict | None = None,
                 argv: list | None = None, alt_model: str | None = None):
        """`alt_model`: sağlayıcı içindeki model (OpenCode: GLM, Kimi...). `model` ile aynı şeydir; fabrika ilk
        konumsal argümanı `model` adıyla aldığından oturum yöneticisi bu adla verir."""
        if mod not in MODLAR:
            raise ValueError(f"geçersiz mod: {mod!r} (olabilir: {MODLAR})")
        self.cwd = cwd
        self.mod = mod
        self.onsoz = onsoz
        self.olay = olay
        self.model = model or alt_model
        self.devam = devam
        self.mcp = mcp
        self.argv = argv

    def baslat(self) -> None:
        raise NotImplementedError

    def gonder(self, metin: str) -> None:
        raise NotImplementedError

    # Tur içi yönlendirme yeteneği: "yerel" = CLI çalışan tura mesaj ekleyebilir (tur kesilmez);
    # "kes_gonder" = desteklemez, servis turu durdurup yönlendirmeyle hemen yeniden gönderir.
    YONLENDIRME = "kes_gonder"

    def yonlendir(self, metin: str) -> bool:
        """Çalışan tura yönlendirme mesajı ekler. True: CLI aldı (tur sürer). False: yerel destek yok ya da
        şu an çalışan tur yok; çağıran geri dönüş yolunu (durdur + yeniden gönder ya da normal gönder) kullanır."""
        return False

    def onay_cevapla(self, kimlik: str, karar: str) -> None:
        raise NotImplementedError

    def durdur(self) -> None:
        raise NotImplementedError

    def mod_degistir(self, mod: str) -> None:
        raise NotImplementedError

    def kapat(self) -> None:
        raise NotImplementedError

    def canli(self) -> bool:
        """Alt süreç hâlâ çalışıyor mu? Ölmüş sürücü yeniden açılır (OturumYoneticisi)."""
        return True


def surec_canli(surec) -> bool:
    p = getattr(surec, "popen", None) if surec is not None else None
    return p is not None and p.poll() is None


def surucu_olustur(model: str, **kw) -> Surucu:
    if model not in MODELLER:
        raise ValueError(f"bilinmeyen model: {model!r} (olabilir: {MODELLER})")
    import importlib
    modul = importlib.import_module(f"studyo.surucu_{model}")  # Task 3-5'te eklenir
    return modul.SURUCU(**kw)
