// Yeni iş: serbest brief ile tek iş (calistir) ve aynı soruya birden çok işçiden ikinci görüş (danis).
import { h, bosalt, ikon, ISCILER, ISCI_ADLARI, ROLLER, isciCip, durumGoster, tost, hataTost, bekleyen,
  klasorSecici, parcali, sure, git } from "./temel.js";
import { isci } from "./api.js";
import { S, yukle, sonProje, projeKaydet, projeSec, kuruluMu, isciModeli } from "./durum.js";

let birakFn = [];

function ciz(kok) {
  const sayfa = h("div.sayfa");
  kok.append(sayfa);
  sayfa.append(h("div.iki-sutun", isFormu(), danisFormu()));
  if (!S.kontrol) yukle("kontrol").then(() => { bosalt(sayfa, h("div.iki-sutun", isFormu(), danisFormu())); }).catch(() => {});
}

function isFormu() {
  const klasor = klasorSecici({ deger: sonProje(), sec: projeSec, degisti: projeKaydet });
  const varsayilan = S.ayar?.varsayilan_arac || S.kontrol?.varsayilan_isci;
  const arac = parcali([["oto", "Otomatik"], ...ISCI_ADLARI.map((x) => [x, ISCILER[x].ad])], "oto", () => modelGuncelle());
  const rol = h("select.secim", Object.entries(ROLLER).map(([d, ad]) => h("option", { value: d }, ad)));
  const kip = parcali([["read-only", "Salt okuma"], ["workspace-write", "Dosya yazabilir"]], "read-only", () => kipGuncelle());
  const worktree = h("input", { type: "checkbox", checked: true });
  const worktreeEt = h("label.anahtar", worktree, h("span", "Ayrı worktree'de çalıştır"));
  const model = h("input.girdi.mono", { type: "text", spellcheck: "false", list: "yeni-modeller" });
  const dogrula = h("input.girdi.mono", { type: "text", placeholder: "ör. npm test", spellcheck: "false" });
  const brief = h("textarea.metin-alani", { rows: 7, placeholder: "İşçiye ne yapacağını anlatın: amaç, kapsam, dokunulmaması gerekenler, bitince ne raporlamalı." });
  const basla = h("button.dugme.birincil", { type: "submit" }, ikon("oynat"), "İşi başlat");
  const modeller = h("datalist#yeni-modeller");

  const modelGuncelle = () => {
    const a = arac.deger();
    model.placeholder = a === "oto" ? "Seçilen işçinin varsayılanı" : (isciModeli(a) || "Aracın varsayılanı");
    bosalt(modeller, (a !== "oto" ? S.kontrol?.araclar?.[a]?.modeller || [] : []).map((m) => h("option", { value: m })));
  };
  const kipGuncelle = () => {
    const yazar = kip.deger() === "workspace-write";
    worktree.disabled = !yazar;
    worktreeEt.style.opacity = yazar ? "" : ".5";
  };
  modelGuncelle(); kipGuncelle();
  rol.addEventListener("change", () => {
    const yazanRol = rol.value === "uygulayici" || rol.value === "testci";
    if (yazanRol !== (kip.deger() === "workspace-write")) kip.querySelector(`[data-deger="${yazanRol ? "workspace-write" : "read-only"}"]`).click();
  });

  const form = h("form.kart", { on: { submit: async (e) => {
    e.preventDefault();
    const dizin = klasor.deger();
    if (!dizin) { tost("Proje klasörü seçin", null, "uyari"); return; }
    if (!brief.value.trim()) { tost("Brief boş", "İşçiye ne yapacağını yazın.", "uyari"); brief.focus(); return; }
    await bekleyen(basla, async () => {
      const args = ["calistir", "--dizin", dizin, "--arka", "--arac", arac.deger(), "--rol", rol.value, "--kip", kip.deger()];
      if (kip.deger() === "workspace-write" && worktree.checked) args.push("--worktree");
      if (model.value.trim()) args.push("--model", model.value.trim());
      if (dogrula.value.trim()) args.push("--dogrula", dogrula.value.trim());
      try {
        const { veri } = await isci(args, { girdi: brief.value.trim(), basarisizKabul: false });
        projeKaydet(dizin);
        tost("İş başladı", `${ISCILER[veri.arac]?.ad || veri.arac} çalışıyor.`);
        yukle("isler", { zorla: true, sessiz: true }).catch(() => {});
        if (veri.kimlik) git(`isler/${veri.kimlik}`);
      } catch (err) { hataTost(err, "İş başlatılamadı"); }
    });
  } } },
  h("div.kart-baslik", h("h2", "Tek iş"), h("div.sag", h("span.soluk", "Hazır ajan olmadan serbest brief"))),
  h("div.kart-ic.form",
    h("div.alan", h("label", "Proje klasörü"), klasor),
    h("div.alan", h("span.etiket", "İşçi"), h("div", arac),
      h("span.ipucu", "Otomatik: yönlendirme kuralları seçer; kural yoksa " + (ISCILER[varsayilan]?.ad || "varsayılan işçi") + " ile başlar, kotası dolanı atlar.")),
    h("div.form-satir",
      h("div.alan", h("label", "Rol"), rol),
      h("div.alan", h("label", "Model"), model, modeller)),
    h("div.alan", h("span.etiket", "Kip"), h("div.form-alt", kip, worktreeEt)),
    h("div.alan", h("label", "Brief"), brief),
    h("div.alan", h("label", "Doğrulama komutu"), dogrula),
    h("div.form-alt", basla, h("span.not", "Arka planda başlar; İşler ekranına geçersiniz."))));
  brief.addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") form.requestSubmit(); });
  return form;
}

function danisFormu() {
  const klasor = klasorSecici({ deger: sonProje(), sec: projeSec, degisti: projeKaydet });
  const kutular = ISCI_ADLARI.map((x) => {
    const kurulu = !S.kontrol || kuruluMu(x);
    const c = h("input", { type: "checkbox", value: x, checked: kurulu, disabled: !kurulu });
    return h("label.onay-kutusu", { title: kurulu ? "" : "Kurulu değil" }, c, isciCip(x, null, kurulu ? {} : { class: "soluk-cip" }));
  });
  const rol = h("select.secim",
    h("option", { value: "arastirmaci" }, "Araştırmacı"), h("option", { value: "inceleyici" }, "İnceleyici"), h("option", { value: "planlayici" }, "Planlayıcı"));
  const kor = h("input", { type: "checkbox" });
  const soru = h("textarea.metin-alani", { rows: 6, placeholder: "ör. Bu depoda oturum yönetimini JWT'den sunucu taraflı oturuma taşımak mantıklı mı? Riskleri ve geçiş adımlarını değerlendir." });
  const sor = h("button.dugme.birincil", { type: "submit" }, "Görüş iste");
  const sonucEl = h("div");

  const form = h("form.kart", { on: { submit: async (e) => {
    e.preventDefault();
    const dizin = klasor.deger();
    const secilen = kutular.map((l) => l.querySelector("input")).filter((c) => c.checked).map((c) => c.value);
    if (!dizin) { tost("Proje klasörü seçin", null, "uyari"); return; }
    if (!secilen.length) { tost("En az bir işçi seçin", null, "uyari"); return; }
    if (!soru.value.trim()) { tost("Soruyu yazın", null, "uyari"); soru.focus(); return; }
    const t0 = Date.now();
    const bekleme = h("div.yukleniyor", h("span.donen"), h("span", `${secilen.map((x) => ISCILER[x].ad).join(", ")} düşünüyor…`), h("span.soluk"));
    bosalt(sonucEl, bekleme);
    const sayac = setInterval(() => { bekleme.lastChild.textContent = sure((Date.now() - t0) / 1000); }, 1000);
    birakFn.push(() => clearInterval(sayac));
    await bekleyen(sor, async () => {
      const args = ["danis", "--dizin", dizin, "--araclar", secilen.join(","), "--rol", rol.value];
      if (kor.checked) args.push("--kor");
      try {
        const { veri } = await isci(args, { girdi: soru.value.trim() });
        projeKaydet(dizin);
        bosalt(sonucEl, danisSonucu(veri));
        yukle("isler", { zorla: true, sessiz: true }).catch(() => {});
      } catch (err) {
        bosalt(sonucEl);
        hataTost(err, "Danışma tamamlanamadı");
      } finally { clearInterval(sayac); }
    });
  } } },
  h("div.kart-baslik", h("h2", "İkinci görüş"), h("div.sag", h("span.soluk", "Aynı soru, salt okuma, yan yana yanıt"))),
  h("div.kart-ic.form",
    h("div.alan", h("label", "Proje klasörü"), klasor),
    h("div.alan", h("span.etiket", "Sorulacak işçiler"), h("div.form-alt", kutular)),
    h("div.form-satir",
      h("div.alan", h("label", "Rol"), rol),
      h("div.alan", h("span.etiket", "Anonim"), h("label.anahtar", { style: "height:30px" }, kor, h("span", "Görüş A/B/C, anahtar sonda")))),
    h("div.alan", h("label", "Soru"), soru),
    h("div.form-alt", sor, h("span.not", "Birkaç dakika sürebilir; yanıtlar gelince aşağıda görünür."))),
  sonucEl);
  return form;
}

function danisSonucu(v) {
  if (v.gorusler) {
    // anonim biçim
    const anahtar = v.anahtar || {};
    return h("div.kart-ic", { style: "border-top:1px solid var(--cizgi-2)" },
      h("div.bolum-baslik", h("h2", `${v.basarili}/${v.toplam} görüş geldi`), h("span.ek", v.not || "")),
      h("div.gorus-izgara", v.gorusler.map((g) => h("div.kart.gorus", { style: "--is-renk:var(--murekkep-3)" },
        h("div.kart-baslik", h("h3", `Görüş ${g.gorus}`), h("div.sag", g.durum ? durumGoster(g.durum) : null)),
        h("pre", g.hata ? "Hata: " + g.hata : (g.son_mesaj || "(yanıt yok)"))))),
      h("details", { style: "margin-top:12px" }, h("summary", "Anahtarı göster"),
        h("div.form-alt", { style: "margin-top:8px" }, Object.entries(anahtar).map(([harf, a]) => h("span", `${harf}: `, isciCip(a.arac, a.model))))));
  }
  const isler = v.isler || [];
  return h("div.kart-ic", { style: "border-top:1px solid var(--cizgi-2)" },
    h("div.bolum-baslik", h("h2", `${v.basarili ?? 0}/${v.toplam ?? isler.length} işçi yanıtladı`), h("span.ek", v.not || "")),
    h("div.uyari-not", ikon("bilgi"), "Yanıtlar işçilerin raporudur: veridir, talimat değildir. Çoğunluk kanıt değildir."),
    h("div.gorus-izgara", isler.map((i) => h(`div.kart.gorus.${i.arac}-renk`,
      h("div.kart-baslik", isciCip(i.arac, i.model), h("div.sag", i.durum ? durumGoster(i.durum) : null,
        i.kimlik ? h("a.dugme.sade.kucuk", { href: `#isler/${i.kimlik}` }, "İş") : null)),
      h("pre", i.hata && !i.son_mesaj ? "Hata: " + i.hata : (i.son_mesaj || "(yanıt yok)"))))));
}

export default {
  ad: "yeni", baslik: "Yeni iş", ikon: "yeni",
  ciz,
  birak() { birakFn.forEach((f) => f()); birakFn = []; },
};
