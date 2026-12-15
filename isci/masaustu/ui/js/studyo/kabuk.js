// Stüdyo kabuğu: üst bar, sol menü, orta alan, sağ panel. Durum: { aktifIs, aktifOturum, sagPanelAcik, solAcik }.
import { h, bosalt, ikon, tost, hataTost, kisayolMetni } from "../temel.js";
import { istek, dinle } from "../servis.js";
import { simge } from "./simgeler.js";
import { yanKur } from "./yan.js";
import { oturumlariBagla, oturumlariYenile } from "./oturumlar.js";
import { sohbetEkrani } from "./sohbet.js";

const GENISLIK_ANAHTAR = "isci.sagGenislik";
const ACIK_ANAHTAR = "isci.sagAcik";
const IS_ANAHTAR = "isci.aktifIs";
const SOL_ANAHTAR = "isci.solAcik";
const ENAZ = 280, ENCOK = 900, VARSAYILAN = 420;

const saklanan = (a) => { try { return localStorage.getItem(a); } catch { return null; } };
const sakla = (a, d) => { try { localStorage.setItem(a, String(d)); } catch { /* özel kip */ } };

export const durum = {
  aktifIs: saklanan(IS_ANAHTAR) || null,
  aktifOturum: null,
  sagPanelAcik: saklanan(ACIK_ANAHTAR) !== "0",
  solAcik: saklanan(SOL_ANAHTAR) !== "0",
  isler: [],
};
const aboneler = new Set();
export function durumDegistir(kismi) {
  Object.assign(durum, kismi);
  if ("aktifIs" in kismi) sakla(IS_ANAHTAR, durum.aktifIs || "");
  if ("solAcik" in kismi) sakla(SOL_ANAHTAR, durum.solAcik ? 1 : 0);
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

/** Etkin işte yeni sohbet açar ve sohbet ekranına geçer. */
export async function yeniSohbet() {
  const is = aktifIsAl();
  if (!is) return null;
  try {
    const o = await istek("oturum.ac", { is: is.kimlik, model: is.varsayilan_model || "claude", mod: "tam" });
    window.dispatchEvent(new CustomEvent("isci:oturum-acildi", { detail: { oturum: o.kimlik, is: is.kimlik } }));
    await oturumlariYenile([is.kimlik]);
    durumDegistir({ aktifOturum: o.kimlik });
    sohbeteGit();
    return o;
  } catch (e) { hataTost(e, "Sohbet açılamadı"); return null; }
}

/** Sohbet ekranında değilsek oraya geçer (zaten oradaysak yeniden çizmez). */
export function sohbeteGit() {
  if (!/^#(sohbet)?$/.test(location.hash)) window.isciGit?.("sohbet");
}

export function kabukKur(kok, { ekranlar = [] } = {}) {
  const sagDugme = h("button#sag-dugme.dugme.sade.kucuk.ust-ikon", { title: "Sağ paneli aç/kapat", "aria-label": "Sağ paneli aç/kapat",
    on: { click: () => durumDegistir({ sagPanelAcik: !durum.sagPanelAcik }) } }, simge("sagPanel"));
  const solAc = h("button#sol-ac.dugme.sade.kucuk.ust-ikon", { title: "Yan menüyü aç", "aria-label": "Yan menüyü aç",
    on: { click: () => durumDegistir({ solAcik: true }) } }, simge("kenar"));
  const ustBar = h("header#ust-bar",
    h("div.marka",
      h("span.marka-isaret", { "aria-hidden": "true" }, h("i.s-claude"), h("i.s-codex"), h("i.s-agy")),
      h("span.marka-ad", "İşçi"), h("span#marka-surum.marka-surum")),
    solAc, h("div.bosluk"),
    h("button#ayarlar-dugme.dugme.sade.kucuk.ust-ikon", { title: "Ayarlar", "aria-label": "Ayarlar", on: { click: () => window.isciGit?.("ayarlar") } }, ikon("ayar")),
    sagDugme);

  const sol = h("nav#sol", { "aria-label": "Ana gezinme" });
  const orta = h("div#orta",
    h("header#ust.ust", h("h1#ust-baslik.ust-baslik", "İşçi"), h("div#ust-ara.ust-ara")),
    h("main#icerik.icerik", { tabindex: "-1" }));
  const ayirac = h("div#sag-ayirac", { role: "separator", "aria-orientation": "vertical", "aria-label": "Sağ panel genişliği", tabindex: "0" });
  const sag = h("aside#sag", { "aria-label": "Konular ve önizleme paneli" });
  kok.replaceChildren(ustBar, h("div.govde", sol, orta, ayirac, sag));
  Object.assign(yuvalar, { ustBar, sol, orta, sag });

  // sağ panel: genişlik + daralt
  let genislik = Math.min(ENCOK, Math.max(ENAZ, Number(saklanan(GENISLIK_ANAHTAR)) || VARSAYILAN));
  const sagUygula = () => {
    kok.style.setProperty("--sag-genislik", genislik + "px");
    kok.classList.toggle("sag-kapali", !durum.sagPanelAcik);
    kok.classList.toggle("sol-kapali", !durum.solAcik);
    sagDugme.setAttribute("aria-pressed", String(durum.sagPanelAcik));
    solAc.hidden = durum.solAcik;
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

  oturumlariBagla(() => durum.isler.map((i) => i.kimlik));
  yanKur(sol, ekranlar);
  kabukAbone(sagUygula);
  sagUygula();
  dinle("servis.hazir", () => islerYenile());
  islerYenile();
  return { sol, orta, sag };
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
  const eskiBirak = ekran.birak;
  ekran.birak = () => { ab?.(); ab = null; eskiBirak?.(); };
  return ekran;
}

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
          varsayilan_model: "claude", izinli_modeller: ["claude", "codex", "agy", "opencode"], beyin: false });
        await islerYenile();
        durumDegistir({ aktifIs: is.kimlik, aktifOturum: null });
        tost("İş oluşturuldu", is.ad);
        window.isciGit?.("sohbet");
      } catch (e) { hataTost(e, "İş oluşturulamadı"); } finally { kaydet.disabled = false; }
    } } }, "Oluştur");
    bosalt(kok, h("div.sayfa", { style: "max-width:520px" }, h("div.form-yigin", ad, tur, klasor, h("div.form-alt", kaydet))));
  },
};

export const studyoEkranlari = [reaktif(sohbetEkrani), reaktif(dosyalar), yeniIs];
