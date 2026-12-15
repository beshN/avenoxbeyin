"""İşçi: cross-agent delegation pack. No network, no real claude/codex/agy:
a Python stand-in (tests/fixtures/sahte_cli.py) plays all three CLIs."""
import importlib.util
import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "src/isci"
FAKE = ROOT / "tests/fixtures/sahte_cli.py"
HAS_GIT = bool(shutil.which("git"))


def load_module():
    spec = importlib.util.spec_from_file_location("isci_yonet_extras", PACK / "isci_yonet.py")
    module = importlib.util.module_from_spec(spec)
    eski = sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # keep the pack free of __pycache__
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = eski
    return module


iy = load_module()


def git(dizin, *args):
    subprocess.run(["git", "-C", str(dizin), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        # Windows: biten koşucu günlüğü bir an kilitli kalabilir; temizlik testi düşürmesin.
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.proj = self.root / "proj"
        self.proj.mkdir()
        self.log = self.root / "calls.jsonl"
        self.codex_home = self.root / "codex"
        self.env = patch.dict(os.environ, {"FAKE_LOG": str(self.log), "FAKE_MOD": "", "CLAUDECODE": "1",
                                           "CODEX_HOME": str(self.codex_home)})
        self.env.start()
        for ad in ("ISCI_YONET_DERINLIK", "ISCI_YONET_ZINCIR", "ISCI_YONET_MAX_DERINLIK", "ISCI_YONET_ARAC",
                   "ISCI_YONET_UST_IS", "ISCI_YONET_ISCI"):
            os.environ.pop(ad, None)
        self.patches = [patch.object(iy, "KOK", self.home), patch.object(iy, "ISLER", self.home / "isler"),
                        patch.object(iy, "WORKTREE", self.home / "worktree"),
                        patch.object(iy, "AYAR", self.home / "ayar.json"),
                        patch.object(iy, "_bul", lambda arac: [sys.executable, str(FAKE), arac])]
        for p in self.patches:
            p.start()

    def tearDown(self):
        self.durdur_arka_isler()
        for p in self.patches:
            p.stop()
        self.env.stop()
        if HAS_GIT and (self.proj / ".git").exists():
            subprocess.run(["git", "-C", str(self.proj), "worktree", "prune"], capture_output=True)
        self.tmp.cleanup()

    def git_proj(self):
        git(self.proj, "init", "-q")
        git(self.proj, "config", "core.autocrlf", "false")  # Windows runner'ları true getirir: baytlar aynen kalsın
        (self.proj / "a.txt").write_text("a\n", encoding="utf-8")
        git(self.proj, "add", ".")
        git(self.proj, "commit", "-qm", "ilk")

    def cli(self, *argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            kod = iy.main(list(argv))
        return kod, out.getvalue(), err.getvalue()

    def durdur_arka_isler(self):
        """Arka planda kalan işleri iptal et ve bitmelerini bekle (geçici klasör silinmeden önce)."""
        isler = self.home / "isler"
        if not isler.is_dir():
            return
        bekleyen = []
        for d in isler.iterdir():
            try:
                if json.loads((d / "meta.json").read_text(encoding="utf-8")).get("durum") == "calisiyor":
                    (d / "iptal").write_text("x", encoding="utf-8")
                    bekleyen.append(d)
            except (OSError, ValueError):
                pass
        son = time.monotonic() + 20
        for d in bekleyen:
            while time.monotonic() < son:
                try:
                    if json.loads((d / "meta.json").read_text(encoding="utf-8")).get("durum") != "calisiyor":
                        break
                except (OSError, ValueError):
                    pass
                time.sleep(0.2)

    def meta(self, kimlik):
        return json.loads((self.home / "isler" / kimlik / "meta.json").read_text(encoding="utf-8"))

    def tek_is(self, sonek=""):
        return next(d.name for d in (self.home / "isler").iterdir() if d.name.endswith(sonek))

    def bekle_kosul(self, kosul, sure=20, aciklama="koşul"):
        son = time.monotonic() + sure
        while time.monotonic() < son:
            deger = kosul()
            if deger:
                return deger
            time.sleep(0.1)
        self.fail(f"{aciklama} {sure} sn içinde gerçekleşmedi")

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(s) for s in self.log.read_text(encoding="utf-8").splitlines() if s.strip()]


class CalistirTest(Base):
    def test_each_worker_gets_its_headless_flags_and_session_is_recorded(self):
        beklenen = {"claude": ("cl-oturum", ["-p", "--output-format", "stream-json", "--verbose",
                                             "--permission-mode", "acceptEdits"]),
                    "codex": ("cx-oturum", ["exec", "-s", "workspace-write", "-C", str(self.proj.resolve())]),
                    "agy": ("agy-oturum", ["--add-dir", str(self.proj.resolve()), "--mode", "accept-edits",
                                           "--sandbox"])}
        for arac, (oturum, bayraklar) in beklenen.items():
            with self.subTest(arac=arac):
                kod, out, err = self.cli("calistir", "--arac", arac, "--dizin", str(self.proj), "--etiket", arac,
                                         stdin="isci.txt dosyasına yaz\n")
                self.assertEqual(kod, 0, err)
                self.assertIn(f"{arac} tamam", out)
                self.assertIn("<<<ISCI-CIKTI ", out)
                cagri = self.calls()[-1]
                for bayrak in bayraklar:
                    self.assertIn(bayrak, cagri["args"])
                kimlik = next(d.name for d in (self.home / "isler").iterdir() if d.name.endswith(arac))
                meta = json.loads((self.home / "isler" / kimlik / "meta.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["oturum_id"], oturum)
                self.assertEqual(meta["son_cikis_kodu"], 0)
        self.assertEqual((self.proj / "isci.txt").read_text(encoding="utf-8").split(), ["claude", "codex", "agy"])

    def test_brief_is_wrapped_with_shared_rules_unless_raw(self):
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="GOREV-X\n")
        istem = self.calls()[-1]["istem"]
        self.assertIn("GOREV-X", istem)
        self.assertIn("Commit atma", istem)
        self.assertIn("Başka bir ajana iş devretme", istem)
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--ham", stdin="GOREV-Y\n")
        self.assertEqual(self.calls()[-1]["istem"], "GOREV-Y\n")

    def test_devam_resumes_the_same_worker_session(self):
        beklenen = {"claude": ["--resume", "cl-oturum"], "codex": ["resume", "cx-oturum"],
                    "agy": ["--conversation", "agy-oturum"]}
        for arac, bayraklar in beklenen.items():
            with self.subTest(arac=arac):
                self.cli("calistir", "--arac", arac, "--dizin", str(self.proj), "--etiket", f"d{arac}", stdin="ilk\n")
                kimlik = next(d.name for d in (self.home / "isler").iterdir() if d.name.endswith(f"d{arac}"))
                kod, out, err = self.cli("devam", "--is", kimlik, stdin="duzelt\n")
                self.assertEqual(kod, 0, err)
                args = self.calls()[-1]["args"]
                i = args.index(bayraklar[0])
                self.assertEqual(args[i + 1], bayraklar[1])
                self.assertIn("tur: 2", out)

    def test_read_only_roles_force_read_only_mode(self):
        for arac, bayrak in (("claude", "plan"), ("codex", "read-only"), ("agy", "plan")):
            with self.subTest(arac=arac):
                kod, out, err = self.cli("calistir", "--arac", arac, "--dizin", str(self.proj), "--rol", "inceleyici",
                                         stdin="incele\n")
                self.assertEqual(kod, 0, err)
                self.assertIn(bayrak, self.calls()[-1]["args"])
                self.assertIn("kip: read-only", out)
        self.assertFalse((self.proj / "isci.txt").exists())

    def test_model_comes_from_settings_then_flag(self):
        self.cli("ayar", "--arac", "codex", "--model", "astra", "--varsayilan")
        self.cli("ayar", "--arac", "agy", "--model", "gemini-x")
        self.cli("calistir", "--dizin", str(self.proj), stdin="x\n")
        args = self.calls()[-1]["args"]
        self.assertEqual(args[args.index("-m") + 1], "astra")
        self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), stdin="x\n")
        args = self.calls()[-1]["args"]
        self.assertEqual(args[args.index("--model") + 1], "gemini-x")
        self.cli("calistir", "--arac", "agy", "--model", "gemini-y", "--dizin", str(self.proj), stdin="x\n")
        args = self.calls()[-1]["args"]
        self.assertEqual(args[args.index("--model") + 1], "gemini-y")

    def test_schema_and_claude_limits_are_passed(self):
        sema = self.root / "sema.json"
        sema.write_text('{"type":"object"}', encoding="utf-8")
        kod, out, _ = self.cli("calistir", "--arac", "claude", "--dizin", str(self.proj), "--sema", str(sema),
                               "--butce-usd", "2", "--max-tur", "7", stdin="x\n")
        args = self.calls()[-1]["args"]
        self.assertEqual(args[args.index("--json-schema") + 1], '{"type":"object"}')
        self.assertEqual(args[args.index("--max-budget-usd") + 1], "2.0")
        self.assertEqual(args[args.index("--max-turns") + 1], "7")
        self.assertIn('"karar": "onay"', out)
        self.assertIn("maliyet_usd: 0.25", out)
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--sema", str(sema), stdin="x\n")
        self.assertIn("--output-schema", self.calls()[-1]["args"])
        self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), "--sema", str(sema), stdin="x\n")
        self.assertIn("--json-schema", self.calls()[-1]["args"])

    def test_claude_command_permissions_come_from_settings_and_flag_but_not_read_only(self):
        self.cli("ayar", "--claude-izin", "Bash(npm test:*)")
        self.cli("calistir", "--arac", "claude", "--dizin", str(self.proj), "--izin", "Bash(git diff:*)", stdin="x\n")
        args = self.calls()[-1]["args"]
        i = args.index("--allowedTools")
        self.assertEqual(args[i + 1:i + 3], ["Bash(npm test:*)", "Bash(git diff:*)"])
        self.cli("calistir", "--arac", "claude", "--dizin", str(self.proj), "--rol", "inceleyici", stdin="x\n")
        self.assertNotIn("--allowedTools", self.calls()[-1]["args"])
        self.cli("ayar", "--claude-izin")
        self.cli("calistir", "--arac", "claude", "--dizin", str(self.proj), stdin="x\n")
        self.assertNotIn("--allowedTools", self.calls()[-1]["args"])

    def test_agy_success_with_denied_writes_is_reported_as_failure(self):
        os.environ["FAKE_MOD"] = "red"
        kod, out, _ = self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), stdin="yaz\n")
        self.assertIn("REDDEDILEN_ISLEMLER", out)
        self.assertEqual(kod, 1)
        self.assertIn("HATA: agy bazı işlemleri reddetti (rm -rf build; ls && git status)", out)

    def test_text_given_instead_of_file_is_a_clear_error(self):
        kod, out, err = self.cli("danis", "--dizin", str(self.proj), "--araclar", "codex", "--soru", "x*x mi x**2 mi?")
        self.assertEqual(kod, 2)
        self.assertIn("dosya yolu bekler", err)
        self.assertEqual(self.calls(), [])

    def test_devam_izin_adds_permission_to_the_same_session(self):
        os.environ["FAKE_MOD"] = "red"
        self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), "--etiket", "r", stdin="yaz\n")
        kimlik = next(d.name for d in (self.home / "isler").iterdir())
        os.environ["FAKE_MOD"] = ""
        kod, out, err = self.cli("devam", "--is", kimlik, "--izin", "npm", stdin="devam et\n")
        self.assertEqual(kod, 0, err)
        args = self.calls()[-1]["args"]
        self.assertEqual(args[args.index("--conversation") + 1], "agy-oturum")
        self.assertIn("command(npm)", json.loads(args[args.index("--settings") + 1])["permissions"]["allow"])
        self.assertIn("Artık şu komutlar da izinli: npm", args[args.index("-p") + 1])
        meta = json.loads((self.home / "isler" / kimlik / "meta.json").read_text(encoding="utf-8"))
        self.assertIn("npm", meta["sinir"]["izin"])
        kod, _, err = self.cli("devam", "--is", kimlik, "--izin", "npm", stdin="x\n")
        self.assertEqual(kod, 0, err)
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--etiket", "c", stdin="x\n")
        cx = next(d.name for d in (self.home / "isler").iterdir() if d.name.endswith("-c"))
        kod, _, err = self.cli("devam", "--is", cx, "--izin", "npm", stdin="x\n")
        self.assertEqual(kod, 2)
        self.assertIn("yalnız claude ve agy", err)

    def test_agy_izin_becomes_session_settings(self):
        self.cli("ayar", "--agy-izin", "python3")
        self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), "--izin", "command(npm)", stdin="x\n")
        args = self.calls()[-1]["args"]
        ayar = json.loads(args[args.index("--settings") + 1])
        varsayilan = ["command(git status)", "command(git diff)", "command(git log)", "command(ls)", "command(pwd)"]
        istem = args[args.index("-p") + 1]
        self.assertIn("Yalnız şu kabuk komutları izinli: git status, git diff, git log, ls, pwd, python3, command(npm)", istem)
        # toolPermission sabit: kullanıcının kayıtlı "always-proceed" ayarı işçiye geçmez.
        self.assertEqual(ayar, {"toolPermission": "request-review",
                                "permissions": {"allow": [*varsayilan, "command(python3)", "command(npm)"]}})
        self.assertIn("--disable-slash-commands", args)
        self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), "--rol", "inceleyici", stdin="x\n")
        args = self.calls()[-1]["args"]
        self.assertEqual(json.loads(args[args.index("--settings") + 1])["permissions"]["allow"], varsayilan)
        self.cli("ayar", "--agy-izin")
        self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), stdin="x\n")
        args = self.calls()[-1]["args"]
        self.assertEqual(json.loads(args[args.index("--settings") + 1])["permissions"]["allow"], varsayilan)

    def test_worker_failures_give_nonzero_exit_and_reason(self):
        os.environ["FAKE_MOD"] = "hata"
        for arac, neden in (("codex", "model yok"), ("agy", "kota doldu"), ("claude", "error_max_turns")):
            with self.subTest(arac=arac):
                kod, out, _ = self.cli("calistir", "--arac", arac, "--dizin", str(self.proj), stdin="x\n")
                self.assertEqual(kod, 1)
                self.assertIn(f"HATA: {neden}", out)

    def test_timeout_kills_a_hanging_worker(self):
        os.environ["FAKE_MOD"] = "uyku"
        with patch.object(iy, "ZAMAN_PAYI", 0):
            kod, out, _ = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--zaman-asimi", "1",
                                   stdin="x\n")
        self.assertNotEqual(kod, 0)
        self.assertIn("zaman aşımı", out)

    def test_timeout_stops_the_whole_process_tree(self):
        os.environ["FAKE_MOD"] = "cocuk"
        basla = time.monotonic()
        with patch.object(iy, "ZAMAN_PAYI", 0):
            kod, out, _ = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--zaman-asimi", "1",
                                   stdin="x\n")
        self.assertLess(time.monotonic() - basla, 15, "a child of the launcher kept the worker alive")
        self.assertNotEqual(kod, 0)
        self.assertIn("zaman aşımı", out)

    def test_unknown_mode_is_refused_even_from_a_plan(self):
        with self.assertRaises(iy.Hata):
            iy.is_baslat("codex", self.proj, "x", kip="danger-full-access")
        plan = self.root / "plan.json"
        plan.write_text(json.dumps([{"arac": "codex", "brief": "x", "kip": "danger-full-access"}]), encoding="utf-8")
        kod, out, _ = self.cli("paralel", "--dizin", str(self.proj), "--plan", str(plan))
        self.assertEqual(kod, 1)
        self.assertIn("bilinmeyen kip", out)
        self.assertEqual(self.calls(), [])

    def test_missing_brief_and_bad_label_are_clear_errors(self):
        kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="   ")
        self.assertEqual(kod, 2)
        self.assertIn("brief boş", err)
        kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--etiket", "a b", stdin="x")
        self.assertEqual(kod, 2)
        self.assertIn("--etiket", err)


class KontrolTest(Base):
    def test_codex_model_catalog_lists_only_selectable_models(self):
        self.assertEqual(iy._codex_modelleri(iy._bul("codex")), "gpt-6.3-astra")


class GuardTest(Base):
    def test_child_env_carries_depth_chain_and_drops_nested_claude_marker(self):
        self.cli("calistir", "--arac", "claude", "--dizin", str(self.proj), stdin="x\n")
        cagri = self.calls()[-1]
        self.assertEqual(cagri["derinlik"], "1")
        self.assertEqual(cagri["zincir"], "claude")
        self.assertIsNone(cagri["claudecode"])
        # İşçinin Beyin kancaları kapalı: doğrulanmamış makbuz/oturum kartı yazamaz.
        self.assertEqual(cagri["beyin_skip"], "1")

    def test_worker_cannot_delegate_again_by_default(self):
        os.environ["ISCI_YONET_DERINLIK"] = "1"
        kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="x\n")
        self.assertEqual(kod, 2)
        self.assertIn("derinliği sınırı", err)
        self.assertEqual(self.calls(), [])

    def test_same_worker_twice_in_chain_is_a_loop(self):
        # Ayar yöneticide yapılır: işçinin içinden `ayar` yazımı reddedilir.
        self.assertEqual(self.cli("ayar", "--max-derinlik", "3")[0], 0)
        os.environ.update({"ISCI_YONET_DERINLIK": "1", "ISCI_YONET_ZINCIR": "codex"})
        kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="x\n")
        self.assertEqual(kod, 2)
        self.assertIn("döngü", err)
        kod, _, err = self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), stdin="x\n")
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.calls()[-1]["zincir"], "codex,agy")


class CokluTest(Base):
    def test_danis_asks_every_worker_read_only_in_parallel(self):
        kod, out, err = self.cli("danis", "--dizin", str(self.proj), "--araclar", "claude,codex,agy",
                                 "--model", "agy=gemini-x", stdin="Hangi yaklaşım daha iyi?\n")
        self.assertEqual(kod, 0, err)
        self.assertIn("3/3 işçi", out)
        cagrilar = {c["arac"]: c["args"] for c in self.calls()}
        self.assertEqual(set(cagrilar), {"claude", "codex", "agy"})
        self.assertIn("plan", cagrilar["claude"])
        self.assertIn("read-only", cagrilar["codex"])
        self.assertIn("gemini-x", cagrilar["agy"])
        self.assertFalse((self.proj / "isci.txt").exists())

    def test_danis_reports_a_missing_worker_without_stopping_others(self):
        gercek = iy._bul

        def bul(arac):
            if arac == "agy":
                raise iy.Hata("`agy` bulunamadı.")
            return gercek(arac)
        with patch.object(iy, "_bul", bul):
            kod, out, _ = self.cli("danis", "--dizin", str(self.proj), "--araclar", "codex,agy", stdin="soru\n")
        self.assertEqual(kod, 1)
        self.assertIn("1/2 işçi", out)
        self.assertIn("agy` bulunamadı", out)

    @unittest.skipUnless(HAS_GIT, "git yok")
    def test_incele_sends_tracked_and_new_file_diff_to_reviewers(self):
        self.git_proj()
        (self.proj / "a.txt").write_text("a\nDEGISTI\n", encoding="utf-8")
        (self.proj / "yeni.py").write_text("print('YENI')\n", encoding="utf-8")
        kod, out, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex,agy", "--odak", "güvenlik")
        self.assertEqual(kod, 0, err)
        for cagri in self.calls():
            self.assertIn("+DEGISTI", cagri["istem"])
            self.assertIn("yeni dosya: yeni.py", cagri["istem"])
            self.assertIn("güvenlik", cagri["istem"])
            self.assertIn("kod inceleyici", cagri["istem"])

    @unittest.skipUnless(HAS_GIT, "git yok")
    def test_incele_reads_new_files_with_non_ascii_names(self):
        self.git_proj()
        (self.proj / "şema.txt").write_text("ICERIK\n", encoding="utf-8")
        kod, _, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex")
        self.assertEqual(kod, 0, err)
        self.assertIn("ICERIK", self.calls()[-1]["istem"])

    @unittest.skipUnless(HAS_GIT, "git yok")
    def test_incele_without_changes_is_an_error(self):
        self.git_proj()
        kod, _, err = self.cli("incele", "--dizin", str(self.proj), "--araclar", "codex")
        self.assertEqual(kod, 2)
        self.assertIn("fark yok", err)


@unittest.skipUnless(HAS_GIT, "git yok")
class WorktreeTest(Base):
    def test_worktree_isolates_then_al_applies_and_temizle_removes(self):
        self.git_proj()
        kod, out, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--worktree",
                                 "--etiket", "wt", stdin="yaz\n")
        self.assertEqual(kod, 0, err)
        self.assertFalse((self.proj / "isci.txt").exists())
        kimlik = next(d.name for d in (self.home / "isler").iterdir())
        meta = json.loads((self.home / "isler" / kimlik / "meta.json").read_text(encoding="utf-8"))
        self.assertTrue((Path(meta["dizin"]) / "isci.txt").exists())
        self.assertIn("worktree_dali: isci/", out)
        kod, out, err = self.cli("al", "--is", kimlik)
        self.assertEqual(kod, 0, err)
        self.assertEqual((self.proj / "isci.txt").read_text(encoding="utf-8"), "codex\n")
        staged = subprocess.run(["git", "-C", str(self.proj), "diff", "--cached", "--name-only"],
                                capture_output=True, text=True).stdout
        self.assertEqual(staged.strip(), "", "al must not stage the user's index")
        kod, out, err = self.cli("temizle", "--is", kimlik, "--dal-sil")
        self.assertEqual(kod, 0, err)
        self.assertFalse(Path(meta["dizin"]).exists())

    def test_al_leaves_build_junk_out_and_preview_applies_nothing(self):
        self.git_proj()
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--worktree", stdin="x\n")
        kimlik = next(d.name for d in (self.home / "isler").iterdir())
        wt = Path(json.loads((self.home / "isler" / kimlik / "meta.json").read_text(encoding="utf-8"))["dizin"])
        (wt / "__pycache__").mkdir()
        (wt / "__pycache__" / "k.cpython-313.pyc").write_bytes(b"\x00pyc")
        (wt / "web" / "node_modules" / "x").mkdir(parents=True)
        (wt / "web" / "node_modules" / "x" / "i.js").write_text("1\n", encoding="utf-8")
        kod, out, err = self.cli("al", "--is", kimlik, "--onizle")
        self.assertEqual(kod, 0, err)
        self.assertIn("isci.txt", out)
        self.assertNotIn(".pyc", out.split("Yamaya alınmayan")[0])
        self.assertFalse((self.proj / "isci.txt").exists(), "preview must not apply")
        kod, out, err = self.cli("al", "--is", kimlik)
        self.assertEqual(kod, 0, err)
        self.assertIn("Yamaya alınmayan artık dosya: 2", out)
        self.assertTrue((self.proj / "isci.txt").exists())
        self.assertFalse((self.proj / "__pycache__").exists())
        self.assertFalse((self.proj / "web").exists())

    def test_al_keeps_crlf_and_non_utf8_bytes(self):
        self.git_proj()
        (self.proj / "crlf.txt").write_bytes(b"bir\r\niki\r\n")
        git(self.proj, "add", ".")
        git(self.proj, "commit", "-qm", "crlf")
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--worktree", stdin="x\n")
        kimlik = next(d.name for d in (self.home / "isler").iterdir())
        wt = Path(json.loads((self.home / "isler" / kimlik / "meta.json").read_text(encoding="utf-8"))["dizin"])
        (wt / "crlf.txt").write_bytes(b"bir\r\nUC\r\n")
        (wt / "cp1254.txt").write_bytes("şğı\n".encode("cp1254"))
        kod, _, err = self.cli("al", "--is", kimlik)
        self.assertEqual(kod, 0, err)
        self.assertEqual((self.proj / "crlf.txt").read_bytes(), b"bir\r\nUC\r\n")
        self.assertEqual((self.proj / "cp1254.txt").read_bytes(), "şğı\n".encode("cp1254"))

    def test_subfolder_job_runs_in_matching_worktree_folder_and_al_brings_every_change(self):
        self.git_proj()
        alt = self.proj / "alt"
        alt.mkdir()
        (alt / "b.txt").write_text("b\n", encoding="utf-8")
        git(self.proj, "add", ".")
        git(self.proj, "commit", "-qm", "alt")
        kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(alt), "--worktree", stdin="x\n")
        self.assertEqual(kod, 0, err)
        meta = json.loads(next((self.home / "isler").iterdir()).joinpath("meta.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(self.calls()[-1]["cwd"]).name, "alt")
        (Path(meta["worktree_kok"]) / "a.txt").write_text("a\nUST\n", encoding="utf-8")
        kod, _, err = self.cli("al", "--is", meta["kimlik"])
        self.assertEqual(kod, 0, err)
        self.assertEqual((alt / "isci.txt").read_text(encoding="utf-8"), "codex\n")
        self.assertEqual((self.proj / "a.txt").read_text(encoding="utf-8"), "a\nUST\n")

    def test_temizle_reports_the_branch_honestly_when_the_folder_is_already_gone(self):
        self.git_proj()
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--worktree", stdin="x\n")
        meta = json.loads(next((self.home / "isler").iterdir()).joinpath("meta.json").read_text(encoding="utf-8"))
        shutil.rmtree(meta["worktree_kok"])
        kod, out, err = self.cli("temizle", "--is", meta["kimlik"], "--dal-sil")
        self.assertEqual(kod, 0, err)
        self.assertIn("dal silindi", out)
        dallar = subprocess.run(["git", "-C", str(self.proj), "branch", "--list", meta["dal"]],
                                capture_output=True, text=True).stdout
        self.assertEqual(dallar.strip(), "")

    def test_paralel_runs_writers_in_separate_worktrees(self):
        self.git_proj()
        plan = self.root / "plan.json"
        plan.write_text(json.dumps([{"arac": "codex", "brief": "backend", "etiket": "be"},
                                    {"arac": "agy", "brief": "arayuz", "etiket": "fe"},
                                    {"arac": "claude", "brief": "incele", "rol": "inceleyici"}]), encoding="utf-8")
        kod, out, err = self.cli("paralel", "--dizin", str(self.proj), "--plan", str(plan))
        self.assertEqual(kod, 0, err)
        self.assertIn("3/3 işçi", out)
        cwd = {c["arac"]: c["cwd"] for c in self.calls()}
        self.assertNotEqual(cwd["codex"], cwd["agy"])
        self.assertEqual(Path(cwd["claude"]).resolve(), self.proj.resolve())  # read-only: no worktree
        self.assertFalse((self.proj / "isci.txt").exists())

    def test_worktree_needs_a_git_repo(self):
        kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--worktree", stdin="x\n")
        self.assertEqual(kod, 2)
        self.assertIn("git deposu", err)


class DurumKaydiTest(Base):
    def test_meta_is_written_atomically_with_os_replace(self):
        cagrilar = []
        gercek = os.replace

        def kaydet(kaynak, hedef):
            cagrilar.append(Path(hedef).name)
            return gercek(kaynak, hedef)
        with patch.object(iy.os, "replace", kaydet):
            kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="x\n")
        self.assertEqual(kod, 0, err)
        self.assertIn("meta.json", cagrilar)
        self.assertIn("sonuc.json", cagrilar)
        self.assertEqual(cagrilar[-1], "sonuc.json", "sonuc.json is the last write of a turn")
        d = self.home / "isler" / self.tek_is()
        self.assertEqual([y.name for y in d.iterdir() if y.name.endswith(".tmp")], [])

    def test_each_ending_sets_durum_and_writes_sonuc_json(self):
        durumlar = {"": ("bitti", 0), "hata": ("hata", 1)}
        for mod, (beklenen, kod_) in durumlar.items():
            with self.subTest(mod=mod):
                os.environ["FAKE_MOD"] = mod
                kod, out, _ = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--etiket",
                                       f"m{mod or 'ok'}", stdin="x\n")
                self.assertEqual(kod, kod_)
                kimlik = self.tek_is(f"m{mod or 'ok'}")
                self.assertEqual(self.meta(kimlik)["durum"], beklenen)
                sonuc = json.loads((self.home / "isler" / kimlik / "sonuc.json").read_text(encoding="utf-8"))
                for alan in ("kimlik", "arac", "model", "tur", "durum", "cikis_kodu", "hata", "reddedilen",
                             "degisen_dosyalar", "son_mesaj_yolu", "kullanim", "bitis"):
                    self.assertIn(alan, sonuc)
                self.assertEqual(sonuc["durum"], beklenen)
                self.assertEqual(sonuc["cikis_kodu"], kod_)
                self.assertIn(f"durum: {beklenen}", out)

    def test_timeout_sets_zaman_asimi(self):
        os.environ["FAKE_MOD"] = "uyku"
        with patch.object(iy, "ZAMAN_PAYI", 0):
            self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--zaman-asimi", "1", stdin="x\n")
        self.assertEqual(self.meta(self.tek_is())["durum"], "zaman_asimi")

    def test_unexpected_exception_still_closes_the_job_as_hata(self):
        def patla(*a, **k):
            raise RuntimeError("beklenmedik")
        with patch.object(iy, "_kos", patla), self.assertRaises(RuntimeError):
            iy.is_baslat("codex", self.proj, "x")
        kimlik = self.tek_is()
        self.assertEqual(self.meta(kimlik)["durum"], "hata")
        self.assertIn("beklenmedik", self.meta(kimlik)["hata"])
        sonuc = json.loads((self.home / "isler" / kimlik / "sonuc.json").read_text(encoding="utf-8"))
        self.assertEqual(sonuc["durum"], "hata")


class KullanimTest(Base):
    def defter(self):
        yol = self.home / "kullanim.jsonl"
        return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines() if s.strip()]

    def test_codex_usage_goes_to_meta_and_ledger_and_rate_limits_come_from_the_rollout(self):
        self.cli("ayar", "--arac", "codex", "--model", "gpt-test")
        kod, out, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="x\n")
        self.assertEqual(kod, 0, err)
        meta = self.meta(self.tek_is())
        self.assertEqual(meta["kullanim"]["girdi_token"], 1000)
        self.assertEqual(meta["kullanim"]["onbellek_okuma_token"], 600)
        self.assertEqual(meta["kullanim"]["cikti_token"], 200)
        self.assertEqual(meta["kullanim"]["akil_yurutme_token"], 50)
        self.assertIn("kullanim:", out)
        satir, = self.defter()
        self.assertEqual((satir["arac"], satir["model"], satir["tur"], satir["girdi_token"]), ("codex", "gpt-test", 1, 1000))
        limit = json.loads((self.home / "limitler.json").read_text(encoding="utf-8"))["codex"]
        # Son token_count kaydı geçerlidir; başka oturumun dosyası (%99) okunmaz.
        self.assertEqual(limit["primary"]["used_percent"], 42.0)
        self.assertEqual(limit["secondary"]["window_minutes"], 10080)
        self.assertEqual(limit["plan_type"], "plus")
        self.assertIn("ts", limit)

    def test_claude_cost_is_a_list_price_estimate_and_resumed_turns_are_not_double_counted(self):
        self.cli("calistir", "--arac", "claude", "--dizin", str(self.proj), stdin="x\n")
        kimlik = self.tek_is()
        meta = self.meta(kimlik)
        self.assertEqual(meta["kullanim"]["tahmini_maliyet_usd"], 0.25)
        self.assertEqual(meta["kullanim"]["dusunme_token"], 12)
        self.assertEqual(meta["kullanim"]["onbellek_yazma_token"], 300)
        kod, out, err = self.cli("devam", "--is", kimlik, stdin="y\n")
        self.assertEqual(kod, 0, err)
        meta = self.meta(kimlik)
        # claude total_cost_usd devam edilen oturumda birikir: 0.25 + 0.15 = 0.40, 0.65 değil.
        self.assertAlmostEqual(meta["maliyet_usd"], 0.40)
        self.assertAlmostEqual(self.defter()[-1]["tahmini_maliyet_usd"], 0.15)
        self.assertEqual(meta["kullanim"]["cikti_token"], 240)
        limit = json.loads((self.home / "limitler.json").read_text(encoding="utf-8"))["claude"]
        self.assertEqual(limit["rate_limit_info"]["rateLimitType"], "seven_day")

    def test_agy_usage_includes_thinking_tokens(self):
        self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), stdin="x\n")
        meta = self.meta(self.tek_is())
        self.assertEqual(meta["kullanim"]["dusunme_token"], 30)
        self.assertEqual(meta["kullanim"]["girdi_token"], 500)

    def test_broken_codex_home_never_fails_the_job(self):
        bozuk = self.root / "bozuk"
        bozuk.write_text("dosya, klasör değil", encoding="utf-8")
        os.environ["CODEX_HOME"] = str(bozuk)
        kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="x\n")
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.meta(self.tek_is())["durum"], "bitti")

    def test_kullanim_command_sums_per_worker_and_model_and_shows_limits(self):
        for arac in ("codex", "codex", "claude"):
            self.cli("calistir", "--arac", arac, "--dizin", str(self.proj), stdin="x\n")
        kod, out, err = self.cli("kullanim", "--json")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        gruplar = {(g["arac"], g["model"]): g for g in veri["gruplar"]}
        codex = next(g for (a, _), g in gruplar.items() if a == "codex")
        self.assertEqual(codex["tur"], 2)
        self.assertEqual(codex["girdi_token"], 2000)
        claude = next(g for (a, _), g in gruplar.items() if a == "claude")
        self.assertEqual(claude["model"], "claude-test-model")
        self.assertAlmostEqual(claude["tahmini_maliyet_usd"], 0.25)
        self.assertEqual(veri["limitler"]["codex"]["primary"]["used_percent"], 42.0)
        kod, out, _ = self.cli("kullanim", "--gun", "1")
        self.assertEqual(kod, 0)
        self.assertIn("codex", out)
        self.assertIn("%42", out)
        self.assertIn("liste fiyat", out)


class ArkaPlanTest(Base):
    def setUp(self):
        super().setUp()
        self.patches.append(patch.object(iy, "KALP_ARALIK", 0.5))
        self.patches[-1].start()

    def arka(self, *ek, arac="codex", stdin="x\n"):
        basla = time.monotonic()
        kod, out, err = self.cli("calistir", "--arac", arac, "--dizin", str(self.proj), "--arka", *ek, stdin=stdin)
        self.assertEqual(kod, 0, err)
        self.assertLess(time.monotonic() - basla, 5, "--arka must return immediately")
        return self.tek_is(), out

    def durum(self, kimlik):
        kod, out, err = self.cli("durum", "--is", kimlik, "--json")
        self.assertEqual(kod, 0, err)
        return json.loads(out)

    def test_arka_returns_at_once_then_bekle_prints_the_same_summary(self):
        os.environ["FAKE_MOD"] = "yavas"
        kimlik, out = self.arka()
        self.assertIn(kimlik, out)
        self.assertIn("bekle --is", out)
        # Ebeveyn klasörü ve meta'yı baştan yazar: durum hemen çalışır.
        self.assertEqual(self.durum(kimlik)["durum"], "calisiyor")
        kod, out, err = self.cli("bekle", "--is", kimlik, "--en-cok", "60")
        self.assertEqual(kod, 0, err)
        self.assertIn("codex tamam", out)
        self.assertIn("<<<ISCI-CIKTI ", out)
        self.assertIn("durum: bitti", out)
        self.assertEqual(self.meta(kimlik)["durum"], "bitti")
        self.assertTrue((self.home / "isler" / kimlik / "sonuc.json").is_file())
        self.assertTrue((self.home / "isler" / kimlik / "kosucu.log").is_file())
        self.assertEqual(self.meta(kimlik)["kullanim"]["girdi_token"], 1000)

    def test_bekle_gives_up_after_the_limit_with_exit_3_and_iptal_stops_the_worker_tree(self):
        os.environ["FAKE_MOD"] = "cocuk"
        kimlik, _ = self.arka()
        self.bekle_kosul(lambda: self.meta(kimlik).get("isci_pid"), aciklama="işçi başlaması")
        durum = self.bekle_kosul(lambda: (lambda v: v if v.get("son_etkinlik") else None)(self.durum(kimlik)),
                                 aciklama="son etkinlik")
        self.assertEqual(durum["durum"], "calisiyor")
        self.assertIn("pytest -q", durum["son_etkinlik"])
        self.assertIsNotNone(durum["kalp_yasi_sn"])
        kod, out, _ = self.cli("bekle", "--is", kimlik, "--en-cok", "1")
        self.assertEqual(kod, 3)
        self.assertIn("hâlâ çalışıyor", out)
        isci_pid = self.meta(kimlik)["isci_pid"]
        kod, out, err = self.cli("iptal", "--is", kimlik)
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.meta(kimlik)["durum"], "iptal")
        kod, out, _ = self.cli("bekle", "--is", kimlik, "--en-cok", "5")
        self.assertEqual(kod, 1)
        self.assertIn("durum: iptal", out)
        if os.name != "nt":
            def grup_bitti():
                try:
                    os.killpg(isci_pid, 0)
                except ProcessLookupError:
                    return True
                return False
            self.bekle_kosul(grup_bitti, aciklama="işçi süreç grubunun durması")

    def test_stale_heartbeat_is_reported_as_dead_and_can_be_closed(self):
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="x\n")
        kimlik = self.tek_is()
        d = self.home / "isler" / kimlik
        meta = self.meta(kimlik)
        meta["durum"] = "calisiyor"
        (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        eski = time.time() - 3600
        os.utime(d / "kalp", (eski, eski))
        self.assertEqual(self.durum(kimlik)["durum"], "oldu")
        kod, out, _ = self.cli("bekle", "--is", kimlik, "--en-cok", "5")
        self.assertEqual(kod, 4)
        self.assertIn("oldu", out)
        _, out, _ = self.cli("liste")
        self.assertIn("oldu", out)
        kod, _, err = self.cli("iptal", "--is", kimlik)
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.meta(kimlik)["durum"], "iptal")

    def test_devam_arka_continues_the_session_and_a_running_job_refuses_devam(self):
        self.cli("calistir", "--arac", "claude", "--dizin", str(self.proj), stdin="x\n")
        kimlik = self.tek_is()
        os.environ["FAKE_MOD"] = "uyku"
        kod, out, err = self.cli("devam", "--is", kimlik, "--arka", stdin="duzelt\n")
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.meta(kimlik)["tur"], 2)
        kod, _, err = self.cli("devam", "--is", kimlik, stdin="bir daha\n")
        self.assertEqual(kod, 2)
        self.assertIn("çalışıyor", err)
        self.cli("iptal", "--is", kimlik)
        os.environ["FAKE_MOD"] = "yavas"
        kod, _, err = self.cli("devam", "--is", kimlik, "--arka", stdin="son\n")
        self.assertEqual(kod, 0, err)
        kod, out, err = self.cli("bekle", "--is", kimlik, "--en-cok", "60")
        self.assertEqual(kod, 0, err)
        self.assertIn("tur: 3", out)
        args = self.calls()[-1]["args"]
        self.assertEqual(args[args.index("--resume") + 1], "cl-oturum")

    def test_liste_shows_durum(self):
        os.environ["FAKE_MOD"] = "uyku"
        kimlik, _ = self.arka()
        _, out, _ = self.cli("liste")
        self.assertIn("calisiyor", out)
        self.cli("iptal", "--is", kimlik)
        _, out, _ = self.cli("liste")
        self.assertIn("iptal", out)

    def test_detached_runner_does_not_hold_the_callers_pipe(self):
        """Yöneticinin kabuk aracı çıktıyı borudan okur: arka plan koşucusu boruyu tutarsa çağrı yine bloklanır."""
        bin_ = self.root / "bin"
        bin_.mkdir()
        if os.name == "nt":
            (bin_ / "codex.cmd").write_text(f'@"{sys.executable}" "{FAKE}" codex %*\r\n', encoding="utf-8")
        else:
            sarmal = bin_ / "codex"
            sarmal.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" codex "$@"\n', encoding="utf-8")
            sarmal.chmod(0o755)
        ortam = dict(os.environ, FAKE_MOD="uyku", ISCI_YONET_HOME=str(self.home),
                     PATH=str(bin_) + os.pathsep + os.environ.get("PATH", ""))
        basla = time.monotonic()
        r = subprocess.run([sys.executable, str(PACK / "isci_yonet.py"), "--json", "calistir", "--arac", "codex",
                            "--dizin", str(self.proj), "--arka"], input="x\n", capture_output=True, text=True,
                           encoding="utf-8", env=ortam, timeout=60)
        self.assertLess(time.monotonic() - basla, 10, "the call blocked on the background worker")
        self.assertEqual(r.returncode, 0, r.stderr)
        veri = json.loads(r.stdout)
        self.assertEqual(veri["durum"], "calisiyor")
        kimlik = veri["kimlik"]
        self.assertEqual(self.durum(kimlik)["durum"], "calisiyor")
        self.bekle_kosul(lambda: self.meta(kimlik).get("isci_pid"), aciklama="işçi başlaması")
        kod, _, err = self.cli("iptal", "--is", kimlik)
        self.assertEqual(kod, 0, err)


class JsonTest(Base):
    def test_calistir_json_is_one_object_with_result_and_report(self):
        kod, out, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--json", stdin="x\n")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        self.assertEqual(veri["durum"], "bitti")
        self.assertEqual(veri["cikis_kodu"], 0)
        self.assertIn("codex tamam", veri["son_mesaj"])
        self.assertIn("veridir", veri["uyari"])
        kimlik = veri["kimlik"]
        for argv in (("goster", "--is", kimlik), ("durum", "--is", kimlik), ("bekle", "--is", kimlik)):
            with self.subTest(argv=argv):
                kod, out, err = self.cli(*argv, "--json")
                self.assertEqual(kod, 0, err)
                self.assertEqual(json.loads(out)["kimlik"], kimlik)
        kod, out, _ = self.cli("liste", "--json")
        self.assertEqual(json.loads(out)["isler"][0]["durum"], "bitti")
        kod, out, _ = self.cli("iptal", "--is", kimlik, "--json")
        self.assertEqual(json.loads(out)["durum"], "bitti")

    def test_global_flag_and_errors(self):
        kod, out, err = self.cli("--json", "goster", "--is", "yok-boyle-is")
        self.assertEqual(kod, 2)
        self.assertEqual(json.loads(out), {"hata": "'yok-boyle-is' kimlikli iş yok. `liste` ile bak."})
        self.assertEqual(err, "")
        kod, out, _ = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--json", stdin="  ")
        self.assertEqual(kod, 2)
        self.assertIn("brief boş", json.loads(out)["hata"])

    def test_danis_json_lists_each_job(self):
        kod, out, err = self.cli("danis", "--dizin", str(self.proj), "--araclar", "codex,agy", "--json", stdin="soru\n")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        self.assertEqual(veri["basarili"], 2)
        self.assertEqual({i["arac"] for i in veri["isler"]}, {"codex", "agy"})

    def test_kontrol_and_kullanim_json(self):
        kod, out, _ = self.cli("kontrol", "--json")
        self.assertEqual(kod, 0)
        veri = json.loads(out)
        self.assertEqual(set(veri["araclar"]), {"claude", "codex", "agy"})
        kod, out, _ = self.cli("kullanim", "--json")
        self.assertEqual(json.loads(out)["gruplar"], [])

    @unittest.skipUnless(HAS_GIT, "git yok")
    def test_al_and_temizle_json(self):
        self.git_proj()
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--worktree", stdin="x\n")
        kimlik = self.tek_is()
        kod, out, err = self.cli("al", "--is", kimlik, "--json")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        self.assertTrue(veri["uygulandi"])
        self.assertIn("isci.txt", veri["durum"])
        kod, out, err = self.cli("temizle", "--is", kimlik, "--dal-sil", "--json")
        self.assertEqual(kod, 0, err)
        self.assertTrue(json.loads(out)["dal_silindi"])


class UnitTest(unittest.TestCase):
    def test_windows_cmd_agy_gets_single_line_prompt(self):
        cmd, girdi = iy._komut("agy", ["C:/npm/agy.cmd"], "", "workspace-write", Path("."), None,
                               'satır 1\nsatır "2" & 100%', Path("x"), 60)
        self.assertIsNone(girdi)
        self.assertEqual(cmd[-1], "satır 1 satır '2' and 100 percent")

    def test_long_agy_prompt_is_cut_to_the_command_line_limit_with_a_note(self):
        uzun = "ş" * 200_000
        cmd, _ = iy._komut("agy", ["/usr/bin/agy"], "", "read-only", Path("."), None, uzun, Path("x"), 60)
        self.assertLessEqual(len(cmd[-1]), iy._istem_siniri(["/usr/bin/agy"]))
        self.assertIn("komut satırı sınırı", cmd[-1])
        cmd, _ = iy._komut("agy", ["C:/npm/agy.cmd"], "", "read-only", Path("."), None, uzun, Path("x"), 60)
        self.assertLessEqual(len(cmd[-1]), 6_000)

    def test_session_id_is_found_in_nested_events(self):
        self.assertEqual(iy._oturum_id({"result": {"conversation_id": "c1"}}), "c1")
        self.assertEqual(iy._oturum_id({"type": "thread.started", "thread_id": "t1"}), "t1")
        self.assertIsNone(iy._oturum_id({"type": "x"}))

    def test_skill_metadata_names_the_pack(self):
        metin = (PACK / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(metin.startswith("---\nname: isci-yonet\n"))
        for komut in ("calistir", "devam", "danis", "incele", "paralel", "al", "temizle", "--arka", "bekle",
                      "iptal", "durum", "kullanim"):
            self.assertIn(komut, metin)


if __name__ == "__main__":
    unittest.main()
