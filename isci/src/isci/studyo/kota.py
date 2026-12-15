"""Model kotalarının birleşik görünümü; son bilinen değer <KOK>/studyo/kota.json'da saklanır."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

MODELLER = ("claude", "codex", "agy", "opencode")


class Kota:
    def __init__(self, kok: Path):
        self._yol = Path(kok) / "studyo" / "kota.json"
        self._kilit = threading.Lock()
        self._durum = self._oku()

    def _oku(self) -> dict:
        try:
            veri = json.loads(self._yol.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            return {}
        if not isinstance(veri, dict):
            return {}
        return {m: veri[m] for m in ("claude", "codex") if isinstance(veri.get(m), dict)}

    def _yaz(self) -> None:
        try:
            self._yol.parent.mkdir(parents=True, exist_ok=True)
            gecici = self._yol.with_suffix(".json.tmp")
            gecici.write_text(json.dumps(self._durum, ensure_ascii=False), encoding="utf-8")
            gecici.replace(self._yol)
        except OSError:
            pass  # kota görünümü en iyi çaba: yazılamazsa bellekte kalır

    def guncelle(self, olay: dict) -> None:
        model = olay.get("model")
        if model not in ("claude", "codex"):  # agy kotası bilinmiyor
            return
        kayit = {"bes_saat": olay.get("bes_saat"), "haftalik": olay.get("haftalik"),
                 "zaman": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with self._kilit:
            self._durum[model] = kayit
            self._yaz()

    def hepsi(self) -> dict:
        with self._kilit:
            return {m: (dict(self._durum[m]) if m in self._durum else None) for m in MODELLER}
