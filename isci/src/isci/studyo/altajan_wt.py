"""Alt ajan için git worktree yardımcıları: yazan alt ajan ayrı bir worktree'de çalışır, sonucu yama olarak verir.

`isci_yonet`'in yapı taşlarını (`_git`, `_artik_disla`, `_uc_yollu_dene`) yeniden kullanır; worktree'ler
`<KOK>/studyo/altajanlar/wt/<kimlik>` altında açılır (global `isci_yonet.WORKTREE`'ye yazılmaz)."""
import shutil
from pathlib import Path

from studyo.surec import isci_yonet


class WtHatasi(Exception):
    pass


def durum(is_klasor) -> str:
    """"yok" (git deposu değil), "komit_yok" (depo var, hiç commit yok) ya da "var"."""
    iy = isci_yonet()
    ana = Path(is_klasor)
    if not iy._git_mi(ana):
        return "yok"
    return "var" if iy._git(ana, "rev-parse", "HEAD") else "komit_yok"


def ac(is_klasor, kimlik: str, taban) -> dict:
    """Deponun HEAD'inden yeni worktree + dal açar. {"cwd","wt_kok","ana_kok","dal"}; alt ajan, iş klasörü
    deponun alt klasörüyse worktree'deki aynı alt klasörde çalışır."""
    iy = isci_yonet()
    ana = Path(is_klasor).resolve()
    if durum(ana) != "var":
        raise WtHatasi("worktree için git deposu ve en az bir commit gerekir")
    kok = Path(iy._git(ana, "rev-parse", "--show-toplevel") or ana).resolve()
    hedef = Path(taban) / kimlik
    hedef.parent.mkdir(parents=True, exist_ok=True)
    dal = f"isci-altajan/{kimlik}"
    r = iy._git(kok, "worktree", "add", "-b", dal, str(hedef), "HEAD", ham=True)
    if r is None or r.returncode != 0:
        raise WtHatasi("git worktree açılamadı: " + ((r.stderr or r.stdout).strip() if r else "git yok"))
    try:
        alt = ana.relative_to(kok)
    except ValueError:
        alt = Path()
    return {"cwd": str(hedef / alt), "wt_kok": str(hedef), "ana_kok": str(kok), "dal": dal}


def yama_uret(wt_kok, yama_yolu) -> tuple:
    """Worktree'deki tüm değişiklikleri (artıklar hariç) yamaya yazar. (yama yolu | None, `--stat` metni).
    Değişiklik yoksa (None, "")."""
    iy = isci_yonet()
    wt = Path(wt_kok)
    yama = Path(yama_yolu)
    if iy._git(wt, "add", "-A", "--", ".", *iy._artik_disla()) is None:
        raise WtHatasi("worktree'deki değişiklikler hazırlanamadı")
    yama.parent.mkdir(parents=True, exist_ok=True)
    # Yama hiç çözülmeden dosyaya yazılır: CRLF ve UTF-8 olmayan içerik bozulmaz.
    r = iy._git(wt, "diff", "--cached", "--binary", f"--output={yama}", "HEAD", ham=True)
    if r is None or r.returncode != 0:
        raise WtHatasi("yama alınamadı: " + ((r.stderr or "").strip() if r else "git yok"))
    if not yama.is_file() or yama.stat().st_size == 0:
        yama.unlink(missing_ok=True)
        return None, ""
    return str(yama), iy._git(wt, "diff", "--cached", "--stat", "HEAD") or ""


def uygula(ana_kok, yama) -> str:
    """Yamayı ana klasöre uygular ("temiz" | "uc_yollu"). Uygulanamazsa ana klasöre dokunmadan WtHatasi."""
    iy = isci_yonet()
    ana = Path(ana_kok)
    yama = str(yama)
    r = iy._git(ana, "apply", "--check", "--whitespace=nowarn", yama, ham=True)
    if r is not None and r.returncode == 0:
        r = iy._git(ana, "apply", "--whitespace=nowarn", yama, ham=True)  # düz yama: hep ya da hiç
        if r is None or r.returncode != 0:
            raise WtHatasi("yama ana klasöre uygulanamadı: " + ((r.stderr or r.stdout).strip() if r else ""))
        return "temiz"
    dene = iy._uc_yollu_dene(ana, Path(yama))  # geçici index'te; ana klasöre dokunmaz
    if dene is None:
        raise WtHatasi("yama ana klasöre uygulanamadı ve üç yollu deneme yapılamadı; ana klasöre dokunulmadı")
    if dene["cakisan"]:
        raise WtHatasi("yama ana klasöre temiz uygulanamıyor: ana klasör alt ajan başladıktan sonra değişti; "
                       "çakışan dosyalar: " + ", ".join(dene["cakisan"]) + ". Ana klasöre dokunulmadı.")
    if not dene["temiz"]:
        raise WtHatasi("yama ana klasöre uygulanamadı; ana klasöre dokunulmadı. " + (dene["cikti"] or ""))
    r = iy._git(ana, "apply", "--3way", "--whitespace=nowarn", yama, ham=True)
    if r is None or r.returncode != 0:
        raise WtHatasi("yama ana klasöre uygulanamadı (üç yollu); ana klasöre dokunulmadı. "
                       + ((r.stderr or r.stdout).strip() if r else ""))
    return "uc_yollu"


def temizle(ana_kok, wt_kok, dal) -> None:
    """Worktree'yi ve dalı kaldırır (en iyi çaba; yinelenen çağrı zararsız)."""
    iy = isci_yonet()
    ana = Path(ana_kok)
    wt = Path(wt_kok)
    if wt.exists():
        r = iy._git(ana, "worktree", "remove", "--force", str(wt), ham=True)
        if (r is None or r.returncode != 0) and wt.exists():
            shutil.rmtree(wt, ignore_errors=True)
    iy._git(ana, "worktree", "prune")
    if dal:
        iy._git(ana, "branch", "-D", dal, ham=True)
