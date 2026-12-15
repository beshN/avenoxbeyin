// Yerel duman testi: arayüzü mock.js ile açar (Tauri yok), kabuğu ve servis akışını sınar.
// Kullanım: node isci/masaustu/ui-test/duman.mjs   (Playwright: require ile çözülür)
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import http from "node:http";
import fs from "node:fs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const burasi = path.dirname(fileURLToPath(import.meta.url));
const uiKok = path.resolve(burasi, "../ui");
const cikti = path.join(burasi, "cikti");
fs.mkdirSync(cikti, { recursive: true });

// ES modülleri file:// altında CORS nedeniyle yüklenmez; küçük bir statik sunucu.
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
  await sayfa.goto(adres);

  await sayfa.waitForSelector("#ust-bar", { timeout: 5000 });
  kontrol("kabuk görünür (#ust-bar, #sol, #orta, #sag)",
    (await Promise.all(["#ust-bar", "#sol", "#orta", "#sag"].map((s) => sayfa.locator(s).isVisible()))).every(Boolean));

  await sayfa.waitForSelector(".kota-oge.iyi", { timeout: 5000 }); // kota.oku yanıtı gelene dek hepsi "?"
  const kotalar = await sayfa.locator(".kota-oge").evaluateAll((l) => l.map((e) => ({ arac: e.dataset.arac, sinif: e.className, yuzde: e.querySelector(".kota-yuzde").textContent })));
  kontrol("üst barda 3 kota göstergesi", kotalar.length === 3, JSON.stringify(kotalar));
  const sonra = async () => (await sayfa.locator('.kota-oge[data-arac="agy"] .kota-yuzde').textContent());
  kontrol('Gemini kotası "?" (gri)', (await sonra()) === "?" && kotalar.find((k) => k.arac === "agy")?.sinif.includes("bilinmiyor"));
  kontrol("Claude yeşil (kalan 59)", kotalar.find((k) => k.arac === "claude")?.sinif.includes("iyi"));
  kontrol("Codex sarı (kalan 45)", kotalar.find((k) => k.arac === "codex")?.sinif.includes("orta"));

  const baslik = await sayfa.locator("#sol .sol-baslik").first().textContent();
  kontrol("sol menüde İŞLER başlığı", /İŞLER/.test(baslik));
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  const isAdlari = await sayfa.locator("#sol .sol-is .etiket").allTextContents();
  kontrol("İŞLER listesi servis verisiyle dolu", isAdlari.length === 2 && isAdlari.some((a) => a.includes("Kanal İşleri 🎬")), JSON.stringify(isAdlari));
  const bolumler = await sayfa.locator("#sol .sol-baslik").allTextContents();
  kontrol("BU İŞTE ve GENEL bölümleri", bolumler.some((b) => /BU İŞTE/.test(b)) && bolumler.some((b) => /GENEL/.test(b)), JSON.stringify(bolumler));

  // iş değiştirme ve sohbet akışı (servis olayları)
  await sayfa.locator("#sol .sol-is").nth(1).click();
  kontrol("iş seçimi aktif işareti", (await sayfa.locator('#sol .sol-is[aria-current="true"] .etiket').textContent()) === "Fatura API");

  // sağ panel daralt / genişlik saklama
  await sayfa.click("#sag-dugme");
  kontrol("sağ panel daralır", !(await sayfa.locator("#sag").isVisible()));
  await sayfa.click("#sag-dugme");
  kontrol("sağ panel açılır", await sayfa.locator("#sag").isVisible());

  // servis istemcisi: istek + olay (mock akışı, onay dahil)
  const akis = await sayfa.evaluate(async () => {
    const { istek, dinle } = await import("./js/servis.js");
    const olaylar = [];
    const birak = dinle("oturum.olay", (v) => olaylar.push(v.olay.tur));
    const is = (await istek("is.liste"))[0];
    const o = await istek("oturum.ac", { is: is.kimlik, model: "claude", mod: "onayli" });
    const g1 = await istek("oturum.gonder", { oturum: o.kimlik, metin: "merhaba.txt dosyasını oluştur" });
    const g2 = await istek("oturum.gonder", { oturum: o.kimlik, metin: "ikinci mesaj" });
    const bekle = async (kosul) => { for (let i = 0; i < 100 && !kosul(); i++) await new Promise((r) => setTimeout(r, 50)); };
    let onayKimlik = null;
    const kaldir2 = dinle("oturum.olay", (v) => { if (v.olay.tur === "onay_iste") onayKimlik = v.olay.kimlik; });
    await bekle(() => onayKimlik);
    const c1 = await istek("onay.ver", { oturum: o.kimlik, onay: onayKimlik, karar: "izin" });
    const c2 = await istek("onay.ver", { oturum: o.kimlik, onay: onayKimlik, karar: "izin" });
    await bekle(() => olaylar.filter((t) => t === "tur_bitti").length >= 2);
    const degisiklik = await istek("degisiklik.liste", { oturum: o.kimlik });
    let hata = null;
    try { await istek("yok.yontem"); } catch (e) { hata = e.kod; }
    birak(); kaldir2();
    return { g1: g1.durum, g2: g2.durum, c1: c1.durum, c2: c2.durum, olaylar, degisiklik: degisiklik.length, hata };
  });
  kontrol("ikinci mesaj kuyruğa alınır (sirada)", akis.g1 === "gonderildi" && akis.g2 === "sirada", JSON.stringify(akis));
  kontrol("olay sırası: metin_parca×3, arac, onay_iste, metin, tur_bitti",
    ["metin_parca", "metin_parca", "metin_parca", "arac", "onay_iste", "arac", "metin", "tur_bitti"].every((t, i) => akis.olaylar[i] === t), JSON.stringify(akis.olaylar));
  kontrol("çift onay cevabı yok sayılır", akis.c1 === "gonderildi" && akis.c2 === "zaten_cevaplandi", JSON.stringify(akis));
  kontrol("kuyruktaki ikinci tur da biter", akis.olaylar.filter((t) => t === "tur_bitti").length === 2);
  kontrol("değişiklik listesinde dosya var", akis.degisiklik === 1);
  kontrol("hata yanıtı .kod taşır", akis.hata === "bilinmeyen_yontem", String(akis.hata));

  // eski ekranlar kabuğa bağlı
  await sayfa.click('#sol a[data-ekran="ajanlar"]');
  await sayfa.waitForFunction(() => document.getElementById("ust-baslik").textContent === "Ajanlar", null, { timeout: 5000 });
  kontrol("Ajanlar ekranı orta alanda açılır", true);

  await sayfa.screenshot({ path: path.join(cikti, "kabuk.png") });
  kontrol("konsolda hata yok", hatalar.length === 0, hatalar.join(" | "));
} finally {
  await tarayici.close();
  sunucu.close();
}
console.log(basarisiz ? `\n${basarisiz} kontrol BAŞARISIZ` : "\nduman testi GEÇTİ");
process.exit(basarisiz ? 1 : 0);
