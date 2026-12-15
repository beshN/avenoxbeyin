"""Geri sarma: adım/tur noktaları, "Buraya geri dön" (yeni/silinen dosyalar dahil), git ve gitsiz klasör,
klasör dışına dokunmama, modele sonraki turda not."""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import anlik, ek_geri_sarma, geri_sarma, olaylar  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from tests.studyo_yardimci import kur, olay_tetikle  # noqa: E402

GIT = shutil.which("git")


def git(klasor, *args):
    return subprocess.run(["git", "-C", str(klasor), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout


def agac(klasor) -> dict:
    """{göreli yol: içerik} (.git hariç)."""
    sonuc = {}
    for p in sorted(Path(klasor).rglob("*")):
        rel = p.relative_to(klasor).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        if p.is_symlink():
            sonuc[rel] = "->" + os.readlink(p)
        elif p.is_file():
            sonuc[rel] = p.read_text(encoding="utf-8")
    return sonuc


@unittest.skipUnless(GIT, "git yok")
class GeriSarmaTemel(unittest.TestCase):
    git_deposu = False

    def setUp(self):
        self.o = kur(self, tur="kod")
        p = mock.patch.object(anlik._yonet(), "KOK", self.o.kok)
        p.start()
        self.addCleanup(p.stop)
        self.k = Path(self.o.is_["klasor"])
        (self.k / "c.txt").write_text("ilk c", encoding="utf-8")
        (self.k / "kalan.txt").write_text("kalır", encoding="utf-8")
        if self.git_deposu:
            git(self.k, "init", "-q")
            (self.k / ".gitignore").write_text("gizli.log\n", encoding="utf-8")
            git(self.k, "add", "-A")
            git(self.k, "commit", "-q", "-m", "ilk")
            (self.k / "izlenmeyen.txt").write_text("kullanıcının", encoding="utf-8")
            (self.k / "gizli.log").write_text("yok sayılan", encoding="utf-8")
        ek_geri_sarma.kaydet(self.o.ctx)
        self.oturum = self.o.yonetici.ac(self.o.is_["kimlik"], "claude")["kimlik"]
        self.s = self.o.yonetici._acik[self.oturum].surucu

    def yontem(self, ad, **p):
        return self.o.servis._yontemler[ad]({"oturum": self.oturum, **p})

    def arac(self, ad, ozet, kimlik):
        olay_tetikle(self.o, self.oturum, olaylar.arac(kimlik, ad, ozet, "basladi"))
        olay_tetikle(self.o, self.oturum, olaylar.arac(kimlik, ad, ozet, "bitti"))

    def noktalar(self):
        return self.yontem("geri_sarma.liste")["noktalar"]

    def bir_tur(self):
        """Tur: a.txt yazılır; sonra c.txt silinir, b.txt eklenir, kalan.txt değişir."""
        self.o.yonetici.gonder(self.oturum, "özelliği ekle")
        (self.k / "a.txt").write_text("a1", encoding="utf-8")
        self.arac("yaz", "a.txt", "t1")
        (self.k / "c.txt").unlink()
        (self.k / "alt").mkdir()
        (self.k / "alt" / "b.txt").write_text("b", encoding="utf-8")
        (self.k / "kalan.txt").write_text("değişti", encoding="utf-8")
        self.arac("komut", "rm c.txt && ...", "t2")
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))


class GitsizGeriSarmaTesti(GeriSarmaTemel):
    def test_noktalar_zaman_cizelgesi(self):
        self.bir_tur()
        n = self.noktalar()
        self.assertEqual([x["cesit"] for x in n], ["tur_basi", "adim", "adim"])
        self.assertTrue(n[0]["etiket"].startswith("Tur başı: özelliği ekle"))
        self.assertEqual(n[1]["dosyalar"], [{"durum": "yeni", "yol": "a.txt"}])
        self.assertEqual(n[1]["etiket"], "Yazma: a.txt")
        self.assertEqual({d["yol"]: d["durum"] for d in n[2]["dosyalar"]},
                         {"c.txt": "silindi", "alt/b.txt": "yeni", "kalan.txt": "degisti"})
        self.assertNotIn("agac", n[0])
        akis = [e for e in self.o.yonetici.olaylar(self.oturum) if e["tur"] == "geri_nokta"]
        self.assertEqual([e["kimlik"] for e in akis], [x["kimlik"] for x in n])
        self.assertTrue(self.yontem("geri_sarma.liste")["destek"])

    def test_degismeyen_adim_nokta_uretmez(self):
        self.bir_tur()
        self.o.yonetici.gonder(self.oturum, "yalnız oku")
        self.arac("komut", "ls", "t3")
        self.arac("oku", "a.txt", "t4")
        self.assertEqual(len(self.noktalar()), 3)

    def test_buraya_geri_don(self):
        once = agac(self.k)
        self.bir_tur()
        sonra = agac(self.k)
        n = self.noktalar()
        r = self.yontem("geri_sarma.don", nokta=n[0]["kimlik"])
        self.assertEqual(r["durum"], "tamam")
        self.assertEqual(agac(self.k), once)
        self.assertFalse((self.k / "alt").exists())  # boş kalan klasör de gider
        self.assertEqual(r["silinen"], 2)
        ev = [e for e in self.o.yonetici.olaylar(self.oturum) if e["tur"] == "geri_sarma"]
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["nokta"], n[0]["kimlik"])
        # adım noktasına (ara hâl) dönüş
        self.yontem("geri_sarma.don", nokta=n[1]["kimlik"])
        self.assertEqual(agac(self.k), {**once, "a.txt": "a1"})
        # geri sarmayı geri al: dönmeden önceki hâl de bir noktadır
        tum = self.noktalar()
        ilk_once = next(x for x in tum if x["kimlik"] == r["once"])
        self.assertEqual(ilk_once["cesit"], "once")
        self.yontem("geri_sarma.don", nokta=r["once"])
        self.assertEqual(agac(self.k), sonra)

    def test_modele_not_sonraki_turda(self):
        self.bir_tur()
        n = self.noktalar()
        self.yontem("geri_sarma.don", nokta=n[1]["kimlik"])
        self.o.yonetici.gonder(self.oturum, "devam et")
        giden = self.s.gonderilen[-1]
        self.assertTrue(giden.startswith("[Not] "))
        self.assertIn("Yazma: a.txt", giden)
        self.assertIn("geri aldı", giden)
        self.assertTrue(giden.endswith("devam et"))
        kullanici = [e["metin"] for e in self.o.yonetici.olaylar(self.oturum) if e["tur"] == "kullanici"]
        self.assertEqual(kullanici[-1], "devam et")  # günlük değişmez
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))
        self.o.yonetici.gonder(self.oturum, "bir daha")
        self.assertEqual(self.s.gonderilen[-1], "bir daha")  # not bir kez gider

    def test_tur_surerken_reddedilir(self):
        self.bir_tur()
        n = self.noktalar()
        self.o.yonetici.gonder(self.oturum, "yeni iş")
        with self.assertRaises(HataYanit) as c:
            self.yontem("geri_sarma.don", nokta=n[0]["kimlik"])
        self.assertEqual(c.exception.kod, "tur_suruyor")

    def test_bilinmeyen_nokta(self):
        self.bir_tur()
        with self.assertRaises(HataYanit) as c:
            self.yontem("geri_sarma.don", nokta="n-yok")
        self.assertEqual(c.exception.kod, "nokta_yok")

    def test_tam_modda_onaysiz_calisir(self):
        self.assertEqual(self.o.yonetici.meta(self.oturum)["mod"], "tam")
        self.bir_tur()
        self.assertEqual(len(self.noktalar()), 3)

    def test_klasor_disina_dokunmaz(self):
        dis = self.o.kok / "dis"
        dis.mkdir()
        (dis / "x.txt").write_text("dışarıdaki", encoding="utf-8")
        try:
            os.symlink(dis, self.k / "bag")
        except (OSError, NotImplementedError):
            self.skipTest("sembolik bağ oluşturulamıyor")
        self.o.yonetici.gonder(self.oturum, "iş")
        (dis / "x.txt").write_text("ajan dışarıyı değiştirdi", encoding="utf-8")
        (dis / "y.txt").write_text("yeni dış", encoding="utf-8")
        (self.k / "a.txt").write_text("a", encoding="utf-8")
        self.arac("yaz", "a.txt", "t1")
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))
        self.yontem("geri_sarma.don", nokta=self.noktalar()[0]["kimlik"])
        self.assertFalse((self.k / "a.txt").exists())
        self.assertEqual((dis / "x.txt").read_text(encoding="utf-8"), "ajan dışarıyı değiştirdi")
        self.assertTrue((dis / "y.txt").exists())
        self.assertTrue((self.k / "bag").is_symlink())

    def test_dislanan_klasorler(self):
        (self.k / "node_modules").mkdir()
        (self.k / "node_modules" / "p.js").write_text("1", encoding="utf-8")
        self.o.yonetici.gonder(self.oturum, "iş")
        (self.k / "node_modules" / "p.js").write_text("2", encoding="utf-8")
        (self.k / "a.txt").write_text("a", encoding="utf-8")
        self.arac("komut", "npm i", "t1")
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))
        self.yontem("geri_sarma.don", nokta=self.noktalar()[0]["kimlik"])
        self.assertEqual((self.k / "node_modules" / "p.js").read_text(encoding="utf-8"), "2")
        self.assertFalse((self.k / "a.txt").exists())


class GitliGeriSarmaTesti(GeriSarmaTemel):
    git_deposu = True

    def test_kullanicinin_deposuna_dokunmaz(self):
        bas = git(self.k, "rev-parse", "HEAD")
        once = agac(self.k)
        self.bir_tur()
        git(self.k, "add", "a.txt")  # kullanıcı/ajan index'e eklemiş olsun
        index_sonra = git(self.k, "diff", "--cached", "--name-only")
        self.yontem("geri_sarma.don", nokta=self.noktalar()[0]["kimlik"])
        self.assertEqual(agac(self.k), once)
        self.assertEqual(git(self.k, "rev-parse", "HEAD"), bas)
        self.assertEqual(git(self.k, "stash", "list"), "")
        self.assertEqual(git(self.k, "diff", "--cached", "--name-only"), index_sonra)  # index'e dokunulmaz
        self.assertEqual((self.k / "izlenmeyen.txt").read_text(encoding="utf-8"), "kullanıcının")

    def test_yok_sayilan_dosyaya_dokunmaz(self):
        self.o.yonetici.gonder(self.oturum, "iş")
        (self.k / "gizli.log").write_text("tur içinde değişti", encoding="utf-8")
        (self.k / "a.txt").write_text("a", encoding="utf-8")
        self.arac("yaz", "a.txt", "t1")
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))
        self.yontem("geri_sarma.don", nokta=self.noktalar()[0]["kimlik"])
        self.assertEqual((self.k / "gizli.log").read_text(encoding="utf-8"), "tur içinde değişti")
        self.assertFalse((self.k / "a.txt").exists())


@unittest.skipUnless(GIT, "git yok")
class KapsamTesti(unittest.TestCase):
    def test_uretim_isinde_yok(self):
        o = kur(self, tur="uretim")
        ek_geri_sarma.kaydet(o.ctx)
        oturum = o.yonetici.ac(o.is_["kimlik"], "claude")["kimlik"]
        o.yonetici.gonder(oturum, "iş")
        r = o.servis._yontemler["geri_sarma.liste"]({"oturum": oturum})
        self.assertEqual(r, {"destek": False, "noktalar": []})
        with self.assertRaises(HataYanit):
            o.servis._yontemler["geri_sarma.don"]({"oturum": oturum, "nokta": "n-x"})

    def test_motor_gecersiz_hedef(self):
        o = kur(self, tur="kod")
        with self.assertRaises(HataYanit):
            geri_sarma.geri_don(o.kok, o.is_["klasor"], "--help")
        with self.assertRaises(HataYanit):
            geri_sarma.geri_don(o.kok, o.is_["klasor"], "0" * 40)

    def test_golge_depo_klasor_disinda(self):
        o = kur(self, tur="kod")
        geri_sarma.nokta_al(o.kok, o.is_["klasor"])
        g = geri_sarma.golge_dizini(o.kok, o.is_["klasor"])
        self.assertTrue((g / "HEAD").is_file())
        self.assertFalse((Path(o.is_["klasor"]) / ".git").exists())


if __name__ == "__main__":
    unittest.main()
