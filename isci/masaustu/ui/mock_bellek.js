// Faz 2 eki: bellek için sahte servis uzantısı. Gerçek servisin ek_bellek.py davranışını bellekte taklit eder:
// öneri durumu oturumun olay günlüğünden okunur (kabul/red/geri al olay üretir), sha ile çakışma denetlenir.
// Elle deneme: sohbete "/bellek karar|kural|bilgi <metin>" yazın (Otonom'da karar/bilgi doğrudan yazılır).
// Testler için pencere.__bellekMock: disaridanDegistir, kasaYok.
// Gerçek servis testinde (gercek_servis.mjs) sahteServis yerine köprü vardır: `ekle` yoksa uzantı yüklenmez.
(function () {
const S = window.sahteServis;
if (!S || typeof S.ekle !== "function") return;

const ISKELET = "# Bellek\n\n## Kararlar\n\n## Bilgiler\n";
const BASLIK = { karar: "Kararlar", bilgi: "Bilgiler" };
const sha = (m) => { let h = 5381; for (const c of m) h = ((h << 5) + h + c.codePointAt(0)) | 0; return (h >>> 0).toString(16).padStart(8, "0").repeat(8); };
const tek = (m) => String(m).split(/\s+/).filter(Boolean).join(" ");
const norm = (m) => tek(m).toLocaleLowerCase("tr-TR");

function maddeEkle(icerik, tur, metin) {
  const madde = "- " + tek(metin);
  if (tur === "kural") return (icerik.trim() ? icerik.replace(/\n+$/, "") + "\n" : "# Kurallar\n\n") + madde + "\n";
  const satirlar = icerik.split("\n");
  const bas = satirlar.findIndex((s) => s.trim().toLowerCase() === "## " + BASLIK[tur].toLowerCase());
  if (bas < 0) return icerik.replace(/\n+$/, "") + "\n\n## " + BASLIK[tur] + "\n" + madde + "\n";
  let son = bas + 1;
  while (son < satirlar.length && !/^#{1,2}\s/.test(satirlar[son])) son++;
  let yer = bas + 1;
  for (let i = bas + 1; i < son; i++) if (satirlar[i].trim()) yer = i + 1;
  satirlar.splice(yer, 0, madde);
  return satirlar.join("\n");
}

// iş -> {kasaYok, notlar: Map(kaynak -> {icerik, depo})}; geçmiş: iş -> []
const depolar = new Map();
const gecmis = new Map();
let kasaYok = false;
let sayac = 0;

function depo(isKimlik) {
  if (depolar.has(isKimlik)) return depolar.get(isKimlik);
  const is = S.isler.find((i) => i.kimlik === isKimlik);
  if (!is) throw new S.Hata("is_yok", "İş bulunamadı.");
  const d = { beyin: new Map(), yerel: new Map() };
  if (is.beyin) {
    const k = `projects/${is.beyin.proje}`;
    d.beyin.set(`${k}/Bellek.md`, { depo: "beyin", icerik: "# Bellek\n\n## Kararlar\n- Parasal tutarlar `Decimal` ile hesaplanır, `float` kullanılmaz.\n- Sürümler yalnız pazartesi ve çarşamba günleri yayınlanır.\n\n## Bilgiler\n- Üretim veritabanı Postgres 16; salt okunur kopya raporlama içindir.\n- Fatura numaraları `FTR-YIL-SIRA` biçimindedir.\n" });
    d.beyin.set(`${k}/Kurallar.md`, { depo: "beyin", icerik: "# Kurallar\n\n- Her değişiklikten önce `npm test` çalıştır.\n- Genel API yüzeyini onaysız değiştirme.\n" });
  } else if (is.kimlik === "is-1a2b3c4d") {
    d.yerel.set("bellek/bellek.md", { depo: "yerel", icerik: "# Bellek\n\n## Kararlar\n- Kapak görselleri 16:9 ve en az 1920 piksel genişlikte.\n\n## Bilgiler\n- Kanalın ses tonu samimi ve kısa cümlelerle kurulur.\n" });
  }
  depolar.set(isKimlik, d);
  return d;
}

const gec = (is) => { if (!gecmis.has(is)) gecmis.set(is, []); return gecmis.get(is); };
const gorunen = (d, hedef) => ({ kaynak: hedef, baslik: hedef.split("/").pop().replace(/\.md$/i, ""), boyut: new TextEncoder().encode(d.icerik).length, depo: d.depo });

function secDepo(isKimlik, istenen) {
  const is = S.isler.find((i) => i.kimlik === isKimlik);
  if (!is) throw new S.Hata("is_yok", "İş bulunamadı.");
  const beyinBozuk = !!is.beyin && kasaYok;
  const hedefDepo = istenen || (beyinBozuk ? "yerel" : is.beyin ? "beyin" : "yerel");
  return { is, hedefDepo, beyinBozuk };
}
const kaynakDepo = (isKimlik, hedefDepo) => depo(isKimlik)[hedefDepo];
const notlar = kaynakDepo;

function olayYaz(oturum, ev) {
  const o = S.oturumlar.get(oturum);
  if (!o) return;
  o.olaylar.push({ zaman: Math.round(Date.now()) / 1000, ...ev });
  S.olay("oturum.olay", { oturum, olay: ev });
}
function sonOlay(oturum, kimlik) {
  const o = S.oturumlar.get(oturum);
  if (!o) throw new S.Hata("oturum_yok", "Oturum bulunamadı.");
  const l = o.olaylar.filter((e) => e.tur === "bellek_oneri" && e.kimlik === kimlik);
  return l.at(-1);
}
const kart = (e, durum, ek = {}) => ({ tur: "bellek_oneri", kimlik: e.kimlik, durum, oneri_tur: e.oneri_tur, metin: e.metin, neden: e.neden || "", kaynak: e.kaynak ?? null, geri_al: e.geri_al ?? null, ...ek });

function yaz(isKimlik, oturum, e, metin, durum) {
  const { is, hedefDepo } = secDepo(isKimlik);
  const hedef = e.oneri_tur === "kural"
    ? (is.beyin && !kasaYok ? `projects/${is.beyin.proje}/Kurallar.md` : "Kurallar.md")
    : (is.beyin && !kasaYok ? `projects/${is.beyin.proje}/Bellek.md` : "bellek/bellek.md");
  const hedefler = kaynakDepo(isKimlik, hedefDepo);
  let n = hedefler.get(hedef);
  if (!n) { n = { depo: hedefDepo, icerik: e.oneri_tur === "kural" ? "# Kurallar\n" : ISKELET }; hedefler.set(hedef, n); }
  const onceki = n.icerik;
  n.icerik = maddeEkle(onceki, e.oneri_tur, metin);
  const gid = "g-" + (++sayac).toString(16).padStart(6, "0");
  gec(isKimlik).unshift({ gecmis: gid, zaman: Date.now() / 1000, oturum, oneri: e.kimlik, tur: e.oneri_tur, depo: hedefDepo, kaynak: hedef,
    madde: tek(metin), durum: "yazildi", _onceki: onceki, _sonra: sha(n.icerik) });
  olayYaz(oturum, kart({ ...e, metin }, durum, { kaynak: hedef, geri_al: gid }));
  return { durum, geri_al: gid, kaynak: hedef };
}

S.ekle({
  "bellek.liste": ({ is }) => {
    const { is: kayit, hedefDepo, beyinBozuk } = secDepo(is);
    if (beyinBozuk) {
      return { kaynak: "beyin", hata: "Beyin kasası bulunamadı", notlar: [], beyin_bagli: true,
        yerel: [...notlar(is, "yerel")].map(([k, v]) => gorunen(v, k)) };
    }
    return { kaynak: hedefDepo, notlar: [...notlar(is, hedefDepo)].map(([k, v]) => gorunen(v, k)), beyin_bagli: !!kayit.beyin };
  },
  "bellek.oku": ({ is, kaynak, depo: dp }) => {
    const { hedefDepo } = secDepo(is, dp);
    const n = kaynakDepo(is, hedefDepo).get(kaynak);
    if (!n) throw new S.Hata("kaynak_gecersiz", "Geçersiz not yolu");
    return { kaynak, icerik: n.icerik, sha256: sha(n.icerik), depo: n.depo };
  },
  "bellek.duzenle": ({ is, kaynak, sha256, icerik, depo: dp }) => {
    const { hedefDepo } = secDepo(is, dp);
    const n = kaynakDepo(is, hedefDepo).get(kaynak);
    if (!n) throw new S.Hata("kaynak_gecersiz", "Geçersiz not yolu");
    if (sha(n.icerik) !== sha256) throw new S.Hata("cakisma", "Not başka yerde değişmiş; yeniden okuyun");
    n.icerik = icerik;
    return { sha256: sha(icerik) };
  },
  "bellek.ara": ({ is, sorgu, depo: dp }) => {
    const { hedefDepo } = secDepo(is, dp);
    const sozcuk = norm(sorgu).split(" ").filter(Boolean);
    const sonuc = [];
    for (const [k, n] of kaynakDepo(is, hedefDepo)) {
      n.icerik.split("\n").forEach((s, i) => {
        if (s.trim() && !s.startsWith("#") && sozcuk.some((w) => s.toLocaleLowerCase("tr-TR").includes(w))) sonuc.push({ kaynak: k, satir: i + 1, metin: s.trim(), depo: n.depo });
      });
    }
    return sonuc.slice(0, 10);
  },
  "bellek.gecmis": ({ is }) => gec(is).map(({ _onceki, _sonra, ...g }) => ({ ...g })),
  "bellek.oneri.kabul": ({ oturum, oneri, metin }) => {
    const e = sonOlay(oturum, oneri);
    if (!e || e.durum !== "bekliyor") throw new S.Hata("oneri_yok", "Öneri artık bekleyen durumda değil");
    const is = S.oturumlar.get(oturum).is;
    const yeni = metin == null ? e.metin : tek(metin);
    if (/parola\s*[=:]|sk-[A-Za-z0-9]{20,}/i.test(yeni)) {
      olayYaz(oturum, kart(e, "engellendi", { metin: "" }));
      return { durum: "engellendi" };
    }
    return yaz(is, oturum, e, yeni, "eklendi");
  },
  "bellek.oneri.red": ({ oturum, oneri }) => {
    const e = sonOlay(oturum, oneri);
    if (!e || e.durum !== "bekliyor") throw new S.Hata("oneri_yok", "Öneri artık bekleyen durumda değil");
    olayYaz(oturum, kart(e, "reddedildi"));
    return { durum: "reddedildi" };
  },
  "bellek.geri_al": ({ is, gecmis: gid }) => {
    const g = gec(is).find((x) => x.gecmis === gid);
    if (!g) throw new S.Hata("gecmis_yok", "Geçmiş kaydı bulunamadı");
    if (g.durum !== "yazildi") throw new S.Hata("geri_alinamaz", "Bu madde zaten geri alınmış ya da geri alınamıyor");
    const n = kaynakDepo(is, g.depo).get(g.kaynak);
    if (!n) { g.durum = "geri_alinamaz"; return { durum: "geri_alinamaz", hata: "Not bulunamadı" }; }
    if (sha(n.icerik) !== g._sonra) throw new S.Hata("cakisma", "Not değişmiş; geri alınamadı");
    n.icerik = g._onceki;
    g.durum = "geri_alindi";
    const e = sonOlay(g.oturum, g.oneri);
    if (e) olayYaz(g.oturum, kart(e, "geri_alindi", { geri_al: null }));
    return { durum: "geri_alindi" };
  },
  // Sohbetten model önerisini taklit eder: "/bellek karar Deploy cuma yapılmaz"
  "oturum.gonder": (p, onceki) => {
    const m = /^\/bellek\s+(karar|kural|bilgi)\s+([\s\S]+)$/.exec(p.metin || "");
    if (!m) return onceki(p);
    const o = S.oturumlar.get(p.oturum);
    if (!o) return onceki(p);
    const e = { kimlik: "bo-" + (++sayac).toString(16).padStart(6, "0"), oneri_tur: m[1], metin: tek(m[2]), neden: "" };
    if (/parola\s*[=:]|sk-[A-Za-z0-9]{20,}/i.test(e.metin)) olayYaz(p.oturum, { tur: "bellek_oneri", kimlik: e.kimlik, durum: "engellendi", oneri_tur: e.oneri_tur, metin: "", neden: "", kaynak: null, geri_al: null });
    else if (o.mod === "otonom" && e.oneri_tur !== "kural") yaz(o.is, p.oturum, e, e.metin, "yazildi");
    else olayYaz(p.oturum, kart(e, "bekliyor"));
    return { durum: "islendi" };
  },
});

window.__bellekMock = {
  /** Notu "dışarıdan" değiştirir (sha değişir): çakışma testleri için. */
  disaridanDegistir(is, kaynak, icerik) {
    const dp = depo(is);
    const n = dp.beyin.get(kaynak) || dp.yerel.get(kaynak);
    if (n) n.icerik = icerik;
  },
  kasaYok(v = true) { kasaYok = !!v; },
  not(is, kaynak) { const dp = depo(is); return (dp.beyin.get(kaynak) || dp.yerel.get(kaynak))?.icerik; },
};
})();
