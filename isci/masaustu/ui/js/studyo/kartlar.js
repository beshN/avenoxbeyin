// Sohbet akışı öğeleri. Kural: dışarıdan gelen hiçbir metin innerHTML'e girmez; hepsi metin düğümü.
import { h, ikon } from "../temel.js";

const ARAC_IKON = { oku: "goz", yaz: "kopya", duzenle: "kopya", komut: "terminal", ara: "ara", web: "bag", mcp: "ayar", diger: "bilgi" };
const ARAC_AD = { oku: "Okuma", yaz: "Yazma", duzenle: "Düzenleme", komut: "Komut", ara: "Arama", web: "Web", mcp: "Araç", diger: "Araç" };
const KARAR_ETIKET = { cevaplandi: "Cevaplandı", izin: "İzin verildi", oturum_boyu: "Bu oturumda hep izin verildi", red: "Reddedildi" };

// ---- güvenli Markdown (başlık, liste, kod bloğu, satır içi kod, kalın, bağlantı)
function guvenliBaglanti(url) {
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch { return null; }
}

function satirIci(metin) {
  const parca = document.createDocumentFragment();
  const re = /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\[[^\]\n]+\]\([^)\s]+\))/g;
  let son = 0, m;
  while ((m = re.exec(metin))) {
    if (m.index > son) parca.append(metin.slice(son, m.index));
    const t = m[0];
    if (t.startsWith("`")) parca.append(h("code", t.slice(1, -1)));
    else if (t.startsWith("**")) parca.append(h("strong", t.slice(2, -2)));
    else {
      const [, ad, url] = t.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      const href = guvenliBaglanti(url);
      parca.append(href ? h("a", { href, target: "_blank", rel: "noopener noreferrer" }, ad) : t);
    }
    son = m.index + t.length;
  }
  if (son < metin.length) parca.append(metin.slice(son));
  return parca;
}

export function mdCizGuvenli(metin) {
  const kok = h("div.md");
  const satirlar = String(metin || "").replace(/\r\n/g, "\n").split("\n");
  let liste = null, paragraf = null;
  const kapat = () => { liste = null; paragraf = null; };
  for (let i = 0; i < satirlar.length; i++) {
    const s = satirlar[i];
    if (/^```/.test(s)) {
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
      const tag = /\d/.test(mad[1]) ? "ol" : "ul";
      if (!liste || liste.tagName.toLowerCase() !== tag) { liste = h(tag); kok.append(liste); }
      paragraf = null;
      liste.append(h("li", satirIci(mad[2])));
      continue;
    }
    if (!s.trim()) { kapat(); continue; }
    if (paragraf) paragraf.append(" ", satirIci(s.trim()));
    else { paragraf = h("p", satirIci(s)); kok.append(paragraf); liste = null; }
  }
  return kok;
}

// ---- akış öğeleri
export function kullaniciMesaji(metin, { sirada = false } = {}) {
  return h("div.ak-oge.ak-kullanici", { dataset: { oge: "kullanici" } },
    h("div.kullanici-balon", h("span.kullanici-metin", metin)),
    sirada ? siradaRozeti() : null);
}

export function siradaRozeti() {
  return h("span.rozet.cerceve.sirada-rozet", { title: "Tur bitince gönderilecek" }, "sırada");
}

// Akan metin: parça geldikçe güncellenir (kapsayıcı kalır, içerik yeniden çizilir).
export function modelMetni(metin, { asama = "yanit" } = {}) {
  const kok = h(`div.ak-oge.ak-model${asama === "ara" ? ".ara" : ""}`, { dataset: { oge: "model" } });
  const ic = h("div.model-metni");
  kok.append(ic);
  kok.guncelle = (yeni) => { kok.ham = yeni; ic.replaceChildren(mdCizGuvenli(yeni)); };
  kok.ham = "";
  kok.guncelle(metin);
  return kok;
}

function girdiMetni(v) {
  if (v == null) return "";
  return typeof v === "string" ? v : JSON.stringify(v, null, 2);
}

// ikon + özet; tıklayınca girdi/çıktı açılır. duzenle/yaz tıklanınca sağ panelde değişiklik açılır.
export function aracSatiri(olay, { dosyaAc } = {}) {
  const kok = h("div.ak-oge.ak-arac", { dataset: { oge: "arac", kimlik: olay.kimlik } });
  const dugme = h("button.arac-ust", { type: "button", "aria-expanded": "false" });
  const detay = h("div.arac-detay", { hidden: true });
  kok.append(dugme, detay);
  const acKapat = () => {
    const ac = detay.hidden;
    detay.hidden = !ac;
    dugme.setAttribute("aria-expanded", String(ac));
    kok.classList.toggle("acik", ac);
    if (ac && (olay.ad === "duzenle" || olay.ad === "yaz") && olay.dosyalar?.length) dosyaAc?.(olay.dosyalar[0]);
  };
  dugme.addEventListener("click", acKapat);
  kok.guncelle = (o) => {
    olay = o;
    kok.dataset.durum = o.durum;
    dugme.replaceChildren(
      h("span.arac-ikon", ikon(ARAC_IKON[o.ad] || "bilgi")),
      h("span.arac-ad", ARAC_AD[o.ad] || "Araç"),
      h("span.arac-ozet", o.ozet || ""),
      h("span.arac-durum", o.durum === "basladi" ? "çalışıyor" : o.durum === "hata" ? "hata" : "tamam"));
    const g = girdiMetni(o.girdi), c = girdiMetni(o.cikti);
    detay.replaceChildren(
      g ? h("div.arac-blok", h("div.arac-etiket", "Girdi"), h("pre", g)) : null,
      c ? h("div.arac-blok", h("div.arac-etiket", "Çıktı"), h("pre", c)) : null,
      o.dosyalar?.length ? h("div.arac-dosyalar", o.dosyalar.map((d) =>
        h("button.dugme.sade.kucuk.dosya-bag", { type: "button", on: { click: () => dosyaAc?.(d) } }, d))) : null,
      !g && !c && !o.dosyalar?.length ? h("div.arac-etiket", "Ayrıntı yok.") : null);
  };
  kok.guncelle(olay);
  return kok;
}

// Onay ayrıntısı: sürücünün girdi sözlüğünden okunur metin (komut, yol, içerik/fark önizlemesi).
// Sözlük asla h()'ye çocuk olarak verilmez (nitelik sanılır; geçersiz anahtar kartı düşürür).
const ONIZLEME_SINIRI = 4000;
function kisalt(m) { return m.length > ONIZLEME_SINIRI ? m.slice(0, ONIZLEME_SINIRI) + "\n… (kısaltıldı)" : m; }
export function onayAyrintiMetni(olay) {
  const a = olay?.ayrinti;
  if (a == null || a === "") return "";
  if (typeof a !== "object") return kisalt(String(a));
  const al = (...adlar) => { for (const k of adlar) if (typeof a[k] === "string" && a[k]) return a[k]; return null; };
  const satirla = (m, on) => m.split("\n").map((s) => on + s).join("\n");
  const parca = [];
  const komut = (typeof olay.komut === "string" && olay.komut) || al("command", "CommandLine");
  if (komut) parca.push("$ " + komut);
  const yol = al("file_path", "notebook_path", "path", "AbsolutePath", "TargetFile");
  if (yol) parca.push(yol);
  else if (Array.isArray(olay.yollar) && olay.yollar.length) parca.push(olay.yollar.join("\n"));
  const eski = al("old_string"), yeni = al("new_string");
  if (eski) parca.push(satirla(eski, "- "));
  if (yeni) parca.push(satirla(yeni, "+ "));
  if (Array.isArray(a.edits)) for (const e of a.edits) {
    if (typeof e?.old_string === "string") parca.push(satirla(e.old_string, "- "));
    if (typeof e?.new_string === "string") parca.push(satirla(e.new_string, "+ "));
  }
  const icerik = al("content", "CodeContent", "ReplacementContent", "new_source");
  if (icerik) parca.push(icerik);
  if (!parca.length) {
    try { return kisalt(JSON.stringify(a, null, 2)); } catch { return ""; }
  }
  return kisalt(parca.join("\n\n"));
}

// Cevaplanınca düğmeler kilitlenir, seçilen yazılır.
export function onayKarti(olay, { cevapla } = {}) {
  const kok = h("div.ak-oge.ak-onay", { dataset: { oge: "onay", kimlik: olay.kimlik }, role: "group", "aria-label": "Onay isteği" });
  const ayrinti = onayAyrintiMetni(olay);
  const durumYeri = h("div.onay-sonuc", { hidden: true });
  const dugmeler = [];
  const kilitle = (karar) => {
    dugmeler.forEach((d) => { d.disabled = true; });
    kok.classList.add("cevaplandi");
    kok.dataset.karar = karar || "";
    durumYeri.hidden = !karar;
    durumYeri.textContent = karar ? KARAR_ETIKET[karar] || karar : "";
  };
  const sec = async (karar, d) => {
    if (kok.classList.contains("cevaplandi")) return;
    kilitle(karar);
    try { await cevapla?.(karar); }
    catch { // başarısız: yeniden denenebilsin
      kok.classList.remove("cevaplandi"); delete kok.dataset.karar;
      dugmeler.forEach((x) => { x.disabled = false; }); durumYeri.hidden = true;
    }
  };
  const etiket = { izin: ["İzin ver", "birincil"], oturum_boyu: ["Bu oturumda hep", ""], red: ["Reddet", "tehlike"] };
  for (const s of olay.secenekler || []) {
    const [ad, sinif] = etiket[s] || [s, ""];
    const d = h(`button.dugme.kucuk${sinif ? "." + sinif : ""}`, { type: "button", dataset: { karar: s }, on: { click: () => sec(s, d) } }, ad);
    dugmeler.push(d);
  }
  kok.append(
    h("div.onay-ust", h("span.onay-ikon", ikon("bilgi")), h("strong", "Onay gerekiyor"), h("span.arac-ad", ARAC_AD[olay.ad] || "")),
    h("div.onay-ozet", olay.ozet || ""),
    ayrinti ? h("pre.onay-ayrinti", ayrinti) : null,
    h("div.onay-alt", ...dugmeler, durumYeri));
  kok.kilitle = kilitle;
  return kok;
}

export function hataSatiri(olay, { modellereGit } = {}) {
  const git = olay.hata_turu === "giris" || olay.hata_turu === "kurulu_degil";
  return h("div.ak-oge.ak-hata", { role: "alert", dataset: { oge: "hata", hataTuru: olay.hata_turu || "" } },
    h("span.hata-ikon", ikon("bilgi")),
    h("span.hata-metin", olay.mesaj || "Bir hata oluştu."),
    git ? h("button.dugme.kucuk.hata-git", { type: "button", on: { click: () => modellereGit?.() } }, "Modeller ekranına git") : null);
}

export function turAyraci({ durum = "tamam", kullanim, sureMs } = {}) {
  const sayi = (n) => new Intl.NumberFormat("tr-TR").format(n);
  const parcalar = [{ tamam: "Tamam", durduruldu: "Durduruldu", hata: "Hata" }[durum] || durum];
  if (sureMs != null && sureMs >= 0) parcalar.push((sureMs / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 1 }) + " sn");
  if (kullanim && (kullanim.girdi != null || kullanim.cikti != null)) {
    parcalar.push(`${sayi(kullanim.girdi ?? 0)} girdi / ${sayi(kullanim.cikti ?? 0)} çıktı`);
  }
  return h("div.ak-oge.tur-ayraci", { role: "separator", dataset: { oge: "tur-ayraci", durum } },
    h("span.cizgi"), h("span.tur-ayraci-metin", parcalar.join(" · ")), h("span.cizgi"));
}
