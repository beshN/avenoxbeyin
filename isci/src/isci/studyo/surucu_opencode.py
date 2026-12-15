"""OpenCode sürücüsü: `opencode acp` (Agent Client Protocol v1, stdio üzerinden JSON-RPC).

Modlar OpenCode ajanlarıyla uygulanır: Stüdyo, sürecin ortamına (OPENCODE_CONFIG_CONTENT) izin kümeleri farklı
birincil ajanlar ekler ve modu `session/set_config_option` (configId "mode") ile seçer. "tam" ajanı her izni
verir (OpenCode hiç sormaz); diğerlerinde OpenCode `session/request_permission` ile sorar, Stüdyo'nun onay kapısı
cevaplar. API anahtarı yalnız ortam değişkeniyle (OPENCODE_API_KEY) geçer; hiçbir olaya ya da günlüğe girmez.
"""
import json
import os
import threading

from studyo import olaylar
from studyo import opencode as oc
from studyo.surec import AltSurec, isci_yonet
from studyo.surucu import Surucu, SurucuHatasi, hata_siniflandir, mcp_nesne, surec_canli

_OKUMA_IZNI = {"read": "allow", "glob": "allow", "grep": "allow", "list": "allow", "lsp": "allow",
               "todoread": "allow", "todowrite": "allow", "skill": "allow"}
# Stüdyo modu -> OpenCode ajanı. plan: OpenCode'un yerleşik plan ajanı (dosya düzenlemez).
_MOD_AJAN = {"plan": "plan", "onayli": "isci-onayli", "otonom": "isci-otonom", "tam": "isci-tam"}
_AJANLAR = {
    "isci-onayli": {"description": "İşçi Stüdyo: Onaylı mod (yazma ve komut için sorar)", "mode": "primary",
                    "permission": {"*": "ask", **_OKUMA_IZNI}},
    "isci-otonom": {"description": "İşçi Stüdyo: Otonom mod (düzenler, komut için sorar)", "mode": "primary",
                    "permission": {"*": "ask", **_OKUMA_IZNI, "edit": "allow"}},
    "isci-tam": {"description": "İşçi Stüdyo: Tam yetki (hiç sormaz)", "mode": "primary",
                 "permission": {"*": "allow"}},
}
_ARAC_ESLEME = {
    "bash": "komut", "write": "yaz", "edit": "duzenle", "multiedit": "duzenle", "patch": "duzenle",
    "apply_patch": "duzenle", "read": "oku", "glob": "ara", "grep": "ara", "list": "ara", "ls": "ara",
    "codesearch": "ara", "webfetch": "web", "websearch": "web",
}
_KIND_ESLEME = {"execute": "komut", "edit": "duzenle", "delete": "duzenle", "move": "duzenle", "read": "oku",
                "search": "ara", "fetch": "web"}
_ARAC_DURUM = {"in_progress": "basladi", "pending": "basladi", "completed": "bitti", "failed": "hata"}
_BITIS_DURUM = {"end_turn": "tamam", "cancelled": "durduruldu"}
# "always" OpenCode'da kalıp bazlı genişler: oturum boyu izni Stüdyo (OturumYoneticisi) tutar, OpenCode'a tek seferlik.
_SECENEK_KIND = {"izin": ("allow_once",), "oturum_boyu": ("allow_once",), "red": ("reject_once",)}
_YOL_ALANLARI = ("filePath", "filepath", "path")
_ZAMAN = 60


def yapilandirma(mevcut: str | None = None) -> str:
    """OPENCODE_CONFIG_CONTENT: kullanıcının (varsa) satır içi yapılandırmasına Stüdyo ajanları eklenir."""
    try:
        taban = json.loads(mevcut) if mevcut else {}
    except ValueError:
        taban = {}
    if not isinstance(taban, dict):
        taban = {}
    ajan = taban.get("agent") if isinstance(taban.get("agent"), dict) else {}
    taban["agent"] = {**ajan, **_AJANLAR}
    taban.setdefault("permission", {"*": "ask", **_OKUMA_IZNI})  # yerleşik ajanlar (plan, alt ajanlar) için
    return json.dumps(taban, ensure_ascii=False)


def _girdi(c: dict) -> dict:
    g = c.get("rawInput")
    return g if isinstance(g, dict) else {}


def _yol(g: dict) -> str | None:
    return next((g[k] for k in _YOL_ALANLARI if isinstance(g.get(k), str) and g[k]), None)


class OpenCodeSurucu(Surucu):
    def __init__(self, *, kok=None, **kw):
        super().__init__(**kw)
        self._kok = kok
        self._anahtar: str | None = None
        self._surec: AltSurec | None = None
        self._yaz_kilit = threading.Lock()
        self._kilit = threading.Lock()
        self._sonraki_id = 0
        self._bekleyen: dict[int, list] = {}  # id -> [Event, yanıt]
        self._oturum_id: str | None = None
        self._tur_id: int | None = None
        self._tampon: list[str] = []
        self._onaylar: dict[str, tuple] = {}  # str(kimlik) -> (ham id, options)
        self._arac_adlari: dict[str, str] = {}  # toolCallId -> OpenCode araç adı (ilk tool_call başlığı)
        self._arac_ozetleri: dict[str, str] = {}  # toolCallId -> girdiden çıkan son özet (bitişte girdi gelmez)
        self._model_secenekleri: set = set()
        self._yukleniyor = False  # session/load geçmişi yeniden oynatır: olay üretilmez
        self._onsoz_gitti = False
        self._kapaniyor = False
        self._okuyucu = None

    # --- yardımcılar ---
    def _gizle(self, metin):
        return oc.gizle(metin, self._anahtar)

    def _gizle_sozluk(self, deger):
        if isinstance(deger, str):
            return self._gizle(deger)
        if isinstance(deger, list):
            return [self._gizle_sozluk(d) for d in deger]
        if isinstance(deger, dict):
            return {k: self._gizle_sozluk(v) for k, v in deger.items()}
        return deger

    def _mcp_on_eki(self) -> str | None:
        m = mcp_nesne(self.mcp)
        return (m["ad"] + "_") if m else None

    def _arac_adi(self, ad, kind) -> str:
        on = self._mcp_on_eki()
        if isinstance(ad, str) and on and ad.startswith(on):
            return "mcp"
        return _ARAC_ESLEME.get(ad) or _KIND_ESLEME.get(kind) or "diger"

    def _ozet(self, ad: str | None, c: dict) -> str:
        """Yapısal alanlar önce (komut, yol, URL, desen); modelin başlığı en son çare."""
        on = self._mcp_on_eki()
        if isinstance(ad, str) and on and ad.startswith(on):
            return f"mcp__{on[:-1]}__{ad[len(on):]}"  # Claude/Codex ile aynı biçim
        g = _girdi(c)
        for k in ("command", *_YOL_ALANLARI, "url", "pattern", "query"):
            if isinstance(g.get(k), str) and g[k]:
                return g[k]
        return str(c.get("title") or ad or "")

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
            raise SurucuHatasi("diger", f"OpenCode'a yazılamadı: {e}") from e
        if not kutu[0].wait(zaman):
            self._bekleyen.pop(kimlik, None)
            raise SurucuHatasi("protokol", f"OpenCode `{yontem}` zaman aşımı")
        yanit = kutu[1]
        if "error" in yanit:
            mesaj = self._gizle(str((yanit["error"] or {}).get("message", yanit["error"])))
            raise SurucuHatasi(hata_siniflandir(mesaj), mesaj)
        return yanit.get("result") or {}

    def _bildirim(self, yontem: str, params: dict) -> None:
        self._yaz({"jsonrpc": "2.0", "method": yontem, "params": params})

    # --- yaşam döngüsü ---
    def _ortam(self) -> dict:
        if self._kok is None:
            try:
                self._kok = isci_yonet().KOK
            except Exception:
                self._kok = None
        self._anahtar = oc.etkin_anahtar(self._kok) if self._kok is not None else os.environ.get(oc.ORTAM_ANAHTARI)
        ek = {"OPENCODE_CONFIG_CONTENT": yapilandirma(os.environ.get("OPENCODE_CONFIG_CONTENT")),
              "OPENCODE_DISABLE_AUTOUPDATE": "1"}
        if self._anahtar:
            ek[oc.ORTAM_ANAHTARI] = self._anahtar
        return ek

    def baslat(self) -> None:
        argv = self.argv or ["opencode", "acp"]
        self._surec = AltSurec(argv, cwd=self.cwd, ortam_ek=self._ortam())
        self._surec.baslat()
        self._okuyucu = threading.Thread(target=self._oku, daemon=True)
        self._okuyucu.start()
        try:
            self._istek("initialize", {"protocolVersion": 1, "clientCapabilities": {
                "fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False}})
            mcp = self._mcp_listesi()
            if self.devam:
                self._yukleniyor = True
                try:
                    r = self._istek("session/load", {"sessionId": self.devam, "cwd": self.cwd, "mcpServers": mcp})
                finally:
                    self._yukleniyor = False
                self._oturum_id = r.get("sessionId") or self.devam
            else:
                r = self._istek("session/new", {"cwd": self.cwd, "mcpServers": mcp})
                self._oturum_id = r.get("sessionId")
            if not self._oturum_id:
                raise SurucuHatasi("protokol", "OpenCode oturum kimliği döndürmedi")
            self.olay(olaylar.model_oturumu(self._oturum_id))
            for c in r.get("configOptions") or []:
                if isinstance(c, dict) and c.get("id") == "model":
                    self._model_secenekleri = {o.get("value") for o in c.get("options") or [] if isinstance(o, dict)}
            self._model_ayarla(self.model, acik=bool(self.model))
            self.mod_degistir(self.mod)
        except SurucuHatasi:
            self.kapat()
            raise

    def _model_ayarla(self, model: str | None, acik: bool) -> None:
        """Açıkça seçilen model OpenCode'da yoksa hata; varsayılan (GLM-5.3) yoksa OpenCode'un kendi varsayılanı."""
        model = model or oc.VARSAYILAN_MODEL
        if self._model_secenekleri and model not in self._model_secenekleri:
            if not acik:
                return
            if not self._anahtar and model.startswith(("opencode-go/", "opencode/")):
                raise SurucuHatasi("giris", "OpenCode anahtarı kayıtlı değil: Modeller ekranından ekleyin "
                                            "(ya da `opencode auth login`).")
            raise SurucuHatasi("diger", f"OpenCode modeli kullanılamıyor: {model}")
        self._istek("session/set_config_option",
                    {"sessionId": self._oturum_id, "configId": "model", "value": model})
        self.model = model

    def alt_model_sec(self, model: str) -> None:
        """Oturumu kapatmadan OpenCode modelini değiştirir (sonraki tur yeni modelle)."""
        if not oc.model_gecerli(model):
            raise ValueError(f"geçersiz OpenCode modeli: {model!r}")
        self._model_ayarla(model, acik=True)

    def _mcp_listesi(self) -> list:
        m = mcp_nesne(self.mcp)
        if m is None:
            return []
        return [{"name": m["ad"], "command": m["command"], "args": m["args"],
                 "env": [{"name": k, "value": v} for k, v in m["env"].items()]}]

    def mod_degistir(self, mod: str) -> None:
        if mod not in _MOD_AJAN:
            raise ValueError(f"geçersiz mod: {mod!r}")
        self._istek("session/set_config_option",
                    {"sessionId": self._oturum_id, "configId": "mode", "value": _MOD_AJAN[mod]})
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
            raise SurucuHatasi("diger", f"OpenCode'a yazılamadı: {e}") from e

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
            raise SurucuHatasi("protokol", f"OpenCode onay seçeneği yok: {karar}")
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
            if not self._yukleniyor:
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
            mesaj = self._gizle(str((m["error"] or {}).get("message", m["error"])))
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
                                        mesaj=f"OpenCode turu tamamlamadı: {neden}"))

    def _guncelle(self, u: dict) -> None:
        tur = u.get("sessionUpdate")
        if tur == "agent_message_chunk":
            parca = (u.get("content") or {}).get("text")
            if parca:
                self._tampon.append(parca)
                self.olay(olaylar.metin_parca(parca))
        elif tur in ("tool_call", "tool_call_update"):
            kimlik = u.get("toolCallId")
            if tur == "tool_call" and isinstance(u.get("title"), str):
                self._arac_adlari.setdefault(str(kimlik), u["title"])  # ilk başlık OpenCode araç adıdır
            durum = _ARAC_DURUM.get(u.get("status"))
            if durum is None:
                return
            ham_ad = self._arac_adlari.get(str(kimlik))
            cikti = u.get("rawOutput")
            if isinstance(cikti, dict):
                cikti = cikti.get("output") or cikti.get("error")
            if _girdi(u) or str(kimlik) not in self._arac_ozetleri:
                self._arac_ozetleri[str(kimlik)] = self._ozet(ham_ad, u)
            ozet = self._arac_ozetleri[str(kimlik)]
            if durum != "basladi":
                self._arac_ozetleri.pop(str(kimlik), None)
                self._arac_adlari.pop(str(kimlik), None)
            self.olay(olaylar.arac(kimlik, self._arac_adi(ham_ad, u.get("kind")), self._gizle(ozet),
                                   durum, girdi=self._gizle_sozluk(u.get("rawInput")) or None,
                                   cikti=self._gizle(str(cikti)) if cikti else None))
        # agent_thought_chunk, usage_update, config_option_update, available_commands_update: yok sayılır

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
        g = _girdi(c)
        ham_ad = self._arac_adlari.get(str(c.get("toolCallId"))) or c.get("title")
        ad = self._arac_adi(ham_ad, c.get("kind"))
        komut = g.get("command") if ad == "komut" and isinstance(g.get("command"), str) else None
        yollar = [_yol(g)] if _yol(g) else []
        for yer in c.get("locations") or []:
            if isinstance(yer, dict) and isinstance(yer.get("path"), str) and yer["path"] not in yollar:
                yollar.append(yer["path"])
        if ad == "komut":
            yollar = []  # komutun çalışma klasörü dosya izni değildir
        ayrinti = {k: v for k, v in g.items() if k != "diff"} or {}
        self.olay(olaylar.onay_iste(kimlik, ad, self._gizle(self._ozet(ham_ad, c)), self._gizle_sozluk(ayrinti), sec,
                                    komut=komut, yollar=yollar))

    def _bitti(self) -> None:
        """Süreç çıktı: bekleyen istekleri düşür, tur sürüyorsa hata bildir."""
        s = self._surec
        if s._stderr_is is not None:
            s._stderr_is.join(1)
        stderr = self._gizle(s.stderr_son())
        with self._kilit:
            bekleyen, self._bekleyen = self._bekleyen, {}
            tur = self._tur_id
            self._tur_id = None
        mesaj = stderr or "OpenCode beklenmedik şekilde kapandı"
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


SURUCU = OpenCodeSurucu
