"""İşçi <-> Beyin: kabul/reddet makbuzları, işçi brief'ine proje kuralları, --gorev ile
görev sahiplenme. Gerçek bir test kasası (install_v3.py) ve sahte işçi CLI'ı kullanır; ağ yok."""
import importlib.util
import io
import json
import os
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

# Beyin kurulum yardımcıları AvenoxBeyin deposunun tests/ klasöründedir; bağımsız depoda bu testler atlanır.
_BEYIN_TESTLERI = Path(__file__).resolve().parents[2] / "tests"
if (_BEYIN_TESTLERI / "v3_package_helpers.py").is_file():
    sys.path.insert(0, str(_BEYIN_TESTLERI))
try:
    from v3_package_helpers import clean_environ, install, isolated_env
except ImportError:
    raise unittest.SkipTest("Beyin deposu yok (v3_package_helpers): Beyin entegrasyon testleri atlandı") from None

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "src/isci"
FAKE = ROOT / "tests/fixtures/sahte_cli.py"


def load_module():
    spec = importlib.util.spec_from_file_location("isci_yonet_beyin_extras", PACK / "isci_yonet.py")
    module = importlib.util.module_from_spec(spec)
    eski = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = eski
    return module


iy = load_module()
PROJE_KLASORU = "🏰 300-Projects"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="isci-yonet-beyin-", ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.vault = self.root / "Kasa"
        self.vault.mkdir()
        self.state = self.root / "state"
        env = isolated_env(self.root / "home")
        kurulum = install(self.vault, self.state, env)
        self.assertEqual(kurulum.returncode, 0, kurulum.stderr.decode("utf-8"))
        self.proj = self.root / "kod" / "Uygulama"  # kasanın dışında, Kapı ile bağlanabilir proje
        self.proj.mkdir(parents=True)
        self.home = self.root / "isci-home"
        self.log = self.root / "calls.jsonl"
        ortam = {k: env[k] for k in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA") if k in env}
        self.environ = clean_environ(**ortam, FAKE_LOG=str(self.log), FAKE_MOD="", CLAUDECODE="1",
                                     PYTHONDONTWRITEBYTECODE="1")
        self.environ.start()
        self.addCleanup(self.environ.stop)
        for ad in [k for k in os.environ if k.startswith("ISCI_YONET_")] + ["CODEX_THREAD_ID", "BEYIN_VAULT",
                                                                             "CLAUDE_CODE_ENTRYPOINT",
                                                                             "ANTIGRAVITY_CONVERSATION_ID"]:
            os.environ.pop(ad, None)
        for p in (patch.object(iy, "KOK", self.home), patch.object(iy, "ISLER", self.home / "isler"),
                  patch.object(iy, "WORKTREE", self.home / "worktree"),
                  patch.object(iy, "AYAR", self.home / "ayar.json"),
                  patch.object(iy, "_bul", lambda arac: [sys.executable, str(FAKE), arac])):
            p.start()
            self.addCleanup(p.stop)

    def cli(self, *argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            kod = iy.main(list(argv))
        return kod, out.getvalue(), err.getvalue()

    def beyin(self, *args, payload=None):
        r = subprocess.run([sys.executable, str(self.vault / "beyin.py"), "--json", *args], cwd=self.vault,
                           input=json.dumps(payload) if payload is not None else None, capture_output=True,
                           text=True, encoding="utf-8", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return json.loads(r.stdout)

    def rows(self, sql, *params):
        db_yolu = self.state / "memory.sqlite3"
        if not db_yolu.is_file():
            return []
        with closing(sqlite3.connect(db_yolu.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            try:
                return db.execute(sql, params).fetchall()
            except sqlite3.OperationalError:  # henüz makbuz tablosu yok
                return []

    def receipt(self, event_id):
        row = self.rows("SELECT payload FROM receipts WHERE id=?", event_id)
        return json.loads(row[0][0]) if row else None

    def receipt_count(self):
        return len(self.rows("SELECT id FROM receipts"))

    def calistir(self, *ek, stdin="isci.txt dosyasına yaz\n"):
        kod, out, err = self.cli("calistir", "--arac", "codex", "--dizin", str(self.proj), *ek, stdin=stdin)
        kimlik = sorted(d.name for d in (self.home / "isler").iterdir())[-1] if (self.home / "isler").is_dir() else None
        return kod, out, err, kimlik

    def meta(self, kimlik):
        return json.loads((self.home / "isler" / kimlik / "meta.json").read_text(encoding="utf-8"))

    def istemler(self):
        if not self.log.exists():
            return []
        return [json.loads(s)["istem"] for s in self.log.read_text(encoding="utf-8").splitlines() if s.strip()]

    def kapi_bagla(self, klasor):
        kod = ("import sys; sys.path.insert(0, sys.argv[1]); import beyin_v3_kapi as k; "
               "print(k.link(sys.argv[2], sys.argv[3], sys.argv[4], confirm=lambda t: 'yes')['status'])")
        r = subprocess.run([sys.executable, "-c", kod, str(self.vault / ".claude/scripts"), str(self.vault),
                            str(self.state), str(klasor)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("linked", r.stdout)

    def kurallar_yaz(self, proje_metni, genel_metni):
        klasor = self.vault / PROJE_KLASORU / "Uygulama"
        klasor.mkdir(parents=True, exist_ok=True)
        (klasor / "Kurallar.md").write_text(proje_metni, encoding="utf-8")
        (self.vault / "🔮 850-Companion" / "Kurallar.md").write_text(genel_metni, encoding="utf-8")
        self.beyin("sync")


class KabulReddetTest(Base):
    @unittest.skipUnless(shutil.which("git"), "git yok")
    def test_kabul_writes_one_idempotent_receipt_from_manager_facts(self):
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        subprocess.run(["git", "-C", str(self.proj), "init", "-q"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.proj), "config", "core.autocrlf", "false"], check=True)
        kod, out, err, kimlik = self.calistir("--kuralsiz")
        self.assertEqual(kod, 0, err)
        once = self.receipt_count()
        kod, out, err = self.cli("kabul", "--is", kimlik, "--kanit", "python3 -m pytest: 3 geçti",
                                 "--not", "README güncellenmedi")
        self.assertEqual(kod, 0, out + err)
        olay = f"isci-yonet:{kimlik}:kabul"
        makbuz = self.receipt(olay)
        self.assertIsNotNone(makbuz)
        self.assertEqual(makbuz["harness"], "claude")  # CLAUDECODE=1: yönetici Claude Code
        ozet = makbuz["summary"]
        for parca in (kimlik, "codex", "python3 -m pytest: 3 geçti", "README güncellenmedi", "isci.txt"):
            self.assertIn(parca, ozet)
        self.assertNotIn("codex tamam", ozet)  # işçinin kendi raporu makbuza girmez
        # İkinci kez: aynı makbuz, yeni kayıt yok.
        kod, out, err = self.cli("kabul", "--is", kimlik, "--kanit", "başka bir şey")
        self.assertEqual(kod, 0, out + err)
        self.assertIn("zaten", out)
        self.assertEqual(self.receipt_count(), once + 1)
        self.assertEqual(self.receipt(olay)["summary"], ozet)
        beyin = self.meta(kimlik)["beyin"]
        self.assertTrue(beyin["kabul"]["zaman"])
        self.assertEqual(beyin["kabul"]["makbuz"]["durum"], "yazildi")
        # Kabul edilen iş reddedilemez; karar bekleyenlerden de düştü.
        kod, out, err = self.cli("reddet", "--is", kimlik, "--neden", "vazgeçtim")
        self.assertEqual(kod, 2)
        self.assertIn("kabul edildi", err)
        kod, out, err = self.cli("liste", "--bekleyen")
        self.assertIn("karar bekleyen iş yok", out)

    def test_reddet_records_reason_and_bekleyen_lists_until_decided(self):
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        _, _, _, kimlik = self.calistir("--kuralsiz")
        kod, out, err = self.cli("liste", "--bekleyen")
        self.assertIn(kimlik, out)
        kod, out, err = self.cli("reddet", "--is", kimlik, "--neden", "testler düştü", "--yonetici", "codex")
        self.assertEqual(kod, 0, out + err)
        makbuz = self.receipt(f"isci-yonet:{kimlik}:reddet")
        self.assertEqual(makbuz["harness"], "codex")
        self.assertIn("testler düştü", makbuz["summary"])
        self.assertTrue(self.meta(kimlik)["beyin"]["reddet"]["zaman"])
        kod, out, err = self.cli("liste", "--bekleyen")
        self.assertNotIn(kimlik, out)
        kod, out, err = self.cli("goster", "--is", kimlik)
        self.assertIn("beyin_reddet:", out)

    def test_without_vault_or_manager_it_records_locally_and_exits_nonzero(self):
        _, _, _, kimlik = self.calistir()
        kod, out, err = self.cli("kabul", "--is", kimlik, "--kanit", "elle denendi")
        self.assertEqual(kod, 3, out + err)
        self.assertIn("Beyin kasası bulunamadı", out)
        kabul = self.meta(kimlik)["beyin"]["kabul"]
        self.assertTrue(kabul["zaman"])
        self.assertEqual(kabul["makbuz"]["durum"], "kasa-yok")
        # Kasa var ama yönetici anlaşılamıyor: yine yerel kayıt, açık mesaj, makbuz yok.
        os.environ.pop("CLAUDECODE")
        kod, out, err = self.cli("kabul", "--is", kimlik, "--kasa", str(self.vault))
        self.assertEqual(kod, 3, out + err)
        self.assertIn("--yonetici", out)
        self.assertIsNone(self.receipt(f"isci-yonet:{kimlik}:kabul"))
        # Kasa ayarla kaydedilir; komut yinelenince makbuz yazılır.
        self.assertEqual(self.cli("ayar", "--kasa", str(self.vault))[0], 0)
        kod, out, err = self.cli("kabul", "--is", kimlik, "--yonetici", "agy")
        self.assertEqual(kod, 0, out + err)
        self.assertEqual(self.receipt(f"isci-yonet:{kimlik}:kabul")["harness"], "antigravity")

    def test_worker_process_cannot_record(self):
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        _, _, _, kimlik = self.calistir("--kuralsiz")
        with patch.dict(os.environ, {"ISCI_YONET_DERINLIK": "1"}):
            kod, out, err = self.cli("kabul", "--is", kimlik)
        self.assertEqual(kod, 2)
        self.assertIn("işçi", err)


class KurallarTest(Base):
    def kural_tanisi(self, kimlik):
        """Kurallar istemde yoksa nedenini göster (Windows CI'da yerel olarak yeniden üretilemeyen durumlar)."""
        try:
            return json.dumps(self.meta(kimlik).get("beyin"), ensure_ascii=False)[:3000]
        except Exception as e:  # tanı, asıl hatayı gizlemesin
            return f"meta okunamadı: {e}"

    PROJE = "# Uygulama kuralları\n\n- Testleri pytest ile çalıştır. **neden:** ekip böyle istiyor\n"
    GENEL = ("# Kullanıcının düzeltmeleri\n\n- Yanıtları Türkçe yaz.\n"
             "- [kapsam: Baska] Başka projenin gizli kuralı.\n"
             "- [kapsam: Uygulama] Uygulamada tarih biçimi ISO olsun.\n")

    def test_kapi_linked_project_gets_project_and_scoped_global_rules(self):
        self.kurallar_yaz(self.PROJE, self.GENEL)
        self.kapi_bagla(self.proj)
        once = sorted(p.name for p in self.proj.iterdir())
        kod, out, err, kimlik = self.calistir("--kasa", str(self.vault))
        self.assertEqual(kod, 0, err)
        istem = self.istemler()[-1]
        self.assertTrue(istem.startswith("[İşçi Yönet görevi"))  # işçi işareti yine ilk satırda
        self.assertIn("--- PROJE KURALLARI (Beyin) ---", istem, self.kural_tanisi(kimlik))
        self.assertIn("Testleri pytest ile çalıştır", istem)
        self.assertIn("Yanıtları Türkçe yaz", istem)
        self.assertIn("tarih biçimi ISO", istem)
        self.assertNotIn("Başka projenin", istem)
        self.assertLess(istem.index("PROJE KURALLARI"), istem.index("isci.txt dosyasına yaz"))
        bilgi = self.meta(kimlik)["beyin"]["kurallar"]
        self.assertEqual((bilgi["proje"], bilgi["proje_kaynagi"]), ("Uygulama", "kapi"))
        self.assertEqual(bilgi["kaynaklar"][0], f"{PROJE_KLASORU}/Uygulama/Kurallar.md")
        # Proje klasörüne yalnız sahte işçinin kendi dosyası yazıldı.
        self.assertEqual(sorted(p.name for p in self.proj.iterdir()), sorted(set(once) | {"isci.txt"}))

    def test_private_rules_are_withheld_and_switches_turn_rules_off(self):
        self.kurallar_yaz("---\nvisibility: private\n---\n" + self.PROJE, self.GENEL)
        self.kapi_bagla(self.proj)
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        _, _, _, kimlik = self.calistir()
        istem = self.istemler()[-1]
        self.assertNotIn("pytest", istem)
        self.assertIn("Yanıtları Türkçe yaz", istem, self.kural_tanisi(kimlik))
        self.assertEqual(self.meta(kimlik)["beyin"]["kurallar"]["gizlenen"], [f"{PROJE_KLASORU}/Uygulama/Kurallar.md"])
        self.calistir("--kuralsiz")
        self.assertNotIn("PROJE KURALLARI", self.istemler()[-1])
        self.assertEqual(self.cli("ayar", "--kurallar", "kapali")[0], 0)
        self.calistir()
        self.assertNotIn("PROJE KURALLARI", self.istemler()[-1])
        self.calistir("--ham")
        self.assertEqual(self.istemler()[-1], "isci.txt dosyasına yaz\n")

    def test_unlinked_folder_gets_only_unscoped_global_rules_and_size_is_capped(self):
        uzun = "".join(f"- Kural {i}: {'uzun açıklama ' * 20}\n" for i in range(60))
        self.kurallar_yaz(self.PROJE, "# Düzeltmeler\n\n" + uzun + "- [kapsam: Uygulama] Kapsamlı kural.\n")
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        baska = self.root / "baska"
        baska.mkdir()
        self.cli("calistir", "--arac", "codex", "--dizin", str(baska), stdin="görev\n")
        istem = self.istemler()[-1]
        self.assertIn("--- PROJE KURALLARI", istem, self.kural_tanisi(sorted((self.home / "isler").iterdir())[-1].name))
        bolum = istem[istem.index("--- PROJE KURALLARI"):istem.index("--- PROJE KURALLARI SON ---")]
        self.assertLessEqual(len(bolum), iy.KURAL_SINIRI)
        self.assertIn("kısaltıldı", bolum)
        self.assertNotIn("Kapsamlı kural", istem)
        self.assertNotIn("pytest", istem)


class GorevTest(Base):
    def gorev_olustur(self, durum="inbox"):
        self.beyin("task-create", "--file", "-", payload={
            "source": "tasks/uygulama-api.md", "text": "API uç noktasını yaz",
            "metadata": {"id": "uygulama-api", "title": "API", "status": durum, "owner": "ayse"}})

    def gorev(self):
        return self.beyin("history", "uygulama-api")[-1]["record"]

    def test_gorev_is_claimed_then_closed_on_kabul(self):
        self.gorev_olustur()
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        kod, out, err, kimlik = self.calistir("--gorev", "uygulama-api", "--kuralsiz")
        self.assertEqual(kod, 0, err)
        kayit = self.gorev()
        self.assertEqual((kayit["owner"], kayit["status"]), ("isci-yonet:codex", "active"))
        # İkinci iş aynı görevi alamaz; işçi hiç çağrılmaz.
        cagri = len(self.istemler())
        kod, out, err, _ = self.calistir("--gorev", "uygulama-api", "--kuralsiz")
        self.assertEqual(kod, 2)
        self.assertIn("zaten bir işçide", err)
        self.assertEqual(len(self.istemler()), cagri)
        kod, out, err = self.cli("kabul", "--is", kimlik, "--kanit", "curl /api: 200")
        self.assertEqual(kod, 0, out + err)
        kayit = self.gorev()
        self.assertEqual((kayit["owner"], kayit["status"]), ("ayse", "done"))
        makbuz = self.meta(kimlik)["beyin"]["kabul"]["makbuz"]["kaynak"]
        self.assertIn(makbuz, kayit["evidence_refs"])
        self.assertIn("Görev: uygulama-api", self.receipt(f"isci-yonet:{kimlik}:kabul")["summary"])

    def test_gorev_is_released_on_failure_and_on_reddet(self):
        self.gorev_olustur("waiting")
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        os.environ["FAKE_MOD"] = "hata"
        kod, out, err, kimlik = self.calistir("--gorev", "uygulama-api", "--kuralsiz")
        self.assertEqual(kod, 1)
        kayit = self.gorev()
        self.assertEqual((kayit["owner"], kayit["status"]), ("ayse", "waiting"))
        self.assertIn(kimlik, kayit["next_action"])
        os.environ["FAKE_MOD"] = ""
        _, _, _, kimlik = self.calistir("--gorev", "uygulama-api", "--kuralsiz")
        self.assertEqual(self.gorev()["status"], "active")
        kod, out, err = self.cli("reddet", "--is", kimlik, "--neden", "yanlış uç nokta")
        self.assertEqual(kod, 0, out + err)
        kayit = self.gorev()
        self.assertEqual((kayit["owner"], kayit["status"]), ("ayse", "waiting"))
        self.assertIn("yanlış uç nokta", kayit["next_action"])

    def test_background_job_claims_task_and_runner_releases_it_on_failure(self):
        # --arka: görev ön planda (ana süreçte) alınır, işçinin başarısızlığını ayrık koşucu görür ve bırakır.
        self.gorev_olustur("waiting")
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        os.environ["FAKE_MOD"] = "hata"
        kod, out, err, kimlik = self.calistir("--gorev", "uygulama-api", "--kuralsiz", "--arka")
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.meta(kimlik)["beyin"]["gorev"]["id"], "uygulama-api")
        kod, out, err = self.cli("bekle", "--is", kimlik, "--en-cok", "60")
        self.assertEqual(kod, 1, out + err)
        kayit = self.gorev()
        self.assertEqual((kayit["owner"], kayit["status"]), ("ayse", "waiting"))
        self.assertIn(kimlik, kayit["next_action"])

    def test_stale_revision_aborts_before_the_worker_starts(self):
        self.gorev_olustur()
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        eski = self.gorev()
        self.beyin("task-update", "--file", "-", payload={"id": "uygulama-api", "expected_revision": 1,
                                                          "changes": {"priority": "high"}})
        with patch.object(iy, "_gorev_oku", lambda kasa, gorev_id: eski):
            kod, out, err, kimlik = self.calistir("--gorev", "uygulama-api", "--kuralsiz")
        self.assertEqual(kod, 2)
        self.assertIn("sahiplenilemedi", err)
        self.assertEqual(self.istemler(), [])
        self.assertIsNone(kimlik)
        self.assertEqual(self.gorev()["owner"], "ayse")

    def test_missing_vault_or_task_is_a_clear_error(self):
        kod, out, err, _ = self.calistir("--gorev", "uygulama-api")
        self.assertEqual(kod, 2)
        self.assertIn("kasası bulunamadı", err)
        os.environ["ISCI_YONET_KASA"] = str(self.vault)
        kod, out, err, _ = self.calistir("--gorev", "olmayan-gorev")
        self.assertEqual(kod, 2)
        self.assertIn("olmayan-gorev", err)
        self.assertEqual(self.istemler(), [])


if __name__ == "__main__":
    unittest.main()
