// Ajanlar: hazır/kullanıcı/proje ajanları; ayrıntı, yöntem metni, işçi ataması, çalıştırma formu.
import { h, bosalt, ikon, ISCILER, ISCI_ADLARI, ROLLER, isciCip, kipRozet, ajanBasHarf, mdCiz, tost, hataTost,
  bekleyen, klasorSecici, sure, git } from "./temel.js";
import { isci } from "./api.js";
import { S, yukle, abone, ajanBul, ajanIscisi, kuruluMu, sonProje, projeKaydet, projeSec } from "./durum.js";

let kok, listeEl, ayrintiEl, aramaEl, kipSec;
let secili = null, odakCalistir = false;
let birakFn = [];
const govdeOnbellek = new Map();

const KATMAN = { hazir: "Hazır", kullanici: "Kullanıcı", proje: "Proje" };
const CIKTI = { serbest: "Serbest metin", inceleme: "İnceleme şeması (JSON)" };

function ciz(k, parametre) {
  kok = k;
  aramaEl = h("input.girdi", { type: "search", placeholder: "Ajan ara", "aria-label": "Ajan ara", on: { input: listeCiz } });
  kipSec = h("select.secim", { "aria-label": "Kipe göre süz", on: { change: listeCiz } },
    h("option", { value: "" }, "Tüm kipler"), h("option", { value: "read-only" }, "Salt okuma"), h("option", { value: "workspace-write" }, "Yazar"));
  listeEl = h("div.liste-govde", { role: "listbox", "aria-label": "Ajanlar" });
  ayrintiEl = h("div.ayrinti-sutun");
  kok.append(h("div.bolunmus",
    h("div.liste-sutun", h("div.liste-arac", h("div.ara-kutu", ikon("ara"), aramaEl), h("div.satir", kipSec)), listeEl),
    ayrintiEl));
  birakFn.push(abone((ad) => { if (ad === "ajanlar" || ad === "kontrol") { listeCiz(); if (ad === "ajanlar") ayrintiCiz(false); } }));
  parametreAyarla(parametre);
  if (!S.ajanlar) yukle("ajanlar").catch(() => {});
}

function parametreAyarla(p) {
  const [ad, eylem] = (p || "").split("/");
  odakCalistir = eylem === "calistir";
  secili = ad || secili || null;
  listeCiz();
  ayrintiCiz(true);
}

function listeCiz() {
  if (!listeEl) return;
  if (!S.ajanlar) { bosalt(listeEl, h("div.yukleniyor", h("span.donen"), "Ajanlar yükleniyor…")); return; }
  const q = aramaEl.value.trim().toLocaleLowerCase("tr-TR");
  const kip = kipSec.value;
  const liste = S.ajanlar.filter((a) => (!kip || a.kip === kip) &&
    (!q || [a.ad, a.baslik, a.aciklama, a.temel_rol, ...(a.etiketler || [])].join(" ").toLocaleLowerCase("tr-TR").includes(q)));
  if (!secili && S.ajanlar.length) { secili = S.ajanlar[0].ad; ayrintiCiz(true); }
  const gruplar = {};
  for (const a of liste) (gruplar[a.katman || "hazir"] ||= []).push(a);
  const cocuklar = [];
  for (const katman of ["proje", "kullanici", "hazir"]) {
    if (!gruplar[katman]) continue;
    cocuklar.push(h("div.grup-baslik", `${KATMAN[katman]} ajanlar`, " ", h("span.soluk", String(gruplar[katman].length))));
    for (const a of gruplar[katman]) cocuklar.push(ajanOgesi(a));
  }
  if (!liste.length) cocuklar.push(h("div.bos-durum", h("h3", "Eşleşen ajan yok"), h("p", "Aramayı ya da kip süzgecini değiştirin.")));
  bosalt(listeEl, cocuklar);
}

function ajanOgesi(a) {
  const isciAd = ajanIscisi(a);
  return h("div.ajan-oge", {
    role: "option", tabindex: "0", "aria-selected": String(a.ad === secili),
    on: {
      click: () => git(`ajanlar/${a.ad}`),
      keydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); git(`ajanlar/${a.ad}`); } },
    },
  },
  h(`span.ajan-isaret.renk-${a.renk || "blue"}`, ajanBasHarf(a.baslik)),
  h("div.ust-satir", h("strong.kirp", a.baslik), a.hatalar?.length ? h("span.rozet.hata", "Hatalı") : null),
  h("div.alt-satir", h("span.rozet", ROLLER[a.temel_rol] || a.temel_rol), kipRozet(a.kip),
    isciCip(isciAd, a.atanan_isci ? a.atanan_model : null, { title: a.atanan_isci ? "Atanmış işçi" : "Profil sırasındaki ilk kurulu işçi" })));
}

async function ayrintiCiz(kaydir) {
  if (!ayrintiEl) return;
  const a = ajanBul(secili);
  if (!S.ajanlar) { bosalt(ayrintiEl, h("div.yukleniyor", h("span.donen"), "Yükleniyor…")); return; }
  if (!a) {
    bosalt(ayrintiEl, h("div.bos-durum.orta", h("h3", "Bir ajan seçin"), h("p", "Soldaki listeden bir ajan seçerek yöntemini, ayarlarını ve çalıştırma formunu görün.")));
    return;
  }
  const yontem = h("div", h("div.yukleniyor", h("span.donen"), "Yöntem metni yükleniyor…"));
  const calistirForm = calistirmaFormu(a);
  bosalt(ayrintiEl, h("div.ayrinti",
    h("div.ayrinti-bas",
      h(`span.ajan-isaret.buyuk.renk-${a.renk || "blue"}`, ajanBasHarf(a.baslik)),
      h("div", h("h2", a.baslik),
        h("div.alt", h("span.mono.soluk", a.ad), h("span.rozet", ROLLER[a.temel_rol] || a.temel_rol), kipRozet(a.kip),
          h("span.rozet.cerceve", KATMAN[a.katman] || a.katman)))),
    h("p.aciklama", a.aciklama),
    a.hatalar?.length ? h("div.uyari-not.kirmizi", ikon("bilgi"), h("div", h("strong", "Profilde hata var. "), a.hatalar.join("; "))) : null,
    calistirForm,
    atamaKarti(a),
    ozellikler(a),
    h("section", h("div.bolum-baslik", h("h2", "Yöntem"), h("span.ek", "Ajanın işçiye verdiği talimat")), yontem)));
  if (kaydir) ayrintiEl.scrollTop = 0;
  if (odakCalistir) { calistirForm.querySelector("textarea")?.focus(); odakCalistir = false; }

  try {
    let govde = govdeOnbellek.get(a.ad);
    if (govde == null) {
      const { veri } = await isci(["ajan", "goster", a.ad]);
      govde = veri.govde || "";
      govdeOnbellek.set(a.ad, govde);
    }
    if (secili === a.ad) bosalt(yontem, govde ? h("div.kart.kart-ic", mdCiz(govde)) : h("p.soluk", "Bu ajanın yöntem metni yok."));
  } catch (e) {
    bosalt(yontem, h("div.uyari-not.kirmizi", ikon("bilgi"), "Yöntem metni okunamadı: " + e.message));
  }
}

function ozellikler(a) {
  const oz = (ad, ...deger) => h("div.ozellik", h("span.ad", ad), h("div.deger", deger));
  const sira = (a.isci || []).flatMap((x, i) => [i ? h("span.ayrac", "sonra") : null, isciCip(x, null, kuruluMu(x) ? {} : { class: "soluk-cip", title: "Kurulu değil" })]);
  return h("section",
    h("div.bolum-baslik", h("h2", "Ayrıntılar")),
    h("div.ozellik-izgara",
      oz("Temel rol", ROLLER[a.temel_rol] || a.temel_rol),
      oz("Kip", a.kip === "workspace-write" ? "Dosya yazar" : "Salt okuma"),
      oz("Worktree", a.worktree ? "Ayrı git worktree" : "Ana klasör"),
      oz("Çıktı", CIKTI[a.cikti] || a.cikti || "—"),
      oz("Zaman aşımı", a.zaman_asimi ? sure(a.zaman_asimi) : "—"),
      h("div.ozellik.genis", h("span.ad", "İşçi sırası"), h("div.deger", h("div.sira", sira))),
      oz("İzinli komutlar", a.izin?.length ? a.izin.map((x) => h("code", x)) : h("span.soluk", "Yok")),
      oz("Etiketler", a.etiketler?.length ? a.etiketler.map((x) => h("span.rozet.cerceve", x)) : h("span.soluk", "Yok"))));
}

function isciSecenekleri(bos) {
  return [h("option", { value: "" }, bos), ...ISCI_ADLARI.map((x) => h("option", { value: x }, ISCILER[x].ad + (S.kontrol && !kuruluMu(x) ? " (kurulu değil)" : "")))];
}

function modelListesi(id) {
  const tum = new Set();
  for (const x of ISCI_ADLARI) (S.kontrol?.araclar?.[x]?.modeller || []).forEach((m) => tum.add(m));
  return h("datalist", { id }, [...tum].map((m) => h("option", { value: m })));
}

function atamaKarti(a) {
  const isciS = h("select.secim", { "aria-label": "Atanan işçi" }, isciSecenekleri("Profil sırasını izle"));
  isciS.value = a.atanan_isci || "";
  const model = h("input.girdi.mono", { type: "text", placeholder: "Aracın varsayılan modeli", value: a.atanan_model || "", list: "ajan-modeller", spellcheck: "false" });
  const kaydet = h("button.dugme", { on: { click: () => bekleyen(kaydet, async () => {
    try {
      if (!isciS.value) {
        if (!a.atanan_isci) { tost("Atama yok", "Bu ajan zaten profil sırasını izliyor."); return; }
        await isci(["ajan", "ata", a.ad, "--sil"], { basarisizKabul: false });
        tost("Atama kaldırıldı", `${a.baslik} profil sırasını izleyecek.`);
      } else {
        await isci(["ajan", "ata", a.ad, "--isci", isciS.value, "--model", model.value.trim()], { basarisizKabul: false });
        tost("Atandı", `${a.baslik} artık ${ISCILER[isciS.value].ad} üzerinde çalışacak.`);
      }
      await yukle("ajanlar", { zorla: true });
    } catch (e) { hataTost(e, "Atama kaydedilemedi"); }
  }) } }, "Atamayı kaydet");
  return h("section.kart",
    h("div.kart-baslik", h("h3", "İşçi ataması"),
      h("div.sag", a.atanan_isci ? isciCip(a.atanan_isci, a.atanan_model) : h("span.soluk", "Atanmamış"))),
    h("div.kart-ic.form",
      h("div.form-satir",
        h("div.alan", h("label", "İşçi"), isciS),
        h("div.alan", h("label", "Model"), model, modelListesi("ajan-modeller"))),
      h("div.form-alt", kaydet,
        h("span.not", "Atama, Claude Code / Codex / Antigravity'ye aktarılan vekil ajanlar için de geçerlidir."))));
}

function calistirmaFormu(a) {
  const yazar = a.kip === "workspace-write";
  const klasor = klasorSecici({ deger: sonProje(), sec: projeSec, degisti: projeKaydet });
  const istek = h("textarea.metin-alani", { rows: 4, placeholder: ornekIstek(a), "aria-label": "Görev" });
  const isciS = h("select.secim", { "aria-label": "İşçi" }, isciSecenekleri(`Otomatik (${ISCILER[ajanIscisi(a)]?.ad || "profil"})`));
  const model = h("input.girdi.mono", { type: "text", placeholder: "Atanan / varsayılan", list: "ajan-modeller-2", spellcheck: "false" });
  const worktree = h("input", { type: "checkbox", checked: a.worktree !== false, disabled: !yazar });
  const dogrula = h("input.girdi.mono", { type: "text", placeholder: "ör. npm test ya da python3 -m pytest -q", spellcheck: "false" });
  const basla = h("button.dugme.birincil", { type: "submit" }, ikon("oynat"), "Çalıştır");

  const form = h("form.kart", { on: { submit: async (e) => {
    e.preventDefault();
    const dizin = klasor.deger();
    if (!dizin) { tost("Proje klasörü seçin", "Ajan hangi klasörde çalışacağını bilmeli.", "uyari"); return; }
    if (!istek.value.trim()) { tost("Görevi yazın", "Ajana ne yapacağını bir iki cümleyle anlatın.", "uyari"); istek.focus(); return; }
    await bekleyen(basla, async () => {
      const args = ["ajan", "calistir", a.ad, "--dizin", dizin, "--arka", "--istek", istek.value.trim()];
      if (isciS.value) args.push("--isci", isciS.value);
      if (model.value.trim()) args.push("--model", model.value.trim());
      if (yazar && !worktree.checked) args.push("--worktree-yok");
      if (dogrula.value.trim()) args.push("--dogrula", dogrula.value.trim());
      try {
        const { veri } = await isci(args, { basarisizKabul: false });
        projeKaydet(dizin);
        tost("İş başladı", `${a.baslik}, ${ISCILER[veri.arac]?.ad || veri.arac} üzerinde çalışıyor.`);
        yukle("isler", { zorla: true, sessiz: true }).catch(() => {});
        if (veri.kimlik) git(`isler/${veri.kimlik}`);
      } catch (err) { hataTost(err, "Ajan başlatılamadı"); }
    });
  } } },
  h("div.kart-baslik", h("h3", "Çalıştır"), h("div.sag", h("span.soluk", "İş arka planda başlar, İşler ekranında izlenir"))),
  h("div.kart-ic.form",
    h("div.alan", h("label", "Proje klasörü"), klasor),
    h("div.alan", h("label", "Görev"), istek),
    h("div.form-satir",
      h("div.alan", h("label", "İşçi"), isciS),
      h("div.alan", h("label", "Model"), model, modelListesi("ajan-modeller-2"))),
    h("div.alan", h("label", "Doğrulama komutu"), dogrula,
      h("span.ipucu", "İşçi bitince klasörde çalışır; boş bırakılırsa depo için kayıtlı komut kullanılır.")),
    h("div.form-alt", basla,
      yazar ? h("label.anahtar", worktree, h("span", "Ayrı worktree'de çalıştır")) : h("span.not", "Salt okuma: dosyalara dokunmaz."),
      yazar ? h("span.not", "Değişiklikleri sonra İşler ekranından uygularsınız.") : null)));
  istek.addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") form.requestSubmit(); });
  return form;
}

function ornekIstek(a) {
  const ornek = {
    inceleyici: "ör. Son committeki kimlik doğrulama değişikliğini incele; özellikle oturum süresi hesabına bak.",
    uygulayici: "ör. Ayarlar sayfasına dil seçimi ekle; mevcut form bileşenlerini kullan ve testleri güncelle.",
    testci: "ör. src/fatura.py için sınır durumlarını kapsayan birim testleri yaz.",
    arastirmaci: "ör. Önbellek geçersizleştirme nerede ve nasıl yapılıyor? Çağrı zincirini çıkar.",
    planlayici: "ör. Ödeme modülünü servis katmanına taşımak için adım adım plan çıkar.",
  };
  return (ornek[a.temel_rol] || "Ajana ne yapacağını anlatın.") + "  (⌘/Ctrl+Enter ile çalıştır)";
}

export default {
  ad: "ajanlar", baslik: "Ajanlar", ikon: "ajan",
  ciz,
  parametre: parametreAyarla,
  birak() { birakFn.forEach((f) => f()); birakFn = []; kok = listeEl = ayrintiEl = null; },
};
