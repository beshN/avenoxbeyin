// Faz 2 / Görev 7 UI duman testi: yedek model önerisi kartı, tek seferlik karar, başka model, "yedek yok" kartı, model geçişi ayracı.
// Kullanım: node isci/masaustu/ui-test/duman_yedek.mjs
import path from "node:path";
import { baslat, olayYay, servisIstek, cikti } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
const kararlar = () => sayfa.evaluate(() => window.__yedekKararlari.length);
const oneri = (o) => ({ tur: "yedek_oneri", kimlik: "y1", model: "claude", hata_turu: "kota", yedek: "codex", adaylar: ["codex", "agy"],
  sifirlanma: Math.floor(Date.now() / 1000) + 5400, son_istek: "Fatura toplamını Decimal ile hesapla", durum: "bekliyor", ...o });
try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  const oturum = await sayfa.evaluate(() => document.querySelector(".sohbet").dataset.oturum);
  const secici = () => sayfa.locator(".model-secici").inputValue();
  kontrol("sohbet claude ile açık", (await secici()) === "claude");

  // ---- 1) kota hatası: kart, düğmeler, seçici yalnız adaylar
  await olayYay(sayfa, oturum, { tur: "kullanici", metin: "Fatura toplamını Decimal ile hesapla" });
  await olayYay(sayfa, oturum, { tur: "tur_bitti", durum: "hata", hata_turu: "kota", mesaj: "usage limit reached" });
  await olayYay(sayfa, oturum, oneri());
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="y1"]', { timeout: 3000 });
  const k1 = sayfa.locator('.ak-yedek[data-kimlik="y1"]');
  const metin1 = await k1.locator(".yedek-metin").textContent();
  kontrol("kota metni: model, sıfırlanma ve yedek adı", /Claude Code kotası doldu \(sıfırlanma .+\)\. Bu adımı Codex ile sürdüreyim mi\?/.test(metin1), metin1);
  kontrol("üç eylem: Evet / Bekle / Başka model", await k1.locator('button[data-karar="kabul"]').count() === 1
    && await k1.locator('button[data-karar="bekle"]').count() === 1 && await k1.locator('button[data-karar="baska"]').count() === 1);
  kontrol("Evet düğmesi yedeğin adını taşır", /Codex ile sürdür/.test(await k1.locator('button[data-karar="kabul"]').textContent()));
  kontrol("Başka model seçicisi yalnız adayları listeler", JSON.stringify(await k1.locator(".yedek-sec option").evaluateAll((l) => l.map((o) => o.value))) === JSON.stringify(["codex", "agy"]));
  kontrol("son istek kartta görünür", (await k1.locator(".yedek-istek-metin").textContent()).includes("Decimal"));
  kontrol("öneri tek başına modeli değiştirmedi", (await secici()) === "claude" && await kararlar() === 0);

  // ---- 2) çift tık: tek istek
  const evet = k1.locator('button[data-karar="kabul"]');
  await evet.dblclick();
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="y1"].cevaplandi', { timeout: 3000 });
  await sayfa.waitForTimeout(150);
  kontrol("Evet'e iki kez basmak tek yedek.karar gönderir", await kararlar() === 1);
  kontrol("kart kilitlendi ve sonucu söyler", (await k1.locator(".yedek-sonuc").textContent()) === "Codex ile sürdürüldü" && await k1.locator(".yedek-alt").isHidden());
  await sayfa.waitForSelector('.model-gecisi[data-yeni="codex"]', { timeout: 3000 });
  kontrol("geçiş ayracı 'Claude Code → Codex'", (await sayfa.locator('.model-gecisi[data-yeni="codex"]').textContent()).replace(/\s*→\s*/g, " → ").includes("Claude Code → Codex"));
  kontrol("ayraçta yedek nedeni yazar", (await sayfa.locator('.model-gecisi[data-yeni="codex"] .gecis-neden').textContent()) === "yedek model");
  kontrol("üstteki model seçici codex'e döndü", (await secici()) === "codex");
  await sayfa.waitForFunction(() => document.querySelectorAll('.ak-kullanici').length >= 2, null, { timeout: 3000 });
  kontrol("son istek yeni modele bir kez yeniden gönderildi", await sayfa.locator(".ak-kullanici").filter({ hasText: "Decimal" }).count() === 2);
  await sayfa.waitForFunction(() => document.querySelector(".durdur")?.hidden === false, null, { timeout: 2000 }).catch(() => {});
  await sayfa.waitForFunction(() => document.querySelector(".durdur")?.hidden === true, null, { timeout: 3000 });
  kontrol("tur bittiğinde Durdur gizlenir", true);
  // kilitli karara aynı kimlikle sunucu tekrar cevap gönderirse sessizce güncellenir, ikinci kart açılmaz
  kontrol("aynı kimlikli cevap ikinci kart açmadı", await sayfa.locator('.ak-yedek[data-kimlik="y1"]').count() === 1);

  // ---- 3) başka model: seçici
  await olayYay(sayfa, oturum, { tur: "tur_bitti", durum: "hata", hata_turu: "giris", mesaj: "Not logged in" });
  await olayYay(sayfa, oturum, oneri({ kimlik: "y2", model: "codex", hata_turu: "giris", yedek: "claude", adaylar: ["claude", "agy"], sifirlanma: null }));
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="y2"]', { timeout: 3000 });
  const k2 = sayfa.locator('.ak-yedek[data-kimlik="y2"]');
  kontrol("giriş hatası metni", (await k2.locator(".yedek-metin").textContent()).startsWith("Codex için giriş gerekiyor. Bu adımı Claude Code ile"));
  kontrol("seçici ilk önerilmeyen adayı seçili getirir", (await k2.locator(".yedek-sec").inputValue()) === "agy");
  await k2.locator('button[data-karar="baska"]').click();
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="y2"].cevaplandi', { timeout: 3000 });
  const son = await sayfa.evaluate(() => window.__yedekKararlari.at(-1));
  kontrol("baska: seçilen model istekte gider", son.karar === "baska" && son.model === "agy" && son.oneri === "y2", JSON.stringify(son));
  await sayfa.waitForSelector('.model-gecisi[data-yeni="agy"]', { timeout: 3000 });
  kontrol("geçiş ayracı 'Codex → Antigravity'", (await sayfa.locator('.model-gecisi[data-yeni="agy"]').textContent()).replace(/\s*→\s*/g, " → ").includes("Codex → Antigravity"));
  await sayfa.waitForFunction(() => document.querySelector(".durdur")?.hidden === true, null, { timeout: 3000 });

  // ---- 4) bekle: geçiş yok
  await olayYay(sayfa, oturum, { tur: "tur_bitti", durum: "hata", hata_turu: "ag", mesaj: "ENOTFOUND" });
  await olayYay(sayfa, oturum, oneri({ kimlik: "y3", model: "agy", hata_turu: "ag", yedek: "claude", adaylar: ["claude", "codex"], sifirlanma: null }));
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="y3"]', { timeout: 3000 });
  const k3 = sayfa.locator('.ak-yedek[data-kimlik="y3"]');
  kontrol("ağ hatası metni", (await k3.locator(".yedek-metin").textContent()).startsWith("Antigravity şu an yanıt vermiyor (ağ hatası)."));
  const gecisSayisi = await sayfa.locator(".model-gecisi").count();
  await k3.locator('button[data-karar="bekle"]').click();
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="y3"].cevaplandi', { timeout: 3000 });
  kontrol("bekle: kart 'Beklemede', model değişmez, ayraç eklenmez", (await k3.locator(".yedek-sonuc").textContent()).startsWith("Beklemede")
    && (await secici()) === "agy" && await sayfa.locator(".model-gecisi").count() === gecisSayisi);

  // ---- 5) yedek yok
  await olayYay(sayfa, oturum, { tur: "tur_bitti", durum: "hata", hata_turu: "kota", mesaj: "quota" });
  await olayYay(sayfa, oturum, oneri({ kimlik: "y4", model: "agy", yedek: null, adaylar: [], sifirlanma: null }));
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="y4"]', { timeout: 3000 });
  const k4 = sayfa.locator('.ak-yedek[data-kimlik="y4"]');
  kontrol("yedek yok kartı", (await k4.locator(".yedek-baslik strong").textContent()) === "Yedek model yok"
    && (await k4.locator(".yedek-metin").textContent()).includes("başka bir model bulunamadı"));
  kontrol("yedek yok: Evet yok, Modeller ekranına git var", await k4.locator('button[data-karar="kabul"]').count() === 0
    && await k4.locator('button[data-karar="baska"]').count() === 0 && await k4.locator('button[data-karar="modeller"]').count() === 1);
  await k4.locator('button[data-karar="modeller"]').click();
  await sayfa.waitForSelector("#ust-baslik", { timeout: 3000 });
  kontrol("Modeller ekranına gider (ayarlar)", await sayfa.locator('#sol a[data-ekran="ayarlar"][aria-current="page"]').count() === 1);
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });

  // ---- 6) geçmişten yeniden çizim: kimlik başına tek kart, cevaplananlar kilitli; ayraçlar yerinde
  await sayfa.evaluate(async () => { const { yeniSohbet } = await import("/js/studyo/kabuk.js"); await yeniSohbet(); });
  await sayfa.waitForFunction((o) => document.querySelector(".sohbet")?.dataset.oturum !== o, oturum, { timeout: 3000 });
  await sayfa.evaluate(async (o) => { const { durumDegistir } = await import("/js/studyo/kabuk.js"); durumDegistir({ aktifOturum: o }); }, oturum);
  await sayfa.waitForFunction(() => document.querySelectorAll(".ak-yedek").length === 4, null, { timeout: 3000 });
  kontrol("geçmişte her öneri tek kart", await sayfa.locator(".ak-yedek").count() === 4);
  kontrol("cevaplanan öneriler kilitli, y4 (yedek yok) açık", await sayfa.locator(".ak-yedek.cevaplandi").count() === 3
    && await sayfa.locator('.ak-yedek[data-kimlik="y4"]').evaluate((e) => !e.classList.contains("cevaplandi")));
  kontrol("geçmişte iki geçiş ayracı", await sayfa.locator(".model-gecisi").count() === 2);
  kontrol("geçmişi çizmek model seçiciyi/öneriyi tetiklemedi", await kararlar() === 3);
  // zaten cevaplanmış öneriye sunucu zaten_cevaplandi derse kart kilitlenir (bayat kart)
  await sayfa.evaluate(() => window.sahteServis.ekle({ "yedek.karar": (p, onceki) => (p.oneri === "bayat" ? { durum: "zaten_cevaplandi" } : onceki(p)) }));
  await olayYay(sayfa, oturum, oneri({ kimlik: "bayat", model: "agy", yedek: "claude", adaylar: ["claude"], sifirlanma: null }));
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="bayat"]', { timeout: 3000 });
  kontrol("tek adayda 'Başka model' seçicisi yok", await sayfa.locator('.ak-yedek[data-kimlik="bayat"] .yedek-sec').count() === 0);
  await sayfa.locator('.ak-yedek[data-kimlik="bayat"] button[data-karar="kabul"]').click();
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="bayat"].cevaplandi', { timeout: 3000 });
  kontrol("zaten_cevaplandi: kart kilitlenir", (await sayfa.locator('.ak-yedek[data-kimlik="bayat"] .yedek-sonuc').textContent()).includes("zaten cevaplandı"));
  // istek başarısız olursa kart yeniden denenebilir
  await sayfa.evaluate(() => window.sahteServis.ekle({ "yedek.karar": (p, onceki) => { if (p.oneri === "hatali") throw new window.sahteServis.Hata("ic_hata", "geçici"); return onceki(p); } }));
  await olayYay(sayfa, oturum, oneri({ kimlik: "hatali", model: "agy", yedek: "claude", adaylar: ["claude"], sifirlanma: null }));
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="hatali"]', { timeout: 3000 });
  await sayfa.locator('.ak-yedek[data-kimlik="hatali"] button[data-karar="kabul"]').click();
  await sayfa.waitForSelector(".tost.hata", { timeout: 3000 });
  kontrol("başarısız karar: kart kilitlenmez, yeniden denenebilir", await sayfa.locator('.ak-yedek[data-kimlik="hatali"] button[data-karar="kabul"]').isEnabled()
    && !(await sayfa.locator('.ak-yedek[data-kimlik="hatali"]').evaluate((e) => e.classList.contains("cevaplandi"))));

  // ---- 7) ekran görüntüleri (açık/koyu): bekleyen kart + kilitli kart + ayraç
  await sayfa.goto(t.adres);
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });
  const o2 = await sayfa.evaluate(() => document.querySelector(".sohbet").dataset.oturum);
  await olayYay(sayfa, o2, { tur: "kullanici", metin: "Fatura toplamını Decimal ile hesapla ve testleri çalıştır" });
  await olayYay(sayfa, o2, { tur: "metin", metin: "Hesaplamayı `Decimal` ile yeniden yazıyorum; önce mevcut testlere bakıyorum.", asama: "yanit" });
  await olayYay(sayfa, o2, { tur: "tur_bitti", durum: "hata", hata_turu: "kota", mesaj: "Claude AI usage limit reached" });
  await olayYay(sayfa, o2, oneri({ kimlik: "e1", son_istek: "Fatura toplamını Decimal ile hesapla ve testleri çalıştır" }));
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="e1"]', { timeout: 3000 });
  await sayfa.locator('.ak-yedek[data-kimlik="e1"] button[data-karar="kabul"]').click();
  await sayfa.waitForFunction(() => document.querySelector(".durdur")?.hidden === true && document.querySelectorAll(".ak-model").length >= 2, null, { timeout: 4000 });
  await olayYay(sayfa, o2, { tur: "tur_bitti", durum: "hata", hata_turu: "kota", mesaj: "You've hit your usage limit." });
  await olayYay(sayfa, o2, oneri({ kimlik: "e2", model: "codex", yedek: "agy", adaylar: ["agy", "claude"], son_istek: "Testleri çalıştır" }));
  await olayYay(sayfa, o2, { tur: "tur_bitti", durum: "hata", hata_turu: "kota", mesaj: "quota" });
  await olayYay(sayfa, o2, oneri({ kimlik: "e3", model: "codex", yedek: null, adaylar: [], sifirlanma: null }));
  await sayfa.waitForSelector('.ak-yedek[data-kimlik="e3"]', { timeout: 3000 });
  const gor = { acik: "light", koyu: "dark" };
  for (const [ad, sema] of Object.entries(gor)) {
    await sayfa.emulateMedia({ colorScheme: sema });
    await sayfa.waitForTimeout(120);
    await sayfa.evaluate(() => { const k = document.querySelector(".akis-kaydir"); k.scrollTop = k.scrollHeight; });
    await sayfa.screenshot({ path: path.join(cikti, `yedek-${ad}.png`) });
    await sayfa.evaluate(() => document.querySelector('.ak-yedek[data-kimlik="e1"]').scrollIntoView({ block: "start" }));
    await sayfa.screenshot({ path: path.join(cikti, `yedek-kilitli-${ad}.png`) });
  }
  kontrol("konsol hatası yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("beklenmeyen hata yok", false, String(e?.stack || e));
  await sayfa.screenshot({ path: path.join(cikti, "yedek-hata.png") }).catch(() => {});
}
await t.bitir("duman_yedek");
