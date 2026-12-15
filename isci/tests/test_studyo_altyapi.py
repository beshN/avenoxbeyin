"""Faz 2 altyapısı: yeni olay türleri, arka plan yöntemleri, eklenti yükleyici, oturum kancaları."""
import json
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
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import eklentiler, olaylar  # noqa: E402
from studyo.protokol import HataYanit, Servis  # noqa: E402
from studyo.surucu import SurucuHatasi  # noqa: E402
from tests.studyo_yardimci import SahteSurucu, fabrika, kur, olay_tetikle  # noqa: E402


class OlayTesti(unittest.TestCase):
    def test_yeni_olaylar_dogrulanir(self):
        for o in (olaylar.alt_ajan("a1", "basladi", "codex", "Görevi yap", mod="plan", salt_okur=True),
                  olaylar.bellek_oneri("b1", "bekliyor", "karar", "X seçildi", "çünkü"),
                  olaylar.yedek_oneri("y1", "claude", "kota", "codex", ["codex", "agy"]),
                  olaylar.ozet("s1", "hazirlaniyor"),
                  olaylar.model_gecisi("claude", "codex")):
            olaylar.dogrula(o)
        self.assertEqual(olaylar.model_gecisi("a", "b")["neden"], "kullanici")
        self.assertEqual(olaylar.yedek_oneri("y", "c", "kota", None, [])["durum"], "bekliyor")
        self.assertIs(olaylar.alt_ajan("a", "bitti", "m", "g")["salt_okur"], False)

    def test_gecersiz_olaylar(self):
        with self.assertRaises(ValueError):
            olaylar.alt_ajan("a", "yok", "m", "g")
        with self.assertRaises(ValueError):
            olaylar.bellek_oneri("b", "bekliyor", "x", "m")
        with self.assertRaises(ValueError):
            olaylar.bellek_oneri("b", "yok", "karar", "m")
        with self.assertRaises(ValueError):
            olaylar.yedek_oneri("y", "c", "kota", None, [], durum="x")
        with self.assertRaises(ValueError):
            olaylar.ozet("s", "yok")
        with self.assertRaises(ValueError):
            olaylar.dogrula({"tur": "alt_ajan"})
        with self.assertRaises(ValueError):
            olaylar.dogrula({"tur": "alt_ajan", "kimlik": "a", "durum": "yok", "model": "m", "gorev": "g"})
        with self.assertRaises(ValueError):
            olaylar.dogrula({"tur": "model_gecisi", "onceki": "a"})


class ArkaPlanTesti(unittest.TestCase):
    def test_arka_plan_yontemi_bloklamaz(self):
        satirlar = []
        s = Servis(satirlar.append)
        s.kaydet("yavas", lambda p: time.sleep(1.0) or {"y": 1}, arka_plan=True)
        s.kaydet("hizli", lambda p: {"h": 1})
        t0 = time.monotonic()
        s.isle(json.dumps({"id": 1, "yontem": "yavas", "params": {}}))
        s.isle(json.dumps({"id": 2, "yontem": "hizli", "params": {}}))
        self.assertLess(time.monotonic() - t0, 0.5)
        self.assertEqual([json.loads(x)["id"] for x in satirlar], [2])
        s.bekle(5)
        self.assertEqual([json.loads(x)["id"] for x in satirlar], [2, 1])

    def test_kapat_bekler(self):
        satirlar = []
        s = Servis(satirlar.append)
        s.kaydet("yavas", lambda p: time.sleep(0.3) or {"y": 1}, arka_plan=True)
        s.isle(json.dumps({"id": 1, "yontem": "yavas", "params": {}}))
        s.kapat()
        self.assertEqual(len(satirlar), 1)

    def test_eszamanli_yazim_satirlari_bozmaz(self):
        satirlar = []
        s = Servis(satirlar.append)
        s.kaydet("ar", lambda p: {"metin": "ü" * 200 + str(p.get("n"))}, arka_plan=True)
        s.kaydet("hata", lambda p: (_ for _ in ()).throw(HataYanit("x", "y")), arka_plan=True)
        for n in range(20):
            s.isle(json.dumps({"id": n, "yontem": "ar" if n % 2 else "hata", "params": {"n": n}}))
            s.yayinla("olay.x", {"n": n})
        s.bekle(5)
        cozulen = [json.loads(x) for x in satirlar]  # her satır geçerli JSON
        self.assertEqual(len([c for c in cozulen if "id" in c]), 20)
        self.assertEqual(len([c for c in cozulen if "olay" in c]), 20)

    def test_varsayilan_esanli_kalir(self):
        satirlar = []
        s = Servis(satirlar.append)
        s.kaydet("a", lambda p: 1)
        s.isle(json.dumps({"id": 1, "yontem": "a", "params": {}}))
        self.assertEqual(len(satirlar), 1)


class EklentiTesti(unittest.TestCase):
    def test_ek_yukleme(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        (d / "ek_a.py").write_text(
            "def kaydet(ctx):\n    ctx.yontem('a.x', lambda p: {'ok': 1})\n", encoding="utf-8")
        (d / "ek_bozuk.py").write_text("raise RuntimeError('bozuk')\n", encoding="utf-8")
        (d / "ek_b.py").write_text(
            "def kaydet(ctx):\n    ctx.yontem('b.x', lambda p: 2, arka_plan=True)\n", encoding="utf-8")
        (d / "diger.py").write_text("raise SystemExit\n", encoding="utf-8")
        o = kur(self)
        adlar = eklentiler.yukle(o.ctx, d)
        self.assertEqual(adlar, ["ek_a", "ek_b"])
        o.servis.isle(json.dumps({"id": 1, "yontem": "a.x", "params": {}}))
        self.assertEqual(json.loads(o.cikti[-1])["sonuc"], {"ok": 1})
        self.assertIn("b.x", o.servis._arka_plan)
        with self.assertRaises(ValueError):
            o.ctx.yontem("a.x", lambda p: 1)

    def test_paket_adiyla_yukleme(self):
        o = kur(self)
        self.assertIsInstance(eklentiler.yukle(o.ctx, "studyo"), list)

    def test_ctx_arac(self):
        o = kur(self)
        o.ctx.arac("x_ara", lambda oturum, arg: {"metin": "m", "guvensiz": None, "yapi": None, "hata": False},
                   {"description": "d", "inputSchema": {"type": "object", "additionalProperties": False}})
        self.assertEqual(o.yonetici.mcp_cagri("o", "x_ara", {})["metin"], "m")
        o.ctx.yonetici = None
        with self.assertRaises(RuntimeError):
            o.ctx.arac("y", lambda a, b: {}, {})

    def test_servis_hazir_ekler(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            import os
            env = {k: v for k, v in os.environ.items() if k not in ("ISCI_YONET_KASA", "BEYIN_VAULT")}
            env.update({"ISCI_YONET_HOME": str(Path(tmp) / "home"), "PYTHONIOENCODING": "utf-8",
                        "PYTHONUTF8": "1"})
            p = subprocess.Popen([sys.executable, str(PAKET / "studyo" / "servis.py")], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp, env=env)
            out, err = p.communicate(b"", timeout=60)
            satirlar = [json.loads(s) for s in out.decode("utf-8").splitlines() if s.strip()]
            hazir = next(s for s in satirlar if s.get("olay") == "servis.hazir")
            self.assertIsInstance(hazir["veri"]["ekler"], list)
            self.assertEqual(p.returncode, 0, err.decode("utf-8", "replace"))


class OturumKancaTesti(unittest.TestCase):
    def setUp(self):
        self.o = kur(self)
        self.y = self.o.yonetici

    def ac(self, **kw):
        return self.y.ac(self.o.is_["kimlik"], "claude", **kw)

    def test_alt_oturum(self):
        ust = self.ac()
        alt = self.ac(ust=ust["kimlik"])
        self.assertEqual(alt["ust"], ust["kimlik"])
        self.assertEqual([m["kimlik"] for m in self.y.liste(self.o.is_["kimlik"])], [ust["kimlik"]])
        self.assertEqual([m["kimlik"] for m in self.y.alt_oturumlar(ust["kimlik"])], [alt["kimlik"]])
        alt_s = self.y._acik[alt["kimlik"]].surucu
        self.y.kapat(ust["kimlik"])
        self.assertTrue(alt_s.kapatildi)
        self.assertNotIn(alt["kimlik"], self.y._acik)

    def test_alt_oturumda_anlik_alinmaz(self):
        from studyo import oturum as oturum_mod
        o2 = kur(self, tur="kod")
        ust = o2.yonetici.ac(o2.is_["kimlik"], "claude")
        alt = o2.yonetici.ac(o2.is_["kimlik"], "claude", ust=ust["kimlik"])
        cagrilar = []
        eski = oturum_mod.anlik_mod.al
        oturum_mod.anlik_mod.al = lambda k, **kw: cagrilar.append(k) or {}
        self.addCleanup(setattr, oturum_mod.anlik_mod, "al", eski)
        o2.yonetici.gonder(alt["kimlik"], "merhaba")
        self.assertEqual(cagrilar, [])
        self.assertEqual(o2.yonetici.meta(alt["kimlik"])["anlikler"], [])
        o2.yonetici.gonder(ust["kimlik"], "merhaba")
        self.assertEqual(len(cagrilar), 1)

    def test_ac_cwd_ve_ek_onsoz_ve_meta(self):
        m = self.ac(cwd="/tmp/baska", ek_onsoz="EK-ONSOZ-X", baslik="Alt görev", ek_meta={"rol": "alt"})
        s = SahteSurucu.ornekler[-1]
        self.assertEqual(s.cwd, "/tmp/baska")
        self.assertIn("EK-ONSOZ-X", s.onsoz)
        self.assertEqual((m["baslik"], m["rol"]), ("Alt görev", "alt"))
        self.assertEqual(self.y.meta(m["kimlik"])["rol"], "alt")
        self.y.meta_guncelle(m["kimlik"], rol="x")
        self.assertEqual(self.y.meta(m["kimlik"])["rol"], "x")
        m2 = self.ac()
        self.assertEqual(SahteSurucu.ornekler[-1].cwd, self.o.is_["klasor"])
        self.assertNotIn("EK-ONSOZ-X", SahteSurucu.ornekler[-1].onsoz)

    def test_ek_onsoz_meta_ile_kalici(self):
        # Özetle + yeni sohbet önsözü kapatıp yeniden açınca (agy devamı önsözü yeniden ister) kaybolmaz.
        sir = "sk-ant-" + "a" * 30
        m = self.y.ac(self.o.is_["kimlik"], "agy", ek_onsoz=f"OZET-ONSOZ-Y {sir}")
        k = m["kimlik"]
        meta = self.y.meta(k)
        self.assertIn("OZET-ONSOZ-Y", meta["ek_onsoz"])
        self.assertNotIn(sir, (self.o.kok / "studyo" / "oturumlar" / k / "meta.json").read_text(encoding="utf-8"))
        self.y.kapat(k)
        self.y.ac(self.o.is_["kimlik"], "agy", oturum=k)
        self.assertIn("OZET-ONSOZ-Y", SahteSurucu.ornekler[-1].onsoz)
        # model geçişinde de korunur
        self.y.model(k, "codex")
        self.assertIn("OZET-ONSOZ-Y", SahteSurucu.ornekler[-1].onsoz)
        # ek önsözsüz oturum meta'ya boş alan yazmaz
        m2 = self.ac()
        self.assertNotIn("ek_onsoz", self.y.meta(m2["kimlik"]))

    def test_olay_dinle_ve_olay_ekle(self):
        m = self.ac()
        k = m["kimlik"]
        alinan = []
        self.y.olay_dinle(lambda oturum, olay: alinan.append((oturum, olay["tur"])))
        self.y.olay_dinle(lambda oturum, olay: 1 / 0)  # hatalı dinleyici yutulur
        olay_tetikle(self.o, k, olaylar.metin_parca("a"))
        olay_tetikle(self.o, k, olaylar.tur_bitti("tamam"))
        self.assertEqual(alinan, [(k, "tur_bitti")])
        self.y.olay_ekle(k, olaylar.model_gecisi("a", "b"))
        self.assertEqual(alinan, [(k, "tur_bitti")])
        self.assertIn("model_gecisi", [e["tur"] for e in self.y.olaylar(k)])
        n = len(self.o.yayinlar)
        self.y.olay_ekle(k, olaylar.ozet("s", "hazir"), kaydet=False)
        self.assertNotIn("ozet", [e["tur"] for e in self.y.olaylar(k)])
        self.assertEqual(self.o.yayinlar[n:][-1][1]["olay"]["tur"], "ozet")
        with self.assertRaises(ValueError):
            self.y.olay_ekle(k, {"tur": "yok"})

    def test_gonder_onisle(self):
        m = self.ac()
        k = m["kimlik"]
        s = SahteSurucu.ornekler[-1]
        self.y.gonder_onisle(lambda oturum, metin: {"durum": "islendi", "m": metin} if metin.startswith("/") else None)
        self.assertEqual(self.y.gonder(k, "/komut"), {"durum": "islendi", "m": "/komut"})
        self.assertEqual(s.gonderilen, [])
        self.assertIn({"tur": "kullanici", "metin": "/komut"},
                      [{a: b for a, b in e.items() if a != "zaman"} for e in self.y.olaylar(k)])
        self.assertEqual(self.y.meta(k)["durum"], "bos")
        self.assertEqual(self.y.gonder(k, "normal")["durum"], "gonderildi")
        self.assertEqual(s.gonderilen, ["normal"])

    def test_tam_yetki_her_onayi_verir(self):
        k = self.ac(mod="tam")["kimlik"]
        s = SahteSurucu.ornekler[-1]
        self.y.onay_kurali_ekle(lambda oturum, olay: "red")
        olay_tetikle(self.o, k, olaylar.onay_iste("t1", "komut", "rm -rf build", {"komut": "rm -rf build"}, ["izin", "red"]))
        olay_tetikle(self.o, k, olaylar.onay_iste("t2", "yaz", "x", {}, ["izin", "red"]))
        self.assertEqual(s.cevaplar, [("t1", "izin"), ("t2", "izin")])
        self.assertFalse(self.y._acik[k].bekleyen)

    def test_onay_kurali(self):
        m = self.ac(mod="onayli")
        k = m["kimlik"]
        s = SahteSurucu.ornekler[-1]
        self.y.onay_kurali_ekle(lambda oturum, olay: "izin" if olay["ad"] == "mcp" else None)
        olay_tetikle(self.o, k, olaylar.onay_iste("a1", "mcp", "araç", {}, ["izin", "red"]))
        self.assertEqual(s.cevaplar, [("a1", "izin")])
        self.assertIn("izin", [e.get("onay_otomatik") for e in self.y.olaylar(k)])
        olay_tetikle(self.o, k, olaylar.onay_iste("a2", "komut", "ls", {}, ["izin", "red"]))
        self.assertEqual(s.cevaplar, [("a1", "izin")])  # kural None: kullanıcıya sorulur
        self.assertIn("a2", self.y._acik[k].bekleyen)
        # plan modunda yazma kuraldan önce reddedilir
        self.y.mod(k, "plan")
        self.y.onay_kurali_ekle(lambda oturum, olay: "izin")
        olay_tetikle(self.o, k, olaylar.onay_iste("a3", "yaz", "x", {}, ["izin", "red"]))
        self.assertEqual(s.cevaplar[-1], ("a3", "red"))

    def test_mcp_kayit_cagri(self):
        sonuc = {"metin": "tamam", "guvensiz": "X", "yapi": {"a": 1}, "hata": False}
        t = {"description": "d", "inputSchema": {"type": "object", "additionalProperties": False}}
        self.y.mcp_arac_kaydet("a_b", lambda oturum, arg: {**sonuc, "yapi": {"o": oturum, **arg}}, t)

        def patla(oturum, arg):
            raise ValueError("sk-abcdefghijklmnopqrstuvwxyz0123456789 patladı")
        self.y.mcp_arac_kaydet("patla", patla, t)
        self.y.mcp_arac_kaydet("red", lambda o, a: (_ for _ in ()).throw(HataYanit("x_kod", "m")), t)
        self.assertEqual(self.y.mcp_cagri("o1", "a_b", {"z": 1})["yapi"], {"o": "o1", "z": 1})
        with self.assertRaises(HataYanit) as c:
            self.y.mcp_cagri("o1", "yok", {})
        self.assertEqual(c.exception.kod, "arac_yok")
        with self.assertRaises(HataYanit) as c:
            self.y.mcp_cagri("o1", "patla", {})
        self.assertEqual(c.exception.kod, "arac_hatasi")
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz0123", c.exception.mesaj)
        with self.assertRaises(HataYanit) as c:
            self.y.mcp_cagri("o1", "red", {})
        self.assertEqual(c.exception.kod, "x_kod")
        with self.assertRaises(ValueError):
            self.y.mcp_arac_kaydet("a_b", lambda o, a: {}, t)
        araclar = {a["name"]: a for a in self.y.mcp_araclari()}
        self.assertEqual(set(araclar), {"a_b", "patla", "red"})
        self.assertEqual(araclar["a_b"]["inputSchema"], t["inputSchema"])
        self.assertEqual(araclar["a_b"]["description"], "d")

    def test_mcp_saglayici(self):
        self.ac()
        self.assertIsNone(SahteSurucu.ornekler[-1].mcp)  # sağlayıcı yok: mcp anahtarı verilmez
        gelen = []

        def sag(oturum, model, ust):
            gelen.append((model, ust))
            return {"ad": "isci", "command": "py", "args": ["a"], "env": {"K": "v"}}
        self.y.mcp_saglayici = sag
        ust = self.ac()
        self.assertEqual(SahteSurucu.ornekler[-1].mcp["command"], "py")
        self.assertEqual(gelen[-1], ("claude", None))
        self.ac(ust=ust["kimlik"])
        self.assertEqual(gelen[-1], ("claude", ust["kimlik"]))
        self.y.mcp_saglayici = lambda *a: None
        self.ac()
        self.assertIsNone(SahteSurucu.ornekler[-1].mcp)

    def test_mcp_saglayici_anahtar_yoksa_fabrikaya_verilmez(self):
        alinan = []

        def f(model, **kw):
            alinan.append(kw)
            return fabrika(model, **kw)
        o = kur(self, fabrika=f)
        o.yonetici.ac(o.is_["kimlik"], "claude")
        self.assertNotIn("mcp", alinan[-1])

    def test_model_gecisi_olayi(self):
        m = self.ac()
        self.y.model(m["kimlik"], "codex")
        e = [x for x in self.y.olaylar(m["kimlik"]) if x["tur"] == "model_gecisi"]
        self.assertEqual([(x["onceki"], x["yeni"], x["neden"]) for x in e], [("claude", "codex", "kullanici")])
        self.assertTrue(any(v["olay"]["tur"] == "model_gecisi" for a, v in self.o.yayinlar if a == "oturum.olay"))


class GeciciTurTesti(unittest.TestCase):
    def kur_fabrika(self, davranis):
        def f(model, **kw):
            s = fabrika(model, **kw)
            s.gonder = lambda metin: davranis(s, metin)
            return s
        return kur(self, fabrika=f)

    def test_basarili(self):
        def d(s, metin):
            s.olay(olaylar.metin("birinci"))
            s.olay(olaylar.metin("ara", "ara"))
            s.olay(olaylar.metin("ikinci"))
            s.olay(olaylar.tur_bitti("tamam"))
        o = self.kur_fabrika(d)
        self.assertEqual(o.yonetici.gecici_tur(o.is_, "codex", "özetle"), "birinci\nikinci")
        self.assertTrue(SahteSurucu.ornekler[-1].kapatildi)
        self.assertEqual(SahteSurucu.ornekler[-1].mod, "plan")
        self.assertFalse((o.kok / "studyo" / "oturumlar").exists() and list((o.kok / "studyo" / "oturumlar").iterdir()))

    def test_hata(self):
        o = self.kur_fabrika(lambda s, m: s.olay(olaylar.tur_bitti("hata", hata_turu="kota", mesaj="kota doldu")))
        with self.assertRaises(HataYanit) as c:
            o.yonetici.gecici_tur(o.is_, "codex", "x")
        self.assertEqual((c.exception.kod, c.exception.mesaj), ("model_hatasi", "kota doldu"))
        self.assertTrue(SahteSurucu.ornekler[-1].kapatildi)

    def test_zaman_asimi(self):
        o = self.kur_fabrika(lambda s, m: None)
        t0 = time.monotonic()
        with self.assertRaises(HataYanit) as c:
            o.yonetici.gecici_tur(o.is_, "codex", "x", zaman=0.2)
        self.assertEqual(c.exception.kod, "zaman_asimi")
        self.assertLess(time.monotonic() - t0, 2)
        self.assertTrue(SahteSurucu.ornekler[-1].kapatildi)

    def test_baslat_hatasi(self):
        o = self.kur_fabrika(lambda s, m: None)
        SahteSurucu.baslat_hatasi = SurucuHatasi("kurulu_degil", "codex yok")
        with self.assertRaises(HataYanit) as c:
            o.yonetici.gecici_tur(o.is_, "codex", "x")
        self.assertEqual(c.exception.kod, "model_hatasi")
        self.assertTrue(SahteSurucu.ornekler[-1].kapatildi)

    def test_onay_istenirse_reddedilir(self):
        def d(s, metin):
            s.olay(olaylar.onay_iste("a", "yaz", "x", {}, ["izin", "red"]))
            s.olay(olaylar.tur_bitti("tamam"))
        o = self.kur_fabrika(d)
        o.yonetici.gecici_tur(o.is_, "codex", "x")
        self.assertEqual(SahteSurucu.ornekler[-1].cevaplar, [("a", "red")])


if __name__ == "__main__":
    unittest.main()
