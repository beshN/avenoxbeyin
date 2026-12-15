"""Faz 2 Task 11: video/ses önizleme için `dosya.bilgi` (ffprobe isteğe bağlı)."""
import json
import os
import shutil
import stat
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

from studyo import dosyalar, eklentiler  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from tests.studyo_yardimci import kur  # noqa: E402

SAHTE_FFPROBE = """#!/bin/sh
printf '%s' '{"streams":[{"codec_type":"video","codec_name":"h264","width":1920,"height":1080},
{"codec_type":"audio","codec_name":"aac"}],"format":{"duration":"12.480000","size":"1234"}}'
"""


def _yukle(o):
    eklentiler.yukle(o.ctx, "studyo")


def _bilgi(o, yol, is_kimlik=None):
    """Kayıtlı `dosya.bilgi` işleyicisini doğrudan çağırır (servis kuyruğundan bağımsız)."""
    return o.servis._yontemler["dosya.bilgi"]({"is": is_kimlik or o.is_["kimlik"], "yol": yol})


class BilgiTesti(unittest.TestCase):
    def setUp(self):
        self.o = kur(self)
        _yukle(self.o)
        self.klasor = Path(self.o.is_["klasor"])
        self.bos_yol = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.bos_yol, True)

    def _yaz(self, ad, veri=b"\x00\x01video"):
        p = self.klasor / ad
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(veri)
        return p

    def test_kayitli_ve_arka_plan(self):
        self.assertIn("dosya.bilgi", self.o.servis._yontemler)
        self.assertIn("dosya.bilgi", self.o.servis._arka_plan)

    def test_bilgi_ffprobe_yok(self):
        self._yaz("a.mp4", b"x" * 2048)
        with mock.patch.dict(os.environ, {"PATH": str(self.bos_yol)}):
            b = _bilgi(self.o, "a.mp4")
        self.assertEqual(b["tur"], "video")
        self.assertEqual(b["boyut"], 2048)
        self.assertEqual(b["mime"], "video/mp4")
        self.assertIs(b["ffprobe"], False)
        for alan in ("sure", "genislik", "yukseklik", "kodek"):
            self.assertIsNone(b[alan])

    @unittest.skipIf(sys.platform == "win32", "sahte ffprobe bir sh betiğidir")
    def test_bilgi_ffprobe_var(self):
        betik = self.bos_yol / "ffprobe"
        betik.write_text(SAHTE_FFPROBE, encoding="utf-8")
        betik.chmod(betik.stat().st_mode | stat.S_IXUSR)
        self._yaz("kayit/b.webm", b"y" * 100)
        with mock.patch.dict(os.environ, {"PATH": str(self.bos_yol)}):
            b = _bilgi(self.o, "kayit/b.webm")
        self.assertIs(b["ffprobe"], True)
        self.assertEqual(b["tur"], "video")
        self.assertEqual(b["mime"], "video/webm")
        self.assertAlmostEqual(b["sure"], 12.48)
        self.assertEqual((b["genislik"], b["yukseklik"], b["kodek"]), (1920, 1080, "h264"))

    @unittest.skipIf(sys.platform == "win32", "sahte ffprobe bir sh betiğidir")
    def test_ses_dosyasi_kodegi(self):
        betik = self.bos_yol / "ffprobe"
        betik.write_text('#!/bin/sh\nprintf \'%s\' \'{"streams":[{"codec_type":"audio","codec_name":"mp3"}],'
                         '"format":{"duration":"3.5"}}\'\n', encoding="utf-8")
        betik.chmod(betik.stat().st_mode | stat.S_IXUSR)
        self._yaz("s.mp3")
        with mock.patch.dict(os.environ, {"PATH": str(self.bos_yol)}):
            b = _bilgi(self.o, "s.mp3")
        self.assertEqual((b["tur"], b["kodek"], b["sure"]), ("ses", "mp3", 3.5))
        self.assertIsNone(b["genislik"])

    @unittest.skipIf(sys.platform == "win32", "sahte ffprobe bir sh betiğidir")
    def test_ffprobe_zaman_asimi_ve_cop_cikti_hata_vermez(self):
        betik = self.bos_yol / "ffprobe"
        betik.write_text("#!/bin/sh\nprintf 'bu json degil'\n", encoding="utf-8")
        betik.chmod(betik.stat().st_mode | stat.S_IXUSR)
        self._yaz("c.mp4")
        with mock.patch.dict(os.environ, {"PATH": str(self.bos_yol)}):
            b = _bilgi(self.o, "c.mp4")
        self.assertIsNone(b["sure"])
        self.assertIs(b["ffprobe"], True)
        # zaman aşımı
        with mock.patch.dict(os.environ, {"PATH": str(self.bos_yol)}), \
                mock.patch("studyo.ek_video.subprocess.run", side_effect=subprocess.TimeoutExpired("ffprobe", 10)):
            b = _bilgi(self.o, "c.mp4")
        self.assertIsNone(b["sure"])

    def test_yol_kacisi(self):
        for kotu in ("../disari.mp4", "/etc/passwd", "a/../../x.mp4"):
            with self.assertRaises(HataYanit) as c:
                _bilgi(self.o, kotu)
            self.assertEqual(c.exception.kod, "gecersiz_yol", kotu)

    def test_yok_ve_klasor(self):
        (self.klasor / "d").mkdir()
        for yol in ("yok.mp4", "d"):
            with self.assertRaises(HataYanit) as c:
                _bilgi(self.o, yol)
            self.assertEqual(c.exception.kod, "dosya_yok")

    def test_bozuk_dosya_hata_vermez(self):
        self._yaz("bos.mp4", b"")
        b = _bilgi(self.o, "bos.mp4")  # gerçek ffprobe (varsa) sıfır baytlıkta hata verir
        self.assertEqual(b["tur"], "video")
        self.assertEqual(b["boyut"], 0)
        self.assertIsNone(b["sure"])

    def test_buyuk_video_icerik_gondermez(self):
        buyuk = self._yaz("buyuk.mp4", b"")
        with open(buyuk, "r+b") as f:
            f.truncate(dosyalar.BUYUK_SINIR + 4096)  # seyrek dosya
        b = _bilgi(self.o, "buyuk.mp4")
        self.assertEqual(b["tur"], "video")
        self.assertEqual(b["boyut"], dosyalar.BUYUK_SINIR + 4096)
        self.assertNotIn("base64", b)
        self.assertNotIn("icerik", b)
        okunan = self.o.servis._yontemler["dosya.oku"] if "dosya.oku" in self.o.servis._yontemler else None
        if okunan is None:
            okunan = lambda p: dosyalar.oku(self.o.is_, p["yol"])  # noqa: E731
        sonuc = okunan({"is": self.o.is_["kimlik"], "yol": "buyuk.mp4"})
        self.assertNotIn("base64", sonuc)
        self.assertNotIn("icerik", sonuc)
        # küçük video da içerik değil, yol ile gider
        self._yaz("kucuk.mp4", b"z" * 64)
        k = dosyalar.oku(self.o.is_, "kucuk.mp4")
        self.assertEqual(k["tur"], "video")
        self.assertIn("yol", k)
        self.assertNotIn("base64", k)

    def test_mutlak_yol_donulur(self):
        p = self._yaz("m.mp4")
        with mock.patch.dict(os.environ, {"PATH": str(self.bos_yol)}):
            b = _bilgi(self.o, "m.mp4")
        self.assertEqual(Path(b["mutlak"]), p.resolve())

    def test_servis_uzerinden(self):
        self._yaz("s.mp4", b"q" * 10)
        with mock.patch.dict(os.environ, {"PATH": str(self.bos_yol)}):
            self.o.servis.isle(json.dumps({"id": 7, "yontem": "dosya.bilgi",
                                           "params": {"is": self.o.is_["kimlik"], "yol": "s.mp4"}}))
            self.o.servis.bekle(5)
        yanit = next(json.loads(s) for s in self.o.cikti if json.loads(s).get("id") == 7)
        self.assertEqual(yanit["sonuc"]["boyut"], 10)

    @unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "gerçek ffprobe/ffmpeg yok")
    def test_gercek_ffprobe_webm_ve_mp4(self):
        for uz, ek in (("webm", ["-c:v", "libvpx"]), ("mp4", ["-c:v", "mpeg4"])):
            hedef = self.klasor / f"g.{uz}"
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10",
                                "-t", "1", *ek, str(hedef)], capture_output=True)
            if r.returncode != 0:
                self.skipTest(f"ffmpeg {uz} üretemedi")
            b = _bilgi(self.o, f"g.{uz}")
            self.assertTrue(b["ffprobe"])
            self.assertEqual((b["genislik"], b["yukseklik"]), (160, 90))
            self.assertAlmostEqual(b["sure"], 1.0, delta=0.3)
            self.assertTrue(b["kodek"])


if __name__ == "__main__":
    unittest.main()
