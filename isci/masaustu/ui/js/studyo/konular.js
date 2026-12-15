// Sağ panel "Konular": etkin işin oturumları, durumuna göre gruplanmış; üretim işlerinde üstte Yapıtlar.
import { h, bosalt, ikon, goreli } from "../temel.js";
import { istek, dinle } from "../servis.js";
import { durum, durumDegistir, kabukAbone, yeniSohbet, sohbeteGit } from "./kabuk.js";
import { GRUPLAR, isOturumlari, konuGrubu, baslikMetni, oturumAbone } from "./oturumlar.js";
import { durumSimgesi } from "./yan.js";
import { simge } from "./simgeler.js";

const GRUP_ONEK = "isci.konuGrup.";
const oku = (a) => { try { return localStorage.getItem(a); } catch { return null; } };
const yaz = (a, d) => { try { localStorage.setItem(a, d); } catch { /* özel kip */ } };
// Bitti grubu varsayılan kapalı; diğerleri açık.
const grupAcik = (g) => (oku(GRUP_ONEK + g) ?? (g === "bitti" ? "0" : "1")) === "1";

export function kisaZaman(ms) {
  if (!ms) return "";
  const sn = (Date.now() - ms) / 1000;
  if (sn < 45) return "şimdi";
  if (sn < 3600) return Math.max(1, Math.round(sn / 60)) + " dk";
  if (sn < 86400) return Math.round(sn / 3600) + " sa";
  if (sn < 86400 * 7) return Math.round(sn / 86400) + " gün";
  return goreli(ms);
}

const duzMetin = (m) => String(m || "").replace(/```[\s\S]*?```/g, " ").replace(/[#*`>_]|\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/\s+/g, " ").trim().slice(0, 140);

// ---- Yapıtlar (yalnız üretim işleri): ciktilar/ klasöründeki son dosyalar
const GORSEL = /\.(png|jpe?g|gif|webp|svg|bmp)$/i;
const VIDEO = /\.(mp4|mov|webm|mkv|m4v)$/i;
const SES = /\.(mp3|wav|ogg|m4a|flac)$/i;

function yapitlar(is_) {
  const sarmal = h("section.yapitlar", { "aria-label": "Yapıtlar" });
  const izgara = h("div.yapit-izgara");
  sarmal.append(h("div.panel-etiket", h("span", "Yapıtlar")), izgara);
  let nesil = 0;

  async function yukle() {
    const bu = ++nesil;
    let l = [];
    try { l = ((await istek("dosya.liste", { is: is_.kimlik, alt: "ciktilar" })) || []).filter((d) => !d.klasor && !d.kesildi); }
    catch { l = []; }
    if (bu !== nesil) return;
    l.sort((a, b) => (b.degisme || 0) - (a.degisme || 0));
    const kartlar = l.slice(0, 3).map((d) => {
      const gorsel = GORSEL.test(d.ad);
      const onizle = h("div.yapit-onizle", simge(VIDEO.test(d.ad) ? "video" : SES.test(d.ad) ? "dosya" : gorsel ? "gorsel" : "dosya"));
      if (gorsel && (d.boyut || 0) <= 2 * 1048576) {
        istek("dosya.oku", { is: is_.kimlik, yol: d.yol }).then((s) => {
          if (s?.tur === "gorsel" && bu === nesil) bosalt(onizle, h("img", { src: `data:${s.mime || "image/png"};base64,${s.base64}`, alt: "", loading: "lazy" }));
        }).catch(() => {});
      }
      return h("button.yapit-kart", { type: "button", title: d.yol, dataset: { yol: d.yol },
        on: { click: () => { window.dispatchEvent(new CustomEvent("isci:onizleme-ac", { detail: { yol: d.yol } })); } } },
      onizle, h("span.yapit-ad", d.ad));
    });
    const hepsi = h("button#yapit-hepsi.yapit-kart.hepsi", { type: "button",
      on: { click: () => window.dispatchEvent(new CustomEvent("isci:sag-sekme", { detail: { sekme: "dosyalar" } })) } },
    h("div.yapit-onizle", simge("sagOk")), h("span.yapit-ad", "Tümünü görüntüle"));
    bosalt(izgara, l.length ? [...kartlar, hepsi] : h("div.panel-bos", "Henüz yapıt yok. Üretilen dosyalar ciktilar klasöründe burada görünür."));
  }
  let zaman = null;
  const birak = dinle("oturum.olay", (v) => {
    const o = v.olay || {};
    if (o.tur === "tur_bitti" || (o.tur === "arac" && o.durum === "bitti" && o.dosyalar?.length)) { clearTimeout(zaman); zaman = setTimeout(yukle, 300); }
  });
  sarmal.birak = () => { birak(); clearTimeout(zaman); nesil++; };
  yukle();
  return sarmal;
}

// ---- Konular
export function konularPaneli(is_) {
  const ara = h("input.konu-ara-girdi", { type: "search", placeholder: "Konularda ara", "aria-label": "Konularda ara", autocomplete: "off", spellcheck: "false" });
  const yeni = h("button#konu-yeni.dugme.sade.kucuk.ust-ikon", { type: "button", title: "Yeni sohbet", "aria-label": "Yeni sohbet", on: { click: () => yeniSohbet() } }, ikon("yeni"));
  const yapit = is_.tur === "uretim" ? yapitlar(is_) : null;
  const liste = h("div.konu-liste", { role: "list" });
  const kok = h("div.konular", { dataset: { is: is_.kimlik } },
    h("div.konu-ara", h("span.konu-ara-ikon", ikon("ara")), ara, yeni), yapit, liste);

  function satir(k, g) {
    const bekleyen = g === "bekleyen";
    const ozet = bekleyen ? "Onayınızı bekliyor" : g === "calisiyor" && !k.ozet ? "Çalışıyor…" : duzMetin(k.ozet) || (g === "yarida" ? "Yarıda kaldı; devam edebilirsiniz" : g === "bos" ? "Henüz mesaj yok" : "");
    return h("button.konu-satir", { type: "button", role: "listitem", dataset: { oturum: k.kimlik, grup: g },
      "aria-current": k.kimlik === durum.aktifOturum ? "true" : null,
      on: { click: () => { durumDegistir({ aktifOturum: k.kimlik }); sohbeteGit(); } } },
    durumSimgesi(g),
    h("span.konu-metin", h("span.konu-baslik", baslikMetni(k)), h(`span.konu-ozet${bekleyen ? ".bekleyen" : ""}`, ozet)),
    h("span.konu-zaman", kisaZaman(k.son)));
  }

  let onceki = "";
  function ciz() {
    const q = ara.value.trim().toLocaleLowerCase("tr-TR");
    const hepsi = isOturumlari(is_.kimlik);
    const eslesen = hepsi.filter((k) => !q || `${baslikMetni(k)} ${k.ozet}`.toLocaleLowerCase("tr-TR").includes(q));
    const gruplar = new Map(GRUPLAR.map(([g]) => [g, []]));
    for (const k of eslesen) gruplar.get(konuGrubu(k)).push(k);

    const yeniIcerik = h("div.konu-icerik");
    for (const [g, ad] of GRUPLAR) {
      const l = gruplar.get(g);
      if (!l.length) continue;
      const acik = q ? true : grupAcik(g);
      yeniIcerik.append(h("section.konu-grup", { dataset: { grup: g }, class: acik ? "" : "kapali" },
        h("button.konu-grup-baslik", { type: "button", "aria-expanded": String(acik), dataset: { grup: g },
          on: { click: () => { if (!q) { yaz(GRUP_ONEK + g, acik ? "0" : "1"); ciz(); } } } },
        h("span.ok", simge("sagOk")), h("span.etiket", ad), h("span.chip", String(l.length))),
        acik ? h("div.konu-satirlar", l.map((k) => satir(k, g))) : null));
    }
    if (!eslesen.length) {
      yeniIcerik.append(q
        ? h("div.panel-bos", `“${ara.value.trim()}” ile eşleşen konu yok.`)
        : h("div.konu-bos", h("div.konu-bos-ikon", simge("yeniSohbet")), h("strong", "Bu işte henüz sohbet yok"),
          h("p", "Yeni bir sohbet başlatın; konular burada durumuna göre gruplanır."),
          h("button.dugme.birincil.kucuk", { type: "button", on: { click: () => yeniSohbet() } }, ikon("yeni"), "Yeni sohbet")));
    }
    if (yeniIcerik.innerHTML === onceki) return;
    onceki = yeniIcerik.innerHTML;
    const odak = document.activeElement;
    const anahtar = liste.contains(odak) ? odak.dataset.oturum ? `[data-oturum="${odak.dataset.oturum}"]` : odak.dataset.grup ? `.konu-grup-baslik[data-grup="${odak.dataset.grup}"]` : null : null;
    const ust = kok.scrollTop;
    bosalt(liste, yeniIcerik);
    kok.scrollTop = ust;
    if (anahtar) liste.querySelector(anahtar)?.focus({ preventScroll: true });
  }
  ara.addEventListener("input", ciz);
  ara.addEventListener("keydown", (e) => { if (e.key === "Escape" && ara.value) { e.stopPropagation(); ara.value = ""; ciz(); } });
  const b1 = oturumAbone(ciz), b2 = kabukAbone(ciz);
  const saat = setInterval(() => { onceki = ""; ciz(); }, 60000); // göreli zamanlar
  kok.birak = () => { b1(); b2(); clearInterval(saat); yapit?.birak?.(); };
  ciz();
  return kok;
}
