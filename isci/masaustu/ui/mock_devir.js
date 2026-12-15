// Devir noktası eki için sahte servis uzantısı. Gerçek servisle aynı sözleşme: sağlayıcı değişince (oturum.model ya da
// yedek.karar kabulü) önce `devir` "hazirlaniyor" yayınlanır (günlüğe yazılmaz), sonra "hazir" devir olayı ve
// `devir` kimliğini taşıyan model_gecisi günlüğe yazılır. `devir.oku` / `devir.liste` kaydedilen notları verir.
// window.__DEVIR_GECIKME (ms, varsayılan 0) hazırlanma süresi.
const S = window.sahteServis;
if (S && typeof S.ekle === "function") {   // gerçek servis köprüsünde dokunma

const ADLAR = { claude: "Claude Code", codex: "Codex", agy: "Antigravity", opencode: "OpenCode" };
const kayitlar = new Map(); // oturum -> [{devir, markdown}]
const zamanSn = () => Math.round(Date.now()) / 1000;
const yaz = (o, ev) => { o.olaylar.push({ zaman: zamanSn(), ...ev }); S.olay("oturum.olay", { oturum: o.kimlik, olay: ev }); };
let sayac = 0;

function noktaKur(o, onceki, yeni, neden) {
  const mesajlar = o.olaylar.filter((e) => e.tur === "kullanici" || (e.tur === "metin" && e.asama === "yanit"));
  const kullanici = mesajlar.filter((e) => e.tur === "kullanici").map((e) => e.metin);
  let ayrilis = -1;
  o.olaylar.forEach((e, i) => { if (e.tur === "model_gecisi" && e.onceki === yeni) ayrilis = i; });
  const sonra = ayrilis >= 0 ? o.olaylar.slice(ayrilis + 1).filter((e) => e.tur === "kullanici") : [];
  const kimlik = "dv-" + (0x10000000 + ++sayac).toString(16);
  const md = [
    `# Devir noktası: ${ADLAR[onceki] || onceki} → ${ADLAR[yeni] || yeni}`, "",
    `- Neden: ${neden === "yedek" ? "yedek model (kota/hata)" : "kullanıcı"}`, "- Çalışma klasörü: /Users/ornek/kod/fatura-api", "",
    "## Hedef", kullanici[0] || "(belirtilmemiş)", "", "## Son istek", kullanici[kullanici.length - 1] || "(yok)", "",
    "## Model özeti", "Giriş sayfası yazıldı; form doğrulaması eklendi. Testler ve hata iletileri kaldı.", "",
    "## Yapılanlar", "- [yaz] index.html yazıldı (index.html)", "- [komut] npm test", "",
    "## Dosyaların güncel durumu", "- `M` index.html", "- `??` stil.css", "",
    "## Açık işler", "- [ ] Testleri yaz (in_progress)", "- [ ] Hata iletilerini Türkçeleştir (pending)",
    ...(ayrilis >= 0 ? ["", `## ${ADLAR[yeni] || yeni} ayrıldıktan sonra yapılanlar`, ...sonra.map((e) => `- Kullanıcı: ${e.metin}`)] : []),
  ].join("\n") + "\n";
  const devir = { kimlik, oturum: o.kimlik, zaman: zamanSn(), onceki, yeni, neden, ozet_kaynagi: "model", geri_donus: ayrilis >= 0 ? {} : null };
  if (!kayitlar.has(o.kimlik)) kayitlar.set(o.kimlik, []);
  kayitlar.get(o.kimlik).push({ devir, markdown: md });
  return {
    kimlik,
    olay: { tur: "devir", kimlik, durum: "hazir", onceki, yeni, neden, ozet_kaynagi: "model", ozet_hatasi: null,
      dosya_sayisi: 2, acik_is_sayisi: 2, geri_donus: ayrilis >= 0, onizleme: md },
  };
}

S.ekle({
  "oturum.model": (p, onceki) => {
    const o = S.oturumlar.get(p.oturum);
    const eski = o?.model;
    const sonuc = onceki(p);
    if (o && eski && o.model !== eski) {
      const n = noktaKur(o, eski, o.model, "kullanici");
      S.olay("oturum.olay", { oturum: o.kimlik, olay: { tur: "devir", kimlik: n.kimlik, durum: "hazirlaniyor", onceki: eski, yeni: o.model, neden: "kullanici" } });
      const bitir = () => {
        yaz(o, n.olay);
        yaz(o, { tur: "model_gecisi", onceki: eski, yeni: n.olay.yeni, neden: "kullanici", devir: n.kimlik });
      };
      // Gerçek serviste olaylar yanıttan önce gelir; gecikme yalnız testte "hazırlanıyor" durumunu görmek için.
      if (window.__DEVIR_GECIKME) setTimeout(bitir, window.__DEVIR_GECIKME); else bitir();
    }
    return sonuc;
  },
  "yedek.karar": (p, onceki) => {
    const o = S.oturumlar.get(p.oturum);
    const eski = o?.model;
    const sonuc = onceki(p);
    if (o && eski && o.model !== eski) {
      // mock_yedek model_gecisi'ni yazdı: devir olayını onun önüne yerleştir, kimliği geçişe ekle
      const n = noktaKur(o, eski, o.model, "yedek");
      const i = o.olaylar.findLastIndex((e) => e.tur === "model_gecisi");
      if (i >= 0) { o.olaylar[i].devir = n.kimlik; o.olaylar.splice(i, 0, { zaman: zamanSn(), ...n.olay }); }
      S.olay("oturum.olay", { oturum: o.kimlik, olay: n.olay });
    }
    return sonuc;
  },
  "devir.liste": ({ oturum }) => (kayitlar.get(oturum) || []).map((k) => k.devir),
  "devir.oku": ({ oturum, kimlik }) => {
    const k = (kayitlar.get(oturum) || []).find((x) => x.devir.kimlik === kimlik);
    if (!k) throw new S.Hata("devir_yok", "Devir noktası bulunamadı");
    return k;
  },
});
}
