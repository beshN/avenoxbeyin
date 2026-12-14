# İşçi Stüdyo: tek masaüstü uygulaması (tasarım)

Tarih: 2026-12-14 · Durum: taslak (inceleme sonrası), kullanıcı onayı bekliyor · Dal: `isci-yonet` (beshN/avenoxbeyin)

## 1. Amaç ve neden

Kullanıcı bugün üç ayrı parçayla çalışıyor: İkinci Beyin (Obsidian kasası, kurallar, bellek,
skill'ler), İşçi (Claude Code / Codex / Antigravity'ye iş dağıtan CLI + masaüstü uygulaması) ve
modellerin kendi uygulamaları. İstediği: **Claude Code gibi görünen tek bir uygulama.** O gün hangi
işle uğraşacağını seçer; her işin kendi kuralları ve belleği vardır ve hangi model çalışırsa
çalışsın aynı kuralları/belleği görür; Claude, Codex (ChatGPT) ve Gemini'yi aynı yerden kullanır,
birbirlerine alt ajan olarak iş verdirir. **Ücret API'den değil, üç aracın kendi abonelik
kotasından** gelir.

Uygulamanın çalışma adı **İşçi Stüdyo** (mevcut "İşçi" masaüstü uygulamasının büyümüş hâli; ad
kullanıcı değiştirebilir, ürün adı tek yerde: `tauri.conf.json` `productName`).

## 2. Hedefler

1. **İş (workspace) seçerek başlama.** İki tür:
   - **Kod projesi:** bir klasöre ve git'e bağlı. Dosya ağacı, terminal, git durumu, diff
     inceleme/onay ön planda.
   - **Üretim / çalışma alanı:** sabit klasör düzeni (`referanslar/`, `ciktilar/`, `notlar/`).
     Git ve kod inceleme araçları gizli; odak metin, prompt, görsel, video, PDF üretimi.
2. **Claude Code tarzı sohbet:** akan yanıt, araç adımları (dosya okuma, komut, düzenleme)
   satır satır, onay kartları, durdurma.
3. **Sağ panel: canlı önizleme** — kod işinde diff / terminal / (Faz 3) web önizleme; üretim
   işinde görsel, video, PDF, uzun metin; tek tıkla **Çıktılara Kaydet**.
4. **Alt ajan görünürlüğü:** bir model ötekine iş verdiğinde ana akışta açılır-kapanır kart
   (model, ne yapıyor, süre, sonuç); durdurma; sonucu **onaysız ana akışa almama**.
5. **Akıllı bellek:** model belleğe yazmak istediğinde tek satırlık öneri ("Belleğe ekleyeyim
   mi?") ya da "Bellek güncellendi (Geri al)" bildirimi; **Oturumu özetle ve yeni sohbet aç**.
6. **Üç çalışma modu** (sohbet kutusunun altında): **Plan** (salt okur), **Onaylı** (varsayılan;
   yazma/komut/dış araçta tek tık onay), **Otonom** (sormadan ilerler, sınırlar içinde).
7. **Kota ve model sağlığı:** üç modelin kota durumu üst barda; kota dolarsa ya da CLI hata
   verirse "X'in kotası doldu, bu adımı Y ile sürdüreyim mi?" önerisi.
8. **Beyin ve skill'ler uygulamada:** Beyin ekranları (arama, görevler, kurallar, doktor) ve
   skill yönetimi (kurulu skill'ler, isteğe bağlı paketler, kur/güncelle).

## 3. Hedef dışı

- Kendi modelimizi ya da model API istemcisi yazmak: modeller her zaman **resmi CLI'lar**
  üzerinden çalışır (claude, codex, agy).
- Bulut senkronu, çok kullanıcılı paylaşım, mobil.
- Beyin çekirdeğini (beyin.py ve betikleri) değiştirmek: uygulama Beyin'e yalnız **kendi
  komutlarıyla** yazar.
- Linux masaüstü paketi birinci hedef değil (CI zaten üretiyor; bozulmasın yeter).

## 4. Anti-hedefler (çalışsa bile başarısızlık sayılır)

- API anahtarı istemek ya da API ücretine düşmek. Abonelik girişi yoksa uygulama "giriş yap"
  der, API'ye geçmez.
- Kullanıcının abonelik jetonlarını okumak, kopyalamak, başka sürece aktarmak. Uygulama yalnız
  CLI'ları başlatır; kimlik doğrulama CLI'larda kalır.
- Belleğin çöplüğe dönmesi: modelin kullanıcıya göstermeden belleğe toplu yazması.
- Parola/anahtar/kişisel verinin belleğe ya da kalıcı günlüğe yazılması.
- Otonom modda proje klasörü dışına yazmak ya da CLI sandbox'ını kapatmak
  (`--dangerously-*` bayrakları hiçbir modda kullanılmaz).
- "Yaptım" deyip doğrulanmamış iş: alt ajan sonucu kullanıcı onayı olmadan ana akışa girmez
  (Onaylı modda), testler uygulamanın kendi koşturduğu kapıdan geçer.

## 5. Kısıtlar

- **Platform:** Windows 10+ ve macOS 11+ birincil (Apple Silicon + Intel). Tauri 2 (mevcut).
- **Çekirdek:** Python 3.10+ standart kütüphane (mevcut İşçi çekirdeği; uygulama içine gömülü
  python-build-standalone ile gelir). Yeni Python bağımlılığı yok.
- **CLI sürümleri (doğrulandı 2026-12-14):** Claude Code 2.1.346, codex-cli 0.177.4, agy 1.5.30.
  - Claude: `claude -p --input-format stream-json --output-format stream-json
    --include-partial-messages --permission-prompts host --permission-mode <mod> --resume <id>`
    (onay istekleri stdio üzerinden "host"a gelir).
  - Codex: `codex app-server` (JSON-RPC; `thread/start|resume`, `turn/start|interrupt`,
    `item/commandExecution/requestApproval`, `item/fileChange/requestApproval`,
    `item/permissions/requestApproval`, `account/rateLimits/read|updated`). **Deneysel** —
    şema `codex app-server generate-json-schema` ile sürüme göre doğrulanır.
  - agy: `agy acp` (Agent Client Protocol stdio; `session/new|load|prompt|cancel`,
    `session/request_permission`), `--mode plan|accept-edits|auto`. Kota okunamaz.
- **Abonelik:** Claude (Pro/Max girişi), Codex (ChatGPT girişi), agy (Google girişi). Kullanıcı
  API anahtarı istemedi; açıkça reddetti.
- **Testler:** CI'da gerçek CLI yok → her protokol için sahte CLI (mevcut `sahte_cli.py`
  yaklaşımı), üç işletim sisteminde.

## 6. Yaklaşımlar

| | Yol | Artı | Eksi |
|---|---|---|---|
| **A (seçildi)** | Mevcut Tauri uygulamasını büyüt; altına sürekli çalışan Python **oturum servisi**; her modele kendi resmi protokolüyle bağlan | Mevcut çekirdek (kurallar, Beyin, kota, yedek, alt ajan, 12 ajan, MCP) test edilmiş hâliyle kullanılır; küçük paket; bağımlılık yok | Arayüz büyür; vanilla JS daha düzenli yapıya geçmeli |
| B | Üç modele tek protokol: ACP (Claude/Codex için Zed'in adaptörleri) | Tek protokol | Temel parçalar başkasının adaptörüne bağlı; Codex kotası/onay ayrıntıları kaybolabilir |
| C | Electron ile sıfırdan | Geniş ekosistem | Mevcut emek çöpe; 100 MB+; çekirdeği yeniden yazmak |

Kullanıcı A'yı seçti. B'den alınan: agy'ye ACP ile bağlanılır (onun resmi protokolü).

## 7. Mimari

```
┌──────────── Tauri penceresi (WebView) ─────────────┐
│ UI (HTML/CSS/JS, modüller)                          │
│   invoke("servis", istek)  ◄── olay: "servis-olay"  │
└───────────────┬─────────────────────────────────────┘
                │ Rust (main.rs): servis sürecini başlatır, stdio JSON satırlarını
                │ köprüler, çökünce yeniden başlatır, uygulama kapanınca kapatır
┌───────────────▼─────────────────────────────────────┐
│ Python oturum servisi  (isci/src/isci/stüdyo/…)     │
│  • İş deposu: işler, türleri, klasörleri, Beyin bağı │
│  • Oturum yöneticisi: sohbetler, olay günlüğü        │
│  • Sürücüler: ClaudeSurucu (stream-json),            │
│    CodexSurucu (app-server JSON-RPC), AgySurucu (ACP)│
│  • Onay kapısı (mod + kullanıcı kararları)           │
│  • Bağlam kurucu: iş kuralları + bellek özeti        │
│  • Bellek: öneri kuyruğu → Beyin note-* komutları    │
│  • Alt ajan: model→model görevler (MCP aracı)        │
│  • Kota: claude/codex okuma, agy "bilinmiyor"        │
│  • Mevcut İşçi çekirdeği (isci_yonet.py) kütüphane   │
└───────┬───────────────┬───────────────┬─────────────┘
     claude -p       codex app-server   agy acp
   (stream-json)       (JSON-RPC)        (ACP)
```

**Servis protokolü (UI ↔ servis):** satır başına bir JSON. İstek `{"id", "yontem", "params"}`,
yanıt `{"id", "sonuc"|"hata"}`, olay `{"olay", "veri"}`. Yöntem adları Türkçe
(`is.liste`, `is.olustur`, `oturum.ac`, `oturum.gonder`, `oturum.durdur`, `onay.ver`,
`bellek.oneri.kabul`, `altajan.durdur`, `kota.oku`, …). Tam liste plan aşamasında.

**Neden ayrı servis süreci:** sohbet uzun yaşar (dakikalar-saatler), olaylar akar, onaylar
çift yönlüdür; mevcut "her istekte bir `isci` komutu" modeli buna yetmez. Servis tek süreçtir;
her model oturumu onun altında bir alt süreçtir.

**Model oturumuna ne verilir:**
1. **Sistem önsözü:** işin kuralları (proje `Kurallar.md` + genel kurallar; mevcut
   `kural_onsozu`), bellek özeti (Beyin `context` ile işe göre), iş türüne göre yönergeler
   (üretim işinde: çıktıları `ciktilar/`a yaz).
2. **Uygulamanın MCP sunucusu** (mevcut `isci_mcp.py` genişletilir), her modele bağlanır:
   `bellek_ara`, `bellek_oner` (yazma önerisi; doğrudan yazmaz), `alt_ajan_calistir`
   (başka modele iş ver), `cikti_kaydet`, mevcut `isci_*` araçları.
   - Claude: `--mcp-config <geçici dosya> --strict-mcp-config` değil, ek olarak (kullanıcının
     kendi MCP'leri de kalsın; plan aşamasında netleşir).
   - Codex: `app-server` thread başlatırken MCP yapılandırması (`-c mcp_servers…`) ile.
   - agy: ACP `session/new` içindeki `mcpServers` alanıyla.

## 8. Ekran tasarımı

### 8.1 Ana ekran

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│ ◧ İşçi Stüdyo   [ İş: Kanal videoları ▾ ]           Claude ●72%  Codex ●89%  Gemini ○?  ⚙ │
├──────────────┬─────────────────────────────────────────────┬────────────────────────┤
│ İŞLER        │  Sohbet: "Bölüm 12 kapağı"          ⟳ Özetle+Yeni │  ÖNİZLEME   [Görsel▾]│
│ ▸ Kanal vid. │                                               │ ┌──────────────────┐ │
│   (üretim)   │  Sen: 3 kapak seçeneği çıkar, referans: …     │ │                  │ │
│ ▸ avenoxbeyin│                                               │ │   kapak-2.png    │ │
│   (kod)      │  Claude ▸ planı yaptı (3 adım)          ▾     │ │                  │ │
│ + Yeni iş    │  ┌ Alt ajan · Codex · kapak üretimi ──── 1:42 ┐│ └──────────────────┘ │
│              │  │ ✓ kapak-1.png  ✓ kapak-2.png  ⟳ kapak-3   ││  ◀ 2 / 3 ▶           │
│ BU İŞTE      │  │ [Durdur] [Sonucu göster]                   ││ [Çıktılara Kaydet]   │
│ • Sohbetler  │  └────────────────────────────────────────────┘│ [Klasörde göster]    │
│ • Bellek (14)│  ┌ Onay gerekiyor ───────────────────────────┐│                      │
│ • Kurallar   │  │ Codex şunu çalıştırmak istiyor:            ││ Dosyalar             │
│ • Dosyalar   │  │  python kapak.py --adet 3                  ││  ciktilar/ (6)       │
│ • Görevler   │  │ [İzin ver] [Bu oturumda hep] [Reddet]      ││  referanslar/ (4)    │
│              │  └────────────────────────────────────────────┘│  notlar/ (2)         │
│ GENEL        │  💡 Belleğe ekleyeyim mi? "Kapaklarda yazı en  │                      │
│ • Beyin      │     fazla 4 kelime"  [Ekle] [Düzenle] [Hayır]  │                      │
│ • Skill'ler  │                                               │                      │
│ • Ajanlar    ├───────────────────────────────────────────────┤                      │
│ • Modeller   │ ┌───────────────────────────────────────────┐ │                      │
│              │ │ Mesaj yaz… (@dosya, /komut)                │ │                      │
│              │ └───────────────────────────────────────────┘ │                      │
│              │ Model [Claude ▾]  Mod [Plan|●Onaylı|Otonom]  ⏹│                      │
└──────────────┴─────────────────────────────────────────────┴────────────────────────┘
```

- **Üst bar:** uygulama adı, **iş seçici** (açılır liste + arama), üç modelin kota göstergesi
  (yüzde = kalan; ●yeşil/sarı/kırmızı, ○ = bilinmiyor; tıklayınca ayrıntı: 5 saatlik ve haftalık
  pencere, sıfırlanma saati), ayarlar.
- **Sol menü:** işler listesi (türü rozetle), "Bu işte" bölümleri, genel bölümler. Daraltılabilir.
- **Orta:** sohbet akışı. Mesaj kutusunun altında **model seçici**, **mod anahtarı** (Plan /
  Onaylı / Otonom), **Durdur** (⏹). Üstte sohbet başlığı ve **Özetle + Yeni sohbet**.
- **Sağ panel:** önizleme (daraltılabilir, genişliği sürüklenir). Sekmeler iş türüne göre değişir.

### 8.2 Sohbet akışındaki öğeler

| Öğe | Görünüm | Davranış |
|---|---|---|
| Kullanıcı mesajı | sağa yaslı balon | düzenle-yeniden gönder (Faz 2) |
| Model yanıtı | akan Markdown, kod blokları | kopyala; model rozeti (Claude/Codex/Gemini) |
| Araç adımı | tek satır: ikon + "Dosya okundu: src/x.py" | tıklayınca ayrıntı (girdi/çıktı); düzenlemelerde diff sağ panelde açılır |
| Onay kartı | sarı çerçeve | İzin ver / Bu oturumda hep / Reddet (+ isteğe bağlı neden) |
| Alt ajan kartı | gri çerçeve, açılır-kapanır | model, görev özeti, süre sayacı, canlı son adım; Durdur; bitince "Sonucu ana akışa al / Reddet" |
| Bellek önerisi | 💡 satır | Ekle / Düzenle / Hayır; Otonom modda "Bellek güncellendi · Geri al" |
| Kota uyarısı | turuncu kart | "Codex kotası doldu (sıfırlanma 14:30). Bu adımı Claude ile sürdüreyim mi?" Evet / Bekle / Başka model |
| Hata | kırmızı satır | ayrıntı + "Yeniden dene" |

### 8.3 Sağ panel sekmeleri

| İş türü | Sekmeler |
|---|---|
| Kod | **Değişiklikler** (diff, dosya başına; Kabul/Geri al), **Terminal** (komut çıktıları), **Dosyalar** (ağaç + metin görüntüleyici), **Git** (dal, değişen dosyalar), **Web** (Faz 3) |
| Üretim | **Önizleme** (görsel galeri, video oynatıcı, PDF, Markdown/metin), **Dosyalar** (`referanslar/`, `ciktilar/`, `notlar/`) |

Önizleme otomatik: model yeni bir dosya ürettiğinde (araç olayından ya da klasör izleyiciden)
sağ panel o dosyaya geçer. **Çıktılara Kaydet:** geçici/oturum klasöründeki dosyayı
`ciktilar/`a kopyalar (ad çakışırsa `-2` ekler) ve Beyin'e "çıktı" kaydı düşer (Faz 2).

### 8.4 Yeni iş sihirbazı

```
┌ Yeni iş ─────────────────────────────────────┐
│ Ad: [Kanal videoları                    ]     │
│ Tür:  (●) Üretim / çalışma alanı  ( ) Kod     │
│ Klasör: [~/Isci/Kanal videoları] [Seç…]       │  ← kodda: mevcut repo klasörü seçilir
│ Varsayılan model: [Claude ▾]                  │
│ Alt ajan olabilecekler: [✓Codex] [✓Gemini]    │
│ Kurallar (isteğe bağlı): [                 ]  │  ← iş Kurallar.md'sine yazılır
│ Beyin projesi: (●) Yeni proje  ( ) Var olan ▾ │
│                         [İptal]  [Oluştur]    │
└───────────────────────────────────────────────┘
```

### 8.5 Diğer ekranlar

- **Bellek (işin):** işe ait bellek notları listesi (Beyin proje notları), arama, düzenle/sil,
  son eklenenler; "geri al" geçmişi.
- **Kurallar:** işin `Kurallar.md`'si ve genel kurallar, düzenleyici (Beyin `note-edit` ile).
- **Beyin (genel):** mevcut `beyin.py web` ekranlarının uygulama içi karşılığı: Kokpit
  (doctor özeti), Görevler panosu, Arama, Gözden geçir, Receipt'ler.
- **Skill'ler:** kurulu skill'ler (kaynak, sürüm, hangi istemcilerde görünür), isteğe bağlı
  paketler (`extras/*`) — Kur / Güncelle / Kaldır (`skill-import`).
- **Ajanlar:** mevcut ekran (12 hazır ajan, model atama, Claude/Codex/Antigravity'ye aktarma).
- **Modeller:** kurulu mu, giriş yapılmış mı, sürüm, kota ayrıntısı, "Giriş yap" (CLI'nın kendi
  giriş akışını terminalde açar).
- **İlk açılış:** model kontrolü → Beyin kasası yoksa "Kasa oluştur" (uygulamadaki Beyin
  paketiyle `install_v3.py`) ya da "Var olan kasayı seç" → ilk işi oluştur.

## 9. Davranış kuralları

### 9.1 Modlar → her modelde karşılığı

| Mod | Claude | Codex (app-server) | agy (ACP) |
|---|---|---|---|
| Plan | `--permission-mode plan` | sandbox `read-only`, onay `on-request` | `--mode plan` |
| Onaylı | `--permission-mode manual` + `--permission-prompts host` → her istek onay kartı | sandbox `workspace-write`, her `requestApproval` onay kartı | `session/request_permission` → onay kartı |
| Otonom | `--permission-mode acceptEdits` + izin listesi (komutlar: işin izin listesi; liste dışı → onay kartı) | sandbox `workspace-write`, onay `never` (yalnız çalışma alanı) | `--mode accept-edits` (+ `auto` yalnız kullanıcı iş ayarında açarsa) |

Mod oturum içinde değiştirilebilir; değişiklik bir sonraki tura uygulanır (gerekirse sürücü
oturumu aynı oturum kimliğiyle yeniden başlatır). Hiçbir modda `--dangerously-*` yok.

### 9.2 Bellek

- **Bellek = işin Beyin projesi** (`🏰 300-Projects/<iş>/` altındaki notlar + `Kurallar.md`).
  Beyin yoksa: iş klasöründe `.isci/bellek/` (Markdown) — aynı arayüz, Beyin kurulunca taşınır
  (Faz 2).
- Okuma: oturum başında bellek özeti önsöze eklenir (boyut sınırlı); model `bellek_ara` ile
  daha fazlasını arar.
- Yazma: model yalnız `bellek_oner(tur, metin, neden)` çağırır. Tür: `karar | kural | bilgi`.
  - **Onaylı/Plan:** öneri kartı; kullanıcı Ekle/Düzenle/Hayır.
  - **Otonom:** doğrudan yazılır, "Bellek güncellendi · Geri al" bildirimi (geri al = Beyin
    üzerinden önceki sürüme dönüş).
  - Kural türü her zaman onaylıdır (otonomda bile).
  - Sır süzgeci (Beyin'in) yazmadan önce çalışır; sır içeren öneri reddedilir ve kullanıcıya
    gösterilmez (yalnız "gizli bilgi içerdiği için yazılmadı").
- **Özetle + yeni sohbet:** aktif model oturum özetini çıkarır (yapılanlar, açık kalanlar,
  kararlar) → kullanıcı görür/düzenler → yeni sohbet bu özetle başlar; özet Beyin'e oturum
  kartı olarak yazılır.

### 9.3 Alt ajan

- Model `alt_ajan_calistir(model, gorev, ajan?, salt_okur?)` çağırır (ya da kullanıcı mesajda
  "@codex …" yazar). Servis yeni bir alt oturum açar (aynı iş, aynı kurallar/bellek), ana akışa
  kart ekler.
- Alt oturumun modu ana oturumun modundan **daha serbest olamaz**. Alt ajanın onayları da aynı
  onay kartlarıyla kullanıcıya gelir (kartın içinde).
- Sonuç: **Onaylı/Plan** modda kullanıcı "Sonucu ana akışa al" demeden ana modele dönmez
  (reddedilirse ana modele "kullanıcı reddetti: <neden>" gider). **Otonom**da otomatik döner.
- Kod işinde yazan alt ajan ayrı git worktree'de çalışır (mevcut İşçi davranışı); sonuç diff
  olarak gelir, kabul edilince ana klasöre alınır (mevcut `al`).
- Derinlik sınırı: alt ajan alt ajan açamaz (mevcut İşçi kuralı; Faz 3'te 2'ye çıkarılabilir).
- Hazır ajanlar (12) alt ajan olarak seçilebilir: `alt_ajan_calistir(ajan="kod-inceleyici")`.

### 9.4 Kota ve hata

- Claude: akıştaki kota olayları; Codex: `account/rateLimits/read|updated`; agy: bilinmiyor.
  Mevcut İşçi kota defteri (`kullanim`) ortak kaynak.
- Kota dolu / giriş yok / ağ hatası sınıflandırması mevcut İşçi koduyla (`hata_turu`).
- Kota doldu ya da CLI çöktü → tur durur, kota kartı: **önerilen yedek** = işte izinli, kotası
  olan, kurulu ilk model. Kabul edilirse aynı istek + o ana kadarki özet yedek modele gider
  (oturum geçişi akışta işaretlenir). Kullanıcı sormadan geçiş yok (Otonom dahil; Faz 3'te
  iş ayarı olarak "otomatik geç" eklenebilir).

### 9.5 Kalıcılık

- Oturum günlüğü: `~/.isci-yonet/studyo/oturumlar/<kimlik>/olaylar.jsonl` (sır süzgecinden
  geçmiş), sohbet yeniden açılınca akış buradan çizilir; model tarafında oturum kimliğiyle
  devam edilir (claude `--resume`, codex `thread/resume`, agy `session/load`).
- İş kaydı: `~/.isci-yonet/studyo/isler.json` (ad, tür, klasör, Beyin projesi, varsayılan
  model, izinli modeller, izin listesi).

## 10. Yol haritası

### Faz 1 — MVP: "tek işte, üç modelle, Claude Code gibi sohbet"

1. Python oturum servisi + Rust köprüsü (başlat/yeniden başlat/kapat, olay akışı).
2. Sürücüler: **Claude** (stream-json, onay host), **Codex** (app-server), **agy** (ACP):
   mesaj gönder, akan yanıt, araç adımları, onay istekleri, durdur, devam (resume).
3. İş deposu + **Yeni iş sihirbazı** (iki tür, klasör düzeni, Beyin projesi bağlama
   `kapi bagla` ya da Beyin yoksa yerel bellek).
4. Bağlam kurucu: iş kuralları + bellek özeti önsöze (mevcut `kural_onsozu` genişler).
5. Sohbet ekranı: akış, araç satırları, onay kartları, model seçici, **üç mod**, Durdur.
6. Sağ panel: Kod → Değişiklikler (diff) + Terminal + Dosyalar; Üretim → görsel/PDF/metin
   önizleme + Dosyalar + **Çıktılara Kaydet**.
7. Üst bar kota göstergesi (Claude, Codex; Gemini "bilinmiyor").
8. Sohbet geçmişi (iş başına liste, yeniden açma).
9. İlk açılış akışı (model kontrolü, kasa seç/oluştur).
10. Testler: üç sahte protokol CLI'sı, servis birim testleri, UI duman testi (Playwright, mock).

**Faz 1 bitti sayılır:** Windows ve macOS'ta kurulan uygulamada, kullanıcı bir üretim işi ve
bir kod işi oluşturur; her birinde Claude, Codex ve Gemini ile sohbet eder; Onaylı modda onay
kartları çalışır; Plan modunda hiçbir dosya değişmez; kod işinde diff sağ panelde görünür;
üretim işinde üretilen görsel sağ panelde açılır ve Çıktılara Kaydet çalışır; iş kuralları üç
modele de gider (sahte CLI testleri + gerçek CLI'larla elle doğrulama).

### Faz 2 — "modeller birlikte çalışır, bellek akıllı"

1. Alt ajan: MCP aracı `alt_ajan_calistir`, "@model" kısayolu, alt ajan kartı (canlı adım,
   süre, Durdur), sonucu onaylı alma, hazır ajanlar.
2. Bellek önerileri (`bellek_oner`), öneri kartı, Otonomda "Geri al", Bellek ekranı.
3. **Özetle + Yeni sohbet**.
4. Kota dolu / hata → yedek model önerisi ve geçiş.
5. Beyin ekranları (Kokpit, Görevler, Arama, Gözden geçir) ve Kurallar düzenleyici.
6. Skill'ler ekranı (kurulu + isteğe bağlı paketler, kur/güncelle).
7. Modeller ekranı (giriş durumu, "Giriş yap").
8. Video önizleme.

### Faz 3 — "cila ve derinlik"

1. Kod işinde canlı web önizleme (geliştirme sunucusunu başlat, sağ panelde göster).
2. Sohbet geçmişinde arama; mesaj düzenle-yeniden gönder; oturum çatallama.
3. İş şablonları (ör. "YouTube videosu", "Python paketi") ve iş başına izin listesi düzenleyici.
4. Otomatik yedek modele geçiş (iş ayarı), alt ajan derinliği 2.
5. Bildirimler (uzun iş bitti), sistem tepsisi.
6. İmzalı paketler (Apple notarization, Windows imzası — sertifikalar kullanıcıdan) ve
   uygulama içi güncelleme (Tauri updater).

## 11. Kalan kararlar (builder'a)

- Arayüz kod yapısı: vanilla JS modüllerle mi, derleme adımsız küçük bir kütüphaneyle mi
  (ör. Preact + htm, dosya olarak gömülü). Ölçüt: CSP sıkı kalır, ağdan yükleme yok.
- Servis protokolünün tam yöntem listesi ve olay şemaları.
- Codex app-server sürüm uyumsuzluğunda geri düşüş: `codex exec --json` (onaysız, Plan/Otonom
  karşılıklarıyla) — kabul edilebilir yedek.
- Klasör izleyici (yeni dosya algılama): yoklama mı, platform API'si mi.
- Bellek özetinin boyut sınırı ve seçimi (Beyin `context` parametreleri).

## 12. Riskler

| Risk | Önlem |
|---|---|
| Codex app-server deneysel, sürümle değişir | Şema sürüm denetimi açılışta; uyumsuzsa `codex exec --json` yedeği ve uyarı |
| CLI'ların stream/ACP biçimleri değişir | Sürücü başına sahte CLI testleri; Modeller ekranında "doğrulanan sürüm" |
| Abonelik koşulları (özellikle Claude) | Yalnız resmi CLI'lar, kullanıcının kendi girişi, jetona dokunulmaz |
| Windows'ta süreç/kodlama sorunları (bugün görüldü) | UTF-8 G/Ç her alt süreçte, CREATE_NO_WINDOW, CI'da Windows testleri |
| Kapsam çok büyük | Fazlar ayrı birleştirilebilir; Faz 1 tek başına kullanılabilir |

## 13. İnceleme sonrası netleşenler

Bağımsız bir inceleyici belgeyi okudu; sorduklarının cevapları (★ = benim kararım, kullanıcı
değiştirebilir):

1. **Üretim işinde görsel/video neyle üretilir?** Uygulama kendi üreticisini getirmez; modeller
   kendi araçlarını ve kasadaki skill'leri kullanır. Görsel: mevcut `kapak-uretimi` skill'inin
   **Codex yolu** (ChatGPT üyelik kotası) ve **agy yolu** (Gemini kotası) — ikisi de API anahtarı
   istemez. Video: `video-motoru` skill'i (HyperFrames, yerelde HTML→video; Node.js 22+ ve FFmpeg
   ister). PDF/metin: modellerin dosya yazması. `kapak-uretimi`'nin ücretli API yolu yalnız
   kullanıcı anahtar tanımlarsa çalışır; uygulama onu varsayılan yapmaz. Faz 1 bitiş ölçütündeki
   "üretilen görsel" bu yollardan biriyle üretilir.
2. **Plan kapsamı:** kullanıcı üç fazın da planlanmasını ve yapılmasını istedi. ★ Her faz ayrı
   bir uygulama planı, `isci-yonet` dalında ayrı commit dizisi; her faz sonunda testler yeşil ve
   kullanıcıya gösterim. Faz 1 tek başına kullanılabilir olmalı.
3. **Kod işinde ana sohbet nerede düzenler?** ★ Claude Code gibi **gerçek klasörde**. Her model
   turu başında git anlık görüntüsü alınır (`git stash create` + izlenmeyen dosyaların listesi;
   çalışma ağacına dokunmaz). "Değişiklikler" sekmesi o görüntüye göre diff gösterir; dosya başına
   **Geri al** o dosyayı görüntüdeki hâline döndürür (izlenmeyen yeni dosyada: siler). Git yoksa:
   tur başı dosya kopyası (yalnız modelin dokunduğu dosyalar). Yazan **alt ajanlar** ise ayrı
   worktree'de (mevcut İşçi `al` kapısı).
4. **Claude bayrakları:** kurulu Claude Code 2.1.346'nın `--help` çıktısında doğrulandı:
   `--permission-mode` seçenekleri `acceptEdits, auto, bypassPermissions, manual, dontAsk, plan`;
   `--permission-prompts host` "SDK host ya da `--permission-prompt-tool`" tarafından cevaplanır
   ve stream-json G/Ç ile çalışır. ★ Ana yol: stdio "host" kontrol mesajları. Yedek (sürüm
   değişirse): `--permission-prompt-tool` ile uygulamanın MCP sunucusundaki bir onay aracı —
   sürücü ikisini de destekleyecek biçimde soyutlanır. Protokol ayrıntısı plan aşamasında gerçek
   CLI ile kayıt alınarak (fixture) sabitlenir.
5. **Bugünkü İşçi ne olur?** ★ `isci` CLI'sı, MCP sunucusu ve Beyin `extras/isci-yonet` paketi
   **aynen çalışmaya devam eder** (mevcut testler korunur). Stüdyo servisi `isci_yonet.py`'yi
   kütüphane olarak içe aktarır; yalnız gereken yerlerde küçük, geriye uyumlu fonksiyon
   ayrıştırmaları yapılır. Masaüstünde eski ekranlar sol menüde kalır: **İşler** (arka plan
   işleri), **Ajanlar**, **Ayarlar**/**Modeller**; eski **Pano** yerini sohbet ekranına bırakır.
6. **Otonom modun sınırları (Faz 1):** ★
   - Claude: `acceptEdits` + varsayılan izin listesi: salt-okur komutlar (`ls`, `cat`, `git
     status/diff/log`, `grep`, `rg`, `find`) + işin **test/derleme komutu** (sihirbazda tek
     alan) + işin **izinli komutları** (sihirbazda virgüllü tek alan; Faz 3'te düzenleyici). Liste
     dışı komut → onay kartı.
   - Codex: `workspace-write`, onay `on-request` değil `never`, **ağ kapalı** (Codex varsayılanı).
     Ağ gereken iş (ör. görsel üretimi Codex'in kendi aracıyla, ağ istemez) için iş ayarında
     "Codex ağ erişimi" kutusu (varsayılan kapalı).
   - agy: `--mode accept-edits` (komutlar yine onay ister); `auto` yalnız iş ayarında açılırsa.
   - Üretim işlerinde aynı kurallar; skill betikleri (ör. `kapak-uretimi`) izin listesine iş
     oluştururken önerilir.
7. **Bellek "Geri al":** ★ Beyin çekirdeğine dokunmadan: yazmadan önce `note-read` ile notun
   önceki içeriği ve revizyonu saklanır; Geri al = `note-edit` ile önceki içeriği geri yazar
   (Beyin'in kilit + SHA denetimiyle; arada başkası değiştirdiyse çakışma gösterilir). Yeni
   oluşturulan not için Geri al = notu Beyin'in arşiv/kaldırma komutu varsa onunla, yoksa içeriği
   boşaltmak yerine "geri alınamaz, elle sil" bildirimi (plan aşamasında netleşir).
