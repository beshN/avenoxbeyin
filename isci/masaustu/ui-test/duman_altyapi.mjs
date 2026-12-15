// Faz 2 UI altyapı duman testi: kayıt defteri (ekran, kart, sohbet başlığı düğmesi, giriş kancası, önizleme), "islendi" yanıtı.
// Kullanım: node isci/masaustu/ui-test/duman_altyapi.mjs
import { baslat, servisIstek, olayYay } from "./yardimci.mjs";

const t = await baslat();
const { sayfa, kontrol } = t;
try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 5000 });

  // ---- kayıt defteri (sohbet açılmadan önce kayıtlanan kancalar sohbet açılırken bağlanır)
  await sayfa.evaluate(async () => {
    const { h } = await import("/js/temel.js");
    const k = await import("/js/studyo/kayit.js");
    window.__kancaSayac = 0; window.__kancaBirak = 0;
    k.ekranKaydet({ ad: "deneme-genel", baslik: "Deneme Genel", menu: "Deneme G", ikon: "bellek", bolum: "genel", sira: 9999,
      ciz: (kok) => { kok.replaceChildren(h("div#deneme-genel-icerik", "genel ekran")); } });
    k.ekranKaydet({ ad: "deneme-bu", baslik: "Deneme Bu İş", ikon: "skill", bolum: "bu_iste", sira: 1,
      ciz: (kok, parametre) => { kok.replaceChildren(h("div#deneme-bu-icerik", "bu işte ekran " + parametre)); } });
    k.kartKaydet("deneme_kart", (o) => {
      const el = h("div.deneme-kart", { dataset: { kimlik: o.kimlik } }, o.metin);
      el.guncelle = (y) => { el.textContent = y.metin; };
      return el;
    });
    k.sohbetUstuKaydet((b) => h("button#deneme-ust.dugme.sade.kucuk.ust-ikon", { type: "button", dataset: { oturum: b.oturum } }, "D"));
    k.girisKancasiKaydet(({ kutu }) => {
      window.__kancaSayac++;
      const f = () => { window.__kancaGirdi = kutu.value; };
      kutu.addEventListener("input", f);
      return () => { window.__kancaBirak++; kutu.removeEventListener("input", f); };
    });
    k.onizlemeKaydet("video", (is_, yol, bilgi) => h("div.deneme-video", `özel video: ${yol} ${bilgi.tur}`));
  });

  // ---- ekranlar: menüde görünür ve açılır
  await sayfa.waitForSelector('#sol a[data-ekran="deneme-genel"]', { timeout: 3000 });
  kontrol("GENEL grubunda kayıtlı ekran var", await sayfa.locator('#gezinme a[data-ekran="deneme-genel"]').count() === 1);
  kontrol("GENEL ekranı yerleşik ekranların sonunda", await sayfa.evaluate(() => {
    const l = [...document.querySelectorAll("#gezinme a[data-ekran]")].map((a) => a.dataset.ekran);
    return l.includes("ayarlar") && l.indexOf("deneme-genel") > l.indexOf("ayarlar");
  }));
  kontrol("Bu işte bölümünde kayıtlı ekran var", await sayfa.locator('#sol-buiste a[data-ekran="deneme-bu"]').count() === 1);
  await sayfa.locator('#gezinme a[data-ekran="deneme-genel"]').click();
  await sayfa.waitForSelector("#deneme-genel-icerik", { timeout: 3000 });
  kontrol("kayıtlı ekran açılır, başlık ve işaret doğru", (await sayfa.locator("#ust-baslik").textContent()) === "Deneme Genel"
    && await sayfa.locator('#sol a[data-ekran="deneme-genel"]').getAttribute("aria-current") === "page");
  await sayfa.locator('#sol-buiste a[data-ekran="deneme-bu"]').click();
  await sayfa.waitForSelector("#deneme-bu-icerik", { timeout: 3000 });
  kontrol("bu_iste ekranı açılır", true);
  kontrol("kayıtlı ekranlar kısayol numarası almaz", await sayfa.locator("#sol a[data-ekran^=deneme] .kisa").count() === 0);
  await sayfa.locator("#yeni-sohbet").click();
  await sayfa.waitForSelector(".sohbet-ust", { timeout: 3000 });
  await sayfa.waitForSelector(".sohbet-girdi:not([disabled])", { timeout: 5000 });

  // ---- sohbet başlığı düğmesi, giriş kancası
  kontrol("sohbet başlığında kayıtlı düğme görünür", await sayfa.locator(".sohbet-ust #deneme-ust").count() === 1);
  kontrol("giriş kancası bağlandı", await sayfa.evaluate(() => window.__kancaSayac) >= 1);
  await sayfa.locator(".sohbet-girdi").fill("kanca deneme");
  await sayfa.locator(".sohbet-girdi").dispatchEvent("input");
  kontrol("giriş kancası mesaj kutusunu dinler", await sayfa.evaluate(() => window.__kancaGirdi) === "kanca deneme");
  await sayfa.locator(".sohbet-girdi").fill("");

  // ---- kayıtlı kart: aynı kimlikli ikinci olay karta güncelle çağırır
  const oturum = await sayfa.evaluate(() => document.querySelector(".sohbet").dataset.oturum);
  await olayYay(sayfa, oturum, { tur: "deneme_kart", kimlik: "k1", metin: "birinci" });
  await sayfa.waitForSelector(".deneme-kart", { timeout: 3000 });
  await olayYay(sayfa, oturum, { tur: "deneme_kart", kimlik: "k1", metin: "ikinci" });
  await sayfa.waitForFunction(() => document.querySelector(".deneme-kart")?.textContent === "ikinci", null, { timeout: 3000 });
  kontrol("aynı kimlikli olay kartı günceller, tek öğe kalır", await sayfa.locator(".deneme-kart").count() === 1);
  await olayYay(sayfa, oturum, { tur: "deneme_kart", kimlik: "k2", metin: "diğer" });
  await sayfa.waitForFunction(() => document.querySelectorAll(".deneme-kart").length === 2, null, { timeout: 3000 });
  kontrol("farklı kimlik yeni kart açar", true);
  await olayYay(sayfa, oturum, { tur: "kayitsiz_tur", kimlik: "z", metin: "x" });
  await sayfa.waitForTimeout(150);
  kontrol("kayıtsız tür sessizce yok sayılır", await sayfa.locator(".deneme-kart").count() === 2 && t.konsolHatalari.length === 0);

  // geçmişten yeniden çizim: başka sohbete geçip dön
  await sayfa.evaluate(async () => { const { yeniSohbet } = await import("/js/studyo/kabuk.js"); await yeniSohbet(); });
  await sayfa.waitForFunction((o) => document.querySelector(".sohbet")?.dataset.oturum !== o, oturum, { timeout: 3000 });
  await sayfa.evaluate(async (o) => { const { durumDegistir } = await import("/js/studyo/kabuk.js"); durumDegistir({ aktifOturum: o }); }, oturum);
  await sayfa.waitForFunction(() => document.querySelectorAll(".deneme-kart").length === 2, null, { timeout: 3000 });
  kontrol("geçmişten yeniden çizimde kartlar kimliğe göre birleşir", (await sayfa.locator(".deneme-kart").first().textContent()) === "ikinci");
  kontrol("sohbet değişince giriş kancası bırakıldı", await sayfa.evaluate(() => window.__kancaBirak) >= 1);

  // ---- önizleme çizicisi
  const oz = await sayfa.evaluate(async () => {
    const m = await import("/js/studyo/onizleme.js");
    const kok = m.dosyaGorunumu({ kimlik: "is-1a2b3c4d", klasor: "/Users/ornek/Kanal İşleri" }, "ciktilar/a.mp4");
    await new Promise((r) => setTimeout(r, 400));
    const md = m.dosyaGorunumu({ kimlik: "is-1a2b3c4d", klasor: "/x" }, "not.md");
    await new Promise((r) => setTimeout(r, 400));
    return { video: kok.textContent, md: md.querySelector(".on-metin") !== null };
  });
  kontrol("kayıtlı önizleme çizicisi video için kullanılır", oz.video === "özel video: ciktilar/a.mp4 video", oz.video);
  kontrol("kayıtsız türler varsayılan çizimde kalır", oz.md);

  // ---- oturum.gonder "islendi": tur başlamaz
  await sayfa.evaluate(() => window.sahteServis.ekle({
    "oturum.gonder": (p, onceki) => (p.metin.startsWith("/islendi") ? { durum: "islendi" } : onceki(p)),
  }));
  await sayfa.locator(".sohbet-girdi").fill("/islendi deneme");
  await sayfa.locator(".gonder").click();
  await sayfa.waitForTimeout(500);
  kontrol("islendi yanıtında Durdur görünmez", await sayfa.locator(".durdur").isHidden());
  kontrol("islendi yanıtında sırada rozeti yok", await sayfa.locator(".sirada-rozet").count() === 0);
  kontrol("islendi sonrası giriş etkin", await sayfa.locator(".sohbet-girdi").isEnabled());
  // normal gönderim hâlâ turu başlatır (ekle: onceki zinciri çalışıyor)
  await sayfa.locator(".sohbet-girdi").fill("merhaba");
  await sayfa.locator(".gonder").click();
  await sayfa.waitForSelector(".durdur:not([hidden])", { timeout: 3000 });
  kontrol("sahteServis.ekle onceki gerçeklemeyi zincirler", true);
  kontrol("ekle ile eklenen yöntem yoksa onceki undefined", await sayfa.evaluate(async () => {
    window.sahteServis.ekle({ "ek.deneme": (p, onceki) => ({ onceki: onceki === undefined, p }) });
    const { istek } = await import("/js/servis.js");
    return (await istek("ek.deneme", { a: 1 })).onceki;
  }));

  kontrol("konsolda hata yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("test beklenmedik hata verdi", false, String(e?.stack || e));
}
await t.bitir("altyapı duman testi");
