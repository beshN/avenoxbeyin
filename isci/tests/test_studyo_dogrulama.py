"""Kanıta dayalı alt ajan doğrulaması (ek_dogrulama): kapı, düzeltme turları, kanıt, "doğrulama yok" durumları."""
import json
import sys
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_altajan, ek_dogrulama, olaylar  # noqa: E402
from tests.studyo_yardimci import kur  # noqa: E402
from tests.test_studyo_altajan import Temel, bekle_kosul, git  # noqa: E402

PY = sys.executable
KONTROL = ("import pathlib, sys\n"
           "print('kontrol calisti')\n"
           "print('api_key=sk-abcdefghijklmnopqrstuvwxyz123456')\n"
           "sys.exit(0 if pathlib.Path('ok.txt').exists() else 3)\n")


class DogrulamaTemel(Temel):
    def kur(self, tur="uretim", mod="tam", **kw):
        o = super().kur(tur=tur, mod=mod, **kw)
        ek_dogrulama.kaydet(o.ctx)
        self.dg = self.aj.dogrulayici
        return o

    def kod_isi(self, mod="tam", test_komutu=f'"{PY}" kontrol.py', dosyalar=None):
        self.kur(tur="kod", mod=mod)
        k = Path(self.o.is_["klasor"])
        git(k, "init", "-q")
        (k / "README.md").write_text("bir\n", encoding="utf-8")
        (k / "kontrol.py").write_text(KONTROL, encoding="utf-8")
        for ad, icerik in (dosyalar or {}).items():
            (k / ad).parent.mkdir(parents=True, exist_ok=True)
            (k / ad).write_text(icerik, encoding="utf-8")
        git(k, "add", "-A")
        git(k, "commit", "-q", "-m", "ilk")
        self.o.depo.guncelle(self.o.is_["kimlik"], test_komutu=test_komutu)
        return k

    def baslat_(self, **arg):
        r = self.calistir(**arg)
        kimlik, alt = r["yapi"]["kimlik"], r["yapi"]["oturum"]
        self._suruculer = getattr(self, "_suruculer", {})
        self._suruculer[alt] = self.alt_surucu(alt)  # alt oturum bitince kapanır: sürücü önceden tutulur
        return kimlik, alt, Path(self.y.meta(alt)["cwd"])

    def gonderilen(self, alt):
        s = getattr(self, "_suruculer", {}).get(alt) or self.alt_surucu(alt)
        return s.gonderilen

    def kesin_bekle(self, kimlik, zaman=30):
        bekle_kosul(lambda: self.aj._kayit(kimlik).durum in ek_altajan.KESIN + ("onay_bekliyor",), zaman, "bitiş")
        bekle_kosul(lambda: any(e["durum"] in ("bitti", "hata", "durduruldu") for e in self.alt_ajan_olaylari()),
                    zaman, "olay")
        return self.aj._kayit(kimlik)


class KapiTesti(DogrulamaTemel):
    def test_gecen_kapi_kanitla_teslim(self):
        k = self.kod_isi()
        kimlik, alt, wt = self.baslat_()
        (wt / "ok.txt").write_text("tamam\n", encoding="utf-8")
        self.bitir(alt, "Bitti, testler geçiyor.")
        self.durum_bekle(kimlik, "alindi", 30)
        kayit = self.aj._kayit(kimlik)
        self.assertEqual(kayit.dogrulama["durum"], "dogrulandi")
        self.assertEqual(kayit.dogrulama["deneme"], 0)
        self.assertIn("çıkış 0", kayit.dogrulama["ozet"])
        self.assertTrue(kayit.dogrulama["ozet"].startswith("doğrulandı: "))
        self.assertEqual(len(self.gonderilen(alt)), 1)  # düzeltme turu yok
        self.assertTrue((k / "ok.txt").is_file())  # tam modda uygulandı
        y = self.bekle_(kimlik)
        self.assertEqual(y["yapi"]["durum"], "bitti")
        self.assertEqual(y["yapi"]["dogrulama"]["durum"], "dogrulandi")
        self.assertEqual(y["yapi"]["dogrulama"]["kontroller"][0]["cikis"], 0)
        self.assertIn("doğrulandı", y["metin"])
        self.assertIn("DOĞRULAMA KANITI", y["guvensiz"])
        self.assertIn("kontrol calisti", y["guvensiz"])
        self.assertNotIn("kontrol calisti", y["metin"])  # komut çıktısı yalnız güvensiz alanda
        bitti = [e for e in self.alt_ajan_olaylari("gunluk") if e["durum"] == "bitti"][0]
        self.assertEqual(bitti["dogrulama"]["durum"], "dogrulandi")
        self.assertIn("kontrol calisti", bitti["dogrulama"]["kontroller"][0]["cikti"])

    def test_sir_gizlenir(self):
        self.kod_isi()
        kimlik, alt, wt = self.baslat_()
        (wt / "ok.txt").write_text("x\n", encoding="utf-8")
        self.bitir(alt, "tamam")
        self.durum_bekle(kimlik, "alindi", 30)
        cikti = self.aj._kayit(kimlik).dogrulama["kontroller"][0]["cikti"]
        self.assertNotIn("sk-abcdefghijklmnopqrstuvwxyz123456", cikti)
        gunluk = json.dumps(self.y.olaylar(self.ana), ensure_ascii=False)
        self.assertNotIn("sk-abcdefghijklmnopqrstuvwxyz123456", gunluk)

    def test_basarisiz_kapi_ayni_alt_ajana_doner_ve_duzelir(self):
        k = self.kod_isi()
        kimlik, alt, wt = self.baslat_()
        (wt / "yeni.txt").write_text("ilk deneme\n", encoding="utf-8")
        self.bitir(alt, "Bitti (aslında değil).")
        bekle_kosul(lambda: len(self.gonderilen(alt)) == 2, 30, "düzeltme istemi")
        istem = self.gonderilen(alt)[1]
        self.assertIn("DOĞRULAMA BAŞARISIZ", istem)
        self.assertIn("çıkış 3", istem)
        self.assertIn("kontrol calisti", istem)
        kayit = self.aj._kayit(kimlik)
        self.assertEqual(kayit.durum, "calisiyor")  # henüz teslim edilmedi
        self.assertEqual(kayit.dogrulama["durum"], "dogrulaniyor")
        y = self.bekle_(kimlik)
        self.assertEqual(y["yapi"]["durum"], "calisiyor")
        self.assertEqual(y["yapi"]["dogrulama"]["durum"], "dogrulaniyor")
        self.assertFalse([e for e in self.alt_ajan_olaylari() if e["durum"] == "bitti"])
        # alt ajan düzeltir
        (wt / "ok.txt").write_text("düzeldi\n", encoding="utf-8")
        self.bitir(alt, "Düzelttim: ok.txt eklendi.")
        self.durum_bekle(kimlik, "alindi", 30)
        kayit = self.aj._kayit(kimlik)
        self.assertEqual(kayit.dogrulama["durum"], "dogrulandi")
        self.assertEqual(kayit.dogrulama["deneme"], 1)
        self.assertEqual(kayit.sonuc, "Düzelttim: ok.txt eklendi.")
        self.assertTrue((k / "ok.txt").is_file())
        self.assertTrue((k / "yeni.txt").is_file())  # ilk turun değişiklikleri de yamada

    def test_hep_basarisiz_dogrulanmadi_olarak_teslim(self):
        self.kod_isi()
        kimlik, alt, wt = self.baslat_()
        (wt / "yeni.txt").write_text("x\n", encoding="utf-8")
        for i in range(ek_dogrulama.AZAMI_DENEME):
            self.bitir(alt, f"bitti {i}")
            bekle_kosul(lambda i=i: len(self.gonderilen(alt)) == i + 2, 30, "düzeltme istemi")
        self.bitir(alt, "son bitti")
        self.durum_bekle(kimlik, "alindi", 30)
        self.assertEqual(len(self.gonderilen(alt)), 1 + ek_dogrulama.AZAMI_DENEME)  # sınırlı deneme
        kayit = self.aj._kayit(kimlik)
        self.assertEqual(kayit.dogrulama["durum"], "dogrulanmadi")
        self.assertEqual(kayit.dogrulama["deneme"], ek_dogrulama.AZAMI_DENEME)
        y = self.bekle_(kimlik)
        self.assertEqual(y["yapi"]["dogrulama"]["durum"], "dogrulanmadi")
        self.assertIn("doğrulanmadı", y["metin"])
        self.assertIn("çıkış 3", y["metin"])
        self.assertIn("kanıt", y["metin"])
        self.assertIn("DOĞRULAMA KANITI", y["guvensiz"])
        bitti = [e for e in self.alt_ajan_olaylari() if e["durum"] == "bitti"]
        self.assertEqual(len(bitti), 1)
        self.assertEqual(bitti[0]["dogrulama"]["durum"], "dogrulanmadi")

    def test_onayli_modda_kanit_karar_oncesi_gorunur(self):
        self.kod_isi(mod="onayli")
        kimlik, alt, wt = self.baslat_()
        (wt / "ok.txt").write_text("x\n", encoding="utf-8")
        self.bitir(alt, "tamam")
        self.durum_bekle(kimlik, "onay_bekliyor", 30)
        bitti = [e for e in self.alt_ajan_olaylari() if e["durum"] == "bitti"][0]
        self.assertTrue(bitti["onay_gerekli"])
        self.assertEqual(bitti["dogrulama"]["durum"], "dogrulandi")
        y = self.bekle_(kimlik)
        self.assertEqual(y["yapi"]["dogrulama"]["durum"], "dogrulandi")
        self.assertFalse(y.get("guvensiz"))

    def test_kapi_artiklari_yamaya_girmez(self):
        komut = f'"{PY}" -c "open(\'kapi_artigi.log\', \'w\').write(\'x\')"'
        k = self.kod_isi(test_komutu=komut)
        kimlik, alt, wt = self.baslat_()
        (wt / "yeni.txt").write_text("x\n", encoding="utf-8")
        self.bitir(alt, "tamam")
        self.durum_bekle(kimlik, "alindi", 30)
        self.assertTrue((k / "yeni.txt").is_file())
        self.assertFalse((k / "kapi_artigi.log").exists())

    def test_zaman_asimi(self):
        k = self.kod_isi(test_komutu=f'"{PY}" -c "import time; time.sleep(30)"')
        self.dg.komut_zamani = 0.5
        self.dg.azami_deneme = 0
        kimlik, alt, wt = self.baslat_()
        (wt / "yeni.txt").write_text("x\n", encoding="utf-8")
        bas = time.monotonic()
        self.bitir(alt, "tamam")
        self.durum_bekle(kimlik, "alindi", 20)
        self.assertLess(time.monotonic() - bas, 15)
        d = self.aj._kayit(kimlik).dogrulama
        self.assertEqual(d["durum"], "dogrulanmadi")
        self.assertTrue(d["kontroller"][0]["zaman_asimi"])
        self.assertEqual(d["kontroller"][0]["cikis"], 124)
        self.assertIn("zaman aşımı", d["ozet"])
        self.assertTrue(k.exists())

    def test_durdurulunca_teslim_edilmez(self):
        self.kod_isi(test_komutu=f'"{PY}" -c "import time; time.sleep(30)"')
        kimlik, alt, wt = self.baslat_()
        (wt / "yeni.txt").write_text("x\n", encoding="utf-8")
        self.bitir(alt, "tamam")
        bekle_kosul(lambda: (self.aj._kayit(kimlik).dogrulama or {}).get("durum") == "dogrulaniyor", 10, "kapı")
        bas = time.monotonic()
        self.o.servis._yontemler["altajan.durdur"]({"kimlik": kimlik})
        self.assertEqual(self.bekle_(kimlik)["yapi"]["durum"], "durduruldu")
        time.sleep(0.6)
        self.assertLess(time.monotonic() - bas, 10)
        self.assertFalse([e for e in self.alt_ajan_olaylari() if e["durum"] in ("bitti", "alindi")])

    def test_sozdizimi_denetimi_otomatik(self):
        self.kod_isi(test_komutu="")
        kimlik, alt, wt = self.baslat_()
        (wt / "bozuk.py").write_text("def f(:\n    pass\n", encoding="utf-8")
        self.dg.azami_deneme = 0
        self.bitir(alt, "tamam")
        self.durum_bekle(kimlik, "alindi", 30)
        d = self.aj._kayit(kimlik).dogrulama
        self.assertEqual(d["durum"], "dogrulanmadi")
        self.assertEqual(d["kontroller"][0]["tur"], "sozdizimi")
        self.assertIn("bozuk.py", d["kontroller"][0]["cikti"])

    def test_algilanan_unittest(self):
        test = ("import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                "        import pathlib\n        self.assertTrue(pathlib.Path('ok.txt').exists())\n")
        self.kod_isi(test_komutu="", dosyalar={"tests/test_ornek.py": test})
        kimlik, alt, wt = self.baslat_()
        (wt / "ok.txt").write_text("x\n", encoding="utf-8")
        (wt / "modul.py").write_text("X = 1\n", encoding="utf-8")
        self.bitir(alt, "tamam")
        self.durum_bekle(kimlik, "alindi", 60)
        d = self.aj._kayit(kimlik).dogrulama
        self.assertEqual(d["durum"], "dogrulandi", d)
        komutlar = [x["komut"] for x in d["kontroller"]]
        self.assertEqual(len(komutlar), 2)
        self.assertIn("py_compile", komutlar[0])
        self.assertTrue("unittest" in komutlar[1] or "pytest" in komutlar[1], komutlar)


class DogrulamaYokTesti(DogrulamaTemel):
    def test_salt_okur(self):
        self.kod_isi()
        r = self.calistir(salt_okur=True)
        kimlik, alt = r["yapi"]["kimlik"], r["yapi"]["oturum"]
        self._suruculer = {alt: self.alt_surucu(alt)}
        self.bitir(alt, "inceledim")
        self.durum_bekle(kimlik, "onay_bekliyor")  # plan modu: sonuç kullanıcı onayı bekler
        self.o.servis._yontemler["altajan.karar"]({"kimlik": kimlik, "karar": "al"})
        d = self.aj._kayit(kimlik).dogrulama
        self.assertEqual(d["durum"], "yok")
        self.assertIn("salt okur", d["neden"])
        self.assertEqual(len(self.gonderilen(alt)), 1)
        y = self.bekle_(kimlik)
        self.assertEqual(y["yapi"]["dogrulama"]["durum"], "yok")
        self.assertEqual(y["guvensiz"], "inceledim")  # kanıt eki yok

    def test_uretim_isi(self):
        self.kur(tur="uretim")  # test_komutu "npm test" olsa da üretim klasöründe koşmaz
        r = self.calistir()
        kimlik, alt = r["yapi"]["kimlik"], r["yapi"]["oturum"]
        self.bitir(alt, "yazdım")
        self.durum_bekle(kimlik, "alindi")
        d = self.aj._kayit(kimlik).dogrulama
        self.assertEqual(d["durum"], "yok")
        self.assertIn("üretim", d["neden"])

    def test_degisiklik_yok(self):
        self.kod_isi()
        kimlik, alt, wt = self.baslat_()
        self.bitir(alt, "değişiklik gerekmedi")
        self.durum_bekle(kimlik, "alindi")
        self.assertEqual(self.aj._kayit(kimlik).dogrulama["durum"], "yok")

    def test_kontrol_bulunamadi(self):
        self.kod_isi(test_komutu="")
        kimlik, alt, wt = self.baslat_()
        (wt / "notlar.txt").write_text("x\n", encoding="utf-8")
        self.bitir(alt, "tamam")
        self.durum_bekle(kimlik, "alindi")
        d = self.aj._kayit(kimlik).dogrulama
        self.assertEqual(d["durum"], "yok")
        self.assertIn("bulunamadı", d["neden"])

    def test_altajan_yoksa_ek_sessiz(self):
        o = kur(self)
        ek_dogrulama.kaydet(o.ctx)  # hata vermez
        self.assertFalse(hasattr(o.yonetici, "_altajan"))

    def test_kayit_kalici(self):
        self.kod_isi()
        kimlik, alt, wt = self.baslat_()
        (wt / "ok.txt").write_text("x\n", encoding="utf-8")
        self.bitir(alt, "tamam")
        self.durum_bekle(kimlik, "alindi", 30)
        d = json.loads((self.aj.dizin / f"{kimlik}.json").read_text(encoding="utf-8"))
        k2 = ek_altajan.Kayit.sozlukten(d)
        self.assertEqual(k2.dogrulama["durum"], "dogrulandi")
        liste = self.o.servis._yontemler["altajan.liste"]({"oturum": self.ana})
        self.assertEqual(liste[0]["dogrulama"]["durum"], "dogrulandi")


class AlgilamaTesti(unittest.TestCase):
    def setUp(self):
        import shutil
        import tempfile
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_bos_klasor(self):
        self.assertEqual(ek_dogrulama.algila(self.d), [])

    def test_npm_varsayilan_betik_ve_node_modules(self):
        (self.d / "package.json").write_text(json.dumps({"scripts": {
            "test": "echo \"Error: no test specified\" && exit 1"}}), encoding="utf-8")
        self.assertEqual(ek_dogrulama.algila(self.d), [])
        (self.d / "package.json").write_text(json.dumps({"scripts": {"test": "node --test"}}), encoding="utf-8")
        self.assertEqual(ek_dogrulama.algila(self.d), [])  # bağımlılıklar kurulu değil
        (self.d / "node_modules").mkdir()
        ortam = {"PATH": str(self.d / "bin")}
        (self.d / "bin").mkdir()
        self.assertEqual(ek_dogrulama.algila(self.d, ortam), [])  # npm yok
        npm = self.d / "bin" / ("npm.cmd" if sys.platform == "win32" else "npm")
        npm.write_text("#!/bin/sh\n", encoding="utf-8")
        npm.chmod(0o755)
        ortam["PATHEXT"] = ".CMD"
        self.assertEqual([k["komut"] for k in ek_dogrulama.algila(self.d, ortam)], ["npm test"])

    def test_unittest_klasoru(self):
        (self.d / "tests").mkdir()
        (self.d / "tests" / "test_a.py").write_text("", encoding="utf-8")
        r = ek_dogrulama.algila(self.d)
        self.assertEqual(len(r), 1)
        self.assertTrue("unittest" in r[0]["komut"] or "pytest" in r[0]["komut"])

    def test_cargo_yoksa_atlanir(self):
        (self.d / "Cargo.toml").write_text("[package]\n", encoding="utf-8")
        self.assertEqual(ek_dogrulama.algila(self.d, {"PATH": str(self.d)}), [])

    def test_kos_cikis_ve_kuyruk(self):
        r = ek_dogrulama.kos({"komut": "py", "argv": [PY, "-c", "import sys; [print(i) for i in range(500)]; "
                                                           "sys.exit(5)"]},
                             self.d, ek_dogrulama._ortam(), 30)
        self.assertEqual(r["cikis"], 5)
        self.assertFalse(r["gecti"])
        self.assertIn("499", r["cikti"])
        self.assertNotIn("\n10\n", r["cikti"])  # yalnız son satırlar
        self.assertLessEqual(len(r["cikti"].splitlines()), ek_dogrulama.KUYRUK_SATIR)

    def test_ortam_suzulur(self):
        import os
        os.environ["ISCI_DENEME_TOKEN"] = "cok-gizli-deger"
        self.addCleanup(os.environ.pop, "ISCI_DENEME_TOKEN", None)
        r = ek_dogrulama.kos({"komut": "py", "argv": [PY, "-c", "import os; print(os.environ.get('ISCI_DENEME_TOKEN'))"]},
                             self.d, ek_dogrulama._ortam(), 30)
        self.assertIn("None", r["cikti"])

    def test_ozet(self):
        self.assertEqual(ek_dogrulama.ozet({"durum": "yok", "neden": "x"}), "doğrulama yok (x)")
        self.assertEqual(ek_dogrulama.ozet({"durum": "dogrulandi", "kontroller": [{"komut": "npm test", "cikis": 0}]}),
                         "doğrulandı: npm test çıkış 0")

    def test_olay_alani(self):
        o = olaylar.alt_ajan("a-0123456789", "bitti", "codex", "g")
        self.assertNotIn("dogrulama", o)
        o = olaylar.alt_ajan("a-0123456789", "bitti", "codex", "g", dogrulama={"durum": "yok"})
        self.assertEqual(o["dogrulama"]["durum"], "yok")


if __name__ == "__main__":
    unittest.main()
