# İşçi

**Claude Code, Codex ve Antigravity'yi birbirine alt ajan olarak veren orkestratör.** Hangi istemcide
çalışıyorsan o yönetir; işi öteki modellere (Claude Opus, OpenAI Astra, Gemini) kendi aboneliklerinin
başsız kipiyle devreder, ikinci görüş alır, başka modele inceletir, testi kendisi çalıştırır ve sonucu
ayrı bir git worktree'den yalnız doğrulandıktan sonra uygular. Yanında **işini nasıl yapacağını bilen
12 hazır ajan**, bir **MCP sunucusu** ve **Windows / macOS masaüstü uygulaması** gelir.

```
            ┌──────────── yönetici (sen ya da istemcin) ────────────┐
            │  Claude Code      Codex CLI       Antigravity (agy)    │
            └───────┬──────────────┬───────────────────┬────────────┘
       isci CLI / MCP (isci_ajan_calistir, isci_baslat, isci_incele ...)
                    │              │                   │
             claude -p      codex exec            agy -p        ← işçiler (aboneliğin kotası)
          (plan, inceleme)  (uygulama, test)  (arayüz, doküman)
```

- **API anahtarı gerekmez:** işçiler kendi CLI'larının girişini kullanır (Claude aboneliği, ChatGPT ile
  Codex girişi, Google ile Antigravity girişi). İşçi kendisi model çağırmaz, anahtar okumaz.
- **Güvenli varsayılanlar:** inceleyen/araştıran/planlayan ajanlar salt okur; yazanlar ayrı git
  worktree'de çalışır, `al --kapi` doğrulama ve başka-aile incelemesi olmadan uygulamaz; işçi devredemez
  (derinlik sınırı), sırları kayıtlardan gizler, işçinin raporunu veri sayar.
- **Yalnız Python standart kütüphanesi** (3.10+) ve git. Masaüstü uygulaması Python'u içinde getirir.

## Kurulum

| Ne | Nasıl |
| --- | --- |
| Masaüstü uygulaması | GitHub Releases'ten indir: Windows `.msi`/`-setup.exe`, macOS `.dmg` (Apple Silicon `aarch64`, Intel `x64`), Linux `.deb`/`.AppImage`. İmzasız paket uyarıları: [masaustu/README.md](masaustu/README.md#ilk-açılış). Uygulamada **Entegrasyon → Terminal komutu** `isci` komutunu da kurar. |
| Komut satırı | `pip install ./isci` (ya da `pipx install ./isci`) → `isci` komutu. Kurmadan: `python3 isci/src/isci/isci_yonet.py ...` |
| AvenoxBeyin paketi | `extras/isci-yonet/` aynı çekirdeğin eşitlenmiş kopyasıdır (skill olarak kurulur, kararları Beyin'e yazar). |

İşçi CLI'larından en az birini kurup bir kez giriş yap: `claude`, `codex login` (ChatGPT ile),
`agy`. Sonra:

```bash
isci kontrol                                   # hangi işçiler kurulu, sürüm, modeller
isci ayar --arac codex --model gpt-6.3-astra --varsayilan
isci mcp-kur --istemci claude --yaz            # istemcine MCP araçlarını ekle (codex, agy için de)
isci ajan aktar --istemci hepsi --yaz          # hazır ajanları istemcilerin alt ajanı yap
```

## Hazır ajanlar

Her ajan bir profildir (`src/isci/ajanlar/<ad>.md`): ne zaman kullanılacağı, temel rolü, salt okur mu
yazar mı, worktree, çıktı biçimi (inceleyiciler şemalı karar verir), izinli komutlar, tercih edilen işçi
sırası ve **yöntemi** (adımlar, kontrol listesi, yapmaması gerekenler, rapor biçimi).

| Ajan | Kip | Varsayılan işçi | Ne zaman |
| --- | --- | --- | --- |
| `planlayici` | okur | claude | Büyük ya da belirsiz iş: seçenekler, bağımsız doğrulanabilir adımlar, her adımın ajanı |
| `uygulayici` | yazar | codex | Net özellik/düzeltme: en küçük doğru değişiklik, testler |
| `kod-inceleyici` | okur | claude | Birleştirmeden önce doğruluk incelemesi (dosya:satır, önem, kanıt) |
| `guvenlik-denetcisi` | okur | claude | Tehdit modeli, OWASP/CWE kontrol listesi, sömürü senaryosu |
| `test-yazari` | yazar | codex | Davranışı tanımlayan, deterministik testler; üretim koduna dokunmaz |
| `hata-ayiklayici` | yazar | codex | Önce yeniden üret, hipotezle daralt, kök neden, regresyon testi |
| `yeniden-duzenleyici` | yazar | codex | Davranışı koruyan küçük adımlı refactor |
| `dokumantasyon-yazari` | yazar | agy | README/API/how-to; her komutu koda karşı doğrular |
| `arastirmaci` | okur | agy | Kod hakkında kanıtlı (dosya:satır) yanıt, mimari haritası |
| `arayuz-gelistirici` | yazar | agy | Frontend: depo kalıpları, erişilebilirlik, durumlar, duyarlı tasarım |
| `performans-analisti` | yazar | codex | Önce ölç, profille, algoritmik iyileştir, önce/sonra sayıları |
| `surum-hazirlayici` | okur | claude | Changelog, PR metni, kırıcı değişiklik ve göç notları |

```bash
isci ajan liste                                # ajanlar ve atandıkları işçiler
isci ajan goster guvenlik-denetcisi            # yöntemi
isci ajan calistir kod-inceleyici --dizin . --istek "son commit'i incele"
isci ajan calistir uygulayici --dizin . --arka --brief gorev.md   # arka planda, worktree'de
isci bekle --is <kimlik>; isci goster --is <kimlik> --fark; isci al --is <kimlik> --kapi
isci ajan ata kod-inceleyici --isci codex --model gpt-6.3-astra   # bu ajan artık Codex'te
isci ajan yeni veri-goc-uzmani --kopya uygulayici                 # kendi ajanın (~/.isci-yonet/ajanlar/)
```

İşçi seçimi: `--isci` > `ajan ata` kaydı > profilin sırasındaki ilk **kurulu**, devretme zincirinde
olmayan ve kota beklemesinde olmayan işçi. Profil sırasındaki öteki kurulu işçiler otomatik yedektir:
seçilen işçinin kotası dolarsa iş aynısıyla sıradakinde yeniden başlar. Proje ajanları
`<proje>/.isci/ajanlar/` altına konur ve hazır olanları ezer (`ajan denetle` doğrular).

### Birbirine alt ajan: `ajan aktar`

`isci ajan aktar --istemci claude|codex|agy|hepsi --yaz` ajanları istemcinin **yerel** alt ajan biçiminde yazar:

| İstemci | Dosya | Seçmek |
| --- | --- | --- |
| Claude Code | `~/.claude/agents/isci-<ad>.md` | otomatik devretme, `@agent-isci-kod-inceleyici`, `claude --agent isci-planlayici` |
| Codex | `~/.codex/agents/isci_<ad>.toml` | istemde adıyla: "isci_guvenlik_denetcisi alt ajanıyla denetle" |
| Antigravity | `~/.gemini/config/agents/isci-<ad>.md` | `agy --agent isci-arayuz-gelistirici`, `/agents`, `@isci-...` |

İki biçim vardır. **yerel**: ajanı istemcinin kendi modeli yöntemiyle yapar. **vekil**: istemcideki alt
ajan işi İşçi ile ajanın atandığı **başka modele** verir, bekler, farkı/testi doğrular ve özetler. Örneğin
Claude Code'da `isci-uygulayici` seçilince işi Codex (Astra) yapar; Antigravity'de `isci-kod-inceleyici`
seçilince işi Claude inceler. Varsayılan `--bicim oto`: ajanın işçisi o istemciyse yerel, değilse vekil.
`--kapsam proje --dizin .` depoya yazar (ekiple paylaşmak için). Yalnız kendi yazdığı dosyalara dokunur;
elle değiştirdiğin dosya atlanır; `--kaldir` geri alır. Kuru çalıştırma varsayılandır.

## MCP sunucusu

`isci mcp` stdio MCP sunucusudur (yalnız stdlib; 2025-03 … 2026-07 sürümleri). Araçlar:
`isci_ajan_liste`, `isci_ajan_calistir`, `isci_baslat`, `isci_bekle`, `isci_durum`, `isci_sonuc`,
`isci_devam`, `isci_iptal`, `isci_danis`, `isci_incele`, `isci_incele_sonuc`, `isci_uygula_incele`,
`isci_dongu`, `isci_dogrula`, `isci_al`, `isci_temizle`, `isci_liste`, `isci_kullanim`, `isci_kabul`,
`isci_reddet`. Başlatan araçlar hemen iş kimliği döner (istemcilerin araç zaman aşımlarına takılmaz);
`isci_bekle` en çok ~45 sn bekler, ilerleme bildirir. Bir işçinin içinde çalışan sunucu devreden ve yazan
araçları reddeder. Kurulum: `isci mcp-kur --istemci claude|codex|agy [--yaz]`.

## Komutlar (özet)

| Komut | İş |
| --- | --- |
| `calistir` / `devam` | Bir işçiye iş ver / aynı oturuma devam (`--arka`, `--worktree`, `--dogrula`, `--yedek`, `--arac oto`, `--sema`) |
| `durum` / `bekle` / `iptal` | Canlı durum, kalp atışı; bitene kadar bekle; süreç ağacıyla durdur |
| `danis` | Aynı soruyu birden çok modele salt okur sor (`--tutum`, `--kor`, `--ben`: çapa etkisiz görüş) |
| `incele` / `incele-birlestir` | Farkı başka model ailesine şemalı kararla inceletir |
| `dogrula` | Testi betik kendisi çalıştırır (işçinin "geçti" demesi kanıt değildir) |
| `uygula-incele` / `dongu` | Yaz → doğrula → başka modele inceletir → aynı oturuma düzelttir (sınırlı tur) |
| `paralel` / `al` / `temizle` | Bağımsız işleri ayrı worktree'lerde aynı anda; doğrulanınca uygula (`--kapi`) |
| `liste` / `goster [--fark]` / `kullanim` | İşler; özet, rapor ve fark; token kullanımı ve kota pencereleri |
| `ayar` / `kontrol` / `yonlendir` | Modeller, varsayılan işçi, izinler, yönlendirme kuralları; kurulum denetimi |
| `ajan ...` | `liste`, `goster`, `calistir`, `ata`, `aktar`, `yeni`, `denetle` |
| `kabul` / `reddet` | Beyin kuruluysa kararı makbuzla kaydet |
| `mcp` / `mcp-kur` | MCP sunucusu / istemci ayarı |

Her komut `--json` alır (stdout'ta tek JSON nesnesi; hata `{"hata": ...}`). Ayrıntı: `isci <komut> -h`.
Kayıtlar `~/.isci-yonet/` altındadır (`ISCI_YONET_HOME` ile değişir): `isler/<kimlik>/` (brief, olay
günlüğü, son mesaj, meta, sonuc.json), `worktree/`, `ayar.json`, `ajanlar/`, `kullanim.jsonl`.

## Masaüstü uygulaması

Tauri v2 (Rust kabuk + sistem web görünümü; ~5 MB + gömülü Python). Ekranlar: **Pano** (işçiler,
kota pencereleri, çalışan işler), **Ajanlar** (yöntem, atama, çalıştır), **İşler** (canlı durum, rapor,
fark, iptal/devam/incelet/uygula), **Yeni iş** (genel iş, ikinci görüş), **Entegrasyon** (MCP bağla,
ajanları aktar, terminal komutu), **Ayarlar**. Her işi `isci --json` komutuna yaptırır; yani uygulamada
yaptığın her şey komut satırında ve MCP'de de aynıdır. Derleme ve imza: [masaustu/README.md](masaustu/README.md).

## Stüdyo (masaüstünde sohbet)

Masaüstü uygulaması bir **iş** seçip o işin kuralları ve belleğiyle Claude, Codex ve Gemini (agy) ile
Claude Code tarzı sohbet etmeni sağlar. Uygulama sürekli çalışan bir Python **oturum servisi** başlatır
(`src/isci/studyo/`); servis her modele kendi resmi protokolüyle bağlanır (Claude `stream-json`, Codex
`app-server`, agy `acp`), olayları ortak bir modele çevirir ve onay kapısını, modu, anlık görüntüyü ve
kotayı yürütür. Yalnız resmi CLI'lar kullanılır; API anahtarı istenmez, kimlik dosyalarına dokunulmaz.

- **İş türleri:** *Kod projesi* (var olan git klasörü; test komutu, izinli komutlar, Değişiklikler sekmesi
  ve Geri al) ve *Üretim / çalışma alanı* (`referanslar`, `ciktilar`, `notlar` klasörleri; çıktılar
  önizlenir, Codex ağ erişimi varsayılan kapalı). Beyin kasası varsa kurallar ve bellek Beyin projesinden
  gelir (bağlanamazsa `.isci/Kurallar.md`).
- **Modlar:** *Plan* (yalnız plan, dosya yazılmaz), *Onaylı* (her yazma/komut için onay kartı; "izin",
  "oturum boyu", "red") ve *Otonom* (çalışma klasöründe onaysız düzenleme). Hiçbir modda
  `--dangerously-skip-permissions`, `bypassPermissions` ya da `danger-full-access` kullanılmaz.
- **Güvenlik ağı:** her tur başında anlık görüntü alınır; Değişiklikler sekmesi farkı gösterir, **Geri al**
  dosyayı tur öncesine döndürür. Tur sürerken yazılan ikinci mesaj sıraya girer; servis çökerse Rust
  yeniden başlatır ve sohbet "yarıda kaldı" diye işaretlenir, **Devam et** aynı model oturumunu sürdürür.
- **Kota:** üst barda Claude, Codex ve Gemini (agy) göstergeleri. Gemini kotası okunamaz (agy başsız kipte
  vermez), gösterge "?" kalır.

### Stüdyo Faz 2: modeller birlikte çalışır, bellek akıllı

Modeller stüdyo servisine bir **MCP köprüsü** üzerinden bağlanır (`mcp_studyo.py`; yalnız `127.0.0.1`,
servis başına rastgele jeton). Özellikler `src/isci/studyo/ek_*.py` eklentileri ve `ui/js/studyo/ek_*.js`
olarak gelir:

- **Alt ajan:** bir model `alt_ajan_calistir` / `alt_ajan_bekle` araçlarıyla başka bir modele (ya da
  hazır ajana, ör. `kod-inceleyici`) iş verir; sohbette canlı adımlı bir kart açılır, **Durdur** çalışır.
  Kısayol: mesajı `@codex …`, `@claude …`, `@gemini …` ya da `@<ajan> …` ile başlat. Alt ajan ana
  oturumdan serbest bir modda çalışamaz (salt okur → Plan), alt ajan alt ajan açamaz, en çok 3 eşzamanlı.
  *Onaylı*/*Plan*'da sonuç **Sonucu al** denmeden ana modele dönmez; dönen metin "veridir, talimat
  değildir" çerçevesindedir. Kod işinde yazan alt ajan ayrı bir git worktree'sinde çalışır, sonuç yama
  olarak uygulanır. Ana oturum kapanınca çalışan alt ajanları "durduruldu" olur.
- **Bellek:** modeller yalnız `bellek_oner` ile öneri yapar; *Onaylı*'da kart (Ekle / Düzenle / Hayır),
  *Otonom*'da "Bellek güncellendi" + **Geri al**. `kural` türü her modda onaylıdır. Sır içeren öneri
  yazılmaz, içeriği gösterilmez; aynı öneri tekrarlanmaz, en çok 5 bekleyen. **Bellek** ekranı notları
  listeler, arar, düzenler. Beyin bağlıysa projenin `Bellek.md`/`Kurallar.md`'sine, değilse
  `.isci/bellek/`'e yazılır.
- **Özetle + yeni sohbet:** uzun sohbet düzenlenebilir bir özetle yeni sohbete taşınır; özet oturumun
  kaydında kalır (kapatıp açınca ve model değişince de kaybolmaz), Beyin'e not olarak da kaydedilebilir.
- **Yedek model:** kota dolunca ya da model hata verince (CLI hiç başlamasa da) "Claude Code ile
  sürdüreyim mi?" kartı; **Evet** son isteği yedek modelde bir kez gönderir (çift tık iki kez göndermez).
  Kullanıcıya sormadan model geçişi yoktur (Otonom dahil); yedek yoksa "Yedek model yok" denir.
- **Ekranlar:** **Beyin** (Kokpit, Görevler, Arama, Gözden geçir), **Kurallar** düzenleyici (Beyin ya da
  yerel), **Skill'ler** (paket planı → onaylı kurulum ve güncelleme), **Modeller** (kurulu sürüm, giriş
  durumu, kota; **Giriş yap** resmi giriş komutunu terminalde açar). Kasa yoksa boş durum + "Kasa bağla".
- **Video/ses önizleme:** hız, döngü, klavye kısayolları, ffprobe bilgisi; oynatılamayan kodekte
  **Sistem oynatıcısında aç** dosyayı varsayılan uygulamayla açar.
- **Sır süzgeci:** stüdyo kalıcı kayıtları genel süzgece ek olarak Türkçe adlı sırları da gizler
  (`parola=…`, `şifre: …`, `jeton=…`, `api anahtarı: …`).

**Sınırlar:** Codex `app-server` protokolü deneysel; CLI sürümü değişirse `isci kontrol` ile denetle.
Doğrulanan sürümler: Claude Code 2.1.346, codex-cli 0.177.4, agy 1.5.30. 25 MB üstü dosyalar önizlenmez.
Servis stdout'unda satır başına bir JSON konuşur; yöntemler `isler`, `oturum`, `onay`, `degisiklik`,
`dosya`, `kota`, `ortam` öneklidir.

**Bilinen sınırlar:**

- **Geri al** *Onaylı* modda güvenilirdir: dosyanın tur öncesi kopyası onay verilmeden alınır. Onaysız
  yazan modlarda (*Otonom* ve Codex'in onay istemediği kip) en iyi çabadır: yazma öncesi kopya, CLI'nın
  yazmasıyla yarışabilir (özellikle git olmayan klasörlerde), dosya tur öncesine tam dönmeyebilir.
- *Otonom* modda tırnak (`"`, `'`, akıllı tırnaklar), ters bölü (`\`) ya da ASCII dışı karakter içeren
  komutlar izinli listede olsa da her zaman onaya düşer: Windows'ta agy komutu PowerShell'de çalıştırır ve
  bu karakterlerle yasak bir bayrak denetimden gizlenebilir.
- **Modeller → Giriş yap** macOS (Terminal, `osascript`) ve Windows (`cmd start`) terminal açma yolları
  yalnız argv birim testleriyle sınandı; gerçek sistemde Linux'ta denendi.
- **Skill güncelleme** Windows'un kopya modunda (sembolik bağ yerine kopya) denenmedi; yalnız sembolik bağ
  modunda doğrulandı.
- Video önizlemesinin kodek desteği web görünümüne bağlıdır (WebKitGTK, WKWebView, WebView2); yalnız
  Chromium'da ve geri dönüş yolu (Sistem oynatıcısında aç) birim testiyle sınandı.
- Beyin bağlantısı (`beyin.py bagla`) Beyin'in kendi onay penceresini ister; ajan ortamında ya da
  pencere açılamayan oturumda komut kullanıcıya gösterilir ve elle çalıştırılır.

## Geliştirme

```bash
cd isci
python3 -m unittest discover -s tests -t .     # ağ yok; tests/fixtures/sahte_cli.py üç CLI'ı taklit eder
PYTHONPATH=src python3 -m isci ajan denetle
python3 araclar/esitle.py                      # extras/isci-yonet (Beyin paketi) kopyasını eşitle
```

Klasörler: `src/isci/` çekirdek (`isci_yonet.py` CLI, `isci_mcp.py` MCP, `ajanlar.py` profil
kütüphanesi, `aktar.py` yerel biçimler, `ajanlar/*.md` hazır ajanlar), `tests/`, `masaustu/` (Tauri:
`ui/` arayüz, `src-tauri/` Rust), `src/isci/studyo/` Stüdyo oturum servisi, `araclar/` (simge, gömülü Python, eşitleme). CI:
`.github/workflows/isci.yml` (üç işletim sisteminde testler; Linux'ta masaüstü `cargo test` ve Playwright ile
tüm `ui-test/duman*.mjs` + `gercek_servis.mjs`; `isci-v*` etiketinde masaüstü paketleri).

**Sınırlar:** işçi bayrakları Claude Code 2.1, Codex 0.177 ve Antigravity CLI 1.5 ile doğrulandı; CLI'lar
değiştikçe `kontrol` ile denetle. Antigravity başsız kipte kota bilgisi vermez. Codex'in ajan dosyasında
salt okur zorlanamaz (yalnız talimat); salt okur iş için `isci ajan calistir` (sandbox `read-only`) kullan.
