"""İşçi: Claude Code, Codex ve Antigravity'yi birbirine alt ajan olarak veren orkestratör.

Komut satırı: `isci` (ya da `python -m isci`). MCP sunucusu: `isci mcp`. Hazır ajanlar: `isci ajan liste`.
Çekirdek yalnız standart kütüphaneyle çalışır; modüller dosya yolundan da yüklenebilir (Beyin paketi gibi).
"""
from pathlib import Path

PAKET = Path(__file__).resolve().parent
__version__ = "3.0.0"


def main(argv=None):
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location("isci_yonet", PAKET / "isci_yonet.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("isci_yonet", mod)
    spec.loader.exec_module(mod)
    return mod.main(argv)
