// Beyin ekranları (Kokpit, Görevler, Arama, Gözden geçir) ve Kurallar düzenleyici duman testi.
// Kullanım: node isci/masaustu/ui-test/duman_beyin.mjs
import path from "node:path";
import { baslat, servisIstek, cikti } from "./yardimci.mjs";

const t = await baslat({ genislik: 1360, yukseklik: 860 });
const { sayfa, kontrol } = t;
const foto = async (ad) => {
  for (const sema of ["light", "dark"]) {
    await sayfa.emulateMedia({ colorScheme: sema });
    await sayfa.waitForTimeout(120);
    await sayfa.screenshot({ path: path.join(cikti, `beyin-${ad}-${sema}.png`) });
  }
  await sayfa.emulateMedia({ colorScheme: "light" });
};
const isSec = async (kimlik) => {
  await sayfa.locator(`#sol .sol-is[data-is="${kimlik}"]`).first().click();
  await sayfa.waitForTimeout(80);
};
const git = async (ekran) => {
  await sayfa.locator(`#sol a[data-ekran="${ekran}"]`).click();
};

try {
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  // çağrı kaydı: hangi servis isteği hangi parametreyle gitti
  await sayfa.evaluate(() => {
    window.__c = [];
    const kaydet = (ad) => ({ [ad]: (p, onceki) => { window.__c.push([ad, JSON.parse(JSON.stringify(p))]); return onceki(p); } });
    window.sahteServis.ekle({ ...kaydet("beyin.gorev_olustur"), ...kaydet("beyin.gorev_durum"), ...kaydet("beyin.ara"), ...kaydet("kural.yaz"), ...kaydet("beyin.bagla"),
      "beyin.kokpit": (p, onceki) => {
        if (window.__kokpit === "throw") throw new window.sahteServis.Hata("ic_hata", "beklenmedik");
        const r = onceki(p);
        return window.__kokpit === "hata" ? { ...r, hata: "kokpit: Beyin komutu başarısız (çıkış 1)", durum: "sorun", maddeler: [], oneriler: [] } : r;
      } });
  });
  const cagrilar = (ad) => sayfa.evaluate((a) => window.__c.filter((c) => c[0] === a).map((c) => c[1]), ad);

  // ---- menüde kayıtlı ekranlar
  await isSec("is-5e6f7a8b");
  kontrol("GENEL grubunda Beyin ekranı var", await sayfa.locator('#gezinme a[data-ekran="beyin"]').count() === 1);
  kontrol("Bu işte bölümünde Kurallar ekranı var", await sayfa.locator('#sol-buiste a[data-ekran="kurallar"]').count() === 1);

  // ---- Kokpit
  await git("beyin");
  await sayfa.waitForSelector(".by-genel", { timeout: 5000 });
  kontrol("başlık Beyin", (await sayfa.locator("#ust-baslik").textContent()) === "Beyin");
  kontrol("dört sekme çizildi", await sayfa.locator(".by-sekme").count() === 4);
  kontrol("Kokpit sekmesi seçili", await sayfa.locator('.by-sekme[aria-selected="true"]').textContent() === "Kokpit");
  kontrol("kasa ve proje chip'i", (await sayfa.locator(".by-ust").textContent()).includes("Kasa: Beyin") && (await sayfa.locator(".by-ust").textContent()).includes("fatura-api"));
  kontrol("genel durum dikkat", await sayfa.locator(".by-genel.dikkat").count() === 1);
  kontrol("dokuz metrik kartı", await sayfa.locator(".by-metrik").count() === 9);
  kontrol("metrik değeri biçimli (Yeni sürüm var)", (await sayfa.locator('[data-madde="guncelleme"] .by-deger').textContent()) === "Yeni sürüm var");
  kontrol("öneriler listelendi", await sayfa.locator(".by-oneriler li").count() === 2);
  await foto("kokpit");

  // ---- Görevler
  await sayfa.locator('.by-sekme[data-sekme="gorevler"]').click();
  await sayfa.waitForSelector(".by-gorev", { timeout: 5000 });
  kontrol("adres sekmeyi taşır", (await sayfa.evaluate(() => location.hash)) === "#beyin/gorevler");
  kontrol("varsayılan filtre: açık görevler (3)", await sayfa.locator(".by-gorev").count() === 3);
  kontrol("filtre sayıları", (await sayfa.locator('.parcali [data-filtre="acik"]').textContent()) === "Açık 3"
    && (await sayfa.locator('.parcali [data-filtre="kapali"]').textContent()) === "Kapalı 1");
  await sayfa.locator('.parcali [data-filtre="tum"]').click();
  kontrol("Tümü filtresi 4 görev", await sayfa.locator(".by-gorev").count() === 4);
  kontrol("biten görev üstü çizili ve işaretli", await sayfa.locator('.by-gorev[data-durum="done"] .by-tik[aria-pressed="true"]').count() === 1);
  await sayfa.locator('.parcali [data-filtre="acik"]').click();

  // yeni görev (XSS içeren başlık metin olarak görünür)
  const xss = '<img src=x onerror="window.__xss=1"> Yedekleri doğrula';
  await sayfa.locator("#beyin-gorev-baslik").fill(xss);
  await sayfa.locator('button:has-text("Açıklama")').click();
  await sayfa.locator("#beyin-gorev-aciklama").fill("Haftalık yedek <b>kontrol</b> edilecek");
  await sayfa.locator("#beyin-gorev-baslik").press("Enter");
  await sayfa.waitForFunction(() => document.querySelectorAll(".by-gorev").length === 4, null, { timeout: 4000 });
  const yeniParam = (await cagrilar("beyin.gorev_olustur"))[0];
  kontrol("görev oluştur isteği gitti (iş + başlık + açıklama)", yeniParam?.is === "is-5e6f7a8b" && yeniParam.baslik === xss && yeniParam.aciklama.includes("kontrol"), JSON.stringify(yeniParam));
  kontrol("yeni görev listenin başında, başlık düz metin", (await sayfa.locator(".by-gorev .by-gorev-baslik").first().textContent()) === xss);
  kontrol("başlıktan DOM öğesi oluşmadı (XSS yok)", await sayfa.locator(".by-gorev img, .by-gorev b").count() === 0 && !(await sayfa.evaluate(() => window.__xss)));
  kontrol("giriş temizlendi", (await sayfa.locator("#beyin-gorev-baslik").inputValue()) === "");

  // durum değiştir (select) ve hızlı tamamla (daire)
  const ilk = sayfa.locator('.by-gorev[data-durum="active"]').nth(1);
  const id1 = await ilk.getAttribute("data-id");
  await ilk.locator("select").selectOption("blocked");
  await sayfa.waitForFunction((i) => document.querySelector(`.by-gorev[data-id="${i}"]`)?.dataset.durum === "blocked", id1, { timeout: 4000 });
  const dp = (await cagrilar("beyin.gorev_durum"))[0];
  kontrol("görev durum isteği gitti", dp?.id === id1 && dp.durum === "blocked" && dp.is === "is-5e6f7a8b", JSON.stringify(dp));
  const sayiOnce = await sayfa.locator(".by-gorev").count();
  await sayfa.locator(".by-gorev .by-tik").first().click();
  await sayfa.waitForFunction((n) => document.querySelectorAll(".by-gorev").length === n - 1, sayiOnce, { timeout: 4000 });
  kontrol("daireye basınca görev bitti olur ve açık listeden çıkar", (await cagrilar("beyin.gorev_durum")).at(-1).durum === "done");
  await foto("gorevler");

  // ---- Arama
  await sayfa.locator('.by-sekme[data-sekme="ara"]').click();
  await sayfa.waitForSelector("#beyin-ara-girdi", { timeout: 4000 });
  kontrol("arama ilk durumda yönlendirme metni", (await sayfa.locator(".by-sonuclar").textContent()).includes("Beyin'de ara"));
  await sayfa.locator("#beyin-ara-girdi").fill("SQLite");
  await sayfa.locator("#beyin-ara-girdi").press("Enter");
  await sayfa.waitForSelector(".by-sonuc", { timeout: 4000 });
  kontrol("arama sonucu çizildi (başlık, parça, kaynak)", (await sayfa.locator(".by-sonuc strong").first().textContent()) === "Mimari kararı"
    && (await sayfa.locator(".by-sonuc-yol").first().textContent()).includes("Mimari kararı.md"));
  kontrol("eşleşen sözcük vurgulandı", (await sayfa.locator(".by-sonuc mark").first().textContent()).toLowerCase() === "sqlite");
  kontrol("arama isteği proje sınırı olmadan gitti", (await cagrilar("beyin.ara"))[0].proje_sinirla === false);
  await sayfa.locator("#beyin-ara-sinirla").check();
  await sayfa.locator("#beyin-ara-girdi").fill("kurallar");
  await sayfa.locator("#beyin-ara-dugme").click();
  await sayfa.waitForFunction(() => document.querySelector(".by-sonuc strong")?.textContent === "Kurallar", null, { timeout: 4000 });
  kontrol("proje sınırı seçeneği istekle gider", (await cagrilar("beyin.ara")).at(-1).proje_sinirla === true);
  await sayfa.locator("#beyin-ara-girdi").fill("bulunamayacakkelime");
  await sayfa.locator("#beyin-ara-girdi").press("Enter");
  await sayfa.waitForSelector(".by-sonuclar .bos-durum h3", { timeout: 4000 });
  kontrol("sonuç yoksa boş durum", (await sayfa.locator(".by-sonuclar .bos-durum h3").textContent()) === "Eşleşen kayıt yok");

  // sonuç metni textContent (XSS yok)
  await sayfa.evaluate(() => window.sahteServis.ekle({ "beyin.ara": (p, onceki) => !window.__aramaXss ? onceki(p) : ({ ...onceki({ ...p, sorgu: "hepsi" }),
    sonuclar: [{ id: "x", baslik: "<img src=x onerror=\"window.__xss2=1\">Kötü başlık", kaynak: "a/<script>b</script>.md", tur: "not", durum: "", proje: "",
      parca: "<script>window.__xss3=1</script> parça <b>kalın</b>" }], bos: false }) }));
  await sayfa.evaluate(() => { window.__aramaXss = true; });
  await sayfa.locator("#beyin-ara-girdi").fill("zararlı");
  await sayfa.locator("#beyin-ara-girdi").press("Enter");
  await sayfa.waitForSelector(".by-sonuc", { timeout: 4000 });
  kontrol("arama parçası ve başlığı düz metin", await sayfa.locator(".by-sonuc img, .by-sonuc script, .by-sonuc b").count() === 0
    && (await sayfa.locator(".by-sonuc-parca").textContent()).includes("<script>window.__xss3=1</script>")
    && !(await sayfa.evaluate(() => window.__xss2 || window.__xss3)));
  await sayfa.evaluate(() => { window.__aramaXss = false; });
  await sayfa.locator("#beyin-ara-sinirla").uncheck();
  await sayfa.locator("#beyin-ara-girdi").fill("karar");
  await sayfa.locator("#beyin-ara-girdi").press("Enter");
  await sayfa.waitForSelector(".by-sonuc");
  await foto("arama");

  // ---- Gözden geçir
  await sayfa.locator('.by-sekme[data-sekme="gozden"]').click();
  await sayfa.waitForSelector(".by-ozet", { timeout: 4000 });
  kontrol("özet sayaçları çizildi", await sayfa.locator(".by-ozet").count() === 4 && (await sayfa.locator(".by-ozet.dikkat .by-ozet-sayi").first().textContent()) === "3");
  kontrol("eskiyen görev satırı", (await sayfa.locator('[data-kart="eskimis"]').textContent()).includes("PDF şablonu için yazı tipi seç")
    && (await sayfa.locator('[data-kart="eskimis"]').textContent()).includes("18 gün"));
  kontrol("altı kart", await sayfa.locator(".by-kart").count() === 6);
  await foto("gozden");

  // ---- Kokpit metriğinden sekme yönlendirmesi
  await sayfa.locator('.by-sekme[data-sekme="kokpit"]').click();
  await sayfa.waitForSelector('.by-metrik[data-madde="gelen_kutusu"]');
  await sayfa.locator('.by-metrik[data-madde="gelen_kutusu"]').click();
  await sayfa.waitForSelector(".by-ozet");
  kontrol("gelen kutusu metriği Gözden geçir'e götürür", (await sayfa.evaluate(() => location.hash)) === "#beyin/gozden");

  // ---- Servis hatası / komut hatası: hata penceresi değil satır içi şerit
  await sayfa.evaluate(() => { window.__kokpit = "hata"; });
  await sayfa.locator('.by-sekme[data-sekme="kokpit"]').click();
  await sayfa.locator("#beyin-yenile").click();
  await sayfa.waitForSelector(".by-serit.hata", { timeout: 4000 });
  kontrol("komut hatası satır içi şeritte, sayfa çalışır", (await sayfa.locator(".by-serit.hata").textContent()).includes("Beyin komutu başarısız") && await sayfa.locator(".by-sekme").count() === 4);
  await sayfa.evaluate(() => { window.__kokpit = "throw"; });
  await sayfa.locator("#beyin-yenile").click();
  await sayfa.waitForSelector(".by-serit.hata", { timeout: 4000 });
  kontrol("servis hatasında da şerit görünür", (await sayfa.locator(".by-serit.hata").textContent()).includes("beklenmedik"));
  await sayfa.evaluate(() => { window.__kokpit = null; });

  // ---- Kurallar düzenleyici (Beyin bağlı iş)
  await git("kurallar");
  await sayfa.waitForSelector("#kurallar-metin", { timeout: 5000 });
  kontrol("başlık Kurallar", (await sayfa.locator("#ust-baslik").textContent()) === "Kurallar");
  kontrol("Beyin yeri ve kaynak gösterilir", (await sayfa.locator(".ku-yer").textContent()).includes("Beyin kasası") && (await sayfa.locator(".ku-yer").textContent()).includes("Kurallar.md"));
  kontrol("kural metni yüklendi", (await sayfa.locator("#kurallar-metin").inputValue()).includes("Her zaman Türkçe yaz"));
  kontrol("genel kurallar salt okunur gösterilir", (await sayfa.locator(".ku-genel-metin").first().textContent()).includes("saygılı Türkçe")
    && await sayfa.locator(".ku-genel-kart textarea").count() === 0);
  kontrol("değişiklik yokken Kaydet kapalı", await sayfa.locator("#kurallar-kaydet").isDisabled());
  await foto("kurallar");
  const metin0 = await sayfa.locator("#kurallar-metin").inputValue();
  await sayfa.locator("#kurallar-metin").click();
  await sayfa.keyboard.press("Control+End");
  await sayfa.keyboard.type("- Kısa yaz");
  kontrol("kirli göstergesi ve Kaydet açık", await sayfa.locator(".ku-degisti").isVisible() && await sayfa.locator("#kurallar-kaydet").isEnabled());
  await sayfa.keyboard.press("Control+s");
  await sayfa.waitForFunction(() => document.querySelector(".ku-degisti")?.hidden, null, { timeout: 4000 });
  const yaz1 = (await cagrilar("kural.yaz"))[0];
  kontrol("Ctrl+S kaydeder; istek sha256 ile gider", yaz1.is === "is-5e6f7a8b" && yaz1.icerik === metin0 + "- Kısa yaz" && !!yaz1.sha256, JSON.stringify(yaz1).slice(0, 200));
  kontrol("kaydedilince kirli göstergesi kalkar", await sayfa.locator("#kurallar-kaydet").isDisabled());

  // çakışma: dosya dışarıdan değişti
  await servisIstek(sayfa, "__test.kural_degistir", { is: "is-5e6f7a8b", icerik: "# Kurallar\n- Dışarıdan eklenen kural\n" });
  await sayfa.locator("#kurallar-metin").click();
  await sayfa.keyboard.press("Control+End");
  await sayfa.keyboard.type("\n- Benim son maddem");
  await sayfa.locator("#kurallar-kaydet").click();
  await sayfa.waitForSelector("#kurallar-cakisma", { timeout: 4000 });
  kontrol("çakışmada 'Dosya değişti, yeniden yükle' iletisi", (await sayfa.locator("#kurallar-cakisma").textContent()).includes("Dosya değişti, yeniden yükle"));
  kontrol("çakışmada yazılanlar kaybolmaz", (await sayfa.locator("#kurallar-metin").inputValue()).includes("Benim son maddem"));
  await foto("kurallar-cakisma");
  await sayfa.locator("#kurallar-koru").click();
  await sayfa.waitForFunction(() => !document.querySelector("#kurallar-cakisma"), null, { timeout: 4000 });
  kontrol("Metnimi koru: metin kalır, şerit kalkar, Kaydet açık", (await sayfa.locator("#kurallar-metin").inputValue()).includes("Benim son maddem") && await sayfa.locator("#kurallar-kaydet").isEnabled());
  await servisIstek(sayfa, "__test.kural_degistir", { is: "is-5e6f7a8b", icerik: "# Kurallar\n- İkinci dış değişiklik\n" });
  await sayfa.locator("#kurallar-kaydet").click();
  await sayfa.waitForSelector("#kurallar-yukle", { timeout: 4000 });
  await sayfa.locator("#kurallar-yukle").click();
  await sayfa.waitForFunction(() => document.querySelector("#kurallar-metin")?.value.includes("İkinci dış değişiklik"), null, { timeout: 4000 });
  kontrol("Yeniden yükle güncel dosyayı getirir, çakışma şeridi kalkar", !(await sayfa.locator("#kurallar-cakisma").count()) && await sayfa.locator("#kurallar-kaydet").isDisabled());

  // ---- Beyin'e bağlı olmayan iş: yerel kurallar + kasa yok boş durumu
  await isSec("is-1a2b3c4d");
  await sayfa.waitForSelector("#kurallar-metin, .by-bos", { timeout: 4000 }).catch(() => {});
  await git("kurallar");
  await sayfa.waitForFunction(() => document.querySelector(".ku-yer")?.textContent.includes("Yerel dosya"), null, { timeout: 4000 });
  kontrol("bağsız işte yerel dosya (.isci/Kurallar.md) ve boş metin", (await sayfa.locator(".ku-yer").textContent()).includes(".isci/Kurallar.md")
    && (await sayfa.locator("#kurallar-metin").inputValue()) === "");
  kontrol("bağsız işte genel kural yok iletisi", (await sayfa.locator(".ku-genel-liste").textContent()).includes("Beyin kasası bağlı işlerde"));
  await sayfa.locator("#kurallar-metin").fill("- Emoji kullan 🎬");
  await sayfa.locator("#kurallar-kaydet").click();
  await sayfa.waitForFunction(() => document.querySelector(".ku-degisti")?.hidden, null, { timeout: 4000 });
  kontrol("yerel kural kaydı", (await cagrilar("kural.yaz")).at(-1).is === "is-1a2b3c4d");

  await git("beyin");
  await sayfa.waitForSelector(".by-bos", { timeout: 5000 });
  kontrol("kasa yoksa hata penceresi değil boş durum", (await sayfa.locator(".by-bos h3").textContent()) === "Beyin kasası bağlı değil"
    && await sayfa.locator("#beyin-kasa-bagla").isEnabled() && await sayfa.locator(".by-sekme").isHidden().catch(() => true));
  kontrol("boş durumda kasa durum chip'i", (await sayfa.locator(".by-ust").textContent()).includes("Kasa yok"));
  kontrol("yerel bellek bilgisi", (await sayfa.locator(".by-bos").textContent()).includes("Yerel bellek"));
  await foto("kasa-yok");
  await sayfa.locator("#beyin-kasa-bagla").click();
  await sayfa.waitForSelector(".by-bag-form:not([hidden])", { timeout: 4000 });
  kontrol("kasa bulunamazsa yol alanı açılır", (await sayfa.locator(".by-bag-durum").textContent()).includes("Kasa klasörünü seçin"));
  await sayfa.locator(".by-bag-form input").fill("/Users/ornek/Beyin");
  await sayfa.locator(".by-bag-form .birincil").click();
  await sayfa.waitForSelector(".by-genel", { timeout: 5000 });
  kontrol("kasa bağlanınca sekmeler gelir", (await cagrilar("beyin.bagla")).at(-1).kasa === "/Users/ornek/Beyin" && await sayfa.locator(".by-genel").count() === 1);

  // iş yokken (aktif iş yok) yönlendirme metni
  await isSec("is-5e6f7a8b");
  await git("beyin");
  await sayfa.waitForSelector(".by-genel");
  kontrol("konsolda hata yok", t.konsolHatalari.length === 0, t.konsolHatalari.join(" | "));
} catch (e) {
  kontrol("test beklenmedik hata verdi", false, String(e?.stack || e));
  await sayfa.screenshot({ path: path.join(cikti, "beyin-hata.png") }).catch(() => {});
  console.log(await sayfa.evaluate(() => [location.hash, document.querySelector("#icerik")?.innerHTML.slice(0, 400)]).catch(() => ""));
}
await t.bitir("Beyin duman testi");
