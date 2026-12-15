"""Codex sürücüsü: sahte app-server ile JSON-RPC, onay, mod, devam, UTF-8."""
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
SAHTE = KOK / "tests" / "fixtures" / "sahte_codex_appserver.py"
KAYIT = KOK / "tests" / "fixtures" / "protokol" / "codex_onay.jsonl"

if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import olaylar  # noqa: E402
from studyo.surucu import SurucuHatasi, surucu_olustur  # noqa: E402
from studyo.surucu_codex import CodexSurucu, SURUCU  # noqa: E402


class Toplayici:
    def __init__(self):
        self.olaylar = []
        self.kilit = threading.Condition()

    def __call__(self, o):
        olaylar.dogrula(o)
        with self.kilit:
            self.olaylar.append(o)
            self.kilit.notify_all()

    def bekle(self, kosul, zaman=10):
        son = time.time() + zaman
        with self.kilit:
            while True:
                for o in self.olaylar:
                    if kosul(o):
                        return o
                kalan = son - time.time()
                if kalan <= 0:
                    raise AssertionError(f"olay gelmedi: {self.olaylar}")
                self.kilit.wait(kalan)

    def turler(self):
        return [o["tur"] for o in self.olaylar]


class CodexTemel(unittest.TestCase):
    senaryo = "metin"

    def setUp(self):
        self.dizin = tempfile.TemporaryDirectory()
        self.cwd = self.dizin.name
        self.gunluk = Path(self.dizin.name) / "gunluk.jsonl"
        self.top = Toplayici()
        self.surucu = None

    def tearDown(self):
        if self.surucu:
            self.surucu.kapat()
        self.dizin.cleanup()

    def yap(self, mod="onayli", senaryo=None, **kw):
        argv = [sys.executable, str(SAHTE), senaryo or self.senaryo, str(self.gunluk)]
        self.surucu = CodexSurucu(cwd=self.cwd, mod=mod, onsoz=kw.pop("onsoz", ""), olay=self.top, argv=argv, **kw)
        self.surucu.baslat()
        return self.surucu

    def gunluk_oku(self):
        if not self.gunluk.exists():
            return []
        return [json.loads(s) for s in self.gunluk.read_text(encoding="utf-8").splitlines() if s.strip()]

    def istek(self, yontem):
        return [m for m in self.gunluk_oku() if m.get("method") == yontem]


class KayitTesti(unittest.TestCase):
    def test_kayit_ayrisma(self):
        """Gerçek kaydın sunucu satırları sürücünün ayrıştırıcısından geçer."""
        top = Toplayici()
        s = CodexSurucu(cwd=".", mod="onayli", onsoz="", olay=top, argv=["x"])
        s._thread_id = "01a27394-c3af-7541-b361-f9e15486f3fe"
        gidenler = []
        s._yaz = gidenler.append
        for satir in KAYIT.read_text(encoding="utf-8").splitlines():
            if satir.startswith("<< "):
                m = json.loads(satir[3:])
                if "id" in m and "method" not in m:
                    if m["id"] == 2:
                        s._thread_yaniti(m["result"])
                    continue
                s._mesaj(m)
        turler = top.turler()
        self.assertEqual(top.olaylar[0], olaylar.model_oturumu("01a27394-c3af-7541-b361-f9e15486f3fe"))
        ara = [o for o in top.olaylar if o["tur"] == "metin"]
        self.assertEqual([(o["asama"], o["metin"]) for o in ara],
                         [("ara", "Komutu çalıştırıyorum."), ("yanit", "tamam")])
        komutlar = [o for o in top.olaylar if o["tur"] == "arac"]
        self.assertEqual([k["durum"] for k in komutlar], ["basladi", "bitti"])
        self.assertEqual(komutlar[0]["ad"], "komut")
        self.assertIn("echo selam", komutlar[0]["ozet"])
        onay = [o for o in top.olaylar if o["tur"] == "onay_iste"]
        self.assertEqual(len(onay), 1)
        self.assertEqual(onay[0]["kimlik"], "0")
        self.assertEqual(onay[0]["secenekler"], ["izin", "oturum_boyu", "red"])
        kotalar = [o for o in top.olaylar if o["tur"] == "kota"]
        self.assertIn(kotalar[0]["bes_saat"]["kullanilan"], (3, 4))
        self.assertEqual(kotalar[0]["haftalik"]["kullanilan"], 12)
        self.assertEqual(kotalar[0]["bes_saat"]["sifirlanma"], 1797247817)
        self.assertEqual(top.olaylar[-1]["tur"], "tur_bitti")
        self.assertEqual(top.olaylar[-1]["durum"], "tamam")
        self.assertIn("metin_parca", turler)
        self.assertEqual("".join(o["metin"] for o in top.olaylar if o["tur"] == "metin_parca"), "Komutu çalıştırıyorum.tamam")


class AkisTesti(CodexTemel):
    def test_metin_akisi_ve_baslangic(self):
        s = self.yap(onsoz="Kurallar ÖNSÖZ", model="gpt-x")
        self.assertEqual(self.top.olaylar[0]["tur"], "model_oturumu")
        self.assertEqual(self.top.olaylar[0]["kimlik"], "th-1")
        ilk = self.istek("initialize")[0]["params"]
        self.assertEqual(ilk["clientInfo"]["name"], "isci-studyo")
        self.assertTrue(self.istek("initialized"))
        p = self.istek("thread/start")[0]["params"]
        self.assertEqual(p["developerInstructions"], "Kurallar ÖNSÖZ")
        self.assertEqual(p["model"], "gpt-x")
        self.assertEqual(p["approvalsReviewer"], "user")
        self.assertEqual(p["cwd"], self.cwd)
        s.gonder("selam")
        self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(self.top.olaylar[-1]["durum"], "tamam")
        self.assertIn("metin_parca", self.top.turler())
        self.assertEqual([o["asama"] for o in self.top.olaylar if o["tur"] == "metin"], ["ara", "yanit"])
        self.assertIn("kota", self.top.turler())

    def test_mod_eslemesi(self):
        beklenen = {"plan": ("read-only", "never"), "onayli": ("workspace-write", "untrusted"),
                    "otonom": ("workspace-write", "never")}
        for mod, (sandbox, politika) in beklenen.items():
            with self.subTest(mod=mod):
                self.setUp()
                self.yap(mod=mod)
                p = self.istek("thread/start")[0]["params"]
                self.assertEqual((p["sandbox"], p["approvalPolicy"]), (sandbox, politika))
                self.assertNotIn("danger-full-access", json.dumps(p))
                self.tearDown()

    def test_tam_yetki(self):
        self.yap(mod="tam")
        p = self.istek("thread/start")[0]["params"]
        self.assertEqual((p["sandbox"], p["approvalPolicy"]), ("danger-full-access", "never"))

    def test_mod_degistir_sonraki_tura(self):
        s = self.yap(mod="onayli")
        s.mod_degistir("plan")
        s.gonder("a")
        self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        p = self.istek("turn/start")[0]["params"]
        self.assertEqual(p["approvalPolicy"], "never")
        self.assertEqual(p["sandboxPolicy"], {"type": "readOnly"})
        with self.assertRaises(ValueError):
            s.mod_degistir("tehlikeli")

    def test_devam(self):
        self.yap(devam="eski-thread")
        self.assertEqual(self.istek("thread/resume")[0]["params"]["threadId"], "eski-thread")
        self.assertFalse(self.istek("thread/start"))
        self.assertEqual(self.top.olaylar[0], olaylar.model_oturumu("eski-thread"))

    def test_utf8_mesaj(self):
        s = self.yap()
        metin = "Merhaba 🎬 İşçi C:\\Users\\Ali Veli\\İşler\\Kanal"
        s.gonder(metin)
        self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(self.istek("turn/start")[0]["params"]["input"], [{"type": "text", "text": metin}])
        yanit = "".join(o["metin"] for o in self.top.olaylar if o["tur"] == "metin_parca")
        self.assertIn("Yanıt: " + metin, yanit)

    def test_kota_hatasi(self):
        s = self.yap(senaryo="kota")
        s.gonder("x")
        o = self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual((o["durum"], o["hata_turu"]), ("hata", "kota"))
        k = [o for o in self.top.olaylar if o["tur"] == "kota"][0]
        self.assertEqual(k["bes_saat"]["kullanilan"], 100)

    def test_kota_oku(self):
        s = self.yap()
        k = s.kota_oku()
        self.assertEqual(k["tur"], "kota")
        self.assertEqual(k["model"], "codex")
        self.assertEqual(k["bes_saat"]["kullanilan"], 4)
        self.assertEqual(k["haftalik"]["sifirlanma"], 1797785119)

    def test_giris_hatasi(self):
        with self.assertRaises(SurucuHatasi) as c:
            self.yap(senaryo="giris")
        self.assertEqual(c.exception.hata_turu, "giris")

    def test_kurulu_degil(self):
        s = CodexSurucu(cwd=self.cwd, mod="plan", onsoz="", olay=self.top, argv=["yok-boyle-codex"])
        with self.assertRaises(SurucuHatasi) as c:
            s.baslat()
        self.assertEqual(c.exception.hata_turu, "kurulu_degil")

    def test_fabrika(self):
        s = surucu_olustur("codex", cwd=self.cwd, mod="plan", onsoz="", olay=self.top)
        self.assertIsInstance(s, CodexSurucu)
        self.assertIs(SURUCU, CodexSurucu)

    def test_varsayilan_argv_ve_mcp(self):
        s = CodexSurucu(cwd=".", mod="plan", onsoz="", olay=self.top,
                        mcp={"command": "python", "args": ["-m", "x"], "env": {"A": "b"}})
        argv = s._argv()
        self.assertEqual(argv[:2], ["codex", "app-server"])
        joined = " ".join(argv)
        self.assertIn("mcp_servers.isci-studyo.command=", joined)
        self.assertIn("mcp_servers.isci-studyo.args=", joined)
        self.assertNotIn("danger", joined)

    def test_mcp_notr_bicim_ve_env_toml_tablosu(self):
        s = CodexSurucu(cwd=".", mod="plan", onsoz="", olay=self.top,
                        mcp={"ad": "isci-studyo", "command": "/bin/py", "args": ["/x/mcp_studyo.py"],
                             "env": {"ISCI_STUDYO_OTURUM": "o1", "B": 'iki"tirnak'}})
        argv = s._argv()
        self.assertIn('mcp_servers.isci-studyo.command="/bin/py"', argv)
        self.assertIn('mcp_servers.isci-studyo.args=["/x/mcp_studyo.py"]', argv)
        # gerçek codex JSON nesnesini reddeder (canlı doğrulama): TOML satır içi tablo olmalı
        self.assertIn('mcp_servers.isci-studyo.env={"ISCI_STUDYO_OTURUM" = "o1", "B" = "iki\\"tirnak"}', argv)

    def test_mcp_yoksa_argv_temiz(self):
        s = CodexSurucu(cwd=".", mod="plan", onsoz="", olay=self.top)
        self.assertNotIn("-c", s._argv())


class McpOnayTesti(CodexTemel):
    """Gerçek codex kaydındaki mcpServer/elicitation/request (canlı doğrulama fixture'ı)."""

    def _kayit(self):
        satirlar = (Path(__file__).resolve().parent / "fixtures" / "protokol" / "codex_mcp.jsonl").read_text(
            encoding="utf-8").splitlines()
        return [json.loads(s[3:]) for s in satirlar if s.startswith("<< ")]

    def _kur(self):
        s = CodexSurucu(cwd=".", mod="onayli", onsoz="", olay=self.top)
        yazilan = []
        s._yaz = yazilan.append
        for o in self._kayit():
            if o.get("method") == "mcpServer/elicitation/request":
                s._mesaj(o)
        return s, yazilan

    def test_elicitation_onay_olur(self):
        s, _ = self._kur()
        on = [o for o in self.top.olaylar if o["tur"] == "onay_iste"]
        self.assertEqual(len(on), 1)
        self.assertEqual((on[0]["ad"], on[0]["ozet"]), ("mcp", "mcp__isci-studyo__yanki"))
        self.assertEqual(on[0]["ayrinti"], {"metin": "merhaba"})

    def test_elicitation_izin_ve_red(self):
        for karar, beklenen in (("izin", "accept"), ("oturum_boyu", "accept"), ("red", "decline")):
            s, yazilan = self._kur()
            kimlik = [o for o in self.top.olaylar if o["tur"] == "onay_iste"][-1]["kimlik"]
            s.onay_cevapla(kimlik, karar)
            self.assertEqual(yazilan[-1]["id"], int(kimlik))
            self.assertEqual(yazilan[-1]["result"]["action"], beklenen)
            self.assertNotIn("_meta", yazilan[-1]["result"])  # oturum kapsamı codex'e verilmez
            s.onay_cevapla(kimlik, karar)  # tekrar: yok sayılır
            self.assertEqual(len(yazilan), 1)

    def test_mcp_arac_ogesi(self):
        s = CodexSurucu(cwd=".", mod="onayli", onsoz="", olay=self.top)
        bitenler = [o for o in self._kayit() if o.get("method") == "item/completed"
                    and (o["params"]["item"].get("type") == "mcpToolCall")]
        self.assertEqual(len(bitenler), 1)
        s._mesaj(bitenler[0])
        a = [o for o in self.top.olaylar if o["tur"] == "arac"][0]
        self.assertEqual((a["ad"], a["ozet"], a["durum"], a["cikti"]),
                         ("mcp", "mcp__isci-studyo__yanki", "bitti", "yanki: merhaba"))


class OnayTesti(CodexTemel):
    senaryo = "onay"

    def _onay_bekle(self):
        s = self.yap()
        s.gonder("komut calistir")
        return s, self.top.bekle(lambda o: o["tur"] == "onay_iste")

    def test_onay_izin(self):
        s, o = self._onay_bekle()
        self.assertEqual(o["kimlik"], "77")
        self.assertEqual(o["ad"], "komut")
        self.assertIn("echo selam", o["ozet"])
        s.onay_cevapla("77", "izin")
        self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        yanit = [m for m in self.gunluk_oku() if "method" not in m and m.get("id") == 77]
        self.assertEqual(yanit[0]["result"], {"decision": "accept"})
        self.assertEqual(yanit[0]["jsonrpc"], "2.0")
        self.assertTrue((Path(self.cwd) / "merhaba.txt").exists())
        araclar = [o for o in self.top.olaylar if o["tur"] == "arac"]
        self.assertEqual([a["durum"] for a in araclar], ["basladi", "bitti"])
        self.assertEqual(araclar[1]["cikti"], "ok\n")
        self.assertEqual(self.top.olaylar[-1]["durum"], "tamam")

    def test_onay_oturum_boyu(self):
        s, o = self._onay_bekle()
        s.onay_cevapla("77", "oturum_boyu")
        self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        yanit = [m for m in self.gunluk_oku() if "method" not in m and m.get("id") == 77]
        self.assertEqual(yanit[0]["result"], {"decision": "acceptForSession"})

    def test_onay_red(self):
        s, o = self._onay_bekle()
        s.onay_cevapla("77", "red")
        self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        yanit = [m for m in self.gunluk_oku() if "method" not in m and m.get("id") == 77]
        self.assertEqual(yanit[0]["result"], {"decision": "decline"})
        self.assertFalse((Path(self.cwd) / "merhaba.txt").exists())

    def test_cift_cevap_bir_kez_gider(self):
        s, o = self._onay_bekle()
        s.onay_cevapla("77", "izin")
        s.onay_cevapla("77", "izin")
        self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        yanit = [m for m in self.gunluk_oku() if "method" not in m and m.get("id") == 77]
        self.assertEqual(len(yanit), 1)

    def test_gecersiz_karar(self):
        s, o = self._onay_bekle()
        with self.assertRaises(ValueError):
            s.onay_cevapla("77", "belki")
        s.onay_cevapla("77", "red")


class DurdurTesti(CodexTemel):
    senaryo = "uzun"

    def test_durdur(self):
        s = self.yap()
        s.gonder("uzun is")
        self.top.bekle(lambda o: o["tur"] == "metin")
        s.durdur()
        o = self.top.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(o["durum"], "durduruldu")
        p = self.istek("turn/interrupt")[0]["params"]
        self.assertEqual(p, {"threadId": "th-1", "turnId": "tur-1"})


class SurecOluduTesti(CodexTemel):
    def test_surec_olunce_hata(self):
        s = self.yap(senaryo="uzun")
        s.gonder("x")
        self.top.bekle(lambda o: o["tur"] == "metin")
        s._surec.popen.kill()
        o = self.top.bekle(lambda o: o["tur"] == "hata")
        self.assertIn(o["hata_turu"], olaylar.HATA_TURLERI)
        self.top.bekle(lambda o: o["tur"] == "tur_bitti" and o["durum"] == "hata")


if __name__ == "__main__":
    unittest.main()
