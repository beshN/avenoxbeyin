"""Stüdyo Faz 2 / Task 8: Beyin ekranları (Kokpit, Görevler, Arama, Gözden geçir) ve Kurallar düzenleyici.

Sahte kasa: `beyin.py` betiği fixtures/beyin/*.json (gerçek Beyin çıktıları) ile yanıt verir.
Gerçek Beyin kasası testi (BeyinBagliTesti) geçici kasa kurar; kullanıcının kasasına dokunmaz.
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import ek_beyin  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from tests.studyo_yardimci import kur  # noqa: E402

FIX = KOK / "tests" / "fixtures" / "beyin"
_BEYIN_TESTLERI = KOK.parent / "tests"

_SAHTE_BETIK = r'''
import hashlib, json, sys
from pathlib import Path
kasa = Path(__file__).resolve().parent
fix = Path(%r)
a = sys.argv[1:]
if a and a[0] == "--json":
    a = a[1:]
komut = a[0]
girdi = sys.stdin.read() if "-" in a else ""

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
    return [(m.start(), m.start() + len(m.group(1))) for m in _re.finditer("(?=(%%s))" %% desen, t)]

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

def cik(veri, kod=0):
    sys.stdout.write(json.dumps(veri, ensure_ascii=False))
    sys.exit(kod)

def fx(ad):
    ozel = kasa / ("_" + ad + ".json")
    return json.loads((ozel if ozel.exists() else fix / (ad + ".json")).read_text(encoding="utf-8"))

def gorev_oku(yol):
    ham = yol.read_text(encoding="utf-8")
    bas, gov = ham[4:].split("\n---\n", 1)
    return json.loads(bas), gov

if komut == "doctor":
    cik(fx("doctor"))
elif komut == "triage":
    cik(fx("triage"))
elif komut == "context":
    cik(fx("context"))
elif komut == "task-create":
    p = json.loads(girdi)
    yol = kasa / p["source"]
    yol.parent.mkdir(parents=True, exist_ok=True)
    meta = dict(p["metadata"], revision=1, kind="task")
    yol.write_text("---\n" + json.dumps(meta, ensure_ascii=False) + "\n---\n" + p["text"], encoding="utf-8")
    cik(dict(meta, source=p["source"], text=p["text"]))
elif komut == "history":
    for yol in (kasa / "tasks").glob("*.md"):
        meta, _ = gorev_oku(yol)
        if meta["id"] == a[1]:
            cik([{"record": dict(meta, source="tasks/" + yol.name)}])
    cik({"error": "KeyError", "message": a[1]}, 1)
elif komut == "task-update":
    p = json.loads(girdi)
    for yol in (kasa / "tasks").glob("*.md"):
        meta, gov = gorev_oku(yol)
        if meta["id"] == p["id"]:
            if meta["revision"] != p["expected_revision"]:
                cik({"error": "RevisionConflict", "message": "revision conflict"}, 1)
            meta.update(p["changes"])
            meta["revision"] += 1
            yol.write_text("---\n" + json.dumps(meta, ensure_ascii=False) + "\n---\n" + gov, encoding="utf-8")
            cik(dict(meta, source="tasks/" + yol.name, text=gov))
    cik({"error": "KeyError", "message": p["id"]}, 1)
elif komut == "note-read":
    yol = kasa / a[1]
    if not yol.is_file():
        cik({"source": a[1], "exists": False, "sha256": None, "content": None})
    ham = yol.read_bytes()
    cik({"source": a[1], "exists": True, "sha256": hashlib.sha256(ham).hexdigest(), "content": ham.decode("utf-8")})
elif komut == "note-edit":
    p = json.loads(girdi)
    yol = kasa / p["source"]
    if yol.is_file():
        ham = yol.read_bytes()
        if p.get("expected_sha256") != hashlib.sha256(ham).hexdigest():
            cik({"error": "NoteConflict", "message": "source changed; note-read again", "status": "conflict"}, 2)
        metin = _duzenle(ham.decode("utf-8"), p["edits"])
        if metin is None:
            cik({"error": "NoteConflict", "message": "edit anchor not found", "status": "conflict"}, 2)
    else:
        if p.get("expected_sha256") is not None:
            cik({"error": "NoteConflict", "message": "missing", "status": "conflict"}, 2)
        metin = p["content"]
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_bytes(metin.encode("utf-8"))  # gerçek Beyin gibi bayt yazar: satır sonları çevrilmez
    cik({"status": "written", "source": p["source"], "sha256": hashlib.sha256(metin.encode("utf-8")).hexdigest()})
cik({"error": "ValueError", "message": "bilinmeyen komut " + komut}, 1)
'''

_BOZUK_BETIK = "import sys; sys.stderr.write('bozuk kasa'); sys.exit(1)\n"


def fixture(ad):
    return json.loads((FIX / f"{ad}.json").read_text(encoding="utf-8"))


def sahte_kasa(kok: Path, betik=None) -> Path:
    kasa = kok / "Kasa"
    kasa.mkdir()
    (kasa / ".beyin-version").write_text("3.0.0", encoding="utf-8")
    (kasa / "beyin.py").write_text(betik or (_SAHTE_BETIK % str(FIX)), encoding="utf-8")
    return kasa


class Temel(unittest.TestCase):
    def kur(self, *, kasa=True, betik=None, beyin_bagli=True):
        self.o = kur(self, tur="kod")
        self.kasa = sahte_kasa(self.o.kok, betik) if kasa else None
        # Kullanıcının gerçek kasasına/ayarına düşmesin: kasa yoksa var olmayan bir yol göster.
        yol = str(self.kasa) if kasa else str(self.o.kok / "yok-kasa")
        yama = mock.patch.dict(os.environ, {"ISCI_YONET_KASA": yol, "BEYIN_VAULT": ""})
        yama.start()
        self.addCleanup(yama.stop)
        if kasa and beyin_bagli:
            self.is_ = self.o.depo.guncelle(self.o.is_["kimlik"], beyin={"kasa": str(self.kasa), "proje": "Uygulama"})
        else:
            self.is_ = self.o.depo.al(self.o.is_["kimlik"])
        ek_beyin.kaydet(self.o.ctx)
        return self.o

    def cagir(self, ad, **p):
        return self.o.servis._yontemler[ad](p)


class KokpitTesti(Temel):
    def test_kokpit_ozeti(self):
        self.kur()
        r = self.cagir("beyin.kokpit", **{"is": self.is_["kimlik"]})
        self.assertTrue(r["bagli"])
        self.assertEqual(r["kasa"], str(self.kasa))
        self.assertIsNone(r["hata"])
        self.assertEqual(r["durum"], "iyi")
        self.assertEqual(r["bekleyen_olay"], 0)
        self.assertEqual(r["gorev_sorunu"], 0)
        self.assertEqual(r["hafiza_tasmasi"], [])
        self.assertEqual(r["guncelleme"], "unknown")
        self.assertEqual(r["gelen_kutusu"], 0)
        self.assertEqual(r["eskimis_gorev"], 0)
        self.assertTrue(r["oneriler"])
        self.assertIsInstance(r["maddeler"], list)

    def test_kokpit_dikkat_ve_sorun(self):
        self.kur()
        d = fixture("doctor")
        d["pending_events"] = 3
        d["task_completion"]["strict_issue_count"] = 2
        d["task_completion"]["strict_issues"] = [{"id": "t-1"}, {"id": "t-2"}]
        d["companion_hygiene"]["over_limit"] = ["Threads.md"]
        d["updates"] = {"status": "available"}
        (self.kasa / "_doctor.json").write_text(json.dumps(d), encoding="utf-8")
        t = fixture("triage")
        t["tasks"]["stale_count"] = 4
        t["inbox"]["count"] = 2
        (self.kasa / "_triage.json").write_text(json.dumps(t), encoding="utf-8")
        r = self.cagir("beyin.kokpit", **{})
        self.assertEqual(r["durum"], "dikkat")
        self.assertEqual(r["bekleyen_olay"], 3)
        self.assertEqual(r["gorev_sorunu"], 2)
        self.assertEqual(r["hafiza_tasmasi"], ["Threads.md"])
        self.assertEqual(r["guncelleme"], "available")
        self.assertEqual(r["eskimis_gorev"], 4)
        self.assertEqual(r["gelen_kutusu"], 2)
        adlar = {m["ad"]: m for m in r["maddeler"]}
        self.assertEqual(adlar["bekleyen_olay"]["durum"], "dikkat")

    def test_kokpit_triage_hatasi_kismi(self):
        self.kur()
        (self.kasa / "_triage.json").write_text("bozuk json", encoding="utf-8")
        r = self.cagir("beyin.kokpit", **{})
        self.assertTrue(r["bagli"])
        self.assertTrue(r["hata"])

    def test_durum(self):
        self.kur()
        r = self.cagir("beyin.durum", **{"is": self.is_["kimlik"]})
        self.assertEqual(r, {"kasa": str(self.kasa), "bagli": True, "proje": "Uygulama", "hata": None})


class GorevTesti(Temel):
    def test_gorev_olustur_ve_durum(self):
        self.kur()
        r = self.cagir("beyin.gorev_olustur", **{"is": self.is_["kimlik"], "baslik": "Raporu hazırla", "aciklama": "Cuma'ya kadar."})
        self.assertIsNone(r["hata"])
        g = r["gorev"]
        self.assertEqual((g["baslik"], g["durum"], g["proje"]), ("Raporu hazırla", "active", "Uygulama"))
        self.assertTrue((self.kasa / "tasks").is_dir())
        liste = self.cagir("beyin.gorevler", **{"is": self.is_["kimlik"]})
        self.assertEqual([x["baslik"] for x in liste["gorevler"]], ["Raporu hazırla"])
        self.assertIn("Cuma", liste["gorevler"][0]["aciklama"])
        r2 = self.cagir("beyin.gorev_durum", **{"is": self.is_["kimlik"], "id": g["id"], "durum": "done"})
        self.assertIsNone(r2["hata"])
        self.assertEqual(r2["gorev"]["durum"], "done")
        self.assertEqual(self.cagir("beyin.gorevler", **{})["gorevler"][0]["durum"], "done")

    def test_ayni_baslik_iki_gorev(self):
        self.kur()
        a = self.cagir("beyin.gorev_olustur", baslik="Aynı", aciklama="")["gorev"]
        b = self.cagir("beyin.gorev_olustur", baslik="Aynı", aciklama="")["gorev"]
        self.assertNotEqual(a["id"], b["id"])
        self.assertNotEqual(a["kaynak"], b["kaynak"])
        self.assertEqual(len(self.cagir("beyin.gorevler", **{})["gorevler"]), 2)

    def test_gecersiz_girdi(self):
        self.kur()
        with self.assertRaises(HataYanit):
            self.cagir("beyin.gorev_olustur", baslik="   ")
        with self.assertRaises(HataYanit):
            self.cagir("beyin.gorev_durum", id="t-1", durum="yok-durum")
        with self.assertRaises(HataYanit):
            self.cagir("beyin.gorev_durum", id="../x", durum="done")

    def test_gorev_listesi_proje_suzgeci_ve_siralama(self):
        self.kur()
        (self.kasa / "tasks").mkdir()
        def yaz(ad, **meta):
            m = {"id": ad, "status": "active", "owner": "x", "revision": 1, "kind": "task"}
            m.update(meta)
            (self.kasa / "tasks" / f"{ad}.md").write_text(
                "---\n" + json.dumps(m, ensure_ascii=False) + "\n---\n# Başlık " + ad + "\n\nGövde\n", encoding="utf-8")
        yaz("a", project="Uygulama", status="done")
        yaz("b", project="Uygulama", status="blocked")
        yaz("c", project="Başka")
        yaz("d", project="Uygulama", status="active", updated_at="2026-01-01")
        liste = self.cagir("beyin.gorevler", **{"is": self.is_["kimlik"]})["gorevler"]
        self.assertEqual([g["id"] for g in liste], ["d", "b", "a"])  # aktif, engelli, bitmiş; başka proje yok
        hepsi = self.cagir("beyin.gorevler", **{"is": self.is_["kimlik"], "hepsi": True})["gorevler"]
        self.assertEqual(len(hepsi), 4)

    def test_bozuk_gorev_dosyasi_atlanir(self):
        self.kur()
        (self.kasa / "tasks").mkdir()
        (self.kasa / "tasks" / "bozuk.md").write_text("---\n{yok\n---\nx", encoding="utf-8")
        (self.kasa / "tasks" / "metinsiz.md").write_text("sadece metin", encoding="utf-8")
        r = self.cagir("beyin.gorevler", **{})
        self.assertEqual(r["gorevler"], [])
        self.assertIsNone(r["hata"])

    def test_surum_cakismasi_hata_alani(self):
        self.kur()
        g = self.cagir("beyin.gorev_olustur", baslik="X")["gorev"]
        # Başkası araya girip revizyonu artırdı: sahte kasa history'si eski revizyonu verirse çakışır.
        yol = next((self.kasa / "tasks").glob("*.md"))
        ham = yol.read_text(encoding="utf-8")
        with mock.patch.object(ek_beyin, "_revizyon_oku", return_value=(0, None)):
            r = self.cagir("beyin.gorev_durum", id=g["id"], durum="done")
        self.assertTrue(r["hata"])
        self.assertTrue(r["cakisma"])
        self.assertEqual(yol.read_text(encoding="utf-8"), ham)

    def test_aciklama_sir_suzulur(self):
        self.kur()
        self.cagir("beyin.gorev_olustur", baslik="K", aciklama="anahtar sk-ant-api03-" + "A" * 40)
        g = self.cagir("beyin.gorevler", **{})["gorevler"][0]
        self.assertNotIn("A" * 40, g["aciklama"])


class AramaTesti(Temel):
    def test_arama_sonucu_bicimi(self):
        self.kur()
        r = self.cagir("beyin.ara", sorgu="Mimari")
        self.assertIsNone(r["hata"])
        self.assertFalse(r["bos"])
        s = r["sonuclar"][0]
        self.assertEqual(s["baslik"], "Mimari kararı")
        self.assertIn("SQLite", s["parca"])
        self.assertEqual(s["kaynak"], "🏰 300-Projects/Uygulama/Mimari kararı.md")
        self.assertNotIn("score", s)

    def test_bos_sorgu(self):
        self.kur()
        with self.assertRaises(HataYanit):
            self.cagir("beyin.ara", sorgu="  ")

    def test_sonuc_yok_bos(self):
        self.kur()
        (self.kasa / "_context.json").write_text(json.dumps({"records": [], "abstained": True}), encoding="utf-8")
        r = self.cagir("beyin.ara", sorgu="yok")
        self.assertTrue(r["bos"])
        self.assertEqual(r["sonuclar"], [])

    def test_proje_siniri_istege_bagli(self):
        self.kur()
        cagrilar = []
        asil = ek_beyin._cagir

        def kayit(kasa, args, girdi=None, sure=120):
            cagrilar.append(list(args))
            return asil(kasa, args, girdi, sure)
        with mock.patch.object(ek_beyin, "_cagir", kayit):
            self.cagir("beyin.ara", **{"is": self.is_["kimlik"], "sorgu": "Mimari"})
            self.cagir("beyin.ara", **{"is": self.is_["kimlik"], "sorgu": "Mimari", "proje_sinirla": True})
        self.assertNotIn("--project", cagrilar[0])
        self.assertEqual(cagrilar[1][cagrilar[1].index("--project") + 1], "Uygulama")


class GozdenGecirTesti(Temel):
    def test_gozden_gecir(self):
        self.kur()
        t = fixture("triage")
        t["tasks"]["stale_tasks"] = [{"path": "tasks/eski.md", "title": "Eski iş", "age_days": 30.0, "status": "active"}]
        t["tasks"]["stale_count"] = 1
        t["inbox"] = {"count": 2, "oldest_days": 5, "attention": True, "folders": ["Inbox"], "has_yakala": False}
        (self.kasa / "_triage.json").write_text(json.dumps(t), encoding="utf-8")
        r = self.cagir("beyin.gozden_gecir", **{})
        self.assertIsNone(r["hata"])
        self.assertEqual(r["gelen_kutusu"]["sayi"], 2)
        self.assertEqual(r["eskimis_gorevler"][0]["yol"], "tasks/eski.md")
        self.assertEqual(r["eskimis_gorevler"][0]["baslik"], "Eski iş")
        self.assertEqual(r["eskimis_gorevler"][0]["gun"], 30.0)
        self.assertTrue(r["oneriler"])
        self.assertEqual(r["acik_gorev"], 0)

    def test_ham_uzun_listeler_kesilir(self):
        self.kur()
        t = fixture("triage")
        t["tasks"]["stale_tasks"] = [{"path": f"tasks/{i}.md", "title": "x", "age_days": 20.0} for i in range(500)]
        (self.kasa / "_triage.json").write_text(json.dumps(t), encoding="utf-8")
        self.assertLessEqual(len(self.cagir("beyin.gozden_gecir", **{})["eskimis_gorevler"]), 50)


class BosDurumTesti(Temel):
    YONTEMLER = {
        "beyin.durum": {}, "beyin.kokpit": {}, "beyin.gorevler": {},
        "beyin.gorev_olustur": {"baslik": "X"}, "beyin.gorev_durum": {"id": "t-1", "durum": "done"},
        "beyin.ara": {"sorgu": "x"}, "beyin.gozden_gecir": {},
    }
    ARKA_PLAN_EK = ["beyin.bagla"]

    def test_kasa_yok_bos_durum(self):
        self.kur(kasa=False)
        for ad, p in self.YONTEMLER.items():
            with self.subTest(ad):
                r = self.cagir(ad, **p)
                self.assertIsNone(r["kasa"])
                self.assertFalse(r["bagli"])
                self.assertTrue(r["hata"])
        self.assertEqual(self.cagir("beyin.gorevler", **{})["gorevler"], [])
        self.assertEqual(self.cagir("beyin.ara", sorgu="x")["sonuclar"], [])

    def test_kasa_bozuk_yol_hata_degil_bos_durum(self):
        self.kur()
        self.o.depo.guncelle(self.is_["kimlik"], beyin={"kasa": str(self.o.kok / "silinmis"), "proje": "Uygulama"})
        r = self.cagir("beyin.kokpit", **{"is": self.is_["kimlik"]})
        self.assertFalse(r["bagli"])

    def test_komut_hatasi_hata_alani(self):
        self.kur(betik=_BOZUK_BETIK)
        for ad in ("beyin.kokpit", "beyin.ara", "beyin.gozden_gecir"):
            with self.subTest(ad):
                r = self.cagir(ad, sorgu="x")
                self.assertTrue(r["bagli"])
                self.assertIn("bozuk kasa", r["hata"])
        r = self.cagir("beyin.gorev_olustur", baslik="X")
        self.assertIn("bozuk kasa", r["hata"])
        self.assertIsNone(r.get("gorev"))

    def test_hepsi_arka_planda_kayitli(self):
        self.kur()
        for ad in list(self.YONTEMLER) + self.ARKA_PLAN_EK + ["kural.oku", "kural.yaz"]:
            self.assertIn(ad, self.o.servis._yontemler, ad)
            self.assertIn(ad, self.o.servis._arka_plan, ad)

    def test_bagla_kasa_yok(self):
        self.kur(beyin_bagli=False)
        r = self.cagir("beyin.bagla", **{"is": self.is_["kimlik"], "kasa": str(self.o.kok / "yok-kasa")})
        self.assertEqual(r["durum"], "kasa_yok")
        with self.assertRaises(HataYanit):
            self.cagir("beyin.bagla", **{})
        with self.assertRaises(HataYanit):
            self.cagir("beyin.bagla", **{"is": self.is_["kimlik"], "kasa": 5})

    def test_eski_yonetici_olmadan_yuklenir(self):
        # Yöneticisiz bağlamda da kayıt çalışır (yalnız MCP aracı gerektirmez).
        self.kur()
        self.assertIn("beyin.kokpit", self.o.servis._yontemler)


class KuralTesti(Temel):
    def _beyin_dosyasi(self, metin="# Kurallar\n- Türkçe yaz\n"):
        yol = self.kasa / "projects" / "Uygulama" / "Kurallar.md"
        yol.parent.mkdir(parents=True)
        yol.write_text(metin, encoding="utf-8")
        return yol

    def test_kural_oku_yaz_beyin(self):
        self.kur()
        yol = self._beyin_dosyasi()
        r = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})
        self.assertEqual((r["yer"], r["icerik"]), ("beyin", "# Kurallar\n- Türkçe yaz\n"))
        self.assertEqual(r["sha256"], hashlib.sha256(yol.read_bytes()).hexdigest())
        y = self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "# Kurallar\n- Türkçe yaz\n- Kısa yaz\n", "sha256": r["sha256"]})
        self.assertEqual(yol.read_text(encoding="utf-8"), "# Kurallar\n- Türkçe yaz\n- Kısa yaz\n")
        self.assertEqual(y["sha256"], hashlib.sha256(yol.read_bytes()).hexdigest())
        self.assertEqual(y["yer"], "beyin")
        # dönen sha ile ikinci kayıt çakışmaz
        self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "- yeni\n- daha yeni\n", "sha256": y["sha256"]})

    def test_kural_crlf_beyin_notu(self):
        # Windows: Beyin Kurallar.md CRLF; düzenleyici LF görür, yazım sonrası dönen sha dosyayla aynıdır.
        self.kur()
        yol = self.kasa / "projects" / "Uygulama" / "Kurallar.md"
        yol.parent.mkdir(parents=True)
        yol.write_bytes(b"# Kurallar\r\n- T\xc3\xbcrk\xc3\xa7e yaz\r\n")
        r = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})
        self.assertEqual(r["icerik"], "# Kurallar\n- Türkçe yaz\n")
        self.assertEqual(r["sha256"], hashlib.sha256(yol.read_bytes()).hexdigest())
        y = self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": r["icerik"] + "- Kısa yaz\n", "sha256": r["sha256"]})
        self.assertEqual(yol.read_bytes().decode("utf-8").replace("\r\n", "\n"), "# Kurallar\n- Türkçe yaz\n- Kısa yaz\n")
        self.assertEqual(y["sha256"], hashlib.sha256(yol.read_bytes()).hexdigest())
        # aynı içerik (yalnız satır sonu farkı) yeniden yazılmaz
        r2 = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})
        self.assertEqual(self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": r2["icerik"], "sha256": r2["sha256"]})["sha256"],
                         r2["sha256"])

    def test_kural_beyin_dosyasi_yok_olusturur(self):
        self.kur()
        r = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})
        self.assertEqual((r["yer"], r["icerik"], r["sha256"]), ("beyin", "", None))
        y = self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "- ilk kural\n", "sha256": None})
        self.assertTrue(y["sha256"])
        self.assertEqual((self.kasa / "projects" / "Uygulama" / "Kurallar.md").read_text(encoding="utf-8"), "- ilk kural\n")

    def test_kural_oku_yaz_yerel(self):
        self.kur(beyin_bagli=False)
        yol = Path(self.is_["klasor"]) / ".isci" / "Kurallar.md"
        r = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})
        self.assertEqual((r["yer"], r["icerik"], r["sha256"], r["genel"]), ("yerel", "", None, []))
        y = self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "- Emoji kullan 🎬\n", "sha256": None})
        self.assertEqual(yol.read_text(encoding="utf-8"), "- Emoji kullan 🎬\n")
        r2 = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})
        self.assertEqual((r2["icerik"], r2["sha256"]), ("- Emoji kullan 🎬\n", y["sha256"]))
        self.assertEqual(y["yer"], "yerel")

    def test_kural_cakisma(self):
        self.kur(beyin_bagli=False)
        yol = Path(self.is_["klasor"]) / ".isci" / "Kurallar.md"
        yol.parent.mkdir(parents=True)
        yol.write_text("- eski\n", encoding="utf-8")
        eski = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})["sha256"]
        yol.write_text("- başkası değiştirdi\n", encoding="utf-8")  # dışarıdan
        with self.assertRaises(HataYanit) as ctx:
            self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "- benim\n", "sha256": eski})
        self.assertEqual(ctx.exception.kod, "cakisma")
        self.assertEqual(yol.read_text(encoding="utf-8"), "- başkası değiştirdi\n")

    def test_kural_cakisma_beyin(self):
        self.kur()
        yol = self._beyin_dosyasi()
        eski = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})["sha256"]
        yol.write_text("# Kurallar\n- dışarıdan\n", encoding="utf-8")
        with self.assertRaises(HataYanit) as ctx:
            self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "- benim\n", "sha256": eski})
        self.assertEqual(ctx.exception.kod, "cakisma")
        self.assertEqual(yol.read_text(encoding="utf-8"), "# Kurallar\n- dışarıdan\n")

    def test_kural_dosya_sonradan_olustu_cakisma(self):
        self.kur(beyin_bagli=False)
        yol = Path(self.is_["klasor"]) / ".isci" / "Kurallar.md"
        yol.parent.mkdir(parents=True)
        yol.write_text("- var\n", encoding="utf-8")
        with self.assertRaises(HataYanit) as ctx:
            self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "- benim\n", "sha256": None})
        self.assertEqual(ctx.exception.kod, "cakisma")

    def test_kasa_yokken_beyin_bagli_is_yerele_duser(self):
        self.kur()
        self.o.depo.guncelle(self.is_["kimlik"], beyin={"kasa": str(self.o.kok / "silinmis"), "proje": "Uygulama"})
        r = self.cagir("kural.oku", **{"is": self.is_["kimlik"]})
        self.assertEqual(r["yer"], "yerel")
        self.assertEqual(r["uyari"], "beyin_yok")
        y = self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "- yerel\n", "sha256": None})
        self.assertEqual(y["yer"], "yerel")

    def test_kural_cok_buyuk_reddedilir(self):
        self.kur(beyin_bagli=False)
        with self.assertRaises(HataYanit):
            self.cagir("kural.yaz", **{"is": self.is_["kimlik"], "icerik": "x" * 300_000, "sha256": None})

    def test_is_yok(self):
        self.kur()
        with self.assertRaises(HataYanit):
            self.cagir("kural.oku", **{"is": "is-yok"})
        with self.assertRaises(HataYanit):
            self.cagir("kural.oku", **{})


try:
    sys.path.insert(0, str(_BEYIN_TESTLERI))
    from v3_package_helpers import install, isolated_env  # noqa: E402
    _VAR = True
except ImportError:
    _VAR = False


@unittest.skipUnless(_VAR, "Beyin deposu yok (v3_package_helpers): Beyin entegrasyon testi atlandı")
class BeyinBagliTesti(unittest.TestCase):
    """Gerçek Beyin kasasına (geçici, kullanıcıdan ayrı) karşı uçtan uca."""

    def test_gercek_kasa(self):
        with tempfile.TemporaryDirectory(prefix="isci-beyin-", ignore_cleanup_errors=True) as tmp:
            kok = Path(tmp)
            kasa, durum = kok / "Kasa", kok / "state"
            kasa.mkdir()
            env = isolated_env(kok / "home")
            kurulum = install(kasa, durum, env)
            self.assertEqual(kurulum.returncode, 0, kurulum.stderr.decode("utf-8", "replace"))
            proje = kok / "kod" / "Uygulama"
            proje.mkdir(parents=True)
            klasor = kasa / "🏰 300-Projects" / "Uygulama"
            klasor.mkdir(parents=True, exist_ok=True)
            (klasor / "Kurallar.md").write_text("# Kurallar\n- Her zaman Türkçe yaz\n", encoding="utf-8")
            kod = ("import sys; sys.path.insert(0, sys.argv[1]); import beyin_v3_kapi as k; "
                   "print(k.link(sys.argv[2], sys.argv[3], sys.argv[4], confirm=lambda t: 'yes')['status'])")
            r = subprocess.run([sys.executable, "-c", kod, str(kasa / ".claude/scripts"), str(kasa), str(durum),
                                str(proje)], capture_output=True, text=True, encoding="utf-8")
            self.assertIn("linked", r.stdout, r.stderr)
            subprocess.run([sys.executable, str(kasa / "beyin.py"), "sync"], cwd=kasa, capture_output=True)

            o = kur(self, tur="kod")
            is_ = o.depo.guncelle(o.is_["kimlik"], beyin={"kasa": str(kasa), "proje": "Uygulama"})
            with mock.patch.dict(os.environ, {"ISCI_YONET_KASA": str(kasa)}):
                ek_beyin.kaydet(o.ctx)

                def cagir(ad, **p):
                    return o.servis._yontemler[ad](p)

                kokpit = cagir("beyin.kokpit", **{"is": is_["kimlik"]})
                self.assertTrue(kokpit["bagli"], kokpit)
                self.assertIsNone(kokpit["hata"], kokpit)
                self.assertIn(kokpit["durum"], ("iyi", "dikkat"))
                g = cagir("beyin.gorev_olustur", **{"is": is_["kimlik"], "baslik": "Canlı deneme", "aciklama": "Detay"})
                self.assertIsNone(g["hata"], g)
                self.assertEqual(g["gorev"]["proje"], "Uygulama")
                liste = cagir("beyin.gorevler", **{"is": is_["kimlik"]})["gorevler"]
                self.assertEqual([x["baslik"] for x in liste], ["Canlı deneme"])
                d = cagir("beyin.gorev_durum", **{"is": is_["kimlik"], "id": g["gorev"]["id"], "durum": "done"})
                self.assertIsNone(d["hata"], d)
                self.assertEqual(cagir("beyin.gorevler", **{})["gorevler"][0]["durum"], "done")
                self.assertIsNone(cagir("beyin.gozden_gecir", **{})["hata"])
                self.assertIsNone(cagir("beyin.ara", sorgu="Türkçe")["hata"])
                k = cagir("kural.oku", **{"is": is_["kimlik"]})
                self.assertEqual(k["yer"], "beyin")
                self.assertIn("Her zaman Türkçe yaz", k["icerik"])
                y = cagir("kural.yaz", **{"is": is_["kimlik"], "icerik": k["icerik"] + "- Kısa yaz\n", "sha256": k["sha256"]})
                self.assertIn("Kısa yaz", cagir("kural.oku", **{"is": is_["kimlik"]})["icerik"])
                with self.assertRaises(HataYanit) as ctx:
                    cagir("kural.yaz", **{"is": is_["kimlik"], "icerik": "- eski sha\n", "sha256": k["sha256"]})
                self.assertEqual(ctx.exception.kod, "cakisma")
                self.assertTrue(y["sha256"])


if __name__ == "__main__":
    unittest.main()
