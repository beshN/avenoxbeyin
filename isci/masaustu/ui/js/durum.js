// Paylaşılan durum: kontrol, kullanım, ajanlar, işler, ayar, ortam. Tek seferde bir istek; aboneler bilgilendirilir.
import { isci, klasorSec } from "./api.js";
import { hataTost } from "./temel.js";

export const S = {
  kontrol: null, kullanim: null, ajanlar: null, isler: null, ayar: null, ortam: null,
};

const KAYNAK = {
  kontrol: async () => (await isci(["kontrol"])).veri,
  kullanim: async () => (await isci(["kullanim"])).veri,
  ajanlar: async () => (await isci(["ajan", "liste"])).veri.ajanlar || [],
  isler: async () => (await isci(["liste", "--son", "200"])).veri.isler || [],
  ayar: async () => (await isci(["ayar"])).veri || {},
};

const ucustaki = {};
const aboneler = new Set();
export const abone = (fn) => { aboneler.add(fn); return () => aboneler.delete(fn); };
const yayinla = (ad) => aboneler.forEach((fn) => { try { fn(ad); } catch (e) { console.error(e); } });

export function yukle(ad, { zorla = false, sessiz = false } = {}) {
  if (!zorla && S[ad] != null) return Promise.resolve(S[ad]);
  if (ucustaki[ad]) return ucustaki[ad];
  ucustaki[ad] = KAYNAK[ad]()
    .then((v) => { S[ad] = v; yayinla(ad); return v; })
    .catch((e) => { if (!sessiz) hataTost(e, adlar[ad] + " okunamadı"); throw e; })
    .finally(() => { delete ucustaki[ad]; });
  return ucustaki[ad];
}
const adlar = { kontrol: "İşçi denetimi", kullanim: "Kullanım", ajanlar: "Ajan listesi", isler: "İş listesi", ayar: "Ayarlar" };

export const yenile = (...adlarListe) => Promise.allSettled(adlarListe.map((a) => yukle(a, { zorla: true })));

export const calisanlar = () => (S.isler || []).filter((i) => i.durum === "calisiyor");

// ---- proje klasörü (son kullanılan)
const PROJE_ANAHTAR = "isci.proje";
const GECMIS_ANAHTAR = "isci.projeler";
export const sonProje = () => localStorage.getItem(PROJE_ANAHTAR) || "";
export function projeKaydet(yol) {
  if (!yol) return;
  localStorage.setItem(PROJE_ANAHTAR, yol);
  const g = projeGecmisi().filter((x) => x !== yol);
  g.unshift(yol);
  localStorage.setItem(GECMIS_ANAHTAR, JSON.stringify(g.slice(0, 8)));
}
export function projeGecmisi() {
  try { return JSON.parse(localStorage.getItem(GECMIS_ANAHTAR) || "[]"); } catch { return []; }
}
export async function projeSec() {
  try {
    const v = await klasorSec(sonProje());
    if (v) projeKaydet(v);
    return v;
  } catch (e) { hataTost(e, "Klasör seçilemedi"); return null; }
}

// ---- yardımcılar
export const ajanBul = (ad) => (S.ajanlar || []).find((a) => a.ad === ad);
export const kuruluMu = (arac) => !!S.kontrol?.araclar?.[arac]?.yol;
export function isciModeli(arac) {
  return S.ayar?.modeller?.[arac] || S.kontrol?.araclar?.[arac]?.model || "";
}
export function ajanIscisi(a) {
  if (!a) return null;
  if (a.atanan_isci) return a.atanan_isci;
  const kurulu = (a.isci || []).find((x) => kuruluMu(x));
  return kurulu || a.isci?.[0] || null;
}
