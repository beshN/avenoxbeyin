// Modeller ekranı: her model CLI'sı için kurulu / sürüm / giriş / kota durumu ve "Giriş yap".
// Giriş, CLI'nın kendi komutuyla kullanıcının terminalinde yapılır (parola ve jeton İşçi'den geçmez);
// API anahtarı yolu yoktur: abonelik girişi yoksa kart "Giriş yap" der.
import { h, bosalt, ikon, tost, hataTost, bekleyen, panoyaKopyala, ISCILER, ISCI_ADLARI } from "../temel.js";
import { istek, dinle } from "../servis.js";
import { ekranKaydet } from "./kayit.js";
import { kotaRenk } from "./kota.js";

const KURULUM_IPUCU = "Önce CLI'yı kurun (Entegrasyon ekranı).";

const kalanOf = (p) => (p && typeof p.kullanilan === "number" ? Math.max(0, Math.min(100, 100 - p.kullanilan)) : null);

function saatMetni(sn) {
  if (!sn) return "";
  const d = new Date(sn * 1000), bugun = new Date();
  const s = d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === bugun.toDateString() ? `bugün ${s}` : `${d.toLocaleDateString("tr-TR", { day: "numeric", month: "short" })} ${s}`;
}

function kotaSatiri(etiket, p) {
  const kalan = kalanOf(p);
  const renk = kotaRenk(kalan);
  return h("div.model-kota-satir", { dataset: { renk } },
    h("span.model-kota-ad", etiket),
    h("span.model-kota-bar", { role: "img", "aria-label": kalan == null ? "bilinmiyor" : `%${Math.round(kalan)} kaldı` }, h("i", { style: `width:${kalan ?? 0}%` })),
    h("span.model-kota-yuzde", kalan == null ? "—" : `%${Math.round(kalan)} kaldı`),
    h("span.model-kota-sifir", p?.sifirlanma ? `sıfırlanma ${saatMetni(p.sifirlanma)}` : ""));
}

function kotaBolumu(model, d) {
  const k = d.kota;
  if (!d.kurulu) return h("div.model-kota.yok", h("span.soluk", "Kota okunamıyor: model kurulu değil."));
  if (model === "agy") return h("div.model-kota.yok", h("span.soluk", "Kota okunamaz: Antigravity kota bilgisi sunmuyor."));
  if (!k || k === "bilinmiyor" || typeof k !== "object") {
    return h("div.model-kota.yok", h("span.soluk", "Kota bilinmiyor: ilk kullanımdan sonra görünür."));
  }
  return h("div.model-kota", kotaSatiri("5 saatlik", k.bes_saat), kotaSatiri("Haftalık", k.haftalik));
}

function girisRozeti(d) {
  if (!d.kurulu) return h("span.rozet.cerceve.model-giris", "Kurulu değil");
  if (d.giris === true) return h("span.rozet.iyi.model-giris", "Giriş yapıldı");
  if (d.giris === false) return h("span.rozet.uyari.model-giris", "Giriş yapılmamış");
  return h("span.rozet.cerceve.model-giris", "Giriş durumu bilinmiyor");
}

function surumSatiri(d) {
  const deger = h("div.model-deger", d.surum ? h("code", d.surum) : h("span.soluk", d.kurulu ? "okunamadı" : "—"));
  if (d.kurulu && d.surum_uyumlu === false) {
    deger.append(h("span.model-surum-uyari", { title: "Bu sürümle uçtan uca denenmedi; çoğu zaman çalışır." },
      ikon("bilgi"), `Doğrulanan sürüm ${d.dogrulanan_surum}`));
  } else if (d.kurulu && d.surum_uyumlu === true) {
    deger.append(h("span.model-surum-tamam", "doğrulandı"));
  }
  return h("div.model-satir", h("span.model-ad", "Sürüm"), deger);
}

async function girisYap(model, d, kart) {
  try {
    const { komut } = await istek("modeller.giris", { model });
    kart.querySelector(".model-komut")?.remove();
    const invoke = window.__TAURI__?.core?.invoke;
    if (!invoke) throw new Error("Terminal yalnız masaüstü uygulamasında açılabilir.");
    try {
      await invoke("terminalde_ac", { komut });
    } catch (e) {
      kart.append(komutKutusu(komut, e?.message || String(e)));
      return false;
    }
    tost("Terminal açıldı", `${ISCILER[model].ad} girişini orada tamamlayın; sonra bu ekran kendini yeniler.`);
    return true;
  } catch (e) {
    hataTost(e, "Giriş başlatılamadı");
    return false;
  }
}

function komutKutusu(komut, neden) {
  const metin = komut.join(" ");
  return h("div.model-komut",
    h("p", `${neden} Bu komutu kendi terminalinizde çalıştırın:`),
    h("div.model-komut-satir", h("code", metin),
      h("button.dugme.kucuk.sade", { type: "button", "aria-label": "Komutu kopyala", on: { click: () => panoyaKopyala(metin, "Komut kopyalandı") } }, ikon("kopya"))));
}

function modelKarti(model, d, girisDenendi) {
  const bilgi = ISCILER[model];
  const girisYok = d.kurulu && d.giris !== true;
  const dugme = h("button.dugme.model-giris-dugme" + (girisYok ? ".birincil" : ""), {
    type: "button", disabled: !d.kurulu, title: d.kurulu ? "" : KURULUM_IPUCU,
  }, ikon("terminal"), "Giriş yap");
  const kart = h(`article.model-kart.${model}`, { dataset: { model } },
    h("header.model-kart-bas",
      h(`span.model-isaret.${model}`, { "aria-hidden": "true" }, bilgi.ad[0]),
      h("div.model-baslik", h("h3", bilgi.ad), h("span.soluk", `${bilgi.firma} · ${bilgi.aile}`)),
      girisRozeti(d)),
    d.giris_notu ? h("div.uyari-not.sari.model-not", ikon("bilgi"), d.giris_notu) : null,
    h("div.model-satirlar",
      surumSatiri(d),
      h("div.model-satir", h("span.model-ad", "Kota"), kotaBolumu(model, d))),
    h("footer.model-kart-alt", dugme,
      h("span.soluk.model-alt-not", d.kurulu
        ? (model === "claude" ? "Claude aboneliğinizle (API anahtarı değil)."
          : model === "codex" ? "ChatGPT aboneliğinizle (API anahtarı değil)."
          : "Google hesabınızla.")
        : KURULUM_IPUCU)));
  dugme.addEventListener("click", () => bekleyen(dugme, async () => {
    if (await girisYap(model, d, kart)) girisDenendi(model);
  }));
  return kart;
}

function ciz(kok) {
  let birakildi = false;
  let girisBekleniyor = false;
  let yukleniyor = false;
  const izgara = h("div.modeller-izgara");
  const yenileDugme = h("button.dugme", { type: "button" }, ikon("yenile"), "Yeniden denetle");
  const sayfa = h("div.sayfa.modeller-sayfa",
    h("div.modeller-bas",
      h("p.soluk", "Claude Code, Codex ve Antigravity kendi aboneliğinizle çalışır. İşçi API anahtarı istemez ve kimlik dosyalarına dokunmaz."),
      yenileDugme),
    izgara);
  kok.append(sayfa);

  const yukleniyorCiz = () => bosalt(izgara, ISCI_ADLARI.map((m) =>
    h(`article.model-kart.${m}.yukleniyor-kart`, { dataset: { model: m }, "aria-busy": "true" },
      h("header.model-kart-bas", h(`span.model-isaret.${m}`, ISCILER[m].ad[0]), h("div.model-baslik", h("h3", ISCILER[m].ad), h("span.soluk", "Denetleniyor…"))),
      h("div.model-iskelet", h("i"), h("i"), h("i")))));

  const hataCiz = (e) => bosalt(izgara, h("div.bos-durum.modeller-hata",
    h("h3", "Model durumu okunamadı"), h("p", e?.message || String(e)),
    h("div.dugmeler", h("button.dugme", { type: "button", on: { click: () => yenile() } }, ikon("yenile"), "Yeniden dene"))));

  async function yenile() {
    if (yukleniyor) return;
    yukleniyor = true;
    yenileDugme.disabled = true;
    if (!izgara.querySelector(".model-kart")) yukleniyorCiz();
    try {
      const { modeller } = await istek("modeller.durum");
      if (birakildi) return;
      bosalt(izgara, ISCI_ADLARI.map((m) => modelKarti(m, modeller?.[m] || { kurulu: false, giris: null, kota: "bilinmiyor" },
        () => { girisBekleniyor = true; })));
    } catch (e) {
      if (!birakildi) hataCiz(e);
    } finally {
      yukleniyor = false;
      yenileDugme.disabled = false;
    }
  }
  yenileDugme.addEventListener("click", () => yenile());

  // Giriş denemesinden sonra kullanıcı uygulamaya dönünce durum kendiliğinden tazelenir.
  const odak = () => {
    if (!girisBekleniyor || document.visibilityState === "hidden") return;
    girisBekleniyor = false;
    yenile();
  };
  window.addEventListener("focus", odak);
  document.addEventListener("visibilitychange", odak);
  const kotaBirak = dinle("kota.guncellendi", (o) => {
    if (!o?.model || !izgara.querySelector(`.model-kart[data-model="${o.model}"]`)) return;
    yenile();
  });
  ciz.birak = () => {
    birakildi = true;
    window.removeEventListener("focus", odak);
    document.removeEventListener("visibilitychange", odak);
    kotaBirak();
  };
  yenile();
}

ekranKaydet({ ad: "modeller", baslik: "Modeller", ikon: "model", bolum: "genel", sira: 90, ciz, birak: () => ciz.birak?.() });
