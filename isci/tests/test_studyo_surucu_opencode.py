"""Stüdyo OpenCode (ACP) sürücüsü: sahte `opencode acp` ve gerçek OpenCode 1.19.6 protokol kayıtlarıyla."""
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
SAHTE = str(Path(__file__).resolve().parent / "fixtures" / "sahte_opencode_acp.py")
PROTOKOL = Path(__file__).resolve().parent / "fixtures" / "protokol"

if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import olaylar  # noqa: E402
from studyo import opencode as oc  # noqa: E402
from studyo import surucu_opencode  # noqa: E402
from studyo.surec import isci_yonet  # noqa: E402
from studyo.surucu import MODELLER, SurucuHatasi, surucu_olustur  # noqa: E402

SAHTE_ANAHTAR = "oc_sk_" + "deneme" * 5  # sahte; gerçek anahtar hiçbir dosyada yer almaz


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


class Taban(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.kok = Path(self.d.name) / "kok"
        self.kayit = Path(self.d.name) / "kayit.jsonl"
        self.t = Toplayici()
        ortam = mock.patch.dict(os.environ, {}, clear=False)
        ortam.start()
        self.addCleanup(ortam.stop)
        for k in ("OPENCODE_API_KEY", "OPENCODE_CONFIG_CONTENT", "SAHTE_ANAHTARSIZ"):
            os.environ.pop(k, None)

    def kur(self, senaryo="metin", mod="onayli", onsoz="ÖNSÖZ", **kw):
        s = surucu_opencode.OpenCodeSurucu(cwd=self.d.name, mod=mod, onsoz=onsoz, olay=self.t, kok=self.kok,
                                           argv=[sys.executable, SAHTE, senaryo, str(self.kayit)], **kw)
        self.addCleanup(s.kapat)
        s.baslat()
        return s

    def alinan(self):
        if not self.kayit.exists():
            return []
        return [json.loads(l) for l in self.kayit.read_text(encoding="utf-8").splitlines() if l]

    def ortam(self):
        return self.alinan()[0]["ortam"]

    def yontemler(self, ad):
        return [m for m in self.alinan() if m.get("method") == ad]

    def ayarlar(self, kimlik):
        return [m["params"]["value"] for m in self.yontemler("session/set_config_option")
                if m["params"]["configId"] == kimlik]


class OpenCodeSurucuTest(Taban):
    def test_fabrika_ve_ihrac(self):
        self.assertIn("opencode", MODELLER)
        self.assertIs(surucu_opencode.SURUCU, surucu_opencode.OpenCodeSurucu)
        s = surucu_olustur("opencode", cwd=self.d.name, mod="plan", onsoz="", olay=self.t)
        self.assertIsInstance(s, surucu_opencode.OpenCodeSurucu)

    def test_baslangic_ve_varsayilan_model(self):
        self.kur()
        ilk = self.yontemler("initialize")[0]
        self.assertEqual(ilk["params"]["protocolVersion"], 1)
        self.assertEqual(self.yontemler("session/new")[0]["params"],
                         {"cwd": self.d.name, "mcpServers": []})
        self.assertEqual(self.t.tur("model_oturumu")[0]["kimlik"], "ses_sahte1")
        self.assertEqual(self.ayarlar("model"), [oc.VARSAYILAN_MODEL])  # GLM-5.3
        self.assertEqual(self.ayarlar("mode"), ["isci-onayli"])

    def test_modlar_ajanlarla(self):
        for mod, ajan in (("plan", "plan"), ("onayli", "isci-onayli"), ("otonom", "isci-otonom"), ("tam", "isci-tam")):
            with self.subTest(mod=mod):
                self.kayit.unlink(missing_ok=True)
                s = self.kur(mod="onayli" if mod != "onayli" else "plan")
                s.mod_degistir(mod)
                self.assertEqual(self.ayarlar("mode")[-1], ajan)
                self.assertEqual(s.mod, mod)
                s.kapat()

    def test_yapilandirma_tam_hic_sormaz(self):
        self.kur(mod="tam")
        yap = json.loads(self.ortam()["OPENCODE_CONFIG_CONTENT"])
        self.assertEqual(yap["agent"]["isci-tam"]["permission"], {"*": "allow"})
        self.assertEqual(yap["agent"]["isci-onayli"]["permission"]["*"], "ask")
        self.assertEqual(yap["agent"]["isci-otonom"]["permission"]["edit"], "allow")
        self.assertEqual(self.ortam()["OPENCODE_DISABLE_AUTOUPDATE"], "1")

    def test_yapilandirma_kullanicininkiyle_birlesir(self):
        os.environ["OPENCODE_CONFIG_CONTENT"] = json.dumps({"provider": {"yerel": {}}, "permission": {"bash": "deny"}})
        self.kur()
        yap = json.loads(self.ortam()["OPENCODE_CONFIG_CONTENT"])
        self.assertEqual(yap["provider"], {"yerel": {}})
        self.assertEqual(yap["permission"], {"bash": "deny"})
        self.assertIn("isci-tam", yap["agent"])

    def test_model_secimi_ve_canli_degisim(self):
        s = self.kur(model="opencode-go/kimi-k3.1-pro")
        self.assertEqual(self.ayarlar("model"), ["opencode-go/kimi-k3.1-pro"])
        s.alt_model_sec(oc.HIZLI_MODEL)
        self.assertEqual(self.ayarlar("model")[-1], "opencode-go/deepseek-v4.1-flash")
        self.assertEqual(s.model, oc.HIZLI_MODEL)
        with self.assertRaises(ValueError):
            s.alt_model_sec("gecersiz model")

    def test_olmayan_model_hata(self):
        oc.anahtar_kaydet(self.kok, SAHTE_ANAHTAR)
        with self.assertRaises(SurucuHatasi) as c:
            self.kur(model="opencode-go/yok-boyle")
        self.assertIn("yok-boyle", c.exception.mesaj)

    def test_anahtarsiz_go_modeli_giris_hatasi(self):
        os.environ["SAHTE_ANAHTARSIZ"] = "1"
        with self.assertRaises(SurucuHatasi) as c:
            self.kur(model="opencode-go/glm-5.3")
        self.assertEqual(c.exception.hata_turu, "giris")

    def test_anahtarsiz_varsayilan_opencode_varsayilaninda_kalir(self):
        os.environ["SAHTE_ANAHTARSIZ"] = "1"
        self.kur()
        self.assertEqual(self.ayarlar("model"), [])
        self.assertNotIn("OPENCODE_API_KEY", {k for k, v in self.ortam().items() if v})

    def test_kayitli_anahtar_ortamla_gecer(self):
        oc.anahtar_kaydet(self.kok, SAHTE_ANAHTAR)
        self.kur()
        self.assertEqual(self.ortam()["OPENCODE_API_KEY"], SAHTE_ANAHTAR)
        argv = [m for m in self.alinan()[1:]]
        self.assertNotIn(SAHTE_ANAHTAR, json.dumps(argv))  # protokole girmez

    def test_ortamdaki_anahtar_kullanilir(self):
        os.environ["OPENCODE_API_KEY"] = SAHTE_ANAHTAR
        self.kur()
        self.assertEqual(self.ortam()["OPENCODE_API_KEY"], SAHTE_ANAHTAR)

    def test_metin_akisi_ve_onsoz(self):
        s = self.kur()
        s.gonder("merhaba")
        bitis = self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(bitis["durum"], "tamam")
        self.assertEqual(self.t.tur("metin")[0]["metin"], "yanıt: ÖNSÖZ\n\n---\n\nmerhaba")
        self.assertEqual(bitis["kullanim"]["toplam"], 8)
        s.gonder("iki")
        for _ in range(100):
            if len(self.yontemler("session/prompt")) == 2:
                break
            threading.Event().wait(0.05)
        self.assertEqual(self.yontemler("session/prompt")[1]["params"]["prompt"][0]["text"], "iki")

    def test_komut_onayi(self):
        s = self.kur("onay")
        s.gonder("çalıştır")
        o = self.t.bekle(lambda o: o["tur"] == "onay_iste")
        self.assertEqual(o["kimlik"], "0")
        self.assertEqual((o["ad"], o["ozet"], o["komut"]), ("komut", "echo selam > merhaba.txt", "echo selam > merhaba.txt"))
        self.assertEqual(o["secenekler"], ["izin", "oturum_boyu", "red"])
        s.onay_cevapla("0", "izin")
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        cevap = [m for m in self.alinan()[1:] if "method" not in m and m.get("id") == 0][0]
        self.assertEqual(cevap["result"], {"outcome": {"outcome": "selected", "optionId": "once"}})
        self.assertEqual(self.t.tur("metin")[0]["metin"], "secim=once")
        araclar = self.t.tur("arac")
        self.assertEqual((araclar[0]["kimlik"], araclar[0]["durum"]), ("call_0", "basladi"))
        self.assertEqual((araclar[-1]["durum"], araclar[-1]["ozet"], araclar[-1]["cikti"]),
                         ("bitti", "echo selam > merhaba.txt", "tamam"))

    def test_oturum_boyu_tek_seferlik_ve_red(self):
        s = self.kur("onay")
        s.gonder("x")
        self.t.bekle(lambda o: o["tur"] == "onay_iste")
        s.onay_cevapla("0", "oturum_boyu")  # "always" OpenCode'da kalıba genişler: tek seferlik gider
        s.onay_cevapla("0", "red")  # ikinci cevap yok sayılır
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        cevaplar = [m for m in self.alinan()[1:] if "method" not in m and m.get("id") == 0]
        self.assertEqual([c["result"]["outcome"]["optionId"] for c in cevaplar], ["once"])

    def test_red(self):
        s = self.kur("onay")
        s.gonder("x")
        self.t.bekle(lambda o: o["tur"] == "onay_iste")
        s.onay_cevapla("0", "red")
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(self.t.tur("arac")[-1]["durum"], "hata")

    def test_yazma_onayi_yol(self):
        s = self.kur("yaz")
        s.gonder("x")
        o = self.t.bekle(lambda o: o["tur"] == "onay_iste")
        self.assertEqual(o["ad"], "yaz")  # ilk tool_call başlığından (write)
        self.assertEqual(o["yollar"], ["/proje/a.txt"])
        self.assertNotIn("diff", o["ayrinti"])
        s.onay_cevapla(o["kimlik"], "izin")
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")

    def test_mcp_araci_studyo_bicimi(self):
        s = self.kur("mcp", mcp={"ad": "isci-studyo", "command": "/bin/py", "args": [], "env": {}})
        s.gonder("x")
        o = self.t.bekle(lambda o: o["tur"] == "onay_iste")
        self.assertEqual((o["ad"], o["ozet"]), ("mcp", "mcp__isci-studyo__alt_ajan_calistir"))
        s.onay_cevapla(o["kimlik"], "izin")
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")

    def test_session_new_mcp_servers_bicimi(self):
        self.kur(mcp={"ad": "isci-studyo", "command": "/bin/py", "args": ["/x/mcp_studyo.py"],
                      "env": {"ISCI_STUDYO_OTURUM": "o1"}})
        self.assertEqual(self.yontemler("session/new")[0]["params"]["mcpServers"],
                         [{"name": "isci-studyo", "command": "/bin/py", "args": ["/x/mcp_studyo.py"],
                           "env": [{"name": "ISCI_STUDYO_OTURUM", "value": "o1"}]}])

    def test_devam_gecmisi_olay_uretmez(self):
        s = self.kur(devam="ses_eski")
        yuk = self.yontemler("session/load")[0]["params"]
        self.assertEqual((yuk["sessionId"], yuk["cwd"]), ("ses_eski", self.d.name))
        self.assertEqual(self.t.tur("model_oturumu")[0]["kimlik"], "ses_eski")
        self.assertEqual(self.t.tur("metin_parca"), [])
        self.assertEqual(self.t.tur("arac"), [])
        s.gonder("yeni")
        self.t.bekle(lambda o: o["tur"] == "tur_bitti")
        self.assertEqual(self.t.tur("metin")[0]["metin"], "yanıt: ÖNSÖZ\n\n---\n\nyeni")

    def test_durdur(self):
        s = self.kur("uzun")
        s.gonder("uzun iş")
        self.t.bekle(lambda o: o["tur"] == "metin_parca")
        s.durdur()
        self.assertEqual(self.t.bekle(lambda o: o["tur"] == "tur_bitti")["durum"], "durduruldu")
        self.assertNotIn("id", self.yontemler("session/cancel")[0])

    def test_kurulu_degil(self):
        s = surucu_opencode.OpenCodeSurucu(cwd=self.d.name, mod="plan", onsoz="", olay=self.t, kok=self.kok,
                                           argv=["yok-boyle-opencode-xyz", "acp"])
        with self.assertRaises(SurucuHatasi) as c:
            s.baslat()
        self.assertEqual(c.exception.hata_turu, "kurulu_degil")

    def test_cokus_mesajinda_anahtar_gizlenir(self):
        oc.anahtar_kaydet(self.kok, SAHTE_ANAHTAR)
        kod = f"import sys; sys.stderr.write('auth failed for key {SAHTE_ANAHTAR}'); sys.exit(1)"
        s = surucu_opencode.OpenCodeSurucu(cwd=self.d.name, mod="plan", onsoz="", olay=self.t, kok=self.kok,
                                           argv=[sys.executable, "-c", kod])
        self.addCleanup(s.kapat)
        with self.assertRaises(SurucuHatasi) as c:
            s.baslat()
        self.assertNotIn(SAHTE_ANAHTAR, c.exception.mesaj)
        self.assertIn("[GIZLENDI]", c.exception.mesaj)


class GercekKayitTest(Taban):
    """Gerçek OpenCode 1.19.6 kayıtları (yerel sahte LLM sağlayıcısıyla alındı) ayrıştırıcıdan geçer."""

    def oynat(self, dosya, mcp=None):
        s = surucu_opencode.OpenCodeSurucu(cwd="/proje", mod="onayli", onsoz="", olay=self.t, kok=self.kok, mcp=mcp)
        s._yaz = lambda nesne: None
        for satir in (PROTOKOL / dosya).read_text(encoding="utf-8").splitlines():
            if not satir.startswith("<< "):
                continue
            o = json.loads(satir[3:])
            if o.get("method") in ("session/request_permission", "session/update"):
                s._isle(o)
        return s

    def test_onay_kaydi(self):
        self.oynat("opencode_onay.jsonl")
        onaylar = self.t.tur("onay_iste")
        self.assertEqual([(o["ad"], o["ozet"]) for o in onaylar], [("yaz", "/proje/a.txt"), ("komut", "ls -la")])
        self.assertEqual(onaylar[0]["yollar"], ["/proje/a.txt"])
        self.assertEqual(onaylar[1]["komut"], "ls -la")
        bitenler = [(a["ad"], a["ozet"]) for a in self.t.tur("arac") if a["durum"] == "bitti"]
        self.assertEqual(bitenler, [("yaz", "a.txt"), ("komut", "ls -la")])
        self.assertTrue(self.t.tur("metin_parca"))

    def test_red_kaydi(self):
        self.oynat("opencode_red.jsonl")
        self.assertEqual(self.t.tur("arac")[-1]["durum"], "hata")

    def test_mcp_kaydi(self):
        self.oynat("opencode_mcp.jsonl", mcp={"ad": "isci-studyo", "command": "py", "args": [], "env": {}})
        onay = self.t.tur("onay_iste")[0]
        self.assertEqual((onay["ad"], onay["ozet"]), ("mcp", "mcp__isci-studyo__yanki"))
        bitis = [o for o in self.t.tur("arac") if o["ad"] == "mcp" and o["durum"] == "bitti"]
        self.assertEqual(bitis[0]["cikti"], "yanki: merhaba")

    def test_kayitlarda_anahtar_ve_ev_dizini_yok(self):
        for p in PROTOKOL.glob("opencode_*.jsonl"):
            metin = p.read_text(encoding="utf-8")
            self.assertNotIn("oc_sk_", metin, p.name)
            self.assertNotIn(str(Path.home()), metin, p.name)


class AnahtarDeposuTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.kok = Path(self.d.name)

    def test_kaydet_oku_sil(self):
        self.assertIsNone(oc.anahtar_oku(self.kok))
        oc.anahtar_kaydet(self.kok, "  " + SAHTE_ANAHTAR + "\n")
        self.assertEqual(oc.anahtar_oku(self.kok), SAHTE_ANAHTAR)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(oc.anahtar_yolu(self.kok).stat().st_mode), 0o600)
        self.assertTrue(oc.anahtar_sil(self.kok))
        self.assertFalse(oc.anahtar_sil(self.kok))
        self.assertIsNone(oc.anahtar_oku(self.kok))

    def test_gecersiz_anahtar(self):
        for kotu in ("", "iki kelime", "a\nb", "x" * 600, None):
            with self.subTest(kotu=kotu), self.assertRaises(ValueError) as c:
                oc.anahtar_kaydet(self.kok, kotu)
            if kotu:
                self.assertNotIn(kotu, str(c.exception))

    def test_gizle_oc_sk(self):
        self.assertEqual(isci_yonet().gizle(f"anahtar {SAHTE_ANAHTAR} bitti"), "anahtar [GIZLENDI] bitti")

    def test_model_tablosu(self):
        kimlikler = [m["kimlik"] for m in oc.MODELLER]
        self.assertEqual(kimlikler[0], "opencode-go/glm-5.3")
        self.assertEqual(oc.YEDEK_MODEL, "opencode-go/kimi-k3.1-pro")
        self.assertEqual(oc.HIZLI_MODEL, "opencode-go/deepseek-v4.1-flash")
        self.assertEqual(len(kimlikler), 6)
        self.assertTrue(all(oc.model_gecerli(k) for k in kimlikler))
        self.assertFalse(oc.model_gecerli("bosluklu model"))


if __name__ == "__main__":
    unittest.main()
