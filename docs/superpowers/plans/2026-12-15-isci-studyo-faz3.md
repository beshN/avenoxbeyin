# İşçi Stüdyo Faz 3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Bu plan **paralel** çalışmak için tasarlandı: her dalgadaki görevler ayrı git worktree'de, birbirinden bağımsız yürür (bkz. "Dalgalar ve paralel yürütme").

**Goal:** Faz 2 uygulamasına "cila ve derinlik" katmanını eklemek: kod işinde canlı web önizleme, sohbet geçmişinde arama, mesaj düzenle-yeniden gönder ve oturum çatallama, iş şablonları ve iş başına izin listesi düzenleyici, otomatik yedek model geçişi (iş ayarı), alt ajan derinliği 2, bildirimler + sistem tepsisi, imzalı paketler + uygulama içi güncelleme.

**Architecture:** Faz 2'nin genişletme noktaları (Python `ek_*.py` + `kaydet(ctx)`, UI `kayit.js`) korunur. Dalga 1 yalnız Faz 3'ün gerçekten ihtiyaç duyduğu **yeni** genişletme noktalarını kurar: Python'da komut izni modülü (`izin.py`), iş kaydında yeni alanlar, `catal` olay türü ve günlük kopyalama; UI'da mesaj eylemleri, sağ panel sekmesi, konu araması ve ayar bölümü kancaları; Tauri'de bildirim/tepsi/güncelleme eklentilerinin iskeleti ve CSP'de yalnız loopback `frame-src`. Dalga 2'deki her özellik yalnız kendi dosyalarına yazar (bazıları Faz 1/2'den kalan ve başka hiçbir Dalga 2 görevinin dokunmadığı tek bir dosyanın sahibidir).

**Tech Stack:** Python 3.10+ stdlib (unittest, subprocess, socket), Tauri 2 + Rust (`tauri-plugin-notification`, `tauri-plugin-updater`, `tray-icon` özelliği), vanilla ES modules (`h()`), Playwright (yerel UI duman testleri).

**Spec:** `docs/superpowers/specs/2026-12-14-super-uygulama-design.md` (§10 Faz 3; ayrıca §2.3 web önizleme, §8.2 düzenle-yeniden gönder, §8.3 Web sekmesi, §9.1 Otonom izin listesi, §9.3 derinlik, §9.4 otomatik geçiş, §13.6 izin listesi düzenleyici). Faz 2 planı: `docs/superpowers/plans/2026-12-14-isci-studyo-faz2.md` (bu plan onun arayüzlerine dayanır).

## Global Constraints

Faz 1 ve Faz 2'nin tamamı geçerlidir (aynen):

- Python yalnız standart kütüphane; min 3.10. Yeni Python bağımlılığı yok.
- Modeller yalnız resmi CLI'larla: `claude`, `codex`, `agy`, yalnız **abonelik girişiyle**. API anahtarı istenmez, okunmaz; CLI'ların kimlik dosyalarına dokunulmaz. Giriş yoksa uygulama "Giriş yap" der, API'ye geçmez.
- Hiçbir modda `--dangerously-skip-permissions`, `bypassPermissions`, `danger-full-access` (ya da başka `--dangerously-*` bayrağı) kullanılmaz.
- Her alt süreç: `isci_yonet.cocuk_ortami(...)` ortamı + `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1`; metin G/Ç `encoding="utf-8", errors="replace"`; Windows'ta `creationflags=CREATE_NO_WINDOW`.
- Kalıcı günlüklere/dosyalara yazılan her metin `isci_yonet.gizle(metin) -> str` sır süzgecinden geçer (web sunucusu çıktı tamponu, çatallanan günlük, şablon olarak kaydedilen iş dahil).
- Mevcut `isci` CLI, `isci_mcp.py`, `extras/isci-yonet` ve mevcut testler değişmeden geçmeye devam eder (`cd isci && python3 -m unittest discover -s tests -t .`). `isci_mcp.py` değiştirilmez. Stüdyo dosyaları `isci/araclar/esitle.py` listesine eklenmez.
- UI dili Türkçe; kod tanımlayıcıları Türkçe ASCII (`catal`, `sablon`, `onizleme`…). Dışarıdan gelen metin yalnız `textContent` / `mdCizGuvenli` ile basılır.
- Doğrulanan CLI sürümleri: Claude Code 2.1.346, codex-cli 0.177.4, agy 1.5.30. Doğrulanmamış her CLI ayrıntısı için görev **canlı doğrulama** adımı taşır: en az kota (tek kısa istem), **asla `login`/`logout` çalıştırılmaz**, kullanıcının gerçek Beyin kasasına dokunulmaz (yalnız geçici test kasası); kayıtlar `gizle` + ev dizini maskeli fixture olur; CLI kurulu/girişli değilse adım atlanır ve commit mesajında belirtilir.
- Commit sonu tam olarak iki satır: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` ve `Claude-Session: https://claude.ai/code/session_019WyDJ7BLRqGsqKRtBB5XEX`. Commit/PR metninde model kimliği yazılmaz.
- Yavaş (>1 sn olabilen) her servis yöntemi `arka_plan=True` ile kaydedilir.
- Her UI görevinin duman testi açık **ve** koyu temada ekran görüntüsü alır (`sayfa.emulateMedia({ colorScheme })`, `ui-test/cikti/<ad>-{acik,koyu}.png`, git'te yok).
- Mock uzantıları `const S = window.sahteServis; if (S && typeof S.ekle === "function") { … }` korumasıyla yazılır (gerçek servis köprüsü kendi `sahteServis`ini verir).

Faz 3'e özgü:

- **Web önizleme yalnız loopback:** iframe yalnız `http://127.0.0.1:<port>`, `http://localhost:<port>`, `http://[::1]:<port>` kökenine gider; köken servisin doğruladığı porttan kurulur, kullanıcı yalnız yol (`/…`) yazabilir. CSP'ye yalnız `frame-src http://localhost:* http://127.0.0.1:* http://[::1]:*` eklenir; `connect-src`/`script-src` genişletilmez. Geliştirme sunucusunu **yalnız kullanıcı** başlatır (modele MCP aracı verilmez), her başlatma kullanıcı onayından geçer (tam argv + klasör gösterilir) ya da işte daha önce onaylanıp hatırlanan `web_komutu` ile çalışır.
- **Çatallama yıkıcı değildir:** düzenle-yeniden gönder ve çatallama yeni bir oturum açar; kaynak oturumun günlüğü değişmez (yalnız sonuna `catal` işareti eklenir).
- **Otomatik model geçişi** yalnız işte `otomatik_yedek: true` iken ve aynı kullanıcı isteği için **en çok bir kez** olur; varsayılan kapalıdır ("kullanıcıya sormadan geçiş yok" kuralı bu ayar kapalıyken aynen geçerli).
- **Alt ajan derinliği** iş ayarıdır (`alt_ajan_derinligi ∈ {1, 2}`, varsayılan 1); 2. düzey alt ajan her zaman `plan` (salt okur) modda çalışır ve alt ajan açamaz.
- **İmza/güncelleme sırları** yalnız CI secret'larından gelir; depoya anahtar, parmak izi dışında sertifika ya da parola yazılmaz. Secret yoksa paket imzasız üretilir ve güncelleyici derlemede kapalıdır (uygulama bunu söyler).
- **Dosya sahipliği:** Dalga 2 görevleri yalnız kendi "Files" listesindeki dosyalara yazar. Dalga 1'in değiştirdiği ortak dosyalar (`oturum.py`, `isler.py`, `olaylar.py`, `kayit.js`, `sohbet.js`, `kartlar.js`, `onizleme.js`, `konular.js`, `ayarlar.js`, `ekler.js`, `mock_ekler.js`, `index.html`, `main.rs`, `Cargo.toml`, `tauri.conf.json`, `capabilities/default.json`) Dalga 2'de değiştirilmez.

## Review Focus

1. **Geliştirme sunucusu yetim kalmasın:** `npm run dev` bir kabuk + node torunu başlatır; Durdur, iş kaldırma, servis kapanışı ve çökmesi sonrası yeniden açılış **bütün süreç ağacını** öldürmeli, port boşalmalı; aynı iş için ikinci "Başlat" ikinci sunucu açmamalı. → Task 4 testleri `test_durdur_agaci_oldurur`, `test_kapanista_hepsi_durur`, `test_ikinci_baslat_ayni_sunucu`.
2. **Önizleme köken dışına çıkmasın:** sunucu çıktısında `http://0.0.0.0:5173`, `http://192.168.1.5:5173`, `https://localhost:5173`, `http://evil.com/` geçebilir; kullanıcı yol alanına `//evil.com`, `@evil.com`, `http://evil.com` yazabilir. Beklenen: iframe kökeni her zaman `http://127.0.0.1:<doğrulanmış port>`; yabancı köken hiç yüklenmez. → Task 4 `test_url_ayiklama_tablosu` + duman testi.
3. **Yanlış mesaj düzenlenmesin / sır sızmasın:** UI'daki mesaj sırası günlükle kayabilir (hata sonrası kaldırılan balon, `@` önişleyici reddi); içinde sır olan mesaj günlükte maskelidir. Beklenen: servis metni (`gizle` uygulanmış hâliyle) doğrular, en yakın eşleşmeyi seçer, bulamazsa `mesaj_bulunamadi`; tur sürerken çatallama `tur_suruyor`. → Task 6.
4. **Otomatik geçiş döngüye girmesin:** yedek model de hata verirse ikinci otomatik geçiş olmaz, normal "yedek önerisi" kartı gelir; tüm adaylar doluysa "yedek yok" kartı; Plan/Onaylı/Otonom fark etmez. → Task 9 `test_otomatik_bir_kez`.
5. **İzin listesi delik açmasın:** `npm test; rm -rf ~`, `git log $(curl …)`, `find . -delete` gibi girdiler listeye eklense bile kapı izin vermez; düzenleyicinin "dene" önizlemesi ile onay kapısının kararı **aynı işlevden** gelir; `python`, `node`, `bash`, `npx` gibi geniş önekler uyarı alır. → Task 1 `test_komut_izni_kapi_ile_ayni` + Task 8.

---

## Dalgalar ve paralel yürütme

| Görev | Dalga | Bağımlılık | Başlıca sahip olduğu dosyalar |
|---|---|---|---|
| T1 Python altyapı (izin modülü, iş alanları, `catal` olayı, günlük kopyalama) | 1 | Faz 2 | `izin.py`, `isler.py`, `olaylar.py`, `oturum.py`, `test_studyo_faz3_altyapi.py` |
| T2 UI altyapı (dört yeni kanca, mesaj numarası, mesaja git, iskeletler) | 1 | Faz 2 | `kayit.js`, `sohbet.js`, `kartlar.js`, `onizleme.js`, `konular.js`, `ayarlar.js`, `ekler.js`, `mock_ekler.js`, `index.html`, iskeletler, `duman_faz3_altyapi.mjs` |
| T3 Tauri altyapı (eklentiler, CSP, komut iskeletleri) | 1 | Faz 2 | `Cargo.toml`, `Cargo.lock`, `tauri.conf.json`, `capabilities/default.json`, `main.rs`, `tepsi.rs`/`bildirim.rs`/`guncelleme.rs` iskeletleri |
| T4 Canlı web önizleme | 2 | T1, T2, T3 | `web_sunucu.py`, `ek_web.py`, `ek_web.js`, … |
| T5 Sohbet geçmişinde arama | 2 | T2 | `ek_arama.py`, `ek_arama.js`, … |
| T6 Düzenle-yeniden gönder + çatallama | 2 | T1, T2 | `ek_catal.py`, `ek_catal.js`, … |
| T7 İş şablonları | 2 | T1 | `ek_sablon.py`, `studyo/sablonlar/*.json`, `is_sihirbazi.js`, … |
| T8 İş ayarları + izin listesi düzenleyici | 2 | T1, T2 | `ek_isayar.py`, `ek_isayar.js`, … |
| T9 Otomatik yedek geçişi | 2 | T1 | `ek_yedek.py`, `ek_yedek.js`, `mock_yedek.js`, `test_studyo_yedek.py`, `duman_yedek.mjs` |
| T10 Alt ajan derinliği 2 | 2 | T1 | `ek_altajan.py`, `ek_mcp.py`, `mcp_studyo.py`, `ek_altajan.js`, ilgili testler |
| T11 Bildirimler + sistem tepsisi | 2 | T2, T3 | `tepsi.rs`, `bildirim.rs`, `ek_bildirim.js`, … |
| T12 İmzalı paketler + uygulama içi güncelleme | 2 | T2, T3 | `guncelleme.rs`, `ek_guncelleme.js`, `isci/araclar/imza_ayari.py`, `.github/workflows/isci.yml`, `isci/masaustu/README.md` |
| T13 Entegrasyon, gerçek uçtan uca, belgeler, CI | 3 | T1–T12 | `isci/README.md`, `.github/workflows/isci.yml` (yalnız test adımları), spec durum satırı |

- **Dalga 1** (T1, T2, T3) paralel; üçü birleşince **Dalga 2** (T4–T12, dokuz görev) tamamen paralel başlar. **Dalga 3** (T13) tek başına.
- Her görev kendi worktree'sinde dalganın taban commit'inden açılır (`git worktree add ../w3-<görev> -b faz3/<görev>`); dalga içi dosya kümeleri kesişmez, birleştirme sırası önemsizdir; her görev yalnız kendi dosyalarını `git add` eder.
- Tam doğrulama (her dalga sonunda): `cd isci && python3 -m unittest discover -s tests -t .`, `for f in isci/masaustu/ui-test/duman*.mjs; do node $f || exit 1; done`, `cd isci/masaustu/src-tauri && cargo test`.

## Dosya yapısı (Faz 3 eklemeleri)

```
isci/src/isci/studyo/
  izin.py              (T1) komut izni: SALT_OKUR, YASAK_*, komut_izinli, komut_izni, onek_denetle
  web_sunucu.py (T4)   ek_web.py (T4)   ek_arama.py (T5)   ek_catal.py (T6)
  ek_sablon.py (T7)    sablonlar/{youtube-videosu,python-paketi,web-sitesi,arastirma}.json (T7)
  ek_isayar.py (T8)    [değişen] ek_yedek.py (T9), ek_altajan.py, ek_mcp.py, mcp_studyo.py (T10)
isci/tests/
  test_studyo_{faz3_altyapi,web,arama,catal,sablon,isayar}.py   fixtures/web/{sahte_dev.py,paket/} (T4)
  [değişen] test_studyo_yedek.py (T9), test_studyo_altajan.py, test_studyo_mcp.py (T10)   test_imza_ayari.py (T12)
isci/masaustu/ui/
  js/studyo/ek_{web,arama,catal,sablon,isayar,bildirim,guncelleme}.js   stil-{…aynı adlar}.css   mock_{…}.js
isci/masaustu/ui-test/
  duman_faz3_altyapi.mjs (T2)   duman_{web,arama,catal,sablon,isayar,bildirim,guncelleme}.mjs
isci/masaustu/src-tauri/src/{tepsi,bildirim,guncelleme}.rs (T3 iskelet; T11/T12 doldurur)
isci/araclar/imza_ayari.py (T12)
```

---

## DALGA 1

### Task 1: Python altyapı — izin modülü, iş alanları, `catal` olayı, günlük kopyalama

**Files:**
- Create: `isci/src/isci/studyo/izin.py`, `isci/tests/test_studyo_faz3_altyapi.py`
- Modify: `isci/src/isci/studyo/oturum.py`, `isci/src/isci/studyo/isler.py`, `isci/src/isci/studyo/olaylar.py`

**Interfaces — Produces:**
- `izin.py` (bağımlılığı yok; `oturum.py` ve `isler.py` bunu içe aktarır, döngü olmaz):
  - `SALT_OKUR`, `YASAK_KARAKTER`, `YASAK_BAYRAK` (değerler `oturum.py`'deki mevcut sabitlerden **aynen taşınır**), `GENIS_ONEKLER = ("python", "python3", "py", "node", "bash", "sh", "zsh", "pwsh", "powershell", "cmd", "npx", "npm exec", "pnpm dlx", "uv run", "deno", "bun")`.
  - `yan_etkili(komut: str) -> bool`, `komut_izinli(komut: str, onekler: list) -> bool` (mevcut `_yan_etkili`/`_komut_izinli`in birebir taşınmışı).
  - `komut_izni(is_: dict, komut: str) -> dict` → `{"izinli": bool, "neden": "eslesti"|"bos"|"ascii_disi"|"yasak_karakter"|"yan_etkili"|"eslesme_yok", "eslesen": str | None, "kaynak": "salt_okur"|"izinli_komutlar"|"test_komutu"|None}`; önek listesi `izinli_komutlar + SALT_OKUR + [test_komutu]`. `izinli` değeri `komut_izinli(komut, aynı liste)` ile her zaman eşittir.
  - `onek_denetle(onek: str) -> dict` → `{"gecerli": bool, "hata": str | None, "uyari": "genis_onek" | None}`; geçersiz: boş, >200 karakter, ASCII dışı, `YASAK_KARAKTER` içeren; `uyari` `GENIS_ONEKLER`'den biriyle tam eşit ya da onunla + boşlukla başlayıp tek kelime daha içermeyen önekte.
- `oturum.py`: sabitler ve `_yan_etkili`/`_komut_izinli` `izin`'den içe aktarılır (eski adlar modülde kalır: `from studyo.izin import SALT_OKUR, YASAK_KARAKTER, YASAK_BAYRAK, yan_etkili as _yan_etkili, komut_izinli as _komut_izinli`); `_onay_kapisi`'nın Otonom komut dalı `izin.komut_izni(o.is_, komut)["izinli"]`'yi kullanır. Yeni kamu yöntemi: `gunluk_ekle(self, oturum: str, kayitlar: list[dict]) -> int` — her `dict`'i (`tur` metin olmalı, değilse atlanır) `zaman`ı korunarak `_gizle_hepsi` ile `olaylar.jsonl` sonuna yazar, **yayınlamaz**, dinleyicilere gitmez; yazılan sayıyı döner (`oturum_yok` için `HataYanit`).
- `isler.py`: `GUNCELLENEBILIR`'e `"otomatik_yedek", "alt_ajan_derinligi", "web_komutu"` eklenir; `guncelle` doğrular: `otomatik_yedek` `bool`; `alt_ajan_derinligi` `int ∈ {1, 2}`; `web_komutu` `None` ya da 1–20 öğeli `list[str]` (her öğe 1–400 karakter, NUL yok) → aksi `HataYanit("gecersiz_alan", …)`. `_komutlar` her `izinli_komutlar` öğesini `izin.onek_denetle` ile denetler; geçersizse `HataYanit("gecersiz_komut", "<öğe>: <hata>")`. Okuyucular eksik alanları varsayılanla okur: `is_.get("otomatik_yedek", False)`, `is_.get("alt_ajan_derinligi", 1)`, `is_.get("web_komutu")`.
- `olaylar.py`: `CATAL_NEDENLERI = ("catal", "duzenle")`; `catal(kaynak, hedef, mesaj_no, neden="catal") -> dict` (`{"tur":"catal","kaynak","hedef","mesaj_no","neden"}`), `_ZORUNLU["catal"] = ("kaynak","hedef","mesaj_no","neden")`, `dogrula` `neden`i denetler.

- [ ] **Step 1: Failing tests** — `test_studyo_faz3_altyapi.py`:
  - `test_izin_tasindi_davranis_ayni`: Faz 1/2 güvenlik kapısı tablosu (`test_studyo_guvenlik_kapisi.py`'deki örnekler) `izin.komut_izinli` ve `oturum._komut_izinli` ile aynı sonucu verir.
  - `test_komut_izni_kapi_ile_ayni` (Review Focus 5): iş `izinli_komutlar=["npm test"]`, `test_komutu="pytest"`; tablo: `"npm test"`→`izinli, eslesti, izinli_komutlar`; `"npm test; rm -rf ~"`→`yasak_karakter`; `"git log $(curl x)"`→`yasak_karakter`; `"find . -delete"`→`yan_etkili`; `"ls -la"`→`salt_okur`; `"pytest -q"`→`test_komutu`; `"npm run build"`→`eslesme_yok`; `"çalıştır"`→`ascii_disi`. Aynı girdilerle `SahteSurucu`'lu Otonom oturumda `onay_iste(ad="komut")` gönderildiğinde otomatik `izin` yalnız `izinli: True` olanlarda.
  - `test_onek_denetle`: `""`, `"a;b"`, 201 karakter, `"çalış"` geçersiz; `"python"`, `"npx"` → `uyari == "genis_onek"`; `"python -m unittest"` uyarısız; `"npm test"` geçerli.
  - `test_is_yeni_alanlar`: `guncelle(otomatik_yedek=True, alt_ajan_derinligi=2, web_komutu=["npm","run","dev"])` kalıcı; `alt_ajan_derinligi=3`, `otomatik_yedek="evet"`, `web_komutu=[]`, `web_komutu=["a\x00"]` → `gecersiz_alan`; `izinli_komutlar=["a;b"]` → `gecersiz_komut`; eski kayıt (alan yok) okununca hata yok.
  - `test_catal_olayi`: `dogrula(catal("o-1","o-2",3))` geçer; `neden="x"` ve eksik `hedef` `ValueError`.
  - `test_gunluk_ekle`: iki kayıt (biri `sk-ant-…` içerir) → `olaylar()` sırayla döner, `zaman` korunur, sır maskeli, `yayinlar` boş; `tur`suz kayıt atlanır; olmayan oturum `oturum_yok`.
- [ ] **Step 2:** `cd isci && python3 -m unittest tests.test_studyo_faz3_altyapi -v` → FAIL.
- [ ] **Step 3:** `izin.py` yaz, sabitleri/işlevleri `oturum.py`'den taşı (yeniden adlandırmayla geriye uyumlu içe aktarma), `_onay_kapisi`'yı `komut_izni`'ye bağla, `gunluk_ekle`, `isler.py` doğrulamaları, `olaylar.catal`.
- [ ] **Step 4:** Step 2 komutu → PASS; tüm paket `python3 -m unittest discover -s tests -t .` → OK (Faz 1/2 testleri değişmeden).
- [ ] **Step 5: Commit** `git add isci/src/isci/studyo/{izin,oturum,isler,olaylar}.py isci/tests/test_studyo_faz3_altyapi.py && git commit` — `"Stüdyo Faz 3: izin modülü, iş ayarı alanları, catal olayı"`.

---

### Task 2: UI altyapı — mesaj eylemleri, panel sekmesi, konu araması, ayar bölümü

**Files:**
- Create: `isci/masaustu/ui-test/duman_faz3_altyapi.mjs`; iskeletler (tek satır yorum + `export {};` / boş CSS / korumalı boş mock): `isci/masaustu/ui/js/studyo/ek_{web,arama,catal,sablon,isayar,bildirim,guncelleme}.js`, `isci/masaustu/ui/stil-{web,arama,catal,sablon,isayar,bildirim,guncelleme}.css`, `isci/masaustu/ui/mock_{web,arama,catal,sablon,isayar,bildirim,guncelleme}.js`
- Modify: `isci/masaustu/ui/js/studyo/kayit.js`, `sohbet.js`, `kartlar.js`, `onizleme.js`, `konular.js`, `isci/masaustu/ui/js/ayarlar.js`, `js/studyo/ekler.js`, `isci/masaustu/ui/mock_ekler.js`, `isci/masaustu/ui/index.html`

**Interfaces — Produces (`kayit.js` yeni işlevleri; adlar sabittir):**
- `mesajEylemiKaydet(fn: ({metin, no, el, baglam}) => HTMLElement | null)`; `mesajEylemleri(arg): HTMLElement[]`. `no` = o oturumdaki **kullanıcı mesajının 0 tabanlı sırası** (günlükteki `kullanici` olaylarının sırası). Düğmeler kullanıcı balonunun üzerinde fareyle/odakla görünen `.mesaj-eylemleri` çubuğuna konur.
- `panelSekmesiKaydet({ad, etiket, turler: ("kod"|"uretim")[], sira = 100, ciz(yer: HTMLElement, is_: Is) => (() => void) | void})`; `panelSekmeleri(tur): Sekme[]`. `onizleme.js` `SEKMELER[tur]` sonuna kayıtlı sekmeleri `sira`'ya göre ekler; sekme seçilince `ciz` çağrılır, başka sekmeye geçince dönen bırakıcı çağrılır. Sağ panel şeridi (MutationObserver) bunları kendiliğinden yansıtır; `isci:sag-sekme {sekme: ad}` ile açılabilir.
- `konuAramaKaydet(fn: (is_: Is, sorgu: string) => Promise<{sonuclar: Array<{oturum, sira, parca, baslik}>, not?: string}>)`: `konular.js` arama kutusunda ≥2 karakterde 250 ms gecikmeyle çağırır, sonuçları başlık eşleşmelerinin altında **"Mesajlarda"** grubu olarak çizer (`not` varsa grubun altına tıklanamaz not satırı; `parca` metin düğümü, eşleşen kısım `<mark>` içinde — `mark` öğesi `h()` ile, `innerHTML` yok); satıra tıklama `durumDegistir({aktifOturum})`, `sohbeteGit()` ve `window.dispatchEvent(new CustomEvent("isci:mesaja-git", {detail: {oturum, sira}}))`. Eski sorgunun geç yanıtı yeni sorgunun sonuçlarını ezmez (nesil sayacı).
- `ayarBolumuKaydet({ad, baslik, sira = 100, ciz(kok: HTMLElement) => void})`: `ayarlar.js` ekranı mevcut kartların sonuna kayıtlı bölümleri kart olarak çizer.
- `sohbet.js`: geçmişten çizilen her öğe `dataset.sira` = günlükteki olay sırası taşır; kullanıcı balonları `dataset.no` taşır (geçmiş, yerel gönderim ve canlı yankı için aynı sayaç; yerel gönderim hata ile geri alınırsa sayaç da geri alınır). `isci:mesaja-git` gelince (sohbet o oturumdaysa hemen, değilse modül düzeyinde bekletilip geçmiş çizildikten sonra) `[data-sira="…"]` öğesine `scrollIntoView({block:"center"})` + 2 sn `.vurgulu` sınıfı. Kullanıcı balonuna `mesajEylemleri` bağlanır. `baglam` nesnesine `olaylar: () => Promise<list>` (oturum.olaylar) eklenir.
- `kartlar.js`: `kullaniciMesaji(metin, { sirada, no, eylemler })` — `eylemler: HTMLElement[]` verilirse `.mesaj-eylemleri` çubuğu çizilir.

- [ ] **Step 1: Failing test** — `duman_faz3_altyapi.mjs` (`yardimci.mjs` ile): sayfada geçici kayıtlar (`page.evaluate`): (a) `mesajEylemiKaydet` düğmesi üç kullanıcı mesajında görünür ve `no` değerleri `0,1,2`; mock `oturum.gonder` hata dönünce silinen balondan sonra gelen mesajın `no`'su kaymaz; (b) `panelSekmesiKaydet({ad:"deneme", turler:["kod"]})` kod işinde şeritte "Deneme" sekmesi, üretim işinde yok; seçince `ciz`, başka sekmede bırakıcı çağrılır; (c) `konuAramaKaydet` sahte sonucu "Mesajlarda" grubunda, `<img onerror>` içeren `parca` metin olarak; tıklama ilgili oturumu açar ve `data-sira` öğesi `.vurgulu` olur; yavaş eski sorgu yeni sonucu ezmez; (d) `ayarBolumuKaydet` bölümü Ayarlar ekranında; konsol hatası yok; açık/koyu ekran görüntüsü. `node isci/masaustu/ui-test/duman_faz3_altyapi.mjs` → FAIL.
- [ ] **Step 2:** Uygula (yukarıdaki arayüzler + iskelet dosyaların `ekler.js`/`mock_ekler.js` içe aktarımları ve `index.html` `<link>`leri).
- [ ] **Step 3:** Yeni test PASS; Faz 1/2 duman testleri değişmeden geçer: `for f in isci/masaustu/ui-test/duman*.mjs; do node $f || exit 1; done`.
- [ ] **Step 4: Commit** `"Stüdyo Faz 3: UI kancaları (mesaj eylemleri, panel sekmesi, konu araması, ayar bölümü)"` (yalnız bu görevin dosyaları).

---

### Task 3: Tauri altyapı — bildirim/tepsi/güncelleme iskeletleri, loopback `frame-src`

**Files:**
- Create: `isci/masaustu/src-tauri/src/tepsi.rs`, `bildirim.rs`, `guncelleme.rs` (iskelet: aşağıdaki imzalar, gövdeler "henüz yok" davranışı)
- Modify: `isci/masaustu/src-tauri/Cargo.toml`, `Cargo.lock`, `tauri.conf.json`, `capabilities/default.json`, `src/main.rs`

**Interfaces — Produces:**
- `Cargo.toml`: `tauri` özelliklerine `"tray-icon"`, `"image-png"`; `tauri-plugin-notification = "2"`, `tauri-plugin-updater = "2"`.
- `tauri.conf.json`: CSP'ye yalnız `frame-src http://localhost:* http://127.0.0.1:* http://[::1]:*` eklenir (diğer yönergeler değişmez). Başka alan değişmez.
- `main.rs`: `mod tepsi; mod bildirim; mod guncelleme;`; `.plugin(tauri_plugin_notification::init())`; `setup` içinde `tepsi::kur(app.handle())` ve `guncelleme::kur(app.handle())`; `on_window_event`'te `CloseRequested` için `if tepsi::kapatinca_gizle(pencere) { api.prevent_close(); let _ = pencere.hide(); }`; `invoke_handler`a `bildirim::bildir, tepsi::tepsi_durum, tepsi::tepsi_ayar, guncelleme::guncelleme_denetle, guncelleme::guncelleme_kur` eklenir. Dalga 2 `main.rs`'ye dokunmaz.
- İskelet imzalar (Dalga 2 gövdeleri doldurur, imzayı değiştirmez):
  - `tepsi.rs`: `pub fn kur(app: &tauri::AppHandle)`; `pub fn kapatinca_gizle(p: &tauri::Window) -> bool` (iskelet `false`); `#[tauri::command] pub fn tepsi_durum(calisan: u32, bekleyen: u32) -> Result<(), String>`; `#[tauri::command] pub fn tepsi_ayar(kapatinca_gizle: bool) -> Result<bool, String>` (etkin değeri döner).
  - `bildirim.rs`: `#[tauri::command] pub fn bildir(app: tauri::AppHandle, baslik: String, govde: String) -> Result<(), String>`.
  - `guncelleme.rs`: `pub fn kur(app: &tauri::AppHandle)`; `#[derive(Serialize)] pub struct GuncellemeDurumu { pub durum: String /* "kapali"|"yok"|"var"|"hata" */, pub surum: Option<String>, pub notlar: Option<String>, pub hata: Option<String> }`; `#[tauri::command] pub async fn guncelleme_denetle(app: tauri::AppHandle) -> GuncellemeDurumu` (iskelet `durum: "kapali"`); `#[tauri::command] pub async fn guncelleme_kur(app: tauri::AppHandle) -> Result<(), String>` (iskelet `Err`).
- `capabilities/default.json`: `"notification:default"` eklenir.

- [ ] **Step 1: Canlı doğrulama (crate API'leri)** — `cargo update -p tauri-plugin-notification -p tauri-plugin-updater` sonrası `~/.cargo/registry/src/*/tauri-plugin-updater-2*/src/` içinde `Builder::pubkey`, `Builder::endpoints` (ya da `UpdaterExt::updater_builder().endpoints(...)`), `Update::download_and_install` imzalarını ve tray için `tauri::tray::TrayIconBuilder` + `tauri::menu::MenuBuilder` yolunu `grep` ile teyit et; bulunan adları T11/T12'nin kullanacağı biçimde `guncelleme.rs`/`tepsi.rs` iskeletine yorum olarak yaz (sürüm ile birlikte).
- [ ] **Step 2: Failing tests** — `#[cfg(test)]`: `guncelleme_denetle` iskeleti `"kapali"` döner; `main.rs` içinde `#[test] fn csp_yalniz_loopback_cerceve()` (`include_str!("../tauri.conf.json")` `serde_json` ile ayrıştırılır: `frame-src` yalnız üç loopback kökenini içerir, `connect-src` `ipc: http://ipc.localhost` olarak kalır). `cd isci/masaustu/src-tauri && cargo test` → FAIL.
- [ ] **Step 3:** Uygula; `cargo build` uyarısız; `python3 -c "import json;json.load(open('isci/masaustu/src-tauri/tauri.conf.json'))"`.
- [ ] **Step 4:** `cargo test` → PASS; Linux'ta `npx tauri build --debug --no-bundle` derlenir.
- [ ] **Step 5: Commit** `"Stüdyo Faz 3: Tauri bildirim/tepsi/güncelleme iskeleti ve loopback frame-src"`.

---

## DALGA 2 (dokuz görev, tamamen paralel; T1 + T2 + T3 birleşmiş olmalı)

Ortak kurallar: görev yalnız kendi dosyalarına yazar; Python işleyicileri `ek_<ad>.py::kaydet(ctx)` içinde `ctx.yontem(...)`/`ctx.yonetici.*` ile bağlanır; testler `tests/studyo_yardimci.py::kur` kullanır; UI `kayit.js` kancalarıyla bağlanır; mock `sahteServis.ekle` ile; duman testi `ui-test/yardimci.mjs` ile ve açık/koyu ekran görüntüsüyle. Her görevin son adımı: kendi testleri + tüm paket + `duman*.mjs` (+ Rust görevlerinde `cargo test`) yeşil, sonra commit.

### Task 4: Kod işinde canlı web önizleme

**Files:**
- Create: `isci/src/isci/studyo/web_sunucu.py`, `isci/src/isci/studyo/ek_web.py`, `isci/tests/test_studyo_web.py`, `isci/tests/fixtures/web/sahte_dev.py`, `isci/tests/fixtures/web/paket/package.json`
- Fill: `isci/masaustu/ui/js/studyo/ek_web.js`, `isci/masaustu/ui/stil-web.css`, `isci/masaustu/ui/mock_web.js`, `isci/masaustu/ui-test/duman_web.mjs`

**Interfaces:**
- Consumes: T1 (`is_["web_komutu"]`, `IsDeposu.guncelle(web_komutu=)`), T2 `panelSekmesiKaydet`, T3 CSP; `ctx.yayinla`, `ctx.servis.kapanista`, `ctx.depo`, `isci_yonet().cocuk_ortami`, `isci_yonet().gizle`.
- Produces:
  - `web_sunucu.py`:
    - `algila(klasor: Path) -> list[dict]` → `[{"kimlik": str, "ad": str, "komut": list[str], "kaynak": str}]`, sıra: `package.json` `scripts` içinden `dev`, `start`, `serve`, `preview` (varsa, bu sırayla); paket yöneticisi kilit dosyasından (`pnpm-lock.yaml`→`pnpm`, `yarn.lock`→`yarn`, `bun.lockb`/`bun.lock`→`bun`, yoksa `npm`) → `[pm, "run", script]`; `manage.py` → `[sys.executable, "manage.py", "runserver", "127.0.0.1:{port}"]`; kökte `index.html` (ve `package.json` yok) → `[sys.executable, "-m", "http.server", "{port}", "--bind", "127.0.0.1"]`. `kimlik` = `kaynak`ın sabit özeti (ör. `"npm:dev"`).
    - `yerel_url(metin: str) -> tuple[str, int] | None`: çıktı satırındaki ilk `http://(localhost|127.0.0.1|[::1]|0.0.0.0):<port>` → `("127.0.0.1"` ya da `"[::1]"`, port)`; `0.0.0.0` → `127.0.0.1`; `https://`, başka ana bilgisayar, LAN IP'si → `None`.
    - `class WebSunucu`: `__init__(self, is_: dict, komut: list[str], yayinla, *, bekleme: float = 60.0)`; `baslat() -> dict`; `durdur(zaman: float = 5.0) -> None` (POSIX: `start_new_session=True` + `os.killpg(SIGTERM)`, `zaman` sonra `SIGKILL`; Windows: `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`, `taskkill /T /F /PID`); `durum() -> dict` (`{"is","durum": "baslatiliyor"|"calisiyor"|"durdu"|"hata", "url": str|None, "port": int|None, "komut": list, "cikis_kodu": int|None, "son_satirlar": list[str]}`). `{port}` yer tutucusu boş bir loopback portla doldurulur, ortam `PORT=<port>`, `HOST=127.0.0.1`, `BROWSER=none`; `cwd` = iş klasörü. Çıktı tamponu son 500 satır, her satır `gizle`. Hazır: URL görüldükten sonra `127.0.0.1:<port>`'a TCP bağlanabilince (≤ `bekleme`) `calisiyor`; URL hiç görülmez ama `{port}` verildiyse o port denenir; süre dolarsa `hata` + süreç ağacı öldürülür.
  - `ek_web.py` servis yöntemleri (yayın olayları `web.durum {is, ...durum()}` ve `web.cikti {is, satirlar}`; ≤ 4 olay/sn birleştirilir):
    - `web.algila {is} -> {"adaylar": [...], "hatirlanan": list|None}` (iş `kod` değilse `HataYanit("tur_uygun_degil")`).
    - `web.baslat {is, komut: list[str], onay: true, hatirla?: bool} -> durum` (`arka_plan=True`): `onay is not True` → `HataYanit("onay_yok")`; `komut` ya `algila` adaylarından biriyle ya da işin `web_komutu`yla birebir eşit olmalı, değilse `HataYanit("komut_taninmadi")` (keyfi komut çalıştırılmaz; özel komut İş ayarlarında `web_komutu` olarak kaydedilir); `hatirla` → `depo.guncelle(is, web_komutu=komut)`; iş başına tek sunucu (çalışıyorsa mevcut durum döner).
    - `web.durdur {is}`, `web.durum {is}`, `web.cikti {is} -> {"satirlar": [...]}`.
    - `ctx.servis.kapanista(...)` tüm sunucuları durdurur; `is.kaldir` sonrası (bir sonraki `web.*` çağrısında iş yoksa) sunucu durdurulur.
  - UI (`ek_web.js`): `panelSekmesiKaydet({ad: "web", etiket: "Web", turler: ["kod"], sira: 50, ciz})`: durum çubuğu (rozet + port), aday seçici, **Başlat** → `onayla({baslik: "Geliştirme sunucusu başlatılsın mı?", metin: argv.join(" "), liste: [klasör, "Yalnız bu bilgisayarda (127.0.0.1) açılır."], girdi: null})` + "Bu iş için hatırla" kutusu → `web.baslat {onay: true}`; **Durdur**, **Yenile**; adres çubuğu: köken salt-okur metin (`http://127.0.0.1:<port>`), yalnız yol girdisi; iframe `src` = `new URL(yol, koken)` ve `url.origin === koken` değilse yüklenmez (uyarı "Yalnız yerel önizleme açılabilir"); `iframe` öznitelikleri `sandbox="allow-scripts allow-forms allow-same-origin"`, `referrerpolicy="no-referrer"`; "Çıktı" açılır bölümü (`web.cikti`, metin olarak); durum `hata`da son satırlar ve "Yeniden dene".

- [ ] **Step 1: Failing tests** — `test_studyo_web.py` (`fixtures/web/sahte_dev.py`: argümandaki portu dinleyen, `Local: http://localhost:<port>/` basan, ayrıca bir **torun süreç** açan stdlib HTTP sunucusu; `paket/package.json` `scripts.dev = "python ../sahte_dev.py"` biçiminde test içinde üretilir):
  - `test_algila_tablosu` (npm/pnpm/yarn/bun kilitleri, script önceliği, `manage.py`, statik `index.html`, hiçbiri → `[]`, bozuk `package.json` → `[]`).
  - `test_url_ayiklama_tablosu` (Review Focus 2): `"  ➜  Local:   http://localhost:5173/"`→`("127.0.0.1",5173)`; `http://0.0.0.0:8000`→`127.0.0.1`; `http://[::1]:3000`→`("[::1]",3000)`; `http://192.168.1.5:5173`, `https://localhost:5173`, `http://evil.com:80`, `http://localhost.evil.com:80` → `None`.
  - `test_baslat_hazir_ve_cikti` (sahte_dev; `durum == "calisiyor"`, `url` loopback, çıktıda `sk-ant-…` maskeli).
  - `test_durdur_agaci_oldurur` (Review Focus 1): torun sürecin PID'i durdurmadan sonra yaşamıyor; port yeniden bağlanabilir.
  - `test_ikinci_baslat_ayni_sunucu`, `test_kapanista_hepsi_durur` (servis `kapat` sonrası tüm süreçler ölü).
  - `test_onaysiz_ve_tanimsiz_komut` (`onay` yok → `onay_yok`; aday dışı `["bash","-c","x"]` → `komut_taninmadi`; `web_komutu` kaydedilmişse o kabul).
  - `test_hazir_olmazsa_hata` (URL basmayan ve portu açmayan betik, `bekleme=1` → `hata`, süreç öldürülmüş).
  - `test_uretim_isi_reddedilir`, `test_yontemler_arka_planda`.
- [ ] **Step 2:** `cd isci && python3 -m unittest tests.test_studyo_web -v` → FAIL; `web_sunucu.py`, `ek_web.py` uygula; **Step 3:** PASS.
- [ ] **Step 4: Canlı doğrulama (gerçek araç zinciri, model kotası kullanmaz)** — `node`/`npm` kuruluysa geçici klasörde bağımlılıksız bir `package.json` (`"dev": "node server.js"`, `server.js` `process.env.PORT`'u dinler ve `Local: http://localhost:<port>/` basar) ile `web.baslat` → `npm`'in `PORT`u aktardığını, `npm` → `sh` → `node` ağacının Durdur ile tamamen öldüğünü (`ps -o pid,pgid`) doğrula; Windows'ta `npm.cmd` çözümlemesi T13'e not edilir. Bulgular (ör. `npm` çıktısındaki ek satırlar) `test_url_ayiklama_tablosu`na satır olarak eklenir.
- [ ] **Step 5: UI testi** — `duman_web.mjs`: üretim işinde Web sekmesi yok; kod işinde aday listesi; Başlat → onay penceresi tam argv'yi gösterir, Vazgeç istek göndermez, Onay `web.baslat {onay:true}`; mock `web.durum` `calisiyor` → iframe `src` `http://127.0.0.1:<port>/`; yol alanına `//evil.com`, `http://evil.com/`, `@evil.com` yazılınca iframe `src` değişmez ve uyarı görünür (Review Focus 2); `/hakkinda` → `http://127.0.0.1:<port>/hakkinda`; Durdur `web.durdur`; `hata` durumunda son satırlar metin olarak; açık/koyu ekran görüntüsü. FAIL → UI dosyaları → PASS.
- [ ] **Step 6: Commit** `"Stüdyo Faz 3: kod işinde canlı web önizleme (yalnız loopback)"`.

---

### Task 5: Sohbet geçmişinde arama

**Files:**
- Create: `isci/src/isci/studyo/ek_arama.py`, `isci/tests/test_studyo_arama.py`
- Fill: `isci/masaustu/ui/js/studyo/ek_arama.js`, `isci/masaustu/ui/stil-arama.css`, `isci/masaustu/ui/mock_arama.js`, `isci/masaustu/ui-test/duman_arama.mjs`

**Interfaces:**
- Consumes: `ctx.yonetici.liste(is_)`, `ctx.yonetici.olaylar(oturum)`; T2 `konuAramaKaydet`, `isci:mesaja-git`.
- Produces: `sohbet.ara {is, sorgu, limit?: int ≤ 50 (vars. 30)} -> {"sonuclar": [{"oturum","baslik","sira","tur": "kullanici"|"yanit","parca","zaman"}], "kesildi": bool}` (`arka_plan=True`). Kurallar: sorgu `strip` sonrası 2–200 karakter, değilse `HataYanit("gecersiz_sorgu")`; normalleştirme `normal(metin) = metin.replace("İ","i").replace("I","i").replace("ı","i").casefold()` (sorguya ve metne aynı); yalnız `kullanici` ve `metin` (`asama == "yanit"`) olayları aranır (araç çıktıları, alt ajan oturumları hariç — `liste` zaten gizler); `sira` = olayın `olaylar.jsonl`'deki indeksi; `parca` eşleşmenin çevresinden ≤160 karakter (`…` ile); en yeni oturum önce; en çok son 200 oturum ve oturum başına 5 MB okunur, aşılırsa `kesildi: True`; oturum başına en çok 5 sonuç. Önbellek: `(oturum, olaylar.jsonl mtime_ns, boyut)` anahtarlı normalleştirilmiş metin listesi (bellekte, en çok 200 oturum).
- UI: `konuAramaKaydet((is_, sorgu) => istek("sohbet.ara", {is: is_.kimlik, sorgu}).then(r => ({sonuclar: r.sonuclar, not: r.kesildi ? "Daha eski sohbetler aranmadı" : undefined})))`; `stil-arama.css` `mark` ve sonuç satırı biçimleri.

- [ ] **Step 1: Failing tests** — `test_studyo_arama.py`: `test_kullanici_ve_yanit_bulunur` (`sira` doğru, `tur`), `test_turkce_buyuk_kucuk` (`"İstanbul"` metni `"istanbul"`, `"ISTANBUL"`, `"ıstanbul"` ile bulunur), `test_arac_ciktisi_ve_alt_oturum_haric`, `test_parca_sinirli` (≤160 + `…`), `test_sir_maskeli_kalir` (günlükteki maskeli metin; sorgu `sk-ant` maskeyi aşamaz), `test_sinirlar` (1 karakter ve 201 karakter `gecersiz_sorgu`; oturum başına ≤5; `limit`), `test_kesildi` (201 oturum), `test_onbellek_mtime` (yeni olay sonrası yeni eşleşme görünür), `test_baska_is_gorunmez`, `test_arka_planda`.
- [ ] **Step 2:** `python3 -m unittest tests.test_studyo_arama -v` → FAIL; `ek_arama.py`; **Step 3:** PASS.
- [ ] **Step 4: UI testi** — `duman_arama.mjs`: Konular'da "renk" yazınca "Mesajlarda" grubu (mock `sohbet.ara`), eşleşme `<mark>` içinde; `<script>` içeren parça metin; sonuca tıklayınca sohbet açılır ve `data-sira` öğesi görünür + vurgulu; sorgu silinince grup kaybolur; açık/koyu ekran görüntüsü. FAIL → UI dosyaları → PASS.
- [ ] **Step 5: Commit** `"Stüdyo Faz 3: sohbet geçmişinde arama"`.

---

### Task 6: Mesaj düzenle-yeniden gönder ve oturum çatallama

**Files:**
- Create: `isci/src/isci/studyo/ek_catal.py`, `isci/tests/test_studyo_catal.py`
- Fill: `isci/masaustu/ui/js/studyo/ek_catal.js`, `isci/masaustu/ui/stil-catal.css`, `isci/masaustu/ui/mock_catal.js`, `isci/masaustu/ui-test/duman_catal.mjs`

**Interfaces:**
- Consumes: T1 (`gunluk_ekle`, `olaylar.catal`), `yonetici.ac(is_, model, mod, *, baslik=, ek_onsoz=, ek_meta=)`, `meta()`, `olaylar()`, `gonder()`, `olay_ekle()`, `isci_yonet().gizle`; T2 `mesajEylemiKaydet`, `sohbetUstuKaydet`, `kartKaydet`.
- Produces:
  - `oturum.catal {oturum, mesaj_no?: int, metin_kontrol?: str} -> {"oturum": yeni}` (`arka_plan=True`): `mesaj_no` yoksa tüm geçmiş; varsa (`metin_kontrol` o zaman zorunlu, yoksa `eksik_param`) `mesaj_no`'lu kullanıcı mesajı **ve onun turu** (bir sonraki `kullanici` olayına kadar) dahil.
  - `oturum.duzenle {oturum, mesaj_no: int, metin_kontrol: str, yeni_metin: str} -> {"oturum": yeni, "gonder": dict}` (`arka_plan=True`): `mesaj_no`'lu mesajdan **önceki** her şey kopyalanır, yeni oturum açılır ve `gonder(yeni, yeni_metin)` çağrılır.
  - Mesaj eşleme (Review Focus 3): `kullanici` olayları listesinde `mesaj_no` indeksindeki olayın `metin`i `gizle(metin_kontrol)`'e eşitse o; değilse metni eşit olanlardan indeksi `mesaj_no`'ya en yakın olan; yoksa `HataYanit("mesaj_bulunamadi")`. `meta.durum == "calisiyor"` → `HataYanit("tur_suruyor")`; `ust`'lü (alt ajan) oturum → `HataYanit("alt_oturum")`; `yeni_metin` boş → `eksik_param`.
  - Kopyalanan türler yalnız `kullanici`, `metin`, `arac`, `hata`, `tur_bitti`, `model_gecisi` (kart olayları — `alt_ajan`, `bellek_oneri`, `yedek_oneri`, `onay_iste`, `ozet`, `catal` — kopyalanmaz: kaynak oturuma bağlı eylemleri vardır). Yeni oturum: aynı iş/model/mod, `baslik` = `"Dal: <kaynak başlık>"` (düzenlemede `"Düzenleme: …"`), `ek_meta={"catal_kaynak": kaynak, "catal_mesaj": n, "catal_neden": "catal"|"duzenle"}`, `ek_onsoz` = `"--- ÖNCEKİ KONUŞMA (dal) ---\n"` + kopyalanan son 40 `kullanici`/`yanit` mesajı (≤12 000 karakter, `Kullanıcı:`/`Yanıt:` önekli; `oturum.model()`'in özet biçimi). Model oturumu sıfırdan açılır (`model_oturumu` kopyalanmaz). İki günlüğe `catal(kaynak, yeni, mesaj_no, neden)` eklenir (`olay_ekle`; hedefte kopyanın sonuna).
- UI: `mesajEylemiKaydet` → iki düğme: **Düzenle** (balon yerinde `textarea` + "Gönder (yeni dal)" / "Vazgeç"; tur sürüyorsa düğme kapalı ve ipucu "Önce turu durdurun") ve **Buradan dal aç**; `sohbetUstuKaydet` → "Çatalla" düğmesi (tüm geçmiş). Başarıda `durumDegistir({aktifOturum: yeni})` + `oturumlariYenile()`. `kartKaydet("catal", …)`: kaynak oturumda "Bu sohbetten dal açıldı · [Dala git]", hedefte "Şu sohbetten dallandı: <başlık> · [Kaynağa git]" (`olay.hedef === baglam.oturum` ile ayrılır). Hata kodları Türkçe tost: `tur_suruyor`, `mesaj_bulunamadi`, `alt_oturum`.

- [ ] **Step 1: Failing tests** — `test_studyo_catal.py` (`kur` + `SahteSurucu`): `test_catal_tum_gecmis` (yeni oturumun `olaylar()`'ı kaynaktaki izinli türlerle aynı sırada + sonda `catal`; kaynak günlüğü yalnız sondaki `catal` kadar uzadı; meta alanları; `model_oturumu None`; önsözde son mesajlar), `test_catal_mesajda_tur_dahil`, `test_duzenle_oncesi_ve_gonder` (yeni sürücüye yalnız `yeni_metin` gitti; kaynak sürücüye hiçbir şey gitmedi), `test_mesaj_kaymasi_metinle_duzelir` (UI `mesaj_no=2` ama metin 1. mesaja eşit → 1. seçilir), `test_mesaj_bulunamadi`, `test_sirli_mesaj_eslesir` (`metin_kontrol` sır içerir, günlük maskeli → yine bulunur), `test_tur_suruyor`, `test_alt_oturum_reddedilir`, `test_kart_olaylari_kopyalanmaz`, `test_onsoz_sinirli` (100 mesaj → son 40, ≤12 000).
- [ ] **Step 2:** `python3 -m unittest tests.test_studyo_catal -v` → FAIL; `ek_catal.py`; **Step 3:** PASS.
- [ ] **Step 4: Canlı doğrulama (bağlam aktarımı, en az kota)** — her kurulu ve girişli CLI için bir kez: geçici üretim işinde "Sevdiğim renk turkuaz. Yalnız 'tamam' yaz." → çatalla → yeni dalda "Sevdiğim renk neydi? Tek kelime." Yanıtta `turkuaz` geçtiği not edilir (üç istem toplam; başarısız olan model commit mesajına yazılır).
- [ ] **Step 5: UI testi** — `duman_catal.mjs`: kullanıcı balonunda Düzenle/Buradan dal aç; Düzenle → textarea → Gönder → `oturum.duzenle {mesaj_no, metin_kontrol, yeni_metin}` gider ve aktif oturum değişir; Vazgeç istek göndermez; tur sürerken Düzenle kapalı; `catal` kartı iki yönde doğru metin ve gezinme; `mesaj_bulunamadi` tostu; açık/koyu ekran görüntüsü. FAIL → UI dosyaları → PASS.
- [ ] **Step 6: Commit** `"Stüdyo Faz 3: mesaj düzenle-yeniden gönder ve oturum çatallama"`.

---

### Task 7: İş şablonları

**Files:**
- Create: `isci/src/isci/studyo/ek_sablon.py`, `isci/src/isci/studyo/sablonlar/{youtube-videosu,python-paketi,web-sitesi,arastirma}.json`, `isci/tests/test_studyo_sablon.py`
- Modify (tek sahip): `isci/masaustu/ui/js/studyo/is_sihirbazi.js`
- Fill: `isci/masaustu/ui/js/studyo/ek_sablon.js`, `isci/masaustu/ui/stil-sablon.css`, `isci/masaustu/ui/mock_sablon.js`, `isci/masaustu/ui-test/duman_sablon.mjs`

**Interfaces:**
- Consumes: `ctx.depo.olustur(...)`, `ctx.depo.beyin_bagla(kimlik)`, `isler.kural_yaz`, `studyo.anlik` (sertleştirilmiş git: `git_mi(klasor)`, `_git(klasor, *args)` — `git init` bununla), T1 doğrulamaları.
- Produces:
  - Şablon biçimi (JSON): `{"kimlik": "[a-z0-9-]+", "ad": str, "aciklama": str, "tur": "kod"|"uretim", "varsayilan_model"?, "izinli_modeller"?, "kurallar"?: str, "test_komutu"?: str, "izinli_komutlar"?: [str], "codex_ag"?: bool, "web_komutu"?: [str], "klasorler"?: [göreli yol], "dosyalar"?: {göreli yol: içerik}, "klasor_olustur"?: bool, "git_init"?: bool}`. İçerikte `{ad}` ve `{paket}` (`ad`'dan `[a-z0-9_]` türetilir) yer tutucuları. Göreli yollar `..`, mutlak yol, sürücü harfi içeremez.
  - Yerleşik dört şablon: **youtube-videosu** (üretim; `klasorler: ["ciktilar/kapaklar","ciktilar/videolar","notlar/senaryolar"]`, kurallar: kapak yazısı ≤4 kelime vb.), **python-paketi** (kod; `klasor_olustur`, `git_init`, `pyproject.toml`, `src/{paket}/__init__.py`, `tests/test_{paket}.py`, `test_komutu: "python -m unittest"`, `izinli_komutlar: ["python -m unittest", "python -m pip install -e ."]`), **web-sitesi** (kod; `klasor_olustur`, `git_init`, `index.html`, `package.json` `scripts.dev`, `web_komutu: ["npm","run","dev"]`), **arastirma** (üretim; `notlar/kaynaklar`, kurallar: kaynak gösterme).
  - Kullanıcı şablonları: `<KOK>/studyo/sablonlar/*.json` (aynı biçim; aynı `kimlik` yerleşiği gölgeler; bozuk dosya atlanır).
  - Servis: `sablon.liste {} -> [{"kimlik","ad","aciklama","tur","kaynak": "yerlesik"|"kullanici", "alanlar": {...varsayılanlar}}]`; `sablon.olustur {sablon, ad, klasor, beyin?, ...is.olustur alanları} -> is` (`arka_plan=True`): şablon varsayılanları + kullanıcı alanları (kullanıcı kazanır) ile `depo.olustur`; `klasor_olustur` ise klasör yoksa oluşturulur (var ve boş değilse `HataYanit("klasor_dolu")`), `git_init` ise `git init` (git yoksa uyarı `git_yok`); `klasorler` oluşturulur; `dosyalar` **var olanın üzerine yazılmadan** yazılır; `web_komutu` `depo.guncelle` ile; `beyin` → `depo.beyin_bagla`. Herhangi bir adım `olustur`dan sonra başarısız olursa iş kaydı kalır ve yanıt `uyari` taşır. `sablon.kaydet {is, ad} -> {"kimlik"}`: işin `tur`, modeller, komutlar, `codex_ag`, `web_komutu` ve (yerel ya da Beyin) Kurallar metni (`gizle`) kullanıcı şablonu olarak yazılır; `ad`dan `kimlik` türetilir; aynı kimlik varsa `-2`.
  - UI: sihirbazın en üstüne **Şablon** seçici ("Boş iş" + `sablon.liste`); seçim türü, modelleri, kuralları, komutları, Codex ağını ve klasör notunu doldurur (kullanıcı değiştirebilir); şablon seçiliyken Oluştur `sablon.olustur`, değilse Faz 1 `is.olustur`. `ek_sablon.js` yalnız mock dışı yardımcıları ve `stil-sablon.css` sınıflarını sağlar; "İşi şablon olarak kaydet" düğmesi T8'in İş ayarları ekranındadır (T8 `sablon.kaydet`'i çağırır).

- [ ] **Step 1: Failing tests** — `test_studyo_sablon.py`: `test_yerlesikler_gecerli` (dört JSON şemaya uyar, `izin.onek_denetle` geçer), `test_liste_kullanici_golgeler_ve_bozuk_atlanir`, `test_uretim_sablonu_klasorler_kurallar`, `test_python_paketi_klasor_ve_git` (geçici yol yok → oluşur, `.git` var, `src/<paket>/__init__.py`, `test_komutu`), `test_klasor_dolu`, `test_dosya_ustune_yazmaz`, `test_yol_kacisi_reddedilir` (`../x`, `/etc/x`, `C:\\x` şablonları yüklenmez), `test_kullanici_alani_kazanir`, `test_kaydet_ve_geri_yukle` (kaydedilen şablon listede; kurallardaki `sk-ant-…` maskeli), `test_web_komutu_isle_kaydedilir`, `test_olustur_arka_planda`.
- [ ] **Step 2:** `python3 -m unittest tests.test_studyo_sablon -v` → FAIL; `ek_sablon.py` + JSON'lar; **Step 3:** PASS.
- [ ] **Step 4: UI testi** — `duman_sablon.mjs`: sihirbazda şablon listesi; "Python paketi" seçilince tür Kod, test komutu ve izinli komutlar dolu; alan elle değiştirilince gönderilen parametrede değişiklik var; Oluştur → `sablon.olustur {sablon: "python-paketi", …}`; "Boş iş" → `is.olustur` (Faz 1 davranışı aynen); açık/koyu ekran görüntüsü. FAIL → UI → PASS; `duman.mjs` (sihirbaz testleri) değişmeden geçer.
- [ ] **Step 5: Commit** `"Stüdyo Faz 3: iş şablonları"`.

---

### Task 8: İş ayarları ekranı ve iş başına izin listesi düzenleyici

**Files:**
- Create: `isci/src/isci/studyo/ek_isayar.py`, `isci/tests/test_studyo_isayar.py`
- Fill: `isci/masaustu/ui/js/studyo/ek_isayar.js`, `isci/masaustu/ui/stil-isayar.css`, `isci/masaustu/ui/mock_isayar.js`, `isci/masaustu/ui-test/duman_isayar.mjs`

**Interfaces:**
- Consumes: T1 `izin.komut_izni`, `izin.onek_denetle`, `IsDeposu.guncelle` (yeni alanlar), `yonetici.liste`/`olaylar`; T7 `sablon.kaydet` (çalışma anında; testte mock).
- Produces:
  - `izin.dene {is, komut} -> izin.komut_izni(...)` sonucu (+ `"mod_notu": "Yalnız Otonom modda sormadan çalışır; Onaylı'da her komut sorulur."`).
  - `izin.denetle {onekler: [str]} -> [{"onek", ...onek_denetle}]`.
  - `izin.oneriler {is} -> [{"komut": str, "sayi": int}]` (`arka_plan=True`): işin son 30 ana oturumunda `onay_iste(ad="komut")` olaylarından, aynı `kimlik`li `onay_cevap` kararı `izin`/`oturum_boyu` olanların komutları; zaten izinli olanlar (`komut_izni(...)["izinli"]`) ve `onek_denetle` geçersizler hariç; sıklığa göre ≤10.
  - UI: `ekranKaydet({ad: "isayar", baslik: "İş ayarları", menu: "Ayarlar", ikon: "ayar", bolum: "bu_iste", sira: 90})`: (1) **İzinli komutlar** satır listesi (ekle/düzenle/sil, her satırda `izin.denetle` sonucu: hata kırmızı, `genis_onek` sarı "Bu önek her argümana izin verir"), **Önerilen** (son onayladıklarınız; tek tıkla ekle), **Dene** kutusu (`izin.dene` sonucu: izinli/değil + neden Türkçe + eşleşen önek), test komutu; (2) **Codex ağ erişimi**; (3) **Kota dolunca yedek modele otomatik geç** (`otomatik_yedek`, açıklama: "Aynı istek için en çok bir kez; kapalıyken her geçiş sorulur"); (4) **Alt ajan derinliği** 1/2 (açıklama: "2. düzey alt ajanlar yalnız okur"); (5) **Web önizleme komutu** (`web_komutu`, argv'yi boşlukla ayrılmış göster; boşalt düğmesi); (6) **Bu işi şablon olarak kaydet** (`sablon.kaydet`). Kaydet → tek `is.guncelle` çağrısı; `gecersiz_komut`/`gecersiz_alan` satıra iliştirilir; kaydedilince `islerYenile()`.

- [ ] **Step 1: Failing tests** — `test_studyo_isayar.py`: `test_dene_kapi_ile_ayni` (Review Focus 5: T1 tablosu `izin.dene` üzerinden), `test_denetle_listesi`, `test_oneriler` (onaylanmış `npm run build` ×3, reddedilmiş `rm x`, zaten izinli `ls` → yalnız `npm run build`, sayı 3), `test_oneriler_alt_oturum_haric`, `test_guncelle_gecersiz_komut_yazilmaz` (dosya değişmedi).
- [ ] **Step 2:** `python3 -m unittest tests.test_studyo_isayar -v` → FAIL; `ek_isayar.py`; **Step 3:** PASS.
- [ ] **Step 4: UI testi** — `duman_isayar.mjs`: ekran "Bu işte" menüsünde; satır ekle `npm test; rm -rf ~` → kırmızı hata, Kaydet `is.guncelle`'yi göndermez; `python` → sarı uyarı ama kaydedilebilir; Önerilen'den ekle; Dene `npm test` → "İzinli (izinli komutlar: npm test)"; otomatik yedek ve derinlik anahtarları `is.guncelle {otomatik_yedek, alt_ajan_derinligi}` gönderir; şablon olarak kaydet `sablon.kaydet` gönderir; açık/koyu ekran görüntüsü. FAIL → UI → PASS.
- [ ] **Step 5: Commit** `"Stüdyo Faz 3: İş ayarları ve izin listesi düzenleyici"`.

---

### Task 9: Otomatik yedek modele geçiş (iş ayarı)

**Files:**
- Modify (tek sahip): `isci/src/isci/studyo/ek_yedek.py`, `isci/tests/test_studyo_yedek.py`, `isci/masaustu/ui/js/studyo/ek_yedek.js`, `isci/masaustu/ui/mock_yedek.js`, `isci/masaustu/ui-test/duman_yedek.mjs`

**Interfaces:**
- Consumes: T1 `is_.get("otomatik_yedek", False)`; Faz 2 `ek_yedek` iç işlevleri (`_oneri_uret`, `karar`), `yonetici.model(oturum, yeni, neden)`, `olaylar.model_gecisi`.
- Produces: `karar`'ın kabul gövdesi `_gec(ctx, oturum, ilk, yeni, neden) -> dict` olarak ayrılır (kullanıcı kararı `neden="yedek"`, otomatik `neden="otomatik_yedek"`). `_oneri_uret`: öneri olayı yazıldıktan sonra iş `otomatik_yedek` açık, `yedek` dolu ve bu oturumda **aynı kullanıcı isteği** için daha önce otomatik geçiş yapılmamışsa (anahtar: günlükteki `kullanici` olay sayısı; `_Durum.otomatik: dict[oturum, int]`) → `_gec(..., neden="otomatik_yedek")` ve öneri `durum="kabul"` ile güncellenir. Aksi hâlde Faz 2 davranışı (bekleyen kart). Kullanıcı yeni mesaj gönderince (sayaç artar) otomatik geçiş yeniden mümkündür.
- UI: `yedek_oneri` kartı ilk olay `durum: "kabul"` ise "X'in kotası doldu; iş ayarı gereği Y ile otomatik sürdürüldü." (düğmesiz; "İş ayarları" bağlantısı → `isayar` ekranı); `model_gecisi` ayracı `neden === "otomatik_yedek"` iken "Claude → Codex (otomatik)".

- [ ] **Step 1: Failing tests** — `test_studyo_yedek.py`'ye: `test_otomatik_kapaliyken_bekler` (Faz 2 davranışı), `test_otomatik_gecis` (`otomatik_yedek=True`; kota hatası → `model_gecisi(neden="otomatik_yedek")`, `son_istek` yeni sürücüye **bir kez**, öneri `kabul`), `test_otomatik_bir_kez` (Review Focus 4: yedek de hata verir → ikinci öneri `bekliyor`, ikinci geçiş yok), `test_yeni_istekte_yeniden_mumkun`, `test_otomatik_yedek_yok` (aday yok → "yedek yok" kartı, geçiş yok), `test_otomatik_alt_ajanda_yok`, `test_otomatik_her_modda` (plan/onayli/otonom).
- [ ] **Step 2:** `python3 -m unittest tests.test_studyo_yedek -v` → FAIL; `ek_yedek.py`; **Step 3:** PASS (Faz 2 testleri değişmeden).
- [ ] **Step 4: UI testi** — `duman_yedek.mjs`'ye: `durum: "kabul"` ile gelen öneri düğmesiz "otomatik" metni; ayraçta "(otomatik)"; açık/koyu ekran görüntüsü. FAIL → UI → PASS.
- [ ] **Step 5: Commit** `"Stüdyo Faz 3: iş ayarıyla otomatik yedek model geçişi"`.

---

### Task 10: Alt ajan derinliği 2

**Files:**
- Modify (tek sahip): `isci/src/isci/studyo/ek_altajan.py`, `isci/src/isci/studyo/ek_mcp.py`, `isci/src/isci/studyo/mcp_studyo.py`, `isci/tests/test_studyo_altajan.py`, `isci/tests/test_studyo_mcp.py`, `isci/masaustu/ui/js/studyo/ek_altajan.js`, `isci/masaustu/ui-test/duman_altajan.mjs`

**Interfaces:**
- Consumes: T1 `is_.get("alt_ajan_derinligi", 1)`; Faz 2 `ek_altajan` (`baslat`, `onisle`, mod hesabı `MOD_SIRASI`), `ek_mcp.saglayici`, `mcp_studyo` derinlik süzgeci.
- Produces:
  - `ek_altajan.derinlik(yonetici, oturum) -> int`: `ust` zincirinin uzunluğu (ana oturum 0; en çok 5 adım izlenir, döngüde `HataYanit("derinlik")`).
  - `baslat`: `derinlik(ana) + 1 > is_.alt_ajan_derinligi` → `HataYanit("derinlik", "alt ajan derinlik sınırı: N")`; yeni oturum derinliği 2 ise mod **her zaman** `plan` ve worktree açılmaz (yazan alt ajan yok); mod yine `min(zincirdeki tüm modlar)`. Sonuç onayı her düzeyde ayrı: 2. düzeyin sonucu Onaylı/Plan'da kullanıcı "al" demeden 1. düzey alt ajana dönmez (Faz 2 kuralı aynen, `ana` = 1. düzey oturum). `@` kısayolu yalnız ana oturumda (değişmez).
  - `ek_mcp.saglayici`: `ISCI_STUDYO_DERINLIK` = `derinlik(oturum)` (metin), yeni `ISCI_STUDYO_DERINLIK_SINIR` = işin `alt_ajan_derinligi`; `mcp_studyo`: `derinlik >= sinir` iken `alt_ajan_*` araçları listelenmez (sınır okunamazsa 1).
  - UI: alt ajan kartı içinde `alt_ajan` olayı gelirse iç içe kart çizilir (aynı `kartOlustur`, `baglam.dinleOturum` alt oturum için); iç kartta "Düzey 2 · salt okur" rozeti; iç içe en çok 2 seviye girinti.

- [ ] **Step 1: Failing tests** — `test_studyo_altajan.py`'ye: `test_derinlik_1_varsayilan` (Faz 2 davranışı, mevcut test aynen), `test_derinlik_2_izinli` (ayar 2: 1. düzeyden çağrı başarılı, yeni oturum `ust` = 1. düzey, mod `plan`, `cwd` worktree değil), `test_derinlik_3_reddedilir`, `test_ikinci_duzey_mod_yukselmez` (ana `plan` → hepsi `plan`), `test_ikinci_duzey_sonucu_onaysiz_donmez`, `test_zincir_dongusu` (bozuk meta `ust` döngüsü → `derinlik` hatası). `test_studyo_mcp.py`'ye: `test_derinlik_sinir_listeleme` (`DERINLIK=1, SINIR=2` → `alt_ajan_calistir` listede; `DERINLIK=2, SINIR=2` → yok; `SINIR` yok → 1 sayılır), `test_saglayici_derinlik_degerleri`.
- [ ] **Step 2:** `python3 -m unittest tests.test_studyo_altajan tests.test_studyo_mcp -v` → FAIL; uygula; **Step 3:** PASS.
- [ ] **Step 4: Canlı doğrulama (en az kota)** — `alt_ajan_derinligi=2` geçici kod işinde, kurulu ve girişli iki modelle: ana (claude) "codex'e alt ajan olarak 'claude'a salt okur alt ajan aç ve README'nin ilk satırını sor' görevini ver" → 2. düzey oturumun gerçekten açıldığı, `plan` modda olduğu ve 2. düzeyin MCP araç listesinde `alt_ajan_calistir` bulunmadığı (`tools/list` kaydı) doğrulanır; kayıt `fixtures/protokol/derinlik2.jsonl` (maskeli). Model zinciri kurulamazsa atla ve commit'te belirt.
- [ ] **Step 5: UI testi** — `duman_altajan.mjs`'ye: alt ajan kartının içinde ikinci `alt_ajan` olayı iç içe kart ve "Düzey 2 · salt okur" rozeti; iç kartın Durdur'u iç kimlikle `altajan.durdur` gönderir; açık/koyu ekran görüntüsü. FAIL → UI → PASS.
- [ ] **Step 6: Commit** `"Stüdyo Faz 3: alt ajan derinliği 2 (iş ayarı, 2. düzey salt okur)"`.

---

### Task 11: Bildirimler ve sistem tepsisi

**Files:**
- Fill: `isci/masaustu/src-tauri/src/tepsi.rs`, `isci/masaustu/src-tauri/src/bildirim.rs`, `isci/masaustu/ui/js/studyo/ek_bildirim.js`, `isci/masaustu/ui/stil-bildirim.css`, `isci/masaustu/ui/mock_bildirim.js`, `isci/masaustu/ui-test/duman_bildirim.mjs`

**Interfaces:**
- Consumes: T3 imzaları (değişmez), `tauri_plugin_notification::NotificationExt`, `tauri::tray::TrayIconBuilder`, `tauri::menu` (T3 Step 1'de teyit edilen yollar); `crate::servis::Servis` (Çık'ta kapatmak için); T2 `ayarBolumuKaydet`; servis `oturum.olay`, `oturumlar.js` (`isDurumu`, `sonKullanilanlar`).
- Produces:
  - Rust saf işlevler (test edilir): `bildirim::kisalt(metin: &str, sinir: usize) -> String` (karakter sınırında, `…`; başlık 64, gövde 200); `tepsi::gizlensin_mi(ayar: bool, tepsi_var: bool) -> bool` (`ayar && tepsi_var`); `tepsi::ipucu(calisan: u32, bekleyen: u32) -> String` ("İşçi Stüdyo · 2 çalışıyor · 1 onay bekliyor"; ikisi 0 → "İşçi Stüdyo").
  - `tepsi::kur`: tepsi simgesi + menü (**Göster**, durum satırı (devre dışı öğe), **Çık**); simgeye tıklama pencereyi gösterir/odaklar; Çık → `Servis` kapatılır, `app.exit(0)`. Tepsi kurulamazsa (Linux'ta appindicator yok) `TEPSI_VAR = false`, hata yalnız stderr. `kapatinca_gizle(p)` = `gizlensin_mi(KAPATINCA_GIZLE.load(), TEPSI_VAR.load())`; varsayılan ayar Windows/macOS `true`, Linux `false`. `tepsi_durum` ipucunu ve durum satırını günceller; `tepsi_ayar` ayarı saklar (bellekte; kalıcılık UI'da).
  - `bildirim::bildir`: başlık/gövdeyi `kisalt` edip `app.notification().builder().title(..).body(..).show()`; hata `Err(String)`.
  - UI `ek_bildirim.js`: `oturum.olay` dinler; **bildirim kuralları**: pencere odakta değilken (`document.hasFocus() === false`) → (a) ana oturumda `tur_bitti` ve tur süresi ≥ eşik (varsayılan 60 sn; ayar 0 = her tur) → "Sohbet bitti: <başlık>" (hata ise "Sohbet hatayla bitti"); (b) `onay_iste` → "Onayınız bekleniyor: <başlık>" (oturum başına 30 sn'de en çok bir); (c) `alt_ajan` `bitti` + `onay_gerekli` → "Alt ajan sonucu onay bekliyor". Bildirim gövdesine model metni **girmez** (yalnız başlık ve durum). Her 2 sn'de bir değişiklik varsa `tepsi_durum({calisan, bekleyen})` (`oturumlar.js` sayıları). `ayarBolumuKaydet({ad: "bildirimler", baslik: "Bildirimler ve tepsi"})`: bildirimler açık/kapalı, eşik (0/30/60/300 sn), "Kapatınca tepside çalışmaya devam et" (`localStorage` `isci.tepsi`; açılışta `tepsi_ayar`). Tauri yoksa (`window.__TAURI__` yok) Rust çağrıları atlanır.

- [ ] **Step 1: Failing tests** — Rust `#[cfg(test)]`: `kisalt` (Türkçe çok baytlı karakterde bölünmez, sınırda `…`), `gizlensin_mi` tablosu, `ipucu` metinleri. `cd isci/masaustu/src-tauri && cargo test` → FAIL.
- [ ] **Step 2:** Rust gövdeleri → `cargo test` PASS, `cargo build` uyarısız.
- [ ] **Step 3: UI testi** — `duman_bildirim.mjs` (`window.__TAURI__.core.invoke` sahte, çağrıları kaydeder; `document.hasFocus` sahte): odak yokken 61 sn'lik tur (`__test.olay` zamanlarıyla) → `bildir` bir kez, gövdede model metni yok; 10 sn'lik tur → yok; odaktayken → yok; aynı oturumda 3 `onay_iste` 30 sn içinde → bir bildirim; alt oturum `tur_bitti` → yok; ayarlar bölümü görünür, eşik/tepsi değişimi `localStorage` + `tepsi_ayar`; `tepsi_durum` sayıları; açık/koyu ekran görüntüsü. FAIL → UI → PASS.
- [ ] **Step 4: Canlı doğrulama (masaüstü, model kotası yok)** — Linux deb + Xvfb + `dbus-run-session` + bir bildirim sunucusu (ör. `dunst`) ile: `bildir` gerçek bildirim üretir (`dbus-monitor` kaydı); `libayatana-appindicator` yoksa tepsi sessizce kapalı ve pencere kapatınca uygulama gerçekten kapanır (servis süreci kalmaz). macOS/Windows denetimi T13'e not edilir.
- [ ] **Step 5: Commit** `"Stüdyo Faz 3: bildirimler ve sistem tepsisi"`.

---

### Task 12: İmzalı paketler ve uygulama içi güncelleme

**Files:**
- Fill: `isci/masaustu/src-tauri/src/guncelleme.rs`, `isci/masaustu/ui/js/studyo/ek_guncelleme.js`, `isci/masaustu/ui/stil-guncelleme.css`, `isci/masaustu/ui/mock_guncelleme.js`, `isci/masaustu/ui-test/duman_guncelleme.mjs`
- Create: `isci/araclar/imza_ayari.py`, `isci/tests/test_imza_ayari.py`
- Modify: `.github/workflows/isci.yml` (yalnız `masaustu` işi), `isci/masaustu/README.md` (imza + güncelleme bölümü)

**Interfaces:**
- Consumes: T3 imzaları; `tauri-plugin-updater` (T3 Step 1'de teyit edilen `Builder`/`UpdaterExt` API'si); T2 `ayarBolumuKaydet`.
- Produces:
  - `guncelleme.rs`: `pub const UC_NOKTA: &str = "https://github.com/beshN/avenoxbeyin/releases/latest/download/latest.json";` `pub fn acik_anahtar() -> Option<&'static str>` (`option_env!("ISCI_GUNCELLEME_PUBKEY")`, boşsa `None`); `kur`: anahtar varsa updater eklentisini `pubkey` + `UC_NOKTA` ile kaydeder, yoksa kaydetmez; `guncelleme_denetle` → anahtar yok `"kapali"`, güncelleme yok `"yok"`, var `"var"` + `surum` + `notlar` (`kisalt`lanmış düz metin), ağ/biçim hatası `"hata"` + Türkçe ileti; `guncelleme_kur` indirir, kurar ve `app.restart()`; anahtar yoksa `Err("Bu derlemede güncelleme kapalı")`.
  - `isci/araclar/imza_ayari.py` (stdlib; CI'da çalışır): `ayar_uret(ortam: dict) -> dict` → Tauri yapılandırma kaplaması: `TAURI_SIGNING_PRIVATE_KEY` varsa `{"bundle": {"createUpdaterArtifacts": true}}`; `WINDOWS_SERTIFIKA_PARMAK_IZI` varsa `{"bundle": {"windows": {"certificateThumbprint": <değer>, "digestAlgorithm": "sha256", "timestampUrl": "http://timestamp.digicert.com"}}}`; hiçbiri yoksa `{}`. `main(argv)`: `--cikti src-tauri/tauri.imza.json` yazar, ayrıca `--denetle` ile hangi imzaların etkin olduğunu sır içermeyen tek satırla basar. Ortamdaki sırları **çıktıya yazmaz** (yalnız parmak izi — gizli değildir).
  - CI (`masaustu` işi): Windows'ta `WINDOWS_CERTIFICATE` (base64 PFX) + `WINDOWS_CERTIFICATE_PASSWORD` secret'ları varsa sertifika `Import-PfxCertificate` ile `Cert:\CurrentUser\My`'ye alınır ve parmak izi `WINDOWS_SERTIFIKA_PARMAK_IZI` ortamına yazılır; `python isci/araclar/imza_ayari.py --cikti isci/masaustu/src-tauri/tauri.imza.json`; `tauri-action` `args`'a `--config src-tauri/tauri.imza.json` eklenir; `env`'e `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, `ISCI_GUNCELLEME_PUBKEY` secret'ları; `with: includeUpdaterJson: true`. Mevcut Apple secret'ları aynen kalır. Hiçbir secret yoksa iş bugünkü gibi imzasız paket üretir.
  - UI: `ayarBolumuKaydet({ad: "guncelleme", baslik: "Güncelleme"})`: sürüm, **Güncellemeleri denetle** → `guncelleme_denetle`; `"var"` → sürüm + notlar (metin) + **İndir ve yeniden başlat** (onay penceresi: "Açık sohbetler kapanır; çalışan turlar yarıda kalır."); `"kapali"` → "Bu derleme imzasız; güncellemeleri sürümler sayfasından indirin."; `"hata"` → ileti. Açılışta otomatik denetim **yok** (kullanıcı ister).
  - README: gerekli secret'lar tablosu (`APPLE_*` mevcut, `WINDOWS_CERTIFICATE`, `WINDOWS_CERTIFICATE_PASSWORD`, `TAURI_SIGNING_PRIVATE_KEY`, `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`, `ISCI_GUNCELLEME_PUBKEY`), anahtar üretimi (`npx tauri signer generate -w ~/.tauri/isci.key` — kullanıcı kendi makinesinde), sertifikaların kullanıcıdan geldiği notu, imzasız paketin ilk açılışı (mevcut metin korunur).

- [ ] **Step 1: Failing tests** — `test_imza_ayari.py`: `test_sirsiz_bos`, `test_guncelleme_anahtari`, `test_windows_parmak_izi`, `test_cikti_sir_icermez` (ortamdaki özel anahtar ve parola metni çıktı dosyasında ve `--denetle` çıktısında yok), `test_main_dosya_yazar`. Rust: `acik_anahtar` `None` iken `guncelleme_denetle` mantığının `"kapali"` döndüğü saf işlev testi (`fn durum_kapali() -> GuncellemeDurumu`), `UC_NOKTA` https ve `latest.json` ile biter. `python3 -m unittest tests.test_imza_ayari -v` ve `cargo test` → FAIL.
- [ ] **Step 2:** Uygula → PASS; `cargo build` uyarısız.
- [ ] **Step 3: Canlı doğrulama (atılabilir anahtarla, kullanıcı anahtarı değil)** — scratchpad'de `npx tauri signer generate -w <scratchpad>/deneme.key --ci -p ""`; `ISCI_GUNCELLEME_PUBKEY=<pub> TAURI_SIGNING_PRIVATE_KEY=<scratchpad anahtarı> npx tauri build --bundles appimage --config src-tauri/tauri.imza.json` (Linux) → `.AppImage.sig` üretildiği doğrulanır; uygulamada `guncelleme_denetle` gerçek uç noktaya gider ve sürüm yoksa `"yok"`/`"hata"` (404) temiz döner. Anahtar dosyaları silinir; hiçbiri commit'lenmez. YAML: `python3 -c "import yaml"` yoksa `actionlint` varsa onunla, yoksa gözle; `gh workflow view` gerekmez.
- [ ] **Step 4: UI testi** — `duman_guncelleme.mjs` (`invoke` sahte): `"kapali"`, `"yok"`, `"var"` (notlardaki `<img onerror>` metin olarak), `"hata"` durumları; "İndir ve yeniden başlat" onay penceresi; Vazgeç `guncelleme_kur` çağırmaz; açık/koyu ekran görüntüsü. FAIL → UI → PASS.
- [ ] **Step 5: Commit** `"Stüdyo Faz 3: imzalı paketler ve uygulama içi güncelleme"` (commit'te hiçbir anahtar/sertifika yok: `git diff --cached | grep -i "PRIVATE KEY"` boş).

---

## DALGA 3

### Task 13: Entegrasyon, gerçek uçtan uca, belgeler, CI

**Dalga 3 · Bağımlılık: T1–T12 birleşmiş.**

**Files:**
- Modify: `isci/README.md` (Stüdyo Faz 3 bölümü: web önizleme, arama, düzenle/çatalla, şablonlar, İş ayarları, otomatik yedek, derinlik 2, bildirim/tepsi, güncelleme; sınırlar), `.github/workflows/isci.yml` (yalnız `test` işine UI duman döngüsü zaten yoksa eklenir; `masaustu` işine dokunulmaz), `docs/superpowers/specs/2026-12-14-super-uygulama-design.md` (yalnız durum satırı: "Faz 3 uygulandı")

- [ ] **Step 1:** Birleşik dalda: `cd isci && python3 -m unittest discover -s tests -t .` → OK (gerçek CLI'lar PATH'ten çıkarılmış hâlde de); `for f in isci/masaustu/ui-test/duman*.mjs; do node $f || exit 1; done`; `cd isci/masaustu/src-tauri && cargo test`; `python3 isci/araclar/esitle.py --denetle` → `eşit`.
- [ ] **Step 2: Gerçek uçtan uca (elle, Linux deb + Xvfb, Faz 2 Task 12 düzeni; en az kota):** (a) şablondan "web-sitesi" kod işi → Web sekmesi → Başlat (onay) → iframe sayfayı gösterir (WebKitGTK'de `frame-src` loopback çalışıyor), Durdur → süreç ağacı yok; (b) bir kodu düzenleyip "yeniden yükle" ile önizlemenin güncellendiği; (c) Konular'da mesaj araması → sohbete atlama; (d) bir mesajı düzenle → yeni dal, kaynak sohbet değişmemiş; (e) İş ayarlarında `npm run build` ekle → Otonom'da sorulmadan çalışır, `npm run build; ls` sorulur; (f) `otomatik_yedek` açıkken PATH'ten bir CLI çıkarılıp hata üretilir → tek otomatik geçiş; (g) derinlik 2 zinciri (T10 canlı adımının tekrarı); (h) pencere odakta değilken uzun tur → bildirim; tepsi (varsa) Göster/Çık; (i) Ayarlar → Güncelleme "kapali" (imzasız yerel derleme). T4/T6/T10/T11'in canlı adımlarındaki sapmalar burada yeniden sınanır; macOS ve Windows'ta iframe (WKWebView `tauri://` kökeninden `http://127.0.0.1` çerçevesi; WebView2), `npm.cmd` çözümlemesi, tepsi ve bildirim kullanıcının makinesinde elle doğrulanacak liste olarak README'ye yazılır. Ekran görüntüleri scratchpad'e; deb kaldırılır.
- [ ] **Step 3:** Belgeleri güncelle.
- [ ] **Step 4:** Commit + push; CI'nin üç işletim sisteminde yeşil olduğunu izle. **Commit** `"Stüdyo Faz 3: belgeler ve CI"`.

---

## Self-review

- **Spec kapsamı (§10 Faz 3):** 1 canlı web önizleme → T3 (CSP) + T4; 2 sohbet geçmişinde arama → T2 + T5, düzenle-yeniden gönder ve çatallama → T1 + T2 + T6; 3 iş şablonları → T7, iş başına izin listesi düzenleyici → T1 (`izin.py`, doğrulama) + T8; 4 otomatik yedek geçişi (iş ayarı) → T9, alt ajan derinliği 2 → T10; 5 bildirimler + sistem tepsisi → T3 + T11; 6 imzalı paketler + Tauri updater → T3 + T12; doğrulama/belgeler → T13. §8.3 "Web (Faz 3)" sekmesi T4; §9.4 "Faz 3'te iş ayarı olarak otomatik geç" T9; §9.3 "Faz 3'te 2'ye çıkarılabilir" T10; §13.6 "Faz 3'te düzenleyici" T8.
- **Tür/ad tutarlılığı:** `izin.komut_izni/onek_denetle` (T1) → T8 aynı adlarla; `gunluk_ekle`, `olaylar.catal` (T1) → T6; iş alanları `otomatik_yedek`, `alt_ajan_derinligi`, `web_komutu` (T1) → T4/T7/T8/T9/T10 aynı adlarla ve aynı varsayılanlarla; UI `mesajEylemiKaydet`, `panelSekmesiKaydet`, `konuAramaKaydet`, `ayarBolumuKaydet`, `isci:mesaja-git` (T2) → T4/T5/T6/T11/T12; Rust `bildir`, `tepsi_durum`, `tepsi_ayar`, `guncelleme_denetle`, `guncelleme_kur`, `kapatinca_gizle` (T3) → T11/T12.
- **Paralellik:** Dalga 2'de ortak dosya yok: `is_sihirbazi.js` yalnız T7; `ek_yedek.*` yalnız T9; `ek_altajan.*`, `ek_mcp.py`, `mcp_studyo.py` yalnız T10; `tepsi.rs`/`bildirim.rs` yalnız T11; `guncelleme.rs`, `isci.yml`, `masaustu/README.md` yalnız T12 (T13 sonra, sırayla). T8'in `sablon.kaydet` çağrısı ve T4'ün `web_komutu`nu T8 ekranında göstermesi çalışma anı bağımlılığıdır; testler mock ile bağımsızdır.

## Açık sorular / varsayımlar (kullanıcı değiştirebilir)

1. **Düzenle-yeniden gönder ve çatallama yıkıcı değil, yeni oturum açar.** Spec yalnız adlarını verir. Kaynak sohbet olduğu gibi kalır; yeni dal, kesim noktasına kadarki konuşmayı önsözde (son 40 mesaj, ≤12 000 karakter) taşır ve model oturumu sıfırdan açılır. CLI'ların yerel çatallama/geri sarma özellikleri (Claude `--fork-session`, Codex `thread/fork|rollback`, ACP) üç modelde aynı davranmadığından ve sürücü değişikliği gerektirdiğinden kullanılmadı; ileride sürücü başına iyileştirme olarak eklenebilir.
2. **Spec §8.2 düzenle-yeniden göndere "(Faz 2)" diyor, §10 ise Faz 3'e koyuyor;** Faz 2 planı yapmadı, bu planda (T6) yapıldı.
3. **Web önizlemeyi yalnız kullanıcı başlatır;** modele "sunucuyu başlat" aracı verilmedi. Çalıştırılabilen komutlar yalnız algılanan adaylar ya da İş ayarlarında kaydedilmiş `web_komutu`dur (keyfi komut yok); her başlatma onay penceresinden geçer, "hatırla" işaretlenirse `web_komutu` olur.
4. **Alt ajan derinliği 2 bir iş ayarıdır (varsayılan 1)** ve 2. düzey alt ajan her zaman salt okur (`plan`) çalışır; böylece iç içe worktree ve iç içe yama birleştirme gerekmez.
5. **Otomatik yedek geçişi** iş başına, varsayılan kapalı, aynı kullanıcı isteği için en çok bir kez; her modda geçerli.
6. **İzin listesi düzenleyici** yeni "İş ayarları" ekranındadır; aynı ekran Faz 3'ün diğer iş ayarlarını (otomatik yedek, derinlik, web komutu, şablon olarak kaydet) da barındırır. Önekler artık kaydedilirken doğrulanır (yasak karakter → ret, geniş önek → uyarı); eski kayıtlar okunurken bozulmaz.
7. **Şablonlar:** dört yerleşik (YouTube videosu, Python paketi, Web sitesi, Araştırma) + `~/.isci-yonet/studyo/sablonlar/` altındaki kullanıcı şablonları + "İşi şablon olarak kaydet". Şablon var olan dosyanın üzerine yazmaz; kod şablonları boş/olmayan klasörde proje iskeleti ve `git init` yapar.
8. **Sohbet araması** iş başınadır (Konular kutusu), yalnız kullanıcı mesajları ve model yanıtlarında arar (araç çıktıları ve alt ajan oturumları hariç), son 200 oturumla sınırlıdır.
9. **Bildirimler** yalnız pencere odakta değilken ve tur ≥60 sn (ayarlanabilir) sürdüyse ya da onay beklenirken gelir; model metni bildirime girmez. "Kapatınca tepside kal" Windows/macOS'ta varsayılan açık, Linux'ta (tepsi her masaüstünde yok) kapalı.
10. **Güncelleyici** yalnız derleme sırasında genel anahtar (`ISCI_GUNCELLEME_PUBKEY`) verilmişse etkindir, uç nokta GitHub Releases `latest.json`'dur, açılışta kendiliğinden denetlemez. Windows imzası PFX secret'larıyla (`certificateThumbprint`), macOS imza/notarization mevcut `APPLE_*` secret'larıyla; sertifikalar kullanıcıdan gelir, yoksa imzasız paket.
