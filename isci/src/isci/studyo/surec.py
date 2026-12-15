"""Alt süreç başlatma: UTF-8, çocuk ortamı, Windows bayrakları, okuma/yazma, ağaç kapatma."""
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Iterator

from studyo.surucu import SurucuHatasi

_ISCI_YONET = None


# Türkçe adlı sır atamaları (`parola=…`, `şifre: …`, `jeton=…`, `api anahtarı: …`). Genel `isci_yonet.gizle`
# yalnız İngilizce adları tanır; o süzgeç (CLI ve extras ile ortak) değiştirilmez, stüdyo kalıcı kayıtları bu
# sarmalayıcıdan geçer. Muhafazakâr: değer ≥4 boşluksuz karakter, `$`/`<`/`{` vb. ile başlayan yer tutucular kalır.
_TR_SIR = re.compile(
    r"(?i)((?<![\w])(?:parola|şifre|sifre|jeton|gizli[_ -]?anahtar|api[_ -]?anahtar)\w*[\"']?\s*[=:]\s*[\"']?)"
    r"(?![\$<*{%(\[])[^\s\"'\\&,;]{4,}")


def gizle(metin):
    """Kalıcı stüdyo kayıtları için sır süzgeci: `isci_yonet.gizle` + Türkçe adlı sırlar."""
    if not metin or not isinstance(metin, str):
        return metin
    return _TR_SIR.sub(r"\1[GIZLENDI]", isci_yonet().gizle(metin))


def isci_yonet():
    """isci_yonet.py yolundan bir kez yüklenir (`_ajan_modulu` deseni)."""
    global _ISCI_YONET
    if _ISCI_YONET is None:
        import importlib.util
        eski = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            yol = Path(__file__).resolve().parents[1] / "isci_yonet.py"
            spec = importlib.util.spec_from_file_location("isci_yonet_studyo", yol)
            m = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = m
            spec.loader.exec_module(m)
        finally:
            sys.dont_write_bytecode = eski
        _ISCI_YONET = m
    return _ISCI_YONET


def popen_argumani(program: str, args: list, windows: bool | None = None):
    """Popen'e verilecek argüman. Windows'ta .cmd/.bat (npm sarmalayıcısı: claude/codex/agy) cmd.exe'den geçer;
    Python listeyi kaçışsız verir (& | % ^ " komut ayırıcı/genişletme olur). Bu yüzden isci_yonet'in
    `_cmd_satiri`'yle her argüman kaçışlanır; satır sonu/NUL içeren argüman cmd.exe'den geçemez: reddedilir."""
    if windows is None:
        windows = os.name == "nt"
    if windows and Path(str(program).replace("\\", "/")).suffix.lower() in (".cmd", ".bat"):
        argv = [program, *args]
        if any(c in str(a) for a in argv for c in "\r\n\0"):
            raise SurucuHatasi("diger", "Windows .cmd sarmalayıcısına satır sonu içeren argüman verilemez")
        try:
            return isci_yonet()._cmd_satiri(argv)
        except Exception as e:
            raise SurucuHatasi("diger", f"komut satırı kurulamadı: {e}") from e
    return [program, *args]


class AltSurec:
    def __init__(self, argv: list, cwd: str, ortam_ek: dict | None = None):
        self.argv = list(argv)
        self.cwd = cwd
        self.ortam_ek = dict(ortam_ek or {})
        self._p: subprocess.Popen | None = None
        self._stderr = bytearray()
        self._stderr_kilit = threading.Lock()
        self._stderr_is = None

    def baslat(self) -> None:
        ortam = isci_yonet().cocuk_ortami({"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", **self.ortam_ek})
        program = shutil.which(self.argv[0], path=ortam.get("PATH")) or None
        if program is None and (os.sep in self.argv[0] or (os.altsep and os.altsep in self.argv[0])):
            program = self.argv[0] if Path(self.argv[0]).exists() else None
        if program is None:
            raise SurucuHatasi("kurulu_degil", f"`{self.argv[0]}` bulunamadı")
        kw = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
              "env": ortam, "cwd": self.cwd, "bufsize": 0}
        if os.name == "nt":
            kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            kw["start_new_session"] = True
        try:
            self._p = subprocess.Popen(popen_argumani(program, self.argv[1:]), **kw)
        except SurucuHatasi:
            raise
        except FileNotFoundError as e:
            raise SurucuHatasi("kurulu_degil", f"`{self.argv[0]}` bulunamadı: {e}") from e
        except OSError as e:
            raise SurucuHatasi("diger", f"süreç başlatılamadı: {e}") from e
        self._stderr_is = threading.Thread(target=self._stderr_oku, daemon=True)
        self._stderr_is.start()

    def _stderr_oku(self) -> None:
        try:
            for parca in iter(lambda: self._p.stderr.read(4096), b""):
                with self._stderr_kilit:
                    self._stderr += parca
                    if len(self._stderr) > 65536:
                        del self._stderr[:-65536]
        except (OSError, ValueError):
            pass

    @property
    def popen(self) -> subprocess.Popen | None:
        return self._p

    def yaz_satir(self, s: str) -> None:
        self._p.stdin.write(s.replace("\r", " ").replace("\n", " ").encode("utf-8") + b"\n")
        self._p.stdin.flush()

    def satirlar(self) -> Iterator[str]:
        for ham in iter(self._p.stdout.readline, b""):
            yield ham.decode("utf-8", errors="replace").rstrip("\r\n")

    def stderr_son(self, n: int = 2000) -> str:
        with self._stderr_kilit:
            ham = bytes(self._stderr[-n * 4:])
        return isci_yonet().gizle(ham.decode("utf-8", errors="replace")[-n:])

    def kapat(self, zaman: float = 5) -> None:
        p = self._p
        if p is None:
            return
        try:
            if p.stdin:
                p.stdin.close()
        except OSError:
            pass
        if os.name != "nt" and p.poll() is None:
            try:
                os.killpg(p.pid, 15)
            except OSError:
                pass
            try:
                p.wait(zaman)
            except subprocess.TimeoutExpired:
                pass
        isci_yonet().surec_oldur(p)  # süreç ağacı (torunlar dahil)
        try:
            p.wait(zaman)
        except subprocess.TimeoutExpired:
            pass
        for akis in (p.stdout, p.stderr):
            try:
                if akis:
                    akis.close()
            except OSError:
                pass
