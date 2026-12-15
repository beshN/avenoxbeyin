// Yarıştır (Faz 2 eki): aynı kod görevini 2-4 modele paralel verir; her biri ayrı çalışma kopyasında çalışır.
// Sohbette yarış kartı (yarışmacı başına durum, süre, değişen dosya sayısı, test sonucu), sohbet başlığında "Yarıştır"
// düğmesi, sağ panelin Değişiklikler sekmesinde yarışmacı başına fark ve "Bunu seç" / "Hepsini at".
// Kural: dışarıdan gelen hiçbir metin innerHTML'e girmez (h() yalnız metin düğümü kurar).
import { h, ekle, ikon, ISCILER, tost, hataTost, bekleyen, onayla, pencereAc, farkCiz, sure as sureMetni } from "../temel.js";
import { istek, dinle } from "../servis.js";
import { durum as kabukDurum } from "./kabuk.js";
import { kartKaydet, sohbetUstuKaydet, degisiklikEkiKaydet } from "./kayit.js";
import { modelMetni } from "./kartlar.js";

const SECENEKLER = [
  { deger: "claude", model: "claude", ad: "Claude Code" },
  { deger: "codex", model: "codex", ad: "Codex" },
  { deger: "gemini", model: "agy", ad: "Gemini (Antigravity)" },
  { deger: "opencode", model: "opencode", ad: "OpenCode (GLM)" },
  { deger: "hizli", model: "opencode", ad: "Hızlı (DeepSeek Flash)" },
];
const Y_DURUM = {
  hazirlaniyor: ["Hazırlanıyor", "cerceve"], calisiyor: ["Çalışıyor", "uyari"], test: ["Test ediliyor", "uyari"],
  bitti: ["Bitti", "iyi"], hata: ["Hata", "hata"], durduruldu: ["Durduruldu", "cerceve"],
};
const R_DURUM = {
  calisiyor: ["Yarışıyor", "uyari"], secim: ["Seçim bekliyor", "uyari"], uygulaniyor: ["Uygulanıyor", "uyari"],
  secildi: ["Seçildi", "iyi"], atildi: ["Atıldı", "cerceve"],
};
const ACIK = new Set(["calisiyor", "secim", "uygulaniyor"]);
const Y_SUREN = new Set(["hazirlaniyor", "calisiyor", "test"]);

const epoch = () => Date.now() / 1000;
const yarislar = new Map();       // kimlik -> son yaris olayı
const oturumYarisi = new Map();   // oturum -> en son yarış kimliği
const secili = new Map();         // yarış kimliği -> Değişiklikler'de gösterilen yarışmacı sırası
const panelYenileyiciler = new Map(); // oturum -> { yenile, imza }

const modelAdi = (y) => (y.alt_model ? (y.alt_model.includes("flash") ? "Hızlı" : "OpenCode") + " · " + y.alt_model.split("/").pop()
  : ISCILER[y.model]?.ad || y.model || "?");
const imza = (o) => [o.durum, o.uyari || "", ...(o.yarismacilar || []).map((y) => y.durum + (y.yama_var ? "+" : ""))].join("|");

function kaydet(oturum, o) {
  if (!o?.kimlik) return;
  yarislar.set(o.kimlik, o);
  if (oturum) oturumYarisi.set(oturum, o.kimlik);
}

function testRozeti(t) {
  if (!t) return null;
  const [ad, sinif] = t.durum === "gecti" ? ["Test geçti", "iyi"] : t.durum === "kaldi" ? [`Test kaldı (${t.kod})`, "hata"] : ["Test çalışmadı", "cerceve"];
  return h(`span.rozet.yr-test.${sinif}`, { title: t.neden || (t.cikti || "").slice(-400) || "", dataset: { test: t.durum } }, ad);
}
const istatistik = (y) => (y.yama_var ? h("span.yr-stat", h("span.arti", "+" + (y.arti || 0)), " ", h("span.eksi", "−" + (y.eksi || 0)),
  h("span.yr-dosya", ` · ${y.dosya || 0} dosya`)) : (y.durum === "bitti" ? h("span.yr-stat.bos", "değişiklik yok") : null));

function farklariAc(kimlik, sira) {
  if (sira != null) secili.set(kimlik, sira);
  window.dispatchEvent(new CustomEvent("isci:degisiklik-ac", { detail: { yaris: kimlik } }));
  window.dispatchEvent(new CustomEvent("isci:sag-sekme", { detail: { sekme: "degisiklik" } })); // sağ panel Konular'daysa
}

async function sec(kimlik, sira, dugme) {
  await bekleyen(dugme, async () => {
    try {
      const r = await istek("yaris.sec", { kimlik, sira });
      tost("Fark uygulandı", r?.uygulama === "uc_yollu" ? "Üç yollu birleştirmeyle uygulandı; öteki kopyalar silindi." : "Öteki çalışma kopyaları silindi.");
    } catch (e) {
      hataTost(e, e?.kod === "uygulanamadi" ? "Fark uygulanamadı; ana klasöre dokunulmadı" : "Seçilemedi");
    }
  });
}

async function hepsiniAt(kimlik, dugme, calisiyor) {
  const tamam = await onayla({ baslik: calisiyor ? "Yarış durdurulsun mu?" : "Bütün farklar atılsın mı?", tehlike: true,
    tamam: calisiyor ? "Durdur ve at" : "Hepsini at",
    metin: "Yarışmacıların çalışma kopyaları silinir; ana klasöre hiçbir değişiklik uygulanmaz." });
  if (!tamam) return;
  await bekleyen(dugme, async () => {
    try { await istek("yaris.at", { kimlik }); tost("Yarış atıldı", "Ana klasör değişmedi."); }
    catch (e) { hataTost(e, "Yarış atılamadı"); }
  });
}

// ---------------------------------------------------------------------------------------------------------
// Sohbet kartı
// ---------------------------------------------------------------------------------------------------------
function yarisKarti(ilk, baglam) {
  let s = ilk;
  let sayac = null;
  const kok = h("div.ak-oge.ak-yaris", { dataset: { oge: "yaris", kimlik: ilk.kimlik } });
  const durumYeri = h("span.rozet.yr-durum");
  const sureYeri = h("span.yr-sure");
  const ust = h("div.yr-ust", h("span.yr-ikon", ikon("skill")), h("span.yr-etiket", "Yarış"), h("span.yr-ozet"), durumYeri, sureYeri);
  const satirlar = h("div.yr-satirlar", { role: "list" });
  const uyari = h("div.yr-uyari", { role: "alert", hidden: true });
  const sonuc = h("div.yr-sonuc", { hidden: true });
  const farkDugme = h("button.dugme.kucuk", { type: "button", dataset: { eylem: "farklar" }, on: { click: () => farklariAc(s.kimlik) } },
    ikon("goz"), "Farkları karşılaştır");
  const atDugme = h("button.dugme.kucuk.tehlike", { type: "button", dataset: { eylem: "at" },
    on: { click: () => hepsiniAt(s.kimlik, atDugme, s.durum === "calisiyor") } });
  const eylem = h("div.yr-eylem", farkDugme, atDugme);
  kok.append(ust, satirlar, uyari, sonuc, eylem);

  function satir(y) {
    const [dAd, dSinif] = Y_DURUM[y.durum] || [y.durum, "cerceve"];
    const kazanan = s.durum === "secildi" && s.kazanan === y.sira;
    const sn = Y_SUREN.has(y.durum) ? (y.baslangic ? epoch() - y.baslangic : null) : y.sure;
    const dugmeler = [];
    if (y.yama_var && s.durum !== "secildi" && s.durum !== "atildi") {
      dugmeler.push(h("button.dugme.kucuk.sade", { type: "button", dataset: { eylem: "fark", sira: String(y.sira) },
        on: { click: () => farklariAc(s.kimlik, y.sira) } }, "Farkı gör"));
      if (s.durum === "secim") {
        const d = h("button.dugme.kucuk.birincil", { type: "button", dataset: { eylem: "sec", sira: String(y.sira) },
          on: { click: () => sec(s.kimlik, y.sira, d) } }, "Bunu seç");
        dugmeler.push(d);
      }
    }
    if (y.durum === "calisiyor" || y.durum === "hazirlaniyor") {
      const d = h("button.dugme.kucuk.sade", { type: "button", dataset: { eylem: "durdur", sira: String(y.sira) }, on: { click: () => bekleyen(d, async () => {
        try { await istek("yaris.durdur", { kimlik: s.kimlik, sira: y.sira }); } catch (e) { hataTost(e, "Yarışmacı durdurulamadı"); }
      }) } }, ikon("dur"), "Durdur");
      dugmeler.push(d);
    }
    return h("div.yr-satir", { role: "listitem", dataset: { sira: String(y.sira), durum: y.durum, model: y.model || "" }, class: kazanan ? "kazanan" : "" },
      h("span.yr-sira", String(y.sira)),
      h(`span.isci-cip.${y.model}`, modelAdi(y)),
      h(`span.rozet.yr-y-durum.${dSinif}`, ...(Y_SUREN.has(y.durum) ? [h("span.aa-nokta"), dAd] : [dAd])),
      h("span.yr-y-sure", sn != null ? sureMetni(sn) : ""),
      istatistik(y), testRozeti(y.test),
      kazanan ? h("span.rozet.iyi.yr-kazanan", "Kazanan") : null,
      h("span.bosluk"), ...dugmeler,
      y.adim && Y_SUREN.has(y.durum) ? h("div.yr-adim", y.adim) : null,
      y.neden && y.durum !== "bitti" ? h("div.yr-neden", y.neden) : null);
  }

  function sureCiz() {
    const sn = ACIK.has(s.durum) && s.baslangic ? epoch() - s.baslangic : null;
    sureYeri.textContent = sn != null && s.durum === "calisiyor" ? sureMetni(sn) : "";
    for (const el of satirlar.querySelectorAll(".yr-satir")) {
      const y = (s.yarismacilar || []).find((x) => String(x.sira) === el.dataset.sira);
      if (y && Y_SUREN.has(y.durum) && y.baslangic) el.querySelector(".yr-y-sure").textContent = sureMetni(epoch() - y.baslangic);
    }
    if (!kok.isConnected && sayac) { clearInterval(sayac); sayac = null; }
  }

  function ciz() {
    kok.dataset.durum = s.durum;
    ust.querySelector(".yr-ozet").textContent = (s.gorev || "").replace(/\s+/g, " ").trim();
    ust.querySelector(".yr-ozet").title = s.gorev || "";
    const [dAd, dSinif] = R_DURUM[s.durum] || [s.durum, "cerceve"];
    durumYeri.className = `rozet yr-durum ${dSinif}`;
    durumYeri.textContent = dAd;
    satirlar.replaceChildren(...(s.yarismacilar || []).map(satir));
    const uyariVar = !!s.uyari && s.durum === "secim";
    uyari.hidden = !uyariVar;
    uyari.textContent = uyariVar ? "Seçilen fark uygulanamadı; ana klasöre dokunulmadı. " + s.uyari : "";
    const kaz = (s.yarismacilar || []).find((y) => y.sira === s.kazanan);
    sonuc.hidden = !(s.durum === "secildi" || s.durum === "atildi");
    sonuc.replaceChildren(...(s.durum === "secildi" && kaz ? [h("div.yr-sonuc-baslik", `${kaz.sira}. yarışmacının (${modelAdi(kaz)}) farkı çalışma klasörüne uygulandı.`),
      kaz.sonuc ? h("div.yr-rapor", modelMetni(kaz.sonuc)) : null]
      : s.durum === "atildi" ? [h("div.yr-sonuc-baslik", "Yarış atıldı; ana klasör değişmedi." + (s.neden ? ` (${s.neden})` : ""))] : []).filter(Boolean));
    const herhangiYama = (s.yarismacilar || []).some((y) => y.yama_var);
    farkDugme.hidden = !(herhangiYama && (s.durum === "secim" || s.durum === "calisiyor"));
    atDugme.replaceChildren(ikon("cop"), s.durum === "calisiyor" ? "Yarışı durdur" : "Hepsini at");
    eylem.hidden = !(s.durum === "calisiyor" || s.durum === "secim");
    if (ACIK.has(s.durum)) { if (!sayac) sayac = setInterval(sureCiz, 1000); }
    else if (sayac) { clearInterval(sayac); sayac = null; }
    sureCiz();
  }

  kok.guncelle = (o) => { s = o; kaydet(baglam.oturum, o); ciz(); };
  kok.durumu = () => ({ ...s });
  kaydet(baglam.oturum, ilk);
  ciz();
  return kok;
}
kartKaydet("yaris", yarisKarti);

// Canlı olaylar: yarış seçim aşamasına geçince sağ panelde farklar açılır; açık panel durum değişince yenilenir.
dinle("oturum.olay", (v) => {
  const o = v?.olay;
  if (o?.tur !== "yaris") return;
  const onceki = yarislar.get(o.kimlik);
  kaydet(v.oturum, o);
  if (v.oturum !== kabukDurum.aktifOturum) return;
  if (o.durum === "secim" && onceki?.durum !== "secim") { farklariAc(o.kimlik); return; }
  const p = panelYenileyiciler.get(v.oturum);
  if (p && p.imza !== imza(o) && p.el.isConnected) p.yenile();
});

// ---------------------------------------------------------------------------------------------------------
// Değişiklikler sekmesi: yarışmacı başına fark, "Bunu seç" / "Hepsini at"
// ---------------------------------------------------------------------------------------------------------
const listeIstenen = new Set();
degisiklikEkiKaydet(({ oturum, yenile }) => {
  const kimlik = oturumYarisi.get(oturum);
  const o = kimlik && yarislar.get(kimlik);
  if (!o) {
    if (!listeIstenen.has(oturum)) { // sohbet açılmadan panel çizildi: servisten bir kez sor
      listeIstenen.add(oturum);
      istek("yaris.liste", { oturum }).then((l) => {
        const son = (l || []).at(-1);
        if (son) { kaydet(oturum, son); if (ACIK.has(son.durum)) yenile(); }
      }).catch(() => {});
    }
    return null;
  }
  if (!ACIK.has(o.durum)) return null;
  const ys = o.yarismacilar || [];
  const hazir = ys.filter((y) => y.yama_var);
  let sira = secili.get(o.kimlik);
  if (!hazir.some((y) => y.sira === sira)) sira = hazir[0]?.sira ?? null;
  const el = h("div.yr-panel", { dataset: { kimlik: o.kimlik, durum: o.durum } });
  panelYenileyiciler.set(oturum, { yenile, imza: imza(o), el });

  const sekmeler = h("div.yr-sekmeler", { role: "tablist", "aria-label": "Yarışmacılar" }, ys.map((y) => {
    const [dAd] = Y_DURUM[y.durum] || [y.durum];
    return h("button.yr-sekme", { type: "button", role: "tab", "aria-selected": String(y.sira === sira), disabled: !y.yama_var,
      dataset: { sira: String(y.sira), model: y.model || "" }, title: y.yama_var ? "" : (y.durum === "bitti" ? "Değişiklik yok" : dAd),
      on: { click: () => { secili.set(o.kimlik, y.sira); yenile(); } } },
    h(`span.aa-oge-nokta.${y.model}`), h("span.yr-sekme-ad", `${y.sira}. ${modelAdi(y)}`),
    y.yama_var ? h("span.yr-sekme-stat", `+${y.arti || 0} −${y.eksi || 0}`) : h("span.yr-sekme-stat", dAd),
    y.test ? h(`span.yr-sekme-test.${y.test.durum}`, { title: y.test.durum === "gecti" ? "Test geçti" : "Test kaldı" }, y.test.durum === "gecti" ? "✓" : "✗") : null);
  }));
  const at = h("button.dugme.kucuk.tehlike", { type: "button", dataset: { eylem: "hepsini-at" },
    on: { click: () => hepsiniAt(o.kimlik, at, o.durum === "calisiyor") } }, o.durum === "calisiyor" ? "Yarışı durdur" : "Hepsini at");
  const secY = ys.find((y) => y.sira === sira);
  const secDugme = secY && o.durum === "secim" ? h("button.dugme.kucuk.birincil", { type: "button", dataset: { eylem: "bunu-sec", sira: String(sira) },
    on: { click: () => sec(o.kimlik, sira, secDugme) } }, ikon("uygula"), "Bunu seç") : null;
  const not = o.durum === "calisiyor" ? "Yarışmacılar çalışıyor; bitenlerin farkı görülebilir."
    : o.durum === "uygulaniyor" ? "Seçilen fark uygulanıyor…" : "Bir yarışmacının farkını seçin: ana klasöre o uygulanır, ötekiler silinir.";
  const govde = h("div.yr-farklar", sira == null ? h("div.on-bos", o.durum === "calisiyor" ? "Henüz biten yarışmacı yok." : "Hiçbir yarışmacı değişiklik üretmedi.")
    : h("div.on-not", "Fark yükleniyor…"));
  ekle(el, [h("div.yr-panel-ust", h("span.yr-etiket", "Yarış"), h("span.yr-panel-gorev", { title: o.gorev || "" }, o.gorev || "")),
    sekmeler,
    o.uyari ? h("div.yr-uyari", { role: "alert" }, "Uygulanamadı; ana klasöre dokunulmadı. " + o.uyari) : null,
    h("div.yr-panel-eylem", h("span.yr-not", not), h("span.bosluk"), secDugme, o.durum === "uygulaniyor" ? null : at),
    govde]);
  if (sira != null) {
    istek("yaris.fark", { kimlik: o.kimlik, sira }).then((liste) => {
      if (!el.isConnected && govde.childElementCount === 0) return;
      govde.replaceChildren(...(liste || []).map((d) => {
        const { pre, arti, eksi } = farkCiz(d.diff || "");
        return h("details.degisiklik.yr-fark", { open: true, dataset: { yol: d.yol } },
          h("summary", h("span.dosya-ad", d.yol), h("span.rozet.cerceve", { dataset: { tur: d.durum } },
            { yeni: "yeni", silindi: "silindi", tasindi: "taşındı" }[d.durum] || "değişti"),
          h("span.artieksi", h("span.arti", "+" + arti), " ", h("span.eksi", "−" + eksi))),
          pre, d.kesildi ? h("div.on-not", "Fark çok uzun olduğu için kısaltıldı.") : null);
      }));
      if (!govde.childElementCount) govde.append(h("div.on-bos", "Bu yarışmacının farkı boş."));
    }).catch((e) => govde.replaceChildren(h("div.on-not.hata", "Fark okunamadı: " + (e?.message || e))));
  }
  return el;
});

// ---------------------------------------------------------------------------------------------------------
// Başlatma: sohbet başlığında "Yarıştır" (yalnız kod işlerinde) ve pencere
// ---------------------------------------------------------------------------------------------------------
function yarisPenceresi(b) {
  const izinli = b.is?.izinli_modeller;
  const secenekler = SECENEKLER.filter((x) => !izinli || izinli.includes(x.model));
  const kutular = secenekler.map((x, i) => ({ x, kutu: h("input", { type: "checkbox", value: x.deger, checked: i < 2, dataset: { model: x.deger } }) }));
  const gorev = h("textarea.metin-alani.yr-gorev", { id: "yaris-gorev", rows: "6", placeholder: "Her modele aynen verilecek görev…", "aria-label": "Yarış görevi" });
  const not = h("div.not.yr-pencere-not");
  const basla = h("button#yaris-basla.dugme.birincil", { type: "button" }, ikon("skill"), "Yarışı başlat");
  const guncelle = () => {
    const n = kutular.filter((k) => k.kutu.checked).length;
    basla.disabled = n < 2 || n > 4 || !gorev.value.trim();
    not.textContent = n < 2 ? "En az 2 model seçin." : n > 4 ? "En çok 4 model seçilebilir." : `${n} model yarışacak.`;
  };
  kutular.forEach((k) => k.kutu.addEventListener("change", guncelle));
  gorev.addEventListener("input", guncelle);
  const perde = pencereAc(
    h("div.pencere.yr-pencere", { role: "dialog", "aria-modal": "true", "aria-labelledby": "yaris-baslik" },
      h("div.pencere-govde",
        h("h2#yaris-baslik", "Yarıştır"),
        h("p", "Aynı görev seçilen modellere verilir; her biri ayrı bir çalışma kopyasında tam yetkiyle çalışır. "
          + "Bitince farkları sağ panelde karşılaştırıp birini seçersiniz; ana klasöre yalnız o uygulanır."),
        h("div.alan", h("label", "Modeller"), h("div.onay-satir.yr-modeller", kutular.map(({ x, kutu }) => h("label.onay", kutu, x.ad))), not),
        h("div.alan", h("label", { for: "yaris-gorev" }, "Görev"), gorev),
        b.is?.test_komutu ? h("div.not", "Her yarışmacının kopyasında test çalıştırılacak: ", h("code", b.is.test_komutu)) : null),
      h("div.pencere-alt", h("button.dugme", { type: "button", on: { click: () => perde.kapat() } }, "Vazgeç"), basla)));
  basla.addEventListener("click", () => bekleyen(basla, async () => {
    const modeller = kutular.filter((k) => k.kutu.checked).map((k) => k.x.deger);
    try { await istek("yaris.baslat", { oturum: b.oturum, modeller, gorev: gorev.value.trim() }); perde.kapat(); }
    catch (e) { hataTost(e, "Yarış başlatılamadı"); }
  }));
  guncelle();
  gorev.focus();
}

sohbetUstuKaydet((b) => {
  if (b.is?.tur !== "kod") return null;
  return h("button#yaris-dugme.dugme.sade.kucuk.yr-dugme", { type: "button", title: "Aynı görevi birden çok modele yarıştır (ya da sohbete: @yaris claude,codex görev)",
    "aria-label": "Yarıştır", on: { click: () => yarisPenceresi(b) } }, ikon("skill"), h("span", "Yarıştır"));
});
