// Stüdyo kabuğuna özgü satır içi SVG simgeleri (temel.js simgeleriyle aynı çizgi dili: 24 ızgara, 1.8 çizgi).
// Burada olmayan adlar temel.js ikon()'una düşer.
import { ikon } from "../temel.js";

const YOLLAR = {
  kenar: "M4 5h16v14H4zM9.5 5v14",
  sagPanel: "M4 5h16v14H4zM14.5 5v14",
  geri: "M19 12H5M11 6l-6 6 6 6",
  ileri: "M5 12h14M13 6l6 6-6 6",
  sagOk: "M9.5 6l6 6-6 6",
  asagiOk: "M6 9.5l6 6 6-6",
  cok: "M5.5 12h.01M12 12h.01M18.5 12h.01",
  sabit: "M9 4h6l-1.2 5.4L17 12.5V14H7v-1.5l3.2-3.1zM12 14v6.5",
  kod: "M8 8l-4 4 4 4M16 8l4 4-4 4M13.8 6l-3.6 12",
  uretim: "M11 3.5l1.9 5.6 5.6 1.9-5.6 1.9L11 18.5l-1.9-5.6L3.5 11l5.6-1.9zM18.5 15l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z",
  yeniSohbet: "M11.5 5H6.5A2.5 2.5 0 0 0 4 7.5v10A2.5 2.5 0 0 0 6.5 20h10a2.5 2.5 0 0 0 2.5-2.5v-5M17.4 3.6a2 2 0 0 1 2.9 2.9L12 14.8l-3.8 1 1-3.8z",
  kural: "M7 3.5h7l4.5 4.5v12.5H7zM14 3.5V8h4.5M10 13h5.5M10 16.5h5.5",
  saat: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4.2l2.8 1.8",
  bekliyor: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v5M12 16.2h.01",
  yarida: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM10 9.2v5.6M14 9.2v5.6",
  bos: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16z",
  bitti: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM8.5 12.3l2.5 2.5 4.5-5",
  baglam: "M5 4.5h10.5A2.5 2.5 0 0 1 18 7v13H7.5A2.5 2.5 0 0 1 5 17.5zM5 17.5A2.5 2.5 0 0 1 7.5 15H18",
  gorsel: "M4 5h16v14H4zM4 16l5-5 4 4 2.5-2.5L20 17M9 8.8h.01",
  dosya: "M7 3.5h7l4.5 4.5v12.5H7zM14 3.5V8h4.5",
  video: "M4 6h16v12H4zM10.5 9.5l4 2.5-4 2.5z",
  ara: "M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14zM20 20l-4-4",
};

export function simge(ad, { kalinlik } = {}) {
  if (!YOLLAR[ad]) return ikon(ad);
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": kalinlik || "1.7",
    "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
  const p = document.createElementNS(NS, "path");
  p.setAttribute("d", YOLLAR[ad]);
  svg.append(p);
  return svg;
}
