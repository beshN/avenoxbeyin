// Sağ panel: kod işinde Değişiklikler / Terminal / Dosyalar, üretim işinde Önizleme / Dosyalar.
// Servis olayları (arac) panele otomatik geçiş yaptırır. Dışarıdan gelen metin yalnız textContent ile basılır.
import { h, bosalt, ikon, tost, hataTost, onayla, mdCiz, farkCiz, tabanAd } from "../temel.js";
import { istek, dinle } from "../servis.js";
import { klasorAc } from "../api.js";
import { durum, kabukAbone } from "./kabuk.js";
import { onizlemeCizici, degisiklikEkleri } from "./kayit.js";

const SEKMELER = {
  kod: [["degisiklik", "Değişiklikler"], ["terminal", "Terminal"], ["dosyalar", "Dosyalar"]],
  uretim: [["onizleme", "Önizleme"], ["dosyalar", "Dosyalar"]],
};

// İş başına kalıcı (panel yeniden çizilse de kaybolmayan) durum: üretilen dosyalar, terminal kayıtları.
const kayitlar = new Map();
const kayitAl = (kimlik) => {
  if (!kayitlar.has(kimlik)) kayitlar.set(kimlik, { uretilen: [], secili: -1, komutlar: [], oturum: null, sekme: null });
  return kayitlar.get(kimlik);
};

const mutlak = (klasor, yol) => {
  const ayrac = /\\/.test(klasor) && !/\//.test(klasor) ? "\\" : "/";
  return klasor.replace(/[\\/]+$/, "") + ayrac + String(yol || "").replace(/^[\\/]+/, "").replace(/[\\/]/g, ayrac);
};
const ustKlasor = (yol) => yol.replace(/[\\/][^\\/]*$/, "");
const boyutMetni = (n) => (n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : n >= 1024 ? Math.round(n / 1024) + " KB" : (n || 0) + " B");

// ---- dosya görüntüleyici (Önizleme ve Dosyalar sekmeleri ortak kullanır)
export function dosyaGorunumu(is_, yol) {
  const kok = h("div.on-gorunum", h("div.on-not", "Yükleniyor…"));
  istek("dosya.oku", { is: is_.kimlik, yol }).then((s) => {
    bosalt(kok, icerikCiz(is_, yol, s || {}));
  }).catch((e) => bosalt(kok, h("div.on-not.hata", "Dosya okunamadı: " + (e?.message || e))));
  return kok;
}

function icerikCiz(is_, yol, s) {
  const ozel = onizlemeCizici(s.tur); // Faz 2 kayıt defteri: önce kayıtlı çizici (video, ses ve özel türler)
  if (ozel) { try { const el = ozel(is_, yol, s); if (el) return el; } catch (e) { console.warn("önizleme çizicisi çalışmadı", e); } }
  switch (s.tur) {
    case "gorsel": return h("img.on-gorsel", { src: `data:${s.mime || "image/png"};base64,${s.base64}`, alt: tabanAd(yol) });
    case "pdf": return h("embed.on-pdf", { type: "application/pdf", src: `data:application/pdf;base64,${s.base64}` });
    case "video":
    case "ses": {
      const cevir = window.__TAURI__?.core?.convertFileSrc;
      if (!cevir || !s.yol) return h("div.on-not", "Bu dosya yalnızca masaüstü uygulamasında oynatılır.", h("div.not", mutlak(is_.klasor, yol)));
      return h(s.tur === "video" ? "video.on-medya" : "audio.on-medya", { src: cevir(s.yol), controls: true, preload: "metadata" });
    }
    case "markdown": return h("div.on-metin", mdCiz(s.icerik));
    case "metin": return h("pre.ham.on-metin", s.icerik ?? "");
    case "buyuk": return h("div.on-not", `Dosya çok büyük (${boyutMetni(s.boyut)}); önizleme yok.`);
    default: return h("div.on-not", "İkili dosya; önizleme yok.");
  }
}

// ---- panel
export function onizlemePaneli(is_) {
  const kayit = kayitAl(is_.kimlik);
  const sekmeler = SEKMELER[is_.tur] || SEKMELER.kod;
  let sekme = kayit.sekme && sekmeler.some(([a]) => a === kayit.sekme) ? kayit.sekme : sekmeler[0][0];
  const baslik = h("div.sekmeler", { role: "tablist" });
  const govde = h("div.on-govde", { role: "tabpanel" });
  const kok = h("div.onizleme-panel", { dataset: { tur: is_.tur } }, baslik, govde);
  const oturum = () => durum.aktifOturum || kayit.oturum;

  const sekmeCiz = () => {
    bosalt(baslik, sekmeler.map(([ad, etiket]) =>
      h("button", { type: "button", role: "tab", dataset: { sekme: ad }, "aria-selected": String(ad === sekme),
        on: { click: () => sekmeGit(ad) } }, etiket,
      ad === "degisiklik" && kayit.degisiklikSayisi ? h("span.say", String(kayit.degisiklikSayisi)) : null)));
  };
  const sekmeGit = (ad) => {
    sekme = ad; kayit.sekme = ad; sekmeCiz(); govdeCiz();
    window.dispatchEvent(new CustomEvent("isci:panel-sekme", { detail: { sekme: ad } })); // sağ panel kabuğu üst sekmeyi buna göre seçer
  };
  const govdeCiz = () => {
    bosalt(govde);
    if (sekme === "degisiklik") degisiklikCiz(govde);
    else if (sekme === "terminal") terminalCiz(govde);
    else if (sekme === "onizleme") onizlemeCiz(govde);
    else dosyalarCiz(govde);
  };

  // -- Değişiklikler
  let odak = null; // sohbetten (isci:degisiklik-ac) gelen dosya: diff'i açılıp görünür kılınır
  const odakla = (yer) => {
    if (!odak) return;
    for (const d of yer.querySelectorAll(".degisiklik")) {
      const hedef = d.dataset.yol === odak;
      if (hedef) { d.open = true; d.classList.add("odakta"); d.scrollIntoView?.({ block: "nearest" }); }
      else d.classList.remove("odakta");
    }
  };
  async function degisiklikCiz(yer) {
    const o = oturum();
    if (!o) { bosalt(yer, h("div.on-bos", "Bu işte henüz değişiklik yok. Bir sohbet başlatın.")); return; }
    const kutu = h("div.degisiklikler");
    bosalt(yer, ...degisiklikEkleri({ is: is_, oturum: o, yenile: () => degisiklikCiz(yer) }), kutu); // Faz 2 ekleri (yarış farkları)
    let liste;
    try { liste = (await istek("degisiklik.liste", { oturum: o })) || []; }
    catch (e) { bosalt(kutu, h("div.on-not.hata", "Değişiklikler okunamadı: " + (e?.message || e))); return; }
    if (!kutu.isConnected) return;
    kayit.degisiklikSayisi = liste.length;
    sekmeCiz();
    if (!liste.length) { bosalt(kutu, h("div.on-bos", "Bu oturumda dosya değişikliği yok.")); return; }
    bosalt(kutu, liste.map((d) => {
      const { pre, arti, eksi } = farkCiz(d.diff ?? d.fark ?? "");
      const tur = d.durum || d.tur || "degisti";
      const geriAl = h("button.dugme.kucuk.tehlike", { type: "button", on: { click: async (ev) => {
        ev.preventDefault();
        const tamam = await onayla({ baslik: "Değişiklik geri alınsın mı?", metin: d.yol, tamam: "Geri al", tehlike: true,
          liste: ["Dosya bu turdan önceki haline döner."] });
        if (!tamam) return;
        try { await istek("degisiklik.geri_al", { oturum: o, yol: d.yol }); tost("Geri alındı", d.yol); }
        catch (e) { hataTost(e, "Geri alınamadı"); }
        degisiklikCiz(yer);
      } } }, "Geri al");
      return h("details.degisiklik", { open: true, dataset: { yol: d.yol } },
        h("summary", h("span.dosya-ad", d.yol), h("span.rozet.cerceve", { dataset: { tur } }, { yeni: "yeni", silindi: "silindi" }[tur] || "değişti"),
          h("span.artieksi", h("span.arti", "+" + arti), " ", h("span.eksi", "−" + eksi)), geriAl),
        pre, d.kesildi ? h("div.on-not", "Fark çok uzun olduğu için kısaltıldı.") : null);
    }));
    odakla(kutu);
  }

  // -- Terminal
  function terminalCiz(yer) {
    const l = kayit.komutlar.filter((k) => !oturum() || k.oturum === oturum());
    bosalt(yer, l.length ? h("div.terminal", l.map((k) =>
      h("div.komut", h("div.komut-satir", h("span.istem", "$"), " " + (k.ozet || "komut")),
        k.cikti ? h("pre.ham.komut-cikti", String(k.cikti)) : (k.durum === "basladi" ? h("div.on-not", "Çalışıyor…") : null))))
      : h("div.on-bos", "Bu oturumda çalıştırılan komut yok."));
  }

  // -- Önizleme (üretim)
  function onizlemeCiz(yer) {
    const n = kayit.uretilen.length;
    if (!n || kayit.secili < 0) { bosalt(yer, h("div.on-bos", "Henüz önizlenecek dosya yok. Model bir dosya ürettiğinde burada görünür.")); return; }
    const yol = kayit.uretilen[kayit.secili];
    const git = (d) => { kayit.secili = (kayit.secili + d + n) % n; govdeCiz(); };
    const kaydet = h("button.dugme.birincil.kucuk", { type: "button", id: "cikti-kaydet", on: { click: async () => {
      kaydet.disabled = true;
      try {
        const s = await istek("cikti.kaydet", { is: is_.kimlik, yol });
        tost(s?.zaten ? "Zaten çıktılarda" : "Çıktılara kaydedildi", s?.hedef || yol);
      } catch (e) { hataTost(e, "Çıktılara kaydedilemedi"); } finally { kaydet.disabled = false; }
    } } }, ikon("uygula"), "Çıktılara Kaydet");
    bosalt(yer,
      h("div.on-arac",
        h("div.galeri", n > 1 ? h("button.dugme.sade.kucuk.ikon-dugme", { type: "button", "aria-label": "Önceki", on: { click: () => git(-1) } }, "◀") : null,
          h("span.galeri-ad", { title: yol }, tabanAd(yol)), h("span.not", `${kayit.secili + 1}/${n}`),
          n > 1 ? h("button.dugme.sade.kucuk.ikon-dugme", { type: "button", "aria-label": "Sonraki", on: { click: () => git(1) } }, "▶") : null),
        h("div.bosluk"), kaydet,
        h("button.dugme.kucuk", { type: "button", on: { click: () => klasorAc(ustKlasor(mutlak(is_.klasor, yol))).catch((e) => hataTost(e)) } },
          ikon("klasor"), "Klasörde göster")),
      dosyaGorunumu(is_, yol));
  }

  // -- Dosyalar (ağaç + görüntüleyici)
  function dosyalarCiz(yer) {
    const agac = h("ul.agac", { role: "tree" });
    const gor = h("div.dosya-gor");
    const yukle = async (kapsayici, alt, derin) => {
      let l;
      try { l = (await istek("dosya.liste", { is: is_.kimlik, alt })) || []; }
      catch (e) { kapsayici.append(h("li.on-not.hata", "Okunamadı: " + (e?.message || e))); return; }
      if (!l.length) kapsayici.append(h("li.on-not", "Boş"));
      for (const d of l) {
        const satir = h("button.agac-satir", { type: "button", style: `padding-left:${8 + derin * 14}px`, title: d.yol, dataset: { yol: d.yol },
          on: { click: () => (d.klasor ? ac() : sec()) } }, ikon(d.klasor ? "klasor" : "kopya"), h("span.etiket", d.ad),
        !d.klasor && d.boyut ? h("span.boyut", boyutMetni(d.boyut)) : null);
        const alt_ul = h("ul.agac", { hidden: true });
        let yuklendi = false;
        const ac = async () => {
          alt_ul.hidden = !alt_ul.hidden;
          if (!alt_ul.hidden && !yuklendi) { yuklendi = true; await yukle(alt_ul, d.yol, derin + 1); }
        };
        const sec = () => {
          if (is_.tur === "uretim") { ekleUretilen(kayit, d.yol); sekmeGit("onizleme"); return; }
          agac.querySelectorAll(".agac-satir[aria-current]").forEach((x) => x.removeAttribute("aria-current"));
          satir.setAttribute("aria-current", "true");
          bosalt(gor, h("div.galeri", h("span.galeri-ad", { title: d.yol }, d.yol)), dosyaGorunumu(is_, d.yol));
        };
        kapsayici.append(h("li", satir, d.klasor ? alt_ul : null));
      }
    };
    bosalt(yer, agac, gor);
    yukle(agac, "", 0);
  }

  // -- servis olayları: araç bitince panele geç
  const birak1 = dinle("oturum.olay", (v) => {
    const ev = v.olay || {};
    if (durum.aktifOturum && v.oturum !== durum.aktifOturum) return;
    kayit.oturum = v.oturum;
    if (ev.tur === "arac") {
      if (ev.ad === "komut") {
        const eski = kayit.komutlar.find((k) => k.kimlik === ev.kimlik && k.oturum === v.oturum);
        const yeni = { kimlik: ev.kimlik, oturum: v.oturum, ozet: ev.ozet || (ev.girdi && (ev.girdi.komut || String(ev.girdi))), cikti: ev.cikti, durum: ev.durum };
        if (eski) Object.assign(eski, yeni); else kayit.komutlar.push(yeni);
        if (sekme === "terminal") govdeCiz();
      }
      // Servis yolları iş klasörüne göre göreli verir; klasör dışındakiler mutlak kalır ve `klasor_disi`dedir.
      const dis = new Set(ev.klasor_disi || []);
      const icerdekiler = (ev.dosyalar || []).filter((d) => !dis.has(d));
      if (ev.durum === "bitti" && icerdekiler.length) {
        if (is_.tur === "uretim") { for (const d of icerdekiler) ekleUretilen(kayit, d); sekmeGit("onizleme"); }
        else sekmeGit("degisiklik");
      }
    } else if (ev.tur === "tur_bitti" && sekme === "degisiklik") degisiklikCiz(govde);
  });
  const birak2 = kabukAbone(() => {
    if (durum.sagSekme === "degisiklikler" && sekme !== "degisiklik" && sekmeler.some(([a]) => a === "degisiklik")) {
      odak = durum.sagDosya || odak; sekmeGit("degisiklik");
    }
    if (kayit.oturum !== durum.aktifOturum && durum.aktifOturum && sekme === "degisiklik") degisiklikCiz(govde);
  });
  const acIstegi = (e) => {
    odak = e.detail?.yol || null;
    if (sekme === "degisiklik") degisiklikCiz(govde); else sekmeGit("degisiklik");
  };
  window.addEventListener("isci:degisiklik-ac", acIstegi);
  // Yapıtlar kartından: dosyayı önizlemede aç (yalnız üretim işlerinde Önizleme sekmesi var).
  const onizlemeIstegi = (e) => {
    if (!e.detail?.yol || !sekmeler.some(([a]) => a === "onizleme")) return;
    ekleUretilen(kayit, e.detail.yol);
    sekmeGit("onizleme");
  };
  window.addEventListener("isci:onizleme-ac", onizlemeIstegi);
  kok.birak = () => { birak1(); birak2(); window.removeEventListener("isci:degisiklik-ac", acIstegi); window.removeEventListener("isci:onizleme-ac", onizlemeIstegi); };

  sekmeCiz();
  govdeCiz();
  return kok;
}

function ekleUretilen(kayit, yol) {
  let i = kayit.uretilen.indexOf(yol);
  if (i < 0) { kayit.uretilen.push(yol); i = kayit.uretilen.length - 1; }
  kayit.secili = i;
}

// Sağ panel yuvasını aktif işe göre yönetir (app.js çağırır).
export function sagPaneliBagla(yuva) {
  let anahtar = null, panel = null;
  const ciz = () => {
    const is = durum.isler.find((i) => i.kimlik === durum.aktifIs) || null;
    const yeni = is ? is.kimlik + "|" + is.tur : "";
    if (yeni === anahtar) return;
    anahtar = yeni;
    panel?.birak?.();
    panel = is ? onizlemePaneli(is) : null;
    bosalt(yuva, panel || h("div.on-bos", "Bir iş seçin."));
  };
  kabukAbone(ciz);
  ciz();
}
