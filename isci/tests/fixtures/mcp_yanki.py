"""Küçük stdlib MCP sunucusu (stdio, satır başına JSON-RPC): `yanki {metin}` ve `uyu {sn}` araçları.
Canlı CLI doğrulaması ve testler içindir. ISCI_YANKI_KAYIT ayarlıysa aldığı ortam değişkenini oraya yazar."""
import json
import os
import sys
import time

ARACLAR = [
    {"name": "yanki", "description": "Verilen metni aynen geri döndürür.",
     "inputSchema": {"type": "object", "properties": {"metin": {"type": "string"}}, "required": ["metin"]}},
    {"name": "uyu", "description": "Verilen saniye kadar bekler, sonra 'uyandi' döner.",
     "inputSchema": {"type": "object", "properties": {"sn": {"type": "number"}}, "required": ["sn"]}},
]


def yaz(o):
    sys.stdout.write(json.dumps(o, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    kayit = os.environ.get("ISCI_YANKI_KAYIT")
    if kayit:
        with open(kayit, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ISCI_YANKI_DEGER": os.environ.get("ISCI_YANKI_DEGER")}) + "\n")
    for satir in sys.stdin:
        satir = satir.strip()
        if not satir:
            continue
        m = json.loads(satir)
        yontem, i = m.get("method"), m.get("id")
        if i is None:
            continue
        if yontem == "initialize":
            yaz({"jsonrpc": "2.0", "id": i, "result": {
                "protocolVersion": (m.get("params") or {}).get("protocolVersion") or "2025-06-18",
                "capabilities": {"tools": {}}, "serverInfo": {"name": "yanki", "version": "1"}}})
        elif yontem == "tools/list":
            yaz({"jsonrpc": "2.0", "id": i, "result": {"tools": ARACLAR}})
        elif yontem == "tools/call":
            p = m.get("params") or {}
            a = p.get("arguments") or {}
            if p.get("name") == "uyu":
                time.sleep(float(a.get("sn", 0)))
                metin = "uyandi"
            else:
                metin = f"yanki: {a.get('metin', '')}"
            yaz({"jsonrpc": "2.0", "id": i, "result": {"content": [{"type": "text", "text": metin}], "isError": False}})
        elif yontem == "ping":
            yaz({"jsonrpc": "2.0", "id": i, "result": {}})
        else:
            yaz({"jsonrpc": "2.0", "id": i, "error": {"code": -32601, "message": "yok"}})


if __name__ == "__main__":
    main()
