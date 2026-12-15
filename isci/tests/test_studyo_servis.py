"""Stüdyo servis yöntemleri: sahte yönetici ile bağlama, ortam, kota, dosyalar, değişiklikler."""
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
SERVIS = PAKET / "studyo" / "servis.py"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import anlik  # noqa: E402
from studyo.isler import IsDeposu  # noqa: E402
from studyo.protokol import HataYanit, Servis  # noqa: E402
import studyo.servis as servis_modulu  # noqa: E402


class SahteYonetici:
    """Task 8 OturumYoneticisi yöntem adlarını taklit eder."""

    def __init__(self, kok, depo, yayinla):
        self.kok, self.depo, self.yayinla = Path(kok), depo, yayinla
        self.cagrilar = []
        self.sayac = 0
        self.kapatildi = False

    def _meta(self, oturum, **ek):
        yer = self.kok / "studyo" / "oturumlar" / oturum
        yer.mkdir(parents=True, exist_ok=True)
        yol = yer / "meta.json"
        meta = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {"kimlik": oturum}
        meta.update(ek)
        yol.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return meta

    def ac(self, is_, model, mod="onayli", oturum=None):
        self.cagrilar.append(("ac", is_, model, mod, oturum))
        self.sayac += 1
        kimlik = oturum or f"o{self.sayac}"
        return self._meta(kimlik, **{"is": is_}, model=model, mod=mod)

    def gonder(self, oturum, metin):
        self.cagrilar.append(("gonder", oturum, metin))
        self.yayinla("oturum.olay", {"oturum": oturum, "olay": {"tur": "metin", "metin": "yanıt: " + metin}})
        self.yayinla("oturum.olay", {"oturum": oturum, "olay": {"tur": "tur_bitti", "durum": "tamam"}})
        self.yayinla("kota.guncellendi", {"tur": "kota", "model": "claude",
                                          "bes_saat": {"kullanilan": 10, "sifirlanma": 5}, "haftalik": None})
        return {"durum": "gonderildi"}

    def durdur(self, oturum):
        self.cagrilar.append(("durdur", oturum))

    def mod(self, oturum, mod):
        self.cagrilar.append(("mod", oturum, mod))

    def model(self, oturum, model):
        self.cagrilar.append(("model", oturum, model))

    def onay(self, oturum, onay, karar):
        self.cagrilar.append(("onay", oturum, onay, karar))
        return {"durum": "gonderildi"}

    def olaylar(self, oturum):
        return [{"tur": "metin", "metin": "x"}]

    def liste(self, is_):
        self.cagrilar.append(("liste", is_))
        return []

    def kapat(self, oturum):
        self.cagrilar.append(("kapat", oturum))

    def hepsini_kapat(self):
        self.kapatildi = True


class ServisTest(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._t.cleanup)
        self.kok = Path(self._t.name) / "kok"
        self.kok.mkdir()
        self.is_klasoru = Path(self._t.name) / "Ali Veli" / "İşler"
        self.yazilan = []
        self.servis = Servis(self.yazilan.append)
        self.depo = IsDeposu(self.kok)
        self.yonetici = None

        def fabrika(yayinla_, depo_):
            self.yonetici = SahteYonetici(self.kok, depo_, yayinla_)
            return self.yonetici

        servis_modulu.yontemleri_kaydet(self.servis, yonetici_fabrikasi=fabrika, depo=self.depo, kok=self.kok)

    def cagir(self, yontem, **params):
        n = len(self.yazilan)
        self.servis.isle(json.dumps({"id": 1, "yontem": yontem, "params": params}, ensure_ascii=False))
        # arka_plan=True yöntemler yanıtı ayrı iş parçacığından yazar: gelene kadar bekle (Windows yavaş).
        son = time.monotonic() + 30
        while True:
            yanit = next((json.loads(s) for s in list(self.yazilan[n:]) if "id" in json.loads(s)), None)
            if yanit is not None:
                break
            if time.monotonic() > son:
                self.fail(f"{yontem} yanıtı gelmedi")
            time.sleep(0.02)
        if "hata" in yanit:
            raise HataYanit(yanit["hata"]["kod"], yanit["hata"]["mesaj"])
        return yanit["sonuc"]

    def olaylar(self, ad):
        return [json.loads(s)["veri"] for s in self.yazilan if json.loads(s).get("olay") == ad]

    def is_olustur(self, tur="uretim"):
        return self.cagir("is.olustur", ad="Deneme", tur=tur, klasor=str(self.is_klasoru),
                          varsayilan_model="claude", izinli_modeller=["claude", "codex"], beyin=False)

    def test_is_yonetimi(self):
        is_ = self.is_olustur()
        self.assertEqual([i["kimlik"] for i in self.cagir("is.liste")], [is_["kimlik"]])
        g = self.cagir("is.guncelle", kimlik=is_["kimlik"], ad="Yeni")
        self.assertEqual(g["ad"], "Yeni")
        self.cagir("is.kaldir", kimlik=is_["kimlik"])
        self.assertEqual(self.cagir("is.liste"), [])

    def test_uctan_uca_uretim_isi(self):
        is_ = self.is_olustur()
        o = self.cagir("oturum.ac", **{"is": is_["kimlik"], "model": "claude"})
        self.assertEqual(self.yonetici.cagrilar[0][:3], ("ac", is_["kimlik"], "claude"))
        self.assertEqual(self.cagir("oturum.gonder", oturum=o["kimlik"], metin="Kapak: 🎬 İşçi"),
                         {"durum": "gonderildi"})
        olaylar = self.olaylar("oturum.olay")
        self.assertEqual(olaylar[0]["olay"]["metin"], "yanıt: Kapak: 🎬 İşçi")
        self.assertEqual(olaylar[-1]["olay"]["tur"], "tur_bitti")
        self.assertEqual(self.cagir("oturum.olaylar", oturum=o["kimlik"])[0]["tur"], "metin")
        self.cagir("oturum.durdur", oturum=o["kimlik"])
        self.cagir("oturum.mod", oturum=o["kimlik"], mod="plan")
        self.cagir("oturum.model", oturum=o["kimlik"], model="codex")
        self.cagir("oturum.liste", **{"is": is_["kimlik"]})
        self.cagir("oturum.kapat", oturum=o["kimlik"])
        adlar = [c[0] for c in self.yonetici.cagrilar]
        self.assertEqual(adlar, ["ac", "gonder", "durdur", "mod", "model", "liste", "kapat"])

    def test_onay_ver(self):
        self.assertEqual(self.cagir("onay.ver", oturum="o1", onay="a1", karar="izin"), {"durum": "gonderildi"})
        self.assertEqual(self.yonetici.cagrilar[-1], ("onay", "o1", "a1", "izin"))

    def test_kota_olayi_ve_kalicilik(self):
        o = self.cagir("oturum.ac", **{"is": self.is_olustur()["kimlik"], "model": "claude"})
        self.cagir("oturum.gonder", oturum=o["kimlik"], metin="a")
        self.assertEqual(self.olaylar("kota.guncellendi")[0]["model"], "claude")
        k = self.cagir("kota.oku")
        self.assertEqual(k["claude"]["bes_saat"]["kullanilan"], 10)
        self.assertIsNone(k["codex"])
        self.assertIsNone(k["agy"])
        kayit = json.loads((self.kok / "studyo" / "kota.json").read_text(encoding="utf-8"))
        self.assertEqual(kayit["claude"]["bes_saat"]["kullanilan"], 10)

    def test_degisiklikler_ve_geri_al(self):
        klasor = Path(self._t.name) / "kod"
        klasor.mkdir()
        is_ = self.cagir("is.olustur", ad="Kod", tur="kod", klasor=str(klasor), varsayilan_model="codex",
                         izinli_modeller=["codex"], beyin=False)
        (klasor / "a.txt").write_text("bir\n", encoding="utf-8")
        for arg in (("init", "-q"), ("config", "user.email", "t@t"), ("config", "user.name", "t"),
                    ("add", "."), ("commit", "-qm", "ilk")):
            subprocess.run(["git", "-C", str(klasor), *arg], capture_output=True, check=True)
        a = anlik.al(str(klasor))
        o = self.cagir("oturum.ac", **{"is": is_["kimlik"], "model": "codex"})
        self.yonetici._meta(o["kimlik"], anlikler=[{"zaman": 1.0, "anlik": a}])
        (klasor / "yeni.txt").write_text("merhaba\n", encoding="utf-8")
        (klasor / "a.txt").write_text("iki\n", encoding="utf-8")
        liste = {d["yol"]: d["durum"] for d in self.cagir("degisiklik.liste", oturum=o["kimlik"])}
        self.assertEqual(liste, {"a.txt": "degisti", "yeni.txt": "yeni"})
        self.cagir("degisiklik.geri_al", oturum=o["kimlik"], yol="yeni.txt")
        self.assertFalse((klasor / "yeni.txt").exists())
        self.assertEqual(self.cagir("degisiklik.liste", oturum=o["kimlik"])[0]["yol"], "a.txt")
        self.assertEqual(self.cagir("degisiklik.liste", oturum="yok"), [])

    def test_dosya_ve_cikti(self):
        is_ = self.is_olustur()
        (self.is_klasoru / "notlar" / "a.md").write_text("# a", encoding="utf-8")
        liste = self.cagir("dosya.liste", **{"is": is_["kimlik"]})
        self.assertIn("notlar", [g["ad"] for g in liste])
        o = self.cagir("dosya.oku", **{"is": is_["kimlik"], "yol": "notlar/a.md"})
        self.assertEqual((o["tur"], o["icerik"]), ("markdown", "# a"))
        self.assertEqual(self.cagir("cikti.kaydet", **{"is": is_["kimlik"], "yol": "notlar/a.md"}),
                         {"hedef": "ciktilar/a.md"})
        with self.assertRaises(HataYanit) as c:
            self.cagir("dosya.oku", **{"is": is_["kimlik"], "yol": "../x"})
        self.assertEqual(c.exception.kod, "gecersiz_yol")

    def test_kapanista_oturumlar_kapanir(self):
        self.servis.kapat()
        self.assertTrue(self.yonetici.kapatildi)


class OrtamSurecTest(unittest.TestCase):
    def test_ortam_oku_cli_yok(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            bos = Path(tmp) / "bos"
            bos.mkdir()
            env = {k: v for k, v in os.environ.items()
                   if k not in ("ISCI_YONET_KASA", "BEYIN_VAULT")}
            env.update({"PATH": str(bos), "ISCI_YONET_HOME": str(Path(tmp) / "home"),
                        "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
            p = subprocess.Popen([sys.executable, str(SERVIS)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, cwd=tmp, env=env)
            istekler = [{"id": 1, "yontem": "ortam.oku", "params": {}},
                        {"id": 2, "yontem": "servis.ping", "params": {}}]
            girdi = "".join(json.dumps(i) + "\n" for i in istekler).encode("utf-8")
            out, err = p.communicate(girdi, timeout=90)
            satirlar = [json.loads(s) for s in out.decode("utf-8").splitlines() if s.strip()]
            yanit = {s["id"]: s for s in satirlar if "id" in s}
            self.assertEqual(p.returncode, 0, err.decode("utf-8", "replace"))
            ortam = yanit[1]["sonuc"]
            for m in ("claude", "codex", "agy"):
                self.assertFalse(ortam["modeller"][m]["kurulu"])
                self.assertIsNone(ortam["modeller"][m]["surum"])
            self.assertIn("surum", ortam)
            self.assertIn("kasa", ortam)
            self.assertEqual(yanit[2]["sonuc"], {"tamam": True})


SAHTE_CODEX = KOK / "tests" / "fixtures" / "sahte_codex_appserver.py"


class UcTanUcaCodexTest(unittest.TestCase):
    """Gerçek servis.py alt süreci + gerçek OturumYoneticisi/CodexSurucu + sahte `codex app-server`."""

    def _bekle(self, kuyruk, kosul, saniye=15):
        bitis = time.time() + saniye
        while True:
            kalan = bitis - time.time()
            if kalan <= 0:
                self.fail("beklenen satır gelmedi")
            try:
                m = kuyruk.get(timeout=kalan)
            except queue.Empty:
                self.fail("beklenen satır gelmedi")
            if m is None:
                self.fail("servis beklenmedik şekilde kapandı")
            if kosul(m):
                return m

    @unittest.skipUnless(shutil.which("git"), "git yok")
    @unittest.skipIf(os.name == "nt", "sh sarmalayıcısı")
    def test_uctan_uca_onay(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp = Path(tmp)
            bin_ = tmp / "bin"
            bin_.mkdir()
            sarmalayici = bin_ / "codex"
            sarmalayici.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{SAHTE_CODEX}" onay\n', encoding="utf-8")
            sarmalayici.chmod(0o755)
            kod = tmp / "kod"
            kod.mkdir()
            (kod / "a.txt").write_text("bir\n", encoding="utf-8")
            for arg in (("init", "-q"), ("config", "user.email", "t@t"), ("config", "user.name", "t"),
                        ("add", "."), ("commit", "-qm", "ilk")):
                subprocess.run(["git", "-C", str(kod), *arg], capture_output=True, check=True)
            env = {k: v for k, v in os.environ.items() if k not in ("ISCI_YONET_KASA", "BEYIN_VAULT")}
            env.update({"PATH": str(bin_) + os.pathsep + os.environ.get("PATH", ""),
                        "ISCI_YONET_HOME": str(tmp / "home"), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
            p = subprocess.Popen([sys.executable, str(SERVIS)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, cwd=tmp, env=env)
            self.addCleanup(lambda: p.poll() is None and p.kill())
            kuyruk = queue.Queue()

            def oku():
                for ham in p.stdout:
                    try:
                        kuyruk.put(json.loads(ham.decode("utf-8")))
                    except ValueError:
                        pass
                kuyruk.put(None)

            threading.Thread(target=oku, daemon=True).start()
            sayac = [0]

            def cagir(yontem, **params):
                sayac[0] += 1
                kimlik = sayac[0]
                p.stdin.write((json.dumps({"id": kimlik, "yontem": yontem, "params": params},
                                          ensure_ascii=False) + "\n").encode("utf-8"))
                p.stdin.flush()
                y = self._bekle(kuyruk, lambda m: m.get("id") == kimlik)
                self.assertNotIn("hata", y, y)
                return y["sonuc"]

            self._bekle(kuyruk, lambda m: m.get("olay") == "servis.hazir")
            is_ = cagir("is.olustur", ad="Kod İşi", tur="kod", klasor=str(kod), varsayilan_model="codex",
                        izinli_modeller=["codex"], beyin=False)
            o = cagir("oturum.ac", **{"is": is_["kimlik"], "model": "codex", "mod": "onayli"})
            self.assertEqual(o["durum"], "bos", o)
            self.assertEqual(cagir("oturum.gonder", oturum=o["kimlik"], metin="merhaba dosyası yaz 🎬"),
                             {"durum": "gonderildi"})
            onay = self._bekle(kuyruk, lambda m: m.get("olay") == "oturum.olay"
                               and m["veri"]["olay"].get("tur") == "onay_iste")["veri"]["olay"]
            self.assertEqual(cagir("onay.ver", oturum=o["kimlik"], onay=onay["kimlik"], karar="izin"),
                             {"durum": "gonderildi"})
            bitti = self._bekle(kuyruk, lambda m: m.get("olay") == "oturum.olay"
                                and m["veri"]["olay"].get("tur") == "tur_bitti")["veri"]["olay"]
            self.assertEqual(bitti["durum"], "tamam")
            olaylar = cagir("oturum.olaylar", oturum=o["kimlik"])
            self.assertTrue(any(e.get("tur") == "kullanici" and e.get("metin") == "merhaba dosyası yaz 🎬"
                                for e in olaylar), olaylar)
            self.assertEqual((kod / "merhaba.txt").read_text(encoding="utf-8"), "selam\n")
            degisiklik = {d["yol"]: d["durum"] for d in cagir("degisiklik.liste", oturum=o["kimlik"])}
            self.assertEqual(degisiklik, {"merhaba.txt": "yeni"})
            cagir("degisiklik.geri_al", oturum=o["kimlik"], yol="merhaba.txt")
            self.assertFalse((kod / "merhaba.txt").exists())
            self.assertEqual(cagir("degisiklik.liste", oturum=o["kimlik"]), [])
            k = cagir("kota.oku")  # açık codex sürücüsünden canlı okuma
            self.assertEqual(k["codex"]["bes_saat"]["kullanilan"], 4, k)
            self.assertIsNone(k["agy"])
            p.stdin.close()
            self.assertEqual(p.wait(timeout=15), 0)


if __name__ == "__main__":
    unittest.main()
