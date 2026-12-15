// Geri sarma: sohbet akışında dosya noktaları (tur başı ve dosya değiştiren her adımdan sonra) ince satırlar olarak
// görünür; "Buraya geri dön" çalışma klasörünü o noktaya getirir (`geri_sarma.don`). Dönüş de bir kart bırakır ve
// "Geri dönüşü geri al" ile önceki hâle dönülebilir. Sohbet başlığındaki düğme tüm noktaları listeler.
// Model çalışırken geri dönülmez (servis de reddeder). Dışarıdan gelen metin (etiket, yol) yalnız metin düğümü.
import { h, ikon, tost, hataTost } from "../temel.js";
import { kartKaydet, sohbetUstuKaydet } from "./kayit.js";
import { menuAc } from "./menu.js";

const saat = (z) => { try { return new Date(z * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" }); } catch { return ""; } };
const DURUM = { yeni: "+", silindi: "−", degisti: "~" };

function sohbetiGuncelle(el, oturum) {
  (el?.closest?.(".sohbet") || document.querySelector(`.sohbet[data-oturum="${CSS.escape(oturum)}"]`))
    ?.dispatchEvent(new CustomEvent("sohbet-guncel", { bubbles: true, detail: { oturum } }));
}

async function geriDon(istek, oturum, nokta, etiket, el) {
  const sohbet = el?.closest?.(".sohbet") || document.querySelector(`.sohbet[data-oturum="${CSS.escape(oturum)}"]`);
  if (sohbet?.classList.contains("turde")) {
    tost("Model çalışıyor", "Geri dönmek için önce turu durdurun.", "hata");
    return null;
  }
  try {
    const r = await istek("geri_sarma.don", { oturum, nokta });
    tost("Dosyalar geri alındı", `${etiket} · ${r?.yazilan ?? 0} dosya yazıldı, ${r?.silinen ?? 0} dosya silindi`);
    sohbetiGuncelle(el, oturum);
    return r;
  } catch (e) {
    hataTost(e, "Geri dönülemedi");
    return null;
  }
}

function noktaSatiri(o, baglam) {
  const dosyalar = Array.isArray(o.dosyalar) ? o.dosyalar : [];
  const sayi = o.dosya_sayisi ?? dosyalar.length;
  const dugme = h("button.dugme.sade.kucuk.geri-don", { type: "button", dataset: { nokta: o.kimlik },
    title: "Çalışma klasörünü bu noktadaki hâline getir", on: { click: async () => {
      dugme.disabled = true;
      try { await geriDon(baglam.istek, baglam.oturum, o.kimlik, o.etiket || "", kok); } finally { dugme.disabled = false; }
    } } }, ikon("yenile"), "Buraya geri dön");
  const ayrinti = dosyalar.length
    ? h("span.nokta-dosyalar", { title: dosyalar.map((d) => `${DURUM[d.durum] || ""} ${d.yol}`).join("\n") },
      dosyalar.slice(0, 3).map((d) => h("span.nokta-dosya", { dataset: { durum: d.durum || "" } }, `${DURUM[d.durum] || ""}${d.yol}`)),
      sayi > 3 ? h("span.nokta-fazla", `+${sayi - 3}`) : null)
    : null;
  const kok = h("div.ak-oge.geri-nokta", { role: "group", "aria-label": `Geri sarma noktası: ${o.etiket || ""}`,
    dataset: { oge: "geri-nokta", kimlik: o.kimlik, cesit: o.cesit || "" } },
  h("span.nokta-im", { "aria-hidden": "true" }),
  h("span.nokta-etiket", o.etiket || "Nokta"), ayrinti, h("span.nokta-saat", saat(o.zaman)), dugme);
  return kok;
}

function geriSarmaKarti(o, baglam) {
  const metin = `Dosyalar "${o.etiket || ""}" noktasına geri alındı · ${o.yazilan ?? 0} yazıldı, ${o.silinen ?? 0} silindi. Model bir sonraki mesajda bundan haberdar edilir.`;
  const kok = h("div.ak-oge.geri-sarma", { role: "status", dataset: { oge: "geri-sarma", kimlik: o.kimlik, nokta: o.nokta || "" } },
    h("span.geri-sarma-ikon", ikon("yenile")), h("span.geri-sarma-metin", metin));
  if (o.once) {
    const geri = h("button.dugme.sade.kucuk.geri-sarma-geri", { type: "button", dataset: { nokta: o.once }, on: { click: async () => {
      geri.disabled = true;
      try { await geriDon(baglam.istek, baglam.oturum, o.once, "geri dönmeden önceki hâl", kok); } finally { geri.disabled = false; }
    } } }, "Geri dönüşü geri al");
    kok.append(geri);
  }
  return kok;
}

kartKaydet("geri_nokta", noktaSatiri);
kartKaydet("geri_sarma", geriSarmaKarti);

sohbetUstuKaydet((b) => {
  if (b.is && b.is.tur !== "kod") return null; // geri sarma yalnız kod işlerinde
  const dugme = h("button.dugme.sade.kucuk.ust-ikon.geri-sarma-dugme", { type: "button", title: "Geri sarma noktaları",
    "aria-label": "Geri sarma noktaları", "aria-haspopup": "menu", on: { click: async () => {
      let r;
      try { r = await b.istek("geri_sarma.liste", { oturum: b.oturum }); } catch (e) { hataTost(e, "Noktalar okunamadı"); return; }
      if (!r?.destek) { tost("Geri sarma yok", "Geri sarma yalnız kod işlerinde kullanılabilir.", "hata"); return; }
      const noktalar = (r.noktalar || []).filter((n) => !n.gizli).reverse().slice(0, 20);
      if (!noktalar.length) { tost("Henüz nokta yok", "Model dosya değiştirdikçe noktalar burada listelenir."); return; }
      menuAc(dugme, noktalar.map((n) => ({ ad: `${saat(n.zaman)} · ${n.etiket}`, ikon: ikon("yenile"),
        tikla: () => geriDon(b.istek, b.oturum, n.kimlik, n.etiket, dugme) })), { etiket: "Geri sarma noktaları" });
    } } }, ikon("yenile"));
  return dugme;
});
