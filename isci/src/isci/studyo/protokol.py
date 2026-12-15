"""Satır başına bir JSON çerçevesi: istek/yanıt ve olay yayımı.

İstek  {"id": int|str, "yontem": str, "params": dict}
Yanıt  {"id", "sonuc": any}  ya da  {"id", "hata": {"kod": str, "mesaj": str}}
Olay   {"olay": str, "veri": dict}
"""
import json
import sys
import threading
import time
import traceback
from typing import Any, Callable


ARKA_PLAN_TOLERANS = 0.05  # sn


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
        self._arka_plan: set[str] = set()
        self._is_parcaciklari: set[threading.Thread] = set()

    def kaydet(self, ad: str, fn: Callable[[dict], Any], *, arka_plan: bool = False) -> None:
        """`arka_plan=True`: işleyici ayrı (daemon) iş parçacığında çalışır; okuma döngüsü beklemez, böylece
        yavaş bir yöntem `onay.ver`/`oturum.durdur` gibi hızlı istekleri geciktirmez. Yazım yine kilitlidir."""
        self._yontemler[ad] = fn
        if arka_plan:
            self._arka_plan.add(ad)
        else:
            self._arka_plan.discard(ad)

    def kapanista(self, fn: Callable[[], None]) -> None:
        """stdin kapanınca çalışacak temizlik (ör. oturumları kapat)."""
        self._kapanis.append(fn)

    def kapat(self) -> None:
        self.bekle(30.0)  # stdin kapanırken sürmekte olan arka plan yanıtları yazılsın
        for fn in self._kapanis:
            try:
                fn()
            except Exception:
                traceback.print_exc(file=sys.stderr)

    def bekle(self, zaman: float = 30.0) -> None:
        """Sürmekte olan arka plan işlerinin bitmesini (toplam `zaman` sn'ye kadar) bekler."""
        son = time.monotonic() + zaman
        with self._kilit:
            isler = list(self._is_parcaciklari)
        for t in isler:
            kalan = son - time.monotonic()
            if kalan <= 0:
                break
            t.join(kalan)

    def _satir_yaz(self, nesne: dict) -> None:
        self._yaz_hazir(json.dumps(nesne, ensure_ascii=False))

    def _yaz_hazir(self, satir: str) -> None:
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
        except (ValueError, RecursionError) as e:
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
        if ad in self._arka_plan:
            bitti = threading.Event()

            def calis() -> None:
                try:
                    self._calistir(kimlik, fn, params)
                finally:
                    bitti.set()
                    with self._kilit:
                        self._is_parcaciklari.discard(threading.current_thread())

            t = threading.Thread(target=calis, daemon=True)
            with self._kilit:
                self._is_parcaciklari.add(t)
            t.start()
            bitti.wait(ARKA_PLAN_TOLERANS)  # hızlı işleyiciler sıralı davranışı korur; yavaşlar beklenmez
            return
        self._calistir(kimlik, fn, params)

    def _calistir(self, kimlik, fn, params: dict) -> None:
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
            satir = json.dumps({"id": kimlik, "sonuc": sonuc}, ensure_ascii=False)
        except (TypeError, ValueError, RecursionError) as e:
            self._hata(kimlik, "ic_hata", f"Yanıt serileştirilemedi: {e}")
            return
        self._yaz_hazir(satir)
