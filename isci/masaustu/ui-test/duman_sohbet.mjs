// Sohbet ekranı duman testi (Task 13): mock servis + Playwright. duman.mjs'in sunucu/başlatma kodunun kopyası.
// Kullanım: node isci/masaustu/ui-test/duman_sohbet.mjs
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
  const baglam = await tarayici.newContext({ viewport: { width: 1360, height: 800 }, deviceScaleFactor: 1 });
  const sayfa = await baglam.newPage();
  // Test köprüsü: mock servise olay enjekte edebilmek için istemcinin dinleyicisini yakala.
  await sayfa.addInitScript(() => {
    let v;
    Object.defineProperty(window, "sahteServis", { configurable: true, get: () => v, set: (x) => {
      const d = x.dinle;
      x.dinle = (fn) => { window.__alici = fn; return d.call(x, fn); };
      v = x;
    } });
  });
  const hatalar = [];
  const diyaloglar = [];
  sayfa.on("console", (m) => { if (m.type() === "error") hatalar.push(m.text()); });
  sayfa.on("pageerror", (e) => hatalar.push(String(e)));
  sayfa.on("dialog", (d) => { diyaloglar.push(d.message()); d.dismiss(); });
  await sayfa.goto(adres);

  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator("#sol .sol-is").first().click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  kontrol("sohbet ekranı açılır, oturum yokken boş durum", await sayfa.locator(".sohbet-govde .bos-durum").isVisible());

  await sayfa.click(".sohbet-ust .dugme.birincil");
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  const oturum = await sayfa.locator(".sohbet").getAttribute("data-oturum");
  kontrol("yeni sohbet açılır, giriş etkin", !!oturum);

  const secenekler = await sayfa.locator(".model-secici option").allTextContents();
  kontrol("model seçici yalnız izinli modeller", secenekler.length === 3, JSON.stringify(secenekler));
  kontrol("varsayılan mod Onaylı", (await sayfa.locator(".mod-dugme.secili").textContent()) === "Onaylı");

  // Shift+Enter satır ekler, göndermez
  const kutu = sayfa.locator(".sohbet-girdi");
  await kutu.fill("a");
  await kutu.press("Shift+Enter");
  await kutu.type("b");
  kontrol("Shift+Enter satır ekler, göndermez", (await kutu.inputValue()) === "a\nb" && (await sayfa.locator(".ak-kullanici").count()) === 0);
  await kutu.fill("");

  // gönder: Türkçe + emoji, Enter ile
  const mesaj = "merhaba.txt dosyasını oluştur İş 🎬";
  await kutu.fill(mesaj);
  await kutu.press("Enter");
  kontrol("kullanıcı mesajı bozulmadan görünür", (await sayfa.locator(".ak-kullanici .kullanici-metin").first().textContent()) === mesaj);
  kontrol("Enter sonrası kutu temizlenir", (await kutu.inputValue()) === "");
  await sayfa.waitForSelector(".durdur:not([hidden])", { timeout: 3000 });
  kontrol("tur sürerken Durdur görünür", true);

  // 3 parça tek metin olarak birleşir
  await sayfa.waitForFunction(() => [...document.querySelectorAll(".ak-model")].some((e) => e.textContent.includes("Merhaba, isteğini inceliyorum.")), null, { timeout: 5000 });
  kontrol("3 metin parçası birleşik görünür", true);

  // araç satırı + onay kartı
  await sayfa.waitForSelector(".ak-onay", { timeout: 5000 });
  // onay beklerken (tur kesin sürüyor) ikinci mesaj: kuyruğa alınır, "sırada" rozeti
  await kutu.fill("ikinci mesaj");
  await kutu.press("Enter");
  await sayfa.waitForSelector(".sirada-rozet", { timeout: 3000 });
  kontrol('ikinci mesaj "sırada" rozetiyle görünür', true);

  kontrol("araç satırı görünür", (await sayfa.locator(".ak-arac").count()) >= 1);
  kontrol("onay kartında 3 düğme", (await sayfa.locator(".ak-onay [data-karar]").count()) === 3);
  await sayfa.click('.ak-onay [data-karar="izin"]');
  await sayfa.waitForSelector(".ak-onay.cevaplandi", { timeout: 3000 });
  kontrol("onay sonrası düğmeler kilitli", (await sayfa.locator(".ak-onay [data-karar]:not([disabled])").count()) === 0);
  kontrol("seçilen karar yazılır", (await sayfa.locator(".ak-onay .onay-sonuc").textContent()) === "İzin verildi");

  // araç satırı tıklayınca ayrıntı + sağ panel Değişiklikler olayı
  await sayfa.evaluate(() => { window.__degAcildi = null; window.addEventListener("isci:degisiklik-ac", (e) => { window.__degAcildi = e.detail.yol; }); });
  await sayfa.locator('.ak-arac[data-kimlik]:has(.arac-ozet:text("merhaba.txt"))').first().locator(".arac-ust").click();
  kontrol("yaz aracı tıklanınca değişiklik açılır", (await sayfa.evaluate(() => window.__degAcildi)) === "merhaba.txt");

  // iki tur da biter
  await sayfa.waitForFunction(() => document.querySelectorAll(".tur-ayraci").length >= 2, null, { timeout: 8000 });
  kontrol("tur ayraçları (iki tur)", true);
  kontrol('"sırada" rozeti tur başlayınca kalkar', (await sayfa.locator(".sirada-rozet").count()) === 0);
  kontrol("tur bitince Durdur gizlenir", await sayfa.locator(".durdur").isHidden());
  const ayrac = await sayfa.locator(".tur-ayraci-metin").first().textContent();
  kontrol("ayraçta durum ve kullanım", /Tamam/.test(ayrac) && /1\.840 girdi/.test(ayrac), ayrac);

  // XSS: ham HTML metin olarak görünür
  await sayfa.evaluate((o) => {
    window.__alici(JSON.stringify({ olay: "oturum.olay", veri: { oturum: o, olay: { tur: "metin_parca", metin: "# Başlık\n\n<img src=x onerror=alert(1)> ve **kalın** ve [bağ](https://example.com) ve [kötü](javascript:alert(2))\n\n- bir\n- iki\n\n```\n<script>alert(3)</script>\n```" } } }));
    window.__alici(JSON.stringify({ olay: "oturum.olay", veri: { oturum: o, olay: { tur: "tur_bitti", durum: "tamam" } } }));
  }, oturum);
  await sayfa.waitForFunction(() => document.querySelector(".ak-model:last-of-type, .ak-model") && [...document.querySelectorAll(".ak-model")].some((e) => e.textContent.includes("onerror")), null, { timeout: 3000 });
  const son = sayfa.locator(".ak-model", { hasText: "onerror" }).last();
  kontrol("<img onerror> metin olarak görünür", (await son.textContent()).includes("<img src=x onerror=alert(1)>"));
  kontrol("akışta img/script öğesi oluşmaz", (await sayfa.locator(".akis img, .akis script").count()) === 0);
  kontrol("alert tetiklenmez", diyaloglar.length === 0, JSON.stringify(diyaloglar));
  kontrol("markdown: başlık, liste, kod, kalın, bağlantı", (await son.locator("h2").count()) === 1 && (await son.locator("li").count()) === 2
    && (await son.locator("pre code").count()) === 1 && (await son.locator("strong").count()) === 1 && (await son.locator('a[href="https://example.com/"]').count()) === 1);
  kontrol("javascript: bağlantısı çizilmez", (await son.locator('a[href^="javascript"]').count()) === 0);

  // hata satırı: giriş gerekli → yönlendirme düğmesi
  await sayfa.evaluate((o) => {
    window.__alici(JSON.stringify({ olay: "oturum.olay", veri: { oturum: o, olay: { tur: "hata", mesaj: "Claude girişi yok", hata_turu: "giris" } } }));
  }, oturum);
  await sayfa.waitForSelector(".ak-hata .hata-git", { timeout: 3000 });
  kontrol("giriş hatasında Modeller ekranına git düğmesi", true);
  await sayfa.click(".ak-hata .hata-git");
  await sayfa.waitForFunction(() => location.hash === "#ayarlar", null, { timeout: 3000 });
  kontrol("düğme Modeller/Ayarlar ekranına götürür", true);
  await sayfa.goBack().catch(() => {});
  await sayfa.evaluate(() => window.isciGit("sohbet"));
  await sayfa.waitForSelector(".sohbet-girdi", { timeout: 3000 });

  // mod anahtarı + Otonom uyarısı (bir kez)
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  await sayfa.click('.mod-dugme[data-mod="otonom"]');
  await sayfa.waitForSelector('[data-uyari="otonom"]', { timeout: 3000 });
  kontrol("Otonom seçilince uyarı çıkar", /sormadan çalışır/.test(await sayfa.locator('[data-uyari="otonom"]').textContent()));
  kontrol("Otonom seçili", (await sayfa.locator(".mod-dugme.secili").textContent()) === "Otonom");
  await sayfa.click('.mod-dugme[data-mod="plan"]');
  await sayfa.click('.mod-dugme[data-mod="otonom"]');
  kontrol("uyarı yalnız bir kez", (await sayfa.locator('[data-uyari="otonom"]').count()) === 1);

  // geçmiş yeniden çizilir: yeni sohbet aç, sonra eskisini listeden aç
  await sayfa.click(".sohbet-ust .dugme.birincil");
  await sayfa.waitForFunction((o) => document.querySelector(".sohbet")?.dataset.oturum !== o, oturum, { timeout: 3000 });
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  kontrol("yeni sohbet boş başlar", (await sayfa.locator(".akis .ak-oge").count()) === 0);
  await sayfa.click(".sohbet-ust .sohbet-liste-sarmal > .dugme");
  await sayfa.click(`.sohbet-liste [data-oturum="${oturum}"]`);
  await sayfa.waitForFunction((o) => document.querySelector(".sohbet")?.dataset.oturum === o && document.querySelectorAll(".tur-ayraci").length >= 2, oturum, { timeout: 5000 });
  const gecmis = await sayfa.evaluate(() => ({
    kullanici: [...document.querySelectorAll(".kullanici-metin")].map((e) => e.textContent),
    onaylarKilitli: [...document.querySelectorAll(".ak-onay")].every((e) => e.classList.contains("cevaplandi")),
    model: !![...document.querySelectorAll(".ak-model")].some((e) => e.textContent.includes("merhaba.txt oluşturuldu")),
  }));
  kontrol("geçmiş: kullanıcı mesajları çizilir", gecmis.kullanici.includes("merhaba.txt dosyasını oluştur İş 🎬") && gecmis.kullanici.includes("ikinci mesaj"), JSON.stringify(gecmis));
  kontrol("geçmiş: onay kartı kilitli, yanıt metni var", gecmis.onaylarKilitli && gecmis.model, JSON.stringify(gecmis));

  await sayfa.screenshot({ path: path.join(cikti, "sohbet.png") });
  kontrol("konsolda hata yok", hatalar.length === 0, hatalar.join(" | "));
} finally {
  await tarayici.close();
  sunucu.close();
}
console.log(basarisiz ? `\n${basarisiz} kontrol BAŞARISIZ` : "\nsohbet duman testi GEÇTİ");
process.exit(basarisiz ? 1 : 0);
