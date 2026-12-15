// Alt ajan (Faz 2): sohbet kartı ("alt_ajan" olayı) ve giriş kutusunda "@" ile model/hazır ajan seçme menüsü.
// Sonuç, Onaylı/Plan'da kullanıcı "Sonucu ana akışa al" demeden ana modele dönmez; kart bunu açıkça gösterir.
// Kural: dışarıdan gelen hiçbir metin innerHTML'e girmez; sonuç metni modelMetni (güvenli Markdown) ile çizilir.
import { h, ikon, ISCILER, hataTost, bekleyen, sure as sureMetni } from "../temel.js";
import { simge } from "./simgeler.js";
import { kartKaydet, girisKancasiKaydet } from "./kayit.js";
import { modelMetni, aracSatiri, onayKarti } from "./kartlar.js";

const MOD_AD = { plan: "Plan", onayli: "Onaylı", otonom: "Otonom", tam: "Tam yetki" };
const DURUM = {
  calisiyor: ["Çalışıyor", "uyari"], onay: ["Onay bekliyor", "uyari"], tamam: ["Bitti", "iyi"],
  alindi: ["Ana akışa alındı", "iyi"], reddedildi: ["Reddedildi", "cerceve"], durduruldu: ["Durduruldu", "cerceve"],
  hata: ["Hata", "hata"], yarida: ["Yarıda kaldı", "cerceve"],
};
// Kanıta dayalı doğrulama (ek_dogrulama): alt ajanın "bitti" iddiası Stüdyo'nun koşturduğu kapıdan geçer.
const DOGRULAMA = {
  dogrulaniyor: ["Doğrulanıyor", "uyari"], dogrulandi: ["Doğrulandı", "iyi"], dogrulanmadi: ["Doğrulanmadı", "hata"],
  yok: ["Doğrulama yok", "cerceve"],
};
const KESIN = new Set(["tamam", "alindi", "reddedildi", "durduruldu", "hata", "yarida"]);
const AKIS_SINIRI = 60;

const epoch = () => Date.now() / 1000;

// ---------------------------------------------------------------------------------------------------------
// Kart
// ---------------------------------------------------------------------------------------------------------
function altAjanKarti(ilk, baglam) {
  const s = { kimlik: ilk.kimlik, model: ilk.model, gorev: "", ajan: null, mod: null, salt_okur: false, oturum: null,
    baslangic: null, sure: null, adim: null, sonuc: null, degisiklik: null, neden: null, hata: null, uyari: null, durum: "calisiyor",
    dogrulama: null };
  let acik = true;       // çalışırken ve karar beklerken açık; bitince kapanır (kullanıcı elle değiştirdiyse dokunulmaz)
  let elleDegisti = false;
  let sayac = null;
  let altBirak = null;
  let akisHazir = false;

  // ---- iskelet
  const kok = h("div.ak-oge.ak-altajan", { dataset: { oge: "alt-ajan", kimlik: s.kimlik } });
  const ok = h("span.aa-ok", simge("asagiOk"));
  const modelYeri = h("span.aa-model");
  const ozetYeri = h("span.aa-ozet");
  const durumYeri = h("span.rozet.aa-durum");
  const sureYeri = h("span.aa-sure");
  const dogrulamaRozet = h("span.rozet.aa-dogrulama-rozet", { hidden: true });
  const ust = h("button.aa-ust", { type: "button", "aria-expanded": "true", on: { click: () => { elleDegisti = true; ac(!acik); } } },
    ok, h("span.aa-etiket", "Alt ajan"), modelYeri, ozetYeri, dogrulamaRozet, durumYeri, sureYeri);
  const dogrulamaOzet = h("span.aa-ipucu");
  const dogrulamaGovde = h("div.aa-dogrulama-govde");
  const dogrulamaBlok = h("div.aa-blok.aa-dogrulama", { hidden: true },
    h("div.aa-etiket-satir", h("span", "Doğrulama"), dogrulamaOzet), dogrulamaGovde);
  const gorevYeri = h("div.aa-gorev");
  const bilgiYeri = h("div.aa-bilgi");
  const adimYeri = h("div.aa-adim");
  const akis = h("div.aa-akis", { role: "log", "aria-label": "Alt ajanın akışı" });
  const uyariYeri = h("div.aa-uyari", { role: "alert", hidden: true });
  const sonucBaslik = h("div.aa-etiket-satir");
  const sonucGovde = h("div.aa-sonuc-govde");
  const sonucBlok = h("div.aa-blok.aa-sonuc", sonucBaslik, sonucGovde);
  const degisiklikGovde = h("pre.aa-degisiklik");
  const degisiklikBlok = h("div.aa-blok", h("div.aa-etiket-satir", h("span", "Değişiklikler"),
    h("span.aa-ipucu", "ayrı çalışma kopyasında; onaylayınca klasöre uygulanır")), degisiklikGovde);
  const durdurDugme = h("button.dugme.kucuk.tehlike", { type: "button", dataset: { eylem: "durdur" },
    on: { click: () => bekleyen(durdurDugme, async () => {
      try { await baglam.istek("altajan.durdur", { kimlik: s.kimlik }); } catch (e) { hataTost(e, "Alt ajan durdurulamadı"); }
    }) } }, ikon("dur"), "Durdur");
  const alDugme = h("button.dugme.kucuk.birincil", { type: "button", dataset: { eylem: "al" },
    on: { click: () => karar("al") } }, "Sonucu ana akışa al");
  const nedenGirdi = h("input.aa-neden", { type: "text", placeholder: "Reddetme gerekçesi (isteğe bağlı)", maxlength: "300",
    "aria-label": "Reddetme gerekçesi", on: { keydown: (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); karar("red"); } } } });
  const redDugme = h("button.dugme.kucuk", { type: "button", dataset: { eylem: "red" }, on: { click: () => karar("red") } }, "Reddet");
  const karariYeri = h("div.aa-karar", { hidden: true }, h("div.aa-karar-not", "Sonuç, siz onaylayana kadar ana modele verilmez."),
    h("div.aa-karar-satir", alDugme, nedenGirdi, redDugme));
  const eylemYeri = h("div.aa-eylem", { hidden: true }, durdurDugme);
  const govde = h("div.aa-govde", gorevYeri, bilgiYeri, adimYeri, akis, uyariYeri, dogrulamaBlok, sonucBlok, degisiklikBlok, karariYeri, eylemYeri);
  kok.append(ust, govde);

  async function karar(k) {
    const dugme = k === "al" ? alDugme : redDugme;
    const neden = nedenGirdi.value.trim();
    await bekleyen(dugme, async () => {
      try {
        await baglam.istek("altajan.karar", { kimlik: s.kimlik, karar: k, ...(k === "red" && neden ? { neden } : {}) });
        uygula(k === "al" ? { durum: "alindi" } : { durum: "reddedildi", neden: neden || null });
        ciz();
      } catch (e) { hataTost(e, k === "al" ? "Sonuç alınamadı" : "Reddedilemedi"); }
    });
  }

  // ---- durum
  function uygula(o) {
    for (const a of ["model", "gorev", "ajan", "mod", "oturum", "baslangic", "sure", "sonuc", "degisiklik"]) {
      if (o[a] != null && o[a] !== "") s[a] = o[a];
    }
    if (o.salt_okur != null) s.salt_okur = !!o.salt_okur;
    if (o.dogrulama && typeof o.dogrulama === "object") s.dogrulama = o.dogrulama;
    switch (o.durum) {
      case "basladi": case "adim":
        if (KESIN.has(s.durum) || s.durum === "onay") break;
        s.durum = "calisiyor";
        if (o.adim) s.adim = o.adim;
        break;
      case "bitti": s.durum = o.onay_gerekli ? "onay" : "tamam"; s.uyari = null; break;
      case "alindi": s.durum = "alindi"; s.uyari = null; break;
      case "reddedildi": s.durum = "reddedildi"; s.neden = o.neden || null; s.uyari = null; break;
      case "durduruldu": s.durum = "durduruldu"; break;
      case "hata":
        if (o.onay_gerekli) { s.durum = "onay"; s.uyari = o.neden || "Değişiklikler uygulanamadı."; }
        else { s.durum = "hata"; s.hata = o.neden || "Alt ajan hata verdi."; }
        break;
      default: break;
    }
  }

  function ac(deger) {
    acik = deger;
    govde.hidden = !acik;
    ust.setAttribute("aria-expanded", String(acik));
    kok.classList.toggle("kapali", !acik);
    if (acik) akisYukle();
  }

  const gecen = () => (s.baslangic != null ? epoch() - s.baslangic : null);
  function sureCiz() {
    const sn = s.durum === "calisiyor" ? gecen() : s.sure;
    sureYeri.textContent = sn != null ? sureMetni(sn) : "";
    if (!kok.isConnected && sayac) { clearInterval(sayac); sayac = null; }
  }

  function ciz() {
    const kesin = KESIN.has(s.durum);
    kok.dataset.durum = s.durum;
    kok.dataset.model = s.model || "";
    const isci = ISCILER[s.model];
    modelYeri.replaceChildren(h(`span.isci-cip.${s.model}`, isci?.ad || s.model || "?"));
    ozetYeri.textContent = (s.ajan ? s.ajan + " · " : "") + (s.gorev || "").replace(/\s+/g, " ").trim();
    ozetYeri.title = s.gorev || "";
    const [dAd, dSinif] = DURUM[s.durum] || [s.durum, "cerceve"];
    durumYeri.className = `rozet aa-durum ${dSinif}`;
    durumYeri.replaceChildren(...(s.durum === "calisiyor" ? [h("span.aa-nokta"), dAd] : [dAd]));

    gorevYeri.replaceChildren(h("div.aa-etiket-satir", h("span", "Görev")), h("div.aa-gorev-metin", s.gorev || ""));
    bilgiYeri.replaceChildren(...[
      s.mod ? h("span.rozet.cerceve", MOD_AD[s.mod] || s.mod) : null,
      s.salt_okur ? h("span.rozet.cerceve", "Salt okur") : null,
      s.ajan ? h("span.rozet.cerceve", "Hazır ajan: " + s.ajan) : null].filter(Boolean));
    bilgiYeri.hidden = !bilgiYeri.childElementCount;

    adimYeri.hidden = s.durum !== "calisiyor" || !s.adim;
    adimYeri.textContent = s.adim ? "Son adım: " + s.adim : "";

    uyariYeri.hidden = !(s.uyari || (s.durum === "hata" && s.hata) || s.durum === "yarida" || (s.durum === "reddedildi" && s.neden));
    uyariYeri.classList.toggle("hata", s.durum === "hata" || !!s.uyari);
    uyariYeri.textContent = s.uyari ? "Değişiklikler uygulanamadı: " + s.uyari
      : s.durum === "hata" ? s.hata
        : s.durum === "yarida" ? "Servis yeniden başlatıldı; bu alt ajan yarıda kaldı."
          : s.durum === "reddedildi" ? "Gerekçe: " + s.neden : "";

    sonucBlok.hidden = !s.sonuc;
    if (s.sonuc) {
      const onayda = s.durum === "onay";
      sonucBaslik.replaceChildren(h("span", s.durum === "reddedildi" ? "Reddedilen sonuç" : "Alt ajanın sonucu"),
        h("span.aa-ipucu", onayda ? "henüz ana modele verilmedi" : s.durum === "alindi" || s.durum === "tamam" ? "ana modele iletildi" : ""));
      if (sonucGovde.ham !== s.sonuc) {
        const m = modelMetni(s.sonuc);
        sonucGovde.replaceChildren(m);
        sonucGovde.ham = s.sonuc;
      }
    }
    dogrulamaCiz();
    degisiklikBlok.hidden = !s.degisiklik;
    degisiklikGovde.textContent = s.degisiklik || "";

    karariYeri.hidden = s.durum !== "onay";
    eylemYeri.hidden = s.durum !== "calisiyor";
    // Çalışırken akış açık tutulur; bitince (elle değiştirilmediyse) kart kapanır, karar beklerken açık kalır.
    if (!elleDegisti) {
      const hedef = !kesin && s.durum !== "tamam";
      if (hedef !== acik) ac(hedef);
    }
    if (s.durum === "calisiyor") {
      if (!sayac) sayac = setInterval(sureCiz, 1000);
      if (s.oturum) akisYukle();
    } else if (sayac) { clearInterval(sayac); sayac = null; }
    if (kesin || s.durum === "onay") { altBirak?.(); altBirak = null; akis.querySelectorAll(".ak-model:not(.ara)").forEach((e) => { e.hidden = true; }); }
    sureCiz();
  }

  // ---- doğrulama rozeti ve kanıt (komut, çıkış kodu, süre; çıktı sonu açılır-kapanır, düz metin)
  let dogrulamaImza = null;
  function dogrulamaCiz() {
    const d = s.dogrulama;
    // Alt ajan durdurulduysa/hata verdiyse yarım kalan "doğrulanıyor" gösterilmez.
    const gorunur = !!d && DOGRULAMA[d.durum] && !(d.durum === "dogrulaniyor" && s.durum !== "calisiyor");
    dogrulamaRozet.hidden = !gorunur;
    dogrulamaBlok.hidden = !gorunur;
    kok.dataset.dogrulama = gorunur ? d.durum : "";
    if (!gorunur) return;
    const [ad, sinif] = DOGRULAMA[d.durum];
    const deneme = d.deneme ? ` · düzeltme ${d.deneme}` : "";
    dogrulamaRozet.className = `rozet aa-dogrulama-rozet ${sinif}`;
    dogrulamaRozet.replaceChildren(...(d.durum === "dogrulaniyor" ? [h("span.aa-nokta"), ad + deneme] : [ad + deneme]));
    dogrulamaRozet.title = d.ozet || ad;
    dogrulamaOzet.textContent = d.durum === "dogrulaniyor"
      ? (d.duzeltme ? "kapı geçmedi; kanıt alt ajana geri gönderildi, düzeltiyor" : "kontroller koşuyor: " + (d.komutlar || []).join(", "))
      : (d.ozet || "");
    const imza = JSON.stringify([d.durum, d.deneme, d.kontroller, d.neden]);
    if (imza === dogrulamaImza) return;
    dogrulamaImza = imza;
    const satirlar = (d.kontroller || []).map((k) => {
      const sonuc = k.zaman_asimi ? "zaman aşımı" : `çıkış ${k.cikis}`;
      const ozet = h("summary.aa-kanit-ozet",
        h(`span.rozet.${k.gecti ? "iyi" : "hata"}`, k.gecti ? "geçti" : "kaldı"),
        h("code.aa-kanit-komut", k.komut || ""), h("span.aa-kanit-cikis", sonuc),
        k.sure != null ? h("span.aa-kanit-sure", sureMetni(k.sure)) : null);
      return h("details.aa-kanit", { dataset: { gecti: String(!!k.gecti) } }, ozet,
        h("pre.aa-kanit-cikti", k.cikti || "(çıktı yok)"));
    });
    dogrulamaGovde.replaceChildren(...satirlar,
      ...(d.neden && d.durum !== "dogrulaniyor" && !satirlar.length ? [h("div.aa-ipucu", d.neden)] : []));
    dogrulamaGovde.hidden = !dogrulamaGovde.childElementCount;
  }

  // ---- alt oturumun akışı (araç satırları, onay kartları); ilk açılışta geçmiş + canlı dinleme
  const aracHaritasi = new Map();
  const onaylar = new Map();
  let akan = null;
  const akisaEkle = (el) => {
    akis.append(el);
    while (akis.children.length > AKIS_SINIRI) akis.firstChild.remove();
    akis.scrollTop = akis.scrollHeight;
    return el;
  };
  function altOlay(o, cevapli = new Set()) {
    if (!o || typeof o !== "object") return;
    switch (o.tur) {
      case "metin_parca":
        if (KESIN.has(s.durum) || s.durum === "onay") break;
        if (!akan) akan = akisaEkle(modelMetni(""));
        akan.guncelle(akan.ham + (o.metin || ""));
        break;
      case "metin":
        if (KESIN.has(s.durum) || s.durum === "onay") { akan = null; break; }
        if (akan) { akan.guncelle(o.metin || ""); if (o.asama === "ara") akan.classList.add("ara"); akan = null; }
        else akisaEkle(modelMetni(o.metin || "", { asama: o.asama }));
        break;
      case "arac": {
        akan = null;
        const var_ = aracHaritasi.get(o.kimlik);
        if (var_) var_.guncelle(o);
        else aracHaritasi.set(o.kimlik, akisaEkle(aracSatiri(o, {})));
        break;
      }
      case "onay_iste": {
        akan = null;
        if (o.onay_otomatik || onaylar.has(o.kimlik)) break;
        const kart = onayKarti(o, { cevapla: async (k) => {
          try { await baglam.istek("onay.ver", { oturum: s.oturum, onay: o.kimlik, karar: k }); }
          catch (e) { hataTost(e, "Onay gönderilemedi"); throw e; }
        } });
        onaylar.set(o.kimlik, kart);
        akisaEkle(kart);
        if (cevapli.has(o.kimlik)) kart.kilitle("cevaplandi");
        break;
      }
      case "tur_bitti":
        akan = null;
        for (const k of onaylar.values()) if (!k.classList.contains("cevaplandi")) k.kilitle("cevaplandi");
        break;
      default: break;
    }
    akis.hidden = !akis.childElementCount;
  }
  async function akisYukle() {
    if (akisHazir || !s.oturum) return;
    akisHazir = true;
    const tampon = [];
    let yuklendi = false;
    if (!KESIN.has(s.durum) && s.durum !== "onay") {
      altBirak = baglam.dinleOturum(s.oturum, (o) => { if (yuklendi) altOlay(o); else tampon.push(o); });
    }
    try {
      const gecmis = await baglam.istek("oturum.olaylar", { oturum: s.oturum });
      const cevapli = new Set((gecmis || []).filter((e) => e.tur === "onay_cevap").map((e) => e.kimlik));
      for (const o of gecmis || []) altOlay(o, cevapli);
    } catch { /* geçmiş okunamadı: canlı akış yine çalışır */ }
    yuklendi = true;
    for (const o of tampon) altOlay(o);
    akis.hidden = !akis.childElementCount;
  }

  kok.guncelle = (o) => {
    const onceki = s.durum;
    uygula(o);
    ciz();
    // Karar bekleyen sonuç kaçırılmasın: canlı geçişte kart görünür alana getirilir.
    if (onceki !== "onay" && s.durum === "onay" && baglam.canli) requestAnimationFrame(() => kok.scrollIntoView?.({ block: "nearest" }));
  };
  kok.durumu = () => ({ ...s });
  uygula(ilk);
  ciz();
  // Geçmişten kurulan ve "çalışıyor" görünen kart gerçekten sürüyor mu? Servis belleğinde yoksa yarıda kalmıştır.
  if (!baglam.canli && s.durum === "calisiyor") {
    baglam.istek("altajan.liste", { oturum: baglam.oturum }).then((l) => {
      const k = (l || []).find((x) => x.kimlik === s.kimlik);
      if (s.durum === "calisiyor" && k?.durum === "yarida") { s.durum = "yarida"; ciz(); }
    }).catch(() => {});
  }
  return kok;
}

kartKaydet("alt_ajan", altAjanKarti);

// ---------------------------------------------------------------------------------------------------------
// "@" menüsü: giriş kutusunda satır başındaki "@" model ve hazır ajan listesini açar.
// ---------------------------------------------------------------------------------------------------------
const MODELLER = [
  { deger: "claude", model: "claude", ad: "Claude Code", aciklama: "Anthropic" },
  { deger: "codex", model: "codex", ad: "Codex", aciklama: "OpenAI" },
  { deger: "gemini", model: "agy", ad: "Gemini (Antigravity)", aciklama: "Google" },
  { deger: "opencode", model: "opencode", ad: "OpenCode", aciklama: "GLM-5.3 · OpenCode Go" },
  { deger: "hizli", model: "opencode", ad: "Hızlı alt ajan", aciklama: "OpenCode · DeepSeek V4.1 Flash" },
];
const ajanOnbellegi = new Map(); // iş kimliği -> Promise<ajan[]>

function ajanlariAl(baglam) {
  const is = baglam.is?.kimlik;
  if (!is) return Promise.resolve([]);
  if (!ajanOnbellegi.has(is)) {
    ajanOnbellegi.set(is, baglam.istek("altajan.ajanlar", { is }).then((l) => (Array.isArray(l) ? l : []))
      .catch(() => { ajanOnbellegi.delete(is); return []; }));
  }
  return ajanOnbellegi.get(is);
}

girisKancasiKaydet(({ kutu, giris, baglam }) => {
  const sar = h("div.aa-menu-sar", { hidden: true });
  const menu = h("div.aa-menu", { role: "listbox", id: "aa-menu-" + baglam.oturum, "aria-label": "Alt ajan seç" });
  sar.append(menu);
  giris.append(sar);
  kutu.setAttribute("aria-haspopup", "listbox");
  let secenekler = [];
  let secili = 0;
  let ajanlar = [];
  let acik = false;
  let sira = 0; // yanıtı gecikmiş eski sorguları yok saymak için

  const sorgu = () => {
    const satir = kutu.value;
    const m = /^@([a-z0-9-]*)$/.exec(satir);
    return m ? m[1] : null;
  };
  function kapat() {
    if (!acik) return;
    acik = false;
    sar.hidden = true;
    kutu.removeAttribute("aria-controls");
    kutu.setAttribute("aria-expanded", "false");
    kutu.removeAttribute("aria-activedescendant");
  }
  function sec(oge) {
    kutu.value = "@" + oge.deger + " ";
    kapat();
    kutu.dispatchEvent(new Event("input"));
    kutu.focus();
  }
  function isaretle() {
    [...menu.querySelectorAll(".aa-oge")].forEach((d, i) => {
      d.classList.toggle("sec", i === secili);
      d.setAttribute("aria-selected", String(i === secili));
      if (i === secili) { d.scrollIntoView({ block: "nearest" }); kutu.setAttribute("aria-activedescendant", d.id); }
    });
  }
  function ciz(q) {
    const izinli = baglam.is?.izinli_modeller;
    const eslesir = (o) => !q || o.deger.startsWith(q) || o.ad.toLocaleLowerCase("tr-TR").includes(q);
    const modeller = MODELLER.filter((m) => (!izinli || izinli.includes(m.model)) && eslesir(m));
    const ajanSecenek = ajanlar.filter((a) => !q || a.ad.startsWith(q) || (a.baslik || "").toLocaleLowerCase("tr-TR").includes(q) || a.ad.includes(q))
      .map((a) => ({ deger: a.ad, ad: a.baslik || a.ad, aciklama: a.aciklama, salt_okur: a.salt_okur, ajan: true }));
    secenekler = [...modeller, ...ajanSecenek];
    if (!secenekler.length) { kapat(); return; }
    secili = Math.min(secili, secenekler.length - 1);
    let n = 0;
    const satir = (o) => {
      const i = n++;
      return h("button.aa-oge", { type: "button", role: "option", id: `aa-oge-${baglam.oturum}-${i}`, dataset: { deger: o.deger },
        "aria-selected": "false", on: { mousedown: (e) => e.preventDefault(), click: () => sec(o), mousemove: () => { secili = i; isaretle(); } } },
      o.ajan ? h("span.aa-oge-ikon", simge("kural")) : h(`span.aa-oge-nokta.${o.model}`),
      h("span.aa-oge-ad", o.ad),
      h("span.aa-oge-deger", "@" + o.deger),
      o.ajan ? h("span.aa-oge-aciklama", (o.aciklama || "").split(/(?<=[.!?])\s/)[0]) : h("span.aa-oge-aciklama", o.aciklama),
      o.ajan ? h("span.rozet.cerceve.aa-oge-kip", o.salt_okur ? "Salt okur" : "Yazar") : null);
    };
    menu.replaceChildren(
      ...(modeller.length ? [h("div.aa-grup", { role: "presentation" }, "Modeller"), ...modeller.map(satir)] : []),
      ...(ajanSecenek.length ? [h("div.aa-grup", { role: "presentation" }, "Hazır ajanlar"), ...ajanSecenek.map(satir)] : []));
    acik = true;
    sar.hidden = false;
    kutu.setAttribute("aria-controls", menu.id);
    kutu.setAttribute("aria-expanded", "true");
    isaretle();
  }
  async function guncelle() {
    const q = sorgu();
    if (q === null) { kapat(); return; }
    const bu = ++sira;
    if (!ajanlar.length) {
      ciz(q); // modeller hemen; hazır ajanlar gelince tamamlanır
      const l = await ajanlariAl(baglam);
      if (bu !== sira || sorgu() === null) return;
      ajanlar = l;
    }
    ciz(q);
  }
  const girdi = () => { secili = 0; guncelle(); };
  const tus = (e) => {
    if (!acik || e.isComposing) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); e.stopImmediatePropagation();
      secili = (secili + (e.key === "ArrowDown" ? 1 : -1) + secenekler.length) % secenekler.length;
      isaretle();
    } else if ((e.key === "Enter" || e.key === "Tab") && !e.shiftKey && secenekler.length) {
      e.preventDefault(); e.stopImmediatePropagation();
      sec(secenekler[secili]);
    } else if (e.key === "Escape") {
      e.preventDefault(); e.stopImmediatePropagation();
      kapat();
    }
  };
  const odaktanCik = () => setTimeout(kapat, 120);
  kutu.addEventListener("input", girdi);
  kutu.addEventListener("keydown", tus, true); // sohbetin Enter-gönder işleyicisinden önce
  kutu.addEventListener("blur", odaktanCik);
  return () => {
    kutu.removeEventListener("input", girdi);
    kutu.removeEventListener("keydown", tus, true);
    kutu.removeEventListener("blur", odaktanCik);
    sar.remove();
  };
});
