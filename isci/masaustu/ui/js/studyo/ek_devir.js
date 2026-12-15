// Devir noktası eki: model değişince yeni modele aktarılan yapılandırılmış bağlamı (hedef, yapılanlar, değişen dosyalar,
// açık işler, kararlar, son istek) sohbette geçiş noktasında katlanır bir kart olarak gösterir; "Tamamını aç" kaydedilen
// devir notunu (`devir.oku`) pencerede açar. Devir metni yalnız güvenli markdown (mdCiz) ile basılır.
import { h, ikon, isciCip, ISCILER, mdCiz, hataTost, pencereAc } from "../temel.js";
import { istek } from "../servis.js";
import { kartKaydet } from "./kayit.js";

const ad = (m) => ISCILER[m]?.ad || m || "Model";

async function tamaminiAc(oturum, kimlik, dugme) {
  dugme.disabled = true;
  try {
    const r = await istek("devir.oku", { oturum, kimlik });
    const perde = pencereAc(
      h("div.pencere.devir-pencere", { role: "dialog", "aria-modal": "true", "aria-labelledby": "devir-pencere-baslik" },
        h("div.pencere-govde",
          h("h2#devir-pencere-baslik", "Devir noktası"),
          h("p.devir-pencere-not", "Model değişirken yeni modele ilk bağlam olarak verilen not. Oturum aynı klasörde sürer."),
          h("div.devir-pencere-metin", mdCiz(String(r?.markdown || "")))),
        h("div.pencere-alt", h("button#devir-kapat.dugme", { type: "button", on: { click: () => perde.kapat() } }, "Kapat"))));
    perde.querySelector("#devir-kapat")?.focus();
  } catch (e) {
    hataTost(e, "Devir noktası açılamadı");
  } finally {
    dugme.disabled = false;
  }
}

function devirKarti(olay, baglam) {
  const kok = h("div.ak-oge.ak-devir", { role: "group", "aria-label": "Devir noktası", dataset: { oge: "devir", kimlik: olay.kimlik } });
  let son = olay;
  let acik = false;
  const govdeId = `devir-govde-${String(olay.kimlik || "").replace(/[^\w-]/g, "")}`;
  const ust = h("button.devir-ust", { type: "button", "aria-expanded": "false", "aria-controls": govdeId, on: { click: () => ac(!acik) } });
  const govde = h(`div#${govdeId}.devir-govde`, { hidden: true });
  kok.append(ust, govde);

  function ac(evet) {
    acik = !!evet && son.durum === "hazir";
    ust.setAttribute("aria-expanded", String(acik));
    govde.hidden = !acik;
    kok.classList.toggle("acik", acik);
  }

  function ciz() {
    kok.dataset.durum = son.durum || "hazir";
    const hazirlaniyor = son.durum === "hazirlaniyor";
    const etiketler = [];
    if (son.durum === "hazir") {
      if (son.dosya_sayisi != null) etiketler.push(h("span.devir-etiket", `${son.dosya_sayisi} dosya`));
      if (son.acik_is_sayisi) etiketler.push(h("span.devir-etiket", `${son.acik_is_sayisi} açık iş`));
      etiketler.push(h("span.devir-etiket", { dataset: { kaynak: son.ozet_kaynagi || "belirlenimci" },
        title: son.ozet_hatasi ? `Model özeti alınamadı: ${son.ozet_hatasi}` : "" },
        son.ozet_kaynagi === "model" ? "model özeti" : "otomatik not"));
      if (son.geri_donus) etiketler.push(h("span.devir-etiket.geri", "kaldığı yerden"));
    }
    ust.replaceChildren(
      hazirlaniyor ? h("i.devir-don", { "aria-hidden": "true" }) : h("span.devir-ikon", ikon("bilgi")),
      h("strong", hazirlaniyor ? "Devir noktası hazırlanıyor…" : son.durum === "hata" ? "Devir noktası çıkarılamadı" : "Devir noktası"),
      h("span.devir-gecis", isciCip(son.onceki), h("span.gecis-ok", { "aria-hidden": "true" }, "→"), isciCip(son.yeni)),
      ...etiketler,
      hazirlaniyor ? null : h("span.devir-ok", { "aria-hidden": "true" }, "▸"));
    ust.disabled = son.durum !== "hazir";
    if (hazirlaniyor) ust.setAttribute("aria-busy", "true"); else ust.removeAttribute("aria-busy");
    const tam = h("button.dugme.kucuk.devir-tam", { type: "button", on: { click: () => tamaminiAc(baglam?.oturum, son.kimlik, tam) } }, "Tamamını aç");
    govde.replaceChildren(
      h("div.devir-aciklama", `${ad(son.onceki)} işi ${ad(son.yeni)} modeline bu notla devretti; ${ad(son.yeni)} aynı klasörde kaldığı yerden sürdürür.`),
      h("div.devir-metin", mdCiz(String(son.onizleme || ""))),
      h("div.devir-alt", tam));
    if (son.durum !== "hazir") ac(false);
  }

  kok.guncelle = (yeni) => { son = { ...son, ...yeni }; ciz(); };
  ciz();
  return kok;
}

kartKaydet("devir", devirKarti);
