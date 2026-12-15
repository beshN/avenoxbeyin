// Oturum deposu: tüm işlerin oturumları tek yerde. Yan menü (Son kullanılanlar) ve sağ panel (Konular) bunu okur.
// Sunucudan oturum.liste ile gelir; canlı durum (çalışıyor, onay bekliyor, son metin) oturum.olay olaylarından izlenir.
import { istek, dinle } from "../servis.js";
import { tarihAl } from "../temel.js";

const harita = new Map(); // kimlik -> kayıt
const aboneler = new Set();
const ozetIstendi = new Set();
let bildirimZamani = null;

export const GRUPLAR = [
  ["bekleyen", "Sizi bekleyenler"],
  ["calisiyor", "Çalışıyor"],
  ["yarida", "Yarıda"],
  ["bos", "Boşta"],
  ["bitti", "Bitti"],
];

const ms = (t) => tarihAl(t)?.getTime() || 0;
const bildir = () => {
  clearTimeout(bildirimZamani);
  bildirimZamani = setTimeout(() => { for (const fn of [...aboneler]) fn(); }, 40);
};
export const oturumAbone = (fn) => { aboneler.add(fn); return () => aboneler.delete(fn); };

export function konuGrubu(k) {
  if (k.durum === "calisiyor") return k.bekliyor ? "bekleyen" : "calisiyor";
  if (k.durum === "yarida") return "yarida";
  if (k.durum === "bitti") return "bitti";
  return "bos";
}

export const isOturumlari = (is) => [...harita.values()].filter((k) => k.is === is).sort((a, b) => b.son - a.son);
export const sonKullanilanlar = (n = 8) => [...harita.values()].sort((a, b) => b.son - a.son).slice(0, n);
export const oturumAl = (kimlik) => harita.get(kimlik) || null;
export const isDurumu = (is) => {
  const l = isOturumlari(is);
  return { bekleyen: l.filter((k) => konuGrubu(k) === "bekleyen").length, calisan: l.filter((k) => konuGrubu(k) === "calisiyor").length };
};

function birlestir(m) {
  const eski = harita.get(m.kimlik);
  const olusturma = ms(m.olusturma);
  const k = { ozet: "", bekliyor: false, tampon: "", ...(eski || {}), ...m, olusturma };
  k.son = Math.max(eski?.son || 0, olusturma);
  // sunucu "calisiyor" demiyorsa bekleme sona ermiştir
  if (k.durum !== "calisiyor") k.bekliyor = false;
  harita.set(k.kimlik, k);
  return k;
}

// Son metin ve onay durumunu geçmişten çıkarır (yalnız bir kez, oturum başına).
async function ozetCoz(k) {
  if (ozetIstendi.has(k.kimlik)) return;
  ozetIstendi.add(k.kimlik);
  let olaylar = [];
  try { olaylar = (await istek("oturum.olaylar", { oturum: k.kimlik })) || []; } catch { return; }
  const g = harita.get(k.kimlik);
  if (!g) return;
  let ozet = "", bekliyor = false, son = g.son;
  for (const o of olaylar) {
    if (o.zaman) son = Math.max(son, ms(o.zaman));
    if (o.tur === "metin" && o.metin) ozet = o.metin;
    if (o.tur === "onay_iste") bekliyor = true;
    else if (["arac", "metin", "hata", "tur_bitti"].includes(o.tur)) bekliyor = false;
  }
  Object.assign(g, { ozet: ozet || g.ozet, son, bekliyor: g.durum === "calisiyor" && bekliyor });
  bildir();
}

async function ozetleriCoz() {
  const beklemede = [...harita.values()].filter((k) => !ozetIstendi.has(k.kimlik)).sort((a, b) => b.son - a.son).slice(0, 60);
  for (let i = 0; i < beklemede.length; i += 4) await Promise.all(beklemede.slice(i, i + 4).map(ozetCoz));
}

/** İş kimlikleri verilen işlerin oturumlarını sunucudan yeniler (yoksa hepsi). */
export async function oturumlariYenile(isKimlikleri) {
  const hedef = [...new Set(isKimlikleri || [])];
  await Promise.all(hedef.map(async (is) => {
    let l;
    try { l = (await istek("oturum.liste", { is })) || []; } catch { return; }
    const var_ = new Set(l.map((m) => m.kimlik));
    for (const k of [...harita.values()]) if (k.is === is && !var_.has(k.kimlik)) harita.delete(k.kimlik);
    for (const m of l) birlestir(m);
  }));
  bildir();
  ozetleriCoz();
}

let yenilemeIsleri = new Set();
let yenilemeZamani = null;
let tumIsler = () => [];
export function oturumlariBagla(isListesi) {
  tumIsler = isListesi;
  dinle("oturum.olay", (v) => olayIsle(v.oturum, v.olay || {}));
}
function gecikmeliYenile(is) {
  if (is) yenilemeIsleri.add(is); else tumIsler().forEach((i) => yenilemeIsleri.add(i));
  clearTimeout(yenilemeZamani);
  yenilemeZamani = setTimeout(() => { const l = [...yenilemeIsleri]; yenilemeIsleri = new Set(); oturumlariYenile(l); }, 350);
}

function olayIsle(kimlik, o) {
  const k = harita.get(kimlik);
  if (!k) { gecikmeliYenile(null); return; }
  const simdi = o.zaman ? ms(o.zaman) || Date.now() : Date.now();
  // Çalışmayı gösteren her canlı olay oturumu "çalışıyor" yapar (sunucu kullanıcı yankısını göndermese de).
  if (["metin_parca", "metin", "arac", "onay_iste"].includes(o.tur) && k.durum !== "calisiyor") {
    k.durum = "calisiyor";
    if (!k.baslik) gecikmeliYenile(k.is);
  }
  switch (o.tur) {
    case "kullanici": Object.assign(k, { durum: "calisiyor", bekliyor: false, tampon: "", son: simdi }); gecikmeliYenile(k.is); break;
    case "metin_parca": k.tampon += o.metin || ""; k.ozet = k.tampon; k.son = simdi; break;
    case "metin": k.ozet = o.metin || k.ozet; k.tampon = ""; k.son = simdi; break;
    case "onay_iste": Object.assign(k, { bekliyor: true, son: simdi }); break;
    case "arac": case "hata": Object.assign(k, { bekliyor: false, son: simdi }); break;
    case "tur_bitti": Object.assign(k, { durum: "bitti", bekliyor: false, tampon: "", son: simdi }); gecikmeliYenile(k.is); break;
    default: return;
  }
  bildir();
}

export const baslikMetni = (k) => (k?.baslik || "").trim() || "Yeni sohbet";
