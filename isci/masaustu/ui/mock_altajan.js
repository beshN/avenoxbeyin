// Alt ajan için sahte servis uzantısı: "@model görev" kısayolu, altajan.* yöntemleri, alt oturum akışı.
// Gerçek servisin davranışını taklit eder: sonuç Onaylı/Plan'da kullanıcı "al" diyene kadar ana modele verilmez.
// Deneme ipuçları (görev metninde): "(elle)" alt ajan kendiliğinden bitmez (olayı __test.olay ile verin),
// "(onay)" alt ajan bir komut için onay ister, "(yazan)" değişiklik özeti üretir. Doğrulama kapısı (ek_dogrulama):
// "(dogrula)" kapı geçer, "(dogrulanmaz)" kapı iki düzeltme turundan sonra da geçmez; diğerleri "doğrulama yok".
// Gerçek servise bağlı testlerde (gercek_servis.mjs) sahteServis bir taşıyıcıdır, `ekle` yoktur: uzantı kurulmaz.
const S = window.sahteServis;
if (typeof S?.ekle === "function") kur(S);

function kur(S) {
const rastgele = () => Math.random().toString(16).slice(2, 12).padEnd(10, "0");
const simdi = () => Date.now() / 1000;

const AJANLAR = [
  ["arastirmaci", "Araştırmacı", "Kod tabanı hakkında kanıta dayalı bir soruyu cevaplar.", "read-only", ["agy", "claude", "codex"]],
  ["arayuz-gelistirici", "Arayüz Geliştirici", "Bir arayüz bileşenini ya da ekranı uygular ve doğrular.", "workspace-write", ["claude", "codex", "agy"]],
  ["dokumantasyon-yazari", "Dokümantasyon Yazarı", "README, rehber ve API belgelerini yazar ya da günceller.", "workspace-write", ["claude", "codex", "agy"]],
  ["guvenlik-denetcisi", "Güvenlik Denetçisi", "Değişiklikleri güvenlik açısından inceler.", "read-only", ["claude", "codex", "agy"]],
  ["hata-ayiklayici", "Hata Ayıklayıcı", "Bir hatanın kök nedenini bulur ve düzeltir.", "workspace-write", ["codex", "claude", "agy"]],
  ["kod-inceleyici", "Kod İnceleyici", "Bir diff ya da dalı doğruluk açısından inceler.", "read-only", ["claude", "codex", "agy"]],
  ["performans-analisti", "Performans Analisti", "Yavaşlığın nedenini ölçerek bulur.", "read-only", ["codex", "claude", "agy"]],
  ["planlayici", "Planlayıcı", "Bir işi adım adım uygulanabilir plana böler.", "read-only", ["claude", "agy", "codex"]],
  ["surum-hazirlayici", "Sürüm Hazırlayıcı", "Sürüm notlarını ve sürüm numarasını hazırlar.", "workspace-write", ["codex", "claude", "agy"]],
  ["test-yazari", "Test Yazarı", "Eksik kapsamı bulur ve testleri yazar.", "workspace-write", ["codex", "claude", "agy"]],
  ["uygulayici", "Uygulayıcı", "Verilen görevi uygular ve testlerle doğrular.", "workspace-write", ["codex", "claude", "agy"]],
  ["yeniden-duzenleyici", "Yeniden Düzenleyici", "Davranışı değiştirmeden kodu sadeleştirir.", "workspace-write", ["claude", "codex", "agy"]],
].map(([ad, baslik, aciklama, kip, isci]) => ({ ad, baslik, aciklama, kip, salt_okur: kip === "read-only", isci, worktree: kip === "workspace-write" }));

const kayitlar = new Map();   // kimlik -> { ana, alt, olay (son alt_ajan olayı), mod, zamanlayicilar }
const altlar = new Set();      // alt oturum kimlikleri (oturum.liste'den gizlenir)
window.__altajanCagrilari = [];
const kaydet = (yontem, p) => window.__altajanCagrilari.push({ yontem, ...p });

function yaz(oturum, ev, { sakla = true } = {}) {
  const o = S.oturumlar.get(oturum);
  if (o && sakla) o.olaylar.push({ zaman: simdi(), ...ev });
  S.olay("oturum.olay", { oturum, olay: ev });
}
function ajanOlay(k, durum, ek = {}, sakla = true) {
  const ev = { tur: "alt_ajan", kimlik: k.kimlik, durum, model: k.model, gorev: k.gorev.slice(0, 300), ajan: k.ajan, oturum: k.alt,
    adim: null, baslangic: k.baslangic, sure: null, sonuc: null, neden: null, mod: k.mod, salt_okur: k.salt_okur,
    onay_gerekli: false, degisiklik: null, ...ek };
  yaz(k.ana, ev, { sakla });
  return ev;
}
const sirala = (k, adimlar) => {
  let t = 0;
  for (const [gecikme, fn] of adimlar) { t += gecikme; k.zamanlayicilar.push(setTimeout(fn, t)); }
};

function baslat(ana, modelAd, gorev, ajanAd) {
  const anaO = S.oturumlar.get(ana);
  if (!anaO) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
  const ajan = ajanAd ? AJANLAR.find((a) => a.ad === ajanAd) : null;
  const model = modelAd === "gemini" ? "agy" : modelAd === "hizli" ? "opencode" : modelAd || ajan?.isci[0] || "claude";
  const is = S.isler.find((i) => i.kimlik === anaO.is);
  if (is && !is.izinli_modeller.includes(model)) throw new S.Hata("model_izinsiz", `${model} bu işte izinli değil.`);
  const salt = !!ajan?.salt_okur;
  const mod = salt || anaO.mod === "plan" ? "plan" : anaO.mod;
  const kimlik = "a-" + rastgele();
  const altKimlik = "o-" + rastgele();
  const k = { kimlik, ana, alt: altKimlik, model, gorev, ajan: ajan?.ad || null, mod, salt_okur: salt, baslangic: simdi(), zamanlayicilar: [], son: "basladi" };
  kayitlar.set(kimlik, k);
  S.oturumlar.set(altKimlik, { kimlik: altKimlik, is: anaO.is, model, mod, baslik: "Alt ajan", olusturma: new Date().toISOString(), durum: "calisiyor",
    model_oturumu: null, olaylar: [], kuyruk: [], turde: true, zamanlayicilar: [], bekleyenOnay: null, acik: true });
  altlar.add(altKimlik);
  ajanOlay(k, "basladi", { oturum: null });
  const alt = (ev, sakla) => yaz(altKimlik, ev, { sakla });
  const bitir = () => {
    const sonuc = `**${model}** görevi tamamladı.\n\n- README.md ve ilgili dosyalar incelendi\n- Bulgular: 2 küçük iyileştirme önerisi\n\nAyrıntı için ilgili dosyalara bakın.`;
    alt({ tur: "metin", metin: sonuc, asama: "yanit" });
    alt({ tur: "tur_bitti", durum: "tamam" });
    biti(k, sonuc);
  };
  k.bitir = bitir;
  if (/\(elle\)/.test(gorev)) { k.zamanlayicilar.push(setTimeout(() => ajanOlay(k, "basladi", { oturum: altKimlik }), 60)); return k; }
  sirala(k, [
    [60, () => ajanOlay(k, "basladi", { oturum: altKimlik })],
    [300, () => { alt({ tur: "arac", kimlik: "c1", ad: "oku", ozet: "README.md okunuyor", durum: "basladi", dosyalar: ["README.md"] });
      ajanOlay(k, "adim", { adim: "README.md okunuyor", oturum: altKimlik }, false); }],
    [500, () => alt({ tur: "arac", kimlik: "c1", ad: "oku", ozet: "README.md okunuyor", durum: "bitti", dosyalar: ["README.md"] })],
    ...(/\(onay\)/.test(gorev) ? [[300, () => {
      const o = S.oturumlar.get(altKimlik);
      o.bekleyenOnay = { kimlik: "on-" + rastgele(), cevap: null };
      alt({ tur: "onay_iste", kimlik: o.bekleyenOnay.kimlik, ad: "komut", ozet: "npm test", ayrinti: { command: "npm test" }, komut: "npm test",
        secenekler: ["izin", "oturum_boyu", "red"] });
      ajanOlay(k, "adim", { adim: "Onay bekliyor: npm test", oturum: altKimlik }, false);
    }]] : [
      [300, () => { alt({ tur: "metin_parca", metin: "Bulguları " }, false); alt({ tur: "metin_parca", metin: "derliyorum… " }, false); }],
      [900, bitir],
    ]),
  ]);
  return k;
}

// Sahte doğrulama kapısı: gerçek servis gibi "adim" olaylarında "dogrulaniyor", bitti olayında son kanıt.
const KAPI = "npm test";
const kanit = (gecti, i) => ({ komut: KAPI, tur: "test", cikis: gecti ? 0 : 1, gecti, sure: 1.4 + i, zaman_asimi: false, iptal: false,
  cikti: gecti ? "> proje@1.0.0 test\n> node --test\n\n# tests 12\n# pass 12\n# fail 0"
    : `> proje@1.0.0 test\n> node --test\n\nnot ok 3 - toplam() negatif sayıda\n  AssertionError: 4 !== -4\n<img src=x onerror=alert(1)>\n# tests 12\n# pass 11\n# fail 1`,
});
function dogrulamaSonu(k) {
  if (/\(dogrula\)/.test(k.gorev)) {
    return { durum: "dogrulandi", deneme: 0, kontroller: [kanit(true, 0)], ozet: `doğrulandı: ${KAPI} çıkış 0` };
  }
  if (/\(dogrulanmaz\)/.test(k.gorev)) {
    return { durum: "dogrulanmadi", deneme: 2, kontroller: [kanit(false, 2)], ozet: `doğrulanmadı: ${KAPI} çıkış 1` };
  }
  return { durum: "yok", deneme: 0, kontroller: [], neden: "çalıştırılabilir kontrol bulunamadı", ozet: "doğrulama yok (çalıştırılabilir kontrol bulunamadı)" };
}
function biti(k, sonuc) {
  if (/\(dogrula(nmaz)?\)/.test(k.gorev) && !k.dogrulandi) {
    // Kapı koşuyor; geçmezse kanıt aynı alt ajana döner (2 düzeltme turu), sonra son kanıtla teslim edilir.
    k.dogrulandi = true;
    const basarisiz = /\(dogrulanmaz\)/.test(k.gorev);
    const adimlar = [[0, 0]];
    if (basarisiz) adimlar.push([1, 1], [2, 2]);
    let t = 0;
    for (const [deneme, i] of adimlar) {
      k.zamanlayicilar.push(setTimeout(() => ajanOlay(k, "adim", { oturum: k.alt, adim: "Doğrulanıyor: " + KAPI,
        dogrulama: { durum: "dogrulaniyor", deneme, kontroller: [], komutlar: [KAPI], duzeltme: deneme > 0, ozet: "doğrulanıyor" } }, false), t));
      t += 400;
      if (basarisiz && i < 2) {
        k.zamanlayicilar.push(setTimeout(() => ajanOlay(k, "adim", { oturum: k.alt,
          adim: `Doğrulama geçmedi; alt ajandan düzeltme isteniyor (${deneme + 1}/2)`,
          dogrulama: { durum: "dogrulaniyor", deneme: deneme + 1, kontroller: [], komutlar: [KAPI], duzeltme: true, ozet: "doğrulanıyor" } }, false), t));
        t += 400;
      }
    }
    k.zamanlayicilar.push(setTimeout(() => biti(k, sonuc), t));
    return;
  }
  const otonom = k.mod === "otonom";
  const degisiklik = /\(yazan\)/.test(k.gorev) ? " README.md | 4 ++--\n yeni.txt   | 1 +\n 2 files changed, 3 insertions(+), 2 deletions(-)" : null;
  const sure = Math.round((simdi() - k.baslangic) * 10) / 10;
  k.sonuc = sonuc; k.degisiklik = degisiklik;
  k.son = otonom ? "alindi" : "onay_bekliyor";
  k.dogrulama = dogrulamaSonu(k);
  ajanOlay(k, "bitti", { sonuc, degisiklik, sure, onay_gerekli: !otonom, oturum: k.alt, dogrulama: k.dogrulama });
  if (otonom) ajanOlay(k, "alindi", { sonuc, degisiklik, oturum: k.alt, dogrulama: k.dogrulama });
}

// Test köprüsü: "(elle)" başlatılan alt ajanı verilen sonuçla bitirir (sunucudaki tamamlanma yolunun aynısı).
window.__altajanMock = { bitir: (kimlik, sonuc) => { const k = kayitlar.get(kimlik); if (k) biti(k, sonuc); } };

S.ekle({
  "oturum.liste": (p, onceki) => onceki(p).filter((m) => !altlar.has(m.kimlik)),
  "oturum.gonder": (p, onceki) => {
    const m = /^@([a-z0-9][a-z0-9-]*)\s+([\s\S]+)$/.exec((p.metin || "").trim());
    if (m) {
      const ad = m[1];
      const model = ["claude", "codex", "gemini", "agy", "opencode", "hizli"].includes(ad) ? ad : null;
      const ajan = !model && AJANLAR.find((a) => a.ad === ad) ? ad : null;
      if (model || ajan) {
        const k = baslat(p.oturum, model, m[2].trim(), ajan);
        return { durum: "islendi", alt_ajan: k.kimlik };
      }
    }
    return onceki(p);
  },
  "onay.ver": (p, onceki) => {
    kaydet("onay.ver", p);
    if (!altlar.has(p.oturum)) return onceki(p);
    const o = S.oturumlar.get(p.oturum);
    const b = o.bekleyenOnay;
    if (!b || b.kimlik !== p.onay || b.cevap) return { durum: "zaten_cevaplandi" };
    b.cevap = p.karar;
    o.olaylar.push({ zaman: simdi(), tur: "onay_cevap", kimlik: p.onay, karar: p.karar });
    const k = [...kayitlar.values()].find((x) => x.alt === p.oturum);
    setTimeout(() => k?.bitir?.(), 150);
    return { durum: "gonderildi" };
  },
  "altajan.baslat": (p) => {
    kaydet("altajan.baslat", p);
    const k = baslat(p.oturum, p.model, p.gorev, p.ajan);
    return { kimlik: k.kimlik, oturum: k.alt };
  },
  "altajan.durdur": (p) => {
    kaydet("altajan.durdur", p);
    const k = kayitlar.get(p.kimlik);
    if (!k) throw new S.Hata("altajan_yok", "Alt ajan bulunamadı");
    if (k.son !== "basladi") return { durum: k.son };
    k.zamanlayicilar.forEach(clearTimeout);
    k.son = "durduruldu";
    yaz(k.alt, { tur: "tur_bitti", durum: "durduruldu" });
    ajanOlay(k, "durduruldu", { oturum: k.alt });
    return { durum: "durduruldu" };
  },
  "altajan.karar": (p) => {
    kaydet("altajan.karar", p);
    const k = kayitlar.get(p.kimlik);
    if (!k) throw new S.Hata("altajan_yok", "Alt ajan bulunamadı");
    if (k.son !== "onay_bekliyor") throw new S.Hata("karar_yok", "Bu alt ajan karar beklemiyor");
    if (p.karar === "al") {
      if (/\(catisma\)/.test(k.gorev) && !k.denendi) {
        k.denendi = true;
        ajanOlay(k, "hata", { neden: "yama ana klasöre temiz uygulanamıyor; çakışan dosyalar: README.md", sonuc: k.sonuc, degisiklik: k.degisiklik, onay_gerekli: true, oturum: k.alt });
        throw new S.Hata("uygulanamadi", "yama ana klasöre temiz uygulanamıyor; çakışan dosyalar: README.md");
      }
      k.son = "alindi";
      ajanOlay(k, "alindi", { sonuc: k.sonuc, degisiklik: k.degisiklik, oturum: k.alt });
      return { durum: "alindi" };
    }
    k.son = "reddedildi";
    ajanOlay(k, "reddedildi", { neden: p.neden || null, sonuc: k.sonuc, degisiklik: k.degisiklik, oturum: k.alt });
    return { durum: "reddedildi" };
  },
  "altajan.liste": ({ oturum }) => {
    const sonuc = new Map();
    for (const e of S.oturumlar.get(oturum)?.olaylar || []) {
      if (e.tur !== "alt_ajan") continue;
      const r = sonuc.get(e.kimlik) || {};
      for (const [a, v] of Object.entries(e)) if (v != null) r[a] = v;
      sonuc.set(e.kimlik, r);
    }
    return [...sonuc.values()].map((r) => ({ ...r, durum: kayitlar.get(r.kimlik)?.son === "basladi" ? "calisiyor" : kayitlar.get(r.kimlik)?.son || "yarida" }));
  },
  "altajan.ajanlar": () => AJANLAR.map((a) => ({ ...a })),
});
}
