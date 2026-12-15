// Devir noktası UI duman testi (mock servis): model değişince geçiş noktasında katlanır "Devir noktası" kartı,
// hazırlanıyor → hazır, açılıp kapanma, "Tamamını aç" penceresi, önceki modele dönüşte "kaldığı yerden", yedek geçişi.
// Kullanım: node isci/masaustu/ui-test/duman_devir.mjs
import path from "node:path";
import { baslat, olayYay, servisIstek, cikti } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
const gonderVeBekle = async (metin) => {
  await sayfa.locator(".sohbet-girdi").fill(metin);
  await sayfa.locator(".gonder").click();
  await sayfa.waitForSelector(".durdur:not([hidden])", { timeout: 3000 });
  await sayfa.waitForSelector(".durdur", { state: "hidden", timeout: 8000 });
};
try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  const oturum = await sayfa.evaluate(() => document.querySelector(".sohbet").dataset.oturum);
  await gonderVeBekle("Giriş sayfasını anlat");

  // ---- 1) elle model geçişi: hazırlanıyor → hazır kartı, ayraç devir kimliğini taşır
  await sayfa.evaluate(() => { window.__DEVIR_GECIKME = 900; });
  await sayfa.locator(".model-secici").selectOption("codex");
  await sayfa.waitForSelector('.ak-devir[data-durum="hazirlaniyor"]', { timeout: 3000 });
  const kart = sayfa.locator(".ak-devir").first();
  kontrol("hazırlanırken kart 'hazırlanıyor' yazar ve açılamaz", (await kart.textContent()).includes("Devir noktası hazırlanıyor")
    && await kart.locator(".devir-ust").isDisabled() && await kart.locator(".devir-ust").getAttribute("aria-busy") === "true");
  await sayfa.waitForSelector('.ak-devir[data-durum="hazir"]', { timeout: 3000 });
  await sayfa.waitForSelector('.model-gecisi[data-yeni="codex"]', { timeout: 3000 });
  kontrol("tek devir kartı (hazırlanıyor kartı güncellendi)", await sayfa.locator(".ak-devir").count() === 1);
  const ust = kart.locator(".devir-ust");
  const ustMetin = (await ust.textContent()).replace(/\s*→\s*/g, " → ");
  kontrol("başlıkta geçiş ve özet etiketleri", ustMetin.includes("Devir noktası") && ustMetin.includes("Claude Code → Codex")
    && ustMetin.includes("2 dosya") && ustMetin.includes("2 açık iş") && ustMetin.includes("model özeti"), ustMetin);
  kontrol("kart katlı başlar", await ust.getAttribute("aria-expanded") === "false" && await kart.locator(".devir-govde").isHidden());

  // ---- 2) aç / kapa
  await ust.click();
  kontrol("tıklayınca açılır", await ust.getAttribute("aria-expanded") === "true" && await kart.locator(".devir-govde").isVisible());
  const govde = await kart.locator(".devir-metin").textContent();
  kontrol("devir notu: hedef, son istek, açık işler, dosyalar", govde.includes("Giriş sayfasını anlat") && govde.includes("Açık işler")
    && govde.includes("Testleri yaz") && govde.includes("index.html"), govde.slice(0, 200));
  kontrol("markdown güvenli çizildi (başlık öğesi)", await kart.locator(".devir-metin h3").count() >= 3);
  await sayfa.screenshot({ path: path.join(cikti, "devir-kart-acik.png") });
  await sayfa.emulateMedia({ colorScheme: "dark" });
  await sayfa.waitForTimeout(150);
  await sayfa.screenshot({ path: path.join(cikti, "devir-kart-koyu.png") });
  await sayfa.emulateMedia({ colorScheme: "light" });

  // ---- 3) Tamamını aç penceresi
  await kart.locator(".devir-tam").click();
  await sayfa.waitForSelector(".devir-pencere", { timeout: 3000 });
  kontrol("pencere tam devir notunu gösterir", (await sayfa.locator(".devir-pencere-metin").textContent()).includes("Model özeti"));
  await sayfa.locator("#devir-kapat").click();
  kontrol("pencere kapanır", await sayfa.locator(".devir-pencere").count() === 0);
  await ust.click();
  kontrol("ikinci tıklama katlar", await ust.getAttribute("aria-expanded") === "false" && await kart.locator(".devir-govde").isHidden());

  // ---- 4) önceki modele dönüş: "kaldığı yerden"
  await sayfa.evaluate(() => { window.__DEVIR_GECIKME = 50; });
  await gonderVeBekle("Testleri de yaz");
  await sayfa.locator(".model-secici").selectOption("claude");
  await sayfa.waitForFunction(() => document.querySelectorAll('.ak-devir[data-durum="hazir"]').length === 2, null, { timeout: 3000 });
  const ikinci = sayfa.locator(".ak-devir").nth(1);
  kontrol("geri dönüşte 'kaldığı yerden' etiketi", (await ikinci.locator(".devir-ust").textContent()).includes("kaldığı yerden"));
  await ikinci.locator(".devir-ust").click();
  kontrol("geri dönüş notu aradaki işleri listeler", (await ikinci.locator(".devir-metin").textContent()).includes("Testleri de yaz"));
  const liste = await servisIstek(sayfa, "devir.liste", { oturum });
  kontrol("devir.liste iki kayıt", liste.length === 2 && liste[1].onceki === "codex" && liste[1].yeni === "claude", JSON.stringify(liste));
  kontrol("model seçici güncel", (await sayfa.locator(".model-secici").inputValue()) === "claude");

  // ---- 5) yedek geçişi de devir kartı üretir
  await olayYay(sayfa, oturum, { tur: "yedek_oneri", kimlik: "y1", model: "claude", hata_turu: "kota", yedek: "agy", adaylar: ["agy"],
    son_istek: "", durum: "bekliyor" });
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="y1"]', { timeout: 3000 });
  await sayfa.locator('.ak-yedek[data-kimlik="y1"] button[data-karar="kabul"]').click();
  await sayfa.waitForFunction(() => document.querySelectorAll(".ak-devir").length === 3, null, { timeout: 3000 });
  kontrol("yedek geçişinde devir kartı", (await sayfa.locator(".ak-devir").nth(2).textContent()).replace(/\s*→\s*/g, " → ").includes("Claude Code → Antigravity"));

  // ---- 6) geçmişten yeniden çizim: sohbet yeniden açılınca kartlar kalır
  const olaylar = await servisIstek(sayfa, "oturum.olaylar", { oturum });
  kontrol("günlükte üç hazır devir, hazırlanıyor yazılmadı", olaylar.filter((e) => e.tur === "devir").length === 3
    && olaylar.every((e) => e.tur !== "devir" || e.durum === "hazir"));
  const hataKod = await sayfa.evaluate(async (o) => {
    const { istek } = await import("/js/servis.js");
    try { await istek("devir.oku", { oturum: o, kimlik: "dv-yok" }); return null; } catch (e) { return e.kod; }
  }, oturum);
  kontrol("bilinmeyen devir: devir_yok", hataKod === "devir_yok", String(hataKod));

  kontrol("konsolda hata yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("test beklenmedik hata verdi", false, String(e?.stack || e));
}
await t.bitir("devir duman testi");
