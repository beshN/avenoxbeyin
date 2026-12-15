"""Stüdyo oturum yöneticisi: günlük, kuyruk, onay kapısı, hata, yarıda/devam, model değişimi, sır süzgeci."""
import json
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import olaylar  # noqa: E402
from studyo.isler import IsDeposu  # noqa: E402
from studyo.oturum import OturumYoneticisi  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from studyo.surucu import Surucu, SurucuHatasi  # noqa: E402


class SahteSurucu(Surucu):
    ornekler = []
    baslat_hatasi = None

    def __init__(self, **kw):
        super().__init__(**kw)
        self.gonderilen, self.cevaplar, self.modlar = [], [], []
        self.durduruldu = self.kapatildi = False
        SahteSurucu.ornekler.append(self)

    def baslat(self):
        if SahteSurucu.baslat_hatasi:
            raise SahteSurucu.baslat_hatasi

    def gonder(self, metin):
        self.gonderilen.append(metin)

    def onay_cevapla(self, kimlik, karar):
        self.cevaplar.append((kimlik, karar))

    def durdur(self):
        self.durduruldu = True

    def mod_degistir(self, mod):
        self.modlar.append(mod)
        self.mod = mod

    def kapat(self):
        self.kapatildi = True


def fabrika(model, **kw):
    s = SahteSurucu(**kw)
    s.model_adi = model
    return s


class OturumTesti(unittest.TestCase):
    def setUp(self):
        self.kok = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.klasor = self.kok / "Proje Ali"
        self.klasor.mkdir()
        self.depo = IsDeposu(self.kok)
        self.is_ = self.depo.olustur(ad="Deneme", tur="uretim", klasor=str(self.kok / "uretim"),
                                     test_komutu="npm test", izinli_komutlar=["make"])
        SahteSurucu.ornekler = []
        SahteSurucu.baslat_hatasi = None
        self.yayinlar = []
        self.y = self.yeni_yonetici()

    def yeni_yonetici(self):
        return OturumYoneticisi(self.kok, self.depo, lambda ad, veri: self.yayinlar.append((ad, veri)),
                                surucu_fabrikasi=fabrika)

    def surucu(self):
        return SahteSurucu.ornekler[-1]

    def olay_gonder(self, olay, s=None):
        (s or self.surucu()).olay(olay)

    def gunluk(self, oturum):
        yol = self.kok / "studyo" / "oturumlar" / oturum / "olaylar.jsonl"
        return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines()]

    def meta(self, oturum):
        return json.loads((self.kok / "studyo" / "oturumlar" / oturum / "meta.json").read_text(encoding="utf-8"))

    def kullaniciya(self):
        return [v["olay"] for a, v in self.yayinlar if a == "oturum.olay" and v["olay"].get("tur") == "onay_iste"]

    def ac(self, mod="onayli"):
        return self.y.ac(self.is_["kimlik"], "claude", mod)["kimlik"]

    def test_ac_gonder_olaylar_gunluk(self):
        o = self.ac()
        self.assertEqual(self.y.gonder(o, "Merhaba 😀 İş"), {"durum": "gonderildi"})
        self.assertEqual(self.surucu().gonderilen, ["Merhaba 😀 İş"])
        self.assertEqual(self.y.olaylar(o)[0]["tur"], "kullanici")
        self.assertEqual(self.y.olaylar(o)[0]["metin"], "Merhaba 😀 İş")
        self.assertIn("zaman", self.y.olaylar(o)[0])
        self.assertTrue(any(a == "oturum.olay" and v["olay"] == {"tur": "kullanici", "metin": "Merhaba 😀 İş"}
                            for a, v in self.yayinlar))
        self.olay_gonder(olaylar.metin_parca("Mer"))
        self.olay_gonder(olaylar.metin("Merhaba!"))
        self.olay_gonder(olaylar.model_oturumu("m-1"))
        self.olay_gonder(olaylar.tur_bitti("tamam"))
        turler = [e["tur"] for e in self.gunluk(o)]
        self.assertNotIn("metin_parca", turler)
        self.assertIn("metin", turler)
        self.assertTrue(all("zaman" in e for e in self.gunluk(o)))
        self.assertEqual([e["tur"] for e in self.y.olaylar(o)], turler)
        self.assertTrue(any(a == "oturum.olay" and v["olay"]["tur"] == "metin_parca" for a, v in self.yayinlar))
        m = self.meta(o)
        self.assertEqual((m["durum"], m["model_oturumu"], m["model"], m["mod"]), ("bitti", "m-1", "claude", "onayli"))
        self.assertEqual(self.y.liste(self.is_["kimlik"])[0]["kimlik"], o)

    def test_kuota_yayini(self):
        self.ac()
        self.olay_gonder(olaylar.kota("claude", bes_saat={"yuzde": 5}))
        self.assertTrue(any(a == "kota.guncellendi" for a, _ in self.yayinlar))

    def test_kuyruk(self):
        o = self.ac()
        self.y.gonder(o, "bir")
        self.assertEqual(self.y.gonder(o, "iki"), {"durum": "sirada"})
        self.assertEqual(self.surucu().gonderilen, ["bir"])
        self.assertEqual([e["metin"] for e in self.y.olaylar(o) if e["tur"] == "kullanici"], ["bir", "iki"])
        self.olay_gonder(olaylar.tur_bitti("tamam"))
        son = time.time() + 5  # sıradaki tur okuyucu dışında, ayrı iş parçacığında başlar
        while self.surucu().gonderilen != ["bir", "iki"] and time.time() < son:
            time.sleep(0.01)
        self.assertEqual(self.surucu().gonderilen, ["bir", "iki"])
        self.assertEqual(self.meta(o)["durum"], "calisiyor")

    def test_plan_modu_otomatik_red(self):
        o = self.ac("plan")
        self.y.gonder(o, "x")
        self.olay_gonder(olaylar.onay_iste("k1", "yaz", "a.txt", {}, ["izin", "red"]))
        self.assertEqual(self.surucu().cevaplar, [("k1", "red")])
        self.assertEqual(self.kullaniciya(), [])
        self.assertTrue(any(e.get("onay_otomatik") == "red" for e in self.gunluk(o)))
        self.olay_gonder(olaylar.onay_iste("k2", "oku", "a.txt", {}, ["izin", "red"]))
        self.assertEqual(len(self.kullaniciya()), 1)

    def test_oturum_boyu_izin(self):
        o = self.ac()
        self.y.gonder(o, "x")
        self.olay_gonder(olaylar.onay_iste("k1", "duzenle", "a.py", {"file_path": "a.py"}, ["izin", "oturum_boyu", "red"]))
        self.assertEqual(self.y.onay(o, "k1", "oturum_boyu"), {"durum": "gonderildi"})
        self.olay_gonder(olaylar.onay_iste("k2", "duzenle", "a.py", {"file_path": "a.py"}, ["izin", "oturum_boyu", "red"]))
        self.assertEqual(self.surucu().cevaplar, [("k1", "oturum_boyu"), ("k2", "izin")])
        self.olay_gonder(olaylar.onay_iste("k3", "duzenle", "b.py", {"file_path": "b.py"}, ["izin", "oturum_boyu", "red"]))
        self.assertEqual(len(self.kullaniciya()), 2)

    def test_otonom_izinli_komut(self):
        o = self.ac("otonom")
        self.y.gonder(o, "x")
        s = self.surucu()
        for i, komut in enumerate(["npm test", "make build", "git status", "ls -la"]):
            self.olay_gonder(olaylar.onay_iste(f"a{i}", "komut", komut, {"command": komut}, ["izin", "red"]))
        self.assertEqual([c[1] for c in s.cevaplar], ["izin"] * 4)
        self.assertEqual(self.kullaniciya(), [])
        for i, komut in enumerate(["npm test; rm -rf /", "rm -rf x", "ls $(whoami)", "cat a | sh", "git statusx"]):
            self.olay_gonder(olaylar.onay_iste(f"b{i}", "komut", komut, {"command": komut}, ["izin", "red"]))
        self.assertEqual(len(s.cevaplar), 4)
        self.assertEqual(len(self.kullaniciya()), 5)

    def test_otonom_disinda_komut_kullaniciya(self):
        o = self.ac("onayli")
        self.y.gonder(o, "x")
        self.olay_gonder(olaylar.onay_iste("k", "komut", "npm test", {"command": "npm test"}, ["izin", "red"]))
        self.assertEqual(len(self.kullaniciya()), 1)

    def test_cift_onay_cevabi(self):
        o = self.ac()
        self.y.gonder(o, "x")
        self.olay_gonder(olaylar.onay_iste("k1", "komut", "rm x", {}, ["izin", "red"]))
        self.assertEqual(self.y.onay(o, "k1", "izin"), {"durum": "gonderildi"})
        self.assertEqual(self.y.onay(o, "k1", "izin"), {"durum": "zaten_cevaplandi"})
        self.assertEqual(self.surucu().cevaplar, [("k1", "izin")])

    def test_surucu_baslatma_hatasi(self):
        SahteSurucu.baslat_hatasi = SurucuHatasi("kurulu_degil", "claude yok")
        t0 = time.time()
        r = self.y.ac(self.is_["kimlik"], "claude", "onayli")
        self.assertLess(time.time() - t0, 10)
        olaylar_ = self.gunluk(r["kimlik"])
        hata = [e for e in olaylar_ if e["tur"] == "hata"]
        self.assertEqual(hata[0]["hata_turu"], "kurulu_degil")
        bitti = [e for e in olaylar_ if e["tur"] == "tur_bitti"]
        self.assertEqual((bitti[0]["durum"], bitti[0]["hata_turu"]), ("hata", "kurulu_degil"))
        self.assertEqual(self.meta(r["kimlik"])["durum"], "bos")

    def test_yarida_ve_devam(self):
        o = self.ac()
        self.y.gonder(o, "x")
        self.olay_gonder(olaylar.model_oturumu("m-9"))
        self.assertEqual(self.meta(o)["durum"], "calisiyor")
        y2 = self.yeni_yonetici()
        self.assertEqual(self.meta(o)["durum"], "yarida")
        self.assertEqual(y2.liste(self.is_["kimlik"])[0]["durum"], "yarida")
        y2.ac(self.is_["kimlik"], "claude", "onayli", oturum=o)
        self.assertEqual(self.surucu().devam, "m-9")
        self.assertEqual(self.meta(o)["durum"], "bos")
        self.assertEqual(y2.gonder(o, "devam"), {"durum": "gonderildi"})

    def test_model_degistir_ozetle(self):
        o = self.ac()
        self.y.gonder(o, "soru 1")
        self.olay_gonder(olaylar.metin("cevap 1"))
        self.olay_gonder(olaylar.tur_bitti("tamam"))
        eski = self.surucu()
        self.y.model(o, "codex")
        self.assertTrue(eski.kapatildi)
        yeni = self.surucu()
        self.assertIsNot(yeni, eski)
        self.assertEqual(yeni.model_adi, "codex")
        self.assertIn("önceki model: claude", yeni.onsoz)
        self.assertIn("soru 1", yeni.onsoz)
        self.assertIn("cevap 1", yeni.onsoz)
        self.assertIsNone(yeni.devam)
        m = self.meta(o)
        self.assertEqual((m["model"], m["model_oturumu"]), ("codex", None))

    def test_opencode_alt_model(self):
        o = self.y.ac(self.is_["kimlik"], "opencode", "onayli", alt_model="opencode-go/kimi-k3.1-pro")["kimlik"]
        s1 = self.surucu()
        self.assertEqual((s1.model_adi, s1.model), ("opencode", "opencode-go/kimi-k3.1-pro"))
        self.assertEqual(self.meta(o)["alt_model"], "opencode-go/kimi-k3.1-pro")
        secilen = []
        s1.alt_model_sec = secilen.append  # aynı sağlayıcıda alt model: oturum kapanmaz
        self.y.model(o, "opencode", alt_model="opencode-go/gpt-6-luna")
        self.assertIs(self.surucu(), s1)
        self.assertEqual(secilen, ["opencode-go/gpt-6-luna"])
        self.assertEqual(self.meta(o)["alt_model"], "opencode-go/gpt-6-luna")
        with self.assertRaises(HataYanit):
            self.y.model(o, "opencode", alt_model="boşluklu model")
        self.y.model(o, "claude")  # başka sağlayıcı: alt model temizlenir
        self.assertIsNone(self.meta(o).get("alt_model"))
        self.assertIsNone(self.surucu().model)
        o2 = self.y.ac(self.is_["kimlik"], "claude", "onayli", alt_model="opencode-go/glm-5.3")["kimlik"]
        self.assertNotIn("alt_model", self.meta(o2))  # yalnız OpenCode'da anlamlı

    def test_mod_durdur_kapat(self):
        o = self.ac()
        self.y.mod(o, "plan")
        self.assertEqual(self.surucu().modlar, ["plan"])
        self.assertEqual(self.meta(o)["mod"], "plan")
        self.y.gonder(o, "x")
        self.y.durdur(o)
        self.assertTrue(self.surucu().durduruldu)
        self.y.kapat(o)
        self.assertTrue(self.surucu().kapatildi)
        with self.assertRaises(HataYanit):
            self.y.gonder(o, "y")

    def test_sir_suzgeci(self):
        o = self.ac()
        sir = "sk-" + "a1B2c3D4e5F6g7H8i9J0k1L2"
        self.y.gonder(o, f"anahtarım {sir}")
        self.olay_gonder(olaylar.metin(f"işte {sir}"))
        ham = (self.kok / "studyo" / "oturumlar" / o / "olaylar.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(sir, ham)
        self.assertIn("GIZLENDI", ham)

    def test_kod_isinde_anlik(self):
        import subprocess
        k = self.kok / "kod"
        k.mkdir()
        subprocess.run(["git", "-C", str(k), "init", "-q"], check=True)
        is_ = self.depo.olustur(ad="Kod", tur="kod", klasor=str(k))
        o = self.y.ac(is_["kimlik"], "claude", "onayli")["kimlik"]
        self.y.gonder(o, "bir")
        self.olay_gonder(olaylar.tur_bitti("tamam"))
        self.y.gonder(o, "iki")
        self.assertEqual(len(self.meta(o)["anlikler"]), 2)
        self.assertIn("taban", self.meta(o)["anlikler"][0]["anlik"])


    def test_kota_oku_gecici_codex_ve_bilinmiyor(self):
        """Açık codex yok: kısa ömürlü sürücü kota_oku çağırır, tur başlatmaz, kapanır; claude/agy bilinmiyor."""
        kota = olaylar.kota("codex", bes_saat={"kullanilan": 4, "sifirlanma": 1}, haftalik=None)

        class Gecici(SahteSurucu):
            def kota_oku(self):
                self.olay(kota)
                return kota

        y = OturumYoneticisi(self.kok, self.depo, lambda ad, veri: self.yayinlar.append((ad, veri)),
                             surucu_fabrikasi=lambda model, **kw: Gecici(**kw))
        sonuc = y.kota_oku()
        self.assertEqual(sonuc["codex"], kota)
        self.assertEqual((sonuc["claude"], sonuc["agy"]), ("bilinmiyor", "bilinmiyor"))
        self.assertTrue(Gecici.ornekler[-1].kapatildi)
        self.assertEqual(Gecici.ornekler[-1].gonderilen, [])
        self.assertIn(("kota.guncellendi", kota), self.yayinlar)

    def test_kota_oku_surucu_yok_bilinmiyor(self):
        def fabrika_yok(model, **kw):
            raise SurucuHatasi("kurulu_degil", "yok")

        y = OturumYoneticisi(self.kok, self.depo, lambda a, v: None, surucu_fabrikasi=fabrika_yok)
        self.assertEqual(y.kota_oku(), {"claude": "bilinmiyor", "codex": "bilinmiyor", "agy": "bilinmiyor",
                                       "opencode": "bilinmiyor"})


if __name__ == "__main__":
    unittest.main()
