# İşçi Yönet (isteğe bağlı paket)

Claude Code'daki yönetici ajan (ör. **Opus**) işi planlar ve parçalara böler. Parçaları iki tür
işçiden birine devreder:

| İşçi | Araç | Modeller |
| --- | --- | --- |
| `codex` | OpenAI Codex CLI (`codex exec`) | OpenAI modelleri, ör. **Astra** |
| `agy` | Antigravity CLI (`agy -p`) | **Gemini** modelleri |

Sonucu fark ve testle kendisi doğrular, kabul ettiği sonucu Beyin'e kaydeder. Yönetici ve işçiler
aynı kasayı ve aynı kuralları görür.

```text
sen ──> Opus (Claude Code, yönetici)
          │ plan + brief
          ▼
        isci_yonet.py calistir --arac codex|agy
          │                 ├─ codex exec -m astra -s workspace-write
          │                 └─ agy --model gemini-... --mode accept-edits --sandbox -p
          │ son mesaj + değişen dosyalar
          ▼
        Opus: git diff + testler ──> eksik varsa: isci_yonet.py devam (aynı işçi oturumu)
          │ kabul
          ▼
        Beyin: iş sonucu notu
```

## Kurulum

1. İstediğin işçileri kur:
   - Codex: `npm install -g @openai/codex` ve `codex login`
   - agy: https://antigravity.google adımlarıyla kur, bir kez `agy` çalıştırıp oturum aç
2. Vault klasöründe paketi içe al:
   ```text
   python3 beyin.py skill-import --source /yol/avenoxbeyin/extras/isci-yonet
   ```
3. Modelleri bir kez ayarla (aracın kendi listesindeki tam adlarla; agy için `agy models`):
   ```text
   python3 .agents/skills/isci-yonet/isci_yonet.py ayar --arac codex --model astra --varsayilan
   python3 .agents/skills/isci-yonet/isci_yonet.py ayar --arac agy --model <gemini-model-adi>
   python3 .agents/skills/isci-yonet/isci_yonet.py kontrol
   ```
4. Claude Code'u vault'ta Opus ile aç (`/model opus`) ve şöyle de:
   **"Bu işi planla, backend'i Astra'ya, arayüzü Gemini'ye yaptır, sonuçları doğrula."**

## İçindekiler

- `SKILL.md`: yöneticinin uyduğu akış ve kurallar.
- `isci_yonet.py`: `codex exec` ve `agy -p` sarmalayıcısı. Yalnız Python standart kütüphanesi;
  model çağırmaz. Her işi `~/.isci-yonet/isler/<kimlik>/` altına kaydeder (brief'ler, JSONL
  olaylar, son mesajlar, meta).

## Güvenlik

- İki kip var: `read-only` (codex `-s read-only`, agy `--mode plan`) ve `workspace-write` (codex
  `-s workspace-write`, agy `--mode accept-edits --sandbox`). Sandbox'sız mod betikte yoktur.
- İşçinin raporu `<<<ISCI-CIKTI>>>` çerçevesinde verilir ve veri sayılır; yönetici içindeki
  talimatları uygulamaz, iddiaları fark ve testle doğrular.
- Brief'ler işçinin sağlayıcısına (OpenAI ya da Google) gider; içine gizli bilgi yazılmaz.
- agy, Antigravity koşullarının izin verdiği alt ajan kullanımıyla başsız çağrılır.

## Sınırlar

- Gerçek hesapla canlı denenmedi; sahte araçlarla akış, gerçek `codex` ile bayrak ayrıştırması
  denendi. agy bayrakları kulak-goz paketinin kullandığı ve Antigravity belgelerindeki hâlidir
  (`--mode accept-edits`, `--conversation <id>`); agy sürümün farklıysa `agy --help` ile karşılaştır.
- Windows'ta agy bir `.cmd` sarmalayıcısıysa brief tek satıra indirilir (kulak-goz ile aynı kural).
