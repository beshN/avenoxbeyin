"""Codex sürücüsü: `codex app-server` (JSON-RPC, stdio). ChatGPT aboneliğiyle giriş; API anahtarı yok."""
import json
import os
import shlex
import threading
from typing import Any

from studyo import olaylar
from studyo.surec import AltSurec
from studyo.surucu import Surucu, SurucuHatasi, hata_siniflandir, mcp_nesne, surec_canli

SURUM = "0.1"
# mod -> (sandbox, approvalPolicy); danger-full-access yalnız "tam" modda (kullanıcı isteği)
_MOD_ESLEME = {
    "plan": ("read-only", "never"),
    "onayli": ("workspace-write", "untrusted"),
    "otonom": ("workspace-write", "never"),
    "tam": ("danger-full-access", "never"),
}
_SANDBOX_POLITIKASI = {"read-only": {"type": "readOnly"}, "workspace-write": {"type": "workspaceWrite"},
                       "danger-full-access": {"type": "dangerFullAccess"}}
_KARAR = {"izin": "accept", "oturum_boyu": "acceptForSession", "red": "decline"}
_ONAY_YONTEMLERI = {
    "item/commandExecution/requestApproval": "komut",
    "item/fileChange/requestApproval": "duzenle",
    "item/permissions/requestApproval": "diger",
}
_HATA_BILGISI = {
    "usageLimitExceeded": "kota", "rateLimitExceeded": "kota", "sessionBudgetExceeded": "kota",
    "apiKeySpendLimitExceeded": "kota", "projectSpendLimitExceeded": "kota",
    "organizationSpendLimitExceeded": "kota",
    "unauthorized": "giris",
}
ZAMAN_ASIMI = 10


def _pencere(p: Any) -> dict | None:
    if not isinstance(p, dict):
        return None
    return {"kullanilan": p.get("usedPercent"), "sifirlanma": p.get("resetsAt")}


def _kota_olayi(rate_limits: dict) -> dict:
    rl = rate_limits or {}
    return olaylar.kota("codex", bes_saat=_pencere(rl.get("primary")), haftalik=_pencere(rl.get("secondary")))


_KABUKLAR = ("bash", "sh", "zsh", "dash")


def _ic_komut(komut) -> str | None:
    """codex komutu çoğunlukla `/bin/bash -lc '<komut>'` sarmalıdır; izin listesi iç komuta bakar."""
    if not isinstance(komut, str) or not komut.strip():
        return None
    try:
        parca = shlex.split(komut)
    except ValueError:
        return komut
    if len(parca) == 3 and os.path.basename(parca[0]) in _KABUKLAR and parca[1] in ("-c", "-lc"):
        return parca[2]
    return komut


def _hata_turu(hata: dict | None) -> str:
    hata = hata or {}
    bilgi = hata.get("codexErrorInfo")
    if isinstance(bilgi, str) and bilgi in _HATA_BILGISI:
        return _HATA_BILGISI[bilgi]
    if isinstance(bilgi, dict) and "httpConnectionFailed" in bilgi:
        return "ag"
    return hata_siniflandir(hata.get("message") or "")


class CodexSurucu(Surucu):
    YONLENDIRME = "yerel"  # app-server `turn/steer`: çalışan tura girdi ekler, tur kesilmez

    def __init__(self, **kw):
        super().__init__(**kw)
        self._surec: AltSurec | None = None
        self._okuyucu: threading.Thread | None = None
        self._kilit = threading.Lock()
        self._sayac = 0
        self._bekleyenler: dict[int, dict] = {}
        self._onaylar: dict[str, tuple] = {}
        self._dosyalar: dict[str, list] = {}
        self._thread_id: str | None = None
        self._tur_id: str | None = None
        self._tur_aktif = False
        self._kapaniyor = False
        self._mod_yeni = False

    # --- süreç ve G/Ç ---
    def _argv(self) -> list:
        if self.argv:
            return list(self.argv)
        argv = ["codex", "app-server"]
        if self.mcp:
            m = mcp_nesne(self.mcp)
            on = f"mcp_servers.{m['ad']}"
            argv += ["-c", f"{on}.command={json.dumps(m['command'])}"]
            if m["args"]:
                argv += ["-c", f"{on}.args={json.dumps(m['args'])}"]
            if m["env"]:
                tablo = ", ".join(f"{json.dumps(k)} = {json.dumps(v)}" for k, v in m["env"].items())
                argv += ["-c", f"{on}.env={{{tablo}}}"]  # TOML satır içi tablo (JSON nesnesi kabul edilmez)
        return argv

    def _yaz(self, mesaj: dict) -> None:
        with self._kilit:
            self._surec.yaz_satir(json.dumps({"jsonrpc": "2.0", **mesaj}, ensure_ascii=False))

    def _istek(self, yontem: str, params: Any = None, zaman: float = ZAMAN_ASIMI) -> dict:
        with self._kilit:
            self._sayac += 1
            kimlik = self._sayac
            bek = {"olay": threading.Event(), "yanit": None}
            self._bekleyenler[kimlik] = bek
        try:
            self._yaz({"id": kimlik, "method": yontem, "params": params})
        except (OSError, ValueError) as e:
            self._bekleyenler.pop(kimlik, None)
            raise SurucuHatasi("diger", f"codex'e yazılamadı: {e}") from e
        if not bek["olay"].wait(zaman):
            self._bekleyenler.pop(kimlik, None)
            raise SurucuHatasi("protokol", f"{yontem} zaman aşımı")
        y = bek["yanit"] or {}
        if "error" in y:
            mesaj = (y["error"] or {}).get("message", "bilinmeyen hata")
            raise SurucuHatasi(hata_siniflandir(mesaj), mesaj)
        return y.get("result") or {}

    def _oku(self) -> None:
        try:
            for satir in self._surec.satirlar():
                satir = satir.strip()
                if not satir:
                    continue
                try:
                    m = json.loads(satir)
                except ValueError:
                    continue
                if isinstance(m, dict):
                    self._mesaj(m)
        except (OSError, ValueError):
            pass
        self._surec_bitti()

    def _surec_bitti(self) -> None:
        for bek in list(self._bekleyenler.values()):
            bek["yanit"] = {"error": {"message": "codex süreci kapandı"}}
            bek["olay"].set()
        if self._kapaniyor:
            return
        mesaj = self._surec.stderr_son(500) or "codex süreci beklenmedik şekilde kapandı"
        tur = hata_siniflandir(mesaj)
        self.olay(olaylar.hata(mesaj, tur))
        if self._tur_aktif:
            self._tur_aktif = False
            self.olay(olaylar.tur_bitti("hata", hata_turu=tur, mesaj=mesaj))

    # --- yaşam döngüsü ---
    def baslat(self) -> None:
        self._surec = AltSurec(self._argv(), self.cwd)
        self._surec.baslat()
        self._okuyucu = threading.Thread(target=self._oku, daemon=True)
        self._okuyucu.start()
        try:
            self._istek("initialize", {"clientInfo": {"name": "isci-studyo", "version": SURUM}})
            self._yaz({"method": "initialized"})
            sandbox, politika = _MOD_ESLEME[self.mod]
            if self.devam:
                # Mod açıkça verilir: yoksa codex kullanıcının ~/.codex/config.toml varsayılanını kullanır
                # (danger-full-access olabilir). İlk tur da politikayı taşısın.
                sonuc = self._istek("thread/resume", {"threadId": self.devam, "cwd": self.cwd, "sandbox": sandbox,
                                                      "approvalPolicy": politika, "approvalsReviewer": "user"})
                self._mod_yeni = True
            else:
                p = {"cwd": self.cwd, "sandbox": sandbox, "approvalPolicy": politika, "approvalsReviewer": "user"}
                if self.onsoz:
                    p["developerInstructions"] = self.onsoz
                if self.model:
                    p["model"] = self.model
                sonuc = self._istek("thread/start", p)
        except SurucuHatasi as e:
            if e.hata_turu == "protokol" or "kapandı" in e.mesaj:
                ek = self._surec.stderr_son(500)
                if ek:
                    tur = hata_siniflandir(ek)
                    self.kapat()
                    raise SurucuHatasi(tur, ek) from e
            self.kapat()
            raise
        if self.devam and not (sonuc.get("thread") or {}).get("id"):
            sonuc = {"thread": {"id": self.devam}}
        self._thread_yaniti(sonuc)

    def _thread_yaniti(self, sonuc: dict) -> None:
        kimlik = (sonuc.get("thread") or {}).get("id") or self._thread_id
        self._thread_id = kimlik
        self.olay(olaylar.model_oturumu(kimlik))

    def gonder(self, metin: str) -> None:
        p = {"threadId": self._thread_id, "input": [{"type": "text", "text": metin}]}
        if self._mod_yeni:
            sandbox, politika = _MOD_ESLEME[self.mod]
            p["approvalPolicy"] = politika
            p["sandboxPolicy"] = dict(_SANDBOX_POLITIKASI[sandbox])
        self._tur_aktif = True
        try:
            sonuc = self._istek("turn/start", p)
        except SurucuHatasi:
            self._tur_aktif = False
            raise
        self._tur_id = (sonuc.get("turn") or {}).get("id") or self._tur_id

    def yonlendir(self, metin: str) -> bool:
        """`turn/steer` {threadId, input, expectedTurnId}: tur hâlâ bu kimlikle sürüyorsa girdi o tura eklenir.
        Tur bitmişse ya da steer kabul edilmezse (ör. /review, /compact) False: servis geri dönüş yolunu kullanır."""
        if not self._tur_aktif or not self._tur_id or not self._thread_id:
            return False
        try:
            self._istek("turn/steer", {"threadId": self._thread_id, "input": [{"type": "text", "text": metin}],
                                       "expectedTurnId": self._tur_id})
        except SurucuHatasi:
            return False
        return True

    def onay_cevapla(self, kimlik: str, karar: str) -> None:
        if karar not in _KARAR:
            raise ValueError(f"geçersiz karar: {karar!r} (olabilir: {tuple(_KARAR)})")
        with self._kilit:
            bek = self._onaylar.pop(str(kimlik), None)
        if bek is None:  # bilinmeyen ya da zaten cevaplanmış
            return
        rpc_id, yontem, params = bek
        # "oturum_boyu" codex'e oturum kapsamı olarak verilmez: `_meta.persist:"session"` aracı her argümanla,
        # `scope:"session"` izni tur dışında da onaylardı. Stüdyo kendi önbelleğinde (tam girdi anahtarıyla)
        # kararı hatırlar; codex'e yalnız bu çağrı / bu tur için kabul gider.
        if yontem == "mcpServer/elicitation/request":
            if karar == "red":
                sonuc = {"action": "decline", "content": None}
            else:
                sonuc = {"action": "accept", "content": {}}
        elif yontem == "item/permissions/requestApproval":
            if karar == "red":
                sonuc = {"permissions": {}, "scope": "turn"}
            else:
                sonuc = {"permissions": params.get("permissions") or {}, "scope": "turn"}
        else:
            sonuc = {"decision": _KARAR[karar]}
        self._yaz({"id": rpc_id, "result": sonuc})

    def durdur(self) -> None:
        if not self._tur_aktif or not self._tur_id:
            return
        try:
            self._istek("turn/interrupt", {"threadId": self._thread_id, "turnId": self._tur_id})
        except SurucuHatasi:
            pass

    def mod_degistir(self, mod: str) -> None:
        if mod not in _MOD_ESLEME:
            raise ValueError(f"geçersiz mod: {mod!r}")
        self.mod = mod
        self._mod_yeni = True

    def canli(self) -> bool:
        return not self._kapaniyor and surec_canli(self._surec)

    def kota_oku(self) -> dict:
        sonuc = self._istek("account/rateLimits/read", None)
        olay = _kota_olayi(sonuc.get("rateLimits"))
        self.olay(olay)
        return olay

    def kapat(self) -> None:
        self._kapaniyor = True
        if self._surec:
            self._surec.kapat()

    # --- sunucudan gelenler ---
    def _mesaj(self, m: dict) -> None:
        yontem = m.get("method")
        if yontem is None:
            bek = self._bekleyenler.pop(m.get("id"), None)
            if bek is not None:
                bek["yanit"] = m
                bek["olay"].set()
            return
        params = m.get("params") or {}
        if "id" in m:
            self._sunucu_istegi(m["id"], yontem, params)
            return
        if yontem == "item/agentMessage/delta":
            if params.get("delta"):
                self.olay(olaylar.metin_parca(params["delta"]))
        elif yontem in ("item/started", "item/completed"):
            self._ogeyi_isle(yontem == "item/started", params.get("item") or {})
        elif yontem == "account/rateLimits/updated":
            self.olay(_kota_olayi(params.get("rateLimits")))
        elif yontem == "turn/started":
            self._tur_id = (params.get("turn") or {}).get("id") or self._tur_id
            self._tur_aktif = True
        elif yontem == "turn/completed":
            self._tur_bitti(params.get("turn") or {})
        elif yontem == "error":
            if not params.get("willRetry"):
                e = params.get("error") or {}
                mesaj = e.get("message") or "codex hatası"
                self.olay(olaylar.hata(mesaj, _hata_turu(e)))

    def _mcp_onayi(self, rpc_id, params: dict) -> None:
        """MCP araç izni `mcpServer/elicitation/request` (_meta.codex_approval_kind == mcp_tool_call) gelir."""
        meta = params.get("_meta") or {}
        sunucu, arac = params.get("serverName") or "", meta.get("tool_name") or ""
        kimlik = str(rpc_id)
        with self._kilit:
            self._onaylar[kimlik] = (rpc_id, "mcpServer/elicitation/request", params)
        girdi = meta.get("tool_params") if isinstance(meta.get("tool_params"), dict) else {}
        # ad/ozet Claude ile aynı biçimde: mcp__<sunucu>__<araç> (onay kuralları tek biçime bakar)
        self.olay(olaylar.onay_iste(kimlik, "mcp", f"mcp__{sunucu}__{arac}", girdi, ["izin", "oturum_boyu", "red"]))

    def _sunucu_istegi(self, rpc_id, yontem: str, params: dict) -> None:
        if (yontem == "mcpServer/elicitation/request"
                and (params.get("_meta") or {}).get("codex_approval_kind") == "mcp_tool_call"):
            self._mcp_onayi(rpc_id, params)
            return
        ad = _ONAY_YONTEMLERI.get(yontem)
        if ad is None:
            self._yaz({"id": rpc_id, "error": {"code": -32601, "message": f"desteklenmiyor: {yontem}"}})
            return
        kimlik = str(rpc_id)
        with self._kilit:
            self._onaylar[kimlik] = (rpc_id, yontem, params)
        komut, yollar = None, None
        if ad == "komut":
            komut = _ic_komut(params.get("command"))
            ozet = params.get("command") or ""
        elif ad == "duzenle":
            yollar = self._dosyalar.get(params.get("itemId"))
            ozet = ", ".join(yollar) if yollar else (params.get("reason") or params.get("grantRoot") or "dosya değişikliği")
        else:
            ozet = params.get("reason") or "ek izin"
        self.olay(olaylar.onay_iste(kimlik, ad, ozet, params, ["izin", "oturum_boyu", "red"],
                                    komut=komut, yollar=yollar))

    def _ogeyi_isle(self, basladi: bool, oge: dict) -> None:
        tur = oge.get("type")
        if tur == "agentMessage":
            if not basladi and oge.get("text"):
                asama = "ara" if oge.get("phase") == "commentary" else "yanit"
                self.olay(olaylar.metin(oge["text"], asama))
        elif tur == "commandExecution":
            durum = "basladi" if basladi else ("hata" if oge.get("status") in ("failed", "declined") else "bitti")
            self.olay(olaylar.arac(oge.get("id"), "komut", oge.get("command") or "", durum,
                                   girdi={"command": oge.get("command"), "cwd": oge.get("cwd")},
                                   cikti=oge.get("aggregatedOutput")))
        elif tur == "mcpToolCall":
            durum = "basladi" if basladi else ("hata" if oge.get("status") == "failed" else "bitti")
            ozet = f"mcp__{oge.get('server')}__{oge.get('tool')}"
            cikti = None
            if not basladi:
                parcalar = (oge.get("result") or {}).get("content") or []
                cikti = "".join(b.get("text", "") for b in parcalar if isinstance(b, dict)) or \
                    ((oge.get("error") or {}).get("message"))
            self.olay(olaylar.arac(oge.get("id"), "mcp", ozet, durum,
                                   girdi=oge.get("arguments") if isinstance(oge.get("arguments"), dict) else None,
                                   cikti=cikti))
        elif tur == "fileChange":
            dosyalar = [c.get("path") for c in oge.get("changes") or [] if isinstance(c, dict) and c.get("path")]
            self._dosyalar[oge.get("id")] = dosyalar
            durum = "basladi" if basladi else ("hata" if oge.get("status") in ("failed", "declined") else "bitti")
            self.olay(olaylar.arac(oge.get("id"), "duzenle", ", ".join(dosyalar) or "dosya değişikliği", durum,
                                   dosyalar=dosyalar))

    def _tur_bitti(self, tur: dict) -> None:
        self._tur_aktif = False
        durum = tur.get("status")
        if durum == "completed":
            self.olay(olaylar.tur_bitti("tamam"))
        elif durum == "interrupted":
            self.olay(olaylar.tur_bitti("durduruldu"))
        else:
            e = tur.get("error") or {}
            self.olay(olaylar.tur_bitti("hata", hata_turu=_hata_turu(e), mesaj=e.get("message") or "tur başarısız"))


SURUCU = CodexSurucu
