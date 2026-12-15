"""Sahte `opencode acp`: `sahte_opencode_acp.py <senaryo> [kayit_dosyasi]`; senaryo: metin | onay | mcp | uzun.

Biçimler gerçek OpenCode 1.19.6 kaydından (fixtures/protokol/opencode_*.jsonl): ayar seçenekleri (model, mode),
sayısal kimlikli `session/request_permission` (once/always/reject), `session/load` geçmişi yeniden oynatır.
Kayıt dosyasının ilk satırı sürecin aldığı ortamdır ({"ortam": {...}})."""
import json
import os
import sys

senaryo = sys.argv[1] if len(sys.argv) > 1 else "metin"
kayit = sys.argv[2] if len(sys.argv) > 2 else None
SID = "ses_sahte1"
MODELLER = ["opencode-go/glm-5.3", "opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4.1-flash",
            "opencode-go/deepseek-v4-pro", "opencode-go/gpt-6-luna", "opencode/big-pickle"]
if os.environ.get("SAHTE_ANAHTARSIZ"):
    MODELLER = ["opencode/big-pickle"]
MODLAR = ["build", "isci-onayli", "isci-otonom", "isci-tam", "plan"]


def cfg():
    return [{"id": "model", "name": "Model", "category": "model", "type": "select", "currentValue": MODELLER[-1],
             "options": [{"value": m, "name": m} for m in MODELLER]},
            {"id": "mode", "name": "Session Mode", "category": "mode", "type": "select", "currentValue": "build",
             "options": [{"value": m, "name": m} for m in MODLAR]}]


def yaz(o):
    sys.stdout.write(json.dumps(o, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def guncelle(u):
    yaz({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": SID, "update": u}})


def parca(m):
    guncelle({"sessionUpdate": "agent_message_chunk", "messageId": "msg_1", "content": {"type": "text", "text": m}})


def bitir(pid, neden="end_turn"):
    yaz({"jsonrpc": "2.0", "id": pid, "result": {"stopReason": neden,
         "usage": {"inputTokens": 5, "outputTokens": 3, "totalTokens": 8}, "_meta": {}}})


SECENEKLER = [{"optionId": "once", "kind": "allow_once", "name": "Allow once"},
              {"optionId": "always", "kind": "allow_always", "name": "Always allow"},
              {"optionId": "reject", "kind": "reject_once", "name": "Reject"}]
bekleyen = None  # (prompt_id, tur)
istek_no = 0

if kayit:
    with open(kayit, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ortam": {k: os.environ.get(k) for k in (
            "OPENCODE_API_KEY", "OPENCODE_CONFIG_CONTENT", "OPENCODE_DISABLE_AUTOUPDATE")}}, ensure_ascii=False) + "\n")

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
        yaz({"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": 1, "agentCapabilities": {"loadSession": True},
             "agentInfo": {"name": "OpenCode", "version": "1.19.6"}}})
    elif yontem == "session/new":
        yaz({"jsonrpc": "2.0", "id": mid, "result": {"sessionId": SID, "configOptions": cfg()}})
    elif yontem == "session/load":
        SID = m["params"]["sessionId"]
        guncelle({"sessionUpdate": "user_message_chunk", "content": {"type": "text", "text": "eski istek"}})
        parca("eski yanıt")
        guncelle({"sessionUpdate": "tool_call", "toolCallId": "eski", "title": "ls", "kind": "execute",
                  "status": "completed", "rawInput": {"command": "ls"}})
        yaz({"jsonrpc": "2.0", "id": mid, "result": {"configOptions": cfg()}})
    elif yontem == "session/set_config_option":
        p = m["params"]
        secenek = next(c for c in cfg() if c["id"] == p["configId"])
        if p["value"] not in [o["value"] for o in secenek["options"]]:
            yaz({"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "Invalid params"}})
        else:
            yaz({"jsonrpc": "2.0", "id": mid, "result": {"configOptions": cfg()}})
    elif yontem == "session/prompt":
        metin = m["params"]["prompt"][0]["text"]
        if senaryo == "metin":
            parca("yanıt: ")
            parca(metin)
            bitir(mid)
        elif senaryo == "onay":
            guncelle({"sessionUpdate": "tool_call", "toolCallId": "call_0", "title": "bash", "kind": "execute",
                      "status": "pending", "locations": [], "rawInput": {}})
            guncelle({"sessionUpdate": "tool_call_update", "toolCallId": "call_0", "status": "in_progress",
                      "kind": "execute", "title": "echo selam > merhaba.txt", "locations": [{"path": "/proje"}],
                      "rawInput": {"command": "echo selam > merhaba.txt", "description": "Selam yaz"}})
            yaz({"jsonrpc": "2.0", "id": istek_no, "method": "session/request_permission", "params": {
                "sessionId": SID, "toolCall": {"toolCallId": "call_0", "title": "echo selam > merhaba.txt",
                                               "kind": "execute", "status": "pending", "locations": [],
                                               "rawInput": {"command": "echo selam > merhaba.txt"}},
                "options": SECENEKLER}})
            bekleyen = (mid, "onay", istek_no)
            istek_no += 1
        elif senaryo == "yaz":
            guncelle({"sessionUpdate": "tool_call", "toolCallId": "call_0", "title": "write", "kind": "edit",
                      "status": "pending", "locations": [], "rawInput": {}})
            guncelle({"sessionUpdate": "tool_call_update", "toolCallId": "call_0", "status": "in_progress",
                      "kind": "edit", "title": "write", "locations": [{"path": "a.txt"}],
                      "rawInput": {"filePath": "a.txt", "content": "hi\n"}})
            yaz({"jsonrpc": "2.0", "id": istek_no, "method": "session/request_permission", "params": {
                "sessionId": SID, "toolCall": {"toolCallId": "call_0", "title": "/proje/a.txt", "kind": "edit",
                                               "status": "pending", "locations": [{"path": "/proje/a.txt"}],
                                               "rawInput": {"filepath": "/proje/a.txt", "diff": "+hi"}},
                "options": SECENEKLER}})
            bekleyen = (mid, "onay", istek_no)
            istek_no += 1
        elif senaryo == "mcp":
            guncelle({"sessionUpdate": "tool_call", "toolCallId": "call_0", "title": "isci-studyo_alt_ajan_calistir",
                      "kind": "other", "status": "pending", "locations": [], "rawInput": {}})
            yaz({"jsonrpc": "2.0", "id": istek_no, "method": "session/request_permission", "params": {
                "sessionId": SID, "toolCall": {"toolCallId": "call_0", "title": "isci-studyo_alt_ajan_calistir",
                                               "kind": "other", "status": "pending", "locations": [], "rawInput": {}},
                "options": SECENEKLER}})
            bekleyen = (mid, "onay", istek_no)
            istek_no += 1
        elif senaryo == "uzun":
            parca("basladi")
            bekleyen = (mid, "uzun", None)
    elif yontem == "session/cancel" and bekleyen and bekleyen[1] == "uzun":
        bitir(bekleyen[0], "cancelled")
        bekleyen = None
    elif yontem is None and bekleyen and bekleyen[1] == "onay" and mid == bekleyen[2]:
        secim = m.get("result", {}).get("outcome", {}).get("optionId")
        u = {"sessionUpdate": "tool_call_update", "toolCallId": "call_0", "status": "completed" if secim == "once"
             else "failed", "rawOutput": {"output": "tamam"} if secim == "once" else {"error": "rejected"}}
        guncelle(u)
        parca("secim=" + str(secim))
        bitir(bekleyen[0])
        bekleyen = None
