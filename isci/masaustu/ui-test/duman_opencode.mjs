// OpenCode sağlayıcısı UI duman testi: sohbetteki model seçicide OpenCode, OpenCode modeli seçicisi (GLM-5.3 varsayılan),
// alt model değişimi oturum.model'e alt_model ile gider, başka modele geçince gizlenir; "@" menüsünde OpenCode ve hızlı alt ajan.
// Kullanım: node isci/masaustu/ui-test/duman_opencode.mjs
import path from "node:path";
import { baslat, cikti } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
const cagrilar = () => sayfa.evaluate(() => window.__MOCK_MODEL_CAGRILARI__ || []);
try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  const secenekler = await sayfa.locator(".model-secici option").evaluateAll((l) => l.map((o) => [o.value, o.textContent]));
  kontrol("model seçicide OpenCode var", secenekler.some(([v, a]) => v === "opencode" && a === "OpenCode"), JSON.stringify(secenekler));
  kontrol("claude seçiliyken OpenCode modeli seçicisi gizli", await sayfa.locator(".alt-model-secici").isHidden());

  await sayfa.locator(".model-secici").selectOption("opencode");
  await sayfa.waitForSelector(".alt-model-secici:not([hidden]) option", { state: "attached", timeout: 5000 });
  const alt = await sayfa.locator(".alt-model-secici option").evaluateAll((l) => l.map((o) => ({ v: o.value, a: o.textContent, s: o.selected })));
  kontrol("OpenCode modelleri: 6 seçenek", alt.length === 6, JSON.stringify(alt));
  kontrol("varsayılan GLM-5.3 seçili", alt[0]?.v === "opencode-go/glm-5.3" && alt[0].s && /GLM-5\.3/.test(alt[0].a));
  kontrol("Kimi K3.1 Pro ve DeepSeek V4.1 Flash listede", alt.some((o) => o.v === "opencode-go/kimi-k3.1-pro") && alt.some((o) => o.v === "opencode-go/deepseek-v4.1-flash"));
  kontrol("sağlayıcı geçişi alt modelsiz gider", JSON.stringify((await cagrilar()).at(-1)) === JSON.stringify({ oturum: await sayfa.evaluate(() => document.querySelector(".sohbet").dataset.oturum), model: "opencode", alt_model: null }));

  await sayfa.locator(".alt-model-secici").selectOption("opencode-go/kimi-k3.1-pro");
  await sayfa.waitForFunction(() => (window.__MOCK_MODEL_CAGRILARI__ || []).some((c) => c.alt_model === "opencode-go/kimi-k3.1-pro"), null, { timeout: 3000 });
  const son = (await cagrilar()).at(-1);
  kontrol("alt model değişimi oturum.model'e alt_model ile gider", son.model === "opencode" && son.alt_model === "opencode-go/kimi-k3.1-pro", JSON.stringify(son));
  const liste = await sayfa.evaluate(async () => { const { istek } = await import("/js/servis.js"); return istek("oturum.liste", { is: "is-1a2b3c4d" }); });
  kontrol("oturum metası alt modeli taşır", liste.some((o) => o.model === "opencode" && o.alt_model === "opencode-go/kimi-k3.1-pro"));
  await sayfa.screenshot({ path: path.join(cikti, "opencode-sohbet.png") });

  await sayfa.locator(".model-secici").selectOption("claude");
  await sayfa.waitForFunction(() => document.querySelector(".alt-model-secici")?.hidden === true, null, { timeout: 3000 });
  kontrol("başka modele geçince OpenCode modeli seçicisi gizlenir", true);

  // ---- "@" menüsü: OpenCode ve hızlı alt ajan
  await sayfa.locator(".sohbet-girdi").fill("@");
  await sayfa.locator(".sohbet-girdi").dispatchEvent("input");
  await sayfa.waitForTimeout(300);
  const menu = await sayfa.evaluate(() => document.body.innerText);
  kontrol("@ menüsünde OpenCode ve Hızlı alt ajan", /OpenCode/.test(menu) && /Hızlı alt ajan/.test(menu));
  kontrol("konsol hatası yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("beklenmeyen hata yok", false, String(e?.stack || e));
  await sayfa.screenshot({ path: path.join(cikti, "opencode-hata.png") }).catch(() => {});
}
await t.bitir("duman_opencode");
