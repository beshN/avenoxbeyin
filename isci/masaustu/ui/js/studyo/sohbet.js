// Sohbet ekranı: akış (akan metin, araç satırları, onay kartları), giriş, model/mod seçici, Durdur.
// Geçmiş oturum.olaylar ile çizilir, sonra oturum.olay dinlenir.
import { h, bosalt, ikon, hataTost, ISCILER } from "../temel.js";
import { istek, dinle } from "../servis.js";
import { durum, durumDegistir, aktifIsAl, kabukAbone } from "./kabuk.js";
import { kullaniciMesaji, modelMetni, aracSatiri, onayKarti, hataSatiri, siradaRozeti, turAyraci } from "./kartlar.js";

const OTONOM_UYARI = "isci.otonomUyari";
const MODLAR = [["plan", "Plan"], ["onayli", "Onaylı"], ["otonom", "Otonom"]];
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

  // ---- giriş alanı
  const uyariYeri = h("div.sohbet-uyari-yeri");
  const metinKutusu = h("textarea.sohbet-girdi", { rows: "1", placeholder: "Bir şey yazın… (Enter gönderir, Shift+Enter satır ekler)", "aria-label": "Mesaj", disabled: true });
  const oto = () => { metinKutusu.style.height = "auto"; metinKutusu.style.height = Math.min(metinKutusu.scrollHeight, 200) + "px"; };
  // Oturum kapalıysa (servis/uygulama yeniden başladı, en eski olarak kapatıldı) kayıtlı model ve modla açar.
  async function hazirla() {
    if (!acik) {
      const m = await istek("oturum.ac", { is: meta?.is || durum.aktifIs, model: meta?.model || "claude", mod: meta?.mod, oturum });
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
    try { await acikIstek("oturum.model", { oturum, model: modelSecici.value }); if (meta) meta.model = modelSecici.value; }
    catch (e) { hataTost(e, "Model değiştirilemedi"); if (meta) modelSecici.value = meta.model; }
  } } });
  const modDugmeleri = MODLAR.map(([m, ad]) => h("button.mod-dugme", { type: "button", role: "radio", dataset: { mod: m }, disabled: true,
    on: { click: () => modDegistir(m) } }, ad));
  const modAnahtari = h("div.mod-anahtar", { role: "radiogroup", "aria-label": "Çalışma modu" }, modDugmeleri);
  const durdur = h("button.dugme.tehlike.durdur", { type: "button", hidden: true, title: "Turu durdur",
    on: { click: async () => { try { await istek("oturum.durdur", { oturum }); } catch (e) { hataTost(e, "Durdurulamadı"); } } } },
  ikon("dur"), "Durdur");
  const gonderDugme = h("button.dugme.birincil.gonder", { type: "button", disabled: true, on: { click: () => gonder() } }, "Gönder");
  const giris = h("div.sohbet-giris", uyariYeri, metinKutusu,
    h("div.giris-alt", modelSecici, modAnahtari, h("div.bosluk"), durdur, gonderDugme));
  kok.append(kaydir, giris);

  const modGoster = (m) => modDugmeleri.forEach((d) => { const a = d.dataset.mod === m; d.classList.toggle("secili", a); d.setAttribute("aria-checked", String(a)); });
  const turDurumu = (v) => {
    turde = v;
    durdur.hidden = !v;
    kok.classList.toggle("turde", v);
  };
  const etkinlestir = (acik) => {
    [metinKutusu, modelSecici, gonderDugme, ...modDugmeleri].forEach((e) => { e.disabled = !acik; });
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
      if (r?.durum === "sirada" && !sirada) { siradaSayisi++; el.append(siradaRozeti()); }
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
        turBasi = o.zaman != null ? zamanMs(o.zaman) : Date.now();
        ekle(kullaniciMesaji(o.metin || ""));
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
        ekle(hataSatiri(o, { modellereGit: () => window.isciGit?.("ayarlar") }));
        break;
      case "tur_bitti": {
        akan = null;
        kilitleOnaylar();
        if (o.durum === "hata" && o.mesaj) ekle(hataSatiri({ mesaj: o.mesaj, hata_turu: o.hata_turu }, { modellereGit: () => window.isciGit?.("ayarlar") }));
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
      default: break; // kota, model_oturumu: kabuk işler
    }
  }

  // ---- başlangıç: meta + geçmiş, sonra canlı dinleme
  let birakCanli = () => {};
  (async () => {
    try {
      const liste = await istek("oturum.liste", { is: durum.aktifIs }).catch(() => []);
      meta = liste.find((o) => o.kimlik === oturum) || { kimlik: oturum, model: "claude", mod: "onayli", durum: "bos" };
      const is = aktifIsAl();
      const modeller = [...new Set([...(is?.izinli_modeller || ["claude", "codex", "agy"]), meta.model])];
      bosalt(modelSecici, modeller.map((m) => h("option", { value: m, selected: m === meta.model }, ISCILER[m]?.ad || m)));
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

  kok.birak = () => { birakildi = true; birakCanli(); };
  return kok;
}

// ---- Sohbetler ekranı (sol menü): başlık çubuğu + sohbet gövdesi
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
    const baslik = h("h2.sohbet-baslik", "Yeni sohbet");
    const liste = h("ul.sohbet-liste", { hidden: true });
    const listeDugme = h("button.dugme.kucuk", { type: "button", "aria-haspopup": "true", "aria-expanded": "false",
      on: { click: () => { liste.hidden ? listeAc() : listeKapat(); } } }, ikon("mesaj"), "Sohbetler");
    const yeni = h("button.dugme.kucuk.birincil", { type: "button", on: { click: yeniSohbet } }, ikon("yeni"), "Yeni sohbet");
    const govde = h("div.sohbet-govde");
    const ust = h("div.sohbet-ust", baslik, h("div.bosluk"), h("div.sohbet-liste-sarmal", listeDugme, liste), yeni);
    bosalt(kok, h("div.sohbet-ekran", ust, govde));
    let aktifSohbet = null;

    const listeKapat = () => { liste.hidden = true; listeDugme.setAttribute("aria-expanded", "false"); };
    async function listeYenile() {
      const l = await istek("oturum.liste", { is: durum.aktifIs }).catch(() => []);
      const secili = l.find((o) => o.kimlik === durum.aktifOturum);
      baslik.textContent = secili?.baslik || "Yeni sohbet";
      bosalt(liste, l.length ? l.map((o) => h("li", h("button.oturum-satir", { type: "button", dataset: { oturum: o.kimlik },
        "aria-current": o.kimlik === durum.aktifOturum ? "true" : null,
        on: { click: () => { listeKapat(); durumDegistir({ aktifOturum: o.kimlik }); } } },
      h(`i.kota-nokta.${o.model}`), h("span.etiket", o.baslik || "Yeni sohbet"),
      o.durum === "yarida" ? h("span.rozet.uyari", "yarıda") : null)))
        : h("li.sol-bos", "Bu işte henüz sohbet yok."));
    }
    async function listeAc() { await listeYenile(); liste.hidden = false; listeDugme.setAttribute("aria-expanded", "true"); }
    async function yeniSohbet() {
      yeni.disabled = true;
      try {
        const is = aktifIsAl();
        const o = await istek("oturum.ac", { is: durum.aktifIs, model: is?.varsayilan_model || "claude", mod: "onayli" });
        oturumKullanildi(o.kimlik, durum.aktifIs);
        durumDegistir({ aktifOturum: o.kimlik });
      } catch (e) { hataTost(e, "Sohbet açılamadı"); } finally { yeni.disabled = false; }
    }

    let gosterilen = undefined;
    const govdeCiz = () => {
      if (gosterilen === durum.aktifOturum) return;
      gosterilen = durum.aktifOturum;
      aktifSohbet?.birak?.();
      aktifSohbet = null;
      if (!durum.aktifOturum) {
        bosalt(govde, h("div.bos-durum.orta", h("h3", "Sohbet seçilmedi"),
          h("p", "Yeni bir sohbet başlatın ya da Sohbetler listesinden birini açın."),
          h("button.dugme.birincil", { type: "button", on: { click: yeniSohbet } }, ikon("yeni"), "Yeni sohbet")));
      } else {
        aktifSohbet = sohbetAc(durum.aktifOturum);
        bosalt(govde, aktifSohbet);
      }
      listeYenile();
    };
    const ab = kabukAbone(govdeCiz);
    kok.addEventListener("sohbet-guncel", listeYenile);
    const disTik = (e) => { if (!liste.hidden && !e.target.closest?.(".sohbet-liste-sarmal")) listeKapat(); };
    document.addEventListener("click", disTik);
    temizle = () => { ab(); aktifSohbet?.birak?.(); document.removeEventListener("click", disTik); temizle = null; };
    govdeCiz();
  },
  birak() { temizle?.(); },
};
