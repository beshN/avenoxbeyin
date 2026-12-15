// Skill'ler ekranı duman testi: liste, Kur (plan penceresi + onay), Vazgeç, Güncelle, boş durum, açık/koyu ekran görüntüsü.
// Kullanım: node isci/masaustu/ui-test/duman_skiller.mjs
import { baslat, servisIstek, cikti } from "./yardimci.mjs";
import path from "node:path";

const t = await baslat();
const { sayfa, kontrol } = t;
const gecmis = () => servisIstek(sayfa, "__test.skill_gecmis");
try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.waitForSelector('#gezinme a[data-ekran="skiller"]', { timeout: 5000 });
  kontrol("GENEL grubunda Skill'ler menüsü var", await sayfa.locator('#gezinme a[data-ekran="skiller"]').count() === 1);
  await sayfa.locator('#gezinme a[data-ekran="skiller"]').click();
  await sayfa.waitForSelector(".skiller-kart", { timeout: 5000 });
  kontrol("başlık Skill'ler", (await sayfa.locator("#ust-baslik").textContent()) === "Skill'ler");

  // ---- liste
  kontrol("kurulu skill'ler çizilir", await sayfa.locator("#skiller-kurulu .skiller-kart").count() === 5);
  kontrol("istemci rozetleri var", await sayfa.locator('.skiller-kart[data-skill="beyin"] .skiller-istemciler .rozet').count() === 3
    && await sayfa.locator('.skiller-kart[data-skill="veri-cek"] .skiller-istemciler .rozet').count() === 2);
  kontrol("paketler çizilir", await sayfa.locator("#skiller-paketler .skiller-paket").count() === 5);
  kontrol("kurulu paket 'Kurulu' ve güncelleme rozeti taşır", await sayfa.locator('.skiller-paket[data-paket="ruya"] .rozet.iyi').count() === 1
    && await sayfa.locator('.skiller-paket[data-paket="ruya"] .rozet.uyari').count() === 1);
  kontrol("kurulu skill kartında 'Güncelleme var' rozeti", await sayfa.locator('.skiller-kart[data-skill="ruya"] .rozet.uyari').count() === 1);

  // ---- ekran görüntüleri (açık/koyu)
  for (const tema of ["light", "dark"]) {
    await sayfa.emulateMedia({ colorScheme: tema });
    await sayfa.waitForTimeout(150);
    await sayfa.screenshot({ path: path.join(cikti, `skiller-${tema}.png`) });
  }
  await sayfa.emulateMedia({ colorScheme: "light" });

  // ---- Vazgeç hiçbir istek göndermez
  await sayfa.locator('.skiller-paket[data-paket="video-motoru"] [data-eylem="kur"]').click();
  await sayfa.waitForSelector(".pencere", { timeout: 3000 });
  const pencere = await sayfa.locator(".pencere").innerText();
  kontrol("plan penceresi paket adını ve özeti gösterir", pencere.includes("video-motoru kurulsun mu?") && /7 dosya/.test(pencere), pencere);
  kontrol("plan penceresi çalıştırılabilir betiği uyarır", pencere.includes("on-kontrol.py") && pencere.includes("çalıştırılabilir"), pencere);
  await sayfa.screenshot({ path: path.join(cikti, "skiller-plan.png") });
  await sayfa.locator(".pencere-alt .dugme", { hasText: "Vazgeç" }).click();
  await sayfa.waitForSelector(".pencere", { state: "detached", timeout: 3000 });
  kontrol("Vazgeç skill.kur göndermez", (await gecmis()).length === 0);
  kontrol("Vazgeç sonrası düğme yeniden kullanılabilir", await sayfa.locator('.skiller-paket[data-paket="video-motoru"] [data-eylem="kur"]').isEnabled());

  // ---- Kur → plan penceresi → onay → skill.kur {onay:true}
  await sayfa.locator('.skiller-paket[data-paket="video-motoru"] [data-eylem="kur"]').click();
  await sayfa.waitForSelector(".pencere", { timeout: 3000 });
  await sayfa.locator(".pencere-alt .dugme.birincil").click();
  await sayfa.waitForSelector('.skiller-kart[data-skill="video-motoru"]', { timeout: 4000 });
  const g = await gecmis();
  kontrol("onaydan sonra skill.kur çağrıldı", g.length === 1 && g[0].yontem === "skill.kur" && g[0].paket === "video-motoru", JSON.stringify(g));
  kontrol("kurulu listesine eklendi, paket 'Kurulu' oldu", await sayfa.locator("#skiller-kurulu .skiller-kart").count() === 6
    && await sayfa.locator('.skiller-paket[data-paket="video-motoru"] .rozet.iyi').count() === 1
    && await sayfa.locator('.skiller-paket[data-paket="video-motoru"] [data-eylem="kur"]').count() === 0);

  // ---- Güncelle
  await sayfa.locator('.skiller-paket[data-paket="ruya"] [data-eylem="guncelle"]').click();
  await sayfa.waitForSelector(".pencere", { timeout: 3000 });
  await sayfa.locator(".pencere-alt .dugme", { hasText: "Vazgeç" }).click();
  await sayfa.waitForSelector(".pencere", { state: "detached", timeout: 3000 });
  kontrol("Güncelle'de Vazgeç istek göndermez", (await gecmis()).length === 1);
  await sayfa.locator('.skiller-paket[data-paket="ruya"] [data-eylem="guncelle"]').click();
  await sayfa.waitForSelector(".pencere", { timeout: 3000 });
  await sayfa.locator(".pencere-alt .dugme.birincil").click();
  await sayfa.waitForSelector('.skiller-paket[data-paket="ruya"] [data-eylem="guncelle"]', { state: "detached", timeout: 4000 });
  const g2 = await gecmis();
  kontrol("skill.guncelle çağrıldı, güncelleme rozeti kalktı", g2.length === 2 && g2[1].yontem === "skill.guncelle" && g2[1].ad === "ruya"
    && await sayfa.locator(".skiller-kart .rozet.uyari").count() === 0);

  // ---- kasa yok: boş durum + Kasa bağla (hata penceresi/tost yok)
  await servisIstek(sayfa, "__test.skill_kasa", { acik: false });
  await sayfa.locator("#skiller-yenile").click();
  await sayfa.waitForSelector("#skiller-bos", { timeout: 4000 });
  kontrol("kasa yoksa boş durum gösterilir", await sayfa.locator("#skiller-kasa-bagla").count() === 1
    && (await sayfa.locator("#skiller-bos").innerText()).includes("Beyin kasası bağlı değil"));
  kontrol("kasa yoksa liste ve hata yok", await sayfa.locator(".skiller-kart, .skiller-paket, .uyari-not.kirmizi, .tost.hata").count() === 0);
  for (const tema of ["light", "dark"]) {
    await sayfa.emulateMedia({ colorScheme: tema });
    await sayfa.waitForTimeout(150);
    await sayfa.screenshot({ path: path.join(cikti, `skiller-bos-${tema}.png`) });
  }
  await sayfa.emulateMedia({ colorScheme: "light" });
  await sayfa.locator("#skiller-kasa-bagla").click();
  await sayfa.waitForSelector(".skiller-kart", { timeout: 4000 });
  kontrol("Kasa bağla sonrası liste gelir", await sayfa.locator("#skiller-bos").count() === 0);

  kontrol("konsolda hata yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  console.log("  FAIL beklenmeyen hata — " + (e?.stack || e));
  await sayfa.screenshot({ path: path.join(cikti, "skiller-hata.png") }).catch(() => {});
  t.kontrol("istisna yok", false);
}
await t.bitir("Skill'ler duman testi");
