"""Stüdyo agy (ACP) sürücüsü: sahte ACP CLI ile."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
SAHTE = str(Path(__file__).resolve().parent / "fixtures" / "sahte_agy_acp.py")

if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import olaylar  # noqa: E402
from studyo.surucu import SurucuHatasi, surucu_olustur  # noqa: E402
from studyo import surucu_agy  # noqa: E402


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
        with self._k:
            if not self._k.wait_for(lambda: any(kosul(o) for o in self.olaylar), zaman):
                raise AssertionError(f"olay gelmedi: {self.olaylar}")
            return next(o for o in self.olaylar if kosul(o))

    def tur(self, ad):
        return [o for o in self.olaylar if o["tur"] == ad]


class AgyTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.kayit = Path(self.d.name) / "kayit.jsonl"
        self.t = Toplayici()

    def kur(self, senaryo="metin", mod="onayli", onsoz="ÖNSÖZ", **kw):
        s = surucu_agy.AgySurucu(cwd=self.d.name, mod=mod, onsoz=onsoz, olay=self.t,
                                 argv=[sys.executable, SAHTE, senaryo, str(self.kayit)], **kw)
        self.addCleanup(s.kapat)
        s.baslat()
        return s

    def alinan(self):
        if not self.kayit.exists():
            return []
        return [json.loads(l) for l in self.kayit.read_text(encoding="utf-8").splitlines() if l]

    def yontemler(self, ad):
        return [m for m in self.alinan() if m.get("method") == ad]

    def test_fabrika_ve_ihrac(self):
        self.assertIs(surucu_agy.SURUCU, surucu_agy.AgySurucu)
        s = surucu_olustur("agy", cwd=self.d.name, mod="plan", onsoz="", olay=self.t)
        self.assertIsInstance(s, surucu_agy.AgySurucu)

    def test_kayit_ayrisma(self):
        self.kur()
        ilk = self.alinan()[0]
        self.assertEqual(ilk["method"], "initialize")
        self.assertEqual(ilk["params"]["protocolVersion"], 1)
        yeni = self.yontemler("session/new")[0]["params"]
        self.assertEqual(yeni["cwd"], self.d.name)
        self.assertEqual(yeni["mcpServers"], [])
        oturum = self.t.tur("model_oturumu")[0]
        self.assertEqual(oturum["kimlik"], "sahte-oturum-1")

    def test_devam_session_load(self):
        self.kur(devam="eski-oturum")
        yuk = self.yontemler("session/load")[0]["params"]
        self.assertEqual(yuk["sessionId"], "eski-oturum")
        self.assertEqual(yuk["cwd"], self.d.name)
        self.assertEqual(self.t.tur("model_oturumu")[0]["kimlik"], "eski-oturum")

    def test_mod_set_mode(self):
        for mod, beklenen in (("plan", "plan"), ("onayli", "default"), ("otonom", "accept-edits"), ("tam", "auto")):
            with self.subTest(mod=mod):
                self.kayit.unlink(missing_ok=True)
                s = self.kur(mod="onayli" if mod != "onayli" else "plan")
                s.mod_degistir(mod)
                modlar = [m["params"]["modeId"] for m in self.yontemler("session/set_mode")]
                self.assertEqual(modlar[-1], beklenen)
                self.assertEqual(self.yontemler("session/set_mode")[-1]["params"]["sessionId"], "sahte-oturum-1")
                s.kapat()

    def test_baslangic_modu(self):
        self.kur(mod="otonom")
        self.assertEqual(self.yontemler("session/set_mode")[0]["params"]["modeId"], "accept-edits")

    def test_model_secimi(self):
        self.kur(model="gemini-4-neon")
        c = self.yontemler("session/set_config_option")[0]["params"]
        self.assertEqual((c["configId"], c["value"]), ("model", "gemini-4-neon"))

    def test_metin_akisi(self):
        s = self.kur()
        s.gonder("merhaba")
        bitis = self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(bitis["durum"], "tamam")
        self.assertEqual("".join(o["metin"] for o in self.t.tur("metin_parca")), "yanıt: ÖNSÖZ\n\n---\n\nmerhaba")
        self.assertEqual(self.t.tur("metin")[0]["metin"], "yanıt: ÖNSÖZ\n\n---\n\nmerhaba")
        self.assertEqual(self.t.tur("metin")[0]["asama"], "yanit")
        self.assertEqual(bitis["kullanim"]["toplam"], 8)
        self.assertEqual(self.t.tur("kota"), [])

    def test_onsoz_ilk_mesajda(self):
        s = self.kur()
        s.gonder("bir")
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        s.gonder("iki")
        for _ in range(100):
            if len(self.yontemler("session/prompt")) == 2:
                break
            threading.Event().wait(0.05)
        p1, p2 = [m["params"]["prompt"][0]["text"] for m in self.yontemler("session/prompt")]
        self.assertEqual(p1, "ÖNSÖZ\n\n---\n\nbir")
        self.assertEqual(p2, "iki")

    def test_onsoz_bos(self):
        s = self.kur(onsoz="")
        s.gonder("bir")
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(self.yontemler("session/prompt")[0]["params"]["prompt"][0]["text"], "bir")

    def test_onay_dize_kimlik(self):
        s = self.kur("onay")
        s.gonder("çalıştır")
        o = self.t.bekle(lambda o: o["tur"] == "onay_iste")
        self.assertEqual(o["kimlik"], "oz-1")
        self.assertEqual(o["ad"], "komut")
        self.assertEqual(o["ozet"], "echo selam > merhaba.txt")  # toolSummary değil, komutun kendisi
        self.assertEqual(o["komut"], "echo selam > merhaba.txt")
        self.assertEqual(o["ayrinti"]["CommandLine"], "echo selam > merhaba.txt")
        self.assertEqual(o["secenekler"], ["izin", "oturum_boyu", "red"])
        s.onay_cevapla("oz-1", "izin")
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        cevap = [m for m in self.alinan() if "method" not in m and m.get("id") == "oz-1"][0]
        self.assertIsInstance(cevap["id"], str)
        self.assertEqual(cevap["result"], {"outcome": {"outcome": "selected", "optionId": "allow"}})
        self.assertEqual(self.t.tur("metin")[0]["metin"], "secim=allow")
        durumlar = [(a["kimlik"], a["durum"]) for a in self.t.tur("arac")]
        self.assertEqual(durumlar[0], ("c1", "basladi"))
        self.assertEqual(durumlar[-1], ("c1", "bitti"))

    def test_onay_red_ve_cift_cevap(self):
        s = self.kur("onay")
        s.gonder("x")
        self.t.bekle(lambda o: o["tur"] == "onay_iste")
        s.onay_cevapla("oz-1", "red")
        s.onay_cevapla("oz-1", "izin")  # ikinci cevap yok sayılır
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        cevaplar = [m for m in self.alinan() if "method" not in m and m.get("id") == "oz-1"]
        self.assertEqual(len(cevaplar), 1)
        self.assertEqual(cevaplar[0]["result"]["outcome"]["optionId"], "deny")
        self.assertEqual(self.t.tur("arac")[-1]["durum"], "hata")

    def test_oturum_boyu_allow_once_dusus(self):
        s = self.kur("onay")
        s.gonder("x")
        self.t.bekle(lambda o: o["tur"] == "onay_iste")
        s.onay_cevapla("oz-1", "oturum_boyu")  # allow_always yok → allow_once
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        cevap = [m for m in self.alinan() if "method" not in m and m.get("id") == "oz-1"][0]
        self.assertEqual(cevap["result"]["outcome"]["optionId"], "allow")

    def test_durdur(self):
        s = self.kur("uzun")
        s.gonder("uzun iş")
        self.t.bekle(lambda o: o["tur"] == "metin_parca")
        s.durdur()
        bitis = self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(bitis["durum"], "durduruldu")
        iptal = self.yontemler("session/cancel")[0]
        self.assertNotIn("id", iptal)  # bildirim
        self.assertEqual(iptal["params"]["sessionId"], "sahte-oturum-1")

    def test_utf8_mesaj(self):
        s = self.kur(onsoz="")
        mesaj = "İş 🎬 C:\\Users\\Ali Veli\\İşler\\Kanal"
        s.gonder(mesaj)
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(self.yontemler("session/prompt")[0]["params"]["prompt"][0]["text"], mesaj)
        self.assertEqual(self.t.tur("metin")[0]["metin"], "yanıt: " + mesaj)

    def test_kurulu_degil(self):
        s = surucu_agy.AgySurucu(cwd=self.d.name, mod="plan", onsoz="", olay=self.t, argv=["yok-boyle-agy-xyz", "acp"])
        with self.assertRaises(SurucuHatasi) as c:
            s.baslat()
        self.assertEqual(c.exception.hata_turu, "kurulu_degil")

    def test_surec_erken_olur(self):
        s = surucu_agy.AgySurucu(cwd=self.d.name, mod="plan", onsoz="", olay=self.t,
                                 argv=[sys.executable, "-c", "import sys; sys.stderr.write('Please login first'); sys.exit(1)"])
        self.addCleanup(s.kapat)
        with self.assertRaises(SurucuHatasi) as c:
            s.baslat()
        self.assertEqual(c.exception.hata_turu, "giris")

    def test_tur_ortasi_cokus(self):
        s = surucu_agy.AgySurucu(cwd=self.d.name, mod="plan", onsoz="", olay=self.t,
                                 argv=[sys.executable, SAHTE, "uzun"])
        self.addCleanup(s.kapat)
        s.baslat()
        s.gonder("x")
        self.t.bekle(lambda o: o["tur"] == "metin_parca")
        s._surec.popen.kill()
        self.t.bekle(lambda o: o["tur"] == "hata")
        self.assertEqual(self.t.tur("tur_bitti")[-1]["durum"], "hata")

    # -- MCP (Faz 2) ---------------------------------------------------------------
    def test_session_new_mcp_servers_bicimi(self):
        self.kur(mcp={"ad": "isci-studyo", "command": "/bin/py", "args": ["/x/mcp_studyo.py"],
                      "env": {"ISCI_STUDYO_OTURUM": "o1", "PYTHONUTF8": "1"}})
        beklenen = [{"name": "isci-studyo", "command": "/bin/py", "args": ["/x/mcp_studyo.py"],
                     "env": [{"name": "ISCI_STUDYO_OTURUM", "value": "o1"}, {"name": "PYTHONUTF8", "value": "1"}]}]
        self.assertEqual(self.yontemler("session/new")[0]["params"]["mcpServers"], beklenen)

    def test_session_load_mcp_servers(self):
        self.kur(devam="eski-oturum", mcp={"ad": "isci-studyo", "command": "/bin/py", "args": [], "env": {}})
        yuk = self.yontemler("session/load")[0]["params"]
        self.assertEqual(yuk["mcpServers"], [{"name": "isci-studyo", "command": "/bin/py", "args": [], "env": []}])

    def test_gercek_kayit_mcp_izni_ve_arac(self):
        kayit = Path(__file__).resolve().parent / "fixtures" / "protokol" / "agy_mcp.jsonl"
        s = surucu_agy.AgySurucu(cwd=".", mod="onayli", onsoz="", olay=self.t)
        for satir in kayit.read_text(encoding="utf-8").splitlines():
            if not satir.startswith("<< "):
                continue
            o = json.loads(satir[3:])
            if o.get("method") == "session/request_permission":
                s._isle(o)
            elif o.get("method") == "session/update":
                s._guncelle(o["params"]["update"])
        onay = self.t.tur("onay_iste")[0]
        self.assertEqual((onay["ad"], onay["ozet"]), ("mcp", "mcp__isci-studyo__yanki"))
        bitis = [o for o in self.t.tur("arac") if o["ad"] == "mcp" and o["durum"] == "bitti"]
        self.assertEqual(bitis[0]["cikti"], "yanki: merhaba")


if __name__ == "__main__":
    unittest.main()
