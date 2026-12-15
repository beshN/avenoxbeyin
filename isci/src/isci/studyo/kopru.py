"""MCP köprüsü (servis tarafı): modelin başlattığı `mcp_studyo.py` buraya loopback TCP ile bağlanır.

Çerçeve: satır başına bir JSON. İstek {"jeton","oturum","arac","arg"}; arac == "__liste__" araç tanımlarını döner.
Yanıt {"sonuc": dict} ya da {"hata": {"kod","mesaj"}}. Jeton servis başına rastgeledir, her istekte
hmac.compare_digest ile denetlenir ve hiçbir yanıta/hata metnine yazılmaz."""
import hmac
import json
import secrets
import socketserver
import threading
from typing import Callable

from studyo.protokol import HataYanit

LISTE = "__liste__"
SATIR_UST = 1024 * 1024        # bir istek satırının üst sınırı (1 MiB)
OKUMA_ZAMANI = 130             # sn: bağlantıda okuma zaman aşımı


class _Isleyici(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        kopru: "Kopru" = self.server.kopru
        self.request.settimeout(OKUMA_ZAMANI)
        while True:
            try:
                satir = self.rfile.readline(SATIR_UST + 1)
            except (OSError, ValueError):
                return
            if not satir:
                return
            if len(satir) > SATIR_UST and not satir.endswith(b"\n"):
                self._yaz(Kopru.hata_yaniti("cok_buyuk", "istek satırı 1 MiB sınırını aşıyor"))
                return  # satır ortasında kaldık: bağlantıyı kes
            yanit, devam = kopru._isle(satir)
            self._yaz(yanit)
            if not devam:
                return

    def _yaz(self, yanit: dict) -> None:
        try:
            self.wfile.write(json.dumps(yanit, ensure_ascii=False).encode("utf-8") + b"\n")
            self.wfile.flush()
        except (OSError, ValueError):
            pass


class _Sunucu(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class Kopru:
    def __init__(self, isleyici: Callable[[str, str, dict], dict], araclar: Callable[[], list],
                 jeton: str | None = None):
        self._isleyici = isleyici
        self._araclar = araclar
        self.jeton = jeton or secrets.token_hex(16)
        self._sunucu: _Sunucu | None = None
        self._is: threading.Thread | None = None

    @staticmethod
    def hata_yaniti(kod: str, mesaj: str) -> dict:
        return {"hata": {"kod": kod, "mesaj": mesaj}}

    def baslat(self) -> tuple[str, int]:
        self._sunucu = _Sunucu(("127.0.0.1", 0), _Isleyici)  # yalnız loopback
        self._sunucu.kopru = self
        self._is = threading.Thread(target=self._sunucu.serve_forever, daemon=True, name="studyo-kopru")
        self._is.start()
        host, port = self._sunucu.server_address[:2]
        return host, port

    def kapat(self) -> None:
        s, self._sunucu = self._sunucu, None
        if s is not None:
            s.shutdown()
            s.server_close()

    def _temizle(self, metin: str) -> str:
        return metin.replace(self.jeton, "<gizli>") if self.jeton else metin

    def _isle(self, ham: bytes) -> tuple[dict, bool]:
        """(yanıt, bağlantı sürsün mü)."""
        try:
            o = json.loads(ham.decode("utf-8", errors="replace"))
        except ValueError:
            return self.hata_yaniti("gecersiz", "istek JSON değil"), False
        if not isinstance(o, dict):
            return self.hata_yaniti("gecersiz", "istek bir nesne olmalı"), False
        verilen = o.get("jeton")
        if not isinstance(verilen, str) or not hmac.compare_digest(verilen.encode("utf-8"),
                                                                    self.jeton.encode("utf-8")):
            return self.hata_yaniti("yetkisiz", "jeton geçersiz"), False
        arac = o.get("arac")
        if not isinstance(arac, str) or not arac:
            return self.hata_yaniti("gecersiz", "arac gerekli"), True
        try:
            if arac == LISTE:
                return {"sonuc": {"araclar": list(self._araclar())}}, True
            arg = o.get("arg") if isinstance(o.get("arg"), dict) else {}
            oturum = o.get("oturum") if isinstance(o.get("oturum"), str) else ""
            sonuc = self._isleyici(oturum, arac, arg)
            if not isinstance(sonuc, dict):
                return self.hata_yaniti("arac_hatasi", "araç sözlük döndürmedi"), True
            return {"sonuc": sonuc}, True
        except HataYanit as e:
            return self.hata_yaniti(self._temizle(e.kod), self._temizle(e.mesaj)), True
        except Exception as e:  # tek istek köprüyü düşürmesin
            return self.hata_yaniti("arac_hatasi", self._temizle(f"{type(e).__name__}: {e}")), True
