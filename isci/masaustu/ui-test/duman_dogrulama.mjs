// Kanıta dayalı doğrulama duman testi: alt ajan kartında doğrulama rozeti (doğrulanıyor / doğrulandı / doğrulanmadı /
// doğrulama yok), açılır kanıt (komut, çıkış kodu, çıktı sonu düz metin).
// Kullanım: node isci/masaustu/ui-test/duman_dogrulama.mjs
import path from "node:path";
import { baslat, cikti } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
const diyaloglar = [];
sayfa.on("dialog", (d) => { diyaloglar.push(d.message()); d.dismiss(); });

const kutu = sayfa.locator(".sohbet-girdi");
const kartlar = sayfa.locator(".ak-altajan");
const gonder = async (metin) => { await kutu.fill(metin); await kutu.press("Enter"); };
const kartBekle = (n) => sayfa.waitForFunction((n_) => document.querySelectorAll(".ak-altajan").length >= n_, n, { timeout: 4000 });
const dogrulamaBekle = (i, durum, zaman = 6000) => sayfa.waitForFunction(([i_, d]) =>
  document.querySelectorAll(".ak-altajan")[i_]?.dataset.dogrulama === d, [i, durum], { timeout: zaman });

try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });

  // ---- geçen kapı: doğrulanıyor -> doğrulandı, kanıt açılır
  await gonder("@codex toplam() düzelt (dogrula) (yazan)");
  await kartBekle(1);
  const k1 = kartlar.nth(0);
  kontrol("başlangıçta doğrulama rozeti yok", await k1.locator(".aa-dogrulama-rozet").isHidden());
  await dogrulamaBekle(0, "dogrulaniyor");
  kontrol("kapı koşarken rozet 'Doğrulanıyor'", (await k1.locator(".aa-dogrulama-rozet").textContent()).includes("Doğrulanıyor")
    && (await k1.locator(".aa-dogrulama-rozet").getAttribute("class")).includes("uyari"));
  kontrol("kapı koşarken komutlar görünür", (await k1.locator(".aa-dogrulama .aa-ipucu").first().textContent()).includes("npm test"));
  kontrol("kapı koşarken sonuç/karar yok", await k1.locator('[data-eylem="al"]').isHidden());
  await dogrulamaBekle(0, "dogrulandi");
  await sayfa.waitForFunction(() => document.querySelector(".ak-altajan")?.dataset.durum === "onay", null, { timeout: 4000 });
  kontrol("geçince rozet 'Doğrulandı' (iyi)", (await k1.locator(".aa-dogrulama-rozet").textContent()) === "Doğrulandı"
    && (await k1.locator(".aa-dogrulama-rozet").getAttribute("class")).includes("iyi"));
  kontrol("kanıt özeti: komut çıkış 0", (await k1.locator(".aa-dogrulama .aa-etiket-satir .aa-ipucu").textContent()).includes("doğrulandı: npm test çıkış 0"));
  const kanit1 = k1.locator(".aa-kanit");
  kontrol("bir kanıt satırı, kapalı", (await kanit1.count()) === 1 && !(await kanit1.first().evaluate((d) => d.open)));
  kontrol("kanıt satırında komut, çıkış ve geçti", (await kanit1.locator(".aa-kanit-komut").textContent()) === "npm test"
    && (await kanit1.locator(".aa-kanit-cikis").textContent()) === "çıkış 0" && (await kanit1.locator(".rozet").textContent()) === "geçti");
  await kanit1.locator("summary").click();
  kontrol("kanıt açılınca çıktı sonu görünür", await kanit1.locator(".aa-kanit-cikti").isVisible()
    && (await kanit1.locator(".aa-kanit-cikti").textContent()).includes("# pass 12"));
  kontrol("karar düğmeleri doğrulamadan sonra görünür", await k1.locator('[data-eylem="al"]').isVisible());
  await sayfa.screenshot({ path: path.join(cikti, "dogrulama-gecti.png") });

  // ---- geçmeyen kapı: iki düzeltme turundan sonra doğrulanmadı, çıktı düz metin
  await gonder("@claude toplam() düzelt (dogrulanmaz) (yazan)");
  await kartBekle(2);
  const k2 = kartlar.nth(1);
  await sayfa.waitForFunction(() => /düzeltme 1/.test(document.querySelectorAll(".ak-altajan")[1]?.querySelector(".aa-dogrulama-rozet")?.textContent || ""),
    null, { timeout: 6000 });
  kontrol("düzeltme turunda rozet deneme sayısını gösterir", (await k2.locator(".aa-dogrulama-rozet").textContent()).includes("düzeltme 1"));
  kontrol("düzeltme turunda açıklama", (await k2.locator(".aa-dogrulama .aa-ipucu").first().textContent()).includes("alt ajana geri gönderildi"));
  await dogrulamaBekle(1, "dogrulanmadi", 8000);
  kontrol("geçmeyince rozet 'Doğrulanmadı · düzeltme 2' (hata)", (await k2.locator(".aa-dogrulama-rozet").textContent()) === "Doğrulanmadı · düzeltme 2"
    && (await k2.locator(".aa-dogrulama-rozet").getAttribute("class")).includes("hata"));
  const kanit2 = k2.locator(".aa-kanit");
  kontrol("kalan kontrol işaretli", (await kanit2.getAttribute("data-gecti")) === "false" && (await kanit2.locator(".rozet").textContent()) === "kaldı"
    && (await kanit2.locator(".aa-kanit-cikis").textContent()) === "çıkış 1");
  await kanit2.locator("summary").click();
  kontrol("çıktıdaki HTML düz metin olarak çizilir", (await kanit2.locator(".aa-kanit-cikti").textContent()).includes("<img src=x")
    && (await k2.locator(".aa-kanit-cikti img").count()) === 0);
  await sayfa.screenshot({ path: path.join(cikti, "dogrulama-gecmedi.png") });
  await sayfa.emulateMedia({ colorScheme: "dark" });
  await sayfa.waitForTimeout(150);
  await sayfa.screenshot({ path: path.join(cikti, "dogrulama-gecmedi-koyu.png") });
  await sayfa.emulateMedia({ colorScheme: "light" });

  // ---- doğrulama yok: rozet çerçeve, gerekçe görünür, kanıt satırı yok
  await gonder("@codex README'yi özetle");
  await kartBekle(3);
  const k3 = kartlar.nth(2);
  await dogrulamaBekle(2, "yok", 6000);
  kontrol("kontrolsüz alt ajan 'Doğrulama yok'", (await k3.locator(".aa-dogrulama-rozet").textContent()) === "Doğrulama yok"
    && (await k3.locator(".aa-dogrulama-rozet").getAttribute("class")).includes("cerceve"));
  if (await k3.locator(".aa-govde").isHidden()) await k3.locator(".aa-ust").click();
  kontrol("gerekçe görünür, kanıt satırı yok", (await k3.locator(".aa-dogrulama .aa-etiket-satir .aa-ipucu").textContent()).includes("çalıştırılabilir kontrol bulunamadı")
    && (await k3.locator(".aa-kanit").count()) === 0);

  // ---- karar sonrası rozet korunur
  await k1.locator('[data-eylem="al"]').click();
  await sayfa.waitForFunction(() => document.querySelector(".ak-altajan")?.dataset.durum === "alindi", null, { timeout: 4000 });
  kontrol("sonuç alındıktan sonra 'Doğrulandı' rozeti kalır", (await k1.locator(".aa-dogrulama-rozet").textContent()) === "Doğrulandı");
  kontrol("kartlarda 'null'/'undefined' metni yok", !/\bnull\b|undefined/.test(await sayfa.locator(".akis").textContent()));
  kontrol("konsolda hata yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
  kontrol("hiç alert/dialog çıkmadı", diyaloglar.length === 0, diyaloglar.join(" | "));
} catch (e) {
  kontrol("test beklenmedik hata verdi — " + (e?.message || e), false);
}
await t.bitir("doğrulama duman testi");
