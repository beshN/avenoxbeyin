// Genişletme kayıt defteri (Faz 2): ekranlar, sohbet kartları, sohbet başlığı düğmeleri, giriş kancaları, önizleme çizicileri.
// Dalga 2 özellikleri yalnız kendi ek_<ad>.js dosyasından buraya kayıt yapar; paylaşılan dosyaya dokunmaz.
// Bu dosya başka Stüdyo modülünü içe aktarmaz (döngü olmasın); yalnız veri tutar.

const BOLUMLER = ["bu_iste", "genel"];
const ekranlar = new Map();
const kartlar = new Map();
const ustler = [];
const girisler = [];
const onizlemeler = new Map();
const ekranAboneleri = new Set();

const uyar = (ne, e) => console.warn(`kayit: ${ne} çalışmadı`, e);

// ---- ekranlar
/** ekranKaydet({ad, baslik, menu?, ikon, bolum: "bu_iste"|"genel", sira = 100, ciz(kok, parametre, ustAra), birak?, parametre?}) */
export function ekranKaydet(ekran) {
  if (!ekran || typeof ekran.ad !== "string" || !ekran.ad) throw new Error("ekranKaydet: ad gerekli");
  if (typeof ekran.ciz !== "function") throw new Error("ekranKaydet: ciz gerekli");
  if (!BOLUMLER.includes(ekran.bolum)) throw new Error("ekranKaydet: bolum 'bu_iste' ya da 'genel' olmalı");
  ekranlar.set(ekran.ad, { sira: 100, baslik: ekran.ad, ...ekran });
  for (const fn of [...ekranAboneleri]) { try { fn(); } catch (e) { uyar("ekran abonesi", e); } }
}
export const kayitliEkranlar = () => [...ekranlar.values()].sort((a, b) => a.sira - b.sira);
/** Kayıt değişince (yan menü yeniden çizsin diye) çağrılır; dönen işlev aboneliği bırakır. */
export function ekranAbone(fn) { ekranAboneleri.add(fn); return () => ekranAboneleri.delete(fn); }

// ---- sohbet kartları
/** kartKaydet(tur, (olay, baglam) => HTMLElement); dönen öğe isteğe bağlı `guncelle(olay)` taşır. */
export function kartKaydet(tur, olustur) {
  if (typeof tur !== "string" || !tur || typeof olustur !== "function") throw new Error("kartKaydet: tur ve olusturucu gerekli");
  kartlar.set(tur, olustur);
}
export const kartKayitliMi = (tur) => kartlar.has(tur);
export function kartOlustur(olay, baglam) {
  const f = kartlar.get(olay?.tur);
  if (!f) return null;
  try { return f(olay, baglam) || null; } catch (e) { uyar(`kart '${olay.tur}'`, e); return null; }
}

// ---- sohbet başlığı düğmeleri
/** sohbetUstuKaydet((baglam) => HTMLElement | null) */
export function sohbetUstuKaydet(fn) { if (typeof fn !== "function") throw new Error("sohbetUstuKaydet: işlev gerekli"); ustler.push(fn); }
export function sohbetUstuOgeleri(baglam) {
  const r = [];
  for (const f of ustler) { try { const el = f(baglam); if (el) r.push(el); } catch (e) { uyar("sohbet başlığı düğmesi", e); } }
  return r;
}

// ---- giriş kancaları
/** girisKancasiKaydet(({kutu, giris, baglam}) => void | (() => void)); dönen işlev sohbet kapanınca çağrılır. */
export function girisKancasiKaydet(fn) { if (typeof fn !== "function") throw new Error("girisKancasiKaydet: işlev gerekli"); girisler.push(fn); }
export function girisKancalariniBagla(arg) {
  const birakanlar = [];
  for (const f of girisler) {
    try { const b = f(arg); if (typeof b === "function") birakanlar.push(b); } catch (e) { uyar("giriş kancası", e); }
  }
  return () => { for (const b of birakanlar) { try { b(); } catch (e) { uyar("giriş kancası bırakma", e); } } };
}

// ---- önizleme çizicileri
/** onizlemeKaydet(tur, (is_, yol, bilgi) => HTMLElement | null); null dönerse varsayılan çizim kullanılır. */
export function onizlemeKaydet(tur, fn) { if (typeof tur !== "string" || typeof fn !== "function") throw new Error("onizlemeKaydet: tur ve işlev gerekli"); onizlemeler.set(tur, fn); }
export function onizlemeCizici(tur) { return onizlemeler.get(tur) || null; }

// ---- Değişiklikler sekmesi ekleri (ör. yarış farkları): oturumun değişiklik listesinin üstüne çizilir.
const degisiklikEkleri_ = [];
/** degisiklikEkiKaydet(({is, oturum, yenile}) => HTMLElement | null) */
export function degisiklikEkiKaydet(fn) { if (typeof fn !== "function") throw new Error("degisiklikEkiKaydet: işlev gerekli"); degisiklikEkleri_.push(fn); }
export function degisiklikEkleri(arg) {
  const r = [];
  for (const f of degisiklikEkleri_) { try { const el = f(arg); if (el) r.push(el); } catch (e) { uyar("değişiklik eki", e); } }
  return r;
}
