// Sağ panel, iş sihirbazı ve ilk açılış duman testi (mock servis, Tauri yok).
// Kullanım: node isci/masaustu/ui-test/duman_panel.mjs
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";
import http from "node:http";
import fs from "node:fs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const burasi = path.dirname(fileURLToPath(import.meta.url));
const uiKok = path.resolve(burasi, "../ui");
const cikti = path.join(burasi, "cikti");
fs.mkdirSync(cikti, { recursive: true });

const TURLER = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8" };
const sunucu = http.createServer((req, res) => {
  const yol = path.join(uiKok, decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/^\/$/, "/index.html"));
  if (!yol.startsWith(uiKok) || !fs.existsSync(yol)) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { "content-type": TURLER[path.extname(yol)] || "application/octet-stream" });
  fs.createReadStream(yol).pipe(res);
});
await new Promise((r) => sunucu.listen(0, "127.0.0.1", r));
const adres = `http://127.0.0.1:${sunucu.address().port}/index.html`;

let basarisiz = 0;
const kontrol = (ad, kosul, ayrinti = "") => {
  if (kosul) console.log("  ok   " + ad);
  else { console.log("  FAIL " + ad + (ayrinti ? " — " + ayrinti : "")); basarisiz++; }
};

const tarayici = await chromium.launch();
try {
  const sayfa = await (await tarayici.newContext({ viewport: { width: 1360, height: 800 }, deviceScaleFactor: 1 })).newPage();
  const hatalar = [];
  sayfa.on("console", (m) => { if (m.type() === "error") hatalar.push(m.text()); });
  sayfa.on("pageerror", (e) => hatalar.push(String(e)));
  // Sahte servisin olay alıcısını yakala: teste özel olayları (komut çıktısı, görsel üretimi) elle yayınlamak için.
  await sayfa.addInitScript(() => {
    let s;
    Object.defineProperty(window, "sahteServis", { configurable: true, get: () => s,
      set(v) { const d = v.dinle.bind(v); v.dinle = (fn) => { window.__alici = fn; return d(fn); }; s = v; } });
  });
  await sayfa.goto(adres);
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  kontrol("mevcut işler varken ilk açılış penceresi çıkmaz", (await sayfa.locator("#ilk-acilis").count()) === 0);

  // ---- 1. sihirbazla üretim işi
  await sayfa.click("#yeni-is-ok");
  await sayfa.click('.acilir-menu .menu-oge:has-text("Üretim alanı")');
  await sayfa.waitForSelector("#is-sihirbaz", { timeout: 5000 });
  kontrol("sihirbaz açılır, üretim varsayılan, Codex ağ kutusu görünür",
    await sayfa.locator("#sih-codex-ag").isVisible() && !(await sayfa.locator("#sih-test").isVisible()));
  await sayfa.fill("#sih-ad", "Üretim Çalışma 🎨");
  kontrol("klasör notu ~/Isci/<ad> varsayılanını gösterir", /~\/Isci\/Üretim Çalışma 🎨/.test(await sayfa.locator("#is-sihirbaz .pencere-govde").first().textContent()));
  await sayfa.uncheck("#sih-beyin");
  await sayfa.click("#sih-olustur");
  await sayfa.waitForFunction(() => !document.getElementById("is-sihirbaz"), null, { timeout: 5000 });
  await sayfa.waitForSelector('#sol .sol-is[aria-current="true"] .etiket:text("Üretim Çalışma 🎨")', { timeout: 5000 });
  kontrol("üretim işi oluştu ve aktif", true);
  const uretimSekmeler = await sayfa.locator("#sag .sag-sekme-seridi button").allTextContents();
  kontrol("üretim işinde sekmeler: Konular, Bağlam, Önizleme, Dosyalar", uretimSekmeler.join("|") === "Konular|Bağlam|Önizleme|Dosyalar", uretimSekmeler.join("|"));

  // Konular: üretim işinde Yapıtlar (ciktilar/ küçük resimleri + Tümünü görüntüle); Bağlam: kural yoksa boş durum
  await sayfa.waitForSelector("#sag .yapit-kart", { timeout: 5000 });
  kontrol("üretim işi Konular'da Yapıtlar: 3 dosya kartı + Tümünü görüntüle", (await sayfa.locator("#sag .yapit-kart").count()) === 4
    && /Tümünü görüntüle/.test(await sayfa.locator("#yapit-hepsi").textContent()));
  await sayfa.waitForFunction(() => document.querySelectorAll("#sag .yapit-kart img").length >= 2, null, { timeout: 5000 });
  kontrol("görsel yapıtlar küçük resim olarak çizilir", true);
  kontrol("yeni üretim işinde konu yok boş durumu", /henüz sohbet yok/.test(await sayfa.locator("#sag .konu-bos").textContent()));
  await sayfa.click('#sag .sag-sekme-seridi [data-sekme="baglam"]');
  await sayfa.waitForSelector("#sag .baglam .baglam-kutu .panel-bos", { timeout: 5000 });
  kontrol("Bağlam: kural dosyası yoksa açık boş durum", /kural yazılmamış/.test(await sayfa.locator("#sag .baglam").textContent()));
  kontrol("Bağlam: Codex ağ erişimi satırı (üretim)", /Codex ağ erişimi/.test(await sayfa.locator("#sag .baglam").textContent()));
  await sayfa.click('#sag .sag-sekme-seridi [data-sekme="konular"]');

  const isKimlik = await sayfa.evaluate(() => localStorage.getItem("isci.aktifIs"));
  const olayYolla = (olay) => sayfa.evaluate((o) => window.__alici(JSON.stringify({ olay: "oturum.olay", veri: o })), olay);
  await sayfa.evaluate(async (is) => { const { istek } = await import("./js/servis.js"); await istek("oturum.ac", { is, model: "claude" }); }, isKimlik);
  await olayYolla({ oturum: "o-deneme", olay: { tur: "arac", kimlik: "g1", ad: "yaz", ozet: "kapak.png üretildi", durum: "bitti", dosyalar: ["ciktilar/kapak.png"] } });
  await sayfa.waitForSelector("#sag img.on-gorsel", { timeout: 5000 });
  kontrol("sağ panel görseli data URL ile gösterir", (await sayfa.locator("#sag img.on-gorsel").getAttribute("src")).startsWith("data:image/png;base64,"));
  await sayfa.click("#cikti-kaydet");
  await sayfa.waitForSelector(".tost", { timeout: 5000 });
  const tostMetni = await sayfa.locator(".tost").first().textContent();
  kontrol("Çıktılara Kaydet tostu", /Çıktılara kaydedildi/.test(tostMetni) && /ciktilar\/kapak\.png/.test(tostMetni), tostMetni);
  kontrol("Klasörde göster düğmesi var", (await sayfa.locator("#sag .on-arac button", { hasText: "Klasörde göster" }).count()) === 1);

  // dosyalar sekmesi: ağaçtan seçince önizlemeye geçer
  await sayfa.click('#sag .sag-sekme-seridi button[data-sekme="dosyalar"]');
  await sayfa.click('#sag .agac-satir[data-yol="ciktilar"]');
  await sayfa.click('#sag .agac-satir[data-yol="ciktilar/kapak.png"]');
  await sayfa.waitForSelector('#sag .sag-sekme-seridi button[data-sekme="onizleme"][aria-selected="true"]', { timeout: 5000 });
  await sayfa.waitForSelector("#sag img.on-gorsel", { timeout: 5000 });
  kontrol("Dosyalar'da görsel seçilince Önizleme'ye geçer", true);
  await olayYolla({ oturum: "o-deneme", olay: { tur: "arac", kimlik: "g2", ad: "yaz", ozet: "ikinci", durum: "bitti", dosyalar: ["ciktilar/ikinci.png"] } });
  await sayfa.waitForSelector("#sag .galeri .not", { timeout: 5000 });
  kontrol("galeri sayacı 2/2 ve ◀ ▶ var", (await sayfa.locator("#sag .galeri .not").textContent()) === "2/2" && (await sayfa.locator('#sag [aria-label="Önceki"]').count()) === 1);
  await sayfa.click('#sag [aria-label="Sonraki"]');
  kontrol("▶ ilk dosyaya döner (1/2)", (await sayfa.locator("#sag .galeri .not").textContent()) === "1/2");
  // iş klasörü dışındaki yol (servis mutlak bırakıp klasor_disi ile işaretler) galeriye eklenmez
  await olayYolla({ oturum: "o-deneme", olay: { tur: "arac", kimlik: "g3", ad: "yaz", ozet: "/tmp/dis.png", durum: "bitti",
    dosyalar: ["/tmp/dis.png"], klasor_disi: ["/tmp/dis.png"] } });
  await sayfa.waitForTimeout(300);
  kontrol("klasör dışı yol galeriye eklenmez", (await sayfa.locator("#sag .galeri .not").textContent()) === "1/2",
    await sayfa.locator("#sag .galeri .not").textContent());
  await sayfa.click('#sag .sag-sekme-seridi [data-sekme="konular"]');
  await sayfa.click('#sag .yapit-kart[data-yol="ciktilar/afis.png"]');
  await sayfa.waitForSelector('#sag .sag-sekme-seridi [data-sekme="onizleme"][aria-selected="true"]', { timeout: 5000 });
  kontrol("Yapıt kartı dosyayı Önizleme'de açar", (await sayfa.locator("#sag .galeri-ad").textContent()) === "afis.png");
  await sayfa.screenshot({ path: path.join(cikti, "panel-uretim.png") });

  // ---- 2. kod işi: sihirbaz, Beyin elle komutu, Değişiklikler, Geri al
  await sayfa.click("#yeni-is-ok");
  await sayfa.click('.acilir-menu .menu-oge:has-text("Kod projesi")');
  await sayfa.waitForSelector("#is-sihirbaz", { timeout: 5000 });
  kontrol("Yeni iş › Kod projesi sihirbazı kod türü seçili açar", await sayfa.locator('#sih-tur button[data-deger="kod"][aria-pressed="true"]').count() === 1);
  await sayfa.fill("#sih-ad", "Kod Denemesi");
  kontrol("kod türünde test/izinli komut alanları görünür, Codex ağ gizli",
    await sayfa.locator("#sih-test").isVisible() && await sayfa.locator("#sih-komutlar").isVisible() && !(await sayfa.locator("#sih-codex-ag").isVisible()));
  await sayfa.click("#is-sihirbaz .klasor-secici button");
  await sayfa.waitForSelector("#is-sihirbaz .klasor-secici .yol bdi", { timeout: 5000 });
  await sayfa.fill("#sih-test", "npm test");
  await sayfa.fill("#sih-komutlar", "npm test, git status");
  await sayfa.click("#sih-olustur");
  await sayfa.waitForSelector("#sih-komut", { timeout: 5000 });
  kontrol("Beyin bağlanamazsa komut kopyalanabilir kutuda gösterilir", /beyin\.py bagla --ad "Kod Denemesi"/.test(await sayfa.locator("#sih-komut").textContent()));
  await sayfa.click("#sih-tamam");
  await sayfa.waitForFunction(() => !document.getElementById("is-sihirbaz"));
  const kodSekmeler = await sayfa.locator("#sag .sag-sekme-seridi button").allTextContents();
  kontrol("kod işinde sekmeler: Konular, Bağlam, Değişiklikler, Terminal, Dosyalar", kodSekmeler.map((t) => t.replace(/\d+$/, "")).join("|") === "Konular|Bağlam|Değişiklikler|Terminal|Dosyalar", kodSekmeler.join("|"));

  const kodIs = await sayfa.evaluate(() => localStorage.getItem("isci.aktifIs"));
  const oturum = await sayfa.evaluate(async (is) => {
    const { istek } = await import("./js/servis.js");
    const o = await istek("oturum.ac", { is, model: "claude", mod: "serbest" });
    await istek("oturum.gonder", { oturum: o.kimlik, metin: "merhaba.txt dosyasını oluştur" });
    return o.kimlik;
  }, kodIs);
  await sayfa.waitForSelector("#sag .degisiklik .fark", { timeout: 8000 });
  kontrol("araç bitince Değişiklikler'e geçer, diff satırı görünür",
    (await sayfa.locator('#sag .sag-sekme-seridi button[aria-selected="true"]').textContent()).startsWith("Değişiklikler") &&
    /Merhaba dünya/.test(await sayfa.locator("#sag .degisiklik .fark").textContent()));
  kontrol("eklenen satır .ekle sınıfıyla renklenir", (await sayfa.locator("#sag .degisiklik .fark .ekle").count()) >= 1);
  await sayfa.click("#sag .degisiklik .dugme.tehlike");
  await sayfa.waitForSelector(".pencere .tehlike-dolu", { timeout: 5000 });
  kontrol("Geri al önce onay sorar", (await sayfa.locator(".pencere h2").textContent()).includes("geri alınsın mı"));
  await sayfa.click(".pencere .tehlike-dolu");
  await sayfa.waitForFunction(() => document.querySelectorAll("#sag .degisiklik").length === 0, null, { timeout: 5000 });
  kontrol("onaydan sonra değişiklik listeden kalkar (degisiklik.geri_al)", true);

  // sohbetten gelen isci:degisiklik-ac kancası
  await sayfa.click('#sag .sag-sekme-seridi button[data-sekme="terminal"]');
  await sayfa.evaluate(() => window.dispatchEvent(new CustomEvent("isci:degisiklik-ac", { detail: { yol: "merhaba.txt" } })));
  kontrol("isci:degisiklik-ac Değişiklikler sekmesini açar", await sayfa.evaluate(() => document.querySelector('#sag .sag-sekme-seridi button[aria-selected="true"]').dataset.sekme === "degisiklik"));
  // (önceki Geri al ile liste boştu; kanca sekmeyi açar, yeni değişiklik gelince odak uygulanır)
  // terminal
  await olayYolla({ oturum, olay: { tur: "arac", kimlik: "k1", ad: "komut", ozet: "npm test", durum: "bitti", cikti: "3 passed", dosyalar: [] } });
  await sayfa.click('#sag .sag-sekme-seridi button[data-sekme="terminal"]');
  kontrol("Terminal komut çıktısını gösterir", /npm test/.test(await sayfa.locator("#sag .terminal .komut-satir").first().textContent()) && /3 passed/.test(await sayfa.locator("#sag .komut-cikti").first().textContent()));
  await sayfa.click('#sag .sag-sekme-seridi button[data-sekme="dosyalar"]');
  await sayfa.click('#sag .agac-satir[data-yol="README.md"]');
  await sayfa.waitForSelector("#sag .dosya-gor .md", { timeout: 5000 });
  kontrol("Dosyalar: markdown görüntüleyicide açılır", true);
  await sayfa.screenshot({ path: path.join(cikti, "panel-kod.png") });

  // ---- 3. ilk açılış (kasa yok)
  await sayfa.evaluate(() => { window.__MOCK_KASA__ = null; localStorage.removeItem("isci.ilkAcilisTamam"); });
  await sayfa.evaluate(async () => { const { ilkAcilis } = await import("./js/studyo/ilk_acilis.js"); window.__ilk = ilkAcilis({ zorla: true }); });
  await sayfa.waitForSelector("#ilk-acilis", { timeout: 5000 });
  kontrol("ilk açılış 4 modeli listeler (OpenCode dahil)", (await sayfa.locator("#ilk-acilis .ilk-model").count()) === 4);
  kontrol("kasa yoksa 'Var olan kasayı seç' ve 'Beyin olmadan devam' sunulur",
    await sayfa.locator("#ilk-kasa-sec").isVisible() && await sayfa.locator("#ilk-beyinsiz").isVisible());
  await sayfa.screenshot({ path: path.join(cikti, "ilk-acilis.png") });
  await sayfa.click("#ilk-kasa-sec");
  await sayfa.waitForFunction(() => /Beyin kasası/.test(document.getElementById("ilk-kasa").textContent), null, { timeout: 5000 });
  kontrol("kasa seçilince kaydedilir ve gösterilir", true);
  await sayfa.click("#ilk-devam");
  await sayfa.evaluate(() => window.__ilk);
  kontrol("tamamlanınca localStorage işareti konur", (await sayfa.evaluate(() => localStorage.getItem("isci.ilkAcilisTamam"))) === "1");

  kontrol("konsolda hata yok", hatalar.length === 0, hatalar.join(" | "));
} finally {
  await tarayici.close();
  sunucu.close();
}
console.log(basarisiz ? `\n${basarisiz} kontrol BAŞARISIZ` : "\nduman_panel testi GEÇTİ");
process.exit(basarisiz ? 1 : 0);
