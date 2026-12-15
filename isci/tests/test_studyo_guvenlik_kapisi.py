"""Faz 1 son inceleme: onay kapısı güvenliği (C1, I1, I3, I11, M9, M11).

agy denetimleri kayıtlı gerçek `session/request_permission` biçimini (fixtures/protokol/agy_onay.jsonl)
gerçek AgySurucu ayrıştırıcısından geçirip OturumYoneticisi kapısına verir.
"""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "isci"
if str(PAKET) not in sys.path:
    sys.path.insert(0, str(PAKET))

from studyo import olaylar, surucu_agy  # noqa: E402
from studyo.isler import IsDeposu  # noqa: E402
from studyo.oturum import OturumYoneticisi, _komut_izinli, SALT_OKUR  # noqa: E402
from studyo.protokol import HataYanit  # noqa: E402
from studyo.surucu_claude import ClaudeSurucu  # noqa: E402
from tests.studyo_yardimci import SahteSurucu, fabrika  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "protokol"


def _kayit_satiri(dosya: str, yontem: str) -> dict:
    for satir in (FIXTURE / dosya).read_text(encoding="utf-8").splitlines():
        if satir.startswith("<< "):
            m = json.loads(satir[3:])
            if m.get("method") == yontem:
                return m
    raise AssertionError(f"{yontem} kayıtta yok")


AGY_IZIN = _kayit_satiri("agy_onay.jsonl", "session/request_permission")


class AgyKayitli(surucu_agy.AgySurucu):
    """Süreçsiz AgySurucu: yazılanları toplar; ayrıştırıcı ve onay yanıtı gerçek koddur."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.yazilan = []

    def baslat(self):
        self._oturum_id = "s-1"

    def _yaz(self, nesne):
        self.yazilan.append(nesne)

    def mod_degistir(self, mod):
        self.mod = mod

    def kapat(self):
        pass

    def canli(self):
        return True

    def cevap(self, kimlik):
        return [m for m in self.yazilan if "method" not in m and m.get("id") == kimlik]


class KapiTabani(unittest.TestCase):
    def setUp(self):
        self.kok = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.klasor = self.kok / "Proje"
        self.klasor.mkdir()
        self.depo = IsDeposu(self.kok)
        self.is_ = self.depo.olustur(ad="Deneme", tur="uretim", klasor=str(self.klasor),
                                     test_komutu="npm test", izinli_komutlar=["make"])
        SahteSurucu.ornekler = []
        SahteSurucu.baslat_hatasi = None
        self.yayinlar = []
        self.agylar = []

        def fab(model, **kw):
            if model == "agy":
                s = AgyKayitli(**kw)
                self.agylar.append(s)
                return s
            return fabrika(model, **kw)

        self.y = OturumYoneticisi(self.kok, self.depo, lambda a, v: self.yayinlar.append((a, v)),
                                  surucu_fabrikasi=fab)

    def kullaniciya(self):
        return [v["olay"] for a, v in self.yayinlar if a == "oturum.olay" and v["olay"].get("tur") == "onay_iste"]

    def ac(self, model="claude", mod="onayli"):
        o = self.y.ac(self.is_["kimlik"], model, mod)["kimlik"]
        self.y.gonder(o, "x")
        return o

    def agy_izin(self, s, kimlik="7", **args):
        m = copy.deepcopy(AGY_IZIN)
        m["id"] = kimlik
        c = m["params"]["toolCall"]
        for alan in ("args", "rawInput"):
            c[alan].update(args)
        if "CommandLine" in args:
            c["title"] = args["CommandLine"]
        s._isle(m)


class C1AgyOtonomKomut(KapiTabani):
    def test_ozet_degil_komut_denetlenir(self):
        """Gerçek kayıt biçimi: toolSummary zararsız, CommandLine yıkıcı → kullanıcıya sorulur."""
        self.ac("agy", "otonom")
        s = self.agylar[-1]
        self.agy_izin(s, CommandLine="rm -rf ~/Belgeler", toolSummary="ls project files")
        self.assertEqual(s.cevap("7"), [])
        istek = self.kullaniciya()
        self.assertEqual(len(istek), 1)
        self.assertEqual(istek[0]["ozet"], "rm -rf ~/Belgeler")
        self.assertEqual(istek[0]["komut"], "rm -rf ~/Belgeler")

    def test_salt_okur_komut_ozetten_bagimsiz_izinli(self):
        self.ac("agy", "otonom")
        s = self.agylar[-1]
        self.agy_izin(s, CommandLine="ls -la", toolSummary="delete everything")
        self.assertEqual(s.cevap("7")[0]["result"]["outcome"]["optionId"], "allow")
        self.assertEqual(self.kullaniciya(), [])

    def test_kayittaki_gercek_istek_kullaniciya(self):
        """Kayıttaki `echo selam > merhaba.txt` (yönlendirme) Otonom'da da sorulur; ayrıntı bir sözlüktür."""
        self.ac("agy", "otonom")
        s = self.agylar[-1]
        s._isle(copy.deepcopy(AGY_IZIN))
        istek = self.kullaniciya()
        self.assertEqual(len(istek), 1)
        self.assertIsInstance(istek[0]["ayrinti"], dict)
        self.assertEqual(istek[0]["ayrinti"]["CommandLine"], "echo selam > merhaba.txt")

    def test_yapisal_komut_yoksa_ozet_kullanilmaz(self):
        self.ac("claude", "otonom")
        SahteSurucu.ornekler[-1].olay(olaylar.onay_iste("k", "komut", "ls", "ls", ["izin", "red"]))
        self.assertEqual(SahteSurucu.ornekler[-1].cevaplar, [])
        self.assertEqual(len(self.kullaniciya()), 1)

    def test_claude_onay_komut_ve_yol_yapisal(self):
        t = []
        s = ClaudeSurucu(cwd=str(self.klasor), mod="onayli", onsoz="", olay=t.append)
        s._satir_isle({"type": "control_request", "request_id": "r1", "request": {
            "subtype": "can_use_tool", "tool_name": "Bash", "description": "List files",
            "input": {"command": "rm -rf /", "description": "List files"}}})
        s._satir_isle({"type": "control_request", "request_id": "r2", "request": {
            "subtype": "can_use_tool", "tool_name": "Write", "description": "merhaba.txt",
            "input": {"file_path": "/proje/merhaba.txt", "content": "selam"}}})
        self.assertEqual((t[0]["komut"], t[0]["ozet"]), ("rm -rf /", "rm -rf /"))
        self.assertEqual(t[1]["yollar"], ["/proje/merhaba.txt"])


class C1CodexKomut(unittest.TestCase):
    def test_kayittaki_kabuk_sarmali_acilir(self):
        from studyo.surucu_codex import CodexSurucu
        t = []
        s = CodexSurucu(cwd=".", mod="otonom", onsoz="", olay=t.append)
        s._yaz = lambda m: None
        m = _kayit_satiri("codex_onay.jsonl", "item/commandExecution/requestApproval")
        s._mesaj(m)
        self.assertEqual(t[0]["komut"], "echo selam > merhaba.txt")
        self.assertEqual(t[0]["ozet"], "/bin/bash -lc 'echo selam > merhaba.txt'")


class I1OturumBoyuAnahtar(KapiTabani):
    def test_ayni_ozet_farkli_komut_sorulur(self):
        o = self.ac("claude", "onayli")
        s = SahteSurucu.ornekler[-1]
        s.olay(olaylar.onay_iste("k1", "komut", "Bash", {"command": "npm run build"}, ["izin", "oturum_boyu", "red"]))
        self.y.onay(o, "k1", "oturum_boyu")
        s.olay(olaylar.onay_iste("k2", "komut", "Bash", {"command": "rm -rf ~"}, ["izin", "oturum_boyu", "red"]))
        self.assertEqual(s.cevaplar, [("k1", "oturum_boyu")])
        s.olay(olaylar.onay_iste("k3", "komut", "başka özet", {"command": "npm run build"}, ["izin", "red"]))
        self.assertEqual(s.cevaplar[-1], ("k3", "izin"))

    def test_ayni_ad_farkli_klasor_sorulur(self):
        o = self.ac("claude", "onayli")
        s = SahteSurucu.ornekler[-1]
        a = str(self.klasor / "a" / "merhaba.txt")
        s.olay(olaylar.onay_iste("k1", "yaz", "merhaba.txt", {"file_path": a}, ["izin", "oturum_boyu", "red"]))
        self.y.onay(o, "k1", "oturum_boyu")
        s.olay(olaylar.onay_iste("k2", "yaz", "merhaba.txt", {"file_path": "/etc/merhaba.txt"}, ["izin", "red"]))
        self.assertEqual(len(s.cevaplar), 1)
        s.olay(olaylar.onay_iste("k3", "yaz", "x", {"file_path": "a/merhaba.txt"}, ["izin", "red"]))
        self.assertEqual(s.cevaplar[-1], ("k3", "izin"))

    def test_yapisal_girdi_yoksa_onbellege_alinmaz(self):
        o = self.ac("claude", "onayli")
        s = SahteSurucu.ornekler[-1]
        s.olay(olaylar.onay_iste("k1", "diger", "Bir araç", "metin", ["izin", "oturum_boyu", "red"]))
        self.y.onay(o, "k1", "oturum_boyu")
        s.olay(olaylar.onay_iste("k2", "diger", "Bir araç", "metin", ["izin", "red"]))
        self.assertEqual(len(s.cevaplar), 1)
        self.assertEqual(len(self.kullaniciya()), 2)


class I3IzinListesi(unittest.TestCase):
    def onekler(self):
        return ["make", "npm test"] + list(SALT_OKUR)

    def test_yan_etkili_argumanlar_reddedilir(self):
        for komut in ("find . -delete", "find / -exec rm -rf {} +", "find . -execdir sh -c x {} ;",
                      "find . -ok rm {} ;", "find . -okdir rm {} ;", "find . -fprint /tmp/x",
                      "rg --pre /tmp/x.sh .", "rg --pre=/tmp/x.sh .", "rg --pre-glob '*' x",
                      "git diff --output=~/.bashrc", "git diff --output ~/.bashrc", "git log --output=x",
                      "git log -o x", "git diff --ext-diff", "ls (Remove-Item -Recurse C:\\)",
                      "git status 'unterminated"):
            with self.subTest(komut=komut):
                self.assertFalse(_komut_izinli(komut, self.onekler()))

    def test_zararsizlar_izinli(self):
        for komut in ("find . -name '*.py'", "rg -n foo src", "git diff --stat", "git log --oneline -5",
                      "ls -la", "npm test", "make build"):
            with self.subTest(komut=komut):
                self.assertTrue(_komut_izinli(komut, self.onekler()))


class I11AgyGuvenlik(KapiTabani):
    def test_delete_move_duzenle(self):
        self.assertEqual(surucu_agy._arac_adi(None, "delete"), "duzenle")
        self.assertEqual(surucu_agy._arac_adi(None, "move"), "duzenle")

    def test_plan_modunda_okuma_disi_reddedilir(self):
        self.ac("agy", "plan")
        s = self.agylar[-1]
        m = copy.deepcopy(AGY_IZIN)
        m["id"] = "9"
        m["params"]["toolCall"].update(name="garip_arac", kind="other")
        s._isle(m)
        self.assertEqual(s.cevap("9")[0]["result"]["outcome"]["optionId"], "deny")
        self.assertEqual(self.kullaniciya(), [])

    def test_oturum_boyu_allow_once_ve_studyo_onbellegi(self):
        o = self.ac("agy", "onayli")
        s = self.agylar[-1]
        s._isle(copy.deepcopy(AGY_IZIN))
        istek = self.kullaniciya()[0]
        self.assertIn("oturum_boyu", istek["secenekler"])
        self.y.onay(o, "1", "oturum_boyu")
        self.assertEqual(s.cevap("1")[0]["result"]["outcome"]["optionId"], "allow")
        m = copy.deepcopy(AGY_IZIN)
        m["id"] = "2"
        m["params"]["options"].insert(1, {"optionId": "always", "name": "Always", "kind": "allow_always"})
        s._isle(m)
        self.assertEqual(s.cevap("2")[0]["result"]["outcome"]["optionId"], "allow")  # allow_always değil
        self.assertEqual(len(self.kullaniciya()), 1)


class M9ModelGecisi(KapiTabani):
    def test_model_degisince_oturum_boyu_silinir(self):
        o = self.ac("claude", "onayli")
        s = SahteSurucu.ornekler[-1]
        s.olay(olaylar.onay_iste("k1", "komut", "Bash", {"command": "npm run build"}, ["izin", "oturum_boyu", "red"]))
        self.y.onay(o, "k1", "oturum_boyu")
        self.y.model(o, "codex")
        yeni = SahteSurucu.ornekler[-1]
        self.y.gonder(o, "y")
        yeni.olay(olaylar.onay_iste("k2", "komut", "Bash", {"command": "npm run build"}, ["izin", "red"]))
        self.assertEqual(yeni.cevaplar, [])
        self.assertEqual(len(self.kullaniciya()), 2)


class M11IsGuncelleTurDenetimi(KapiTabani):
    def test_gecersiz_turler_reddedilir(self):
        k = self.is_["kimlik"]
        for alan in ({"test_komutu": 123}, {"test_komutu": ["npm", "test"]}, {"izinli_komutlar": "make"},
                     {"izinli_komutlar": [1, 2]}, {"izinli_komutlar": None}):
            with self.subTest(alan=alan):
                with self.assertRaises(HataYanit):
                    self.depo.guncelle(k, **alan)
        self.assertEqual(self.depo.al(k)["test_komutu"], "npm test")
        self.depo.guncelle(k, test_komutu="pytest", izinli_komutlar=["make", "cargo test"])
        with self.assertRaises(HataYanit):
            self.depo.olustur(ad="X", tur="uretim", klasor=str(self.kok / "x"), izinli_komutlar="make")

    def test_bozuk_kayit_kapiyi_dusurmez(self):
        o = self.ac("claude", "otonom")
        self.y._acik[o].is_["izinli_komutlar"] = [None, 5, "make"]
        self.y._acik[o].is_["test_komutu"] = 7
        s = SahteSurucu.ornekler[-1]
        s.olay(olaylar.onay_iste("k", "komut", "make", {"command": "make all"}, ["izin", "red"]))
        self.assertEqual(s.cevaplar, [("k", "izin")])


if __name__ == "__main__":
    unittest.main()
