// Yarıştır duman testi: başlık düğmesi + pencere, yarış kartı (canlı durum, süre, istatistik, test), sağ panelde
// yarışmacı farkları ve "Bunu seç", @yaris kısayolu, çakışma uyarısı, "Hepsini at", hata veren yarışmacı.
// Kullanım: node isci/masaustu/ui-test/duman_yaris.mjs
import path from "node:path";
import { baslat, cikti } from "./yardimci.mjs";

const t = await baslat({ genislik: 1440, yukseklik: 900 });
const { sayfa, kontrol } = t;

const kutu = sayfa.locator(".sohbet-girdi");
const kartlar = sayfa.locator(".ak-yaris");
const gonder = async (metin) => { await kutu.fill(metin); await kutu.press("Enter"); };
const kartDurumu = (i) => kartlar.nth(i).evaluate((el) => el.durumu());
const durumBekle = (i, d) => sayfa.waitForFunction(([i_, d_]) => document.querySelectorAll(".ak-yaris")[i_]?.durumu().durum === d_, [i, d], { timeout: 6000 });
const cagrilar = () => sayfa.evaluate(() => window.__yarisCagrilari.slice());

try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  // üretim işinde Yarıştır düğmesi yok
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  kontrol("üretim işinde Yarıştır düğmesi yok", (await sayfa.locator("#yaris-dugme").count()) === 0);

  // kod işi
  await sayfa.locator('#sol .sol-is[data-tur="kod"]').click();
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  await sayfa.waitForSelector("#yaris-dugme", { timeout: 3000 });
  kontrol("kod işinde Yarıştır düğmesi var", await sayfa.locator("#yaris-dugme").isVisible());

  // ---- pencere
  await sayfa.locator("#yaris-dugme").click();
  await sayfa.waitForSelector(".yr-pencere", { timeout: 3000 });
  const kutular = sayfa.locator('.yr-pencere input[type="checkbox"]');
  kontrol("pencerede yalnız izinli modeller (Claude, Codex) var, ikisi seçili", (await kutular.count()) === 2
    && (await kutular.nth(0).isChecked()) && (await kutular.nth(1).isChecked()));
  kontrol("görev boşken başlat kapalı", await sayfa.locator("#yaris-basla").isDisabled());
  kontrol("test komutu pencerede gösterilir", (await sayfa.locator(".yr-pencere").textContent()).includes("npm test"));
  await sayfa.locator("#yaris-gorev").fill("KDV hesabını Decimal ile düzelt (elle)");
  await kutular.nth(1).uncheck();
  kontrol("tek model seçiliyken başlat kapalı", await sayfa.locator("#yaris-basla").isDisabled());
  await kutular.nth(1).check();
  await sayfa.screenshot({ path: path.join(cikti, "yaris-pencere.png") });
  await sayfa.locator("#yaris-basla").click();
  await sayfa.waitForSelector(".ak-yaris", { timeout: 3000 });
  kontrol("pencere kapanır", (await sayfa.locator(".yr-pencere").count()) === 0);
  const c0 = (await cagrilar()).find((c) => c.yontem === "yaris.baslat");
  kontrol("yaris.baslat modeller ve görevle çağrılır", c0 && c0.modeller.join(",") === "claude,codex" && c0.gorev.startsWith("KDV"), JSON.stringify(c0));

  // ---- kart: canlı durum
  const kart = kartlar.first();
  await sayfa.waitForFunction(() => document.querySelector(".ak-yaris").durumu().yarismacilar.every((y) => y.durum === "calisiyor"), null, { timeout: 3000 });
  kontrol("kartta iki yarışmacı satırı", (await kart.locator(".yr-satir").count()) === 2);
  kontrol("yarış durumu Yarışıyor", (await kart.locator(".yr-durum").textContent()) === "Yarışıyor");
  kontrol("kartta 'null' metni yok", !(await kart.textContent()).includes("null"));
  kontrol("çalışan yarışmacıda Durdur var", await kart.locator('.yr-satir[data-sira="1"] [data-eylem="durdur"]').isVisible());
  const s0 = await kart.locator('.yr-satir[data-sira="1"] .yr-y-sure').textContent();
  await sayfa.waitForTimeout(1200);
  const s1 = await kart.locator('.yr-satir[data-sira="1"] .yr-y-sure').textContent();
  kontrol("yarışmacı süre sayacı artar", s0 !== s1 && /sn/.test(s1), `${s0} -> ${s1}`);
  const kimlik = (await kartDurumu(0)).kimlik;
  await sayfa.evaluate((k) => window.__yarisMock.bitir(k, 1), kimlik);
  await sayfa.waitForSelector('.ak-yaris .yr-satir[data-sira="1"][data-durum="bitti"]', { timeout: 3000 });
  const satir1 = kart.locator('.yr-satir[data-sira="1"]');
  kontrol("biten yarışmacı istatistik ve test sonucu gösterir", (await satir1.locator(".yr-stat").textContent()).includes("+4")
    && (await satir1.locator(".yr-stat").textContent()).includes("2 dosya") && (await satir1.locator(".yr-test").textContent()) === "Test geçti");
  kontrol("öteki sürerken seçim yok, yarış sürüyor", (await kart.locator('[data-eylem="sec"]').count()) === 0
    && (await kartDurumu(0)).durum === "calisiyor");
  await sayfa.evaluate((k) => window.__yarisMock.bitir(k, 2), kimlik);
  await durumBekle(0, "secim");
  kontrol("hepsi bitince Seçim bekliyor", (await kart.locator(".yr-durum").textContent()) === "Seçim bekliyor");
  kontrol("ikinci yarışmacının testi kaldı", (await kart.locator('.yr-satir[data-sira="2"] .yr-test').textContent()).startsWith("Test kaldı"));

  // ---- sağ panel: Değişiklikler, yarışmacı başına fark
  await sayfa.waitForSelector(".yr-panel", { timeout: 3000 });
  kontrol("sağ panel Değişiklikler'e geçer ve yarış farklarını gösterir", await sayfa.locator(".yr-panel").isVisible());
  kontrol("panelde 'null' metni yok", !(await sayfa.locator(".yr-panel").textContent()).includes("null"));
  await sayfa.waitForSelector(".yr-panel .yr-fark", { timeout: 3000 });
  const yollar = async () => (await sayfa.locator(".yr-panel .yr-fark .dosya-ad").allTextContents()).join(",");
  kontrol("1. yarışmacının farkı: iki dosya", (await yollar()) === "src/vergi.js,test/vergi.test.js", await yollar());
  kontrol("sekmelerde test işaretleri", (await sayfa.locator(".yr-sekme .yr-sekme-test.gecti").count()) === 1
    && (await sayfa.locator(".yr-sekme .yr-sekme-test.kaldi").count()) === 1);
  await sayfa.screenshot({ path: path.join(cikti, "yaris-secim.png") });
  await sayfa.locator('.yr-sekme[data-sira="2"]').click();
  await sayfa.waitForFunction(() => document.querySelector('.yr-sekme[data-sira="2"]')?.getAttribute("aria-selected") === "true"
    && document.querySelectorAll(".yr-panel .yr-fark").length === 1, null, { timeout: 3000 });
  kontrol("2. yarışmacıya geçilir: tek dosya", (await yollar()) === "src/vergi.js");
  kontrol("fark satırları renkli çizilir", (await sayfa.locator(".yr-panel .yr-fark .ekle").count()) >= 1);
  await sayfa.locator('.yr-panel [data-eylem="bunu-sec"]').click();
  await durumBekle(0, "secildi");
  const sc = (await cagrilar()).find((c) => c.yontem === "yaris.sec");
  kontrol("Bunu seç seçilen yarışmacıyla çağrılır", sc?.sira === 2 && sc?.kimlik === kimlik);
  kontrol("kart kazananı gösterir", await kart.locator('.yr-satir[data-sira="2"].kazanan .yr-kazanan').isVisible()
    && (await kart.locator(".yr-sonuc").textContent()).includes("uygulandı"));
  await sayfa.waitForFunction(() => !document.querySelector(".yr-panel"), null, { timeout: 3000 });
  kontrol("seçimden sonra panel eki kalkar", (await sayfa.locator(".yr-panel").count()) === 0);
  kontrol("seçilmiş kartta seçim/at düğmesi yok", (await kart.locator('[data-eylem="sec"]').count()) === 0 && await kart.locator(".yr-eylem").isHidden());

  // ---- @yaris kısayolu + çakışma
  await gonder("@yaris claude,codex Vergi oranını yapılandırmaya taşı (catisma)");
  await sayfa.waitForFunction(() => document.querySelectorAll(".ak-yaris").length === 2, null, { timeout: 3000 });
  kontrol("@yaris ikinci yarış kartı açar", (await kartlar.count()) === 2);
  kontrol("@yaris mesajı ana modele gitmez", await sayfa.locator(".durdur").isHidden());
  await durumBekle(1, "secim");
  const kart2 = kartlar.nth(1);
  await kart2.locator('.yr-satir[data-sira="1"] [data-eylem="sec"]').click();
  await sayfa.waitForSelector(".ak-yaris:nth-of-type(n) .yr-uyari:not([hidden])", { timeout: 3000 }).catch(() => {});
  await sayfa.waitForFunction(() => !document.querySelectorAll(".ak-yaris")[1].querySelector(".yr-uyari").hidden, null, { timeout: 3000 });
  kontrol("çakışma uyarısı kartta görünür, seçim sürer", (await kart2.locator(".yr-uyari").textContent()).includes("src/vergi.js")
    && (await kartDurumu(1)).durum === "secim");
  kontrol("çakışma uyarısı sağ panelde de görünür", (await sayfa.locator(".yr-panel .yr-uyari").textContent().catch(() => "")).includes("dokunulmadı"));
  await kart2.locator('[data-eylem="at"]').click();
  await sayfa.waitForSelector(".pencere .tehlike-dolu", { timeout: 3000 });
  await sayfa.locator(".pencere .tehlike-dolu").click();
  await durumBekle(1, "atildi");
  kontrol("Hepsini at → Atıldı", (await kart2.locator(".yr-durum").textContent()) === "Atıldı"
    && (await kart2.locator(".yr-sonuc").textContent()).includes("ana klasör değişmedi"));

  // ---- hata veren yarışmacı: işaretlenir, öteki sürer
  await gonder("@yaris claude,codex Fatura numarası biçimini düzelt (hata)");
  await sayfa.waitForFunction(() => document.querySelectorAll(".ak-yaris").length === 3, null, { timeout: 3000 });
  await durumBekle(2, "secim");
  const kart3 = kartlar.nth(2);
  kontrol("hata veren yarışmacı işaretlenir, nedeni yazılır", (await kart3.locator('.yr-satir[data-sira="2"]').getAttribute("data-durum")) === "hata"
    && (await kart3.locator('.yr-satir[data-sira="2"] .yr-neden').textContent()).includes("kota"));
  kontrol("öteki yarışmacı bitti ve seçilebilir", await kart3.locator('.yr-satir[data-sira="1"] [data-eylem="sec"]').isVisible()
    && (await kart3.locator('.yr-satir[data-sira="2"] [data-eylem="sec"]').count()) === 0);
  kontrol("hatalı yarışmacının sekmesi kapalı", await sayfa.locator('.yr-panel .yr-sekme[data-sira="2"]').isDisabled());
  await sayfa.locator('.yr-panel [data-eylem="hepsini-at"]').click();
  await sayfa.locator(".pencere .tehlike-dolu").click();
  await durumBekle(2, "atildi");
  kontrol("paneldeki Hepsini at yarışı atar", (await kartDurumu(2)).durum === "atildi");

  // ---- izinsiz model: hata satırı, kart yok
  await gonder("@yaris claude,gemini bir şey");
  await sayfa.waitForSelector(".ak-hata", { timeout: 3000 });
  kontrol("izinsiz model hata satırı gösterir, yarış açılmaz", (await sayfa.locator(".ak-hata").last().textContent()).includes("izinli değil")
    && (await kartlar.count()) === 3);

  // ---- çalışırken durdur
  await gonder("@yaris claude,codex Uzun iş (elle)");
  await sayfa.waitForFunction(() => document.querySelectorAll(".ak-yaris").length === 4
    && document.querySelectorAll(".ak-yaris")[3].durumu().yarismacilar.every((y) => y.durum === "calisiyor"), null, { timeout: 3000 });
  const kart4 = kartlar.nth(3);
  await kart4.locator('.yr-satir[data-sira="1"] [data-eylem="durdur"]').click();
  await sayfa.waitForSelector('.ak-yaris:last-of-type .yr-satir[data-sira="1"][data-durum="durduruldu"]', { timeout: 3000 }).catch(() => {});
  kontrol("tek yarışmacı durdurulur, yarış sürer", (await kart4.locator('.yr-satir[data-sira="1"]').getAttribute("data-durum")) === "durduruldu"
    && (await kartDurumu(3)).durum === "calisiyor");
  kontrol("çalışırken 'Yarışı durdur' düğmesi", (await kart4.locator('[data-eylem="at"]').textContent()).includes("Yarışı durdur"));
  await kart4.locator('[data-eylem="at"]').click();
  await sayfa.locator(".pencere .tehlike-dolu").click();
  await durumBekle(3, "atildi");
  kontrol("çalışan yarış durdurulup atılır", (await kartDurumu(3)).yarismacilar[1].durum === "durduruldu");
  await sayfa.screenshot({ path: path.join(cikti, "yaris-kartlar.png") });

  kontrol("konsol hatası yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("beklenmeyen hata: " + (e?.message || e), false);
  await sayfa.screenshot({ path: path.join(cikti, "yaris-hata.png") }).catch(() => {});
}
await t.bitir("Yarıştır duman testi");
