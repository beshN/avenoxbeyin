"""OpenCode sağlayıcısı: seçilebilir model tablosu, yerel API anahtarı deposu ve kurulum durumu.

Anahtar depoda (repo) ya da günlükte asla tutulmaz: kullanıcının makinesinde <KOK>/studyo/opencode.json
(POSIX'te 0600) dosyasındadır. Sürücü onu OpenCode'a yalnız ortam değişkeniyle (OPENCODE_API_KEY) verir;
yanıtlarda yalnız "kayıtlı mı" bilgisi döner.
"""
import json
import os
import re
import subprocess
from pathlib import Path

# OpenCode'un kendi sağlayıcısı ("OpenCode Go" aboneliği) üzerinden seçilebilir modeller. Sıra önemli: ilki
# varsayılandır. Kimlikler `opencode models` (1.19.6) çıktısıyla doğrulandı; GLM-5.4 o sürümün model listesinde
# henüz yoktu (models.dev güncellemesiyle gelir): en iyi kanıta göre `opencode-go/glm-5.4` kullanılır.
MODELLER = (
    {"kimlik": "opencode-go/glm-5.3", "ad": "GLM-5.3", "etiket": "Varsayılan · Günlük İşçi",
     "aciklama": "Aylık $200 tavanıyla ortak kotayı en verimli kullanan, araç çağrısı güçlü ana model."},
    {"kimlik": "opencode-go/kimi-k3.1-pro", "ad": "Kimi K3.1 Pro", "etiket": "Ağır Ajan · Büyük Proje",
     "aciklama": "Zorlu terminal/kodlama işleri ve 1M bağlam penceresi için ($60/ay); Claude/Codex kotası "
                 "dolduğunda en iyi yedek."},
    {"kimlik": "opencode-go/deepseek-v4.1-flash", "ad": "DeepSeek V4.1 Flash 1214", "etiket": "Hızlı · Alt Ajan",
     "aciklama": "Çok yüksek hız ve $100/ay kotasıyla test yazma, dosya tarama ve paralel alt işler için ideal."},
    {"kimlik": "opencode-go/glm-5.4", "ad": "GLM-5.4", "etiket": "Güncel · Nokta Atışı",
     "aciklama": "Yeni nesil güçlü kodlama modeli; $15/ay tavanı yüzünden sürekli değil, zorlu görevlerde seçmelik."},
    {"kimlik": "opencode-go/deepseek-v4-pro", "ad": "DeepSeek V4 Pro", "etiket": "Derin Hata Ayıklama",
     "aciklama": "Karmaşık mantık/algoritma ve bug çözümünde güçlü alternatif ($15/ay)."},
    {"kimlik": "opencode-go/gpt-6-luna", "ad": "GPT-6 Luna", "etiket": "Hızlı · Küçük İşler",
     "aciklama": "Ufak düzenlemeler, hızlı soru-cevap ve kısa görevler için akıcı seçenek ($15/ay)."},
)
VARSAYILAN_MODEL = MODELLER[0]["kimlik"]
YEDEK_MODEL = MODELLER[1]["kimlik"]   # Claude/Codex kotası dolunca ilk yedek
HIZLI_MODEL = MODELLER[2]["kimlik"]   # "hızlı" alt ajan istendiğinde

ORTAM_ANAHTARI = "OPENCODE_API_KEY"
ANAHTAR_SINIRI = 512
_MODEL_KIMLIK = re.compile(r"^[a-z0-9][a-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._:-]*$")
_ANAHTAR = re.compile(r"^[\x21-\x7e]+$")  # boşluksuz, yazdırılabilir ASCII


def model_listesi() -> list:
    return [dict(m) for m in MODELLER]


def model_gecerli(kimlik) -> bool:
    """Tablodaki ya da `sağlayıcı/model` biçimindeki bir OpenCode model kimliği mi?"""
    return isinstance(kimlik, str) and len(kimlik) <= 200 and bool(_MODEL_KIMLIK.match(kimlik))


def model_adi(kimlik) -> str:
    return next((m["ad"] for m in MODELLER if m["kimlik"] == kimlik), str(kimlik or ""))


# --- anahtar deposu --------------------------------------------------------------------------------
def anahtar_yolu(kok) -> Path:
    return Path(kok) / "studyo" / "opencode.json"


def anahtar_oku(kok) -> str | None:
    try:
        veri = json.loads(anahtar_yolu(kok).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    a = veri.get("anahtar") if isinstance(veri, dict) else None
    return a if isinstance(a, str) and a and _ANAHTAR.match(a) else None


def anahtar_kaydet(kok, anahtar) -> None:
    """Anahtarı 0600 izinle atomik yazar. Geçersizse ValueError (mesajda anahtar yer almaz)."""
    if not isinstance(anahtar, str):
        raise ValueError("Anahtar metin olmalı.")
    anahtar = anahtar.strip()
    if not anahtar or len(anahtar) > ANAHTAR_SINIRI or not _ANAHTAR.match(anahtar):
        raise ValueError("Geçersiz anahtar: boşluk içermeyen tek satır olmalı.")
    yol = anahtar_yolu(kok)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".tmp")
    try:
        gecici.unlink()
    except OSError:
        pass
    fd = os.open(str(gecici), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"anahtar": anahtar}, f)
        if os.name != "nt":
            os.chmod(gecici, 0o600)
        os.replace(gecici, yol)
    except BaseException:
        try:
            gecici.unlink()
        except OSError:
            pass
        raise


def anahtar_sil(kok) -> bool:
    try:
        anahtar_yolu(kok).unlink()
        return True
    except FileNotFoundError:
        return False


def etkin_anahtar(kok) -> str | None:
    """Uygulamada kayıtlı anahtar; yoksa ortamda zaten tanımlı OPENCODE_API_KEY."""
    return anahtar_oku(kok) or (os.environ.get(ORTAM_ANAHTARI) or None)


def anahtar_durumu(kok) -> dict:
    return {"kayitli": anahtar_oku(kok) is not None, "ortamda": bool(os.environ.get(ORTAM_ANAHTARI))}


def gizle(metin, anahtar: str | None = None):
    """isci_yonet.gizle + bilinen anahtarın kendisi (biçimi ne olursa olsun) metinden çıkarılır."""
    from studyo.surec import isci_yonet
    if not isinstance(metin, str):
        return metin
    if anahtar and len(anahtar) >= 8:
        metin = metin.replace(anahtar, isci_yonet().GIZLI)
    return isci_yonet().gizle(metin)


# --- kurulum durumu ---------------------------------------------------------------------------------
def ortam_bilgisi(kok, zaman: float = 20.0) -> dict:
    """{"kurulu", "surum", "giris"}: `opencode --version` (salt okur). giris: anahtar varsa True, yoksa bilinmiyor
    (kullanıcı `opencode auth login` ile girmiş olabilir; OpenCode'un kimlik dosyası okunmaz)."""
    from studyo.surec import isci_yonet
    yonet = isci_yonet()
    yol = yonet.arac_yolu("opencode")
    if not yol:
        return {"kurulu": False, "surum": None, "giris": None}
    surum = None
    try:
        ek = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
        r = subprocess.run([yol, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=zaman,
                           env=yonet.cocuk_ortami({"NO_COLOR": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1"}), **ek)
        surum = next((s.strip() for s in (r.stdout or "").splitlines() if s.strip()), None)
    except (OSError, subprocess.TimeoutExpired):
        surum = None
    return {"kurulu": True, "surum": surum, "giris": True if etkin_anahtar(kok) else None}
