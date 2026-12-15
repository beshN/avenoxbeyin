// Tur içi yönlendirme ve geri sarma UI duman testi (sahte servis).
// Kullanım: node isci/masaustu/ui-test/duman_yonlendirme.mjs
import path from "node:path";
import { baslat, olayYay, cikti } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
const yonlendirmeler = () => sayfa.evaluate(() => window.__yonlendirmeler);
const geriSarmalar = () => sayfa.evaluate(() => window.__geriSarmalar);
const kutu = sayfa.locator(".sohbet-girdi");
const onayBekle = async () => {
  await sayfa.waitForSelector(".ak-onay:not(.cevaplandi)", { timeout: 5000 });
};
const turBitti = () => sayfa.waitForFunction(() => document.querySelector(".durdur")?.hidden === true, null, { timeout: 8000 });

try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator('#sol .sol-is[data-tur="kod"]').first().click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.click("#yeni-sohbet");
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  const oturum = await sayfa.locator(".sohbet").getAttribute("data-oturum");
  await sayfa.click('.mod-dugme[data-mod="onayli"]'); // onay beklerken tur kesin sürer
  await sayfa.waitForFunction((o) => window.sahteServis.oturumlar.get(o)?.mod === "onayli", oturum, { timeout: 3000 });

  // ---- 0) tur yokken: Yönlendir gizli, düğme "Gönder"
  kontrol("tur yokken Yönlendir gizli", await sayfa.locator(".yonlendir-dugme").isHidden());
  kontrol('tur yokken düğme "Gönder"', (await sayfa.locator(".gonder").textContent()) === "Gönder");

  // ---- 1) Claude (yerel): çalışan tura eklenir, tur kesilmez
  await kutu.fill("merhaba.txt dosyasını oluştur");
  await kutu.press("Enter");
  await onayBekle();
  kontrol("tur sürerken Yönlendir görünür", await sayfa.locator(".yonlendir-dugme").isVisible());
  kontrol('tur sürerken Gönder "Sıraya ekle" olur', (await sayfa.locator(".gonder").textContent()) === "Sıraya ekle");
  await kutu.fill("önce testleri yaz 🧪");
  await sayfa.click(".yonlendir-dugme");
  await sayfa.waitForSelector('.ak-kullanici.yonlendirme[data-yontem="yerel"]', { timeout: 3000 });
  const y1 = sayfa.locator(".ak-kullanici.yonlendirme").first();
  kontrol("yönlendirme akışta rozetle görünür", (await y1.locator(".yonlendirme-rozet").textContent()) === "Yönlendirme"
    && (await y1.locator(".kullanici-metin").textContent()) === "önce testleri yaz 🧪");
  kontrol("yönlendirme sıraya girmedi, tur sürüyor", (await sayfa.locator(".sirada-rozet").count()) === 0 && await sayfa.locator(".durdur").isVisible()
    && (await sayfa.locator(".ak-onay:not(.cevaplandi)").count()) === 1);
  kontrol("kutu temizlendi", (await kutu.inputValue()) === "");
  let y = await yonlendirmeler();
  kontrol("oturum.yonlendir tek çağrı, yerel", y.length === 1 && y[0].yontem === "yerel" && y[0].oturum === oturum, JSON.stringify(y));

  // Ctrl+Enter yönlendirir; Enter sıraya ekler
  await kutu.fill("bir de README güncelle");
  await kutu.press("Control+Enter");
  await sayfa.waitForFunction(() => document.querySelectorAll(".ak-kullanici.yonlendirme").length === 2, null, { timeout: 3000 });
  kontrol("Ctrl+Enter yönlendirir (sıraya eklemez)", (await sayfa.locator(".sirada-rozet").count()) === 0 && (await yonlendirmeler()).length === 2);
  await kutu.fill("sonra commit at");
  await kutu.press("Enter");
  await sayfa.waitForSelector(".sirada-rozet", { timeout: 3000 });
  kontrol('Enter ("Sıraya ekle") sıraya ekler', (await yonlendirmeler()).length === 2);
  await sayfa.click('.ak-onay [data-karar="izin"]');
  await sayfa.waitForFunction(() => document.querySelectorAll(".tur-ayraci").length >= 2, null, { timeout: 8000 });
  await turBitti();
  kontrol('tur bitince Yönlendir gizli, düğme yine "Gönder"', await sayfa.locator(".yonlendir-dugme").isHidden()
    && (await sayfa.locator(".gonder").textContent()) === "Gönder");

  // ---- 2) ACP modeli (agy/OpenCode, kes_gonder): tur durdurulur, yönlendirmeyle hemen sürdürülür
  const acp = (await sayfa.locator(".model-secici option").evaluateAll((l) => l.map((o) => o.value))).find((m) => m === "agy" || m === "opencode");
  if (!acp) await sayfa.evaluate((o) => { window.sahteServis.isler.find((i) => i.kimlik === window.sahteServis.oturumlar.get(o).is).izinli_modeller.push("opencode"); }, oturum);
  const acpModel = acp || "opencode";
  if (acp) await sayfa.selectOption(".model-secici", acpModel);
  else await sayfa.evaluate(async ([o, m]) => { const { istek } = await import("/js/servis.js"); await istek("oturum.model", { oturum: o, model: m }); }, [oturum, acpModel]);
  await sayfa.waitForFunction(([o, m]) => window.sahteServis.oturumlar.get(o)?.model === m, [oturum, acpModel], { timeout: 3000 });
  const ayracOnce = await sayfa.locator(".tur-ayraci").count();
  await kutu.fill("rapor dosyasını oluştur");
  await kutu.press("Enter");
  await onayBekle();
  await kutu.fill("tabloyu CSV olarak da ver");
  await sayfa.click(".yonlendir-dugme");
  await sayfa.waitForSelector('.ak-kullanici.yonlendirme[data-yontem="kes_gonder"]', { timeout: 3000 });
  y = await yonlendirmeler();
  kontrol("ACP: kes_gonder yolu", y.at(-1).yontem === "kes_gonder", JSON.stringify(y.at(-1)));
  kontrol("kesilen adım 'durduruldu' ayracı bırakır", (await sayfa.locator(".tur-ayraci").count()) === ayracOnce + 1);
  kontrol("yönlendirmeli tur sürüyor (Durdur görünür)", await sayfa.locator(".durdur").isVisible());
  await sayfa.waitForFunction(() => [...document.querySelectorAll(".ak-model")].some((e) => e.textContent.includes("Yönlendirmeyi aldım")), null, { timeout: 3000 });
  await turBitti();
  kontrol("yönlendirmeli tur biter", true);

  // tur yokken Yönlendir'e (Ctrl+Enter) basılmaz: Enter normal gönderir
  // ---- 3) geri sarma noktaları: akışta zaman çizelgesi, Buraya geri dön
  await olayYay(sayfa, oturum, { tur: "geri_nokta", kimlik: "n-1", cesit: "tur_basi", etiket: "Tur başı: rapor dosyasını oluştur", zaman: Date.now() / 1000 - 60, dosyalar: [], dosya_sayisi: 0 });
  await olayYay(sayfa, oturum, { tur: "geri_nokta", kimlik: "n-2", cesit: "adim", etiket: "Yazma: rapor.md", zaman: Date.now() / 1000 - 30,
    dosyalar: [{ durum: "yeni", yol: "rapor.md" }, { durum: "silindi", yol: "eski.md" }, { durum: "degisti", yol: "a.py" }, { durum: "degisti", yol: "b.py" }], dosya_sayisi: 4 });
  await sayfa.waitForSelector('.geri-nokta[data-kimlik="n-2"]', { timeout: 3000 });
  const n2 = sayfa.locator('.geri-nokta[data-kimlik="n-2"]');
  kontrol("nokta satırı etiket, dosyalar ve +fazla", (await n2.locator(".nokta-etiket").textContent()) === "Yazma: rapor.md"
    && (await n2.locator(".nokta-dosya").count()) === 3 && (await n2.locator(".nokta-fazla").textContent()) === "+1");
  kontrol("başlıkta geri sarma düğmesi (kod işi)", await sayfa.locator(".geri-sarma-dugme").isVisible());
  await sayfa.locator('.geri-nokta[data-kimlik="n-1"]').hover();
  await sayfa.locator('.geri-nokta[data-kimlik="n-1"] .geri-don').click();
  await sayfa.waitForSelector('.geri-sarma[data-nokta="n-1"]', { timeout: 3000 });
  let g = await geriSarmalar();
  kontrol("Buraya geri dön: tek çağrı, doğru nokta", g.length === 1 && g[0].nokta === "n-1", JSON.stringify(g));
  kontrol("geri dönüldü kartı modele bildirileceğini söyler", /noktasına geri alındı.*Model bir sonraki mesajda/.test(await sayfa.locator('.geri-sarma[data-nokta="n-1"]').textContent()));
  await sayfa.locator('.geri-sarma[data-nokta="n-1"] .geri-sarma-geri').click();
  await sayfa.waitForFunction(() => window.__geriSarmalar.length === 2, null, { timeout: 3000 });
  g = await geriSarmalar();
  kontrol("Geri dönüşü geri al: önceki hâl noktası", g[1].nokta === g[0].once, JSON.stringify(g));
  await sayfa.click(".geri-sarma-dugme");
  await sayfa.waitForSelector(".acilir-menu .menu-oge", { timeout: 3000 });
  kontrol("başlık menüsü noktaları listeler (en yeni üstte)", (await sayfa.locator(".acilir-menu .menu-oge").count()) === 2
    && /Yazma: rapor\.md/.test(await sayfa.locator(".acilir-menu .menu-oge").first().textContent()));
  await sayfa.locator(".acilir-menu .menu-oge").first().click();
  await sayfa.waitForFunction(() => window.__geriSarmalar.length === 3, null, { timeout: 3000 });
  kontrol("menüden geri dönüş", (await geriSarmalar())[2].nokta === "n-2");
  await sayfa.screenshot({ path: path.join(cikti, "yonlendirme-geri-sarma.png") });

  // tur sürerken: satır düğmesi gizli, menüden deneme reddedilir (çağrı yok)
  await kutu.fill("yeni dosya oluştur");
  await kutu.press("Enter");
  await onayBekle();
  kontrol("tur sürerken Buraya geri dön gizli", await n2.locator(".geri-don").isHidden());
  await sayfa.click(".geri-sarma-dugme");
  await sayfa.waitForSelector(".acilir-menu .menu-oge", { timeout: 3000 });
  await sayfa.locator(".acilir-menu .menu-oge").first().click();
  await sayfa.waitForSelector(".tost.hata", { timeout: 3000 });
  kontrol("tur sürerken geri dönüş yapılmaz", (await geriSarmalar()).length === 3);
  await sayfa.click('.ak-onay:not(.cevaplandi) [data-karar="red"]');
  await turBitti();

  // ---- 4) geçmişten yeniden çizim
  await sayfa.evaluate(async () => { const { yeniSohbet } = await import("/js/studyo/kabuk.js"); await yeniSohbet(); });
  await sayfa.waitForFunction((o) => document.querySelector(".sohbet")?.dataset.oturum !== o, oturum, { timeout: 3000 });
  await sayfa.evaluate(async (o) => { const { durumDegistir } = await import("/js/studyo/kabuk.js"); durumDegistir({ aktifOturum: o }); }, oturum);
  await sayfa.waitForFunction(() => document.querySelectorAll(".ak-kullanici.yonlendirme").length === 3, null, { timeout: 3000 });
  kontrol("geçmişte yönlendirmeler rozetli", (await sayfa.locator(".yonlendirme-rozet").count()) === 3);
  kontrol("geçmişte noktalar ve geri dönüş kartları", (await sayfa.locator(".geri-nokta").count()) === 2 && (await sayfa.locator(".geri-sarma").count()) === 3);

  // ---- 5) üretim işinde geri sarma düğmesi yok
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.click("#yeni-sohbet");
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  kontrol("üretim işinde geri sarma düğmesi yok", (await sayfa.locator(".geri-sarma-dugme").count()) === 0);

  kontrol("konsol hatası yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("beklenmeyen hata", false, String(e?.stack || e));
  await sayfa.screenshot({ path: path.join(cikti, "yonlendirme-hata.png") }).catch(() => {});
}
await t.bitir("yönlendirme / geri sarma duman testi");
