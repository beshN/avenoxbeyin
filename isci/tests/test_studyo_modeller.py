"""Modeller ekranı: giriş durumu, sürüm uyumu, kota birleşimi, terminalde giriş komutu."""
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_modeller  # noqa: E402
from tests.studyo_yardimci import kur  # noqa: E402

FIXTURE = KOK / "tests" / "fixtures" / "modeller_durum.json"


def _ortam(**ek):
    taban = {"claude": {"kurulu": True, "surum": "2.1.346 (Claude Code)", "giris": None},
             "codex": {"kurulu": True, "surum": "codex-cli 0.177.4", "giris": True},
             "agy": {"kurulu": True, "surum": "1.5.30", "giris": None}}
    taban.update(ek)
    return {"modeller": taban, "kasa": None, "surum": "t"}


def _sorgu(claude=(0, None), codex=(0, "Logged in using ChatGPT"), agy=(0, "")):
    """`_calistir` yerine geçer: model adına göre (çıkış kodu, çıktı)."""
    sonuc = {"claude": claude, "codex": codex, "agy": agy}

    def f(model, argv):
        kod, cikti = sonuc[model]
        if model == "claude" and cikti is None:
            cikti = json.dumps({"loggedIn": kod == 0, "authMethod": "oauth_token", "apiProvider": "firstParty"})
        return kod, cikti
    return f


class ModellerTesti(unittest.TestCase):
    def kur(self, ortam=None):
        o = kur(self)
        if ortam is not None:
            o.ctx.ortam_oku = lambda: ortam
        ek_modeller.kaydet(o.ctx)
        return o

    def cagir(self, o, yontem, params=None):
        n = len(o.cikti)
        o.servis.isle(json.dumps({"id": 1, "yontem": yontem, "params": params or {}}))
        o.servis.bekle(5)
        yanit = [json.loads(s) if isinstance(s, str) else s for s in o.cikti[n:]]
        yanit = [y for y in yanit if y.get("id") == 1]
        self.assertEqual(len(yanit), 1, o.cikti)
        return yanit[0]

    def test_durum_birlesimi(self):
        o = self.kur(_ortam())
        o.ctx.kota.guncelle({"model": "claude", "bes_saat": {"kullanilan": 32, "sifirlanma": 1}, "haftalik": None})
        with mock.patch.object(ek_modeller, "_calistir", _sorgu()):
            y = self.cagir(o, "modeller.durum")
        m = y["sonuc"]["modeller"]
        self.assertEqual(set(m), {"claude", "codex", "agy", "opencode"})
        self.assertFalse(m["opencode"]["kurulu"])  # ortamda yok
        self.assertIsNone(m["opencode"]["giris_komutu"])
        self.assertEqual(m["opencode"]["anahtar"], {"kayitli": False, "ortamda": bool(os.environ.get("OPENCODE_API_KEY"))})
        self.assertEqual(m["opencode"]["alt_modeller"][0]["kimlik"], "opencode-go/glm-5.3")
        self.assertTrue(m["claude"]["kurulu"])
        self.assertEqual(m["claude"]["surum"], "2.1.346")
        self.assertEqual(m["claude"]["dogrulanan_surum"], "2.1.346")
        self.assertTrue(m["claude"]["surum_uyumlu"])
        self.assertIs(m["claude"]["giris"], True)
        self.assertIs(m["codex"]["giris"], True)
        self.assertIs(m["agy"]["giris"], True)
        self.assertEqual(m["claude"]["kota"]["bes_saat"]["kullanilan"], 32)
        self.assertEqual(m["codex"]["kota"], "bilinmiyor")
        self.assertEqual(m["claude"]["giris_komutu"], ["claude", "auth", "login", "--claudeai"])
        self.assertEqual(m["codex"]["giris_komutu"], ["codex", "login"])
        self.assertEqual(m["agy"]["giris_komutu"], ["agy", "login"])

    def test_surum_uyumsuz_uyarisi(self):
        o = self.kur(_ortam(codex={"kurulu": True, "surum": "codex-cli 0.180.0", "giris": True},
                            claude={"kurulu": True, "surum": "2.1.999 (Claude Code)", "giris": None}))
        with mock.patch.object(ek_modeller, "_calistir", _sorgu()):
            m = self.cagir(o, "modeller.durum")["sonuc"]["modeller"]
        self.assertFalse(m["codex"]["surum_uyumlu"])      # ana.küçük farklı
        self.assertEqual(m["codex"]["surum"], "0.180.0")
        self.assertTrue(m["claude"]["surum_uyumlu"])      # yalnız yama farkı
        self.assertEqual(m["codex"]["dogrulanan_surum"], "0.177.4")

    def test_kurulu_degil_sorgu_yapilmaz(self):
        cagrilar = []

        def f(model, argv):
            cagrilar.append(model)
            return 0, ""
        o = self.kur(_ortam(agy={"kurulu": False, "surum": None, "giris": None}))
        with mock.patch.object(ek_modeller, "_calistir", f):
            m = self.cagir(o, "modeller.durum")["sonuc"]["modeller"]
        self.assertNotIn("agy", cagrilar)
        self.assertFalse(m["agy"]["kurulu"])
        self.assertIsNone(m["agy"]["giris"])
        self.assertIsNone(m["agy"]["surum_uyumlu"])

    def test_giris_yok_ve_api_anahtari(self):
        o = self.kur(_ortam())
        sorgu = _sorgu(claude=(1, json.dumps({"loggedIn": False})), codex=(1, "Not logged in"), agy=(1, ""))
        with mock.patch.object(ek_modeller, "_calistir", sorgu):
            m = self.cagir(o, "modeller.durum")["sonuc"]["modeller"]
        for ad in ("claude", "codex", "agy"):
            self.assertIs(m[ad]["giris"], False, ad)
        # API anahtarıyla girilmişse abonelik girişi sayılmaz
        sorgu = _sorgu(claude=(0, json.dumps({"loggedIn": True, "authMethod": "api_key"})),
                       codex=(0, "Logged in using an API key - sk-***"))
        with mock.patch.object(ek_modeller, "_calistir", sorgu):
            m = self.cagir(o, "modeller.durum")["sonuc"]["modeller"]
        self.assertIs(m["claude"]["giris"], False)
        self.assertIs(m["codex"]["giris"], False)
        self.assertIn("abonelik", m["codex"]["giris_notu"].lower())
        self.assertNotIn("sk-", json.dumps(m))

    def test_sorgu_hatasi_bilinmiyor(self):
        def f(model, argv):
            raise OSError("yok")
        o = self.kur(_ortam())
        with mock.patch.object(ek_modeller, "_calistir", f):
            m = self.cagir(o, "modeller.durum")["sonuc"]["modeller"]
        self.assertTrue(all(m[a]["giris"] is None for a in m))

    def test_durum_yaniti_eposta_sizdirmaz(self):
        o = self.kur(_ortam())
        sorgu = _sorgu(agy=(0, "Signed in as kisi@ornek.com (Google OAuth)."),
                       claude=(0, json.dumps({"loggedIn": True, "authMethod": "oauth_token", "email": "kisi@ornek.com"})))
        with mock.patch.object(ek_modeller, "_calistir", sorgu):
            y = self.cagir(o, "modeller.durum")
        self.assertNotIn("kisi@ornek.com", json.dumps(y))

    def test_agy_kota_bilinmiyor(self):
        o = self.kur(_ortam())
        with mock.patch.object(ek_modeller, "_calistir", _sorgu()):
            m = self.cagir(o, "modeller.durum")["sonuc"]["modeller"]
        self.assertEqual(m["agy"]["kota"], "bilinmiyor")

    def test_giris_yalniz_sabit_tablo(self):
        o = self.kur()
        self.assertEqual(self.cagir(o, "modeller.giris", {"model": "claude"})["sonuc"]["komut"],
                         ["claude", "auth", "login", "--claudeai"])
        self.assertEqual(self.cagir(o, "modeller.giris", {"model": "codex"})["sonuc"]["komut"], ["codex", "login"])
        self.assertEqual(self.cagir(o, "modeller.giris", {"model": "agy"})["sonuc"]["komut"], ["agy", "login"])
        for kotu in ("bash", "claude; rm -rf /", None, 5, ["claude"], "", "Claude"):
            y = self.cagir(o, "modeller.giris", {"model": kotu})
            self.assertIn("hata", y, kotu)
        # API anahtarı ya da konsol girişi tabloda yok
        tum = json.dumps([ek_modeller.GIRIS_KOMUTU, ek_modeller.DURUM_SORGUSU])
        self.assertNotIn("api-key", tum)
        self.assertNotIn("console", tum)

    def test_calistir_ortamli_ve_kimlik_dosyasi_okumaz(self):
        # `_calistir` CLI'yı yalnız sabit argv ile çalıştırır; durum sorgusu tablodan gelir.
        for m, argv in ek_modeller.DURUM_SORGUSU.items():
            self.assertEqual(argv[0], m)
            self.assertNotIn("--with-api-key", argv)
        kaynak = Path(ek_modeller.__file__).read_text(encoding="utf-8")
        for yasak in (".claude/.credentials", "auth.json", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
            self.assertNotIn(yasak, kaynak)

    def test_durum_arka_planda(self):
        o = self.kur(_ortam())
        yavas = []

        def f(model, argv):
            time.sleep(0.4)
            yavas.append(model)
            return 0, "Logged in using ChatGPT"
        self.assertIn("modeller.durum", o.servis._arka_plan)
        with mock.patch.object(ek_modeller, "_calistir", f):
            bas = time.monotonic()
            o.servis.isle(json.dumps({"id": 7, "yontem": "modeller.durum", "params": {}}))
            o.servis.isle(json.dumps({"id": 8, "yontem": "servis.ping", "params": {}}))
            ping = time.monotonic() - bas
            o.servis.bekle(10)
        self.assertLess(ping, 0.3)
        self.assertEqual(len(yavas), 3)

    def test_fixture_bicimi(self):
        veri = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertNotIn("@", FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(set(veri), {"claude", "codex", "agy"})
        for m, v in veri.items():
            self.assertIn("kod", v)
            self.assertEqual(ek_modeller.DURUM_SORGUSU[m], v["argv"])
            kod, cikti = v["kod"], v["cikti"]
            self.assertIs(ek_modeller._giris_yorumla(m, kod, cikti)[0], v["beklenen_giris"], m)


class OpenCodeAnahtarTesti(ModellerTesti):
    ANAHTAR = "oc_sk_" + "ornek" * 6  # sahte

    def setUp(self):
        eski = os.environ.pop("OPENCODE_API_KEY", None)
        if eski is not None:
            self.addCleanup(os.environ.__setitem__, "OPENCODE_API_KEY", eski)

    def test_kaydet_durum_sil_anahtari_geri_vermez(self):
        o = self.kur(_ortam(opencode={"kurulu": True, "surum": "1.19.6", "giris": None}))
        y = self.cagir(o, "modeller.opencode_anahtar_kaydet", {"anahtar": self.ANAHTAR})
        self.assertEqual(y["sonuc"], {"kayitli": True, "ortamda": False})
        self.assertNotIn(self.ANAHTAR, json.dumps(o.cikti))
        dosya = o.kok / "studyo" / "opencode.json"
        self.assertTrue(dosya.is_file())
        if os.name != "nt":
            self.assertEqual(dosya.stat().st_mode & 0o777, 0o600)
        with mock.patch.object(ek_modeller, "_calistir", _sorgu()):
            m = self.cagir(o, "modeller.durum")["sonuc"]["modeller"]["opencode"]
        self.assertIs(m["giris"], True)
        self.assertEqual(m["anahtar"]["kayitli"], True)
        self.assertEqual(m["surum_uyumlu"], True)
        self.assertNotIn(self.ANAHTAR, json.dumps(o.cikti))
        y = self.cagir(o, "modeller.opencode_anahtar_sil")
        self.assertEqual(y["sonuc"]["kayitli"], False)
        self.assertFalse(dosya.exists())
        with mock.patch.object(ek_modeller, "_calistir", _sorgu()):
            m = self.cagir(o, "modeller.durum")["sonuc"]["modeller"]["opencode"]
        self.assertIsNone(m["giris"])
        self.assertIn("anahtarı kayıtlı değil", m["giris_notu"])

    def test_gecersiz_anahtar(self):
        o = self.kur(_ortam())
        y = self.cagir(o, "modeller.opencode_anahtar_kaydet", {"anahtar": "iki kelime"})
        self.assertEqual(y["hata"]["kod"], "anahtar_gecersiz")

    def test_alt_modeller(self):
        o = self.kur(_ortam())
        y = self.cagir(o, "modeller.alt_modeller")["sonuc"]
        self.assertEqual([m["ad"] for m in y["opencode"]],
                         ["GLM-5.3", "Kimi K3.1 Pro", "DeepSeek V4.1 Flash 1214", "GLM-5.4", "DeepSeek V4 Pro",
                          "GPT-6 Luna"])
        self.assertEqual(y["varsayilan"]["opencode"], "opencode-go/glm-5.3")


if __name__ == "__main__":
    unittest.main()
