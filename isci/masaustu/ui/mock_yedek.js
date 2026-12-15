// Faz 2 eki: yedek model için sahte servis uzantısı. Gerçek servisle aynı sözleşme: `yedek.karar` öneriyi tek kez
// işler (ikinci çağrı zaten_cevaplandi), kabulde model_gecisi + cevap olayı + son isteğin yeniden gönderimi yazılır.
// Her çağrı window.__yedekKararlari'na eklenir (duman testi çift tıkta tek çağrıyı doğrular).
const S = window.sahteServis;
window.__yedekKararlari = [];
const isleniyor = new Set();
// Gerçek servis duman testinde sahteServis yoktur (ya da ekle() sunmaz): uzantı yalnız gerçek sahte servise bağlanır.

const zamanSn = () => Math.round(Date.now()) / 1000;
const yaz = (o, ev) => { o.olaylar.push({ zaman: zamanSn(), ...ev }); S.olay("oturum.olay", { oturum: o.kimlik, olay: ev }); };
const MODELLER = ["claude", "codex", "agy", "opencode"];

if (typeof S?.ekle === "function") S.ekle({
  "yedek.karar": ({ oturum, oneri, karar, model }) => {
    window.__yedekKararlari.push({ oturum, oneri, karar, model: model ?? null });
    const o = S.oturumlar.get(oturum);
    if (!o) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
    if (!["kabul", "bekle", "baska"].includes(karar)) throw new S.Hata("gecersiz_karar", "Geçersiz karar.");
    const kayitlar = o.olaylar.filter((e) => e.tur === "yedek_oneri" && e.kimlik === oneri);
    if (!kayitlar.length) throw new S.Hata("oneri_yok", "Öneri bulunamadı.");
    const ilk = kayitlar[0], son = kayitlar[kayitlar.length - 1];
    if (isleniyor.has(oneri) || son.durum !== "bekliyor") return { durum: "zaten_cevaplandi" };
    const cevap = (durum, yedek) => ({ ...ilk, durum, yedek });
    if (karar === "bekle") { isleniyor.add(oneri); yaz(o, cevap("bekle", ilk.yedek)); return { durum: "tamam" }; }
    const yeni = karar === "kabul" ? ilk.yedek : model;
    if (!yeni) throw new S.Hata("yedek_yok", "Yedek model yok.");
    if (!MODELLER.includes(yeni) || !(ilk.adaylar || []).includes(yeni)) throw new S.Hata("gecersiz_model", "Model önerilen adaylar arasında değil.");
    isleniyor.add(oneri);
    const onceki = o.model;
    o.model = yeni;
    // Claude/Codex yerine OpenCode: Kimi K3.1 Pro (gerçek serviste ek_yedek.yedek_alt_model)
    o.alt_model = yeni === "opencode" && ["claude", "codex"].includes(onceki) ? "opencode-go/kimi-k3.1-pro" : null;
    yaz(o, { tur: "model_gecisi", onceki, yeni, neden: "yedek" });
    yaz(o, cevap("kabul", yeni));
    if (ilk.son_istek) {
      yaz(o, { tur: "kullanici", metin: ilk.son_istek });
      o.durum = "calisiyor"; o.turde = true;
      setTimeout(() => {
        yaz(o, { tur: "metin", metin: `Tamam, ${yeni} ile devam ediyorum.`, asama: "yanit" });
        yaz(o, { tur: "tur_bitti", durum: "tamam" });
        o.durum = "bitti"; o.turde = false;
      }, 250);
    }
    return { durum: "tamam" };
  },
});
