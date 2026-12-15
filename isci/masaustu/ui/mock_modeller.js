// Faz 2 eki: Modeller ekranı için sahte servis uzantısı. Gerçek servisle aynı biçim: modeller.durum, modeller.giris.
// Testler `window.__MOCK_MODELLER__` üzerinden durumu değiştirir (giris, kurulu, hata) ve çağrıları sayar.
const taban = () => {
  const simdi = Math.floor(Date.now() / 1000);
  return {
    claude: { kurulu: true, surum: "2.1.347", dogrulanan_surum: "2.1.346", surum_uyumlu: true, giris: true, giris_notu: null,
      kota: { bes_saat: { kullanilan: 32, sifirlanma: simdi + 3 * 3600 + 20 * 60 }, haftalik: { kullanilan: 41, sifirlanma: simdi + 4 * 86400 } },
      giris_komutu: ["claude", "auth", "login", "--claudeai"] },
    codex: { kurulu: true, surum: "0.180.1", dogrulanan_surum: "0.177.4", surum_uyumlu: false, giris: false, giris_notu: null,
      kota: "bilinmiyor", giris_komutu: ["codex", "login"] },
    agy: { kurulu: true, surum: "1.5.30", dogrulanan_surum: "1.5.30", surum_uyumlu: true, giris: true, giris_notu: null,
      kota: "bilinmiyor", giris_komutu: ["agy", "login"] },
  };
};
const GIRIS = { claude: ["claude", "auth", "login", "--claudeai"], codex: ["codex", "login"], agy: ["agy", "login"] };

// Gerçek servis testinde (gercek_servis.mjs) sahteServis yalnız taşıyıcıdır (`ekle` yok): uzantı kurulmaz.
if (typeof window.sahteServis?.ekle === "function") {
window.__MOCK_MODELLER__ = window.__MOCK_MODELLER__ || { modeller: taban(), durumCagri: 0, giris: [], hata: null };

window.sahteServis.ekle({
  "modeller.durum": () => {
    const m = window.__MOCK_MODELLER__;
    m.durumCagri++;
    if (m.hata) throw new window.sahteServis.Hata("durum_hatasi", m.hata);
    return { modeller: JSON.parse(JSON.stringify(m.modeller)) };
  },
  "modeller.giris": ({ model }) => {
    if (!GIRIS[model]) throw new window.sahteServis.Hata("model_gecersiz", "Bilinmeyen model.");
    window.__MOCK_MODELLER__.giris.push(model);
    return { komut: [...GIRIS[model]] };
  },
});

// Tarayıcıda gerçek terminal yok: terminalde_ac sahte invoke'ta başarıyla döner.
const t = window.__TAURI__?.core;
if (t?.invoke && !t.__modellerSarildi) {
  const asil = t.invoke;
  t.invoke = (komut, veri) => (komut === "terminalde_ac" ? Promise.resolve(null) : asil(komut, veri));
  t.__modellerSarildi = true;
}
}
