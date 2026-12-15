// Faz 2 eki: Modeller ekranı için sahte servis uzantısı. Gerçek servisle aynı biçim: modeller.durum, modeller.giris.
// Testler `window.__MOCK_MODELLER__` üzerinden durumu değiştirir (giris, kurulu, hata) ve çağrıları sayar.
// OpenCode anahtarı sahte serviste yalnız "kayıtlı" bayrağı olarak tutulur (gerçek servis gibi geri verilmez).
const ALT_MODELLER = [
  { kimlik: "opencode-go/glm-5.3", ad: "GLM-5.3", etiket: "Varsayılan · Günlük İşçi", aciklama: "Araç çağrısı güçlü ana model." },
  { kimlik: "opencode-go/kimi-k3.1-pro", ad: "Kimi K3.1 Pro", etiket: "Ağır Ajan · Büyük Proje", aciklama: "1M bağlam; Claude/Codex kotası dolunca en iyi yedek." },
  { kimlik: "opencode-go/deepseek-v4.1-flash", ad: "DeepSeek V4.1 Flash 1214", etiket: "Hızlı · Alt Ajan", aciklama: "Test yazma, dosya tarama, paralel alt işler." },
  { kimlik: "opencode-go/glm-5.4", ad: "GLM-5.4", etiket: "Güncel · Nokta Atışı", aciklama: "Zorlu görevlerde seçmelik." },
  { kimlik: "opencode-go/deepseek-v4-pro", ad: "DeepSeek V4 Pro", etiket: "Derin Hata Ayıklama", aciklama: "Karmaşık mantık ve bug çözümü." },
  { kimlik: "opencode-go/gpt-6-luna", ad: "GPT-6 Luna", etiket: "Hızlı · Küçük İşler", aciklama: "Ufak düzenlemeler, hızlı soru-cevap." },
];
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
    opencode: { kurulu: true, surum: "1.19.6", dogrulanan_surum: "1.19.6", surum_uyumlu: true, giris: null,
      giris_notu: "OpenCode anahtarı kayıtlı değil: aşağıdan ekleyin (ya da `opencode auth login`).",
      kota: "bilinmiyor", giris_komutu: null, anahtar: { kayitli: false, ortamda: false }, alt_modeller: ALT_MODELLER },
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
  "modeller.opencode_anahtar_kaydet": ({ anahtar }) => {
    const m = window.__MOCK_MODELLER__;
    if (typeof anahtar !== "string" || !/^[\x21-\x7e]+$/.test(anahtar.trim())) throw new window.sahteServis.Hata("anahtar_gecersiz", "Geçersiz anahtar: boşluk içermeyen tek satır olmalı.");
    m.anahtarKaydi = (m.anahtarKaydi || 0) + 1;
    const oc = m.modeller.opencode;
    oc.anahtar = { kayitli: true, ortamda: false }; oc.giris = true; oc.giris_notu = null;
    return { ...oc.anahtar };
  },
  "modeller.opencode_anahtar_sil": () => {
    const oc = window.__MOCK_MODELLER__.modeller.opencode;
    oc.anahtar = { kayitli: false, ortamda: false }; oc.giris = null;
    oc.giris_notu = "OpenCode anahtarı kayıtlı değil: aşağıdan ekleyin (ya da `opencode auth login`).";
    return { ...oc.anahtar };
  },
  "modeller.alt_modeller": () => ({ opencode: ALT_MODELLER.map((m) => ({ ...m })), varsayilan: { opencode: ALT_MODELLER[0].kimlik } }),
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
