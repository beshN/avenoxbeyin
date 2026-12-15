"""Tur içi yönlendirme: sürücü yetenekleri (Claude priority:"next", Codex turn/steer, ACP yok) ve
`oturum.yonlendir` (yerel ekleme; ACP'de durdur + "[Yönlendirme]" ile hemen yeniden gönderim)."""
import sys
import threading
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_yonlendirme, olaylar  # noqa: E402
from studyo import surucu_claude  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from studyo.surucu import Surucu, SurucuHatasi  # noqa: E402
from studyo.surucu_agy import AgySurucu  # noqa: E402
from studyo.surucu_claude import ClaudeSurucu  # noqa: E402
from studyo.surucu_codex import CodexSurucu  # noqa: E402
from studyo.surucu_opencode import OpenCodeSurucu  # noqa: E402
from tests.studyo_yardimci import SahteSurucu, kur, olay_tetikle  # noqa: E402


def bekle(kosul, sure=5.0):
    son = time.monotonic() + sure
    while time.monotonic() < son:
        v = kosul()
        if v:
            return v
        time.sleep(0.01)
    return kosul()


class YerelSahte(SahteSurucu):
    YONLENDIRME = "yerel"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.yonlendirilen = []
        self.kabul = True

    def yonlendir(self, metin):
        if not self.kabul:
            return False
        self.yonlendirilen.append(metin)
        return True


def yerel_fabrika(model, **kw):
    s = YerelSahte(**kw)
    s.model_adi = model
    return s


# ---------------------------------------------------------------- sürücüler

class SurucuYetenekTesti(unittest.TestCase):
    def test_yetenekler(self):
        self.assertEqual(ClaudeSurucu.YONLENDIRME, "yerel")
        self.assertEqual(CodexSurucu.YONLENDIRME, "yerel")
        self.assertEqual(AgySurucu.YONLENDIRME, "kes_gonder")
        self.assertEqual(OpenCodeSurucu.YONLENDIRME, "kes_gonder")
        self.assertEqual(Surucu.YONLENDIRME, "kes_gonder")

    def test_acp_yerel_desteklemez(self):
        s = AgySurucu(cwd=".", mod="tam", onsoz="", olay=lambda o: None)
        self.assertFalse(s.yonlendir("x"))


class ClaudeYonlendirmeTesti(unittest.TestCase):
    def setUp(self):
        self.olaylar = []
        self.yazilan = []
        self.s = ClaudeSurucu(cwd=".", mod="tam", onsoz="", olay=self._olay)
        self.s._yaz = self.yazilan.append
        self.eski = surucu_claude._YONLENDIRME_BEKLEME
        surucu_claude._YONLENDIRME_BEKLEME = 0.2
        self.addCleanup(setattr, surucu_claude, "_YONLENDIRME_BEKLEME", self.eski)
        self.addCleanup(self.s._bekletileni_birak, False)

    def _olay(self, o):
        olaylar.dogrula(o)
        self.olaylar.append(o)

    def bitisler(self):
        return [o for o in self.olaylar if o["tur"] == "tur_bitti"]

    def test_tur_yokken_false(self):
        self.assertFalse(self.s.yonlendir("dur"))
        self.assertEqual(self.yazilan, [])

    def test_tur_icinde_priority_next(self):
        self.s.gonder("iş")
        self.assertTrue(self.s.yonlendir("şunu da yap"))
        m = self.yazilan[-1]
        self.assertEqual(m["type"], "user")
        self.assertEqual(m["priority"], "next")
        self.assertEqual(m["message"], {"role": "user", "content": "şunu da yap"})

    def test_tura_katildiysa_tek_bitis(self):
        self.s.gonder("iş")
        self.s.yonlendir("şunu da yap")
        self.s._satir_isle({"type": "result", "subtype": "success", "usage": {"a": 1}})
        self.assertEqual(self.bitisler(), [])  # bekletiliyor
        self.assertTrue(bekle(lambda: len(self.bitisler()) == 1, 3))
        self.assertEqual(self.bitisler()[0]["durum"], "tamam")
        self.assertFalse(self.s._tur_aktif)

    def test_ayri_turda_islenirse_tek_bitis(self):
        self.s.gonder("iş")
        self.s.yonlendir("şunu da yap")
        self.s._satir_isle({"type": "result", "subtype": "success"})
        # CLI yönlendirmeyi kendi turunda işliyor: etkinlik bekletilen bitişi düşürür
        self.s._satir_isle({"type": "assistant", "message": {"content": [{"type": "text", "text": "tamam"}]}})
        self.assertTrue(self.s._tur_aktif)
        time.sleep(0.4)
        self.assertEqual(self.bitisler(), [])
        self.s._satir_isle({"type": "result", "subtype": "success"})
        self.assertEqual([b["durum"] for b in self.bitisler()], ["tamam"])
        self.assertFalse(self.s._tur_aktif)

    def test_yonlendirmesiz_tur_hemen_biter(self):
        self.s.gonder("iş")
        self.s._satir_isle({"type": "result", "subtype": "success"})
        self.assertEqual(len(self.bitisler()), 1)

    def test_bekleme_sirasinda_durdur(self):
        self.s.gonder("iş")
        self.s.yonlendir("x")
        self.s._satir_isle({"type": "result", "subtype": "success"})
        self.s.durdur()
        self.assertEqual([b["durum"] for b in self.bitisler()], ["durduruldu"])
        time.sleep(0.4)
        self.assertEqual(len(self.bitisler()), 1)


class CodexYonlendirmeTesti(unittest.TestCase):
    def setUp(self):
        self.istekler = []
        self.s = CodexSurucu(cwd=".", mod="tam", onsoz="", olay=lambda o: None)
        self.hata = None

        def istek(yontem, params=None, zaman=10):
            self.istekler.append((yontem, params))
            if self.hata:
                raise self.hata
            return {"turnId": params.get("expectedTurnId")} if yontem == "turn/steer" else {}
        self.s._istek = istek
        self.s._thread_id = "th-1"

    def test_tur_yokken_false(self):
        self.assertFalse(self.s.yonlendir("x"))
        self.assertEqual(self.istekler, [])

    def test_turn_steer(self):
        self.s._mesaj({"method": "turn/started", "params": {"turn": {"id": "tur-7"}}})
        self.assertTrue(self.s.yonlendir("testleri de çalıştır"))
        self.assertEqual(self.istekler, [("turn/steer", {"threadId": "th-1", "expectedTurnId": "tur-7",
                                                         "input": [{"type": "text", "text": "testleri de çalıştır"}]})])

    def test_steer_reddi_false(self):
        self.s._mesaj({"method": "turn/started", "params": {"turn": {"id": "tur-7"}}})
        self.hata = SurucuHatasi("diger", "expected turn id mismatch")
        self.assertFalse(self.s.yonlendir("x"))

    def test_tur_bitince_false(self):
        self.s._mesaj({"method": "turn/started", "params": {"turn": {"id": "tur-7"}}})
        self.s._mesaj({"method": "turn/completed", "params": {"turn": {"id": "tur-7", "status": "completed"}}})
        self.assertFalse(self.s.yonlendir("x"))


# ---------------------------------------------------------------- servis

class YonlendirmeTemel(unittest.TestCase):
    def kur(self, fabrika=None):
        kw = {"fabrika": fabrika} if fabrika else {}
        self.o = kur(self, **kw)
        ek_yonlendirme.kaydet(self.o.ctx)
        self.oturum = self.o.yonetici.ac(self.o.is_["kimlik"], "agy")["kimlik"]
        self.s = self.o.yonetici._acik[self.oturum].surucu

    def yonlendir(self, metin):
        return self.o.servis._yontemler["oturum.yonlendir"]({"oturum": self.oturum, "metin": metin})

    def olaylar(self):
        return self.o.yonetici.olaylar(self.oturum)

    def yonlendirmeler(self):
        return [e for e in self.olaylar() if e.get("tur") == "kullanici" and e.get("yonlendirme")]

    def durum(self):
        return self.o.yonetici.meta(self.oturum)["durum"]


class YerelYonlendirmeTesti(YonlendirmeTemel):
    def test_tur_yokken_siradan_gonderim(self):
        self.kur(yerel_fabrika)
        r = self.yonlendir("merhaba")
        self.assertEqual(r["yontem"], "gonder")
        self.assertEqual(r["durum"], "gonderildi")
        self.assertEqual(self.s.gonderilen, ["merhaba"])
        self.assertEqual(self.s.yonlendirilen, [])

    def test_calisan_tura_eklenir(self):
        self.kur(yerel_fabrika)
        self.o.yonetici.gonder(self.oturum, "iş yap")
        r = self.yonlendir("önce testleri yaz")
        self.assertEqual(r, {"durum": "yonlendirildi", "yontem": "yerel"})
        self.assertEqual(len(self.s.yonlendirilen), 1)
        self.assertTrue(self.s.yonlendirilen[0].startswith("[Yönlendirme]"))
        self.assertIn("önce testleri yaz", self.s.yonlendirilen[0])
        self.assertFalse(self.s.durduruldu)
        self.assertEqual(self.s.gonderilen, ["iş yap"])
        self.assertEqual(self.durum(), "calisiyor")
        y = self.yonlendirmeler()
        self.assertEqual([(e["metin"], e["yontem"]) for e in y], [("önce testleri yaz", "yerel")])
        # tur bitince sıradaki bir şey yok: kuyruk boş, yönlendirme yeniden gönderilmez
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))
        self.assertEqual(self.durum(), "bitti")
        self.assertEqual(self.s.gonderilen, ["iş yap"])

    def test_cli_kabul_etmezse_kes_gonder(self):
        self.kur(yerel_fabrika)
        self.o.yonetici.gonder(self.oturum, "iş yap")
        self.s.kabul = False
        r = self.yonlendir("dur")
        self.assertEqual(r["yontem"], "kes_gonder")
        self.assertTrue(self.s.durduruldu)

    def test_gecersiz_istek(self):
        self.kur(yerel_fabrika)
        with self.assertRaises(HataYanit):
            self.yonlendir("  ")
        with self.assertRaises(HataYanit):
            self.o.servis._yontemler["oturum.yonlendir"]({"oturum": "o-yok", "metin": "x"})

    def test_yetenek(self):
        self.kur(yerel_fabrika)
        r = self.o.servis._yontemler["oturum.yonlendirme_yetenegi"]({"oturum": self.oturum})
        self.assertEqual(r, {"yontem": "yerel"})


class KesGonderTesti(YonlendirmeTemel):
    def test_durdur_ve_hemen_yeniden_gonder(self):
        self.kur()
        y = self.o.yonetici
        y.gonder(self.oturum, "uzun iş")
        self.assertEqual(y.gonder(self.oturum, "sıradaki"), {"durum": "sirada"})
        r = self.yonlendir("şu dosyaya dokunma")
        self.assertEqual(r, {"durum": "yonlendiriliyor", "yontem": "kes_gonder"})
        self.assertTrue(self.s.durduruldu)
        # durdurma sürerken gelen normal mesaj kaybolmaz
        self.assertEqual(y.gonder(self.oturum, "araya giren"), {"durum": "sirada"})
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("durduruldu"))
        self.assertTrue(bekle(lambda: len(self.s.gonderilen) == 2))
        metin = self.s.gonderilen[1]
        self.assertTrue(metin.startswith("[Yönlendirme]"))
        self.assertIn("şu dosyaya dokunma", metin)
        self.assertIn("kaldığın yerden devam et", metin)
        self.assertEqual(self.durum(), "calisiyor")
        self.assertEqual([(e["metin"], e["yontem"]) for e in self.yonlendirmeler()],
                         [("şu dosyaya dokunma", "kes_gonder")])
        # yönlendirmeli tur bitince sıradakiler sırayla
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))
        self.assertTrue(bekle(lambda: len(self.s.gonderilen) == 3))
        self.assertEqual(self.s.gonderilen[2], "sıradaki")
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))
        self.assertTrue(bekle(lambda: len(self.s.gonderilen) == 4))
        self.assertEqual(self.s.gonderilen[3], "araya giren")

    def test_ust_uste_yonlendirmeler_birlesir(self):
        self.kur()
        self.o.yonetici.gonder(self.oturum, "iş")
        self.yonlendir("bir")
        self.assertEqual(self.yonlendir("iki")["durum"], "yonlendiriliyor")
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("durduruldu"))
        self.assertTrue(bekle(lambda: len(self.s.gonderilen) == 2))
        self.assertIn("bir", self.s.gonderilen[1])
        self.assertIn("iki", self.s.gonderilen[1])
        self.assertEqual([e["metin"] for e in self.yonlendirmeler()], ["bir", "iki"])

    def test_tur_kendiliginden_biterse_de_gonderilir(self):
        self.kur()
        self.o.yonetici.gonder(self.oturum, "iş")
        self.yonlendir("ek istek")
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("tamam"))
        self.assertTrue(bekle(lambda: len(self.s.gonderilen) == 2))
        self.assertIn("ek istek", self.s.gonderilen[1])

    def test_tur_sonu_gelmezse_zaman_asimi(self):
        eski = ek_yonlendirme.KES_GONDER_ZAMAN_ASIMI
        ek_yonlendirme.KES_GONDER_ZAMAN_ASIMI = 0.2
        self.addCleanup(setattr, ek_yonlendirme, "KES_GONDER_ZAMAN_ASIMI", eski)
        self.kur()
        self.o.yonetici.gonder(self.oturum, "iş")
        self.yonlendir("ek istek")
        self.o.yonetici.meta_guncelle(self.oturum, durum="bitti")  # tur sonu olayı kayboldu
        self.assertTrue(bekle(lambda: len(self.s.gonderilen) == 2, 3))
        self.assertIn("ek istek", self.s.gonderilen[1])

    def test_kapatinca_bekleyen_temizlenir(self):
        self.kur()
        self.o.yonetici.gonder(self.oturum, "iş")
        self.yonlendir("ek")
        self.o.yonetici.kapat(self.oturum)
        time.sleep(0.05)
        self.assertEqual(self.s.gonderilen, ["iş"])

    def test_eszamanli_yonlendirme_tek_tur(self):
        self.kur()
        self.o.yonetici.gonder(self.oturum, "iş")
        ipler = [threading.Thread(target=self.yonlendir, args=(f"y{i}",)) for i in range(5)]
        for i in ipler:
            i.start()
        for i in ipler:
            i.join()
        olay_tetikle(self.o, self.oturum, olaylar.tur_bitti("durduruldu"))
        self.assertTrue(bekle(lambda: len(self.s.gonderilen) == 2))
        time.sleep(0.1)
        self.assertEqual(len(self.s.gonderilen), 2)
        for i in range(5):
            self.assertIn(f"y{i}", self.s.gonderilen[1])


if __name__ == "__main__":
    unittest.main()
