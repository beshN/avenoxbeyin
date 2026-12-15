// Faz 2 Task 10: Modeller ekranı duman testi (kartlar, giriş rozetleri, sürüm uyarısı, kota, "Giriş yap" -> terminalde_ac).
// Kullanım: node isci/masaustu/ui-test/duman_modeller.mjs
import path from "node:path";
import { baslat, cikti } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
const bekleDurum = (n) => sayfa.waitForFunction((n) => window.__MOCK_MODELLER__.durumCagri >= n, n, { timeout: 5000 });
try {
  await sayfa.waitForSelector("#gezinme", { timeout: 5000 });
  // ---- menü ve ekran
  await sayfa.waitForSelector('#gezinme a[data-ekran="modeller"]', { timeout: 3000 });
  kontrol("GENEL grubunda Modeller menüsü var", await sayfa.locator('#gezinme a[data-ekran="modeller"]').count() === 1);
  await sayfa.locator('#gezinme a[data-ekran="modeller"]').click();
  await sayfa.waitForSelector('.model-kart[data-model="claude"]', { timeout: 5000 });
  kontrol("başlık Modeller", (await sayfa.locator("#ust-baslik").textContent()) === "Modeller");
  kontrol("dört model kartı (OpenCode dahil)", await sayfa.locator(".model-kart").count() === 4);

  const kart = (m) => sayfa.locator(`.model-kart[data-model="${m}"]`);
  // ---- claude: girişli, sürüm uyumlu, iki kota penceresi
  kontrol("claude: giriş rozeti 'Giriş yapıldı'", (await kart("claude").locator(".model-giris").textContent()).includes("Giriş yapıldı"));
  kontrol("claude: sürüm görünür", (await kart("claude").textContent()).includes("2.1.347"));
  kontrol("claude: sürüm uyarısı yok", await kart("claude").locator(".model-surum-uyari").count() === 0);
  kontrol("claude: 5 saatlik ve haftalık kota", await kart("claude").locator(".model-kota-satir").count() === 2);
  const claudeKota = await kart("claude").locator(".model-kota").textContent();
  kontrol("claude: kalan yüzde ve sıfırlanma", claudeKota.includes("%68") && claudeKota.includes("%59") && /sıfırlanma/i.test(claudeKota), claudeKota);
  kontrol("claude: Giriş yap ikincil (girişli)", await kart("claude").locator(".model-giris-dugme.birincil").count() === 0);

  // ---- codex: giriş yok + sürüm uyumsuz
  kontrol("codex: giriş rozeti 'Giriş yapılmamış'", (await kart("codex").locator(".model-giris").textContent()).includes("Giriş yapılmamış"));
  const uyari = await kart("codex").locator(".model-surum-uyari").textContent();
  kontrol("codex: sürüm uyarısı doğrulanan sürümü söyler", uyari.includes("0.177.4"), uyari);
  kontrol("codex: kota bilinmiyor", (await kart("codex").locator(".model-kota").textContent()).includes("bilinmiyor"));
  kontrol("codex: Giriş yap birincil", await kart("codex").locator(".model-giris-dugme.birincil").count() === 1);

  // ---- agy: kota okunamaz
  kontrol("agy: 'kota okunamaz'", /kota okunamaz/i.test(await kart("agy").locator(".model-kota").textContent()));

  // ---- opencode: anahtar alanı (maskeli), model listesi, giriş düğmesi yok
  kontrol("opencode: 'Anahtar gerekli' rozeti", (await kart("opencode").locator(".model-giris").textContent()).includes("Anahtar gerekli"));
  kontrol("opencode: Giriş yap düğmesi yok", await kart("opencode").locator(".model-giris-dugme").count() === 0);
  kontrol("opencode: anahtar alanı maskeli", (await kart("opencode").locator(".model-anahtar-girdi").getAttribute("type")) === "password");
  kontrol("opencode: 'kayıtlı değil'", (await kart("opencode").locator(".model-anahtar-durum").textContent()).includes("kayıtlı değil"));
  const altAdlar = await kart("opencode").locator(".model-alt-liste li strong").allTextContents();
  kontrol("opencode: 6 model, GLM-5.3 ilk (varsayılan)", altAdlar.length === 6 && altAdlar[0] === "GLM-5.3"
    && /varsayılan/i.test(await kart("opencode").locator(".model-alt-liste li").first().textContent()), altAdlar.join(","));
  kontrol("opencode: kota okunamaz", /kota okunamaz/i.test(await kart("opencode").locator(".model-kota").textContent()));
  kontrol("opencode: Sil kilitli (kayıt yok)", await kart("opencode").locator(".model-anahtar-sil").isDisabled());
  const sahteAnahtar = "oc_sk_" + "duman".repeat(6);
  await kart("opencode").locator(".model-anahtar-girdi").fill(sahteAnahtar);
  const onceAnahtar = await sayfa.evaluate(() => window.__MOCK_MODELLER__.durumCagri);
  await kart("opencode").locator(".model-anahtar-kaydet").click();
  await bekleDurum(onceAnahtar + 1);
  await sayfa.waitForFunction(() => /kayıtlı/.test(document.querySelector('.model-kart[data-model="opencode"] .model-anahtar-durum')?.textContent || "")
    && !/değil/.test(document.querySelector('.model-kart[data-model="opencode"] .model-anahtar-durum')?.textContent || ""), null, { timeout: 5000 });
  kontrol("opencode: kaydet -> 'kayıtlı' ve 'Anahtar hazır'", (await kart("opencode").locator(".model-giris").textContent()).includes("Anahtar hazır"));
  kontrol("opencode: anahtar sayfada geri gösterilmez", !(await sayfa.content()).includes(sahteAnahtar)
    && (await kart("opencode").locator(".model-anahtar-girdi").inputValue()) === "");
  await kart("opencode").locator(".model-anahtar-sil").click();
  await sayfa.waitForFunction(() => /kayıtlı değil/.test(document.querySelector('.model-kart[data-model="opencode"] .model-anahtar-durum')?.textContent || ""), null, { timeout: 5000 });
  kontrol("opencode: Sil -> 'kayıtlı değil'", true);
  await sayfa.evaluate(() => document.getElementById("tostlar").replaceChildren());

  // ---- Giriş yap -> modeller.giris -> terminalde_ac(argv)
  await sayfa.evaluate(() => {
    window.__invokeKayit = [];
    const c = window.__TAURI__.core; const asil = c.invoke;
    c.invoke = (k, v) => { window.__invokeKayit.push([k, v]); return asil(k, v); };
  });
  await kart("codex").locator(".model-giris-dugme").click();
  await sayfa.waitForFunction(() => window.__invokeKayit.some(([k]) => k === "terminalde_ac"), null, { timeout: 5000 });
  const cagri = await sayfa.evaluate(() => window.__invokeKayit.find(([k]) => k === "terminalde_ac"));
  kontrol("terminalde_ac codex argv ile çağrıldı", JSON.stringify(cagri[1]) === JSON.stringify({ komut: ["codex", "login"] }), JSON.stringify(cagri));
  kontrol("giriş isteği servise gitti", await sayfa.evaluate(() => window.__MOCK_MODELLER__.giris.join()) === "codex");
  await sayfa.waitForSelector(".tost", { timeout: 3000 });
  kontrol("terminal açıldı bildirimi", (await sayfa.locator("#tostlar").textContent()).includes("Terminal"));

  // ---- Yeniden denetle: giriş yapıldıktan sonra rozet güncellenir
  const onceki = await sayfa.evaluate(() => window.__MOCK_MODELLER__.durumCagri);
  await sayfa.evaluate(() => { window.__MOCK_MODELLER__.modeller.codex.giris = true; });
  await sayfa.getByRole("button", { name: /Yeniden denetle/ }).click();
  await bekleDurum(onceki + 1);
  await sayfa.waitForFunction(() => document.querySelector('.model-kart[data-model="codex"] .model-giris')?.textContent.includes("Giriş yapıldı"), null, { timeout: 5000 });
  kontrol("yeniden denetle: codex artık girişli", true);

  // ---- pencereye dönünce (giriş denemesi sonrası) kendiliğinden yeniden denetler
  const once2 = await sayfa.evaluate(() => window.__MOCK_MODELLER__.durumCagri);
  await kart("agy").locator(".model-giris-dugme").click();
  await sayfa.waitForFunction(() => window.__MOCK_MODELLER__.giris.length >= 2, null, { timeout: 4000 });
  await sayfa.evaluate(() => window.dispatchEvent(new Event("focus")));
  await bekleDurum(once2 + 1);
  kontrol("pencere odağı dönünce yeniden denetlendi", true);

  // ---- terminal açılamazsa komut metni gösterilir
  await sayfa.evaluate(() => { const c = window.__TAURI__.core; const asil = c.invoke; c.invoke = (k, v) => (k === "terminalde_ac" ? Promise.reject(new Error("Terminal uygulaması bulunamadı.")) : asil(k, v)); });
  await kart("claude").locator(".model-giris-dugme").click();
  await sayfa.waitForSelector('.model-kart[data-model="claude"] .model-komut', { timeout: 3000 });
  kontrol("terminal açılamazsa komut elle çalıştırılmak üzere gösterilir",
    (await kart("claude").locator(".model-komut").textContent()).includes("claude auth login --claudeai"));

  // ---- kurulu değil
  await sayfa.evaluate(() => { const m = window.__MOCK_MODELLER__.modeller.agy; m.kurulu = false; m.surum = null; m.surum_uyumlu = null; m.giris = null; m.kota = "bilinmiyor"; });
  await sayfa.getByRole("button", { name: /Yeniden denetle/ }).click();
  await sayfa.waitForFunction(() => /Kurulu değil/.test(document.querySelector('.model-kart[data-model="agy"] .model-giris')?.textContent || ""), null, { timeout: 5000 });
  kontrol("kurulu değil: rozet ve düğme kilitli", await kart("agy").locator(".model-giris-dugme").isDisabled());

  // ---- servis hatası: boş durum + yeniden dene (hata penceresi yok)
  await sayfa.evaluate(() => { window.__MOCK_MODELLER__.hata = "Servis yanıt vermedi."; });
  await sayfa.getByRole("button", { name: /Yeniden denetle/ }).click();
  await sayfa.waitForSelector(".modeller-hata", { timeout: 5000 });
  kontrol("hata durumunda açıklama ve yeniden dene", (await sayfa.locator(".modeller-hata").textContent()).includes("Servis yanıt vermedi"));
  await sayfa.evaluate(() => { window.__MOCK_MODELLER__.hata = null; });
  await sayfa.locator(".modeller-hata button").click();
  await sayfa.waitForSelector(".model-kart", { timeout: 5000 });
  kontrol("yeniden deneyince kartlar döner", await sayfa.locator(".model-kart").count() === 4);

  // ---- ekran görüntüleri (açık / koyu)
  await sayfa.evaluate(() => {
    const m = window.__MOCK_MODELLER__.modeller;
    m.agy = { kurulu: true, surum: "1.5.30", dogrulanan_surum: "1.5.30", surum_uyumlu: true, giris: true, giris_notu: null, kota: "bilinmiyor", giris_komutu: ["agy", "login"] };
    m.codex.giris = false; m.codex.giris_notu = "Abonelik girişi yok (API anahtarı); ChatGPT aboneliğinizle giriş yapın.";
  });
  await sayfa.getByRole("button", { name: /Yeniden denetle/ }).click();
  await sayfa.waitForFunction(() => document.querySelector('.model-kart[data-model="codex"] .model-not'));
  await sayfa.setViewportSize({ width: 1360, height: 1000 });
  await sayfa.evaluate(() => document.getElementById("tostlar").replaceChildren());
  for (const [ad, sema] of [["acik", "light"], ["koyu", "dark"]]) {
    await sayfa.emulateMedia({ colorScheme: sema });
    await sayfa.waitForTimeout(250);
    await sayfa.screenshot({ path: path.join(cikti, `modeller-${ad}.png`) });
  }
  kontrol("konsol hatası yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  console.log("  FAIL beklenmeyen hata: " + (e?.stack || e));
  await sayfa.screenshot({ path: path.join(cikti, "modeller-hata.png") }).catch(() => {});
  kontrol("test beklenmedik hata verdi", false, String(e));
}
await t.bitir("Modeller duman testi");
