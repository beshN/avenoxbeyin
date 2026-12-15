// DOM yardımcıları, biçimleme, güvenli markdown ve fark çizimi.
// Kural: dışarıdan gelen hiçbir metin innerHTML ile basılmaz; hepsi textContent / metin düğümü.

export function h(etiket, ozellik, ...cocuklar) {
  if (ozellik == null || typeof ozellik !== "object" || ozellik instanceof Node || Array.isArray(ozellik)) {
    cocuklar.unshift(ozellik);
    ozellik = {};
  }
  const [ad, ...siniflar] = etiket.split(".");
  const [tag, id] = ad.split("#");
  const el = document.createElement(tag || "div");
  if (id) el.id = id;
  if (siniflar.length) el.className = siniflar.join(" ");
  for (const [k, v] of Object.entries(ozellik)) {
    if (v == null || v === false) continue;
    if (k === "on") for (const [olay, fn] of Object.entries(v)) el.addEventListener(olay, fn);
    else if (k === "class") el.className = [el.className, v].filter(Boolean).join(" ");
    else if (k === "style") el.style.cssText = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k === "value") el.value = v;
    else if (k === "checked" || k === "disabled" || k === "selected") el[k] = !!v;
    else if (k === "text") el.textContent = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  ekle(el, cocuklar);
  return el;
}

export function ekle(el, cocuklar) {
  for (const c of [cocuklar].flat(Infinity)) {
    if (c == null || c === false || c === true) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function bosalt(el, ...yeni) {
  el.replaceChildren();
  return ekle(el, yeni);
}

// ---- simgeler (statik yol verisi; SVG DOM ile kurulur)
const YOLLAR = {
  pano: "M3 3h7v7H3zM14 3h7v4h-7zM14 11h7v10h-7zM3 14h7v7H3z",
  ajan: "M12 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM4 21c0-4 3.6-7 8-7s8 3 8 7",
  isler: "M4 6h16M4 12h16M4 18h10",
  yeni: "M12 5v14M5 12h14",
  bag: "M9 15l6-6M10 6l1-1a4.5 4.5 0 0 1 6.4 6.4l-1 1M14 18l-1 1a4.5 4.5 0 0 1-6.4-6.4l1-1",
  ayar: "M12 9a3 3 0 1 1 0 6 3 3 0 0 1 0-6zM12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1",
  klasor: "M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2h8.5A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z",
  oynat: "M7 5l12 7-12 7z",
  dur: "M6 6h12v12H6z",
  yenile: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7",
  ara: "M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14zM20 20l-4-4",
  kopya: "M9 9h11v11H9zM5 15H4V4h11v1",
  x: "M6 6l12 12M18 6L6 18",
  bilgi: "M12 8h.01M11 12h1v5h1M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18z",
  uygula: "M5 12l5 5L20 7",
  mesaj: "M4 5h16v11H9l-5 4z",
  goz: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 9a3 3 0 1 1 0 6 3 3 0 0 1 0-6z",
  cop: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  terminal: "M4 5h16v14H4zM8 10l3 2-3 2M13 15h3",
  bellek: "M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM8 8h7M8 12h7",
  skill: "M13 3L5 14h6l-1 7 8-11h-6z",
  kurallar: "M12 3l8 3v5c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6zM9 12l2 2 4-4",
  gorev: "M4 5h3v3H4zM4 11h3v3H4zM4 17h3v3H4zM10 6.5h10M10 12.5h10M10 18.5h10",
  ozet: "M5 4h14v16H5zM8 9h8M8 13h8M8 17h5",
  kokpit: "M4 18a8 8 0 1 1 16 0M12 18l4-6M12 6v2M5.6 9.6l1.4 1.4M18.4 9.6L17 11",
  film: "M4 5h16v14H4zM8 5v14M16 5v14M4 9h4M4 15h4M16 9h4M16 15h4",
  model: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5",
  beyin: "M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 1V5a3 3 0 0 0-3-1zM15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 1",
};

export function ikon(ad) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.8");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(NS, "path");
  p.setAttribute("d", YOLLAR[ad] || "");
  svg.append(p);
  return svg;
}

// ---- işçiler
export const ISCILER = {
  claude: { ad: "Claude Code", firma: "Anthropic", aile: "Opus", komut: "claude" },
  codex: { ad: "Codex", firma: "OpenAI", aile: "Astra", komut: "codex" },
  agy: { ad: "Antigravity", firma: "Google", aile: "Gemini", komut: "agy" },
  opencode: { ad: "OpenCode", firma: "OpenCode", aile: "Go", komut: "opencode" },
};
// Klasik işçi ekranları (isci_yonet) üç CLI'yı tanır; OpenCode yalnız Stüdyo'da (sohbet, alt ajan, yedek) çalışır.
export const ISCI_ADLARI = ["claude", "codex", "agy"];
export const STUDYO_MODELLERI = [...ISCI_ADLARI, "opencode"];

export function isciCip(arac, model, ek) {
  if (!arac || !ISCILER[arac]) return h("span.rozet.cerceve", arac || "oto");
  return h(`span.isci-cip.${arac}`, ek || {}, ISCILER[arac].ad, model ? h("span.model", model) : null);
}

export const ROLLER = {
  uygulayici: "Uygulayıcı", inceleyici: "İnceleyici", testci: "Testçi",
  arastirmaci: "Araştırmacı", planlayici: "Planlayıcı",
};
export const DURUMLAR = {
  calisiyor: "Çalışıyor", bitti: "Bitti", hata: "Hata", iptal: "İptal edildi",
  zaman_asimi: "Zaman aşımı", oldu: "Yanıt vermiyor", bilinmiyor: "Bilinmiyor",
};

export function durumGoster(durum) {
  const d = DURUMLAR[durum] ? durum : "bilinmiyor";
  return h(`span.durum.${d}`, h("i"), DURUMLAR[d] || durum);
}

export function kipRozet(kip) {
  return kip === "workspace-write" ? h("span.rozet.yazar", "Yazar") : h("span.rozet", "Salt okuma");
}

// ---- biçimleme
const sayiBicim = new Intl.NumberFormat("tr-TR");
export const sayi = (n) => (n == null || isNaN(n) ? "—" : sayiBicim.format(n));
export function kisaSayi(n) {
  if (n == null) return "—";
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace(".", ",") + " M";
  if (n >= 1e4) return Math.round(n / 1e3) + " B";
  return sayi(n);
}

export function sure(sn) {
  if (sn == null || isNaN(sn)) return "—";
  sn = Math.max(0, Math.round(sn));
  const s = Math.floor(sn / 3600), d = Math.floor((sn % 3600) / 60), x = sn % 60;
  if (s) return `${s} sa ${d} dk`;
  if (d) return x ? `${d} dk ${String(x).padStart(2, "0")} sn` : `${d} dk`;
  return `${x} sn`;
}

export function tarihAl(t) {
  if (t == null || t === "") return null;
  if (typeof t === "number") return new Date(t < 1e12 ? t * 1000 : t);
  const d = new Date(t);
  return isNaN(d) ? null : d;
}

export function goreli(t) {
  const d = tarihAl(t);
  if (!d) return "—";
  const fark = (Date.now() - d.getTime()) / 1000;
  if (fark < 0) return ileri(d);
  if (fark < 45) return "az önce";
  if (fark < 3600) return `${Math.round(fark / 60)} dk önce`;
  if (fark < 86400) return `${Math.round(fark / 3600)} sa önce`;
  if (fark < 86400 * 7) return `${Math.round(fark / 86400)} gün önce`;
  return d.toLocaleDateString("tr-TR", { day: "numeric", month: "short" });
}

function ileri(d) {
  const fark = (d.getTime() - Date.now()) / 1000;
  if (fark < 3600) return `${Math.max(1, Math.round(fark / 60))} dk sonra`;
  return saatMetni(d);
}

export function saatMetni(t) {
  const d = tarihAl(t);
  if (!d) return "—";
  const bugun = new Date();
  const saat = d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === bugun.toDateString()) return `bugün ${saat}`;
  const yarin = new Date(bugun.getTime() + 86400000);
  if (d.toDateString() === yarin.toDateString()) return `yarın ${saat}`;
  return d.toLocaleDateString("tr-TR", { weekday: "short", day: "numeric", month: "short" }) + " " + saat;
}

export function tamTarih(t) {
  const d = tarihAl(t);
  return d ? d.toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" }) : "—";
}

export const tabanAd = (yol) => (yol || "").replace(/[\\/]+$/, "").split(/[\\/]/).pop() || yol || "";

export function ajanBasHarf(baslik) {
  return (baslik || "?").trim().charAt(0).toLocaleUpperCase("tr-TR");
}

// ---- tost
export function tost(baslik, metin, tur = "iyi", ms) {
  const kutu = document.getElementById("tostlar");
  const el = h(`div.tost.${tur}`, h("span.imge"), h("div.govde", h("strong", baslik), metin ? h("span", metin) : null),
    h("button", { "aria-label": "Kapat", on: { click: () => el.remove() } }, ikon("x")));
  el.querySelector("button svg").setAttribute("width", "12");
  el.querySelector("button svg").setAttribute("height", "12");
  kutu.append(el);
  while (kutu.children.length > 4) kutu.firstChild.remove();
  setTimeout(() => el.remove(), ms ?? (tur === "hata" ? 9000 : 4200));
  return el;
}

export function hataTost(e, baslik = "İşlem tamamlanamadı") {
  console.warn(e);
  tost(baslik, e?.message || String(e), "hata");
}

// ---- uzun çağrı: düğmeyi kilitle, döner göster
export async function bekleyen(dugme, fn) {
  if (dugme) {
    if (dugme.disabled) return;
    dugme.disabled = true;
    dugme.classList.add("bekliyor");
    dugme.setAttribute("aria-busy", "true");
  }
  try {
    return await fn();
  } finally {
    if (dugme) {
      dugme.disabled = false;
      dugme.classList.remove("bekliyor");
      dugme.removeAttribute("aria-busy");
    }
  }
}

// ---- modal
let acikPerde = null;
export function pencereAc(icerik, { kapaninca } = {}) {
  pencereKapat();
  const onceki = document.activeElement;
  const perde = h("div.perde", { on: { mousedown: (e) => { if (e.target === perde) kapat(); } } }, icerik);
  function kapat() {
    if (!perde.isConnected) return;
    perde.remove();
    if (acikPerde === perde) acikPerde = null;
    document.removeEventListener("keydown", tus, true);
    kapaninca?.();
    onceki?.focus?.();
  }
  function tus(e) {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); kapat(); }
  }
  document.addEventListener("keydown", tus, true);
  perde.kapat = kapat;
  acikPerde = perde;
  document.body.append(perde);
  return perde;
}
export function pencereKapat() { acikPerde?.kapat(); }
export const pencereAcikMi = () => !!acikPerde;

export function onayla({ baslik, metin, liste, tamam = "Tamam", vazgec = "Vazgeç", tehlike = false, girdi = null }) {
  return new Promise((coz) => {
    let sonuc = false;
    const alan = girdi ? h("textarea.metin-alani", { placeholder: girdi.ipucu || "", rows: 3 }) : null;
    const tamamD = h(`button.dugme.${tehlike ? "tehlike-dolu" : "birincil"}`, {
      on: { click: () => {
        if (alan && girdi.zorunlu && !alan.value.trim()) { alan.focus(); return; }
        sonuc = alan ? alan.value.trim() : true; perde.kapat();
      } },
    }, tamam);
    const perde = pencereAc(
      h("div.pencere", { role: "dialog", "aria-modal": "true" },
        h("div.pencere-govde", h("h2", baslik), metin ? h("p", metin) : null,
          liste?.length ? h("ul", liste.map((x) => h("li", x))) : null, alan),
        h("div.pencere-alt", h("button.dugme", { on: { click: () => perde.kapat() } }, vazgec), tamamD)),
      { kapaninca: () => coz(sonuc) });
    (alan || tamamD).focus();
  });
}

// ---- klasör seçici bileşeni
export function klasorSecici({ deger, sec, degisti }) {
  const yol = h("div.yol");
  const ayarla = (v) => {
    deger = v || "";
    bosalt(yol, deger ? h("bdi", { dir: "ltr" }, deger) : "Proje klasörü seçilmedi");
    yol.classList.toggle("bos", !deger);
    yol.title = deger;
  };
  ayarla(deger);
  const d = h("button.dugme", { type: "button", on: { click: async () => {
    const v = await sec();
    if (v) { ayarla(v); degisti?.(v); }
  } } }, ikon("klasor"), "Seç");
  const kok = h("div.klasor-secici", yol, d);
  kok.deger = () => deger;
  kok.ayarla = ayarla;
  return kok;
}

export function parcali(secenekler, secili, degisti) {
  const kok = h("div.parcali", { role: "group" });
  let deger = secili;
  const ciz = () => {
    for (const b of kok.children) b.setAttribute("aria-pressed", String(b.dataset.deger === deger));
  };
  for (const [d, etiket] of secenekler) {
    kok.append(h("button", { type: "button", dataset: { deger: d }, on: { click: () => { deger = d; ciz(); degisti?.(d); } } }, etiket));
  }
  ciz();
  kok.deger = () => deger;
  return kok;
}

// ---- güvenli markdown → DOM
function satirIci(metin) {
  const parca = document.createDocumentFragment();
  const re = /(`[^`]+`)|(\*\*[^*]+\*\*)|(__[^_]+__)/g;
  let son = 0, m;
  while ((m = re.exec(metin))) {
    if (m.index > son) parca.append(metin.slice(son, m.index));
    const t = m[0];
    if (t.startsWith("`")) parca.append(h("code", t.slice(1, -1)));
    else parca.append(h("strong", t.slice(2, -2)));
    son = m.index + t.length;
  }
  if (son < metin.length) parca.append(metin.slice(son));
  return parca;
}

export function mdCiz(metin) {
  const kok = h("div.md");
  const satirlar = String(metin || "").replace(/\r\n/g, "\n").split("\n");
  let liste = null, paragraf = null;
  const kapat = () => { liste = null; paragraf = null; };
  for (let i = 0; i < satirlar.length; i++) {
    const s = satirlar[i];
    const kod = s.match(/^```\s*(\S*)/);
    if (kod) {
      const icerik = [];
      while (++i < satirlar.length && !/^```/.test(satirlar[i])) icerik.push(satirlar[i]);
      kok.append(h("pre", h("code", icerik.join("\n"))));
      kapat();
      continue;
    }
    const bas = s.match(/^(#{1,4})\s+(.*)$/);
    if (bas) { kok.append(h("h" + Math.min(4, bas[1].length + 1), satirIci(bas[2]))); kapat(); continue; }
    const mad = s.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
    if (mad) {
      const sirali = /\d/.test(mad[1]);
      const tag = sirali ? "ol" : "ul";
      if (!liste || liste.tagName.toLowerCase() !== tag) { liste = h(tag); kok.append(liste); }
      paragraf = null;
      const gorev = mad[2].match(/^\[( |x|X)\]\s+(.*)$/);
      if (gorev) liste.append(h("li.gorev", h(`span.kutu${gorev[1] === " " ? "" : ".dolu"}`), h("span", satirIci(gorev[2]))));
      else liste.append(h("li", satirIci(mad[2])));
      continue;
    }
    if (!s.trim()) { kapat(); continue; }
    if (liste && /^\s{2,}\S/.test(s)) { liste.lastChild.append(" ", satirIci(s.trim())); continue; }
    if (paragraf) paragraf.append(" ", satirIci(s.trim()));
    else { paragraf = h("p", satirIci(s)); kok.append(paragraf); liste = null; }
  }
  return kok;
}

// ---- fark (unified diff) → satır renkli pre
export function farkCiz(metin) {
  const kod = h("code");
  const pre = h("pre.fark", kod);
  let arti = 0, eksi = 0;
  for (const s of String(metin || "").replace(/^\n+/, "").replace(/\n+$/, "").split("\n")) {
    let sinif = "";
    if (/^diff --git /.test(s) || /^--- yeni dosya:/.test(s)) sinif = "dosya-isaret";
    else if (/^(\+\+\+|---)\s/.test(s) || /^(index|new file mode|deleted file mode|similarity|rename) /.test(s)) sinif = "meta";
    else if (s.startsWith("@@")) sinif = "bolum-isaret";
    else if (s.startsWith("+")) { sinif = "ekle"; arti++; }
    else if (s.startsWith("-")) { sinif = "sil"; eksi++; }
    kod.append(h(sinif ? `span.${sinif}` : "span", s || " "));
  }
  return { pre, arti, eksi };
}

export async function panoyaKopyala(metin, ad = "Kopyalandı") {
  try {
    await navigator.clipboard.writeText(metin);
    tost(ad, null, "iyi", 1800);
  } catch {
    tost("Kopyalanamadı", "Pano erişimi yok.", "uyari");
  }
}

export const MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
export const kisayolMetni = (t) => (MAC ? "⌘" : "Ctrl+") + t;

// Gezinme (app.js kurar; döngüsel içe aktarmayı önler)
export const git = (yol) => window.isciGit?.(yol);
export const paletAc = () => window.isciPalet?.();
