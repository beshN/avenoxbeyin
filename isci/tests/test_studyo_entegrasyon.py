"""Faz 2 Task 12: dalgalar arası entegrasyon düzeltmeleri (Türkçe adlı sırlar, sahte servis korumaları)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import surec  # noqa: E402
from tests.studyo_yardimci import kur  # noqa: E402

UI = KOK / "masaustu" / "ui"


class TurkceSirTesti(unittest.TestCase):
    def test_turkce_adli_sirlar_gizlenir(self):
        for metin, sir in (("parola=abc123", "abc123"), ("şifre: xyz123", "xyz123"), ("Şifresi = Gizli-9988", "Gizli-9988"),
                           ('{"sifre": "qwe789"}', "qwe789"), ("jeton=t0k3nDegeri", "t0k3nDegeri"),
                           ("api anahtarı: ab12cd34ef", "ab12cd34ef")):
            with self.subTest(metin=metin):
                g = surec.gizle(metin)
                self.assertNotIn(sir, g)
                self.assertIn("[GIZLENDI]", g)

    def test_genel_suzgec_de_uygulanir(self):
        self.assertNotIn("sk-ant-" + "a" * 30, surec.gizle("anahtar sk-ant-" + "a" * 30))
        self.assertNotIn("hunter22", surec.gizle("password=hunter22"))

    def test_duz_cumleye_dokunmaz(self):
        for metin in ("Şifre ekranını düzelttim.", "parola alanı boş kalınca hata ver", "şifre: ${SIFRE}",
                      "parola=<gizli>", "token sayısı arttı"):
            with self.subTest(metin=metin):
                self.assertEqual(surec.gizle(metin), metin)

    def test_genel_isci_yonet_davranisi_degismedi(self):
        # Global süzgeç bilerek değiştirilmedi; Türkçe kalıp yalnız stüdyo günlük yolunda.
        self.assertEqual(surec.isci_yonet().gizle("parola=abc123"), "parola=abc123")

    def test_oturum_gunlugu_turkce_sirri_yazmaz(self):
        o = kur(self)
        y = o.yonetici
        k = y.ac(o.is_["kimlik"], "claude")["kimlik"]
        y.gonder(k, "parola=abc123 ve şifre: xyz123 ile giriş yap")
        gunluk = (o.kok / "studyo" / "oturumlar" / k / "olaylar.jsonl").read_text(encoding="utf-8")
        meta = (o.kok / "studyo" / "oturumlar" / k / "meta.json").read_text(encoding="utf-8")
        for sir in ("abc123", "xyz123"):
            self.assertNotIn(sir, gunluk)
            self.assertNotIn(sir, meta)
        # model gerçek metni alır (süzgeç yalnız kalıcı kayıtta)
        self.assertIn("abc123", y._acik[k].surucu.gonderilen[-1])
        for satir in gunluk.splitlines():
            json.loads(satir)  # JSON satırı JSON kalır


class SahteServisKorumasiTesti(unittest.TestCase):
    def test_her_mock_eki_ekle_korumasi_tasir(self):
        # gercek_servis.mjs sahteServis'i `ekle`siz bir taşıyıcıyla değiştirir: korumasız ek "S.ekle is not a function" atar.
        koruma = re.compile(r"typeof\s+[\w.?]*?(?:\?\.|\.)ekle\s*[!=]==\s*\"function\"")
        dosyalar = sorted(p for p in UI.glob("mock_*.js") if p.name != "mock_ekler.js")
        self.assertGreaterEqual(len(dosyalar), 8)
        for p in dosyalar:
            with self.subTest(dosya=p.name):
                s = p.read_text(encoding="utf-8")
                self.assertRegex(s, koruma)
                self.assertNotIn("sahteServis?.ekle?.(", s)



_CRLF_SITECUSTOMIZE = """
import pathlib
_eski = pathlib.Path.write_text
def _yaz(self, data, encoding=None, errors=None, newline=None):
    if newline is None:
        data = data.replace("\\n", "\\r\\n")
    return _eski(self, data, encoding=encoding, errors=errors, newline="")
pathlib.Path.write_text = _yaz
"""


@unittest.skipIf(os.name == "nt", "Windows'ta yerel olarak zaten CRLF")
class CrlfBenzetimiTesti(unittest.TestCase):
    def test_beyin_notlari_windows_satir_sonlariyla(self):
        # Windows CI'ı Linux'ta benzetir: Path.write_text "\n"i "\r\n" yapar (sahte beyin.py alt süreci dahil).
        with tempfile.TemporaryDirectory() as d:
            Path(d, "sitecustomize.py").write_bytes(_CRLF_SITECUSTOMIZE.encode("utf-8"))
            ortam = dict(os.environ, PYTHONPATH=os.pathsep.join([d, str(KOK / "src"), str(KOK)]))
            r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_studyo_bellek.BeyinTesti",
                                "tests.test_studyo_bellek.GeriAlTesti", "tests.test_studyo_beyin.KuralTesti"],
                               cwd=str(KOK), env=ortam, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr[-3000:])


if __name__ == "__main__":
    unittest.main()
