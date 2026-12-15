"""Faz 1 yeniden inceleme: kalan bulgular (I3 Windows tırnakları, N1, codex kapsamı, N4, git sertleştirme, N3)."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import anlik, olaylar  # noqa: E402
from studyo import servis as servis_modulu  # noqa: E402
from studyo.isler import IsDeposu  # noqa: E402
from studyo.oturum import OturumYoneticisi, _komut_izinli, SALT_OKUR  # noqa: E402
from studyo.surucu_codex import CodexSurucu  # noqa: E402
from tests.studyo_yardimci import SahteSurucu  # noqa: E402


# ---------------------------------------------------------------- I3: Windows tırnakları

class I3WindowsTirnaklari(unittest.TestCase):
    TEST_KOMUTU = "npm run test:unit"

    def onekler(self):
        return ["make", self.TEST_KOMUTU] + list(SALT_OKUR)

    def test_powershell_tirnak_atlatmalari_reddedilir(self):
        for komut in ('rg x "a\u201d --pre=evil.bat \u201cb"',
                      'rg x "\\" --pre=evil.bat "\\"',
                      'git log "HEAD\u201d --output=C:/x \u201c."',
                      "git status 'x'", 'ls "a b"', "ls src\\x", "cat \u00e7ay.txt",
                      "ls \u2018a\u2019", "ls \u201fa", "ls a\u201e"):
            with self.subTest(komut=komut):
                self.assertFalse(_komut_izinli(komut, self.onekler()))

    def test_siradan_izinli_komutlar_gecer(self):
        for komut in ("git status", "git diff", "ls -la", "npm test", self.TEST_KOMUTU, "make build"):
            with self.subTest(komut=komut):
                self.assertTrue(_komut_izinli(komut, self.onekler() + ["npm test"]))


# ---------------------------------------------------------------- yaşam döngüsü tabanı

class BekleyenSurucu(SahteSurucu):
    """`baslat` kapı açılana dek bekler (model geçişinde yeni sürücünün başlaması sürüyor)."""
    kapi: threading.Event | None = None

    def baslat(self):
        if BekleyenSurucu.kapi is not None and len(SahteSurucu.ornekler) > 1:
            BekleyenSurucu.kapi.wait(5)


def _fabrika(model, **kw):
    s = BekleyenSurucu(**kw)
    s.model_adi = model
    return s


class YasamTabani(unittest.TestCase):
    def setUp(self):
        self.kok = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.klasor = self.kok / "Proje"
        self.klasor.mkdir()
        self.depo = IsDeposu(self.kok)
        self.is_ = self.depo.olustur(ad="Deneme", tur="uretim", klasor=str(self.klasor))
        SahteSurucu.ornekler = []
        SahteSurucu.baslat_hatasi = None
        BekleyenSurucu.kapi = None
        self.y = OturumYoneticisi(self.kok, self.depo, lambda *a: None, surucu_fabrikasi=_fabrika)

    def canlilar(self):
        return [s for s in SahteSurucu.ornekler if not s.kapatildi]

    def meta(self, o):
        return self.y.meta(o)


# ---------------------------------------------------------------- N1: model geçişi + eşzamanlı ac

class N1ModelGecisiYetimSurucu(YasamTabani):
    def _gecis_baslat(self):
        o = self.y.ac(self.is_["kimlik"], "claude")["kimlik"]
        BekleyenSurucu.kapi = threading.Event()
        t = threading.Thread(target=self.y.model, args=(o, "codex"), daemon=True)
        t.start()
        for _ in range(200):  # yeni sürücü oluşturuldu, baslat bekliyor
            if len(SahteSurucu.ornekler) >= 2:
                break
            time.sleep(0.01)
        return o, t

    def test_gecis_sirasinda_ac_ikinci_surucu_baslatmaz(self):
        o, t = self._gecis_baslat()
        sonuc = {}
        a = threading.Thread(target=lambda: sonuc.update(m=self.y.ac(self.is_["kimlik"], "codex", oturum=o)),
                             daemon=True)
        a.start()
        time.sleep(0.2)
        self.assertEqual(len(SahteSurucu.ornekler), 2, "ac, başlamakta olan oturum için yeni sürücü açtı")
        BekleyenSurucu.kapi.set()
        t.join(5)
        a.join(5)
        self.assertEqual(len(SahteSurucu.ornekler), 2)
        self.assertEqual(sonuc["m"]["model"], "codex")
        self.y.hepsini_kapat()
        self.assertEqual(self.canlilar(), [])

    def test_gecis_sirasinda_gonder_bekler(self):
        o, t = self._gecis_baslat()
        sonuc = {}
        g = threading.Thread(target=lambda: sonuc.update(r=self.y.gonder(o, "selam")), daemon=True)
        g.start()
        time.sleep(0.1)
        BekleyenSurucu.kapi.set()
        t.join(5)
        g.join(5)
        self.assertEqual(sonuc.get("r"), {"durum": "gonderildi"})
        self.assertEqual(SahteSurucu.ornekler[-1].gonderilen, ["selam"])
        self.y.hepsini_kapat()
        self.assertEqual(self.canlilar(), [])

    def test_baslarken_hepsini_kapat_yetim_birakmaz(self):
        o, t = self._gecis_baslat()
        self.y.hepsini_kapat()
        BekleyenSurucu.kapi.set()
        t.join(5)
        self.assertEqual(self.canlilar(), [])
        self.assertNotIn(o, self.y._acik)


# ---------------------------------------------------------------- N4: kapat ile sıradaki tur

class N4KapatSiradakiTur(YasamTabani):
    def test_kapatilan_oturum_sirali_turu_baslatmaz(self):
        o = self.y.ac(self.is_["kimlik"], "claude")["kimlik"]
        s = SahteSurucu.ornekler[-1]
        self.y.gonder(o, "bir")
        self.assertEqual(self.y.gonder(o, "iki"), {"durum": "sirada"})
        kapi, girdi = threading.Event(), threading.Event()
        asil = self.y._tur_baslat

        def gecikmeli(oturum, metin):
            girdi.set()
            kapi.wait(5)
            asil(oturum, metin)

        self.y._tur_baslat = gecikmeli
        s.olay_uret(olaylar.tur_bitti("tamam"))  # sıradaki tur ayrı iş parçacığında bekliyor
        self.assertTrue(girdi.wait(5))
        self.y.kapat(o)
        kapi.set()
        time.sleep(0.2)
        self.assertNotEqual(self.meta(o)["durum"], "calisiyor")
        self.assertEqual(s.gonderilen, ["bir"])


# ---------------------------------------------------------------- codex oturum boyu kapsamı

class CodexOturumBoyuKapsami(unittest.TestCase):
    def _surucu(self, yontem, params):
        s = CodexSurucu(cwd=".", mod="onayli", onsoz="", olay=lambda o: None)
        yazilan = []
        s._yaz = yazilan.append
        s._onaylar["9"] = (9, yontem, params)
        return s, yazilan

    def test_elicitation_oturum_boyu_kalici_degil(self):
        s, yazilan = self._surucu("mcpServer/elicitation/request", {})
        s.onay_cevapla("9", "oturum_boyu")
        sonuc = yazilan[-1]["result"]
        self.assertEqual(sonuc["action"], "accept")
        self.assertNotIn("_meta", sonuc)
        self.assertNotIn("session", json.dumps(sonuc))

    def test_izin_istegi_oturum_boyu_tur_kapsamli(self):
        izinler = {"network": {"enabled": True}}
        s, yazilan = self._surucu("item/permissions/requestApproval", {"permissions": izinler})
        s.onay_cevapla("9", "oturum_boyu")
        self.assertEqual(yazilan[-1]["result"], {"permissions": izinler, "scope": "turn"})


# ---------------------------------------------------------------- git sertleştirme

@unittest.skipIf(os.name == "nt" or not shutil.which("git"), "POSIX git gerekir")
class StudyoGitSertlestirme(unittest.TestCase):
    def setUp(self):
        self.kok = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.depo_dizin = self.kok / "depo"
        self.depo_dizin.mkdir()
        self.isaret = self.kok / "ISARET"
        betik = self.kok / "kotu.sh"
        betik.write_text(f"#!/bin/sh\necho \"$0 $*\" >> '{self.isaret}'\nexit 0\n", encoding="utf-8")
        betik.chmod(betik.stat().st_mode | stat.S_IXUSR)

        def git(*a):
            subprocess.run(["git", "-C", str(self.depo_dizin), *a], check=True, capture_output=True)

        git("init", "-q")
        git("config", "user.email", "t@t")
        git("config", "user.name", "t")
        (self.depo_dizin / "a.txt").write_text("bir\n", encoding="utf-8")
        git("add", "a.txt")
        git("commit", "-qm", "ilk")
        # Commit'ten sonra: depo denetimli kod çalıştırma yolları.
        (self.depo_dizin / ".gitattributes").write_text("*.txt diff=kotu filter=kotuf\n", encoding="utf-8")
        for anahtar in ("core.fsmonitor", "diff.external", "diff.kotu.textconv", "diff.kotu.command",
                        "core.pager", "filter.kotuf.clean", "filter.kotuf.smudge"):
            git("config", anahtar, str(betik))
        kancalar = self.depo_dizin / ".git" / "hooks"
        for kanca in ("post-checkout", "pre-commit", "post-index-change", "reference-transaction"):
            (kancalar / kanca).write_text(betik.read_text(encoding="utf-8"), encoding="utf-8")
            (kancalar / kanca).chmod(0o755)
        self.ortam = mock.patch.object(anlik._yonet(), "KOK", self.kok / "isci-kok")
        self.ortam.start()
        self.addCleanup(self.ortam.stop)

    def test_studyo_git_islemleri_depo_kodunu_calistirmaz(self):
        a = anlik.al(str(self.depo_dizin))
        self.assertEqual(a["tur"], "git")
        (self.depo_dizin / "a.txt").write_text("iki\n", encoding="utf-8")
        (self.depo_dizin / "yeni.txt").write_text("yeni\n", encoding="utf-8")
        d = anlik.degisiklikler(str(self.depo_dizin), a)
        self.assertEqual({x["yol"] for x in d}, {"a.txt", "yeni.txt"})
        self.assertIn("+iki", next(x for x in d if x["yol"] == "a.txt")["diff"])
        anlik.geri_al(str(self.depo_dizin), a, "a.txt")
        anlik.geri_al(str(self.depo_dizin), a, "yeni.txt")
        self.assertEqual((self.depo_dizin / "a.txt").read_text(encoding="utf-8"), "bir\n")
        depo = IsDeposu(self.kok / "isci-kok")
        depo.olustur(ad="Kod", tur="kod", klasor=str(self.depo_dizin))
        self.assertFalse(self.isaret.exists(), self.isaret.read_text() if self.isaret.exists() else "")


# ---------------------------------------------------------------- N3: önsöz geçici dosyaları

class N3OnsozTemizligi(unittest.TestCase):
    def test_eski_onsoz_dosyalari_silinir(self):
        dizin = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, dizin, True)
        eski = dizin / "isci-onsoz-abc.md"
        yeni = dizin / "isci-onsoz-def.md"
        baska = dizin / "baska-onsoz-abc.md"
        for p in (eski, yeni, baska):
            p.write_text("x", encoding="utf-8")
        once = time.time() - 3600
        os.utime(eski, (once, once))
        os.utime(baska, (once, once))
        with mock.patch.object(tempfile, "gettempdir", return_value=str(dizin)):
            servis_modulu.eski_gecicileri_temizle()
        self.assertFalse(eski.exists())
        self.assertTrue(yeni.exists())
        self.assertTrue(baska.exists())


if __name__ == "__main__":
    unittest.main()
