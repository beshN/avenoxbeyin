// Sağ panel "Bağlam": modellerin bu iş için gördüğü kurallar ve bellek.
// Kuralları/belleği veren ayrı bir servis yöntemi yok; iş klasöründeki .isci/ dosyaları dosya.oku / dosya.liste ile okunur.
import { h, bosalt, ikon, mdCiz, ISCILER } from "../temel.js";
import { istek } from "../servis.js";
import { simge } from "./simgeler.js";
import { klasoruAc } from "./yan.js";

const tamAd = (is_) => (is_.tur === "uretim" ? "Üretim alanı" : "Kod projesi");

function bolum(baslik, ...govde) {
  return h("section.baglam-bolum", h("div.panel-etiket", h("span", baslik)), ...govde);
}
const satir = (ad, deger) => h("div.baglam-satir", h("span.baglam-ad", ad), h("div.baglam-deger", deger));
const cipler = (l, bos) => (l?.length ? h("div.baglam-cipler", l.map((x) => h("span.baglam-cip", x))) : h("span.soluk", bos));

export function baglamPaneli(is_) {
  const kok = h("div.baglam", { dataset: { is: is_.kimlik } });
  let nesil = 0;

  async function kurallar() {
    const yer = h("div.baglam-kutu", h("div.panel-bos", "Okunuyor…"));
    let s = null;
    try { s = await istek("dosya.oku", { is: is_.kimlik, yol: ".isci/Kurallar.md" }); } catch { s = null; }
    const metin = s && (s.tur === "markdown" || s.tur === "metin") ? String(s.icerik || "").trim() : "";
    const beyinNot = is_.beyin?.kasa ? h("div.baglam-not", simge("baglam"),
      h("span", "Kurallar Beyin kasasında tutulur", is_.beyin.proje ? ` (proje: ${is_.beyin.proje})` : "", "; modeller bunları oturum başında görür.")) : null;
    bosalt(yer, beyinNot,
      metin ? h("div.baglam-metin.kural-metin", mdCiz(metin))
        : h("div.panel-bos", "Bu iş için yerel kural yazılmamış.", is_.beyin?.kasa ? "" : " Kuralları iş klasöründeki .isci/Kurallar.md dosyasına yazabilirsiniz."));
    return yer;
  }

  async function bellek() {
    const yer = h("div.baglam-kutu", h("div.panel-bos", "Okunuyor…"));
    let dosyalar = [];
    try { dosyalar = ((await istek("dosya.liste", { is: is_.kimlik, alt: ".isci/bellek" })) || []).filter((d) => !d.klasor && /\.md$/i.test(d.ad)); } catch { dosyalar = []; }
    const parcalar = await Promise.all(dosyalar.slice(0, 12).map(async (d) => {
      try { return { d, s: await istek("dosya.oku", { is: is_.kimlik, yol: d.yol }) }; } catch { return { d, s: null }; }
    }));
    const beyinNot = is_.beyin?.kasa ? h("div.baglam-not", simge("baglam"),
      h("span", "Beyin belleği oturum başında kasadan eklenir; aşağıda yalnızca bu işe özel yerel notlar var.")) : null;
    bosalt(yer, beyinNot, parcalar.length
      ? h("div.bellek-liste", parcalar.map(({ d, s }) => h("details.bellek-oge", h("summary", simge("kural"), h("span.etiket", d.ad.replace(/\.md$/i, ""))),
        h("div.baglam-metin", s?.icerik ? mdCiz(String(s.icerik)) : h("span.soluk", "Okunamadı")))))
      : h("div.panel-bos", "Henüz bellek notu yok. Modellerin kaydettiği notlar burada listelenir."));
    return yer;
  }

  async function ciz() {
    const bu = ++nesil;
    const [k, b] = await Promise.all([kurallar(), bellek()]);
    if (bu !== nesil) return;
    const yenile = h("button.dugme.sade.kucuk.ust-ikon", { type: "button", title: "Yenile", "aria-label": "Bağlamı yenile", on: { click: ciz } }, ikon("yenile"));
    bosalt(kok,
      h("div.baglam-ust",
        h("span.tur-glyph.buyuk." + (is_.tur === "uretim" ? "uretim" : "kod"), simge(is_.tur === "uretim" ? "uretim" : "kod")),
        h("div.baglam-baslik", h("strong", is_.ad), h("span", tamAd(is_))), yenile),
      h("p.baglam-giris", "Her model bu işte çalışırken aşağıdakileri görür."),
      bolum("Çalışma alanı",
        satir("Klasör", h("button.baglam-yol", { type: "button", title: "Klasörü aç", on: { click: () => klasoruAc(is_) } }, ikon("klasor"), h("bdi", is_.klasor || "—"))),
        satir("Varsayılan model", h("span.baglam-cip", h(`i.kota-nokta.${is_.varsayilan_model}`), ISCILER[is_.varsayilan_model]?.ad || is_.varsayilan_model || "—")),
        satir("İzinli modeller", cipler((is_.izinli_modeller || []).map((m) => ISCILER[m]?.ad || m), "Yok")),
        is_.tur === "uretim"
          ? satir("Codex ağ erişimi", is_.codex_ag ? "Açık" : h("span.soluk", "Kapalı"))
          : [satir("Test komutu", is_.test_komutu ? h("code", is_.test_komutu) : h("span.soluk", "Tanımlı değil")),
            satir("İzinli komutlar", cipler(is_.izinli_komutlar, "Tanımlı değil"))]),
      bolum("Kurallar", k), bolum("Bellek", b));
  }
  kok.birak = () => { nesil++; };
  bosalt(kok, h("div.panel-bos", "Okunuyor…"));
  ciz();
  return kok;
}
