"""Hazır ajan kütüphanesi (ajanlar.py), yerel biçimlere aktarma (aktar.py) ve MCP ajan araçları.
Ağ yok, gerçek claude/codex/agy yok: tests/fixtures/sahte_cli.py üçünü de oynar."""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
SAHTE = KOK / "tests" / "fixtures" / "sahte_cli.py"


def yukle():
    spec = importlib.util.spec_from_file_location("isci_yonet_test", PAKET / "isci_yonet.py")
    m = importlib.util.module_from_spec(spec)
    eski = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(m)
    finally:
        sys.dont_write_bytecode = eski
    return m


iy = yukle()

PROFIL = """---
ad: {ad}
baslik: {baslik}
aciklama: "Deneme ajanı. Testler için kullan."
temel_rol: {rol}
kip: {kip}
isci: [{isci}]
worktree: false
cikti: serbest
izin: [pytest, npm test]
zaman_asimi: 600
etiketler: [deneme]
claude_araclar: [Read, Grep, Glob, Edit, Write, Bash]
renk: green
---
## Görev
Deneme ajanının yöntem metni, en az yirmi karakter: YONTEM-ISARETI.
"""


class Taban(unittest.TestCase):
    def setUp(self):
        # Windows: biten koşucu günlüğü bir an kilitli kalabilir; temizlik testi düşürmesin.
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.kok = Path(self.tmp.name)
        self.ev = self.kok / "ev"
        self.ev.mkdir()
        self.proje = self.kok / "proje"
        self.proje.mkdir()
        self.log = self.kok / "cagri.jsonl"
        self.env = patch.dict(os.environ, {"FAKE_LOG": str(self.log), "FAKE_MOD": "", "HOME": str(self.ev),
                                           "CODEX_HOME": str(self.ev / ".codex"), "USERPROFILE": str(self.ev)})
        self.env.start()
        for ad in ("ISCI_YONET_DERINLIK", "ISCI_YONET_ZINCIR", "ISCI_YONET_ISCI", "ISCI_YONET_ARAC",
                   "CLAUDE_CONFIG_DIR"):
            os.environ.pop(ad, None)
        self.home = self.kok / "isci-home"
        self.yamalar = [patch.object(iy, "KOK", self.home), patch.object(iy, "ISLER", self.home / "isler"),
                        patch.object(iy, "WORKTREE", self.home / "worktree"),
                        patch.object(iy, "AYAR", self.home / "ayar.json"),
                        patch.object(iy, "_bul", lambda arac: [sys.executable, str(SAHTE), arac])]
        for y in self.yamalar:
            y.start()

    def tearDown(self):
        for y in self.yamalar:
            y.stop()
        self.env.stop()
        self.tmp.cleanup()

    def cli(self, *argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            kod = iy.main(list(argv))
        return kod, out.getvalue(), err.getvalue()

    def cagrilar(self):
        if not self.log.exists():
            return []
        return [json.loads(s) for s in self.log.read_text(encoding="utf-8").splitlines() if s.strip()]

    def profil_yaz(self, klasor, ad="deneme", rol="uygulayici", kip="workspace-write", isci="codex, claude",
                   baslik="Deneme"):
        klasor.mkdir(parents=True, exist_ok=True)
        (klasor / f"{ad}.md").write_text(PROFIL.format(ad=ad, rol=rol, kip=kip, isci=isci, baslik=baslik),
                                         encoding="utf-8")


class HazirAjanlar(Taban):
    BEKLENEN = {"planlayici", "uygulayici", "kod-inceleyici", "guvenlik-denetcisi", "test-yazari", "hata-ayiklayici",
                "yeniden-duzenleyici", "dokumantasyon-yazari", "arastirmaci", "arayuz-gelistirici",
                "performans-analisti", "surum-hazirlayici"}

    def test_hepsi_gecerli_ve_tam(self):
        kod, out, err = self.cli("ajan", "denetle", "--json")
        self.assertEqual(kod, 0, out + err)
        kod, out, _ = self.cli("ajan", "liste", "--json")
        ajanlar = {x["ad"]: x for x in json.loads(out)["ajanlar"]}
        self.assertTrue(self.BEKLENEN <= set(ajanlar), self.BEKLENEN - set(ajanlar))
        for ad, x in ajanlar.items():
            self.assertEqual(x["hatalar"], [], ad)
            self.assertEqual(x["katman"], "hazir")
            if x["temel_rol"] in ("inceleyici", "arastirmaci", "planlayici"):
                self.assertEqual(x["kip"], "read-only", ad)

    def test_govdeler_yontem_bolumlerini_icerir(self):
        aj = iy._ajan_modulu()
        for ad, p in aj.yukle().items():
            for baslik in ("## Görev", "## Yöntem", "## Kontrol listesi", "## Yapma", "## Çıktı"):
                self.assertIn(baslik, p["govde"], f"{ad}: {baslik}")

    def test_goster(self):
        kod, out, _ = self.cli("ajan", "goster", "guvenlik-denetcisi")
        self.assertEqual(kod, 0)
        self.assertIn("## Yöntem", out)
        kod, out, err = self.cli("ajan", "goster", "guvenlik")
        self.assertEqual(kod, 2)
        self.assertIn("guvenlik-denetcisi", err)  # yakın ad önerisi


class Ayristirma(Taban):
    def test_hatali_profiller_raporlanir_ve_atlanir(self):
        aj = iy._ajan_modulu()
        k = self.home / "ajanlar"
        k.mkdir(parents=True)
        (k / "bos.md").write_text("ön bilgi yok", encoding="utf-8")
        (k / "kotu-rol.md").write_text(PROFIL.format(ad="kotu-rol", rol="patron", kip="read-only", isci="codex",
                                                     baslik="K"), encoding="utf-8")
        (k / "okur-yazar.md").write_text(PROFIL.format(ad="okur-yazar", rol="inceleyici", kip="workspace-write",
                                                       isci="codex", baslik="K"), encoding="utf-8")
        (k / "ad-farkli.md").write_text(PROFIL.format(ad="baska", rol="uygulayici", kip="read-only", isci="codex",
                                                      baslik="K"), encoding="utf-8")
        (k / "kotu-izin.md").write_text(PROFIL.format(ad="kotu-izin", rol="uygulayici", kip="read-only",
                                                      isci="codex", baslik="K").replace("[pytest, npm test]",
                                                                                         "[rm -rf / ; ls]"),
                                        encoding="utf-8")
        ajanlar = aj.yukle(hatalilar=True)
        for ad in ("bos", "kotu-rol", "okur-yazar", "ad-farkli", "kotu-izin"):
            self.assertTrue(ajanlar[ad]["hatalar"], ad)
        with redirect_stderr(io.StringIO()):
            self.assertNotIn("kotu-rol", aj.yukle())
        kod, out, _ = self.cli("ajan", "denetle", "--json")
        self.assertEqual(kod, 1)
        self.assertGreaterEqual(len(json.loads(out)["hatalar"]), 5)

    def test_deger_turleri(self):
        aj = iy._ajan_modulu()
        veri, govde = aj.ayristir('---\na: [x, "y z"]\nb: true\nc: 12\nd: "a: b"\ne: duz metin\n---\ngövde\n')
        self.assertEqual(veri, {"a": ["x", "y z"], "b": True, "c": 12, "d": "a: b", "e": "duz metin"})
        self.assertEqual(govde, "gövde\n")

    def test_katmanlar_kullanici_ve_proje_ezer(self):
        aj = iy._ajan_modulu()
        self.profil_yaz(self.home / "ajanlar", ad="planlayici", rol="planlayici", kip="read-only",
                        baslik="Kullanıcı Planlayıcı")
        self.profil_yaz(self.proje / ".isci" / "ajanlar", ad="planlayici", rol="planlayici", kip="read-only",
                        baslik="Proje Planlayıcı")
        self.assertEqual(aj.yukle()["planlayici"]["baslik"], "Kullanıcı Planlayıcı")
        p = aj.yukle(str(self.proje))["planlayici"]
        self.assertEqual((p["baslik"], p["katman"], p["ezdigi"]), ("Proje Planlayıcı", "proje", "kullanici"))

    def test_yeni_sablon_gecerli(self):
        kod, out, err = self.cli("ajan", "yeni", "benim-ajan", "--rol", "inceleyici")
        self.assertEqual(kod, 0, err)
        self.assertTrue((self.home / "ajanlar" / "benim-ajan.md").is_file())
        kod, out, err = self.cli("ajan", "denetle")
        self.assertEqual(kod, 0, out + err)
        kod, _, err = self.cli("ajan", "yeni", "kopya", "--kopya", "kod-inceleyici", "--dizin", str(self.proje),
                               "--proje")
        self.assertEqual(kod, 0, err)
        self.assertIn("ad: kopya", (self.proje / ".isci/ajanlar/kopya.md").read_text(encoding="utf-8"))
        self.assertEqual(self.cli("ajan", "yeni", "kopya", "--proje", "--dizin", str(self.proje))[0], 2)


class Calistirma(Taban):
    def test_okuyan_ajan_semali_salt_okur_calisir(self):
        kod, out, err = self.cli("ajan", "calistir", "kod-inceleyici", "--dizin", str(self.proje),
                                 "--istek", "şu farkı incele", "--json")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        c = [x for x in self.cagrilar() if x.get("arac") == "claude"][-1]
        self.assertIn("plan", c["args"])  # read-only kip
        self.assertTrue(c.get("sema"))
        self.assertIn("=== AJAN: Kod İnceleyici", c["istem"])
        self.assertIn("şu farkı incele", c["istem"])
        meta = json.loads((self.home / "isler" / veri["kimlik"] / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["ajan"], "kod-inceleyici")
        self.assertEqual(meta["rol"], "inceleyici")
        self.assertIn("kod-inceleyici", veri["kimlik"])

    def test_atama_ve_isci_secenegi(self):
        self.assertEqual(self.cli("ajan", "ata", "kod-inceleyici", "--isci", "agy", "--model", "pro")[0], 0)
        self.cli("ajan", "calistir", "kod-inceleyici", "--dizin", str(self.proje), "--istek", "bak")
        self.assertEqual(self.cagrilar()[-1]["arac"], "agy")
        self.assertIn("pro", self.cagrilar()[-1]["args"])
        self.cli("ajan", "calistir", "kod-inceleyici", "--dizin", str(self.proje), "--istek", "bak", "--isci", "codex")
        self.assertEqual(self.cagrilar()[-1]["arac"], "codex")
        self.assertEqual(self.cli("ajan", "ata", "kod-inceleyici", "--sil")[0], 0)
        kod, out, _ = self.cli("ajan", "liste", "--json")
        x = [a for a in json.loads(out)["ajanlar"] if a["ad"] == "kod-inceleyici"][0]
        self.assertIsNone(x["atanan_isci"])

    def test_izinler_isci_bicimine_cevrilir(self):
        aj = iy._ajan_modulu()
        p = {"izin": ["pytest", "npm test"]}
        self.assertEqual(aj.izinler(p, "claude"), ["Bash(pytest:*)", "Bash(npm test:*)"])
        self.assertEqual(aj.izinler(p, "agy"), ["pytest", "npm test"])
        self.assertEqual(aj.izinler(p, "codex"), [])

    def test_zincirdeki_isci_atlanir_ve_yedek_eklenir(self):
        self.profil_yaz(self.home / "ajanlar", isci="codex, claude")
        os.environ["ISCI_YONET_ZINCIR"] = "codex"
        os.environ["ISCI_YONET_MAX_DERINLIK"] = "3"
        os.environ["ISCI_YONET_DERINLIK"] = "1"
        try:
            aj = iy._ajan_modulu()
            argv, isci, neden, gecici = aj.calistir_argv(aj.bul("deneme"), iy.parser().parse_args(
                ["ajan", "calistir", "deneme", "--dizin", str(self.proje), "--istek", "x"]))
            os.unlink(gecici)
        finally:
            for k in ("ISCI_YONET_ZINCIR", "ISCI_YONET_MAX_DERINLIK", "ISCI_YONET_DERINLIK"):
                os.environ.pop(k)
        self.assertEqual(isci, "claude")
        self.assertIn("zincirde", neden)
        self.assertNotIn("--yedek", argv)
        self.assertIn("Bash(pytest:*)", argv)

    def test_bos_istek_reddedilir_gecici_dosya_kalmaz(self):
        kod, _, err = self.cli("ajan", "calistir", "uygulayici", "--dizin", str(self.proje), "--istek", "  ")
        self.assertEqual(kod, 2)
        self.assertEqual(list(self.home.glob("ajan-*.md")), [])

    @unittest.skipUnless(shutil.which("git"), "git yok")
    def test_yazan_ajan_worktree_de_calisir(self):
        g = ["git", "-C", str(self.proje), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*g, "init", "-q"], check=True)
        subprocess.run([*g, "config", "core.autocrlf", "false"], check=True)
        (self.proje / "a.txt").write_text("a\n", encoding="utf-8")
        subprocess.run([*g, "add", "."], check=True)
        subprocess.run([*g, "commit", "-qm", "ilk"], check=True)
        kod, out, err = self.cli("ajan", "calistir", "uygulayici", "--dizin", str(self.proje), "--istek", "yap",
                                 "--json")
        self.assertEqual(kod, 0, err)
        veri = json.loads(out)
        self.assertFalse((self.proje / "isci.txt").exists())  # ana klasör temiz
        meta = json.loads((self.home / "isler" / veri["kimlik"] / "meta.json").read_text(encoding="utf-8"))
        self.assertTrue(meta.get("worktree"))
        self.assertEqual(self.cagrilar()[-1]["arac"], "codex")
        subprocess.run(["git", "-C", str(self.proje), "worktree", "prune"], capture_output=True)


class Aktarma(Taban):
    def test_kuru_calistirma_hic_yazmaz(self):
        kod, out, _ = self.cli("ajan", "aktar", "--json")
        self.assertEqual(kod, 0)
        self.assertTrue(json.loads(out)["kuru"])
        self.assertFalse((self.ev / ".claude").exists())

    def test_uc_istemciye_yazar_ve_bicimler_gecerli(self):
        kod, out, err = self.cli("ajan", "aktar", "--yaz", "--json")
        self.assertEqual(kod, 0, err)
        dosyalar = json.loads(out)["dosyalar"]
        self.assertTrue(all(d["durum"] == "yazildi" for d in dosyalar))
        aj = iy._ajan_modulu()
        # Claude: kod-inceleyici claude'da çalışır -> yerel, salt okur
        m = (self.ev / ".claude/agents/isci-kod-inceleyici.md").read_text(encoding="utf-8")
        on, _ = aj.ayristir(m)
        self.assertEqual(on["name"], "isci-kod-inceleyici")
        self.assertEqual(on["permissionMode"], "plan")
        self.assertNotIn("Edit", on["tools"])
        # Claude: uygulayici codex'te çalışır -> vekil, araç listesi yok (MCP araçları devralınır)
        m = (self.ev / ".claude/agents/isci-uygulayici.md").read_text(encoding="utf-8")
        on, govde = aj.ayristir(m)
        self.assertNotIn("tools", on)
        self.assertIn("isci_ajan_calistir", govde)
        self.assertIn("codex", on["description"])
        # Codex: TOML ayrıştırılır, zorunlu alanlar var
        for f in (self.ev / ".codex/agents").glob("*.toml"):
            d = tomllib.loads(f.read_text(encoding="utf-8"))
            self.assertTrue(d["name"].startswith("isci_") and d["description"] and d["developer_instructions"], f)
        d = tomllib.loads((self.ev / ".codex/agents/isci_uygulayici.toml").read_text(encoding="utf-8"))
        self.assertIn("## Yöntem", d["developer_instructions"])  # codex'te yerel
        # agy: tools hep açık
        m = (self.ev / ".gemini/config/agents/isci-arayuz-gelistirici.md").read_text(encoding="utf-8")
        on, govde = aj.ayristir(m)
        self.assertIn("edit_file", on["tools"])
        self.assertIn("# System Prompt", govde)
        m = (self.ev / ".gemini/config/agents/isci-arastirmaci.md").read_text(encoding="utf-8")
        self.assertNotIn("edit_file", aj.ayristir(m)[0]["tools"])

    def test_elle_degistirilen_dosyaya_dokunulmaz_kaldir_yalniz_bizimkini_siler(self):
        self.assertEqual(self.cli("ajan", "aktar", "--istemci", "claude", "--yaz")[0], 0)
        k = self.ev / ".claude/agents"
        (k / "isci-planlayici.md").write_text("elle", encoding="utf-8")
        (k / "benim.md").write_text("kendi ajanım", encoding="utf-8")
        kod, out, _ = self.cli("ajan", "aktar", "--istemci", "claude", "--yaz", "--json")
        self.assertEqual(kod, 1)
        durum = {Path(d["yol"]).name: d["durum"] for d in json.loads(out)["dosyalar"]}
        self.assertTrue(durum["isci-planlayici.md"].startswith("atlandi"))
        self.assertEqual(durum["isci-uygulayici.md"], "ayni")
        self.assertEqual(self.cli("ajan", "aktar", "--istemci", "claude", "--kaldir")[0], 0)
        self.assertEqual(sorted(p.name for p in k.iterdir()), ["benim.md", "isci-planlayici.md"])

    def test_bicim_zorlanabilir_ve_proje_kapsami(self):
        kod, _, err = self.cli("ajan", "aktar", "--istemci", "codex", "--bicim", "vekil", "--kapsam", "proje",
                               "--dizin", str(self.proje), "--ad", "kod-inceleyici", "--yaz")
        self.assertEqual(kod, 0, err)
        d = tomllib.loads((self.proje / ".codex/agents/isci_kod_inceleyici.toml").read_text(encoding="utf-8"))
        self.assertIn("isci_ajan_calistir", d["developer_instructions"])
        self.assertEqual(self.cli("ajan", "aktar", "--kapsam", "proje")[0], 2)  # --dizin gerekli

    def test_onek_klasor_disina_cikamaz(self):
        for onek in ("../", "a/b", "X"):
            self.assertEqual(self.cli("ajan", "aktar", "--onek", onek, "--yaz")[0], 2, onek)
        self.assertFalse((self.ev / ".claude").exists())

    def test_isci_icinden_yazmaz(self):
        os.environ["ISCI_YONET_ISCI"] = "1"
        try:
            kod, _, err = self.cli("ajan", "aktar", "--yaz")
        finally:
            os.environ.pop("ISCI_YONET_ISCI")
        self.assertEqual(kod, 2)
        self.assertFalse((self.ev / ".claude").exists())


class McpAraclari(unittest.TestCase):
    def test_ajan_araclari_tanimli_ve_isci_icinde_yasak(self):
        spec = importlib.util.spec_from_file_location("isci_mcp_test", PAKET / "isci_mcp.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        adlar = [t["name"] for t in m.arac_listesi()]
        self.assertIn("isci_ajan_liste", adlar)
        self.assertIn("isci_ajan_calistir", adlar)
        self.assertIn("isci_ajan_calistir", m.ISCI_ICINDE_YASAK)
        sema = m.ARAC_TANIMLARI["isci_ajan_calistir"]["inputSchema"]
        self.assertEqual(sorted(sema["required"]), ["ajan", "dizin", "istek"])


if __name__ == "__main__":
    unittest.main()
