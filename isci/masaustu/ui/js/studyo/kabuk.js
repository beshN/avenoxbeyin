// Stüdyo kabuğu: üst bar, sol menü, orta alan, sağ panel. Durum: { aktifIs, aktifOturum, sagPanelAcik }.
import { h, bosalt, ikon, tost, hataTost, kisayolMetni } from "../temel.js";
import { istek, dinle } from "../servis.js";
import { kotaGostergesi } from "./kota.js";

const GENISLIK_ANAHTAR = "isci.sagGenislik";
const ACIK_ANAHTAR = "isci.sagAcik";
const IS_ANAHTAR = "isci.aktifIs";
const ENAZ = 280, ENCOK = 900, VARSAYILAN = 420;

const saklanan = (a) => { try { return localStorage.getItem(a); } catch { return null; } };
const sakla = (a, d) => { try { localStorage.setItem(a, String(d)); } catch { /* özel kip */ } };

export const durum = {
  aktifIs: saklanan(IS_ANAHTAR) || null,
  aktifOturum: null,
  sagPanelAcik: saklanan(ACIK_ANAHTAR) !== "0",
  isler: [],
};
const aboneler = new Set();
export function durumDegistir(kismi) {
  Object.assign(durum, kismi);
  if ("aktifIs" in kismi) sakla(IS_ANAHTAR, durum.aktifIs || "");
  if ("sagPanelAcik" in kismi) sakla(ACIK_ANAHTAR, durum.sagPanelAcik ? 1 : 0);
  for (const fn of [...aboneler]) fn(durum);
}
export const kabukAbone = (fn) => { aboneler.add(fn); return () => aboneler.delete(fn); };
export const aktifIsAl = () => durum.isler.find((i) => i.kimlik === durum.aktifIs) || null;

export async function islerYenile() {
  try { durum.isler = (await istek("is.liste")) || []; }
  catch (e) { durum.isler = []; hataTost(e, "İşler okunamadı"); }
  if (durum.aktifIs && !aktifIsAl()) durum.aktifIs = null;
  if (!durum.aktifIs && durum.isler.length) durum.aktifIs = durum.isler[0].kimlik;
  durumDegistir({});
}

// ---- yerleşim
export const yuvalar = { ustBar: null, sol: null, orta: null, sag: null };

export function kabukKur(kok, { ekranlar = [] } = {}) {
  const isSecici = h("select#is-secici", { "aria-label": "Aktif iş", on: { change: (e) => isSec(e.target.value) } });
  const sagDugme = h("button#sag-dugme.dugme.sade.kucuk", { title: "Sağ paneli aç/kapat", "aria-label": "Sağ paneli aç/kapat",
    on: { click: () => durumDegistir({ sagPanelAcik: !durum.sagPanelAcik }) } }, ikon("goz"));
  const ustBar = h("header#ust-bar",
    h("div.marka",
      h("span.marka-isaret", { "aria-hidden": "true" }, h("i.s-claude"), h("i.s-codex"), h("i.s-agy")),
      h("span.marka-ad", "İşçi"), h("span#marka-surum.marka-surum")),
    isSecici, h("div.bosluk"), kotaGostergesi(),
    h("button#ayarlar-dugme.dugme.sade.kucuk", { title: "Ayarlar", "aria-label": "Ayarlar", on: { click: () => window.isciGit?.("ayarlar") } }, ikon("ayar")),
    sagDugme);

  const sol = h("nav#sol", { "aria-label": "Ana gezinme" });
  const orta = h("div#orta",
    h("header#ust.ust", h("h1#ust-baslik.ust-baslik", "İşçi"), h("div#ust-ara.ust-ara")),
    h("main#icerik.icerik", { tabindex: "-1" }));
  const ayirac = h("div#sag-ayirac", { role: "separator", "aria-orientation": "vertical", "aria-label": "Sağ panel genişliği", tabindex: "0" });
  const sag = h("aside#sag", { "aria-label": "Önizleme paneli" });
  kok.replaceChildren(ustBar, h("div.govde", sol, orta, ayirac, sag));
  Object.assign(yuvalar, { ustBar, sol, orta, sag });

  // sağ panel: genişlik + daralt
  let genislik = Math.min(ENCOK, Math.max(ENAZ, Number(saklanan(GENISLIK_ANAHTAR)) || VARSAYILAN));
  const sagUygula = () => {
    kok.style.setProperty("--sag-genislik", genislik + "px");
    kok.classList.toggle("sag-kapali", !durum.sagPanelAcik);
    sagDugme.setAttribute("aria-pressed", String(durum.sagPanelAcik));
  };
  ayirac.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    ayirac.setPointerCapture(e.pointerId);
    const tasi = (ev) => {
      genislik = Math.min(ENCOK, Math.max(ENAZ, window.innerWidth - ev.clientX));
      sagUygula();
    };
    const birak = () => { ayirac.removeEventListener("pointermove", tasi); ayirac.removeEventListener("pointerup", birak); sakla(GENISLIK_ANAHTAR, genislik); };
    ayirac.addEventListener("pointermove", tasi);
    ayirac.addEventListener("pointerup", birak);
  });
  ayirac.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    genislik = Math.min(ENCOK, Math.max(ENAZ, genislik + (e.key === "ArrowLeft" ? 24 : -24)));
    sakla(GENISLIK_ANAHTAR, genislik);
    sagUygula();
  });

  const ciz = () => {
    bosalt(isSecici, durum.isler.length
      ? durum.isler.map((i) => h("option", { value: i.kimlik, selected: i.kimlik === durum.aktifIs }, i.ad))
      : h("option", { value: "" }, "İş yok"));
    isSecici.disabled = !durum.isler.length;
    solCiz(sol, ekranlar);
    sagUygula();
  };
  kabukAbone(ciz);
  ciz();
  dinle("servis.hazir", () => islerYenile());
  islerYenile();
  return { sol, orta, sag };
}

function isSec(kimlik) {
  durumDegistir({ aktifIs: kimlik || null, aktifOturum: null });
  if (/^#(sohbet|dosyalar)?$/.test(location.hash)) window.isciGit?.(location.hash.slice(1) || "sohbet");
}

function solCiz(sol, ekranlar) {
  const menu = (ad) => {
    const e = ekranlar.find((x) => x.ad === ad);
    const i = ekranlar.indexOf(e);
    return e ? h("li", h("a", { href: "#" + e.ad, dataset: { ekran: e.ad } }, ikon(e.ikon), h("span.etiket", e.menu || e.baslik),
      h("span.sayac", { hidden: true }), h("span.kisa", kisayolMetni(i + 1)))) : null;
  };
  bosalt(sol,
    h("div.sol-bolum",
      h("div.sol-baslik", h("span", "İŞLER"),
        h("button.dugme.sade.kucuk.sol-yeni", { title: "Yeni iş", "aria-label": "Yeni iş", on: { click: () => window.isciGit?.("yeni-is") } }, ikon("yeni"))),
      h("ul#sol-isler.sol-isler", durum.isler.map((i) =>
        h("li", h("a.sol-is", { href: "#sohbet", "aria-current": i.kimlik === durum.aktifIs ? "true" : null, title: i.klasor,
          on: { click: (e) => { e.preventDefault(); durumDegistir({ aktifIs: i.kimlik, aktifOturum: null }); window.isciGit?.("sohbet"); } } },
        ikon(i.tur === "uretim" ? "klasor" : "terminal"), h("span.etiket", i.ad))))),
      !durum.isler.length ? h("div.sol-bos", "Henüz iş yok.") : null,
      h("a.sol-yeni-is", { href: "#yeni-is" }, ikon("yeni"), "Yeni iş")),
    h("div.sol-bolum",
      h("div.sol-baslik", h("span", "BU İŞTE")),
      h("ul.gezinme", menu("sohbet"), menu("dosyalar"))),
    h("div.sol-bolum",
      h("div.sol-baslik", h("span", "GENEL")),
      h("ul#gezinme.gezinme", menu("isler"), menu("ajanlar"), menu("entegrasyon"), menu("ayarlar"))),
    h("div#kenar-alt.kenar-alt"));
}

// ---- Task 13/14 gelene dek yer tutucu ekranlar: gerçek servis verisiyle çalışır.
function isYok(kok) {
  bosalt(kok, h("div.bos-durum.orta", h("h3", "Bir iş seçin"),
    h("p", "Sol menüden bir iş seçin ya da yeni bir iş oluşturun; sohbetler ve dosyalar o işe bağlıdır."),
    h("a.dugme.birincil", { href: "#yeni-is" }, ikon("yeni"), "Yeni iş")));
}

// İş değişince (ya da iş listesi yüklenince) ekranı yeniden çizer.
function reaktif(ekran) {
  const ciz = ekran.ciz;
  let ab = null;
  ekran.ciz = (kok, ...r) => {
    ab?.();
    const anahtar = () => durum.aktifIs + "|" + durum.isler.length;
    let onceki = anahtar();
    ab = kabukAbone(() => { if (anahtar() !== onceki) { onceki = anahtar(); ciz(kok, ...r); } });
    return ciz(kok, ...r);
  };
  ekran.birak = () => { ab?.(); ab = null; };
  return ekran;
}

const sohbetler = {
  ad: "sohbet", baslik: "Sohbetler", ikon: "mesaj",
  async ciz(kok) {
    if (!durum.aktifIs) return isYok(kok);
    const liste = h("ul.oturum-liste");
    const yeni = h("button.dugme.birincil", { on: { click: async () => {
      const is = aktifIsAl();
      try {
        const o = await istek("oturum.ac", { is: durum.aktifIs, model: is?.varsayilan_model || "claude" });
        durumDegistir({ aktifOturum: o.kimlik });
        yenile();
      } catch (e) { hataTost(e, "Sohbet açılamadı"); }
    } } }, ikon("yeni"), "Yeni sohbet");
    const yenile = async () => {
      const l = await istek("oturum.liste", { is: durum.aktifIs }).catch(() => []);
      bosalt(liste, l.length ? l.map((o) => h("li", h("button.oturum-satir", { on: { click: () => durumDegistir({ aktifOturum: o.kimlik }) } },
        h(`i.kota-nokta.${o.model}`), h("span.etiket", o.baslik || "Yeni sohbet"), o.durum === "yarida" ? h("span.rozet.uyari", "yarıda") : null)))
        : h("li.sol-bos", "Bu işte henüz sohbet yok."));
    };
    bosalt(kok, h("div.sayfa", h("div.form-alt", yeni), liste));
    yenile();
  },
};

const dosyalar = {
  ad: "dosyalar", baslik: "Dosyalar", ikon: "klasor",
  async ciz(kok) {
    if (!durum.aktifIs) return isYok(kok);
    const l = await istek("dosya.liste", { is: durum.aktifIs }).catch((e) => { hataTost(e); return []; });
    bosalt(kok, h("div.sayfa", h("ul.oturum-liste", l.map((d) =>
      h("li", h("span.oturum-satir", ikon(d.klasor ? "klasor" : "kopya"), h("span.etiket", d.ad)))))));
  },
};

const yeniIs = {
  ad: "yeni-is", baslik: "Yeni iş", ikon: "yeni",
  ciz(kok) {
    const ad = h("input", { type: "text", placeholder: "İşin adı", "aria-label": "İşin adı", maxlength: "80" });
    const tur = h("select", { "aria-label": "İş türü" }, h("option", { value: "kod" }, "Kod"), h("option", { value: "uretim" }, "Üretim"));
    const klasor = h("input", { type: "text", placeholder: "Klasör (boşsa otomatik)", "aria-label": "Klasör" });
    const kaydet = h("button.dugme.birincil", { on: { click: async () => {
      if (!ad.value.trim()) { ad.focus(); return; }
      kaydet.disabled = true;
      try {
        const is = await istek("is.olustur", { ad: ad.value.trim(), tur: tur.value, klasor: klasor.value.trim() || undefined,
          varsayilan_model: "claude", izinli_modeller: ["claude", "codex", "agy"], beyin: false });
        await islerYenile();
        durumDegistir({ aktifIs: is.kimlik, aktifOturum: null });
        tost("İş oluşturuldu", is.ad);
        window.isciGit?.("sohbet");
      } catch (e) { hataTost(e, "İş oluşturulamadı"); } finally { kaydet.disabled = false; }
    } } }, "Oluştur");
    bosalt(kok, h("div.sayfa", { style: "max-width:520px" }, h("div.form-yigin", ad, tur, klasor, h("div.form-alt", kaydet))));
  },
};

export const studyoEkranlari = [reaktif(sohbetler), reaktif(dosyalar), yeniIs];
