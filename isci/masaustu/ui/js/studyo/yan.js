// Sol yan menü: simge satırı, Yeni sohbet / Yeni iş, Sabitlenmiş, Bölümler (Kod projeleri / Üretim alanları),
// Son kullanılanlar, altta genel ekranlar ve kota şeridi. Sabitleme yalnız localStorage'da (isci.sabitIsler) tutulur.
import { h, bosalt, ikon, kisayolMetni, onayla, tost, hataTost } from "../temel.js";
import { istek } from "../servis.js";
import { klasorAc } from "../api.js";
import { durum, durumDegistir, kabukAbone, islerYenile, yeniSohbet, sohbeteGit } from "./kabuk.js";
import { oturumAbone, oturumlariYenile, sonKullanilanlar, isDurumu, konuGrubu, baslikMetni } from "./oturumlar.js";
import { isSihirbazi } from "./is_sihirbazi.js";
import { kotaGostergesi } from "./kota.js";
import { simge } from "./simgeler.js";
import { menuAc } from "./menu.js";
import { kayitliEkranlar, ekranAbone } from "./kayit.js";

const SABIT_ANAHTAR = "isci.sabitIsler";
const GRUP_ONEK = "isci.yanGrup.";

const oku = (a) => { try { return localStorage.getItem(a); } catch { return null; } };
const yaz = (a, d) => { try { localStorage.setItem(a, d); } catch { /* özel kip */ } };

export function sabitOku() {
  try {
    const v = JSON.parse(oku(SABIT_ANAHTAR) || "[]");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
  } catch { return []; }
}
export const sabitMi = (kimlik) => sabitOku().includes(kimlik);
function sabitDegistir(kimlik) {
  const l = sabitOku();
  yaz(SABIT_ANAHTAR, JSON.stringify(l.includes(kimlik) ? l.filter((k) => k !== kimlik) : [...l, kimlik]));
}
const grupAcik = (ad) => oku(GRUP_ONEK + ad) !== "0";

export const turGlyph = (tur, boy = "") => h(`span.tur-glyph.${tur === "uretim" ? "uretim" : "kod"}${boy ? "." + boy : ""}`, simge(tur === "uretim" ? "uretim" : "kod"));

const DURUM_SIMGE = { bekleyen: "bekliyor", calisiyor: "calisiyor", yarida: "yarida", bos: "bos", bitti: "bitti" };
export function durumSimgesi(grup) {
  if (grup === "calisiyor") return h("span.durum-simge.calisiyor", { "aria-hidden": "true" }, h("i.don"));
  return h(`span.durum-simge.${grup}`, { "aria-hidden": "true" }, simge(DURUM_SIMGE[grup] || "bos"));
}

// ---- iş eylemleri
export async function isSihirbaziAc(tur) {
  const is = await isSihirbazi({ tur });
  if (is) sohbeteGit();
}

export function klasoruAc(is) {
  klasorAc(is.klasor).catch((e) => hataTost(e, "Klasör açılamadı"));
}

export function baglamiGoster(is) {
  if (durum.aktifIs !== is.kimlik) durumDegistir({ aktifIs: is.kimlik, aktifOturum: null });
  durumDegistir({ sagPanelAcik: true });
  window.dispatchEvent(new CustomEvent("isci:sag-sekme", { detail: { sekme: "baglam" } }));
}

async function isiKaldir(is) {
  const tamam = await onayla({ baslik: "İş kaldırılsın mı?", metin: is.ad, tamam: "Kaldır", tehlike: true,
    liste: ["İş listeden kalkar.", "Klasördeki dosyalar silinmez."] });
  if (!tamam) return;
  try {
    await istek("is.kaldir", { kimlik: is.kimlik });
    yaz(SABIT_ANAHTAR, JSON.stringify(sabitOku().filter((k) => k !== is.kimlik)));
    if (durum.aktifIs === is.kimlik) durumDegistir({ aktifIs: null, aktifOturum: null });
    await islerYenile();
    tost("İş kaldırıldı", is.ad);
  } catch (e) { hataTost(e, "İş kaldırılamadı"); }
}

export function isMenusu(is) {
  const sabit = sabitMi(is.kimlik);
  return [
    { ad: sabit ? "Sabitlemeyi kaldır" : "Sabitle", ikon: simge("sabit"), tikla: () => { sabitDegistir(is.kimlik); durumDegistir({}); } },
    { ad: "Klasörü aç", ikon: ikon("klasor"), tikla: () => klasoruAc(is) },
    { ad: "Bağlamı göster", ikon: simge("baglam"), tikla: () => baglamiGoster(is) },
    "ayrac",
    { ad: "Kaldır", ikon: ikon("cop"), tehlike: true, tikla: () => isiKaldir(is) },
  ];
}

// ---- yan menü
export function yanKur(sol, ekranlar) {
  // geri / ileri: (iş, oturum) seçimlerinin gezinme geçmişi
  const gecmis = []; let konum = -1; let gezinirken = false;
  const gor = () => `${durum.aktifIs || ""}|${durum.aktifOturum || ""}`;
  const gecmisIsle = () => {
    if (gezinirken) return;
    if (!durum.aktifIs) return;
    if (gecmis[konum] === gor()) return;
    gecmis.splice(konum + 1);
    gecmis.push(gor());
    konum = gecmis.length - 1;
  };
  const git = (yon) => {
    const hedef = konum + yon;
    if (hedef < 0 || hedef >= gecmis.length) return;
    konum = hedef;
    const [is, oturum] = gecmis[konum].split("|");
    if (!durum.isler.some((i) => i.kimlik === is)) return;
    gezinirken = true;
    durumDegistir({ aktifIs: is, aktifOturum: oturum || null });
    gezinirken = false;
    sohbeteGit();
  };

  const geri = h("button#yan-geri.yan-ikon-dugme", { type: "button", title: "Geri", "aria-label": "Geri", on: { click: () => git(-1) } }, simge("geri"));
  const ileri = h("button#yan-ileri.yan-ikon-dugme", { type: "button", title: "İleri", "aria-label": "İleri", on: { click: () => git(1) } }, simge("ileri"));
  const ust = h("div.yan-ust",
    h("button#yan-daralt.yan-ikon-dugme", { type: "button", title: "Yan menüyü daralt", "aria-label": "Yan menüyü daralt",
      on: { click: () => durumDegistir({ solAcik: false }) } }, simge("kenar")),
    h("div.bosluk"), geri, ileri);

  const yeniSohbetDugme = h("button#yeni-sohbet.yan-eylem", { type: "button", on: { click: () => yeniSohbet() } },
    simge("yeniSohbet"), h("span.etiket", "Yeni sohbet"));
  const turOk = h("button#yeni-is-ok.yan-eylem-ok", { type: "button", "aria-haspopup": "menu", "aria-label": "Yeni iş türünü seç", title: "Yeni iş türünü seç",
    on: { click: () => menuAc(turOk, [
      { ad: "Kod projesi", ikon: simge("kod"), tikla: () => isSihirbaziAc("kod") },
      { ad: "Üretim alanı", ikon: simge("uretim"), tikla: () => isSihirbaziAc("uretim") },
    ], { konum: "yan", etiket: "Yeni iş türü" }) } }, simge("sagOk"));
  const eylemler = h("div.yan-eylemler",
    yeniSohbetDugme,
    h("div.yan-eylem-grup",
      h("button#yeni-is.yan-eylem.sol-yeni-is", { type: "button", on: { click: () => isSihirbaziAc("uretim") } }, ikon("yeni"), h("span.etiket", "Yeni iş")),
      turOk));

  const kaydir = h("div.yan-kaydir");

  // genel ekranlar (sabit)
  const menu = (ad) => {
    const e = ekranlar.find((x) => x.ad === ad);
    const i = ekranlar.indexOf(e);
    return e ? h("li", h("a.yan-genel", { href: "#" + e.ad, dataset: { ekran: e.ad } }, ikon(e.ikon), h("span.etiket", e.menu || e.baslik),
      h("span.sayac", { hidden: true }), h("span.kisa", kisayolMetni(i + 1)))) : null;
  };
  const alt = h("div.yan-alt",
    h("ul#gezinme.gezinme", menu("isler"), menu("ajanlar"), menu("entegrasyon"), menu("ayarlar")),
    h("div.yan-kota", kotaGostergesi()),
    h("div#kenar-alt.kenar-alt"));

  // Faz 2 kayıt defteri: "bu_iste" ekranları eylemlerin altında "Bu işte" bölümünde, "genel" ekranları GENEL grubunun sonunda.
  const buIsteListe = h("ul.yan-liste.kayitli-liste");
  const buIste = h("section#sol-buiste.yan-bolum", { hidden: true }, h("div.yan-etiket", "Bu işte"), buIsteListe);
  const kayitliSatir = (e) => h("li.kayitli", h("a.yan-genel", { href: "#" + e.ad, dataset: { ekran: e.ad, bolum: e.bolum } },
    ikon(e.ikon), h("span.etiket", e.menu || e.baslik)));
  const kayitlilariCiz = () => {
    const tum = kayitliEkranlar();
    const gezinme = alt.querySelector("#gezinme");
    gezinme.querySelectorAll("li.kayitli").forEach((l) => l.remove());
    gezinme.append(...tum.filter((e) => e.bolum === "genel").map(kayitliSatir));
    const bu = tum.filter((e) => e.bolum === "bu_iste");
    bosalt(buIsteListe, bu.map(kayitliSatir));
    buIste.hidden = !bu.length;
    const gecerli = document.querySelector("#orta")?.dataset.ekran;
    if (gecerli) sol.querySelectorAll("a[data-ekran]").forEach((a) => { if (a.dataset.ekran === gecerli) a.setAttribute("aria-current", "page"); });
  };

  bosalt(sol, ust, eylemler, buIste, kaydir, alt);
  kayitlilariCiz();
  ekranAbone(kayitlilariCiz);

  // ---- dinamik bölge
  const glyph = (is) => turGlyph(is.tur);
  function isSatiri(is, bolum) {
    const aktif = is.kimlik === durum.aktifIs;
    const d = isDurumu(is.kimlik);
    const isaret = d.bekleyen ? h("span.yan-isaret.bekliyor", { title: "Onayınızı bekliyor" })
      : d.calisan ? h("span.yan-isaret.calisiyor", { title: "Çalışıyor" }) : null;
    const ana = h("button.sol-is", { type: "button", title: is.klasor, dataset: { is: is.kimlik, bolum, tur: is.tur },
      "aria-current": aktif ? "true" : null,
      on: { click: () => {
        if (durum.aktifIs !== is.kimlik) durumDegistir({ aktifIs: is.kimlik, aktifOturum: null });
        sohbeteGit();
      } } }, glyph(is), h("span.etiket", is.ad), isaret);
    const cok = h("button.yan-cok", { type: "button", "aria-label": `${is.ad} menüsü`, "aria-haspopup": "menu", title: "Daha fazla",
      on: { click: (e) => {
        e.stopPropagation();
        satir.classList.add("acik");
        menuAc(cok, isMenusu(is), { etiket: `${is.ad} menüsü`, kapaninca: () => satir.classList.remove("acik") });
      } } }, simge("cok", { kalinlik: "2.6" }));
    const satir = h("li.yan-satir", { class: aktif ? "aktif" : "" }, ana, cok);
    return satir;
  }

  function grup(ad, baslik, liste) {
    if (!liste.length) return null;
    const acik = grupAcik(ad);
    const dugme = h("button.yan-grup-baslik", { type: "button", "aria-expanded": String(acik), dataset: { grup: ad },
      on: { click: () => { yaz(GRUP_ONEK + ad, acik ? "0" : "1"); ciz(); } } },
    h("span.ok", simge("sagOk")), h("span.etiket", baslik), h("span.say", String(liste.length)));
    return h("div.yan-grup", { dataset: { grup: ad }, class: acik ? "" : "kapali" }, dugme,
      acik ? h("ul.yan-liste.sol-isler", liste.map((i) => isSatiri(i, ad))) : null);
  }

  function sonSatiri(k, isler) {
    const g = konuGrubu(k);
    const is = isler.find((i) => i.kimlik === k.is);
    return h("li", h("button.yan-son", { type: "button", dataset: { oturum: k.kimlik }, "aria-current": k.kimlik === durum.aktifOturum ? "true" : null,
      title: `${baslikMetni(k)}${is ? " · " + is.ad : ""}`,
      on: { click: () => { durumDegistir({ aktifIs: k.is, aktifOturum: k.kimlik }); sohbeteGit(); } } },
    durumSimgesi(g), h("span.etiket", baslikMetni(k)), is ? h("span.yan-son-is", is.ad) : null));
  }

  let onceki = "";
  function ciz() {
    const isler = durum.isler;
    const sabitler = sabitOku().map((k) => isler.find((i) => i.kimlik === k)).filter(Boolean);
    const sabitKume = new Set(sabitler.map((i) => i.kimlik));
    const kalan = isler.filter((i) => !sabitKume.has(i.kimlik));
    const kodlar = kalan.filter((i) => i.tur !== "uretim");
    const uretimler = kalan.filter((i) => i.tur === "uretim");
    const son = sonKullanilanlar(8);

    const yeni = h("div.yan-icerik",
      sabitler.length ? h("section#sol-sabit.yan-bolum", h("div.yan-etiket", "Sabitlenmiş"),
        h("ul.yan-liste.sol-isler", sabitler.map((i) => isSatiri(i, "sabit")))) : null,
      kalan.length ? h("section#sol-bolumler.yan-bolum", h("div.yan-etiket", "Bölümler"),
        grup("kod", "Kod projeleri", kodlar), grup("uretim", "Üretim alanları", uretimler)) : null,
      !isler.length ? h("div.sol-bos", "Henüz iş yok. Yeni iş ile başlayın.") : null,
      son.length ? h("section#sol-son.yan-bolum", h("div.yan-etiket", "Son kullanılanlar"),
        h("ul.yan-liste", son.map((k) => sonSatiri(k, isler)))) : null);

    yeniSohbetDugme.disabled = !durum.aktifIs;
    geri.disabled = konum <= 0;
    ileri.disabled = konum >= gecmis.length - 1;
    if (yeni.innerHTML === onceki) return;
    onceki = yeni.innerHTML;
    const odak = document.activeElement;
    const anahtar = kaydir.contains(odak) ? odak.dataset.is ? `[data-is="${odak.dataset.is}"][data-bolum="${odak.dataset.bolum}"]`
      : odak.dataset.oturum ? `[data-oturum="${odak.dataset.oturum}"]` : odak.dataset.grup ? `.yan-grup-baslik[data-grup="${odak.dataset.grup}"]` : null : null;
    const ust0 = kaydir.scrollTop;
    bosalt(kaydir, yeni);
    kaydir.scrollTop = ust0;
    if (anahtar) kaydir.querySelector(anahtar)?.focus({ preventScroll: true });
  }

  let isImza = "";
  kabukAbone(() => {
    gecmisIsle();
    const imza = durum.isler.map((i) => i.kimlik).join(",");
    if (imza !== isImza) { isImza = imza; oturumlariYenile(durum.isler.map((i) => i.kimlik)); }
    ciz();
  });
  oturumAbone(ciz);
  ciz();
}
