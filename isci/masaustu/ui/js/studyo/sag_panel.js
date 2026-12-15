// Sağ panel kabuğu: Konular, Bağlam ve onizleme.js'in sekmeleri (Değişiklikler, Terminal, Önizleme, Dosyalar) tek şeritte.
// onizleme.js'in kendi sekme satırı gizlenir; şerit onu yansıtır ve tıklamaları ona iletir (otomatik geçişler dahil).
import { h, bosalt } from "../temel.js";
import { durum, kabukAbone } from "./kabuk.js";
import { onizlemePaneli } from "./onizleme.js";
import { konularPaneli } from "./konular.js";
import { baglamPaneli } from "./baglam.js";

const sekmeModu = new Map(); // iş -> son seçili üst sekme (yalnız oturum boyunca)

export function sagPaneliBagla(yuva) {
  let anahtar = null, birak = null;

  const ciz = () => {
    const is = durum.isler.find((i) => i.kimlik === durum.aktifIs) || null;
    const yeni = is ? is.kimlik + "|" + is.tur : "";
    if (yeni === anahtar) return;
    anahtar = yeni;
    birak?.();
    birak = null;
    if (!is) { bosalt(yuva, h("div.panel-bos.orta", "Bir iş seçin; konular ve dosyalar burada görünür.")); return; }
    birak = panelKur(yuva, is);
  };
  kabukAbone(ciz);
  ciz();
}

function panelKur(yuva, is) {
  let mod = sekmeModu.get(is.kimlik) || "konular";
  const serit = h("div.sag-sekme-seridi", { role: "tablist", "aria-label": "Panel sekmeleri" });
  const konular = konularPaneli(is);
  const baglam = baglamPaneli(is);
  const calisma = onizlemePaneli(is);
  const sayfaKonular = h("div.sag-sayfa", { role: "tabpanel", dataset: { sayfa: "konular" } }, konular);
  const sayfaBaglam = h("div.sag-sayfa", { role: "tabpanel", dataset: { sayfa: "baglam" } }, baglam);
  const sayfaCalisma = h("div.sag-sayfa.calisma", { role: "tabpanel", dataset: { sayfa: "calisma" } }, calisma);
  bosalt(yuva, h("div.sag-panel", serit, sayfaKonular, sayfaBaglam, sayfaCalisma));

  const ic = () => calisma.querySelector(":scope > .sekmeler");

  const sekmeDugmesi = (ad, etiket, secili, tikla, say) =>
    h("button", { type: "button", role: "tab", dataset: { sekme: ad }, "aria-selected": String(secili), tabindex: secili ? "0" : "-1", on: { click: tikla } },
      etiket, say ? h("span.say", say) : null);

  const cizSerit = () => {
    const icler = [...(ic()?.querySelectorAll("button") || [])].map((b) => {
      const say = b.querySelector(".say")?.textContent || "";
      const etiket = [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join("");
      return sekmeDugmesi(b.dataset.sekme, etiket, mod === "calisma" && b.getAttribute("aria-selected") === "true", () => { b.click(); }, say);
    });
    bosalt(serit,
      sekmeDugmesi("konular", "Konular", mod === "konular", () => { mod = "konular"; uygula(); }),
      sekmeDugmesi("baglam", "Bağlam", mod === "baglam", () => { mod = "baglam"; uygula(); }),
      icler);
  };
  function uygula() {
    sekmeModu.set(is.kimlik, mod);
    sayfaKonular.hidden = mod !== "konular";
    sayfaBaglam.hidden = mod !== "baglam";
    sayfaCalisma.hidden = mod !== "calisma";
    cizSerit();
  }
  // Ok tuşlarıyla sekmeler arası gezinme
  serit.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const l = [...serit.querySelectorAll("button")];
    const i = l.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    const hedef = l[(i + (e.key === "ArrowRight" ? 1 : l.length - 1)) % l.length];
    hedef.click();
    serit.querySelector(`[data-sekme="${hedef.dataset.sekme}"]`)?.focus();
  });

  // onizleme.js sekme değiştirince (araç bitti, dosya seçildi, tıklama) üst şerit "çalışma" moduna geçer
  const icSekme = () => { mod = "calisma"; uygula(); };
  window.addEventListener("isci:panel-sekme", icSekme);
  // iç satırdaki etiket/sayaç değişimlerini şeride yansıt
  const gozlem = new MutationObserver(cizSerit);
  if (ic()) gozlem.observe(ic(), { childList: true, subtree: true, attributes: true, attributeFilter: ["aria-selected"], characterData: true });

  const sekmeIstegi = (e) => {
    const ad = e.detail?.sekme;
    if (ad === "konular" || ad === "baglam") { mod = ad; uygula(); return; }
    const d = ic()?.querySelector(`[data-sekme="${ad}"]`);
    if (d) d.click();
  };
  window.addEventListener("isci:sag-sekme", sekmeIstegi);
  uygula();

  return () => {
    gozlem.disconnect();
    window.removeEventListener("isci:sag-sekme", sekmeIstegi);
    window.removeEventListener("isci:panel-sekme", icSekme);
    konular.birak?.(); baglam.birak?.(); calisma.birak?.();
  };
}
