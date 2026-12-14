"""İşçi akışı: doğrulama kapısı (dogrula, al --kapi), yapılandırılmış ve birleşik inceleme
(incele, --is ile aile dışlama, büyük farkta kendi okuma) ve uygula-incele döngüsü. Ağ yok, gerçek CLI
yok: tests/fixtures/sahte_cli.py üç CLI'ı taklit eder (FAKE_INCELEME ile inceleme kararı)."""
import importlib.util
import json
import os
import re
from pathlib import Path
import shlex
import subprocess
import sys
import time
import unittest

_YOL = Path(__file__).resolve().parent / "test_cekirdek.py"
_spec = importlib.util.spec_from_file_location("isci_yonet_test_temeli", _YOL)
_temel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_temel)
Base, iy, HAS_GIT, FAKE, PACK = _temel.Base, _temel.iy, _temel.HAS_GIT, _temel.FAKE, _temel.PACK

PY = shlex.quote(sys.executable) if os.name != "nt" else f'"{sys.executable}"'


def py(kod):
    """Kabukta çalışacak `python -c` komutu (doğrulama komutu kabukla çalışır)."""
    return f'{PY} -c "{kod}"'


GECER = py("import sys; sys.exit(0)")
KALIR = py("print('KIRMIZI TEST'); raise SystemExit(3)")
# isci.txt: sahte yazar her yazma turunda bir satır ekler. İki satır olunca geçer (bir düzeltme turu).
IKI_SATIR = py("import sys; sys.exit(0 if len(open('isci.txt').read().split()) >= 2 else 1)")


def bulgu(dosya, satir, onem, aciklama, oneri="düzelt", guven=0.8):
    return {"onem": onem, "dosya": dosya, "satir": satir, "aciklama": aciklama, "oneri": oneri, "guven": guven}


def karar(k, *bulgular, ozet="özet"):
    return {"karar": k, "ozet": ozet, "bulgular": list(bulgular)}


@unittest.skipUnless(HAS_GIT, "git yok")
class AkisBase(Base):
    def setUp(self):
        super().setUp()
        self.git_proj()
        os.environ.pop("FAKE_INCELEME", None)

    def tearDown(self):
        os.environ.pop("FAKE_INCELEME", None)
        super().tearDown()

    def inceleme(self, veri):
        os.environ["FAKE_INCELEME"] = json.dumps(veri, ensure_ascii=False)

    def isler(self):
        yer = self.home / "isler"
        return {p.name for p in yer.iterdir()} if yer.is_dir() else set()

    def yeni_is(self, fn):
        """fn'i çalıştır, açtığı tek işin kimliğini de döndür (aynı saniyedeki kimlikler sıralı değildir)."""
        once = self.isler()
        sonuc = fn()
        (kimlik,) = self.isler() - once
        return kimlik, sonuc

    def wt_is(self, *ek, arac="codex", stdin="yaz\n"):
        kimlik, (kod, out, err) = self.yeni_is(lambda: self.cli(
            "calistir", "--arac", arac, "--dizin", str(self.proj), "--worktree", *ek, stdin=stdin))
        return kimlik, kod, out, err

    def sonuc(self, kimlik):
        return json.loads((self.home / "isler" / kimlik / "sonuc.json").read_text(encoding="utf-8"))


class DogrulamaTest(AkisBase):
    def test_gate_runs_in_the_worktree_after_the_worker_and_is_recorded(self):
        kimlik, kod, out, err = self.wt_is("--dogrula", py("import os; print('CWD=' + os.getcwd())"))
        self.assertEqual(kod, 0, err)
        meta = self.meta(kimlik)
        self.assertEqual(meta["durum"], "bitti")
        kapi = meta["dogrulama"]
        self.assertTrue(kapi["gecti"])
        self.assertEqual(kapi["cikis_kodu"], 0)
        self.assertEqual(kapi["tur"], 1)
        cikti = Path(kapi["cikti_yolu"]).read_text(encoding="utf-8")
        cwd = re.search(r"^CWD=(.+)$", cikti, re.M)
        self.assertTrue(cwd, cikti)
        # Windows kısa (RUNNER~1) ve uzun yol biçimleri aynı klasördür: yolları değil klasörü karşılaştır.
        self.assertTrue(os.path.samefile(cwd.group(1).strip(), meta["dizin"]), cikti)
        sonuc = self.sonuc(kimlik)["dogrulama"]
        for alan in ("komut", "cikis_kodu", "sure", "cikti_yolu"):
            self.assertIn(alan, sonuc)
        self.assertIn("DOGRULAMA: GECTI", out)
        self.assertIn("DOĞRULAMA: $", err)  # komut çalıştırılmadan önce söylenir
        self.assertEqual(self.sonuc(kimlik)["degisen_dosyalar"], ["?? isci.txt"])

    def test_failing_gate_makes_the_run_fail_but_keeps_worker_status(self):
        kimlik, kod, out, _ = self.wt_is("--dogrula", KALIR)
        self.assertEqual(kod, 1)
        self.assertIn("DOGRULAMA: KALDI", out)
        self.assertIn("| KIRMIZI TEST", out)
        meta = self.meta(kimlik)
        self.assertEqual(meta["durum"], "bitti")
        self.assertEqual(meta["son_cikis_kodu"], 0)
        self.assertEqual(meta["dogrulama"]["cikis_kodu"], 3)
        kod, _, _ = self.cli("bekle", "--is", kimlik)
        self.assertEqual(kod, 1)

    def test_gate_is_not_run_when_the_worker_failed(self):
        os.environ["FAKE_MOD"] = "hata"
        kimlik, kod, _, _ = self.wt_is("--dogrula", GECER)
        self.assertEqual(kod, 1)
        self.assertNotIn("dogrulama", self.meta(kimlik))

    def test_gate_timeout_kills_the_command(self):
        kimlik, kod, out, _ = self.wt_is("--dogrula", py("import time; time.sleep(30)"), "--dogrula-zaman-asimi", "1")
        self.assertEqual(kod, 1)
        kapi = self.meta(kimlik)["dogrulama"]
        self.assertTrue(kapi["zaman_asimi"])
        self.assertEqual(kapi["cikis_kodu"], 124)
        self.assertLess(kapi["sure"], 15)

    def test_ayar_stores_the_command_per_repo_and_calistir_uses_or_disables_it(self):
        alt = self.proj / "alt"
        alt.mkdir()
        kod, _, err = self.cli("ayar", "--dogrula", GECER, "--dizin", str(alt))
        self.assertEqual(kod, 0, err)
        ayar = json.loads((self.home / "ayar.json").read_text(encoding="utf-8"))
        self.assertEqual(ayar["dogrulama"], {str(self.proj.resolve()): GECER})
        kimlik, kod, _, _ = self.wt_is()
        self.assertEqual(self.meta(kimlik)["dogrulama"]["komut"], GECER)
        kimlik, kod, _, _ = self.wt_is("--dogrula", "")
        self.assertNotIn("dogrulama", self.meta(kimlik))
        # Salt okuyan iş kapı çalıştırmaz.
        kimlik, _ = self.yeni_is(lambda: self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj),
                                                  "--rol", "arastirmaci", stdin="soru\n"))
        self.assertNotIn("dogrulama", self.meta(kimlik))
        self.cli("ayar", "--dogrula", "", "--dizin", str(self.proj))
        self.assertEqual(json.loads((self.home / "ayar.json").read_text(encoding="utf-8"))["dogrulama"], {})

    def test_standalone_dogrula_uses_job_then_repo_command_and_exit_codes(self):
        kimlik, _, _, _ = self.wt_is()
        kod, _, err = self.cli("dogrula", "--is", kimlik)
        self.assertEqual(kod, 2)
        self.assertIn("doğrulama komutu yok", err)
        self.cli("ayar", "--dogrula", GECER, "--dizin", str(self.proj))
        kod, out, err = self.cli("dogrula", "--is", kimlik)
        self.assertEqual(kod, 0, err)
        self.assertIn("DOGRULAMA: GECTI", out)
        kod, out, _ = self.cli("dogrula", "--is", kimlik, "--komut", KALIR, "--json")
        self.assertEqual(kod, 1)
        veri = json.loads(out)
        self.assertFalse(veri["gecti"])
        self.assertIn("KIRMIZI TEST", "\n".join(veri["kuyruk"]))
        meta = self.meta(kimlik)
        self.assertEqual(len(meta["dogrulamalar"]), 2)
        self.assertEqual(self.sonuc(kimlik)["dogrulama"]["cikis_kodu"], 3)


class AlKapiTest(AkisBase):
    def test_failed_gate_refuses_al_unless_zorla(self):
        kimlik, _, _, _ = self.wt_is("--dogrula", KALIR)
        kod, _, err = self.cli("al", "--is", kimlik)
        self.assertEqual(kod, 2)
        self.assertIn("KALDI", err)
        self.assertFalse((self.proj / "isci.txt").exists())
        kod, out, _ = self.cli("al", "--is", kimlik, "--onizle")  # önizleme hiçbir şey uygulamaz, reddedilmez
        self.assertEqual(kod, 0)
        kod, out, err = self.cli("al", "--is", kimlik, "--zorla")
        self.assertEqual(kod, 0, err)
        self.assertIn("UYARI: son doğrulama KALDI", out)
        self.assertTrue((self.proj / "isci.txt").exists())

    def test_unverified_unreviewed_job_warns_and_kapi_refuses(self):
        kimlik, _, _, _ = self.wt_is()
        kod, _, err = self.cli("al", "--is", kimlik, "--kapi")
        self.assertEqual(kod, 2)
        self.assertIn("doğrulama hiç çalıştırılmadı", err)
        self.assertIn("incelettirilmedi", err)
        kod, out, err = self.cli("al", "--is", kimlik, "--json")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        self.assertTrue(veri["uygulandi"])
        self.assertEqual(len(veri["uyarilar"]), 2)

    def test_gate_and_other_family_review_open_the_gate_and_a_later_turn_makes_it_stale(self):
        kimlik, _, _, _ = self.wt_is()
        self.cli("dogrula", "--is", kimlik, "--komut", GECER)
        kod, _, err = self.cli("incele", "--is", kimlik, "--araclar", "agy")
        self.assertEqual(kod, 0, err)
        kod, _, err = self.cli("al", "--is", kimlik, "--kapi", "--onizle", "--json")
        self.assertEqual(kod, 0, err)
        self.cli("devam", "--is", kimlik, stdin="bir şey daha\n")
        kod, _, err = self.cli("al", "--is", kimlik, "--kapi")
        self.assertEqual(kod, 2)
        self.assertIn("son turundan önce", err)
        self.assertIn("incelettirilmedi", err)

    def test_same_family_review_does_not_count(self):
        kimlik, _, _, _ = self.wt_is("--dogrula", GECER)
        kod, _, err = self.cli("incele", "--is", kimlik, "--araclar", "codex", "--ayni-aile")
        self.assertEqual(kod, 0, err)
        kod, _, err = self.cli("al", "--is", kimlik, "--kapi")
        self.assertEqual(kod, 2)
        self.assertIn("codex dışında", err)


class InceleTest(AkisBase):
    def degistir(self):
        (self.proj / "a.txt").write_text("a\nb\nc\nDEGISTI\n", encoding="utf-8")
        (self.proj / "yeni.py").write_text("print('YENI')\n", encoding="utf-8")

    def test_build_junk_is_not_part_of_the_reviewed_diff(self):
        # Canlı denemede inceleyiciler __pycache__'i bulgu yazdı; `al` onu almadığı için incelemeye de girmez.
        self.degistir()
        (self.proj / "__pycache__").mkdir()
        (self.proj / "__pycache__" / "yeni.cpython-313.pyc").write_bytes(b"\x00pyc")
        dosyalar = iy._fark_dosyalari(self.proj, "HEAD")
        self.assertEqual(sorted(dosyalar), ["a.txt", "yeni.py"])
        self.assertNotIn("__pycache__", iy._fark_metni(self.proj, "HEAD"))

    def test_findings_are_merged_deduped_and_filtered_to_the_diff(self):
        self.degistir()
        self.inceleme({
            "codex": karar("degisiklik_gerekli",
                           bulgu("a.txt", 3, "onemli", "x None olunca fonksiyon çöker", guven=0.6),
                           bulgu("yok/baska.py", 1, "kritik", "farkta olmayan dosya"),
                           bulgu("yeni.py", 1, "kucuk", "isim açık değil")),
            "agy": karar("engel", bulgu("./a.txt", 4, "kritik", "x None olunca fonksiyon çöküyor", guven=0.9)),
        })
        kod, out, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex,agy", "--json")
        self.assertEqual(kod, 0, err)
        s = json.loads(out)
        self.assertEqual(s["karar"], "engel")
        self.assertEqual(len(s["bulgular"]), 2)
        ilk = s["bulgular"][0]
        self.assertEqual((ilk["onem"], ilk["dosya"], ilk["satir"]), ("kritik", "a.txt", 3))
        self.assertEqual(ilk["kaynaklar"], ["codex", "agy"])
        self.assertEqual(ilk["guven"], 0.9)
        self.assertEqual(s["bulgular"][1]["dosya"], "yeni.py")
        self.assertEqual([b["dosya"] for b in s["dusulen"]], ["yok/baska.py"])
        self.assertEqual(s["sayilar"], {"kritik": 1, "onemli": 0, "kucuk": 1})
        self.assertEqual(sorted(s["dosyalar"]), ["a.txt", "yeni.py"])
        self.assertEqual({g["arac"]: g["karar"] for g in s["inceleyiciler"]}, {"codex": "degisiklik_gerekli", "agy": "engel"})
        self.assertTrue(Path(s["kayit"]).is_file())
        for cagri in self.calls():
            sema = cagri["args"][cagri["args"].index("--output-schema" if cagri["arac"] == "codex" else "--json-schema") + 1]
            self.assertTrue(sema.endswith("inceleme.schema.json"))
            self.assertIn("+DEGISTI", cagri["istem"])
            self.assertIn("YANIT BİÇİMİ", cagri["istem"])
        # Metin çıktısı: tablo ve inceleyici kararları, veri çerçevesi içinde.
        kod, out, _ = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex,agy")
        self.assertIn("İNCELEME: ENGEL", out)
        self.assertIn("| 1. [kritik] a.txt:3  (codex,agy", out)
        self.assertIn("farkta olmayan dosyaya ait 1 bulgu düşüldü", out)
        self.assertIn("<<<ISCI-CIKTI ", out)

    def test_sert_adds_the_adversarial_stance(self):
        self.degistir()
        self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex", "--sert")
        self.assertIn("SERT İNCELEME", self.calls()[-1]["istem"])
        self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex")
        self.assertNotIn("SERT İNCELEME", self.calls()[-1]["istem"])

    def test_invalid_reply_is_shown_raw_and_fails(self):
        self.degistir()
        self.inceleme({"codex": "bu bir JSON değil, ama a.txt'de sorun var"})
        kod, out, _ = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex")
        self.assertEqual(kod, 1)
        self.assertIn("codex: GEÇERSİZ", out)
        self.assertIn("a.txt'de sorun var", out)
        self.assertIn("İNCELEME: BELIRSIZ", out)

    def test_fenced_json_and_loose_severity_are_accepted(self):
        self.assertEqual(iy._inceleme_coz('Sonuç:\n```json\n{"karar": "onay", "ozet": "", "bulgular": '
                                          '[{"onem": "Önemli", "dosya": "b/x.py", "satir": "7"}]}\n```')["bulgular"][0],
                         {"onem": "onemli", "dosya": "x.py", "satir": 7, "aciklama": "", "oneri": "", "guven": 0.5})
        self.assertIsNone(iy._inceleme_coz('{"karar": "belki"}'))

    def test_large_diff_is_not_cut_reviewers_read_it_themselves(self):
        (self.proj / "buyuk.txt").write_text("BUYUKSATIR\n" * 9000, encoding="utf-8")  # ~99k karakter
        (self.proj / "a.txt").write_text("a\nDEGISTI\n", encoding="utf-8")
        kod, out, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex,agy,claude", "--json")
        self.assertEqual(kod, 0, err)
        s = json.loads(out)
        self.assertTrue(all(g["kendi_okudu"] for g in s["inceleyiciler"]))
        for cagri in self.calls():
            self.assertNotIn("BUYUKSATIR", cagri["istem"])
            self.assertIn("git diff HEAD", cagri["istem"])
            self.assertIn("buyuk.txt", cagri["istem"])
            self.assertIn("kısaltılmadı", cagri["istem"])
            if cagri["arac"] == "agy":
                ayar = json.loads(cagri["args"][cagri["args"].index("--settings") + 1])
                self.assertIn("command(git diff)", ayar["permissions"]["allow"])
            if cagri["arac"] == "claude":
                i = cagri["args"].index("--allowedTools")
                self.assertEqual(cagri["args"][i + 1], "Bash(git diff:*)")
                self.assertIn("plan", cagri["args"])

    def test_small_diff_goes_inline_but_agy_switches_earlier_than_stdin_workers(self):
        (self.proj / "orta.txt").write_text("ORTASATIR\n" * 2500, encoding="utf-8")  # ~25k: agy sınırını aşar
        kod, out, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex,agy", "--json")
        self.assertEqual(kod, 0, err)
        okudu = {g["arac"]: g["kendi_okudu"] for g in json.loads(out)["inceleyiciler"]}
        self.assertEqual(okudu, {"codex": False, "agy": True})

    def test_incele_is_reviews_the_job_worktree_and_excludes_the_implementer(self):
        kimlik, _, _, _ = self.wt_is()
        meta = self.meta(kimlik)
        once = len(self.calls())
        kod, out, err = self.cli("incele", "--is", kimlik, "--json")
        self.assertEqual(kod, 0, err)
        yeni = self.calls()[once:]
        self.assertEqual(sorted(c["arac"] for c in yeni), ["agy", "claude"])
        for c in yeni:
            self.assertEqual(Path(c["cwd"]).resolve(), Path(meta["dizin"]).resolve())
            self.assertIn("isci.txt", c["istem"])
            self.assertIn(meta["git_head_once"], c["istem"])
        kayit = self.meta(kimlik)["incelemeler"][-1]
        self.assertEqual((kayit["tur"], sorted(kayit["gecerli_araclar"]), kayit["karar"]), (1, ["agy", "claude"], "onay"))
        self.assertEqual(json.loads(out)["is"], kimlik)
        kod, _, err = self.cli("incele", "--is", kimlik, "--araclar", "codex")
        self.assertEqual(kod, 2)
        self.assertIn("kendi işini incelemez", err)
        once = len(self.calls())
        kod, _, err = self.cli("incele", "--is", kimlik, "--araclar", "codex,agy")
        self.assertEqual(kod, 0, err)
        self.assertEqual([c["arac"] for c in self.calls()[once:]], ["agy"])
        self.assertIn("listeden çıkarıldı", err)

    def test_schema_file_in_the_pack_matches_the_built_in_schema(self):
        self.assertEqual(json.loads((PACK / "inceleme.schema.json").read_text(encoding="utf-8")), iy.INCELEME_SEMASI)

    def test_serbest_keeps_the_old_free_text_review(self):
        self.degistir()
        kod, out, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex", "--serbest")
        self.assertEqual(kod, 0, err)
        self.assertNotIn("--output-schema", self.calls()[-1]["args"])
        self.assertIn("codex tamam", out)


class DonguTest(AkisBase):
    def dongu(self, *ek, arac="codex", inceleyici="agy", stdin="isci.txt dosyasına yaz\n"):
        argv = ["uygula-incele", "--dizin", str(self.proj), "--arac", arac, *(["--inceleyici", inceleyici] if inceleyici else []),
                *ek, "--json"]
        kod, out, err = self.cli(*argv, stdin=stdin)
        try:
            return kod, json.loads(out), err
        except ValueError:
            self.fail(f"JSON değil: {out!r} {err}")

    def yazar_cagrilari(self, arac="codex"):
        return [c for c in self.calls() if c["arac"] == arac and not c["sema"]]

    def test_gate_failure_skips_review_then_fix_round_passes(self):
        kod, v, err = self.dongu("--dogrula", IKI_SATIR)
        self.assertEqual(kod, 0, err)
        self.assertEqual((v["durum"], len(v["turlar"])), ("gecti", 2))
        t1, t2 = v["turlar"]
        self.assertFalse(t1["dogrulama"]["gecti"])
        self.assertEqual(t1["inceleme"], {"atlandi": "doğrulama kaldı"})
        self.assertIn("DOĞRULAMA KALDI", t1["duzeltme_mesaji"])
        self.assertTrue(t2["dogrulama"]["gecti"])
        self.assertEqual(t2["inceleme"]["karar"], "onay")
        yazar = self.yazar_cagrilari()
        self.assertEqual(len(yazar), 2)
        self.assertIn("resume", yazar[1]["args"])  # düzeltme aynı oturuma gider
        self.assertIn("DOĞRULAMA KALDI", yazar[1]["istem"])
        self.assertEqual(len([c for c in self.calls() if c["sema"]]), 1)  # yalnız 2. turda inceleme
        self.assertFalse((self.proj / "isci.txt").exists(), "döngü asla al yapmaz")
        kimlik = v["yazar_is"]
        self.assertTrue((self.home / "donguler" / v["kimlik"] / "dongu.json").is_file())
        # Kapı ve başka aileden inceleme tamam: al --kapi geçer.
        kod, _, err = self.cli("al", "--is", kimlik, "--kapi")
        self.assertEqual(kod, 0, err)
        self.assertTrue((self.proj / "isci.txt").exists())

    def test_text_summary_prints_manager_commands(self):
        kod, out, err = self.cli("uygula-incele", "--dizin", str(self.proj), "--arac", "codex", "--inceleyici", "agy",
                                 stdin="yaz\n")
        self.assertEqual(kod, 0, err)
        kimlik = json.loads((next((self.home / "donguler").iterdir()) / "dongu.json").read_text(encoding="utf-8"))["yazar_is"]
        for parca in (f"al --is {kimlik} --kapi", f"kabul --is {kimlik} --kanit", f"temizle --is {kimlik}", "durum: gecti"):
            self.assertIn(parca, out)
        self.assertIn("doğrulama komutu yok", err)

    def test_review_findings_go_back_to_the_same_session_and_second_round_passes(self):
        self.inceleme([karar("degisiklik_gerekli", bulgu("isci.txt", 1, "onemli", "ikinci satır eksik")),
                       karar("onay", bulgu("isci.txt", 2, "kucuk", "küçük not"))])
        kod, v, err = self.dongu()
        self.assertEqual(kod, 0, err)
        self.assertEqual((v["durum"], len(v["turlar"])), ("gecti", 2))
        self.assertEqual(v["turlar"][0]["inceleme"]["engelleyen"][0]["aciklama"], "ikinci satır eksik")
        istem = self.yazar_cagrilari()[1]["istem"]
        self.assertIn("[onemli] isci.txt:1: ikinci satır eksik", istem)
        self.assertIn("Öneri: düzelt", istem)

    def test_same_failing_gate_twice_stops_with_no_progress(self):
        kod, v, _ = self.dongu("--dogrula", KALIR, "--max-tur", "5")
        self.assertEqual(kod, 1)
        self.assertEqual((v["durum"], v["neden"], len(v["turlar"])), ("durdu", "ilerleme_yok", 2))
        self.assertEqual(len(self.yazar_cagrilari()), 2)
        self.assertFalse([c for c in self.calls() if c["sema"]])

    def test_same_blocking_findings_twice_stop_with_no_progress(self):
        self.inceleme([karar("degisiklik_gerekli", bulgu("isci.txt", 1, "kritik", "dosya biçimi yanlış: başlık yok")),
                       karar("degisiklik_gerekli", bulgu("isci.txt", 2, "kritik", "dosya biçimi yanlış, başlık yok"))])
        kod, v, _ = self.dongu("--max-tur", "5")
        self.assertEqual(kod, 1)
        self.assertEqual((v["neden"], len(v["turlar"])), ("ilerleme_yok", 2))

    def test_max_rounds(self):
        self.inceleme([karar("degisiklik_gerekli", bulgu("isci.txt", 1, "onemli", "birinci sorun: sıralama ters")),
                       karar("degisiklik_gerekli", bulgu("isci.txt", 40, "onemli", "tamamen başka bir şey: kodlama"))])
        kod, v, _ = self.dongu("--max-tur", "2")
        self.assertEqual(kod, 1)
        self.assertEqual((v["durum"], v["neden"], len(v["turlar"])), ("durdu", "max_tur", 2))
        self.assertEqual(len(self.yazar_cagrilari()), 2)

    def test_writer_denial_stops_at_once(self):
        os.environ["FAKE_MOD"] = "red"
        kod, v, _ = self.dongu(arac="agy", inceleyici="codex")
        self.assertEqual(kod, 1)
        self.assertEqual((v["durum"], v["neden"], len(v["turlar"])), ("durdu", "yazar_reddedildi", 1))
        self.assertEqual([c["arac"] for c in self.calls()], ["agy"])
        kod, out, _ = self.cli("dongu", "--id", v["kimlik"])
        self.assertIn("--izin KOMUT", out)

    def test_writer_error_stops(self):
        os.environ["FAKE_MOD"] = "hata"
        kod, v, _ = self.dongu()
        self.assertEqual((kod, v["neden"]), (1, "yazar_hata"))

    def test_reviewer_defaults_to_another_family_and_same_family_is_refused(self):
        kod, v, err = self.dongu(inceleyici=None)
        self.assertEqual(kod, 0, err)
        self.assertEqual(v["inceleyiciler"], ["claude"])
        kod, _, err = self.cli("uygula-incele", "--dizin", str(self.proj), "--arac", "codex", "--inceleyici", "codex",
                               stdin="x\n")
        self.assertEqual(kod, 2)
        self.assertIn("kendi işini incelemez", err)

    def test_token_budget_stops(self):
        self.inceleme(karar("degisiklik_gerekli", bulgu("isci.txt", 1, "onemli", "hep aynı değil " + "x")))
        kod, v, _ = self.dongu("--max-token", "10", "--max-tur", "5")
        self.assertEqual((kod, v["neden"], len(v["turlar"])), (1, "butce", 1))
        self.assertGreater(v["harcama"]["token"], 10)

    def test_needs_a_git_repo(self):
        duz = self.root / "duz"
        duz.mkdir()
        kod, _, err = self.cli("uygula-incele", "--dizin", str(duz), "--arac", "codex", "--inceleyici", "agy", stdin="x\n")
        self.assertEqual(kod, 2)
        self.assertIn("git deposu", err)

    def test_arka_runs_detached_and_dongu_bekle_reports(self):
        bin_ = self.root / "bin"
        bin_.mkdir()
        for arac in ("codex", "agy"):
            if os.name == "nt":
                (bin_ / f"{arac}.cmd").write_text(f'@"{sys.executable}" "{FAKE}" {arac} %*\r\n', encoding="utf-8")
            else:
                sarmal = bin_ / arac
                sarmal.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" {arac} "$@"\n', encoding="utf-8")
                sarmal.chmod(0o755)
        ortam = dict(os.environ, ISCI_YONET_HOME=str(self.home), PATH=str(bin_) + os.pathsep + os.environ.get("PATH", ""))
        basla = time.monotonic()
        r = subprocess.run([sys.executable, str(PACK / "isci_yonet.py"), "--json", "uygula-incele", "--arac", "codex",
                            "--inceleyici", "agy", "--dizin", str(self.proj), "--dogrula", IKI_SATIR, "--arka"],
                           input="yaz\n", capture_output=True, text=True, encoding="utf-8", env=ortam, timeout=60)
        self.assertLess(time.monotonic() - basla, 10)
        self.assertEqual(r.returncode, 0, r.stderr)
        veri = json.loads(r.stdout)
        self.assertEqual(veri["durum"], "calisiyor")
        kod, out, err = self.cli("dongu", "--id", veri["kimlik"], "--bekle", "60", "--json")
        self.assertEqual(kod, 0, out + err)
        v = json.loads(out)
        self.assertEqual((v["durum"], len(v["turlar"])), ("gecti", 2))
        _, out, _ = self.cli("dongu")
        self.assertIn(veri["kimlik"], out)


if __name__ == "__main__":
    unittest.main()
