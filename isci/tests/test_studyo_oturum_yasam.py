"""Faz 1 son inceleme: oturum yaşam döngüsü (I5, I6, I8, I9, M1, M3)."""
import json
import queue
import shutil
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

from studyo import olaylar  # noqa: E402
from studyo import servis as servis_modulu  # noqa: E402
from studyo.isler import IsDeposu  # noqa: E402
from studyo.oturum import OturumYoneticisi  # noqa: E402
from studyo.protokol import HataYanit, Servis  # noqa: E402
from studyo.surucu import SurucuHatasi  # noqa: E402
from studyo.surucu_claude import ClaudeSurucu  # noqa: E402
from tests.studyo_yardimci import SahteSurucu  # noqa: E402


class OkuyuculuSurucu(SahteSurucu):
    """codex app-server gibi: istek yanıtları ve olaylar aynı okuyucu iş parçacığından gelir."""

    def baslat(self):
        self.kuyruk = queue.Queue()
        self.okuyucu = threading.Thread(target=self._oku, daemon=True)
        self.okuyucu.start()

    def _oku(self):
        while True:
            is_ = self.kuyruk.get()
            if is_ is None:
                return
            is_()

    def gonder(self, metin):
        yanit = threading.Event()
        self.kuyruk.put(yanit.set)  # turn/start yanıtını yalnız okuyucu teslim eder
        if not yanit.wait(2):
            raise SurucuHatasi("protokol", "turn/start zaman aşımı")
        self.gonderilen.append(metin)

    def tur_bitir(self):
        self.kuyruk.put(lambda: self.olay(olaylar.tur_bitti("tamam")))

    def kapat(self):
        self.kapatildi = True
        self.kuyruk.put(None)


class OluSurucu(SahteSurucu):
    olu = False
    yazamaz = False

    def gonder(self, metin):
        if OluSurucu.yazamaz:
            raise SurucuHatasi("protokol", "Claude'a yazılamadı: Broken pipe")
        super().gonder(metin)

    def canli(self):
        return not OluSurucu.olu


class YasamTabani(unittest.TestCase):
    surucu_sinifi = SahteSurucu

    def setUp(self):
        self.kok = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.klasor = self.kok / "Proje Ali"
        self.klasor.mkdir()
        self.depo = IsDeposu(self.kok)
        self.is_ = self.depo.olustur(ad="Deneme", tur="uretim", klasor=str(self.klasor))
        SahteSurucu.ornekler = []
        SahteSurucu.baslat_hatasi = None
        OluSurucu.olu = OluSurucu.yazamaz = False
        self.yayinlar = []
        sinif = self.surucu_sinifi
        self.y = OturumYoneticisi(self.kok, self.depo, lambda a, v: self.yayinlar.append((a, v)),
                                  surucu_fabrikasi=lambda model, **kw: sinif(**kw))
        self.addCleanup(self.y.hepsini_kapat)

    def meta(self, o):
        return json.loads((self.kok / "studyo" / "oturumlar" / o / "meta.json").read_text(encoding="utf-8"))

    def gunluk(self, o):
        return self.y.olaylar(o)

    def yayinlanan(self, tur):
        return [v["olay"] for a, v in self.yayinlar if a == "oturum.olay" and v["olay"].get("tur") == tur]


class I5OturumTakilmaz(YasamTabani):
    surucu_sinifi = OluSurucu

    def test_gonderim_hatasi_turu_bitirir_ve_surucu_yeniden_acilir(self):
        o = self.y.ac(self.is_["kimlik"], "claude", "onayli")["kimlik"]
        SahteSurucu.ornekler[-1].olay(olaylar.model_oturumu("m-1"))
        OluSurucu.yazamaz = True
        self.y.gonder(o, "bir")
        self.assertEqual(self.meta(o)["durum"], "bitti")
        bitti = self.yayinlanan("tur_bitti")
        self.assertEqual([b["durum"] for b in bitti], ["hata"])
        OluSurucu.olu = True  # süreç de öldü
        with self.assertRaises(HataYanit) as c:
            self.y.gonder(o, "iki")
        self.assertEqual(c.exception.kod, "oturum_kapali")
        OluSurucu.olu = OluSurucu.yazamaz = False
        self.y.ac(self.is_["kimlik"], "claude", oturum=o)
        self.assertEqual(SahteSurucu.ornekler[-1].devam, "m-1")
        self.assertEqual(self.y.gonder(o, "iki"), {"durum": "gonderildi"})

    def test_olmus_surucu_ac_ile_yeniden_baslar(self):
        o = self.y.ac(self.is_["kimlik"], "claude", "onayli")["kimlik"]
        ilk = SahteSurucu.ornekler[-1]
        OluSurucu.olu = True
        with self.assertRaises(HataYanit):
            self.y.gonder(o, "x")
        self.assertTrue(ilk.kapatildi)
        OluSurucu.olu = False
        self.y.ac(self.is_["kimlik"], "claude", oturum=o)
        self.assertIsNot(SahteSurucu.ornekler[-1], ilk)

    def test_claude_tur_ortasi_cokus_meta_bitti(self):
        o = self.y.ac(self.is_["kimlik"], "claude", "onayli")["kimlik"]
        s = SahteSurucu.ornekler[-1]
        self.y.gonder(o, "x")
        self.assertEqual(self.meta(o)["durum"], "calisiyor")
        c = ClaudeSurucu(cwd=".", mod="onayli", onsoz="", olay=s.olay)
        c._tur_aktif = True
        c._init_olay.set()
        c._surec = type("S", (), {"satirlar": lambda self: iter(()), "stderr_son": lambda self: "çöktü"})()
        c._oku()
        self.assertEqual(self.meta(o)["durum"], "bitti")


class I6KuyrukOkuyucuyuKilitlemez(YasamTabani):
    surucu_sinifi = OkuyuculuSurucu

    def test_siradaki_mesaj_okuyucu_disinda_gonderilir(self):
        o = self.y.ac(self.is_["kimlik"], "codex", "onayli")["kimlik"]
        s = SahteSurucu.ornekler[-1]
        self.y.gonder(o, "bir")
        self.assertEqual(self.y.gonder(o, "iki"), {"durum": "sirada"})
        t0 = time.time()
        s.tur_bitir()
        while s.gonderilen != ["bir", "iki"] and time.time() - t0 < 5:
            time.sleep(0.01)
        self.assertEqual(s.gonderilen, ["bir", "iki"])
        self.assertLess(time.time() - t0, 1.0)
        time.sleep(0.1)
        self.assertEqual([e for e in self.gunluk(o) if e["tur"] == "hata"], [])
        self.assertEqual([e["durum"] for e in self.gunluk(o) if e["tur"] == "tur_bitti"], ["tamam"])
        self.assertEqual(self.meta(o)["durum"], "calisiyor")

    def test_sirada_beklerken_yeni_mesaj_sirayi_bozmaz(self):
        o = self.y.ac(self.is_["kimlik"], "codex", "onayli")["kimlik"]
        s = SahteSurucu.ornekler[-1]
        self.y.gonder(o, "bir")
        self.y.gonder(o, "iki")
        s.tur_bitir()
        self.assertEqual(self.y.gonder(o, "üç"), {"durum": "sirada"})
        t0 = time.time()
        while s.gonderilen != ["bir", "iki"] and time.time() - t0 < 5:
            time.sleep(0.01)
        s.tur_bitir()
        while s.gonderilen != ["bir", "iki", "üç"] and time.time() - t0 < 5:
            time.sleep(0.01)
        self.assertEqual(s.gonderilen, ["bir", "iki", "üç"])


class M1M3AcVeBaslik(YasamTabani):
    def test_devam_modu_korur(self):
        o = self.y.ac(self.is_["kimlik"], "claude", "otonom")["kimlik"]
        self.y.kapat(o)
        self.y.ac(self.is_["kimlik"], "claude", oturum=o)
        self.assertEqual(self.meta(o)["mod"], "otonom")
        self.assertEqual(SahteSurucu.ornekler[-1].mod, "otonom")
        self.y.kapat(o)
        self.y.ac(self.is_["kimlik"], "claude", "plan", oturum=o)
        self.assertEqual(self.meta(o)["mod"], "plan")

    def test_yeni_oturum_varsayilan_onayli(self):
        o = self.y.ac(self.is_["kimlik"], "claude")["kimlik"]
        self.assertEqual(self.meta(o)["mod"], "onayli")

    def test_baslik_gizlenir(self):
        o = self.y.ac(self.is_["kimlik"], "claude")["kimlik"]
        sir = "sk-" + "a1B2c3D4e5F6g7H8i9J0k1L2"
        self.y.gonder(o, f"anahtar {sir} kullan")
        self.assertNotIn(sir, self.meta(o)["baslik"])
        self.assertNotIn(sir, json.dumps(self.y.liste(self.is_["kimlik"])))


class I8ArkaPlanVeTekrar(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.t.cleanup)
        self.kok = Path(self.t.name) / "kok"
        self.kok.mkdir()
        self.yazilan = []
        self.servis = Servis(self.yazilan.append)
        self.depo = IsDeposu(self.kok)
        servis_modulu.yontemleri_kaydet(
            self.servis, depo=self.depo, kok=self.kok,
            yonetici_fabrikasi=lambda yay, depo: OturumYoneticisi(self.kok, depo, yay,
                                                                  surucu_fabrikasi=lambda m, **kw: SahteSurucu(**kw)))

    def test_yavas_yontemler_arka_planda(self):
        for ad in ("is.olustur", "oturum.ac", "oturum.model", "kota.oku", "ortam.oku"):
            self.assertIn(ad, self.servis._arka_plan, ad)
        for ad in ("onay.ver", "oturum.durdur", "oturum.gonder"):
            self.assertNotIn(ad, self.servis._arka_plan, ad)

    def cagir(self, yontem, kimlik, **params):
        self.servis.isle(json.dumps({"id": kimlik, "yontem": yontem, "params": params}, ensure_ascii=False))
        self.servis.bekle(10)
        for s in self.yazilan:
            m = json.loads(s)
            if m.get("id") == kimlik:
                return m

    def test_is_olustur_tekrarda_cift_kayit_yok(self):
        p = dict(ad="Kod", tur="uretim", klasor=str(Path(self.t.name) / "Üretim İş"), beyin=False)
        a = self.cagir("is.olustur", 1, **p)["sonuc"]
        b = self.cagir("is.olustur", 2, **p)["sonuc"]
        self.assertEqual(a["kimlik"], b["kimlik"])
        self.assertEqual(len(self.depo.liste()), 1)
        c = self.cagir("is.olustur", 3, **{**p, "ad": "Başka"})["sonuc"]
        self.assertNotEqual(c["kimlik"], a["kimlik"])

    def test_oturum_ac_mod_vermeden_devam(self):
        is_ = self.cagir("is.olustur", 1, ad="X", tur="uretim", klasor=str(Path(self.t.name) / "x"))["sonuc"]
        o = self.cagir("oturum.ac", 2, **{"is": is_["kimlik"], "model": "claude", "mod": "otonom"})["sonuc"]
        self.cagir("oturum.kapat", 3, oturum=o["kimlik"])
        m = self.cagir("oturum.ac", 4, **{"is": is_["kimlik"], "model": "claude", "oturum": o["kimlik"]})["sonuc"]
        self.assertEqual(m["mod"], "otonom")


class I9GoreliYollar(YasamTabani):
    def test_arac_yollari_is_klasorune_gore(self):
        o = self.y.ac(self.is_["kimlik"], "claude")["kimlik"]
        s = SahteSurucu.ornekler[-1]
        ic = str(self.klasor / "alt" / "a.txt")
        dis = str(Path("/etc/hosts").resolve())  # Windows'ta sürücü harfli mutlak yol olur
        s.olay(olaylar.arac("t1", "yaz", ic, "bitti", girdi={"file_path": ic}, dosyalar=[ic, dis]))
        e = self.yayinlanan("arac")[-1]
        self.assertEqual(e["dosyalar"], ["alt/a.txt", dis])
        self.assertEqual(e["klasor_disi"], [dis])
        self.assertEqual(e["ozet"], "alt/a.txt")
        self.assertEqual(e["girdi"], {"file_path": ic})
        self.assertEqual(self.gunluk(o)[-1]["dosyalar"], ["alt/a.txt", "/etc/hosts"])

    def test_goreli_yol_cwdye_gore_cozulur(self):
        alt = self.klasor / "alt"
        alt.mkdir()
        o = self.y.ac(self.is_["kimlik"], "claude", cwd=str(alt))["kimlik"]
        SahteSurucu.ornekler[-1].olay(olaylar.arac("t1", "duzenle", "b.txt", "bitti", dosyalar=["b.txt"]))
        self.assertEqual(self.yayinlanan("arac")[-1]["dosyalar"], ["alt/b.txt"])
        self.assertNotIn("klasor_disi", self.yayinlanan("arac")[-1])

    def test_claude_yazma_bitti_dosya_tasir(self):
        t = []
        c = ClaudeSurucu(cwd=".", mod="onayli", onsoz="", olay=t.append)
        c._satir_isle({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "w", "name": "Write", "input": {"file_path": "/proje/m.txt", "content": "x"}},
            {"type": "tool_use", "id": "r", "name": "Read", "input": {"file_path": "/proje/r.txt"}}]}})
        c._satir_isle({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "w", "content": "ok"},
            {"type": "tool_result", "tool_use_id": "r", "content": "ok"}]}})
        bitti = {o["kimlik"]: o for o in t if o["tur"] == "arac" and o["durum"] == "bitti"}
        self.assertEqual(bitti["w"]["dosyalar"], ["/proje/m.txt"])
        self.assertEqual(bitti["r"]["dosyalar"], [])


if __name__ == "__main__":
    unittest.main()
