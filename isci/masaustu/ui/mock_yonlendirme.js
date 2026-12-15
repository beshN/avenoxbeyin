// Sahte servis uzantısı: tur içi yönlendirme (`oturum.yonlendir`) ve geri sarma (`geri_sarma.liste` / `geri_sarma.don`).
// Gerçek servisle aynı sözleşme: tur yokken yönlendirme sıradan gönderimdir; Claude/Codex'te ("yerel") çalışan tura
// eklenir, agy/OpenCode'da ("kes_gonder") tur durdurulur ve yönlendirmeyle hemen sürdürülür. Geri sarma noktaları
// günlükteki `geri_nokta` olaylarından okunur; tur sürerken dönüş `tur_suruyor` verir.
// Çağrılar window.__yonlendirmeler ve window.__geriSarmalar'a eklenir (duman testi doğrular).
const S = window.sahteServis;
window.__yonlendirmeler = [];
window.__geriSarmalar = [];

const zamanSn = () => Math.round(Date.now()) / 1000;
const yaz = (o, ev) => { o.olaylar.push({ zaman: zamanSn(), ...ev }); S.olay("oturum.olay", { oturum: o.kimlik, olay: ev }); };
const rastgele = () => Math.random().toString(16).slice(2, 10);
const YEREL = ["claude", "codex"];
let gonderOnceki = null;

if (typeof S?.ekle === "function") S.ekle({
  "oturum.gonder": (p, onceki) => { gonderOnceki = onceki; return onceki(p); },
  "oturum.yonlendir": ({ oturum, metin }, onceki) => {
    const o = S.oturumlar.get(oturum);
    if (!o) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
    if (!String(metin || "").trim()) throw new S.Hata("gecersiz_istek", "metin gerekli");
    if (!o.turde) {
      const r = gonderOnceki ? gonderOnceki({ oturum, metin }) : { durum: "gonderildi" };
      window.__yonlendirmeler.push({ oturum, metin, yontem: "gonder" });
      return { ...r, yontem: "gonder" };
    }
    const yontem = YEREL.includes(o.model) ? "yerel" : "kes_gonder";
    window.__yonlendirmeler.push({ oturum, metin, yontem });
    if (yontem === "yerel") {
      yaz(o, { tur: "kullanici", metin, yonlendirme: true, yontem });
      return { durum: "yonlendirildi", yontem };
    }
    o.zamanlayicilar.forEach(clearTimeout);
    o.bekleyenOnay = null;
    const kuyruk = o.kuyruk; o.kuyruk = [];
    setTimeout(() => {
      yaz(o, { tur: "tur_bitti", durum: "durduruldu" });
      yaz(o, { tur: "kullanici", metin, yonlendirme: true, yontem });
      o.turde = true; o.durum = "calisiyor";
      o.zamanlayicilar = [setTimeout(() => {
        yaz(o, { tur: "metin", metin: "Yönlendirmeyi aldım; kaldığım yerden devam ediyorum.", asama: "yanit" });
        yaz(o, { tur: "tur_bitti", durum: "tamam" });
        o.turde = false; o.durum = "bitti";
        const sonraki = kuyruk.shift();
        o.kuyruk = kuyruk;
        if (sonraki && gonderOnceki) gonderOnceki({ oturum, metin: sonraki });
      }, 400)];
    }, 120);
    return { durum: "yonlendiriliyor", yontem };
  },
  "oturum.yonlendirme_yetenegi": ({ oturum }) => {
    const o = S.oturumlar.get(oturum);
    if (!o) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
    return { yontem: YEREL.includes(o.model) ? "yerel" : "kes_gonder" };
  },
  "geri_sarma.liste": ({ oturum }) => {
    const o = S.oturumlar.get(oturum);
    if (!o) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
    const is = S.isler.find((i) => i.kimlik === o.is);
    return { destek: is?.tur === "kod", noktalar: o.olaylar.filter((e) => e.tur === "geri_nokta").map(({ tur, ...n }) => n) };
  },
  "geri_sarma.don": ({ oturum, nokta }) => {
    const o = S.oturumlar.get(oturum);
    if (!o) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
    if (o.turde) throw new S.Hata("tur_suruyor", "Model çalışırken geri dönülemez; önce durdurun");
    const hedef = o.olaylar.find((e) => e.tur === "geri_nokta" && e.kimlik === nokta) || window.__geriSarmalar.find((g) => g.once === nokta);
    if (!hedef) throw new S.Hata("nokta_yok", "Geri sarma noktası bulunamadı");
    const ev = { tur: "geri_sarma", kimlik: "gs-" + rastgele(), nokta, etiket: hedef.etiket || "geri dönmeden önceki hâl",
      yazilan: 1, silinen: 1, dosyalar: ["merhaba.txt"], once: "n-" + rastgele() };
    window.__geriSarmalar.push({ oturum, nokta, once: ev.once, etiket: ev.etiket });
    yaz(o, ev);
    const { tur, ...r } = ev;
    return { durum: "tamam", ...r };
  },
});
