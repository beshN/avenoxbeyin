# İşçi masaüstü uygulaması

Tauri v2: Rust kabuk (`src-tauri/`) + sistemin web görünümü (macOS WebKit, Windows WebView2, Linux
WebKitGTK) + framework'süz arayüz (`ui/`). Arayüz her işi `isci ... --json` komutuna yaptırır; Rust yalnız
Python'u ve İşçi betiğini bulur, kullanıcının PATH'ini kurar, komutu konsol penceresi açmadan çalıştırır.

## İlk açılış

Paketler imzasızsa (imza secret'ları tanımlanmadan derlendiyse):

- **macOS:** "doğrulanmamış geliştirici" ya da "hasarlı" uyarısı çıkar. Sistem Ayarları → Gizlilik ve
  Güvenlik → **Yine de Aç**. Ya da Terminal'de: `xattr -dr com.apple.quarantine /Applications/Isci.app`
- **Windows:** SmartScreen "Windows bilgisayarınızı korudu" der: **Ek bilgi → Yine de çalıştır**.
- **Linux:** `.deb` için `sudo apt install ./Isci_*.deb`; `.AppImage` için `chmod +x` ve çalıştır.

Uygulama açılınca **Entegrasyon** ekranından: MCP sunucusunu istemcilere bağla, hazır ajanları
istemcilerin alt ajanı olarak aktar ve terminal için `isci` komutunu kur (macOS/Linux `~/.local/bin/isci`,
Windows `%LOCALAPPDATA%\Isci\bin\isci.cmd`, kullanıcı PATH'ine eklenir).

## Python

Sırayla: `ISCI_PYTHON` ortam değişkeni → uygulamanın içindeki Python (CI paketlerinde
python-build-standalone, ~25 MB) → sistemdeki `python3`/`python` (3.10+; Windows Mağazası yer tutucusu
atlanır). macOS'ta Finder'dan açılan uygulamalar kabuk PATH'ini görmez: uygulama giriş kabuğunun PATH'ini
(`$SHELL -lc`), Homebrew, `~/.local/bin`, npm/volta/bun ve en yeni nvm klasörünü ekler; böylece `claude`,
`codex`, `agy` bulunur.

## Kendi bilgisayarında paketleme (GitHub Actions gerekmez)

Gizli depoda GitHub Actions dakikası ücretlidir; bu yüzden iş akışları yalnız elle çalışır. Paketi kendi
bilgisayarında tek komutla derle:

```bash
bash isci/araclar/paketle.sh            # macOS / Linux (depo kökünden)
bash isci/araclar/paketle.sh --test     # önce testleri de çalıştır
```

```powershell
powershell -ExecutionPolicy Bypass -File isci\araclar\paketle.ps1          # Windows
```

Sonuç `isci/masaustu/src-tauri/target/release/bundle/` altında (Windows: `.msi`/`-setup.exe`, macOS: `.dmg`).
Gerekenler: Node.js 18+, Rust (rustup), Python 3.10+, git; Windows'ta Visual Studio Build Tools (C++).

## Derleme

```bash
cd isci/masaustu
npm ci                                              # yalnız Tauri CLI (önceden derlenmiş ikili)
npx tauri dev                                       # geliştirme: depodaki src/isci/ kullanılır
python3 ../araclar/python_hazirla.py --hedef aarch64-apple-darwin   # isteğe bağlı: gömülü Python
npx tauri build --config src-tauri/tauri.python.json                # gömülü Python'la paket
npx tauri build                                     # sistem Python'unu kullanan paket
```

Linux bağımlılıkları: `libwebkit2gtk-4.1-dev libgtk-3-dev librsvg2-dev libsoup-3.0-dev
libjavascriptcoregtk-4.1-dev libayatana-appindicator3-dev libxdo-dev patchelf`. Simge:
`python3 ../araclar/ikon.py ../araclar/app-icon.png && cd src-tauri && npx tauri icon ../../araclar/app-icon.png`.

Windows ve macOS paketleri GitHub Actions'ta üretilir (`.github/workflows/isci.yml`): `isci-v3.0.0` gibi
bir etiket gönder ya da Actions → "İşçi" → Run workflow (paketle). Sonuç taslak bir GitHub sürümüne ve iş
akışı çıktılarına yüklenir.

## Test

```bash
# Rust köprüsü (servis süreci yönetimi)
cd isci/masaustu/src-tauri && cargo test

# Arayüz duman testleri (CI'da Linux'ta da çalışır). Playwright (chromium) gerekir; mock servise karşı:
cd isci/masaustu
for f in ui-test/duman*.mjs; do node "$f" || break; done
#   duman.mjs (kabuk, sol menü, kota, ayarlar), duman_sohbet.mjs (sohbet, onay kartı, kuyruk, markdown),
#   duman_panel.mjs (sağ panel, iş sihirbazı, değişiklikler, geri al), duman_altyapi.mjs (ek kayıt defteri),
#   duman_altajan / _bellek / _ozet / _yedek / _beyin / _skiller / _modeller / _video (Faz 2 ekleri)

# Arayüz ↔ GERÇEK servis: servis.py alt süreci + PATH'te sahte codex app-server (git ve python3 gerekir)
node ui-test/gercek_servis.mjs
```

Python servisi: `cd isci && PYTHONPATH=src python3 -m unittest discover -s tests -p "test_studyo_*" -t .`.
Ekran görüntüleri `ui-test/cikti/` altına düşer. Faz 2 eklerinin sahte servis uzantıları (`ui/mock_*.js`)
yalnız `window.sahteServis.ekle` varsa kurulur; `gercek_servis.mjs` sahte servisi taşıyıcıyla değiştirir.

## İmza (isteğe bağlı)

Depo secret'ları tanımlıysa tauri-action imzalar ve noter onayı alır:

| Secret | Ne |
| --- | --- |
| `APPLE_CERTIFICATE`, `APPLE_CERTIFICATE_PASSWORD` | Developer ID Application sertifikası (.p12, base64) ve parolası |
| `APPLE_SIGNING_IDENTITY` | ör. `Developer ID Application: Ad (TAKIMID)` |
| `APPLE_ID`, `APPLE_PASSWORD`, `APPLE_TEAM_ID` | Noter onayı (uygulamaya özel parola) |

Windows imzası için `bundle.windows.certificateThumbprint` ya da `signCommand` (Azure Trusted Signing vb.)
`tauri.conf.json`'a eklenir.

## Güvenlik

İçerik Güvenlik Politikası `default-src 'self'`: arayüz dış kaynak yüklemez. Arayüz Tauri komutlarından yalnız `isci`, `ortam`, `cli_kur`, `klasor_ac`, `dosya_ac` (yalnız var olan
mutlak yollu dosyayı varsayılan uygulamasıyla açar; kabuk yok), `terminalde_ac` (yalnız sabit tablodaki resmi
giriş komutları) ile Stüdyo servisi köprüsünü
(`servis_gonder` ve `servis-olay` olayı; satır başına bir JSON) çağırır ve klasör seçiciyi kullanır (`dialog:allow-open`).
İşçi raporları ve farklar her zaman metin olarak (textContent) gösterilir; HTML olarak yorumlanmaz.
