// Entegrasyon: her istemciye (Claude Code, Codex, Antigravity) İşçi MCP sunucusunu bağla, ajanları alt ajan olarak aktar.
import { h, bosalt, ikon, ISCILER, ISCI_ADLARI, isciCip, tost, hataTost, bekleyen, onayla, parcali, panoyaKopyala, tabanAd } from "./temel.js";
import { isci, cliKur } from "./api.js";
import { S } from "./durum.js";

function ciz(kok) {
  const sayfa = h("div.sayfa");
  kok.append(sayfa);
  sayfa.append(
    h("div.aciklama-serit",
      h("div.kart", h("h3", "Yerel alt ajan"),
        h("p", "Ajan, aktarıldığı istemcinin kendi modeliyle çalışır. Claude Code'daki isci-kod-inceleyici işi Claude'un kendisi yapar.")),
      h("div.kart", h("h3", "Vekil alt ajan"),
        h("p", "Ajan işi İşçi üzerinden atandığı başka modele devreder. Claude Code'da isci-uygulayici'yi seçersiniz, değişikliği Codex (Astra) yapar."))),
    h("div.istemci-izgara", ISCI_ADLARI.map(istemciKarti)),
    terminalKarti());
}

function istemciKarti(istemci) {
  const ad = ISCILER[istemci].ad;
  // MCP
  const mcpYer = h("div", h("div.yukleniyor", h("span.donen"), "Önizleme hazırlanıyor…"));
  let mcpVeri = null;
  const mcpOku = async () => {
    try {
      const { veri } = await isci(["mcp-kur", "--istemci", istemci]);
      mcpVeri = veri;
      bosalt(mcpYer,
        h("div.yol-satir", { title: veri.dosya }, veri.dosya || ""),
        h("details", h("summary", { style: "cursor:default;color:var(--murekkep-2)" }, "Yazılacak ayarı göster"),
          h("pre.kod-onizleme", { style: "margin-top:8px" }, veri.metin || "")));
    } catch (e) {
      bosalt(mcpYer, h("div.uyari-not.kirmizi", ikon("bilgi"), e.message));
    }
  };
  const bagla = h("button.dugme.birincil.kucuk", { on: { click: async () => {
    if (!await onayla({ baslik: `${ad} bağlansın mı?`, metin: `İşçi MCP sunucusu ${mcpVeri?.dosya ? tabanAd(mcpVeri.dosya) : "istemcinin ayar dosyası"} içine eklenecek. Dosya önce yedeklenir, mevcut ayarlar korunur.`, tamam: "Bağla" })) return;
    await bekleyen(bagla, async () => {
      try {
        const { veri } = await isci(["mcp-kur", "--istemci", istemci, "--yaz"], { basarisizKabul: false });
        tost(`${ad} bağlandı`, veri.yazildi === false ? "Dosya zaten güncel." : `${veri.dosya || "Ayar"} güncellendi. İstemciyi yeniden başlatın.`);
        mcpDurum.textContent = "Bağlandı";
        mcpDurum.className = "rozet iyi";
        mcpDurum.hidden = false;
      } catch (e) { hataTost(e, `${ad} bağlanamadı`); }
    });
  } } }, ikon("bag"), "Bağla");
  const mcpDurum = h("span.rozet.cerceve", { hidden: true });

  // Ajan aktarma
  let bicim = "oto";
  const aktarYer = h("div", h("div.yukleniyor", h("span.donen"), "Liste hazırlanıyor…"));
  const aktarOku = async () => {
    try {
      const { veri } = await isci(["ajan", "aktar", "--istemci", istemci, "--bicim", bicim]);
      const dosyalar = (veri.dosyalar || []).filter((d) => d.istemci === istemci);
      const vekil = dosyalar.filter((d) => d.bicim === "vekil").length;
      bosalt(aktarYer,
        h("div.form-alt", { style: "font-size:12px" }, h("span.ikincil", `${dosyalar.length} ajan`),
          h("span.soluk", `${dosyalar.length - vekil} yerel, ${vekil} vekil`)),
        dosyalar.length ? h("ul.aktar-listesi", dosyalar.map((d) => h("li", { title: d.yol },
          h("span.ad", d.ad), h(`span.rozet${d.bicim === "vekil" ? ".cerceve" : ""}`, d.bicim === "vekil" ? "vekil" : "yerel"),
          d.bicim === "vekil" ? isciCip(d.hedef_isci) : null)))
          : h("p.soluk", "Aktarılacak ajan yok."),
        dosyalar[0] ? h("div.yol-satir", { title: dosyalar[0].yol }, dosyalar[0].yol.replace(/[^\\/]+$/, "")) : null);
    } catch (e) {
      bosalt(aktarYer, h("div.uyari-not.kirmizi", ikon("bilgi"), e.message));
    }
  };
  const bicimSec = parcali([["oto", "Otomatik"], ["yerel", "Hepsi yerel"], ["vekil", "Hepsi vekil"]], "oto", (b) => { bicim = b; aktarOku(); });
  const aktar = h("button.dugme.birincil.kucuk", { on: { click: async () => {
    if (!await onayla({ baslik: `Ajanlar ${ad}'ya aktarılsın mı?`, metin: "Her ajan için istemcinin alt ajan klasörüne bir dosya yazılır. Elle değiştirdiğiniz dosyalara dokunulmaz.", tamam: "Aktar" })) return;
    await bekleyen(aktar, async () => {
      try {
        const { kod, veri } = await isci(["ajan", "aktar", "--istemci", istemci, "--bicim", bicim, "--yaz"]);
        const d = veri.dosyalar || [];
        const atlanan = d.filter((x) => String(x.durum).startsWith("atlandi"));
        tost(`${d.length - atlanan.length} ajan aktarıldı`, atlanan.length ? `${atlanan.length} dosya elle değiştirildiği için atlandı.` : `${ad} yeniden başlatılınca görünür.`, kod === 0 ? "iyi" : "uyari");
      } catch (e) { hataTost(e, "Aktarılamadı"); }
    });
  } } }, "Ajanları aktar");
  const kaldir = h("button.dugme.kucuk.tehlike", { on: { click: async () => {
    if (!await onayla({ baslik: `Aktarılan ajanlar ${ad}'dan kaldırılsın mı?`, metin: "Yalnız İşçi'nin yazdığı ve değiştirilmemiş dosyalar silinir.", tamam: "Kaldır", tehlike: true })) return;
    await bekleyen(kaldir, async () => {
      try {
        const { veri } = await isci(["ajan", "aktar", "--istemci", istemci, "--kaldir"], { basarisizKabul: false });
        const s = veri.kaldirilan || [];
        const silinen = s.filter((x) => x.durum === "silindi").length;
        tost(silinen ? `${silinen} ajan kaldırıldı` : "Kaldırılacak ajan yok", s.length > silinen ? `${s.length - silinen} dosya elle değiştirildiği için kaldı.` : null);
      } catch (e) { hataTost(e, "Kaldırılamadı"); }
    });
  } } }, "Kaldır");

  mcpOku();
  aktarOku();
  return h(`section.kart.istemci-kart.${istemci}-renk`,
    h("div.kart-baslik", h("h3", ad), h("div.sag", h("span.soluk", ISCILER[istemci].firma))),
    h("div.istemci-bolum",
      h("div.satir", h("h4", "MCP sunucusu"), h("span", { style: "margin-left:auto" }, mcpDurum)),
      h("p.ikincil", { style: "font-size:12px" }, `${ad} işleri İşçi'ye bu sunucuyla devreder ve sonuçlarını okur.`),
      mcpYer,
      h("div.satir", bagla, h("button.dugme.sade.kucuk", { on: { click: () => mcpVeri?.metin && panoyaKopyala(mcpVeri.metin, "Ayar kopyalandı") } }, ikon("kopya"), "Kopyala"))),
    h("div.istemci-bolum",
      h("h4", "Alt ajanlar"),
      h("div", bicimSec),
      aktarYer,
      h("div.satir", aktar, kaldir)));
}

function terminalKarti() {
  const o = S.ortam || {};
  const durum = h("span", o.cli_kurulu ? h("span.rozet.iyi", "Kurulu") : h("span.rozet.cerceve", "Kurulu değil"));
  const yol = h("div.yol-satir", o.cli_yolu || "");
  const not = h("p.ikincil", { style: "font-size:12px" });
  const kur = h("button.dugme.kucuk", { on: { click: () => bekleyen(kur, async () => {
    try {
      const r = await cliKur();
      bosalt(durum, h("span.rozet.iyi", "Kurulu"));
      yol.textContent = r.yol || "";
      not.textContent = r.not || "";
      tost("Terminal komutu kuruldu", r.yol);
    } catch (e) { hataTost(e, "Kurulamadı"); }
  }) } }, ikon("terminal"), o.cli_kurulu ? "Yeniden kur" : "Terminal komutunu kur");
  return h("section.kart", { style: "margin-top:14px" },
    h("div.kart-baslik", h("h3", "Terminal komutu"), h("div.sag", durum)),
    h("div.kart-ic", { style: "display:grid;gap:8px" },
      h("p.ikincil", "isci komutunu terminalden ve istemcilerin vekil ajanlarından çağırmak için PATH'e ekler. Uygulamayla gelen Python betiğini kullanır."),
      yol, not, h("div", kur)));
}

export default { ad: "entegrasyon", baslik: "Entegrasyon", ikon: "bag", ciz };
