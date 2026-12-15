"""Stüdyo iş deposu: türler, klasör düzeni, kurallar, Beyin bağlama, kalıcılık."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"

if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import isler  # noqa: E402
from studyo.isler import IsDeposu  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402

SAHTE_BEYIN = r'''
import json, sys
from pathlib import Path
kasa = Path(__file__).resolve().parent
ayar = json.loads((kasa / "sahte.json").read_text(encoding="utf-8"))
argv = [a for a in sys.argv[1:] if a != "--json"]
girdi = sys.stdin.read() if argv[0] in ("note-create", "note-edit") else ""
with (kasa / "cagrilar.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"args": argv, "girdi": girdi, "cwd": str(Path.cwd())}) + "\n")
komut = argv[0]
if komut in ayar.get("basarisiz", []):
    sys.stderr.write("sahte hata")
    sys.exit(1)
if komut == "note-read":
    var = ayar.get("var")
    print(json.dumps({"source": argv[1], "exists": bool(var), "sha256": "ab" * 32 if var else None, "content": "eski" if var else None}))
elif komut == "bagla":
    print(json.dumps({"project": ayar.get("proje", "Kanal")}))
else:
    print("{}")
'''


class Temel(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.kok = Path(self._t.name) / "kok"
        self.isler = Path(self._t.name) / "isler"
        self.isler.mkdir()
        self.depo = IsDeposu(self.kok)

    def git_deposu(self, ad="repo"):
        yol = self.isler / ad
        yol.mkdir()
        subprocess.run(["git", "init", "-q", str(yol)], check=True)
        return yol

    def sahte_kasa(self, **ayar):
        kasa = Path(self._t.name) / "kasa"
        kasa.mkdir(exist_ok=True)
        (kasa / "beyin.py").write_text(SAHTE_BEYIN, encoding="utf-8")
        (kasa / ".beyin-version").write_text("3\n", encoding="utf-8")
        (kasa / "sahte.json").write_text(json.dumps(ayar), encoding="utf-8")
        return kasa

    def cagrilar(self, kasa):
        yol = kasa / "cagrilar.jsonl"
        if not yol.exists():
            return []
        return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines() if s]


class OlusturTesti(Temel):
    def test_uretim_klasor_duzeni(self):
        klasor = self.isler / "Kanal"
        is_ = self.depo.olustur(ad="Kanal", tur="uretim", klasor=str(klasor))
        for alt in ("referanslar", "ciktilar", "notlar"):
            self.assertTrue((klasor / alt).is_dir(), alt)
        self.assertTrue(is_["kimlik"].startswith("is-"))
        self.assertEqual(len(is_["kimlik"]), 3 + 8)
        self.assertEqual(is_["varsayilan_model"], "claude")
        self.assertIsNone(is_["beyin"])
        self.assertNotIn("uyari", is_)

    def test_uretim_mevcut_icerige_dokunmaz(self):
        klasor = self.isler / "Var"
        (klasor / "notlar").mkdir(parents=True)
        (klasor / "notlar" / "a.md").write_text("kalsın", encoding="utf-8")
        self.depo.olustur(ad="Var", tur="uretim", klasor=str(klasor))
        self.assertEqual((klasor / "notlar" / "a.md").read_text(encoding="utf-8"), "kalsın")
        self.assertTrue((klasor / "ciktilar").is_dir())

    def test_kod_klasoru_yok_hata(self):
        with self.assertRaises(HataYanit) as c:
            self.depo.olustur(ad="K", tur="kod", klasor=str(self.isler / "yok"))
        self.assertEqual(c.exception.kod, "klasor_yok")
        self.assertFalse((self.isler / "yok").exists())

    def test_kod_git_yok_uyari(self):
        klasor = self.isler / "duz"
        klasor.mkdir()
        is_ = self.depo.olustur(ad="K", tur="kod", klasor=str(klasor))
        self.assertEqual(is_["uyari"], "git_yok")
        self.assertFalse((klasor / ".git").exists())
        self.assertNotIn("uyari", self.depo.al(is_["kimlik"]))

    def test_kod_git_var_uyari_yok(self):
        klasor = self.git_deposu()
        is_ = self.depo.olustur(ad="K", tur="kod", klasor=str(klasor))
        self.assertNotIn("uyari", is_)

    def test_ad_dogrulama(self):
        klasor = self.isler / "a"
        for ad in ("", "   ", "x" * 81, None):
            with self.assertRaises(HataYanit) as c:
                self.depo.olustur(ad=ad, tur="uretim", klasor=str(klasor))
            self.assertEqual(c.exception.kod, "gecersiz_ad")
        self.depo.olustur(ad="x" * 80, tur="uretim", klasor=str(klasor))

    def test_tur_ve_model_dogrulama(self):
        with self.assertRaises(HataYanit) as c:
            self.depo.olustur(ad="A", tur="baska", klasor=str(self.isler / "a"))
        self.assertEqual(c.exception.kod, "gecersiz_tur")
        with self.assertRaises(HataYanit) as c:
            self.depo.olustur(ad="A", tur="uretim", klasor=str(self.isler / "a"), varsayilan_model="gpt")
        self.assertEqual(c.exception.kod, "gecersiz_model")

    def test_kalicilik(self):
        a = self.depo.olustur(ad="Bir", tur="uretim", klasor=str(self.isler / "bir"))
        b = self.depo.olustur(ad="İki", tur="uretim", klasor=str(self.isler / "iki"))
        yeni = IsDeposu(self.kok)
        self.assertEqual([i["kimlik"] for i in yeni.liste()], [a["kimlik"], b["kimlik"]])
        veri = json.loads((self.kok / "studyo" / "isler.json").read_text(encoding="utf-8"))
        self.assertEqual(veri["surum"], 1)
        self.assertEqual(len(veri["isler"]), 2)

    def test_al_guncelle_kaldir(self):
        klasor = self.isler / "g"
        is_ = self.depo.olustur(ad="G", tur="uretim", klasor=str(klasor))
        g = self.depo.guncelle(is_["kimlik"], ad="Yeni ad", codex_ag=True, test_komutu="pytest")
        self.assertEqual(g["ad"], "Yeni ad")
        self.assertEqual(IsDeposu(self.kok).al(is_["kimlik"])["test_komutu"], "pytest")
        with self.assertRaises(HataYanit) as c:
            self.depo.guncelle(is_["kimlik"], klasor="/tmp")
        self.assertEqual(c.exception.kod, "gecersiz_alan")
        self.depo.kaldir(is_["kimlik"])
        self.assertTrue(klasor.is_dir())
        with self.assertRaises(HataYanit) as c:
            self.depo.al(is_["kimlik"])
        self.assertEqual(c.exception.kod, "is_yok")

    def test_turkce_bosluklu_yol(self):
        klasor = self.isler / "Kanal İşleri 🎬"
        is_ = self.depo.olustur(ad="Kanal İşleri 🎬", tur="uretim", klasor=str(klasor),
                                kurallar="Her zaman Türkçe yaz. 🎬")
        self.assertTrue((klasor / "ciktilar").is_dir())
        yeni = IsDeposu(self.kok).al(is_["kimlik"])
        self.assertEqual(yeni["ad"], "Kanal İşleri 🎬")
        self.assertEqual(Path(yeni["klasor"]), klasor.resolve())
        self.assertEqual((klasor / ".isci" / "Kurallar.md").read_text(encoding="utf-8"),
                         "Her zaman Türkçe yaz. 🎬")


class KurallarTesti(Temel):
    def test_kurallar_yerel(self):
        klasor = self.git_deposu()
        is_ = self.depo.olustur(ad="K", tur="kod", klasor=str(klasor), kurallar="- Testsiz birleştirme yok")
        self.assertEqual((klasor / ".isci" / "Kurallar.md").read_text(encoding="utf-8"), "- Testsiz birleştirme yok")
        dislama = (klasor / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertIn(".isci/", dislama.splitlines())
        self.assertNotIn("uyari", is_)
        # ikinci yazım dışlama satırını çoğaltmaz
        isler.kural_yaz(is_, "- yeni")
        dislama = (klasor / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertEqual(dislama.splitlines().count(".isci/"), 1)

    def test_kurallar_yerel_uretimde_exclude_yok(self):
        klasor = self.isler / "u"
        is_ = self.depo.olustur(ad="U", tur="uretim", klasor=str(klasor), kurallar="x")
        self.assertEqual((klasor / ".isci" / "Kurallar.md").read_text(encoding="utf-8"), "x")
        self.assertFalse((klasor / ".git").exists())
        self.assertNotIn("uyari", is_)

    def test_kurallar_beyin_yeni_not(self):
        kasa = self.sahte_kasa(var=False)
        klasor = self.isler / "b"
        klasor.mkdir()
        is_ = self.depo.olustur(ad="B", tur="uretim", klasor=str(klasor))
        is_["beyin"] = {"kasa": str(kasa), "proje": "Kanal"}
        sonuc = isler.kural_yaz(is_, "- Türkçe yaz 🎬")
        self.assertEqual(sonuc["yer"], "beyin")
        self.assertNotIn("uyari", sonuc)
        self.assertFalse((klasor / ".isci" / "Kurallar.md").exists())
        cagrilar = self.cagrilar(kasa)
        self.assertEqual([c["args"][0] for c in cagrilar], ["note-read", "note-edit"])
        istek = json.loads(cagrilar[1]["girdi"])
        self.assertEqual(istek["source"], "projects/Kanal/Kurallar.md")
        self.assertIsNone(istek["expected_sha256"])
        self.assertEqual(istek["content"], "- Türkçe yaz 🎬")

    def test_kurallar_beyin_var_olan_not_duzenlenir(self):
        kasa = self.sahte_kasa(var=True)
        klasor = self.isler / "b"
        klasor.mkdir()
        is_ = {"klasor": str(klasor), "tur": "uretim", "beyin": {"kasa": str(kasa), "proje": "Kanal"}}
        sonuc = isler.kural_yaz(is_, "yeni metin")
        self.assertEqual(sonuc["yer"], "beyin")
        cagrilar = self.cagrilar(kasa)
        self.assertEqual([c["args"][0] for c in cagrilar], ["note-read", "note-edit"])
        istek = json.loads(cagrilar[1]["girdi"])
        self.assertEqual(istek["expected_sha256"], "ab" * 32)
        self.assertEqual(istek["edits"], [{"old": "eski", "new": "yeni metin"}])
        self.assertNotIn("content", istek)

    def test_kurallar_beyin_basarisiz_yerele_duser(self):
        for basarisiz in (["note-edit"], ["note-read"]):
            with self.subTest(basarisiz=basarisiz):
                kasa = self.sahte_kasa(var=False, basarisiz=basarisiz)
                (kasa / "cagrilar.jsonl").unlink(missing_ok=True)
                klasor = self.isler / ("b" + basarisiz[0])
                klasor.mkdir()
                is_ = {"klasor": str(klasor), "tur": "uretim", "beyin": {"kasa": str(kasa), "proje": "Kanal"}}
                sonuc = isler.kural_yaz(is_, "yedek kural")
                self.assertEqual(sonuc["yer"], "yerel")
                self.assertEqual(sonuc["uyari"], "beyin_yazilamadi")
                self.assertEqual((klasor / ".isci" / "Kurallar.md").read_text(encoding="utf-8"), "yedek kural")

    def test_olustur_beyin_basarisiz_uyari_tasir(self):
        kasa = self.sahte_kasa(basarisiz=["note-edit"])
        klasor = self.isler / "o"
        klasor.mkdir()
        is_ = self.depo.olustur(ad="O", tur="uretim", klasor=str(klasor))
        self.depo.guncelle(is_["kimlik"], beyin={"kasa": str(kasa), "proje": "Kanal"})
        sonuc = self.depo.kurallar_yaz(is_["kimlik"], "k")
        self.assertEqual(sonuc["uyari"], "beyin_yazilamadi")

    def test_proje_adi_yol_kacirmaz(self):
        kasa = self.sahte_kasa()
        klasor = self.isler / "p"
        klasor.mkdir()
        is_ = {"klasor": str(klasor), "tur": "uretim", "beyin": {"kasa": str(kasa), "proje": "../kacak"}}
        sonuc = isler.kural_yaz(is_, "x")
        self.assertEqual(sonuc["yer"], "yerel")
        self.assertEqual(sonuc["uyari"], "beyin_yazilamadi")
        self.assertEqual(self.cagrilar(kasa), [])


_BEYIN_TESTLERI = KOK.parent / "tests"
try:
    sys.path.insert(0, str(_BEYIN_TESTLERI))
    from v3_package_helpers import install, isolated_env  # noqa: E402
    _VAR = True
except ImportError:
    _VAR = False


@unittest.skipUnless(_VAR, "Beyin deposu yok (v3_package_helpers): Beyin entegrasyon testi atlandı")
class GercekKasaYazmaTesti(unittest.TestCase):
    def kur(self, tmp):
        kok = Path(tmp)
        kasa, durum = kok / "Kasa", kok / "state"
        kasa.mkdir()
        kurulum = install(kasa, durum, isolated_env(kok / "home"))
        self.assertEqual(kurulum.returncode, 0, kurulum.stderr.decode("utf-8", "replace"))
        proje = kok / "kod" / "Uygulama"
        proje.mkdir(parents=True)
        is_ = {"ad": "Uygulama", "tur": "kod", "klasor": str(proje),
               "beyin": {"kasa": str(kasa), "proje": "Uygulama"}}
        return kasa, proje, is_

    def test_yeni_kasada_beyine_yazar(self):
        with tempfile.TemporaryDirectory(prefix="isci-isler-", ignore_cleanup_errors=True) as tmp:
            kasa, proje, is_ = self.kur(tmp)
            sonuc = isler.kural_yaz(is_, "# Kurallar\n- Her zaman Türkçe yaz\n")
            self.assertEqual(sonuc["yer"], "beyin", sonuc)
            self.assertNotIn("uyari", sonuc)
            self.assertFalse((proje / ".isci" / "Kurallar.md").exists())
            self.assertIn("Türkçe yaz", (kasa / sonuc["kaynak"]).read_text(encoding="utf-8"))

    def test_gercek_proje_klasoru_ve_guncelleme(self):
        with tempfile.TemporaryDirectory(prefix="isci-isler-", ignore_cleanup_errors=True) as tmp:
            kasa, _proje, is_ = self.kur(tmp)
            (kasa / "🏰 300-Projects").mkdir()
            sonuc = isler.kural_yaz(is_, "# Kurallar\n- Birinci kural\n")
            self.assertEqual(sonuc["yer"], "beyin", sonuc)
            self.assertEqual(sonuc["kaynak"], "🏰 300-Projects/Uygulama/Kurallar.md")
            # ikinci yazım var olan dosyayı expected_sha256 ile günceller (yeni klasör açmaz)
            sonuc = isler.kural_yaz(is_, "# Kurallar\n- İkinci kural\n")
            self.assertEqual(sonuc["yer"], "beyin", sonuc)
            self.assertEqual(sonuc["kaynak"], "🏰 300-Projects/Uygulama/Kurallar.md")
            self.assertIn("İkinci kural", (kasa / sonuc["kaynak"]).read_text(encoding="utf-8"))
            self.assertFalse((kasa / "projects").exists())


class BeyinBaglaTesti(Temel):
    def test_beyin_bagla_basarili(self):
        kasa = self.sahte_kasa(proje="Kanal")
        klasor = self.isler / "Kanal İşleri 🎬"
        is_ = self.depo.olustur(ad="Kanal", tur="uretim", klasor=str(klasor))
        sonuc = self.depo.beyin_bagla(is_["kimlik"], str(kasa))
        self.assertEqual(sonuc["durum"], "bagli")
        beyin = self.depo.al(is_["kimlik"])["beyin"]
        self.assertEqual(beyin["proje"], "Kanal")
        self.assertEqual(Path(beyin["kasa"]), kasa.resolve())
        cagri = self.cagrilar(kasa)[0]
        self.assertEqual(cagri["args"], ["bagla", "--ad", "Kanal"])
        self.assertEqual(Path(cagri["cwd"]).resolve(), klasor.resolve())

    def test_beyin_bagla_basarisiz_komut_doner(self):
        kasa = self.sahte_kasa(basarisiz=["bagla"])
        klasor = self.isler / "k"
        is_ = self.depo.olustur(ad="Kanal", tur="uretim", klasor=str(klasor))
        sonuc = self.depo.beyin_bagla(is_["kimlik"], str(kasa))
        self.assertEqual(sonuc["durum"], "elle")
        self.assertIn("beyin.py", sonuc["komut"])
        self.assertIn("bagla", sonuc["komut"])
        self.assertIn("Kanal", sonuc["komut"])
        self.assertIsNone(self.depo.al(is_["kimlik"])["beyin"])

    def test_beyin_bagla_kasa_yok(self):
        os.environ.pop("ISCI_YONET_KASA", None)
        is_ = {"ad": "A", "klasor": str(self.isler)}
        sonuc = isler.beyin_bagla(is_, str(self.isler / "kasa-degil"))
        self.assertEqual(sonuc["durum"], "kasa_yok")


if __name__ == "__main__":
    unittest.main()
