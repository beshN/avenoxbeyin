"""MCP köprüsünü başlatır; model oturumlarına `isci-studyo` MCP sunucusunu bağlar."""
import sys
from pathlib import Path

from studyo.kopru import Kopru

SUNUCU_AD = "isci-studyo"
_MCP_SUNUCUSU = Path(__file__).resolve().with_name("mcp_studyo.py")
_ON_EK = f"mcp__{SUNUCU_AD}__"
_IZINLI_ON_EKLER = ("alt_ajan_", "bellek_")


def kural(oturum: str, olay: dict):
    """Yalnız `isci-studyo` sunucusunun alt_ajan_*/bellek_* araçlarına otomatik izin (diğer MCP araçlarına değil).
    Üç sürücü de aynı biçimi üretir: ad == "mcp", ozet == "mcp__<sunucu>__<araç>"."""
    if not isinstance(olay, dict) or olay.get("ad") != "mcp":
        return None
    ozet = olay.get("ozet")
    if not isinstance(ozet, str) or not ozet.startswith(_ON_EK):
        return None
    arac = ozet[len(_ON_EK):]
    return "izin" if arac.startswith(_IZINLI_ON_EKLER) else None


def kaydet(ctx) -> None:
    yonetici = ctx.yonetici
    if yonetici is None:
        return
    kopru = Kopru(yonetici.mcp_cagri, yonetici.mcp_araclari)
    host, port = kopru.baslat()
    ctx.servis.kapanista(kopru.kapat)

    def saglayici(oturum: str, model: str, ust):
        return {"ad": SUNUCU_AD, "command": sys.executable, "args": [str(_MCP_SUNUCUSU)],
                "env": {"ISCI_STUDYO_KOPRU": f"{host}:{port}", "ISCI_STUDYO_JETON": kopru.jeton,
                        "ISCI_STUDYO_OTURUM": oturum, "ISCI_STUDYO_DERINLIK": "1" if ust else "0",
                        "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}}

    yonetici.mcp_saglayici = saglayici
    yonetici.onay_kurali_ekle(kural)
