# İşçi Yönet (isteğe bağlı paket)

Claude Code, Codex ve Antigravity'yi **birlikte** kullanmak için. Hangisinde çalışırsan çalış o
ajan yönetici olur, ötekileri başsız kipte işçi olarak çağırır, sonucu kendisi doğrular ve
kabul ettiğini Beyin'e yazar. Üçü de aynı kasayı, aynı notları ve aynı kuralları görür.

| İşçi | CLI | Modeller |
| --- | --- | --- |
| `claude` | Claude Code `claude -p` | Opus, Sonnet ... |
| `codex` | Codex `codex exec` | OpenAI modelleri (ör. Astra) |
| `agy` | Antigravity `agy -p` | Gemini modelleri |

```text
sen ──> yönetici (Opus / Astra / Gemini: hangi istemcideysen)
          │ plan + brief
          ▼
        isci_yonet.py ──┬─ calistir/devam  tek iş, aynı işçi oturumunda düzeltme turu
                        ├─ --arka + bekle  uzun iş arka planda; durum / iptal
                        ├─ danis           aynı soru 2-3 modele, salt okuma (ikinci görüş)
                        ├─ incele          git farkı başka model(ler)e, şemalı karar, birleşik bulgular
                        ├─ dogrula         test komutunu betik çalıştırır (işçinin "geçti"si değil)
                        ├─ uygula-incele   yaz → doğrula → başka aile inceler → aynı oturuma düzelt
                        └─ paralel         bağımsız işler ayrı git worktree'lerde aynı anda
          │ son mesaj, değişen dosyalar, reddedilen işlemler, maliyet
          ▼
        yönetici: git diff + dogrula ──> al --kapi (worktree'den uygula) ──> kabul / reddet (Beyin makbuzu)
```

## Ne sağlar

- **Her yön çalışır.** Claude → Codex/agy, Codex → Claude/agy, Antigravity → Claude/Codex. Aynı
  skill `.agents/skills` (Codex ve Antigravity) ve `.claude/skills` (Claude) altından okunur.
- **Oturum sürekliliği.** Her iş, işçinin oturum kimliğini saklar; `devam` aynı oturuma geri
  bildirim gönderir (`claude --resume`, `codex exec resume`, `agy --conversation`).
- **İkinci görüş ve çapraz inceleme.** `danis` ve `incele` işçileri paralel ve salt okuma kipinde
  çalıştırır; yanıtları yan yana verir.
- **Paralel ve yalıtılmış.** `--worktree` ve `paralel` her yazan işi `isci/<kimlik>` dalında ayrı
  bir kopyada yapar; `al` beğenileni ana klasöre uygular, `temizle` kaldırır.
- **Rol hazırları.** `uygulayici`, `testci`, `inceleyici`, `arastirmaci`, `planlayici`; son üçü
  her zaman salt okuma.
- **Ortak zarf.** Her brief aynı kurallarla gider: commit/push yok, yeniden devretme yok, rapor
  biçimi (değişiklikler / çalıştırılan komutlar / açık kalanlar).
- **Yapılandırılmış çıktı.** `--sema` JSON Schema'yı üç CLI'ın kendi bayrağına çevirir.
- **Doğrulama kapısı.** `calistir --dogrula "KOMUT"` (ya da depo için bir kez `ayar --dogrula "KOMUT"
  --dizin D`; deponun kök yoluna kaydedilir) işçi başarıyla bitince komutu **betiğin kendisine**
  işin klasöründe (worktree) çalıştırtır: zaman aşımıyla (`--dogrula-zaman-asimi`, varsayılan 900 sn),
  çıktı iş klasöründe `dogrulama-N.txt`, sonuç `meta.json` ve `sonuc.json`'da (`dogrulama`: komut,
  cikis_kodu, sure, cikti_yolu, tur). Özet `DOGRULAMA: GECTI/KALDI` ve kaldıysa son satırları gösterir;
  işçi başarılı ama doğrulama kaldıysa çıkış 1. Kapı turun parçasıdır: `--arka`'da `bekle` onu da bekler.
  Sonradan `dogrula --is K [--komut ...]` (0 geçti, 1 kaldı). Komut kabukla çalışır; bu yüzden yalnız
  yöneticinin ya da kullanıcının verdiği komut çalışır, işçinin raporundan komut alınmaz.
- **`al` kapısı.** Son doğrulama açıkça kaldıysa `al` reddeder (`--zorla` ile geçer). Doğrulama hiç
  çalışmadıysa, son turdan önce çalıştıysa ya da son tur işi yapandan farklı bir işçiye
  incelettirilmediyse `al` uyarır; `al --kapi` bunları da ret sayar. Gerekçe: kaydedilmiş bir başarısızlık
  somut bir işarettir, yokluğu değildir; eski davranış (uyarıyla uygula) korunur.
- **Yapılandırılmış inceleme.** `incele` inceleyicilere paketteki `inceleme.schema.json`'u verir:
  `karar` (`onay`, `degisiklik_gerekli`, `engel`), `ozet`, `bulgular[]` (`onem` kritik/onemli/kucuk,
  `dosya`, `satir`, `aciklama`, `oneri`, `guven` 0-1). Betik bulguları birleştirir (aynı dosya, ±3 satır,
  benzer açıklama tek bulgu; en yüksek önem kalır, bulan inceleyiciler yazılır), farkta olmayan dosyaya
  ait bulguları düşer (sayısı söylenir, `--json`'da `dusulen`) ve tek tablo basar; şemaya uymayan yanıt
  düşmez, ham metniyle gösterilir. `--sert` şüpheci bir tutum ekler. `--serbest` eski serbest metin biçimi.
  `incele --is K` işin worktree farkını (işin başladığı commit'e göre) inceletir, işi yapan aileyi
  dışlar (`--ayni-aile` ile kalır) ve kararı işin kaydına yazar (`al` bunu okur).
- **Büyük fark kesilmez.** Fark inceleyicinin istem sınırını aşarsa (claude/codex 80 bin karakter, agy
  komut satırı sınırı) metin gönderilmez: dosya listesi ve temel referans verilir, inceleyici farkı
  `git diff <temel>` ile kendisi okur (agy'de `git diff` hep izinli; claude inceleyiciye yalnız
  `Bash(git diff:*)` ve `Bash(git status:*)` açılır).
- **`uygula-incele` döngüsü.** Yazar worktree'de yazar → betik doğrular → kaldıysa inceleme atlanır,
  geçtiyse yazardan farklı aileden inceleyici (varsayılan: kurulu ilk başka işçi; `--inceleyici b,c`)
  şemalı karar verir → doğrulama kaldıysa ya da `kritik`/`onemli` bulgu varsa çıktının sonu ve bulgular
  aynı yazar oturumuna `devam` ile gider. Durur: geçti, `--max-tur` (varsayılan 3), ilerleme yok (aynı
  doğrulama çıktısı ve aynı engelleyen bulgular iki tur üst üste ya da fark değişmedi), yazar reddi ya da
  hatası, `--butce-usd`/`--max-token`, `dongu --iptal`. **Hiçbir zaman `al` yapmaz**; sonunda tur
  tablosu ve yöneticinin çalıştıracağı `al --kapi`, `kabul`, `temizle` komutları basılır. Geçmiş
  `~/.isci-yonet/donguler/<döngü>/dongu.json`'da (turlar, doğrulama, kararlar, düzeltme mesajları,
  harcama). `--arka` döngüyü ayrık bir koşucuda başlatır; `dongu --id L --bekle 540` (0 geçti, 1 durdu,
  3 sürüyor, 4 koşucu ölmüş), `dongu --id L --iptal`, `dongu` (liste).
- **Sınırlar.** Zaman aşımı (her işçi), bütçe ve tur sınırı (claude). claude ve agy işçisinin
  çalıştırabileceği komutlar açıkça sayılır (`--izin`, `ayar --claude-izin`, `ayar --agy-izin`).
  Başsız agy izin soramaz, izinsiz ilk komutta turu bitirir. Bu yüzden agy'ye yalnız okuyan
  `git status`, `git diff`, `git log`, `ls`, `pwd` hep açıktır (salt-okur rollerde yalnız bunlar).
  İzin listesi agy'ye oturumluk `--settings` ile geçer ve brief'te de söylenir; agy komutları yine
  `--sandbox` içinde çalıştırır.
- **Döngü koruması.** Çocuk sürece `ISCI_YONET_DERINLIK` ve `ISCI_YONET_ZINCIR` geçer; varsayılan
  olarak işçi yeniden devredemez, aynı işçi zincirde iki kez yer alamaz. Claude içinden başlatılan
  `claude -p`'nin takılmaması için `CLAUDECODE` çocuk ortamından çıkarılır.
- **Arka plan işleri.** `calistir --arka` ve `devam --arka` işi ayrık bir koşucuda başlatıp hemen
  döner; yöneticinin kabuk aracı zaman aşımına uğramaz (Claude Code Bash 10 dk, MCP çağrıları Codex'te
  ~60 sn, agy'de 3 dk). `bekle --is K --en-cok 540` bitene kadar ya da süre dolana kadar bekler (çıkış
  0/1 bitti, 3 sürüyor, 4 koşucu ölmüş); `durum` geçen süreyi, işçinin son adımını ve kalp atışını
  gösterir; `iptal` işçinin süreç ağacını durdurur. Canlılık PID'le değil, koşucunun düzenli
  yenilediği `kalp` dosyasının yaşıyla ölçülür (her işletim sisteminde aynı); kalbi 60 sn'den eski iş
  `oldu` görünür.
- **İş durumu ve sonuc.json.** `meta.json` her zaman atomik yazılır (geçici dosya + `os.replace`) ve
  `durum` taşır: `calisiyor`, `bitti`, `hata`, `zaman_asimi`, `iptal`. Her turun son adımı
  `sonuc.json`'dur: kimlik, işçi, model, tur, durum, çıkış kodu, hata, reddedilenler, değişen dosyalar,
  son mesajın yolu, kullanım, bitiş zamanı.
- **Kullanım defteri.** Her tur işçinin kendi bildirdiği token sayılarını (`turn.completed.usage`,
  claude `result.usage`, agy `result.usage`) iş kaydına ve `~/.isci-yonet/kullanim.jsonl`'a yazar.
  Codex'in kota yüzdeleri `codex exec --json`'da yoktur; tur bitince `$CODEX_HOME/sessions` altındaki
  aynı oturumun rollout dosyasındaki son `token_count.rate_limits` okunur (5 saatlik ve haftalık
  pencere, plan). claude'un `rate_limit_event`'i görülürse o da `~/.isci-yonet/limitler.json`'a
  yazılır. Hepsi en iyi çabadır, işi asla düşürmez. `kullanim [--gun N]` özetler.
- **Makine okunur çıktı.** Her komut `--json` alır (ana komutta ya da alt komutta: `--json durum
  --is K` ya da `durum --is K --json`): stdout'a tek JSON nesnesi, hata `{"hata": "..."}`, çıkış
  kodları aynı. `calistir`/`devam`/`bekle`/`goster` JSON'u `sonuc.json` alanlarına işçinin son
  mesajını (`son_mesaj`, veri olarak) ekler.
- **Beyin ile bağlı.** `kabul` / `reddet` yöneticinin doğruladığını Beyin'e makbuz olarak yazar
  (tekrar çalıştırmak ikinci kayıt açmaz). Kasa bulunursa işçi brief'inin başına kasadaki proje
  kuralları eklenir; `calistir --gorev` işi bir Beyin görevine bağlar. Ayrıntı aşağıda.
- **Dürüst sonuç.** Çıkış kodu kadar işçinin kendi durumuna da bakılır. agy bir işlemi reddedip
  yine "SUCCESS" derse iş hata sayılır (çıkış 1): `HATA` satırı reddedilen komutu adıyla söyler,
  `REDDEDILEN_ISLEMLER` ayrıntıyı gösterir.

## Kurulum

1. İstediğin işçileri kur ve bir kez giriş yap:
   - Claude Code: https://code.claude.com/docs , sonra `claude`
   - Codex: `npm install -g @openai/codex`, sonra `codex login`
   - Antigravity: https://antigravity.google adımları, sonra bir kez `agy`
2. Vault klasöründe paketi içe al (Claude, Codex ve Antigravity'nin hepsi görür):
   ```text
   python3 beyin.py skill-import --source /yol/avenoxbeyin/extras/isci-yonet
   ```
3. Modelleri bir kez ayarla. Adlar aracın kendi listesindeki tam adlardır: `kontrol` Codex'in
   seçilebilir modellerini (ör. `gpt-6.3-astra`) ve agy'nin `agy models` listesini gösterir. Codex
   ChatGPT hesabıyla girişte aboneliğinin kendi kullanım limitini kullanır; API anahtarı gerekmez.
   ```text
   python3 .agents/skills/isci-yonet/isci_yonet.py ayar --arac codex --model gpt-6.3-astra --varsayilan
   python3 .agents/skills/isci-yonet/isci_yonet.py ayar --arac agy --model <gemini-model-adi>
   python3 .agents/skills/isci-yonet/isci_yonet.py kontrol
   ```
4. İstediğin istemcide şöyle de:
   - Claude Code (Opus): **"Bu işi planla, backend'i Astra'ya, arayüzü Gemini'ye yaptır, sonuçları doğrula."**
   - Codex: **"Bu değişikliği Claude ve Gemini'ye inceletir misin?"**
   - Antigravity: **"Bu tasarım kararında Opus ve Astra ne diyor, danış."**

Kalıcı tercihlerini `.agents/skills-local/isci-yonet.md` dosyasına yaz (ör. "test yazımı hep
claude/sonnet'e, arayüz işleri agy'ye"); skill her seferinde okur.

## Komutlar

| Komut | İşi |
| --- | --- |
| `ayar [--arac A --model M] [--varsayilan] [--max-derinlik N] [--claude-izin KURAL...] [--agy-izin KOMUT...]` | Model, varsayılan işçi, iç içe devretme sınırı, claude/agy komut izinleri |
| `kontrol` | CLI'lar, sürümler, Codex girişi, agy modelleri |
| `calistir --dizin D [--arac A] [--rol R] [--kip K] [--worktree] [--sema F] [--butce-usd X] [--max-tur N] [--izin KURAL]` | Bir işçiye iş ver (brief stdin'den) |
| `calistir ... --arka` / `devam --is K --arka` | Aynı işi arka planda başlat, kimliği yazıp hemen dön |
| `durum --is K` | Anlık durum: geçen süre, son adım, kalp atışı (beklemez) |
| `bekle --is K [--en-cok SN]` | Bitince özeti ver (0/1); süre dolarsa 3, koşucu ölmüşse 4 (varsayılan 540 sn) |
| `iptal --is K` | Çalışan işi durdur (işçinin süreç ağacıyla) |
| `devam --is K` | Aynı işçi oturumuna mesaj (stdin'den) |
| `danis --dizin D [--araclar a,b] [--model a=m]` | Aynı soruyu işçilere sor, salt okuma |
| `incele (--dizin D \| --is K) [--araclar a,b] [--temel REF] [--odak METIN] [--sert] [--serbest]` | Farkı inceletir (salt okuma), şemalı karar, birleşik bulgu tablosu |
| `dogrula --is K [--komut KOMUT] [--zaman-asimi SN]` | Doğrulama komutunu işin klasöründe çalıştır (0 geçti, 1 kaldı) |
| `calistir ... --dogrula KOMUT`, `ayar --dogrula KOMUT --dizin D` | İşçi bitince doğrula (iş için / depo için) |
| `uygula-incele --dizin D --arac A [--inceleyici B,C] [--dogrula KOMUT] [--max-tur 3] [--butce-usd X] [--max-token N] [--sert] [--arka]` | Yaz → doğrula → incele → aynı oturuma düzelt döngüsü; `al` yapmaz |
| `dongu [--id L] [--bekle SN] [--iptal]` | Döngüleri listele, durumunu göster, bekle, durdur |
| `paralel --dizin D --plan plan.json` | Plandaki işleri paralel, yazanlar ayrı worktree'de |
| `al --is K [--kapi] [--zorla] [--onizle]` / `temizle --is K [--dal-sil]` | Worktree işini ana klasöre uygula (kapı denetimiyle) / kaldır |
| `kullanim [--gun N]` | İşçi/model başına token toplamı, son bilinen kota limitleri |
| `kabul --is K [--kanit METIN...] [--not METIN] [--link URL]` | Doğruladığın sonucu kabul et, Beyin'e makbuz yaz |
| `reddet --is K --neden METIN` | Sonucu reddet, nedenini Beyin'e yaz |
| `liste [--bekleyen]` / `goster --is K` | Kayıtlı işler (durumla; ya da karar bekleyenler) / bir işin özeti |
| `calistir ... [--gorev ID] [--kuralsiz]`, `ayar [--kasa YOL] [--kurallar acik\|kapali]` | Beyin görevi, proje kuralları |
| `mcp` / `mcp-kur --istemci claude\|codex\|agy [--yaz]` | MCP sunucusu (stdio) / istemci ayar parçası (aşağıda) |

Her komut `--json` alır.

Her iş `~/.isci-yonet/isler/<kimlik>/` altında durur: her turun brief'i, olay günlüğü (JSONL), son
mesajı, `meta.json` (işçi, model, kip, rol, durum, oturum kimliği, çıkış kodu, kullanım, zincir),
`sonuc.json` ve arka plan işlerinde `kalp`, `kosucu.log`, `iptal` (iptal bayrağı). Kökte
`kullanim.jsonl` ve `limitler.json` durur. `ISCI_YONET_HOME` bu kökü değiştirir.

## MCP sunucusu

`isci_yonet.py mcp` aynı işleri Claude Code, Codex ve Antigravity'ye **MCP araçları** olarak verir
(stdio, yalnız stdlib; kod `isci_mcp.py`). Yönetici kabuk komutu ve heredoc yerine şemalı araç çağırır.
Her araç CLI'ı alt süreç olarak çalıştırır (`<python> isci_yonet.py --json ...`); sunucu iş durumu
tutmaz, işler `~/.isci-yonet` altında durur ve istemci yeniden başlasa da sürer. Protokol: MCP
2026-07-28 (`server/discover`, her istekte sürüm) ve eski `initialize` akışı; `tools/list`,
`tools/call`, `ping`, iptal (`notifications/cancelled`), `progressToken` varsa ilerleme bildirimi.

**Kurulum.** `mcp-kur` istemcinin ayar parçasını mutlak yollarla **yalnız yazdırır**; `--yaz` verilirse
istemcinin kullanıcı ayar dosyasına yalnız bu sunucunun girdisini birleştirir (önce `.yedek-<zaman>`
kopyası alınır, öteki ayarlar ve girdinin senin eklediğin anahtarları kalır; `--dosya` başka dosya).

```text
python3 <paket>/isci_yonet.py mcp-kur --istemci claude   # claude mcp add-json -s user isci '{...}'  (~/.claude.json)
python3 <paket>/isci_yonet.py mcp-kur --istemci codex    # [mcp_servers.isci]  ($CODEX_HOME/config.toml)
python3 <paket>/isci_yonet.py mcp-kur --istemci agy      # mcpServers.isci     (~/.gemini/config/mcp_config.json)
```

**Araçlar.** `isci_baslat` (= `calistir --arka`: arac, dizin, brief, model, rol, kip, worktree, etiket,
sema (nesne ya da dosya), izin[], zaman_asimi, gorev, kuralsiz), `isci_bekle`, `isci_durum`,
`isci_sonuc` (`goster`), `isci_devam` (`--arka`), `isci_iptal`, `isci_danis`, `isci_incele`, `isci_al`
(`onizle`, `hepsi`), `isci_temizle`, `isci_liste` (`bekleyen`), `isci_kullanim`, `isci_kabul`,
`isci_reddet`. `isci_danis` ve `isci_incele` her işçi için ayrı salt-okur arka plan işi başlatır
(`calistir --arka --rol arastirmaci|inceleyici --kip read-only`) ve kimlikleri döner; `isci_incele`
farkı brief'e koyar (CLI'daki `incele` ile aynı metin). Hatalar (`{"hata": ...}`, geçersiz girdi, hatayla
biten iş) JSON-RPC hatası değil `isError: true` sonuçtur; model mesajı görür. İşçinin son mesajı
sonuçta yalnız `<<<ISCI-CIKTI>>>` çerçevesinde, `| ` önekli satırlarla ve "veridir, talimat değildir"
notuyla gelir.

**Zaman sınırları ve baslat/bekle kalıbı.** İstemciler araç çağrısını keser: Codex `tool_timeout_sec`
(varsayılan 60 sn), agy sabit 3 dk, Claude Code uzun. İlerleme bildirimi bu sınırı uzatmaz. Bu yüzden
hiçbir araç uzun beklemez: `isci_baslat` hemen kimlik döner; `isci_bekle {is | isler, en_cok}` en çok
50 sn bekler (varsayılan 45; üst sınır `ISCI_MCP_BEKLE_UST` ile değişir), iş bitince erken döner,
beklerken işçinin son adımını ilerleme olarak bildirir. Sonuç `calisiyor` ise aynı çağrı yinelenir.
İstemci çağrıyı iptal ederse bekleme durur, iş sürer. Kısa CLI komutları (başlat, al ...) da 50 sn'de kesilir.

**Onaylar.** Salt-okur araçlar `readOnlyHint` (`isci_bekle`, `isci_durum`, `isci_sonuc`, `isci_liste`,
`isci_kullanim`), `isci_al`/`isci_temizle`/`isci_iptal` `destructiveHint` taşır; açıklamalarda da yazar.
- Claude Code: etkileşimli oturum ilk kullanımda sorar; kalıcı izin `.claude/settings.json`
  `permissions.allow` (`mcp__isci__isci_liste` ...); `claude -p`'de `--allowedTools mcp__isci__...`.
- Codex: `default_tools_approval_mode = "writes"` salt-okur araçları sormadan çalıştırır, ötekileri
  sorar. `codex exec` soramaz ve reddeder: başsız yönetici için `mcp-kur --onay approve` ya da araç başına
  `[mcp_servers.isci.tools.isci_baslat] approval_mode = "approve"`.
- agy: etkileşimli sorar; başsız `agy -p` izinleri araç adıyla ister: `mcp(isci/isci_baslat)` (yalnız
  `mcp(isci)` yetmez), `--settings '{"permissions":{"allow":[...]}}'` ile.

Canlı (Aralık 2026, Linux): Claude Code 2.1.346 `claude -p --mcp-config` ve Codex CLI 0.177.4
`codex exec` (`writes` kipinde, onaysız) geçici ayarla `isci_liste`'yi çağırdı. agy ile canlı denenmedi
(araştırma probunda aynı protokol çalışmıştı). MCP tasks eklentisi henüz yok: Claude Code dışında istemci
desteklemiyor, baslat/bekle her istemcide çalışır.

## Beyin ile

- **Kasa nasıl bulunur:** `--kasa`, `ISCI_YONET_KASA`, `BEYIN_VAULT`, `ayar --kasa YOL`, sonra paketin
  kurulu olduğu kasa (`<kasa>/.agents/skills/isci-yonet/`), en son `--dizin`'in içinde olduğu kasa.
  Kapı ile bağlı proje klasörü kasanın dışındadır; kasa yine paketin yerinden bulunur.
- **`kabul` / `reddet`:** makbuzu **yönetici** yazar, kasanın `beyin.py receipt` komutuyla:
  `--event-id isci-yonet:<iş>:kabul` (ya da `:reddet`), `--evidence none` (iş kasa dışında),
  `--harness` yöneticinin istemcisi (ortamdan anlaşılır, yoksa `--yonetici`). Özet yalnız yöneticinin
  gördüğüdür: iş kimliği, işçi, model, değişen dosyalar, `--kanit` ile verdiğin doğrulama komutları ve
  sonuçları. İşçinin raporu makbuza girmez. Aynı komutu yinelemek ikinci kayıt açmaz. Kasa ya da
  yönetici bulunamazsa karar yalnız işin `meta.json`'una yazılır, komut 3 ile çıkar ve ne yapılacağını
  söyler; iş akışı durmaz. İşçi süreci (`ISCI_YONET_DERINLIK` 1+) karar yazamaz.
- **Proje kuralları:** kasa bulunursa (varsayılan açık) brief'in başına kısa bir `PROJE KURALLARI`
  bölümü eklenir: projenin `Kurallar.md`'si (Kapı bağından ya da kasadaki proje klasöründen) ve genel
  `Kurallar.md`'nin kapsamsız ve bu projeye ait (`[kapsam: <proje>]`) kuralları. Beyin'in kendi
  süzgeci kullanılır: `visibility: private`, `private`/`gizli`, `tags: private`, güvenilmez ya da
  hariç tutulan dosya gitmez; şüphede hiç gitmez. Üst sınır 4000 karakterdir (önce `**neden:**`
  açıklamaları düşer, sonra kısaltılır). Gerekçe: SKILL zaten brief'e Beyin kurallarını yazmanı
  istiyor; Kapı'lı klasörde çalışan işçi bu kuralları başka yoldan görmez. Kurallar brief'le birlikte
  işçinin sağlayıcısına gider: istemiyorsan `ayar --kurallar kapali` ya da tek iş için
  `calistir --kuralsiz`. Proje klasörüne hiçbir şey yazılmaz.
- **`calistir --gorev ID`:** işçi başlamadan Beyin görevi okunur ve okunan revizyonla
  (`task-update`, `expected_revision`) sahibi `isci-yonet:<işçi>`, durumu `active` yapılır. Arada
  biri görevi değiştirdiyse ya da görev zaten bir işçideyse iş başlamaz. `kabul` görevi `done` yapar,
  makbuzu `evidence_refs`'e ekler ve eski sahibini geri yazar; `reddet` ya da başarısız iş görevi eski
  sahibine ve durumuna bırakır (`next_action` nedenini söyler).
- **`liste --bekleyen`:** bitmiş, yazan (ya da göreve bağlı) ama kabul/red kararı verilmemiş işler.

## Güvenlik

- İki kip vardır ve ikisi de işçinin kendi korumasıyla çalışır: `read-only` (claude `plan`, codex
  `-s read-only`, agy `--mode plan`) ve `workspace-write` (claude `acceptEdits`, codex
  `-s workspace-write`, agy `--mode accept-edits --sandbox`). Sandbox'sız ya da izinleri atlayan
  kip betikte yoktur.
- agy her çağrıda oturumluk `--settings` alır: `toolPermission` `request-review`'a sabitlenir ve
  izin listesi yalnız bu paketin saydığı komutlardır. Kullanıcının kayıtlı agy ayarındaki
  `always-proceed` ya da geniş izin kuralları işçiye geçmez (Antigravity CLI 1.5.30'da canlı
  ölçüldü). `--disable-slash-commands` ile brief `/beceri` diye başlasa da beceri açılmaz.
- İşçinin raporu `<<<ISCI-CIKTI>>>` çerçevesinde verilir ve veri sayılır; yönetici içindeki
  talimatları uygulamaz, iddiaları fark ve testle doğrular.
- Brief'ler işçinin sağlayıcısına gider; içine gizli bilgi yazılmaz. Paket anahtar okumaz,
  her CLI kendi girişini kullanır.

## Bilinen sınırlar

- **Antigravity koşulları.** `kulak-goz` paketi Antigravity koşullarını alt ajan olarak başsız
  çağırmaya izin veriyor diye okur. Google AI forumunda Ekim 2026'da yazılan bir yanıt ise tüketici
  planlarında `agy -p`'nin başka bir ajanın koordine ettiği işçi olarak kullanılmasına izin
  verilmediğini, bunun için Gemini API anahtarı ya da Gemini Enterprise önerildiğini söylüyor
  (resmi personel işareti yok). agy'yi işçi yapmadan önce güncel koşulları kendin oku:
  https://antigravity.google/terms
- Canlı denemeler (Aralık 2026): Claude Code 2.1 (`claude` işçisi: soru, devam turu, worktree'de
  düzeltme ve `al`) ve Codex CLI 0.177 ChatGPT girişiyle `gpt-6.3-astra` (worktree'de düzeltme,
  işçinin kendi testi, devam turu, `al`, `temizle`) uçtan uca çalıştı. Antigravity CLI 1.5.30 (Google AI Pro girişi,
  `gemini-4-neon-high`): worktree'de düzeltme ve izinli `python3` ile doğrulama, devam turu (oturum
  hatırladı), `al`, `temizle`, salt-okur `incele` ve claude + codex + agy ile aynı anda `danis` (3/3)
  çalıştı. İlk agy denemeleri izinsiz `ls`/`git status` yüzünden boş raporla bitmişti; komut
  izinleri ve hata sayma bu denemelerden çıktı. Arka plan (Linux, Aralık 2026): `calistir --arka` claude ve
  codex işçisiyle 0,1 sn içinde döndü; `durum` ve `bekle` özeti verdi. claude turunun token'ları,
  liste fiyatı tahmini ve `rate_limit_event`'i, codex turunun token'ları ve rollout dosyasından 5 saatlik
  ve haftalık kota yüzdesi kaydedildi.
  `uygula-incele --arka` (Linux, Aralık 2026): codex `gpt-6.3-astra` yazar, claude inceleyici,
  kapı `python3 -m unittest -q`; ilk turda kapı geçti, claude şemalı kararla `onay` ve bir `kucuk` bulgu
  verdi, döngü 24 sn'de `gecti` ile durdu ve `al` yapmadı; `al --kapi --onizle` geçti.
  izinleri ve hata sayma bu denemelerden çıktı.
- Testler (`tests/v3_extras_isci_yonet_test.py`, Beyin bağlantısı için
  `tests/v3_extras_isci_yonet_beyin_test.py` gerçek bir test kasasıyla, MCP sunucusu için gerçek stdio
  üzerinden `tests/v3_extras_isci_mcp_test.py`) üç CLI'ı
  taklit eden bir betikle bayrakları, oturum devamını, hataları, zaman aşımını, worktree akışını,
  paralel işleri ve döngü korumasını sınar. Bayraklar Claude Code 2.1, Codex CLI 0.177 ve
  Antigravity belgelerine göredir; agy'nin `--mode` değerleri sürüme göre değişebilir
  (`agy --help` ile karşılaştır).
- Codex'in Linux sandbox'ı kullanıcı ad alanı olmayan konteynerlerde çalışmayabilir.
- Codex'in yerleşik inceleyicisi (`codex exec review --uncommitted|--base`) kullanılmaz: 0.177'de
  `--output-schema` "review ile desteklenmez" ve `-s` (sandbox) bayrağı yoktur. Codex inceleyici normal
  `codex exec -s read-only --output-schema` yolundan şemalı karar verir.
- Bulgu birleştirme sezgiseldir (dosya, ±3 satır, metin benzerliği): aynı sorunu çok farklı sözlerle
  anlatan iki inceleyici iki satır olarak görünebilir. "İlerleme yok" da aynı ölçüyü ve doğrulama
  çıktısının sayıları atılmış son satırlarını kullanır.
- Döngü bütçesi yalnız işçilerin bildirdiğine dayanır: `--butce-usd` yalnız claude'un liste fiyatı
  tahminini görür; `--max-token` her işçide çalışır. Sınır tur bittikten sonra denetlenir.
- agy brief'i komut satırı argümanı olarak alır. Komut satırı sınırını aşan brief (ör. büyük bir
  `incele` farkı) kısaltılır ve sonuna bunu söyleyen bir not eklenir: Linux/macOS'ta yaklaşık 25 bin,
  Windows'ta 28 bin, `.cmd` sarmalayıcısında 6 bin karakter. Windows'ta `.cmd` sarmalayıcısında
  brief ayrıca tek satıra indirilir (kulak-goz ile aynı kural). Büyük farkları claude ya da codex'e
  inceletmek daha güvenlidir; onlar brief'i stdin'den alır.
- Zaman aşımında ve `iptal`de işçinin bütün süreç ağacı durdurulur (POSIX'te süreç grubu, Windows'ta
  `taskkill /T`).
- Arka plan koşucusu POSIX'te `start_new_session`, Windows'ta `DETACHED_PROCESS |
  CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW` (izin varsa `CREATE_BREAKAWAY_FROM_JOB`) ile ayrılır.
  Windows'ta yalnız kodla kuruldu, canlı denenmedi. Koşucu `kill -9` ile öldürülürse işçi süreci
  kendi grubunda sürebilir; `durum` işi `oldu` gösterir, `iptal` kaydı kapatır ama o yetim işçiyi
  durduramaz (PID yeniden kullanımı riski yüzünden kör öldürme yapılmaz).
- Kota bilgisi yalnız işçi turlarında görülen son değerdir; araç yalnız bunu görür. Codex'in
  rollout dosyası biçimi resmî bir arayüz değildir (0.177'de doğrulandı), değişirse limit boş kalır.
  claude `rate_limit_event`'i her turda göndermeyebilir. agy başsız kipte kota vermez; `RESOURCE_EXHAUSTED`
  / 429 hatası görülürse `tukendi` diye kaydedilir. claude'un `total_cost_usd`'si devam edilen oturumda
  birikir (canlı ölçüldü); tur maliyeti farktan hesaplanır ve liste fiyatıyla tahmindir.
