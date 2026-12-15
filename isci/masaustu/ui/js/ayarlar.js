// Ayarlar: varsayılan işçi, işçi başına model, ortam bilgisi, kısayollar.
import { h, bosalt, ikon, ISCILER, ISCI_ADLARI, isciCip, tost, hataTost, bekleyen, parcali, kisayolMetni } from "./temel.js";
import { isci, klasorAc } from "./api.js";
import { S, yukle, abone, kuruluMu } from "./durum.js";

let birakFn = [];

function ciz(kok) {
  const sayfa = h("div.sayfa", { style: "max-width:920px" });
  kok.append(sayfa);
  const goster = () => bosalt(sayfa, isciAyarlari(), ortamKarti(), kisayolKarti());
  goster();
  birakFn.push(abone((ad) => { if (ad === "ayar" || ad === "kontrol") goster(); }));
  yukle("ayar", { zorla: true, sessiz: true }).catch(() => {});
}

function isciAyarlari() {
  const varsayilan = S.ayar?.varsayilan_arac || S.kontrol?.varsayilan_isci || "codex";
  const sec = parcali(ISCI_ADLARI.map((x) => [x, ISCILER[x].ad]), varsayilan, async (x) => {
    try {
      await isci(["ayar", "--arac", x, "--varsayilan"], { basarisizKabul: false });
      tost("Varsayılan işçi", `${ISCILER[x].ad} artık varsayılan.`);
      await Promise.allSettled([yukle("ayar", { zorla: true }), yukle("kontrol", { zorla: true })]);
    } catch (e) { hataTost(e, "Kaydedilemedi"); }
  });
  return h("section.kart",
    h("div.kart-baslik", h("h2", "İşçiler")),
    h("div.ayar-listesi",
      h("div.ayar-satir", h("div.ad", h("strong", "Varsayılan işçi"), h("span", "İşçi seçilmeyen ve ataması olmayan işler bununla başlar.")), h("div.deger", sec)),
      ISCI_ADLARI.map(modelSatiri)));
}

function modelSatiri(arac) {
  const kayitli = S.ayar?.modeller?.[arac] || "";
  const liste = S.kontrol?.araclar?.[arac]?.modeller || [];
  const id = `model-${arac}`;
  const girdi = h("input.girdi.mono", { type: "text", value: kayitli, placeholder: "Aracın varsayılanı", list: id, spellcheck: "false", "aria-label": ISCILER[arac].ad + " modeli" });
  const kaydet = h("button.dugme", { on: { click: () => bekleyen(kaydet, async () => {
    try {
      await isci(["ayar", "--arac", arac, "--model", girdi.value.trim()], { basarisizKabul: false });
      tost("Model kaydedildi", girdi.value.trim() ? `${ISCILER[arac].ad}: ${girdi.value.trim()}` : `${ISCILER[arac].ad} aracın varsayılanını kullanacak.`);
      await yukle("ayar", { zorla: true });
    } catch (e) { hataTost(e, "Model kaydedilemedi"); }
  }) } }, "Kaydet");
  girdi.addEventListener("keydown", (e) => { if (e.key === "Enter") kaydet.click(); });
  const kurulu = !S.kontrol || kuruluMu(arac);
  return h("div.ayar-satir",
    h("div.ad", isciCip(arac), h("span", kurulu ? (liste.length ? `${liste.length} model listelendi` : "Model listesi yok; adı elle yazın.") : "Kurulu değil")),
    h("div.deger", girdi, h("datalist", { id }, liste.map((m) => h("option", { value: m }))), kaydet));
}

function ortamKarti() {
  const o = S.ortam || {};
  const satir = (ad, deger, ek) => h("div.ayar-satir", h("div.ad", h("strong", ad)), h("div.deger", deger, ek));
  const mono = (v) => v ? h("span.mono.kirp", { title: v }, v) : h("span.soluk", "—");
  const KAYNAK = { paket: "Uygulamayla gelen", sistem: "Sistemdeki", ayar: "Ayarla gösterilen" };
  const kayit = S.kontrol?.kayit_dizini;
  return h("section.kart", { style: "margin-top:16px" },
    h("div.kart-baslik", h("h2", "Ortam")),
    h("div.ayar-listesi",
      satir("Uygulama sürümü", o.surum || "—", S.kontrol?.surum ? h("span.soluk", `isci ${S.kontrol.surum}`) : null),
      satir("Python", mono(o.python), o.python_surum ? h("span.rozet", o.python_surum) : null),
      satir("isci betiği", mono(o.betik), o.kaynak ? h("span.rozet.cerceve", KAYNAK[o.kaynak] || o.kaynak) : null),
      satir("Terminal komutu", o.cli_kurulu ? mono(o.cli_yolu) : h("span.soluk", "Kurulu değil; Entegrasyon ekranından kurun.")),
      satir("İş kayıtları", mono(kayit), kayit ? h("button.dugme.kucuk.sade", { on: { click: async () => {
        try { await klasorAc(kayit); } catch (e) { hataTost(e, "Klasör açılamadı"); }
      } } }, ikon("klasor"), "Aç") : null),
      satir("Tema", h("span.ikincil", "Sistem görünümünü izler (açık / koyu)."))));
}

function kisayolKarti() {
  const k = (t) => h("kbd", kisayolMetni(t));
  return h("section.kart", { style: "margin-top:16px" },
    h("div.kart-baslik", h("h2", "Klavye kısayolları")),
    h("div.kisayol-tablo",
      k("1"), "Sohbetler", k("2"), "Dosyalar", k("3"), "İşler (arka plan)", k("4"), "Ajanlar", k("5"), "Entegrasyon", k("6"), "Ayarlar",
      k("K"), "Ajan çalıştır paleti", k("Enter"), "Formu gönder (görev alanındayken)", h("kbd", "Esc"), "Pencereyi kapat"));
}

export default {
  ad: "ayarlar", baslik: "Ayarlar", ikon: "ayar",
  ciz,
  birak() { birakFn.forEach((f) => f()); birakFn = []; },
};
