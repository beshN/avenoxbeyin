// Faz 2 eki: ozet için sahte servis uzantısı. oturum.ozetle sahte bir gecikmeyle yanıt verir
// (window.__OZET_GECIKME ms, varsayılan 700; "Özetleniyor…" durumu görülebilsin). Testler window.__OZET_MOD ile
// "bos" (ozet_bos hatası) ya da "kart_uyari" (kabulde kart uyarısı) davranışını seçer.
const S = window.sahteServis;
if (S && typeof S.ekle === "function") {   // gerçek servis köprüsü (gercek_servis.mjs) kendi sahteServis'ini verir: dokunma

const OZET = "## Yapılanlar\n- Giriş sayfası (index.html) yazıldı, mobil görünüm düzeltildi.\n- Form doğrulaması eklendi.\n\n## Açık kalanlar\n- Hata iletilerinin Türkçe karşılıkları.\n- Testler yazılmadı.\n\n## Kararlar\n- Çerçeve yerine yalın HTML/CSS seçildi; derleme adımı yok.";

// Yalnız ozetle isteğini geciktir: gerçek servisteki model turu birkaç saniye sürer.
const gonder0 = S.gonder.bind(S);
S.gonder = (satir) => {
  let m;
  try { m = JSON.parse(satir); } catch { return gonder0(satir); }
  if (m?.yontem === "oturum.ozetle") return void setTimeout(() => gonder0(satir), window.__OZET_GECIKME ?? 700);
  return gonder0(satir);
};

S.ekle({
  "oturum.ozetle": ({ oturum }) => {
    const o = S.oturumlar.get(oturum);
    if (!o) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
    if (o.turde) throw new S.Hata("tur_suruyor", "Model yanıt verirken özetlenemez");
    const mesajlar = o.olaylar.filter((e) => e.tur === "kullanici" || (e.tur === "metin" && e.asama === "yanit"));
    if (!mesajlar.length || window.__OZET_MOD === "bos") throw new S.Hata("ozet_bos", "Model anlamlı bir özet üretmedi");
    window.__OZET_ISTEKLERI = (window.__OZET_ISTEKLERI || 0) + 1;
    return { ozet: window.__OZET_METNI || OZET };
  },
  "oturum.ozet_kabul": ({ oturum, ozet, model }) => {
    const o = S.oturumlar.get(oturum);
    if (!o) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
    if (!ozet || !ozet.trim()) throw new S.Hata("ozet_bos", "Özet boş olamaz");
    window.__OZET_KABUL = { oturum, ozet, model };
    const kimlik = "o-" + Math.random().toString(16).slice(2, 10).padEnd(8, "0");
    const yeni = { kimlik, is: o.is, model: model || o.model, mod: o.mod, baslik: "Devam: " + (o.baslik || "önceki sohbet").slice(0, 52),
      olusturma: new Date().toISOString().replace(/\.\d+Z$/, "+00:00"), durum: "bos", model_oturumu: "mu-" + kimlik, ozet_kaynak: oturum,
      olaylar: [], kuyruk: [], turde: false, zamanlayicilar: [], bekleyenOnay: null, acik: true };
    S.oturumlar.set(kimlik, yeni);
    const ev = { tur: "ozet", kimlik: "oz-mock", durum: "kaydedildi", ozet, yeni_oturum: kimlik, mesaj: null };
    o.olaylar.push({ zaman: Date.now() / 1000, ...ev });
    S.olay("oturum.olay", { oturum, olay: ev });
    const sonuc = { oturum: { kimlik, is: yeni.is, model: yeni.model, mod: yeni.mod, baslik: yeni.baslik, olusturma: yeni.olusturma, durum: yeni.durum,
      model_oturumu: yeni.model_oturumu, ozet_kaynak: oturum }, kart: { yer: "yerel", yol: `/proje/.isci/bellek/oturum-${kimlik}.md` } };
    if (window.__OZET_MOD === "kart_uyari") { sonuc.uyari = "Oturum kartı yazılamadı: disk dolu"; delete sonuc.kart; }
    return sonuc;
  },
});
}
