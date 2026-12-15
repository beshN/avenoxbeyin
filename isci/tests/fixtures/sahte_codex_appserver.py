"""Sahte `codex app-server` (JSON-RPC, satır başına bir JSON). Kullanım:
python sahte_codex_appserver.py SENARYO [GUNLUK_DOSYASI]
Senaryolar: metin, onay, kota, uzun, giris (thread/start hata döner).
Gelen her istek/yanıt GUNLUK_DOSYASI'na JSONL olarak yazılır."""
import json
import os
import sys
import threading
import time

SENARYO = sys.argv[1] if len(sys.argv) > 1 else "metin"
GUNLUK = sys.argv[2] if len(sys.argv) > 2 else None
KILIT = threading.Lock()
THREAD = "th-1"
TUR = "tur-1"
durum = {"sayac": 0, "bekleyen": None, "durduruldu": threading.Event()}


def yaz(o):
    with KILIT:
        sys.stdout.write(json.dumps(o, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def gunluk(o):
    if GUNLUK:
        with open(GUNLUK, "a", encoding="utf-8") as f:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")


def bildir(yontem, params):
    yaz({"method": yontem, "params": params})


def kota_bildirimi(yuzde):
    return {"rateLimits": {"limitId": "codex", "primary": {"usedPercent": yuzde, "windowDurationMins": 300, "resetsAt": 1797247817},
                           "secondary": {"usedPercent": 12, "windowDurationMins": 10080, "resetsAt": 1797785119}}}


def ajan_mesaji(kimlik, metin, faz, parcali=True):
    oge = {"type": "agentMessage", "id": kimlik, "text": "", "phase": faz}
    bildir("item/started", {"item": oge, "threadId": THREAD, "turnId": TUR})
    if parcali:
        for p in (metin[:3], metin[3:]):
            if p:
                bildir("item/agentMessage/delta", {"threadId": THREAD, "turnId": TUR, "itemId": kimlik, "delta": p})
    bildir("item/completed", {"item": {**oge, "text": metin}, "threadId": THREAD, "turnId": TUR})


def tur_bitir(durum_adi, hata=None):
    bildir("turn/completed", {"threadId": THREAD, "turn": {"id": TUR, "status": durum_adi, "error": hata, "items": []}})


def tur_calistir(metin):
    bildir("turn/started", {"threadId": THREAD, "turn": {"id": TUR, "status": "inProgress"}})
    if SENARYO == "metin":
        ajan_mesaji("m1", "Komut çalışıyorum 🎬", "commentary")
        ajan_mesaji("m2", "Yanıt: " + metin, "final_answer")
        bildir("account/rateLimits/updated", kota_bildirimi(3))
        tur_bitir("completed")
    elif SENARYO == "onay":
        ajan_mesaji("m1", "Komutu çalıştırıyorum.", "commentary")
        oge = {"type": "commandExecution", "id": "exec-1", "command": "/bin/bash -lc 'echo selam > merhaba.txt'",
               "cwd": os.getcwd(), "status": "inProgress", "aggregatedOutput": None}
        bildir("item/started", {"item": oge, "threadId": THREAD, "turnId": TUR})
        durum["bekleyen"] = 77
        yaz({"method": "item/commandExecution/requestApproval", "id": 77,
             "params": {"kind": "command", "threadId": THREAD, "turnId": TUR, "itemId": "exec-1",
                        "command": oge["command"], "cwd": oge["cwd"],
                        "availableDecisions": ["accept", "cancel"]}})
    elif SENARYO == "kota":
        bildir("account/rateLimits/updated", kota_bildirimi(100))
        tur_bitir("failed", {"message": "You've hit your usage limit.", "codexErrorInfo": "usageLimitExceeded"})
    elif SENARYO == "uzun":
        ajan_mesaji("m1", "uzun basladi", "commentary", parcali=False)
        for _ in range(200):
            if durum["durduruldu"].wait(0.05):
                tur_bitir("interrupted")
                return
        tur_bitir("completed")


def onay_sonrasi(karar):
    exec_oge = {"type": "commandExecution", "id": "exec-1", "command": "/bin/bash -lc 'echo selam > merhaba.txt'",
                "status": "completed" if karar == "accept" else "declined", "aggregatedOutput": "ok\n", "exitCode": 0}
    if karar in ("accept", "acceptForSession"):
        with open("merhaba.txt", "w", encoding="utf-8") as f:
            f.write("selam\n")
    bildir("item/completed", {"item": exec_oge, "threadId": THREAD, "turnId": TUR})
    ajan_mesaji("m2", "tamam", "final_answer")
    bildir("account/rateLimits/updated", kota_bildirimi(4))
    tur_bitir("completed")


def isle(m):
    gunluk(m)
    if "method" not in m:  # istemcinin yanıtı
        if m.get("id") == durum["bekleyen"]:
            onay_sonrasi(m["result"]["decision"])
        return
    y, i, p = m["method"], m.get("id"), m.get("params") or {}
    if y == "initialize":
        yaz({"id": i, "result": {"userAgent": "sahte/0", "codexHome": "/x"}})
    elif y in ("thread/start", "thread/resume"):
        if SENARYO == "giris":
            yaz({"id": i, "error": {"code": -32000, "message": "401 Unauthorized: not logged in"}})
            return
        kimlik = p.get("threadId", THREAD)
        yaz({"id": i, "result": {"thread": {"id": kimlik}}})
    elif y == "turn/start":
        yaz({"id": i, "result": {"turn": {"id": TUR, "status": "inProgress"}}})
        metin = "".join(x.get("text", "") for x in p.get("input", []))
        threading.Thread(target=tur_calistir, args=(metin,), daemon=True).start()
    elif y == "turn/interrupt":
        yaz({"id": i, "result": {}})
        durum["durduruldu"].set()
    elif y == "account/rateLimits/read":
        yaz({"id": i, "result": {"rateLimits": kota_bildirimi(4)["rateLimits"]}})


def main():
    for ham in sys.stdin:
        ham = ham.strip()
        if ham:
            isle(json.loads(ham))


main()
