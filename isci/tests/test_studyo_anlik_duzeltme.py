"""Faz 1 son inceleme: anlık görüntü düzeltmeleri (I10, M5)."""
import json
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

from studyo import anlik, olaylar  # noqa: E402
from studyo.isler import IsDeposu  # noqa: E402
from studyo.oturum import OturumYoneticisi  # noqa: E402
from tests.studyo_yardimci import SahteSurucu  # noqa: E402


def git(klasor, *a):
    return subprocess.run(["git", "-C", str(klasor), *a], capture_output=True, check=True).stdout


class Taban(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="anlik düz "))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kok = self.tmp / "kok"
        p = mock.patch.object(anlik._yonet(), "KOK", self.kok)
        p.start()
        self.addCleanup(p.stop)

    def depo(self, d):
        d.mkdir(parents=True, exist_ok=True)
        git(d, "init", "-q")
        git(d, "config", "user.email", "t@t")
        git(d, "config", "user.name", "t")
        git(d, "config", "core.autocrlf", "false")


class AltKlasorDepo(Taban):
    def test_is_klasoru_depo_alt_klasoru(self):
        r = self.tmp / "depo"
        self.depo(r)
        d = r / "alt iş"
        d.mkdir()
        (d / "a.txt").write_text("bir\n", encoding="utf-8")
        (r / "kardes.txt").write_text("k\n", encoding="utf-8")
        git(r, "add", ".")
        git(r, "commit", "-qm", "ilk")
        a = anlik.al(str(d))
        (d / "a.txt").write_text("iki\n", encoding="utf-8")
        (d / "yeni.txt").write_text("y\n", encoding="utf-8")
        (r / "kardes.txt").write_text("değişti\n", encoding="utf-8")
        liste = {x["yol"]: x for x in anlik.degisiklikler(str(d), a)}
        self.assertEqual(set(liste), {"a.txt", "yeni.txt"})
        self.assertEqual(liste["a.txt"]["durum"], "degisti")
        self.assertIn("+iki", liste["a.txt"]["diff"])
        self.assertIn("a/a.txt", liste["a.txt"]["diff"])
        anlik.geri_al(str(d), a, "a.txt")
        self.assertEqual((d / "a.txt").read_text(encoding="utf-8"), "bir\n")
        anlik.geri_al(str(d), a, "yeni.txt")
        self.assertFalse((d / "yeni.txt").exists())
        self.assertEqual((r / "kardes.txt").read_text(encoding="utf-8"), "değişti\n")


class OncedenIzlenmeyen(Taban):
    def test_duzenleme_listelenir_ve_geri_alinir(self):
        d = self.tmp / "iş"
        self.depo(d)
        (d / "a.txt").write_text("a\n", encoding="utf-8")
        git(d, "add", ".")
        git(d, "commit", "-qm", "ilk")
        (d / "not.txt").write_text("benim\n", encoding="utf-8")
        (d / "sil.txt").write_text("kalsın\n", encoding="utf-8")
        a = anlik.al(str(d))
        self.assertEqual(anlik.degisiklikler(str(d), a), [])
        (d / "not.txt").write_text("model bozdu\n", encoding="utf-8")
        (d / "sil.txt").unlink()
        liste = {x["yol"]: x for x in anlik.degisiklikler(str(d), a)}
        self.assertEqual({k: v["durum"] for k, v in liste.items()}, {"not.txt": "degisti", "sil.txt": "silindi"})
        self.assertIn("+model bozdu", liste["not.txt"]["diff"])
        anlik.geri_al(str(d), a, "not.txt")
        anlik.geri_al(str(d), a, "sil.txt")
        self.assertEqual((d / "not.txt").read_text(encoding="utf-8"), "benim\n")
        self.assertEqual((d / "sil.txt").read_text(encoding="utf-8"), "kalsın\n")
        self.assertEqual(anlik.degisiklikler(str(d), a), [])


class M5DevNull(Taban):
    def test_windows_devnull_kullanilmaz(self):
        d = self.tmp / "iş"
        self.depo(d)
        (d / "a.txt").write_text("a\n", encoding="utf-8")
        git(d, "add", ".")
        git(d, "commit", "-qm", "ilk")
        a = anlik.al(str(d))
        (d / "yeni.txt").write_text("merhaba\n", encoding="utf-8")
        with mock.patch.object(anlik.os, "devnull", "nul"):
            liste = anlik.degisiklikler(str(d), a)
        self.assertEqual(liste[0]["yol"], "yeni.txt")
        self.assertIn("+merhaba", liste[0]["diff"])


class GitsizKodIsiOturum(Taban):
    def setUp(self):
        super().setUp()
        self.d = self.tmp / "gitsiz"
        self.d.mkdir()
        (self.d / "a.txt").write_text("bir\n", encoding="utf-8")
        (self.d / "b.txt").write_text("iki\n", encoding="utf-8")
        self.depo_ = IsDeposu(self.kok)
        self.is_ = self.depo_.olustur(ad="Gitsiz", tur="kod", klasor=str(self.d))
        SahteSurucu.ornekler = []
        self.y = OturumYoneticisi(self.kok, self.depo_, lambda a, v: None,
                                  surucu_fabrikasi=lambda m, **kw: SahteSurucu(**kw))

    def ilk_anlik(self, o):
        return self.y.meta(o)["anlikler"][0]["anlik"]

    def test_yazma_oncesi_kopyalanir(self):
        o = self.y.ac(self.is_["kimlik"], "claude", "onayli")["kimlik"]
        self.y.gonder(o, "düzenle")
        s = SahteSurucu.ornekler[-1]
        s.olay(olaylar.onay_iste("k1", "duzenle", "a.txt", {"file_path": str(self.d / "a.txt")}, ["izin", "red"],
                                 yollar=[str(self.d / "a.txt")]))
        s.olay(olaylar.arac("t2", "yaz", "b.txt", "basladi", dosyalar=[str(self.d / "b.txt")]))
        s.olay(olaylar.arac("t3", "yaz", "c.txt", "basladi", dosyalar=[str(self.d / "c.txt")]))
        (self.d / "a.txt").write_text("BİR\n", encoding="utf-8")
        (self.d / "b.txt").write_text("İKİ\n", encoding="utf-8")
        (self.d / "c.txt").write_text("yeni\n", encoding="utf-8")
        a = self.ilk_anlik(o)
        self.assertEqual(a["tur"], "kopya")
        liste = {x["yol"]: x["durum"] for x in anlik.degisiklikler(str(self.d), a)}
        self.assertEqual(liste, {"a.txt": "degisti", "b.txt": "degisti", "c.txt": "yeni"})
        anlik.geri_al(str(self.d), a, "a.txt")
        self.assertEqual((self.d / "a.txt").read_text(encoding="utf-8"), "bir\n")

    def test_ikinci_turda_ilk_hal_korunur(self):
        o = self.y.ac(self.is_["kimlik"], "claude", "onayli")["kimlik"]
        s = SahteSurucu.ornekler[-1]
        self.y.gonder(o, "bir")
        s.olay(olaylar.arac("t1", "duzenle", "a.txt", "basladi", dosyalar=["a.txt"]))
        (self.d / "a.txt").write_text("tur1\n", encoding="utf-8")
        s.olay(olaylar.tur_bitti("tamam"))
        self.y.gonder(o, "iki")
        s.olay(olaylar.arac("t2", "duzenle", "a.txt", "basladi", dosyalar=["a.txt"]))
        (self.d / "a.txt").write_text("tur2\n", encoding="utf-8")
        a = self.ilk_anlik(o)
        anlik.geri_al(str(self.d), a, "a.txt")
        self.assertEqual((self.d / "a.txt").read_text(encoding="utf-8"), "bir\n")
        self.assertEqual(len(self.y.meta(o)["anlikler"]), 1)


if __name__ == "__main__":
    unittest.main()
