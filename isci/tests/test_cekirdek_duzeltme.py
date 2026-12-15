"""İşçi bağımsız inceleme düzeltmeleri: her test bir bulgunun regresyonudur (numaralar
inceleme raporundaki gibi). Ağ yok, gerçek CLI yok: tests/fixtures/sahte_cli.py üç CLI'ı taklit eder.
Yalnız `codex sandbox` testi, makinede çalışan bir codex varsa gerçek codex'i (model çağırmadan) kullanır."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

_YOL = Path(__file__).resolve().parent / "test_cekirdek_akis.py"
_spec = importlib.util.spec_from_file_location("isci_yonet_akis_temeli", _YOL)
_akis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_akis)
Base, AkisBase, iy, HAS_GIT, PACK = _akis.Base, _akis.AkisBase, _akis.iy, _akis.HAS_GIT, _akis.PACK
py, GECER, karar, bulgu = _akis.py, _akis.GECER, _akis.karar, _akis.bulgu
git = _akis._temel.git


def _git_cikti(dizin, *args):
    return subprocess.run(["git", "-C", str(dizin), *args], capture_output=True, text=True, check=True).stdout


def _surec_bitti(pid):
    """Süreç yok ya da zombi (ebeveyni çıkmış, henüz toplanmamış) mı?"""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[-1].split()[0] == "Z"
    except OSError:
        return False


def _codex_kum_calisir():
    yol = shutil.which("codex")
    if not yol or os.name == "nt":
        return False
    try:
        r = subprocess.run([yol, "sandbox", "-c", "sandbox_mode=workspace-write", "--", "true"],
                           capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


class DuzBase(AkisBase):
    def is_dizini(self, kimlik):
        return self.home / "isler" / kimlik

    def worktree(self, kimlik):
        return Path(self.meta(kimlik)["worktree_kok"])


# ---- 1: doğrulama kapısı süzülmüş ortamla (ve isteğe bağlı codex sandbox'ında) çalışır

class KapiOrtamiTest(DuzBase):
    def test_gate_runs_with_a_scrubbed_environment_and_says_so(self):
        gizliler = {"OPENAI_API_KEY": "sk-gizli", "GITHUB_TOKEN": "ghp_x", "AWS_SECRET_ACCESS_KEY": "a",
                    "BENIM_PAROLAM": "p", "OZEL_AYAR": "1", "SSH_AUTH_SOCK": "/tmp/x"}
        with patch.dict(os.environ, gizliler):
            denetim = py("import os,sys; bad=[k for k in ('OPENAI_API_KEY','GITHUB_TOKEN','AWS_SECRET_ACCESS_KEY',"
                         "'BENIM_PAROLAM','OZEL_AYAR','SSH_AUTH_SOCK','FAKE_LOG') if k in os.environ]; print(bad); "
                         "sys.exit(1 if bad or 'PATH' not in os.environ else 0)")
            kimlik, kod, out, err = self.wt_is("--dogrula", denetim)
            self.assertEqual(kod, 0, out + err)
            self.assertTrue(self.meta(kimlik)["dogrulama"]["gecti"])
            self.assertIn("yetkilerinle", err)  # kapının işçinin kodunu çalıştırdığı açıkça söylenir
            # Kullanıcının listelediği ad geçer; anahtar/token biçimli ad listelenemez.
            kod, _, err = self.cli("ayar", "--dogrula-ortam", "OZEL_AYAR")
            self.assertEqual(kod, 0, err)
            kod, out, err = self.cli("dogrula", "--is", kimlik, "--komut",
                                     py("import os,sys; sys.exit(0 if os.environ.get('OZEL_AYAR') == '1' else 1)"))
            self.assertEqual(kod, 0, out + err)
            kod, _, err = self.cli("ayar", "--dogrula-ortam", "GITHUB_TOKEN")
            self.assertEqual(kod, 2)
            self.assertIn("GITHUB_TOKEN", err)

    def test_gate_child_is_marked_as_worker_code(self):
        kimlik, kod, out, err = self.wt_is("--dogrula", py(
            "import os,sys; sys.exit(0 if os.environ.get('ISCI_YONET_ISCI') == '1' and "
            "int(os.environ.get('ISCI_YONET_DERINLIK') or 0) >= 1 else 1)"))
        self.assertEqual(kod, 0, out + err)

    @unittest.skipUnless(_codex_kum_calisir(), "codex sandbox bu makinede çalışmıyor")
    def test_gate_can_run_inside_codex_sandbox(self):
        kod, _, err = self.cli("ayar", "--dogrula-kum", "codex")
        self.assertEqual(kod, 0, err)
        kimlik, kod, out, err = self.wt_is("--dogrula", py(
            "import os,sys; sys.exit(0 if os.environ.get('CODEX_SANDBOX_NETWORK_DISABLED') == '1' else 1)"))
        self.assertEqual(kod, 0, out + err)
        kod, out, err = self.cli("dogrula", "--is", kimlik, "--komut", py("raise SystemExit(5)"))
        self.assertEqual(kod, 1)
        self.assertEqual(self.meta(kimlik)["dogrulama"]["cikis_kodu"], 5)
        kod, _, err = self.cli("ayar", "--dogrula-kum", "yok")
        self.assertEqual(kod, 0, err)

    def test_unknown_sandbox_is_refused(self):
        kod, _, err = self.cli("ayar", "--dogrula-kum", "bwrap")
        self.assertEqual(kod, 2)


# ---- 2: `al` ana klasörü yarım bırakmaz

class AlAtomikTest(DuzBase):
    def satirlar(self, n, degis=None):
        return "".join(f"{degis.get(i, i) if degis else i}\n" for i in range(1, n + 1))

    def hazirla(self):
        for ad in ("a.txt", "b.txt"):
            (self.proj / ad).write_text(self.satirlar(12), encoding="utf-8")
        git(self.proj, "add", ".")
        git(self.proj, "commit", "-qm", "on iki satir")
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        wt = self.worktree(kimlik)
        (wt / "a.txt").write_text(self.satirlar(12, {2: "2-isci"}), encoding="utf-8")
        (wt / "b.txt").write_text(self.satirlar(12, {2: "2-isci"}), encoding="utf-8")
        return kimlik

    def test_conflict_leaves_main_untouched_and_names_the_files(self):
        kimlik = self.hazirla()
        (self.proj / "b.txt").write_text(self.satirlar(12, {2: "2-kullanici"}), encoding="utf-8")
        git(self.proj, "commit", "-qam", "kullanici")
        kod, out, err = self.cli("al", "--is", kimlik, "--zorla")
        self.assertEqual(kod, 2, out)
        self.assertIn("b.txt", err)
        self.assertEqual(_git_cikti(self.proj, "status", "--porcelain"), "", "ana klasör değişmemeli")
        self.assertNotIn("<<<<<<<", (self.proj / "b.txt").read_text(encoding="utf-8"))
        self.assertNotIn("2-isci", (self.proj / "a.txt").read_text(encoding="utf-8"))
        self.assertFalse(self.meta(kimlik).get("alindi"))
        # Açık bayrakla çakışma işaretleri bilerek bırakılır ve durum açıkça yazılır.
        kod, out, err = self.cli("al", "--is", kimlik, "--zorla", "--uc-yollu", "--json")
        self.assertEqual(kod, 1, out + err)
        veri = json.loads(out)
        self.assertEqual(veri["cakisan"], ["b.txt"])
        self.assertIn("<<<<<<<", (self.proj / "b.txt").read_text(encoding="utf-8"))
        meta = self.meta(kimlik)
        self.assertFalse(meta.get("alindi"))
        self.assertEqual(meta["al_cakisma"]["dosyalar"], ["b.txt"])

    def test_clean_three_way_merge_is_applied(self):
        kimlik = self.hazirla()
        # Kullanıcı işçinin değiştirdiği satırın bağlamında başka bir satırı değiştirdi: düz yama tutmaz, 3 yollu temiz.
        (self.proj / "b.txt").write_text(self.satirlar(12, {4: "4-kullanici"}), encoding="utf-8")
        git(self.proj, "commit", "-qam", "kullanici")
        kod, out, err = self.cli("al", "--is", kimlik, "--zorla", "--json")
        self.assertEqual(kod, 0, out + err)
        veri = json.loads(out)
        self.assertTrue(veri["uygulandi"])
        self.assertTrue(veri["uc_yollu"])
        b = (self.proj / "b.txt").read_text(encoding="utf-8")
        self.assertIn("2-isci", b)
        self.assertIn("4-kullanici", b)
        self.assertNotIn("<<<<<<<", b)


# ---- 3: temizle --eski uygulanmamış işi silmez

class TemizleEskiTest(DuzBase):
    def test_work_done_after_al_is_kept(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        kod, out, err = self.cli("al", "--is", kimlik, "--zorla")
        self.assertEqual(kod, 0, out + err)
        kod, _, err = self.cli("devam", "--is", kimlik, stdin="bir satır daha\n")
        self.assertEqual(kod, 0, err)
        kod, out, err = self.cli("temizle", "--eski", "0", "--json")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        self.assertEqual(veri["kaldirilan"], [])
        self.assertEqual([x["kimlik"] for x in veri["atlanan"]], [kimlik])
        self.assertTrue(self.worktree(kimlik).is_dir())

    def test_applied_and_unchanged_worktree_is_removed(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.cli("al", "--is", kimlik, "--zorla")[0], 0)
        kod, out, err = self.cli("temizle", "--eski", "0", "--json")
        self.assertEqual([x["kimlik"] for x in json.loads(out)["kaldirilan"]], [kimlik], out)

    def test_git_failure_counts_as_dirty(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        asil = iy._git

        def bozuk(dizin, *args, **kw):
            if args and args[0] in ("status", "write-tree", "add", "diff", "ls-files"):
                return None
            return asil(dizin, *args, **kw)
        with patch.object(iy, "_git", bozuk):
            kod, out, err = self.cli("temizle", "--eski", "0", "--json")
        self.assertEqual(json.loads(out)["kaldirilan"], [], out)
        self.assertTrue(self.worktree(kimlik).is_dir())


# ---- 4: meta.json kayıp güncelleme

class MetaKilitTest(DuzBase):
    def test_two_writers_keep_each_others_fields(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        d, m1 = iy._is_meta(kimlik)
        _, m2 = iy._is_meta(kimlik)
        m2["alindi"] = "simdi"
        m2.setdefault("incelemeler", []).append({"kayit": "b"})
        iy._meta_yaz(d, m2)
        m1["dogrulama"] = {"gecti": True, "tur": 1}
        m1.setdefault("incelemeler", []).append({"kayit": "a"})
        iy._meta_yaz(d, m1)
        disk = self.meta(kimlik)
        self.assertEqual(disk["alindi"], "simdi")
        self.assertEqual(disk["dogrulama"], {"gecti": True, "tur": 1})
        self.assertEqual(sorted(k["kayit"] for k in disk["incelemeler"]), ["a", "b"])
        self.assertEqual(m1["alindi"], "simdi", "yazan da diskteki son hâli görür")

    @unittest.skipIf(os.name == "nt", "POSIX")
    def test_long_dogrula_does_not_erase_a_concurrent_al(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        ortam = {**os.environ, "ISCI_YONET_HOME": str(self.home)}
        p = subprocess.Popen([sys.executable, str(PACK / "isci_yonet.py"), "dogrula", "--is", kimlik, "--komut",
                              py("import time; time.sleep(2.5)")], env=ortam, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
        try:
            time.sleep(0.8)
            kod, out, err = self.cli("al", "--is", kimlik, "--zorla")
            self.assertEqual(kod, 0, out + err)
            self.assertTrue(self.meta(kimlik).get("alindi"))
        finally:
            p.communicate(timeout=30)
        self.assertTrue(self.meta(kimlik).get("alindi"), "dogrula al'ın kaydını silmemeli")
        self.assertTrue(self.meta(kimlik)["dogrulama"]["gecti"])


# ---- 5: al --kapi inceleme kararına bakar

class KapiKarariTest(DuzBase):
    def incelenmis_is(self, veri):
        kimlik, kod, _, err = self.wt_is("--dogrula", GECER)
        self.assertEqual(kod, 0, err)
        self.inceleme(veri)
        kod, out, err = self.cli("incele", "--is", kimlik, "--araclar", "claude")
        return kimlik

    def test_engel_verdict_blocks_al_kapi(self):
        kimlik = self.incelenmis_is(karar("engel", bulgu("isci.txt", 1, "kritik", "veri kaybı")))
        kod, out, err = self.cli("al", "--is", kimlik, "--kapi")
        self.assertEqual(kod, 2, out)
        self.assertIn("engel", err)
        self.assertFalse(self.meta(kimlik).get("alindi"))
        kod, out, err = self.cli("al", "--is", kimlik, "--kapi", "--zorla")
        self.assertEqual(kod, 0, out + err)

    def test_important_finding_blocks_al_kapi(self):
        kimlik = self.incelenmis_is(karar("degisiklik_gerekli", bulgu("isci.txt", 1, "onemli", "sınır durumu")))
        kod, out, err = self.cli("al", "--is", kimlik, "--kapi")
        self.assertEqual(kod, 2, out)

    def test_approval_with_minor_findings_passes(self):
        kimlik = self.incelenmis_is(karar("onay", bulgu("isci.txt", 1, "kucuk", "ad")))
        kod, out, err = self.cli("al", "--is", kimlik, "--kapi")
        self.assertEqual(kod, 0, out + err)

    def test_review_of_an_older_diff_does_not_count(self):
        kimlik = self.incelenmis_is(karar("onay"))
        (self.worktree(kimlik) / "isci.txt").write_text("elle degisti\n", encoding="utf-8")
        kod, out, err = self.cli("al", "--is", kimlik, "--kapi")
        self.assertEqual(kod, 2, out)


# ---- 6: sembolik bağlar izlenmez

class SembolikBagTest(DuzBase):
    def setUp(self):
        super().setUp()
        if os.name == "nt":
            self.skipTest("sembolik bağ POSIX")
        self.disari = self.root / "disarida.txt"
        self.disari.write_text("GIZLI_ANAHTAR_ICERIGI=abc123\n", encoding="utf-8")

    def test_symlinked_new_file_is_not_read_into_the_review(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        os.symlink(self.disari, self.worktree(kimlik) / "notlar.txt")
        metin = iy._fark_metni(self.meta(kimlik)["dizin"], "HEAD", kes=False)
        self.assertNotIn("GIZLI_ANAHTAR_ICERIGI", metin)
        self.assertIn("sembolik bağ", metin)
        self.cli("incele", "--is", kimlik, "--araclar", "claude")
        for c in self.calls():
            self.assertNotIn("GIZLI_ANAHTAR_ICERIGI", c["istem"])
        for brief in (self.home / "isler").glob("*/tur-*-brief.md"):
            self.assertNotIn("GIZLI_ANAHTAR_ICERIGI", brief.read_text(encoding="utf-8"))

    def test_worktreeinclude_does_not_write_through_a_symlink(self):
        (self.proj / ".gitignore").write_text(".env\n", encoding="utf-8")
        (self.proj / ".worktreeinclude").write_text(".env\n", encoding="utf-8")
        (self.proj / "conf").mkdir()
        (self.proj / "conf" / ".env").write_text("A=1\n", encoding="utf-8")
        hedef = self.root / "hedef"
        dis = self.root / "dis"
        dis.mkdir()
        hedef.mkdir()
        os.symlink(dis, hedef / "conf")
        iy.worktreeinclude_kopyala(self.proj, hedef)
        self.assertFalse((dis / ".env").exists(), "kopya bağın gösterdiği dış klasöre yazılmamalı")


# ---- 7: arka plandaki torun süreç

@unittest.skipIf(os.name == "nt", "POSIX süreç grupları")
class TorunSurecTest(DuzBase):
    def test_lingering_grandchild_does_not_block_or_turn_success_into_timeout(self):
        pid_dosyasi = self.root / "torun.pid"
        with patch.dict(os.environ, {"FAKE_MOD": "torun", "FAKE_TORUN_PID": str(pid_dosyasi)}), \
                patch.object(iy, "ZAMAN_PAYI", 0):
            basla = time.monotonic()
            kimlik, kod, out, err = self.wt_is("--zaman-asimi", "2")
            sure = time.monotonic() - basla
        self.assertLess(sure, 6.5, "torun boruyu açık tutsa da tur beklememeli")
        self.assertEqual(kod, 0, out + err)
        meta = self.meta(kimlik)
        self.assertEqual(meta["durum"], "bitti")
        self.assertEqual(meta["son_cikis_kodu"], 0)
        torun = int(pid_dosyasi.read_text())
        self.bekle_kosul(lambda: _surec_bitti(torun), sure=5, aciklama="torunun durdurulması")

    def test_surec_oldur_kills_the_group_after_the_leader_exited(self):
        p = subprocess.Popen(["sh", "-c", "sleep 30 >/dev/null & echo $!; exit 0"], stdout=subprocess.PIPE,
                             text=True, start_new_session=True)
        torun = int(p.stdout.readline())
        p.wait()
        p.stdout.close()
        try:
            iy.surec_oldur(p)
            self.bekle_kosul(lambda: _surec_bitti(torun), sure=5, aciklama="grubun durması")
        finally:
            with contextlib.suppress(OSError):
                os.kill(torun, signal.SIGKILL)


# ---- 8: Türkçe etiket

class EtiketTest(Base):
    def test_turkish_label_is_slugified_and_the_job_is_reachable(self):
        kod, out, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--etiket", "düzelt-şık",
                                 "--json", stdin="x\n")
        self.assertEqual(kod, 0, out + err)
        kimlik = json.loads(out)["kimlik"]
        self.assertTrue(kimlik.endswith("-duzelt-sik"), kimlik)
        self.assertEqual(self.cli("durum", "--is", kimlik)[0], 0)

    def test_label_rules(self):
        self.assertTrue(iy._yeni_kimlik("İĞÜÖÇıiş").endswith("-IGUOCiis"))
        self.assertTrue(re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{4}", iy._yeni_kimlik("日本")))
        with self.assertRaises(iy.Hata):
            iy._yeni_kimlik("a b")
        with self.assertRaises(iy.Hata):
            iy._is_meta("20260101-000000-abcd-düzelt")


# ---- 9: eski iptal bayrağı

class IptalBayragiTest(DuzBase):
    def test_stale_cancel_flag_does_not_kill_a_later_gate(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        bayrak = self.is_dizini(kimlik) / "iptal"
        bayrak.write_text("x", encoding="utf-8")
        eski = time.time() - 600
        os.utime(bayrak, (eski, eski))
        kod, out, err = self.cli("dogrula", "--is", kimlik, "--komut", py("import time; time.sleep(1.6); print('ok')"))
        self.assertEqual(kod, 0, out + err)
        self.assertIn("GECTI", out)

    def test_flag_of_a_cancelled_turn_is_cleared(self):
        with patch.dict(os.environ, {"FAKE_MOD": "uyku"}):
            kod, out, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--arka", "--json",
                                     stdin="x\n")
        self.assertEqual(kod, 0, err)
        kimlik = json.loads(out)["kimlik"]
        self.assertEqual(self.cli("iptal", "--is", kimlik)[0], 0)
        self.assertEqual(self.meta(kimlik)["durum"], "iptal")
        self.bekle_kosul(lambda: not (self.is_dizini(kimlik) / "iptal").exists(), sure=10,
                         aciklama="iptal bayrağının kaldırılması")
        kod, out, err = self.cli("dogrula", "--is", kimlik, "--komut", py("import time; time.sleep(1.6)"))
        self.assertEqual(kod, 0, out + err)


# ---- 10: rastgele sınırlayıcılar

class SinirlayiciTest(DuzBase):
    def test_review_diff_markers_are_random_and_announced(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        self.cli("incele", "--is", kimlik, "--araclar", "claude")
        self.cli("incele", "--is", kimlik, "--araclar", "claude")
        istemler = [c["istem"] for c in self.calls() if c.get("sema")]
        self.assertEqual(len(istemler), 2)
        isaretler = []
        for istem in istemler:
            self.assertNotIn("<<<FARK>>>", istem)
            m = re.search(r"<<<FARK-([0-9a-f]{16})>>>", istem)
            self.assertTrue(m, istem[:500])
            self.assertIn(f"<<<FARK-SON-{m.group(1)}>>>", istem)
            self.assertGreaterEqual(istem.count(m.group(1)), 4, "işaret inceleyiciye ayrıca söylenir")
            isaretler.append(m.group(1))
        self.assertNotEqual(isaretler[0], isaretler[1])

    def test_worker_output_frame_is_random(self):
        _, out1, _ = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="x\n")
        _, out2, _ = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="y\n")
        m1 = re.search(r"<<<ISCI-CIKTI (\S+) ([0-9a-f]{8,})>>>", out1)
        m2 = re.search(r"<<<ISCI-CIKTI (\S+) ([0-9a-f]{8,})>>>", out2)
        self.assertTrue(m1 and m2, out1)
        self.assertIn(f"<<<ISCI-CIKTI-SON {m1.group(1)} {m1.group(2)}>>>", out1)
        self.assertNotEqual(m1.group(2), m2.group(2))


# ---- 12: Windows .cmd sarmalayıcıları

class CmdKacisTest(Base):
    METAS = set('()[]%!^"`<>&|;, *?')

    @staticmethod
    def caret_coz(metin):
        """cmd.exe'nin bir ayrıştırma geçişi: ^x -> x; kaçışsız özel karakterleri de döndürür."""
        cikti, kacissiz, i = [], [], 0
        while i < len(metin):
            c = metin[i]
            if c == "^" and i + 1 < len(metin):
                cikti.append(metin[i + 1])
                i += 2
                continue
            if c in "&|<>":
                kacissiz.append(c)
            cikti.append(c)
            i += 1
        return "".join(cikti), kacissiz

    def test_cmd_line_escapes_metacharacters_twice(self):
        argv = [r"C:\npm\codex.cmd", "exec", "-C", r"C:\is\R&D", "-m", "gpt&calc", "--x", "50% ^ <a>|b!",
                'tırnak"içi', "son\\"]
        satir = iy._cmd_satiri(argv)
        self.assertRegex(satir, r'^"?[A-Za-z]:\\.*cmd\.exe"? /d /s /c "')
        ic = satir.split(" /c ", 1)[1]
        self.assertTrue(ic.startswith('"') and ic.endswith('"'))
        ic = ic[1:-1]
        bir, kacissiz1 = self.caret_coz(ic)       # cmd /c geçişi
        self.assertEqual(kacissiz1, [], bir)
        iki, kacissiz2 = self.caret_coz(bir)      # .cmd içindeki %* geçişi
        self.assertEqual(kacissiz2, [], iki)
        self.assertIn('"C:\\is\\R&D"', iki)
        self.assertIn('"gpt&calc"', iki)
        self.assertIn('"tırnak\\"içi"', iki)
        self.assertIn('"son\\\\"', iki)

    def test_cmd_line_rejects_newlines(self):
        with self.assertRaises(iy.Hata):
            iy._cmd_satiri([r"C:\npm\codex.cmd", "a\nb"])

    def test_model_names_are_validated(self):
        kod, _, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--model", "gpt&calc",
                               stdin="x\n")
        self.assertEqual(kod, 2)
        self.assertIn("model", err)
        self.assertEqual(self.calls(), [])
        kod, _, err = self.cli("ayar", "--arac", "codex", "--model", "a b")
        self.assertEqual(kod, 2)
        self.assertEqual(self.cli("ayar", "--arac", "codex", "--model", "gpt-6.3-astra")[0], 0)


# ---- 14: işçinin içinden yazan komutlar ve MCP

class IsciIcindenTest(DuzBase):
    def test_writing_commands_refuse_inside_a_worker(self):
        kimlik, kod, _, err = self.wt_is()
        self.assertEqual(kod, 0, err)
        komutlar = [["dogrula", "--is", kimlik, "--komut", GECER], ["al", "--is", kimlik, "--zorla"],
                    ["temizle", "--is", kimlik], ["temizle", "--eski", "0"], ["kabul", "--is", kimlik],
                    ["reddet", "--is", kimlik, "--neden", "x"], ["iptal", "--is", kimlik],
                    ["devam", "--is", kimlik], ["uygula-incele", "--dizin", str(self.proj), "--arac", "codex"],
                    ["ayar", "--dogrula", "true", "--dizin", str(self.proj)]]
        for ortam in ({"ISCI_YONET_DERINLIK": "1"}, {"ISCI_YONET_ISCI": "1"}):
            with patch.dict(os.environ, ortam):
                for argv in komutlar:
                    with self.subTest(ortam=ortam, argv=argv[0]):
                        kod, out, err = self.cli(*argv, stdin="x\n")
                        self.assertEqual(kod, 2, out + err)
                        self.assertIn("işçi", err)
        self.assertTrue(self.worktree(kimlik).is_dir())
        self.assertFalse(self.meta(kimlik).get("alindi"))

    def test_workers_do_not_see_mcp_servers(self):
        self.codex_home.mkdir(parents=True, exist_ok=True)
        (self.codex_home / "config.toml").write_text(
            'model = "x"\n[mcp_servers.isci]\ncommand = "python3"\n[mcp_servers."baska sunucu"]\ncommand = "y"\n',
            encoding="utf-8")
        for arac in ("claude", "codex"):
            self.assertEqual(self.cli("calistir", "--arac", arac, "--dizin", str(self.proj), stdin="x\n")[0], 0)
        kod, _, err = self.cli("calistir", "--arac", "agy", "--dizin", str(self.proj), "--izin", "mcp(isci/isci_baslat)",
                               "--izin", "python3", stdin="x\n")
        self.assertEqual(kod, 0, err)
        cagri = {c["arac"]: c for c in self.calls()}
        self.assertIn("--strict-mcp-config", cagri["claude"]["args"])
        cx = cagri["codex"]["args"]
        self.assertIn("mcp_servers.isci.enabled=false", cx)
        self.assertIn('mcp_servers."baska sunucu".enabled=false', cx)
        ayar = json.loads(cagri["agy"]["args"][cagri["agy"]["args"].index("--settings") + 1])
        self.assertFalse([i for i in ayar["permissions"]["allow"] if i.startswith("mcp(")], ayar)
        self.assertIn("command(python3)", ayar["permissions"]["allow"])
        for c in self.calls():
            self.assertEqual(c["isci_isareti"], "1")


# ---- 16: ölü koşucunun iptali Beyin görevini bırakır

class OluIptalGorevTest(Base):
    def test_dead_runner_cancel_releases_the_task(self):
        self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), stdin="x\n")
        kimlik = self.tek_is()
        d = self.home / "isler" / kimlik
        meta = self.meta(kimlik)
        meta.update({"durum": "calisiyor", "son_cikis_kodu": None, "bitis": None,
                     "beyin": {"gorev": {"id": "g-1", "kasa": str(self.root), "sahip": "isci-yonet:codex"}}})
        (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        eski = time.time() - 3600
        os.utime(d / "kalp", (eski, eski))
        cagrilar = []
        with patch.object(iy, "gorev_birak", lambda kasa, gorev, neden: (cagrilar.append(gorev["id"]) or (True, "bırakıldı"))):
            kod, _, err = self.cli("iptal", "--is", kimlik)
        self.assertEqual(kod, 0, err)
        self.assertEqual(cagrilar, ["g-1"])
        self.assertEqual(self.meta(kimlik)["beyin"]["gorev"]["sonuc"], "bırakıldı")


# ---- 17: uyku sonrası sahte "oldu"

class KalpEskiTest(Base):
    def test_stale_heartbeat_with_a_live_runner_is_uncertain_not_dead(self):
        with patch.dict(os.environ, {"FAKE_MOD": "uyku"}):
            kod, out, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--arka", "--json",
                                     stdin="x\n")
        self.assertEqual(kod, 0, err)
        kimlik = json.loads(out)["kimlik"]
        d = self.home / "isler" / kimlik
        self.bekle_kosul(lambda: self.meta(kimlik).get("isci_pid"), aciklama="işçinin başlaması")
        eski = time.time() - 3600
        # Koşucunun nöbetçisi ilk kalbi işçi başlarken atar; eskitmeden hemen sonra araya bir atış
        # girerse (kalp_yasi küçük) yeniden eskit: atışlar KALP_ARALIK (5 sn) arayla gelir.
        for _ in range(5):
            os.utime(d / "kalp", (eski, eski))
            kod, out, err = self.cli("durum", "--is", kimlik, "--json")
            veri = json.loads(out)
            if (veri.get("kalp_yasi_sn") or 0) > iy.KALP_ESKI:
                break
        self.assertNotEqual(veri["durum"], "oldu", veri)
        self.assertTrue(veri.get("belirsiz"), veri)
        os.utime(d / "kalp", (eski, eski))
        kod, out, _ = self.cli("bekle", "--is", kimlik, "--en-cok", "1")
        self.assertEqual(kod, 3, out)
        self.assertNotIn("iptal --is", out)


# ---- 18: koşucu komut dosyası ham brief tutmaz

class KomutDosyasiTest(Base):
    SIR = "sk-ABCDEFGHIJKLMNOPQRSTUVWXYZ123456"

    def test_runner_command_file_is_redacted_and_raw_copy_is_removed(self):
        with patch.dict(os.environ, {"FAKE_MOD": "yavas"}):
            kod, out, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), "--arka", "--json",
                                     stdin=f"anahtar {self.SIR} kullan\n")
        self.assertEqual(kod, 0, err)
        kimlik = json.loads(out)["kimlik"]
        d = self.home / "isler" / kimlik
        for f in d.glob("*komut*.json"):
            self.assertNotIn(self.SIR, f.read_text(encoding="utf-8"))
        self.bekle_kosul(lambda: self.calls(), aciklama="işçinin başlaması")
        self.assertIn(self.SIR, self.calls()[0]["istem"], "işçiye ham brief gider")
        for f in d.iterdir():
            if f.is_file():
                self.assertNotIn(self.SIR, f.read_text(encoding="utf-8", errors="replace"), f.name)
        self.assertEqual(self.cli("bekle", "--is", kimlik, "--en-cok", "20")[0], 0)


if __name__ == "__main__":
    unittest.main()
