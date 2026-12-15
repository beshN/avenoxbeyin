// Yeni iş sihirbazı (tasarım 8.4): modal pencere; Promise<Is|null> döner.
import { h, bosalt, ikon, hataTost, tost, pencereAc, parcali, klasorSecici, panoyaKopyala, ISCILER, STUDYO_MODELLERI } from "../temel.js";
import { istek } from "../servis.js";
import { klasorSec } from "../api.js";
import { durumDegistir, islerYenile } from "./kabuk.js";

const MODELLER = STUDYO_MODELLERI;
const ISTEGE_BAGLI = ["agy", "opencode"]; // kurulu değilse izinli kutusu boş gelir
const modelAd = (m) => ISCILER[m]?.ad || m;
const virgullu = (s) => String(s || "").split(",").map((x) => x.trim()).filter(Boolean);

function alan(etiket, girdi, not) {
  return h("div.alan", h("label", etiket), girdi, not ? h("div.not", not) : null);
}

export async function isSihirbazi({ tur: baslangicTur = "uretim" } = {}) {
  let ortamBilgi = null;
  try { ortamBilgi = await istek("ortam.oku"); } catch { /* servis yoksa tüm modeller açık görünür */ }
  const kurulu = (m) => ortamBilgi?.modeller?.[m]?.kurulu !== false;
  const kasaVar = !!ortamBilgi?.kasa;

  return new Promise((coz) => {
    let sonuc = null;
    let tur = baslangicTur === "kod" ? "kod" : "uretim";
    let klasorElle = false;

    const ad = h("input.girdi", { type: "text", id: "sih-ad", placeholder: "Kanal videoları", maxlength: "80", "aria-label": "İşin adı" });
    const turSecici = parcali([["uretim", "Üretim / çalışma alanı"], ["kod", "Kod projesi"]], tur, (t) => { tur = t; turUygula(); });
    turSecici.id = "sih-tur";
    const klasor = klasorSecici({ deger: "", sec: async () => { try { return await klasorSec(); } catch (e) { hataTost(e, "Klasör seçilemedi"); return null; } },
      degisti: () => { klasorElle = true; } });
    const klasorNot = h("div.not");
    const model = h("select.secim", { id: "sih-model", "aria-label": "Varsayılan model" },
      MODELLER.map((m) => h("option", { value: m, disabled: !kurulu(m) }, modelAd(m) + (kurulu(m) ? "" : " (kurulu değil)"))));
    const izinKutulari = MODELLER.map((m) => ({ m, kutu: h("input", { type: "checkbox", checked: !ISTEGE_BAGLI.includes(m) || kurulu(m), disabled: !kurulu(m), dataset: { model: m } }) }));
    const izin = h("div.onay-satir", izinKutulari.map(({ m, kutu }) => h("label.onay", kutu, modelAd(m))));
    const kurallar = h("textarea.metin-alani", { id: "sih-kurallar", rows: 3, placeholder: "Bu işte hep geçerli kurallar (isteğe bağlı)", "aria-label": "Kurallar" });
    const testKomutu = h("input.girdi", { type: "text", id: "sih-test", placeholder: "npm test", "aria-label": "Test komutu" });
    const izinliKomutlar = h("input.girdi", { type: "text", id: "sih-komutlar", placeholder: "npm test, git status", "aria-label": "İzinli komutlar" });
    const codexAg = h("input", { type: "checkbox", id: "sih-codex-ag" });
    const beyin = h("input", { type: "checkbox", id: "sih-beyin", checked: kasaVar, disabled: !kasaVar });
    const hata = h("div.sih-hata", { role: "alert", hidden: true });

    const kodAlanlari = [alan("Test komutu", testKomutu, "Bitirmeden önce çalıştırılır."), alan("İzinli komutlar (virgülle)", izinliKomutlar, "Onay sormadan çalışabilecek komutlar.")];
    const uretimAlanlari = [h("div.alan", h("label.onay", codexAg, "Codex ağ erişimi"), h("div.not", "Varsayılan kapalı; açılırsa Codex bu işte internete çıkabilir."))];
    const kodKutu = h("div.form-yigin.sih-kod", kodAlanlari);
    const uretimKutu = h("div.form-yigin.sih-uretim", uretimAlanlari);

    function varsayilanKlasor() { return "~/Isci/" + (ad.value.trim() || "yeni-is"); }
    function turUygula() {
      kodKutu.hidden = tur !== "kod";
      uretimKutu.hidden = tur !== "uretim";
      if (tur === "uretim") {
        klasorNot.textContent = "Boş bırakılırsa " + varsayilanKlasor() + " oluşturulur (referanslar, ciktilar, notlar alt klasörleriyle).";
        if (!klasorElle) klasor.ayarla("");
      } else {
        klasorNot.textContent = "Var olan proje (git) klasörünü seçin.";
        if (!klasorElle) klasor.ayarla("");
      }
    }
    ad.addEventListener("input", () => { if (tur === "uretim") turUygula(); });

    const iptal = h("button.dugme", { type: "button", id: "sih-iptal", on: { click: () => perde.kapat() } }, "İptal");
    const olustur = h("button.dugme.birincil", { type: "button", id: "sih-olustur", on: { click: gonder } }, "Oluştur");

    async function gonder() {
      hata.hidden = true;
      const adDeger = ad.value.trim();
      if (!adDeger) { ad.focus(); hata.hidden = false; hata.textContent = "İşin adı gerekli."; return; }
      let yol = (klasor.deger() || "").trim();
      if (tur === "kod" && !yol) { hata.hidden = false; hata.textContent = "Kod projesi için klasör seçin."; return; }
      if (tur === "uretim" && !yol) yol = varsayilanKlasor();
      const izinli = izinKutulari.filter(({ kutu }) => kutu.checked).map(({ m }) => m);
      if (!izinli.includes(model.value)) izinli.unshift(model.value);
      const params = { ad: adDeger, tur, klasor: yol, varsayilan_model: model.value, izinli_modeller: izinli, beyin: beyin.checked };
      if (kurallar.value.trim()) params.kurallar = kurallar.value.trim();
      if (tur === "kod") {
        if (testKomutu.value.trim()) params.test_komutu = testKomutu.value.trim();
        const k = virgullu(izinliKomutlar.value);
        if (k.length) params.izinli_komutlar = k;
      } else params.codex_ag = codexAg.checked;
      olustur.disabled = true;
      try {
        const is = await istek("is.olustur", params);
        sonuc = is;
        await islerYenile();
        durumDegistir({ aktifIs: is.kimlik, aktifOturum: null });
        const elle = [is.beyin_durum, is.beyin_baglama, is.durum === "elle" ? is : null].find((b) => b?.durum === "elle");
        const b = is.beyin_durum || is.beyin_baglama;
        if (elle?.komut) elleAdimi(elle);
        else {
          // Servis Beyin'i bağlayamadığını "elle" dışında da bildirebilir (örn. kasa_yok): sessizce geçme.
          if (b && b.durum && b.durum !== "bagli") tost("Beyin bağlanamadı", b.durum === "kasa_yok" ? "Beyin kasası bulunamadı; işi Beyin olmadan kullanabilirsiniz." : String(b.hata || b.durum), "uyari");
          perde.kapat();
        }
      } catch (e) {
        hata.hidden = false;
        hata.textContent = e?.message || "İş oluşturulamadı.";
        olustur.disabled = false;
      }
    }

    function elleAdimi(b) {
      const komut = h("pre.ham.sih-komut", { id: "sih-komut" }, b.komut);
      bosalt(icerik,
        h("div.pencere-govde", h("h2", "İş oluşturuldu"),
          h("p", "Beyin bağlantısı otomatik tamamlanamadı" + (b.hata ? " (" + b.hata + ")" : "") + ". Aşağıdaki komutu bir terminalde çalıştırarak bağlayabilirsiniz."),
          komut,
          h("div.form-alt", h("button.dugme", { type: "button", on: { click: () => panoyaKopyala(b.komut, "Komut kopyalandı") } }, ikon("kopya"), "Kopyala"))),
        h("div.pencere-alt", h("button.dugme.birincil", { type: "button", id: "sih-tamam", on: { click: () => perde.kapat() } }, "Tamam")));
    }

    const icerik = h("div.pencere.sihirbaz", { role: "dialog", "aria-modal": "true", "aria-labelledby": "sih-baslik", id: "is-sihirbaz" },
      h("div.pencere-govde", h("h2#sih-baslik", "Yeni iş"),
        h("div.form-yigin",
          alan("Ad", ad),
          alan("Tür", turSecici),
          alan("Klasör", klasor, null), klasorNot,
          h("div.sih-satir", alan("Varsayılan model", model), alan("Alt ajan olabilecekler", izin)),
          alan("Kurallar", kurallar),
          kodKutu, uretimKutu,
          h("div.alan", h("label.onay", beyin, "Beyin projesi bağla"),
            h("div.not", kasaVar ? "İşin belleği ve kuralları Beyin kasasında tutulur." : "Beyin kasası bulunamadı; İlk açılıştan ya da Ayarlar'dan kasa seçebilirsiniz.")),
          hata)),
      h("div.pencere-alt", iptal, olustur));
    const perde = pencereAc(icerik, { kapaninca: () => coz(sonuc) });
    turUygula();
    ad.focus();
  });
}
