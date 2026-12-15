// Skill'ler ekranı: Beyin kasasındaki kurulu skill'ler + uygulamayla gelen isteğe bağlı paketler (kur / güncelle).
// Kasa yoksa hata penceresi yok: boş durum + "Kasa bağla". Yavaş çağrılar düğmeyi kilitler (bekleyen).
import { h, bosalt, ikon, tost, hataTost, bekleyen, onayla } from "../temel.js";
import { istek } from "../servis.js";
import { isci, klasorSec } from "../api.js";
import { ekranKaydet } from "./kayit.js";

const ISTEMCI_AD = { agents: "Agents", claude: "Claude", kiro: "Kiro" };
const GOSTERILEN_DOSYA = 8;

const boyutMetni = (b) => (b == null ? "" : b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(b < 10240 ? 1 : 0)} KB` : `${(b / 1048576).toFixed(1)} MB`);

function bosDurum(yenile) {
  const bagla = h("button#skiller-kasa-bagla.dugme.birincil", { type: "button", on: { click: async () => {
    try {
      const yol = await klasorSec();
      if (!yol) return;
      await bekleyen(bagla, async () => {
        await isci(["ayar", "--kasa", yol]);
        tost("Kasa kaydedildi", yol);
        await yenile();
      });
    } catch (e) { hataTost(e, "Kasa bağlanamadı"); }
  } } }, ikon("klasor"), "Kasa bağla");
  return h("div#skiller-bos.skiller-bos",
    h("div.skiller-bos-ikon", ikon("skill")),
    h("h2", "Beyin kasası bağlı değil"),
    h("p", "Skill'ler Beyin kasasında tutulur. Kasayı bağlayınca kurulu skill'leri burada görür, uygulamayla gelen paketleri kurabilirsiniz."),
    h("p.soluk", "Kasa olmadan da çalışabilirsiniz: yerel bellek ve kurallar işin klasöründe kalır."),
    bagla);
}

function istemciRozetleri(liste) {
  return h("div.skiller-istemciler", (liste || []).map((i) => h("span.rozet.cerceve", { title: `${ISTEMCI_AD[i] || i} skill klasöründe kurulu` }, ISTEMCI_AD[i] || i)));
}

function kuruluKart(s, guncellemeVar) {
  return h("li.skiller-kart", { dataset: { skill: s.ad } },
    h("div.skiller-kart-ust",
      h("span.skiller-ad", s.ad),
      guncellemeVar ? h("span.rozet.uyari", "Güncelleme var") : null),
    h("p.skiller-aciklama", s.aciklama || "Açıklama yok."),
    istemciRozetleri(s.istemciler));
}

function paketSatiri(p, { kur, guncelle }) {
  const eylem = [];
  if (p.kurulu) eylem.push(h("span.rozet.iyi", ikon("uygula"), "Kurulu"));
  if (!p.kurulu) {
    const d = h("button.dugme.birincil.kucuk", { type: "button", dataset: { eylem: "kur" }, on: { click: () => kur(p, d) } }, "Kur");
    eylem.push(d);
  } else if (p.guncelleme) {
    const d = h("button.dugme.kucuk", { type: "button", dataset: { eylem: "guncelle" }, on: { click: () => guncelle(p, d) } }, ikon("yenile"), "Güncelle");
    eylem.unshift(h("span.rozet.uyari", "Güncelleme var"));
    eylem.push(d);
  }
  return h("li.skiller-paket", { dataset: { paket: p.ad } },
    h("div.skiller-paket-metin",
      h("span.skiller-ad", p.ad),
      h("p.skiller-aciklama", p.aciklama || "Açıklama yok.")),
    h("div.skiller-paket-eylem", eylem));
}

let birakici = null;

function ciz(kok) {
  birakici?.();
  let birakildi = false;
  const sayfa = h("div.sayfa.skiller");
  const govde = h("div.skiller-govde", h("div.yukleniyor", h("span.donen"), "Skill'ler okunuyor…"));
  kok.append(sayfa);
  const yenileDugme = h("button#skiller-yenile.dugme.sade.kucuk", { type: "button", title: "Listeyi yenile", on: { click: () => bekleyen(yenileDugme, yenile) } }, ikon("yenile"), "Yenile");
  sayfa.append(
    h("div.skiller-ust",
      h("p.skiller-giris", "Skill'ler, modellerin ihtiyaç duyduğunda yüklediği hazır bilgi ve yöntem paketleridir. Kurulu olanlar Claude Code, Codex ve Antigravity için aynı kasadan paylaşılır."),
      yenileDugme),
    govde);

  async function yenile() {
    let veri;
    try { veri = await istek("skill.liste"); }
    catch (e) {
      if (birakildi) return;
      bosalt(govde, h("div.uyari-not.kirmizi", ikon("bilgi"), e.message || "Skill'ler okunamadı."),
        h("div", h("button.dugme.kucuk", { type: "button", on: { click: () => bekleyen(null, yenile) } }, "Tekrar dene")));
      return;
    }
    if (birakildi) return;
    if (!veri?.kasa) { bosalt(govde, bosDurum(yenile)); yenileDugme.hidden = true; return; }
    yenileDugme.hidden = false;
    const guncellenecek = new Set((veri.paketler || []).filter((p) => p.guncelleme).map((p) => p.ad));
    const kurulu = veri.kurulu || [];
    const paketler = veri.paketler || [];
    bosalt(govde,
      h("section#skiller-kurulu.skiller-bolum",
        h("div.bolum-baslik", h("h2", "Kurulu"), h("span.ek", String(kurulu.length)), h("span.sag.soluk.kirp", { title: veri.kasa }, veri.kasa)),
        kurulu.length
          ? h("ul.skiller-izgara", kurulu.map((s) => kuruluKart(s, guncellenecek.has(s.ad))))
          : h("p.skiller-yok", "Kasada henüz skill yok. Aşağıdaki paketlerden kurabilirsiniz.")),
      h("section#skiller-paketler.skiller-bolum",
        h("div.bolum-baslik", h("h2", "İsteğe bağlı paketler"), h("span.ek", "uygulamayla gelir")),
        paketler.length
          ? h("ul.skiller-paketler", paketler.map((p) => paketSatiri(p, { kur, guncelle })))
          : h("p.skiller-yok", "Bu sürümle gelen isteğe bağlı paket yok.")));
  }

  async function kur(p, dugme) {
    await bekleyen(dugme, async () => {
      let plan;
      try { plan = await istek("skill.plan", { paket: p.ad }); }
      catch (e) { hataTost(e, "Paket incelenemedi"); return; }
      const o = plan.ozet || {};
      if (!o.kurulabilir) {
        hataTost(new Error(o.ad_alinmis ? "Bu skill zaten kurulu." : "Paket kurulabilir değil: " + (o.bulgular || []).join(", ")), "Kurulamaz");
        return;
      }
      const dosyalar = plan.dosyalar || [];
      const liste = dosyalar.slice(0, GOSTERILEN_DOSYA).map((d) => `${d.yol}${d.boyut != null ? "  (" + boyutMetni(d.boyut) + ")" : ""}${d.calistirilabilir ? "  — çalıştırılabilir" : ""}`);
      if (dosyalar.length > GOSTERILEN_DOSYA) liste.push(`… ve ${dosyalar.length - GOSTERILEN_DOSYA} dosya daha`);
      const uyari = (o.calistirilabilir || []).length ? ` Paket çalıştırılabilir betik içeriyor (${o.calistirilabilir.join(", ")}); modeller bunu izninizle çalıştırabilir.` : "";
      const tamam = await onayla({
        baslik: `${p.ad} kurulsun mu?`,
        metin: `${o.dosya_sayisi ?? dosyalar.length} dosya (${boyutMetni(o.bayt)}) kasadaki Agents, Claude ve Kiro skill klasörlerine kopyalanır.${uyari}`,
        liste, tamam: "Kur" });
      if (!tamam) return;
      try {
        const s = await istek("skill.kur", { paket: p.ad, onay: true });
        tost(`${p.ad} kuruldu`, s.cakisma?.length ? `${s.cakisma.length} çakışma var; Beyin'i kontrol edin.` : "Skill modellerin kullanımına açıldı.");
      } catch (e) { hataTost(e, "Kurulamadı"); }
      await yenile();
    });
  }

  async function guncelle(p, dugme) {
    await bekleyen(dugme, async () => {
      const tamam = await onayla({
        baslik: `${p.ad} güncellensin mi?`,
        metin: "Paketteki yeni sürüm kurulu skill'in üstüne yazılır. Eski kopya kasadaki yedek klasörüne alınır; elle yaptığınız değişiklikler orada kalır.",
        tamam: "Güncelle" });
      if (!tamam) return;
      try {
        const s = await istek("skill.guncelle", { ad: p.ad });
        tost(`${p.ad} güncellendi`, s.cakisma?.length ? `${s.cakisma.length} çakışma var; Beyin'i kontrol edin.` : "Eski kopya yedeklendi.");
      } catch (e) { hataTost(e, "Güncellenemedi"); }
      await yenile();
    });
  }

  birakici = () => { birakildi = true; };
  yenile();
}

ekranKaydet({ ad: "skiller", baslik: "Skill'ler", menu: "Skill'ler", ikon: "skill", bolum: "genel", sira: 30, ciz, birak: () => { birakici?.(); birakici = null; } });
