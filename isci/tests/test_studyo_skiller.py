"""Skill'ler ekranı (ek_skiller): kurulu + paketler, plan, kur, güncelle. Beyin kasası yoksa boş durum."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_skiller  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from tests.studyo_yardimci import kur  # noqa: E402

_BEYIN_TESTLERI = KOK.parent / "tests"
try:
    sys.path.insert(0, str(_BEYIN_TESTLERI))
    from v3_package_helpers import install, isolated_env  # noqa: E402
    _BEYIN_VAR = True
except ImportError:
    _BEYIN_VAR = False

FIXTURE = KOK / "tests" / "fixtures" / "beyin" / "skill_plan.json"


def _skill(dizin: Path, ad: str, aciklama: str = "Deneme skill", ek: str = "") -> Path:
    dizin.mkdir(parents=True, exist_ok=True)
    (dizin / "SKILL.md").write_text(f"---\nname: {ad}\ndescription: {aciklama}\n---\n# {ad}\n{ek}\n", encoding="utf-8")
    return dizin


class TemelTesti(unittest.TestCase):
    """Sahte kasa (yalnız dosya yapısı) ve sahte extras iskeleti; Beyin alt süreci çalışmaz."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="isci-skiller-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kasa = self.tmp / "Kasa"
        for i in ("agents", "claude", "kiro"):
            (self.kasa / f".{i}" / "skills").mkdir(parents=True)
        (self.kasa / "beyin.py").write_text("", encoding="utf-8")
        (self.kasa / ".beyin-version").write_text("3.0.0", encoding="utf-8")
        self.extras = self.tmp / "extras"
        _skill(self.extras / "video-motoru", "video-motoru", "Video üretir")
        _skill(self.extras / "ruya", "ruya", "Rüya günlüğü", "v1")
        (self.extras / "kullanim-paneli").mkdir()  # SKILL.md yok: paket sayılmaz
        env = mock.patch.dict(os.environ, {"ISCI_YONET_KASA": str(self.kasa), "ISCI_EXTRAS": str(self.extras),
                                           "HOME": str(self.tmp / "home"), "USERPROFILE": str(self.tmp / "home")})
        env.start()
        self.addCleanup(env.stop)

    def test_liste_kurulu_ve_paketler(self):
        _skill(self.kasa / ".agents" / "skills" / "beyin", "beyin", "Beyin kasası")
        for i in ("claude", "kiro"):
            os.symlink(self.kasa / ".agents" / "skills" / "beyin", self.kasa / f".{i}" / "skills" / "beyin")
        _skill(self.kasa / ".agents" / "skills" / "ruya", "ruya", "Rüya günlüğü", "v1")
        (self.kasa / ".agents" / "skills" / "yardimci-klasor").mkdir()  # SKILL.md yok: skill değil
        s = ek_skiller.liste({})
        self.assertEqual(s["kasa"], str(self.kasa.resolve()))
        kurulu = {k["ad"]: k for k in s["kurulu"]}
        self.assertEqual(set(kurulu), {"beyin", "ruya"})
        self.assertEqual(kurulu["beyin"]["istemciler"], ["agents", "claude", "kiro"])
        self.assertEqual(kurulu["ruya"]["istemciler"], ["agents"])
        self.assertEqual(kurulu["beyin"]["aciklama"], "Beyin kasası")
        self.assertEqual(kurulu["ruya"]["kaynak"], "paket")
        paketler = {p["ad"]: p for p in s["paketler"]}
        self.assertEqual(set(paketler), {"video-motoru", "ruya"})
        self.assertFalse(paketler["video-motoru"]["kurulu"])
        self.assertTrue(paketler["ruya"]["kurulu"])
        self.assertFalse(paketler["ruya"]["guncelleme"])
        self.assertEqual(paketler["video-motoru"]["aciklama"], "Video üretir")

    def test_guncelleme_tespiti(self):
        _skill(self.kasa / ".agents" / "skills" / "ruya", "ruya", "Rüya günlüğü", "v1")
        paket = {p["ad"]: p for p in ek_skiller.liste({})["paketler"]}["ruya"]
        self.assertFalse(paket["guncelleme"])
        # kullanıcının eklediği dosya güncelleme sayılmaz
        (self.kasa / ".agents" / "skills" / "ruya" / "notlarim.md").write_text("x", encoding="utf-8")
        self.assertFalse({p["ad"]: p for p in ek_skiller.liste({})["paketler"]}["ruya"]["guncelleme"])
        # paket değişince güncelleme var
        _skill(self.extras / "ruya", "ruya", "Rüya günlüğü", "v2")
        self.assertTrue({p["ad"]: p for p in ek_skiller.liste({})["paketler"]}["ruya"]["guncelleme"])
        # pakete yeni dosya eklenince de
        _skill(self.extras / "ruya", "ruya", "Rüya günlüğü", "v1")
        (self.extras / "ruya" / "yeni.md").write_text("y", encoding="utf-8")
        self.assertTrue({p["ad"]: p for p in ek_skiller.liste({})["paketler"]}["ruya"]["guncelleme"])

    def test_kur_onaysiz_reddedilir(self):
        for p in ({"paket": "ruya"}, {"paket": "ruya", "onay": False}, {"paket": "ruya", "onay": "evet"}):
            with self.assertRaises(HataYanit) as c:
                ek_skiller.kur(p)
            self.assertEqual(c.exception.kod, "onay_yok")

    def test_kur_adi_kacisi(self):
        (self.tmp / "disarida").mkdir()
        _skill(self.tmp / "disarida", "disarida")
        for ad in ("../x", "../disarida", "/etc", "a/b", "RUYA", "ruya/..", "", None, 5, "ruya\n"):
            for yontem, p in ((ek_skiller.plan, {"paket": ad}), (ek_skiller.kur, {"paket": ad, "onay": True}),
                              (ek_skiller.guncelle, {"ad": ad})):
                with self.subTest(ad=ad, y=yontem.__name__):
                    with self.assertRaises(HataYanit) as c:
                        yontem(p)
                    self.assertIn(c.exception.kod, ("gecersiz_paket", "paket_yok"))

    def test_sembolik_paket_reddedilir(self):
        _skill(self.tmp / "disarida", "disarida")
        os.symlink(self.tmp / "disarida", self.extras / "kacak")
        with self.assertRaises(HataYanit):
            ek_skiller.plan({"paket": "kacak"})
        self.assertNotIn("kacak", {p["ad"] for p in ek_skiller.liste({})["paketler"]})

    def test_extras_dizini_cozumu(self):
        with mock.patch.dict(os.environ, {"ISCI_EXTRAS": str(self.extras)}):
            self.assertEqual(ek_skiller.extras_dizini(), self.extras)
        with mock.patch.dict(os.environ, {"ISCI_EXTRAS": str(self.tmp / "yok")}):
            self.assertIsNone(ek_skiller.extras_dizini())
            self.assertEqual(ek_skiller.liste({})["paketler"], [])
        # env yok: paketli yerleşim (studyo/ nun 3 üstü) sonra depo kökü
        env = {k: v for k, v in os.environ.items() if k != "ISCI_EXTRAS"}
        paketli = self.tmp / "uygulama" / "py" / "isci" / "studyo"
        paketli.mkdir(parents=True)
        (self.tmp / "uygulama" / "extras").mkdir()
        sahte = paketli / "ek_skiller.py"
        sahte.write_text("", encoding="utf-8")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(ek_skiller, "__file__", str(sahte)):
            self.assertEqual(ek_skiller.extras_dizini(), (self.tmp / "uygulama" / "extras").resolve())
        with mock.patch.dict(os.environ, env, clear=True):
            depo = ek_skiller.extras_dizini()
            self.assertTrue(depo is None or depo.name == "extras")
            if depo is not None:
                self.assertEqual(depo, KOK.parent / "extras")

    def test_kasa_yok_bos_durum(self):
        with mock.patch.dict(os.environ, {"ISCI_YONET_KASA": str(self.tmp / "yok")}):
            self.assertEqual(ek_skiller.liste({}), {"kasa": None, "kurulu": [], "paketler": []})
            for yontem, p in ((ek_skiller.plan, {"paket": "ruya"}), (ek_skiller.kur, {"paket": "ruya", "onay": True}),
                              (ek_skiller.guncelle, {"ad": "ruya"})):
                with self.assertRaises(HataYanit) as c:
                    yontem(p)
                self.assertEqual(c.exception.kod, "kasa_yok")

    def test_yavaslar_arka_planda(self):
        o = kur(self)
        ek_skiller.kaydet(o.ctx)
        for ad in ("skill.liste", "skill.plan", "skill.kur", "skill.guncelle"):
            self.assertIn(ad, o.servis._arka_plan)


@unittest.skipUnless(_BEYIN_VAR, "Beyin deposu yok (v3_package_helpers): gerçek kasa testi atlandı")
class GercekKasaTesti(unittest.TestCase):
    """Atılabilir geçici kasada gerçek `beyin.py skill-import`."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="isci-skiller-kasa-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kasa, durum = self.tmp / "Kasa", self.tmp / "state"
        self.kasa.mkdir()
        self.env = isolated_env(self.tmp / "home")
        k = install(self.kasa, durum, self.env)
        self.assertEqual(k.returncode, 0, k.stderr.decode("utf-8", "replace"))
        self.extras = self.tmp / "extras"
        _skill(self.extras / "ruya", "ruya", "Rüya günlüğü", "v1")
        (self.extras / "ruya" / "betik.py").write_text("print(1)\n", encoding="utf-8")
        yama = mock.patch.dict(os.environ, {"ISCI_YONET_KASA": str(self.kasa), "ISCI_EXTRAS": str(self.extras),
                                            "HOME": self.env["HOME"], "USERPROFILE": self.env["HOME"],
                                            "BEYIN_V3_NO_SPAWN": "1"})
        yama.start()
        self.addCleanup(yama.stop)

    def test_plan_dondurur(self):
        p = ek_skiller.plan({"paket": "ruya"})
        self.assertEqual(p["ozet"]["ad"], "ruya")
        self.assertTrue(p["ozet"]["kurulabilir"])
        self.assertFalse(p["ozet"]["ad_alinmis"])
        self.assertEqual(p["ozet"]["dosya_sayisi"], 2)
        self.assertIn("betik.py", p["ozet"]["calistirilabilir"])
        self.assertEqual({d["yol"] for d in p["dosyalar"]}, {"SKILL.md", "betik.py"})
        self.assertFalse((self.kasa / ".agents" / "skills" / "ruya").exists())  # plan hiçbir şey yazmaz

    def test_kur_ve_tekrar(self):
        s = ek_skiller.kur({"paket": "ruya", "onay": True})
        self.assertTrue(s["kuruldu"])
        self.assertEqual(s["cakisma"], [])
        for i in ("agents", "claude", "kiro"):
            self.assertTrue((self.kasa / f".{i}" / "skills" / "ruya" / "SKILL.md").is_file(), i)
        liste = ek_skiller.liste({})
        self.assertIn("ruya", {k["ad"] for k in liste["kurulu"]})
        self.assertEqual([p["kurulu"] for p in liste["paketler"]], [True])
        with self.assertRaises(HataYanit) as c:
            ek_skiller.kur({"paket": "ruya", "onay": True})
        self.assertEqual(c.exception.kod, "zaten_kurulu")

    def test_guncelle(self):
        ek_skiller.kur({"paket": "ruya", "onay": True})
        with self.assertRaises(HataYanit) as c:
            ek_skiller.guncelle({"ad": "yok-boyle"})
        self.assertEqual(c.exception.kod, "paket_yok")
        _skill(self.extras / "ruya", "ruya", "Rüya günlüğü", "v2")
        (self.extras / "ruya" / "yeni.md").write_text("yeni", encoding="utf-8")
        self.assertTrue(ek_skiller.liste({})["paketler"][0]["guncelleme"])
        s = ek_skiller.guncelle({"ad": "ruya"})
        self.assertTrue(s["guncellendi"])
        self.assertEqual(s["cakisma"], [])
        self.assertIn("v2", (self.kasa / ".agents" / "skills" / "ruya" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertTrue((self.kasa / ".claude" / "skills" / "ruya" / "yeni.md").is_file())  # ayna da güncel
        self.assertFalse(ek_skiller.liste({})["paketler"][0]["guncelleme"])
        self.assertTrue((self.kasa / ".agents" / ".skill-backups" / s["yedek"] / "SKILL.md").is_file())
        # eski sürüm yedeğinde kaldı, hazırlık klasörü kalmadı
        self.assertFalse((self.kasa / ".agents" / "skills" / ".guncelle-ruya").exists())

    def test_guncelle_kurulu_degil(self):
        with self.assertRaises(HataYanit) as c:
            ek_skiller.guncelle({"ad": "ruya"})
        self.assertEqual(c.exception.kod, "kurulu_degil")


class FixtureTesti(unittest.TestCase):
    def test_fixture_biciminin_ozeti(self):
        veri = json.loads(FIXTURE.read_text(encoding="utf-8"))
        ozet = ek_skiller._ozet(veri["plan"])
        self.assertEqual(ozet["ad"], "video-motoru")
        self.assertIn("on-kontrol.py", ozet["calistirilabilir"])
        self.assertEqual(ozet["dosya_sayisi"], 15)
        self.assertTrue(len(ek_skiller._dosyalar(veri["plan"])) >= 1)
        self.assertEqual(veri["ikinci_kurulum"]["message"], "skill name already exists")
        self.assertIn(".agents/skills/video-motoru/", veri["plan"]["writes"])


if __name__ == "__main__":
    unittest.main()
