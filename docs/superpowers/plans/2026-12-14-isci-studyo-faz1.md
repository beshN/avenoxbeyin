# İşçi Stüdyo Faz 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** İşçi masaüstü uygulamasını, bir iş seçip o işin kuralları/belleğiyle Claude, Codex ve Gemini (agy) ile Claude Code tarzı sohbet edilen tek uygulamaya dönüştürmek (Faz 1 MVP).

**Architecture:** Tauri (Rust) kabuğu, sürekli çalışan bir Python **oturum servisi** başlatır ve UI ile servis arasında satır başına bir JSON köprüler. Servis her modele kendi resmi protokolüyle bağlanır (Claude `stream-json` + stdio onay, Codex `app-server` JSON-RPC, agy `acp`), olayları ortak bir modele çevirir, onay kapısı/mod/anlık görüntü/kota işlerini yürütür; kurallar ve bellek mevcut İşçi çekirdeğinden (`isci_yonet.py`) ve Beyin komutlarından gelir.

**Tech Stack:** Python 3.10+ stdlib (unittest), Tauri 2 + Rust, vanilla ES modules (mevcut `h()` yardımcısı), Playwright (yalnız yerel UI duman testi).

**Spec:** `docs/superpowers/specs/2026-12-14-super-uygulama-design.md`

## Global Constraints

- Python yalnız standart kütüphane; min 3.10. Yeni Python bağımlılığı yok.
- Modeller yalnız resmi CLI'larla: `claude`, `codex`, `agy`. API anahtarı istenmez, okunmaz; CLI'ların kimlik dosyalarına dokunulmaz.
- Hiçbir modda `--dangerously-skip-permissions`, `bypassPermissions`, `danger-full-access` kullanılmaz.
- Her alt süreç: `isci_yonet.cocuk_ortami(...)` ortamı + `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1`; metin G/Ç `encoding="utf-8", errors="replace"`; Windows'ta `creationflags=CREATE_NO_WINDOW`.
- Kalıcı günlüklere yazılan her metin `isci_yonet.gizle(metin) -> str` sır süzgecinden geçer.
- Mevcut `isci` CLI, `isci_mcp.py`, `extras/isci-yonet` ve mevcut testler değişmeden geçmeye devam eder (`python3 -m unittest discover -s tests -t .` `isci/` içinde).
- Stüdyo dosyaları `extras/isci-yonet`'e eşitlenmez (`isci/araclar/esitle.py` listesine eklenmez).
- UI dili Türkçe; kod tanımlayıcıları mevcut kod gibi Türkçe (ASCII).
- Doğrulanan CLI sürümleri: Claude Code 2.1.346, codex-cli 0.177.4, agy 1.5.30. Gerçek protokol kayıtları: `isci/tests/fixtures/protokol/{claude,codex,agy}_onay.jsonl` (`>> ` gönderilen, `<< ` alınan satır).
- Commit sonu: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` ve `Claude-Session: https://claude.ai/code/session_019WyDJ7BLRqGsqKRtBB5XEX`. Commit/PR metninde model kimliği yazılmaz.

## Review Focus

1. **CLI kurulu değil ya da giriş yok** iken oturum açmak: servis askıda kalmaz; 10 sn içinde `hata` olayı (`hata_turu: "kurulu_degil" | "giris"`) ve UI'da "Giriş yap / Kur" yönlendirmesi. → Task 2 ve Task 8 testleri.
2. **Tur sürerken ikinci mesaj ya da çift tık onay:** ikinci mesaj kuyruğa alınır (tur bitince gider) ve UI'da "sırada" görünür; aynı onaya ikinci cevap yok sayılır, sürücüye bir kez gider. → Task 8 testleri.
3. **Türkçe/emoji içeren mesaj, boşluklu/Türkçe karakterli Windows yolu** (`C:\Users\Ali Veli\İşler\Kanal`): UTF-8 bozulmadan gidip gelir. → Task 1 ve Task 3–5 testleri (emoji + `İ` + boşluk).
4. **Servis çöker / yeniden başlar** tur ortasında: Rust yeniden başlatır (dakikada en çok 3), UI açık oturumları "yarıda kaldı" diye işaretler, kullanıcı "Devam et" ile aynı model oturumunu sürdürür. → Task 8 (devam) ve Task 11 testleri.
5. **Büyük ya da ikili dosya önizlemesi** (500 MB video, 2 GB log): UI donmaz; `dosya.oku` 25 MB üstünde içerik göndermez, `{"tur": "buyuk", "boyut": n}` döner. → Task 10 testi.

---

## Dosya yapısı

```
isci/src/isci/studyo/
  __init__.py          SURUM, paket işareti
  protokol.py          satır-JSON çerçeve, Servis (yöntem kaydı, yanıt, olay yayımı)
  olaylar.py           ortak olay sözlükleri için kurucu fonksiyonlar + doğrulayıcı
  surec.py             alt süreç başlatma (UTF-8, ortam, Windows bayrakları), okuma iş parçacığı
  surucu.py            Surucu taban sınıfı, sürücü fabrikası
  surucu_claude.py     Claude stream-json + stdio onay
  surucu_codex.py      Codex app-server JSON-RPC
  surucu_agy.py        agy ACP
  isler.py             iş deposu, türler, klasör düzeni, Beyin bağlama
  baglam.py            sistem önsözü: kurallar + bellek özeti + tür yönergesi
  anlik.py             tur başı anlık görüntü, değişiklik listesi, geri al
  oturum.py            Oturum, OturumYoneticisi, onay kapısı, olay günlüğü, kuyruk, devam
  dosyalar.py          dosya ağacı, önizleme okuma, çıktılara kaydet
  kota.py              model kotalarının birleşik görünümü
  servis.py            giriş noktası: yöntemleri bağlar, stdin/stdout döngüsü
isci/tests/
  test_studyo_protokol.py, test_studyo_suruculer.py, test_studyo_isler.py,
  test_studyo_baglam.py, test_studyo_oturum.py, test_studyo_anlik.py,
  test_studyo_dosyalar.py, test_studyo_servis.py
  fixtures/sahte_claude_akis.py, sahte_codex_appserver.py, sahte_agy_acp.py
  fixtures/protokol/*.jsonl   (mevcut, gerçek kayıtlar)
isci/masaustu/src-tauri/src/
  main.rs (değişir), servis.rs (yeni: servis süreci yönetimi)
isci/masaustu/ui/
  index.html, stil.css, app.js (değişir)
  js/servis.js (yeni)          servis istemcisi (Tauri + mock)
  js/studyo/kabuk.js           üst bar, sol menü, orta, sağ panel yerleşimi
  js/studyo/sohbet.js          sohbet akışı, giriş, model/mod seçici
  js/studyo/kartlar.js         araç satırı, onay kartı, hata, sırada rozeti
  js/studyo/onizleme.js        sağ panel sekmeleri
  js/studyo/is_sihirbazi.js    yeni iş
  js/studyo/kota.js            üst bar kota göstergesi
  js/studyo/ilk_acilis.js      ilk açılış akışı
  mock.js (değişir)            sahte servis (tarayıcıda geliştirme/Playwright)
  ui-test/duman.mjs (yeni)     Playwright duman testi (yerel)
```

`isci_yonet.py` stüdyo modüllerinden `studyo/surec.py` içindeki `isci_yonet()` yardımcısıyla (spec ile, `_ajan_modulu` deseniyle) yüklenir; stüdyo paketine göre konumu `Path(__file__).parents[1] / "isci_yonet.py"`.

---

### Task 1: Servis protokolü ve giriş noktası

**Files:**
- Create: `isci/src/isci/studyo/__init__.py`, `isci/src/isci/studyo/protokol.py`, `isci/src/isci/studyo/servis.py`
- Test: `isci/tests/test_studyo_protokol.py`

**Interfaces:**
- Produces:
  - Çerçeve: her satır bir JSON. İstek `{"id": int|str, "yontem": str, "params": dict}`; yanıt `{"id", "sonuc": any}` ya da `{"id", "hata": {"kod": str, "mesaj": str}}`; olay `{"olay": str, "veri": dict}`.
  - `class Servis: __init__(self, yaz: Callable[[str], None])`; `kaydet(self, ad: str, fn: Callable[[dict], Any])`; `isle(self, satir: str) -> None` (yanıtı `yaz` ile yazar; `fn` `HataYanit(kod, mesaj)` atarsa hata yanıtı; başka istisna → `{"kod": "ic_hata"}`); `yayinla(self, olay: str, veri: dict) -> None` (iş parçacığı güvenli, kilitli yazma).
  - `class HataYanit(Exception): __init__(self, kod: str, mesaj: str)`.
  - `servis.main(argv=None) -> int`: stdin'i UTF-8 okur, stdout'a UTF-8 yazar (`sys.stdout.reconfigure(encoding="utf-8")`), açılışta `servis.hazir` olayı `{"surum": SURUM, "python": "3.x.y"}`, stdin kapanınca tüm oturumları kapatıp 0 döner. `servis.ping` yöntemi `{"tamam": True}`.
  - `studyo/__init__.py`: `SURUM = "0.1.0"`.
  - Çalıştırma: `python <py/isci>/studyo/servis.py` (dosya yolu ile; `servis.py` kendi üst klasörünü `sys.path`'e ekleyip `studyo` paketini içe aktarır).

- [ ] **Step 1: Failing tests** — `test_studyo_protokol.py`:
  - `test_istek_yanit`: `Servis` + `kaydet("topla", lambda p: p["a"]+p["b"])`, `isle('{"id":1,"yontem":"topla","params":{"a":2,"b":3}}')` → yazılan satır `{"id":1,"sonuc":5}`.
  - `test_bilinmeyen_yontem`: hata kodu `"bilinmeyen_yontem"`.
  - `test_bozuk_json`: `isle("{")` → `{"id": null, "hata": {"kod": "bozuk_istek", ...}}`.
  - `test_hata_yanit`: fn `HataYanit("yok","x")` atar → `{"id":..,"hata":{"kod":"yok","mesaj":"x"}}`; düz `ValueError` → `"ic_hata"`.
  - `test_utf8_gidis_donus`: params `{"m": "İşçi 🎬 C:\\Users\\Ali Veli\\İşler"}` yankı yöntemiyle aynen döner.
  - `test_servis_sureci`: `subprocess` ile `servis.py` başlat; ilk satır `servis.hazir` olayı; `servis.ping` yanıtı; stdin kapatınca 10 sn içinde çıkış kodu 0.
- [ ] **Step 2:** `cd isci && python3 -m unittest tests.test_studyo_protokol -v` → FAIL (modül yok).
- [ ] **Step 3:** `protokol.py`, `servis.py`, `__init__.py` uygula.
- [ ] **Step 4:** Aynı komut → PASS.
- [ ] **Step 5: Commit** `git add isci/src/isci/studyo isci/tests/test_studyo_protokol.py && git commit -m "Stüdyo: servis protokolü ve giriş noktası"`

---

### Task 2: Ortak olay modeli, alt süreç ve sürücü tabanı

**Files:**
- Create: `isci/src/isci/studyo/olaylar.py`, `isci/src/isci/studyo/surec.py`, `isci/src/isci/studyo/surucu.py`
- Test: `isci/tests/test_studyo_suruculer.py` (bu task'ta taban testleri; Task 3–5 aynı dosyaya ekler)

**Interfaces:**
- Produces — olaylar (`olaylar.py`, her biri dict döndüren kurucu; alan adları sabit):
  - `metin_parca(metin)` → `{"tur": "metin_parca", "metin"}` (akan parça)
  - `metin(metin, asama="yanit")` → `{"tur": "metin", "metin", "asama": "yanit"|"ara"}` (tamamlanmış blok; Codex `commentary` → `"ara"`)
  - `arac(kimlik, ad, ozet, durum, girdi=None, cikti=None, dosyalar=None)` → `{"tur": "arac", ...}`; `durum ∈ {"basladi","bitti","hata"}`; `ad ∈ {"oku","yaz","duzenle","komut","ara","web","mcp","diger"}`; `dosyalar`: dokunulan dosya yolları listesi.
  - `onay_iste(kimlik, ad, ozet, ayrinti, secenekler)` → `{"tur": "onay_iste", ...}`; `secenekler ⊆ ["izin","oturum_boyu","red"]`.
  - `kota(model, bes_saat=None, haftalik=None)` → `{"tur": "kota", "model", "bes_saat": {"kullanilan": 0..100, "sifirlanma": epoch_sn} | None, "haftalik": ... | None}`.
  - `model_oturumu(kimlik)` → `{"tur": "model_oturumu", "kimlik"}` (devam için).
  - `tur_bitti(durum, kullanim=None, hata_turu=None, mesaj=None)` → `durum ∈ {"tamam","durduruldu","hata"}`; `hata_turu ∈ {None,"kota","giris","kurulu_degil","ag","protokol","diger"}`.
  - `hata(mesaj, hata_turu)`.
  - `dogrula(olay: dict) -> None` (bilinmeyen `tur` ya da eksik zorunlu alan → `ValueError`).
- Produces — `surec.py`:
  - `isci_yonet()` → yüklü `isci_yonet` modülü (önbellekli).
  - `class AltSurec: __init__(self, argv: list[str], cwd: str, ortam_ek: dict | None = None)`; `baslat()`; `yaz_satir(s: str)`; `satirlar()` → stdout satır üreteci (iş parçacığından); `stderr_son(n=2000) -> str`; `kapat(zaman=5)` (terminate → kill, süreç ağacı dahil: `isci_yonet.surec_oldur(popen)`).
  - Program bulunamazsa `FileNotFoundError` yerine `SurucuHatasi("kurulu_degil", ...)`.
- Produces — `surucu.py`:
  - `class SurucuHatasi(Exception): __init__(self, hata_turu: str, mesaj: str)`.
  - `class Surucu` (taban): `__init__(self, *, cwd: str, mod: str, onsoz: str, olay: Callable[[dict], None], model: str | None = None, devam: str | None = None, mcp: dict | None = None, argv: list[str] | None = None)`; soyut: `baslat()`, `gonder(metin: str)`, `onay_cevapla(kimlik: str, karar: str)`, `durdur()`, `mod_degistir(mod: str)`, `kapat()`. `mod ∈ {"plan","onayli","otonom"}`. `argv` verilirse CLI yerine o çalıştırılır (testlerde sahte CLI).
  - `surucu_olustur(model: str, **kw) -> Surucu`; `model ∈ {"claude","codex","agy"}`.

- [ ] **Step 1: Failing tests** — `test_olay_dogrulama` (her kurucunun çıktısı `dogrula`dan geçer; `{"tur":"x"}` ValueError), `test_alt_surec_utf8` (`python -c` ile `İş 🎬` yankılayan süreç; satır aynen gelir), `test_program_yok` (`AltSurec(["yok-boyle-bir-program"]).baslat()` → `SurucuHatasi` ve `hata_turu == "kurulu_degil"`), `test_kapat_agac` (uyuyan torun süreç başlatan süreç; `kapat()` sonrası torun da ölü — mevcut İşçi testlerindeki torun deseni).
- [ ] **Step 2:** `python3 -m unittest tests.test_studyo_suruculer -v` → FAIL.
- [ ] **Step 3:** Uygula.
- [ ] **Step 4:** PASS.
- [ ] **Step 5: Commit** `"Stüdyo: olay modeli, alt süreç ve sürücü tabanı"`.

---

### Task 3: Claude sürücüsü

**Files:**
- Create: `isci/src/isci/studyo/surucu_claude.py`, `isci/tests/fixtures/sahte_claude_akis.py`
- Test: `isci/tests/test_studyo_suruculer.py` (ClaudeTest sınıfı)

**Interfaces:**
- Consumes: Task 2 (`Surucu`, `AltSurec`, olay kurucuları).
- Produces: `class ClaudeSurucu(Surucu)`.
- Protokol (gerçek kayıt: `fixtures/protokol/claude_onay.jsonl`):
  - argv: `claude -p --input-format stream-json --output-format stream-json --verbose --include-partial-messages --permission-prompt-tool stdio --permission-mode <M> [--resume <devam>] [--model <model>] [--append-system-prompt <onsoz>] [--mcp-config <geçici json>] [--allowedTools <liste>]`. Mod → `M`: `plan→plan`, `onayli→manual`, `otonom→acceptEdits`. **Not:** `--permission-prompt-tool stdio` ve önce `initialize` kontrol isteği olmadan onay istekleri gelmez, araç sessizce reddedilir (canlı doğrulandı).
  - Başlangıç: `{"type":"control_request","request_id":"init-1","request":{"subtype":"initialize"}}` gönder; `control_response` bekle (10 sn; gelmezse `hata(..., "protokol")`).
  - Mesaj: `{"type":"user","message":{"role":"user","content": metin}}`.
  - Onay: gelen `{"type":"control_request","request_id":R,"request":{"subtype":"can_use_tool","tool_name","input","description","tool_use_id"}}` → `onay_iste(kimlik=R, ad=<araç eşlemesi>, ozet=description|tool_name, ayrinti=input, secenekler=["izin","oturum_boyu","red"])`. Cevap: izin/oturum_boyu → `{"type":"control_response","response":{"subtype":"success","request_id":R,"response":{"behavior":"allow","updatedInput":input}}}`; red → `{"behavior":"deny","message":"Kullanıcı reddetti"}`.
  - Durdur: `{"type":"control_request","request_id":<yeni>,"request":{"subtype":"interrupt"}}`.
  - Mod değiştir: `{"type":"control_request","request_id":<yeni>,"request":{"subtype":"set_permission_mode","mode":M}}`.
  - Eşleme: `stream_event` içindeki `content_block_delta.text_delta` → `metin_parca`; `assistant` mesajındaki `text` bloğu → `metin`; `tool_use` bloğu → `arac(durum="basladi")` (araç adı eşlemesi: Read→oku, Write→yaz, Edit/MultiEdit/NotebookEdit→duzenle, Bash→komut, Grep/Glob→ara, WebFetch/WebSearch→web, `mcp__*`→mcp, diğer→diger; `dosyalar` = `input.file_path` varsa); `user` mesajındaki `tool_result` → `arac(durum="bitti"|"hata")`; `rate_limit_event` → `kota("claude", bes_saat=unifiedWindows.five_hour, haftalik=unifiedWindows.seven_day)` (`utilization`×100, `resetsAt`); `system.init.session_id` → `model_oturumu`; `result` → `tur_bitti("tamam"|"hata", kullanim=usage)`; `result.is_error` ya da `error` alanı kota/giriş belirtiyorsa `hata_turu` metinden: `rate.?limit|usage limit|quota|429` → `kota`, `login|auth|401|403|not logged` → `giris`, `ENOTFOUND|ECONN|network|timed out` → `ag`, diğer → `diger` (`surucu.py` içinde ortak `hata_siniflandir(metin) -> str`; üç sürücü de kullanır).
- Sahte CLI `sahte_claude_akis.py`: argv'yi `FAKE_LOG`'a yazar; `initialize`'a cevap verir; her kullanıcı mesajında `FAKE_SENARYO` ortam değişkenine göre: `metin` (iki `text_delta` + `assistant` + `result`), `onay` (`can_use_tool` gönderir, cevaba göre `merhaba.txt` yazar ya da yazmaz, sonra `result`), `kota` (`rate_limit_event` + `result` with `is_error` "rate_limit"), `uzun` (durdurulana kadar parça yollar; `interrupt` gelince `result` "durduruldu" benzeri). Gerçek kayıttaki alan adlarını kullanır.

- [ ] **Step 1: Failing tests** (`ClaudeTest`):
  - `test_kayit_ayrisma`: `claude_onay.jsonl`'daki `<< ` satırları ayrıştırıcıya (`ClaudeSurucu._satir_isle(dict)`) verilir; üretilen olaylar sırayla `model_oturumu`, `onay_iste(ad="yaz")`, `arac`, `kota`(haftalik.kullanilan == 95), `tur_bitti("tamam")` içerir; hepsi `dogrula`dan geçer.
  - `test_argv_modlar`: üç mod için argv `--permission-mode plan|manual|acceptEdits` ve her zaman `--permission-prompt-tool stdio`; `devam` verilince `--resume`.
  - `test_onay_izin` / `test_onay_red` (sahte CLI, senaryo `onay`): `onay_cevapla(R,"izin")` → dosya yazılır, `red` → yazılmaz; giden `control_response` biçimi kayıttakiyle aynı.
  - `test_durdur` (senaryo `uzun`): `durdur()` sonrası 10 sn içinde `tur_bitti(durum="durduruldu")`.
  - `test_utf8_mesaj`: `gonder("Kapak: 🎬 İşçi")` → sahte CLI'nın günlüğünde aynı metin.
- [ ] **Step 2:** FAIL. **Step 3:** uygula. **Step 4:** PASS.
- [ ] **Step 5: Canlı doğrulama (elle, gerçek CLI kuruluysa):** `python3 -c` betiği ile `ClaudeSurucu(mod="onayli")` → "merhaba.txt yaz" → onay olayı gelir → izin → dosya oluşur. Sonucu commit mesajına bir satır yaz. CLI yoksa atla ve belirt.
- [ ] **Step 6: Commit** `"Stüdyo: Claude sürücüsü (stream-json, stdio onay)"`.

---

### Task 4: Codex sürücüsü

**Files:**
- Create: `isci/src/isci/studyo/surucu_codex.py`, `isci/tests/fixtures/sahte_codex_appserver.py`
- Test: `isci/tests/test_studyo_suruculer.py` (CodexTest)

**Interfaces:**
- Produces: `class CodexSurucu(Surucu)`.
- Protokol (gerçek kayıt: `fixtures/protokol/codex_onay.jsonl`; şema: `codex app-server generate-json-schema --out DIR`):
  - argv: `codex app-server` (+ MCP için `-c mcp_servers.isci.command=...` biçimi; tam anahtar şemadan doğrulanır).
  - `initialize {"clientInfo":{"name":"isci-studyo","version":SURUM}}` → `initialized` bildirimi → `thread/start {"cwd","sandbox","approvalPolicy","approvalsReviewer":"user","developerInstructions": onsoz, "model"?}` ya da devamda `thread/resume {"threadId": devam}`. `thread.id` → `model_oturumu`.
  - Mod → (sandbox, approvalPolicy): `plan → ("read-only","never")`, `onayli → ("workspace-write","untrusted")`, `otonom → ("workspace-write","never")`. Mod değişince sonraki `turn/start`'a `approvalPolicy` ve `sandboxPolicy` (şemadaki nesne biçimi) eklenir.
  - Mesaj: `turn/start {"threadId","input":[{"type":"text","text": metin}]}`; dönen `turn.id` saklanır. Durdur: `turn/interrupt {"threadId","turnId"}`.
  - Onay: sunucu istekleri `item/commandExecution/requestApproval`, `item/fileChange/requestApproval`, `item/permissions/requestApproval` (`id` sunucunun; tamsayı) → `onay_iste(kimlik=str(id), ad="komut"|"duzenle"|"diger", ozet=command|dosyalar, ayrinti=params)`. Cevap `{"jsonrpc":"2.0","id":id,"result":{"decision": "accept"|"acceptForSession"|"decline"}}` (izin/oturum_boyu/red). fileChange/permissions karar adları şemadan doğrulanır.
  - Eşleme: `item/agentMessage/delta` → `metin_parca`; `item/completed` `agentMessage` → `metin(asama="ara" if phase=="commentary" else "yanit")`; `item/started|completed` `commandExecution` → `arac(ad="komut", ozet=command, cikti=aggregatedOutput)`; `fileChange` → `arac(ad="duzenle", dosyalar=[...])`; `account/rateLimits/updated` → `kota("codex", bes_saat=primary, haftalik=secondary)` (`usedPercent`, `resetsAt`); `turn/completed` → `tur_bitti` (`turn.status`: completed→tamam, interrupted→durduruldu, failed→hata + `turn.error` sınıflandırma); `error` bildirimi → `hata`.
  - `kota_oku()` yöntemi: `account/rateLimits/read` → `kota` olayı (Task 10 kullanır).
- Sahte `sahte_codex_appserver.py`: JSON-RPC; `initialize`, `thread/start|resume`, `turn/start`, `turn/interrupt`, `account/rateLimits/read`; senaryolar `metin`, `onay` (commandExecution requestApproval; accept → `merhaba.txt`), `kota` (turn failed, error usageLimitExceeded benzeri), `uzun`. Kayıttaki alan adları.

- [ ] **Step 1: Failing tests** (`CodexTest`): `test_kayit_ayrisma` (kayıttan: `model_oturumu`, `metin(asama="ara")`, `arac(ad="komut")`, `onay_iste`, `kota`(bes_saat.kullanilan==3 ya da 4), `metin("tamam")`, `tur_bitti("tamam")`), `test_mod_eslemesi` (üç mod için `thread/start` parametreleri), `test_onay_izin`/`test_onay_red`, `test_durdur`, `test_devam` (`devam` verilince `thread/resume`), `test_utf8_mesaj`.
- [ ] **Step 2–4:** FAIL → uygula → PASS.
- [ ] **Step 5: Canlı doğrulama** (Task 3'teki gibi; Codex kotası düşük harcanır).
- [ ] **Step 6: Commit** `"Stüdyo: Codex sürücüsü (app-server)"`.

---

### Task 5: agy (Gemini) sürücüsü

**Files:**
- Create: `isci/src/isci/studyo/surucu_agy.py`, `isci/tests/fixtures/sahte_agy_acp.py`
- Test: `isci/tests/test_studyo_suruculer.py` (AgyTest)

**Interfaces:**
- Produces: `class AgySurucu(Surucu)`.
- Protokol (gerçek kayıt: `fixtures/protokol/agy_onay.jsonl`; ACP sürüm 1):
  - argv: `agy acp`. `initialize {"protocolVersion":1,"clientCapabilities":{"fs":{"readTextFile":false,"writeTextFile":false},"terminal":false}}`.
  - `session/new {"cwd","mcpServers":[...]}` ya da devamda `session/load {"sessionId": devam, "cwd", "mcpServers"}` → `model_oturumu`. Model seçimi: `session/set_config_option` ya da yanıttaki `configOptions` `model` (adı doğrula; yoksa atla).
  - Mod → `session/set_mode {"sessionId","modeId"}`: `plan→"plan"`, `onayli→"default"`, `otonom→"accept-edits"`.
  - Önsöz: ilk `session/prompt`'ta metnin başına `onsoz` + `"\n\n---\n\n"` eklenir (ACP'de sistem istemi alanı yok).
  - Mesaj: `session/prompt {"sessionId","prompt":[{"type":"text","text"}]}`; yanıt `{"stopReason"}` → `tur_bitti` (`end_turn`→tamam, `cancelled`→durduruldu, `refusal`/`max_tokens`→hata/diger). Durdur: `session/cancel` bildirimi.
  - Onay: `session/request_permission` (`id` dize olabilir!) → `onay_iste(kimlik=str(id), ad=<tool name eşlemesi: run_command→komut, write_file/edit_file→duzenle/yaz, read_file→oku, search_web→web>, ozet=args.toolSummary|CommandLine, secenekler=options'tan)`. Cevap `{"result":{"outcome":{"outcome":"selected","optionId": <kind eşleşen>}}}`: izin→`allow_once`, oturum_boyu→`allow_always` (yoksa allow_once), red→`reject_once`; yanıtta `id` **gelen tipte** (dize/sayı) aynen.
  - Eşleme: `session/update` `agent_message_chunk` → `metin_parca`; tur sonunda biriken metin → `metin`; `tool_call`/`tool_call_update` → `arac` (status `in_progress|pending`→basladi, `completed`→bitti, `failed`→hata); `usage_update` yok sayılır (kota değil); kota olayı üretilmez.
- Sahte `sahte_agy_acp.py`: ACP; senaryolar `metin`, `onay` (string id ile request_permission), `uzun` (`session/cancel` → `stopReason: cancelled`).

- [ ] **Step 1: Failing tests** (`AgyTest`): `test_kayit_ayrisma`, `test_mod_set_mode` (üç mod), `test_onay_dize_kimlik` (cevaptaki `id` dize kalır), `test_onsoz_ilk_mesajda`, `test_durdur`, `test_utf8_mesaj`.
- [ ] **Step 2–4:** FAIL → uygula → PASS.
- [ ] **Step 5: Canlı doğrulama.** **Step 6: Commit** `"Stüdyo: agy sürücüsü (ACP)"`.

---

### Task 6: İş deposu

**Files:**
- Create: `isci/src/isci/studyo/isler.py`
- Test: `isci/tests/test_studyo_isler.py`

**Interfaces:**
- Produces:
  - Depo dosyası: `<KOK>/studyo/isler.json` (`KOK` = `isci_yonet.KOK`, testte `ISCI_YONET_HOME` ile geçici), `{"surum":1,"isler":[Is...]}`, atomik yazma (`isci_yonet._atomik_yaz`).
  - `Is` sözlüğü: `{"kimlik": "is-<8 hex>", "ad", "tur": "kod"|"uretim", "klasor": mutlak yol, "varsayilan_model": "claude"|"codex"|"agy", "izinli_modeller": [..], "test_komutu": str|"", "izinli_komutlar": [str], "codex_ag": bool, "beyin": {"kasa": yol, "proje": ad} | None, "olusturma": ISO}`.
  - `class IsDeposu: __init__(self, kok: Path)`; `liste() -> list[dict]`; `al(kimlik) -> dict` (yoksa `HataYanit("is_yok")`); `olustur(**alanlar) -> dict`; `guncelle(kimlik, **alanlar) -> dict`; `kaldir(kimlik) -> None` (yalnız listeden; klasöre dokunmaz).
  - `olustur` kuralları: `ad` boş olamaz, 1–80 karakter; `tur` geçerli; `klasor` yoksa: üretimde oluşturulur, kodda `HataYanit("klasor_yok")`; üretimde `referanslar/`, `ciktilar/`, `notlar/` oluşturulur (varsa dokunulmaz); kodda klasör bir git deposu değilse `git init` **yapılmaz**, `is.olustur` yanıtına `uyari: "git_yok"` eklenir.
  - Kurallar: `kurallar` metni verilirse Beyin bağlıysa proje `Kurallar.md`'ye (Task 7'deki `baglam.kural_yaz`), değilse `<klasor>/.isci/Kurallar.md`'ye yazılır; kod işinde `.isci/` `.git/info/exclude`'a eklenir.
  - Beyin bağlama: `beyin_bagla(is_, kasa) -> dict`: `python <kasa>/beyin.py bagla --ad <ad>` iş klasöründe çalıştırılır (Beyin'in kendi onay penceresi açılır); çıkış 0 → `is["beyin"]` doldurulur; değilse `{"durum":"elle","komut": "<kullanıcının çalıştıracağı komut>"}` döner, iş Beyin'siz kalır.
  - Kasa bulma: `isci_yonet._beyin_kasa(acik=None, dizin=klasor) -> str | None`.

- [ ] **Step 1: Failing tests:** `test_uretim_klasor_duzeni`, `test_kod_klasoru_yok_hata`, `test_kod_git_yok_uyari`, `test_ad_dogrulama` (boş, 81 karakter), `test_kalicilik` (yeni `IsDeposu` aynı listeyi okur), `test_kurallar_yerel` (Beyin yok → `.isci/Kurallar.md` + git exclude satırı), `test_beyin_bagla_basarisiz_komut_doner` (sahte kasa `beyin.py` çıkış 1 → `durum == "elle"`), `test_turkce_bosluklu_yol` (`"Kanal İşleri 🎬"` klasörü).
- [ ] **Step 2–4:** FAIL → uygula → PASS. **Step 5: Commit** `"Stüdyo: iş deposu ve iş türleri"`.

---

### Task 7: Bağlam kurucu (kurallar + bellek özeti)

**Files:**
- Create: `isci/src/isci/studyo/baglam.py`
- Test: `isci/tests/test_studyo_baglam.py`

**Interfaces:**
- Consumes: Task 6 `Is`; `isci_yonet.kural_onsozu(kasa, dizin, sinir)`.
- Produces:
  - `onsoz_kur(is_: dict, *, bellek_siniri=6000, kural_siniri=None) -> tuple[str, dict]` → (metin, bilgi). Metin bölümleri sırayla: `"--- İŞ ---"` (ad, tür, klasör), kurallar (Beyin bağlıysa `kural_onsozu`, değilse `.isci/Kurallar.md`), `"--- BELLEK ---"` (Beyin: `beyin.py context "<iş adı>" --project <proje> --compact-json --limit 8` çıktısından başlık + kısa özet satırları, `bellek_siniri` karakterle kesilir; Beyin yoksa `.isci/bellek/*.md` dosyalarının ilk satırları), `"--- İŞ TÜRÜ ---"` yönergesi (üretim: "Ürettiğin dosyaları `ciktilar/` altına yaz; referanslar `referanslar/`te."; kod: "Değişiklikleri doğrudan bu klasörde yap; commit atma."). `bilgi`: `{"kurallar": {...kural_onsozu bilgisi}, "bellek": {"kaynak": "beyin"|"yerel"|None, "karakter": n, "hata": str|None}}`.
  - Hata olursa iş durmaz: ilgili bölüm atlanır, `bilgi` nedeni taşır.
  - `kural_yaz(is_, metin) -> None` (Task 6 kullanır).

- [ ] **Step 1: Failing tests:** `test_yerel_kurallar_ve_bellek` (Beyin'siz iş; önsöz iki bölümü ve tür yönergesini içerir), `test_bellek_siniri` (uzun bellek kesilir, ≤ sınır), `test_beyin_hatasi_isi_durdurmaz` (sahte kasa `context` çıkış 1 → önsöz yine üretilir, `bilgi.bellek.hata` dolu), `test_beyin_baglantili_kurallar` (mevcut `test_cekirdek_beyin` yardımcıları gerçek test kasasıyla; yoksa SkipTest — mevcut desen).
- [ ] **Step 2–4.** **Step 5: Commit** `"Stüdyo: bağlam kurucu"`.

---

### Task 8: Oturum yöneticisi ve onay kapısı

**Files:**
- Create: `isci/src/isci/studyo/oturum.py`
- Test: `isci/tests/test_studyo_oturum.py`

**Interfaces:**
- Consumes: Task 2–7.
- Produces:
  - Kayıt: `<KOK>/studyo/oturumlar/<oturum>/meta.json` (`{"kimlik","is","model","mod","baslik","olusturma","model_oturumu","durum": "bos"|"calisiyor"|"bitti"|"yarida"}`) ve `olaylar.jsonl` (her olay `{"zaman", ...olay}`; metinler `isci_yonet.gizle` ile; `metin_parca` **yazılmaz**, yalnız birleşik `metin`).
  - `class OturumYoneticisi: __init__(self, kok: Path, depo: IsDeposu, yayinla: Callable[[str, dict], None], surucu_fabrikasi=surucu_olustur)`.
  - Yöntemler (servis bunları aynı adla açar): `ac(is_: str, model: str, mod: str = "onayli", oturum: str | None = None) -> dict` (yeni ya da var olanı yeniden açar; var olanda `model_oturumu` ile `devam`); `gonder(oturum, metin) -> {"durum": "gonderildi"|"sirada"}`; `durdur(oturum)`; `mod(oturum, mod)`; `model(oturum, model)` (yeni sürücü; son 20 kullanıcı/yanıt mesajı + "önceki model: X" özetiyle başlar); `onay(oturum, onay, karar) -> {"durum": "gonderildi"|"zaten_cevaplandi"}`; `olaylar(oturum) -> list`; `liste(is_) -> list[meta]`; `kapat(oturum)`; `hepsini_kapat()`.
  - Her sürücü olayı → `yayinla("oturum.olay", {"oturum", "olay"})` + günlük; `kota` olayları ayrıca `yayinla("kota.guncellendi", olay)`.
  - **Kuyruk:** tur sürerken `gonder` → kuyruğa, `{"durum":"sirada"}`; `tur_bitti` gelince sıradaki gider.
  - **Onay kapısı** (sürücüye gitmeden önce, `onay_iste` olayında):
    - `plan` modunda `ad ∈ {"yaz","duzenle","komut"}` → kullanıcıya sorulmadan `red` (olay yine günlüğe `onay_otomatik: "red"` ile düşer).
    - Oturum boyu izinler: kullanıcı `oturum_boyu` dediyse aynı `(ad, ozet)` çifti sonraki isteklerde otomatik `izin`.
    - `otonom` modunda `ad == "komut"` ve komut, `is_["izinli_komutlar"]` + `is_["test_komutu"]` + salt-okur listesinden (`ls`, `cat`, `pwd`, `git status`, `git diff`, `git log`, `grep`, `rg`, `find`) biriyle **başlıyorsa** (komut önekleri, `;&|`$<>` içeren komut hiçbir zaman otomatik değil) → otomatik `izin`; değilse kullanıcıya.
    - Kullanıcıya giden onay `yayinla("oturum.olay", {"oturum", "olay": onay_iste})`; cevap `onay()` ile; ikinci cevap `zaten_cevaplandi`.
  - **Hata:** sürücü başlatma `SurucuHatasi` → `hata` olayı + `tur_bitti("hata", hata_turu=...)`; oturum `bos` kalır.
  - **Yarıda:** servis açılışında `durum == "calisiyor"` olan oturumlar `yarida` yapılır; `ac` ile yeniden açılınca `devam`.
  - Kod işinde her `gonder` turundan önce `anlik.al(is_)` (Task 9) çağrılır; anlık kimliği tur başına meta'ya eklenir.

- [ ] **Step 1: Failing tests** (sahte sürücü: `surucu_fabrikasi` olarak olayları elle tetikleyen test sınıfı):
  - `test_ac_gonder_olaylar_gunluk` (metin_parca günlüğe yazılmaz, metin yazılır), `test_kuyruk` (tur sürerken ikinci mesaj `sirada`, tur bitince sürücüye gider), `test_plan_modu_otomatik_red`, `test_oturum_boyu_izin`, `test_otonom_izinli_komut` (`npm test` izinli → otomatik; `npm test; rm -rf /` → kullanıcıya), `test_cift_onay_cevabi`, `test_surucu_baslatma_hatasi` (`kurulu_degil` → `hata` olayı ≤ 10 sn), `test_yarida_ve_devam` (meta `calisiyor` → yeni yönetici `yarida` yapar; `ac` sürücüye `devam=model_oturumu` geçer), `test_model_degistir_ozetle`, `test_sir_suzgeci` (metinde sahte `sk-...` anahtarı günlükte maskeli).
- [ ] **Step 2–4.** **Step 5: Commit** `"Stüdyo: oturum yöneticisi ve onay kapısı"`.

---

### Task 9: Anlık görüntü ve değişiklikler (kod işleri)

**Files:**
- Create: `isci/src/isci/studyo/anlik.py`
- Test: `isci/tests/test_studyo_anlik.py`

**Interfaces:**
- Produces:
  - `al(klasor: str) -> dict`: git deposunda `git stash create` (boşsa `HEAD`) commit kimliği + izlenmeyen dosya listesi (`git ls-files --others --exclude-standard`) → `{"tur":"git","taban": sha, "izlenmeyen": [..]}`; git yoksa `{"tur":"kopya","dizin": <KOK>/studyo/anlik/<kimlik>}` (yalnız `kopyala(yol)` ile eklenen dosyalar). Çalışma ağacı ve index **değişmez**.
  - `kopyala(anlik, yol)`: kopya türünde, model bir dosyaya dokunmadan önce (Task 8, `arac` olayında `dosyalar`) çağrılır.
  - `degisiklikler(klasor, anlik) -> list[{"yol","durum": "degisti"|"yeni"|"silindi","diff": str (≤ 200 KB, fazlası kesilir + "kesildi": true)}]`.
  - `geri_al(klasor, anlik, yol) -> None`: git: taban sürümüne `git restore --source=<taban> --worktree -- <yol>`; anlıkta izlenmeyen değilken yeni oluşan dosya → silinir. kopya: kopyadan geri yazar / yeni dosyayı siler. Yol klasör dışına çıkarsa `HataYanit("gecersiz_yol")`.
- [ ] **Step 1: Failing tests:** `test_anlik_agaci_degistirmez` (git status önce/sonra aynı, index aynı), `test_degisiklik_listesi` (düzenlenen, yeni, silinen), `test_geri_al_duzenlenen`, `test_geri_al_yeni_dosya_siler`, `test_onceden_izlenmeyen_dosyaya_dokunmaz`, `test_git_yok_kopya`, `test_yol_kacisi` (`../x` → hata), `test_crlf_korunur` (`core.autocrlf false`).
- [ ] **Step 2–4.** **Step 5: Commit** `"Stüdyo: tur anlık görüntüsü ve geri al"`.

---

### Task 10: Dosyalar, önizleme, çıktı kaydetme, kota ve servis bağlantısı

**Files:**
- Create: `isci/src/isci/studyo/dosyalar.py`, `isci/src/isci/studyo/kota.py`
- Modify: `isci/src/isci/studyo/servis.py`
- Test: `isci/tests/test_studyo_dosyalar.py`, `isci/tests/test_studyo_servis.py`

**Interfaces:**
- Produces — `dosyalar.py`:
  - `liste(is_, alt="") -> list[{"ad","yol" (işe göre göreli),"klasor": bool,"boyut","degisme"}]` (`.git`, `node_modules`, `__pycache__`, `.isci` gizli; 2000 girdi sınırı + `"kesildi"`).
  - `oku(is_, yol) -> dict`: uzantıya göre `tur ∈ {"metin","markdown","gorsel","pdf","video","ses","ikili","buyuk"}`; metin/markdown ≤ 2 MB → `{"icerik": str}`; görsel/pdf ≤ 25 MB → `{"base64": str, "mime"}`; video/ses → `{"yol": mutlak}` (UI Tauri asset ile oynatır); > 25 MB → `{"tur":"buyuk","boyut"}`. Yol iş klasörü dışına çıkamaz.
  - `cikti_kaydet(is_, yol) -> {"hedef": göreli}`: üretim işinde `ciktilar/`a kopyalar; aynı ad varsa `ad-2.ext`, `ad-3.ext`...; zaten `ciktilar/` altındaysa `{"hedef": yol, "zaten": true}`.
- Produces — `kota.py`: `class Kota: guncelle(olay)`, `hepsi() -> {"claude": {...}|None, "codex": ..., "agy": None}` (agy her zaman `None` = bilinmiyor); son bilinen değer `<KOK>/studyo/kota.json`'da saklanır.
- Produces — servis yöntemleri (Task 1 `Servis`'e kaydedilir), params/sonuç:
  - `ortam.oku {} → {"modeller": {"claude"|"codex"|"agy": {"kurulu": bool, "surum": str|None, "giris": bool|None}}, "kasa": str|None, "surum": SURUM}` (`python <py/isci>/isci_yonet.py kontrol --json` alt sürecinin çıktısından; `kasa`: `isci_yonet._beyin_kasa()`).
  - `is.liste {}`, `is.olustur {ad,tur,klasor?,varsayilan_model,izinli_modeller,kurallar?,beyin: bool,test_komutu?,izinli_komutlar?,codex_ag?}`, `is.guncelle {kimlik, ...}`, `is.kaldir {kimlik}`.
  - `oturum.liste {is}`, `oturum.ac {is, model, mod?, oturum?}`, `oturum.gonder {oturum, metin}`, `oturum.durdur {oturum}`, `oturum.mod {oturum, mod}`, `oturum.model {oturum, model}`, `oturum.olaylar {oturum}`, `oturum.kapat {oturum}`, `onay.ver {oturum, onay, karar}`.
  - `degisiklik.liste {oturum}`, `degisiklik.geri_al {oturum, yol}`.
  - `dosya.liste {is, alt?}`, `dosya.oku {is, yol}`, `cikti.kaydet {is, yol}`.
  - `kota.oku {} → Kota.hepsi()` (Codex için açık bir sürücü varsa `kota_oku()` tetikler).
  - Olaylar: `servis.hazir`, `oturum.olay`, `kota.guncellendi`.
- [ ] **Step 1: Failing tests:** dosyalar: `test_tur_tespiti`, `test_buyuk_dosya` (26 MB seyrek dosya → `buyuk`, içerik yok), `test_yol_kacisi`, `test_cikti_kaydet_ad_cakismasi`; servis (alt süreçte gerçek `servis.py`, `ISCI_YONET_HOME` geçici, sahte CLI'lar PATH sarmalayıcılarıyla — mevcut `V2Base.sarmalayicilar` deseni): `test_uctan_uca_uretim_isi` (iş oluştur → `oturum.ac` claude → `oturum.gonder` → `oturum.olay` akışı → `tur_bitti`), `test_uctan_uca_onay` (codex, onay olayı → `onay.ver izin` → dosya oluşur → `degisiklik.liste`'de görünür → `degisiklik.geri_al` → dosya yok), `test_ortam_oku_cli_yok` (PATH boş → hepsi `kurulu: false`, servis çalışır).
- [ ] **Step 2–4.** **Step 5: Commit** `"Stüdyo: dosyalar, önizleme, kota ve servis yöntemleri"`.

---

### Task 11: Rust köprüsü (servis süreci)

**Files:**
- Create: `isci/masaustu/src-tauri/src/servis.rs`
- Modify: `isci/masaustu/src-tauri/src/main.rs`, `isci/masaustu/src-tauri/tauri.conf.json` (kaynaklara `../../src/isci/studyo/*` → `py/isci/studyo/`; asset protokolü kapsamı: kullanıcı ev dizini, yalnız okuma — video/ses önizleme için; CSP'ye `media-src asset: http://asset.localhost`)
- Test: `cargo test` (servis.rs içindeki birim testleri), ayrıca Task 15'te elle.

**Interfaces:**
- Consumes: mevcut `ortam_hesapla()` (python yolu), `betik_yolu()`.
- Produces:
  - Uygulama açılınca `Servis::baslat(app)`: `<python> <betik_dir>/studyo/servis.py` (stdin/stdout borulu, UTF-8, Windows'ta `CREATE_NO_WINDOW`, `PYTHONUTF8=1`); stdout her satırı `app.emit("servis-olay", satir)`; stderr son 64 KB bellekte.
  - `#[tauri::command] async fn servis_gonder(satir: String) -> Result<(), String>` (satırı stdin'e yazar).
  - Çökme: süreç çıkarsa `servis-olay`'a `{"olay":"servis.coktu","veri":{"stderr": son 2000 karakter}}` yayınlanır ve 1 sn sonra yeniden başlatılır; 60 sn içinde 3'ten fazla çökmede durur ve `{"olay":"servis.durdu"}`.
  - Pencere kapanınca stdin kapatılır, 5 sn sonra öldürülür.
  - Saf fonksiyon (test edilebilir): `fn cokme_izni(gecmis: &mut VecDeque<Instant>, simdi: Instant) -> bool` (60 sn penceresinde ≤ 3).
- [ ] **Step 1:** `cokme_izni` için `#[cfg(test)]` testleri (3 izin, 4. ret, 61 sn sonra yine izin).
- [ ] **Step 2:** `cd isci/masaustu/src-tauri && cargo test` → FAIL; uygula; PASS.
- [ ] **Step 3:** `cargo build` (Linux) uyarısız derlenir.
- [ ] **Step 4: Commit** `"Stüdyo: Tauri servis köprüsü"`.

---

### Task 12: UI kabuğu, servis istemcisi ve sahte servis

**Files:**
- Create: `isci/masaustu/ui/js/servis.js`, `isci/masaustu/ui/js/studyo/kabuk.js`, `isci/masaustu/ui/js/studyo/kota.js`, `isci/masaustu/ui-test/duman.mjs`
- Modify: `isci/masaustu/ui/index.html`, `isci/masaustu/ui/app.js`, `isci/masaustu/ui/stil.css`, `isci/masaustu/ui/mock.js`; `ui/js/pano.js` silinir (yerini sohbet alır)

**Interfaces:**
- Produces — `servis.js`:
  - `istek(yontem: string, params?: object): Promise<any>` (artan `id`; 120 sn zaman aşımı; hata yanıtı `Error` + `.kod`).
  - `dinle(olay: string, fn: (veri) => void): () => void` (abonelikten çıkış döner).
  - Tauri'de `invoke("servis_gonder", {satir})` + `listen("servis-olay")`; `window.__TAURI__` yoksa `mock.js`'teki `sahteServis` (aynı arayüz).
- Produces — `kabuk.js`: `kabukKur(kok: HTMLElement)`; durum: `{ aktifIs, aktifOturum, sagPanelAcik }`; bölümler: üst bar (`#ust-bar`: iş seçici, `kota.js` göstergesi, ayarlar), sol menü (`#sol`: İŞLER listesi + "Yeni iş", BU İŞTE: Sohbetler/Dosyalar, GENEL: İşler (arka plan), Ajanlar, Modeller/Ayarlar — mevcut ekran modülleri buraya bağlanır), orta (`#orta`), sağ (`#sag`, sürüklenebilir genişlik, daraltılabilir; genişlik `localStorage`).
  - `kota.js`: `kotaGostergesi(): HTMLElement`; `kota.oku` + `kota.guncellendi`; renk: kalan ≥ 50 yeşil, 20–49 sarı, < 20 kırmızı, `null` → "?" gri; tooltip: 5 saatlik/haftalık yüzde ve sıfırlanma saati (yerel saat).
- `mock.js` `sahteServis`: Task 10'daki tüm yöntemlere bellekte yanıt; `oturum.gonder` → zamanlayıcıyla `metin_parca`×3, `arac`, `onay_iste`, (onay sonrası) `metin`, `tur_bitti` olayları; tarayıcıda ve Playwright'ta kullanılır.
- [ ] **Step 1:** `ui-test/duman.mjs` (Playwright, `file://` ile `index.html`, mock): kabuk görünür; üst barda 3 kota göstergesi (Gemini "?"); sol menüde İŞLER; konsolda hata yok. `node isci/masaustu/ui-test/duman.mjs` → FAIL.
- [ ] **Step 2:** Uygula (mevcut `h()` ve stil değişkenleri; açık/koyu tema korunur).
- [ ] **Step 3:** `node isci/masaustu/ui-test/duman.mjs` → PASS; ekran görüntüsü `ui-test/cikti/kabuk.png` (gitignore).
- [ ] **Step 4: Commit** `"Stüdyo arayüzü: kabuk, servis istemcisi, kota göstergesi"`.

---

### Task 13: UI sohbet ekranı

**Files:**
- Create: `isci/masaustu/ui/js/studyo/sohbet.js`, `isci/masaustu/ui/js/studyo/kartlar.js`
- Modify: `isci/masaustu/ui/stil.css`, `isci/masaustu/ui-test/duman.mjs`

**Interfaces:**
- Consumes: `servis.js`, `kabuk.js` durumu, Task 10 yöntem/olayları, Task 2 olay şeması.
- Produces:
  - `sohbetAc(oturum: string): HTMLElement` — `oturum.olaylar` ile geçmişi çizer, sonra `oturum.olay` dinler.
  - Akış öğeleri (`kartlar.js`): `kullaniciMesaji`, `modelMetni` (Markdown: başlık, liste, kod bloğu, satır içi kod, bağlantı — HTML **kaçışlı**, `innerHTML`'e ham model metni girmez), `aracSatiri` (ikon + özet, tıklayınca girdi/çıktı; `duzenle/yaz` tıklanınca sağ panel Değişiklikler'de o dosya), `onayKarti` (İzin ver / Bu oturumda hep / Reddet; cevaplanınca düğmeler kilitlenir, seçilen yazılır), `hataSatiri` (+ `hata_turu` "giris"/"kurulu_degil" ise "Modeller ekranına git"), `siradaRozeti`, `turAyraci` (süre, kullanım).
  - Giriş alanı: Enter gönderir, Shift+Enter satır; model seçici (yalnız `izinli_modeller`), mod anahtarı (Plan / Onaylı / Otonom; değişince `oturum.mod`), Durdur (tur sürerken görünür → `oturum.durdur`); Otonom seçilince bir kez "Otonom: dosya düzenlemeleri ve izinli komutlar sormadan çalışır" uyarısı.
  - Sohbet listesi (sol menü "Sohbetler"): `oturum.liste`; "Yeni sohbet"; `yarida` rozetli oturumda "Devam et".
- [ ] **Step 1:** `duman.mjs`'e: yeni sohbet → mesaj gönder → 3 parça birleşik metin görünür → onay kartı → İzin ver → düğmeler kilitli → `tur_bitti` ayracı; model metnindeki `<img src=x onerror=alert(1)>` metin olarak görünür (XSS yok). FAIL.
- [ ] **Step 2:** Uygula. **Step 3:** PASS. **Step 4: Commit** `"Stüdyo arayüzü: sohbet, araç satırları, onay kartları"`.

---

### Task 14: UI sağ panel, iş sihirbazı ve ilk açılış

**Files:**
- Create: `isci/masaustu/ui/js/studyo/onizleme.js`, `isci/masaustu/ui/js/studyo/is_sihirbazi.js`, `isci/masaustu/ui/js/studyo/ilk_acilis.js`
- Modify: `isci/masaustu/ui/stil.css`, `isci/masaustu/ui-test/duman.mjs`

**Interfaces:**
- Produces:
  - `onizlemePaneli(is_): HTMLElement` — kod: sekmeler **Değişiklikler** (`degisiklik.liste`; dosya başına diff, satır renkleri, "Geri al" → onay sorusu → `degisiklik.geri_al`), **Terminal** (oturumdaki `arac(ad="komut")` çıktıları sırayla), **Dosyalar** (`dosya.liste` ağacı, tıklanınca `dosya.oku` görüntüleyici); üretim: **Önizleme** (son üretilen/seçilen dosya: görsel `<img src=data:>`, PDF `<embed type=application/pdf>` data URL, video/ses `<video>`/`<audio>` Tauri `convertFileSrc`, metin/markdown; galeri ◀ ▶; **Çıktılara Kaydet** → `cikti.kaydet` + tost; **Klasörde göster** → mevcut `klasor_ac`), **Dosyalar**.
  - Otomatik geçiş: `arac` olayı `durum=bitti` ve `dosyalar` doluysa, üretim işinde Önizleme o dosyaya, kod işinde Değişiklikler'e geçer.
  - `isSihirbazi(): Promise<Is|null>` — alanlar tasarım 8.4 + Test komutu + İzinli komutlar (virgüllü) + Codex ağ erişimi kutusu (üretimde görünür, varsayılan kapalı); Klasör: Tauri dialog `open({directory:true})`; üretimde varsayılan `~/Isci/<ad>`. Beyin bağlantısı seçiliyse sonuç `durum: "elle"` gelirse komut kopyalanabilir kutuda gösterilir.
  - `ilkAcilis(): Promise<void>` — `ortam.oku`: modeller listesi (kurulu/giriş/sürüm; eksikse "Kurulum rehberi" bağlantısı), kasa yoksa "Beyin olmadan devam" ya da "Var olan kasayı seç" (klasör seçici, `ayar` ile kaydedilir) ; ilk iş yoksa sihirbaz. Bir kez tamamlanınca `localStorage` işareti.
- [ ] **Step 1:** `duman.mjs`'e: sihirbazla üretim işi oluştur → sohbette mock `arac(dosyalar=["ciktilar/kapak.png"])` → sağ panel görseli gösterir → Çıktılara Kaydet tostu; kod işi → Değişiklikler'de mock diff → Geri al onayı. FAIL.
- [ ] **Step 2:** Uygula. **Step 3:** PASS. **Step 4: Commit** `"Stüdyo arayüzü: önizleme paneli, iş sihirbazı, ilk açılış"`.

---

### Task 15: Uçtan uca doğrulama, belgeler, CI

**Files:**
- Modify: `isci/README.md` (Stüdyo bölümü: ne yapar, iş türleri, modlar, kota, sınırlar — Gemini kotası okunamaz, Codex app-server deneysel), `isci/masaustu/README.md`, `.github/workflows/isci.yml` (test matrisi değişmez; yeni testler otomatik bulunur; `cargo test` adımı masaüstü işine eklenir), `isci/pyproject.toml` (package-data: `studyo/*.py` paket içinde zaten; `packages` listesine `isci.studyo`), `docs/superpowers/specs/...` (durum: "Faz 1 uygulandı").
- [ ] **Step 1:** `cd isci && python3 -m unittest discover -s tests -t .` → OK (gerçek CLI'lar PATH'ten çıkarılmış hâlde de: `PATH=/usr/bin:/bin:/usr/local/bin`).
- [ ] **Step 2:** `python3 isci/araclar/esitle.py --denetle` → `eşit` (stüdyo eşitlenmez).
- [ ] **Step 3:** Linux'ta `npm ci && npx tauri build --bundles deb`; deb'i kur, Xvfb altında aç; gerçek CLI'larla: üretim işi oluştur, Claude ile "notlar/deneme.md yaz" (Onaylı: onay kartı → izin → sağ panelde metin), Codex ile Plan modunda "dosya oluştur" (dosya oluşmaz), agy ile tek mesaj; kod işinde Claude bir dosyayı düzenler → Değişiklikler'de diff → Geri al. Ekran görüntüleri scratchpad'e; deb kaldırılır.
- [ ] **Step 4:** Commit + push; CI'nin üç işletim sisteminde yeşil olduğunu izle.
- [ ] **Step 5: Commit** `"Stüdyo Faz 1: belgeler ve CI"`.

---

## Faz 2 ve Faz 3

Faz 1 birleştirildikten sonra aynı süreçle ayrı planlar yazılır (`docs/superpowers/plans/2026-12-14-isci-studyo-faz2.md`, `…-faz3.md`); kapsamları tasarım belgesi §10'da sabit. Faz 2 bu plandaki arayüzlere dayanır: `alt_ajan_calistir` ve `bellek_oner` MCP araçları `OturumYoneticisi` üzerinde yeni yöntemler ve yeni olay türleri (`alt_ajan`, `bellek_oneri`) olarak eklenir; `olaylar.dogrula` genişletilir.
