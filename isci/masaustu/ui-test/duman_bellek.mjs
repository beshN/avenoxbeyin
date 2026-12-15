// Faz 2 Bellek duman testi: öneri kartı (Ekle / Düzenle / Hayır), Otonom'da "Bellek güncellendi" + Geri al,
// gizli bilgi kartı, Bellek ekranı (liste, arama, düzenleme + çakışma, geçmiş, boş durum, kasa yok).
// Kullanım: node isci/masaustu/ui-test/duman_bellek.mjs   (ekran görüntüleri ui-test/cikti/bellek_*.png)
import path from "node:path";
import { baslat, servisIstek, olayYay, cikti } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
const oneri = (kimlik, durum, tur, metin, ek = {}) => ({ tur: "bellek_oneri", kimlik, durum, oneri_tur: tur, metin, neden: "", kaynak: null, geri_al: null, ...ek });
const metni = (sec) => sayfa.locator(sec).first().innerText();
const bekle = (ms) => sayfa.waitForTimeout(ms);

try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click(); // Kanal İşleri (yerel bellek)
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  const oturum = await sayfa.evaluate(() => document.querySelector(".sohbet").dataset.oturum);
  const isKimlik = "is-1a2b3c4d";

  // ---- bekleyen öneri: Ekle
  await olayYay(sayfa, oturum, oneri("bo-1", "bekliyor", "karar", "Haftalık video cuma günü yayınlanır", { neden: "Kullanıcı yayın gününü netleştirdi" }));
  await sayfa.waitForSelector('.ak-bellek[data-kimlik="bo-1"]', { timeout: 3000 });
  const k1 = sayfa.locator('.ak-bellek[data-kimlik="bo-1"]');
  kontrol("öneri kartı 'Belleğe ekleyeyim mi?' başlığını gösterir", (await k1.innerText()).includes("Belleğe ekleyeyim mi?"));
  kontrol("öneri metni ve nedeni görünür", (await k1.innerText()).includes("Haftalık video cuma günü yayınlanır") && (await k1.innerText()).includes("Kullanıcı yayın gününü netleştirdi"));
  kontrol("Ekle / Düzenle / Hayır düğmeleri var", await k1.locator("[data-eylem=ekle], [data-eylem=duzenle], [data-eylem=hayir]").count() === 3);
  await sayfa.screenshot({ path: path.join(cikti, "bellek_oneri_acik.png") });
  await sayfa.emulateMedia({ colorScheme: "dark" });
  await sayfa.screenshot({ path: path.join(cikti, "bellek_oneri_koyu.png") });
  await sayfa.emulateMedia({ colorScheme: "light" });
  await k1.locator("[data-eylem=ekle]").click();
  await sayfa.waitForFunction(() => document.querySelector('.ak-bellek[data-kimlik="bo-1"]')?.dataset.durum === "eklendi", null, { timeout: 3000 });
  kontrol("Ekle sonrası kart 'Belleğe eklendi' olur ve Geri al sunar", (await k1.innerText()).includes("Belleğe eklendi") && await k1.locator("[data-eylem=geri-al]").count() === 1);
  kontrol("Ekle ile not belleğe yazıldı", (await sayfa.evaluate((is) => window.__bellekMock.not(is, "bellek/bellek.md"), isKimlik)).includes("- Haftalık video cuma günü yayınlanır"));
  kontrol("tek kart kaldı (güncelleme yeni kart açmaz)", await sayfa.locator('.ak-bellek[data-kimlik="bo-1"]').count() === 1);

  // ---- Düzenle
  await olayYay(sayfa, oturum, oneri("bo-2", "bekliyor", "bilgi", "Kanalın logosu mavi"));
  const k2 = sayfa.locator('.ak-bellek[data-kimlik="bo-2"]');
  await k2.waitFor({ timeout: 3000 });
  await k2.locator("[data-eylem=duzenle]").click();
  const alan = k2.locator("textarea");
  kontrol("Düzenle satır içi metin alanı açar", await alan.count() === 1 && (await alan.inputValue()) === "Kanalın logosu mavi");
  await alan.fill("Kanalın logosu koyu mavi");
  await k2.locator("[data-eylem=kaydet]").click();
  await sayfa.waitForFunction(() => document.querySelector('.ak-bellek[data-kimlik="bo-2"]')?.dataset.durum === "eklendi", null, { timeout: 3000 });
  kontrol("düzenlenen metin yazılır ve kartta görünür", (await k2.innerText()).includes("koyu mavi")
    && (await sayfa.evaluate((is) => window.__bellekMock.not(is, "bellek/bellek.md"), isKimlik)).includes("- Kanalın logosu koyu mavi"));

  // ---- Hayır
  await olayYay(sayfa, oturum, oneri("bo-3", "bekliyor", "kural", "Her videoya telif notu ekle"));
  const k3 = sayfa.locator('.ak-bellek[data-kimlik="bo-3"]');
  await k3.waitFor({ timeout: 3000 });
  kontrol("kural önerisi onay gerektiğini belirtir", (await k3.innerText()).includes("her zaman sizin onayınızı"));
  await k3.locator("[data-eylem=hayir]").click();
  await sayfa.waitForFunction(() => document.querySelector('.ak-bellek[data-kimlik="bo-3"]')?.dataset.durum === "reddedildi", null, { timeout: 3000 });
  kontrol("Hayır kartı kapatır ve yazmaz", (await k3.innerText()).includes("Belleğe eklenmedi")
    && !(await sayfa.evaluate((is) => window.__bellekMock.not(is, "Kurallar.md") || "", isKimlik)).includes("telif"));

  // ---- gizli bilgi: metin DOM'da yok
  await olayYay(sayfa, oturum, oneri("bo-4", "engellendi", "bilgi", "SIRMETNI-123 parola=sirsirsir"));
  const k4 = sayfa.locator('.ak-bellek[data-kimlik="bo-4"]');
  await k4.waitFor({ timeout: 3000 });
  const t4 = await k4.innerText();
  kontrol("engellendi kartı yalnız 'gizli bilgi içerdiği için yazılmadı' der", t4.includes("Gizli bilgi içerdiği için yazılmadı") && !t4.includes("SIRMETNI") && !t4.includes("sirsirsir"));
  kontrol("engellendi kartında düğme yok", await k4.locator("button").count() === 0);
  await sayfa.locator(".sohbet-girdi").fill("/bellek bilgi parola=abc123456");
  await sayfa.locator(".gonder").click();
  await sayfa.waitForFunction(() => document.querySelectorAll('.ak-bellek[data-durum="engellendi"]').length === 2, null, { timeout: 3000 });
  kontrol("gizli öneri metni hiçbir kartta görünmez", !(await sayfa.locator(".ak-bellek").allInnerTexts()).join(" ").includes("abc123456"));

  // ---- Otonom: doğrudan yazıldı + Geri al
  await servisIstek(sayfa, "oturum.mod", { oturum, mod: "otonom" });
  await sayfa.locator(".sohbet-girdi").fill("/bellek bilgi Sunucu Berlin bölgesinde");
  await sayfa.locator(".gonder").click();
  await sayfa.waitForFunction(() => document.querySelector('.ak-bellek[data-durum="yazildi"]'), null, { timeout: 3000 });
  const ky = sayfa.locator('.ak-bellek[data-durum="yazildi"]').first();
  kontrol("Otonom'da kart 'Bellek güncellendi' + Geri al gösterir", (await ky.innerText()).includes("Bellek güncellendi") && await ky.locator("[data-eylem=geri-al]").count() === 1);
  await sayfa.screenshot({ path: path.join(cikti, "bellek_otonom_acik.png") });
  await sayfa.emulateMedia({ colorScheme: "dark" });
  await sayfa.screenshot({ path: path.join(cikti, "bellek_otonom_koyu.png") });
  await sayfa.emulateMedia({ colorScheme: "light" });
  await ky.locator("[data-eylem=geri-al]").click();
  await sayfa.waitForFunction(() => document.querySelector('.ak-bellek[data-durum="geri_alindi"]'), null, { timeout: 3000 });
  kontrol("Geri al notu eski haline getirir", !(await sayfa.evaluate((is) => window.__bellekMock.not(is, "bellek/bellek.md"), isKimlik)).includes("Berlin")
    && (await sayfa.locator('.ak-bellek[data-durum="geri_alindi"]').first().innerText()).includes("geri alındı"));

  // ---- Otonom'da kural yine onay ister
  await sayfa.locator(".sohbet-girdi").fill("/bellek kural Testsiz birleştirme yapma");
  await sayfa.locator(".gonder").click();
  await sayfa.waitForFunction(() => [...document.querySelectorAll('.ak-bellek[data-tur="kural"]')].some((e) => e.dataset.durum === "bekliyor"), null, { timeout: 3000 });
  kontrol("Otonom'da kural önerisi bekler", true);

  // ---- Geri al çakışması
  await sayfa.locator(".sohbet-girdi").fill("/bellek karar Çakışma denemesi kararı");
  await sayfa.locator(".gonder").click();
  await sayfa.waitForFunction(() => [...document.querySelectorAll('.ak-bellek[data-durum="yazildi"]')].some((e) => e.innerText.includes("Çakışma denemesi")), null, { timeout: 3000 });
  await sayfa.evaluate((is) => window.__bellekMock.disaridanDegistir(is, "bellek/bellek.md", "# Bellek\n\nElle yeniden yazıldı\n"), isKimlik);
  const kc = sayfa.locator('.ak-bellek[data-durum="yazildi"]', { hasText: "Çakışma denemesi" });
  await kc.locator("[data-eylem=geri-al]").click();
  await kc.locator(".bellek-hata").waitFor({ timeout: 3000 });
  kontrol("çakışmada kart 'Not değişmiş; geri alınamadı' der", (await kc.locator(".bellek-hata").innerText()).includes("Not değişmiş; geri alınamadı"));
  kontrol("çakışmada not ezilmedi", (await sayfa.evaluate((is) => window.__bellekMock.not(is, "bellek/bellek.md"), isKimlik)) === "# Bellek\n\nElle yeniden yazıldı\n");
  // temiz bir başlangıç için notu eski iskelete döndür
  await sayfa.evaluate((is) => window.__bellekMock.disaridanDegistir(is, "bellek/bellek.md",
    "# Bellek\n\n## Kararlar\n- Kapak görselleri 16:9 ve en az 1920 piksel genişlikte.\n- Haftalık video cuma günü yayınlanır\n\n## Bilgiler\n- Kanalın ses tonu samimi ve kısa cümlelerle kurulur.\n- Kanalın logosu koyu mavi\n"), isKimlik);

  // ---- geçmişten yeniden çizim: kartlar son duruma göre
  await sayfa.evaluate(async () => { const { yeniSohbet } = await import("/js/studyo/kabuk.js"); await yeniSohbet(); });
  await sayfa.waitForFunction((o) => document.querySelector(".sohbet")?.dataset.oturum !== o, oturum, { timeout: 3000 });
  await sayfa.evaluate(async (o) => { const { durumDegistir } = await import("/js/studyo/kabuk.js"); durumDegistir({ aktifOturum: o }); }, oturum);
  await sayfa.waitForSelector('.ak-bellek[data-kimlik="bo-1"]', { timeout: 3000 });
  kontrol("geçmişten çizimde her öneri tek kart ve son durumda", await sayfa.locator('.ak-bellek[data-kimlik="bo-1"]').count() === 1
    && await sayfa.locator('.ak-bellek[data-kimlik="bo-1"]').getAttribute("data-durum") === "eklendi"
    && await sayfa.locator('.ak-bellek[data-kimlik="bo-3"]').getAttribute("data-durum") === "reddedildi");

  // ---- Bellek ekranı
  await sayfa.waitForSelector('#sol-buiste a[data-ekran="bellek"]', { timeout: 3000 });
  kontrol("Bellek 'Bu işte' bölümünde listelenir", await sayfa.locator('#sol-buiste a[data-ekran="bellek"]').count() === 1);
  await sayfa.locator('#sol-buiste a[data-ekran="bellek"]').click();
  await sayfa.waitForSelector(".bellek-ekran .bellek-not-satir", { timeout: 5000 });
  kontrol("başlık Bellek", (await sayfa.locator("#ust-baslik").textContent()) === "Bellek");
  kontrol("not listesi ve içerik görünür", await sayfa.locator(".bellek-not-satir").count() === 1 && (await metni(".bellek-okuma")).includes("Haftalık video cuma günü yayınlanır"));
  kontrol("yerel bellek rozeti", (await metni(".bellek-detay-ust")).includes("Yerel"));
  await sayfa.screenshot({ path: path.join(cikti, "bellek_ekran_acik.png") });
  await sayfa.emulateMedia({ colorScheme: "dark" });
  await sayfa.screenshot({ path: path.join(cikti, "bellek_ekran_koyu.png") });
  await sayfa.emulateMedia({ colorScheme: "light" });

  // arama
  await sayfa.locator(".bellek-liste-sutun input").fill("logosu");
  await sayfa.waitForSelector(".bellek-sonuc", { timeout: 3000 });
  kontrol("arama eşleşen satırı listeler", await sayfa.locator(".bellek-sonuc").count() === 1 && (await metni(".bellek-sonuc")).includes("logosu koyu mavi"));
  await sayfa.locator(".bellek-sonuc").click();
  await sayfa.locator(".bellek-liste-sutun input").fill("");
  await sayfa.waitForSelector(".bellek-not-satir", { timeout: 3000 });
  // geçmiş
  kontrol("geçmiş bölümü yazılan maddeleri listeler", await sayfa.locator(".bellek-gecmis-satir").count() >= 2);
  // düzenle + çakışma
  await sayfa.locator("[data-eylem=notu-duzenle]").click();
  await sayfa.locator(".bellek-editor").fill("# Bellek\n\n## Kararlar\n- Düzenlenmiş karar\n");
  await sayfa.evaluate((is) => window.__bellekMock.disaridanDegistir(is, "bellek/bellek.md", "# Bellek\n\nBaşka yerde değişti\n"), isKimlik);
  await sayfa.locator("[data-eylem=notu-kaydet]").click();
  await sayfa.waitForSelector(".bellek-duzenleme .bellek-hata", { timeout: 3000 });
  kontrol("sha çakışması iletisi gösterilir", (await metni(".bellek-duzenleme .bellek-hata")).includes("Not başka yerde değişmiş"));
  await sayfa.locator("[data-eylem=yeniden-yukle]").click();
  await sayfa.waitForSelector(".bellek-okuma", { timeout: 3000 });
  kontrol("yeniden yükle güncel içeriği getirir", (await metni(".bellek-okuma")).includes("Başka yerde değişti"));
  await sayfa.locator("[data-eylem=notu-duzenle]").click();
  await sayfa.locator(".bellek-editor").fill("# Bellek\n\n## Kararlar\n- Düzenlenmiş karar\n");
  await sayfa.locator("[data-eylem=notu-kaydet]").click();
  await sayfa.waitForSelector(".bellek-okuma", { timeout: 3000 });
  kontrol("düzenleme kaydedilir", (await metni(".bellek-okuma")).includes("Düzenlenmiş karar"));

  // geçmişten geri al (ekran): not değiştiği için çakışma, ezme yok
  const gg = sayfa.locator("[data-eylem=gecmis-geri-al]").first();
  await gg.click();
  await bekle(300);
  kontrol("geçmişten geri al çakışırsa not ezilmez", (await metni(".bellek-okuma")).includes("Düzenlenmiş karar"));

  // boş durum
  await sayfa.evaluate(() => window.sahteServis.ekle({ "bellek.liste": (p, onceki) => (window.__bosListe ? { kaynak: "yerel", notlar: [], beyin_bagli: false } : onceki(p)) }));
  await sayfa.evaluate(() => { window.__bosListe = true; });
  await sayfa.locator('#gezinme a[data-ekran="ayarlar"]').click();
  await sayfa.locator('#sol-buiste a[data-ekran="bellek"]').click();
  await sayfa.waitForSelector(".bellek-bos", { timeout: 5000 });
  kontrol("not yokken boş durum gösterilir", (await metni(".bellek-bos")).includes("Henüz bellek yok"));
  await sayfa.screenshot({ path: path.join(cikti, "bellek_bos_acik.png") });
  await sayfa.evaluate(() => { window.__bosListe = false; });

  // Beyin kasası yok: hata penceresi değil boş durum + Kasa bağla
  await sayfa.locator('#sol .sol-is[data-tur="kod"]').first().click();
  await sayfa.evaluate(() => window.__bellekMock.kasaYok(true));
  await sayfa.locator('#gezinme a[data-ekran="ayarlar"]').click();
  await sayfa.locator('#sol-buiste a[data-ekran="bellek"]').click();
  await sayfa.waitForSelector(".bellek-kasa-uyari", { timeout: 5000 });
  kontrol("kasa yokken uyarı ve Kasa bağla düğmesi var", (await metni(".bellek-kasa-uyari")).includes("Beyin kasası bulunamadı") && await sayfa.locator("[data-eylem=kasa-bagla]").count() === 1);
  kontrol("kasa yokken hata tostu yok", await sayfa.locator("#tostlar .tost.hata").count() === 0);
  await sayfa.screenshot({ path: path.join(cikti, "bellek_kasa_yok_acik.png") });
  await sayfa.emulateMedia({ colorScheme: "dark" });
  await sayfa.screenshot({ path: path.join(cikti, "bellek_kasa_yok_koyu.png") });
  await sayfa.emulateMedia({ colorScheme: "light" });
  await sayfa.evaluate(() => window.__bellekMock.kasaYok(false));
  await sayfa.locator('#gezinme a[data-ekran="ayarlar"]').click();
  await sayfa.locator('#sol-buiste a[data-ekran="bellek"]').click();
  await sayfa.waitForSelector(".bellek-not-satir", { timeout: 5000 });
  kontrol("Beyin bağlı iş: not listesi Beyin kaynaklı", (await sayfa.locator(".bellek-not-satir").allInnerTexts()).join(" ").includes("projects/fatura-api/Bellek.md")
    && (await metni(".bellek-detay-ust")).includes("Beyin"));

  kontrol("konsolda hata yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("test beklenmedik hata verdi", false, String(e?.stack || e));
  await sayfa.screenshot({ path: path.join(cikti, "bellek_hata.png") }).catch(() => {});
}
await t.bitir("bellek duman testi");
