#!/usr/bin/env python3
"""Sahte Claude CLI (stream-json + stdio onay). Gerçek kayıttaki alan adlarını kullanır.

FAKE_LOG: argv ve alınan her satır JSON olarak eklenir. FAKE_SENARYO: metin | onay | kota | uzun | cokus.
"""
import json
import os
import sys
import threading
import time

LOG = os.environ.get("FAKE_LOG")
SENARYO = os.environ.get("FAKE_SENARYO", "metin")
SID = "sahte-oturum-1"
_yaz_kilit = threading.Lock()
_onay_cevap = {}
_onay_olay = threading.Event()
_durdur = threading.Event()


def gunluk(kayit):
    if LOG:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


def gonder(o):
    ham = (json.dumps(o, ensure_ascii=False) + "\n").encode("utf-8")
    with _yaz_kilit:
        sys.stdout.buffer.write(ham)
        sys.stdout.buffer.flush()


def delta(metin):
    gonder({"type": "stream_event", "event": {"type": "content_block_delta", "index": 0,
                                              "delta": {"type": "text_delta", "text": metin}},
            "session_id": SID})


def sonuc(metin, hata=False, subtype="success"):
    gonder({"type": "result", "subtype": subtype, "is_error": hata, "result": metin, "session_id": SID,
            "usage": {"input_tokens": 4, "output_tokens": 10}})


def tur(mesaj):
    gonder({"type": "system", "subtype": "init", "session_id": SID, "cwd": os.getcwd(),
            "model": "sahte", "permissionMode": "default"})
    if SENARYO == "metin":
        delta("mer")
        delta("haba")
        gonder({"type": "assistant", "message": {"role": "assistant",
                                                  "content": [{"type": "text", "text": "merhaba"}]}})
        sonuc("merhaba")
    elif SENARYO == "onay":
        girdi = {"file_path": os.path.join(os.getcwd(), "merhaba.txt"), "content": "selam"}
        gonder({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_1", "name": "Write", "input": girdi}]}})
        gonder({"type": "control_request", "request_id": "onay-1",
                "request": {"subtype": "can_use_tool", "tool_name": "Write", "display_name": "Write",
                            "input": girdi, "description": "merhaba.txt", "tool_use_id": "toolu_1"}})
        _onay_olay.wait(10)
        karar = _onay_cevap.get("onay-1", {})
        if karar.get("behavior") == "allow":
            with open(girdi["file_path"], "w", encoding="utf-8") as f:
                f.write(girdi["content"])
            gonder({"type": "user", "message": {"role": "user", "content": [
                {"tool_use_id": "toolu_1", "type": "tool_result", "content": "File created"}]}})
        else:
            gonder({"type": "user", "message": {"role": "user", "content": [
                {"tool_use_id": "toolu_1", "type": "tool_result", "is_error": True,
                 "content": "reddedildi"}]}})
        sonuc("tamam")
    elif SENARYO == "kota":
        gonder({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
            "five_hour": {"utilization": 1.0, "resetsAt": 1797245400},
            "seven_day": {"utilization": 0.5, "resetsAt": 1797238800}}}})
        sonuc("rate_limit: usage limit reached", hata=True, subtype="error_during_execution")
    elif SENARYO == "cokus":  # tur ortasında süreç ölür: result satırı hiç gelmez
        delta("yarı")
        sys.stderr.write("sahte claude çöktü\n")
        sys.stderr.flush()
        os._exit(3)
    elif SENARYO == "uzun":
        i = 0
        while not _durdur.is_set() and i < 600:
            delta(f"p{i} ")
            i += 1
            time.sleep(0.05)
        sonuc("durduruldu", hata=True, subtype="error_during_execution")


def main():
    gunluk({"argv": sys.argv[1:], "cwd": os.getcwd()})
    for ham in iter(sys.stdin.buffer.readline, b""):
        satir = ham.decode("utf-8", errors="replace").strip()
        if not satir:
            continue
        gunluk({"alinan": json.loads(satir)})
        o = json.loads(satir)
        if o.get("type") == "control_request":
            alt = o["request"]["subtype"]
            if alt == "interrupt":
                _durdur.set()
            gonder({"type": "control_response", "response": {"subtype": "success",
                                                              "request_id": o["request_id"], "response": {}}})
        elif o.get("type") == "control_response":
            _onay_cevap[o["response"]["request_id"]] = o["response"]["response"]
            _onay_olay.set()
        elif o.get("type") == "user":
            threading.Thread(target=tur, args=(o["message"]["content"],), daemon=True).start()


if __name__ == "__main__":
    main()
