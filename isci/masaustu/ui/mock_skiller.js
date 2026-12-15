// Faz 2 eki: Skill'ler ekranı için sahte servis uzantısı (kasa, kurulu skill'ler, extras paketleri).
// Test yöntemi: __test.skill_kasa {acik}. Kasa bağla (isci ayar --kasa) kasayı açar.
const sw = window.sahteServis;
if (typeof sw?.ekle === "function") {
  const Hata = sw.Hata;
  let kasa = "/Users/ornek/Beyin";
  const kurulu = [
    { ad: "beyin", aciklama: "Beyin kasasını okur ve yazar: notlar, bellek, görevler ve oturum kayıtları.", istemciler: ["agents", "claude", "kiro"], kaynak: null },
    { ad: "beyin-doktor", aciklama: "Kasa sağlığını denetler; kırık bağlantıları, eski durumu ve eksik dizin dosyalarını bulur.", istemciler: ["agents", "claude", "kiro"], kaynak: null },
    { ad: "beyin-guncelle", aciklama: "Beyin sürümünü denetler ve güncellemeyi önizleyerek uygular.", istemciler: ["agents", "claude", "kiro"], kaynak: null },
    { ad: "veri-cek", aciklama: "Bir bağlantıdan ya da dosyadan veriyi kasaya kaynak notu olarak alır.", istemciler: ["agents", "claude"], kaynak: null },
    { ad: "ruya", aciklama: "Gece oturumlarından kısa bir rüya günlüğü çıkarır; sabah notuna ekler.", istemciler: ["agents", "claude", "kiro"], kaynak: "paket" },
  ];
  const paketler = [
    { ad: "ruya", aciklama: "Gece oturumlarından kısa bir rüya günlüğü çıkarır; sabah notuna ekler.", kurulu: true, guncelleme: true },
    { ad: "video-motoru", aciklama: "Senaryodan sahne sahne video üretir: ses, altyazı, geçişler ve son kurgu.", kurulu: false, guncelleme: false },
    { ad: "gorsel-tasarim", aciklama: "Kapak, afiş ve sosyal medya görselleri için şablonlu tasarım akışı.", kurulu: false, guncelleme: false },
    { ad: "kapak-uretimi", aciklama: "Video başlığından birkaç kapak seçeneği üretir ve en okunaklısını önerir.", kurulu: false, guncelleme: false },
    { ad: "threejs-motoru", aciklama: "Three.js sahnelerini komut satırından oluşturur ve kareleri görüntüye döker.", kurulu: false, guncelleme: false },
  ];
  const bul = (ad) => paketler.find((p) => p.ad === ad);
  const kasaGerekli = () => { if (!kasa) throw new Hata("kasa_yok", "Beyin kasası bağlı değil."); };
  const paketAl = (ad) => { const p = typeof ad === "string" && /^[a-z0-9-]+$/.test(ad) && bul(ad); if (!p) throw new Hata("paket_yok", "Paket bulunamadı."); return p; };
  const gecmis = [];

  sw.ekle({
    "skill.liste": () => (kasa
      ? { kasa, kurulu: structuredClone(kurulu), paketler: structuredClone(paketler) }
      : { kasa: null, kurulu: [], paketler: [] }),
    "skill.plan": ({ paket }) => {
      kasaGerekli(); const p = paketAl(paket);
      const calisan = p.ad === "video-motoru" ? ["on-kontrol.py"] : [];
      const dosyalar = [{ yol: "SKILL.md", boyut: 10752 }, { yol: "README.md", boyut: 2419 }, { yol: "REFERANS.md", boyut: 3637 },
        { yol: "KURULUM.md", boyut: 4330 }, ...calisan.map((y) => ({ yol: y, boyut: 10817, calistirilabilir: true })),
        { yol: "sablonlar/Araclar.md", boyut: 856 }, { yol: "sablonlar/Dersler.md", boyut: 305 }];
      return { ozet: { ad: p.ad, kurulabilir: !p.kurulu, ad_alinmis: p.kurulu, duzen: "single_skill", dosya_sayisi: dosyalar.length,
        bayt: dosyalar.reduce((t, d) => t + d.boyut, 0), calistirilabilir: calisan, bulgular: calisan.length ? ["executable"] : [],
        yazilacak: [".agents/skills/" + p.ad + "/", ".claude/skills/" + p.ad + "/", ".kiro/skills/" + p.ad + "/"] }, dosyalar };
    },
    "skill.kur": ({ paket, onay }) => {
      if (onay !== true) throw new Hata("onay_yok", "Kurulum için kullanıcı onayı gerekir.");
      kasaGerekli(); const p = paketAl(paket);
      if (p.kurulu) throw new Hata("zaten_kurulu", "Bu skill zaten kurulu; güncelleme için Güncelle'yi kullanın.");
      p.kurulu = true;
      kurulu.push({ ad: p.ad, aciklama: p.aciklama, istemciler: ["agents", "claude", "kiro"], kaynak: "paket" });
      gecmis.push({ yontem: "skill.kur", paket });
      return { ad: p.ad, kuruldu: true, cakisma: [] };
    },
    "skill.guncelle": ({ ad }) => {
      kasaGerekli(); const p = paketAl(ad);
      if (!p.kurulu) throw new Hata("kurulu_degil", "Skill kurulu değil; önce Kur'u kullanın.");
      p.guncelleme = false;
      gecmis.push({ yontem: "skill.guncelle", ad });
      return { ad: p.ad, guncellendi: true, cakisma: [], yedek: p.ad + "-guncelleme-20261215-090000" };
    },
    "__test.skill_kasa": ({ acik }) => { kasa = acik ? "/Users/ornek/Beyin" : null; return null; },
    "__test.skill_gecmis": () => structuredClone(gecmis),
  });

  // "Kasa bağla" (isci ayar --kasa YOL) kasayı açar.
  const tauri = window.__TAURI__?.core;
  if (tauri) {
    const asil = tauri.invoke;
    tauri.invoke = (komut, veri) => {
      if (komut === "isci" && (veri?.args || []).includes("--kasa")) kasa = (veri.args[veri.args.indexOf("--kasa") + 1]) || "/Users/ornek/Beyin";
      return asil(komut, veri);
    };
  }
}
