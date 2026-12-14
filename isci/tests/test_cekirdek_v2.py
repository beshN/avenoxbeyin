"""İşçi 2.0: --json saflığı, kota/giriş sınıflandırma ve --yedek, bekleme, --arac oto yönlendirme,
danis tutumları (anonim görüşler), kayıtlarda gizli bilgi gizleme, worktree hazırlığı (.worktreeinclude, kurulum),
temizle --eski, incele --arka + incele-birlestir. Ağ yok, gerçek CLI yok: tests/fixtures/sahte_cli.py
üç CLI'ı taklit eder (FAKE_MOD / FAKE_MOD_<ARAC> ile kota, giriş ve ağ hataları)."""
import datetime
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

_YOL = Path(__file__).resolve().parent / "test_cekirdek.py"
_spec = importlib.util.spec_from_file_location("isci_yonet_test_temeli_v2", _YOL)
_temel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_temel)
Base, iy, HAS_GIT, FAKE, PACK, git = _temel.Base, _temel.iy, _temel.HAS_GIT, _temel.FAKE, _temel.PACK, _temel.git

PY = shlex.quote(sys.executable) if os.name != "nt" else f'"{sys.executable}"'
SIR = "sk-proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"


def tek_json(metin):
    """stdout tek bir JSON değeri mi? (boşluk dışında artık metin yok)"""
    veri, son = json.JSONDecoder().raw_decode(metin.strip())
    if metin.strip()[son:].strip():
        raise AssertionError(f"JSON'dan sonra artık metin: {metin.strip()[son:][:200]!r}")
    return veri


class V2Base(Base):
    def setUp(self):
        super().setUp()
        for ad in ("FAKE_INCELEME", "FAKE_MOD_CODEX", "FAKE_MOD_CLAUDE", "FAKE_MOD_AGY"):
            os.environ.pop(ad, None)

    def tearDown(self):
        for ad in ("FAKE_INCELEME", "FAKE_MOD_CODEX", "FAKE_MOD_CLAUDE", "FAKE_MOD_AGY"):
            os.environ.pop(ad, None)
        super().tearDown()

    def sarmalayicilar(self, *araclar):
        """Arka plan koşucusu ayrı süreçtir, yamalanan _bul'u görmez: yedek işçiyi PATH'te bulsun diye sahte
        CLI'lar için PATH sarmalayıcıları (gerçek claude/codex/agy kurulu olmayan CI'da da)."""
        bin_ = self.root / "sahte-bin"
        bin_.mkdir(exist_ok=True)
        for arac in araclar:
            if os.name == "nt":
                (bin_ / f"{arac}.cmd").write_text(f'@"{sys.executable}" "{FAKE}" {arac} %*\r\n', encoding="utf-8")
            else:
                yol = bin_ / arac
                yol.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" {arac} "$@"\n', encoding="utf-8")
                yol.chmod(0o755)
        os.environ["PATH"] = str(bin_) + os.pathsep + os.environ.get("PATH", "")

    def isler(self):
        yer = self.home / "isler"
        return {p.name for p in yer.iterdir()} if yer.is_dir() else set()

    def yeni(self, fn):
        once = self.isler()
        sonuc = fn()
        return sorted(self.isler() - once), sonuc

    def limitler(self):
        yol = self.home / "limitler.json"
        return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}


class JsonSaflikTest(V2Base):
    """Her --json alan alt komut stdout'a tek bir JSON değeri yazar (Beyin satırları, uyarılar nesnenin içinde)."""

    def test_every_json_subcommand_prints_exactly_one_json_value(self):
        self.git_proj()
        dogru = f'{PY} -c "import sys; sys.exit(0)"'
        _, (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                         "--worktree", "--json", stdin="x\n"))
        self.assertEqual(kod, 0, err)
        k = tek_json(out)["kimlik"]
        (self.proj / "b.txt").write_text("yeni\n", encoding="utf-8")
        plan = self.root / "plan.json"
        plan.write_text(json.dumps([{"arac": "claude", "brief": "p", "kip": "read-only"}]), encoding="utf-8")
        brief = self.root / "brief.md"
        brief.write_text("dongu isi\n", encoding="utf-8")
        cagrilar = {
            "ayar": [["ayar", "--arac", "codex", "--model", "m1"]],
            "kontrol": [["kontrol"]],
            "calistir": [["calistir", "--arac", "claude", "--dizin", str(self.proj), "--kip", "read-only"],
                         ["calistir", "--arac", "codex", "--dizin", str(self.proj), "--kip", "read-only", "--arka"]],
            "devam": [["devam", "--is", k]],
            "durum": [["durum", "--is", k]],
            "bekle": [["bekle", "--is", k, "--en-cok", "5"]],
            "iptal": [["iptal", "--is", k]],
            "danis": [["danis", "--dizin", str(self.proj), "--araclar", "codex"],
                      ["danis", "--dizin", str(self.proj), "--araclar", "codex,agy", "--tutum", "lehte,aleyhte",
                       "--ben", "bence A"]],
            "incele": [["incele", "--dizin", str(self.proj), "--araclar", "claude"]],
            "incele-birlestir": [],  # aşağıda: incele --arka'nın grubu ile
            "dogrula": [["dogrula", "--is", k, "--komut", dogru]],
            "uygula-incele": [["uygula-incele", "--dizin", str(self.proj), "--arac", "codex", "--inceleyici", "claude",
                               "--dogrula", dogru, "--brief", str(brief)]],
            "dongu": [["dongu"]],
            "paralel": [["paralel", "--dizin", str(self.proj), "--plan", str(plan)]],
            "al": [["al", "--is", k, "--onizle"]],
            "temizle": [["temizle", "--eski", "30"]],
            "liste": [["liste"], ["liste", "--bekleyen"]],
            "goster": [["goster", "--is", k]],
            "kullanim": [["kullanim"]],
            "yonlendir": [["yonlendir", "--rol", "testci"]],
            "kabul": [["kabul", "--is", k, "--kanit", "elle: tamam"]],
            "reddet": [],  # kabul edilmiş iş reddedilemez: ayrı işle aşağıda
            "mcp-kur": [["mcp-kur", "--istemci", "codex"]],
            "ajan": [["ajan", "liste"], ["ajan", "goster", "planlayici"], ["ajan", "denetle"], ["ajan", "aktar"],
                     ["ajan", "ata", "planlayici", "--isci", "codex"], ["ajan", "ata", "planlayici", "--sil"]],
        }
        # Parser'daki her (gizli olmayan, sunucu olmayan) alt komut tabloda olmalı: yeni komut eklenince test de eklenir.
        alt = next(x for x in iy.parser()._actions if x.__class__.__name__ == "_SubParsersAction")
        komutlar = {ad for ad in alt.choices if not ad.startswith("_") and ad != "mcp"}
        self.assertEqual(komutlar, set(cagrilar), "her --json komutu sınanmalı")
        for ad, liste in cagrilar.items():
            for argv in liste:
                for bicim in (["--json", *argv], [*argv, "--json"]):
                    with self.subTest(komut=bicim):
                        kod, out, err = self.cli(*bicim, stdin="soru\n")
                        self.assertNotEqual(kod, 2, out + err)
                        tek_json(out)
        # incele --arka -> incele-birlestir
        kod, out, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "claude", "--arka", "--json")
        grup = tek_json(out)["grup"]
        for bicim in (["--json", "incele-birlestir", "--grup", grup, "--bekle", "30"],
                      ["incele-birlestir", "--grup", grup, "--json"]):
            kod, out, err = self.cli(*bicim)
            self.assertEqual(kod, 0, out + err)
            self.assertEqual(tek_json(out)["karar"], "onay")
        # reddet (ayrı iş) ve goster'in Beyin bilgisi JSON'un içinde
        _, (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                         "--json", stdin="y\n"))
        k2 = tek_json(out)["kimlik"]
        kod, out, err = self.cli("--json", "reddet", "--is", k2, "--neden", "olmadı")
        veri = tek_json(out)
        self.assertEqual(veri["karar"], "reddet")
        self.assertTrue(veri["mesajlar"])
        kod, out, err = self.cli("goster", "--is", k2, "--json")
        self.assertTrue(tek_json(out)["beyin"]["reddet"]["zaman"])
        kod, out, err = self.cli("liste", "--bekleyen", "--json")
        self.assertNotIn(k2, [i["kimlik"] for i in tek_json(out)["isler"]])

    def test_text_mode_is_unchanged_for_beyin_lines(self):
        _, (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                         stdin="x\n"))
        k = self.tek_is()
        kod, out, err = self.cli("liste", "--bekleyen")
        self.assertIn(k, out)
        self.assertIn("karar bekliyor", out)
        self.cli("reddet", "--is", k, "--neden", "olmadı")
        kod, out, err = self.cli("goster", "--is", k)
        self.assertIn("beyin_reddet:", out)


class HataTuruTest(V2Base):
    def setUp(self):
        super().setUp()
        if HAS_GIT:  # yedek yalnız işçinin dosyalara dokunmadığı git ile doğrulanınca çalışır
            self.git_proj()

    def calistir(self, arac, *ek, stdin="x\n"):
        kimlikler, (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", arac, "--dizin", str(self.proj),
                                                                *ek, stdin=stdin))
        return kimlikler, kod, out, err

    def test_each_worker_quota_login_and_network_errors_are_classified(self):
        for mod, beklenen in (("kota", "kota"), ("giris", "giris"), ("ag", "ag"), ("hata", None)):
            for arac in ("claude", "codex", "agy"):
                with self.subTest(arac=arac, mod=mod):
                    os.environ["FAKE_MOD"] = mod
                    (k,), kod, out, err = self.calistir(arac, "--etiket", f"{arac}-{mod}")
                    self.assertEqual(kod, 1, out + err)
                    meta = self.meta(k)
                    if beklenen:
                        self.assertEqual(meta["hata_turu"], beklenen, meta.get("hata"))
                        self.assertIn(f"HATA_TURU: {beklenen}", out)
                    else:  # max_turns, "model yok": kota/giriş değil (agy'nin "kota doldu"su kotadır)
                        self.assertIn(meta["hata_turu"], ("diger", "kota"))
                        self.assertEqual(meta["hata_turu"], "kota" if arac == "agy" else "diger")
                    self.assertEqual(json.loads((self.home / "isler" / k / "sonuc.json").read_text(
                        encoding="utf-8"))["hata_turu"], meta["hata_turu"])
        os.environ["FAKE_MOD"] = ""
        (k,), kod, out, err = self.calistir("codex")
        self.assertIsNone(self.meta(k)["hata_turu"])

    def test_quota_puts_the_worker_on_cooldown_with_the_reset_time(self):
        os.environ["FAKE_MOD"] = "kota"
        simdi = time.time()
        for arac in ("codex", "claude", "agy"):
            self.calistir(arac)
        bekleme = self.limitler()["bekleme"]
        for arac in ("codex", "claude"):  # codex rollout resets_at / claude rate_limit_event resetsAt: ~2 saat
            with self.subTest(arac=arac):
                self.assertAlmostEqual(bekleme[arac]["bitis"], simdi + 7200, delta=120)
                self.assertEqual(bekleme[arac]["neden"], "kota")
        self.assertAlmostEqual(bekleme["agy"]["bitis"], simdi + 1800, delta=120)  # bilinmiyor: 30 dk
        self.assertIn("varsayıldı", bekleme["agy"]["kaynak"])
        kod, out, err = self.cli("kullanim")
        self.assertIn("Beklemedeki işçiler", out)
        kod, out, err = self.cli("kullanim", "--json")
        self.assertEqual(set(json.loads(out)["bekleme"]), {"codex", "claude", "agy"})
        self.assertNotIn("bekleme", json.loads(out)["limitler"])
        # Elle temizlenir.
        self.assertEqual(self.cli("ayar", "--bekleme-temizle", "codex")[0], 0)
        self.assertNotIn("codex", self.limitler()["bekleme"])
        self.cli("ayar", "--bekleme-temizle")
        self.assertEqual(self.limitler()["bekleme"], {})

    @unittest.skipUnless(HAS_GIT, "git yok")
    def test_yedek_reruns_the_same_job_on_the_next_worker(self):
        os.environ["FAKE_MOD_CODEX"] = "kota"
        kimlikler, kod, out, err = self.calistir("codex", "--yedek", "claude,agy", "--etiket", "yd",
                                                 stdin="dosyayi duzelt\n")
        self.assertEqual(kod, 0, out + err)
        self.assertEqual(len(kimlikler), 2)
        ilk = next(k for k in kimlikler if self.meta(k)["arac"] == "codex")
        yedek = next(k for k in kimlikler if k != ilk)
        self.assertEqual(self.meta(ilk)["yedek_is"], yedek)
        self.assertEqual(self.meta(yedek)["yedek_of"], ilk)
        self.assertEqual(self.meta(yedek)["arac"], "claude")
        self.assertIn("YEDEK ZİNCİRİ", out)
        self.assertIn("yedek_of", out)
        self.assertIn("YEDEK:", err)
        # Aynı ham brief yedeğe gitti (zarf yeni işin kimliğiyle).
        claude_istemi = [c for c in self.calls() if c["arac"] == "claude"][-1]["istem"]
        self.assertIn("dosyayi duzelt", claude_istemi)
        self.assertIn(yedek, claude_istemi)
        self.assertEqual((self.proj / "isci.txt").read_text(encoding="utf-8"), "claude\n")
        # JSON: son işin sonucu ve zincir.
        os.environ["FAKE_MOD_CLAUDE"] = "giris"
        self.cli("ayar", "--bekleme-temizle")
        kimlikler, kod, out, err = self.calistir("codex", "--yedek", "claude,agy", "--json")
        veri = json.loads(out)
        self.assertEqual(kod, 0)
        self.assertEqual(veri["arac"], "agy")
        self.assertEqual([z["arac"] for z in veri["yedek_zinciri"]], ["codex", "claude", "agy"])
        self.assertEqual([z["hata_turu"] for z in veri["yedek_zinciri"]], ["kota", "giris", None])

    @unittest.skipUnless(HAS_GIT, "git yok")
    def test_no_fallback_after_work_was_done_or_for_other_errors_or_cooling_workers(self):
        os.environ["FAKE_MOD_CODEX"] = "kota_yazdi"
        (k,), kod, out, err = self.calistir("codex", "--yedek", "claude")
        self.assertEqual(kod, 1)
        self.assertIn("yarım iş", self.meta(k)["yedek_atlandi"])
        self.assertIn("YEDEK_YOK", out)
        os.environ["FAKE_MOD_CODEX"] = "ag"  # ağ hatası: yedek yok, bekleme yok
        self.cli("ayar", "--bekleme-temizle")
        (k,), kod, out, err = self.calistir("codex", "--yedek", "claude")
        self.assertEqual(self.meta(k)["hata_turu"], "ag")
        self.assertNotIn("codex", self.limitler().get("bekleme", {}))
        # Beklemedeki yedek atlanır; sıradaki denenir.
        os.environ["FAKE_MOD_CODEX"] = "kota"
        iy.bekleme_kaydet("claude", time.time() + 600, "kota", "test", "x")
        kimlikler, kod, out, err = self.calistir("codex", "--yedek", "claude,agy")
        self.assertEqual(kod, 0, out + err)
        ilk = next(k for k in kimlikler if self.meta(k)["arac"] == "codex")
        self.assertEqual(self.meta(self.meta(ilk)["yedek_is"])["arac"], "agy")
        self.assertTrue(any("claude" in x for x in self.meta(ilk)["yedek_atlanan"]))

    @unittest.skipUnless(HAS_GIT, "git yok")
    def test_yedek_in_background_and_bekle_follows_the_chain(self):
        os.environ["FAKE_MOD_CODEX"] = "kota"
        self.sarmalayicilar("codex", "claude")
        kimlikler, kod, out, err = self.calistir("codex", "--yedek", "claude", "--arka")
        self.assertEqual(kod, 0, err)
        (ilk,) = kimlikler
        kod, out, err = self.cli("bekle", "--is", ilk, "--en-cok", "60", "--json")
        self.assertEqual(kod, 0, out + err)
        veri = json.loads(out)
        self.assertEqual(veri["arac"], "claude")
        self.assertEqual(veri["yedek_of"], ilk)
        self.assertEqual(veri["yedek_zinciri"][0]["kimlik"], ilk)
        self.assertFalse(list((self.home / "isler" / ilk).glob("tur-*-komut.json")), "ham brief diskte kalmaz")


class YonlendirmeTest(V2Base):
    def test_rules_first_match_and_the_decision_is_explained(self):
        kod, out, err = self.cli("ayar", "--kural", "rol=inceleyici:claude", "rol=uygulayici,dosya=*.tsx:agy",
                                 "uzunluk>50:claude|codex", "etiket=api-*:codex", "--sira", "claude,codex,agy")
        self.assertEqual(kod, 0, err)
        for argv, stdin, beklenen, neden in (
                (["--rol", "inceleyici"], "", "claude", "kural 1"),
                (["--rol", "uygulayici"], "src/App.tsx dosyasını düzelt", "agy", "kural 2"),
                (["--rol", "testci"], "x" * 60, "claude", "kural 3"),
                (["--etiket", "api-v2"], "kısa", "codex", "kural 4"),
                (["--rol", "testci"], "kısa", "claude", "varsayılan sıra claude,codex,agy")):
            with self.subTest(argv=argv):
                kod, out, err = self.cli("yonlendir", *argv, "--json", stdin=stdin)
                veri = json.loads(out)
                self.assertEqual((veri["arac"], veri["neden"].split(":")[0]), (beklenen, neden.split(":")[0]))
        kod, out, err = self.cli("yonlendir", "--rol", "inceleyici")
        self.assertEqual(out.strip(), "secim: claude (kural 1: rol=inceleyici:claude)")

    def test_unavailable_or_cooling_workers_are_skipped(self):
        self.cli("ayar", "--kural", "rol=uygulayici:codex|agy")
        iy.bekleme_kaydet("codex", time.time() + 600, "kota", "test", "x")
        gercek = iy._bul
        with patch.object(iy, "_bul", lambda a: (_ for _ in ()).throw(iy.Hata("yok")) if a == "agy" else gercek(a)):
            kod, out, err = self.cli("yonlendir", "--json")
        veri = json.loads(out)
        self.assertEqual(veri["arac"], "claude")
        self.assertIn("varsayılan sıra", veri["neden"])
        self.assertIn("kota", veri["atlanan"]["codex"])
        self.assertEqual(veri["atlanan"]["agy"], "kurulu değil")
        # Uzun brief agy'ye gitmez (komut satırı sınırı).
        self.cli("ayar", "--bekleme-temizle")
        self.cli("ayar", "--kural", "*:agy|claude")
        kod, out, err = self.cli("yonlendir", "--json", stdin="x" * 40_000)
        self.assertEqual(json.loads(out)["arac"], "claude")

    def test_calistir_oto_records_the_choice_and_bad_rules_are_refused(self):
        self.cli("ayar", "--kural", "rol=testci:agy")
        _, (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "oto", "--rol", "testci",
                                                         "--dizin", str(self.proj), stdin="test yaz\n"))
        self.assertEqual(kod, 0, err)
        meta = self.meta(self.tek_is())
        self.assertEqual(meta["arac"], "agy")
        self.assertEqual(meta["secim"]["kural"], 1)
        self.assertIn("secim: agy (kural 1: rol=testci:agy)", err)
        self.assertIn("secim: agy", out)
        for kotu in ("rol=yok:claude", "rol=testci:gpt", "boyut=3:claude", "claude", "uzunluk=5:codex"):
            with self.subTest(kural=kotu):
                kod, out, err = self.cli("ayar", "--kural", kotu)
                self.assertEqual(kod, 2)
        self.assertEqual(json.loads((self.home / "ayar.json").read_text(encoding="utf-8"))["yonlendirme"]["kurallar"],
                         ["rol=testci:agy"])
        dosya = self.root / "kurallar.json"
        dosya.write_text(json.dumps({"kurallar": ["rol=planlayici:claude", {"kosul": "etiket=ui*", "arac": ["agy"]}],
                                     "sira": ["agy", "codex", "claude"]}), encoding="utf-8")
        self.assertEqual(self.cli("ayar", "--kural-dosyasi", str(dosya))[0], 0)
        kod, out, err = self.cli("yonlendir", "--etiket", "ui-x", "--json")
        self.assertEqual(json.loads(out)["neden"], "kural 2: etiket=ui*:agy")
        self.assertEqual(json.loads(out)["sira"], ["agy", "codex", "claude"])

    @unittest.skipUnless(HAS_GIT, "git yok")
    def test_reviewer_oto_never_picks_the_writer_family(self):
        self.git_proj()
        self.cli("ayar", "--kural", "rol=inceleyici:codex|claude")
        os.environ["FAKE_INCELEME"] = json.dumps({"karar": "onay", "ozet": "iyi", "bulgular": []})
        kod, out, err = self.cli("uygula-incele", "--dizin", str(self.proj), "--arac", "codex", "--inceleyici", "oto",
                                 "--dogrula", f'{PY} -c "pass"', "--json", stdin="yaz\n")
        self.assertEqual(kod, 0, out + err)
        self.assertEqual(json.loads(out)["inceleyiciler"], ["claude"])


class DanisTutumTest(V2Base):
    def test_stances_are_assigned_in_order_and_answers_are_anonymised_with_a_key(self):
        kod, out, err = self.cli("danis", "--dizin", str(self.proj), "--araclar", "claude,codex,agy",
                                 "--tutum", "lehte,aleyhte", "--ben", "bence Redis", stdin="Redis mi çerez mi?\n")
        self.assertEqual(kod, 0, out + err)
        istemler = {c["arac"]: c["istem"] for c in self.calls()}
        self.assertIn("Tutumun: LEHTE", istemler["claude"])
        self.assertIn("Tutumun: ALEYHTE", istemler["codex"])
        self.assertNotIn("Tutumun", istemler["agy"])
        self.assertIn("Redis mi çerez mi?", istemler["agy"])
        for parca in ("Görüş A", "Görüş B", "Görüş C", "ANAHTAR:", "bence Redis"):
            self.assertIn(parca, out)
        # Görüş başlıkları işçinin adını söylemez; adlar yalnız anahtarda.
        govde = out.split("ANAHTAR:")[0]
        for ad in ("claude", "codex", "agy"):
            self.assertNotIn(f"isci: {ad}", govde)
        self.assertLess(out.index("bence Redis"), out.index("Görüş A"))
        kayit = json.loads(next((self.home / "danismalar").glob("*/danisma.json")).read_text(encoding="utf-8"))
        self.assertEqual({v["arac"]: v["tutum"] for v in kayit["anahtar"].values()},
                         {"claude": "lehte", "codex": "aleyhte", "agy": None})
        # Yöneticinin yanıtı işçilerden önce kaydedildi.
        ben = datetime.datetime.fromisoformat(kayit["ben"]["zaman"])
        for v in kayit["anahtar"].values():
            self.assertLessEqual(ben, datetime.datetime.fromisoformat(self.meta(v["kimlik"])["baslangic"]))
            self.assertTrue(self.meta(v["kimlik"])["kimlik"].endswith("danis-" + [h for h, x in kayit["anahtar"].items()
                                                                                  if x is v][0].lower()))

    def test_json_keeps_names_in_the_key_only_and_bad_stances_fail(self):
        kod, out, err = self.cli("danis", "--dizin", str(self.proj), "--araclar", "codex,agy", "--kor", "--json",
                                 stdin="soru\n")
        veri = json.loads(out)
        self.assertEqual([g["gorus"] for g in veri["gorusler"]], ["A", "B"])
        self.assertNotIn("arac", veri["gorusler"][0])
        self.assertEqual({v["arac"] for v in veri["anahtar"].values()}, {"codex", "agy"})
        self.assertEqual(self.cli("danis", "--dizin", str(self.proj), "--araclar", "codex", "--tutum", "kizgin",
                                  stdin="s\n")[0], 2)
        self.assertEqual(self.cli("danis", "--dizin", str(self.proj), "--araclar", "codex", "--tutum",
                                  "lehte,aleyhte", stdin="s\n")[0], 2)


class GizlemeTest(V2Base):
    def test_patterns(self):
        ornekler = {
            f"anahtar {SIR} bitti": SIR,
            "ghp_" + "a" * 36: "ghp_",
            "github_pat_" + "B" * 40: "github_pat_",
            "AKIAABCDEFGHIJKLMNOP": "AKIA",
            "xoxb-1234567890-abcdefghij": "xoxb-",
            "glpat-" + "x" * 20: "glpat-",
            "AIza" + "Q" * 35: "AIza",
            "Authorization: Bearer abcdefghijklmnop.qrs": "abcdefghijklmnop",
            '"authorization": "Bearer abcdefghijklmnop"': "abcdefghijklmnop",
            "password=hunter22 sonra": "hunter22",
            'DB_PASSWORD: "s3cr3t-value"': "s3cr3t-value",
            "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nAAAA==\n-----END RSA PRIVATE KEY-----": "MIIEow",
            "-----BEGIN OPENSSH PRIVATE KEY-----\\nb3BlbnNzaA\\n-----END OPENSSH PRIVATE KEY-----": "b3BlbnNzaA",
        }
        for metin, gizli in ornekler.items():
            with self.subTest(metin=metin[:30]):
                sonuc = iy.gizle(metin)
                self.assertNotIn(gizli if gizli not in ("ghp_", "AKIA", "xoxb-", "glpat-", "AIza", "github_pat_")
                                 else metin, sonuc)
                self.assertIn("[GIZLENDI]", sonuc)
        # Temkinli: sıradan metin, kod ve yer tutucular değişmez.
        for metin in ("sk-short", "the password field is required", "password = ${DB_PASSWORD}",
                      "api_key=<anahtar>", "token sayısı 1200", "Bearer kısa", "git diff HEAD~1 -- a.py",
                      '{"karar": "onay", "ozet": "sorun yok"}'):
            with self.subTest(temiz=metin):
                self.assertEqual(iy.gizle(metin), metin)
        # JSON satırı JSON kalır.
        satir = json.dumps({"type": "x", "text": f'password="abc\\"def" ve {SIR}'})
        self.assertIsInstance(json.loads(iy.gizle(satir)), dict)

    def test_stored_records_are_redacted_but_the_worker_gets_the_raw_brief(self):
        for arac in ("claude", "codex", "agy"):
            with self.subTest(arac=arac):
                (k,), (kod, out, err) = self.yeni(lambda: self.cli(
                    "calistir", "--arac", arac, "--dizin", str(self.proj), "--etiket", arac,
                    stdin=f"bu anahtarla dene\nOPENAI_API_KEY={SIR}\n"))
                self.assertEqual(kod, 0, err)
                self.assertIn(SIR, self.calls()[-1]["istem"], "işçiye giden metin değişmez")
                d = self.home / "isler" / k
                for dosya in (d / "tur-1-brief.md", d / "tur-1.jsonl", d / "tur-1-son.md"):
                    metin = dosya.read_text(encoding="utf-8")
                    self.assertNotIn(SIR, metin, dosya.name)
                for satir in (d / "tur-1.jsonl").read_text(encoding="utf-8").splitlines():
                    json.loads(satir)
        (k,), _ = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                             "--dogrula", f"{PY} -c \"print('password=hunter22')\"", stdin="x\n"))
        cikti = Path(self.meta(k)["dogrulama"]["cikti_yolu"]).read_text(encoding="utf-8")
        self.assertIn("password=[GIZLENDI]", cikti)
        self.assertNotIn("hunter22", cikti)


@unittest.skipUnless(HAS_GIT, "git yok")
class WorktreeHazirlikTest(V2Base):
    def setUp(self):
        super().setUp()
        self.git_proj()

    def test_worktreeinclude_copies_only_ignored_matching_files(self):
        (self.proj / ".gitignore").write_text(".env\nyerel/\n*.log\nnode_modules/\n", encoding="utf-8")
        (self.proj / ".worktreeinclude").write_text("# yorum\n.env\nyerel/\n", encoding="utf-8")
        git(self.proj, "add", ".gitignore", ".worktreeinclude")
        git(self.proj, "commit", "-qm", "ignore")
        (self.proj / ".env").write_text("GIZLI=1\n", encoding="utf-8")
        (self.proj / "yerel").mkdir()
        (self.proj / "yerel" / "ayar.json").write_text("{}", encoding="utf-8")
        (self.proj / "hata.log").write_text("log\n", encoding="utf-8")
        (self.proj / "izlenmeyen.txt").write_text("izlenmeyen ama yok sayılmayan\n", encoding="utf-8")
        _, (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                         "--worktree", stdin="x\n"))
        self.assertEqual(kod, 0, err)
        meta = self.meta(self.tek_is())
        wt = Path(meta["worktree_kok"])
        self.assertEqual((wt / ".env").read_text(encoding="utf-8"), "GIZLI=1\n")
        self.assertTrue((wt / "yerel" / "ayar.json").is_file())
        self.assertFalse((wt / "hata.log").exists())
        self.assertFalse((wt / "izlenmeyen.txt").exists())
        self.assertEqual(meta["worktree_kopyalanan"]["sayi"], 2)
        # Kopyalanan yok sayılan dosyalar `al` yamasına girmez.
        kod, out, err = self.cli("al", "--is", meta["kimlik"], "--onizle", "--json")
        self.assertNotIn(".env", json.loads(out)["ozet"])

    def test_setup_command_runs_before_the_worker_and_failure_is_a_clear_job_error(self):
        kod, _, err = self.cli("ayar", "--kurulum", f"{PY} -c \"open('kuruldu.txt','w').write('ok')\"",
                               "--dizin", str(self.proj))
        self.assertEqual(kod, 0, err)
        _, (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                         "--worktree", stdin="x\n"))
        self.assertEqual(kod, 0, err)
        meta = self.meta(self.tek_is())
        self.assertTrue(meta["kurulum"]["gecti"])
        self.assertTrue((Path(meta["worktree_kok"]) / "kuruldu.txt").is_file())
        self.assertIn("kurulum: GECTI", out)
        # Worktree'siz iş kurulum çalıştırmaz.
        (k,), _ = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="y\n"))
        self.assertNotIn("kurulum", self.meta(k))
        # Başarısız kurulum: işçi çağrılmaz, iş hata ile kapanır.
        self.cli("ayar", "--kurulum", f"{PY} -c \"print('npm ERR'); raise SystemExit(7)\"", "--dizin", str(self.proj))
        once = len(self.calls())
        (k,), (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                            "--worktree", stdin="z\n"))
        self.assertEqual(kod, 1)
        self.assertEqual(len(self.calls()), once, "kurulum kaldıysa işçi çağrılmaz")
        meta = self.meta(k)
        self.assertEqual(meta["durum"], "hata")
        self.assertIn("kurulum komutu başarısız (kod 7", meta["hata"])
        self.assertIn("npm ERR", meta["hata"])
        self.assertTrue((self.home / "isler" / k / "sonuc.json").is_file())
        # Arka planda da aynı.
        (k,), (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                            "--worktree", "--arka", stdin="z\n"))
        kod, out, err = self.cli("bekle", "--is", k, "--en-cok", "30")
        self.assertEqual(kod, 1)
        self.assertIn("kurulum komutu başarısız", out)
        self.cli("ayar", "--kurulum", "", "--dizin", str(self.proj))
        self.assertEqual(json.loads((self.home / "ayar.json").read_text(encoding="utf-8"))["kurulum"], {})

    def test_temizle_eski_removes_old_finished_worktrees_and_only_merged_branches(self):
        kimlikler = []
        for _ in range(3):
            (k,), _ = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                 "--worktree", stdin="x\n"))
            kimlikler.append(k)
        eski, kirli, yeni_ = kimlikler
        for k in (eski, kirli):
            meta = self.meta(k)
            meta["bitis"] = (datetime.datetime.now().astimezone() - datetime.timedelta(days=10)).isoformat()
            (self.home / "isler" / k / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        # eski: değişikliği alındı; kirli: uygulanmamış değişiklik var
        self.assertEqual(self.cli("al", "--is", eski, "--zorla")[0], 0)
        wt_eski = Path(self.meta(eski)["worktree_kok"])
        git(wt_eski, "add", "-A")
        git(wt_eski, "commit", "-qm", "birlesmemis")  # dal artık HEAD'e birleşmemiş
        kod, out, err = self.cli("temizle", "--eski", "7", "--dal-sil", "--json")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        self.assertEqual([x["kimlik"] for x in veri["kaldirilan"]], [eski])
        self.assertEqual([x["kimlik"] for x in veri["atlanan"]], [kirli])
        self.assertFalse(wt_eski.exists())
        self.assertFalse(veri["kaldirilan"][0]["dal_silindi"])
        self.assertIn("birleşmemiş", veri["kaldirilan"][0]["dal_neden"])
        self.assertTrue(Path(self.meta(yeni_)["worktree_kok"]).exists(), "yeni iş kalır")
        self.assertTrue(Path(self.meta(kirli)["worktree_kok"]).exists())
        # --zorla: kirli worktree ve birleşmemiş dal da gider.
        kod, out, err = self.cli("temizle", "--eski", "7", "--dal-sil", "--zorla", "--json")
        veri = json.loads(out)
        self.assertEqual([x["kimlik"] for x in veri["kaldirilan"]], [kirli])
        self.assertTrue(veri["kaldirilan"][0]["dal_silindi"])
        dallar = subprocess.run(["git", "-C", str(self.proj), "branch", "--list", "isci/*"], capture_output=True,
                                text=True).stdout
        self.assertIn(self.meta(eski)["dal"], dallar)
        self.assertNotIn(self.meta(kirli)["dal"], dallar)
        self.assertEqual(self.cli("temizle")[0], 2)


@unittest.skipUnless(HAS_GIT, "git yok")
class InceleArkaTest(V2Base):
    def test_background_review_uses_the_same_schema_and_merges_into_the_job(self):
        self.git_proj()
        _, (kod, out, err) = self.yeni(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                         "--worktree", stdin="x\n"))
        k = self.tek_is()
        os.environ["FAKE_INCELEME"] = json.dumps({"claude": {"karar": "degisiklik_gerekli", "ozet": "eksik", "bulgular": [
            {"onem": "onemli", "dosya": "isci.txt", "satir": 1, "aciklama": "satır eksik", "oneri": "ekle", "guven": 0.9},
            {"onem": "kritik", "dosya": "baska.py", "satir": 3, "aciklama": "farkta yok", "oneri": "-", "guven": 0.9}]},
            "agy": {"karar": "onay", "ozet": "iyi", "bulgular": [
                {"onem": "onemli", "dosya": "isci.txt", "satir": 2, "aciklama": "satır eksik görünüyor", "oneri": "ekle",
                 "guven": 0.6}]}})
        kod, out, err = self.cli("incele", "--is", k, "--arka", "--json")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        self.assertEqual(veri["inceleyiciler"], ["claude", "agy"], "işi yapan codex hariç")
        for kimlik in veri["isler"]:
            m = self.meta(kimlik)
            self.assertEqual(m["kip"], "read-only")
            self.assertTrue(m["sema"].endswith("inceleme.schema.json"))
            self.assertIn("YANIT BİÇİMİ", (self.home / "isler" / kimlik / "tur-1-brief.md").read_text(encoding="utf-8"))
        kod, out, err = self.cli("incele-birlestir", "--grup", veri["grup"], "--bekle", "60", "--json")
        self.assertEqual(kod, 0, out + err)
        s = json.loads(out)
        self.assertEqual(s["karar"], "degisiklik_gerekli")
        self.assertEqual(len(s["bulgular"]), 1)
        self.assertEqual(set(s["bulgular"][0]["kaynaklar"]), {"claude", "agy"})
        self.assertEqual(len(s["dusulen"]), 1)
        # İşin kaydına bir kez eklenir (yinelemek ikinci kayıt açmaz); al kapısı incelemeyi görür.
        self.cli("incele-birlestir", "--isler", ",".join(veri["isler"]))
        incelemeler = self.meta(k)["incelemeler"]
        self.assertEqual(len([i for i in incelemeler if i["kayit"].endswith(veri["grup"] + ".json")]), 1)
        self.assertTrue(iy.al_kapisi(self.meta(k))["incelendi"])
        # Biri sürüyorsa çıkış 3.
        os.environ["FAKE_MOD"] = "uyku"
        (self.proj / "a.txt").write_text("degisti\n", encoding="utf-8")
        kod, out, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "claude", "--arka", "--json")
        self.assertIn("grup", json.loads(out), out + err)
        grup = json.loads(out)["grup"]
        kod, out, err = self.cli("incele-birlestir", "--grup", grup, "--json")
        self.assertEqual(kod, 3)
        self.assertFalse(json.loads(out)["bitti"])
        self.assertEqual(self.cli("incele-birlestir", "--isler", k)[0], 2)
        self.assertEqual(self.cli("incele", "--dizin", str(self.proj), "--arka", "--serbest")[0], 2)


class SurumTest(unittest.TestCase):
    def test_version_and_usage_list_every_command(self):
        self.assertEqual(iy.SURUM, "3.0.0")
        alt = next(x for x in iy.parser()._actions if x.__class__.__name__ == "_SubParsersAction")
        for ad in alt.choices:
            if not ad.startswith("_"):
                self.assertIn(f"\n  {ad} ", iy.__doc__, ad)


if __name__ == "__main__":
    unittest.main()
