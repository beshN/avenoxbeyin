"""Stüdyo servis protokolü: satır-JSON çerçeve, yöntem kaydı, UTF-8 gidiş dönüş, süreç olarak çalışma."""
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
SERVIS = PAKET / "studyo" / "servis.py"

if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo.protokol import HataYanit, Servis  # noqa: E402


def kur():
    yazilan = []
    servis = Servis(yazilan.append)
    return servis, yazilan


class ProtokolTesti(unittest.TestCase):
    def test_istek_yanit(self):
        servis, yazilan = kur()
        servis.kaydet("topla", lambda p: p["a"] + p["b"])
        servis.isle('{"id":1,"yontem":"topla","params":{"a":2,"b":3}}')
        self.assertEqual(len(yazilan), 1)
        self.assertEqual(json.loads(yazilan[0]), {"id": 1, "sonuc": 5})

    def test_bilinmeyen_yontem(self):
        servis, yazilan = kur()
        servis.isle('{"id":"a","yontem":"yok","params":{}}')
        yanit = json.loads(yazilan[0])
        self.assertEqual(yanit["id"], "a")
        self.assertEqual(yanit["hata"]["kod"], "bilinmeyen_yontem")

    def test_bozuk_json(self):
        servis, yazilan = kur()
        servis.isle("{")
        yanit = json.loads(yazilan[0])
        self.assertIsNone(yanit["id"])
        self.assertEqual(yanit["hata"]["kod"], "bozuk_istek")

    def test_hata_yanit(self):
        servis, yazilan = kur()

        def yok(_p):
            raise HataYanit("yok", "x")

        def bozuk(_p):
            raise ValueError("beklenmedik")

        servis.kaydet("yok", yok)
        servis.kaydet("bozuk", bozuk)
        servis.isle('{"id":7,"yontem":"yok","params":{}}')
        with redirect_stderr(io.StringIO()):
            servis.isle('{"id":8,"yontem":"bozuk","params":{}}')
        self.assertEqual(json.loads(yazilan[0]), {"id": 7, "hata": {"kod": "yok", "mesaj": "x"}})
        yanit = json.loads(yazilan[1])
        self.assertEqual(yanit["id"], 8)
        self.assertEqual(yanit["hata"]["kod"], "ic_hata")

    def test_utf8_gidis_donus(self):
        servis, yazilan = kur()
        servis.kaydet("yanki", lambda p: p)
        metin = "İşçi 🎬 C:\\Users\\Ali Veli\\İşler"
        servis.isle(json.dumps({"id": 1, "yontem": "yanki", "params": {"m": metin}}, ensure_ascii=False))
        self.assertEqual(json.loads(yazilan[0])["sonuc"]["m"], metin)

    def test_olay_yayinla(self):
        servis, yazilan = kur()
        servis.yayinla("deneme", {"a": "İ🎬"})
        self.assertEqual(json.loads(yazilan[0]), {"olay": "deneme", "veri": {"a": "İ🎬"}})

    def test_cok_derin_json(self):
        servis, yazilan = kur()
        servis.isle("[" * 200000)
        self.assertEqual(json.loads(yazilan[0])["hata"]["kod"], "bozuk_istek")

    def test_yazma_hatasi_tekrar_denenmez(self):
        cagri = []

        def yaz(satir):
            cagri.append(satir)
            raise OSError("boru kapandi")

        servis = Servis(yaz)
        servis.kaydet("a", lambda p: 1)
        with self.assertRaises(OSError):
            servis.isle('{"id":1,"yontem":"a","params":{}}')
        self.assertEqual(len(cagri), 1)

    def test_es_zamanli_yayinla(self):
        servis, yazilan = kur()

        def is_parcacigi(n):
            for i in range(50):
                servis.yayinla("o", {"n": n, "i": i, "m": "İ🎬" * 20})

        ipler = [threading.Thread(target=is_parcacigi, args=(n,)) for n in range(8)]
        for t in ipler:
            t.start()
        for t in ipler:
            t.join()
        self.assertEqual(len(yazilan), 400)
        for satir in yazilan:
            self.assertEqual(json.loads(satir)["olay"], "o")

    def test_gecersiz_utf8_servisi_oldurmez(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            p = subprocess.Popen(
                [sys.executable, str(SERVIS)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, cwd=tmp,
            )
            try:
                p.stdout.readline()
                p.stdin.write(b'{"id":1,"yontem":"servis.ping","params":{"x":"\xff"}}\n')
                p.stdin.write(b'\xff\xfe\n')
                p.stdin.write(b'{"id":2,"yontem":"servis.ping","params":{}}\n')
                p.stdin.flush()
                ilk = json.loads(p.stdout.readline().decode("utf-8"))
                self.assertEqual(ilk, {"id": 1, "sonuc": {"tamam": True}})
                self.assertEqual(json.loads(p.stdout.readline().decode("utf-8"))["hata"]["kod"], "bozuk_istek")
                son = p.stdout.readline()
                self.assertEqual(json.loads(son.decode("utf-8")), {"id": 2, "sonuc": {"tamam": True}})
                self.assertNotIn(b"\r", son)
                p.stdin.close()
                self.assertEqual(p.wait(timeout=10), 0)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                p.stdout.close()
                p.stderr.close()

    def test_servis_sureci(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            p = subprocess.Popen(
                [sys.executable, str(SERVIS)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, cwd=tmp,
            )
            try:
                ilk = json.loads(p.stdout.readline().decode("utf-8"))
                self.assertEqual(ilk["olay"], "servis.hazir")
                self.assertIn("surum", ilk["veri"])
                self.assertRegex(ilk["veri"]["python"], r"^3\.\d+\.\d+")
                p.stdin.write('{"id":1,"yontem":"servis.ping","params":{}}\n'.encode("utf-8"))
                p.stdin.flush()
                self.assertEqual(json.loads(p.stdout.readline().decode("utf-8")), {"id": 1, "sonuc": {"tamam": True}})
                p.stdin.close()
                self.assertEqual(p.wait(timeout=10), 0)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                p.stdout.close()
                p.stderr.close()


if __name__ == "__main__":
    unittest.main()
