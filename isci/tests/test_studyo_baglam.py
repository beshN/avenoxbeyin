"""Stüdyo bağlam kurucu: kurallar + bellek özeti + tür yönergesi. Beyin hataları işi durdurmaz."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import baglam  # noqa: E402

_BEYIN_TESTLERI = KOK.parent / "tests"


def yerel_is(klasor, tur="uretim", ad="Kanal İşleri 🎬"):
    return {"kimlik": "is-00000000", "ad": ad, "tur": tur, "klasor": str(klasor), "beyin": None}


class YerelBaglamTesti(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.klasor = Path(self.tmp.name) / "Kanal İşleri 🎬"
        (self.klasor / ".isci" / "bellek").mkdir(parents=True)

    def test_yerel_kurallar_ve_bellek(self):
        (self.klasor / ".isci" / "Kurallar.md").write_text("- Türkçe yaz\n- Emoji kullan 🎬\n", encoding="utf-8")
        (self.klasor / ".isci" / "bellek" / "tarz.md").write_text("# Tarz\nKısa cümleler.\n", encoding="utf-8")
        metin, bilgi = baglam.onsoz_kur(yerel_is(self.klasor))
        for parca in ("--- İŞ ---", "Kanal İşleri 🎬", "Türkçe yaz", "--- BELLEK ---", "Kısa cümleler",
                      "--- İŞ TÜRÜ ---", "`ciktilar/`"):
            self.assertIn(parca, metin)
        self.assertLess(metin.index("--- İŞ ---"), metin.index("Türkçe yaz"))
        self.assertLess(metin.index("Türkçe yaz"), metin.index("--- BELLEK ---"))
        self.assertLess(metin.index("--- BELLEK ---"), metin.index("--- İŞ TÜRÜ ---"))
        self.assertEqual(bilgi["bellek"]["kaynak"], "yerel")
        self.assertEqual(bilgi["kurallar"]["kaynak"], "yerel")
        self.assertIsNone(bilgi["bellek"]["hata"])

    def test_kod_yonergesi(self):
        metin, _ = baglam.onsoz_kur(yerel_is(self.klasor, tur="kod"))
        self.assertIn("commit atma", metin)
        self.assertNotIn("`ciktilar/`", metin)

    def test_bos_is_yine_onsoz_uretir(self):
        metin, bilgi = baglam.onsoz_kur(yerel_is(self.klasor))
        self.assertIn("--- İŞ ---", metin)
        self.assertNotIn("--- BELLEK ---", metin)
        self.assertIsNone(bilgi["bellek"]["kaynak"])

    def test_bellek_siniri(self):
        (self.klasor / ".isci" / "bellek" / "uzun.md").write_text("# Uzun\n" + "x" * 5000, encoding="utf-8")
        for i in range(20):
            (self.klasor / ".isci" / "bellek" / f"n{i:02}.md").write_text(f"# Not {i}\n" + "y" * 300, encoding="utf-8")
        metin, bilgi = baglam.onsoz_kur(yerel_is(self.klasor), bellek_siniri=500)
        self.assertLessEqual(bilgi["bellek"]["karakter"], 500)
        govde = metin.split("--- BELLEK ---\n", 1)[1].split("--- İŞ TÜRÜ ---")[0]
        self.assertLessEqual(len(govde.strip()), 500)

    def test_sir_suzulur(self):
        (self.klasor / ".isci" / "Kurallar.md").write_text("anahtar: sk-ant-api03-" + "A" * 40 + "\n", encoding="utf-8")
        metin, _ = baglam.onsoz_kur(yerel_is(self.klasor))
        self.assertNotIn("A" * 40, metin)


class BeyinHatasiTesti(unittest.TestCase):
    def test_beyin_hatasi_isi_durdurmaz(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            kasa = Path(tmp) / "Kasa"
            kasa.mkdir()
            (kasa / ".beyin-version").write_text("3.0.0", encoding="utf-8")
            (kasa / "beyin.py").write_text("import sys; sys.stderr.write('bozuk'); sys.exit(1)\n", encoding="utf-8")
            klasor = Path(tmp) / "Proje"
            klasor.mkdir()
            is_ = {"ad": "Uygulama", "tur": "kod", "klasor": str(klasor), "beyin": {"kasa": str(kasa), "proje": "Uygulama"}}
            metin, bilgi = baglam.onsoz_kur(is_)
        self.assertIn("--- İŞ ---", metin)
        self.assertIn("--- İŞ TÜRÜ ---", metin)
        self.assertNotIn("--- BELLEK ---", metin)
        self.assertEqual(bilgi["bellek"]["kaynak"], "beyin")
        self.assertTrue(bilgi["bellek"]["hata"])
        self.assertTrue(bilgi["kurallar"].get("hata"))


try:
    sys.path.insert(0, str(_BEYIN_TESTLERI))
    from v3_package_helpers import install, isolated_env  # noqa: E402
    _VAR = True
except ImportError:
    _VAR = False


@unittest.skipUnless(_VAR, "Beyin deposu yok (v3_package_helpers): Beyin entegrasyon testi atlandı")
class BeyinBagliTesti(unittest.TestCase):
    def test_beyin_baglantili_kurallar(self):
        with tempfile.TemporaryDirectory(prefix="isci-baglam-", ignore_cleanup_errors=True) as tmp:
            kok = Path(tmp)
            kasa, durum = kok / "Kasa", kok / "state"
            kasa.mkdir()
            env = isolated_env(kok / "home")
            kurulum = install(kasa, durum, env)
            self.assertEqual(kurulum.returncode, 0, kurulum.stderr.decode("utf-8", "replace"))
            proje = kok / "kod" / "Uygulama"
            proje.mkdir(parents=True)
            klasor = kasa / "🏰 300-Projects" / "Uygulama"
            klasor.mkdir(parents=True, exist_ok=True)
            (klasor / "Kurallar.md").write_text("# Kurallar\n- Her zaman Türkçe yaz\n", encoding="utf-8")
            kod = ("import sys; sys.path.insert(0, sys.argv[1]); import beyin_v3_kapi as k; "
                   "print(k.link(sys.argv[2], sys.argv[3], sys.argv[4], confirm=lambda t: 'yes')['status'])")
            r = subprocess.run([sys.executable, "-c", kod, str(kasa / ".claude/scripts"), str(kasa), str(durum),
                                str(proje)], capture_output=True, text=True, encoding="utf-8", env=None)
            self.assertIn("linked", r.stdout, r.stderr)
            subprocess.run([sys.executable, str(kasa / "beyin.py"), "sync"], cwd=kasa, capture_output=True)
            is_ = {"ad": "Uygulama", "tur": "kod", "klasor": str(proje),
                   "beyin": {"kasa": str(kasa), "proje": "Uygulama"}}
            metin, bilgi = baglam.onsoz_kur(is_)
        self.assertIsNone(bilgi["kurallar"].get("hata"), bilgi)
        self.assertIn("Her zaman Türkçe yaz", metin)
        self.assertEqual(bilgi["kurallar"]["kaynak"], "beyin")
        self.assertEqual(bilgi["bellek"]["kaynak"], "beyin")
        self.assertIsNone(bilgi["bellek"]["hata"], bilgi)

    def test_beyin_bagliyken_yerel_kurallar_da_okunur(self):
        with tempfile.TemporaryDirectory(prefix="isci-baglam-", ignore_cleanup_errors=True) as tmp:
            kok = Path(tmp)
            kasa, durum = kok / "Kasa", kok / "state"
            kasa.mkdir()
            kurulum = install(kasa, durum, isolated_env(kok / "home"))
            self.assertEqual(kurulum.returncode, 0, kurulum.stderr.decode("utf-8", "replace"))
            proje = kok / "kod" / "Uygulama"
            (proje / ".isci").mkdir(parents=True)
            (proje / ".isci" / "Kurallar.md").write_text("- Yerel kural: commit atma\n", encoding="utf-8")
            is_ = {"ad": "Uygulama", "tur": "kod", "klasor": str(proje),
                   "beyin": {"kasa": str(kasa), "proje": "Uygulama"}}
            metin, bilgi = baglam.onsoz_kur(is_)
            self.assertIn("YEREL KURALLAR", metin)
            self.assertIn("Yerel kural: commit atma", metin)
            self.assertEqual(bilgi["kurallar"]["kaynak"], "beyin")
            self.assertEqual(bilgi["kurallar"]["yerel_kurallar"], str(proje / ".isci" / "Kurallar.md"))
            # boş yerel dosya eklenmez
            (proje / ".isci" / "Kurallar.md").write_text("  \n", encoding="utf-8")
            metin, bilgi = baglam.onsoz_kur(is_)
            self.assertNotIn("YEREL KURALLAR", metin)
            self.assertNotIn("yerel_kurallar", bilgi["kurallar"])


if __name__ == "__main__":
    unittest.main()
