// Faz 2 "Özetle + Yeni sohbet" UI duman testi (mock servis, Tauri yok).
// Kullanım: node isci/masaustu/ui-test/duman_ozet.mjs
import path from "node:path";
import { baslat, cikti } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
const aktif = () => sayfa.evaluate(() => document.querySelector(".sohbet")?.dataset.oturum || null);
const tostlar = () => sayfa.locator("#tostlar .tost").allTextContents();
const tostTemizle = () => sayfa.evaluate(() => document.querySelectorAll("#tostlar .tost").forEach((e) => e.remove()));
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
  await sayfa.click('.mod-dugme[data-mod="onayli"]');
  await sayfa.waitForFunction(() => window.sahteServis.oturumlar.get(document.querySelector(".sohbet").dataset.oturum)?.mod === "onayli", null, { timeout: 3000 });
  const ilk = await aktif();

  // ---- düğme sohbet başlığında
  kontrol("başlıkta Özetle + Yeni sohbet düğmesi var", await sayfa.locator(".sohbet-ust #ozet-dugme").count() === 1
    && (await sayfa.locator("#ozet-dugme").textContent()).includes("Özetle + Yeni sohbet"));
  kontrol("düğmenin erişilebilir adı var", (await sayfa.locator("#ozet-dugme").getAttribute("aria-label")) === "Oturumu özetle ve yeni sohbet aç");

  // ---- boş sohbet: ozet_bos → tost, yeni sohbet açılmaz
  await sayfa.evaluate(() => { window.__OZET_GECIKME = 0; });
  await sayfa.locator("#ozet-dugme").click();
  await sayfa.waitForSelector("#tostlar .tost.hata", { timeout: 3000 });
  kontrol("boş sohbette ozet_bos tostu", (await tostlar()).join(" ").includes("Özet çıkarılamadı"));
  kontrol("hata sonrası pencere açılmaz, sohbet değişmez", await sayfa.locator("#ozet-metin").count() === 0 && await aktif() === ilk);
  kontrol("hata sonrası düğme yeniden etkin", await sayfa.locator("#ozet-dugme").isEnabled());
  await tostTemizle();

  // ---- tur sürerken: tur_suruyor (onay bekleyen tur)
  await sayfa.locator(".sohbet-girdi").fill("bir dosya yaz");
  await sayfa.locator(".gonder").click();
  await sayfa.waitForSelector(".ak-onay", { timeout: 5000 });
  await sayfa.locator("#ozet-dugme").click();
  await sayfa.waitForSelector("#tostlar .tost.hata", { timeout: 3000 });
  kontrol("tur sürerken tur_suruyor tostu, pencere yok", (await tostlar()).join(" ").includes("Model yanıt veriyor")
    && await sayfa.locator("#ozet-metin").count() === 0);
  await tostTemizle();
  await sayfa.locator(".ak-onay button", { hasText: /reddet/i }).first().click().catch(() => {});
  await sayfa.waitForSelector(".durdur", { state: "hidden", timeout: 8000 });

  // ---- gerçek akış: ilerleme → düzenlenebilir özet → kabul
  await gonderVeBekle("Giriş sayfasını anlat");
  await sayfa.evaluate(() => { window.__OZET_GECIKME = 900; });
  await sayfa.locator("#ozet-dugme").click();
  await sayfa.waitForFunction(() => document.querySelector("#ozet-dugme")?.dataset.durum === "calisiyor", null, { timeout: 2000 });
  kontrol("özetlenirken düğme kilitli ve 'Özetleniyor…' yazar", await sayfa.locator("#ozet-dugme").isDisabled()
    && (await sayfa.locator("#ozet-dugme").textContent()).includes("Özetleniyor…")
    && await sayfa.locator("#ozet-dugme").getAttribute("aria-busy") === "true");
  await sayfa.waitForSelector("#ozet-metin", { timeout: 5000 });
  kontrol("özet penceresi düzenlenebilir özetle açıldı", (await sayfa.locator("#ozet-metin").inputValue()).includes("Yapılanlar")
    && await sayfa.locator("#ozet-metin").isEditable());
  kontrol("özet bitince düğme yeniden etkin", await sayfa.locator("#ozet-dugme").isEnabled());
  await sayfa.screenshot({ path: path.join(cikti, "ozet-pencere-acik.png") });
  await sayfa.emulateMedia({ colorScheme: "dark" });
  await sayfa.waitForTimeout(150);
  await sayfa.screenshot({ path: path.join(cikti, "ozet-pencere-koyu.png") });
  await sayfa.emulateMedia({ colorScheme: "light" });

  // Vazgeç: oturum.ozet_kabul çağrılmaz
  await sayfa.locator("#ozet-vazgec").click();
  kontrol("Vazgeç pencereyi kapatır, yeni sohbet açmaz", await sayfa.locator("#ozet-metin").count() === 0
    && await aktif() === ilk && await sayfa.evaluate(() => window.__OZET_KABUL === undefined));

  await sayfa.locator("#ozet-dugme").click();
  await sayfa.waitForSelector("#ozet-metin", { timeout: 5000 });
  await sayfa.locator("#ozet-metin").fill("");
  kontrol("boş özet kabul edilemez", await sayfa.locator("#ozet-kabul").isDisabled());
  await sayfa.locator("#ozet-metin").fill("Düzenlenmiş özet: giriş sayfası bitti, testler kaldı.");
  await sayfa.locator("#ozet-kabul").click();
  await sayfa.waitForFunction((eski) => document.querySelector(".sohbet")?.dataset.oturum && document.querySelector(".sohbet").dataset.oturum !== eski, ilk, { timeout: 5000 });
  const yeni = await aktif();
  const kabul = await sayfa.evaluate(() => window.__OZET_KABUL);
  kontrol("kabulde düzenlenen metin gönderildi", kabul?.ozet === "Düzenlenmiş özet: giriş sayfası bitti, testler kaldı." && kabul.oturum === ilk);
  kontrol("aktif oturum yeni sohbete geçti", yeni && yeni !== ilk);
  kontrol("pencere kapandı", await sayfa.locator("#ozet-metin").count() === 0);
  await sayfa.waitForSelector(".sohbet-baslik, .sohbet-oturum-ad", { timeout: 3000 }).catch(() => {});
  kontrol("yeni sohbet 'Devam:' başlığı taşır", (await sayfa.locator(".sohbet-ust").textContent()).includes("Devam:"));
  kontrol("başarı tostu", (await tostlar()).join(" ").includes("Yeni sohbet açıldı"));

  // ---- eski sohbette iz: "Devam sohbetini aç"
  await sayfa.evaluate(async (o) => { const { durumDegistir } = await import("/js/studyo/kabuk.js"); durumDegistir({ aktifOturum: o }); }, ilk);
  await sayfa.waitForSelector(".ak-ozet", { timeout: 5000 });
  kontrol("eski sohbette özetlendi izi var", (await sayfa.locator(".ak-ozet").textContent()).includes("özetlendi")
    && await sayfa.locator(".ak-ozet button").count() === 1);
  await sayfa.screenshot({ path: path.join(cikti, "ozet-iz-acik.png") });
  await sayfa.locator(".ak-ozet button").click();
  await sayfa.waitForFunction((y) => document.querySelector(".sohbet")?.dataset.oturum === y, yeni, { timeout: 3000 });
  kontrol("iz düğmesi yeni sohbete götürür", true);

  // ---- sohbet değişince düğme durumu korunur (özetlenirken başka sohbete geç, dön)
  await sayfa.evaluate(() => { window.__OZET_GECIKME = 900; });
  await sayfa.evaluate(async (o) => { const { durumDegistir } = await import("/js/studyo/kabuk.js"); durumDegistir({ aktifOturum: o }); }, ilk);
  await sayfa.waitForSelector("#ozet-dugme:not([disabled])", { timeout: 3000 });
  await sayfa.locator("#ozet-dugme").click();
  await sayfa.waitForFunction(() => document.querySelector("#ozet-dugme")?.dataset.durum === "calisiyor", null, { timeout: 2000 });
  await sayfa.evaluate(async (o) => { const { durumDegistir } = await import("/js/studyo/kabuk.js"); durumDegistir({ aktifOturum: o }); }, yeni);
  await sayfa.evaluate(async (o) => { const { durumDegistir } = await import("/js/studyo/kabuk.js"); durumDegistir({ aktifOturum: o }); }, ilk);
  await sayfa.waitForSelector("#ozet-dugme", { timeout: 3000 });
  kontrol("başka sohbetten dönünce düğme hâlâ 'Özetleniyor…'", await sayfa.locator("#ozet-dugme").isDisabled());
  await sayfa.waitForSelector("#ozet-metin", { timeout: 5000 });
  await sayfa.locator("#ozet-vazgec").click();
  kontrol("bitince düğme etkin", await sayfa.locator("#ozet-dugme").isEnabled());

  // ---- Model özet üretemedi
  await sayfa.evaluate(() => { window.__OZET_GECIKME = 0; window.__OZET_MOD = "bos"; });
  await tostTemizle();
  await sayfa.locator("#ozet-dugme").click();
  await sayfa.waitForSelector("#tostlar .tost.hata", { timeout: 3000 });
  kontrol("ozet_bos hatasında tost, pencere yok, aktif sohbet aynı", (await tostlar()).join(" ").includes("Özet çıkarılamadı")
    && await sayfa.locator("#ozet-metin").count() === 0 && await aktif() === ilk);

  // ---- kart yazılamadı uyarısı: yeni sohbet yine açılır
  await sayfa.evaluate(() => { window.__OZET_MOD = "kart_uyari"; });
  await tostTemizle();
  await sayfa.locator("#ozet-dugme").click();
  await sayfa.waitForSelector("#ozet-metin", { timeout: 5000 });
  await sayfa.locator("#ozet-kabul").click();
  await sayfa.waitForFunction((eski) => document.querySelector(".sohbet")?.dataset.oturum !== eski, ilk, { timeout: 5000 });
  kontrol("kart uyarısı tost olarak gösterilir, yeni sohbet açık", (await tostlar()).join(" ").includes("disk dolu"));

  kontrol("konsolda hata yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("test beklenmedik hata verdi", false, String(e?.stack || e));
}
await t.bitir("özet duman testi");
