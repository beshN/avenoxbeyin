"""agy (Gemini) sürücüsü: `agy acp` (Agent Client Protocol v1, stdio üzerinden JSON-RPC)."""
import json
import threading

from studyo import olaylar
from studyo.surec import AltSurec, isci_yonet
from studyo.surucu import Surucu, SurucuHatasi, hata_siniflandir, mcp_nesne, surec_canli

_MOD_ESLEME = {"plan": "plan", "onayli": "default", "otonom": "accept-edits", "tam": "auto"}  # tam: kalan onaylar kapıda otomatik
_ARAC_ESLEME = {
    "run_command": "komut", "write_file": "yaz", "write_to_file": "yaz", "create_file": "yaz",
    "edit_file": "duzenle", "replace_file_content": "duzenle", "read_file": "oku", "view_file": "oku",
    "call_mcp_tool": "mcp", "search_web": "web", "read_url_content": "web", "grep_search": "ara", "find_by_name": "ara",
}
# delete/move dosya değiştirir: Plan modunda kapı bunları da reddeder.
_KIND_ESLEME = {"execute": "komut", "edit": "duzenle", "delete": "duzenle", "move": "duzenle", "read": "oku",
                "search": "ara", "fetch": "web"}
_ARAC_DURUM = {"in_progress": "basladi", "pending": "basladi", "completed": "bitti", "failed": "hata"}
_BITIS_DURUM = {"end_turn": "tamam", "cancelled": "durduruldu"}
# allow_always'ın agy'deki kapsamı belirsiz: "oturum boyu" agy'ye tek seferlik izin olarak gider, önbelleği Stüdyo
# (OturumYoneticisi) tutar.
_SECENEK_KIND = {"izin": ("allow_once",), "oturum_boyu": ("allow_once",), "red": ("reject_once",)}
_YOL_ALANLARI = ("AbsolutePath", "TargetFile", "FilePath", "SourcePath", "DestinationPath", "path")
_ZAMAN = 30


def _arac_adi(ad, kind) -> str:
    return _ARAC_ESLEME.get(ad) or _KIND_ESLEME.get(kind) or "diger"


def _arac_girdisi(c: dict) -> dict:
    args = c.get("args") or c.get("rawInput") or {}
    return args if isinstance(args, dict) else {}


def _arac_ozeti(c: dict) -> str:
    """Önce yapısal alanlar (komut satırı, yol, URL); modelin yazdığı `toolSummary` en son çaredir."""
    args = _arac_girdisi(c)
    if c.get("name") == "call_mcp_tool" and args.get("ServerName") and args.get("ToolName"):
        return f"mcp__{args['ServerName']}__{args['ToolName']}"  # Claude/Codex ile aynı biçim
    for k in ("CommandLine", *_YOL_ALANLARI, "Url", "Query"):
        if isinstance(args.get(k), str) and args[k]:
            return args[k]
    return str(c.get("title") or args.get("toolSummary") or c.get("name") or "")


def _gizle_sozluk(deger):
    gizle = isci_yonet().gizle
    if isinstance(deger, str):
        return gizle(deger)
    if isinstance(deger, list):
        return [_gizle_sozluk(d) for d in deger]
    if isinstance(deger, dict):
        return {k: _gizle_sozluk(v) for k, v in deger.items()}
    return deger


class AgySurucu(Surucu):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._surec: AltSurec | None = None
        self._yaz_kilit = threading.Lock()
        self._kilit = threading.Lock()
        self._sonraki_id = 0
        self._bekleyen: dict[int, list] = {}  # id -> [Event, yanıt]
        self._oturum_id: str | None = None
        self._tur_id: int | None = None
        self._tampon: list[str] = []
        self._onaylar: dict[str, tuple] = {}  # str(kimlik) -> (ham id, options)
        self._onsoz_gitti = False
        self._kapaniyor = False
        self._okuyucu = None

    # --- alt düzey ---
    def _yaz(self, nesne: dict) -> None:
        with self._yaz_kilit:
            self._surec.yaz_satir(json.dumps(nesne, ensure_ascii=False))

    def _istek(self, yontem: str, params: dict, zaman: float = _ZAMAN) -> dict:
        with self._kilit:
            self._sonraki_id += 1
            kimlik = self._sonraki_id
            kutu = [threading.Event(), None]
            self._bekleyen[kimlik] = kutu
        try:
            self._yaz({"jsonrpc": "2.0", "id": kimlik, "method": yontem, "params": params})
        except (OSError, ValueError) as e:
            self._bekleyen.pop(kimlik, None)
            raise SurucuHatasi("diger", f"agy'e yazılamadı: {e}") from e
        if not kutu[0].wait(zaman):
            self._bekleyen.pop(kimlik, None)
            raise SurucuHatasi("protokol", f"agy `{yontem}` zaman aşımı")
        yanit = kutu[1]
        if "error" in yanit:
            mesaj = str((yanit["error"] or {}).get("message", yanit["error"]))
            raise SurucuHatasi(hata_siniflandir(mesaj), isci_yonet().gizle(mesaj))
        return yanit.get("result") or {}

    def _bildirim(self, yontem: str, params: dict) -> None:
        self._yaz({"jsonrpc": "2.0", "method": yontem, "params": params})

    # --- yaşam döngüsü ---
    def baslat(self) -> None:
        argv = self.argv or ["agy", "acp"]
        self._surec = AltSurec(argv, cwd=self.cwd)
        self._surec.baslat()
        self._okuyucu = threading.Thread(target=self._oku, daemon=True)
        self._okuyucu.start()
        try:
            self._istek("initialize", {"protocolVersion": 1, "clientCapabilities": {
                "fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False}})
            mcp = self._mcp_listesi()
            if self.devam:
                r = self._istek("session/load", {"sessionId": self.devam, "cwd": self.cwd, "mcpServers": mcp})
                self._oturum_id = r.get("sessionId") or self.devam
            else:
                r = self._istek("session/new", {"cwd": self.cwd, "mcpServers": mcp})
                self._oturum_id = r.get("sessionId")
            if not self._oturum_id:
                raise SurucuHatasi("protokol", "agy oturum kimliği döndürmedi")
            self.olay(olaylar.model_oturumu(self._oturum_id))
            if self.model and any(c.get("id") == "model" for c in r.get("configOptions") or []):
                self._istek("session/set_config_option",
                            {"sessionId": self._oturum_id, "configId": "model", "value": self.model})
            self.mod_degistir(self.mod)
        except SurucuHatasi:
            self.kapat()
            raise

    def _mcp_listesi(self) -> list:
        m = mcp_nesne(self.mcp)
        if m is None:
            return []
        return [{"name": m["ad"], "command": m["command"], "args": m["args"],
                 "env": [{"name": k, "value": v} for k, v in m["env"].items()]}]

    def mod_degistir(self, mod: str) -> None:
        if mod not in _MOD_ESLEME:
            raise ValueError(f"geçersiz mod: {mod!r}")
        self._istek("session/set_mode", {"sessionId": self._oturum_id, "modeId": _MOD_ESLEME[mod]})
        self.mod = mod

    def gonder(self, metin: str) -> None:
        if not self._onsoz_gitti:
            self._onsoz_gitti = True
            if self.onsoz:
                metin = self.onsoz + "\n\n---\n\n" + metin
        with self._kilit:
            self._sonraki_id += 1
            kimlik = self._sonraki_id
            self._bekleyen[kimlik] = [None, None]  # tur yanıtı okuyucuda işlenir
            self._tur_id = kimlik
            self._tampon = []
        try:
            self._yaz({"jsonrpc": "2.0", "id": kimlik, "method": "session/prompt", "params": {
                "sessionId": self._oturum_id, "prompt": [{"type": "text", "text": metin}]}})
        except (OSError, ValueError) as e:
            self._bekleyen.pop(kimlik, None)
            self._tur_id = None
            raise SurucuHatasi("diger", f"agy'e yazılamadı: {e}") from e

    def onay_cevapla(self, kimlik: str, karar: str) -> None:
        with self._kilit:
            kayit = self._onaylar.pop(str(kimlik), None)
        if kayit is None:
            return  # bilinmeyen ya da zaten cevaplanmış
        ham_id, secenekler = kayit
        secim = None
        for kind in _SECENEK_KIND.get(karar, ()):
            secim = next((o.get("optionId") for o in secenekler if o.get("kind") == kind), None)
            if secim:
                break
        if secim is None:
            raise SurucuHatasi("protokol", f"agy onay seçeneği yok: {karar}")
        self._yaz({"jsonrpc": "2.0", "id": ham_id,
                   "result": {"outcome": {"outcome": "selected", "optionId": secim}}})

    def durdur(self) -> None:
        if self._oturum_id and self._tur_id is not None:
            self._bildirim("session/cancel", {"sessionId": self._oturum_id})

    def canli(self) -> bool:
        return not self._kapaniyor and surec_canli(self._surec)

    def kapat(self) -> None:
        self._kapaniyor = True
        if self._surec is not None:
            self._surec.kapat()

    # --- okuma ---
    def _oku(self) -> None:
        try:
            for satir in self._surec.satirlar():
                if not satir.strip():
                    continue
                try:
                    m = json.loads(satir)
                except ValueError:
                    continue
                if isinstance(m, dict):
                    self._isle(m)
        except (OSError, ValueError):
            pass
        self._bitti()

    def _isle(self, m: dict) -> None:
        yontem = m.get("method")
        if yontem is None and "id" in m:
            self._yanit(m)
        elif yontem == "session/update":
            self._guncelle((m.get("params") or {}).get("update") or {})
        elif yontem == "session/request_permission":
            self._izin_iste(m)
        elif yontem is not None and "id" in m:  # desteklenmeyen istemci isteği (fs, terminal...)
            try:
                self._yaz({"jsonrpc": "2.0", "id": m["id"],
                           "error": {"code": -32601, "message": f"desteklenmiyor: {yontem}"}})
            except (OSError, ValueError):
                pass

    def _yanit(self, m: dict) -> None:
        with self._kilit:
            kutu = self._bekleyen.pop(m["id"], None) if isinstance(m["id"], int) else None
            tur = kutu is not None and m["id"] == self._tur_id
            if tur:
                self._tur_id = None
        if kutu is None:
            return
        if tur:
            self._tur_bitir(m)
        else:
            kutu[1] = m
            kutu[0].set()

    def _tur_bitir(self, m: dict) -> None:
        metin = "".join(self._tampon)
        self._tampon = []
        if metin:
            self.olay(olaylar.metin(metin, "yanit"))
        if "error" in m:
            mesaj = isci_yonet().gizle(str((m["error"] or {}).get("message", m["error"])))
            self.olay(olaylar.tur_bitti("hata", hata_turu=hata_siniflandir(mesaj), mesaj=mesaj))
            return
        r = m.get("result") or {}
        neden = r.get("stopReason")
        kul = r.get("usage")
        kullanim = None
        if isinstance(kul, dict):
            kullanim = {"girdi": kul.get("inputTokens"), "cikti": kul.get("outputTokens"),
                        "onbellek": kul.get("cachedReadTokens"), "dusunme": kul.get("thoughtTokens"),
                        "toplam": kul.get("totalTokens")}
        durum = _BITIS_DURUM.get(neden)
        if durum:
            self.olay(olaylar.tur_bitti(durum, kullanim=kullanim))
        else:
            self.olay(olaylar.tur_bitti("hata", kullanim=kullanim, hata_turu="diger",
                                        mesaj=f"agy turu tamamlamadı: {neden}"))

    def _guncelle(self, u: dict) -> None:
        tur = u.get("sessionUpdate")
        if tur == "agent_message_chunk":
            parca = (u.get("content") or {}).get("text")
            if parca:
                self._tampon.append(parca)
                self.olay(olaylar.metin_parca(parca))
        elif tur in ("tool_call", "tool_call_update"):
            durum = _ARAC_DURUM.get(u.get("status"))
            if durum is None:
                return
            ad = _arac_adi(u.get("name"), u.get("kind"))
            cikti = u.get("rawOutput")
            if isinstance(cikti, dict):
                cikti = cikti.get("output")
            self.olay(olaylar.arac(u.get("toolCallId"), ad, isci_yonet().gizle(_arac_ozeti(u)), durum,
                                   girdi=u.get("rawInput") or u.get("args"),
                                   cikti=isci_yonet().gizle(str(cikti)) if cikti else None))
        # usage_update, available_commands_update, session_info_update: yok sayılır (kota değil)

    def _izin_iste(self, m: dict) -> None:
        p = m.get("params") or {}
        c = p.get("toolCall") or {}
        secenekler = p.get("options") or []
        kimlik = str(m["id"])
        with self._kilit:
            self._onaylar[kimlik] = (m["id"], secenekler)  # id gelen tipte saklanır
        kindler = {o.get("kind") for o in secenekler}
        sec = [s for s, kn in (("izin", "allow_once"), ("oturum_boyu", "allow_once"), ("red", "reject_once"))
               if kn in kindler]
        args = _arac_girdisi(c)
        ad = _arac_adi(c.get("name"), c.get("kind"))
        komut = args.get("CommandLine") if ad == "komut" and isinstance(args.get("CommandLine"), str) else None
        yollar = [args[k] for k in _YOL_ALANLARI if isinstance(args.get(k), str) and args[k]]
        self.olay(olaylar.onay_iste(kimlik, ad, isci_yonet().gizle(_arac_ozeti(c)), _gizle_sozluk(args), sec,
                                    komut=komut, yollar=yollar))

    def _bitti(self) -> None:
        """Süreç çıktı: bekleyen istekleri düşür, tur sürüyorsa hata bildir."""
        s = self._surec
        if s._stderr_is is not None:
            s._stderr_is.join(1)
        stderr = s.stderr_son()
        with self._kilit:
            bekleyen, self._bekleyen = self._bekleyen, {}
            tur = self._tur_id
            self._tur_id = None
        mesaj = stderr or "agy beklenmedik şekilde kapandı"
        hata = {"error": {"message": mesaj}}
        for kimlik, kutu in bekleyen.items():
            if kutu[0] is not None:
                kutu[1] = hata
                kutu[0].set()
        if self._kapaniyor:
            return
        if tur is not None:
            self.olay(olaylar.hata(mesaj, hata_siniflandir(mesaj)))
            self.olay(olaylar.tur_bitti("hata", hata_turu=hata_siniflandir(mesaj), mesaj=mesaj))


SURUCU = AgySurucu
