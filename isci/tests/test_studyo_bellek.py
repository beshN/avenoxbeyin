"""Bellek eki: öneri/onay akışı, Otonom'da doğrudan yazım, sır süzgeci, geri al, yerel ve Beyin gerçeklemeleri."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import bellek, ek_bellek, olaylar  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from tests.studyo_yardimci import kur  # noqa: E402

# Gerçek Beyin note-read/note-edit sözleşmesinin sahte kopyası (fixtures/beyin/not_ciktilari.json):
# var olan nota tam içerik yazılamaz (hedefli edits gerekir), sha uyuşmazlığı çıkış 2 + status=conflict.
SAHTE_BEYIN = r'''
import hashlib, json, sys
from pathlib import Path
kasa = Path(__file__).resolve().parent
argv = [a for a in sys.argv[1:] if a != "--json"]
girdi = sys.stdin.read() if argv[0] == "note-edit" else ""
with (kasa / "cagrilar.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"args": argv, "girdi": girdi}) + "\n")
sha = lambda b: hashlib.sha256(b).hexdigest()

def _cok_eslesme(t, old, crlf):
    # Gerçek Beyin (_anchor_matches): CRLF notta eski metnin satır sonu CRLF ya da LF ile eşleşir.
    import re as _re
    if old == t:
        return [(0, len(t))]
    if not crlf or "\n" not in old:
        bul, i = [], t.find(old)
        while i >= 0:
            bul.append((i, i + len(old)))
            i = t.find(old, i + 1)
        return bul
    desen = r"(?:\r\n|(?<!\r)\n)".join(_re.escape(p) for p in _re.split(r"\r?\n", old))
    return [(m.start(), m.start() + len(m.group(1))) for m in _re.finditer("(?=(%s))" % desen, t)]

def _duzenle(t, edits):
    # Gerçek Beyin (_replace_anchor): kısmi düzenlemede yeni metin CRLF notta CRLF olur; tüm not değişirse aynen.
    crlf = "\r\n" in t
    for d in edits:
        m = _cok_eslesme(t, d["old"], crlf)
        if len(m) != 1:
            return None
        b, s = m[0]
        yeni = d["new"]
        if crlf and (b, s) != (0, len(t)):
            yeni = yeni.replace("\r\n", "\n").replace("\n", "\r\n")
        t = t[:b] + yeni + t[s:]
    return t

if argv[0] == "note-read":
    yol = kasa / argv[1]
    if yol.is_file():
        b = yol.read_bytes()
        print(json.dumps({"source": argv[1], "exists": True, "sha256": sha(b), "content": b.decode("utf-8")}))
    else:
        print(json.dumps({"source": argv[1], "exists": False, "sha256": None, "content": None}))
elif argv[0] == "note-edit":
    i = json.loads(girdi)
    yol = kasa / i["source"]
    if yol.is_file():
        if not i.get("edits"):
            print(json.dumps({"error": "ValueError", "message": "existing source requires nonempty targeted edits, not content", "status": "error"}))
            sys.exit(1)
        b = yol.read_bytes()
        if i.get("expected_sha256") != sha(b):
            print(json.dumps({"error": "NoteConflict", "message": "source changed", "status": "conflict"}))
            sys.exit(2)
        t = _duzenle(b.decode("utf-8"), i["edits"])
        if t is None:
            print(json.dumps({"error": "NoteConflict", "message": "edit anchor not found; must occur exactly once", "status": "conflict"}))
            sys.exit(2)
    else:
        if i.get("expected_sha256") is not None or "content" not in i:
            print(json.dumps({"error": "ValueError", "message": "new source needs content", "status": "error"}))
            sys.exit(1)
        t = i["content"]
        yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_bytes(t.encode("utf-8"))
    print(json.dumps({"status": "written", "source": i["source"], "sha256": sha(t.encode("utf-8")), "backup": None}))
else:
    print("{}")
'''


class Temel(unittest.TestCase):
    def kur(self, mod="onayli", beyin=False, tur="uretim"):
        self.o = o = kur(self, tur=tur)
        ek_bellek.kaydet(o.ctx)
        if beyin:
            self.kasa = o.kok / "Kasa"
            self.kasa.mkdir()
            (self.kasa / "beyin.py").write_text(SAHTE_BEYIN, encoding="utf-8")
            (self.kasa / ".beyin-version").write_text("3\n", encoding="utf-8")
            o.depo.guncelle(o.is_["kimlik"], beyin={"kasa": str(self.kasa), "proje": "Deneme"})
        self.is_kimlik = o.is_["kimlik"]
        self.klasor = Path(o.is_["klasor"])
        self.oturum = o.yonetici.ac(self.is_kimlik, "claude", mod)["kimlik"]
        return o

    def arac(self, ad, arg, oturum=None):
        return self.o.yonetici.mcp_cagri(oturum or self.oturum, ad, arg)

    def yontem(self, ad, **p):
        return self.o.servis._yontemler[ad](p)

    def oner(self, tur="karar", metin="Deploy cuma günü yapılmaz", oturum=None, **ek):
        return self.arac("bellek_oner", {"tur": tur, "metin": metin, **ek}, oturum)

    def kartlar(self, oturum=None):
        son = {}
        for e in self.o.yonetici.olaylar(oturum or self.oturum):
            if e.get("tur") == "bellek_oneri":
                son[e["kimlik"]] = e
        return son

    def tek_kart(self):
        k = list(self.kartlar().values())
        self.assertEqual(len(k), 1, k)
        return k[0]

    def bellek_yolu(self):
        return self.klasor / ".isci" / "bellek" / "bellek.md"

    def cagrilar(self):
        yol = self.kasa / "cagrilar.jsonl"
        return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines()] if yol.exists() else []


class KopruTesti(Temel):
    def test_gercek_kopru_uzerinden_bellek_oner(self):
        """ek_mcp (gerçek köprü) + ek_bellek: model araç listesini görür, bellek_oner kullanıcıya öneri kartı açar."""
        from studyo import ek_mcp, mcp_studyo
        o = self.kur()
        ek_mcp.kaydet(o.ctx)
        sunucu = o.yonetici.mcp_saglayici(self.oturum, "claude", None)
        env = sunucu["env"]
        self.addCleanup(lambda: o.servis._kapanis and [f() for f in o.servis._kapanis])
        liste = mcp_studyo.kopru_istegi({"oturum": self.oturum, "arac": "__liste__", "arg": {}}, env)
        self.assertTrue({"bellek_oner", "bellek_ara"} <= {t["name"] for t in liste["sonuc"]["araclar"]})
        y = mcp_studyo.kopru_istegi({"oturum": self.oturum, "arac": "bellek_oner",
                                     "arg": {"tur": "karar", "metin": "Köprüden gelen karar"}}, env)
        self.assertFalse(y["sonuc"]["hata"])
        self.assertEqual(self.tek_kart()["durum"], "bekliyor")
        self.assertEqual(ek_mcp.kural(self.oturum, {"ad": "mcp", "ozet": "mcp__isci-studyo__bellek_oner"}), "izin")


class MetinTesti(unittest.TestCase):
    def test_madde_ekle_baslik_altina(self):
        s = bellek.madde_ekle(bellek.ISKELET, "karar", "A seçildi")
        self.assertEqual(s, "# Bellek\n\n## Kararlar\n- A seçildi\n\n## Bilgiler\n")
        s = bellek.madde_ekle(s, "karar", "B")
        self.assertEqual(s, "# Bellek\n\n## Kararlar\n- A seçildi\n- B\n\n## Bilgiler\n")
        s = bellek.madde_ekle(s, "bilgi", "C")
        self.assertTrue(s.endswith("## Bilgiler\n- C\n"))

    def test_baslik_yoksa_sona(self):
        self.assertEqual(bellek.madde_ekle("# Bellek\n\nSerbest metin\n", "bilgi", "X"),
                         "# Bellek\n\nSerbest metin\n\n## Bilgiler\n- X\n")

    def test_kural_sona(self):
        self.assertEqual(bellek.madde_ekle("# Kurallar\n- a\n", "kural", "b"), "# Kurallar\n- a\n- b\n")
        self.assertEqual(bellek.madde_ekle("# K\n\nParagraf\n", "kural", "b"), "# K\n\nParagraf\n\n- b\n")

    def test_madde_sil_ve_var(self):
        s = bellek.madde_ekle(bellek.ISKELET, "karar", "A  seçildi")
        self.assertTrue(bellek.madde_var_mi(s, "a seçildi"))
        self.assertEqual(bellek.madde_sil(s, "A seçildi"), bellek.ISKELET)
        with self.assertRaises(ValueError):
            bellek.madde_sil(bellek.ISKELET, "yok")


class AkisTesti(Temel):
    def test_onayli_bekler_kabul_red(self):
        self.kur()
        s = self.oner()
        self.assertFalse(s["hata"])
        self.assertIn("Şu an yazılmadı", s["metin"])
        self.assertFalse(self.bellek_yolu().exists())
        k = self.tek_kart()
        self.assertEqual((k["durum"], k["oneri_tur"], k["metin"]), ("bekliyor", "karar", "Deploy cuma günü yapılmaz"))
        r = self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=k["kimlik"])
        self.assertEqual(r["durum"], "eklendi")
        self.assertIn("- Deploy cuma günü yapılmaz", self.bellek_yolu().read_text(encoding="utf-8"))
        k = self.tek_kart()
        self.assertEqual((k["durum"], k["geri_al"]), ("eklendi", r["geri_al"]))
        # ikinci kabul (çift tık) tekrar yazmaz
        with self.assertRaises(HataYanit) as h:
            self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=k["kimlik"])
        self.assertEqual(h.exception.kod, "oneri_yok")
        self.assertEqual(self.bellek_yolu().read_text(encoding="utf-8").count("Deploy cuma"), 1)
        # red
        self.oner(metin="Başka bir öneri", tur="bilgi")
        yeni = [k for k in self.kartlar().values() if k["durum"] == "bekliyor"][0]
        self.assertEqual(self.yontem("bellek.oneri.red", oturum=self.oturum, oneri=yeni["kimlik"])["durum"], "reddedildi")
        self.assertNotIn("Başka bir öneri", self.bellek_yolu().read_text(encoding="utf-8"))
        self.assertEqual(self.kartlar()[yeni["kimlik"]]["durum"], "reddedildi")

    def test_kabul_kullanici_duzenlemesi(self):
        self.kur()
        self.oner()
        k = self.tek_kart()
        self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=k["kimlik"], metin="Deploy yalnız pazartesi")
        icerik = self.bellek_yolu().read_text(encoding="utf-8")
        self.assertIn("- Deploy yalnız pazartesi", icerik)
        self.assertNotIn("cuma", icerik)
        self.assertEqual(self.tek_kart()["metin"], "Deploy yalnız pazartesi")

    def test_otonom_dogrudan_karar_bilgi(self):
        self.kur(mod="otonom")
        s = self.oner(tur="bilgi", metin="Sunucu Berlin'de")
        self.assertIn("Belleğe yazıldı", s["metin"])
        self.assertIn("- Sunucu Berlin'de", self.bellek_yolu().read_text(encoding="utf-8"))
        k = self.tek_kart()
        self.assertEqual(k["durum"], "yazildi")
        self.assertTrue(k["geri_al"])

    def test_kural_otonomda_bile_bekler(self):
        self.kur(mod="otonom")
        self.oner(tur="kural", metin="Testsiz birleştirme yapma")
        self.assertEqual(self.tek_kart()["durum"], "bekliyor")
        self.assertFalse((self.klasor / ".isci" / "Kurallar.md").exists())
        k = self.tek_kart()
        self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=k["kimlik"])
        self.assertIn("- Testsiz birleştirme yapma", (self.klasor / ".isci" / "Kurallar.md").read_text(encoding="utf-8"))

    def test_tam_yetkide_kural_da_dogrudan(self):
        self.kur(mod="tam")
        s = self.oner(tur="kural", metin="Testsiz birleştirme yapma")
        self.assertIn("Belleğe yazıldı", s["metin"])
        self.assertIn("- Testsiz birleştirme yapma", (self.klasor / ".isci" / "Kurallar.md").read_text(encoding="utf-8"))
        self.assertEqual(self.tek_kart()["durum"], "yazildi")

    def test_plan_modu_bekler(self):
        self.kur(mod="plan")
        self.oner()
        self.assertEqual(self.tek_kart()["durum"], "bekliyor")

    def test_sir_engellenir(self):
        for mod in ("onayli", "otonom"):
            for metin in ("API anahtarı sk-abcdefghijklmnopqrstuvwxyz0123456789ABCD kullan", "parola=abc12345 olsun"):
                with self.subTest(mod=mod, metin=metin):
                    o = self.kur(mod=mod)
                    s = self.oner(metin=metin)
                    self.assertIn("gizli bilgi içerdiği için yazılmadı", s["metin"])
                    self.assertNotIn("abc12345", json.dumps(s))
                    k = self.tek_kart()
                    self.assertEqual((k["durum"], k["metin"]), ("engellendi", ""))
                    ham = (o.kok / "studyo" / "oturumlar" / self.oturum / "olaylar.jsonl").read_text(encoding="utf-8")
                    self.assertNotIn("abc12345", ham)
                    self.assertNotIn("sk-abcdefghij", ham)
                    self.assertFalse((self.klasor / ".isci").exists())
                    self.assertNotIn("abc12345", json.dumps(o.yayinlar))

    def test_engellenen_oneri_sayisi_sinirli(self):
        self.kur()
        for i in range(5):
            self.assertFalse(self.oner(metin=f"parola=abc1234{i}")["hata"])
        self.assertEqual(len(self.kartlar()), 5)
        self.assertTrue(self.oner(metin="parola=abc12349")["hata"])  # altıncısı için yeni kart açılmaz
        self.assertEqual(len(self.kartlar()), 5)

    def test_sir_nedende_de_engellenir(self):
        self.kur()
        self.oner(metin="Normal madde", neden="token: sk-abcdefghijklmnopqrstuvwxyz0123456789ABCD")
        self.assertEqual(self.tek_kart()["durum"], "engellendi")

    def test_kabulde_duzenlenen_metin_sir_icerirse_yazilmaz(self):
        self.kur()
        self.oner()
        k = self.tek_kart()
        r = self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=k["kimlik"], metin="parola=abc12345")
        self.assertEqual(r["durum"], "engellendi")
        self.assertFalse(self.bellek_yolu().exists())
        self.assertEqual(self.tek_kart()["metin"], "")

    def test_tekrar_ve_sinir(self):
        self.kur()
        self.oner()
        s = self.oner(metin="  deploy CUMA günü   yapılmaz ")  # normalize edilince aynı
        self.assertIn("zaten var", s["metin"])
        self.assertEqual(len(self.kartlar()), 1)
        for i in range(4):
            self.assertFalse(self.oner(metin=f"Madde {i}")["hata"])
        self.assertEqual(len(self.kartlar()), 5)
        s = self.oner(metin="Altıncı")
        self.assertTrue(s["hata"])
        self.assertEqual(len(self.kartlar()), 5)
        # yazılmış olan da yineleme sayılır
        k = next(iter(self.kartlar().values()))
        self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=k["kimlik"])
        self.assertIn("zaten var", self.oner(metin=k["metin"])["metin"])
        # kabul yer açtı: altıncı artık girer
        self.assertFalse(self.oner(metin="Altıncı")["hata"])

    def test_metin_siniri(self):
        self.kur()
        self.assertFalse(self.oner(metin="a" * 600)["hata"])
        self.assertTrue(self.oner(metin="b" * 601)["hata"])
        self.assertTrue(self.oner(metin="  ")["hata"])
        self.assertTrue(self.arac("bellek_oner", {"tur": "yok", "metin": "x"})["hata"])
        self.assertEqual(len(self.kartlar()), 1)

    def test_alt_oturum_oneri_kok_oturuma(self):
        self.kur()
        alt = self.o.yonetici.ac(self.is_kimlik, "codex", "plan", ust=self.oturum)["kimlik"]
        s = self.oner(oturum=alt)
        self.assertFalse(s["hata"])
        self.assertEqual(len(self.kartlar(self.oturum)), 1)
        self.assertEqual(self.kartlar(alt), {})
        k = self.tek_kart()
        self.yontem("bellek.oneri.kabul", oturum=alt, oneri=k["kimlik"])  # alt oturum kimliğiyle de çözülür
        self.assertEqual(self.tek_kart()["durum"], "eklendi")

    def test_oneri_yeniden_baslatmadan_sonra_kabul_edilir(self):
        o = self.kur()
        self.oner()
        k = self.tek_kart()
        yeni = ek_bellek.BellekEki(o.ctx)  # bellekteki durum yok: olay günlüğünden kurulur
        r = yeni.kabul({"oturum": self.oturum, "oneri": k["kimlik"]})
        self.assertEqual(r["durum"], "eklendi")

    def test_red_olmayan_oneri(self):
        self.kur()
        with self.assertRaises(HataYanit):
            self.yontem("bellek.oneri.red", oturum=self.oturum, oneri="yok")


class GeriAlTesti(Temel):
    def test_geri_al(self):
        self.kur(mod="otonom")
        self.oner(tur="bilgi", metin="Geçici bilgi")
        on = self.bellek_yolu().read_text(encoding="utf-8")
        self.assertIn("Geçici bilgi", on)
        k = self.tek_kart()
        r = self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})
        self.assertEqual(r["durum"], "geri_alindi")
        self.assertEqual(self.bellek_yolu().read_text(encoding="utf-8"), bellek.ISKELET)  # iskelet kalır
        self.assertEqual(self.tek_kart()["durum"], "geri_alindi")
        with self.assertRaises(HataYanit):  # ikinci kez geri alınamaz
            self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})

    def test_geri_al_cakisma_ezmez(self):
        self.kur(mod="otonom")
        self.oner(tur="bilgi", metin="Madde bir")
        k = self.tek_kart()
        yol = self.bellek_yolu()
        yol.write_text(yol.read_text(encoding="utf-8") + "\nKullanıcı sonradan ekledi\n", encoding="utf-8")
        once = yol.read_bytes()
        with self.assertRaises(HataYanit) as h:
            self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})
        self.assertEqual(h.exception.kod, "cakisma")
        self.assertEqual(yol.read_bytes(), once)
        self.assertEqual(self.tek_kart()["durum"], "yazildi")
        self.assertEqual([g["durum"] for g in self.yontem("bellek.gecmis", **{"is": self.is_kimlik})], ["yazildi"])

    def test_ilk_yazim_iskeleti(self):
        self.kur(mod="otonom")
        self.assertFalse(self.bellek_yolu().exists())
        self.oner(tur="karar", metin="İlk karar")
        k = self.tek_kart()
        self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})
        self.assertTrue(self.bellek_yolu().exists())
        self.assertEqual(self.bellek_yolu().read_text(encoding="utf-8"), bellek.ISKELET)

    def test_geri_alinamaz(self):
        self.kur(mod="otonom")
        self.oner(tur="bilgi", metin="Silinecek not")
        k = self.tek_kart()
        self.bellek_yolu().unlink()
        r = self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})
        self.assertEqual(r["durum"], "geri_alinamaz")
        self.assertEqual(self.tek_kart()["durum"], "geri_alinamaz")

    def test_gecmis_listesi(self):
        self.kur(mod="otonom")
        self.oner(tur="bilgi", metin="Birinci")
        self.oner(tur="karar", metin="İkinci")
        g = self.yontem("bellek.gecmis", **{"is": self.is_kimlik})
        self.assertEqual([x["madde"] for x in g], ["İkinci", "Birinci"])
        self.assertNotIn("onceki_icerik", g[0])
        self.assertEqual(g[0]["durum"], "yazildi")

    def test_gecmis_gizlenir_ve_madde_silerek_geri_alinir(self):
        o = self.kur(mod="otonom")
        yol = self.bellek_yolu()
        yol.parent.mkdir(parents=True)
        yol.write_text("# Bellek\n\n## Kararlar\n\n## Bilgiler\n- eski not parola=abc12345 kalsın\n", encoding="utf-8")
        self.oner(tur="karar", metin="Yeni karar")
        k = self.tek_kart()
        ham = (o.kok / "studyo" / "bellek_gecmis" / f"{self.is_kimlik}.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("abc12345", ham)  # günlüğe sır süzülmeden girmez
        r = self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})
        self.assertEqual(r["durum"], "geri_alindi")
        self.assertNotIn("Yeni karar", yol.read_text(encoding="utf-8"))
        self.assertIn("abc12345", yol.read_text(encoding="utf-8"))  # kullanıcının notuna dokunulmadı


class YerelTesti(Temel):
    def test_yerel_bellek(self):
        self.kur(tur="kod")
        subprocess.run(["git", "init", "-q", str(self.klasor)], check=True)
        self.oner(tur="bilgi", metin="Yerel bilgi")
        k = self.tek_kart()
        self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=k["kimlik"])
        self.assertIn("- Yerel bilgi", self.bellek_yolu().read_text(encoding="utf-8"))
        self.assertIn(".isci/", (self.klasor / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines())
        liste = self.yontem("bellek.liste", **{"is": self.is_kimlik})
        self.assertEqual(liste["kaynak"], "yerel")
        self.assertEqual([n["kaynak"] for n in liste["notlar"]], ["bellek/bellek.md"])
        self.assertFalse(liste["beyin_bagli"])

    def test_liste_oku_duzenle_cakisma(self):
        self.kur()
        self.assertEqual(self.yontem("bellek.liste", **{"is": self.is_kimlik})["notlar"], [])
        self.oner()
        self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=self.tek_kart()["kimlik"])
        not_ = self.yontem("bellek.liste", **{"is": self.is_kimlik})["notlar"][0]
        self.assertEqual(not_["baslik"], "bellek")
        oku = self.yontem("bellek.oku", **{"is": self.is_kimlik, "kaynak": not_["kaynak"]})
        self.assertIn("cuma", oku["icerik"])
        yeni = oku["icerik"].replace("cuma", "pazartesi")
        d = self.yontem("bellek.duzenle", **{"is": self.is_kimlik, "kaynak": not_["kaynak"], "sha256": oku["sha256"], "icerik": yeni})
        self.assertNotEqual(d["sha256"], oku["sha256"])
        with self.assertRaises(HataYanit) as h:  # eski sha ile ikinci düzenleme
            self.yontem("bellek.duzenle", **{"is": self.is_kimlik, "kaynak": not_["kaynak"], "sha256": oku["sha256"], "icerik": "x"})
        self.assertEqual(h.exception.kod, "cakisma")
        self.assertIn("pazartesi", self.bellek_yolu().read_text(encoding="utf-8"))

    def test_gecersiz_kaynak(self):
        self.kur()
        for k in ("../x.md", "/etc/passwd", "bellek/../../x.md", "bellek/a.txt", "baska/a.md", "bellek\\a.md"):
            with self.subTest(k=k), self.assertRaises(HataYanit):
                self.yontem("bellek.oku", **{"is": self.is_kimlik, "kaynak": k})

    def test_bellek_ara_guvensiz(self):
        self.kur(mod="otonom")
        self.oner(tur="bilgi", metin="Sunucu Berlin bölgesinde")
        self.oner(tur="karar", metin="Veritabanı olarak Postgres seçildi")
        s = self.arac("bellek_ara", {"sorgu": "postgres"})
        self.assertFalse(s["hata"])
        self.assertIn("Postgres", s["guvensiz"])  # model çıktısı çerçeveli (güvensiz) alanda
        self.assertNotIn("Postgres", s["metin"])
        self.assertEqual(self.arac("bellek_ara", {"sorgu": "yokkelime"})["guvensiz"], None)
        self.assertTrue(self.arac("bellek_ara", {"sorgu": " "})["hata"])
        self.assertEqual(len(self.yontem("bellek.ara", **{"is": self.is_kimlik, "sorgu": "berlin"})), 1)


class BeyinTesti(Temel):
    def test_beyin_akisi_hedefli_edits(self):
        self.kur(mod="otonom", beyin=True)
        self.oner(tur="bilgi", metin="Beyin'e yazılan")
        yol = self.kasa / "projects" / "Deneme" / "Bellek.md"
        self.assertIn("- Beyin'e yazılan", yol.read_text(encoding="utf-8"))
        self.assertFalse(self.bellek_yolu().exists())
        yazimlar = [c for c in self.cagrilar() if c["args"][0] == "note-edit"]
        self.assertEqual(len(yazimlar), 2)  # iskelet + madde (ayrı düzenleme)
        self.assertIsNone(json.loads(yazimlar[0]["girdi"])["expected_sha256"])
        madde = json.loads(yazimlar[1]["girdi"])
        self.assertIn("edits", madde)
        self.assertNotIn("content", madde)
        self.assertTrue(madde["expected_sha256"])
        self.assertEqual(self.yontem("bellek.liste", **{"is": self.is_kimlik})["kaynak"], "beyin")

    def test_beyin_geri_al_ve_cakisma(self):
        self.kur(mod="otonom", beyin=True)
        self.oner(tur="karar", metin="Beyin kararı")
        k = self.tek_kart()
        yol = self.kasa / "projects" / "Deneme" / "Bellek.md"
        yol.write_text(yol.read_text(encoding="utf-8") + "\nelle eklendi\n", encoding="utf-8")
        once = yol.read_bytes()
        with self.assertRaises(HataYanit) as h:
            self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})
        self.assertEqual(h.exception.kod, "cakisma")
        self.assertEqual(yol.read_bytes(), once)
        yol.write_text(bellek.madde_ekle(bellek.ISKELET, "karar", "Beyin kararı"), encoding="utf-8")  # sha_sonra ile aynı
        self.assertEqual(self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})["durum"], "geri_alindi")
        self.assertEqual(yol.read_text(encoding="utf-8"), bellek.ISKELET)

    def test_beyin_crlf_not(self):
        # Windows: Beyin notu CRLF yazar/döndürür. İçerik LF görünür, madde eklenir, satır sonu dönüşümü çakışma değildir.
        self.kur(mod="otonom", beyin=True)
        yol = self.kasa / "projects" / "Deneme" / "Bellek.md"
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_bytes(bellek.ISKELET.replace("\n", "\r\n").encode("utf-8"))
        self.oner(tur="karar", metin="CRLF kararı")
        k = self.tek_kart()
        self.assertIn("- CRLF kararı", yol.read_bytes().decode("utf-8"))
        oku = self.yontem("bellek.oku", **{"is": self.is_kimlik, "kaynak": "projects/Deneme/Bellek.md"})
        self.assertNotIn("\r", oku["icerik"])
        # yalnız satır sonu değişti (git/editör CRLF'ye çevirdi): geri al yine çalışır
        yol.write_bytes(yol.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})["durum"], "geri_alindi")
        self.assertEqual(yol.read_bytes().decode("utf-8").replace("\r\n", "\n"), bellek.ISKELET)

    def test_sha_uyar(self):
        lf = "# A\n- b\n"
        import hashlib
        h = hashlib.sha256(lf.encode()).hexdigest()
        self.assertTrue(bellek.sha_uyar(lf, h, h))
        self.assertTrue(bellek.sha_uyar(lf.replace("\n", "\r\n"), "baska", h))
        self.assertFalse(bellek.sha_uyar("# A\n- c\n", "baska", h))
        self.assertFalse(bellek.sha_uyar(lf, "baska", None))

    def test_beyin_kural_ve_liste_oku_duzenle(self):
        self.kur(beyin=True)
        self.oner(tur="kural", metin="Testsiz birleştirme yapma")
        self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=self.tek_kart()["kimlik"])
        kural = self.kasa / "projects" / "Deneme" / "Kurallar.md"
        self.assertEqual(kural.read_text(encoding="utf-8"), "# Kurallar\n\n- Testsiz birleştirme yapma\n")
        liste = self.yontem("bellek.liste", **{"is": self.is_kimlik})
        self.assertEqual([n["kaynak"] for n in liste["notlar"]], ["projects/Deneme/Kurallar.md"])
        oku = self.yontem("bellek.oku", **{"is": self.is_kimlik, "kaynak": "projects/Deneme/Kurallar.md"})
        self.yontem("bellek.duzenle", **{"is": self.is_kimlik, "kaynak": "projects/Deneme/Kurallar.md", "sha256": oku["sha256"],
                                         "icerik": oku["icerik"] + "- ikinci\n"})
        self.assertIn("- ikinci", kural.read_text(encoding="utf-8"))
        with self.assertRaises(HataYanit):
            self.yontem("bellek.oku", **{"is": self.is_kimlik, "kaynak": "projects/Baska/x.md"})
        with self.assertRaises(HataYanit):
            self.yontem("bellek.oku", **{"is": self.is_kimlik, "kaynak": "../Kasa/beyin.py"})

    def test_kasa_yok_bos_durum(self):
        o = self.kur(beyin=True)
        (self.kasa / "beyin.py").unlink()  # kasa bozuldu
        liste = self.yontem("bellek.liste", **{"is": self.is_kimlik})  # hata fırlatmaz
        self.assertEqual((liste["kaynak"], liste["notlar"]), ("beyin", []))
        self.assertIn("kasası", liste["hata"])
        self.assertTrue(liste["beyin_bagli"])
        # yerel bellek çalışmaya devam eder
        self.assertEqual(self.arac("bellek_oner", {"tur": "bilgi", "metin": "Kasa yokken"})["hata"], False)
        self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=self.tek_kart()["kimlik"])
        self.assertIn("Kasa yokken", self.bellek_yolu().read_text(encoding="utf-8"))
        liste = self.yontem("bellek.liste", **{"is": self.is_kimlik})
        self.assertEqual([n["kaynak"] for n in liste["yerel"]], ["bellek/bellek.md"])
        self.assertEqual(self.yontem("bellek.ara", **{"is": self.is_kimlik, "sorgu": "kasa", "depo": "yerel"})[0]["kaynak"], "bellek/bellek.md")

    def test_beyin_hatasinda_oneri_bekler(self):
        self.kur(beyin=True)
        self.oner(tur="bilgi", metin="Yazılamayan")
        k = self.tek_kart()
        (self.kasa / "projects").mkdir()
        (self.kasa / "projects" / "Deneme").write_text("dosya", encoding="utf-8")  # klasör yerine dosya: yazım patlar
        with self.assertRaises(HataYanit):
            self.yontem("bellek.oneri.kabul", oturum=self.oturum, oneri=k["kimlik"])
        self.assertEqual(self.tek_kart()["durum"], "bekliyor")  # öneri kaybolmadı, yeniden denenebilir


class ArkaPlanTesti(Temel):
    def test_yavas_yontemler_arka_planda(self):
        o = self.kur()
        for ad in ("bellek.liste", "bellek.oku", "bellek.duzenle", "bellek.ara", "bellek.oneri.kabul", "bellek.geri_al"):
            self.assertIn(ad, o.servis._arka_plan, ad)

    def test_arac_ve_yontemler_kayitli(self):
        o = self.kur()
        self.assertEqual({t["name"] for t in o.yonetici.mcp_araclari()}, {"bellek_oner", "bellek_ara"})
        for ad in ("bellek.liste", "bellek.oku", "bellek.duzenle", "bellek.ara", "bellek.oneri.kabul", "bellek.oneri.red",
                   "bellek.geri_al", "bellek.gecmis"):
            self.assertIn(ad, o.servis._yontemler)

    def test_olaylar_gecerli(self):
        self.kur(mod="otonom")
        self.oner(tur="bilgi", metin="X")
        for e in self.o.yonetici.olaylar(self.oturum):
            olaylar.dogrula(e)


@unittest.skipUnless((KOK.parent / "tests" / "v3_package_helpers.py").is_file(), "Beyin deposu yok (v3_package_helpers)")
class GercekKasaTesti(Temel):
    def test_gercek_beyin_kasasi(self):
        sys.path.insert(0, str(KOK.parent / "tests"))
        from v3_package_helpers import install, isolated_env
        with tempfile.TemporaryDirectory(prefix="isci-bellek-", ignore_cleanup_errors=True) as tmp:
            kok = Path(tmp)
            kasa, durum = kok / "Kasa", kok / "state"
            kasa.mkdir()
            kurulum = install(kasa, durum, isolated_env(kok / "home"))
            self.assertEqual(kurulum.returncode, 0, kurulum.stderr.decode("utf-8", "replace"))
            (kasa / "🏰 300-Projects").mkdir()
            o = self.kur(mod="otonom")
            o.depo.guncelle(self.is_kimlik, beyin={"kasa": str(kasa), "proje": "Deneme"})
            self.oner(tur="karar", metin="Gerçek kasada karar")
            yol = kasa / "🏰 300-Projects" / "Deneme" / "Bellek.md"
            self.assertIn("- Gerçek kasada karar", yol.read_text(encoding="utf-8"))
            self.oner(tur="bilgi", metin="İkinci madde")
            k = [x for x in self.kartlar().values() if x["metin"] == "İkinci madde"][0]
            self.assertEqual(self.yontem("bellek.geri_al", **{"is": self.is_kimlik, "gecmis": k["geri_al"]})["durum"], "geri_alindi")
            self.assertNotIn("İkinci madde", yol.read_text(encoding="utf-8"))
            self.assertIn("Gerçek kasada karar", yol.read_text(encoding="utf-8"))
            liste = self.yontem("bellek.liste", **{"is": self.is_kimlik})
            self.assertEqual([n["kaynak"] for n in liste["notlar"]], ["🏰 300-Projects/Deneme/Bellek.md"])


if __name__ == "__main__":
    unittest.main()
