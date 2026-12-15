"""Stüdyo dosyaları: ağaç, önizleme türleri, büyük dosya, yol kaçışı, çıktı kaydetme."""
import base64
import sys
import tempfile
import unittest
from pathlib import Path

PAKET = Path(__file__).resolve().parents[1] / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import dosyalar  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402


class DosyalarTest(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._t.cleanup)
        self.d = Path(self._t.name) / "İşler Klasör"
        self.d.mkdir()
        self.is_ = {"kimlik": "is-1", "tur": "uretim", "klasor": str(self.d)}

    def test_liste_gizler_ve_siralar(self):
        for ad in (".git", "node_modules", "__pycache__", ".isci", "ciktilar"):
            (self.d / ad).mkdir()
        (self.d / "b.txt").write_text("x", encoding="utf-8")
        (self.d / "ciktilar" / "k.md").write_text("# k", encoding="utf-8")
        liste = dosyalar.liste(self.is_)
        self.assertEqual([g["ad"] for g in liste], ["ciktilar", "b.txt"])
        self.assertTrue(liste[0]["klasor"])
        alt = dosyalar.liste(self.is_, "ciktilar")
        self.assertEqual(alt[0]["yol"], "ciktilar/k.md")
        self.assertEqual(alt[0]["boyut"], 3)

    def test_liste_sinir(self):
        for i in range(dosyalar.LISTE_SINIRI + 5):
            (self.d / f"f{i:05d}.txt").write_text("", encoding="utf-8")
        liste = dosyalar.liste(self.is_)
        self.assertEqual(len(liste), dosyalar.LISTE_SINIRI + 1)
        self.assertEqual(liste[-1], {"kesildi": True})

    def test_tur_tespiti(self):
        (self.d / "a.txt").write_text("merhaba 🎬 İ", encoding="utf-8")
        (self.d / "b.md").write_text("# Başlık", encoding="utf-8")
        (self.d / "c.png").write_bytes(b"\x89PNG\r\n")
        (self.d / "d.pdf").write_bytes(b"%PDF-1.4")
        (self.d / "e.mp4").write_bytes(b"\0\0\0\x18ftyp")
        (self.d / "f.mp3").write_bytes(b"ID3")
        (self.d / "g.bin").write_bytes(b"\0\1\2\3")
        (self.d / "h.xyz").write_text("düz metin", encoding="utf-8")
        o = dosyalar.oku(self.is_, "a.txt")
        self.assertEqual((o["tur"], o["icerik"]), ("metin", "merhaba 🎬 İ"))
        self.assertEqual(dosyalar.oku(self.is_, "b.md")["tur"], "markdown")
        g = dosyalar.oku(self.is_, "c.png")
        self.assertEqual((g["tur"], g["mime"]), ("gorsel", "image/png"))
        self.assertEqual(base64.b64decode(g["base64"]), b"\x89PNG\r\n")
        p = dosyalar.oku(self.is_, "d.pdf")
        self.assertEqual((p["tur"], p["mime"]), ("pdf", "application/pdf"))
        v = dosyalar.oku(self.is_, "e.mp4")
        self.assertEqual(v["tur"], "video")
        self.assertEqual(v["yol"], str((self.d / "e.mp4").resolve()))
        self.assertEqual(dosyalar.oku(self.is_, "f.mp3")["tur"], "ses")
        self.assertEqual(dosyalar.oku(self.is_, "g.bin")["tur"], "ikili")
        self.assertEqual(dosyalar.oku(self.is_, "h.xyz")["tur"], "metin")

    def test_buyuk_dosya(self):
        yol = self.d / "kayit.log"
        with open(yol, "wb") as f:
            f.truncate(26 * 1024 * 1024)
        o = dosyalar.oku(self.is_, "kayit.log")
        self.assertEqual(o["tur"], "buyuk")
        self.assertEqual(o["boyut"], 26 * 1024 * 1024)
        self.assertNotIn("icerik", o)
        self.assertNotIn("base64", o)
        with open(self.d / "film.mp4", "wb") as f:
            f.truncate(26 * 1024 * 1024)
        self.assertEqual(dosyalar.oku(self.is_, "film.mp4")["tur"], "buyuk")

    def test_yol_kacisi(self):
        (self.d.parent / "gizli.txt").write_text("s", encoding="utf-8")
        for kotu in ("../gizli.txt", "a/../../gizli.txt", str((self.d.parent / "gizli.txt").resolve())):
            with self.assertRaises(HataYanit) as c:
                dosyalar.oku(self.is_, kotu)
            self.assertEqual(c.exception.kod, "gecersiz_yol")
        with self.assertRaises(HataYanit):
            dosyalar.liste(self.is_, "..")
        with self.assertRaises(HataYanit):
            dosyalar.cikti_kaydet(self.is_, "../gizli.txt")

    def test_dosya_yok(self):
        with self.assertRaises(HataYanit) as c:
            dosyalar.oku(self.is_, "yok.txt")
        self.assertEqual(c.exception.kod, "dosya_yok")

    def test_cikti_kaydet_ad_cakismasi(self):
        (self.d / "ciktilar").mkdir()
        (self.d / "notlar").mkdir()
        (self.d / "notlar" / "rapor.md").write_text("bir", encoding="utf-8")
        self.assertEqual(dosyalar.cikti_kaydet(self.is_, "notlar/rapor.md"), {"hedef": "ciktilar/rapor.md"})
        self.assertEqual(dosyalar.cikti_kaydet(self.is_, "notlar/rapor.md"), {"hedef": "ciktilar/rapor-2.md"})
        self.assertEqual(dosyalar.cikti_kaydet(self.is_, "notlar/rapor.md"), {"hedef": "ciktilar/rapor-3.md"})
        self.assertEqual((self.d / "ciktilar" / "rapor-3.md").read_text(encoding="utf-8"), "bir")

    def test_cikti_zaten(self):
        (self.d / "ciktilar").mkdir()
        (self.d / "ciktilar" / "a.txt").write_text("x", encoding="utf-8")
        self.assertEqual(dosyalar.cikti_kaydet(self.is_, "ciktilar/a.txt"),
                         {"hedef": "ciktilar/a.txt", "zaten": True})

    def test_cikti_kod_isinde_olmaz(self):
        (self.d / "a.txt").write_text("x", encoding="utf-8")
        with self.assertRaises(HataYanit) as c:
            dosyalar.cikti_kaydet({**self.is_, "tur": "kod"}, "a.txt")
        self.assertEqual(c.exception.kod, "uretim_degil")


if __name__ == "__main__":
    unittest.main()
