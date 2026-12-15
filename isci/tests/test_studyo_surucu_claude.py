"""Claude sürücüsü: kayıt ayrıştırma, argv, onay, durdur, UTF-8."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import olaylar  # noqa: E402
from studyo.surucu import surucu_olustur  # noqa: E402
from studyo.surucu_claude import ClaudeSurucu, SURUCU  # noqa: E402

SAHTE = str(KOK / "tests" / "fixtures" / "sahte_claude_akis.py")
KAYIT = KOK / "tests" / "fixtures" / "protokol" / "claude_onay.jsonl"


class Toplayici:
    def __init__(self):
        self.olaylar = []
        self._k = threading.Condition()

    def __call__(self, o):
        olaylar.dogrula(o)
        with self._k:
            self.olaylar.append(o)
            self._k.notify_all()

    def bekle(self, kosul, zaman=10):
        son = time.time() + zaman
        with self._k:
            while True:
                for o in self.olaylar:
                    if kosul(o):
                        return o
                kalan = son - time.time()
                if kalan <= 0:
                    self.fail_msg = self.olaylar
                    return None
                self._k.wait(kalan)


class ClaudeTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.d.name, "log.jsonl")
        self.surucular = []
        self.addCleanup(self.d.cleanup)

    def _yap(self, senaryo="metin", mod="onayli", **kw):
        os.environ["FAKE_LOG"] = self.log
        os.environ["FAKE_SENARYO"] = senaryo
        self.addCleanup(lambda: (os.environ.pop("FAKE_LOG", None), os.environ.pop("FAKE_SENARYO", None)))
        t = Toplayici()
        s = ClaudeSurucu(cwd=self.d.name, mod=mod, onsoz="", olay=t, argv=[sys.executable, SAHTE], **kw)
        self.surucular.append(s)
        self.addCleanup(s.kapat)
        return s, t

    def _log(self):
        with open(self.log, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    def test_fabrika(self):
        self.assertIs(SURUCU, ClaudeSurucu)
        s = surucu_olustur("claude", cwd=".", mod="plan", onsoz="", olay=lambda o: None)
        self.assertIsInstance(s, ClaudeSurucu)

    def test_kayit_ayrisma(self):
        t = Toplayici()
        s = ClaudeSurucu(cwd=".", mod="onayli", onsoz="", olay=t)
        for satir in KAYIT.read_text(encoding="utf-8").splitlines():
            if satir.startswith("<< "):
                s._satir_isle(json.loads(satir[3:]))
        tur = [o["tur"] for o in t.olaylar]
        for beklenen in ("model_oturumu", "onay_iste", "arac", "kota", "tur_bitti"):
            self.assertIn(beklenen, tur)
        self.assertLess(tur.index("model_oturumu"), tur.index("onay_iste"))
        self.assertEqual(tur[-1], "tur_bitti")
        onay = next(o for o in t.olaylar if o["tur"] == "onay_iste")
        self.assertEqual(onay["ad"], "yaz")
        self.assertEqual(onay["secenekler"], ["izin", "oturum_boyu", "red"])
        self.assertEqual(onay["ayrinti"]["content"], "selam")
        k = next(o for o in t.olaylar if o["tur"] == "kota")
        self.assertEqual(k["haftalik"]["kullanilan"], 95)
        self.assertEqual(k["bes_saat"]["kullanilan"], 58)
        self.assertEqual(k["haftalik"]["sifirlanma"], 1797238800)
        self.assertEqual(t.olaylar[-1]["durum"], "tamam")
        parca = [o for o in t.olaylar if o["tur"] == "metin_parca"]
        self.assertTrue(parca and parca[0]["metin"] == "tamam")
        self.assertTrue(any(o["tur"] == "metin" and o["metin"] == "tamam" for o in t.olaylar))
        # araç: basladi (assistant tool_use) ve bitti (tool_result)
        durumlar = [o["durum"] for o in t.olaylar if o["tur"] == "arac"]
        self.assertEqual(durumlar, ["basladi", "bitti"])

    def test_arac_eslemesi(self):
        t = Toplayici()
        s = ClaudeSurucu(cwd=".", mod="plan", onsoz="", olay=t)
        for i, ad in enumerate(["Read", "Edit", "Bash", "Grep", "WebSearch", "mcp__x__y", "Garip"]):
            s._satir_isle({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": f"t{i}", "name": ad, "input": {"file_path": "a.txt"}}]}})
        self.assertEqual([o["ad"] for o in t.olaylar],
                         ["oku", "duzenle", "komut", "ara", "web", "mcp", "diger"])
        self.assertEqual(t.olaylar[0]["dosyalar"], ["a.txt"])

    def test_hata_siniflari(self):
        t = Toplayici()
        s = ClaudeSurucu(cwd=".", mod="plan", onsoz="", olay=t)
        s._satir_isle({"type": "result", "is_error": True, "result": "Usage limit reached", "usage": {}})
        s._satir_isle({"type": "result", "is_error": True, "result": "Not logged in", "usage": {}})
        s._satir_isle({"type": "result", "is_error": True, "result": "bilinmeyen", "usage": {}})
        self.assertEqual([o["hata_turu"] for o in t.olaylar], ["kota", "giris", "diger"])
        self.assertTrue(all(o["durum"] == "hata" for o in t.olaylar))

    def test_argv_tam_yetki(self):
        a = ClaudeSurucu(cwd=".", mod="tam", onsoz="", olay=lambda o: None)._argv_olustur()
        self.assertEqual(a[a.index("--permission-mode") + 1], "bypassPermissions")
        self.assertIn("--allow-dangerously-skip-permissions", a)

    def test_argv_modlar(self):
        for mod, m in (("plan", "plan"), ("onayli", "manual"), ("otonom", "acceptEdits")):
            s = ClaudeSurucu(cwd=".", mod=mod, onsoz="", olay=lambda o: None)
            a = s._argv_olustur()
            self.assertEqual(a[0], "claude")
            self.assertEqual(a[a.index("--permission-mode") + 1], m)
            self.assertEqual(a[a.index("--permission-prompt-tool") + 1], "stdio")
            for yasak in ("--dangerously-skip-permissions", "bypassPermissions"):
                self.assertNotIn(yasak, a)
            self.assertNotIn("--resume", a)
        s = ClaudeSurucu(cwd=".", mod="plan", onsoz="ÖNSÖZ", olay=lambda o: None, devam="abc", model="opus")
        a = s._argv_olustur()
        self.assertEqual(a[a.index("--resume") + 1], "abc")
        self.assertEqual(a[a.index("--model") + 1], "opus")
        with open(a[a.index("--append-system-prompt-file") + 1], encoding="utf-8") as f:
            self.assertEqual(f.read(), "ÖNSÖZ")
        s.kapat()
        for bayrak in ("-p", "--input-format", "--output-format", "--verbose", "--include-partial-messages"):
            self.assertIn(bayrak, a)

    def test_argv_sahte_ile_gercekten_gider(self):
        s, t = self._yap(mod="otonom", devam="xyz")
        s.baslat()
        arg = self._log()[0]["argv"]
        self.assertEqual(arg[arg.index("--permission-mode") + 1], "acceptEdits")
        self.assertEqual(arg[arg.index("--resume") + 1], "xyz")
        self.assertEqual(self._log()[1]["alinan"]["request"]["subtype"], "initialize")
        self.assertEqual(self._log()[1]["alinan"]["request_id"], "init-1")

    def test_metin_senaryosu(self):
        s, t = self._yap("metin")
        s.baslat()
        s.gonder("selam")
        self.assertTrue(t.bekle(lambda o: o["tur"] == "tur_bitti"))
        self.assertTrue(t.bekle(lambda o: o["tur"] == "model_oturumu" and o["kimlik"] == "sahte-oturum-1"))
        self.assertEqual("".join(o["metin"] for o in t.olaylar if o["tur"] == "metin_parca"), "merhaba")

    def _onay(self, karar):
        s, t = self._yap("onay")
        s.baslat()
        s.gonder("merhaba.txt yaz")
        onay = t.bekle(lambda o: o["tur"] == "onay_iste")
        self.assertIsNotNone(onay)
        s.onay_cevapla(onay["kimlik"], karar)
        self.assertTrue(t.bekle(lambda o: o["tur"] == "tur_bitti"))
        yanit = next(x["alinan"] for x in self._log()
                     if x.get("alinan", {}).get("type") == "control_response")
        return yanit, os.path.exists(os.path.join(self.d.name, "merhaba.txt")), s, onay

    def test_onay_izin(self):
        yanit, var, s, onay = self._onay("izin")
        self.assertTrue(var)
        self.assertEqual(yanit["response"]["subtype"], "success")
        self.assertEqual(yanit["response"]["request_id"], "onay-1")
        self.assertEqual(yanit["response"]["response"]["behavior"], "allow")
        self.assertEqual(yanit["response"]["response"]["updatedInput"], onay["ayrinti"])

    def test_onay_red(self):
        yanit, var, s, _ = self._onay("red")
        self.assertFalse(var)
        self.assertEqual(yanit["response"]["response"]["behavior"], "deny")
        self.assertIn("message", yanit["response"]["response"])
        # bilinmeyen kimlik yok sayılır
        s.onay_cevapla("yok", "izin")

    def test_kota_senaryosu(self):
        s, t = self._yap("kota")
        s.baslat()
        s.gonder("x")
        b = t.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual((b["durum"], b["hata_turu"]), ("hata", "kota"))
        k = t.bekle(lambda o: o["tur"] == "kota")
        self.assertEqual(k["bes_saat"]["kullanilan"], 100)

    def test_durdur(self):
        s, t = self._yap("uzun")
        s.baslat()
        s.gonder("uzun")
        self.assertTrue(t.bekle(lambda o: o["tur"] == "metin_parca"))
        s.durdur()
        b = t.bekle(lambda o: o["tur"] == "tur_bitti", 10)
        self.assertEqual(b["durum"], "durduruldu")
        self.assertTrue(any(x.get("alinan", {}).get("request", {}).get("subtype") == "interrupt"
                            for x in self._log()))

    def test_mod_degistir(self):
        s, t = self._yap("metin")
        s.baslat()
        s.mod_degistir("plan")
        son = time.time() + 5
        while time.time() < son:
            a = [x["alinan"]["request"] for x in self._log() if x.get("alinan", {}).get("type") == "control_request"]
            if any(r["subtype"] == "set_permission_mode" for r in a):
                break
            time.sleep(0.05)
        r = next(r for r in a if r["subtype"] == "set_permission_mode")
        self.assertEqual(r["mode"], "plan")
        with self.assertRaises(ValueError):
            s.mod_degistir("tehlikeli")

    def test_utf8_mesaj(self):
        s, t = self._yap("metin")
        s.baslat()
        metin = "Kapak: 🎬 İşçi C:\\Users\\Ali Veli\\İşler"
        s.gonder(metin)
        self.assertTrue(t.bekle(lambda o: o["tur"] == "tur_bitti"))
        mesajlar = [x["alinan"]["message"]["content"] for x in self._log()
                    if x.get("alinan", {}).get("type") == "user"]
        self.assertEqual(mesajlar, [metin])

    def test_kurulu_degil(self):
        from studyo.surucu import SurucuHatasi
        s = ClaudeSurucu(cwd=self.d.name, mod="plan", onsoz="", olay=lambda o: None,
                         argv=["bu-program-yok-xyz"])
        with self.assertRaises(SurucuHatasi) as c:
            s.baslat()
        self.assertEqual(c.exception.hata_turu, "kurulu_degil")

    # -- MCP (Faz 2) ---------------------------------------------------------------
    MCP = {"ad": "isci-studyo", "command": "/bin/py", "args": ["/x/mcp_studyo.py"],
           "env": {"ISCI_STUDYO_OTURUM": "o1"}}

    def test_mcp_config_dosyasi(self):
        s = ClaudeSurucu(cwd=".", mod="onayli", onsoz="", olay=lambda o: None, mcp=self.MCP)
        argv = s._argv_olustur()
        yol = argv[argv.index("--mcp-config") + 1]
        self.addCleanup(s.kapat)
        veri = json.loads(Path(yol).read_text(encoding="utf-8"))
        self.assertEqual(veri, {"mcpServers": {"isci-studyo": {
            "type": "stdio", "command": "/bin/py", "args": ["/x/mcp_studyo.py"], "env": {"ISCI_STUDYO_OTURUM": "o1"}}}})
        self.assertEqual(s._argv_olustur().count("--mcp-config"), 1)  # tekrar: aynı dosya

    def test_mcp_dosyasi_kapat_sonrasi_silinir(self):
        s = ClaudeSurucu(cwd=".", mod="onayli", onsoz="", olay=lambda o: None, mcp=self.MCP)
        argv = s._argv_olustur()
        yol = argv[argv.index("--mcp-config") + 1]
        self.assertTrue(os.path.exists(yol))
        s.kapat()
        self.assertFalse(os.path.exists(yol))

    def test_mcp_yoksa_bayrak_yok(self):
        s = ClaudeSurucu(cwd=".", mod="onayli", onsoz="", olay=lambda o: None)
        self.assertNotIn("--mcp-config", s._argv_olustur())

    def test_gercek_kayit_mcp_izni(self):
        t = Toplayici()
        s = ClaudeSurucu(cwd=".", mod="onayli", onsoz="", olay=t)
        kayit = KOK / "tests" / "fixtures" / "protokol" / "claude_mcp.jsonl"
        for satir in kayit.read_text(encoding="utf-8").splitlines():
            if satir.startswith("<< "):
                try:
                    s._satir_isle(json.loads(satir[3:]))
                except ValueError:
                    pass
        onay = next(o for o in t.olaylar if o["tur"] == "onay_iste")
        self.assertEqual((onay["ad"], onay["ozet"], onay["ayrinti"]), ("mcp", "mcp__isci-studyo__yanki", {"metin": "merhaba"}))
        self.assertTrue(any(o["tur"] == "arac" and o["ad"] == "mcp" and o["cikti"] == "yanki: merhaba" for o in t.olaylar))


if __name__ == "__main__":
    unittest.main()
