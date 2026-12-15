"""Devir noktası (handoff checkpoint): model geçişinde yapılandırılmış bağlam aktarımı (ek_devir)."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_devir, olaylar  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from tests.studyo_yardimci import SahteSurucu, fabrika, kur, olay_tetikle  # noqa: E402

MODEL_OZETI = "Hedef: giriş sayfası. Yapılanlar: index.html yazıldı. Açık işler: testler. Kararlar: Vite."
SIR = "sk-ant-api03-" + "A" * 40


class Temel(unittest.TestCase):
    ozet_yaniti = MODEL_OZETI
    ozet_hatasi = False

    def setUp(self):
        self.istemler = []
        eski = ek_devir.ZAMAN
        ek_devir.ZAMAN = 2.0
        self.addCleanup(setattr, ek_devir, "ZAMAN", eski)

        def f(model, **kw):
            s = fabrika(model, **kw)
            if kw.get("mod") == "plan":          # geçici özet turu
                def gonder(metin, s=s):
                    self.istemler.append((model, metin))
                    if self.ozet_hatasi:
                        s.olay(olaylar.tur_bitti("hata", hata_turu="kota", mesaj="kota doldu"))
                        return
                    if self.ozet_yaniti is not None:
                        s.olay(olaylar.metin(self.ozet_yaniti))
                        s.olay(olaylar.tur_bitti("tamam"))
                    # ozet_yaniti None: hiç yanıt yok → zaman aşımı
                s.gonder = gonder
            return s
        self.o = kur(self, fabrika=f)
        ek_devir.kaydet(self.o.ctx)
        self.y = self.o.yonetici

    def oturum(self, mesajlar=(("Giriş sayfasını yaz", "Yazdım: index.html"),), model="claude"):
        m = self.y.ac(self.o.is_["kimlik"], model)
        for kullanici, yanit in mesajlar:
            self.konus(m["kimlik"], kullanici, yanit)
        return m["kimlik"]

    def konus(self, oturum, kullanici, yanit, araclar=()):
        self.y.gonder(oturum, kullanici)
        for a in araclar:
            olay_tetikle(self.o, oturum, a)
        olay_tetikle(self.o, oturum, olaylar.metin(yanit))
        olay_tetikle(self.o, oturum, olaylar.tur_bitti("tamam"))

    def cagir(self, ad, **p):
        return self.o.servis._yontemler[ad](p)

    def ana_surucu(self):
        return [s for s in SahteSurucu.ornekler if s.mod != "plan"][-1]

    def devir_olaylari(self, oturum):
        return [e for e in self.y.olaylar(oturum) if e.get("tur") == "devir"]


class DevirTesti(Temel):
    def test_model_gecisinde_devir_noktasi_onsoze_girer(self):
        k = self.oturum()
        self.y.model(k, "codex")
        s = self.ana_surucu()
        self.assertEqual(s.model_adi, "codex")
        self.assertIn(ek_devir.BASLIK, s.onsoz)
        self.assertIn("İşe sıfırdan başlama", s.onsoz)
        self.assertIn("## Hedef\nGiriş sayfasını yaz", s.onsoz)
        self.assertIn("## Model özeti\n" + MODEL_OZETI, s.onsoz)
        self.assertNotIn("--- ÖNCEKİ KONUŞMA ---", s.onsoz)  # varsayılan özetin yerini alır
        # aynı klasör: yeni sürücü aynı cwd'de
        self.assertEqual(s.cwd, self.o.is_["klasor"])
        # özet yeni modelle Plan kipinde alındı
        self.assertEqual(self.istemler[0][0], "codex")
        self.assertIn("Giriş sayfasını yaz", self.istemler[0][1])

    def test_olaylar_ve_kayit(self):
        k = self.oturum()
        self.y.model(k, "codex")
        yayin = [v["olay"]["durum"] for a, v in self.o.yayinlar if a == "oturum.olay" and v["olay"]["tur"] == "devir"]
        self.assertEqual(yayin, ["hazirlaniyor", "hazir"])
        kayit = self.devir_olaylari(k)
        self.assertEqual(len(kayit), 1)           # hazırlanıyor günlüğe yazılmaz
        d = kayit[0]
        self.assertEqual((d["onceki"], d["yeni"], d["ozet_kaynagi"]), ("claude", "codex", "model"))
        self.assertIn("Devir noktası", d["onizleme"])
        gecis = [e for e in self.y.olaylar(k) if e.get("tur") == "model_gecisi"][-1]
        self.assertEqual(gecis["devir"], d["kimlik"])
        olaylar_ = self.y.olaylar(k)
        self.assertLess(olaylar_.index(kayit[0]), olaylar_.index(gecis))
        dizin = self.o.kok / "studyo" / "oturumlar" / k / "devir"
        js = json.loads((dizin / f"{d['kimlik']}.json").read_text(encoding="utf-8"))
        self.assertEqual(js["hedef"], "Giriş sayfasını yaz")
        self.assertEqual(js["son_istek"], "Giriş sayfasını yaz")
        self.assertTrue((dizin / f"{d['kimlik']}.md").read_text(encoding="utf-8").startswith("# Devir noktası"))
        # yöntemler
        liste = self.cagir("devir.liste", oturum=k)
        self.assertEqual([n["kimlik"] for n in liste], [d["kimlik"]])
        oku = self.cagir("devir.oku", oturum=k, kimlik=d["kimlik"])
        self.assertEqual(oku["devir"]["yeni"], "codex")
        self.assertIn("## Son istek", oku["markdown"])
        with self.assertRaises(HataYanit):
            self.cagir("devir.oku", oturum=k, kimlik="../meta")
        with self.assertRaises(HataYanit):
            self.cagir("devir.oku", oturum=k, kimlik="dv-00000000")

    def test_alt_model_degisimi_devir_uretmez(self):
        k = self.oturum(model="opencode")
        once = len(SahteSurucu.ornekler)
        SahteSurucu.alt_model_sec = lambda self_, m: None
        self.addCleanup(delattr, SahteSurucu, "alt_model_sec")
        self.y.model(k, "opencode", alt_model="opencode-go/kimi-k3.1-pro")
        self.assertEqual(len(SahteSurucu.ornekler), once)
        self.assertEqual(self.devir_olaylari(k), [])

    def test_araclar_yapilacaklar_kararlar(self):
        k = self.oturum(mesajlar=())
        araclar = [
            olaylar.arac("a1", "yaz", "index.html yazıldı", "bitti", dosyalar=["index.html"]),
            olaylar.arac("a2", "oku", "README okundu", "bitti"),
            olaylar.arac("a3", "diger", "TodoWrite", "bitti", girdi={"todos": [
                {"content": "Giriş formu", "status": "completed"},
                {"content": "Testleri yaz", "status": "in_progress"},
                {"content": "Stil", "status": "pending"}]}),
        ]
        self.konus(k, "Giriş sayfasını yap", "Form hazır, testler kaldı", araclar)
        self.y.olay_ekle(k, olaylar.bellek_oneri("b1", "eklendi", "karar", "Vite kullanılacak"))
        self.y.model(k, "codex")
        md = self.ana_surucu().onsoz
        self.assertIn("[yaz] index.html yazıldı (index.html)", md)
        self.assertNotIn("README okundu", md)
        self.assertIn("- [ ] Testleri yaz (in_progress)", md)
        self.assertIn("- [ ] Stil (pending)", md)
        self.assertNotIn("Giriş formu", md)
        self.assertIn("## Kararlar\n- Vite kullanılacak", md)

    def test_sirlar_gizlenir(self):
        k = self.oturum(mesajlar=((f"Anahtar {SIR} ile bağlan", "Tamam"),))
        self.y.model(k, "codex")
        d = self.devir_olaylari(k)[0]
        dizin = self.o.kok / "studyo" / "oturumlar" / k / "devir"
        for yol in dizin.iterdir():
            self.assertNotIn(SIR, yol.read_text(encoding="utf-8"))
        self.assertNotIn(SIR, d["onizleme"])
        self.assertNotIn(SIR, self.ana_surucu().onsoz)


class GitTesti(Temel):
    def setUp(self):
        super().setUp()
        if not shutil.which("git"):
            self.skipTest("git yok")
        k = self.o.is_["klasor"]
        g = lambda *a: subprocess.run(["git", "-C", k, *a], check=True, capture_output=True)  # noqa: E731
        g("init", "-q")
        g("config", "user.email", "t@t")
        g("config", "user.name", "t")
        (Path(k) / "a.py").write_text("x = 1\n", encoding="utf-8")
        g("add", "a.py")
        g("commit", "-qm", "ilk")
        (Path(k) / "a.py").write_text("x = 2\ny = 3\n", encoding="utf-8")
        (Path(k) / "yeni.txt").write_text("merhaba\n", encoding="utf-8")

    def test_degisen_dosyalar_ve_diff_stat(self):
        k = self.oturum()
        self.y.model(k, "agy")
        d = self.devir_olaylari(k)[0]
        self.assertEqual(d["dosya_sayisi"], 2)
        md = self.ana_surucu().onsoz
        self.assertIn("`M` a.py", md)
        self.assertIn("`??` yeni.txt", md)
        self.assertIn("a.py | ", md)


class GeriDonusTesti(Temel):
    def test_onceki_modele_donunce_aradaki_isler_aktarilir(self):
        k = self.oturum()
        self.y.model(k, "codex")
        self.konus(k, "Testleri de yaz", "test_giris.py eklendi",
                   [olaylar.arac("c1", "yaz", "test_giris.py yazıldı", "bitti", dosyalar=["test_giris.py"])])
        self.y.model(k, "claude")
        s = self.ana_surucu()
        self.assertEqual(s.model_adi, "claude")
        self.assertIn("Daha önce bu oturumda sen de çalıştın", s.onsoz)
        self.assertIn("## Claude ayrıldıktan sonra yapılanlar", s.onsoz)
        bolum = s.onsoz.split("## Claude ayrıldıktan sonra yapılanlar", 1)[1]
        self.assertIn("test_giris.py yazıldı", bolum)
        self.assertIn("Testleri de yaz", bolum)
        self.assertIn("Codex", bolum)
        ikinci = self.devir_olaylari(k)[-1]
        self.assertTrue(ikinci["geri_donus"])
        liste = self.cagir("devir.liste", oturum=k)
        self.assertEqual([(n["onceki"], n["yeni"]) for n in liste], [("claude", "codex"), ("codex", "claude")])
        js = self.cagir("devir.oku", oturum=k, kimlik=ikinci["kimlik"])["devir"]
        self.assertEqual(js["geri_donus"]["ayrilis_devri"], liste[0]["kimlik"])


class OzetHatasiTesti(Temel):
    ozet_hatasi = True

    def test_model_ozeti_basarisizsa_belirlenimci_devir(self):
        k = self.oturum()
        self.y.model(k, "codex")
        d = self.devir_olaylari(k)[0]
        self.assertEqual(d["ozet_kaynagi"], "belirlenimci")
        self.assertIn("kota", d["ozet_hatasi"])
        s = self.ana_surucu()
        self.assertEqual(s.model_adi, "codex")
        self.assertIn(ek_devir.BASLIK, s.onsoz)
        self.assertNotIn("## Model özeti", s.onsoz)


class ZamanAsimiTesti(Temel):
    ozet_yaniti = None

    def test_zaman_asiminda_belirlenimci_devir(self):
        ek_devir.ZAMAN = 0.2
        k = self.oturum()
        self.y.model(k, "codex")
        d = self.devir_olaylari(k)[0]
        self.assertEqual(d["ozet_kaynagi"], "belirlenimci")
        self.assertIn(ek_devir.BASLIK, self.ana_surucu().onsoz)


class KancaHatasiTesti(Temel):
    def test_kanca_patlarsa_varsayilan_ozet(self):
        k = self.oturum()
        eski = ek_devir.devir_kur
        ek_devir.devir_kur = lambda *a, **kw: 1 / 0
        self.addCleanup(setattr, ek_devir, "devir_kur", eski)
        self.y.model(k, "codex")
        s = self.ana_surucu()
        self.assertEqual(s.model_adi, "codex")
        self.assertIn("--- ÖNCEKİ KONUŞMA ---", s.onsoz)
        gecis = [e for e in self.y.olaylar(k) if e.get("tur") == "model_gecisi"][-1]
        self.assertNotIn("devir", gecis)


class YedekTesti(Temel):
    def test_yedek_gecisinde_de_devir(self):
        k = self.oturum()
        self.y.model(k, "agy", "yedek")
        d = self.devir_olaylari(k)[0]
        self.assertEqual(d["neden"], "yedek")
        self.assertIn("yedek model (kota/hata)", self.ana_surucu().onsoz)


class OlayTesti(unittest.TestCase):
    def test_devir_olayi_dogrulanir(self):
        olaylar.dogrula(olaylar.devir("dv-12345678", "hazir"))
        with self.assertRaises(ValueError):
            olaylar.dogrula({"tur": "devir", "kimlik": "x", "durum": "bilinmez"})


if __name__ == "__main__":
    unittest.main()
