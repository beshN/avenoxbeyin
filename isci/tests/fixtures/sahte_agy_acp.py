"""Sahte agy ACP: `sahte_agy_acp.py <senaryo> [kayit_dosyasi]`; senaryo: metin | onay | uzun."""
import json
import sys

senaryo = sys.argv[1] if len(sys.argv) > 1 else "metin"
kayit = sys.argv[2] if len(sys.argv) > 2 else None
SID = "sahte-oturum-1"


def yaz(o):
    sys.stdout.write(json.dumps(o, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def guncelle(u):
    yaz({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": SID, "update": u}})


def parca(m):
    guncelle({"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": m}})


def bitir(pid, neden="end_turn"):
    yaz({"jsonrpc": "2.0", "id": pid, "result": {"stopReason": neden,
         "usage": {"inputTokens": 5, "outputTokens": 3, "totalTokens": 8}}})


MODLAR = [{"id": i, "name": i} for i in ("default", "accept-edits", "auto", "plan")]
CFG = [{"id": "model", "name": "Model", "category": "model", "type": "select",
        "currentValue": "gemini-4-neon", "options": [{"value": "gemini-4-neon", "name": "N"}]}]
bekleyen = None  # (prompt_id, tur)

for ham in sys.stdin:
    ham = ham.strip()
    if not ham:
        continue
    if kayit:
        with open(kayit, "a", encoding="utf-8") as f:
            f.write(ham + "\n")
    m = json.loads(ham)
    yontem, mid = m.get("method"), m.get("id")
    if yontem == "initialize":
        yaz({"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": 1, "agentCapabilities": {"loadSession": True}}})
    elif yontem in ("session/new", "session/load"):
        yaz({"jsonrpc": "2.0", "id": mid, "result": {"sessionId": m["params"].get("sessionId", SID),
             "modes": {"currentModeId": "default", "availableModes": MODLAR}, "configOptions": CFG}})
    elif yontem in ("session/set_mode", "session/set_config_option"):
        yaz({"jsonrpc": "2.0", "id": mid, "result": {}})
    elif yontem == "session/prompt":
        metin = m["params"]["prompt"][0]["text"]
        if senaryo == "metin":
            parca("yanıt: ")
            parca(metin)
            bitir(mid)
        elif senaryo == "onay":
            arg = {"CommandLine": "echo selam > merhaba.txt", "toolSummary": "Selam yaz"}
            cagri = {"toolCallId": "c1", "name": "run_command", "args": arg, "kind": "execute", "title": "echo"}
            guncelle({"sessionUpdate": "tool_call", **cagri, "status": "in_progress"})
            guncelle({"sessionUpdate": "tool_call_update", **cagri, "status": "pending"})
            yaz({"jsonrpc": "2.0", "id": "oz-1", "method": "session/request_permission",
                 "params": {"sessionId": SID, "toolCall": {"sessionUpdate": "tool_call", **cagri, "status": "pending"},
                            "options": [{"optionId": "allow", "name": "Allow", "kind": "allow_once"},
                                        {"optionId": "deny", "name": "Deny", "kind": "reject_once"}]}})
            bekleyen = (mid, "onay")
        elif senaryo == "uzun":
            parca("basladi")
            bekleyen = (mid, "uzun")
    elif yontem == "session/cancel" and bekleyen and bekleyen[1] == "uzun":
        bitir(bekleyen[0], "cancelled")
        bekleyen = None
    elif yontem is None and mid == "oz-1" and bekleyen and bekleyen[1] == "onay":
        secim = m.get("result", {}).get("outcome", {}).get("optionId")
        guncelle({"sessionUpdate": "tool_call_update", "toolCallId": "c1", "name": "run_command",
                  "status": "completed" if secim == "allow" else "failed", "kind": "execute", "title": "echo"})
        parca("secim=" + str(secim))
        bitir(bekleyen[0])
        bekleyen = None
