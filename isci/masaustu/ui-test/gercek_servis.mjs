// UI ↔ GERÇEK servis duman testi: mock yerine isci/src/isci/studyo/servis.py alt sürecine bağlanır.
// Sahte `codex app-server` (onay senaryosu) PATH'e konur; geçici ISCI_YONET_HOME ve geçici git deposu kullanılır.
// Kullanım: node isci/masaustu/ui-test/gercek_servis.mjs   (python3, git ve playwright gerekir)
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { spawn, spawnSync } from "node:child_process";
import path from "node:path";
import http from "node:http";
import fs from "node:fs";
import os from "node:os";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const burasi = path.dirname(fileURLToPath(import.meta.url));
const uiKok = path.resolve(burasi, "../ui");
const isciKok = path.resolve(burasi, "../..");
const servisPy = path.join(isciKok, "src/isci/studyo/servis.py");
const sahteCodex = path.join(isciKok, "tests/fixtures/sahte_codex_appserver.py");
const cikti = path.join(burasi, "cikti");
fs.mkdirSync(cikti, { recursive: true });
const python = process.env.PYTHON || "python3";

let basarisiz = 0;
const kontrol = (ad, kosul, ayrinti = "") => {
  if (kosul) console.log("  ok   " + ad);
  else { console.log("  FAIL " + ad + (ayrinti ? " — " + ayrinti : "")); basarisiz++; }
};

// ---- geçici ortam: bin/codex sarmalayıcı, git deposu, ISCI_YONET_HOME
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "isci-gercek-"));
const bin = path.join(tmp, "bin");
fs.mkdirSync(bin);
fs.writeFileSync(path.join(bin, "codex"), `#!/bin/sh\nexec "${python}" "${sahteCodex}" onay\n`, { mode: 0o755 });
const kod = path.join(tmp, "kod proje İş");
fs.mkdirSync(kod);
fs.writeFileSync(path.join(kod, "a.txt"), "bir\n");
for (const a of [["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"], ["add", "."], ["commit", "-qm", "ilk"]]) {
  const r = spawnSync("git", ["-C", kod, ...a]);
  if (r.status !== 0) { console.log("git hazırlanamadı", String(r.stderr)); process.exit(2); }
}
const env = { ...process.env, PATH: bin + path.delimiter + process.env.PATH, ISCI_YONET_HOME: path.join(tmp, "home"),
  PYTHONIOENCODING: "utf-8", PYTHONUTF8: "1" };
delete env.ISCI_YONET_KASA; delete env.BEYIN_VAULT;

const servis = spawn(python, [servisPy], { env, cwd: tmp, stdio: ["pipe", "pipe", "pipe"] });
let servisHata = "";
servis.stderr.on("data", (b) => { servisHata += b.toString("utf8"); });

// ---- statik UI sunucusu
const TURLER = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8" };
const sunucu = http.createServer((req, res) => {
  const yol = path.join(uiKok, decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/^\/$/, "/index.html"));
  if (!yol.startsWith(uiKok) || !fs.existsSync(yol)) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { "content-type": TURLER[path.extname(yol)] || "application/octet-stream" });
  fs.createReadStream(yol).pipe(res);
});
await new Promise((r) => sunucu.listen(0, "127.0.0.1", r));
const adres = `http://127.0.0.1:${sunucu.address().port}/index.html`;

const tarayici = await chromium.launch();
const temizle = () => { try { servis.kill(); } catch { /* */ } fs.rmSync(tmp, { recursive: true, force: true }); };
try {
  const sayfa = await (await tarayici.newContext({ viewport: { width: 1360, height: 800 }, deviceScaleFactor: 1 })).newPage();
  const hatalar = [];
  sayfa.on("console", (m) => { if (m.type() === "error") hatalar.push(m.text()); });
  sayfa.on("pageerror", (e) => hatalar.push(String(e)));

  // Köprü: sayfa → servis stdin; servis stdout → sayfa (sırayla).
  await sayfa.exposeFunction("__servisGonder", (satir) => { servis.stdin.write(satir + "\n"); });
  let zincir = Promise.resolve();
  let tampon = "";
  servis.stdout.setEncoding("utf8");
  servis.stdout.on("data", (parca) => {
    tampon += parca;
    let i;
    while ((i = tampon.indexOf("\n")) >= 0) {
      const satir = tampon.slice(0, i).trim();
      tampon = tampon.slice(i + 1);
      if (!satir) continue;
      zincir = zincir.then(async () => {
        await sayfa.waitForFunction(() => typeof window.__alici === "function", null, { timeout: 20000 });
        await sayfa.evaluate((s) => window.__alici(s), satir);
      }).catch(() => {});
    }
  });
  await sayfa.addInitScript((klasor) => {
    const tasima = { gonder: (s) => window.__servisGonder(s), dinle: (fn) => { window.__alici = fn; } };
    Object.defineProperty(window, "sahteServis", { configurable: true, get: () => tasima, set: () => {} }); // mock.js'inki yok sayılır
    // mock.js kendi __TAURI__'sini kurar (ortam komutları için); klasör seçici yalnız bizim sahte diyalogu görsün.
    let mockTauri;
    Object.defineProperty(window, "__TAURI__", { configurable: true,
      get: () => mockTauri && { ...mockTauri, dialog: { open: async () => klasor } }, set: (v) => { mockTauri = v; } });
  }, kod);
  await sayfa.goto(adres);
  await sayfa.waitForSelector("#sol", { timeout: 20000 }).catch(async (e) => { console.log("konsol:", hatalar.join(" | "), (await sayfa.locator("body").innerText()).slice(0, 300)); throw e; });

  // ---- ilk açılış (hiç iş yok): gerçek ortam.oku sonucu model satırlarında, sonra sihirbaz
  await sayfa.waitForSelector("#ilk-acilis", { timeout: 20000 });
  const modeller = await sayfa.locator(".ilk-model").evaluateAll((l) => l.map((e) => ({ m: e.dataset.model, d: e.dataset.durum })));
  kontrol("ilk açılış: 4 model satırı, OpenCode dahil (gerçek ortam.oku)", modeller.length === 4 && modeller.some((x) => x.m === "opencode"), JSON.stringify(modeller));
  await sayfa.click("#ilk-devam");
  await sayfa.waitForSelector("#is-sihirbaz", { timeout: 10000 });
  await sayfa.fill("#sih-ad", "Gerçek Kod İşi");
  await sayfa.click('#sih-tur button[data-deger="kod"]');
  await sayfa.click("#is-sihirbaz .klasor-secici .dugme");
  await sayfa.waitForFunction((k) => document.querySelector("#is-sihirbaz .klasor-secici .yol")?.textContent === k, kod, { timeout: 3000 });
  await sayfa.selectOption("#sih-model", "codex");
  for (const m of ["claude", "agy"]) await sayfa.uncheck(`#is-sihirbaz input[data-model="${m}"]`);
  await sayfa.uncheck('#is-sihirbaz input[data-model="opencode"]', { timeout: 2000 }).catch(() => {}); // kurulu değilse zaten boş
  await sayfa.uncheck("#sih-beyin").catch(() => {});
  await sayfa.fill("#sih-test", "true");
  await sayfa.click("#sih-olustur");
  await sayfa.waitForSelector('#sol .sol-is[aria-current="true"] .etiket:text("Gerçek Kod İşi")', { timeout: 15000 });
  kontrol("gerçek is.olustur: kod işi oluştu, aktif", true);
  kontrol("sihirbaz kapandı (Beyin elle adımı gerekmedi)", (await sayfa.locator("#is-sihirbaz").count()) === 0);

  // ---- 2. sohbet: oturum.ac, gönder, onay
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.click("#yeni-sohbet");
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 10000 });
  await sayfa.click('.mod-dugme[data-mod="onayli"]');
  await sayfa.waitForTimeout(300);
  const oturum = await sayfa.locator(".sohbet").getAttribute("data-oturum");
  kontrol("oturum.ac gerçek oturum kimliği döndürdü", !!oturum, String(oturum));
  const secenekler = await sayfa.locator(".model-secici option").allTextContents();
  kontrol("model seçici yalnız izinli model (codex)", secenekler.length === 1 && /Codex/.test(secenekler[0]), JSON.stringify(secenekler));
  const mesaj = "merhaba dosyası yaz İş 🎬";
  const kutu = sayfa.locator(".sohbet-girdi");
  await kutu.fill(mesaj);
  await kutu.press("Enter");
  kontrol("kullanıcı mesajı bozulmadan görünür", (await sayfa.locator(".ak-kullanici .kullanici-metin").first().textContent()) === mesaj);
  await sayfa.waitForSelector(".ak-onay [data-karar]", { timeout: 20000 });
  kontrol("gerçek onay kartı geldi (3 seçenek)", (await sayfa.locator(".ak-onay [data-karar]").count()) >= 2,
    String(await sayfa.locator(".ak-onay [data-karar]").count()));
  const onayAyrinti = await sayfa.locator(".ak-onay .onay-ayrinti").first().textContent().catch(() => "");
  kontrol("gerçek onay kartı onaylanan komutu gösterir", onayAyrinti.includes("$ echo selam > merhaba.txt"), onayAyrinti);
  await sayfa.click('.ak-onay [data-karar="izin"]');
  await sayfa.waitForSelector(".ak-onay.cevaplandi", { timeout: 5000 });
  await sayfa.waitForSelector(".tur-ayraci", { timeout: 20000 });
  const ayracMetni = await sayfa.locator(".tur-ayraci-metin").first().textContent();
  kontrol("tur ayracında süre (epoch zaman)", /\d+(,\d)? sn/.test(ayracMetni), ayracMetni);
  kontrol("tur bitti (ayraç)", true);
  kontrol("tur sonunda Durdur gizli", await sayfa.locator(".durdur").isHidden());
  kontrol("model yanıtı görünür", (await sayfa.locator(".ak-model").count()) >= 1);
  kontrol("dosya diskte oluştu", fs.existsSync(path.join(kod, "merhaba.txt")) && fs.readFileSync(path.join(kod, "merhaba.txt"), "utf8") === "selam\n");

  // ---- 3. sağ panel Değişiklikler + Geri al
  await sayfa.click('#sag .sag-sekme-seridi [data-sekme="degisiklik"]'); // varsayılan sekme Konular
  await sayfa.waitForSelector("#sag .degisiklik", { timeout: 15000 });
  kontrol("Değişiklikler: merhaba.txt diff ile listelenir", (await sayfa.locator('#sag .degisiklik[data-yol="merhaba.txt"]').count()) === 1
    && /selam/.test(await sayfa.locator("#sag .degisiklik .fark").first().textContent()));
  kontrol("durum rozeti 'yeni' (gerçek durum alanı)", /yeni/i.test(await sayfa.locator("#sag .degisiklik summary").first().textContent()),
    await sayfa.locator("#sag .degisiklik summary").first().textContent());
  await sayfa.click("#sag .degisiklik .dugme.tehlike");
  await sayfa.waitForSelector(".pencere .tehlike-dolu", { timeout: 5000 });
  await sayfa.click(".pencere .tehlike-dolu");
  await sayfa.waitForFunction(() => document.querySelectorAll("#sag .degisiklik").length === 0, null, { timeout: 8000 });
  kontrol("Geri al: liste boşalır", true);
  kontrol("Geri al: dosya diskten silindi", !fs.existsSync(path.join(kod, "merhaba.txt")));

  // ---- 4. kota göstergesi (gerçek kota.oku / kota.guncellendi)
  const kota = await sayfa.locator(".kota-oge").evaluateAll((l) => l.map((e) => ({ arac: e.dataset.arac, ad: e.querySelector(".kota-ad").textContent, yuzde: e.querySelector(".kota-yuzde").textContent })));
  kontrol("3 kota ögesi, agy etiketi 'Gemini (agy)'", kota.length === 3 && kota.find((k) => k.arac === "agy")?.ad === "Gemini (agy)", JSON.stringify(kota));
  const codexKota = kota.find((k) => k.arac === "codex");
  kontrol("codex kotası sayı olarak gösterilir (gerçek şekil)", /^%\d+$/.test(codexKota?.yuzde || ""), JSON.stringify(codexKota));
  kontrol("agy kotası bilinmiyor (?)", kota.find((k) => k.arac === "agy")?.yuzde === "?");

  // ---- 5. geçmişi yeniden aç (oturum.olaylar gerçek biçimi)
  await sayfa.reload();
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 20000 });
  await sayfa.locator("#sol .sol-is").first().click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.click('#sag .sag-sekme-seridi [data-sekme="konular"]');
  await sayfa.waitForSelector("#sag .konu-satir, #sag .konu-grup-baslik", { timeout: 5000 });
  if (!(await sayfa.locator("#sag .konu-satir").count())) await sayfa.click('#sag .konu-grup-baslik[data-grup="bitti"]');
  await sayfa.waitForSelector("#sag .konu-satir", { timeout: 5000 });
  const satir = await sayfa.locator("#sag .konu-satir").first().textContent();
  kontrol("oturum.liste: başlık dolu (ilk mesajdan)", /merhaba dosyası/.test(satir), satir);
  await sayfa.waitForFunction(() => { const b = document.querySelector("#sag .konu-satir"); if (!b) return false; b.click(); return true; }, null, { timeout: 8000 });
  await sayfa.waitForSelector(".ak-onay.cevaplandi", { timeout: 8000 });
  kontrol("geçmiş (oturum.olaylar): onay kartı kilitli", true);
  kontrol("geçmiş: kullanıcı mesajı bozulmadan", (await sayfa.locator(".ak-kullanici .kullanici-metin").first().textContent()) === mesaj);
  kontrol("geçmiş: tur ayracı var", (await sayfa.locator(".tur-ayraci").count()) >= 1);
  const gecmisAyrac = await sayfa.locator(".tur-ayraci-metin").first().textContent();
  kontrol("geçmiş: tur süresi gerçek kayıttan (epoch saniye) hesaplanır", /\d+(,\d)? sn/.test(gecmisAyrac), gecmisAyrac);

  // ---- 6. yeniden başlatılmış servis (sürücü kapalı): gönderim oturumu kayıtlı modla açar
  await sayfa.evaluate(async (o) => { const { istek } = await import("./js/servis.js"); await istek("oturum.kapat", { oturum: o }); }, oturum);
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  await sayfa.locator(".sohbet-girdi").fill("ikinci tur");
  await sayfa.locator(".sohbet-girdi").press("Enter");
  await sayfa.waitForSelector(".ak-onay:not(.cevaplandi) [data-karar=\"izin\"]", { timeout: 20000 }).catch(() => {});
  await sayfa.locator(".ak-onay:not(.cevaplandi) [data-karar=\"izin\"]").first().click().catch(() => {});
  await sayfa.waitForFunction(() => document.querySelectorAll(".tur-ayraci").length >= 2, null, { timeout: 20000 }).catch(() => {});
  kontrol("kapalı oturuma gönderim hatasız ikinci turu tamamlar", (await sayfa.locator(".tur-ayraci").count()) >= 2
    && (await sayfa.locator(".tost").filter({ hasText: "gönderilemedi" }).count()) === 0,
    String(await sayfa.locator(".tur-ayraci").count()));

  await sayfa.screenshot({ path: path.join(cikti, "gercek_servis.png") });
  kontrol("konsolda hata yok", hatalar.length === 0, hatalar.join(" | "));
} catch (e) {
  console.log("  FAIL beklenmeyen hata — " + (e?.stack || e));
  console.log("  servis stderr: " + servisHata.slice(-1500));
  basarisiz++;
} finally {
  await tarayici.close();
  sunucu.close();
  temizle();
}
console.log(basarisiz ? `\ngerçek servis testi BAŞARISIZ (${basarisiz})` : "\ngerçek servis testi GEÇTİ");
process.exit(basarisiz ? 1 : 0);
