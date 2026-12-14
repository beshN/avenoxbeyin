"""Fake claude / codex / agy CLI for tests/v3_extras_isci_yonet_test.py.

Usage: python isci_yonet_fake_cli.py <claude|codex|agy> [real CLI args...]
Environment:
  FAKE_LOG  JSONL file: one record per call (argv, cwd, stdin, selected env)
  FAKE_MOD  "" (success) | "red" (agy denies writes) | "hata" (worker fails) | "uyku" (hangs)
            | "cocuk" (hangs inside a child process, like an npm launcher starting the real binary)
            | "yavas" (works for 2 s, then succeeds)
            | "torun" (starts a background grandchild that keeps stdout open for 8 s, then succeeds at once;
              FAKE_TORUN_PID: file to write the grandchild's pid to)
            | "kota" (usage limit / rate limit, the way each real CLI reports it; codex also writes a rollout with
              the 5 h window at 100 %, claude a `rejected` rate_limit_event with resetsAt)
            | "kota_yazdi" (writes isci.txt first, then hits the usage limit: work was done)
            | "giris" (not logged in / invalid key) | "ag" (network error)
  FAKE_MOD_<ARAC>  per-worker override of FAKE_MOD (ör. FAKE_MOD_CODEX=kota, claude still succeeds)
  FAKE_INCELEME  structured verdict a reviewer returns when a schema flag is given (--output-schema /
              --json-schema). JSON: one object for every call, a list (n-th schema call of that worker
              gets item n; the last item repeats) or {"codex": ..., "agy": ...} per worker. Default:
              {"karar": "onay", "ozet": "sorun yok", "bulgular": []}. A string item is returned as raw text.
  CODEX_HOME  when set, the fake codex writes a session rollout file there with token_count
              rate limits, like codex 0.177 does under ~/.codex/sessions/YYYY/MM/DD/.
Successful write-mode runs append a line to isci.txt in the working directory.
Every successful run reports token usage the way the real CLI does (codex turn.completed.usage,
claude result.usage/modelUsage/total_cost_usd plus a rate_limit_event, agy result.usage).
"""
import datetime
import json
import os
import sys
import time

arac, args = sys.argv[1], sys.argv[2:]
if arac == "codex" and args[:2] == ["debug", "models"]:
    print(json.dumps({"models": [{"slug": "gpt-6.3-astra", "visibility": "list"},
                                 {"slug": "gizli-model", "visibility": "hide"}]}))
    sys.exit(0)
if args in (["--version"], ["login", "status"], ["models"]):  # kontrol'ün bilgi sorguları: iş değil
    print(f"{arac} sahte 0.0")
    sys.exit(0)
mod = os.environ.get(f"FAKE_MOD_{arac.upper()}", os.environ.get("FAKE_MOD", ""))
SIFIRLANMA = int(time.time()) + 7200  # kota modunda bildirilen sıfırlanma zamanı
girdi = "" if arac == "agy" else sys.stdin.read()
istem = args[args.index("-p") + 1] if arac == "agy" and "-p" in args else girdi
semali = "--output-schema" in args or "--json-schema" in args


def inceleme_karari():
    """Bu çağrının döndüreceği yapılandırılmış karar (FAKE_INCELEME)."""
    ham = os.environ.get("FAKE_INCELEME")
    veri = json.loads(ham) if ham else {"karar": "onay", "ozet": "sorun yok", "bulgular": []}
    if isinstance(veri, dict) and arac in veri and "karar" not in veri:
        veri = veri[arac]
    if isinstance(veri, list):
        onceki = 0
        if os.path.exists(os.environ["FAKE_LOG"]):
            with open(os.environ["FAKE_LOG"], encoding="utf-8") as f:
                onceki = sum(1 for s in f if s.strip() and json.loads(s).get("arac") == arac and json.loads(s).get("sema"))
        veri = veri[min(onceki, len(veri) - 1)]
    return veri


karar = inceleme_karari() if semali else None
def _gunluge_ekle(satir):
    """Paralel çağrılar aynı günlüğe yazar. Windows'ta "a" kipi atomik değil (satırlar karışır ya da
    kaybolur): O_EXCL kilit dosyasıyla sırayla yaz."""
    import time as _t
    kilit = os.environ["FAKE_LOG"] + ".kilit"
    for _ in range(500):
        try:
            fd = os.open(kilit, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            _t.sleep(0.01)
    else:
        fd = None  # 5 sn: takılı kilit; yine de yaz
    try:
        with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
            f.write(satir)
    finally:
        if fd is not None:
            os.close(fd)
            os.remove(kilit)


_gunluge_ekle(json.dumps({"arac": arac, "args": args, "cwd": os.getcwd(), "istem": istem, "sema": semali,
                        "derinlik": os.environ.get("ISCI_YONET_DERINLIK"),
                        "zincir": os.environ.get("ISCI_YONET_ZINCIR"),
                        "claudecode": os.environ.get("CLAUDECODE"),
                        "beyin_skip": os.environ.get("BEYIN_V3_SKIP"),
                        "isci_isareti": os.environ.get("ISCI_YONET_ISCI")}, ensure_ascii=False) + "\n")



def bas(olay):
    print(json.dumps(olay, ensure_ascii=False), flush=True)


if mod in ("uyku", "cocuk", "yavas"):
    # Uzun süren bir işçi: önce bir etkinlik görünür (durum komutu son adımı göstersin), sonra bekler.
    if arac == "codex":
        bas({"type": "thread.started", "thread_id": "cx-oturum"})
        bas({"type": "item.started", "item": {"id": "item_1", "type": "command_execution",
                                              "command": "pytest -q", "status": "in_progress"}})
    elif arac == "claude":
        bas({"type": "system", "subtype": "init", "session_id": "cl-oturum"})
        bas({"type": "assistant", "session_id": "cl-oturum", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "pytest -q"}}]}})
    else:
        bas({"event": "init", "conversation_id": "agy-oturum"})
        bas({"step_update": {"step_type": "tool", "state": "ACTIVE", "tool_name": "run_command",
                             "tool_info": {"name": "run_command", "parameters": {"CommandLine": "pytest -q"}}}})
if mod == "uyku":
    time.sleep(30)
if mod == "yavas":
    time.sleep(2)
if mod == "torun":
    # `npm run dev &` gibi: torun stdout'u devralır ve işçi bittikten sonra da açık tutar.
    import subprocess
    torun = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"])
    if os.environ.get("FAKE_TORUN_PID"):
        with open(os.environ["FAKE_TORUN_PID"], "w", encoding="utf-8") as f:
            f.write(str(torun.pid))
if mod == "cocuk":
    import subprocess
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]).wait()

salt_okur = any(a in args for a in ("plan", "read-only"))
if not salt_okur and mod not in ("red", "hata", "kota", "giris", "ag"):
    with open("isci.txt", "a", encoding="utf-8") as f:
        f.write(f"{arac}\n")
yanit = f"{arac} tamam: {istem.strip().splitlines()[-1] if istem.strip() else ''}"
if semali and arac == "codex":
    yanit = karar if isinstance(karar, str) else json.dumps(karar, ensure_ascii=False)


def codex_rollout(thread_id):
    """codex 0.177'nin oturum dosyası: event_msg/token_count satırları; son satırın limitleri güncel."""
    ev = os.environ.get("CODEX_HOME")
    if not ev:
        return
    simdi = datetime.datetime.now()
    klasor = os.path.join(ev, "sessions", simdi.strftime("%Y"), simdi.strftime("%m"), simdi.strftime("%d"))
    os.makedirs(klasor, exist_ok=True)

    def limit(birincil):
        return {"limit_id": "codex", "limit_name": None,
                "primary": {"used_percent": birincil, "window_minutes": 300, "resets_at": 1797198319},
                "secondary": {"used_percent": 7.0, "window_minutes": 10080, "resets_at": 1797785119},
                "credits": {"has_credits": False, "unlimited": False, "balance": "0"},
                "individual_limit": None, "spend_control_reached": None, "plan_type": "plus",
                "rate_limit_reached_type": None}
    satirlar = [{"type": "session_meta", "payload": {"id": thread_id}},
                {"type": "event_msg", "payload": {"type": "token_count", "info": None, "rate_limits": limit(10.0)}},
                {"type": "token_usage_record", "payload": {}},
                {"type": "event_msg", "payload": {"type": "token_count", "info": {}, "rate_limits": limit(42.0)}},
                {"type": "event_msg", "payload": {"type": "task_complete"}}]
    ad = f"rollout-{simdi.strftime('%Y-%m-%dT%H-%M-%S')}-{thread_id}.jsonl"
    with open(os.path.join(klasor, ad), "w", encoding="utf-8") as f:
        for i, satir in enumerate(satirlar):
            f.write(json.dumps({"timestamp": simdi.isoformat(), "ordinal": i, **satir}) + "\n")
    # Başka bir oturumun dosyası: eşleşmemeli.
    with open(os.path.join(klasor, "rollout-2026-01-01T00-00-00-baska-oturum.jsonl"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "event_msg", "payload": {"type": "token_count", "rate_limits": limit(99.0)}}) + "\n")


if mod in ("kota", "kota_yazdi", "giris", "ag"):
    kota = mod.startswith("kota")
    if arac == "claude":
        bas({"type": "system", "subtype": "init", "session_id": "cl-oturum"})
        if kota:
            bas({"type": "rate_limit_event", "session_id": "cl-oturum", "rate_limit_info": {
                "status": "rejected", "resetsAt": SIFIRLANMA, "rateLimitType": "five_hour", "utilization": 1.0}})
            bas({"type": "assistant", "session_id": "cl-oturum", "error": "rate_limit",
                 "message": {"content": [{"type": "text", "text": f"Claude AI usage limit reached|{SIFIRLANMA}"}]}})
            metin = f"Claude AI usage limit reached|{SIFIRLANMA}"
        elif mod == "giris":
            bas({"type": "assistant", "session_id": "cl-oturum", "error": "authentication_failed",
                 "message": {"content": [{"type": "text", "text": "Invalid API key · Please run /login"}]}})
            metin = "Invalid API key · Please run /login"
        else:
            metin = "API Error: Connection error. (ECONNRESET)"
        bas({"type": "result", "subtype": "success", "is_error": True, "result": metin, "session_id": "cl-oturum"})
    elif arac == "codex":
        if mod == "giris":
            print("Error: Not logged in. Please run `codex login` first.", file=sys.stderr, flush=True)
            sys.exit(1)
        bas({"type": "thread.started", "thread_id": "cx-kota"})
        if kota:
            ev = os.environ.get("CODEX_HOME")
            if ev:
                simdi = datetime.datetime.now()
                klasor = os.path.join(ev, "sessions", simdi.strftime("%Y"), simdi.strftime("%m"), simdi.strftime("%d"))
                os.makedirs(klasor, exist_ok=True)
                with open(os.path.join(klasor, "rollout-2026-12-13T00-00-00-cx-kota.jsonl"), "w", encoding="utf-8") as f:
                    f.write(json.dumps({"type": "event_msg", "payload": {"type": "token_count", "rate_limits": {
                        "primary": {"used_percent": 100.0, "window_minutes": 300, "resets_at": SIFIRLANMA},
                        "secondary": {"used_percent": 40.0, "window_minutes": 10080, "resets_at": SIFIRLANMA + 86400},
                        "plan_type": "plus", "rate_limit_reached_type": "rate_limit_reached"}}}) + "\n")
            mesaj = "You've hit your usage limit. Upgrade to Pro or try again later."
        else:
            mesaj = "stream disconnected before completion: error sending request (ECONNRESET)"
        bas({"type": "error", "message": mesaj})
        bas({"type": "turn.failed", "error": {"message": mesaj}})
    else:
        bas({"event": "init", "conversation_id": "agy-oturum"})
        if mod == "giris":
            print("Error: not signed in. Run `agy` once to sign in again.", file=sys.stderr, flush=True)
            sys.exit(1)
        hata = ("RESOURCE_EXHAUSTED: quota exceeded for model (429)" if kota
                else "network error: getaddrinfo ENOTFOUND generativelanguage.googleapis.com")
        bas({"event": "result", "result": {"status": "ERROR", "error": hata, "conversation_id": "agy-oturum"}})
    sys.exit(1)

if arac == "claude":
    bas({"type": "system", "subtype": "init", "session_id": "cl-oturum"})
    if mod == "hata":
        bas({"type": "result", "subtype": "error_max_turns", "is_error": True, "result": "", "session_id": "cl-oturum"})
        sys.exit(1)
    bas({"type": "rate_limit_event", "session_id": "cl-oturum", "rate_limit_info": {
        "status": "allowed_warning", "resetsAt": 1797238800, "rateLimitType": "seven_day", "utilization": 0.77,
        "unifiedWindows": {"five_hour": {"utilization": 0.27, "resetsAt": 1797198000, "status": "allowed"},
                           "seven_day": {"utilization": 0.77, "resetsAt": 1797238800, "status": "allowed_warning"}}}})
    # Gerçek claude: usage bu çağrınındır; total_cost_usd ve modelUsage devam edilen oturumda birikir.
    devam = "--resume" in args
    sonuc = {"type": "result", "subtype": "success", "is_error": False, "result": yanit,
             "session_id": "cl-oturum", "total_cost_usd": 0.40 if devam else 0.25,
             "usage": {"input_tokens": 8, "cache_creation_input_tokens": 300, "cache_read_input_tokens": 1000,
                       "output_tokens": 120, "output_tokens_details": {"thinking_tokens": 12}},
             "modelUsage": {"claude-test-model": {"inputTokens": 16 if devam else 8, "outputTokens": 240 if devam else 120,
                                                  "costUSD": 0.40 if devam else 0.25}}}
    if semali:
        if isinstance(karar, str):
            sonuc["result"] = karar
        else:
            sonuc["structured_output"] = karar
    bas(sonuc)
elif arac == "codex":
    bas({"type": "thread.started", "thread_id": "cx-oturum"})
    if mod == "hata":
        bas({"type": "turn.failed", "error": {"message": "model yok"}})
        sys.exit(1)
    bas({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": yanit}})
    bas({"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 600,
                                             "cache_write_input_tokens": 0, "output_tokens": 200,
                                             "reasoning_output_tokens": 50}})
    try:
        codex_rollout("cx-oturum")
    except OSError:
        pass  # bozuk CODEX_HOME: gerçek codex de oturum dosyası yazamazdı, iş yine biter
    with open(args[args.index("-o") + 1], "w", encoding="utf-8") as f:
        f.write(yanit)
else:
    bas({"event": "init", "conversation_id": "agy-oturum"})
    bas({"step_update": {"step_type": "tool", "tool_name": "write_file"}, "conversation_id": "agy-oturum"})
    sonuc = {"status": "SUCCESS", "response": yanit, "conversation_id": "agy-oturum",
             "usage": {"input_tokens": 500, "output_tokens": 80, "thinking_tokens": 30, "cache_read_tokens": 100,
                       "total_tokens": 580}}
    if semali:
        if isinstance(karar, str):
            sonuc["response"] = karar
        else:
            sonuc["structured_output"] = karar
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
