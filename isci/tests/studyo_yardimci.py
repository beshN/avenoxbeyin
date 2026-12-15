"""Stüdyo testleri için ortak kurulum: sahte sürücü, fabrika, `kur()` ve `olay_tetikle()`.

Dalga 2 testleri `from tests.studyo_yardimci import SahteSurucu, fabrika, kur, olay_tetikle` kullanır.
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_KOK = Path(__file__).resolve().parents[1]
_PAKET = _KOK / "src" / "isci"
if str(_PAKET) not in sys.path:
    sys.path.insert(0, str(_PAKET))

from studyo.eklentiler import EkBaglam  # noqa: E402
from studyo.isler import IsDeposu  # noqa: E402
from studyo.kota import Kota  # noqa: E402
from studyo.oturum import OturumYoneticisi  # noqa: E402
from studyo.protokol import Servis  # noqa: E402
from studyo.surucu import Surucu  # noqa: E402


class SahteSurucu(Surucu):
    ornekler: list = []
    baslat_hatasi = None

    def __init__(self, **kw):
        super().__init__(**kw)
        self.gonderilen, self.cevaplar, self.modlar = [], [], []
        self.durduruldu = self.kapatildi = False
        self.model_adi = None
        SahteSurucu.ornekler.append(self)

    def baslat(self):
        if SahteSurucu.baslat_hatasi:
            raise SahteSurucu.baslat_hatasi

    def gonder(self, metin):
        self.gonderilen.append(metin)

    def onay_cevapla(self, kimlik, karar):
        self.cevaplar.append((kimlik, karar))

    def durdur(self):
        self.durduruldu = True

    def mod_degistir(self, mod):
        self.modlar.append(mod)
        self.mod = mod

    def kapat(self):
        self.kapatildi = True

    def olay_uret(self, olay: dict) -> None:
        """Sürücüden geliyormuş gibi olay tetikler."""
        self.olay(olay)


def fabrika(model, **kw):
    s = SahteSurucu(**kw)
    s.model_adi = model
    return s


def kur(test: unittest.TestCase, *, tur: str = "uretim", fabrika=fabrika) -> SimpleNamespace:
    """Geçici KOK, bir iş, OturumYoneticisi ve EkBaglam kurar; temizliği teste ekler."""
    kok = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, kok, True)
    klasor = kok / "Proje Ali"
    klasor.mkdir()
    SahteSurucu.ornekler = []
    SahteSurucu.baslat_hatasi = None
    depo = IsDeposu(kok)
    is_ = depo.olustur(ad="Deneme", tur=tur, klasor=str(klasor), test_komutu="npm test",
                       izinli_komutlar=["make"])
    yayinlar: list = []
    cikti: list = []
    yonetici = OturumYoneticisi(kok, depo, lambda ad, veri: yayinlar.append((ad, veri)),
                                surucu_fabrikasi=fabrika)
    servis = Servis(cikti.append)
    sahte_ortam = {"modeller": {m: {"kurulu": True, "surum": "1.0", "giris": True}
                                for m in ("claude", "codex", "agy")}, "kasa": None, "surum": "test"}
    ctx = EkBaglam(servis=servis, yonetici=yonetici, depo=depo, kok=kok, kota=Kota(kok),
                   yayinla=yonetici.yayinla, ortam_oku=lambda: sahte_ortam)
    return SimpleNamespace(kok=kok, depo=depo, is_=is_, yonetici=yonetici, yayinlar=yayinlar,
                           ctx=ctx, servis=servis, cikti=cikti)


def olay_tetikle(ortam, oturum: str, olay: dict) -> None:
    """Açık oturumun sürücüsünden `olay` geliyormuş gibi işler."""
    ortam.yonetici._acik[oturum].surucu.olay_uret(olay)
