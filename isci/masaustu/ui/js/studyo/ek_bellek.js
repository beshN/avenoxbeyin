// Faz 2 eki: Bellek. (1) sohbet kartı "Belleğe ekleyeyim mi?" (bellek_oneri olayı), (2) Bellek ekranı.
// Dışarıdan gelen hiçbir metin innerHTML'e girmez; hepsi metin düğümü.
import { h, bosalt, ikon, mdCiz, hataTost, tost, goreli, tabanAd } from "../temel.js";
import { istek } from "../servis.js";
import { durum, kabukAbone } from "./kabuk.js";
import { simge } from "./simgeler.js";
import { ekranKaydet, kartKaydet, kayitliEkranlar } from "./kayit.js";

const TUR_AD = { karar: "Karar", kural: "Kural", bilgi: "Bilgi" };
const METIN_UST = 600;
const hataMetni = (e) => (e?.kod === "cakisma" ? "Not değişmiş; geri alınamadı." : e?.message || "İşlem tamamlanamadı.");

// ---------------------------------------------------------------- sohbet kartı
function oneriKarti(olay, baglam) {
  const kok = h("div.ak-oge.ak-bellek", { role: "group", "aria-label": "Bellek önerisi", dataset: { oge: "bellek", kimlik: olay.kimlik } });
  let son = { ...olay };
  let duzenleme = false, mesgul = false, hata = "";

  const turRozeti = () => h(`span.rozet.bellek-tur.tur-${son.oneri_tur}`, TUR_AD[son.oneri_tur] || son.oneri_tur);
  const baslik = (ikonAd, metin, ek) => h("div.bellek-ust",
    h("span.bellek-ikon", ikon(ikonAd)), h("strong.bellek-baslik", metin), turRozeti(), h("span.bosluk"), ek);
  const alinti = () => h("blockquote.bellek-metin", son.metin);
  const hataSatiri = () => (hata ? h("div.bellek-hata", { role: "alert" }, hata) : null);

  async function calistir(fn) {
    if (mesgul) return;
    mesgul = true; hata = ""; ciz();
    try { await fn(); }
    catch (e) { hata = hataMetni(e); if (e?.kod !== "cakisma") hataTost(e, "Bellek işlemi başarısız"); }
    finally { mesgul = false; ciz(); }
  }
  const kabulEt = (metin) => calistir(async () => {
    const r = await istek("bellek.oneri.kabul", { oturum: baglam.oturum, oneri: son.kimlik, ...(metin != null ? { metin } : {}) });
    duzenleme = false;
    guncelleHamle({ durum: r.durum, geri_al: r.geri_al ?? null, kaynak: r.kaynak ?? son.kaynak, ...(r.durum === "engellendi" ? { metin: "" } : metin != null ? { metin } : {}) });
  });
  const reddet = () => calistir(async () => {
    const r = await istek("bellek.oneri.red", { oturum: baglam.oturum, oneri: son.kimlik });
    guncelleHamle({ durum: r.durum });
  });
  const geriAl = () => calistir(async () => {
    const isKimlik = baglam.meta?.()?.is || baglam.is?.kimlik;
    const r = await istek("bellek.geri_al", { is: isKimlik, gecmis: son.geri_al });
    guncelleHamle({ durum: r.durum, geri_al: null });
  });
  const guncelleHamle = (kismi) => { son = { ...son, ...kismi }; ciz(); };

  function bekleyenGorunum() {
    if (duzenleme) {
      const alan = h("textarea.metin-alani.bellek-duzen", { rows: "3", maxlength: String(METIN_UST), "aria-label": "Öneri metni" });
      alan.value = son.metin;
      const sayac = h("span.bellek-sayac", `${son.metin.length}/${METIN_UST}`);
      alan.addEventListener("input", () => { sayac.textContent = `${alan.value.length}/${METIN_UST}`; kaydet.disabled = !alan.value.trim() || mesgul; });
      const kaydet = h("button.dugme.birincil.kucuk", { type: "button", dataset: { eylem: "kaydet" }, disabled: mesgul,
        on: { click: () => { if (alan.value.trim()) kabulEt(alan.value.trim()); } } }, "Kaydet ve ekle");
      const vazgec = h("button.dugme.sade.kucuk", { type: "button", dataset: { eylem: "vazgec" }, disabled: mesgul,
        on: { click: () => { duzenleme = false; hata = ""; ciz(); } } }, "Vazgeç");
      queueMicrotask(() => alan.focus({ preventScroll: true }));
      return [alan, h("div.bellek-alt", kaydet, vazgec, h("span.bosluk"), sayac), hataSatiri()];
    }
    return [
      alinti(),
      son.neden ? h("div.bellek-neden", h("span", "Neden: "), son.neden) : null,
      son.oneri_tur === "kural" ? h("div.bellek-not", "Kural, Kurallar notuna eklenir; her zaman sizin onayınızı bekler.") : null,
      hataSatiri(),
      h("div.bellek-alt",
        h("button.dugme.birincil.kucuk", { type: "button", dataset: { eylem: "ekle" }, disabled: mesgul, on: { click: () => kabulEt() } }, "Ekle"),
        h("button.dugme.kucuk", { type: "button", dataset: { eylem: "duzenle" }, disabled: mesgul, on: { click: () => { duzenleme = true; hata = ""; ciz(); } } }, "Düzenle"),
        h("button.dugme.sade.kucuk", { type: "button", dataset: { eylem: "hayir" }, disabled: mesgul, on: { click: reddet } }, "Hayır")),
    ];
  }

  function yazilmisGorunum() {
    const baslikMetni = son.durum === "yazildi" ? "Bellek güncellendi" : "Belleğe eklendi";
    const geri = son.geri_al
      ? h("button.dugme.kucuk", { type: "button", dataset: { eylem: "geri-al" }, disabled: mesgul, on: { click: geriAl } }, "Geri al") : null;
    return [
      baslik("uygula", baslikMetni, geri),
      alinti(),
      hataSatiri(),
      son.kaynak ? h("div.bellek-kaynak", h("span.mono", tabanAd(son.kaynak)), " notuna yazıldı · ",
        h("button.bellek-baglanti", { type: "button", on: { click: () => window.isciGit?.("bellek") } }, "Belleği aç")) : null,
    ];
  }

  function ciz() {
    kok.dataset.durum = son.durum;
    kok.dataset.tur = son.oneri_tur;
    kok.classList.toggle("mesgul", mesgul);
    switch (son.durum) {
      case "bekliyor": bosalt(kok, baslik("bellek", "Belleğe ekleyeyim mi?"), bekleyenGorunum()); break;
      case "eklendi": case "yazildi": bosalt(kok, yazilmisGorunum()); break;
      case "reddedildi":
        bosalt(kok, h("div.bellek-ince", h("span.bellek-ikon", ikon("bellek")), h("span", "Belleğe eklenmedi"), h("span.bellek-ince-metin", son.metin)));
        break;
      case "engellendi":
        // Öneri metni bilerek gösterilmez: gizli bilgi içeriyor.
        bosalt(kok, h("div.bellek-ince.uyari", h("span.bellek-ikon", ikon("bilgi")), h("span", "Gizli bilgi içerdiği için yazılmadı.")));
        break;
      case "geri_alindi":
        bosalt(kok, h("div.bellek-ince", h("span.bellek-ikon", ikon("yenile")), h("span", "Bellek değişikliği geri alındı"),
          h("span.bellek-ince-metin.cizili", son.metin)));
        break;
      case "geri_alinamaz":
        bosalt(kok, baslik("bilgi", "Geri alınamadı"), alinti(),
          h("div.bellek-not", "Not başka yerde değişmiş ya da yazılamıyor. Bellek ekranından elle düzenleyebilirsiniz."));
        break;
      default: bosalt(kok, h("div.bellek-ince", son.durum));
    }
  }

  kok.guncelle = (o) => {
    son = { ...son, ...o };
    if (son.durum !== "bekliyor") duzenleme = false;
    hata = "";
    ciz();
  };
  ciz();
  return kok;
}

kartKaydet("bellek_oneri", oneriKarti);

// ---------------------------------------------------------------- Bellek ekranı
let birakFn = [];

function bellekEkrani(kok) {
  let nesil = 0;
  let veri = null;                 // bellek.liste yanıtı
  let secili = null;               // {kaynak, depo}
  let not_ = null;                 // bellek.oku yanıtı
  let duzenleme = false;
  let sorgu = "";
  let sonuclar = null;             // bellek.ara yanıtı | null
  let gecmis = [];
  let yukleniyor = true;
  let notHata = "", notCakisma = false;
  let zamanlayici = null;

  const isKimlik = () => durum.aktifIs;
  const duz = (x) => ({ is: isKimlik(), ...x });

  async function yukle(tam = true) {
    const bu = ++nesil;
    if (!isKimlik()) { yukleniyor = false; veri = null; ciz(); return; }
    if (tam) { yukleniyor = true; ciz(); }
    try {
      const [l, g] = await Promise.all([istek("bellek.liste", duz({})), istek("bellek.gecmis", duz({})).catch(() => [])]);
      if (bu !== nesil) return;
      veri = l; gecmis = g || [];
      const tum = tumNotlar();
      if (!secili || !tum.some((n) => n.kaynak === secili.kaynak && n.depo === secili.depo)) {
        secili = tum[0] ? { kaynak: tum[0].kaynak, depo: tum[0].depo } : null;
        not_ = null; duzenleme = false;
      }
      yukleniyor = false;
      if (secili && (!not_ || not_.kaynak !== secili.kaynak)) await notuAc(secili, bu);
      else ciz();
    } catch (e) {
      if (bu !== nesil) return;
      yukleniyor = false; veri = { kaynak: "yerel", notlar: [], hata: e?.message || "Bellek yüklenemedi" };
      ciz();
    }
  }
  const tumNotlar = () => [...(veri?.notlar || []), ...(veri?.yerel || [])];

  async function notuAc(n, bu = nesil) {
    secili = { kaynak: n.kaynak, depo: n.depo }; duzenleme = false; notHata = ""; notCakisma = false;
    try {
      const r = await istek("bellek.oku", duz({ kaynak: n.kaynak, depo: n.depo }));
      if (bu !== nesil || secili?.kaynak !== n.kaynak) return;
      not_ = r;
    } catch (e) { not_ = null; notHata = e?.message || "Not okunamadı"; }
    ciz();
  }

  async function ara(q) {
    sorgu = q;
    if (!q.trim()) { sonuclar = null; ciz(); return; }
    try {
      const depo = veri?.kaynak === "beyin" && veri?.hata ? "yerel" : undefined;
      const r = await istek("bellek.ara", duz({ sorgu: q.trim(), ...(depo ? { depo } : {}) }));
      if (sorgu !== q) return;
      sonuclar = r || [];
    } catch (e) { sonuclar = []; }
    ciz();
  }

  async function kaydet(icerik, dugme) {
    dugme.disabled = true; notHata = ""; notCakisma = false;
    try {
      const r = await istek("bellek.duzenle", duz({ kaynak: not_.kaynak, depo: not_.depo, sha256: not_.sha256, icerik }));
      not_ = { ...not_, icerik, sha256: r.sha256 }; duzenleme = false;
      tost("Not kaydedildi", tabanAd(not_.kaynak));
      await yukle(false);
    } catch (e) {
      notCakisma = e?.kod === "cakisma";
      notHata = notCakisma ? "Not başka yerde değişmiş. Yeniden yükleyip değişikliklerinizi uygulayın." : (e?.message || "Kaydedilemedi");
      ciz();
    }
  }

  async function geriAl(g, dugme) {
    dugme.disabled = true;
    try {
      const r = await istek("bellek.geri_al", duz({ gecmis: g.gecmis }));
      if (r.durum === "geri_alindi") tost("Geri alındı", g.madde);
      else hataTost(new Error(r.hata || "Geri alınamadı"), "Geri alınamadı");
    } catch (e) {
      if (e?.kod === "cakisma") tost("Geri alınamadı", "Not değişmiş; geri alınamadı.", "uyari");
      else hataTost(e, "Geri alınamadı");
    }
    await yukle(false);
  }

  // ---- parçalar
  const kasaBaglaGit = () => window.isciGit?.(kayitliEkranlar().some((e) => e.ad === "beyin") ? "beyin" : "ayarlar");

  function kasaUyarisi() {
    if (!veri?.hata) return null;
    return h("div.bellek-kasa-uyari", { role: "status" },
      h("span.bellek-ikon", ikon("bilgi")),
      h("div", h("strong", veri.kaynak === "beyin" ? "Beyin kasası bulunamadı" : "Bellek okunamadı"),
        h("p", veri.kaynak === "beyin"
          ? "Bu işin kalıcı belleği Beyin'de tutulur; kasa şu an erişilemiyor. Yeni öneriler geçici olarak bu işin yerel belleğine yazılır."
          : veri.hata)),
      veri.kaynak === "beyin" ? h("button.dugme.kucuk", { type: "button", dataset: { eylem: "kasa-bagla" }, on: { click: kasaBaglaGit } }, "Kasa bağla") : null);
  }

  function notSatiri(n) {
    const secildi = secili && secili.kaynak === n.kaynak && secili.depo === n.depo;
    return h("li", h("button.bellek-not-satir", { type: "button", "aria-current": secildi ? "true" : null, dataset: { kaynak: n.kaynak },
      on: { click: () => { if (!secildi) notuAc(n); } } },
    h("span.bellek-not-ikon", simge(tabanAd(n.kaynak) === "Kurallar.md" ? "kural" : "dosya")),
    h("span.bellek-not-ad", h("span.kirp", n.baslik), h("span.bellek-not-yol.kirp", n.depo === "yerel" ? ".isci/" + n.kaynak : n.kaynak)),
    h("span.bellek-not-boyut", boyutMetni(n.boyut))));
  }

  function sonucSatiri(s) {
    return h("li", h("button.bellek-sonuc", { type: "button", dataset: { kaynak: s.kaynak },
      on: { click: () => notuAc({ kaynak: s.kaynak, depo: s.depo || (veri?.kaynak === "beyin" && veri?.hata ? "yerel" : veri?.kaynak) }) } },
    h("span.bellek-sonuc-metin", s.metin), h("span.bellek-sonuc-yol", `${tabanAd(s.kaynak)}:${s.satir}`)));
  }

  function gecmisBolumu() {
    if (!gecmis.length) return null;
    return h("section.bellek-gecmis", h("div.bellek-bolum-baslik", "Son değişiklikler"),
      h("ul.bellek-gecmis-liste", gecmis.slice(0, 8).map((g) => {
        const geri = g.durum === "yazildi"
          ? h("button.dugme.sade.kucuk", { type: "button", dataset: { eylem: "gecmis-geri-al" }, on: { click: (e) => geriAl(g, e.currentTarget) } }, "Geri al")
          : h("span.bellek-gecmis-durum", g.durum === "geri_alindi" ? "geri alındı" : "geri alınamadı");
        return h("li.bellek-gecmis-satir", { dataset: { durum: g.durum } },
          h(`span.rozet.bellek-tur.tur-${g.tur}`, TUR_AD[g.tur] || g.tur),
          h("span.bellek-gecmis-metin", g.madde), h("span.bellek-gecmis-zaman", goreli(g.zaman * 1000)), geri);
      })));
  }

  function listeSutunu() {
    const ara_ = h("input.girdi", { type: "search", placeholder: "Bellekte ara", "aria-label": "Bellekte ara", value: sorgu, spellcheck: "false" });
    ara_.addEventListener("input", () => { clearTimeout(zamanlayici); zamanlayici = setTimeout(() => ara(ara_.value), 220); });
    const notlar = tumNotlar();
    let govde;
    if (sonuclar) {
      govde = sonuclar.length ? h("ul.bellek-liste", sonuclar.map(sonucSatiri))
        : h("div.bellek-bos-kucuk", "Eşleşen satır yok.");
    } else if (notlar.length) govde = h("ul.bellek-liste", notlar.map(notSatiri));
    else govde = h("div.bellek-bos-kucuk", "Henüz not yok.");
    return h("div.liste-sutun.bellek-liste-sutun",
      h("div.liste-arac", h("div.ara-kutu", ikon("ara"), ara_)),
      h("div.liste-govde", govde, sonuclar ? null : gecmisBolumu()));
  }

  function ayrintiSutunu() {
    if (!secili) return h("div.bellek-bos-kucuk.orta", "Bir not seçin.");
    if (!not_) return h("div.bellek-detay", notHata ? h("div.bellek-hata", { role: "alert" }, notHata) : h("div.bellek-bos-kucuk", "Yükleniyor…"));
    const yerel = not_.depo === "yerel";
    const cakisma = notCakisma;
    const hataGoster = notHata;
    const dugmeler = duzenleme ? null : h("div.bellek-detay-eylem",
      h("button.dugme.kucuk", { type: "button", dataset: { eylem: "notu-duzenle" }, on: { click: () => { duzenleme = true; notHata = ""; notCakisma = false; ciz(); } } }, "Düzenle"));
    const ust = h("div.bellek-detay-ust",
      h("div.bellek-detay-baslik", h("h2", tabanAd(not_.kaynak)),
        h("span.mono.soluk.kirp", yerel ? ".isci/" + not_.kaynak : not_.kaynak)),
      h("span.rozet.cerceve", yerel ? "Yerel" : "Beyin"), dugmeler);
    let govde;
    if (duzenleme) {
      const alan = h("textarea.metin-alani.mono.bellek-editor", { spellcheck: "false", "aria-label": "Not içeriği" });
      alan.value = not_.icerik;
      const k = h("button.dugme.birincil.kucuk", { type: "button", dataset: { eylem: "notu-kaydet" }, on: { click: () => kaydet(alan.value, k) } }, "Kaydet");
      govde = h("div.bellek-duzenleme", alan, hataGoster ? h("div.bellek-hata", { role: "alert" }, hataGoster,
        cakisma ? h("button.dugme.kucuk", { type: "button", dataset: { eylem: "yeniden-yukle" }, on: { click: () => { notuAc({ kaynak: not_.kaynak, depo: not_.depo }); } } }, "Yeniden yükle") : null) : null,
      h("div.bellek-alt", k, h("button.dugme.sade.kucuk", { type: "button", dataset: { eylem: "notu-vazgec" }, on: { click: () => { duzenleme = false; notHata = ""; ciz(); } } }, "Vazgeç")));
    } else {
      govde = h("div.bellek-okuma", not_.icerik.trim() ? mdCiz(not_.icerik) : h("div.bellek-bos-kucuk", "Not boş."), hataGoster ? h("div.bellek-hata", { role: "alert" }, hataGoster) : null);
    }
    return h("div.bellek-detay", ust, govde);
  }

  function bosDurum() {
    return h("div.bos-durum.orta.bellek-bos", h("span.bellek-bos-ikon", ikon("bellek")),
      h("h3", "Henüz bellek yok"),
      h("p", "Modeller işin gidişatında kalıcı olması gereken bir karar, kural ya da bilgi gördüğünde size öneri sunar. Onayladıklarınız burada birikir ve sonraki sohbetlere bağlam olur."),
      veri?.beyin_bagli ? null : h("p.soluk", "Beyin kasası bağlarsanız bellek Beyin'de tutulur; bağlamazsanız bu işin klasöründe (.isci/bellek) saklanır."));
  }

  function ciz() {
    if (!isKimlik()) {
      bosalt(kok, h("div.bos-durum.orta", h("h3", "Bir iş seçin"), h("p", "Bellek, seçili işe aittir. Sol menüden bir iş seçin.")));
      return;
    }
    if (yukleniyor) { bosalt(kok, h("div.bellek-bos-kucuk.orta", h("span.donen"), " Bellek yükleniyor…")); return; }
    const hicNot = !tumNotlar().length;
    bosalt(kok, h("div.bellek-ekran", kasaUyarisi(),
      hicNot ? bosDurum() : h("div.bolunmus.bellek-bolunmus", listeSutunu(), h("div.ayrinti-sutun", ayrintiSutunu()))));
    const girdi = kok.querySelector(".bellek-liste-sutun input");
    if (girdi && sorgu && document.activeElement === document.body) { girdi.focus(); girdi.setSelectionRange(sorgu.length, sorgu.length); }
  }

  let oncekiIs = isKimlik();
  birakFn.push(kabukAbone(() => {
    if (isKimlik() !== oncekiIs) { oncekiIs = isKimlik(); secili = null; not_ = null; sonuclar = null; sorgu = ""; duzenleme = false; yukle(); }
  }));
  birakFn.push(() => clearTimeout(zamanlayici));
  yukle();
}

const boyutMetni = (b) => (b == null ? "" : b < 1024 ? `${b} B` : `${(b / 1024).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} KB`);

ekranKaydet({
  ad: "bellek", baslik: "Bellek", menu: "Bellek", ikon: "bellek", bolum: "bu_iste", sira: 10,
  ciz(kok) { bellekEkrani(kok); },
  birak() { for (const f of birakFn.splice(0)) { try { f(); } catch { /* yok say */ } } },
});
