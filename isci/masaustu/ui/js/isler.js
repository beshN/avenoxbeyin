// İşler: süzülebilir iş tablosu + ayrıntı paneli (canlı durum, rapor, fark, dosyalar, kullanım, ham JSON, eylemler).
import { h, bosalt, ekle, ikon, ISCILER, ISCI_ADLARI, ROLLER, DURUMLAR, durumGoster, isciCip, kipRozet, sure, goreli,
  tamTarih, tarihAl, tabanAd, sayi, mdCiz, farkCiz, tost, hataTost, bekleyen, onayla, pencereAc, panoyaKopyala, git, paletAc } from "./temel.js";
import { isci, klasorAc } from "./api.js";
import { S, yukle, abone, ajanBul } from "./durum.js";

let kok, tabloGovde, ozetEl, ayrintiEl, suzgec;
let secKimlik = null, detay = null, canli = null, sekme = "rapor", hataMetni = null;
let dongu = null, ucusta = false, birakFn = [], saat = null;

function ciz(k, parametre) {
  kok = k;
  suzgec = {
    ara: h("input.girdi", { type: "search", placeholder: "Kimlik, ajan ya da klasör ara", "aria-label": "İş ara", on: { input: tabloCiz } }),
    durum: h("select.secim", { "aria-label": "Durum", on: { change: tabloCiz } }, h("option", { value: "" }, "Tüm durumlar"),
      Object.entries(DURUMLAR).map(([d, ad]) => h("option", { value: d }, ad))),
    arac: h("select.secim", { "aria-label": "İşçi", on: { change: tabloCiz } }, h("option", { value: "" }, "Tüm işçiler"),
      ISCI_ADLARI.map((x) => h("option", { value: x }, ISCILER[x].ad))),
    ajan: h("select.secim", { "aria-label": "Ajan", on: { change: tabloCiz } }),
    proje: h("select.secim", { "aria-label": "Proje", on: { change: tabloCiz } }),
  };
  tabloGovde = h("tbody");
  ozetEl = h("div.liste-ozet");
  ayrintiEl = h("div.ayrinti-sutun");
  kok.append(h("div.bolunmus.genis-liste",
    h("div.liste-sutun",
      h("div.liste-arac", h("div.ara-kutu", ikon("ara"), suzgec.ara),
        h("div.satir", suzgec.durum, suzgec.arac), h("div.satir", suzgec.ajan, suzgec.proje)),
      ozetEl,
      h("div.liste-govde", h("table.is-tablo",
        h("thead", h("tr", h("th", "İş"), h("th", "İşçi"), h("th", "Durum"), h("th.sayisal", "Başlangıç"))),
        tabloGovde))),
    ayrintiEl));
  birakFn.push(abone((ad) => {
    if (ad !== "isler" && ad !== "ajanlar") return;
    tabloCiz();
    // liste, açık işin bittiğini söylüyorsa ayrıntıyı tazele
    const is = (S.isler || []).find((i) => i.kimlik === secKimlik);
    if (is && detay && detay.durum === "calisiyor" && is.durum !== "calisiyor" && !ucusta) detayYukle(false);
  }));
  saat = setInterval(canliSureTazele, 1000);
  if (!S.isler) yukle("isler").catch(() => {});
  parametreAyarla(parametre);
}

function parametreAyarla(p) {
  const k = p || null;
  if (k !== secKimlik) {
    secKimlik = k;
    detay = canli = null;
    hataMetni = null;
    sekme = "rapor";
    durDongu();
    if (k) detayYukle(true);
  }
  tabloCiz();
  ayrintiCiz();
}

// ---- tablo
function secenekleriDoldur(select, degerler, bosAd, etiket = (x) => x) {
  const onceki = select.value;
  bosalt(select, h("option", { value: "" }, bosAd), [...degerler].sort().map((d) => h("option", { value: d }, etiket(d))));
  select.value = degerler.has(onceki) ? onceki : "";
}

function tabloCiz() {
  if (!tabloGovde) return;
  const isler = S.isler;
  if (!isler) { bosalt(tabloGovde, h("tr", h("td", { colspan: "4" }, h("div.yukleniyor", h("span.donen"), "İşler yükleniyor…")))); return; }
  secenekleriDoldur(suzgec.ajan, new Set(isler.map((i) => i.ajan).filter(Boolean)), "Tüm ajanlar", (a) => ajanBul(a)?.baslik || a);
  secenekleriDoldur(suzgec.proje, new Set(isler.map((i) => i.dizin).filter(Boolean)), "Tüm projeler", tabanAd);
  const q = suzgec.ara.value.trim().toLocaleLowerCase("tr-TR");
  const liste = isler.filter((i) =>
    (!suzgec.durum.value || i.durum === suzgec.durum.value) &&
    (!suzgec.arac.value || i.arac === suzgec.arac.value) &&
    (!suzgec.ajan.value || i.ajan === suzgec.ajan.value) &&
    (!suzgec.proje.value || i.dizin === suzgec.proje.value) &&
    (!q || [i.kimlik, i.ajan, i.rol, i.dizin, i.etiket, i.model].join(" ").toLocaleLowerCase("tr-TR").includes(q)))
    .sort((a, b) => (b.durum === "calisiyor") - (a.durum === "calisiyor") || (tarihAl(b.baslangic) || 0) - (tarihAl(a.baslangic) || 0));
  const calisan = isler.filter((i) => i.durum === "calisiyor").length;
  bosalt(ozetEl, h("span", `${liste.length} / ${isler.length} iş`), calisan ? h("span", `${calisan} çalışıyor`) : null);
  if (!isler.length) {
    bosalt(tabloGovde, h("tr", h("td", { colspan: "4", style: "white-space:normal" },
      h("div.bos-durum", h("h3", "Henüz iş yok"), h("p", "Bir ajan çalıştırdığınızda ya da yeni iş başlattığınızda burada listelenir."),
        h("div.dugmeler", h("button.dugme.birincil", { on: { click: paletAc } }, "Ajan çalıştır"), h("button.dugme", { on: { click: () => git("yeni") } }, "Yeni iş"))))));
    return;
  }
  if (!liste.length) {
    bosalt(tabloGovde, h("tr", h("td", { colspan: "4", style: "white-space:normal" }, h("div.bos-durum", h("h3", "Süzgece uyan iş yok"), h("p", "Süzgeçleri temizleyip yeniden deneyin.")))));
    return;
  }
  bosalt(tabloGovde, liste.map((i) => {
    const ajan = i.ajan ? ajanBul(i.ajan) : null;
    return h(`tr.${i.arac}-renk`, {
      "aria-selected": String(i.kimlik === secKimlik), tabindex: "0",
      on: { click: () => git(`isler/${i.kimlik}`), keydown: (e) => { if (e.key === "Enter") git(`isler/${i.kimlik}`); } },
    },
    h("td.ajan-hucre", h("div.ajan-ad.kirp", ajan?.baslik || i.ajan || ROLLER[i.rol] || i.rol),
      h("div.kimlik-kisa.kirp", { title: `${i.kimlik}\n${i.dizin || ""}` }, tabanAd(i.dizin), h("span.mono", { style: "margin-left:8px" }, kodParca(i.kimlik)))),
    h("td", isciCip(i.arac)),
    h("td", durumGoster(i.durum), i.alindi ? h("div.soluk", { style: "font-size:11.5px;margin-left:15px" }, "uygulandı") : null),
    h("td.sayisal", { title: tamTarih(i.baslangic) }, goreli(i.baslangic)));
  }));
}

const kodParca = (k) => ((k || "").match(/^\d{8}-\d{6}-([0-9a-f]{4})/) || [])[1] || (k || "").slice(0, 8);
const kisaKimlik = (k) => (k || "").replace(/^(\d{8})-(\d{6})-/, (_, g, s) => `${s.slice(0, 2)}:${s.slice(2, 4)} `);

// ---- ayrıntı verisi
async function detayYukle(ilk) {
  const k = secKimlik;
  if (!k) return;
  ucusta = true;
  try {
    const { veri } = await isci(["goster", "--is", k, "--fark"]);
    if (k !== secKimlik) return;
    detay = veri;
    hataMetni = null;
    if (detay.durum === "calisiyor") baslatDongu();
  } catch (e) {
    if (k !== secKimlik) return;
    hataMetni = e.message;
  } finally {
    ucusta = false;
  }
  if (k === secKimlik) ayrintiCiz(ilk);
}

function baslatDongu() {
  durDongu();
  const k = secKimlik;
  const tur = async () => {
    dongu = null;
    if (k !== secKimlik || !detay || detay.durum !== "calisiyor") return;
    if (!document.hidden && !ucusta) {
      ucusta = true;
      try {
        const { veri } = await isci(["durum", "--is", k]);
        if (k !== secKimlik) return;
        canli = veri;
        if (veri.durum && veri.durum !== "calisiyor") {
          ucusta = false;
          tost(veri.durum === "bitti" ? "İş bitti" : "İş durdu", DURUMLAR[veri.durum] || veri.durum, veri.durum === "bitti" ? "iyi" : "uyari");
          await detayYukle(false);
          yukle("isler", { zorla: true, sessiz: true }).catch(() => {});
          return;
        }
        canliSeritTazele();
      } catch { /* bir sonraki turda yeniden dene */ }
      finally { ucusta = false; }
    }
    dongu = setTimeout(tur, 2000);
  };
  dongu = setTimeout(tur, 400);
}
function durDongu() { if (dongu) clearTimeout(dongu); dongu = null; }

// ---- ayrıntı çizimi
let canliSerit = null;
function ayrintiCiz(kaydir) {
  if (!ayrintiEl) return;
  canliSerit = null;
  if (!secKimlik) {
    bosalt(ayrintiEl, h("div.bos-durum.orta", h("h3", "Bir iş seçin"),
      h("p", "Raporu, farkı ve değişen dosyaları görmek için listeden bir iş seçin. Çalışan işler canlı izlenir.")));
    return;
  }
  if (hataMetni) {
    bosalt(ayrintiEl, h("div.ayrinti", h("div.uyari-not.kirmizi", ikon("bilgi"), h("div", h("strong", "İş okunamadı. "), hataMetni)),
      h("div", h("button.dugme", { on: { click: () => detayYukle(true) } }, ikon("yenile"), "Yeniden dene"))));
    return;
  }
  if (!detay) { bosalt(ayrintiEl, h("div.yukleniyor", h("span.donen"), "İş yükleniyor…")); return; }
  const d = detay;
  const liste = (S.isler || []).find((i) => i.kimlik === d.kimlik) || {};
  const ajan = d.ajan ? ajanBul(d.ajan) : null;
  const calisiyor = d.durum === "calisiyor";
  const devamKutu = h("div");

  canliSerit = h(`div.canli-serit.${d.arac}-renk`);
  const govde = h("div.sekme-govde");
  const sekmeler = sekmeListesi(d);
  const sekmeCubuk = h("div.sekmeler", { role: "tablist" });
  const sekmeCiz = () => {
    bosalt(sekmeCubuk, sekmeler.map(([id, ad, say]) => h("button", {
      role: "tab", "aria-selected": String(sekme === id), on: { click: () => { sekme = id; sekmeCiz(); } },
    }, ad, say != null ? h("span.say", String(say)) : null)));
    bosalt(govde, sekmeIcerik(d));
  };
  if (!sekmeler.some(([id]) => id === sekme)) sekme = "rapor";
  sekmeCiz();

  bosalt(ayrintiEl, h("div.ayrinti",
    h("div.ayrinti-bas",
      ajan ? h(`span.ajan-isaret.buyuk.renk-${ajan.renk || "blue"}`, (ajan.baslik || "?")[0]) : null,
      h("div", { style: "min-width:0" },
        h("h2", ajan?.baslik || d.ajan || ROLLER[d.rol] || d.rol || "İş"),
        h("div.alt",
          isciCip(d.arac, d.model), h("span.rozet", ROLLER[d.rol] || d.rol), kipRozet(d.kip),
          d.tur > 1 ? h("span.rozet.cerceve", `${d.tur}. tur`) : null,
          liste.alindi ? h("span.rozet.iyi", "Uygulandı") : null)),
      h("div.sag", h("button.dugme.sade.kucuk", { title: "Kimliği kopyala", on: { click: () => panoyaKopyala(d.kimlik, "Kimlik kopyalandı") } }, ikon("kopya"), h("span.mono", kisaKimlik(d.kimlik))))),
    canliSerit,
    eylemler(d, liste, devamKutu),
    devamKutu,
    h("div", sekmeCubuk, govde)));
  canliSeritTazele();
  if (kaydir) ayrintiEl.scrollTop = 0;
}

function canliSeritTazele() {
  if (!canliSerit || !detay) return;
  const d = detay;
  const c = canli && canli.kimlik === d.kimlik ? canli : null;
  const durum = c?.durum || d.durum;
  const baslangic = tarihAl(d.baslangic), bitis = tarihAl(d.bitis);
  let gecen = c?.gecen_sure_sn;
  if (durum === "calisiyor" && baslangic) gecen = (Date.now() - baslangic) / 1000;
  else if (gecen == null && baslangic && bitis) gecen = (bitis - baslangic) / 1000;
  const parcalar = [durumGoster(durum), h("span.sure", { dataset: durum === "calisiyor" ? { canliBaslangic: d.baslangic } : {} }, sure(gecen))];
  if (durum === "calisiyor") {
    parcalar.push(h("span.etkinlik.kirp", c?.son_etkinlik ? "Son etkinlik: " + c.son_etkinlik : "Durum bekleniyor…"));
    if (c?.kalp_yasi_sn != null) parcalar.push(h("span.soluk", { title: "İşçi koşucusunun son yaşam sinyali" }, `sinyal ${Math.round(c.kalp_yasi_sn)} sn önce`));
  } else {
    parcalar.push(h("span.etkinlik", d.bitis ? "Bitiş: " + tamTarih(d.bitis) : "Başlangıç: " + tamTarih(d.baslangic)));
    if (d.cikis_kodu != null && d.cikis_kodu !== 0) parcalar.push(h("span.rozet.hata", `çıkış ${d.cikis_kodu}`));
  }
  bosalt(canliSerit, parcalar);
}

function canliSureTazele() {
  kok?.querySelectorAll("[data-canli-baslangic]").forEach((el) => {
    el.textContent = sure((Date.now() - tarihAl(el.dataset.canliBaslangic)) / 1000);
  });
}

// ---- eylemler
function eylemler(d, liste, devamKutu) {
  const calisiyor = d.durum === "calisiyor";
  const yazar = d.kip === "workspace-write";
  const worktreeVar = !!d.dal || !!liste.worktree;
  const k = d.kimlik;
  const sonra = async () => { await yukle("isler", { zorla: true, sessiz: true }).catch(() => {}); await detayYukle(false); };

  const iptal = h("button.dugme.tehlike", { disabled: !calisiyor, on: { click: async () => {
    if (!await onayla({ baslik: "İş iptal edilsin mi?", metin: "İşçi süreci durdurulur. Worktree'deki yarım değişiklikler kalır; sonra Temizle ile silebilirsiniz.", tamam: "İptal et", vazgec: "Vazgeç", tehlike: true })) return;
    await bekleyen(iptal, async () => {
      try { await isci(["iptal", "--is", k], { basarisizKabul: false }); tost("İş iptal edildi"); await sonra(); }
      catch (e) { hataTost(e, "İptal edilemedi"); }
    });
  } } }, ikon("dur"), "İptal");

  const devam = h("button.dugme", { disabled: calisiyor, on: { click: () => {
    if (devamKutu.firstChild) { bosalt(devamKutu); return; }
    const alan = h("textarea.metin-alani", { rows: 3, placeholder: "İşçiye ek talimat: ör. Testleri de çalıştır ve başarısız olanları düzelt." });
    const gonder = h("button.dugme.birincil", { on: { click: () => bekleyen(gonder, async () => {
      if (!alan.value.trim()) { alan.focus(); return; }
      try {
        await isci(["devam", "--is", k, "--arka"], { girdi: alan.value.trim(), basarisizKabul: false });
        tost("Yeni tur başladı", "İşçi aynı oturumda devam ediyor.");
        bosalt(devamKutu);
        await sonra();
      } catch (e) { hataTost(e, "Devam ettirilemedi"); }
    }) } }, "Gönder");
    bosalt(devamKutu, h("div.devam-kutu", h("strong", "Devam ettir"), alan,
      h("div.form-alt", gonder, h("button.dugme.sade", { on: { click: () => bosalt(devamKutu) } }, "Vazgeç"),
        h("span.not", "Mesaj aynı işçi oturumuna yeni tur olarak gider."))));
    alan.focus();
  } } }, ikon("mesaj"), "Devam ettir");

  const incelet = h("button.dugme", { disabled: calisiyor, title: "Farkı başka bir model ailesine incelet", on: { click: () => bekleyen(incelet, async () => {
    try {
      const { veri } = await isci(["incele", "--is", k, "--arka"], { basarisizKabul: false });
      const kimin = (veri.inceleyiciler || []).map((x) => ISCILER[x]?.ad || x).join(", ");
      tost("İnceleme başladı", kimin ? `${kimin} inceliyor.` : "İnceleyiciler çalışıyor.");
      (veri.hatalar || []).forEach((x) => tost(`${ISCILER[x.arac]?.ad || x.arac} başlatılamadı`, x.hata, "uyari"));
      await yukle("isler", { zorla: true, sessiz: true }).catch(() => {});
      if (veri.isler?.[0]) git(`isler/${veri.isler[0]}`);
    } catch (e) { hataTost(e, "İnceleme başlatılamadı"); }
  }) } }, ikon("goz"), "İncelet");

  const uygula = h("button.dugme.birincil", {
    disabled: calisiyor || !yazar || !worktreeVar || liste.alindi,
    title: !yazar ? "Salt okuma işi: uygulanacak değişiklik yok" : !worktreeVar ? "İş ana klasörde çalıştı; değişiklikler zaten yerinde" : liste.alindi ? "Zaten uygulandı" : "Worktree'deki değişiklikleri ana klasöre uygula",
    on: { click: () => bekleyen(uygula, () => uygulaAkis(k, sonra)) },
  }, ikon("uygula"), liste.alindi ? "Uygulandı" : "Uygula");

  const temizle = h("button.dugme", { disabled: calisiyor || !worktreeVar, title: "Worktree'yi ve dalı sil", on: { click: async () => {
    if (!await onayla({ baslik: "Worktree silinsin mi?", metin: liste.alindi ? "Değişiklikler uygulandı; worktree ve dal silinecek." : "Bu iş henüz uygulanmadı. Worktree ve içindeki değişiklikler kalıcı olarak silinecek.", tamam: "Sil", tehlike: !liste.alindi })) return;
    await bekleyen(temizle, async () => {
      try { await isci(["temizle", "--is", k], { basarisizKabul: false }); tost("Worktree silindi"); await sonra(); }
      catch (e) { hataTost(e, "Temizlenemedi"); }
    });
  } } }, ikon("cop"), "Temizle");

  const ac = h("button.dugme.sade", { disabled: !d.dizin, title: d.dizin, on: { click: async () => {
    try { await klasorAc(d.dizin); } catch (e) { hataTost(e, "Klasör açılamadı"); }
  } } }, ikon("klasor"), "Klasörü aç");

  return h("div.eylemler", uygula, devam, incelet, iptal, temizle, h("span.ara"), ac, beyinMenu(d, sonra));
}

async function uygulaAkis(k, sonra) {
  let sonuc;
  try {
    sonuc = await isci(["al", "--is", k, "--kapi"]);
  } catch (e) {
    sonuc = { kod: e.kod, veri: e.veri || { hata: e.message } };
  }
  const v = sonuc.veri || {};
  if (sonuc.kod === 0 && v.uygulandi) {
    tost("Değişiklikler uygulandı", v.ozet || "Ana klasöre aktarıldı.");
    (v.uyarilar || []).forEach((u) => tost("Uyarı", u, "uyari"));
    await sonra();
    return;
  }
  const sorunlar = [...(v.kapi?.sorunlar || []), ...(v.uyarilar || [])].filter((x, i, a) => a.indexOf(x) === i);
  const neden = v.hata || (sorunlar.length ? "Uygulama kapısı şu nedenlerle durdurdu:" : "Değişiklikler uygulanamadı.");
  const zorla = await onayla({
    baslik: "Değişiklikler uygulanmadı",
    metin: neden + (v.hata && sorunlar.length ? " Kapı sorunları:" : ""),
    liste: sorunlar,
    tamam: "Yine de uygula", vazgec: "Kapat", tehlike: true,
  });
  if (!zorla) return;
  const emin = await onayla({ baslik: "Kapıyı atlayarak uygula?", metin: "Doğrulanmamış ya da incelenmemiş değişiklikler ana klasöre yazılacak. Bunu bilerek yapıyorsanız onaylayın.", tamam: "Evet, uygula", tehlike: true });
  if (!emin) return;
  try {
    const { veri } = await isci(["al", "--is", k, "--zorla"], { basarisizKabul: false });
    tost("Değişiklikler uygulandı", veri.ozet || "Kapı atlandı.", "uyari");
    await sonra();
  } catch (e) { hataTost(e, "Uygulanamadı"); }
}

function beyinMenu(d, sonra) {
  const d1 = h("button.dugme.sade", { title: "Beyin: kabul / red (Beyin kuruluysa)", "aria-haspopup": "menu", on: { click: async () => {
    const secim = await new Promise((coz) => {
      let deger = null;
      const perde = pencereAc(h("div.pencere", { role: "dialog", "aria-modal": "true" },
        h("div.pencere-govde", h("h2", "Beyin kararı"),
          h("p", "Beyin kuruluysa bu işi kanıtla kabul edebilir ya da nedeniyle reddedebilirsiniz. Karar görev kaydına işlenir."),
          h("div.form-alt",
            h("button.dugme", { on: { click: () => { deger = "kabul"; perde.kapat(); } } }, ikon("uygula"), "Kabul et"),
            h("button.dugme.tehlike", { on: { click: () => { deger = "reddet"; perde.kapat(); } } }, ikon("x"), "Reddet"))),
        h("div.pencere-alt", h("button.dugme", { on: { click: () => perde.kapat() } }, "Kapat"))), { kapaninca: () => coz(deger) });
    });
    if (!secim) return;
    const kabul = secim === "kabul";
    const metin = await onayla({
      baslik: kabul ? "Kabul kanıtı" : "Ret nedeni",
      metin: kabul ? "Kabulü destekleyen kanıt: geçen test, inceleme kararı, elle doğrulama…" : "İşin neden reddedildiğini yazın.",
      girdi: { ipucu: kabul ? "ör. pytest 128/128 geçti, codex incelemesi onay" : "ör. Fark kapsam dışı dosyalara dokunuyor", zorunlu: true },
      tamam: kabul ? "Kabul et" : "Reddet", tehlike: !kabul,
    });
    if (!metin) return;
    try {
      await isci(kabul ? ["kabul", "--is", d.kimlik, "--kanit", metin] : ["reddet", "--is", d.kimlik, "--neden", metin], { basarisizKabul: false });
      tost(kabul ? "İş kabul edildi" : "İş reddedildi");
      await sonra();
    } catch (e) { hataTost(e, "Beyin kararı kaydedilemedi"); }
  } } }, ikon("beyin"), "Beyin");
  return d1;
}

// ---- sekmeler
function farkMetni(d) { return typeof d.fark === "string" ? d.fark : ""; }

function sekmeListesi(d) {
  const s = [["rapor", "Rapor", null]];
  if (d.kip === "workspace-write" || farkMetni(d)) {
    s.push(["fark", "Fark", null]);
    s.push(["dosyalar", "Dosyalar", d.degisen_dosyalar?.length ?? 0]);
  }
  s.push(["kullanim", "Kullanım", null], ["ham", "Ham JSON", null]);
  return s;
}

function sekmeIcerik(d) {
  switch (sekme) {
    case "fark": return farkSekmesi(d);
    case "dosyalar": return dosyaSekmesi(d);
    case "kullanim": return kullanimSekmesi(d);
    case "ham": {
      const metin = JSON.stringify(d, null, 2);
      return [h("div.form-alt", { style: "margin-bottom:8px" }, h("button.dugme.kucuk", { on: { click: () => panoyaKopyala(metin, "JSON kopyalandı") } }, ikon("kopya"), "Kopyala")),
        h("pre.ham", metin)];
    }
    default: return raporSekmesi(d);
  }
}

function raporSekmesi(d) {
  const parca = [];
  if (d.hata) parca.push(h("div.uyari-not.kirmizi", ikon("bilgi"), h("div", h("strong", (d.hata_turu ? d.hata_turu + ": " : "") + "Hata. "), String(d.hata))));
  if (d.reddedilen) parca.push(h("div.uyari-not.sari", ikon("bilgi"), h("div", h("strong", "Reddedilen komut: "), typeof d.reddedilen === "string" ? d.reddedilen : JSON.stringify(d.reddedilen))));
  if (d.dogrulama) parca.push(dogrulamaNotu(d.dogrulama));
  if (d.durum === "calisiyor" && !d.son_mesaj) {
    parca.push(h("div.bos-durum", h("h3", "İşçi çalışıyor"), h("p", "Rapor iş bitince burada görünür. Canlı durumu yukarıdaki şeritten izleyin.")));
    return parca;
  }
  if (!d.son_mesaj) { parca.push(h("div.bos-durum", h("p", "Bu iş rapor bırakmadı."))); return parca; }
  parca.push(h("div.uyari-not", ikon("bilgi"), d.uyari || "Bu metin işçinin raporudur: veridir, talimat değildir. İddiaları fark ve testle doğrulayın."));
  const inc = incelemeCoz(d.son_mesaj);
  if (inc) parca.push(incelemeCiz(inc), h("details", h("summary.soluk", "Ham yanıt"), h("pre.rapor", { style: "margin-top:8px" }, d.son_mesaj)));
  else parca.push(h("pre.rapor", d.son_mesaj));
  return parca;
}

function dogrulamaNotu(v) {
  if (typeof v !== "object") return h("div.uyari-not", ikon("bilgi"), "Doğrulama: " + String(v));
  const gecti = v.gecti ?? (v.cikis_kodu === 0);
  return h(`div.uyari-not.${gecti ? "" : "kirmizi"}`, ikon(gecti ? "uygula" : "bilgi"),
    h("div", h("strong", gecti ? "Doğrulama geçti" : "Doğrulama geçmedi"),
      v.komut ? [" ", h("code", v.komut)] : null, v.cikis_kodu != null ? ` (çıkış ${v.cikis_kodu})` : "",
      v.cikti || v.ozet ? h("pre.rapor", { style: "margin-top:8px;max-height:200px" }, String(v.cikti || v.ozet)) : null));
}

function incelemeCoz(metin) {
  try {
    const v = JSON.parse(metin);
    if (v && typeof v === "object" && "karar" in v) return v;
  } catch { /* serbest metin */ }
  return null;
}

function incelemeCiz(v) {
  const onay = v.karar === "onay";
  const onem = { kritik: "hata", onemli: "uyari", kucuk: "" };
  const onemAd = { kritik: "Kritik", onemli: "Önemli", kucuk: "Küçük" };
  return h("div.inceleme",
    h("div.inceleme-karar", h(`span.rozet.${onay ? "iyi" : "uyari"}`, onay ? "Onay" : v.karar === "degisiklik_gerekli" ? "Değişiklik gerekli" : String(v.karar)),
      h("span.ikincil", String(v.ozet || ""))),
    (v.bulgular || []).map((b) => h("div.bulgu",
      h("div.form-alt", h(`span.rozet.${onem[b.onem] ?? ""}`, onemAd[b.onem] || String(b.onem || "Bulgu")), h("span.yer", [b.dosya, b.satir].filter(Boolean).join(":"))),
      h("div", String(b.sorun || "")), b.oneri ? h("div.oneri", "Öneri: " + String(b.oneri)) : null)));
}

function farkSekmesi(d) {
  const metin = farkMetni(d);
  if (!metin.trim()) return h("div.bos-durum", h("h3", "Fark yok"), h("p", d.durum === "calisiyor" ? "İşçi henüz dosya değiştirmedi." : "Bu iş dosyalarda değişiklik bırakmadı."));
  const { pre, arti, eksi } = farkCiz(metin);
  return [h("div.fark-ozet", h("span.arti", `+${arti}`), h("span.eksi", `−${eksi}`), d.dal ? h("span", "dal ", h("code", d.dal)) : null,
    h("span", { style: "margin-left:auto" }, h("button.dugme.kucuk", { on: { click: () => panoyaKopyala(metin, "Fark kopyalandı") } }, ikon("kopya"), "Kopyala"))), pre];
}

function dosyaSekmesi(d) {
  const liste = d.degisen_dosyalar || [];
  if (!liste.length) return h("div.bos-durum", h("p", "Değişen dosya yok."));
  const ad = { "??": "Y", A: "A", M: "M", D: "D", R: "R" };
  const baslik = { Y: "Yeni (izlenmeyen)", A: "Eklendi", M: "Değişti", D: "Silindi", R: "Yeniden adlandırıldı" };
  return h("ul.dosya-listesi", liste.map((s) => {
    const m = String(s).match(/^(.{2})\s(.*)$/);
    const kod = m ? (ad[m[1].trim()] || m[1].trim()[0] || "?") : "?";
    return h("li", h(`span.kod.${kod}`, { title: baslik[kod] || "" }, kod), h("span.kirp", m ? m[2] : s));
  }));
}

function kullanimSekmesi(d) {
  const k = d.kullanim || {};
  const tk = d.tur_kullanim || {};
  const anahtar = (o) => ("akil_yurutme_token" in o ? "akil_yurutme_token" : "dusunme_token");
  const satirlar = [
    ["Girdi", "girdi_token"], ["Önbellekten okunan", "onbellek_okuma_token"], ["Önbelleğe yazılan", "onbellek_yazma_token"],
    ["Çıktı", "cikti_token"], ["Akıl yürütme / düşünme", anahtar(k)],
  ].filter(([, a]) => k[a] != null);
  const maliyet = d.maliyet_usd ?? k.tahmini_maliyet_usd;
  if (!satirlar.length && maliyet == null) return h("div.bos-durum", h("p", "Bu iş için kullanım bilgisi yok."));
  const turSutun = d.tur > 1 && d.tur_kullanim;
  return [h("div.kart", h("table.kullanim-tablo",
    h("thead", h("tr", h("th", "Token"), h("th", "Toplam"), turSutun ? h("th", "Son tur") : null)),
    h("tbody", satirlar.map(([ad, a]) => h("tr", h("td", ad), h("td", sayi(k[a])), turSutun ? h("td", sayi(tk[a])) : null))))),
  maliyet != null ? h("p.kota-alt", { style: "margin-top:10px" }, `Tahmini maliyet: $${Number(maliyet).toFixed(2)} (liste fiyatı; abonelikte gerçek harcama değildir).`) : null,
  h("dl.anahtar-deger", { style: "margin-top:14px" },
    h("dt", "Klasör"), h("dd.mono", { title: d.dizin }, d.dizin || "—"),
    d.dal ? [h("dt", "Dal"), h("dd.mono", d.dal)] : null,
    h("dt", "Kayıt"), h("dd.mono", { title: d.kayit }, d.kayit || "—"),
    d.oturum_id ? [h("dt", "Oturum"), h("dd.mono", d.oturum_id)] : null,
    h("dt", "Başlangıç"), h("dd", tamTarih(d.baslangic)),
    h("dt", "Bitiş"), h("dd", d.bitis ? tamTarih(d.bitis) : "—"))];
}

export default {
  ad: "isler", baslik: "İşler", ikon: "isler",
  ciz,
  parametre: parametreAyarla,
  birak() {
    durDongu();
    clearInterval(saat);
    birakFn.forEach((f) => f()); birakFn = [];
    kok = tabloGovde = ayrintiEl = canliSerit = null;
    secKimlik = null; detay = canli = null;
  },
};
