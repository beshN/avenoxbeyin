"""Claude sürücüsü: `claude -p` stream-json + stdio onay (--permission-prompt-tool stdio)."""
import json
import os
import tempfile
import threading
import uuid

from studyo import olaylar
from studyo.surec import AltSurec
from studyo.surucu import MODLAR, Surucu, SurucuHatasi, hata_siniflandir, mcp_nesne, surec_canli

_MOD_ESLEME = {"plan": "plan", "onayli": "manual", "otonom": "acceptEdits", "tam": "bypassPermissions"}
_ARAC_ESLEME = {
    "Read": "oku", "Write": "yaz", "Edit": "duzenle", "MultiEdit": "duzenle", "NotebookEdit": "duzenle",
    "Bash": "komut", "Grep": "ara", "Glob": "ara", "WebFetch": "web", "WebSearch": "web",
}
_INIT_ZAMANI = 10
# Yönlendirme mesajı CLI'ye ulaştı ama tur, mesaj alınmadan bittiyse CLI onu kendi başına yeni bir turda işler
# (ikinci bir `result` gelir). Yönlendirmeli turun `result`u bu kadar bekletilir: arada yeni etkinlik gelirse tur
# sürüyor sayılır, gelmezse bekletilen tur sonu yayımlanır.
_YONLENDIRME_BEKLEME = 5.0
_ETKINLIK_TURLERI = ("system", "stream_event", "assistant", "user", "control_request")


def arac_adi(ad: str) -> str:
    if ad.startswith("mcp__"):
        return "mcp"
    return _ARAC_ESLEME.get(ad, "diger")


class ClaudeSurucu(Surucu):
    # stream-json girdisi tur sürerken de kullanıcı mesajı kabul eder; `priority: "next"` mesajı çalışan tura katar
    # (CLI bir sonraki araç sınırında alır), tur kesilmez.
    YONLENDIRME = "yerel"

    def __init__(self, *, izinli_araclar: list | None = None, **kw):
        super().__init__(**kw)
        self.izinli_araclar = list(izinli_araclar or [])
        self._surec: AltSurec | None = None
        self._okuyucu: threading.Thread | None = None
        self._init_olay = threading.Event()
        self._init_hata: str | None = None
        self._kapali = False
        self._durduruldu = False
        self._bekleyen: dict = {}      # onay request_id -> input
        self._araclar: dict = {}       # tool_use_id -> (ad, ozet)
        self._kilit = threading.Lock()
        self._mcp_dosya: str | None = None
        self._onsoz_dosya: str | None = None
        self._tur_aktif = False
        self._yonlendirme = 0            # bu turda gönderilen yönlendirme sayısı
        self._bekletilen: dict | None = None   # yönlendirmeli turun bekletilen tur_bitti olayı
        self._bekleme: threading.Timer | None = None
        self._bekleme_kilit = threading.Lock()

    # -- komut satırı -------------------------------------------------------
    def _argv_olustur(self) -> list:
        taban = list(self.argv) if self.argv else ["claude"]
        a = taban + ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                     "--include-partial-messages", "--permission-prompt-tool", "stdio",
                     "--permission-mode", _MOD_ESLEME[self.mod],
                     "--allow-dangerously-skip-permissions"]  # oturum içinde "tam"a geçilebilsin
        if self.devam:
            a += ["--resume", self.devam]
        if self.model:
            a += ["--model", self.model]
        if self.onsoz:
            # Çok satırlı önsöz argv'ye girmez: Windows'ta npm claude.cmd sarmalayıcısı cmd.exe'den geçer,
            # satır sonunda keser ve " & | % ile komut enjeksiyonuna açıktır. Dosyadan okunur.
            if self._onsoz_dosya is None:
                fd, self._onsoz_dosya = tempfile.mkstemp(prefix="isci-onsoz-", suffix=".md")
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                    f.write(self.onsoz)
            a += ["--append-system-prompt-file", self._onsoz_dosya]
        if self.mcp:
            if self._mcp_dosya is None:
                fd, self._mcp_dosya = tempfile.mkstemp(prefix="isci-mcp-", suffix=".json")
                m = mcp_nesne(self.mcp)
                sunucu = {"type": "stdio", "command": m["command"], "args": m["args"], "env": m["env"]}
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump({"mcpServers": {m["ad"]: sunucu}}, f, ensure_ascii=False)
            a += ["--mcp-config", self._mcp_dosya]
        if self.izinli_araclar:
            a += ["--allowedTools", ",".join(self.izinli_araclar)]
        return a

    # -- yaşam döngüsü --------------------------------------------------------
    def baslat(self) -> None:
        self._surec = AltSurec(self._argv_olustur(), self.cwd)
        self._surec.baslat()  # kurulu değilse SurucuHatasi
        self._okuyucu = threading.Thread(target=self._oku, daemon=True)
        self._okuyucu.start()
        self._yaz({"type": "control_request", "request_id": "init-1", "request": {"subtype": "initialize"}})
        if not self._init_olay.wait(_INIT_ZAMANI) or self._init_hata:
            mesaj = self._init_hata or "Claude başlatma cevabı gelmedi (initialize)"
            tur = hata_siniflandir(mesaj) if self._init_hata else "protokol"
            self.olay(olaylar.hata(mesaj, tur))
            self.kapat()
            raise SurucuHatasi(tur, mesaj)

    def _yaz(self, o: dict) -> None:
        with self._kilit:
            try:
                self._surec.yaz_satir(json.dumps(o, ensure_ascii=False))
            except (OSError, ValueError) as e:
                raise SurucuHatasi("protokol", f"Claude'a yazılamadı: {e}") from e

    def _oku(self) -> None:
        try:
            for satir in self._surec.satirlar():
                satir = satir.strip()
                if not satir:
                    continue
                try:
                    o = json.loads(satir)
                except ValueError:
                    continue
                if isinstance(o, dict):
                    try:
                        self._satir_isle(o)
                    except Exception as e:  # tek satır akışı öldürmesin
                        self.olay(olaylar.hata(f"olay işlenemedi: {e}", "protokol"))
        except (OSError, ValueError):
            pass
        if not self._kapali:
            ek = self._surec.stderr_son()
            mesaj = ek or "Claude süreci beklenmedik şekilde kapandı"
            if not self._init_olay.is_set():
                self._init_hata = mesaj
                self._init_olay.set()
            else:
                self._bekletileni_birak(yayinla=False)
                tur = hata_siniflandir(ek)
                self.olay(olaylar.hata(mesaj, tur))
                if self._tur_aktif:  # result satırı hiç gelmeyecek: tur hata ile biter
                    self._tur_aktif = False
                    self.olay(olaylar.tur_bitti("hata", hata_turu=tur, mesaj=mesaj))

    # -- ayrıştırıcı ------------------------------------------------------------
    def _satir_isle(self, o: dict) -> None:
        tur = o.get("type")
        if tur in _ETKINLIK_TURLERI and self._bekletilen is not None:
            self._bekletileni_birak(yayinla=False)  # CLI yönlendirmeyi yeni turda işliyor: tur sürüyor
        if tur == "control_response":
            if o.get("response", {}).get("request_id") == "init-1":
                self._init_olay.set()
        elif tur == "system":
            if o.get("subtype") == "init" and o.get("session_id"):
                self.olay(olaylar.model_oturumu(o["session_id"]))
        elif tur == "stream_event":
            d = (o.get("event") or {}).get("delta") or {}
            if (o.get("event") or {}).get("type") == "content_block_delta" and d.get("type") == "text_delta":
                if d.get("text"):
                    self.olay(olaylar.metin_parca(d["text"]))
        elif tur == "assistant":
            for blok in (o.get("message") or {}).get("content") or []:
                if not isinstance(blok, dict):
                    continue
                if blok.get("type") == "text" and blok.get("text"):
                    self.olay(olaylar.metin(blok["text"]))
                elif blok.get("type") == "tool_use":
                    self._arac_basladi(blok)
        elif tur == "user":
            icerik = (o.get("message") or {}).get("content")
            if isinstance(icerik, list):
                for blok in icerik:
                    if isinstance(blok, dict) and blok.get("type") == "tool_result":
                        self._arac_bitti(blok)
        elif tur == "control_request":
            r = o.get("request") or {}
            if r.get("subtype") == "can_use_tool":
                self._onay_istendi(o.get("request_id"), r)
        elif tur == "rate_limit_event":
            self._kota(o.get("rate_limit_info") or {})
        elif tur == "result":
            self._sonuc(o)

    def _arac_basladi(self, blok: dict) -> None:
        ad = arac_adi(blok.get("name", ""))
        girdi = blok.get("input") if isinstance(blok.get("input"), dict) else {}
        ozet = girdi.get("file_path") or girdi.get("command") or girdi.get("pattern") or blok.get("name", "")
        ozet = str(ozet)
        dosya = girdi.get("file_path") or girdi.get("notebook_path")
        # bitti olayı da yazılan dosyayı taşısın (sağ panel değişikliğe geçer); okuma araçları taşımaz.
        self._araclar[blok.get("id")] = (ad, ozet, [dosya] if dosya and ad in ("yaz", "duzenle") else None)
        self.olay(olaylar.arac(blok.get("id"), ad, ozet, "basladi", girdi=girdi,
                               dosyalar=[dosya] if dosya else None))

    def _arac_bitti(self, blok: dict) -> None:
        kimlik = blok.get("tool_use_id")
        ad, ozet, dosyalar = self._araclar.get(kimlik, ("diger", "", None))
        cikti = blok.get("content")
        if isinstance(cikti, list):
            cikti = "".join(b.get("text", "") for b in cikti if isinstance(b, dict))
        self.olay(olaylar.arac(kimlik, ad, ozet, "hata" if blok.get("is_error") else "bitti",
                               cikti=cikti if isinstance(cikti, str) else None, dosyalar=dosyalar))

    def _onay_istendi(self, kimlik: str, r: dict) -> None:
        girdi = r.get("input") if isinstance(r.get("input"), dict) else {}
        with self._kilit:
            self._bekleyen[kimlik] = girdi
        ad = arac_adi(r.get("tool_name", ""))
        komut = girdi.get("command") if ad == "komut" and isinstance(girdi.get("command"), str) else None
        yollar = [girdi[k] for k in ("file_path", "notebook_path") if isinstance(girdi.get(k), str) and girdi[k]]
        # Özet onaylanan şeyi göstersin: komut ya da yol; modelin `description`ı yalnız son çare.
        ozet = komut or (yollar[0] if yollar else None) or r.get("description") or r.get("tool_name") or ""
        self.olay(olaylar.onay_iste(kimlik, ad, ozet, girdi, ["izin", "oturum_boyu", "red"],
                                    komut=komut, yollar=yollar))

    def _kota(self, bilgi: dict) -> None:
        p = bilgi.get("unifiedWindows") or {}

        def pencere(a):
            if not isinstance(a, dict) or a.get("utilization") is None:
                return None
            return {"kullanilan": round(a["utilization"] * 100, 1), "sifirlanma": a.get("resetsAt")}

        self.olay(olaylar.kota("claude", bes_saat=pencere(p.get("five_hour")), haftalik=pencere(p.get("seven_day"))))

    def _sonuc(self, o: dict) -> None:
        kullanim = o.get("usage")
        durduruldu, self._durduruldu = self._durduruldu, False
        yonlendirme, self._yonlendirme = self._yonlendirme, 0
        if durduruldu:
            bitis = olaylar.tur_bitti("durduruldu", kullanim=kullanim)
        elif o.get("is_error") or o.get("error"):
            mesaj = str(o.get("result") or o.get("error") or o.get("subtype") or "hata")
            bitis = olaylar.tur_bitti("hata", kullanim=kullanim, hata_turu=hata_siniflandir(mesaj), mesaj=mesaj)
        else:
            bitis = olaylar.tur_bitti("tamam", kullanim=kullanim)
        if yonlendirme and bitis["durum"] == "tamam" and not self._kapali:
            # Yönlendirme tura katılmadan tur bittiyse CLI onu ayrı bir turda işler: tur sonu bekletilir.
            with self._bekleme_kilit:
                self._bekletilen = bitis
                self._bekleme = threading.Timer(_YONLENDIRME_BEKLEME, self._bekletileni_birak)
                self._bekleme.daemon = True
                self._bekleme.start()
            return
        self._tur_aktif = False
        self.olay(bitis)

    def _bekletileni_birak(self, yayinla: bool = True) -> None:
        with self._bekleme_kilit:
            bitis, self._bekletilen = self._bekletilen, None
            zamanlayici, self._bekleme = self._bekleme, None
        if zamanlayici is not None:
            zamanlayici.cancel()
        if bitis is not None and yayinla and not self._kapali:
            self._tur_aktif = False
            self.olay(bitis)

    # -- sürücü arayüzü ---------------------------------------------------------
    def gonder(self, metin: str) -> None:
        self._durduruldu = False
        self._tur_aktif = True
        try:
            self._yaz({"type": "user", "message": {"role": "user", "content": metin}})
        except SurucuHatasi:
            self._tur_aktif = False
            raise

    def yonlendir(self, metin: str) -> bool:
        """Çalışan tura kullanıcı mesajı ekler (`priority: "next"`); tur sürmüyorsa False."""
        if self._kapali or not self._tur_aktif:
            return False
        self._yaz({"type": "user", "message": {"role": "user", "content": metin}, "priority": "next"})
        self._yonlendirme += 1
        return True

    def canli(self) -> bool:
        return not self._kapali and surec_canli(self._surec)

    def onay_cevapla(self, kimlik: str, karar: str) -> None:
        with self._kilit:
            girdi = self._bekleyen.pop(kimlik, None)
        if girdi is None:
            return  # bilinmeyen/tekrarlı cevap yok sayılır
        if karar in ("izin", "oturum_boyu"):
            yanit = {"behavior": "allow", "updatedInput": girdi}
        else:
            yanit = {"behavior": "deny", "message": "Kullanıcı reddetti"}
        self._yaz({"type": "control_response",
                   "response": {"subtype": "success", "request_id": kimlik, "response": yanit}})

    def durdur(self) -> None:
        if self._bekletilen is not None:  # yönlendirme sonrası bekleme: tur sona ermiş sayılır
            self._bekletileni_birak(yayinla=False)
            self._tur_aktif = False
            self.olay(olaylar.tur_bitti("durduruldu"))
        self._durduruldu = True
        self._yaz({"type": "control_request", "request_id": f"durdur-{uuid.uuid4().hex[:8]}",
                   "request": {"subtype": "interrupt"}})

    def mod_degistir(self, mod: str) -> None:
        if mod not in MODLAR:
            raise ValueError(f"geçersiz mod: {mod!r} (olabilir: {MODLAR})")
        self.mod = mod
        self._yaz({"type": "control_request", "request_id": f"mod-{uuid.uuid4().hex[:8]}",
                   "request": {"subtype": "set_permission_mode", "mode": _MOD_ESLEME[mod]}})

    def kapat(self) -> None:
        self._kapali = True
        self._bekletileni_birak(yayinla=False)
        if self._surec is not None:
            self._surec.kapat()
        if self._mcp_dosya:
            try:
                os.unlink(self._mcp_dosya)
            except OSError:
                pass
            self._mcp_dosya = None
        if self._onsoz_dosya:
            try:
                os.unlink(self._onsoz_dosya)
            except OSError:
                pass
            self._onsoz_dosya = None


SURUCU = ClaudeSurucu
