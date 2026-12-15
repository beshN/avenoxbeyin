// Stüdyo servis istemcisi: satır başına bir JSON. Tauri'de invoke/listen, tarayıcıda mock.js'teki sahteServis.
// İstek {id, yontem, params}; yanıt {id, sonuc} | {id, hata:{kod,mesaj}}; olay {olay, veri}.

const ZAMAN_ASIMI_MS = 120000;

let siradaki = 0;
const bekleyenler = new Map();
const dinleyiciler = new Map();
let tasima = null;

export class ServisHatasi extends Error {
  constructor(mesaj, kod) {
    super(mesaj);
    this.kod = kod;
  }
}

function tasimaBul() {
  if (tasima) return tasima;
  const sahte = window.sahteServis;
  if (sahte) {
    tasima = { gonder: (satir) => sahte.gonder(satir), dinle: (fn) => sahte.dinle(fn) };
  } else if (window.__TAURI__?.core) {
    const t = window.__TAURI__;
    tasima = {
      gonder: (satir) => t.core.invoke("servis_gonder", { satir }),
      dinle: (fn) => t.event.listen("servis-olay", (e) => fn(typeof e.payload === "string" ? e.payload : JSON.stringify(e.payload))),
    };
  } else {
    throw new ServisHatasi("Servis kullanılamıyor.", "servis_yok");
  }
  tasima.dinle(satirAl);
  return tasima;
}

function satirAl(satir) {
  let m;
  try { m = JSON.parse(satir); } catch { return; }
  if (m && m.olay) {
    for (const fn of [...(dinleyiciler.get(m.olay) || [])]) {
      try { fn(m.veri || {}); } catch (e) { console.error("olay dinleyicisi", m.olay, e); }
    }
    return;
  }
  const b = m && bekleyenler.get(m.id);
  if (!b) return;
  bekleyenler.delete(m.id);
  clearTimeout(b.zaman);
  if (m.hata) b.red(new ServisHatasi(m.hata.mesaj || m.hata.kod, m.hata.kod));
  else b.coz(m.sonuc);
}

export function istek(yontem, params = {}) {
  return new Promise((coz, red) => {
    let t;
    try { t = tasimaBul(); } catch (e) { red(e); return; }
    const id = ++siradaki;
    const zaman = setTimeout(() => {
      bekleyenler.delete(id);
      red(new ServisHatasi(`${yontem} zaman aşımına uğradı.`, "zaman_asimi"));
    }, ZAMAN_ASIMI_MS);
    bekleyenler.set(id, { coz, red, zaman });
    Promise.resolve(t.gonder(JSON.stringify({ id, yontem, params }))).catch((e) => {
      bekleyenler.delete(id);
      clearTimeout(zaman);
      red(new ServisHatasi(typeof e === "string" ? e : e?.message || "Servise ulaşılamadı.", "servis_yok"));
    });
  });
}

export function dinle(olay, fn) {
  try { tasimaBul(); } catch { /* ilk istekte hata verir */ }
  if (!dinleyiciler.has(olay)) dinleyiciler.set(olay, new Set());
  dinleyiciler.get(olay).add(fn);
  return () => dinleyiciler.get(olay)?.delete(fn);
}
