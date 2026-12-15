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
  kontrol("yan menüde 3 kota göstergesi", kotalar.length === 3, JSON.stringify(kotalar));
  const sonra = async () => (await sayfa.locator('.kota-oge[data-arac="agy"] .kota-yuzde').textContent());
  kontrol('Gemini kotası "?" (gri)', (await sonra()) === "?" && kotalar.find((k) => k.arac === "agy")?.sinif.includes("bilinmiyor"));
  kontrol("Claude yeşil (kalan 59)", kotalar.find((k) => k.arac === "claude")?.sinif.includes("iyi"));
  kontrol("Codex sarı (kalan 45)", kotalar.find((k) => k.arac === "codex")?.sinif.includes("orta"));

  // ---- yan menü: üstteki seçici yok, bölümler var
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  kontrol("üst barda iş seçici (#is-secici) kalmadı", (await sayfa.locator("#is-secici").count()) === 0);
  kontrol('yan menüde agy satırı "Gemini (agy)" (data-arac="agy")', (await sayfa.locator('#sol .yan-kota .kota-oge[data-arac="agy"] .kota-ad').textContent()) === "Gemini (agy)");
  kontrol("üst barda kota göstergesi yok, yan menüde 3 tane", (await sayfa.locator("#ust-bar .kota-oge").count()) === 0 && (await sayfa.locator("#sol .yan-kota .kota-oge").count()) === 3);
  await sayfa.waitForFunction(() => document.querySelectorAll("#sol-son .yan-son").length >= 6, null, { timeout: 5000 }); // oturumlar işlere göre yüklenir
  const etiketler = await sayfa.locator("#sol .yan-etiket").allTextContents();
  kontrol("bölüm başlıkları: Bölümler, Son kullanılanlar", etiketler.includes("Bölümler") && etiketler.includes("Son kullanılanlar") && !etiketler.includes("Sabitlenmiş"), JSON.stringify(etiketler));
  const gruplar = await sayfa.locator("#sol .yan-grup-baslik").evaluateAll((l) => l.map((e) => e.querySelector(".etiket").textContent + ":" + e.querySelector(".say").textContent));
  kontrol("gruplar: Kod projeleri (1), Üretim alanları (1)", gruplar.join("|") === "Kod projeleri:1|Üretim alanları:1", JSON.stringify(gruplar));
  const isAdlari = await sayfa.locator("#sol .sol-is .etiket").allTextContents();
  kontrol("iş satırları servis verisiyle dolu", isAdlari.length === 2 && isAdlari.some((a) => a.includes("Kanal İşleri 🎬")), JSON.stringify(isAdlari));
  kontrol("Fatura API kod, Kanal İşleri üretim grubunda",
    (await sayfa.locator('#sol .sol-is[data-bolum="kod"] .etiket').allTextContents()).join() === "Fatura API"
    && (await sayfa.locator('#sol .sol-is[data-bolum="uretim"] .etiket').allTextContents()).join().includes("Kanal İşleri"));
  kontrol("türe göre ayrı simge (kod ve üretim)", (await sayfa.locator("#sol .tur-glyph.kod").count()) === 1 && (await sayfa.locator("#sol .tur-glyph.uretim").count()) === 1);
  const genelMenu = await sayfa.locator("#gezinme li:not(.kayitli) .yan-genel .etiket").allTextContents();
  kontrol("alt grupta genel ekranlar", genelMenu.join("|") === "İşler (arka plan)|Ajanlar|Entegrasyon|Ayarlar", genelMenu.join("|"));
  const sonlar = await sayfa.locator("#sol-son .yan-son").count();
  kontrol("Son kullanılanlar işler arası oturumları listeler", sonlar >= 6, String(sonlar));

  // grup daraltma
  await sayfa.click('#sol .yan-grup-baslik[data-grup="kod"]');
  kontrol("Kod projeleri grubu daralır", (await sayfa.locator('#sol .sol-is[data-bolum="kod"]').count()) === 0);
  await sayfa.click('#sol .yan-grup-baslik[data-grup="kod"]');
  kontrol("Kod projeleri grubu açılır", (await sayfa.locator('#sol .sol-is[data-bolum="kod"]').count()) === 1);

  // iş seçimi (yan menüden) ve aktif işaret
  await sayfa.locator('#sol .sol-is[data-bolum="kod"]').click();
  kontrol("iş seçimi aktif işareti", (await sayfa.locator('#sol .sol-is[aria-current="true"] .etiket').textContent()) === "Fatura API");
  kontrol("sohbet başlığı etkin işi gösterir", (await sayfa.locator(".sohbet-baslik .sohbet-is-ad").textContent()) === "Fatura API");

  // Yeni iş ›: Kod projesi / Üretim alanı menüsü
  await sayfa.click("#yeni-is-ok");
  const turMenu = await sayfa.locator(".acilir-menu .menu-oge").allTextContents();
  kontrol("Yeni iş menüsü: Kod projesi, Üretim alanı", turMenu.join("|") === "Kod projesi|Üretim alanı", turMenu.join("|"));
  await sayfa.keyboard.press("Escape");
  kontrol("Esc menüyü kapatır", (await sayfa.locator(".acilir-menu").count()) === 0);

  // sabitleme: menü, bölüm değişimi ve kalıcılık
  const kodKimlik = await sayfa.locator('#sol .sol-is[data-bolum="kod"]').getAttribute("data-is");
  const satirMenusu = async (kimlik) => {
    await sayfa.locator(`#sol .sol-is[data-is="${kimlik}"]`).hover();
    await sayfa.locator(`#sol .yan-satir:has(.sol-is[data-is="${kimlik}"]) .yan-cok`).click();
    return sayfa.locator(".acilir-menu .menu-oge").allTextContents();
  };
  const oge1 = await satirMenusu(kodKimlik);
  kontrol("iş menüsü: Sabitle, Klasörü aç, Bağlamı göster, Kaldır", oge1.join("|") === "Sabitle|Klasörü aç|Bağlamı göster|Kaldır", oge1.join("|"));
  await sayfa.click('.acilir-menu .menu-oge:has-text("Sabitle")');
  await sayfa.waitForSelector("#sol-sabit .sol-is");
  kontrol("sabitlenen iş Sabitlenmiş bölümüne taşınır", (await sayfa.locator("#sol-sabit .sol-is .etiket").allTextContents()).join() === "Fatura API");
  kontrol("sabitlenen iş Kod projeleri grubundan çıkar (grup boşalınca kalkar)", (await sayfa.locator('#sol .yan-grup[data-grup="kod"]').count()) === 0);
  kontrol("sabit liste localStorage'da (isci.sabitIsler)", (await sayfa.evaluate(() => localStorage.getItem("isci.sabitIsler"))) === JSON.stringify([kodKimlik]));
  kontrol("sabitlenen satır da aktif işaretli", (await sayfa.locator('#sol-sabit .sol-is[aria-current="true"]').count()) === 1);
  await sayfa.reload();
  await sayfa.waitForSelector("#sol-sabit .sol-is", { timeout: 5000 });
  kontrol("sabit kalıcıdır (yeniden yüklemeden sonra)", (await sayfa.locator("#sol-sabit .sol-is .etiket").allTextContents()).join() === "Fatura API");
  const oge2 = await satirMenusu(kodKimlik);
  kontrol("sabitliyken menüde Sabitlemeyi kaldır", oge2[0] === "Sabitlemeyi kaldır", oge2.join("|"));
  await sayfa.click('.acilir-menu .menu-oge:has-text("Sabitlemeyi kaldır")');
  await sayfa.waitForSelector('#sol .yan-grup[data-grup="kod"]');
  kontrol("sabitleme kaldırılınca iş gruba döner", (await sayfa.locator("#sol-sabit").count()) === 0 && (await sayfa.evaluate(() => localStorage.getItem("isci.sabitIsler"))) === "[]");

  // Kaldır: onay ister; vazgeçilince iş yerinde kalır
  await satirMenusu(kodKimlik);
  await sayfa.click('.acilir-menu .menu-oge:has-text("Kaldır")');
  await sayfa.waitForSelector(".pencere .tehlike-dolu", { timeout: 3000 });
  kontrol("Kaldır önce onay sorar", /kaldırılsın mı/.test(await sayfa.locator(".pencere h2").textContent()));
  await sayfa.keyboard.press("Escape");
  await sayfa.waitForFunction(() => !document.querySelector(".pencere"));
  kontrol("onay verilmezse iş silinmez", (await sayfa.locator('#sol .sol-is[data-bolum="kod"]').count()) === 1);

  // ---- Konular: durum grupları, sayaç, Bitti kapalı, arama
  await sayfa.locator('#sol .sol-is[data-bolum="kod"]').click();
  await sayfa.waitForSelector("#sag .konu-grup", { timeout: 5000 });
  await sayfa.waitForFunction(() => document.querySelectorAll("#sag .konu-ozet").length >= 2, null, { timeout: 5000 });
  const konuGruplari = await sayfa.locator("#sag .konu-grup-baslik").evaluateAll((l) => l.map((e) => e.querySelector(".etiket").textContent + ":" + e.querySelector(".chip").textContent));
  kontrol("Konular grupları: Yarıda 1, Boşta 1, Bitti 2 (sırayla)", konuGruplari.join("|") === "Yarıda:1|Boşta:1|Bitti:2", konuGruplari.join("|"));
  kontrol("Bitti varsayılan kapalı", (await sayfa.locator('#sag .konu-grup[data-grup="bitti"] .konu-satir').count()) === 0);
  kontrol("Yarıda satırı: başlık + son metin özeti",
    /Fatura PDF dışa aktarımı/.test(await sayfa.locator('#sag .konu-satir[data-grup="yarida"] .konu-baslik').textContent())
    && /PDF şablonunu hazırladım/.test(await sayfa.locator('#sag .konu-satir[data-grup="yarida"] .konu-ozet').textContent()));
  kontrol("satırda durum simgesi ve göreli zaman", (await sayfa.locator('#sag .konu-satir[data-grup="yarida"] .durum-simge').count()) === 1
    && /20 dk/.test(await sayfa.locator('#sag .konu-satir[data-grup="yarida"] .konu-zaman').textContent()));
  await sayfa.click('#sag .konu-grup-baslik[data-grup="bitti"]');
  kontrol("Bitti açılınca 2 konu görünür", (await sayfa.locator('#sag .konu-grup[data-grup="bitti"] .konu-satir').count()) === 2);
  await sayfa.fill("#sag .konu-ara-girdi", "KDV");
  kontrol("arama konuları süzer", (await sayfa.locator("#sag .konu-satir").count()) === 1 && /KDV/.test(await sayfa.locator("#sag .konu-baslik").textContent()));
  await sayfa.fill("#sag .konu-ara-girdi", "yokboyle");
  kontrol("eşleşme yoksa boş durum", /eşleşen konu yok/.test(await sayfa.locator("#sag .konu-liste").textContent()));
  await sayfa.fill("#sag .konu-ara-girdi", "");
  await sayfa.click('#sag .konu-grup-baslik[data-grup="bitti"]');
  await sayfa.click('#sag .konu-satir[data-grup="yarida"]');
  await sayfa.waitForSelector(".sohbet[data-oturum]", { timeout: 5000 });
  kontrol("Konular satırı oturumu sohbette açar", /Fatura PDF dışa aktarımı/.test(await sayfa.locator(".sohbet-oturum-ad").textContent()));
  kontrol("açılan konu satırı seçili işaretli", (await sayfa.locator('#sag .konu-satir[aria-current="true"]').count()) === 1);

  // ---- Bağlam sekmesi: kurallar ve iş bilgisi
  await sayfa.click('#sag .sag-sekme-seridi [data-sekme="baglam"]');
  await sayfa.waitForSelector("#sag .kural-metin", { timeout: 5000 });
  kontrol("Bağlam: kurallar dosya.oku ile gelir", /Decimal/.test(await sayfa.locator("#sag .kural-metin").textContent()));
  kontrol("Bağlam: bellek notları listelenir", (await sayfa.locator("#sag .bellek-oge").count()) === 2);
  kontrol("Bağlam: test komutu görünür", /npm test/.test(await sayfa.locator("#sag .baglam").textContent()));
  await sayfa.click('#sag .sag-sekme-seridi [data-sekme="konular"]');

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
  // ---- ekran görüntüleri: açık ve koyu tema, deviceScaleFactor 1 (ui-test/cikti/, git'te yok)
  for (const sema of ["light", "dark"]) {
    const baglam = await tarayici.newContext({ viewport: { width: 1360, height: 820 }, deviceScaleFactor: 1, colorScheme: sema });
    const g = await baglam.newPage();
    const gHata = [];
    g.on("console", (m) => { if (m.type() === "error") gHata.push(m.text()); });
    g.on("pageerror", (e) => gHata.push(String(e)));
    await g.goto(adres);
    await g.waitForFunction(() => document.querySelectorAll("#sol-son .yan-son").length >= 6, null, { timeout: 5000 });
    const foto = (ad) => g.screenshot({ path: path.join(cikti, `yerlesim-${ad}-${sema}.png`) });
    // Fatura API sabitlenir, sohbet açılır, onay beklenir
    const kod = await g.locator('#sol .sol-is[data-bolum="kod"]').getAttribute("data-is");
    await g.locator(`#sol .sol-is[data-is="${kod}"]`).hover();
    await g.locator(`#sol .yan-satir:has(.sol-is[data-is="${kod}"]) .yan-cok`).click();
    await g.click('.acilir-menu .menu-oge:has-text("Sabitle")');
    await g.locator('#sol-sabit .sol-is').click();
    await g.click("#yeni-sohbet");
    await g.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
    await g.click('.mod-dugme[data-mod="onayli"]');
    // sahte servis yanıtları rastgele gecikir: mod isteği gönderimden önce işlensin (yarış testin değil mock'un)
    await g.waitForFunction(() => window.sahteServis.oturumlar.get(document.querySelector(".sohbet").dataset.oturum)?.mod === "onayli", null, { timeout: 3000 });
    await g.fill(".sohbet-girdi", "merhaba.txt dosyasını oluştur");
    await g.press(".sohbet-girdi", "Enter");
    await g.waitForSelector(".ak-onay", { timeout: 6000 });
    await g.waitForSelector('#sag .konu-grup[data-grup="bekleyen"]', { timeout: 3000 });
    await g.mouse.move(700, 700);
    await foto("sohbet");
    // iş menüsü açık
    await g.locator('#sol .sol-is[data-bolum="uretim"]').hover();
    await g.locator('#sol .yan-satir:has(.sol-is[data-bolum="uretim"]) .yan-cok').click();
    await g.waitForTimeout(250); // açılış animasyonu
    await foto("menu");
    await g.keyboard.press("Escape");
    // üretim işi: Yapıtlar + Konular
    await g.locator('#sol .sol-is[data-bolum="uretim"]').click();
    await g.waitForSelector("#sag .yapit-kart img", { timeout: 5000 });
    await g.click('#sag .konu-grup-baslik[data-grup="bitti"]');
    await g.mouse.move(700, 700);
    await foto("uretim");
    // Bağlam
    await g.click('#sag .sag-sekme-seridi [data-sekme="baglam"]');
    await g.waitForSelector("#sag .kural-metin", { timeout: 5000 });
    await foto("baglam");
    // daraltılmış yan menü
    await g.click("#yan-daralt");
    await g.waitForSelector("#sol-ac", { state: "visible" });
    kontrol(`yan menü daralınca orta alan genişler (${sema})`, (await g.locator("#orta").boundingBox()).x < 8 && (await g.locator("#sol").isVisible()) === false);
    await foto("daralmis");
    kontrol(`ekran görüntüleri alındı (${sema}), konsolda hata yok`, gHata.length === 0, gHata.join(" | "));
    await baglam.close();
  }

  kontrol("konsolda hata yok", hatalar.length === 0, hatalar.join(" | "));
} finally {
  await tarayici.close();
  sunucu.close();
}
console.log(basarisiz ? `\n${basarisiz} kontrol BAŞARISIZ` : "\nduman testi GEÇTİ");
process.exit(basarisiz ? 1 : 0);
