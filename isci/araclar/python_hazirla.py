"""Masaüstü paketine gömülecek bağımsız CPython'u (astral-sh/python-build-standalone) indirir.

Kullanım: python3 araclar/python_hazirla.py --hedef x86_64-pc-windows-msvc [--surum 3.13]
Sonuç: masaustu/src-tauri/python/ (python/bin/python3 ya da python/python.exe) ve
masaustu/src-tauri/tauri.python.json (tauri build --config ile verilir: python/ klasörünü kaynaklara ekler).
GITHUB_TOKEN varsa API isteğinde kullanılır. Yalnız stdlib.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
TAURI = KOK / "masaustu" / "src-tauri"
DEPO = "astral-sh/python-build-standalone"


def istek(url, kabul="application/vnd.github+json"):
    r = urllib.request.Request(url, headers={"Accept": kabul, "User-Agent": "isci-build"})
    if os.environ.get("GITHUB_TOKEN") and url.startswith("https://api.github.com/"):
        r.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    return urllib.request.urlopen(r, timeout=120)


def varlik_bul(hedef, surum):
    with istek(f"https://api.github.com/repos/{DEPO}/releases/latest") as y:
        surumler = json.load(y)
    ad_on = f"cpython-{surum}."
    son = f"-{hedef}-install_only_stripped.tar.gz"
    adaylar = [v for v in surumler["assets"] if v["name"].startswith(ad_on) and v["name"].endswith(son)]
    if not adaylar:
        raise SystemExit(f"{surumler.get('tag_name')}: {ad_on}*{son} yok")
    adaylar.sort(key=lambda v: [int(x) if x.isdigit() else 0 for x in v["name"].split("+")[0][8:].split(".")])
    return adaylar[-1]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--hedef", required=True, help="Rust hedef üçlüsü, ör. aarch64-apple-darwin")
    a.add_argument("--surum", default="3.13")
    a = a.parse_args()
    v = varlik_bul(a.hedef, a.surum)
    print(f"indiriliyor: {v['name']} ({v['size'] // 1_000_000} MB)")
    hedef = TAURI / "python"
    if hedef.exists():
        shutil.rmtree(hedef)
    with tempfile.TemporaryDirectory() as g:
        arsiv = Path(g) / v["name"]
        with istek(v["browser_download_url"], "application/octet-stream") as y, open(arsiv, "wb") as f:
            shutil.copyfileobj(y, f)
        beklenen = (v.get("digest") or "").removeprefix("sha256:")
        if beklenen:
            gercek = hashlib.sha256(arsiv.read_bytes()).hexdigest()
            if gercek != beklenen:
                raise SystemExit(f"sha256 uyuşmuyor: {gercek} != {beklenen}")
            print("sha256 doğrulandı")
        with tarfile.open(arsiv) as t:
            t.extractall(g, filter="data")
        shutil.move(str(Path(g) / "python"), str(hedef))
    # Gereksiz büyük parçalar: testler, idle, tkinter (masaüstü kabuğu Python arayüzü kullanmaz).
    lib = next((p for p in [hedef / "Lib", *sorted((hedef / "lib").glob("python3.*"))] if p.is_dir()), None)
    if lib:
        for ad in ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3"):
            shutil.rmtree(lib / ad, ignore_errors=True)
    for ad in ("share", "include"):
        shutil.rmtree(hedef / ad, ignore_errors=True)
    exe = hedef / ("python.exe" if "windows" in a.hedef else "bin/python3")
    if not exe.exists():
        raise SystemExit(f"beklenen yorumlayıcı yok: {exe}")
    (TAURI / "tauri.python.json").write_text(json.dumps({"bundle": {"resources": {"python/": "python/"}}}, indent=2)
                                             + "\n", encoding="utf-8")
    boyut = sum(p.stat().st_size for p in hedef.rglob("*") if p.is_file())
    print(f"hazır: {exe} ({boyut // 1_000_000} MB açık)")


if __name__ == "__main__":
    sys.exit(main())
