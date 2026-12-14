"""İşçi (isci/): extras/isci-yonet/ Beyin paketi isci/src/isci/'den eşitlenir (isci/araclar/esitle.py);
burada her zaman o eşitlik denetlenir. Paketin kendi test takımı CI'da kendi iş akışında
(.github/workflows/isci.yml, üç işletim sistemi) koşar; burada yalnızca ISCI_TAM_TEST=1 ile (ayrı
süreçte: iki `tests` paketi çakışmasın). V3 takımı macOS'ta zaten süre sınırına yakın."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISCI = ROOT / "isci"


class IsciPaketTest(unittest.TestCase):
    def test_extras_paketi_kaynakla_ayni(self):
        r = subprocess.run([sys.executable, str(ISCI / "araclar" / "esitle.py"), "--denetle"],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, "extras/isci-yonet eşit değil; çalıştır: python3 isci/araclar/esitle.py\n"
                         + r.stdout)

    @unittest.skipUnless(os.environ.get("ISCI_TAM_TEST") == "1",
                         "İşçi takımı .github/workflows/isci.yml'de koşar; burada ISCI_TAM_TEST=1 ile")
    def test_paketin_test_takimi(self):
        ortam = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=ISCI,
                           capture_output=True, text=True, encoding="utf-8", env=ortam, timeout=1500)
        self.assertEqual(r.returncode, 0, r.stderr[-6000:])
        self.assertRegex(r.stderr, r"Ran \d{3,} tests")


if __name__ == "__main__":
    unittest.main()
