// Üst bar kota göstergesi: model başına kalan yüzde, renk ve ipucu.
import { h, bosalt, ISCILER, ISCI_ADLARI } from "../temel.js";
import { istek, dinle } from "../servis.js";

export function kotaRenk(kalan) {
  if (kalan == null) return "bilinmiyor";
  if (kalan >= 50) return "iyi";
  if (kalan >= 20) return "orta";
  return "kotu";
}

// Pencere başına kalan yüzde; verilmemişse null.
// Kota göstergesinde görünen ad (agy'nin arkasındaki model ailesi Gemini'dir).
const KOTA_AD = { claude: "Claude Code", codex: "Codex", agy: "Gemini (agy)" };

const kalanOf = (p) => (p && typeof p.kullanilan === "number" ? Math.max(0, Math.min(100, 100 - p.kullanilan)) : null);

function saat(sn) {
  if (!sn) return "";
  const d = new Date(sn * 1000);
  const bugun = new Date();
  const s = d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === bugun.toDateString() ? s : d.toLocaleDateString("tr-TR", { day: "numeric", month: "short" }) + " " + s;
}

function ipucu(ad, k) {
  if (!k) return `${ad}: kota okunamıyor`;
  const satir = (etiket, p) => {
    const kalan = kalanOf(p);
    if (kalan == null) return null;
    return `${etiket}: %${Math.round(kalan)} kaldı` + (p.sifirlanma ? `, sıfırlanma ${saat(p.sifirlanma)}` : "");
  };
  return [ad, satir("5 saatlik", k.bes_saat), satir("Haftalık", k.haftalik)].filter(Boolean).join("\n");
}

function oge(arac, k) {
  const kalanlar = k ? [kalanOf(k.bes_saat), kalanOf(k.haftalik)].filter((x) => x != null) : [];
  const kalan = kalanlar.length ? Math.min(...kalanlar) : null;
  const renk = kotaRenk(kalan);
  return h(`span.kota-oge.${renk}`, { dataset: { arac }, title: ipucu(KOTA_AD[arac] || ISCILER[arac].ad, k) },
    h(`i.kota-nokta.${arac}`), h("span.kota-ad", KOTA_AD[arac] || ISCILER[arac].ad),
    h("span.kota-bar", h("i", { style: `width:${kalan == null ? 0 : kalan}%` })),
    h("span.kota-yuzde", kalan == null ? "?" : "%" + Math.round(kalan)));
}

export function kotaGostergesi() {
  const kok = h("div.kota-serit", { "aria-label": "Model kotaları" });
  let son = {};
  const ciz = () => bosalt(kok, ISCI_ADLARI.map((a) => oge(a, son?.[a] || null)));
  ciz();
  istek("kota.oku").then((k) => { son = k || {}; ciz(); }).catch(() => ciz());
  dinle("kota.guncellendi", (o) => {
    if (!o?.model) return;
    son = { ...son, [o.model]: { bes_saat: o.bes_saat ?? null, haftalik: o.haftalik ?? null } };
    ciz();
  });
  return kok;
}
