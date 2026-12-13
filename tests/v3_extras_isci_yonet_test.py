"""extras/isci-yonet: cross-agent delegation pack. No network, no real claude/codex/agy:
a Python stand-in (tests/fixtures/isci_yonet_fake_cli.py) plays all three CLIs."""
import importlib.util
import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "extras/isci-yonet"
FAKE = ROOT / "tests/fixtures/isci_yonet_fake_cli.py"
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
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.proj = self.root / "proj"
        self.proj.mkdir()
        self.log = self.root / "calls.jsonl"
        self.env = patch.dict(os.environ, {"FAKE_LOG": str(self.log), "FAKE_MOD": "", "CLAUDECODE": "1"})
        self.env.start()
        for ad in ("ISCI_YONET_DERINLIK", "ISCI_YONET_ZINCIR", "ISCI_YONET_MAX_DERINLIK", "ISCI_YONET_ARAC",
                   "ISCI_YONET_UST_IS"):
            os.environ.pop(ad, None)
        self.patches = [patch.object(iy, "KOK", self.home), patch.object(iy, "ISLER", self.home / "isler"),
                        patch.object(iy, "WORKTREE", self.home / "worktree"),
                        patch.object(iy, "AYAR", self.home / "ayar.json"),
                        patch.object(iy, "_bul", lambda arac: [sys.executable, str(FAKE), arac])]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.env.stop()
        if HAS_GIT and (self.proj / ".git").exists():
            subprocess.run(["git", "-C", str(self.proj), "worktree", "prune"], capture_output=True)
        self.tmp.cleanup()

    def git_proj(self):
        git(self.proj, "init", "-q")
        (self.proj / "a.txt").write_text("a\n", encoding="utf-8")
        git(self.proj, "add", ".")
        git(self.proj, "commit", "-qm", "ilk")

    def cli(self, *argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            kod = iy.main(list(argv))
        return kod, out.getvalue(), err.getvalue()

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
        os.environ.update({"ISCI_YONET_DERINLIK": "1", "ISCI_YONET_ZINCIR": "codex"})
        self.cli("ayar", "--max-derinlik", "3")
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
        for komut in ("calistir", "devam", "danis", "incele", "paralel", "al", "temizle"):
            self.assertIn(komut, metin)


if __name__ == "__main__":
    unittest.main()
