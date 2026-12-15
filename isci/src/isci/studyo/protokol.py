"""Satır başına bir JSON çerçevesi: istek/yanıt ve olay yayımı.

İstek  {"id": int|str, "yontem": str, "params": dict}
Yanıt  {"id", "sonuc": any}  ya da  {"id", "hata": {"kod": str, "mesaj": str}}
Olay   {"olay": str, "veri": dict}
"""
import json
import sys
import threading
import traceback
from typing import Any, Callable


class HataYanit(Exception):
    def __init__(self, kod: str, mesaj: str):
        super().__init__(mesaj)
        self.kod = kod
        self.mesaj = mesaj


class Servis:
    def __init__(self, yaz: Callable[[str], None]):
        self._yaz = yaz
        self._kilit = threading.Lock()
        self._yontemler: dict[str, Callable[[dict], Any]] = {}
        self._kapanis: list[Callable[[], None]] = []

    def kaydet(self, ad: str, fn: Callable[[dict], Any]) -> None:
        self._yontemler[ad] = fn

    def kapanista(self, fn: Callable[[], None]) -> None:
        """stdin kapanınca çalışacak temizlik (ör. oturumları kapat)."""
        self._kapanis.append(fn)

    def kapat(self) -> None:
        for fn in self._kapanis:
            try:
                fn()
            except Exception:
                traceback.print_exc(file=sys.stderr)

    def _satir_yaz(self, nesne: dict) -> None:
        satir = json.dumps(nesne, ensure_ascii=False)
        with self._kilit:
            self._yaz(satir)

    def yayinla(self, olay: str, veri: dict) -> None:
        self._satir_yaz({"olay": olay, "veri": veri})

    def _hata(self, kimlik, kod: str, mesaj: str) -> None:
        self._satir_yaz({"id": kimlik, "hata": {"kod": kod, "mesaj": mesaj}})

    def isle(self, satir: str) -> None:
        try:
            istek = json.loads(satir)
            if not isinstance(istek, dict):
                raise ValueError("istek bir nesne olmalı")
        except ValueError as e:
            self._hata(None, "bozuk_istek", f"Geçersiz JSON: {e}")
            return
        kimlik = istek.get("id")
        ad = istek.get("yontem")
        params = istek.get("params") or {}
        fn = self._yontemler.get(ad) if isinstance(ad, str) else None
        if fn is None:
            self._hata(kimlik, "bilinmeyen_yontem", f"Bilinmeyen yöntem: {ad}")
            return
        if not isinstance(params, dict):
            self._hata(kimlik, "bozuk_istek", "params bir nesne olmalı")
            return
        try:
            sonuc = fn(params)
        except HataYanit as e:
            self._hata(kimlik, e.kod, e.mesaj)
            return
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            self._hata(kimlik, "ic_hata", f"{type(e).__name__}: {e}")
            return
        try:
            self._satir_yaz({"id": kimlik, "sonuc": sonuc})
        except (TypeError, ValueError) as e:
            self._hata(kimlik, "ic_hata", f"Yanıt serileştirilemedi: {e}")
