"""Faz 2 / Görev 7: kota ya da hata olunca yedek model önerisi ve onaylı geçiş (ek_yedek)."""
import json
import sys
import threading
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_yedek, olaylar  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from studyo.surucu import SurucuHatasi, hata_siniflandir  # noqa: E402
from tests.studyo_yardimci import SahteSurucu, kur, olay_tetikle  # noqa: E402

ORNEKLER = json.loads((KOK / "tests" / "fixtures" / "hata_ornekleri.json").read_text(encoding="utf-8"))["ornekler"]


def bekle(kosul, sure=5.0):
    son = time.monotonic() + sure
    while time.monotonic() < son:
        v = kosul()
        if v:
            return v
        time.sleep(0.01)
    return kosul()


class YedekTemel(unittest.TestCase):
    def kur(self, izinli=None, **kw):
        self.o = kur(self, **kw)
        if izinli:
            self.o.depo.guncelle(self.o.is_["kimlik"], izinli_modeller=izinli)
        ek_yedek.kaydet(self.o.ctx)
        return self.o

    def ac(self, model="claude", **kw):
        kw.setdefault("mod", "onayli")  # öneri kartı akışı; "tam" mod ayrı testte
        meta = self.o.yonetici.ac(self.o.is_["kimlik"], model, **kw)
        return meta["kimlik"]

    def hata(self, oturum, tur="kota", mesaj="usage limit reached", istek="Faturayı düzelt"):
        if istek is not None:
            self.o.yonetici.gonder(oturum, istek)
        olay_tetikle(self.o, oturum, olaylar.tur_bitti("hata", hata_turu=tur, mesaj=mesaj))

    def oneriler(self, oturum):
        return [e for e in self.o.yonetici.olaylar(oturum) if e.get("tur") == "yedek_oneri"]

    def yeni_oneriler(self, oturum):
        return [e for e in self.oneriler(oturum) if e["durum"] == "bekliyor"]

    def oneri_bekle(self, oturum, adet=1):
        self.assertTrue(bekle(lambda: len(self.yeni_oneriler(oturum)) >= adet), "yedek_oneri üretilmedi")
        return self.yeni_oneriler(oturum)[adet - 1]

    def karar(self, oturum, oneri, karar, **kw):
        return self.o.servis._yontemler["yedek.karar"]({"oturum": oturum, "oneri": oneri, "karar": karar, **kw})

    def ortam(self, **modeller):
        ortam = self.o.ctx.ortam_oku()["modeller"]
        for m, d in modeller.items():
            ortam[m].update(d)


class OneriTesti(YedekTemel):
    def test_kota_hatasinda_oneri(self):
        self.kur()
        oturum = self.ac("claude")
        self.hata(oturum, "kota")
        e = self.oneri_bekle(oturum)
        self.assertEqual(e["model"], "claude")
        self.assertEqual(e["hata_turu"], "kota")
        self.assertEqual(e["yedek"], "codex")
        self.assertEqual(e["adaylar"], ["codex", "agy"])
        self.assertEqual(e["son_istek"], "Faturayı düzelt")
        self.assertEqual(e["durum"], "bekliyor")
        self.assertTrue(e["kimlik"])
        # otomatik geçiş yok: model değişmedi, yeni sürücü açılmadı
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "claude")
        self.assertEqual(len(SahteSurucu.ornekler), 1)

    def test_yedek_secimi_tablosu(self):
        # (izinli, ortam, kota, beklenen yedek, beklenen adaylar)
        gelecek = time.time() + 7200
        gecmis = time.time() - 60
        tablo = [
            ("kurulu degil atlanir", ["claude", "codex", "agy"], {"codex": {"kurulu": False}}, {}, "agy", ["agy"]),
            ("giris yok atlanir", ["claude", "codex", "agy"], {"codex": {"giris": False}}, {}, "agy", ["agy"]),
            ("giris bilinmiyor (None) uygun", ["claude", "codex"], {"codex": {"giris": None}}, {}, "codex", ["codex"]),
            ("kota yuzde 100 ve gelecek atlanir", ["claude", "codex", "agy"], {},
             {"codex": {"bes_saat": {"kullanilan": 100, "sifirlanma": gelecek}, "haftalik": None}}, "agy", ["agy"]),
            ("haftalik dolu atlanir", ["claude", "codex", "agy"], {},
             {"codex": {"bes_saat": None, "haftalik": {"kullanilan": 100.0, "sifirlanma": gelecek}}}, "agy", ["agy"]),
            ("kota dolu ama sifirlanma gecmis uygun", ["claude", "codex", "agy"], {},
             {"codex": {"bes_saat": {"kullanilan": 100, "sifirlanma": gecmis}, "haftalik": None}}, "codex", ["codex", "agy"]),
            ("kota yuzde 99 uygun", ["claude", "codex", "agy"], {},
             {"codex": {"bes_saat": {"kullanilan": 99, "sifirlanma": gelecek}, "haftalik": None}}, "codex", ["codex", "agy"]),
            ("agy kotasi bilinmiyor uygun", ["claude", "agy"], {}, {}, "agy", ["agy"]),
            ("izinli sirasi korunur", ["claude", "agy", "codex"], {}, {}, "agy", ["agy", "codex"]),
            ("izinli olmayan onerilmez", ["claude", "codex"], {}, {}, "codex", ["codex"]),
        ]
        for ad, izinli, ortam, kota, yedek, adaylar in tablo:
            with self.subTest(ad):
                self.kur(izinli=izinli)
                self.ortam(**ortam)
                for m, k in kota.items():
                    self.o.ctx.kota._durum[m] = {**k, "zaman": "x"}
                oturum = self.ac("claude")
                self.hata(oturum, "diger", "bir şey oldu")
                e = self.oneri_bekle(oturum)
                self.assertEqual((e["yedek"], e["adaylar"]), (yedek, adaylar))

    def test_kota_dolunca_opencode_kimi_ilk_yedek(self):
        self.kur(izinli=["claude", "codex", "agy", "opencode"])
        self.o.ctx.ortam_oku()["modeller"]["opencode"] = {"kurulu": True, "surum": "1.19.6", "giris": True}
        oturum = self.ac("claude")
        self.hata(oturum, "kota")
        e = self.oneri_bekle(oturum)
        self.assertEqual((e["yedek"], e["adaylar"]), ("opencode", ["opencode", "codex", "agy"]))
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "tamam"})
        meta = self.o.yonetici.meta(oturum)
        self.assertEqual((meta["model"], meta["alt_model"]), ("opencode", "opencode-go/kimi-k3.1-pro"))
        self.assertEqual(SahteSurucu.ornekler[-1].model, "opencode-go/kimi-k3.1-pro")

    def test_kota_disi_hatada_izinli_sirasi(self):
        self.kur(izinli=["claude", "codex", "opencode"])
        self.o.ctx.ortam_oku()["modeller"]["opencode"] = {"kurulu": True, "surum": "1.19.6", "giris": True}
        oturum = self.ac("claude")
        self.hata(oturum, "diger", "bir şey oldu")
        self.assertEqual(self.oneri_bekle(oturum)["adaylar"], ["codex", "opencode"])

    def test_yedek_yok(self):
        # Review Focus 4: tek izinli model
        self.kur(izinli=["claude"])
        oturum = self.ac("claude")
        self.hata(oturum, "kota")
        e = self.oneri_bekle(oturum)
        self.assertIsNone(e["yedek"])
        self.assertEqual(e["adaylar"], [])
        # hepsinin kotası dolu / kurulu değil
        self.kur()
        self.ortam(codex={"kurulu": False}, agy={"giris": False})
        oturum = self.ac("claude")
        self.hata(oturum, "kota")
        e = self.oneri_bekle(oturum)
        self.assertIsNone(e["yedek"])
        self.assertEqual(e["adaylar"], [])
        # yedek yokken karar kabul edilemez, geçiş olmaz
        with self.assertRaises(HataYanit) as c:
            self.karar(oturum, e["kimlik"], "kabul")
        self.assertEqual(c.exception.kod, "yedek_yok")
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "claude")
        self.assertEqual(len(SahteSurucu.ornekler), 1)

    def test_durduruldu_ve_alt_ajan_atlanir(self):
        self.kur()
        ana = self.ac("claude")
        alt = self.ac("codex", ust=ana)
        self.o.yonetici.gonder(ana, "x")
        olay_tetikle(self.o, ana, olaylar.tur_bitti("durduruldu"))
        olay_tetikle(self.o, ana, olaylar.tur_bitti("tamam"))
        self.o.yonetici.gonder(alt, "y")
        olay_tetikle(self.o, alt, olaylar.tur_bitti("hata", hata_turu="kota", mesaj="429"))
        # alt oturumda hata: ana oturumun işi; durduruldu/tamam da öneri üretmez
        time.sleep(0.3)
        self.assertEqual(self.oneriler(ana), [])
        self.assertEqual(self.oneriler(alt), [])
        self.hata(ana, "diger", "x")
        self.oneri_bekle(ana)
        self.assertEqual(self.oneriler(alt), [])
        self.assertEqual(len(self.oneriler(ana)), 1)

    def test_diger_hata_de_oneri(self):
        for ornek in ORNEKLER:
            if ornek["kaynak"] != "canli":
                continue
            with self.subTest(ornek["model"]):
                self.kur()
                oturum = self.ac(ornek["model"])
                self.hata(oturum, hata_siniflandir(ornek["metin"]), ornek["metin"])
                e = self.oneri_bekle(oturum)
                self.assertEqual(e["hata_turu"], "diger")
                self.assertNotIn(ornek["model"], e["adaylar"])
                self.assertTrue(e["yedek"])

    def test_hata_turu_yoksa_siniflandirilir(self):
        self.kur()
        oturum = self.ac("claude")
        self.o.yonetici.gonder(oturum, "x")
        olay_tetikle(self.o, oturum, olaylar.tur_bitti("hata", mesaj="429 Too Many Requests: rate limit"))
        e = self.oneri_bekle(oturum)
        self.assertEqual(e["hata_turu"], "kota")

    def test_dolu_isaretlenir(self):
        self.kur()
        oturum = self.ac("claude")
        self.hata(oturum, "kota")
        e1 = self.oneri_bekle(oturum, 1)
        self.assertEqual(e1["adaylar"], ["codex", "agy"])
        self.karar(oturum, e1["kimlik"], "bekle")
        # codex'e geç, orada da kota biter: claude hâlâ dolu sayılır, codex'in kendisi zaten dışarıda
        self.karar(oturum, e1["kimlik"], "bekle")  # ikinci çağrı sorun çıkarmaz
        self.o.yonetici.model(oturum, "codex")
        self.hata(oturum, "kota", istek="devam")
        e2 = self.oneri_bekle(oturum, 2)
        self.assertEqual(e2["model"], "codex")
        self.assertEqual(e2["adaylar"], ["agy"])
        self.assertEqual(e2["yedek"], "agy")

    def test_dolu_isareti_sifirlanmayla_biter(self):
        self.kur()
        oturum = self.ac("claude")
        sifirla = time.time() + 5000
        self.o.ctx.kota._durum["claude"] = {"bes_saat": {"kullanilan": 100, "sifirlanma": sifirla}, "haftalik": None, "zaman": "x"}
        self.hata(oturum, "kota")
        e = self.oneri_bekle(oturum)
        self.assertEqual(e["sifirlanma"], sifirla)
        self.assertIn("claude", ek_yedek.dolu_modeller(self.o.ctx))
        self.o.ctx.kota._durum["claude"]["bes_saat"]["sifirlanma"] = time.time() - 1
        self.assertIsNone(ek_yedek.dolu_modeller(self.o.ctx).get("claude"))

    def test_kota_bilinmiyorsa_bir_saat_dolu(self):
        self.kur()
        oturum = self.ac("claude")
        t0 = time.time()
        self.hata(oturum, "kota")
        e = self.oneri_bekle(oturum)
        self.assertIsNone(e["sifirlanma"])
        bitis = ek_yedek.dolu_modeller(self.o.ctx)["claude"]
        self.assertGreater(bitis, t0 + 3500)
        self.assertLess(bitis, t0 + 3700)

    def test_oturum_olayi_gizle_ile_yazilir(self):
        self.kur()
        oturum = self.ac("claude")
        self.hata(oturum, "diger", "x", istek="anahtar sk-ant-api03-GIZLI-ABCDEFGHIJKLMNOP kullan")
        e = self.oneri_bekle(oturum)
        self.assertNotIn("GIZLI-ABCDEFGHIJKLMNOP", json.dumps(e))


class KararTesti(YedekTemel):
    def hazir(self, **kw):
        self.kur(**kw)
        oturum = self.ac("claude")
        self.hata(oturum, "kota")
        return oturum, self.oneri_bekle(oturum)

    def test_tam_yetkide_sormadan_gecer(self):
        self.kur()
        oturum = self.ac("claude", mod="tam")
        self.hata(oturum, "kota")
        self.assertTrue(bekle(lambda: self.o.yonetici.meta(oturum)["model"] == "codex"), "yedeğe geçilmedi")
        self.assertTrue(bekle(lambda: SahteSurucu.ornekler[-1].gonderilen == ["Faturayı düzelt"]))
        self.assertEqual([e["durum"] for e in self.oneriler(oturum)], ["bekliyor", "kabul"])

    def test_kabul_bir_kez_gonderir(self):
        oturum, e = self.hazir()
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "tamam"})
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "zaten_cevaplandi"})
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "zaten_cevaplandi"})
        yeni = SahteSurucu.ornekler[-1]
        self.assertEqual(len(SahteSurucu.ornekler), 2)
        self.assertEqual(yeni.gonderilen, ["Faturayı düzelt"])           # son istek tam bir kez
        self.assertEqual(SahteSurucu.ornekler[0].gonderilen, ["Faturayı düzelt"])  # eski modele yalnız asıl istek
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "codex")
        gunluk = self.o.yonetici.olaylar(oturum)
        gecisler = [x for x in gunluk if x.get("tur") == "model_gecisi"]
        self.assertEqual([(g["onceki"], g["yeni"], g["neden"]) for g in gecisler], [("claude", "codex", "yedek")])
        cevap = self.oneriler(oturum)[-1]
        self.assertEqual((cevap["kimlik"], cevap["durum"], cevap["yedek"]), (e["kimlik"], "kabul", "codex"))
        # günlük sırası: geçiş, cevap, yeniden gönderilen istek
        sira = [x["tur"] for x in gunluk if x["tur"] in ("model_gecisi", "yedek_oneri", "kullanici")]
        self.assertEqual(sira, ["kullanici", "yedek_oneri", "model_gecisi", "yedek_oneri", "kullanici"])

    def test_cift_tik_eszamanli(self):
        oturum, e = self.hazir()
        sonuclar = []
        bariyer = threading.Barrier(4)

        def tikla():
            bariyer.wait()
            sonuclar.append(self.karar(oturum, e["kimlik"], "kabul")["durum"])
        ts = [threading.Thread(target=tikla) for _ in range(4)]
        [t.start() for t in ts]
        [t.join(10) for t in ts]
        self.assertEqual(sorted(sonuclar), ["tamam", "zaten_cevaplandi", "zaten_cevaplandi", "zaten_cevaplandi"])
        self.assertEqual(SahteSurucu.ornekler[-1].gonderilen, ["Faturayı düzelt"])
        self.assertEqual(len(SahteSurucu.ornekler), 2)

    def test_bekle_gecmez(self):
        oturum, e = self.hazir()
        self.assertEqual(self.karar(oturum, e["kimlik"], "bekle"), {"durum": "tamam"})
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "claude")
        self.assertEqual(len(SahteSurucu.ornekler), 1)
        self.assertEqual(self.oneriler(oturum)[-1]["durum"], "bekle")
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "zaten_cevaplandi"})
        self.assertEqual(len(SahteSurucu.ornekler), 1)
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "claude")

    def test_baska_adaydan_olmali(self):
        oturum, e = self.hazir()
        for kotu in ("claude", "yok", None, "gpt"):
            with self.subTest(kotu):
                with self.assertRaises(HataYanit) as c:
                    self.karar(oturum, e["kimlik"], "baska", model=kotu)
                self.assertEqual(c.exception.kod, "gecersiz_model")
        self.assertEqual(len(SahteSurucu.ornekler), 1)
        # hatalı denemeler oneriyi tüketmedi
        self.assertEqual(self.karar(oturum, e["kimlik"], "baska", model="agy"), {"durum": "tamam"})
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "agy")
        self.assertEqual(SahteSurucu.ornekler[-1].gonderilen, ["Faturayı düzelt"])

    def test_adaylar_disina_kabul_ile_gecilmez(self):
        oturum, e = self.hazir(izinli=["claude", "codex"])
        with self.assertRaises(HataYanit):
            self.karar(oturum, e["kimlik"], "baska", model="agy")  # izinli değil

    def test_gecersiz_istekler(self):
        oturum, e = self.hazir()
        with self.assertRaises(HataYanit) as c:
            self.karar(oturum, e["kimlik"], "belki")
        self.assertEqual(c.exception.kod, "gecersiz_karar")
        with self.assertRaises(HataYanit) as c:
            self.karar(oturum, "y-yok", "kabul")
        self.assertEqual(c.exception.kod, "oneri_yok")
        with self.assertRaises(HataYanit) as c:
            self.o.servis._yontemler["yedek.karar"]({"oturum": oturum, "karar": "kabul"})
        self.assertEqual(c.exception.kod, "eksik_param")
        # başka oturumun önerisi bu oturum adına çözülemez
        diger = self.ac("agy")
        with self.assertRaises(HataYanit) as c:
            self.karar(diger, e["kimlik"], "kabul")
        self.assertEqual(c.exception.kod, "oneri_yok")

    def test_bayat_oneri_gecmez(self):
        oturum, e = self.hazir()
        self.o.yonetici.model(oturum, "agy")  # kullanıcı kendisi başka modele geçti
        n = len(SahteSurucu.ornekler)
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "zaten_cevaplandi"})
        self.assertEqual(len(SahteSurucu.ornekler), n)
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "agy")

    def test_servis_yeniden_basladiktan_sonra_karar(self):
        # durum yalnız günlükte: yeni bir ek örneği aynı oneriyi çözer
        oturum, e = self.hazir()
        o = self.o
        # aynı kök ve yönetici ile ikinci kez kaydet: yeni durum nesnesi
        from studyo.eklentiler import EkBaglam
        from studyo.protokol import Servis
        servis2 = Servis(lambda s: None)
        ctx2 = EkBaglam(servis=servis2, yonetici=o.yonetici, depo=o.depo, kok=o.kok, kota=o.ctx.kota,
                        yayinla=o.yonetici.yayinla, ortam_oku=o.ctx.ortam_oku)
        ek_yedek.kaydet(ctx2)
        self.assertEqual(servis2._yontemler["yedek.karar"]({"oturum": oturum, "oneri": e["kimlik"], "karar": "kabul"}),
                         {"durum": "tamam"})
        self.assertEqual(o.yonetici.meta(oturum)["model"], "codex")

    def test_kapali_oturumda_kabul_yeniden_acar(self):
        oturum, e = self.hazir()
        self.o.yonetici.kapat(oturum)
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "tamam"})
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "codex")
        self.assertEqual(SahteSurucu.ornekler[-1].gonderilen, ["Faturayı düzelt"])

    def test_cli_baslamazsa_oneri_ve_kabul_yeni_modelle_acar(self):
        # Canlı uçtan uca bulgusu: CLI hiç başlamıyor (PATH'te yok / bozuk) -> hata sürücü olayı değil, açılışta
        # kaydedilir. Dinleyiciler yine görmeli (yedek kartı), kabul eski modeli açmayı denemeden yeni modelle açmalı.
        from tests.studyo_yardimci import fabrika as asil_fabrika

        def fabrika(model, **kw):
            if model == "agy":
                s = asil_fabrika(model, **kw)
                s.baslat = lambda: (_ for _ in ()).throw(SurucuHatasi("diger", "agy başlatılamadı"))
                return s
            return asil_fabrika(model, **kw)

        self.kur(fabrika=fabrika)
        oturum = self.ac("agy")
        e = self.oneri_bekle(oturum)
        self.assertEqual((e["model"], e["yedek"], e["son_istek"]), ("agy", "claude", ""))
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "tamam"})
        y = self.o.yonetici
        self.assertEqual(y.meta(oturum)["model"], "claude")
        self.assertIn(oturum, y._acik)
        self.assertEqual(SahteSurucu.ornekler[-1].model_adi, "claude")
        self.assertTrue([g for g in y.olaylar(oturum) if g.get("tur") == "model_gecisi" and g["yeni"] == "claude"])
        y.gonder(oturum, "Yalnız OK yaz.")
        self.assertEqual(SahteSurucu.ornekler[-1].gonderilen, ["Yalnız OK yaz."])
        time.sleep(0.2)  # kabul sırasındaki eski model açma denemesi ikinci bir öneri kartı üretmez
        self.assertEqual({g["kimlik"] for g in self.oneriler(oturum)}, {e["kimlik"]})

    def test_yeni_model_acilamazsa_istek_gitmez(self):
        oturum, e = self.hazir()
        SahteSurucu.baslat_hatasi = SurucuHatasi("giris", "Giriş yapılmamış")
        try:
            sonuc = self.karar(oturum, e["kimlik"], "kabul")
        finally:
            SahteSurucu.baslat_hatasi = None
        self.assertEqual(sonuc, {"durum": "tamam", "gonderildi": False})
        time.sleep(0.2)  # yeni modelin başlatma hatası ikinci bir öneri kartı doğurmaz (yanıt zaten söylüyor)
        self.assertEqual({g["kimlik"] for g in self.oneriler(oturum)}, {e["kimlik"]})
        self.assertEqual(self.oneriler(oturum)[-1]["durum"], "kabul")
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "zaten_cevaplandi"})

    def test_beklenmedik_hata_oneriyi_tuketmez(self):
        oturum, e = self.hazir()
        yonetici = self.o.yonetici
        gercek = yonetici.model

        def bozuk(*a, **k):
            raise RuntimeError("patladı")
        yonetici.model = bozuk
        with self.assertRaises(HataYanit):
            self.karar(oturum, e["kimlik"], "baska", model="kotu")
        with self.assertRaises(RuntimeError):
            self.karar(oturum, e["kimlik"], "kabul")
        yonetici.model = gercek
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "tamam"})
        self.assertEqual(SahteSurucu.ornekler[-1].gonderilen, ["Faturayı düzelt"])

    def test_son_istek_yoksa_yalniz_gecer(self):
        self.kur()
        oturum = self.ac("claude")
        self.hata(oturum, "kota", istek=None)
        e = self.oneri_bekle(oturum)
        self.assertEqual(e["son_istek"], "")
        self.assertEqual(self.karar(oturum, e["kimlik"], "kabul"), {"durum": "tamam"})
        self.assertEqual(self.o.yonetici.meta(oturum)["model"], "codex")
        self.assertEqual(SahteSurucu.ornekler[-1].gonderilen, [])

    def test_son_istek_en_son_kullanici_metnidir(self):
        self.kur()
        oturum = self.ac("claude")
        self.o.yonetici.gonder(oturum, "ilk")
        olay_tetikle(self.o, oturum, olaylar.tur_bitti("tamam"))
        self.hata(oturum, "kota", istek="ikinci")
        e = self.oneri_bekle(oturum)
        self.assertEqual(e["son_istek"], "ikinci")


class SiniflandirmaTesti(unittest.TestCase):
    def test_fixture_siniflandirma_sabit(self):
        self.assertGreaterEqual(len(ORNEKLER), 10)
        for o in ORNEKLER:
            with self.subTest(o["metin"][:50]):
                self.assertEqual(hata_siniflandir(o["metin"]), o["beklenen_tur"])
                self.assertIn(o["model"], ("claude", "codex", "agy"))
                self.assertIn(o["kaynak"], ("canli", "belgelenmis"))
        self.assertEqual({o["model"] for o in ORNEKLER if o["kaynak"] == "canli"}, {"claude", "codex", "agy"})

    def test_fixture_sir_icermez(self):
        ham = (KOK / "tests" / "fixtures" / "hata_ornekleri.json").read_text(encoding="utf-8")
        for yasak in ("/home/", "/root/", "sk-ant", "Bearer "):
            self.assertNotIn(yasak, ham)


if __name__ == "__main__":
    unittest.main()
