// İşçi masaüstü — giriş noktası: önyükleme, gezinme, kısayollar, komut paleti.
import { h, bosalt, ikon, tost, hataTost, pencereAc, pencereAcikMi, ISCILER, ISCI_ADLARI,
  kipRozet, isciCip, ajanBasHarf, kisayolMetni, MAC } from "./js/temel.js";
import { ortam } from "./js/api.js";
import { S, yukle, abone, calisanlar, ajanIscisi, kuruluMu } from "./js/durum.js";
import ajanlar from "./js/ajanlar.js";
import isler from "./js/isler.js";
import yeni from "./js/yeni.js";
import entegrasyon from "./js/entegrasyon.js";
import ayarlar from "./js/ayarlar.js";
import { kabukKur, kabukAbone, studyoEkranlari, yuvalar } from "./js/studyo/kabuk.js";
import { sagPaneliBagla } from "./js/studyo/onizleme.js";
import { isSihirbazi } from "./js/studyo/is_sihirbazi.js";
import { ilkAcilis, ilkAcilisGerekli } from "./js/studyo/ilk_acilis.js";
import { istek } from "./js/servis.js";

const [sohbet, dosyalar] = studyoEkranlari;
// Yeni iş: sihirbaz modal olarak açılır; bitince sohbete geçilir.
const yeniIs = {
  ad: "yeni-is", baslik: "Yeni iş", ikon: "yeni",
  ciz(kok) {
    bosalt(kok, h("div.bos-durum.orta", h("h3", "Yeni iş"), h("p", "Sihirbaz açılıyor…")));
    isSihirbazi().then(() => window.isciGit?.("sohbet"));
  },
};
isler.menu = "İşler (arka plan)";
ayarlar.menu = "Modeller / Ayarlar";
// İlk altısı sol menüde sırayla Ctrl/⌘+1..6 kısayoludur; sonrakiler menüde yok, yalnız adresle açılır.
const EKRANLAR = [sohbet, dosyalar, isler, ajanlar, entegrasyon, ayarlar, yeni, yeniIs];
let etkin = null;

async function basla() {
  if (!window.__TAURI__) {
    await import("./mock.js");
  }
  kabukKur(document.getElementById("uygulama"), { ekranlar: EKRANLAR });
  sagPaneliBagla(yuvalar.sag);
  kisayollar();
  let o;
  try {
    o = await ortam();
  } catch (e) {
    o = { hata: "Arka uç yanıt vermedi: " + (e?.message || e) };
  }
  S.ortam = o;
  document.getElementById("marka-surum").textContent = o?.surum ? "v" + o.surum : "";
  if (o?.hata) { kurulumEkrani(o); return; }
  baslatUygulama();
  ilkAcilisKontrol();
}

// İlk açılış yalnız hiç iş yokken ve daha önce tamamlanmadıysa gösterilir.
async function ilkAcilisKontrol() {
  if (!ilkAcilisGerekli()) return;
  try {
    const liste = (await istek("is.liste")) || [];
    if (!liste.length) await ilkAcilis();
  } catch { /* servis hazır değilse sonraki açılışta */ }
}

function baslatUygulama() {
  Promise.allSettled([yukle("kontrol"), yukle("ayar"), yukle("ajanlar"), yukle("isler"), yukle("kullanim", { sessiz: true })]);
  abone(() => kenarAltCiz());
  kabukAbone(() => { menuIsaretle(); kenarAltCiz(); });
  kenarAltCiz();
  window.addEventListener("hashchange", yonlendir);
  yonlendir();
  arkaPlanYenile();
}

// ---- kurulum (Python yok) ekranı
function kurulumEkrani(o) {
  const tekrar = h("button.dugme.birincil", { on: { click: async () => {
    tekrar.disabled = true;
    try {
      const yeniO = await ortam();
      S.ortam = yeniO;
      if (!yeniO.hata) { perde.remove(); baslatUygulama(); return; }
      hataYer.textContent = yeniO.hata;
    } catch (e) { hataYer.textContent = String(e?.message || e); }
    finally { tekrar.disabled = false; }
  } } }, "Tekrar dene");
  const hataYer = h("pre.rapor", o.hata);
  const perde = h("div.kurulum", { role: "alertdialog", "aria-labelledby": "kurulum-bas" },
    h("div.kart",
      h("h2#kurulum-bas", "İşçi için Python 3.10 veya üstü gerekiyor"),
      h("p", "Uygulama tüm işi isci komut satırı aracıyla yapar; bu araç Python ile çalışır. Bilgisayarda uygun bir Python bulunamadı."),
      hataYer,
      h("ol",
        h("li", MAC ? "python.org'dan ya da Homebrew ile (brew install python@3.12) Python kurun." : "python.org'dan Python 3.12 kurun; kurulumda “Add python.exe to PATH” seçeneğini işaretleyin."),
        h("li", "Kurulum bitince bu pencerede Tekrar dene'ye basın."),
        h("li", "Python başka bir yerdeyse ISCI_PYTHON ortam değişkeniyle yolunu gösterin.")),
      h("div.form-alt", tekrar, o.python ? h("span.not", "Bulunan: " + o.python + (o.python_surum ? " (" + o.python_surum + ")" : "")) : null)));
  document.body.append(perde);
  tekrar.focus();
}

// ---- gezinme
function menuIsaretle(ekran = etkin) {
  document.querySelectorAll("#sol a[data-ekran]").forEach((a) => {
    if (ekran && a.dataset.ekran === ekran.ad) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
}

function yonlendir() {
  const ham = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
  const [ad, ...kalan] = ham.split("/");
  const ekran = EKRANLAR.find((e) => e.ad === ad) || sohbet;
  const parametre = kalan.join("/");
  menuIsaretle(ekran);
  if (etkin === ekran && ekran.parametre) { ekran.parametre(parametre); return; }
  etkin?.birak?.();
  etkin = ekran;
  document.getElementById("ust-baslik").textContent = ekran.baslik;
  const ustAra = document.getElementById("ust-ara");
  bosalt(ustAra);
  const kok = document.getElementById("icerik");
  bosalt(kok);
  kok.scrollTop = 0;
  ekran.ciz(kok, parametre, ustAra);
  ustAra.append(h("button.dugme", { on: { click: paletAc }, title: "Hazır ajanlardan birini çalıştır" },
    ikon("oynat"), "Ajan çalıştır", h("span.kisa", kisayolMetni("K"))));
}

export function git(yol) {
  if (location.hash === "#" + yol) yonlendir();
  else location.hash = yol;
}
window.isciGit = git;

function kenarAltCiz() {
  const kok = document.getElementById("kenar-alt");
  const calisan = calisanlar();
  const sayac = document.querySelector('#gezinme a[data-ekran="isler"] .sayac');
  if (sayac) { sayac.hidden = !calisan.length; sayac.textContent = calisan.length; sayac.title = `${calisan.length} iş çalışıyor`; }
  const bekleme = S.kullanim?.bekleme || {};
  bosalt(kok, ISCI_ADLARI.map((arac) => {
    const kurulu = S.kontrol ? kuruluMu(arac) : null;
    const n = calisan.filter((i) => i.arac === arac).length;
    let not = "";
    if (kurulu === false) not = "kurulu değil";
    else if (bekleme[arac]) not = "beklemede";
    else if (n) not = `${n} iş`;
    return h("div.kenar-isci", { title: ISCILER[arac].firma + " " + ISCILER[arac].aile },
      h(`span.nokta.${kurulu === false ? "yok" : arac}`), h("span", ISCILER[arac].ad), h("span.durum-not", not));
  }), window.__ISCI_DENEME__ ? h("div.deneme-rozet", "Deneme verisi gösteriliyor") : null);
}

// ---- arka planda iş listesi: çalışan varsa 5 sn, yoksa 30 sn; pencere gizliyken durur.
let oncekiCalisan = new Set();
function arkaPlanYenile() {
  const tur = async () => {
    if (!document.hidden) {
      try {
        await yukle("isler", { zorla: true, sessiz: true });
        const simdi = new Set(calisanlar().map((i) => i.kimlik));
        for (const k of oncekiCalisan) {
          if (!simdi.has(k)) {
            const is = (S.isler || []).find((i) => i.kimlik === k);
            if (is) tost(is.durum === "bitti" ? "İş bitti" : "İş durdu: " + is.durum, `${is.ajan || is.rol}, ${ISCILER[is.arac]?.ad || is.arac}`,
              is.durum === "bitti" ? "iyi" : "uyari");
          }
        }
        if (oncekiCalisan.size && simdi.size < oncekiCalisan.size) yukle("kullanim", { zorla: true, sessiz: true }).catch(() => {});
        oncekiCalisan = simdi;
      } catch { /* sessiz */ }
    }
    setTimeout(tur, calisanlar().length ? 5000 : 30000);
  };
  setTimeout(tur, 5000);
}

// ---- kısayollar
function kisayollar() {
  document.addEventListener("keydown", (e) => {
    const mod = MAC ? e.metaKey : e.ctrlKey;
    if (!mod || e.altKey) return;
    if (/^[1-6]$/.test(e.key)) {
      if (pencereAcikMi() || document.querySelector(".kurulum")) return;
      e.preventDefault();
      git(EKRANLAR[Number(e.key) - 1].ad);
    } else if (e.key.toLowerCase() === "k") {
      if (document.querySelector(".kurulum")) return;
      e.preventDefault();
      paletAc();
    }
  });
}

// ---- komut paleti: ajan seç, çalıştırma formuna atla
export async function paletAc() {
  if (document.querySelector(".palet")) return;
  const girdi = h("input", { type: "text", placeholder: "Ajan ara: ad, rol, etiket…", "aria-label": "Ajan ara", autocomplete: "off", spellcheck: "false" });
  const liste = h("div.palet-liste", { role: "listbox" });
  let secili = 0, gorunen = [];
  const perde = pencereAc(h("div.pencere.palet", { role: "dialog", "aria-modal": "true", "aria-label": "Ajan çalıştır" },
    h("div.palet-ara", ikon("ara"), girdi), liste,
    h("div.palet-alt", h("span", h("kbd", "↑"), " ", h("kbd", "↓"), " seç"), h("span", h("kbd", "Enter"), " çalıştırma formunu aç"), h("span", h("kbd", "Esc"), " kapat"))));
  girdi.focus();

  const ciz = () => {
    const q = girdi.value.trim().toLocaleLowerCase("tr-TR");
    const tum = S.ajanlar || [];
    gorunen = tum.filter((a) => !q || [a.ad, a.baslik, a.aciklama, a.temel_rol, ...(a.etiketler || [])].join(" ").toLocaleLowerCase("tr-TR").includes(q));
    secili = Math.min(secili, Math.max(0, gorunen.length - 1));
    if (!S.ajanlar) { bosalt(liste, h("div.yukleniyor", h("span.donen"), "Ajanlar yükleniyor…")); return; }
    if (!gorunen.length) { bosalt(liste, h("div.bos-durum", h("h3", "Eşleşen ajan yok"), h("p", "Başka bir sözcük deneyin ya da Ajanlar ekranından tüm listeye bakın."))); return; }
    bosalt(liste, gorunen.map((a, i) => h("div.palet-oge", {
      role: "option", "aria-selected": String(i === secili),
      on: { mousemove: () => { if (secili !== i) { secili = i; isaretle(); } }, click: () => sec(a) },
    }, h(`span.ajan-isaret.renk-${a.renk || "blue"}`, ajanBasHarf(a.baslik)),
    h("div.metin", h("strong", a.baslik), h("span", a.aciklama)),
    kipRozet(a.kip), isciCip(ajanIscisi(a)))));
  };
  const isaretle = () => {
    [...liste.children].forEach((c, i) => c.setAttribute("aria-selected", String(i === secili)));
    liste.children[secili]?.scrollIntoView({ block: "nearest" });
  };
  const sec = (a) => { perde.kapat(); git(`ajanlar/${a.ad}/calistir`); };
  girdi.addEventListener("input", () => { secili = 0; ciz(); });
  girdi.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); secili = Math.min(gorunen.length - 1, secili + 1); isaretle(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); secili = Math.max(0, secili - 1); isaretle(); }
    else if (e.key === "Enter" && gorunen[secili]) { e.preventDefault(); sec(gorunen[secili]); }
  });
  ciz();
  if (!S.ajanlar) yukle("ajanlar").then(ciz).catch(() => {});
}
window.isciPalet = paletAc;

window.addEventListener("unhandledrejection", (e) => hataTost(e.reason, "Beklenmeyen hata"));
basla();

