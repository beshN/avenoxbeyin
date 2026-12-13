"""Fake claude / codex / agy CLI for tests/v3_extras_isci_yonet_test.py.

Usage: python isci_yonet_fake_cli.py <claude|codex|agy> [real CLI args...]
Environment:
  FAKE_LOG  JSONL file: one record per call (argv, cwd, stdin, selected env)
  FAKE_MOD  "" (success) | "red" (agy denies writes) | "hata" (worker fails) | "uyku" (hangs)
            | "cocuk" (hangs inside a child process, like an npm launcher starting the real binary)
Successful write-mode runs append a line to isci.txt in the working directory.
"""
import json
import os
import sys
import time

arac, args = sys.argv[1], sys.argv[2:]
if arac == "codex" and args[:2] == ["debug", "models"]:
    print(json.dumps({"models": [{"slug": "gpt-6.3-astra", "visibility": "list"},
                                 {"slug": "gizli-model", "visibility": "hide"}]}))
    sys.exit(0)
mod = os.environ.get("FAKE_MOD", "")
girdi = "" if arac == "agy" else sys.stdin.read()
istem = args[args.index("-p") + 1] if arac == "agy" and "-p" in args else girdi
with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"arac": arac, "args": args, "cwd": os.getcwd(), "istem": istem,
                        "derinlik": os.environ.get("ISCI_YONET_DERINLIK"),
                        "zincir": os.environ.get("ISCI_YONET_ZINCIR"),
                        "claudecode": os.environ.get("CLAUDECODE"),
                        "beyin_skip": os.environ.get("BEYIN_V3_SKIP")}, ensure_ascii=False) + "\n")

if mod == "uyku":
    time.sleep(30)
if mod == "cocuk":
    import subprocess
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]).wait()

salt_okur = any(a in args for a in ("plan", "read-only"))
if not salt_okur and mod not in ("red", "hata"):
    with open("isci.txt", "a", encoding="utf-8") as f:
        f.write(f"{arac}\n")
yanit = f"{arac} tamam: {istem.strip().splitlines()[-1] if istem.strip() else ''}"


def bas(olay):
    print(json.dumps(olay, ensure_ascii=False), flush=True)


if arac == "claude":
    bas({"type": "system", "subtype": "init", "session_id": "cl-oturum"})
    if mod == "hata":
        bas({"type": "result", "subtype": "error_max_turns", "is_error": True, "result": "", "session_id": "cl-oturum"})
        sys.exit(1)
    sonuc = {"type": "result", "subtype": "success", "is_error": False, "result": yanit,
             "session_id": "cl-oturum", "total_cost_usd": 0.25}
    if "--json-schema" in args:
        sonuc["structured_output"] = {"karar": "onay"}
    bas(sonuc)
elif arac == "codex":
    bas({"type": "thread.started", "thread_id": "cx-oturum"})
    if mod == "hata":
        bas({"type": "turn.failed", "error": {"message": "model yok"}})
        sys.exit(1)
    with open(args[args.index("-o") + 1], "w", encoding="utf-8") as f:
        f.write(yanit)
else:
    bas({"event": "init", "conversation_id": "agy-oturum"})
    bas({"step_update": {"step_type": "tool", "tool_name": "write_file"}, "conversation_id": "agy-oturum"})
    sonuc = {"status": "SUCCESS", "response": yanit, "conversation_id": "agy-oturum"}
    if mod == "red":
        # Gerçek agy: reddedilen komut bir step_update hatasında görünür, sonuçta yalnız özeti vardır.
        bas({"step_update": {"step_type": "tool", "state": "ERROR", "tool_info": {
            "name": "run_command", "parameters": {"CommandLine": "rm -rf build"},
            "error": {"type": "TOOL_ERROR", "message": "permission check failed for command"}}}})
        # Bazen de çıktısız "DONE" görünür; başarılı komutun ise çıktısı vardır.
        bas({"step_update": {"step_type": "tool", "state": "DONE", "tool_info": {
            "name": "run_command", "parameters": {"CommandLine": "pytest -q"}, "output": "1 passed"}}})
        bas({"step_update": {"step_type": "tool", "state": "DONE", "tool_info": {
            "name": "run_command", "parameters": {"CommandLine": "ls && git status"}}}})
        sonuc["denied_actions"] = [{"action": "command", "display_name": "Bash"}]
    if mod == "hata":
        sonuc = {"status": "ERROR", "error": "kota doldu", "conversation_id": "agy-oturum"}
    bas({"event": "result", "result": sonuc})
