// Yarıştır için sahte servis uzantısı: "@yaris m1,m2 görev" kısayolu ve yaris.* yöntemleri.
// Gerçek servisin davranışını taklit eder: yarışmacılar ayrı çalışır, bitince test sonucu ve fark üretir,
// kullanıcı birini seçer ya da hepsini atar. Deneme ipuçları (görev metninde): "(elle)" yarışmacılar kendiliğinden
// bitmez (window.__yarisMock.bitir ile bitirin), "(hata)" 2. yarışmacı hata verir, "(catisma)" ilk seçim uygulanamaz.
const S = window.sahteServis;
if (typeof S?.ekle === "function") kur(S);

function kur(S) {
const rastgele = () => Math.random().toString(16).slice(2, 12).padEnd(10, "0");
const simdi = () => Date.now() / 1000;
const TAKMA = { gemini: ["agy", null], hizli: ["opencode", "opencode-go/deepseek-v4.1-flash-1214"] };
const yarislar = new Map();
window.__yarisCagrilari = [];
const kaydet = (yontem, p) => window.__yarisCagrilari.push({ yontem, ...p });

const FARKLAR = [
  [{ yol: "src/vergi.js", durum: "degisti", diff: "diff --git a/src/vergi.js b/src/vergi.js\n--- a/src/vergi.js\n+++ b/src/vergi.js\n@@ -1,3 +1,4 @@\n const ORAN = 0.20;\n-export const kdv = (t) => t * ORAN;\n+import Decimal from \"decimal.js\";\n+export const kdv = (t) => new Decimal(t).mul(ORAN).toDecimalPlaces(2);\n" },
    { yol: "test/vergi.test.js", durum: "yeni", diff: "diff --git a/test/vergi.test.js b/test/vergi.test.js\nnew file mode 100644\n--- /dev/null\n+++ b/test/vergi.test.js\n@@ -0,0 +1,2 @@\n+import { kdv } from \"../src/vergi.js\";\n+test(\"kuruş\", () => expect(kdv(0.1).toString()).toBe(\"0.02\"));\n" }],
  [{ yol: "src/vergi.js", durum: "degisti", diff: "diff --git a/src/vergi.js b/src/vergi.js\n--- a/src/vergi.js\n+++ b/src/vergi.js\n@@ -1,3 +1,3 @@\n const ORAN = 0.20;\n-export const kdv = (t) => t * ORAN;\n+export const kdv = (t) => Math.round(t * ORAN * 100) / 100;\n" }],
];

function olay(r) {
  return { tur: "yaris", kimlik: r.kimlik, durum: r.durum, gorev: r.gorev.slice(0, 300), baslangic: r.baslangic, kazanan: r.kazanan, neden: r.neden,
    uyari: r.uyari, uygulama: r.uygulama, test_komutu: r.test_komutu,
    yarismacilar: r.yarismacilar.map((y) => ({ sira: y.sira, model: y.model, alt_model: y.alt_model, durum: y.durum, baslangic: y.baslangic, sure: y.sure,
      degisiklik: null, dosya: y.dosya, arti: y.arti, eksi: y.eksi, test: y.test, neden: y.neden, adim: y.adim, oturum: y.oturum, yama_var: !!y.farklar?.length,
      sonuc: y.sonuc })) };
}
function yayin(r, sakla = true) {
  const o = S.oturumlar.get(r.ana);
  const ev = olay(r);
  if (o && sakla) o.olaylar.push({ zaman: simdi(), ...ev });
  S.olay("oturum.olay", { oturum: r.ana, olay: ev });
}
const sonDurum = (y) => ["bitti", "hata", "durduruldu"].includes(y.durum);
function hepsiBittiMi(r) {
  if (r.durum === "calisiyor" && r.yarismacilar.every(sonDurum)) r.durum = "secim";
}

function bitir(r, y, { hata = false } = {}) {
  if (sonDurum(y) || r.durum !== "calisiyor") return;
  y.zamanlayicilar.forEach(clearTimeout);
  y.sure = Math.round((simdi() - y.baslangic) * 10) / 10;
  y.adim = null;
  if (hata) { y.durum = "hata"; y.neden = "Codex kotası doldu (sıfırlanma 14:30)."; y.farklar = []; }
  else {
    y.durum = "bitti";
    y.farklar = FARKLAR[(y.sira - 1) % FARKLAR.length];
    y.dosya = y.farklar.length;
    y.arti = y.sira === 1 ? 4 : 1; y.eksi = 1;
    y.sonuc = `${y.model} görevi tamamladı: ${y.farklar.map((f) => f.yol).join(", ")} değişti.`;
    if (r.test_komutu) y.test = y.sira === 1 ? { durum: "gecti", kod: 0, cikti: "Tests: 12 passed", sure: 2.1 } : { durum: "kaldi", kod: 1, cikti: "Tests: 1 failed, 11 passed", sure: 2.4 };
  }
  hepsiBittiMi(r);
  yayin(r);
}

function baslat(ana, modeller, gorev) {
  const anaO = S.oturumlar.get(ana);
  if (!anaO) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
  const is = S.isler.find((i) => i.kimlik === anaO.is);
  if (is?.tur !== "kod") throw new S.Hata("yaris_kod_degil", "Yarıştır yalnız kod işlerinde (git klasörü) kullanılabilir");
  if (!gorev?.trim()) throw new S.Hata("eksik_param", "gorev gerekli");
  if (anaO.mod === "plan") throw new S.Hata("yaris_plan", "Plan modunda yarış başlatılamaz: yarışmacılar dosya yazar");
  const izinli = is.izinli_modeller || ["claude", "codex"];
  const liste = (modeller && modeller.length ? modeller : izinli.slice(0, 2)).map((ad) => [...(TAKMA[ad] || [ad, null]), ad]);
  if (liste.length < 2 || liste.length > 4) throw new S.Hata("yaris_sayi", "Yarış için 2-4 model seçin");
  for (const [m, , ad] of liste) if (!izinli.includes(m)) throw new S.Hata("model_izinsiz", `${m} bu işte izinli değil (izinli: ${izinli.join(", ")})`);
  if ([...yarislar.values()].some((r) => r.ana === ana && ["calisiyor", "secim", "uygulaniyor"].includes(r.durum))) {
    throw new S.Hata("yaris_suruyor", "Bu sohbette süren ya da seçim bekleyen bir yarış var; önce onu bitirin");
  }
  const r = { kimlik: "y-" + rastgele(), ana, gorev: gorev.trim(), durum: "calisiyor", baslangic: simdi(), kazanan: null, neden: null, uyari: null,
    uygulama: null, test_komutu: is.test_komutu || null, catisma: /\(catisma\)/.test(gorev),
    yarismacilar: liste.map(([model, alt_model], i) => ({ sira: i + 1, model, alt_model, durum: "hazirlaniyor", baslangic: simdi(), sure: null,
      dosya: 0, arti: 0, eksi: 0, test: null, neden: null, adim: null, oturum: null, farklar: null, zamanlayicilar: [] })) };
  yarislar.set(r.kimlik, r);
  yayin(r);
  const elle = /\(elle\)/.test(gorev);
  const hataVer = /\(hata\)/.test(gorev);
  for (const y of r.yarismacilar) {
    const t = (ms, fn) => y.zamanlayicilar.push(setTimeout(fn, ms));
    t(60, () => { if (y.durum !== "hazirlaniyor") return; y.durum = "calisiyor"; y.oturum = "o-" + rastgele(); yayin(r); });
    t(250 + y.sira * 80, () => { if (y.durum !== "calisiyor") return; y.adim = "src/vergi.js düzenleniyor"; yayin(r, false); });
    if (!elle) t(600 + y.sira * 450, () => bitir(r, y, { hata: hataVer && y.sira === 2 }));
  }
  return r;
}

window.__yarisMock = { bitir: (kimlik, sira, hata = false) => { const r = yarislar.get(kimlik); const y = r?.yarismacilar.find((x) => x.sira === sira); if (y) bitir(r, y, { hata }); } };

const al = (kimlik) => yarislar.get(kimlik) || (() => { throw new S.Hata("yaris_yok", "Yarış bulunamadı"); })();
const temizle = (r) => r.yarismacilar.forEach((y) => y.zamanlayicilar.forEach(clearTimeout));

S.ekle({
  "oturum.gonder": (p, onceki) => {
    const m = /^@yaris(?:\s+([\s\S]*))?$/i.exec((p.metin || "").trim());
    if (!m) return onceki(p);
    const govde = (m[1] || "").trim();
    const lm = /^([a-z0-9-]+(?:\s*[,+]\s*[a-z0-9-]+)+)\s+([\s\S]+)$/i.exec(govde);
    const modeller = lm ? lm[1].split(/[\s,+]+/).filter(Boolean) : null;
    const gorev = lm ? lm[2] : govde;
    const o = S.oturumlar.get(p.oturum);
    try {
      const r = baslat(p.oturum, modeller, gorev);
      return { durum: "islendi", yaris: r.kimlik };
    } catch (e) {
      const ev = { tur: "hata", mesaj: e.message, hata_turu: "diger" };
      o?.olaylar.push({ zaman: simdi(), ...ev });
      S.olay("oturum.olay", { oturum: p.oturum, olay: ev });
      return { durum: "islendi", hata: e.kod, mesaj: e.message };
    }
  },
  "yaris.baslat": (p) => {
    kaydet("yaris.baslat", p);
    const r = baslat(p.oturum, p.modeller, p.gorev);
    return { kimlik: r.kimlik, modeller: r.yarismacilar.map((y) => y.model), mod: "tam" };
  },
  "yaris.sec": (p) => {
    kaydet("yaris.sec", p);
    const r = al(p.kimlik);
    if (r.durum !== "secim") throw new S.Hata("secim_yok", "Bu yarış seçim beklemiyor");
    const y = r.yarismacilar.find((x) => x.sira === p.sira);
    if (!y?.farklar?.length) throw new S.Hata("yama_yok", "Bu yarışmacının uygulanacak değişikliği yok");
    if (r.catisma && !r.denendi) {
      r.denendi = true;
      r.uyari = "yama ana klasöre temiz uygulanamıyor: ana klasör yarış başladıktan sonra değişti; çakışan dosyalar: src/vergi.js. Ana klasöre dokunulmadı.";
      yayin(r);
      throw new S.Hata("uygulanamadi", r.uyari);
    }
    r.durum = "secildi"; r.kazanan = p.sira; r.uygulama = "temiz"; r.uyari = null;
    yayin(r);
    return { durum: "secildi", kazanan: p.sira, uygulama: "temiz" };
  },
  "yaris.at": (p) => {
    kaydet("yaris.at", p);
    const r = al(p.kimlik);
    if (["secildi", "atildi"].includes(r.durum)) return { durum: r.durum };
    temizle(r);
    for (const y of r.yarismacilar) if (!sonDurum(y)) { y.durum = "durduruldu"; y.neden = "Yarış atıldı"; }
    r.durum = "atildi"; r.uyari = null;
    yayin(r);
    return { durum: "atildi" };
  },
  "yaris.durdur": (p) => {
    kaydet("yaris.durdur", p);
    const r = al(p.kimlik);
    const y = r.yarismacilar.find((x) => x.sira === p.sira);
    if (!y) throw new S.Hata("yarismaci_yok", "Yarışmacı bulunamadı");
    if (sonDurum(y)) return { durum: y.durum };
    y.zamanlayicilar.forEach(clearTimeout);
    y.durum = "durduruldu"; y.neden = "Kullanıcı durdurdu"; y.sure = Math.round((simdi() - y.baslangic) * 10) / 10;
    hepsiBittiMi(r);
    yayin(r);
    return { durum: "durduruldu" };
  },
  "yaris.fark": (p) => {
    kaydet("yaris.fark", p);
    const y = al(p.kimlik).yarismacilar.find((x) => x.sira === p.sira);
    if (!y) throw new S.Hata("yarismaci_yok", "Yarışmacı bulunamadı");
    return (y.farklar || []).map((f) => ({ ...f, kesildi: false }));
  },
  "yaris.durum": (p) => olay(al(p.kimlik)),
  "yaris.liste": ({ oturum }) => [...yarislar.values()].filter((r) => r.ana === oturum).map(olay),
});
}
