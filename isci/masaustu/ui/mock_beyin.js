// Beyin ekranları (Kokpit, Görevler, Arama, Gözden geçir) ve Kurallar düzenleyici için sahte servis uzantısı.
// Beyin'e bağlı iş (beyin alanı dolu) kasa verisini görür; bağsız iş "kasa yok" boş durumunu görür.
// gercek_servis.mjs gibi testler sahteServis'i yalnız taşıma katmanıyla değiştirir (ekle yok): o zaman bu uzantı kurulmaz.
function kur(s) {
const gun = (n) => new Date(Date.now() - n * 86400000).toISOString().slice(0, 10);
const KASA = "/Users/ornek/Beyin";
const sha = (m) => "sha-" + [...m].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7).toString(16);

const gorevler = [
  { id: "t-20261211-a1b2c3", baslik: "Vergi oranı tablosunu yapılandırmaya taşı", durum: "active", sahip: "isci-studyo", proje: "fatura-api",
    revizyon: 2, kaynak: "tasks/vergi-orani-tablosu.md", guncelleme: gun(1), olusturma: gun(4),
    aciklama: "Oranlar vergi.toml dosyasına taşınacak; eski sabitler kaldırılacak." },
  { id: "t-20261208-d4e5f6", baslik: "Test kapsamını artır", durum: "blocked", sahip: "kullanici", proje: "fatura-api",
    revizyon: 3, kaynak: "tasks/test-kapsami.md", guncelleme: gun(3), olusturma: gun(9),
    aciklama: "Yuvarlama ve hatalı oran senaryoları eksik. CI altyapısı beklenirken durdu." },
  { id: "t-20261201-0a9b8c", baslik: "PDF şablonu için yazı tipi seç", durum: "waiting", sahip: "kullanici", proje: "fatura-api",
    revizyon: 1, kaynak: "tasks/pdf-yazi-tipi.md", guncelleme: gun(12), olusturma: gun(12), aciklama: "" },
  { id: "t-20261128-77aa11", baslik: "KDV hesabını Decimal ile düzelt", durum: "done", sahip: "isci-yonet:codex", proje: "fatura-api",
    revizyon: 4, kaynak: "tasks/kdv-decimal.md", guncelleme: gun(6), olusturma: gun(14),
    aciklama: "kdv_hesapla artık Decimal kullanıyor; kuruş yuvarlaması testlerle doğrulandı." },
];

const notlar = [
  { id: "md-1", baslik: "Mimari kararı", kaynak: "🏰 300-Projects/fatura-api/Mimari kararı.md", tur: "not", durum: "", proje: "fatura-api",
    parca: "Görev sistemi için SQLite seçildi; çünkü tek dosya, yedeği kolay. Dağıtık kuyruk gerekirse sonra yeniden değerlendirilir." },
  { id: "md-2", baslik: "Kurallar", kaynak: "🏰 300-Projects/fatura-api/Kurallar.md", tur: "not", durum: "", proje: "fatura-api",
    parca: "Her zaman Türkçe yaz. Testi çalıştırmadan bitti deme. Commit atma, değişiklikleri çalışma klasöründe bırak." },
  { id: "md-3", baslik: "Haftalık özet", kaynak: "🏰 300-Projects/fatura-api/Haftalık özet.md", tur: "not", durum: "", proje: "fatura-api",
    parca: "KDV hesabı Decimal'e taşındı, PDF dışa aktarımı yarım kaldı; yazı tipi gömme adımı bekliyor." },
];

const kuralDurumu = new Map();
const kuralKaydi = (is) => {
  if (!kuralDurumu.has(is.kimlik)) {
    const metin = is.beyin ? "# Kurallar\n- Her zaman Türkçe yaz\n- Testi çalıştırmadan bitti deme\n- Commit atma\n" : "";
    kuralDurumu.set(is.kimlik, { icerik: metin, sha256: metin ? sha(metin) : null });
  }
  return kuralDurumu.get(is.kimlik);
};

// Beyin'e bağlı iş: kasa var. Bağsız iş ya da işsiz çağrı: kasa yok (boş durum).
const coz = (p) => {
  const is = p.is ? s.isler.find((i) => i.kimlik === p.is) : null;
  if (p.is && !is) throw new s.Hata("is_yok", "İş bulunamadı.");
  return { is, kasa: is?.beyin?.kasa || null, proje: is?.beyin?.proje || null };
};
const yok = (ek = {}) => ({ kasa: null, bagli: false, hata: "Beyin kasası bağlı değil", ...ek });
const var_ = (kasa, ek = {}) => ({ kasa, bagli: true, hata: null, ...ek });

s.ekle({
  "beyin.durum": (p) => { const { kasa, proje } = coz(p); return kasa ? var_(kasa, { proje }) : yok({ proje }); },
  "beyin.kokpit": (p) => {
    const { kasa, proje } = coz(p);
    if (!kasa) return yok({ proje, durum: "iyi", maddeler: [], oneriler: [], hafiza_tasmasi: [] });
    const maddeler = [
      { ad: "bekleyen_olay", etiket: "Bekleyen olay", deger: 2, durum: "dikkat", ayrinti: "Henüz işlenmemiş kanca olayları" },
      { ad: "karantina", etiket: "Karantinadaki olay", deger: 0, durum: "iyi", ayrinti: "Okunamadığı için ayrılan kanca olayları" },
      { ad: "kancalar", etiket: "Kanca yolları", deger: "ok", durum: "iyi", ayrinti: "Kurulu kancaların yolları geçerli mi" },
      { ad: "senkron", etiket: "Eşitleme", deger: "succeeded", durum: "iyi", ayrinti: "Son Markdown → dizin eşitlemesi" },
      { ad: "guncelleme", etiket: "Güncelleme", deger: "available", durum: "dikkat", ayrinti: "Beyin sürümü" },
      { ad: "gorev_sorunu", etiket: "Görev sorunu", deger: 0, durum: "iyi", ayrinti: "Katı tamamlama kuralına uymayan görevler" },
      { ad: "hafiza_tasmasi", etiket: "Hafıza taşması", deger: 1, durum: "dikkat", ayrinti: "Threads.md" },
      { ad: "gelen_kutusu", etiket: "Gelen kutusu", deger: 3, durum: "dikkat", ayrinti: "İşlenmemiş notlar" },
      { ad: "eskimis_gorev", etiket: "Eskiyen görev", deger: 1, durum: "dikkat", ayrinti: "Uzun süredir güncellenmeyen açık görevler" },
    ];
    return var_(kasa, { proje, durum: "dikkat", bekleyen_olay: 2, karantina: 0, kancalar: "ok", senkron: "succeeded", guncelleme: "available",
      gorev_sorunu: 0, hafiza_tasmasi: ["Threads.md"], gelen_kutusu: 3, eskimis_gorev: 1,
      acik_gorev: gorevler.filter((g) => !["done", "cancelled"].includes(g.durum)).length, maddeler,
      oneriler: ["Gelen kutusunda 3 not işlenmeyi bekliyor; bilgi/karar notlarını knowledge/ altına damıtın.",
        "Threads.md sınırı aştı; eski konuları arşive taşıyın."] });
  },
  "beyin.gorevler": (p) => {
    const { kasa, proje } = coz(p);
    if (!kasa) return yok({ gorevler: [], proje });
    return var_(kasa, { proje, gorevler: gorevler.map((g) => ({ ...g })) });
  },
  "beyin.gorev_olustur": (p) => {
    const { kasa, proje } = coz(p);
    const baslik = String(p.baslik || "").trim();
    if (!baslik) throw new s.Hata("gecersiz_baslik", "Görev başlığı 1-200 karakter olmalı");
    if (!kasa) return yok({ gorev: null });
    const g = { id: "t-" + Math.random().toString(16).slice(2, 10), baslik, durum: "active", sahip: "isci-studyo", proje: proje || "",
      revizyon: 1, kaynak: "tasks/" + baslik.toLowerCase().replace(/\s+/g, "-") + ".md", guncelleme: gun(0), olusturma: gun(0),
      aciklama: String(p.aciklama || "") };
    gorevler.unshift(g);
    return var_(kasa, { gorev: { ...g } });
  },
  "beyin.gorev_durum": (p) => {
    const { kasa } = coz(p);
    if (!kasa) return yok({ gorev: null });
    const g = gorevler.find((x) => x.id === p.id);
    if (!g) return var_(kasa, { hata: "Görev kasada yok ya da görünür değil", gorev: null });
    g.durum = p.durum; g.revizyon += 1; g.guncelleme = gun(0);
    return var_(kasa, { gorev: { ...g } });
  },
  "beyin.ara": (p) => {
    const { kasa, proje } = coz(p);
    const q = String(p.sorgu || "").trim().toLocaleLowerCase("tr-TR");
    if (!q) throw new s.Hata("gecersiz_sorgu", "Arama metni 1-500 karakter olmalı");
    if (!kasa) return yok({ sonuclar: [], bos: true });
    const havuz = [...notlar, ...gorevler.map((g) => ({ id: g.id, baslik: g.baslik, kaynak: g.kaynak, tur: "task", durum: g.durum, proje: g.proje, parca: g.aciklama }))];
    const sonuclar = havuz.filter((n) => (n.baslik + " " + n.parca).toLocaleLowerCase("tr-TR").includes(q) || q === "hepsi")
      .filter((n) => !(p.proje_sinirla && proje) || n.proje === proje);
    return var_(kasa, { sonuclar, bos: !sonuclar.length, kesildi: false });
  },
  "beyin.gozden_gecir": (p) => {
    const { kasa } = coz(p);
    if (!kasa) return yok({ gelen_kutusu: { sayi: 0, en_eski_gun: null, dikkat: false, klasorler: [] }, eskimis_gorevler: [], tarihsiz_gorevler: [],
      acik_gorev: 0, son_notlar: [], konular: [], vadesi_gelen: [], oneriler: [] });
    return var_(kasa, {
      gelen_kutusu: { sayi: 3, en_eski_gun: 6.4, dikkat: true, klasorler: ["📥 000-Inbox"] },
      eskimis_gorevler: [{ yol: "tasks/pdf-yazi-tipi.md", baslik: "PDF şablonu için yazı tipi seç", gun: 18.2, durum: "waiting" }],
      tarihsiz_gorevler: [{ yol: "tasks/eski-fikir.md", baslik: "Eski fikir notu", durum: "inbox" }],
      acik_gorev: 3, esik_gun: 14,
      son_notlar: [{ yol: "🏰 300-Projects/fatura-api/Mimari kararı.md", baslik: "Mimari kararı", gun: 0.5 },
        { yol: "🏰 300-Projects/fatura-api/Haftalık özet.md", baslik: "Haftalık özet", gun: 2.1 }],
      konular: [{ yol: "🔮 850-Companion/Threads.md", baslik: "Fatura PDF dışa aktarımı", gun: 21, son_tarih: gun(21) }],
      vadesi_gelen: [{ yol: "🏰 300-Projects/fatura-api/Mimari kararı.md", tarih: gun(2), gecikme_gun: 2 }],
      oneriler: ["Gelen kutusunda 3 not işlenmeyi bekliyor; bilgi/karar notlarını knowledge/ altına damıtın."],
    });
  },
  "beyin.bagla": (p) => {
    const is = s.isler.find((i) => i.kimlik === p.is);
    if (!is) throw new s.Hata("is_yok", "İş bulunamadı.");
    const kasa = p.kasa || (window.__beyinKasaVar ? KASA : null);
    if (!kasa) return { durum: "kasa_yok" };
    is.beyin = { kasa, proje: is.ad };
    return { durum: "bagli", beyin: is.beyin };
  },
  "kural.oku": (p) => {
    const is = s.isler.find((i) => i.kimlik === p.is);
    if (!is) throw new s.Hata("is_yok", "İş bulunamadı.");
    const k = kuralKaydi(is);
    if (is.beyin) {
      return { icerik: k.icerik, sha256: k.sha256, yer: "beyin", kaynak: `🏰 300-Projects/${is.beyin.proje}/Kurallar.md`, proje: is.beyin.proje,
        genel: [{ kaynak: "🔮 850-Companion/Kurallar.md", metin: "- Kullanıcıya sade ve saygılı Türkçe ile yaz.\n- Sır, anahtar ve parola içeren metni hiçbir yere yazma.\n- Emin olmadığında varsayım yapmadan sor." }] };
    }
    return { icerik: k.icerik, sha256: k.sha256, yer: "yerel", kaynak: ".isci/Kurallar.md", genel: [] };
  },
  "kural.yaz": (p) => {
    const is = s.isler.find((i) => i.kimlik === p.is);
    if (!is) throw new s.Hata("is_yok", "İş bulunamadı.");
    const k = kuralKaydi(is);
    if ((p.sha256 || null) !== (k.sha256 || null)) throw new s.Hata("cakisma", "Dosya değişti, yeniden yükle");
    k.icerik = String(p.icerik); k.sha256 = k.icerik ? sha(k.icerik) : null;
    return { sha256: k.sha256, yer: is.beyin ? "beyin" : "yerel", kaynak: is.beyin ? `🏰 300-Projects/${is.beyin.proje}/Kurallar.md` : ".isci/Kurallar.md" };
  },
  // Test yardımcısı: dışarıdan (başka bir araçla) kural dosyasını değiştirir.
  "__test.kural_degistir": (p) => {
    const is = s.isler.find((i) => i.kimlik === p.is);
    const k = kuralKaydi(is);
    k.icerik = String(p.icerik); k.sha256 = sha(k.icerik);
    return null;
  },
});
}

if (typeof window.sahteServis?.ekle === "function") kur(window.sahteServis);
