"""Stüdyo anlık görüntü: ağacı değiştirmez, değişiklik listesi, geri al, git yoksa kopya, yol kaçışı."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import anlik  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402


def git(klasor, *a):
    return subprocess.run(["git", "-C", str(klasor), *a], capture_output=True, check=True).stdout


def depo_kur(klasor, autocrlf=False):
    git(klasor, "init", "-q")
    git(klasor, "config", "user.email", "t@t")
    git(klasor, "config", "user.name", "t")
    git(klasor, "config", "core.autocrlf", "true" if autocrlf else "false")


class AnlikTesti(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="anlik ÇŞ "))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kok = self.tmp / "kok"
        self.d = self.tmp / "iş klasörü"
        self.d.mkdir()
        p = mock.patch.object(anlik._yonet(), "KOK", self.kok)
        p.start()
        self.addCleanup(p.stop)

    def depo(self):
        depo_kur(self.d)
        (self.d / "a.txt").write_text("bir\niki\n", encoding="utf-8")
        (self.d / "b.txt").write_text("sil beni\n", encoding="utf-8")
        git(self.d, "add", ".")
        git(self.d, "commit", "-qm", "ilk")

    def test_anlik_agaci_degistirmez(self):
        self.depo()
        (self.d / "a.txt").write_text("bir\nüç 😀\n", encoding="utf-8")
        (self.d / "c.txt").write_text("c\n", encoding="utf-8")
        git(self.d, "add", "c.txt")
        (self.d / "u.txt").write_text("izlenmeyen\n", encoding="utf-8")

        def durum():
            return (git(self.d, "status", "--porcelain=v2"), git(self.d, "ls-files", "-s"),
                    git(self.d, "diff", "--cached"), git(self.d, "stash", "list"),
                    (self.d / "a.txt").read_bytes())
        once = durum()
        a = anlik.al(str(self.d))
        self.assertEqual(a["tur"], "git")
        self.assertEqual(a["izlenmeyen"], ["u.txt"])
        self.assertEqual(durum(), once)

    def test_degisiklik_listesi(self):
        self.depo()
        a = anlik.al(str(self.d))
        (self.d / "a.txt").write_text("bir\nüç\n", encoding="utf-8")
        (self.d / "b.txt").unlink()
        (self.d / "yeni.txt").write_text("merhaba 😀\n", encoding="utf-8")
        liste = {x["yol"]: x for x in anlik.degisiklikler(str(self.d), a)}
        self.assertEqual({k: v["durum"] for k, v in liste.items()},
                         {"a.txt": "degisti", "b.txt": "silindi", "yeni.txt": "yeni"})
        self.assertIn("+üç", liste["a.txt"]["diff"])
        self.assertIn("+merhaba 😀", liste["yeni.txt"]["diff"])
        self.assertIn("-sil beni", liste["b.txt"]["diff"])

    def test_diff_kesilir(self):
        self.depo()
        a = anlik.al(str(self.d))
        (self.d / "buyuk.txt").write_text("x" * 300_000 + "\n", encoding="utf-8")
        (x,) = anlik.degisiklikler(str(self.d), a)
        self.assertTrue(x["kesildi"])
        self.assertLessEqual(len(x["diff"].encode()), 200 * 1024)

    def test_baslangicta_kirli_agac_degisiklik_sayilmaz(self):
        self.depo()
        (self.d / "a.txt").write_text("önceden kirli\n", encoding="utf-8")
        a = anlik.al(str(self.d))
        self.assertEqual(anlik.degisiklikler(str(self.d), a), [])
        (self.d / "a.txt").write_text("tur içinde\n", encoding="utf-8")
        anlik.geri_al(str(self.d), a, "a.txt")
        self.assertEqual((self.d / "a.txt").read_text(encoding="utf-8"), "önceden kirli\n")

    def test_geri_al_duzenlenen(self):
        self.depo()
        a = anlik.al(str(self.d))
        (self.d / "a.txt").write_text("bozuk\n", encoding="utf-8")
        (self.d / "b.txt").unlink()
        anlik.geri_al(str(self.d), a, "a.txt")
        anlik.geri_al(str(self.d), a, "b.txt")
        self.assertEqual((self.d / "a.txt").read_text(encoding="utf-8"), "bir\niki\n")
        self.assertEqual((self.d / "b.txt").read_text(encoding="utf-8"), "sil beni\n")

    def test_geri_al_yeni_dosya_siler(self):
        self.depo()
        a = anlik.al(str(self.d))
        (self.d / "yeni.txt").write_text("x\n", encoding="utf-8")
        git(self.d, "add", "yeni.txt")
        anlik.geri_al(str(self.d), a, "yeni.txt")
        self.assertFalse((self.d / "yeni.txt").exists())
        self.assertEqual(git(self.d, "ls-files", "yeni.txt"), b"")

    def test_onceden_izlenmeyen_dosyaya_dokunmaz(self):
        self.depo()
        (self.d / "not.txt").write_text("benim\n", encoding="utf-8")
        a = anlik.al(str(self.d))
        self.assertEqual(anlik.degisiklikler(str(self.d), a), [])
        anlik.geri_al(str(self.d), a, "not.txt")
        self.assertEqual((self.d / "not.txt").read_text(encoding="utf-8"), "benim\n")

    def test_git_yok_kopya(self):
        (self.d / "a.txt").write_text("bir\n", encoding="utf-8")
        (self.d / "k.txt").write_text("silinecek\n", encoding="utf-8")
        a = anlik.al(str(self.d))
        self.assertEqual(a["tur"], "kopya")
        self.assertTrue(str(a["dizin"]).startswith(str(self.kok / "studyo" / "anlik")))
        anlik.kopyala(a, "a.txt")
        anlik.kopyala(a, "k.txt")
        anlik.kopyala(a, "yeni.txt")  # henüz yok
        (self.d / "a.txt").write_text("iki 😀\n", encoding="utf-8")
        (self.d / "k.txt").unlink()
        (self.d / "yeni.txt").write_text("y\n", encoding="utf-8")
        liste = {x["yol"]: x["durum"] for x in anlik.degisiklikler(str(self.d), a)}
        self.assertEqual(liste, {"a.txt": "degisti", "k.txt": "silindi", "yeni.txt": "yeni"})
        for y in ("a.txt", "k.txt", "yeni.txt"):
            anlik.geri_al(str(self.d), a, y)
        self.assertEqual((self.d / "a.txt").read_text(encoding="utf-8"), "bir\n")
        self.assertEqual((self.d / "k.txt").read_text(encoding="utf-8"), "silinecek\n")
        self.assertFalse((self.d / "yeni.txt").exists())

    def test_kopya_ikinci_kopyalama_ilk_hali_korur(self):
        (self.d / "a.txt").write_text("bir\n", encoding="utf-8")
        a = anlik.al(str(self.d))
        anlik.kopyala(a, "a.txt")
        (self.d / "a.txt").write_text("iki\n", encoding="utf-8")
        anlik.kopyala(a, "a.txt")
        anlik.geri_al(str(self.d), a, "a.txt")
        self.assertEqual((self.d / "a.txt").read_text(encoding="utf-8"), "bir\n")

    def test_yol_kacisi(self):
        self.depo()
        a = anlik.al(str(self.d))
        (self.tmp / "x").write_text("dış\n", encoding="utf-8")
        with self.assertRaises(HataYanit) as c:
            anlik.geri_al(str(self.d), a, "../x")
        self.assertEqual(c.exception.kod, "gecersiz_yol")
        with self.assertRaises(HataYanit):
            anlik.geri_al(str(self.d), a, str(self.tmp / "x"))
        self.assertTrue((self.tmp / "x").exists())
        k = anlik.al(str(self.tmp / "kok"))  # git değil: kopya türü
        with self.assertRaises(HataYanit):
            anlik.kopyala(k, "../x")

    def test_crlf_korunur(self):
        depo_kur(self.d, autocrlf=False)
        (self.d / "w.txt").write_bytes(b"bir\r\niki\r\n")
        git(self.d, "add", ".")
        git(self.d, "commit", "-qm", "ilk")
        a = anlik.al(str(self.d))
        (self.d / "w.txt").write_bytes(b"degisti\r\n")
        anlik.geri_al(str(self.d), a, "w.txt")
        self.assertEqual((self.d / "w.txt").read_bytes(), b"bir\r\niki\r\n")

    def test_bos_depo_commitsiz(self):
        depo_kur(self.d)
        (self.d / "a.txt").write_text("x\n", encoding="utf-8")
        a = anlik.al(str(self.d))
        self.assertEqual(anlik.degisiklikler(str(self.d), a), [])
        (self.d / "b.txt").write_text("y\n", encoding="utf-8")
        self.assertEqual([x["yol"] for x in anlik.degisiklikler(str(self.d), a)], ["b.txt"])


if __name__ == "__main__":
    unittest.main()
