// Küçük açılır menü (⋯ ve ›). Tek seferde bir menü; dışarı tıklama, Esc ve kaydırma kapatır.
import { h } from "../temel.js";

let acik = null;

export function menuKapat() {
  if (!acik) return;
  const { kok, cikis, odak, kapaninca } = acik;
  acik = null;
  cikis();
  kapaninca?.();
  kok.remove();
  odak?.focus?.({ preventScroll: true });
}

/** ogeler: [{ad, ikon?, tehlike?, tikla}] | "ayrac". konum: "alt-sag" (varsayılan) | "yan" (bağlayıcının sağına). */
export function menuAc(bagla, ogeler, { konum = "alt-sag", etiket = "Menü", kapaninca } = {}) {
  menuKapat();
  const dugmeler = [];
  const kok = h("div.acilir-menu", { role: "menu", "aria-label": etiket },
    ogeler.map((o) => {
      if (o === "ayrac") return h("div.menu-ayrac", { role: "separator" });
      const d = h("button.menu-oge" + (o.tehlike ? ".tehlike" : ""), { type: "button", role: "menuitem",
        on: { click: (e) => { e.stopPropagation(); menuKapat(); o.tikla(); } } },
      o.ikon || null, h("span", o.ad));
      dugmeler.push(d);
      return d;
    }));
  document.body.append(kok);
  const r = bagla.getBoundingClientRect();
  const mw = kok.offsetWidth, mh = kok.offsetHeight;
  let sol = konum === "yan" ? r.right + 6 : r.right - mw;
  let ust = konum === "yan" ? r.top - 4 : r.bottom + 4;
  sol = Math.max(8, Math.min(sol, window.innerWidth - mw - 8));
  if (ust + mh > window.innerHeight - 8) ust = Math.max(8, konum === "yan" ? window.innerHeight - mh - 8 : r.top - mh - 4);
  kok.style.left = sol + "px";
  kok.style.top = ust + "px";

  const dis = (e) => { if (!kok.contains(e.target)) menuKapat(); };
  const tus = (e) => {
    if (e.key === "Escape") { e.preventDefault(); menuKapat(); return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const i = dugmeler.indexOf(document.activeElement);
      const n = dugmeler.length;
      dugmeler[e.key === "ArrowDown" ? (i + 1) % n : (i <= 0 ? n - 1 : i - 1)]?.focus();
    }
  };
  let canli = true; // açılır açılmaz kapanırsa gecikmeli dinleyici sızmasın
  setTimeout(() => { if (canli) document.addEventListener("pointerdown", dis, true); }, 0);
  document.addEventListener("keydown", tus, true);
  window.addEventListener("resize", menuKapat);
  const cikis = () => {
    canli = false;
    document.removeEventListener("pointerdown", dis, true);
    document.removeEventListener("keydown", tus, true);
    window.removeEventListener("resize", menuKapat);
  };
  acik = { kok, cikis, odak: bagla, kapaninca };
  dugmeler[0]?.focus({ preventScroll: true });
  return kok;
}
