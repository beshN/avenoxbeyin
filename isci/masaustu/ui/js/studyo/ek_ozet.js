// Faz 2 eki: "Özetle + Yeni sohbet". Sohbet başlığına düğme ekler; model özet çıkarır, kullanıcı düzenler,
// onaylayınca aynı işte özetle başlayan yeni sohbet açılır. Özet metni yalnız metin düğümü/textarea değeri olarak girer.
import { h, ikon, tost, hataTost, pencereAc, bekleyen } from "../temel.js";
import { istek } from "../servis.js";
import { kartKaydet, sohbetUstuKaydet } from "./kayit.js";
import { durumDegistir, aktifIsAl } from "./kabuk.js";
import { oturumlariYenile } from "./oturumlar.js";

const ETIKET = "Özetle + Yeni sohbet";
const HATA_METNI = {
  tur_suruyor: ["Model yanıt veriyor", "Turun bitmesini bekleyin ya da Durdur'a basın, sonra tekrar deneyin."],
  ozet_bos: ["Özet çıkarılamadı", "Model anlamlı bir özet üretmedi. Sohbetiniz olduğu gibi duruyor; yeni sohbet açılmadı."],
  ozet_suruyor: ["Özet hazırlanıyor", "Bu sohbet için bir özet zaten hazırlanıyor."],
  zaman_asimi: ["Özet zaman aşımına uğradı", "Model zamanında yanıt vermedi. Sohbetiniz olduğu gibi duruyor."],
};

// oturum -> o oturumun başlık düğmeleri (düğme sohbet değişince yeniden kurulur; durum buradan geri yüklenir)
const suren = new Map();
const dugmeCiz = (dugme, calisiyor) => {
  dugme.disabled = calisiyor;
  dugme.dataset.durum = calisiyor ? "calisiyor" : "bosta";
  if (calisiyor) dugme.setAttribute("aria-busy", "true"); else dugme.removeAttribute("aria-busy");
  dugme.replaceChildren(calisiyor ? h("i.ozet-don", { "aria-hidden": "true" }) : ikon("ozet"),
    h("span.ozet-etiket", calisiyor ? "Özetleniyor…" : ETIKET));
};
const durumuYay = (oturum, calisiyor) => {
  if (calisiyor) { for (const d of suren.get(oturum) || []) dugmeCiz(d, true); return; }
  const dugmeler = suren.get(oturum);
  suren.delete(oturum);
  dugmeler?.forEach((d) => dugmeCiz(d, false));
};

async function yeniSohbeteGec(sonuc, eskiIs) {
  const yeni = sonuc.oturum;
  const is = yeni.is || eskiIs;
  window.dispatchEvent(new CustomEvent("isci:oturum-acildi", { detail: { oturum: yeni.kimlik, is } }));
  await oturumlariYenile([is]);
  durumDegistir({ aktifIs: is, aktifOturum: yeni.kimlik });
  if (!/^#(sohbet)?$/.test(location.hash)) window.isciGit?.("sohbet");
}

function ozetPenceresi(oturum, eskiIs, ozet) {
  const alan = h("textarea.metin-alani.ozet-metin", { id: "ozet-metin", rows: "14", spellcheck: "false", "aria-label": "Sohbet özeti", value: ozet });
  const sayac = h("span.ozet-sayac");
  const kabul = h("button#ozet-kabul.dugme.birincil", { type: "button" }, "Kaydet ve yeni sohbet aç");
  const guncelle = () => { sayac.textContent = `${alan.value.trim().length} karakter`; kabul.disabled = !alan.value.trim(); };
  alan.addEventListener("input", guncelle);
  const perde = pencereAc(
    h("div.pencere.ozet-pencere", { role: "dialog", "aria-modal": "true", "aria-labelledby": "ozet-baslik" },
      h("div.pencere-govde",
        h("h2#ozet-baslik", "Sohbet özeti"),
        h("p", "Yeni sohbet bu özetle başlar. Gerekirse düzenleyin; kaydedince özet oturum kartı olarak da saklanır."),
        alan,
        h("div.ozet-alt", h("span.ozet-ipucu", "Bu sohbet olduğu gibi kalır, silinmez."), sayac)),
      h("div.pencere-alt", h("button#ozet-vazgec.dugme", { type: "button", on: { click: () => perde.kapat() } }, "Vazgeç"), kabul)));
  kabul.addEventListener("click", () => bekleyen(kabul, async () => {
    let sonuc;
    try { sonuc = await istek("oturum.ozet_kabul", { oturum, ozet: alan.value }); }
    catch (e) { (HATA_METNI[e?.kod] ? tost(...HATA_METNI[e.kod], "hata") : hataTost(e, "Yeni sohbet açılamadı")); return; }
    perde.kapat();
    await yeniSohbeteGec(sonuc, eskiIs);
    if (sonuc.uyari) tost("Yeni sohbet açıldı", sonuc.uyari, "uyari");
    else tost("Yeni sohbet açıldı", "Özet oturum kartı olarak kaydedildi.");
  }));
  guncelle();
  alan.focus();
  alan.setSelectionRange(0, 0);
}

async function ozetle(oturum, eskiIs) {
  if (suren.has(oturum)) return;
  suren.set(oturum, suren.get(oturum) || new Set());
  document.querySelectorAll(`.ozet-dugme[data-oturum="${CSS.escape(oturum)}"]`).forEach((d) => suren.get(oturum).add(d));
  durumuYay(oturum, true);
  try {
    const sonuc = await istek("oturum.ozetle", { oturum });
    ozetPenceresi(oturum, eskiIs, sonuc?.ozet || "");
  } catch (e) {
    if (HATA_METNI[e?.kod]) tost(...HATA_METNI[e.kod], "hata"); else hataTost(e, "Özet çıkarılamadı");
  } finally { durumuYay(oturum, false); }
}

sohbetUstuKaydet((b) => {
  const dugme = h("button#ozet-dugme.dugme.sade.kucuk.ozet-dugme", { type: "button", title: "Oturumu özetle ve yeni sohbet aç",
    "aria-label": "Oturumu özetle ve yeni sohbet aç", dataset: { oturum: b.oturum }, on: { click: () => ozetle(b.oturum, aktifIsAl()?.kimlik) } });
  const calisiyor = suren.has(b.oturum);
  dugmeCiz(dugme, calisiyor);
  if (calisiyor) suren.get(b.oturum).add(dugme); // sohbet değişip dönülürse düğme "Özetleniyor…" durumunda kurulur
  return dugme;
});

// Eski sohbette "özetlendi" izi: günlükte kalır, yeni sohbete tek tıkla geçilir. Diğer ozet olayları (hazırlanıyor/hazır/hata) kart çizmez.
kartKaydet("ozet", (o) => {
  if (o.durum !== "kaydedildi" || !o.yeni_oturum) return null;
  const ac = h("button.dugme.sade.kucuk", { type: "button", on: { click: () => durumDegistir({ aktifOturum: o.yeni_oturum }) } }, "Devam sohbetini aç");
  return h("div.ak-ozet", { dataset: { kimlik: o.kimlik } }, h("span.ak-ozet-ikon", ikon("ozet")), h("span.ak-ozet-metin", "Bu sohbet özetlendi ve yeni sohbet açıldı."), ac);
});
