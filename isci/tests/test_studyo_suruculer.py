"""Stüdyo sürücü tabanı: olay modeli, alt süreç (UTF-8, ağaç kapatma), hata sınıflandırma."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"

if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import olaylar  # noqa: E402
from studyo.surec import AltSurec, isci_yonet  # noqa: E402
from studyo.surucu import Surucu, SurucuHatasi, hata_siniflandir, surucu_olustur  # noqa: E402


def _canli(pid: int) -> bool:
    if os.name == "nt":  # Windows'ta os.kill(pid, 0) süreci sonlandırır / WinError 87 verir
        import ctypes
        k32 = ctypes.windll.kernel32
        tutamak = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not tutamak:
            return False
        try:
            kod = ctypes.c_ulong()
            if not k32.GetExitCodeProcess(tutamak, ctypes.byref(kod)):
                return False
            return kod.value == 259  # STILL_ACTIVE
        finally:
            k32.CloseHandle(tutamak)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # zombi sayılmaz
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True


class OlayTesti(unittest.TestCase):
    def test_olay_dogrulama(self):
        ornekler = [
            olaylar.metin_parca("merhaba"),
            olaylar.metin("tam", "ara"),
            olaylar.metin("tam"),
            olaylar.arac("k1", "komut", "ls", "basladi"),
            olaylar.arac("k2", "yaz", "a.txt", "bitti", girdi={"x": 1}, cikti="ok", dosyalar=["a.txt"]),
            olaylar.onay_iste("o1", "komut", "rm", "ayrıntı", ["izin", "red"]),
            olaylar.kota("claude", bes_saat={"kullanilan": 40, "sifirlanma": 1700000000}),
            olaylar.model_oturumu("abc"),
            olaylar.tur_bitti("tamam", kullanim={"girdi": 1}),
            olaylar.tur_bitti("hata", hata_turu="kota", mesaj="x"),
            olaylar.hata("yok", "kurulu_degil"),
        ]
        for o in ornekler:
            olaylar.dogrula(o)
        self.assertEqual(olaylar.metin("a")["asama"], "yanit")
        self.assertEqual(olaylar.arac("k", "oku", "o", "basladi")["tur"], "arac")

    def test_olay_gecersiz(self):
        with self.assertRaises(ValueError):
            olaylar.dogrula({"tur": "x"})
        with self.assertRaises(ValueError):
            olaylar.dogrula({"tur": "metin"})  # zorunlu alan eksik
        with self.assertRaises(ValueError):
            olaylar.dogrula({"tur": "arac", "kimlik": "1", "ad": "uydurma", "ozet": "", "durum": "basladi"})
        with self.assertRaises(ValueError):
            olaylar.dogrula({"tur": "tur_bitti", "durum": "belki"})
        with self.assertRaises(ValueError):
            olaylar.dogrula("metin_parca")

    def test_kurucu_gecersiz_deger(self):
        with self.assertRaises(ValueError):
            olaylar.arac("k", "uydurma", "o", "basladi")
        with self.assertRaises(ValueError):
            olaylar.tur_bitti("hata", hata_turu="bilinmeyen")
        with self.assertRaises(ValueError):
            olaylar.onay_iste("o", "komut", "r", "a", ["yok"])


class AltSurecTesti(unittest.TestCase):
    def test_alt_surec_utf8(self):
        kod = "import sys; sys.stdout.write(sys.stdin.readline())"
        s = AltSurec([sys.executable, "-c", kod], cwd=tempfile.gettempdir())
        s.baslat()
        try:
            s.yaz_satir("İş 🎬 Ali Veli\\İşler")
            self.assertEqual(list(s.satirlar()), ["İş 🎬 Ali Veli\\İşler"])
        finally:
            s.kapat()

    def test_ortam_utf8(self):
        kod = "import os; print(os.environ.get('PYTHONUTF8'), os.environ.get('PYTHONIOENCODING'), os.environ.get('EK'))"
        s = AltSurec([sys.executable, "-c", kod], cwd=tempfile.gettempdir(), ortam_ek={"EK": "değer"})
        s.baslat()
        try:
            self.assertEqual(list(s.satirlar()), ["1 utf-8 değer"])
        finally:
            s.kapat()

    def test_stderr_son(self):
        kod = "import sys; sys.stderr.write('x'*50 + 'SON')"
        s = AltSurec([sys.executable, "-c", kod], cwd=tempfile.gettempdir())
        s.baslat()
        try:
            list(s.satirlar())
            deneme = 0
            while "SON" not in s.stderr_son(10) and deneme < 50:
                time.sleep(0.05)
                deneme += 1
            self.assertEqual(s.stderr_son(10), "xxxxxxx" + "SON")
        finally:
            s.kapat()

    def test_program_yok(self):
        with self.assertRaises(SurucuHatasi) as c:
            AltSurec(["yok-boyle-bir-program"], cwd=tempfile.gettempdir()).baslat()
        self.assertEqual(c.exception.hata_turu, "kurulu_degil")

    def test_kapat_agac(self):
        with tempfile.TemporaryDirectory() as d:
            pid_dosyasi = Path(d) / "torun.pid"
            kod = (
                "import subprocess, sys, time\n"
                "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                f"open({str(pid_dosyasi)!r}, 'w').write(str(p.pid))\n"
                "time.sleep(60)\n"
            )
            s = AltSurec([sys.executable, "-c", kod], cwd=d)
            s.baslat()
            for _ in range(100):
                if pid_dosyasi.exists() and pid_dosyasi.read_text():
                    break
                time.sleep(0.05)
            torun = int(pid_dosyasi.read_text())
            self.assertTrue(_canli(torun))
            s.kapat()
            for _ in range(100):
                if not _canli(torun):
                    break
                time.sleep(0.05)
            self.assertFalse(_canli(torun), "torun süreç kapat() sonrası yaşıyor")

    def test_isci_yonet_onbellekli(self):
        m = isci_yonet()
        self.assertIs(m, isci_yonet())
        self.assertTrue(callable(m.cocuk_ortami) and callable(m.gizle) and callable(m.surec_oldur))


class SurucuTabaniTesti(unittest.TestCase):
    def test_taban_soyut(self):
        s = Surucu(cwd=".", mod="plan", onsoz="", olay=lambda o: None)
        for ad, args in [("baslat", ()), ("gonder", ("a",)), ("onay_cevapla", ("k", "izin")),
                         ("durdur", ()), ("mod_degistir", ("onayli",)), ("kapat", ())]:
            with self.assertRaises(NotImplementedError):
                getattr(s, ad)(*args)

    def test_gecersiz_mod(self):
        with self.assertRaises(ValueError):
            Surucu(cwd=".", mod="tehlikeli", onsoz="", olay=lambda o: None)

    def test_fabrika_bilinmeyen_model(self):
        with self.assertRaises(ValueError):
            surucu_olustur("gpt", cwd=".", mod="plan", onsoz="", olay=lambda o: None)

    def test_hata_sinifi(self):
        e = SurucuHatasi("giris", "oturum yok")
        self.assertEqual((e.hata_turu, str(e)), ("giris", "oturum yok"))


class HataSiniflandirTesti(unittest.TestCase):
    def test_siniflar(self):
        for metin, beklenen in [
            ("Rate limit reached", "kota"),
            ("You hit your usage limit", "kota"),
            ("quota exceeded", "kota"),
            ("HTTP 429 Too Many Requests", "kota"),
            ("Please login first", "giris"),
            ("Not logged in", "giris"),
            ("401 Unauthorized", "giris"),
            ("403 Forbidden", "giris"),
            ("getaddrinfo ENOTFOUND api.x", "ag"),
            ("ECONNRESET", "ag"),
            ("network unreachable", "ag"),
            ("request timed out", "ag"),
            ("beklenmeyen bir şey", "diger"),
            ("", "diger"),
        ]:
            with self.subTest(metin=metin):
                self.assertEqual(hata_siniflandir(metin), beklenen)

    def test_sira_ve_buyuk_kucuk(self):
        # kota, giriş'ten önce denetlenir
        self.assertEqual(hata_siniflandir("429 after auth"), "kota")
        self.assertEqual(hata_siniflandir("RATELIMIT"), "kota")
        self.assertEqual(hata_siniflandir("enotfound"), "ag")
        self.assertEqual(hata_siniflandir("auth failed, network down"), "giris")


if __name__ == "__main__":
    unittest.main()
