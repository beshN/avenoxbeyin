"""Yarıştır (ek_yaris): aynı görev 2-4 modele, ayrı worktree'lerde; kazanan farkı seç / hepsini at."""
import json
import shlex
import subprocess
import sys
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_altajan, ek_yaris, olaylar  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from tests.studyo_yardimci import kur, olay_tetikle  # noqa: E402


def bekle_kosul(fn, zaman=8.0, ne="koşul"):
    son = time.monotonic() + zaman
    while time.monotonic() < son:
        if fn():
            return True
        time.sleep(0.01)
    raise AssertionError(f"zaman aşımı: {ne}")


def git(klasor, *args):
    r = subprocess.run(["git", "-C", str(klasor), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


PY = shlex.quote(sys.executable) if sys.platform != "win32" else f'"{sys.executable}"'
# test komutu: worktree'de tamam.txt varsa geçer, yoksa kalır
TEST_KOMUTU = f"{PY} -c \"import os,sys; print('test calisti'); sys.exit(0 if os.path.exists('tamam.txt') else 3)\""


class Temel(unittest.TestCase):
    def kur(self, tur="kod", mod="tam", git_kur=True, test_komutu=TEST_KOMUTU):
        self.o = kur(self, tur=tur)
        ek_altajan.kaydet(self.o.ctx)
        ek_yaris.kaydet(self.o.ctx)
        self.y = self.o.yonetici
        self.yr = self.y._yaris
        self.k = Path(self.o.is_["klasor"])
        self.o.depo.guncelle(self.o.is_["kimlik"], test_komutu=test_komutu,
                             izinli_modeller=["claude", "codex", "agy", "opencode"])
        if git_kur:
            git(self.k, "init", "-q")
            (self.k / "README.md").write_text("satir bir\nsatir iki\nsatir uc\n", encoding="utf-8")
            git(self.k, "add", "-A")
            git(self.k, "commit", "-q", "-m", "ilk")
        self.ana = self.y.ac(self.o.is_["kimlik"], "claude", mod)["kimlik"]
        self.addCleanup(self.temizle)
        return self.o

    def temizle(self):
        for r in list(self.yr.yarislar.values()):
            try:
                self.yr.at(r.kimlik)
            except HataYanit:
                pass

    def yontem(self, ad, **p):
        return self.o.servis._yontemler[ad](p)

    def baslat(self, modeller=("claude", "codex"), gorev="Görevi yap"):
        r = self.yontem("yaris.baslat", oturum=self.ana, modeller=list(modeller), gorev=gorev)
        kimlik = r["kimlik"]
        yaris = self.yr._kayit(kimlik)
        bekle_kosul(lambda: all(y.alt and y.alt in self.y._acik and self.y._acik[y.alt].surucu.gonderilen
                                for y in yaris.yarismacilar), ne="yarışmacılar açıldı")
        return kimlik, yaris

    def wt(self, y):
        return Path(y.wt["cwd"])

    def bitir(self, y, durum="tamam", metin="Bitti."):
        if metin:
            olay_tetikle(self.o, y.alt, olaylar.metin(metin))
        olay_tetikle(self.o, y.alt, olaylar.tur_bitti(durum))

    def durum_bekle(self, yaris, durum):
        bekle_kosul(lambda: yaris.durum == durum, ne=f"yarış -> {durum}")
        # durum değişimi olaydan önce görünebilir: olay da günlüğe yazılana dek bekle
        bekle_kosul(lambda: any(e["kimlik"] == yaris.kimlik and e["durum"] == durum for e in self.yaris_olaylari()),
                    ne=f"{durum} olayı")

    def yaris_olaylari(self):
        return [e for e in self.y.olaylar(self.ana) if e.get("tur") == "yaris"]

    def dallar(self):
        return git(self.k, "branch", "--list", "isci-altajan/*")


class YarisAkisi(Temel):
    def test_iki_model_sec(self):
        self.kur()
        # commitlenmemiş ana klasör hâli yarışmacılara taşınır
        (self.k / "README.md").write_text("satir bir\nsatir iki KIRLI\nsatir uc\n", encoding="utf-8")
        (self.k / "izlenmeyen.txt").write_text("yerel\n", encoding="utf-8")
        kimlik, yaris = self.baslat()
        y1, y2 = yaris.yarismacilar
        self.assertEqual((y1.model, y2.model), ("claude", "codex"))
        for y in (y1, y2):
            self.assertEqual(y.durum, "calisiyor")
            self.assertEqual(self.y.meta(y.alt)["mod"], "tam")
            self.assertEqual(self.y.meta(y.alt).get("ust"), self.ana)
            self.assertEqual(self.y._acik[y.alt].surucu.gonderilen, ["Görevi yap"])
            self.assertNotEqual(self.wt(y).resolve(), self.k.resolve())
            self.assertIn("KIRLI", (self.wt(y) / "README.md").read_text(encoding="utf-8"))
            self.assertTrue((self.wt(y) / "izlenmeyen.txt").is_file())
        self.assertNotEqual(self.wt(y1), self.wt(y2))
        self.assertEqual(self.y._acik[self.ana].surucu.gonderilen, [])
        # yarışmacılar farklı şeyler yazar
        (self.wt(y1) / "yeni.txt").write_text("birinci\n", encoding="utf-8")
        (self.wt(y1) / "tamam.txt").write_text("ok\n", encoding="utf-8")
        (self.wt(y2) / "digeri.txt").write_text("ikinci\n", encoding="utf-8")
        (self.wt(y2) / "README.md").write_text("satir bir\nsatir iki KIRLI\nsatir uc\nek satir\n", encoding="utf-8")
        self.bitir(y1)
        bekle_kosul(lambda: y1.durum == "bitti", ne="1 bitti")
        self.assertEqual(yaris.durum, "calisiyor")  # öteki sürüyor
        self.bitir(y2)
        self.durum_bekle(yaris, "secim")
        self.assertEqual(y1.test["durum"], "gecti")
        self.assertIn("test calisti", y1.test["cikti"])
        self.assertEqual(y2.test["durum"], "kaldi")
        self.assertEqual(y2.test["kod"], 3)
        self.assertEqual((y1.dosya, y1.arti, y1.eksi), (2, 2, 0))
        self.assertEqual((y2.dosya, y2.arti, y2.eksi), (2, 2, 0))
        # farklar yalnız yarışmacının kendi değişikliklerini içerir (taban: ana klasörün hâli)
        f1 = {d["yol"]: d for d in self.yontem("yaris.fark", kimlik=kimlik, sira=1)}
        f2 = {d["yol"]: d for d in self.yontem("yaris.fark", kimlik=kimlik, sira=2)}
        self.assertEqual(set(f1), {"yeni.txt", "tamam.txt"})
        self.assertEqual(set(f2), {"digeri.txt", "README.md"})
        self.assertEqual(f1["yeni.txt"]["durum"], "yeni")
        self.assertEqual(f2["README.md"]["durum"], "degisti")
        self.assertIn("+ek satir", f2["README.md"]["diff"])
        # olay: son durum kayıtlı, yarışmacı ayrıntılarıyla
        son = self.yaris_olaylari()[-1]
        self.assertEqual(son["durum"], "secim")
        self.assertEqual([x["test"]["durum"] for x in son["yarismacilar"]], ["gecti", "kaldi"])
        self.assertTrue(all(x["yama_var"] for x in son["yarismacilar"]))
        self.assertEqual(self.y._acik[self.ana].surucu.gonderilen, [])
        # bitmiş yarışmacıların oturumları kapanır
        bekle_kosul(lambda: y1.alt not in self.y._acik and y2.alt not in self.y._acik, ne="yarışmacı oturumları kapandı")
        # kazanan: 2
        r = self.yontem("yaris.sec", kimlik=kimlik, sira=2)
        self.assertEqual(r["durum"], "secildi")
        self.assertEqual((self.k / "digeri.txt").read_text(encoding="utf-8"), "ikinci\n")
        self.assertIn("ek satir", (self.k / "README.md").read_text(encoding="utf-8"))
        self.assertIn("KIRLI", (self.k / "README.md").read_text(encoding="utf-8"))
        self.assertFalse((self.k / "yeni.txt").exists())
        self.assertTrue((self.k / "izlenmeyen.txt").is_file())
        self.assertFalse(self.wt(y1).exists())
        self.assertFalse(self.wt(y2).exists())
        self.assertEqual(self.dallar(), "")
        self.assertEqual(self.yaris_olaylari()[-1]["durum"], "secildi")
        self.assertEqual(self.yaris_olaylari()[-1]["kazanan"], 2)
        with self.assertRaises(HataYanit) as c:
            self.yontem("yaris.sec", kimlik=kimlik, sira=1)
        self.assertEqual(c.exception.kod, "secim_yok")

    def test_at_kisayolu_ve_dort_model(self):
        self.kur()
        r = self.y.gonder(self.ana, "@yaris claude,codex,gemini,hizli README'yi düzelt")
        self.assertEqual(r["durum"], "islendi")
        yaris = self.yr._kayit(r["yaris"])
        self.assertEqual([(y.model, y.alt_model) for y in yaris.yarismacilar],
                         [("claude", None), ("codex", None), ("agy", None),
                          ("opencode", ek_altajan.ALT_MODEL_TAKMA["hizli"])])
        self.assertEqual(yaris.gorev, "README'yi düzelt")
        bekle_kosul(lambda: all(y.durum == "calisiyor" for y in yaris.yarismacilar), ne="dördü çalışıyor")
        self.assertEqual(self.y._acik[self.ana].surucu.gonderilen, [])
        self.assertEqual(self.y.meta(yaris.yarismacilar[3].alt).get("alt_model"), ek_altajan.ALT_MODEL_TAKMA["hizli"])
        # yarışmacı oturumunda @yaris özel değildir
        self.assertIsNone(self.yr.onisle(yaris.yarismacilar[0].alt, "@yaris claude,codex x"))
        # liste
        self.assertEqual([x["kimlik"] for x in self.yontem("yaris.liste", oturum=self.ana)], [yaris.kimlik])

    def test_at_kisayolu_varsayilan_modeller(self):
        self.kur()
        r = self.y.gonder(self.ana, "@yaris testi düzelt")
        yaris = self.yr._kayit(r["yaris"])
        self.assertEqual([y.model for y in yaris.yarismacilar], ["claude", "codex"])
        self.assertEqual(yaris.gorev, "testi düzelt")

    def test_hata_ve_zaman_asimi_otekiler_surer(self):
        self.kur()
        self.yr.zaman_asimi = 1.0
        kimlik, yaris = self.baslat(("claude", "codex", "opencode"))
        y1, y2, y3 = yaris.yarismacilar
        (self.wt(y1) / "yeni.txt").write_text("x\n", encoding="utf-8")
        wt2 = self.wt(y2)
        self.bitir(y1)
        self.bitir(y2, durum="hata", metin=None)
        bekle_kosul(lambda: y2.durum == "hata", ne="2 hata")
        bekle_kosul(lambda: not wt2.exists(), ne="worktree temizlendi")  # hatalı yarışmacının worktree'si temizlenir
        bekle_kosul(lambda: y1.durum == "bitti", ne="1 bitti")
        self.durum_bekle(yaris, "secim")  # 3 zaman aşımına uğrar
        self.assertEqual(y3.durum, "hata")
        self.assertIn("Zaman aşımı", y3.neden)
        self.assertTrue(self.y._acik.get(y3.alt) is None or self.y._acik[y3.alt].surucu.durduruldu)
        with self.assertRaises(HataYanit) as c:
            self.yontem("yaris.sec", kimlik=kimlik, sira=2)
        self.assertEqual(c.exception.kod, "yama_yok")
        self.yontem("yaris.sec", kimlik=kimlik, sira=1)
        self.assertTrue((self.k / "yeni.txt").is_file())

    def test_degisiklik_yoksa_test_calismaz(self):
        self.kur()
        kimlik, yaris = self.baslat()
        for y in yaris.yarismacilar:
            self.bitir(y)
        self.durum_bekle(yaris, "secim")
        for y in yaris.yarismacilar:
            self.assertIsNone(y.yama)
            self.assertIsNone(y.test)
        self.assertEqual(self.yontem("yaris.fark", kimlik=kimlik, sira=1), [])
        self.assertEqual(self.yontem("yaris.at", kimlik=kimlik)["durum"], "atildi")
        self.assertEqual(self.dallar(), "")

    def test_tek_yarismaci_durdur(self):
        self.kur()
        kimlik, yaris = self.baslat()
        y1, y2 = yaris.yarismacilar
        surucu = self.y._acik[y1.alt].surucu
        self.yontem("yaris.durdur", kimlik=kimlik, sira=1)
        self.assertEqual(y1.durum, "durduruldu")
        self.assertTrue(surucu.durduruldu)
        self.assertEqual(yaris.durum, "calisiyor")
        (self.wt(y2) / "a.txt").write_text("a\n", encoding="utf-8")
        self.bitir(y2)
        self.durum_bekle(yaris, "secim")


class CakismaVeTemizlik(Temel):
    def test_cakisma_ana_klasore_dokunmaz(self):
        self.kur()
        kimlik, yaris = self.baslat()
        y1, y2 = yaris.yarismacilar
        (self.wt(y1) / "README.md").write_text("satir bir\nYARISMACI\nsatir uc\n", encoding="utf-8")
        (self.wt(y1) / "yeni.txt").write_text("y\n", encoding="utf-8")
        self.bitir(y1)
        self.bitir(y2)
        self.durum_bekle(yaris, "secim")
        (self.k / "README.md").write_text("satir bir\nANA BASKA\nsatir uc\n", encoding="utf-8")
        with self.assertRaises(HataYanit) as c:
            self.yontem("yaris.sec", kimlik=kimlik, sira=1)
        self.assertEqual(c.exception.kod, "uygulanamadi")
        self.assertIn("README.md", c.exception.mesaj)
        self.assertEqual((self.k / "README.md").read_text(encoding="utf-8"), "satir bir\nANA BASKA\nsatir uc\n")
        self.assertFalse((self.k / "yeni.txt").exists())
        self.assertEqual(yaris.durum, "secim")
        son = self.yaris_olaylari()[-1]
        self.assertEqual(son["durum"], "secim")
        self.assertIn("README.md", son["uyari"])
        self.assertTrue(self.wt(y1).exists())  # kullanıcı başka birini seçebilir ya da atabilir
        self.yontem("yaris.at", kimlik=kimlik)
        self.assertFalse(self.wt(y1).exists())
        self.assertEqual(self.dallar(), "")
        self.assertEqual(self.yaris_olaylari()[-1]["durum"], "atildi")
        self.assertIsNone(self.yaris_olaylari()[-1]["uyari"])

    def test_calisirken_at(self):
        self.kur()
        kimlik, yaris = self.baslat()
        suruculer = [self.y._acik[y.alt].surucu for y in yaris.yarismacilar]
        wtler = [self.wt(y) for y in yaris.yarismacilar]
        self.assertEqual(self.yontem("yaris.at", kimlik=kimlik)["durum"], "atildi")
        self.assertTrue(all(s.durduruldu for s in suruculer))
        self.assertTrue(all(y.durum == "durduruldu" for y in yaris.yarismacilar))
        self.assertFalse(any(w.exists() for w in wtler))
        bekle_kosul(lambda: all(y.alt not in self.y._acik for y in yaris.yarismacilar), ne="oturumlar kapandı")
        self.assertEqual(self.dallar(), "")
        # geç gelen tur_bitti yok sayılır
        self.assertEqual(self.yontem("yaris.at", kimlik=kimlik)["durum"], "atildi")

    def test_ana_oturum_kapaninca_temizlenir(self):
        self.kur()
        kimlik, yaris = self.baslat()
        wtler = [self.wt(y) for y in yaris.yarismacilar]
        self.y.kapat(self.ana)
        bekle_kosul(lambda: yaris.durum == "atildi", ne="atıldı")
        self.assertFalse(any(w.exists() for w in wtler))
        self.assertEqual(self.dallar(), "")
        self.assertEqual(yaris.neden, "Ana oturum kapatıldı")

    def test_secim_beklerken_ana_kapaninca_temizlenir(self):
        self.kur()
        kimlik, yaris = self.baslat()
        for y in yaris.yarismacilar:
            (self.wt(y) / "f.txt").write_text(y.model, encoding="utf-8")
            self.bitir(y)
        self.durum_bekle(yaris, "secim")
        wtler = [self.wt(y) for y in yaris.yarismacilar]
        self.y.kapat(self.ana)
        self.assertEqual(yaris.durum, "atildi")
        self.assertFalse(any(w.exists() for w in wtler))
        self.assertFalse((self.k / "f.txt").exists())

    def test_diskten_yukleme(self):
        self.kur()
        kimlik, yaris = self.baslat()
        d = json.loads((self.yr.dizin / f"{kimlik}.json").read_text(encoding="utf-8"))
        r = ek_yaris.Yaris.sozlukten(d)
        self.assertEqual(r.durum, "secim")
        self.assertTrue(all(y.durum == "hata" for y in r.yarismacilar))


class Dogrulama(Temel):
    def hata_kodu(self, **p):
        p.setdefault("oturum", self.ana)
        p.setdefault("modeller", ["claude", "codex"])
        p.setdefault("gorev", "x")
        with self.assertRaises(HataYanit) as c:
            self.yontem("yaris.baslat", **p)
        return c.exception.kod

    def test_kurallar(self):
        self.kur()
        self.assertEqual(self.hata_kodu(modeller=["claude"]), "yaris_sayi")
        self.assertEqual(self.hata_kodu(modeller=["claude", "codex", "agy", "opencode", "hizli"]), "yaris_sayi")
        self.assertEqual(self.hata_kodu(modeller=["claude", "claude"]), "yaris_ayni_model")
        self.assertEqual(self.hata_kodu(modeller=["claude", "gpt"]), "gecersiz_model")
        self.assertEqual(self.hata_kodu(gorev="  "), "eksik_param")
        self.o.depo.guncelle(self.o.is_["kimlik"], izinli_modeller=["claude", "agy"])
        self.assertEqual(self.hata_kodu(), "model_izinsiz")
        self.o.depo.guncelle(self.o.is_["kimlik"], izinli_modeller=["claude", "codex"])
        kimlik, yaris = self.baslat()
        self.assertEqual(self.hata_kodu(), "yaris_suruyor")
        alt = yaris.yarismacilar[0].alt
        self.assertEqual(self.hata_kodu(oturum=alt), "derinlik")
        # @yaris hata: ana modele gitmez, hata olayı yazılır
        r = self.y.gonder(self.ana, "@yaris claude,codex y")
        self.assertEqual(r["hata"], "yaris_suruyor")
        self.assertEqual(self.y._acik[self.ana].surucu.gonderilen, [])
        self.assertTrue([e for e in self.y.olaylar(self.ana) if e.get("tur") == "hata"])

    def test_plan_modu(self):
        self.kur(mod="plan")
        self.assertEqual(self.hata_kodu(), "yaris_plan")

    def test_onayli_mod_korunur(self):
        self.kur(mod="onayli")
        kimlik, yaris = self.baslat()
        self.assertEqual(self.y.meta(yaris.yarismacilar[0].alt)["mod"], "onayli")

    def test_uretim_isi(self):
        self.kur(tur="uretim", git_kur=False)
        self.assertEqual(self.hata_kodu(), "yaris_kod_degil")

    def test_git_yok_ve_komit_yok(self):
        self.kur(git_kur=False)
        self.assertEqual(self.hata_kodu(), "yaris_git_yok")
        git(self.k, "init", "-q")
        self.assertEqual(self.hata_kodu(), "yaris_git_yok")


class McpAraclari(Temel):
    def test_baslat_ve_bekle(self):
        self.kur()
        self.assertIn("yaris_baslat", [a["name"] for a in self.y.mcp_araclari()])
        r = self.y.mcp_cagri(self.ana, "yaris_baslat", {"modeller": ["claude", "codex"], "gorev": "Yap"})
        kimlik = r["yapi"]["kimlik"]
        yaris = self.yr._kayit(kimlik)
        bekle_kosul(lambda: all(y.alt and self.y._acik[y.alt].surucu.gonderilen for y in yaris.yarismacilar), ne="açıldı")
        b = self.y.mcp_cagri(self.ana, "yaris_bekle", {"kimlik": kimlik, "en_cok": 0})
        self.assertEqual(b["yapi"]["durum"], "calisiyor")
        y1, y2 = yaris.yarismacilar
        (self.wt(y1) / "tamam.txt").write_text("ok\n", encoding="utf-8")
        self.bitir(y1, metin="Rapor: tamam.txt eklendi")
        self.bitir(y2)
        b = self.y.mcp_cagri(self.ana, "yaris_bekle", {"kimlik": kimlik, "en_cok": 5})
        self.assertEqual(b["yapi"]["durum"], "secim")
        self.assertIn("kullanıcı seçecek", b["metin"])
        self.yontem("yaris.sec", kimlik=kimlik, sira=1)
        b = self.y.mcp_cagri(self.ana, "yaris_bekle", {"kimlik": kimlik})
        self.assertEqual(b["yapi"]["durum"], "secildi")
        self.assertIn("Rapor: tamam.txt", b["guvensiz"])
        # başka oturum bu yarışı bekleyemez
        diger = self.y.ac(self.o.is_["kimlik"], "codex", "tam")["kimlik"]
        with self.assertRaises(HataYanit) as c:
            self.y.mcp_cagri(diger, "yaris_bekle", {"kimlik": kimlik})
        self.assertEqual(c.exception.kod, "yetkisiz")


class Yardimcilar(unittest.TestCase):
    def test_numstat(self):
        self.assertEqual(ek_yaris.numstat("3\t1\ta.py\n-\t-\tresim.png\n10\t0\tb.py\n"), (3, 13, 1))
        self.assertEqual(ek_yaris.numstat(""), (0, 0, 0))

    def test_yama_dosyalari(self):
        yama = ("diff --git a/a.txt b/a.txt\nnew file mode 100644\nindex 0000000..1\n--- /dev/null\n+++ b/a.txt\n@@ -0,0 +1 @@\n+x\n"
                "diff --git a/b.txt b/b.txt\ndeleted file mode 100644\n--- a/b.txt\n+++ /dev/null\n@@ -1 +0,0 @@\n-y\n"
                "diff --git a/c d.txt b/c d.txt\nindex 1..2 100644\n--- a/c d.txt\n+++ b/c d.txt\n@@ -1 +1 @@\n-a\n+b\n")
        l = ek_yaris.yama_dosyalari(yama)
        self.assertEqual([(d["yol"], d["durum"]) for d in l], [("a.txt", "yeni"), ("b.txt", "silindi"), ("c d.txt", "degisti")])
        self.assertTrue(l[0]["diff"].startswith("diff --git a/a.txt"))
        self.assertFalse(l[0]["kesildi"])

    def test_olay_dogrulanir(self):
        o = olaylar.yaris("y-0123456789", "secim", "g", [])
        olaylar.dogrula(o)
        with self.assertRaises(ValueError):
            olaylar.dogrula({**o, "durum": "bilinmez"})


if __name__ == "__main__":
    unittest.main()
