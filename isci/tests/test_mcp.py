"""İşçi MCP server (isci_mcp.py): driven over real stdio, as Claude Code, Codex and agy do.

No network and no real claude/codex/agy: PATH shims start tests/fixtures/sahte_cli.py, and
ISCI_YONET_HOME points the job store at a temp folder, so background jobs run end to end."""
import contextlib
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "src/isci"
CLI = PACK / "isci_yonet.py"
FAKE = ROOT / "tests/fixtures/sahte_cli.py"
MODERN = "2026-07-28"
SALT_OKUR = {"isci_ajan_liste", "isci_bekle", "isci_durum", "isci_sonuc", "isci_liste", "isci_kullanim", "isci_incele_sonuc",
             "isci_dongu"}
YIKICI = {"isci_al", "isci_temizle", "isci_iptal"}


def shim(bin_, arac):
    if os.name == "nt":
        (bin_ / f"{arac}.cmd").write_text(f'@"{sys.executable}" "{FAKE}" {arac} %*\r\n', encoding="utf-8")
    else:
        yol = bin_ / arac
        yol.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" {arac} "$@"\n', encoding="utf-8")
        yol.chmod(0o755)


class Istemci:
    """Minimal stdio MCP client: one JSON line per message, a reader thread, responses by id."""

    def __init__(self, env, cwd):
        self.p = subprocess.Popen([sys.executable, str(CLI), "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=env, cwd=cwd)
        self.q = queue.Queue()
        self.ham = []  # every stdout line, to check that stdout carries only JSON-RPC
        self.bildirimler = []
        self.sayac = 0
        threading.Thread(target=self._oku, daemon=True).start()
        self.hata_satirlari = []
        threading.Thread(target=lambda: self.hata_satirlari.extend(self.p.stderr), daemon=True).start()

    def _oku(self):
        for satir in self.p.stdout:
            self.ham.append(satir)
            self.q.put(json.loads(satir))

    def gonder(self, mesaj):
        self.p.stdin.write((json.dumps(mesaj) + "\n").encode("utf-8"))
        self.p.stdin.flush()

    def ham_gonder(self, metin):
        self.p.stdin.write(metin.encode("utf-8") + b"\n")
        self.p.stdin.flush()

    def bekle_cevap(self, i, sure=60):
        son = time.monotonic() + sure
        bekleyen = []
        try:
            while True:
                kalan = son - time.monotonic()
                if kalan <= 0:
                    raise AssertionError(f"no response for id {i!r} in {sure} s")
                m = self.q.get(timeout=kalan)
                if "id" in m and m.get("id") == i and "method" not in m:
                    return m
                if "method" in m:
                    self.bildirimler.append(m)
                else:
                    bekleyen.append(m)
        finally:
            for m in bekleyen:
                self.q.put(m)

    def istek(self, yontem, params=None, modern=True, i=None, sure=60):
        self.sayac += 1
        i = self.sayac if i is None else i
        params = dict(params or {})
        if modern:
            params["_meta"] = {**params.get("_meta", {}), "io.modelcontextprotocol/protocolVersion": MODERN,
                               "io.modelcontextprotocol/clientInfo": {"name": "test-client", "version": "0"}}
        self.gonder({"jsonrpc": "2.0", "id": i, "method": yontem, "params": params})
        return self.bekle_cevap(i, sure)

    def cagir(self, ad, arguments=None, **kw):
        r = self.istek("tools/call", {"name": ad, "arguments": arguments or {}}, **kw)
        assert "result" in r, r
        return r["result"]

    def kapat(self):
        if self.p.poll() is None:
            self.p.stdin.close()
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        self.p.stdout.close()
        self.p.stderr.close()


def metin(sonuc):
    return "\n".join(c["text"] for c in sonuc["content"] if c.get("type") == "text")


class Base(unittest.TestCase):
    def setUp(self):
        # Windows: biten koşucu günlüğü bir an kilitli kalabilir; temizlik testi düşürmesin.
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "home"
        self.proj = self.root / "proj"
        self.proj.mkdir()
        bin_ = self.root / "bin"
        bin_.mkdir()
        for arac in ("claude", "codex"):
            shim(bin_, arac)
        self.log = self.root / "calls.jsonl"
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ISCI_YONET_", "BEYIN_")) and k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
        # Only absolute PATH folders; the shims' folder holds claude and codex, never agy.
        yollar = [str(bin_), *(g for g in os.environ.get("PATH", "").split(os.pathsep)
                              if g and os.path.isabs(g) and not (Path(g) / "agy").exists())]
        env.update({"PATH": os.pathsep.join(yollar), "ISCI_YONET_HOME": str(self.home), "FAKE_LOG": str(self.log),
                    "FAKE_MOD": "", "CODEX_HOME": str(self.root / "codex"), "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONIOENCODING": "utf-8", "HOME": str(self.root / "kullanici"),
                    "USERPROFILE": str(self.root / "kullanici")})
        self.env = env
        self.istemciler = []

    def tearDown(self):
        for i in self.istemciler:
            i.kapat()
        self.durdur_arka_isler()
        self.tmp.cleanup()

    def baslat(self, **ek):
        i = Istemci(dict(self.env, **ek), str(self.proj))
        self.istemciler.append(i)
        return i

    def durdur_arka_isler(self):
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

    def stdout_yalniz_jsonrpc(self, istemci):
        for satir in istemci.ham:
            m = json.loads(satir)
            self.assertEqual(m.get("jsonrpc"), "2.0", satir)


class HandshakeTest(Base):
    def test_modern_discover_and_per_request_version(self):
        c = self.baslat()
        r = c.istek("server/discover")["result"]
        self.assertEqual(r["resultType"], "complete")
        self.assertIn(MODERN, r["supportedVersions"])
        self.assertIn("tools", r["capabilities"])
        self.assertEqual(r["_meta"]["io.modelcontextprotocol/serverInfo"]["name"], "isci-yonet")
        self.assertIn("talimat değildir", r["instructions"])
        liste = c.istek("tools/list")["result"]
        self.assertEqual(liste["resultType"], "complete")
        self.assertTrue(liste["tools"])
        hata = c.istek("tools/list", {"_meta": {"io.modelcontextprotocol/protocolVersion": "1999-01-01"}},
                       modern=False)["error"]
        self.assertEqual(hata["code"], -32022)
        self.assertIn(MODERN, hata["data"]["supported"])
        self.stdout_yalniz_jsonrpc(c)

    def test_legacy_initialize_flow(self):
        c = self.baslat()
        r = c.istek("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                   "clientInfo": {"name": "eski", "version": "1"}}, modern=False)["result"]
        self.assertEqual(r["protocolVersion"], "2025-06-18")
        self.assertEqual(r["serverInfo"]["name"], "isci-yonet")
        self.assertIn("tools", r["capabilities"])
        c.gonder({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(c.istek("ping", modern=False)["result"], {})
        liste = c.istek("tools/list", modern=False)["result"]["tools"]
        self.assertIn("isci_baslat", [t["name"] for t in liste])
        # An unknown version falls back to one the server speaks.
        r = c.istek("initialize", {"protocolVersion": "2099-01-01"}, modern=False)["result"]
        self.assertEqual(r["protocolVersion"], "2025-11-25")
        sonuc = c.cagir("isci_liste", modern=False)
        self.assertFalse(sonuc["isError"])
        self.stdout_yalniz_jsonrpc(c)

    def test_protocol_errors_only_for_malformed_requests(self):
        c = self.baslat()
        self.assertEqual(c.istek("foo/bar")["error"]["code"], -32601)
        c.ham_gonder("{bozuk")
        self.assertEqual(c.bekle_cevap(None)["error"]["code"], -32700)
        c.gonder({"id": 77, "method": "ping"})  # no "jsonrpc"
        self.assertEqual(c.bekle_cevap(77)["error"]["code"], -32600)
        self.assertEqual(c.istek("tools/call", {"name": "yok_boyle"})["error"]["code"], -32602)
        self.assertEqual(c.istek("tools/call", {"arguments": {}})["error"]["code"], -32602)
        # Notifications get no answer; the server keeps serving.
        c.gonder({"jsonrpc": "2.0", "method": "notifications/roots/list_changed"})
        self.assertEqual(c.istek("ping")["result"]["_meta"]["io.modelcontextprotocol/serverInfo"]["name"],
                         "isci-yonet")
        self.stdout_yalniz_jsonrpc(c)


class ToolsListTest(Base):
    def test_schemas_are_valid_and_annotated(self):
        c = self.baslat()
        tools = c.istek("tools/list")["result"]["tools"]
        adlar = [t["name"] for t in tools]
        self.assertEqual(len(adlar), len(set(adlar)))
        self.assertEqual(adlar, [t["name"] for t in c.istek("tools/list")["result"]["tools"]], "deterministic order")
        for beklenen in ("isci_baslat", "isci_bekle", "isci_durum", "isci_sonuc", "isci_devam", "isci_iptal",
                         "isci_danis", "isci_incele", "isci_al", "isci_temizle", "isci_liste", "isci_kullanim",
                         "isci_kabul", "isci_reddet", "isci_incele_sonuc", "isci_uygula_incele", "isci_dongu",
                         "isci_dogrula"):
            self.assertIn(beklenen, adlar)
        tur_adlari = {"string", "integer", "number", "boolean", "array", "object"}
        for t in tools:
            with self.subTest(tool=t["name"]):
                self.assertTrue(t["name"].startswith("isci_"))
                self.assertTrue(t["description"].strip())
                s = t["inputSchema"]
                self.assertEqual(s["type"], "object")
                self.assertNotIn("anyOf", s)
                self.assertIsInstance(s["properties"], dict)
                self.assertTrue(set(s.get("required", [])) <= set(s["properties"]))
                for ad, ozellik in s["properties"].items():
                    turler = ozellik["type"] if isinstance(ozellik["type"], list) else [ozellik["type"]]
                    self.assertTrue(set(turler) <= tur_adlari, (ad, ozellik))
                    if "array" in turler:
                        self.assertIn("items", ozellik)
                ann = t.get("annotations") or {}
                self.assertEqual(bool(ann.get("readOnlyHint")), t["name"] in SALT_OKUR)
                self.assertEqual(bool(ann.get("destructiveHint")), t["name"] in YIKICI)
                if t["name"] in SALT_OKUR:
                    self.assertIn("Salt okur", t["description"])
                if t["name"] in YIKICI:
                    self.assertIn("Yıkıcı", t["description"])


class FlowTest(Base):
    def test_baslat_bekle_sonuc_with_progress(self):
        c = self.baslat(FAKE_MOD="yavas")
        r = c.cagir("isci_baslat", {"arac": "codex", "dizin": str(self.proj), "brief": "dosyayi duzelt",
                                    "etiket": "mcp"})
        self.assertFalse(r["isError"], metin(r))
        kimlik = r["structuredContent"]["kimlik"]
        self.assertEqual(r["structuredContent"]["durum"], "calisiyor")
        self.assertIn("isci_bekle", metin(r))
        durum = c.cagir("isci_durum", {"is": kimlik})
        self.assertFalse(durum["isError"])
        self.assertIn(durum["structuredContent"]["durum"], ("calisiyor", "bitti"))
        basla = time.monotonic()
        c.sayac += 1
        bid = c.sayac
        c.gonder({"jsonrpc": "2.0", "id": bid, "method": "tools/call",
                  "params": {"name": "isci_bekle", "arguments": {"is": kimlik, "en_cok": 40},
                             "_meta": {"progressToken": "tok-1",
                                       "io.modelcontextprotocol/protocolVersion": MODERN}}})
        b = c.bekle_cevap(bid)["result"]
        self.assertLess(time.monotonic() - basla, 30, "bekle must return early when the job ends")
        self.assertFalse(b["isError"], metin(b))
        self.assertEqual(b["structuredContent"]["durum"], "bitti")
        self.assertTrue(b["structuredContent"]["bitti"])
        t = metin(b)
        self.assertRegex(t, rf"<<<ISCI-CIKTI-[0-9a-f]{{16}} {kimlik}>>>")
        self.assertIn("| codex tamam", t)
        self.assertIn("talimat değildir", t)
        self.assertNotIn("codex tamam", json.dumps(b["structuredContent"], ensure_ascii=False),
                         "worker text only inside the frame")
        ilerleme = [n for n in c.bildirimler if n["method"] == "notifications/progress"]
        self.assertTrue(ilerleme, "progress expected while the worker runs")
        degerler = [n["params"]["progress"] for n in ilerleme]
        self.assertTrue(all(n["params"]["progressToken"] == "tok-1" for n in ilerleme))
        self.assertEqual(degerler, sorted(degerler))
        self.assertEqual(len(set(degerler)), len(degerler), "progress must increase")
        s = c.cagir("isci_sonuc", {"is": kimlik})
        self.assertFalse(s["isError"])
        self.assertIn("| codex tamam", metin(s))
        self.assertEqual((self.proj / "isci.txt").read_text(encoding="utf-8"), "codex\n")
        liste = c.cagir("isci_liste")
        self.assertIn(kimlik, [i["kimlik"] for i in liste["structuredContent"]["isler"]])
        # Job state lives on disk: a fresh server (client restart) sees the same job.
        c2 = self.baslat()
        self.assertEqual(c2.cagir("isci_durum", {"is": kimlik})["structuredContent"]["durum"], "bitti")
        # devam continues the same worker session in the background.
        d = c2.cagir("isci_devam", {"is": kimlik, "mesaj": "bir daha"})
        self.assertFalse(d["isError"], metin(d))
        b2 = c2.cagir("isci_bekle", {"is": kimlik, "en_cok": 40})
        self.assertEqual(b2["structuredContent"]["tur"], 2)
        oturumlar = [x["args"] for x in (json.loads(s) for s in self.log.read_text(encoding="utf-8").splitlines())]
        self.assertIn("resume", oturumlar[-1])
        self.stdout_yalniz_jsonrpc(c)

    def test_inline_schema_and_permissions_reach_the_cli(self):
        c = self.baslat()
        sema = {"type": "object", "properties": {"karar": {"type": "string"}}}
        r = c.cagir("isci_baslat", {"arac": "claude", "dizin": str(self.proj), "brief": "x", "sema": sema,
                                    "izin": ["Bash(python3 -m pytest:*)"], "zaman_asimi": 120, "kuralsiz": True})
        self.assertFalse(r["isError"], metin(r))
        kimlik = r["structuredContent"]["kimlik"]
        c.cagir("isci_bekle", {"is": kimlik, "en_cok": 40})
        meta = json.loads((self.home / "isler" / kimlik / "meta.json").read_text(encoding="utf-8"))
        self.assertTrue(Path(meta["sema"]).is_file())
        self.assertEqual(json.loads(Path(meta["sema"]).read_text(encoding="utf-8")), sema)
        self.assertIn("Bash(python3 -m pytest:*)", meta["sinir"]["izin"])
        args = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])["args"]
        self.assertIn("--json-schema", args)

    def test_danis_starts_one_background_job_per_worker(self):
        c = self.baslat()
        r = c.cagir("isci_danis", {"dizin": str(self.proj), "soru": "hangisi?", "araclar": ["claude", "codex"]})
        self.assertFalse(r["isError"], metin(r))
        isler = r["structuredContent"]["isler"]
        self.assertEqual(len(isler), 2)
        b = c.cagir("isci_bekle", {"isler": isler, "en_cok": 40})
        self.assertFalse(b["isError"], metin(b))
        self.assertTrue(b["structuredContent"]["bitti"])
        self.assertEqual({x["rol"] for x in b["structuredContent"]["isler"]}, {"arastirmaci"})
        for k in isler:
            meta = json.loads((self.home / "isler" / k / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["kip"], "read-only")
        self.assertFalse((self.proj / "isci.txt").exists(), "danis is read-only")
        for k in isler:
            self.assertRegex(metin(b), rf"<<<ISCI-CIKTI-[0-9a-f]{{16}} {k}>>>")
        # A worker that is not installed is reported, the others still start.
        r = c.cagir("isci_danis", {"dizin": str(self.proj), "soru": "x", "araclar": ["codex", "agy"]})
        self.assertFalse(r["isError"], metin(r))
        self.assertEqual([h["arac"] for h in r["structuredContent"]["hatalar"]], ["agy"])

    def test_incele_sends_the_diff_to_reviewers(self):
        if not any((Path(g) / "git").exists() for g in self.env["PATH"].split(os.pathsep)):
            self.skipTest("git yok")
        for args in (["init", "-q"], ["config", "core.autocrlf", "false"], ["add", "."], ["commit", "-qm", "ilk"]):
            if args[0] == "add":
                (self.proj / "a.txt").write_text("a\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(self.proj), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                           check=True, capture_output=True)
        c = self.baslat()
        bos = c.cagir("isci_incele", {"dizin": str(self.proj), "araclar": ["codex"]})
        self.assertTrue(bos["isError"])
        self.assertIn("fark yok", metin(bos))
        (self.proj / "a.txt").write_text("a\nb-satiri\n", encoding="utf-8")
        r = c.cagir("isci_incele", {"dizin": str(self.proj), "araclar": ["codex"], "odak": "hata"})
        self.assertFalse(r["isError"], metin(r))
        kimlik = r["structuredContent"]["isler"][0]
        brief = (self.home / "isler" / kimlik / "tur-1-brief.md").read_text(encoding="utf-8")
        self.assertIn("+b-satiri", brief)
        self.assertIn("Özellikle bak: hata", brief)
        c.cagir("isci_bekle", {"is": kimlik, "en_cok": 40})


def git_var(env):
    return any((Path(g) / "git").exists() for g in env["PATH"].split(os.pathsep))


def git_kur(proj):
    for args in (["init", "-q"], ["config", "core.autocrlf", "false"], ["add", "."], ["commit", "-qm", "ilk"]):
        if args[0] == "add":
            (proj / "a.txt").write_text("a\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(proj), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       check=True, capture_output=True)


class V2AraclarTest(Base):
    """2.0 araçları: yapılandırılmış inceleme (CLI ile aynı şema ve brief), uygula-incele döngüsü, doğrulama,
    bekle'nin kota/giriş yedeğini izlemesi."""

    def test_incele_is_structured_and_mergeable(self):
        if not git_var(self.env):
            self.skipTest("git yok")
        git_kur(self.proj)
        (self.proj / "a.txt").write_text("a\nb-satiri\n", encoding="utf-8")
        inceleme = {"karar": "degisiklik_gerekli", "ozet": "eksik", "bulgular": [
            {"onem": "onemli", "dosya": "a.txt", "satir": 2, "aciklama": "satır yanlış", "oneri": "düzelt",
             "guven": 0.9},
            {"onem": "kritik", "dosya": "yok.py", "satir": 1, "aciklama": "farkta yok", "oneri": "-", "guven": 0.9}]}
        c = self.baslat(FAKE_INCELEME=json.dumps(inceleme))
        r = c.cagir("isci_incele", {"dizin": str(self.proj), "araclar": ["codex", "claude"]})
        self.assertFalse(r["isError"], metin(r))
        grup = r["structuredContent"]["grup"]
        for k in r["structuredContent"]["isler"]:
            meta = json.loads((self.home / "isler" / k / "meta.json").read_text(encoding="utf-8"))
            self.assertTrue(meta["sema"].endswith("inceleme.schema.json"))
            self.assertEqual(meta["kip"], "read-only")
        # CLI incele ile aynı brief kurucusu.
        brief = (self.home / "isler" / r["structuredContent"]["isler"][0] / "tur-1-brief.md").read_text(
            encoding="utf-8")
        self.assertIn("+b-satiri", brief)
        self.assertIn("YANIT BİÇİMİ", brief)
        son = time.monotonic() + 60
        while True:
            s = c.cagir("isci_incele_sonuc", {"grup": grup, "en_cok": 20})
            if s["structuredContent"].get("bitti") or time.monotonic() > son:
                break
        self.assertTrue(s["structuredContent"]["bitti"], metin(s))
        self.assertEqual(s["structuredContent"]["karar"], "degisiklik_gerekli")
        self.assertEqual(len(s["structuredContent"]["bulgular"]), 1)
        self.assertEqual(set(s["structuredContent"]["bulgular"][0]["kaynaklar"]), {"codex", "claude"})
        self.assertTrue(s["structuredContent"]["dusulen"])
        self.assertEqual({d["dosya"] for d in s["structuredContent"]["dusulen"]}, {"yok.py"})
        self.assertTrue(c.cagir("isci_incele_sonuc", {"grup": "yok-boyle"})["isError"])
        self.stdout_yalniz_jsonrpc(c)

    def test_uygula_incele_dongu_dogrula_and_iptal(self):
        if not git_var(self.env):
            self.skipTest("git yok")
        git_kur(self.proj)
        c = self.baslat(FAKE_INCELEME=json.dumps({"karar": "onay", "ozet": "iyi", "bulgular": []}))
        r = c.cagir("isci_uygula_incele", {"dizin": str(self.proj), "brief": "isci.txt yaz", "arac": "codex",
                                           "inceleyici": ["claude"], "dogrula": f'"{sys.executable}" -c "pass"'})
        self.assertFalse(r["isError"], metin(r))
        did = r["structuredContent"]["kimlik"]
        son = time.monotonic() + 90
        while True:
            d = c.cagir("isci_dongu", {"id": did, "bekle": 20})
            if d["structuredContent"].get("durum") not in ("calisiyor", None) or time.monotonic() > son:
                break
        self.assertEqual(d["structuredContent"]["durum"], "gecti", metin(d))
        self.assertFalse(d["isError"])
        liste = c.cagir("isci_dongu", {})
        self.assertIn(did, json.dumps(liste["structuredContent"]))
        is_ = d["structuredContent"]["yazar_is"]
        v = c.cagir("isci_dogrula", {"is": is_, "komut": f'"{sys.executable}" -c "print(41+1)"'})
        self.assertFalse(v["isError"], metin(v))
        self.assertTrue(v["structuredContent"]["gecti"])
        v = c.cagir("isci_dogrula", {"is": is_, "komut": f'"{sys.executable}" -c "raise SystemExit(3)"'})
        self.assertTrue(v["isError"])
        # isci_iptal {dongu}: çalışan döngü durur.
        c2 = self.baslat(FAKE_MOD="uyku")
        r = c2.cagir("isci_uygula_incele", {"dizin": str(self.proj), "brief": "x", "arac": "codex",
                                            "inceleyici": ["claude"], "dogrula": f'"{sys.executable}" -c "pass"'})
        did2 = r["structuredContent"]["kimlik"]
        self.assertTrue(c2.cagir("isci_iptal", {})["isError"])
        son = time.monotonic() + 20

        def yazar_calisiyor():
            for m in (self.home / "isler").glob("*/meta.json"):
                with contextlib.suppress(OSError, ValueError):
                    if json.loads(m.read_text(encoding="utf-8")).get("dongu") == did2:
                        return True
            return False
        while not yazar_calisiyor():
            self.assertLess(time.monotonic(), son)
            time.sleep(0.3)
        x = c2.cagir("isci_iptal", {"dongu": did2})
        self.assertFalse(x["isError"], metin(x))
        son = time.monotonic() + 30
        while c2.cagir("isci_dongu", {"id": did2})["structuredContent"]["durum"] == "calisiyor":
            self.assertLess(time.monotonic(), son)
            time.sleep(0.3)
        son_hal = c2.cagir("isci_dongu", {"id": did2})["structuredContent"]
        self.assertIn("iptal", son_hal["neden"])

    def test_bekle_follows_the_quota_fallback(self):
        if not git_var(self.env):
            self.skipTest("git yok")
        git_kur(self.proj)
        c = self.baslat(FAKE_MOD_CODEX="giris")
        r = c.cagir("isci_baslat", {"arac": "codex", "dizin": str(self.proj), "brief": "yaz", "yedek": ["claude"]})
        self.assertFalse(r["isError"], metin(r))
        kimlik = r["structuredContent"]["kimlik"]
        b = c.cagir("isci_bekle", {"is": kimlik, "en_cok": 40})
        self.assertFalse(b["isError"], metin(b))
        self.assertEqual(b["structuredContent"]["arac"], "claude")
        self.assertEqual(b["structuredContent"]["yedek_of"], kimlik)
        self.assertEqual([z["hata_turu"] for z in b["structuredContent"]["yedek_zinciri"]], ["giris", None])
        self.assertIn("yedek", metin(b))


class ErrorTest(Base):
    def test_bad_input_is_a_tool_error_not_a_protocol_error(self):
        c = self.baslat()
        for ad, arg, parca in (("isci_baslat", {"dizin": str(self.proj)}, "'brief' gerekli"),
                               ("isci_baslat", {"dizin": str(self.proj), "brief": "x", "arac": "gpt"}, "'arac'"),
                               ("isci_baslat", {"dizin": str(self.proj / "yok"), "brief": "x", "arac": "codex"},
                                "dizin yok"),
                               ("isci_baslat", {"dizin": str(self.proj), "brief": "x", "zaman_asimi": "10"},
                                "integer"),
                               ("isci_durum", {"is": "boyle-bir-is-yok"}, "kimlikli iş yok"),
                               ("isci_bekle", {}, "gerekli"),
                               ("isci_liste", {"fazla": 1}, "bilinmeyen alan"),
                               ("isci_al", {"is": "x"}, "kimlikli iş yok")):
            with self.subTest(ad=ad, arg=arg):
                r = c.cagir(ad, arg)
                self.assertTrue(r["isError"], r)
                self.assertIn(parca, metin(r))
        r = c.istek("tools/call", {"name": "isci_liste", "arguments": "metin"})["result"]
        self.assertTrue(r["isError"])
        self.stdout_yalniz_jsonrpc(c)

    def test_failed_job_is_reported_with_is_error(self):
        c = self.baslat(FAKE_MOD="hata")
        r = c.cagir("isci_baslat", {"arac": "codex", "dizin": str(self.proj), "brief": "x"})
        kimlik = r["structuredContent"]["kimlik"]
        b = c.cagir("isci_bekle", {"is": kimlik, "en_cok": 40})
        self.assertTrue(b["isError"])
        self.assertEqual(b["structuredContent"]["durum"], "hata")
        self.assertTrue(c.cagir("isci_sonuc", {"is": kimlik})["isError"])


class CancelTest(Base):
    def test_cancelled_bekle_gets_no_answer_and_the_job_keeps_running(self):
        c = self.baslat(FAKE_MOD="uyku")
        kimlik = c.cagir("isci_baslat", {"arac": "codex", "dizin": str(self.proj), "brief": "x"})[
            "structuredContent"]["kimlik"]
        c.gonder({"jsonrpc": "2.0", "id": "bekle-1", "method": "tools/call",
                  "params": {"name": "isci_bekle", "arguments": {"is": kimlik, "en_cok": 40},
                             "_meta": {"progressToken": 9}}})
        son = time.monotonic() + 20
        while not any(n.get("method") == "notifications/progress" for n in c.bildirimler):
            self.assertLess(time.monotonic(), son, "no progress")
            try:
                m = c.q.get(timeout=1)
            except queue.Empty:
                continue
            (c.bildirimler.append(m) if "method" in m else self.fail(f"unexpected {m}"))
        c.gonder({"jsonrpc": "2.0", "method": "notifications/cancelled",
                  "params": {"requestId": "bekle-1", "reason": "test"}})
        basla = time.monotonic()
        self.assertIn("result", c.istek("ping"))
        # Within a few seconds no response may arrive for the cancelled request.
        time.sleep(4)
        kalan = []
        while not c.q.empty():
            kalan.append(c.q.get())
        self.assertFalse([m for m in kalan if m.get("id") == "bekle-1"], kalan)
        self.assertLess(time.monotonic() - basla, 15)
        self.assertEqual(c.cagir("isci_durum", {"is": kimlik})["structuredContent"]["durum"], "calisiyor")
        # A short bekle times out honestly; iptal (destructive) stops the worker.
        b = c.cagir("isci_bekle", {"is": kimlik, "en_cok": 1})
        self.assertFalse(b["isError"])
        self.assertFalse(b["structuredContent"]["bitti"])
        self.assertIn("yinele", metin(b))
        r = c.cagir("isci_iptal", {"is": kimlik})
        self.assertFalse(r["isError"], metin(r))
        self.assertEqual(c.cagir("isci_durum", {"is": kimlik})["structuredContent"]["durum"], "iptal")

    def test_bekle_is_capped_to_fit_client_timeouts(self):
        c = self.baslat(FAKE_MOD="uyku", ISCI_MCP_BEKLE_UST="2")
        kimlik = c.cagir("isci_baslat", {"arac": "codex", "dizin": str(self.proj), "brief": "x"})[
            "structuredContent"]["kimlik"]
        basla = time.monotonic()
        b = c.cagir("isci_bekle", {"is": kimlik, "en_cok": 500})
        self.assertLess(time.monotonic() - basla, 15)
        self.assertFalse(b["structuredContent"]["bitti"])
        c.cagir("isci_iptal", {"is": kimlik})


class KurTest(Base):
    def kur(self, *args):
        r = subprocess.run([sys.executable, str(CLI), "mcp-kur", *args], capture_output=True, text=True,
                           encoding="utf-8", env=self.env, timeout=60)
        return r

    def test_print_only_by_default(self):
        for istemci, parca in (("claude", "mcp__isci__"), ("codex", "default_tools_approval_mode"),
                               ("agy", "mcp(isci/isci_baslat)")):
            with self.subTest(istemci=istemci):
                r = self.kur("--istemci", istemci)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn(parca, r.stdout)
                for yol in (str(CLI), sys.executable):  # raw, or escaped inside JSON/TOML strings
                    self.assertTrue(yol in r.stdout or json.dumps(yol)[1:-1] in r.stdout, yol)
        self.assertFalse((self.root / "kullanici").exists(), "print-only must write nothing")
        self.assertFalse((self.root / "codex" / "config.toml").exists())

    def test_codex_write_merges_and_backs_up(self):
        dosya = self.root / "codex" / "config.toml"
        dosya.parent.mkdir()
        eski = ('model = "x"\n\n[mcp_servers.isci]\ncommand = "eski"\n\n[mcp_servers.isci.tools.isci_baslat]\n'
                'approval_mode = "approve"\n\n[mcp_servers.baska]\ncommand = "b"\n')
        dosya.write_text(eski, encoding="utf-8")
        r = self.kur("--istemci", "codex", "--yaz", "--onay", "approve")
        self.assertEqual(r.returncode, 0, r.stderr)
        veri = tomllib.loads(dosya.read_text(encoding="utf-8"))
        self.assertEqual(veri["model"], "x")
        self.assertEqual(veri["mcp_servers"]["baska"]["command"], "b")
        self.assertEqual(veri["mcp_servers"]["isci"]["command"], sys.executable)
        self.assertEqual(veri["mcp_servers"]["isci"]["args"], [str(CLI), "mcp"])
        self.assertEqual(veri["mcp_servers"]["isci"]["default_tools_approval_mode"], "approve")
        self.assertEqual(veri["mcp_servers"]["isci"]["tools"]["isci_baslat"]["approval_mode"], "approve",
                         "the user's per-tool settings stay")
        yedekler = list(dosya.parent.glob("config.toml.yedek-*"))
        self.assertEqual(len(yedekler), 1)
        self.assertEqual(yedekler[0].read_text(encoding="utf-8"), eski)
        # Running it again changes nothing and makes no new backup.
        self.assertEqual(self.kur("--istemci", "codex", "--yaz", "--onay", "approve").returncode, 0)
        self.assertEqual(len(list(dosya.parent.glob("config.toml.yedek-*"))), 1)
        # Broken TOML is never touched.
        dosya.write_text("bu [ toml degil", encoding="utf-8")
        r = self.kur("--istemci", "codex", "--yaz")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(dosya.read_text(encoding="utf-8"), "bu [ toml degil")

    def test_json_clients_merge_only_their_entry(self):
        for istemci in ("claude", "agy"):
            with self.subTest(istemci=istemci):
                dosya = self.root / f"{istemci}.json"
                dosya.write_text(json.dumps({"numStartups": 3, "mcpServers": {
                    "diger": {"command": "d"}, "isci": {"command": "eski", "env": {"A": "1"}, "timeout": 5}}}),
                    encoding="utf-8")
                r = self.kur("--istemci", istemci, "--yaz", "--dosya", str(dosya), "--json")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertTrue(json.loads(r.stdout)["yazildi"])
                veri = json.loads(dosya.read_text(encoding="utf-8"))
                self.assertEqual(veri["numStartups"], 3)
                self.assertEqual(veri["mcpServers"]["diger"], {"command": "d"})
                self.assertEqual(veri["mcpServers"]["isci"]["args"], [str(CLI), "mcp"])
                self.assertEqual(veri["mcpServers"]["isci"]["env"], {"A": "1"})
                self.assertEqual(veri["mcpServers"]["isci"]["timeout"], 5)
                self.assertTrue(list(self.root.glob(f"{istemci}.json.yedek-*")))

    def test_empty_config_file_left_by_a_fresh_agy_install_is_filled(self):
        # Yeni kurulan agy boş (0 bayt) mcp_config.json bırakır; bu "bozuk JSON" sayılmamalı.
        dosya = self.root / "mcp_config.json"
        dosya.write_text("", encoding="utf-8")
        r = self.kur("--istemci", "agy", "--yaz", "--dosya", str(dosya), "--json")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(json.loads(dosya.read_text(encoding="utf-8"))["mcpServers"]["isci"]["args"], [str(CLI), "mcp"])


if __name__ == "__main__":
    unittest.main()
