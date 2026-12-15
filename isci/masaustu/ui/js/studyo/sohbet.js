// Sohbet ekranı: akış (akan metin, araç satırları, onay kartları), giriş, model/mod seçici, Durdur.
// Geçmiş oturum.olaylar ile çizilir, sonra oturum.olay dinlenir.
import { h, bosalt, ikon, hataTost, ISCILER, STUDYO_MODELLERI } from "../temel.js";
import { istek, dinle } from "../servis.js";
import { durum, durumDegistir, aktifIsAl, kabukAbone, yeniSohbet } from "./kabuk.js";
import { turGlyph, isMenusu } from "./yan.js";
import { oturumAbone, oturumAl, baslikMetni } from "./oturumlar.js";
import { menuAc } from "./menu.js";
import { simge } from "./simgeler.js";
import { kullaniciMesaji, modelMetni, aracSatiri, onayKarti, hataSatiri, siradaRozeti, turAyraci } from "./kartlar.js";
import { kartOlustur, kartKayitliMi, sohbetUstuOgeleri, girisKancalariniBagla, kayitliEkranlar } from "./kayit.js";
const modellereGit = () => window.isciGit?.(kayitliEkranlar().some((e) => e.ad === "modeller") ? "modeller" : "ayarlar");

const OTONOM_UYARI = "isci.otonomUyari";
const MODLAR = [["plan", "Plan"], ["onayli", "Onaylı"], ["otonom", "Otonom"], ["tam", "Tam yetki"]];
const saklanan = (a) => { try { return localStorage.getItem(a); } catch { return null; } };
const sakla = (a, d) => { try { localStorage.setItem(a, d); } catch { /* özel kip */ } };

// Servis `zaman`ı epoch saniye (sayı) yazar; eski/sahte kayıtlarda ISO metin olabilir.
const zamanMs = (z) => (typeof z === "number" ? z * 1000 : typeof z === "string" ? Date.parse(z) || null : null);

// ---- açık oturumlar: her açık sohbet canlı bir CLI sürecidir. En çok ACIK_SINIR tanesi açık tutulur; en eskisi
// (tur sürmüyorsa) kapatılır. Kapalı oturum ilk gönderimde yeniden açılır (sohbetAc → hazirla).
const ACIK_SINIR = 3;
let acikSira = []; // [{ oturum, is }], en yeni başta
function oturumKullanildi(oturum, is) {
  acikSira = [{ oturum, is }, ...acikSira.filter((a) => a.oturum !== oturum)];
  if (acikSira.length > ACIK_SINIR) fazlayiKapat();
}
async function fazlayiKapat() {
  for (const aday of acikSira.slice(ACIK_SINIR).reverse()) {
    if (acikSira.length <= ACIK_SINIR) return;
    const l = await istek("oturum.liste", { is: aday.is }).catch(() => []);
    if (l.find((m) => m.kimlik === aday.oturum)?.durum === "calisiyor") continue; // sürmekte olan turu öldürme
    acikSira = acikSira.filter((a) => a.oturum !== aday.oturum);
    istek("oturum.kapat", { oturum: aday.oturum }).catch(() => {});
  }
}
dinle("servis.coktu", () => { acikSira = []; }); // servis yeniden başlar: hiçbir oturum açık değil
// Yeni sohbeti kabuk (yan menü, Konular) açar; açık-oturum sınırına buradan dahil edilir.
// OpenCode üzerinden seçilebilir modeller: servis başına bir kez okunur.
let altModellerSozu = null;
const altModellerAl = () => (altModellerSozu ||= istek("modeller.alt_modeller").catch(() => { altModellerSozu = null; return { opencode: [] }; }));
window.addEventListener("isci:oturum-acildi", (e) => { if (e.detail?.oturum) oturumKullanildi(e.detail.oturum, e.detail.is); });

function degisiklikAc(yol) {
  durumDegistir({ sagPanelAcik: true, sagSekme: "degisiklikler", sagDosya: yol });
  window.dispatchEvent(new CustomEvent("isci:degisiklik-ac", { detail: { yol } }));
}

// Sohbet gövdesi: akış + giriş. Dönen öğede `birak()` dinleyicileri kaldırır.
export function sohbetAc(oturum) {
  const kok = h("section.sohbet", { dataset: { oturum } });
  const akis = h("div.akis", { role: "log", "aria-live": "polite", "aria-label": "Sohbet akışı" });
  const kaydir = h("div.akis-kaydir", akis);
  const bosYer = h("div.akis-bos", "Bir mesaj yazarak başlayın.");
  akis.append(bosYer);

  let meta = null;
  let acik = false; // bu pencerede oturum.ac ile açıldığı doğrulandı mı
  let turde = false;
  let siradaSayisi = 0;
  let turBasi = null;
  let akan = null;
  let yapisik = true;
  const aracHaritasi = new Map();
  const onaylar = [];
  const yerel = new Map(); // yerelde çizilmiş kullanıcı mesajları (sunucu yankısını atlamak için)
  let birakildi = false;

  kaydir.addEventListener("scroll", () => { yapisik = kaydir.scrollHeight - kaydir.scrollTop - kaydir.clientHeight < 60; });
  const alta = () => { if (yapisik) kaydir.scrollTop = kaydir.scrollHeight; };
  const ekle = (el) => { bosYer.remove(); akis.append(el); alta(); return el; };

  // ---- Faz 2 kayıt defteri bağlamı: kartlara, başlık düğmelerine ve giriş kancalarına verilir.
  const kancaBirakanlar = new Set();
  const baglamAl = (canli = true) => ({
    oturum,
    get is() { return aktifIsAl(); },
    meta: () => meta,
    istek,
    dinleOturum(kimlik, fn) {
      const b = dinle("oturum.olay", (v) => { if (v?.oturum === kimlik) fn(v.olay); });
      const sar = () => { kancaBirakanlar.delete(sar); b(); };
      kancaBirakanlar.add(sar);
      return sar;
    },
    ekle: (el) => ekle(el),
    canli,
  });
  const kartHaritasi = new Map(); // `${tur}:${kimlik}` -> kart (aynı kimlikli ikinci olay karta güncelle çağırır)

  // ---- giriş alanı
  const uyariYeri = h("div.sohbet-uyari-yeri");
  const metinKutusu = h("textarea.sohbet-girdi", { rows: "1", placeholder: "Bir şey yazın… (Enter gönderir, Shift+Enter satır ekler)", "aria-label": "Mesaj", disabled: true });
  const oto = () => { metinKutusu.style.height = "auto"; metinKutusu.style.height = Math.min(metinKutusu.scrollHeight, 200) + "px"; };
  // Oturum kapalıysa (servis/uygulama yeniden başladı, en eski olarak kapatıldı) kayıtlı model ve modla açar.
  async function hazirla() {
    if (!acik) {
      const m = await istek("oturum.ac", { is: meta?.is || durum.aktifIs, model: meta?.model || "claude", mod: meta?.mod, oturum,
        ...(meta?.model === "opencode" && meta?.alt_model ? { alt_model: meta.alt_model } : {}) });
      meta = { ...meta, ...m };
      acik = true;
    }
    oturumKullanildi(oturum, meta?.is || durum.aktifIs);
  }
  // Açık oturum gerektiren istek: kapalıysa önce açar; oturum_kapali gelirse bir kez yeniden açıp dener.
  async function acikIstek(yontem, params) {
    await hazirla();
    try { return await istek(yontem, params); }
    catch (e) {
      if (e?.kod !== "oturum_kapali") throw e;
      acik = false;
      await hazirla();
      return istek(yontem, params);
    }
  }
  const modelSecici = h("select.model-secici", { "aria-label": "Model", disabled: true, on: { change: async () => {
    try {
      await acikIstek("oturum.model", { oturum, model: modelSecici.value });
      if (meta) { meta.model = modelSecici.value; meta.alt_model = null; }
    } catch (e) { hataTost(e, "Model değiştirilemedi"); if (meta) modelSecici.value = meta.model; }
    altModelGoster();
  } } });
  // OpenCode seçiliyken OpenCode üzerinden çalışacak model (GLM-5.3 varsayılan, Kimi, DeepSeek...).
  const altModelSecici = h("select.alt-model-secici", { "aria-label": "OpenCode modeli", hidden: true, disabled: true, on: { change: async () => {
    const onceki = meta?.alt_model || null;
    try {
      await acikIstek("oturum.model", { oturum, model: "opencode", alt_model: altModelSecici.value });
      if (meta) meta.alt_model = altModelSecici.value;
    } catch (e) { hataTost(e, "OpenCode modeli değiştirilemedi"); altModelGoster(onceki); }
  } } });
  async function altModelGoster(secili) {
    const opencode = meta?.model === "opencode";
    altModelSecici.hidden = !opencode;
    if (!opencode) return;
    const liste = (await altModellerAl())?.opencode || [];
    const deger = secili !== undefined ? secili : meta?.alt_model;
    bosalt(altModelSecici, liste.map((m, i) => h("option", { value: m.kimlik, title: `${m.etiket} — ${m.aciklama || ""}`,
      selected: deger ? m.kimlik === deger : i === 0 }, m.ad)));
    altModelSecici.title = liste.find((m) => m.kimlik === altModelSecici.value)?.etiket || "OpenCode modeli";
  }
  const modDugmeleri = MODLAR.map(([m, ad]) => h("button.mod-dugme", { type: "button", role: "radio", dataset: { mod: m }, disabled: true,
    on: { click: () => modDegistir(m) } }, ad));
  const modAnahtari = h("div.mod-anahtar", { role: "radiogroup", "aria-label": "Çalışma modu" }, modDugmeleri);
  const durdur = h("button.dugme.tehlike.durdur", { type: "button", hidden: true, title: "Turu durdur",
    on: { click: async () => { try { await istek("oturum.durdur", { oturum }); } catch (e) { hataTost(e, "Durdurulamadı"); } } } },
  ikon("dur"), "Durdur");
  const gonderDugme = h("button.dugme.birincil.gonder", { type: "button", disabled: true, on: { click: () => gonder() } }, "Gönder");
  const giris = h("div.sohbet-giris", uyariYeri, metinKutusu,
    h("div.giris-alt", modelSecici, altModelSecici, modAnahtari, h("div.bosluk"), durdur, gonderDugme));
  kok.append(kaydir, giris);
  const girisBirak = girisKancalariniBagla({ kutu: metinKutusu, giris, baglam: baglamAl(true) });

  const modGoster = (m) => modDugmeleri.forEach((d) => { const a = d.dataset.mod === m; d.classList.toggle("secili", a); d.setAttribute("aria-checked", String(a)); });
  const turDurumu = (v) => {
    turde = v;
    durdur.hidden = !v;
    // Tur sürerken Gönder mesajı sıraya ekler; turu durdurmadan araya girmek için "Yönlendir" (ek_yonlendirme).
    gonderDugme.textContent = v ? "Sıraya ekle" : "Gönder";
    gonderDugme.title = v ? "Tur bitince gönderilir" : "";
    kok.classList.toggle("turde", v);
  };
  const etkinlestir = (acik) => {
    [metinKutusu, modelSecici, altModelSecici, gonderDugme, ...modDugmeleri].forEach((e) => { e.disabled = !acik; });
    if (acik) metinKutusu.focus({ preventScroll: true });
  };

  async function modDegistir(m) {
    const onceki = meta?.mod;
    modGoster(m);
    try {
      await acikIstek("oturum.mod", { oturum, mod: m });
      if (meta) meta.mod = m;
      if (m === "otonom" && saklanan(OTONOM_UYARI) !== "1") {
        sakla(OTONOM_UYARI, "1");
        const u = h("div.uyari-serit", { role: "status", dataset: { uyari: "otonom" } },
          h("span", "Otonom: dosya düzenlemeleri ve izinli komutlar sormadan çalışır."),
          h("button.dugme.sade.kucuk", { type: "button", "aria-label": "Kapat", on: { click: () => u.remove() } }, ikon("x")));
        uyariYeri.append(u);
      }
    } catch (e) { hataTost(e, "Mod değiştirilemedi"); modGoster(onceki); }
  }

  // ---- gönderme
  async function gonder() {
    const metin = metinKutusu.value.trim();
    if (!metin || metinKutusu.disabled) return;
    metinKutusu.value = ""; oto();
    const sirada = turde;
    const el = ekle(kullaniciMesaji(metin, { sirada }));
    akan = null;
    yerel.set(metin, (yerel.get(metin) || 0) + 1);
    if (sirada) siradaSayisi++;
    else { turDurumu(true); turBasi = Date.now(); }
    yapisik = true; alta();
    try {
      const r = await acikIstek("oturum.gonder", { oturum, metin });
      if (r?.durum === "islendi") { // servis mesajı kendisi işledi (ör. komut): tur başlamadı, sırada değil
        yerel.set(metin, Math.max(0, (yerel.get(metin) || 1) - 1));
        if (sirada) siradaSayisi = Math.max(0, siradaSayisi - 1); else { turDurumu(false); turBasi = null; }
      } else if (r?.durum === "sirada" && !sirada) { siradaSayisi++; el.append(siradaRozeti()); }
      else if (r?.durum !== "sirada" && sirada) { el.querySelector(".sirada-rozet")?.remove(); siradaSayisi = Math.max(0, siradaSayisi - 1); }
    } catch (e) {
      el.remove();
      yerel.set(metin, Math.max(0, (yerel.get(metin) || 1) - 1));
      if (sirada) siradaSayisi = Math.max(0, siradaSayisi - 1); else turDurumu(false);
      metinKutusu.value = metin; oto();
      hataTost(e, "Mesaj gönderilemedi");
    }
  }
  metinKutusu.addEventListener("input", oto);
  metinKutusu.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); gonder(); }
  });

  // ---- olay işleme
  const kilitleOnaylar = () => { for (const k of onaylar) if (!k.classList.contains("cevaplandi")) k.kilitle("cevaplandi"); };
  const guncel = () => kok.dispatchEvent(new CustomEvent("sohbet-guncel", { bubbles: true, detail: { oturum } }));

  function isle(o, canli) {
    if (!o || typeof o !== "object") return;
    if (o.tur !== "onay_iste" && o.tur !== "metin_parca" && !canli) kilitleOnaylar();
    switch (o.tur) {
      case "kullanici": {
        if (canli && (yerel.get(o.metin) || 0) > 0) { yerel.set(o.metin, yerel.get(o.metin) - 1); break; }
        akan = null;
        const turIci = o.yonlendirme && (canli ? turde : o.yontem === "yerel"); // çalışan tura eklenen yönlendirme
        if (!turIci) turBasi = o.zaman != null ? zamanMs(o.zaman) : Date.now();
        if (canli && !turde) turDurumu(true); // yerel olmayan canlı mesaj (ör. yedek modelde yeniden gönderim): tur başladı
        const el = ekle(kullaniciMesaji(o.metin || ""));
        if (o.yonlendirme) {
          el.classList.add("yonlendirme");
          el.dataset.yontem = o.yontem || "";
          el.prepend(h("span.rozet.yonlendirme-rozet", { title: o.yontem === "kes_gonder" ? "Tur durduruldu ve bu yönlendirmeyle sürdürüldü" : "Çalışan tura eklendi" }, "Yönlendirme"));
        }
        break;
      }
      case "metin_parca":
        if (!akan) akan = ekle(modelMetni(""));
        akan.guncelle(akan.ham + (o.metin || ""));
        alta();
        break;
      case "metin": {
        if (akan) { akan.guncelle(o.metin || ""); if (o.asama === "ara") akan.classList.add("ara"); akan = null; }
        else ekle(modelMetni(o.metin || "", { asama: o.asama }));
        alta();
        break;
      }
      case "arac": {
        akan = null;
        const var_ = aracHaritasi.get(o.kimlik);
        if (var_) var_.guncelle(o);
        else aracHaritasi.set(o.kimlik, ekle(aracSatiri(o, { dosyaAc: degisiklikAc })));
        break;
      }
      case "onay_iste": {
        akan = null;
        const kart = onayKarti(o, { cevapla: async (karar) => {
          try { await istek("onay.ver", { oturum, onay: o.kimlik, karar }); }
          catch (e) { hataTost(e, "Onay gönderilemedi"); throw e; }
        } });
        onaylar.push(kart);
        ekle(kart);
        break;
      }
      case "hata":
        akan = null;
        ekle(hataSatiri(o, { modellereGit }));
        break;
      case "tur_bitti": {
        akan = null;
        kilitleOnaylar();
        if (o.durum === "hata" && o.mesaj) ekle(hataSatiri({ mesaj: o.mesaj, hata_turu: o.hata_turu }, { modellereGit }));
        const zaman = o.zaman != null ? zamanMs(o.zaman) : Date.now();
        ekle(turAyraci({ durum: o.durum, kullanim: o.kullanim, sureMs: turBasi && zaman ? zaman - turBasi : null }));
        if (canli && siradaSayisi > 0) {
          siradaSayisi--;
          akis.querySelector(".sirada-rozet")?.remove();
          turBasi = Date.now();
        } else turDurumu(false);
        if (canli) guncel();
        break;
      }
      default: { // kayıtlı kart türleri (Faz 2); kota, model_oturumu gibi kayıtsız türleri kabuk işler
        if (!kartKayitliMi(o.tur)) break;
        const anahtar = o.kimlik != null ? `${o.tur}:${o.kimlik}` : null;
        const var_ = anahtar && kartHaritasi.get(anahtar);
        if (var_) { var_.guncelle?.(o); break; }
        akan = null;
        const el = kartOlustur(o, baglamAl(canli));
        if (!el) break;
        ekle(el);
        if (anahtar) kartHaritasi.set(anahtar, el);
        break;
      }
    }
  }

  // ---- başlangıç: meta + geçmiş, sonra canlı dinleme
  let birakCanli = () => {};
  (async () => {
    try {
      const liste = await istek("oturum.liste", { is: durum.aktifIs }).catch(() => []);
      meta = liste.find((o) => o.kimlik === oturum) || { kimlik: oturum, model: "claude", mod: "tam", durum: "bos" };
      const is = aktifIsAl();
      const modeller = [...new Set([...(is?.izinli_modeller || STUDYO_MODELLERI), meta.model])];
      bosalt(modelSecici, modeller.map((m) => h("option", { value: m, selected: m === meta.model }, ISCILER[m]?.ad || m)));
      altModelGoster();
      modGoster(meta.mod);
      const gecmis = await istek("oturum.olaylar", { oturum });
      if (birakildi) return;
      for (const o of gecmis || []) isle(o, false);
      const yarida = meta.durum === "yarida";
      turDurumu(meta.durum === "calisiyor");
      if (yarida) {
        const devam = h("button.dugme.birincil.kucuk", { type: "button", on: { click: async () => {
          devam.disabled = true;
          try {
            meta = { ...meta, ...(await istek("oturum.ac", { is: durum.aktifIs, model: meta.model, mod: meta.mod, oturum })) };
            acik = true; oturumKullanildi(oturum, durum.aktifIs);
            serit.remove(); etkinlestir(true);
          } catch (e) { hataTost(e, "Oturum sürdürülemedi"); devam.disabled = false; }
        } } }, "Devam et");
        const serit = h("div.uyari-serit.yarida", { role: "status", dataset: { uyari: "yarida" } },
          h("span", "Bu sohbet yarıda kaldı. Aynı model oturumundan sürdürebilirsiniz."), devam);
        uyariYeri.append(serit);
      }
      const b1 = dinle("oturum.olay", (v) => { if (v.oturum === oturum) isle(v.olay, true); });
      // Servis çöktü: süreçler gitti. Tur biter sayılır; sonraki gönderim oturumu yeniden açar.
      const b2 = dinle("servis.coktu", () => {
        acik = false;
        kilitleOnaylar();
        siradaSayisi = 0;
        akis.querySelectorAll(".sirada-rozet").forEach((e) => e.remove());
        if (turde) ekle(hataSatiri({ mesaj: "Servis yeniden başlatıldı; tur yarıda kaldı.", hata_turu: "diger" }, {}));
        turDurumu(false);
      });
      birakCanli = () => { b1(); b2(); };
      yapisik = true; alta();
      etkinlestir(!yarida);
    } catch (e) { hataTost(e, "Sohbet açılamadı"); }
  })();

  kok.baglam = () => baglamAl(true);
  kok.birak = () => { birakildi = true; birakCanli(); girisBirak(); for (const b of [...kancaBirakanlar]) b(); };
  return kok;
}

// ---- Sohbet ekranı (orta alan): iş başlığı + sohbet gövdesi. Oturum listesi sağ paneldeki Konular sekmesindedir.
let temizle = null;

export const sohbetEkrani = {
  ad: "sohbet", baslik: "Sohbetler", ikon: "mesaj",
  async ciz(kok) {
    temizle?.();
    if (!durum.aktifIs) {
      bosalt(kok, h("div.bos-durum.orta", h("h3", "Bir iş seçin"),
        h("p", "Sol menüden bir iş seçin ya da yeni bir iş oluşturun; sohbetler o işe bağlıdır."),
        h("a.dugme.birincil", { href: "#yeni-is" }, ikon("yeni"), "Yeni iş")));
      return;
    }
    const is = aktifIsAl();
    const isAd = h("span.sohbet-is-ad", is?.ad || "");
    const oturumAd = h("span.sohbet-oturum-ad");
    const baslik = h("h2.sohbet-baslik", isAd, oturumAd);
    const palet = h("button.dugme.sade.kucuk.ust-ikon", { type: "button", title: "Ajan çalıştır", "aria-label": "Ajan çalıştır",
      on: { click: () => window.isciPalet?.() } }, ikon("oynat"));
    const cok = h("button#sohbet-cok.dugme.sade.kucuk.ust-ikon", { type: "button", title: "Daha fazla", "aria-label": "İş menüsü", "aria-haspopup": "menu",
      on: { click: () => menuAc(cok, [
        ...(is ? isMenusu(is).slice(0, 3) : []), // Sabitle, Klasörü aç, Bağlamı göster (Kaldır yan menüde)
        "ayrac",
        { ad: durum.sagPanelAcik ? "Sağ paneli gizle" : "Sağ paneli göster", ikon: simge("sagPanel"), tikla: () => durumDegistir({ sagPanelAcik: !durum.sagPanelAcik }) },
      ], { etiket: "İş menüsü" }) } }, simge("cok", { kalinlik: "2.6" }));
    const ustEk = h("div.sohbet-ust-ek"); // Faz 2: sohbetUstuKaydet düğmeleri
    const ust = h("header.sohbet-ust", turGlyph(is?.tur), baslik, h("div.bosluk"), ustEk, palet, cok);
    const govde = h("div.sohbet-govde");
    bosalt(kok, h("div.sohbet-ekran", ust, govde));
    let aktifSohbet = null;

    const baslikGuncelle = () => {
      const o = durum.aktifOturum ? oturumAl(durum.aktifOturum) : null;
      oturumAd.textContent = o ? baslikMetni(o) : "";
      oturumAd.hidden = !o;
    };

    let gosterilen = undefined;
    const govdeCiz = () => {
      if (gosterilen === durum.aktifOturum) return;
      gosterilen = durum.aktifOturum;
      aktifSohbet?.birak?.();
      aktifSohbet = null;
      if (!durum.aktifOturum) {
        bosalt(govde, h("div.bos-durum.orta", h("h3", "Sohbet seçilmedi"),
          h("p", "Yeni bir sohbet başlatın ya da sağ panelde Konular'dan birini açın."),
          h("button.dugme.birincil", { type: "button", on: { click: () => yeniSohbet() } }, ikon("yeni"), "Yeni sohbet")));
      } else {
        aktifSohbet = sohbetAc(durum.aktifOturum);
        bosalt(govde, aktifSohbet);
      }
      baslikGuncelle();
      bosalt(ustEk, aktifSohbet ? sohbetUstuOgeleri(aktifSohbet.baglam()) : []);
    };
    const ab = kabukAbone(govdeCiz);
    const ab2 = oturumAbone(baslikGuncelle);
    temizle = () => { ab(); ab2(); aktifSohbet?.birak?.(); temizle = null; };
    govdeCiz();
  },
  birak() { temizle?.(); },
};
