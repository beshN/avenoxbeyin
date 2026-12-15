"""Task 6: oturumu özetle ve yeni sohbet aç (ek_ozet)."""
import json
import sys
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_ozet, olaylar  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from tests.studyo_yardimci import SahteSurucu, fabrika, kur, olay_tetikle  # noqa: E402
from tests.test_studyo_isler import SAHTE_BEYIN  # noqa: E402

UZUN_OZET = "Yapılanlar: giriş sayfası yazıldı. Açık kalanlar: testler. Kararlar: Vite seçildi."


class Temel(unittest.TestCase):
    ozet_yaniti = UZUN_OZET

    def setUp(self):
        self.istemler = []

        def f(model, **kw):
            s = fabrika(model, **kw)
            if kw.get("mod") == "plan":          # geçici özet turu
                def gonder(metin, s=s):
                    self.istemler.append(metin)
                    if self.ozet_yaniti is not None:
                        s.olay(olaylar.metin(self.ozet_yaniti))
                    s.olay(olaylar.tur_bitti("tamam"))
                s.gonder = gonder
            return s
        self.o = kur(self, fabrika=f)
        ek_ozet.kaydet(self.o.ctx)
        self.y = self.o.yonetici

    def oturum(self, mesajlar=(("Giriş sayfasını yaz", "Yazdım: index.html"),)):
        m = self.y.ac(self.o.is_["kimlik"], "claude", "onayli")
        for kullanici, yanit in mesajlar:
            self.y.gonder(m["kimlik"], kullanici)
            olay_tetikle(self.o, m["kimlik"], olaylar.metin(yanit))
            olay_tetikle(self.o, m["kimlik"], olaylar.tur_bitti("tamam"))
        return m["kimlik"]

    def cagir(self, ad, **p):
        return self.o.servis._yontemler[ad](p)

    def ozet_olaylari(self, oturum=None):
        return [v["olay"] for a, v in self.o.yayinlar if a == "oturum.olay"
                and v["olay"]["tur"] == "ozet" and (oturum is None or v["oturum"] == oturum)]


class OzetleTesti(Temel):
    def test_ozetle_plan_modunda_gecici_tur(self):
        kimlik = self.oturum()
        oturum_sayisi = len(list((self.o.kok / "studyo" / "oturumlar").iterdir()))
        olay_sayisi = len(self.y.olaylar(kimlik))
        sonuc = self.cagir("oturum.ozetle", oturum=kimlik)
        self.assertEqual(sonuc, {"ozet": UZUN_OZET})
        self.assertEqual(SahteSurucu.ornekler[-1].mod, "plan")
        self.assertIn("Giriş sayfasını yaz", self.istemler[0])
        self.assertIn("Yazdım: index.html", self.istemler[0])
        self.assertIn("Yapılanlar", self.istemler[0])
        self.assertEqual(len(list((self.o.kok / "studyo" / "oturumlar").iterdir())), oturum_sayisi)
        self.assertEqual(len(self.y.olaylar(kimlik)), olay_sayisi)   # günlüğe yazılmaz
        self.assertEqual([e["durum"] for e in self.ozet_olaylari(kimlik)], ["hazirlaniyor", "hazir"])
        self.assertEqual(self.ozet_olaylari(kimlik)[-1]["ozet"], UZUN_OZET)

    def test_istem_son_40_mesaj_ve_tavan(self):
        kimlik = self.oturum([(f"soru {i}", f"cevap {i} " + "x" * 800) for i in range(60)])
        self.cagir("oturum.ozetle", oturum=kimlik)
        istem = self.istemler[0]
        self.assertIn("cevap 59", istem)
        self.assertNotIn("soru 0\n", istem)
        self.assertLessEqual(len(istem), ek_ozet.EN_COK_KARAKTER + 1500)

    def test_bos_ozet_reddedilir(self):
        for yanit in ("kısa", None, "   "):
            Temel.ozet_yaniti = yanit
            self.addCleanup(setattr, Temel, "ozet_yaniti", UZUN_OZET)
            kimlik = self.oturum()
            with self.assertRaises(HataYanit) as c:
                self.cagir("oturum.ozetle", oturum=kimlik)
            self.assertEqual(c.exception.kod, "ozet_bos")
            self.assertEqual(self.ozet_olaylari(kimlik)[-1]["durum"], "hata")

    def test_mesaj_yoksa_ozet_bos(self):
        m = self.y.ac(self.o.is_["kimlik"], "claude", "onayli")
        with self.assertRaises(HataYanit) as c:
            self.cagir("oturum.ozetle", oturum=m["kimlik"])
        self.assertEqual(c.exception.kod, "ozet_bos")

    def test_zaman_asimi_ana_oturumu_bozmaz(self):
        Temel.ozet_yaniti = UZUN_OZET
        kimlik = self.oturum()
        eski = ek_ozet.ZAMAN
        ek_ozet.ZAMAN = 0.2
        self.addCleanup(setattr, ek_ozet, "ZAMAN", eski)
        # geçici sürücü yanıt vermesin
        fab = self.y.fabrika

        def sessiz(model, **kw):
            s = fab(model, **kw)
            if kw.get("mod") == "plan":
                s.gonder = lambda metin: None
            return s
        self.y.fabrika = sessiz
        with self.assertRaises(HataYanit) as c:
            self.cagir("oturum.ozetle", oturum=kimlik)
        self.assertEqual(c.exception.kod, "zaman_asimi")
        self.assertEqual(self.ozet_olaylari(kimlik)[-1]["durum"], "hata")
        self.assertEqual(self.y.gonder(kimlik, "devam")["durum"], "gonderildi")
        self.assertEqual(SahteSurucu.ornekler[0].gonderilen[-1], "devam")

    def test_tur_suruyor(self):
        m = self.y.ac(self.o.is_["kimlik"], "claude", "onayli")
        self.y.gonder(m["kimlik"], "başla")      # tur bitmedi: durum calisiyor
        with self.assertRaises(HataYanit) as c:
            self.cagir("oturum.ozetle", oturum=m["kimlik"])
        self.assertEqual(c.exception.kod, "tur_suruyor")
        self.assertEqual(self.istemler, [])

    def test_sir_ozetten_suzulur(self):
        Temel.ozet_yaniti = "Yapılanlar: anahtar sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789 kullanıldı."
        self.addCleanup(setattr, Temel, "ozet_yaniti", UZUN_OZET)
        kimlik = self.oturum()
        sonuc = self.cagir("oturum.ozetle", oturum=kimlik)
        self.assertNotIn("sk-ant-api03-abcdefghijkl", sonuc["ozet"])

    def test_ozetle_arka_plan_kayitli(self):
        """Review Focus 1: yavaş yöntemler arka planda; onay.ver / oturum.durdur özet sürerken yanıtlanır."""
        for ad in ("oturum.ozetle", "oturum.ozet_kabul"):
            self.assertIn(ad, self.o.servis._arka_plan)
        kimlik = self.oturum()
        fab = self.y.fabrika

        def yavas(model, **kw):
            s = fab(model, **kw)
            if kw.get("mod") == "plan":
                def gonder(metin):
                    time.sleep(0.6)
                    s.olay(olaylar.metin(UZUN_OZET))
                    s.olay(olaylar.tur_bitti("tamam"))
                s.gonder = gonder
            return s
        self.y.fabrika = yavas
        satirlar = self.o.cikti
        t0 = time.monotonic()
        self.o.servis.isle(json.dumps({"id": 1, "yontem": "oturum.ozetle", "params": {"oturum": kimlik}}))
        self.o.servis.isle(json.dumps({"id": 2, "yontem": "oturum.durdur", "params": {"oturum": kimlik}}))
        self.assertLess(time.monotonic() - t0, 0.5)
        self.assertEqual([json.loads(x)["id"] for x in satirlar], [2])
        self.o.servis.bekle(5)
        self.assertEqual([json.loads(x)["id"] for x in satirlar], [2, 1])
        self.assertEqual(json.loads(satirlar[-1])["sonuc"], {"ozet": UZUN_OZET})


class KabulTesti(Temel):
    def kabul(self, kimlik, ozet="Düzenlenmiş özet: login ekranı bitti.", **p):
        return self.cagir("oturum.ozet_kabul", oturum=kimlik, ozet=ozet, **p)

    def test_ozet_kabul(self):
        kimlik = self.oturum()
        sonuc = self.kabul(kimlik)
        yeni = sonuc["oturum"]
        self.assertNotEqual(yeni["kimlik"], kimlik)
        self.assertEqual(yeni["is"], self.o.is_["kimlik"])
        self.assertEqual(yeni["ozet_kaynak"], kimlik)
        self.assertTrue(yeni["baslik"].startswith("Devam: "))
        self.assertIn("Giriş sayfasını yaz", yeni["baslik"])
        self.assertEqual(self.y.meta(yeni["kimlik"])["ozet_kaynak"], kimlik)
        self.assertNotIn(yeni["kimlik"], [m["kimlik"] for m in self.y.alt_oturumlar(kimlik)])
        # sürücü önsözünde düzenlenmiş özet
        self.assertIn("--- ÖNCEKİ SOHBET ÖZETİ ---", SahteSurucu.ornekler[-1].onsoz)
        self.assertIn("Düzenlenmiş özet: login ekranı bitti.", SahteSurucu.ornekler[-1].onsoz)
        # eski günlükte kaydedildi
        e = [x for x in self.y.olaylar(kimlik) if x["tur"] == "ozet"]
        self.assertEqual([(x["durum"], x["yeni_oturum"]) for x in e], [("kaydedildi", yeni["kimlik"])])
        # yeni oturum eski listede ayrı oturum olarak görünür
        self.assertIn(yeni["kimlik"], [m["kimlik"] for m in self.y.liste(self.o.is_["kimlik"])])

    def test_bos_ozet_kabul_edilmez(self):
        kimlik = self.oturum()
        with self.assertRaises(HataYanit) as c:
            self.kabul(kimlik, ozet="   ")
        self.assertEqual(c.exception.kod, "ozet_bos")

    def test_model_secilebilir(self):
        kimlik = self.oturum()
        sonuc = self.kabul(kimlik, model="codex")
        self.assertEqual(sonuc["oturum"]["model"], "codex")

    def test_oturum_karti_yerel(self):
        kimlik = self.oturum()
        sonuc = self.kabul(kimlik)
        yol = Path(self.o.is_["klasor"]) / ".isci" / "bellek" / f"oturum-{sonuc['oturum']['kimlik']}.md"
        self.assertEqual(sonuc["kart"]["yer"], "yerel")
        self.assertTrue(yol.exists())
        metin = yol.read_text(encoding="utf-8")
        self.assertIn("Düzenlenmiş özet", metin)
        self.assertIn(kimlik, metin)
        self.assertNotIn("uyari", sonuc)

    def sahte_kasa(self, **ayar):
        kasa = self.o.kok / "kasa"
        kasa.mkdir()
        (kasa / "beyin.py").write_text(SAHTE_BEYIN, encoding="utf-8")
        (kasa / ".beyin-version").write_text("3\n", encoding="utf-8")
        (kasa / "sahte.json").write_text(json.dumps(ayar), encoding="utf-8")
        self.o.depo.guncelle(self.o.is_["kimlik"], beyin={"kasa": str(kasa), "proje": "Kanal"})
        return kasa

    def cagrilar(self, kasa):
        yol = kasa / "cagrilar.jsonl"
        return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines() if s] if yol.exists() else []

    def test_oturum_karti_beyin(self):
        kasa = self.sahte_kasa()
        kimlik = self.oturum()
        sonuc = self.kabul(kimlik)
        self.assertEqual(sonuc["kart"]["yer"], "beyin")
        self.assertNotIn("uyari", sonuc)
        cagri = [c for c in self.cagrilar(kasa) if c["args"][0] == "note-create"]
        self.assertEqual(len(cagri), 1)
        istek = json.loads(cagri[0]["girdi"])
        yeni = sonuc["oturum"]["kimlik"]
        self.assertRegex(istek["source"], rf"^projects/Kanal/Oturumlar/\d{{4}}-\d{{2}}-\d{{2}}-{yeni}\.md$")
        self.assertIn("Düzenlenmiş özet", istek["text"])
        self.assertFalse((Path(self.o.is_["klasor"]) / ".isci" / "bellek").exists())

    def test_kart_hatasi_yeni_sohbeti_engellemez(self):
        self.sahte_kasa(basarisiz=["note-create"])
        kimlik = self.oturum()
        sonuc = self.kabul(kimlik)
        self.assertIn("oturum", sonuc)
        self.assertIn("uyari", sonuc)
        self.assertEqual(sonuc["kart"]["yer"], "yerel")         # yerel kayda düştü
        self.assertTrue(any(x["durum"] == "kaydedildi" for x in self.y.olaylar(kimlik) if x["tur"] == "ozet"))

    def test_kart_yazilamazsa_uyari(self):
        kimlik = self.oturum()
        klasor = Path(self.o.is_["klasor"])
        (klasor / ".isci").write_text("dosya", encoding="utf-8")      # .isci bir dosya: klasör açılamaz
        sonuc = self.kabul(kimlik)
        self.assertIn("oturum", sonuc)
        self.assertIn("uyari", sonuc)
        self.assertNotIn("kart", sonuc)


class YuklemeTesti(unittest.TestCase):
    def test_eklenti_yukleyiciden_yuklenir(self):
        from studyo import eklentiler
        o = kur(self)
        yuklenen = eklentiler.yukle(o.ctx, "studyo")
        self.assertIn("ek_ozet", yuklenen)
        self.assertIn("oturum.ozetle", o.servis._yontemler)
        self.assertIn("oturum.ozet_kabul", o.servis._yontemler)


if __name__ == "__main__":
    unittest.main()
