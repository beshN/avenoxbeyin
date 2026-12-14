// Pano: işçi kartları (kurulum, sürüm, model, kota), çalışan ve son biten işler, haftalık kullanım.
import { h, bosalt, ikon, ISCILER, ISCI_ADLARI, ROLLER, durumGoster, isciCip, sure, goreli, saatMetni,
  tabanAd, kisaSayi, tarihAl, git, paletAc, bekleyen } from "./temel.js";
import { S, yukle, yenile, abone, ajanBul, isciModeli } from "./durum.js";

let birakFn = [];

function pencereAdi(dk) {
  if (!dk) return "Pencere";
  if (dk === 10080) return "Haftalık";
  if (dk % 1440 === 0) return `${dk / 1440} günlük`;
  if (dk % 60 === 0) return `${dk / 60} saatlik`;
  return `${dk} dakikalık`;
}

function kotaPencereleri(arac, limit) {
  if (!limit) return [];
  if (arac === "codex") {
    return ["primary", "secondary"].filter((k) => limit[k]).map((k) => ({
      ad: pencereAdi(limit[k].window_minutes), oran: (limit[k].used_percent ?? 0) / 100, sifir: limit[k].resets_at,
    }));
  }
  if (arac === "claude") {
    const w = limit.rate_limit_info?.unifiedWindows || {};
    const adlar = { five_hour: "5 saatlik", seven_day: "Haftalık", seven_day_opus: "Haftalık (Opus)" };
    return Object.entries(w).map(([k, v]) => ({ ad: adlar[k] || k.replace(/_/g, " "), oran: v.utilization ?? 0, sifir: v.resetsAt, durum: v.status }));
  }
  return [];
}

function kotaCubugu(p) {
  const yuzde = Math.round(p.oran * 100);
  const dolu = Math.round(Math.min(1, p.oran) * 24);
  const sinif = p.oran >= 1 ? ".tukendi" : p.oran >= 0.8 ? ".yuksek" : "";
  return h("div.kota",
    h("div.kota-ust", h("span.ad", p.ad), h("span.deger", `%${yuzde}`)),
    h(`div.kota-cubuk${sinif}`, { role: "meter", "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(yuzde), "aria-label": p.ad + " kota kullanımı" },
      Array.from({ length: 24 }, (_, i) => h(i < dolu ? "span.dolu" : "span"))),
    p.sifir ? h("div.kota-alt", "Sıfırlanma: " + saatMetni(p.sifir)) : null);
}

function isciKarti(arac) {
  const bilgi = ISCILER[arac];
  const k = S.kontrol?.araclar?.[arac];
  const kurulu = !!k?.yol;
  const surum = k?.sorgular?.["--version"];
  const varsayilan = (S.ayar?.varsayilan_arac || S.kontrol?.varsayilan_isci) === arac;
  const limit = S.kullanim?.limitler?.[arac];
  const bekleme = S.kullanim?.bekleme?.[arac];
  const pencereler = kotaPencereleri(arac, limit);
  const calisan = (S.isler || []).filter((i) => i.arac === arac && i.durum === "calisiyor").length;

  return h(`div.kart.isci-kart.${arac}${kurulu || !S.kontrol ? "" : ".kurulu-degil"}`,
    h("div.isci-kart-bas",
      h("div", h("h3", bilgi.ad), h("div.alt", `${bilgi.firma} ${bilgi.aile}`)),
      h("div.sag",
        varsayilan ? h("span.rozet.cerceve", { title: "Ajan atanmamışsa ve işçi seçilmezse bu kullanılır" }, "Varsayılan") : null,
        !S.kontrol ? null : kurulu ? h("span.rozet.iyi", "Kurulu") : h("span.rozet.hata", "Kurulu değil"))),
    h("dl.anahtar-deger",
      h("dt", "Sürüm"), h("dd", { title: surum || "" }, surum || "—"),
      h("dt", "Model"), h("dd", { title: isciModeli(arac) }, isciModeli(arac) || "Aracın varsayılanı"),
      h("dt", "Çalışan"), h("dd", calisan ? `${calisan} iş` : "Boşta"),
      !kurulu && k?.kurulum ? [h("dt", "Kurulum"), h("dd", { title: k.kurulum }, k.kurulum)] : null),
    bekleme ? h("div.bekleme-serit", h("strong", "Beklemede"),
      h("span", `${bekleme.neden || "kota"}; ${saatMetni(bekleme.bitis)} saatine kadar yedek ve oto seçimde atlanır.`)) : null,
    pencereler.length ? pencereler.map(kotaCubugu)
      : h("p.kota-yok", arac === "agy" ? "Antigravity başsız kipte kota bilgisi vermez."
        : "Kota bilgisi henüz yok. İlk işten sonra burada görünür."),
    limit?.ts ? h("div.kota-alt", "Son görülen değer, " + goreli(limit.ts)) : null);
}

export function isSatiri(is) {
  const ajan = is.ajan ? ajanBul(is.ajan) : null;
  const ad = ajan?.baslik || is.ajan || ROLLER[is.rol] || is.rol;
  const calisiyor = is.durum === "calisiyor";
  const sureEl = h("span", { dataset: calisiyor ? { canliBaslangic: is.baslangic } : {} },
    calisiyor ? sure((Date.now() - tarihAl(is.baslangic)) / 1000) : goreli(is.baslangic));
  return h(`a.is-satir.${is.arac}-renk`, { href: `#isler/${encodeURIComponent(is.kimlik)}` },
    h("div.bas", h("span.kirp", ad), is.alindi ? h("span.rozet.iyi", "Uygulandı") : null),
    h("div.alt", isciCip(is.arac, is.model), h("span.kirp", { title: is.dizin }, tabanAd(is.dizin))),
    h("div.sag", durumGoster(is.durum), sureEl));
}

function ciz(kok, _p, ust) {
  const yenileD = h("button.dugme.sade", { title: "Yenile", on: { click: () => bekleyen(yenileD, () => yenile("kontrol", "kullanim", "isler", "ayar")) } }, ikon("yenile"), "Yenile");
  ust.append(yenileD);
  const sayfa = h("div.sayfa");
  kok.append(sayfa);

  const goster = () => {
    const isler = S.isler || [];
    const calisan = isler.filter((i) => i.durum === "calisiyor");
    const biten = isler.filter((i) => i.durum !== "calisiyor")
      .sort((a, b) => (tarihAl(b.baslangic) || 0) - (tarihAl(a.baslangic) || 0)).slice(0, 8);
    bosalt(sayfa,
      h("div.isci-izgara", ISCI_ADLARI.map(isciKarti)),
      h("div.pano-alt",
        h("div", { style: "display:grid;gap:14px" },
          h("section.kart",
            h("div.kart-baslik", h("h2", "Çalışan işler"), h("span.soluk", String(calisan.length)),
              h("div.sag", h("button.dugme.kucuk", { on: { click: paletAc } }, ikon("oynat"), "Ajan çalıştır"))),
            S.isler == null ? h("div.yukleniyor", h("span.donen"), "İşler yükleniyor…")
              : calisan.length ? h("div.is-satirlari", calisan.map(isSatiri))
                : h("div.bos-durum", h("h3", "Şu an çalışan iş yok"),
                  h("p", "Bir ajan seçip görev verin ya da Yeni iş ekranından serbest bir brief gönderin. İşler arka planda çalışır; buradan izlersiniz."),
                  h("div.dugmeler", h("button.dugme.birincil", { on: { click: paletAc } }, "Ajan çalıştır"),
                    h("button.dugme", { on: { click: () => git("yeni") } }, "Yeni iş")))),
          h("section.kart",
            h("div.kart-baslik", h("h2", "Son biten işler"),
              h("div.sag", h("a.dugme.sade.kucuk", { href: "#isler" }, "Tümünü gör"))),
            biten.length ? h("div.is-satirlari", biten.map(isSatiri))
              : h("div.bos-durum", h("p", "Henüz biten iş yok.")))),
        kullanimKarti()));
  };
  goster();
  birakFn.push(abone(goster));
  const saat = setInterval(() => {
    sayfa.querySelectorAll("[data-canli-baslangic]").forEach((el) => {
      el.textContent = sure((Date.now() - tarihAl(el.dataset.canliBaslangic)) / 1000);
    });
  }, 1000);
  birakFn.push(() => clearInterval(saat));
  yukle("kullanim", { zorla: true, sessiz: true }).catch(() => {});
}

function kullanimKarti() {
  const k = S.kullanim;
  const gruplar = k?.gruplar || [];
  const toplam = {};
  for (const g of gruplar) {
    const t = (toplam[g.arac] ||= { is: 0, girdi: 0, cikti: 0, onbellek: 0, maliyet: 0 });
    t.is += g.is_sayisi || 0;
    t.girdi += g.girdi_token || 0;
    t.cikti += g.cikti_token || 0;
    t.onbellek += g.onbellek_okuma_token || 0;
    t.maliyet += g.tahmini_maliyet_usd || 0;
  }
  return h("section.kart",
    h("div.kart-baslik", h("h2", "Kullanım"), h("span.soluk", k ? `son ${k.gun} gün` : "")),
    !k ? h("div.yukleniyor", h("span.donen"), "Yükleniyor…")
      : !gruplar.length ? h("div.bos-durum", h("p", "Bu dönemde kayıtlı kullanım yok."))
        : h("table.kullanim-tablo",
          h("thead", h("tr", h("th", "İşçi"), h("th", "İş"), h("th", "Girdi"), h("th", "Önbellek"), h("th", "Çıktı"))),
          h("tbody", Object.entries(toplam).map(([arac, t]) => h("tr",
            h("td", isciCip(arac)), h("td", t.is), h("td", kisaSayi(t.girdi)), h("td", kisaSayi(t.onbellek)), h("td", kisaSayi(t.cikti)))))),
    k?.not ? h("p.kota-alt", { style: "padding:10px 16px 14px;line-height:1.5" }, k.not) : null);
}

export default {
  ad: "pano", baslik: "Pano", ikon: "pano",
  ciz,
  birak() { birakFn.forEach((f) => f()); birakFn = []; },
};
