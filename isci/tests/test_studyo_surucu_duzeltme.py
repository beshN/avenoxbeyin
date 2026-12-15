"""Faz 1 son inceleme: sürücü düzeltmeleri (C2, I4, I5)."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import olaylar, surec  # noqa: E402
from studyo.surucu import SurucuHatasi  # noqa: E402
from studyo.surucu_claude import ClaudeSurucu  # noqa: E402
from studyo.surucu_codex import CodexSurucu  # noqa: E402

SAHTE_CLAUDE = str(KOK / "tests" / "fixtures" / "sahte_claude_akis.py")
SAHTE_CODEX = str(KOK / "tests" / "fixtures" / "sahte_codex_appserver.py")
ONSOZ = 'Kurallar:\n- "tırnak" & | % ^ <x>\n- ikinci satır İş'


class Toplayici:
    def __init__(self):
        self.olaylar = []
        self._k = threading.Condition()

    def __call__(self, o):
        olaylar.dogrula(o)
        with self._k:
            self.olaylar.append(o)
            self._k.notify_all()

    def bekle(self, kosul, zaman=10):
        with self._k:
            if not self._k.wait_for(lambda: any(kosul(o) for o in self.olaylar), zaman):
                raise AssertionError(f"olay gelmedi: {self.olaylar}")
            return next(o for o in self.olaylar if kosul(o))


class C2OnsozArgvDisinda(unittest.TestCase):
    def test_onsoz_dosyadan_argvde_yok(self):
        s = ClaudeSurucu(cwd=".", mod="onayli", onsoz=ONSOZ, olay=lambda o: None)
        a = s._argv_olustur()
        self.assertNotIn("--append-system-prompt", a)
        self.assertFalse(any("\n" in x or "Kurallar" in x for x in a), a)
        yol = a[a.index("--append-system-prompt-file") + 1]
        self.assertEqual(Path(yol).read_text(encoding="utf-8"), ONSOZ)
        s.kapat()
        self.assertFalse(os.path.exists(yol))

    def test_onsoz_bossa_bayrak_yok(self):
        a = ClaudeSurucu(cwd=".", mod="onayli", onsoz="", olay=lambda o: None)._argv_olustur()
        self.assertNotIn("--append-system-prompt-file", a)

    def test_sahte_claude_dosyayi_okuyabilir(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "log.jsonl")
            os.environ.update(FAKE_LOG=log, FAKE_SENARYO="metin")
            self.addCleanup(lambda: (os.environ.pop("FAKE_LOG", None), os.environ.pop("FAKE_SENARYO", None)))
            s = ClaudeSurucu(cwd=d, mod="onayli", onsoz=ONSOZ, olay=Toplayici(), argv=[sys.executable, SAHTE_CLAUDE])
            s.baslat()
            argv = json.loads(Path(log).read_text(encoding="utf-8").splitlines()[0])["argv"]
            yol = argv[argv.index("--append-system-prompt-file") + 1]
            self.assertEqual(Path(yol).read_text(encoding="utf-8"), ONSOZ)
            s.kapat()

    def test_windows_cmd_sarmalayici_kacislanir(self):
        satir = surec.popen_argumani(r"C:\npm\claude.cmd", ["-p", "a & b", '"x"', "%PATH%"], windows=True)
        self.assertIsInstance(satir, str)
        self.assertIn("cmd.exe", satir)
        self.assertIn("^&", satir)
        self.assertIn("^%PATH^", satir)
        for uz in (".cmd", ".BAT"):
            with self.assertRaises(SurucuHatasi):
                surec.popen_argumani(r"C:\npm\claude" + uz, ["--x", "satır\nikinci"], windows=True)

    def test_exe_ve_posix_liste_kalir(self):
        self.assertEqual(surec.popen_argumani(r"C:\x\codex.exe", ["a\nb"], windows=True), [r"C:\x\codex.exe", "a\nb"])
        self.assertEqual(surec.popen_argumani("/usr/bin/claude", ["a & b"], windows=False), ["/usr/bin/claude", "a & b"])


class I4CodexDevamModu(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.gunluk = Path(self.d.name) / "gunluk.jsonl"
        self.top = Toplayici()

    def istek(self, yontem):
        if not self.gunluk.exists():
            return []
        satirlar = [json.loads(s) for s in self.gunluk.read_text(encoding="utf-8").splitlines() if s.strip()]
        return [m for m in satirlar if m.get("method") == yontem]

    def test_devam_mod_ayarlarini_gonderir(self):
        for mod, (sandbox, politika, sp) in (("plan", ("read-only", "never", {"type": "readOnly"})),
                                              ("onayli", ("workspace-write", "untrusted", {"type": "workspaceWrite"}))):
            with self.subTest(mod=mod):
                if self.gunluk.exists():
                    self.gunluk.unlink()
                s = CodexSurucu(cwd=self.d.name, mod=mod, onsoz="", olay=self.top, devam="eski-thread",
                                argv=[sys.executable, SAHTE_CODEX, "metin", str(self.gunluk)])
                self.addCleanup(s.kapat)
                s.baslat()
                p = self.istek("thread/resume")[0]["params"]
                self.assertEqual((p["threadId"], p["sandbox"], p["approvalPolicy"], p["approvalsReviewer"]),
                                 ("eski-thread", sandbox, politika, "user"))
                s.gonder("a")
                self.top.bekle(lambda o: o["tur"] == "tur_bitti")
                t = self.istek("turn/start")[0]["params"]
                self.assertEqual((t["approvalPolicy"], t["sandboxPolicy"]), (politika, sp))
                s.kapat()


class I5ClaudeTurOrtasiCokus(unittest.TestCase):
    def test_tur_ortasi_olum_tur_bitti_uretir(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ.update(FAKE_LOG=os.path.join(d, "log.jsonl"), FAKE_SENARYO="cokus")
            self.addCleanup(lambda: (os.environ.pop("FAKE_LOG", None), os.environ.pop("FAKE_SENARYO", None)))
            t = Toplayici()
            s = ClaudeSurucu(cwd=d, mod="onayli", onsoz="", olay=t, argv=[sys.executable, SAHTE_CLAUDE])
            self.addCleanup(s.kapat)
            s.baslat()
            self.assertTrue(s.canli())
            s.gonder("merhaba")
            b = t.bekle(lambda o: o["tur"] == "tur_bitti")
            self.assertEqual(b["durum"], "hata")
            self.assertIn("çöktü", b["mesaj"])
            hata = [o for o in t.olaylar if o["tur"] == "hata"]
            self.assertEqual(len(hata), 1)
            self.assertLess(t.olaylar.index(hata[0]), t.olaylar.index(b))
            deadline = time.time() + 5
            while s.canli() and time.time() < deadline:
                time.sleep(0.05)
            self.assertFalse(s.canli())


if __name__ == "__main__":
    unittest.main()
