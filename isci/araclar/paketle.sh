#!/usr/bin/env bash
# İşçi Stüdyo masaüstü paketini KENDİ bilgisayarında derler (GitHub Actions gerekmez, ücretsiz).
# Kullanım (depo kökünden):  bash isci/araclar/paketle.sh [--test] [--sistem-python]
#   --test           önce Python ve arayüz testlerini çalıştırır
#   --sistem-python  uygulamanın içine Python gömmez (sistemdeki python3 kullanılır; daha küçük paket)
# Gerekenler: Node.js 18+, Rust (rustup), Python 3.10+, git. macOS'ta Xcode komut satırı araçları,
# Linux'ta isci/masaustu/README.md'deki webkit/gtk paketleri.
set -euo pipefail
KOK="$(cd "$(dirname "$0")/../.." && pwd)"
TEST=0; GOMULU=1
for a in "$@"; do
  case "$a" in
    --test) TEST=1 ;;
    --sistem-python) GOMULU=0 ;;
    *) echo "bilinmeyen seçenek: $a" >&2; exit 2 ;;
  esac
done
eksik=()
for k in node npm cargo rustc git; do command -v "$k" >/dev/null 2>&1 || eksik+=("$k"); done
PY="$(command -v python3 || command -v python || true)"; [ -n "$PY" ] || eksik+=("python3")
if [ ${#eksik[@]} -gt 0 ]; then
  echo "Eksik araçlar: ${eksik[*]}" >&2
  echo "Node: https://nodejs.org  Rust: https://rustup.rs  Python: https://python.org" >&2
  exit 1
fi
HEDEF="$(rustc -vV | sed -n 's/^host: //p')"
echo "==> Hedef: $HEDEF"
if [ "$TEST" = 1 ]; then
  echo "==> Python testleri"
  (cd "$KOK/isci" && "$PY" -m unittest discover -s tests -t .)
fi
cd "$KOK/isci/masaustu"
echo "==> Tauri CLI (npm ci)"
npm ci --no-audit --no-fund
if [ "$TEST" = 1 ]; then
  echo "==> Arayüz duman testleri (Playwright chromium gerekir)"
  for f in ui-test/duman*.mjs; do node "$f" >/dev/null || { echo "BAŞARISIZ: $f" >&2; exit 1; }; done
fi
if [ "$GOMULU" = 1 ]; then
  echo "==> Gömülü Python indiriliyor"
  "$PY" ../araclar/python_hazirla.py --hedef "$HEDEF"
  npx tauri build --config src-tauri/tauri.python.json
else
  npx tauri build
fi
echo
echo "Bitti. Paketler: $KOK/isci/masaustu/src-tauri/target/release/bundle/"
ls -1 src-tauri/target/release/bundle/* 2>/dev/null || true
