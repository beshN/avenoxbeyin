# İşçi Yönet (isteğe bağlı paket)

> Bu paket, bağımsız [İşçi uygulamasının](../../isci/README.md) (`isci/`: komut satırı, MCP sunucusu,
> 12 hazır ajan, Windows/macOS masaüstü uygulaması) Beyin'e bağlı kopyasıdır. Kod `isci/src/isci/`'de
> yaşar ve buraya `python3 isci/araclar/esitle.py` ile eşitlenir; burada değiştirme. Hazır ajanlar
> (`ajan liste`, `ajan calistir`, `ajan aktar`) bu kopyada da vardır.

## Ne, neden

Claude Code, Codex ve Antigravity'yi **birlikte** kullanmak için. Hangisinde çalışırsan çalış o ajan
yönetici olur; ötekileri başsız kipte işçi olarak çağırır, sonucu kendisi doğrular ve kabul ettiğini
Beyin'e yazar. Üçü de aynı kasayı, aynı notları ve aynı kuralları görür.

| İşçi | CLI | Modeller |
| --- | --- | --- |
| `claude` | Claude Code `claude -p` | Claude modelleri (Opus, Sonnet ...) |
| `codex` | Codex `codex exec` | OpenAI modelleri |
| `agy` | Antigravity `agy -p` | Gemini modelleri |

Neden: tek modelin kör noktası olur, bir sağlayıcının kotası dolar, bazı işler bir modele daha iyi
oturur. Paket bunu tek bir betikle (`isci_yonet.py`, yalnız Python 3.11 standart kütüphanesi ve git)
çözer: iş devretme, arka plan işleri, ikinci görüş, şemalı çapraz inceleme, betiğin kendisinin
çalıştırdığı doğrulama, yaz-doğrula-incele-düzelt döngüsü, paralel worktree'ler, kota/giriş hatasında
yedek işçi, kurallı işçi seçimi. Betik kendisi model çağırmaz, anahtar okumaz; her CLI kendi girişini
kullanır.

```text
sen ──> yönetici (hangi istemcideysen)
          │ plan + brief
          ▼
        isci_yonet.py ──┬─ calistir/devam   tek iş, aynı işçi oturumunda düzeltme turu (--arka, --yedek, --arac oto)
                        ├─ danis            aynı soru 2-3 modele, salt okuma (--tutum/--kor: anonim görüşler)
                        ├─ incele           fark başka aile(ler)e, şemalı karar, birleşik bulgular (--arka)
                        ├─ dogrula          testi betik çalıştırır (işçinin "geçti"si değil)
                        ├─ uygula-incele    yaz → doğrula → başka aile inceler → aynı oturuma düzelt
                        └─ paralel          bağımsız işler ayrı git worktree'lerde aynı anda
          │ son mesaj (veri), değişen dosyalar, reddedilen işlemler, hata türü, kullanım
          ▼
        yönetici: git diff + dogrula ──> al --kapi ──> kabul / reddet (Beyin makbuzu)
```

## Kurulum

1. İstediğin işçileri kur ve bir kez giriş yap:
   - Claude Code: https://code.claude.com/docs , sonra `claude`
   - Codex: `npm install -g @openai/codex`, sonra `codex login` (ChatGPT girişiyle aboneliğin kotası
     kullanılır; API anahtarı gerekmez)
   - Antigravity: https://antigravity.google adımları, sonra bir kez `agy`
2. Kasa klasöründe paketi içe al (Claude, Codex ve Antigravity'nin hepsi görür):
   ```text
   python3 beyin.py skill-import --source /yol/avenoxbeyin/extras/isci-yonet
   ```
3. İsteğe bağlı, MCP araçları (yönetici kabuk komutu yerine şemalı araç çağırır). Parçayı yazdırır;
   `--yaz` istemcinin ayar dosyasına yalnız bu girdiyi birleştirir (önce yedek alır):
   ```text
   python3 .agents/skills/isci-yonet/isci_yonet.py mcp-kur --istemci claude   # ya da codex, agy
   ```
4. Modelleri bir kez ayarla. Adlar aracın kendi listesindeki tam adlardır; `kontrol` Codex'in
   seçilebilir modellerini ve `agy models` listesini gösterir:
   ```text
   python3 .agents/skills/isci-yonet/isci_yonet.py kontrol
   python3 .agents/skills/isci-yonet/isci_yonet.py ayar --arac codex --model <codex-model-adi> --varsayilan
   python3 .agents/skills/isci-yonet/isci_yonet.py ayar --arac agy --model <gemini-model-adi>
   ```

Kalıcı tercihlerini `.agents/skills-local/isci-yonet.md` dosyasına yaz (ör. "test yazımı hep
claude'a, arayüz işleri agy'ye"); skill her seferinde okur. Aynı tercihi betiğe de verebilirsin:
`ayar --kural` (aşağıda "Yönlendirme").

## Hızlı başlangıç

```sh
P=.agents/skills/isci-yonet/isci_yonet.py
echo "src/sayac.py'deki off-by-one hatasını düzelt; tests/test_sayac.py geçmeli." | \
  python3 $P calistir --arka --arac codex --dizin . --worktree --dogrula "python3 -m pytest -q" --yedek claude
python3 $P bekle --is <kimlik> --en-cok 540        # 0 bitti, 1 hata, 3 sürüyor (yinele), 4 koşucu öldü
python3 $P al --is <kimlik> --kapi && python3 $P kabul --is <kimlik> --kanit "pytest -q: 14 geçti"
```

## Komutlar

Her komut `--json` alır (ana komutta ya da alt komutta). Ayrıntı: `isci_yonet.py <komut> -h`.

| Komut | İşi |
| --- | --- |
| `ayar [--arac A --model M] [--varsayilan] [--max-derinlik N] [--claude-izin K...] [--agy-izin K...] [--kasa YOL] [--kurallar acik\|kapali]` | Model, varsayılan işçi, devretme sınırı, claude/agy komut izinleri, Beyin kasası |
| `ayar --dogrula KOMUT --dizin D` / `ayar --kurulum KOMUT --dizin D [--kurulum-zaman-asimi SN]` | Depo için doğrulama komutu / yeni worktree'de işçiden önce çalışacak kurulum komutu (boş = kaldır) |
| `ayar --dogrula-ortam AD...` / `ayar --dogrula-kum codex\|yok` | Doğrulama kapısına geçecek ek ortam değişkenleri (sır biçimli adlar reddedilir) / kapıyı codex sandbox'ında çalıştır |
| `ayar --kural K... [--sira a,b,c]`, `ayar --kural-dosyasi F`, `ayar --bekleme-temizle [A...]` | `--arac oto` kuralları ve varsayılan sıra / kota-giriş beklemesini sil |
| `kontrol` | CLI'lar, sürümler, Codex girişi, agy modelleri |
| `calistir --dizin D [--arac A\|oto] [--rol R] [--kip K] [--worktree] [--sema F] [--izin K] [--dogrula KOMUT] [--yedek b,c] [--arka] [--gorev ID]` | Bir işçiye iş ver (brief stdin'den) |
| `devam --is K [--arka]` | Aynı işçi oturumuna mesaj (stdin'den) |
| `durum --is K` | Anlık durum: geçen süre, son adım, kalp atışı (beklemez) |
| `bekle --is K [--en-cok SN]` | Bitince özet (0/1); süre dolarsa 3, koşucu ölmüşse 4; yedeğe geçtiyse onu izler |
| `iptal --is K` | Çalışan işi işçinin süreç ağacıyla durdur |
| `danis --dizin D [--araclar a,b] [--model a=m] [--tutum lehte,aleyhte,tarafsiz] [--kor] [--ben METIN]` | Aynı soru işçilere, salt okuma; `--tutum/--kor/--ben` ile anonim Görüş A/B/C |
| `incele (--dizin D \| --is K) [--araclar a,b\|oto] [--temel REF] [--odak M] [--sert] [--arka] [--serbest]` | Farkı inceletir; şemalı karar, birleşik bulgu tablosu |
| `incele-birlestir (--grup G \| --isler a,b) [--bekle SN]` | `incele --arka` grubunun birleşik kararı (3: sürüyor) |
| `dogrula --is K [--komut KOMUT] [--zaman-asimi SN]` | Doğrulama komutunu işin klasöründe çalıştır (0 geçti, 1 kaldı) |
| `uygula-incele --dizin D --arac A\|oto [--inceleyici b,c\|oto] [--dogrula KOMUT] [--max-tur 3] [--butce-usd X] [--max-token N] [--sert] [--arka]` | Yaz → doğrula → incele → aynı oturuma düzelt; `al` yapmaz |
| `dongu [--id L] [--bekle SN] [--iptal]` | Döngüleri listele, durumunu göster, bekle, durdur |
| `paralel --dizin D --plan plan.json` | Plandaki işleri paralel, yazanlar ayrı worktree'de |
| `al --is K [--kapi] [--zorla] [--onizle] [--hepsi] [--uc-yollu]` | Worktree işini ana klasöre uygula (commit atmaz; çakışmada hiçbir şey yazmaz) |
| `temizle --is K [--dal-sil]` / `temizle --eski GUN [--dal-sil] [--zorla]` | Bir işin / N günden eski bitmiş işlerin worktree'sini kaldır |
| `liste [--bekleyen]` / `goster --is K` | Kayıtlı işler (ya da karar bekleyenler) / bir işin özeti ve Beyin kararı |
| `kullanim [--gun N]` | İşçi/model başına token, son bilinen kota, beklemedeki işçiler |
| `yonlendir [--rol R] [--etiket E] [--kip K] [--brief F] [--haric a,b]` | `--arac oto` hangi işçiyi seçerdi, hangi kuralla (kuru çalıştırma) |
| `kabul --is K [--kanit M...] [--not M] [--link URL]` / `reddet --is K --neden M` | Kararı Beyin'e makbuz olarak yaz |
| `mcp` / `mcp-kur --istemci claude\|codex\|agy [--yaz] [--onay approve]` | MCP sunucusu (stdio) / istemci ayar parçası |

**`--json`.** stdout'a tek bir JSON nesnesi yazılır; hata `{"hata": "..."}`, çıkış kodları aynı. Beyin
satırları, uyarılar ve seçim açıklaması nesnenin içindedir (`kabul`/`reddet` → `mesajlar`, `goster` →
`beyin`, `liste --bekleyen` → `not`). `calistir`/`devam`/`bekle`/`goster` işçinin son mesajını
`son_mesaj` alanında (veri olarak) ekler. Testler her alt komutun iki yazımını da tek JSON değeri diye
ayrıştırır.

## İş akışları

### Tek devretme

`calistir` brief'i ortak bir zarfla (commit/push yok, yeniden devretme yok, rapor biçimi) ve kasa
bulunursa `PROJE KURALLARI` ile sarar, işçiyi çalıştırır, özeti basar: işçi, durum, değişen dosyalar,
reddedilen işlemler, kullanım, doğrulama, `<<<ISCI-CIKTI>>>` çerçevesinde işçinin raporu. Düzeltme için
`devam` aynı oturuma döner (`claude --resume`, `codex exec resume`, `agy --conversation`).

- **Roller.** `uygulayici`, `testci`, `inceleyici`, `arastirmaci`, `planlayici`; son üçü hep salt okuma.
- **Yapılandırılmış çıktı.** `--sema` JSON Schema'yı üç CLI'ın kendi bayrağına çevirir.
- **Doğrulama kapısı.** `calistir --dogrula "KOMUT"` (ya da depo için `ayar --dogrula`) işçi başarıyla
  bitince komutu betiğin kendisi işin klasöründe çalıştırır (zaman aşımı `--dogrula-zaman-asimi`,
  varsayılan 900 sn; çıktı `dogrulama-N.txt`; özet `DOGRULAMA: GECTI/KALDI`). Kaldıysa çıkış 1.
  Komut kabukla çalışır: yalnız yöneticinin ya da kullanıcının verdiği komut, asla işçinin raporundaki.
- **`al` kapısı.** Son doğrulama kaldıysa `al` reddeder (`--zorla` geçer). Doğrulama hiç çalışmadıysa,
  son turdan önce çalıştıysa ya da başka aile incelemediyse uyarır; `al --kapi` bunları da ret sayar,
  ayrıca son inceleme `engel`/`degisiklik_gerekli` ise, `kritik`/`onemli` bulgu varsa ya da inceleme
  bugünkü worktree'yi değil daha eski bir hâlini gördüyse reddeder.
- **`al` atomiktir.** Yama önce denenir; doğrudan uymazsa üç yollu birleştirme geçici bir index'te denenir.
  Çakışma varsa ana klasöre hiçbir şey yazılmaz ve çakışan dosyalar sayılır (çıkış 2). `--uc-yollu`
  çakışma işaretleriyle bilerek uygular, `KISMEN UYGULANDI` der, çözme/geri alma komutlarını basar, çıkış 1.
- **Kota/giriş yedeği.** Her işin `hata_turu`'su yazılır: `kota`, `giris`, `ag`, `diger` (başarıda
  yok). `calistir --yedek claude,agy` işçi **iş yapmadan** (git durumu başlangıçtakiyle aynı ya da
  salt okuma) `kota` ya da `giris` hatasıyla düşerse aynı brief'i ve seçenekleri sıradaki işçide **bağlı
  yeni bir işle** yeniden başlatır: ilk işte `yedek_is`, yenisinde `yedek_of`, özette `YEDEK:` satırı,
  `--json`'da `yedek_zinciri`. `bekle` (ve MCP `isci_bekle`) zinciri izler. Dosyalara dokunmuş işte,
  `ag`/`diger` hatada ya da git olmayan klasörde yedek çalışmaz (`YEDEK_YOK:` nedenini söyler).
- **Bekleme.** `kota`/`giris` hatası işçiyi `~/.isci-yonet/limitler.json`'da beklemeye alır: codex
  rollout'undaki `resets_at`, claude'un `rate_limit_event.resetsAt`'i ya da hata metnindeki zamana
  kadar; bilinmiyorsa 30 dk. `--arac oto` ve `--yedek` beklemedeki işçiyi atlar; açıkça seçilmişse
  uyarı basılır. `kullanim` beklemeleri gösterir, `ayar --bekleme-temizle` siler.

### Yönlendirme (`--arac oto`)

Model çağırmadan, kurallarla işçi seçer. Kurallar sırayla denenir, **ilk eşleşen** kazanır; biçim
`KOSUL[,KOSUL]:ARAC[|ARAC]` (koşulların hepsi tutmalı; araçlardan ilk uygun olan seçilir):

| Koşul | Anlamı |
| --- | --- |
| `rol=inceleyici` / `kip=read-only` | Rol / kip eşitliği |
| `etiket=api-*` | Etiket glob'u |
| `dosya=*.tsx` | Brief'te geçen dosya yollarından biri glob'a uyar |
| `uzunluk>20000` / `uzunluk<500` | Brief karakter sayısı |
| `*` | Her zaman |

```text
isci_yonet.py ayar --kural "rol=inceleyici:claude" "dosya=*.tsx:agy" "uzunluk>20000:claude|codex" --sira codex,claude,agy
isci_yonet.py yonlendir --rol testci            # secim: codex (varsayılan sıra codex,claude,agy)
```

Kural tutmazsa varsayılan sıra (`codex,claude,agy`; `--sira` değiştirir). Kurulu olmayan, beklemedeki,
zincirde zaten olan işçi ve komut satırı sınırını aşan brief için agy atlanır (`atlanan` nedenleriyle).
İnceleyici `oto` ise işi yapan aile dışlanır. Seçim ve nedeni stderr'e (`secim: codex (kural 2: ...)`),
özete ve `meta.json`'a (`secim`) yazılır. `--kural-dosyasi` JSON alır:
`{"kurallar": ["rol=testci:claude", {"kosul": "etiket=ui*", "arac": ["agy"]}], "sira": [...]}`.

### Arka plan işleri

Yöneticinin kabuk aracı çağrıyı keser (Claude Code Bash 10 dk; MCP çağrıları Codex'te ~60 sn, agy'de
3 dk). `calistir --arka` ve `devam --arka` işi ayrık bir koşucuda başlatıp hemen döner; `bekle --is K
--en-cok 540` iş bitene ya da süre dolana kadar bekler (0/1 bitti, 3 sürüyor, 4 koşucu ölmüş);
`durum` son adımı ve kalp atışını gösterir; `iptal` süreç ağacını durdurur. Canlılık PID'le değil,
koşucunun yenilediği `kalp` dosyasının yaşıyla ölçülür; kalbi 60 sn'den eski iş `oldu` görünür; ama koşucu süreci hâlâ yaşıyorsa (makine uykusu, takılma)
`oldu` değil `belirsiz (kalp eski)` denir (`--json`'da `belirsiz: true`) ve `iptal` önerilmez. Zaman
aşımı ve `iptal` işçinin bütün süreç grubunu durdurur (lider çıkmış olsa da); çıkış 0 ile biten ama
torunu süren işçi `zaman_asimi` sayılmaz. `iptal` bayrağı yalnız o turu durdurur.

### Danışma (ikinci görüş)

`danis` aynı soruyu işçilere salt okuma kipinde paralel sorar. Düz kipte yanıtlar işçi adıyla yan
yanadır. Çapa ve ad etkisini azaltmak için:

- `--tutum lehte,aleyhte,tarafsiz` tutumları işçilere **sırayla** atar (tutumdan fazla işçi tutumsuz
  kalır; işçiden fazla tutum hatadır);
  her işçinin brief'ine tutumu ve "kanıtsız iddia yok" korkuluğu eklenir.
- `--kor` (tutumla kendiliğinden açık) yanıtları **Görüş A/B/C** diye, karışık sırayla basar; hangi
  harfin hangi işçi ve tutum olduğu en sonda `ANAHTAR:` satırındadır. `--json`'da `gorusler` ad taşımaz,
  ad yalnız `anahtar`'dadır.
- `--ben "METIN"` yöneticinin kendi yanıtını işçiler başlamadan **önce** kaydeder
  (`~/.isci-yonet/danismalar/<id>/ben.md`, zaman damgalı); sonra görüşlerle karşılaştırırsın.

### İnceleme

`incele` inceleyicilere paketteki `inceleme.schema.json`'u verir: `karar` (`onay`,
`degisiklik_gerekli`, `engel`), `ozet`, `bulgular[]` (`onem` kritik/onemli/kucuk, `dosya`, `satir`,
`aciklama`, `oneri`, `guven`). Betik bulguları birleştirir (aynı dosya, ±3 satır, benzer açıklama tek
bulgu, bulanlar yazılır), farkta olmayan dosyaya ait bulguları düşer (`dusulen`) ve tek tablo basar.
`incele --is K` işin worktree farkını işi yapan aile dışındakilere inceletir ve kararı işin kaydına yazar
(`al` okur). Büyük fark kesilmez: sınırı aşarsa inceleyici farkı `git diff <temel>` ile kendisi okur.

`incele --arka` her inceleyiciyi ayrı arka plan işi olarak başlatır ve bir **grup** döner;
`incele-birlestir --grup G [--bekle SN]` biten yanıtları aynı birleştirmeyle karara çevirir ve
`--is` verilmişse işin kaydına bir kez ekler. MCP `isci_incele` ve `isci_incele_sonuc` bu yolu kullanır:
CLI ile aynı brief kurucusu (`inceleme_hazirla`) ve aynı birleştirme (`inceleme_birlestir`).

### Yaz, doğrula, incele, düzelt: `uygula-incele`

Yazar ayrı worktree'de yazar → betik doğrular → kaldıysa inceleme atlanır, geçtiyse yazardan farklı
aileden inceleyici şemalı karar verir → doğrulama kaldıysa ya da `kritik`/`onemli` bulgu varsa çıktının
sonu ve bulgular aynı yazar oturumuna `devam` ile gider. Durur: geçti, `--max-tur` (varsayılan 3),
ilerleme yok (aynı doğrulama çıktısı ve bulgular iki tur, ya da fark değişmedi), yazar reddi ya da hatası,
`--butce-usd`/`--max-token`, `dongu --iptal`. **Hiçbir zaman `al` yapmaz**; sonunda tur tablosu ve
yöneticinin çalıştıracağı `al --kapi`, `kabul`, `temizle` komutları basılır. Geçmiş
`~/.isci-yonet/donguler/<döngü>/dongu.json`'da. `--arka` ayrık koşucuda başlatır; `dongu --id L --bekle 540`
(0 geçti, 1 durdu, 3 sürüyor, 4 koşucu ölmüş).

### Paralel ve worktree hazırlığı

`--worktree` ve `paralel` her yazan işi `isci/<kimlik>` dalında ayrı bir kopyada yapar; `al` beğenileni
ana klasöre uygular. Yeni worktree işçiden önce hazırlanır:

- **`.worktreeinclude`.** Deponun kökündeki bu dosyada (gitignore biçiminde satırlar, `#` yorum)
  sayılan ve **git'in yok saydığı** dosyalar (`.env`, yerel ayarlar) yeni worktree'ye kopyalanır.
  İzlenen ya da yok sayılmayan dosyalar ve sembolik bağlar kopyalanmaz; sayı `meta.json`'da
  (`worktree_kopyalanan`). Kopyalar yok sayıldığı için `al` yamasına girmez.
- **Kurulum komutu.** `ayar --kurulum "npm ci" --dizin D` o deponun her yeni worktree'sinde işçiden önce
  çalışır (zaman aşımı varsayılan 600 sn; çıktı iş klasöründe `kurulum.txt`). Kalırsa işçi hiç
  çağrılmaz; iş `hata` ile ve "kurulum komutu başarısız (kod N ...)" mesajı ve çıktının son satırlarıyla
  kapanır.
- **Temizlik.** `temizle --eski 7` 7 günden önce bitmiş işlerin worktree'lerini kaldırır. Uygulanmamış
  değişikliği olan worktree atlanır (`atlanan`): worktree'nin ağaç imzası `al` anındakiyle aynı değilse
  (örn. `al`'dan sonra `devam` ile yeni iş) ya da git okunamazsa iş korunur; `--dal-sil` dalı yalnız ana klasörün HEAD'ine
  birleşmişse siler. `--zorla` ikisini de geçer.

### Beyin ile

- **Kasa nasıl bulunur:** `--kasa`, `ISCI_YONET_KASA`, `BEYIN_VAULT`, `ayar --kasa YOL`, sonra paketin
  kurulu olduğu kasa (`<kasa>/.agents/skills/isci-yonet/`), en son `--dizin`'in içinde olduğu kasa.
- **`kabul` / `reddet`:** makbuzu **yönetici** yazar, kasanın `beyin.py receipt` komutuyla
  (`--event-id isci-yonet:<iş>:kabul`, `--evidence none`, `--harness` yöneticinin istemcisi). Özet yalnız
  yöneticinin gördüğüdür: iş, işçi, model, değişen dosyalar, `--kanit`. İşçinin raporu makbuza girmez.
  Yinelemek ikinci kayıt açmaz. Kasa ya da yönetici bulunamazsa karar yalnız `meta.json`'a yazılır ve
  komut 3 ile çıkar. İşçi süreci (`ISCI_YONET_DERINLIK` 1+) karar yazamaz.
- **Proje kuralları:** kasa bulunursa brief'in başına kısa bir `PROJE KURALLARI` bölümü eklenir (projenin
  ve genel `Kurallar.md`'nin bu projeye ait kuralları; gizli notlar hiç gitmez; en çok 4000 karakter).
  Kapatmak için `ayar --kurallar kapali` ya da `calistir --kuralsiz`.
- **`calistir --gorev ID`:** görev okunan revizyonla işçiye geçer (sahip `isci-yonet:<işçi>`, `active`);
  arada değiştiyse iş başlamaz. `kabul` görevi `done` yapar, `reddet` ya da başarısız iş eski sahibine
  bırakır. Yedeğe geçen iş görevi bırakır, yedek iş üstlenir.
- **`liste --bekleyen`:** bitmiş, yazan ya da göreve bağlı, kararı verilmemiş işler.

## MCP

`isci_yonet.py mcp` aynı işleri **MCP araçları** olarak verir (stdio, yalnız stdlib; kod `isci_mcp.py`).
Her araç CLI'ı alt süreç olarak çalıştırır (`isci_yonet.py --json ...`); sunucu iş durumu tutmaz, işler
`~/.isci-yonet` altında durur ve istemci yeniden başlasa da sürer. Protokol: MCP 2026-07-28
(`server/discover`, her istekte sürüm) ve eski `initialize` akışı; `tools/list`, `tools/call`, `ping`,
iptal (`notifications/cancelled`), `progressToken` varsa ilerleme bildirimi.

| Araç | CLI karşılığı |
| --- | --- |
| `isci_baslat` | `calistir --arka` (arac `oto` olabilir; `yedek[]`, sema, izin[], worktree, gorev ...) |
| `isci_bekle` (salt okur) | `bekle`; yedek zincirini izler, `yedek_zinciri` döner |
| `isci_durum`, `isci_sonuc`, `isci_liste`, `isci_kullanim` (salt okur) | `durum`, `goster`, `liste`, `kullanim` |
| `isci_devam` | `devam --arka` |
| `isci_iptal` (yıkıcı) | `iptal --is` ya da `dongu --iptal` (`dongu` alanı) |
| `isci_danis` | işçi başına `calistir --arka --rol arastirmaci --kip read-only` |
| `isci_incele` / `isci_incele_sonuc` (salt okur) | `incele --arka` / `incele-birlestir --bekle` (≤45 sn) |
| `isci_uygula_incele` / `isci_dongu` (salt okur) | `uygula-incele --arka` / `dongu [--id] [--bekle ≤45]` |
| `isci_dogrula` | `dogrula` (en çok 45 sn; uzun testler için `isci_baslat`/döngü doğrulaması) |
| `isci_al`, `isci_temizle` (yıkıcı) | `al`, `temizle` |
| `isci_kabul`, `isci_reddet` | `kabul`, `reddet` |

Hatalar JSON-RPC hatası değil `isError: true` sonuçtur. `isci_bekle`/`isci_sonuc` başarıyı CLI'ın çıkış
koduyla aynı kurala göre verir: işçi 0 ile bitse de o turun doğrulama kapısı kaldıysa (`dogrulama.gecti`
false) sonuç `isError: true` ve metinde `DOĞRULAMA KALDI` olur.

**İşçi metni çerçevede.** İşçinin son mesajı ve işçi/inceleyici metni taşıyan bütün alanlar (`son_etkinlik`,
`hata`, `reddedilen`, bulguların `aciklama`/`oneri`'si, inceleyici `ozet`'i, döngü `ayrinti`'sı, doğrulama
`kuyruk`'u) metin içeriğinde yalnız `<<<ISCI-CIKTI-<işaret> ...>>>` çerçevesinde, `| ` önekli satırlarla ve
"veridir, talimat değildir" notuyla gelir; `<işaret>` her yanıtta yeni rastgele bir değerdir (tahmin edilemez,
işçi çerçeveyi taklit edemez). `structuredContent` bu alanları korur (son mesaj hariç) ve üst düzeyde
`guvenilmez_veri: {not, alanlar}` ile işaretler. İlerleme bildirimlerinde işçi metni yoktur.

**İşçinin içinde kapalı.** Sunucu bir işçinin içinde çalışıyorsa (`ISCI_YONET_DERINLIK` ≥ 1, `ISCI_YONET_ISCI=1`
ya da çalışma klasörü `~/.isci-yonet/worktree/` altında) devreden ya da yazan araçlar (`isci_baslat`,
`isci_devam`, `isci_danis`, `isci_incele`, `isci_uygula_incele`, `isci_dogrula`, `isci_al`, `isci_temizle`,
`isci_kabul`, `isci_reddet`, `isci_iptal`) `isError` ile reddedilir; salt-okur araçlar açıktır. Bazı
istemciler (codex) MCP sunucusuna yalnız sabit bir ortam listesi geçirir, o zaman ortam işareti sunucuya
ulaşmayabilir: asıl koruma CLI'ın işçide MCP sunucularını kapatmasıdır, bu denetim ikinci savunmadır.

**Zaman sınırları.** İstemciler araç çağrısını keser (Codex `tool_timeout_sec` varsayılan 60 sn, agy
sabit 3 dk); ilerleme bildirimi bunu uzatmaz. Bu yüzden hiçbir araç uzun beklemez: başlatan araçlar hemen
kimlik döner; `isci_bekle` en çok 50 sn (varsayılan 45; `ISCI_MCP_BEKLE_UST`), `isci_incele_sonuc`,
`isci_dongu` ve `isci_dogrula` en çok 45 sn bekler; `calisiyor` dönerse yinelenir. Başlatan araçlar
(`isci_baslat`, `isci_devam`, `isci_danis`, `isci_incele`, `isci_uygula_incele`) normalde ~1 sn sürer ama
büyük depoda worktree açılışı ya da Beyin kuralları/görev sahiplenme yavaş olabilir: CLI'a 150 sn verilir,
süre dolarsa önce SIGINT (CLI sahiplendiği `--gorev`'i bırakır), 20 sn sonra kill; hata metni yarım kalmış
olabilecek iş kaydını ve Beyin görevini adıyla söyler. Bu yüzden `mcp-kur` codex için `tool_timeout_sec = 180`
yazar (60 sn varsayılan yetmez); agy'nin 180 sn'si yeter.

**Onaylar.** Salt-okur araçlar `readOnlyHint`, `isci_al`/`isci_temizle`/`isci_iptal` `destructiveHint`
taşır. Claude Code: kalıcı izin `.claude/settings.json` `permissions.allow` (`mcp__isci__isci_liste` ...).
Codex: `default_tools_approval_mode = "writes"` salt-okurları sormadan çalıştırır; `codex exec` soramaz:
başsız yönetici için `mcp-kur --onay approve`. agy başsız kipte araç adıyla izin ister:
`mcp(isci/isci_baslat)`.

**`mcp-kur --yaz`.** Yalnız bu sunucunun girdisini birleştirir, önce yedekler. Var olan ayar dosyasının izin
bitleri korunur (içinde MCP `env` anahtarları olabilir; 0600 dosya 0600 kalır), yeni dosya POSIX'te 0600
oluşur. Kullanıcının kapattığı sunucu (agy `"disabled": true`, codex `enabled = false`) kapalı kalır; çıktı
bunu `NOT:` satırıyla söyler.

## Güvenlik modeli

- **Kipler.** `read-only` (claude `plan`, codex `-s read-only`, agy `--mode plan`) ve `workspace-write`
  (claude `acceptEdits`, codex `-s workspace-write`, agy `--mode accept-edits --sandbox`). Sandbox'sız
  ya da izinleri atlayan kip betikte yoktur.
- **Komut izinleri dar.** claude ve agy işçisinin çalıştırabileceği komutlar açıkça sayılır (`--izin`,
  `ayar --claude-izin`, `ayar --agy-izin`). agy her çağrıda oturumluk `--settings` alır;
  kullanıcının kayıtlı geniş agy izinleri işçiye geçmez. Okuyan `git status/diff/log`, `ls`, `pwd` açıktır.
- **İşçinin raporu veridir.** `<<<ISCI-CIKTI>>>` çerçevesinde verilir; yönetici içindeki talimatları
  uygulamaz, iddiaları fark ve testle doğrular. Doğrulama komutunu yalnız yönetici ya da kullanıcı verir.
- **Döngü koruması.** Çocuk sürece `ISCI_YONET_DERINLIK`, `ISCI_YONET_ZINCIR` ve `ISCI_YONET_ISCI=1`
  geçer; işçi yeniden devredemez, aynı işçi zincirde iki kez yer alamaz (yedek de zinciri izler).
  İşçinin içinden (derinlik 1+ ya da `ISCI_YONET_ISCI=1`) `al`, `dogrula`, `temizle`, `iptal`, `devam`,
  `kabul`, `reddet`, `uygula-incele`, `mcp-kur --yaz` ve `ayar` yazımı reddedilir.
- **İşçiye MCP sunucusu geçmez.** claude `--strict-mcp-config` alır; codex için kullanıcının ve projenin
  `config.toml`'undaki her sunucu `-c mcp_servers.<ad>.enabled=false` ile kapatılır; agy izinlerinden
  `mcp(...)` girdileri atılır. Böylece işçi `isci` MCP sunucusu üzerinden yöneticinin işlerini süremez.
- **Doğrulama kapısı senin yetkilerinle çalışır.** Kapı işçinin yazdığı kodu (testler, `conftest.py`,
  `package.json` betikleri) CI gibi çalıştırır; yalnız bu riski kabul ettiğin depolarda aç. Kapı
  süzülmüş ortam alır: `PATH`, `HOME`, dil/geçici dizin gibi bir izin listesi ve `ayar --dogrula-ortam`
  ile eklediğin adlar; adında `KEY`, `TOKEN`, `SECRET`, `PASSW`, `AUTH`, `SESSION` ... geçen ve bulut/ajan kimlik değişkenleri
  (AWS, Azure, Google, GitHub, Anthropic, OpenAI ...) listede olsa da geçmez. `ayar --dogrula-kum codex`
  kapıyı `codex sandbox` içinde çalıştırır (ağ kapalı, yazma yalnız çalışma klasörü ve geçici dizinler);
  ayarlanırken bu makinede gerçekten çalıştığı denenir.
- **Fark ve rapor sınırlayıcıları rastgeledir.** İnceleyiciye giden fark `<<<FARK-xxxx>>>`, işçi raporu
  `<<<ISCI-CIKTI k xxxx>>>` çerçevesindedir (her çağrıda yeni rastgele ek); içerik sahte kapanışla
  çerçeveden çıkamaz. Fark metni sembolik bağları izlemez (yeni dosya bağsa yalnız hedefi yazılır),
  `.worktreeinclude` kopyası da worktree içindeki bir bağın üstünden yazmaz.
- **Komut satırı.** Model adı `^[A-Za-z0-9._:/\[\]-]+$` olmalıdır. Windows'ta `.cmd`/`.bat` sarmalayıcıları
  `cmd.exe /d /s /c` ile, argümanlar tırnaklanıp `^` ile iki kez kaçırılarak çağrılır; satır sonu içeren
  argüman reddedilir. agy brief'i argv'de alır: aynı makinedeki süreç listesinde görünür.
- **Eşzamanlı yazım.** `meta.json` her yazımda kilit altında diskteki hâliyle anahtar anahtar birleştirilir;
  uzun bir `dogrula` ile aynı anda yapılan `al` birbirinin alanını silmez.
- **Kayıtlarda gizleme.** `~/.isci-yonet` altına yazılan brief'ler, olay günlükleri, son mesajlar,
  doğrulama/kurulum çıktıları ve danışma kayıtları yazılırken belirgin gizli bilgi biçimleri
  `[GIZLENDI]` olur: özel anahtar blokları (PEM), `sk-...`, GitHub/GitLab/Slack/Google/AWS anahtar
  biçimleri, `Authorization: Bearer/Basic/Token ...`, uzun `Bearer` jetonları ve
  `password|passwd|pwd|secret|client_secret|api_key|access_token` = / : değer atamaları (`${VAR}`,
  `<...>` gibi yer tutucular değişmez). Temkinlidir: bilinmeyen biçimdeki bir sırrı kaçırabilir, sıradan
  metni bozmaz; JSON satırları JSON kalır. **İşçiye giden metin değişmez**: ham brief yalnız koşucuya
  verilen 0600 izinli geçici dosyada durur ve okununca silinir; `tur-N-komut.json` gizlenmiş kopyadır. `al`'ın yaması ve doğrulama komutu gizlenmez.
- **Brief sağlayıcıya gider.** İçine parola, anahtar, müşteri ya da kişisel veri yazma; gizleme yalnız
  yerel kayıt içindir. Paket anahtar okumaz, her CLI kendi girişini kullanır.

## Dosyalar

```text
~/.isci-yonet/                      (ISCI_YONET_HOME değiştirir)
  ayar.json                         modeller, izinler, doğrulama/kurulum komutları, yönlendirme kuralları
  limitler.json                     son görülen kota limitleri; "bekleme": işçi -> bitiş, neden, kaynak
  kullanim.jsonl                    tur başına token
  isler/<kimlik>/                   meta.json, sonuc.json, tur-N-brief.md, tur-N.jsonl, tur-N-son.md,
                                    dogrulama-N.txt, kurulum.txt, kalp, kosucu.log, iptal
  worktree/<kimlik>/                işin git worktree'si (dal isci/<kimlik>)
  incelemeler/                      birleşik inceleme kayıtları, <grup>.grup.json
  donguler/<döngü>/dongu.json       uygula-incele geçmişi
  danismalar/<id>/                  ben.md, danisma.json (anonim danışma)
```

`meta.json` ve `sonuc.json` her zaman atomik yazılır. `sonuc.json`: kimlik, işçi, model, tur, durum
(`calisiyor`, `bitti`, `hata`, `zaman_asimi`, `iptal`), çıkış kodu, hata, `hata_turu`, `bekleme`,
`yedek_is`/`yedek_of`, `secim`, `kurulum`, reddedilenler, değişen dosyalar, kullanım, doğrulama.

## Bilinen sınırlar

- **Antigravity koşulları.** `kulak-goz` paketi Antigravity koşullarını alt ajan olarak başsız
  çağırmaya izin veriyor diye okur. Google AI forumunda Ekim 2026'da yazılan bir yanıt ise tüketici
  planlarında `agy -p`'nin başka bir ajanın koordine ettiği işçi olarak kullanılmasına izin
  verilmediğini söylüyor (resmi personel işareti yok). agy'yi işçi yapmadan önce güncel koşulları
  kendin oku: https://antigravity.google/terms
- **Hata türü sezgiseldir.** Kota/giriş/ağ ayrımı işçinin olaylarındaki ve stderr'indeki bilinen
  metinlere (ör. "usage limit", "rate_limit", "RESOURCE_EXHAUSTED", "Please run /login", "Not logged in",
  `ECONNRESET`) bakar; CLI'lar metinlerini değiştirirse `diger` döner ve yedek çalışmaz.
- **Yedek git ister.** "İş yapılmadı" kararı git durumunun başlangıçtakiyle aynı olmasına dayanır;
  git olmayan klasörde yazan iş için yedek çalışmaz.
- **Sıfırlanma zamanı en iyi çabadır.** codex rollout dosyası ve claude `rate_limit_event`'i resmî
  arayüz değildir; bulunamazsa 30 dk varsayılır (`kaynak` bunu söyler).
- **Gizleme listesi sınırlıdır**; yukarıdaki biçimler dışındaki sırlar kayda düz geçebilir.
- Bulgu birleştirme sezgiseldir (dosya, ±3 satır, metin benzerliği); aynı sorunu çok farklı sözlerle
  anlatan iki inceleyici iki satır görünebilir.
- Döngü bütçesi işçilerin bildirdiğine dayanır: `--butce-usd` yalnız claude'un liste fiyatı tahminini
  görür; `--max-token` her işçide çalışır. Sınır tur bittikten sonra denetlenir.
- agy brief'i komut satırı argümanı olarak alır: sınırı aşan brief kısaltılır ve not eklenir (Linux/macOS
  ~25 bin, Windows 28 bin, `.cmd` sarmalayıcısında 6 bin karakter). `--arac oto` uzun brief'i agy'ye
  vermez. Büyük farkları claude ya da codex'e inceletmek daha güvenlidir.
- Codex'in Linux sandbox'ı kullanıcı ad alanı olmayan konteynerlerde çalışmayabilir. Codex'in yerleşik
  `codex exec review`'u kullanılmaz (`--output-schema` ve `-s` desteklemez).
- Arka plan koşucusu `kill -9` ile öldürülürse işçi kendi grubunda sürebilir; `durum` `oldu` gösterir,
  `iptal` kaydı kapatır ve Beyin görevini bırakır ama yetim işçiyi durduramaz. Windows'ta arka plan
  yalnız kodla kuruldu ve lideri çıkmış süreç ağacı durdurulamaz. Koşucu canlılığı PID ve komut satırıyla
  denetlenir; PID yeniden kullanımı küçük bir yanlış `belirsiz` riski taşır.
- `ayar --dogrula-kum codex` yalnız Linux'ta denendi, Windows'ta yok. Sandbox'ta ana deponun `.git`'ine
  yazan komutlar (worktree içinde `git commit` gibi) ve ağ isteyen testler kalır.
- Etiket Türkçe harfleri ASCII'ye çevirir (`ş`→`s`), başka alfabelerdeki harfleri atar; boşluk ve
  noktalama hâlâ hatadır.
- Kota bilgisi yalnız işçi turlarında görülen son değerdir. agy başsız kipte kota vermez.
  claude'un `total_cost_usd`'si devam edilen oturumda birikir; tur maliyeti farktan, liste fiyatıyla
  tahmindir.

## Canlı deneme günlüğü

- Aralık 2026, Linux: Claude Code 2.1 (`claude` işçisi: soru, devam turu, worktree'de düzeltme ve
  `al`) ve Codex CLI 0.177 ChatGPT girişiyle (worktree'de düzeltme, işçinin kendi testi, devam turu,
  `al`, `temizle`) uçtan uca çalıştı.
- Aralık 2026: Antigravity CLI 1.5.30 (Google AI Pro girişi): worktree'de düzeltme ve izinli `python3`
  ile doğrulama, devam turu, `al`, `temizle`, salt-okur `incele` ve claude + codex + agy ile aynı anda
  `danis` (3/3) çalıştı. İlk agy denemeleri izinsiz `ls`/`git status` yüzünden boş raporla bitmişti;
  komut izinleri ve hata sayma bu denemelerden çıktı.
- Aralık 2026: `calistir --arka` claude ve codex işçisiyle 0,1 sn içinde döndü; `durum` ve `bekle`
  özeti verdi; token'lar, claude `rate_limit_event`'i ve codex rollout'undan 5 saatlik/haftalık kota
  kaydedildi.
- Aralık 2026: `uygula-incele --arka`, codex yazar, claude inceleyici, kapı `python3 -m unittest -q`:
  ilk turda kapı geçti, claude şemalı kararla `onay` ve bir `kucuk` bulgu verdi, döngü 24 sn'de `gecti`
  ile durdu ve `al` yapmadı.
- Aralık 2026: MCP: Claude Code 2.1 `claude -p --mcp-config` ve Codex CLI 0.177 `codex exec` geçici
  ayarla `isci_liste`'yi çağırdı. agy ile canlı denenmedi.
- 2.0 (Aralık 2026): `--json` saflığı, kota/giriş sınıflandırması ve `--yedek`, bekleme, `--arac oto`,
  anonim `danis`, kayıt gizleme, `.worktreeinclude`, kurulum komutu, `temizle --eski`, `incele --arka`
  ve yeni MCP araçları **yalnız sahte CLI'larla** sınandı (`isci/tests/fixtures/sahte_cli.py`:
  kota, giriş ve ağ hata kipleri dahil); gerçek kota/giriş metinleriyle canlı denenmedi.

- 3.0 (Aralık 2026): hazır ajanlar; Codex `kod-inceleyici` ajanıyla gerçek bir farkta şemalı karar verdi
  (kritik ve önemli bulguyu kendi çalıştırdığı örneklerle doğruladı, 22 sn); `ajan aktar` ile yazılan 12
  ajanı `agy agents` listeledi; masaüstü uygulaması Linux'ta gerçek CLI'larla açıldı.

Testler: `isci/tests/` (`test_cekirdek*.py`, `test_mcp*.py`, `test_ajanlar.py`; Beyin testleri gerçek test
kasasıyla), CI'da `.github/workflows/isci.yml` bunları üç işletim sisteminde koşar; depoda
`tests/v3_isci_paket_test.py` bu kopyanın eşitliğini denetler (tam takım: `ISCI_TAM_TEST=1`). Bayraklar Claude Code 2.1, Codex
CLI 0.177 ve Antigravity belgelerine göredir; agy'nin `--mode` değerleri sürüme göre değişebilir.
