// Faz 2 eki: Beyin ekranları (Kokpit, Görevler, Arama, Gözden geçir) ve Kurallar düzenleyici.
// Beyin kasası yok ya da bozuksa hata penceresi değil boş durum + "Kasa bağla" yönlendirmesi gösterilir.
// Dışarıdan gelen hiçbir metin innerHTML ile basılmaz (görev başlığı, arama parçası, kural metni: hepsi metin düğümü).
import { h, bosalt, ikon, tost, hataTost, bekleyen, goreli, tabanAd, kisayolMetni } from "../temel.js";
import { istek } from "../servis.js";
import { klasorSec } from "../api.js";
import { simge } from "./simgeler.js";
import { ekranKaydet } from "./kayit.js";
import { aktifIsAl, kabukAbone, islerYenile } from "./kabuk.js";

const SEKMELER = [["kokpit", "Kokpit"], ["gorevler", "Görevler"], ["ara", "Arama"], ["gozden", "Gözden geçir"]];
const DURUMLAR = { inbox: "Gelen kutusu", active: "Aktif", waiting: "Bekliyor", blocked: "Engelli", done: "Bitti", cancelled: "İptal" };
const KAPALI = new Set(["done", "cancelled"]);
const DEGER_ADLARI = { ok: "Geçerli", succeeded: "Başarılı", available: "Yeni sürüm var", unknown: "Bilinmiyor", current: "Güncel", up_to_date: "Güncel" };
const ONBELLEK_MS = 60000;

// Sekmeler arasında korunan ekran durumu (ekran yeniden çizilince de kalır).
const oturum = { sekme: "kokpit", gorevFiltre: "acik", gorevTum: false, arama: { sorgu: "", sinirla: false, sonuc: null } };
const taslaklar = new Map(); // iş kimliği -> {sha, metin}: kaydedilmemiş kural taslağı

const sekmeAdi = (p) => (SEKMELER.some(([a]) => a === p) ? p : "kokpit");
const isParam = () => { const is = aktifIsAl(); return is ? { is: is.kimlik } : {}; };
const kisalt = (m, n) => (m.length > n ? m.slice(0, n - 1) + "…" : m);

/** Sorgu sözcüklerini <mark> ile vurgular; metin düğümleriyle kurulur (HTML yok). */
function vurgula(metin, sorgu) {
  const sozler = [...new Set(String(sorgu || "").split(/\s+/).filter((s) => s.length > 1))];
  if (!sozler.length) return [metin];
  const re = new RegExp("(" + sozler.map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")", "giu");
  return String(metin).split(re).map((p, i) => (i % 2 ? h("mark", p) : p));
}

function bosDurumKasa(kok, { is, hata, yenidenCiz }) {
  const kasaYolu = is?.beyin?.kasa;
  const alan = h("div.by-bag-form", { hidden: true });
  const durum = h("div.by-bag-durum", { role: "status", "aria-live": "polite" });
  async function bagla(kasa) {
    await bekleyen(dugme, async () => {
      try {
        const r = await istek("beyin.bagla", { is: is.kimlik, ...(kasa ? { kasa } : {}) });
        if (r?.durum === "bagli") { await islerYenile(); tost("Beyin bağlandı", is.ad); yenidenCiz(); return; }
        if (r?.durum === "elle") {
          bosalt(durum, h("p", "Bağlantı otomatik tamamlanamadı" + (r.hata ? ` (${r.hata})` : "") + ". Bu komutu bir terminalde çalıştırın:"),
            h("pre.ham.by-komut", r.komut || ""));
          return;
        }
        bosalt(durum, h("p", kasa ? "Seçilen klasör bir Beyin kasası değil (beyin.py ve .beyin-version bulunamadı)." : "Beyin kasası bulunamadı. Kasa klasörünü seçin."));
        alan.hidden = false;
        yol.focus();
      } catch (e) { hataTost(e, "Beyin bağlanamadı"); }
    });
  }
  const yol = h("input.girdi.mono", { type: "text", placeholder: "Kasa klasörü (ör. ~/Beyin)", "aria-label": "Beyin kasası klasörü", spellcheck: "false" });
  const sec = h("button.dugme", { type: "button", on: { click: async () => {
    try { const v = await klasorSec(yol.value || undefined); if (v) yol.value = v; } catch (e) { hataTost(e, "Klasör seçilemedi"); }
  } } }, ikon("klasor"), "Seç…");
  const tamam = h("button.dugme.birincil", { type: "button", on: { click: () => { if (yol.value.trim()) bagla(yol.value.trim()); else yol.focus(); } } }, "Bu kasayı bağla");
  alan.append(yol, sec, tamam);
  const dugme = h("button#beyin-kasa-bagla.dugme.birincil", { type: "button", disabled: !is, on: { click: () => bagla() } }, ikon("bag"), "Kasa bağla");
  bosalt(kok, h("div.bos-durum.orta.by-bos",
    h("span.by-bos-isaret", ikon("beyin")),
    h("h3", "Beyin kasası bağlı değil"),
    h("p", kasaYolu
      ? `Bu işin Beyin kasası bulunamadı (${kasaYolu}). Klasör taşınmış ya da silinmiş olabilir.`
      : is ? "Beyin, işlerin kalıcı belleği ve görev defteridir. Kasa bağlanınca Kokpit, Görevler, Arama ve Gözden geçir burada çalışır."
        : "Önce sol menüden bir iş seçin; Beyin kasası işe bağlanır."),
    h("p.soluk", "Yerel bellek (.isci/bellek) ve kurallar kasa olmadan da çalışmaya devam eder."),
    hata ? h("p.by-hata-not", hata) : null,
    h("div.dugmeler", dugme),
    alan, durum));
}

// ---------------------------------------------------------------- Beyin ekranı
function beyinEkrani() {
  let kok = null, govde = null, sekmeSatiri = null, ust = null;
  let canli = false, nesil = 0, kasaBagli = null, bagAbone = null, isImza = "";
  const onbellek = new Map();

  const gecersiz = (...adlar) => adlar.forEach((a) => onbellek.delete(a));
  async function veri(ad, yontem, params, zorla) {
    const o = onbellek.get(ad);
    if (!zorla && o && Date.now() - o.zaman < ONBELLEK_MS) return o.veri;
    const v = await istek(yontem, { ...isParam(), ...params });
    if (v?.bagli !== false && !v?.hata) onbellek.set(ad, { zaman: Date.now(), veri: v });
    return v;
  }

  function sekmeleriCiz() {
    bosalt(sekmeSatiri, SEKMELER.map(([ad, etiket]) => h("button.by-sekme", {
      type: "button", role: "tab", id: "beyin-sekme-" + ad, dataset: { sekme: ad },
      "aria-selected": String(oturum.sekme === ad), "aria-controls": "beyin-govde", tabindex: oturum.sekme === ad ? "0" : "-1",
      on: { click: () => git(ad), keydown: (e) => {
        const i = SEKMELER.findIndex(([a]) => a === ad);
        const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (!d) return;
        e.preventDefault();
        git(SEKMELER[(i + d + SEKMELER.length) % SEKMELER.length][0]);
        document.getElementById("beyin-sekme-" + oturum.sekme)?.focus();
      } },
    }, etiket)));
  }

  function git(ad) {
    if (location.hash === "#beyin/" + ad || !window.isciGit) { sekmeDegistir(ad); return; }
    window.isciGit("beyin/" + ad);
  }
  function sekmeDegistir(ad) {
    ad = sekmeAdi(ad);
    if (!canli) return;
    oturum.sekme = ad;
    sekmeleriCiz();
    yukle();
  }

  function ustCiz(durum) {
    const kasa = durum?.kasa;
    bosalt(ust,
      h("span.by-chip" + (kasa ? "" : ".yok"), { title: kasa || "" }, h("i.by-nokta" + (kasa ? ".iyi" : "")), kasa ? "Kasa: " + tabanAd(kasa) : "Kasa yok"),
      durum?.proje ? h("span.by-chip", simge("kod"), "Proje: " + durum.proje) : null,
      h("div.bosluk"),
      h("button#beyin-yenile.dugme.sade.kucuk", { type: "button", title: "Yenile", "aria-label": "Yenile", on: { click: () => { onbellek.clear(); yukle(true); } } }, ikon("yenile"), "Yenile"));
  }

  async function yukle(zorla = false) {
    const bu = ++nesil;
    bosalt(govde, h("div.yukleniyor", h("span.donen"), "Beyin okunuyor…"));
    let d;
    try { d = await istek("beyin.durum", isParam()); }
    catch (e) { if (bu === nesil && canli) { hataTost(e, "Beyin okunamadı"); bosalt(govde, h("div.by-serit.hata", e?.message || "Beyin okunamadı")); } return; }
    if (bu !== nesil || !canli) return;
    kasaBagli = !!d.bagli;
    ustCiz(d);
    if (!d.bagli) {
      sekmeSatiri.hidden = true;
      bosDurumKasa(govde, { is: aktifIsAl(), hata: null, yenidenCiz: () => { onbellek.clear(); yukle(); } });
      return;
    }
    sekmeSatiri.hidden = false;
    const ciz = { kokpit, gorevler, ara, gozden }[oturum.sekme];
    try { await ciz(bu, zorla); }
    catch (e) { if (bu === nesil && canli) { hataTost(e, "Beyin okunamadı"); bosalt(govde, h("div.by-serit.hata", e?.message || String(e))); } }
  }

  const sonuncu = (bu) => bu === nesil && canli;
  const hataSeridi = (r, tekrar) => (r?.hata ? h("div.by-serit.hata", { role: "alert" }, h("span", r.hata),
    tekrar ? h("button.dugme.kucuk", { type: "button", on: { click: tekrar } }, "Yeniden dene") : null) : null);

  // ---- Kokpit
  async function kokpit(bu, zorla) {
    const r = await veri("kokpit", "beyin.kokpit", {}, zorla);
    if (!sonuncu(bu)) return;
    if (r.bagli === false) { kasaBagli = false; return yukle(); }
    const BASLIK = { iyi: "Her şey yolunda", dikkat: "Dikkat edilmesi gerekenler var", sorun: "Beyin'de bir sorun var" };
    const dikkatSayisi = (r.maddeler || []).filter((m) => m.durum !== "iyi").length;
    const yonlendirme = { gelen_kutusu: "gozden", eskimis_gorev: "gorevler", gorev_sorunu: "gorevler" };
    bosalt(govde,
      hataSeridi(r, () => yukle(true)),
      h("section.kart.by-genel." + (r.durum || "iyi"), { "aria-label": "Genel durum" },
        h("span.by-genel-isaret", ikon(r.durum === "iyi" ? "uygula" : "bilgi")),
        h("div.by-genel-metin", h("h2", BASLIK[r.durum] || BASLIK.iyi),
          h("p", dikkatSayisi ? `${dikkatSayisi} başlık gözden geçirilmeli · ${r.acik_gorev ?? 0} açık görev` : `Tüm denetimler temiz · ${r.acik_gorev ?? 0} açık görev`)),
        h("code.by-genel-yol", { title: r.kasa }, r.kasa || "")),
      h("div.by-izgara", (r.maddeler || []).map((m) => {
        const hedef = yonlendirme[m.ad];
        const icerik = [h("div.by-metrik-ust", h("span.by-metrik-ad", m.etiket), h("i.by-nokta." + m.durum, { title: m.durum === "iyi" ? "Sorun yok" : m.durum === "sorun" ? "Sorun" : "Dikkat" })),
          h("div.by-deger", String(DEGER_ADLARI[m.deger] ?? m.deger)), h("div.by-metrik-alt", m.ayrinti || "")];
        return hedef ? h("button.by-metrik.tiklanir", { type: "button", dataset: { madde: m.ad }, title: "Ayrıntıya git", on: { click: () => git(hedef) } }, icerik)
          : h("div.by-metrik", { dataset: { madde: m.ad } }, icerik);
      })),
      (r.oneriler || []).length ? h("section.kart.by-oneriler", h("div.kart-baslik", h("h3", "Öneriler")),
        h("ul", r.oneriler.map((o) => h("li", o)))) : null);
  }

  // ---- Görevler
  async function gorevler(bu, zorla) {
    const r = await veri("gorevler" + (oturum.gorevTum ? "-hepsi" : ""), "beyin.gorevler", { hepsi: oturum.gorevTum }, zorla);
    if (!sonuncu(bu)) return;
    if (r.bagli === false) { kasaBagli = false; return yukle(); }
    let liste = r.gorevler || [];
    const listeKutu = h("div.by-gorev-kutu");

    function listeCiz() {
      const gorunen = liste.filter((g) => oturum.gorevFiltre === "tum" || (oturum.gorevFiltre === "acik") === !KAPALI.has(g.durum));
      bosalt(listeKutu, gorunen.length
        ? h("ul.by-gorevler", { "aria-label": "Görevler" }, gorunen.map(satir))
        : h("div.bos-durum", h("h3", liste.length ? "Bu filtrede görev yok" : "Henüz görev yok"),
          h("p", liste.length ? "Başka bir filtre seçin ya da yukarıdan yeni görev ekleyin." : "Yukarıdaki alana başlık yazıp Enter'a basarak ilk görevi ekleyin; Beyin kasasında tasks/ altında saklanır.")));
    }
    function satir(g) {
      const kapali = KAPALI.has(g.durum);
      const sec = h("select.secim.by-durum-sec", { "aria-label": `Durum: ${g.baslik}`, dataset: { durum: g.durum },
        on: { change: () => durumDegistir(g, sec.value, sec) } },
        Object.entries(DURUMLAR).map(([k, v]) => h("option", { value: k, selected: k === g.durum }, v)));
      const tik = h("button.by-tik", { type: "button", "aria-pressed": String(kapali), title: kapali ? "Yeniden aç" : "Bitti olarak işaretle",
        "aria-label": kapali ? "Görevi yeniden aç" : "Görevi bitti olarak işaretle",
        on: { click: () => durumDegistir(g, kapali ? "active" : "done", sec) } }, kapali ? ikon("uygula") : null);
      return h("li.by-gorev", { dataset: { id: g.id, durum: g.durum } }, tik,
        h("div.by-gorev-ana", h("div.by-gorev-baslik", g.baslik),
          g.aciklama ? h("div.by-gorev-aciklama", g.aciklama) : null,
          h("div.by-gorev-meta",
            g.proje ? h("span", g.proje) : null,
            g.sahip ? h("span", g.sahip.replace(/^isci-yonet:/, "işçi: ")) : null,
            g.guncelleme ? h("span", { title: g.guncelleme }, goreli(g.guncelleme)) : null)),
        sec);
    }
    async function durumDegistir(g, yeni, sec) {
      if (yeni === g.durum) return;
      sec.disabled = true;
      try {
        const s = await istek("beyin.gorev_durum", { ...isParam(), id: g.id, durum: yeni });
        if (s.hata || !s.gorev) {
          sec.value = g.durum;
          if (s.cakisma) { tost("Görev değişmiş", "Başka bir yerde güncellendi; liste yenileniyor.", "uyari"); gecersiz("gorevler", "gorevler-hepsi", "kokpit", "gozden"); yukle(true); return; }
          tost("Durum değiştirilemedi", s.hata || "Beyin yanıt vermedi", "hata");
          return;
        }
        Object.assign(g, { durum: s.gorev.durum, revizyon: s.gorev.revizyon, guncelleme: s.gorev.guncelleme || g.guncelleme });
        gecersiz("gorevler", "gorevler-hepsi", "kokpit", "gozden");
        listeCiz();
        sayiGuncelle();
      } catch (e) { sec.value = g.durum; hataTost(e, "Durum değiştirilemedi"); }
      finally { sec.disabled = false; }
    }

    const filtre = h("div.parcali", { role: "group", "aria-label": "Görev filtresi" });
    function sayiGuncelle() {
      const a = liste.filter((g) => !KAPALI.has(g.durum)).length;
      const k = liste.length - a;
      bosalt(filtre, [["acik", `Açık ${a}`], ["kapali", `Kapalı ${k}`], ["tum", `Tümü ${liste.length}`]].map(([ad, et]) =>
        h("button", { type: "button", "aria-pressed": String(oturum.gorevFiltre === ad), dataset: { filtre: ad },
          on: { click: () => { oturum.gorevFiltre = ad; sayiGuncelle(); listeCiz(); } } }, et)));
    }

    const baslik = h("input.girdi", { type: "text", id: "beyin-gorev-baslik", maxlength: "200", placeholder: "Yeni görev…", "aria-label": "Yeni görev başlığı", autocomplete: "off" });
    const aciklama = h("textarea.metin-alani.by-aciklama-alan", { id: "beyin-gorev-aciklama", rows: "2", placeholder: "Açıklama (isteğe bağlı)", "aria-label": "Görev açıklaması", hidden: true });
    const ekleDugme = h("button#beyin-gorev-ekle.dugme.birincil", { type: "button", on: { click: ekle } }, ikon("yeni"), "Ekle");
    async function ekle() {
      const b = baslik.value.trim();
      if (!b) { baslik.focus(); return; }
      await bekleyen(ekleDugme, async () => {
        try {
          const s = await istek("beyin.gorev_olustur", { ...isParam(), baslik: b, aciklama: aciklama.value.trim() });
          if (s.hata || !s.gorev) { tost("Görev oluşturulamadı", s.hata || "Beyin yanıt vermedi", "hata"); return; }
          liste = [s.gorev, ...liste];
          baslik.value = ""; aciklama.value = ""; aciklama.hidden = true;
          oturum.gorevFiltre = oturum.gorevFiltre === "kapali" ? "acik" : oturum.gorevFiltre;
          gecersiz("gorevler", "gorevler-hepsi", "kokpit", "gozden");
          sayiGuncelle(); listeCiz();
          tost("Görev eklendi", kisalt(s.gorev.baslik, 60));
          baslik.focus();
        } catch (e) { hataTost(e, "Görev oluşturulamadı"); }
      });
    }
    baslik.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); ekle(); } });
    const proje = r.proje;
    sayiGuncelle();
    listeCiz();
    bosalt(govde,
      hataSeridi(r, () => yukle(true)),
      h("section.kart.by-yeni", h("div.by-yeni-satir", baslik,
        h("button.dugme.sade.kucuk", { type: "button", "aria-expanded": "false", on: { click: (e) => {
          aciklama.hidden = !aciklama.hidden; e.currentTarget.setAttribute("aria-expanded", String(!aciklama.hidden)); if (!aciklama.hidden) aciklama.focus(); } } }, "Açıklama"),
        ekleDugme), aciklama),
      h("div.by-arac", filtre, proje ? h("label.onay-kutusu.by-tum", h("input", { type: "checkbox", id: "beyin-gorev-tum", checked: oturum.gorevTum,
        on: { change: (e) => { oturum.gorevTum = e.target.checked; yukle(); } } }), `Tüm projeler (şu an: ${proje})`) : null),
      h("section.kart.by-liste-kart", listeKutu));
  }

  // ---- Arama
  async function ara(bu) {
    const a = oturum.arama;
    const proje = (aktifIsAl()?.beyin?.proje) || null;
    const girdi = h("input.girdi", { type: "search", id: "beyin-ara-girdi", value: a.sorgu, placeholder: "Beyin'de ara: karar, kural, görev, not…", "aria-label": "Beyin'de ara", autocomplete: "off", spellcheck: "false" });
    const sonucKutu = h("div.by-sonuclar", { "aria-live": "polite" });
    const dugme = h("button#beyin-ara-dugme.dugme.birincil", { type: "button", on: { click: calistir } }, "Ara");
    async function calistir() {
      const q = girdi.value.trim();
      if (!q) { girdi.focus(); return; }
      a.sorgu = q;
      await bekleyen(dugme, async () => {
        bosalt(sonucKutu, h("div.yukleniyor", h("span.donen"), "Aranıyor…"));
        try {
          const r = await istek("beyin.ara", { ...isParam(), sorgu: q, proje_sinirla: a.sinirla });
          a.sonuc = r;
          if (r.bagli === false) { kasaBagli = false; yukle(); return; }
          sonuclariCiz();
        } catch (e) { bosalt(sonucKutu); hataTost(e, "Arama başarısız"); }
      });
    }
    function sonuclariCiz() {
      const r = a.sonuc;
      if (!r) { bosalt(sonucKutu, h("div.bos-durum", h("h3", "Beyin'de ara"), h("p", "Kararlar, kurallar, görevler ve notlar arasında kaynak göstererek arar. Sonuçlar yalnız okunur."))); return; }
      if (r.hata) { bosalt(sonucKutu, h("div.by-serit.hata", { role: "alert" }, r.hata)); return; }
      if (r.bos || !(r.sonuclar || []).length) { bosalt(sonucKutu, h("div.bos-durum", h("h3", "Eşleşen kayıt yok"), h("p", `“${a.sorgu}” için sonuç bulunamadı. Daha kısa ya da farklı bir sözcük deneyin.`))); return; }
      bosalt(sonucKutu, h("div.by-sonuc-ozet", `${r.sonuclar.length} sonuç${r.kesildi ? " (kısaltıldı)" : ""}`),
        h("ul.by-sonuc-liste", r.sonuclar.map((s) => h("li.by-sonuc", { dataset: { id: s.id } },
          h("div.by-sonuc-ust", h("strong", vurgula(s.baslik, a.sorgu)),
            s.tur && s.tur !== "not" ? h("span.rozet", s.tur === "task" ? "görev" : s.tur) : null,
            s.durum ? h("span.rozet.cerceve", DURUMLAR[s.durum] || s.durum) : null),
          h("p.by-sonuc-parca", vurgula(s.parca, a.sorgu)),
          h("code.by-sonuc-yol", { title: s.kaynak }, s.kaynak)))));
    }
    girdi.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); calistir(); } });
    bosalt(govde,
      h("div.by-ara-satir", h("div.ara-kutu", ikon("ara"), girdi), dugme),
      proje ? h("label.onay-kutusu.by-tum", h("input", { type: "checkbox", id: "beyin-ara-sinirla", checked: a.sinirla,
        on: { change: (e) => { a.sinirla = e.target.checked; } } }), `Yalnız “${proje}” projesinde ara`) : null,
      sonucKutu);
    sonuclariCiz();
    if (!a.sonuc) girdi.focus();
  }

  // ---- Gözden geçir
  async function gozden(bu, zorla) {
    const r = await veri("gozden", "beyin.gozden_gecir", {}, zorla);
    if (!sonuncu(bu)) return;
    if (r.bagli === false) { kasaBagli = false; return yukle(); }
    const kutu = (ad, baslik, sayi, govdeEl, ek) => h("section.kart.by-kart", { dataset: { kart: ad } },
      h("div.kart-baslik", h("h3", baslik), sayi != null ? h("span.rozet", String(sayi)) : null, ek ? h("span.sag.soluk", ek) : null), govdeEl);
    const satirlar = (l, bos, ek) => (l?.length ? h("ul.by-satirlar", l.map((s) => h("li",
      h("div.by-satir-ana", h("span.by-satir-baslik", s.baslik || tabanAd(s.yol).replace(/\.md$/i, "")),
        s.gun != null ? h("span.by-satir-gun", `${Math.round(s.gun)} gün`) : s.tarih ? h("span.by-satir-gun", s.gecikme_gun ? `${s.tarih} · ${s.gecikme_gun} gün gecikti` : s.tarih) : null),
      h("code.by-satir-yol", { title: s.yol }, s.yol || ""),
      ek ? ek(s) : null))) : h("p.by-bos-satir", bos));
    const g = r.gelen_kutusu || {};
    bosalt(govde,
      hataSeridi(r, () => yukle(true)),
      h("div.by-ozet-izgara",
        h("div.by-ozet" + (g.dikkat ? ".dikkat" : ""), h("span.by-ozet-sayi", String(g.sayi ?? 0)), h("span.by-ozet-ad", "Gelen kutusu"),
          h("span.by-ozet-not", g.sayi ? `En eski ${Math.round(g.en_eski_gun ?? 0)} gün önce` : "İşlenmemiş not yok")),
        h("div.by-ozet", h("span.by-ozet-sayi", String(r.acik_gorev ?? 0)), h("span.by-ozet-ad", "Açık görev"),
          h("span.by-ozet-not", r.esik_gun ? `${r.esik_gun} günden eskiler eskimiş sayılır` : "")),
        h("div.by-ozet" + ((r.eskimis_gorevler || []).length ? ".dikkat" : ""), h("span.by-ozet-sayi", String((r.eskimis_gorevler || []).length)), h("span.by-ozet-ad", "Eskiyen görev"),
          h("span.by-ozet-not", "Uzun süredir güncellenmedi")),
        h("div.by-ozet", h("span.by-ozet-sayi", String((r.vadesi_gelen || []).length)), h("span.by-ozet-ad", "Tarihi gelen inceleme"),
          h("span.by-ozet-not", "Yeniden bakılması istenen notlar"))),
      h("div.by-kartlar",
        kutu("eskimis", "Eskiyen görevler", (r.eskimis_gorevler || []).length, satirlar(r.eskimis_gorevler, "Eskiyen görev yok.")),
        kutu("tarihsiz", "Tarihsiz görevler", (r.tarihsiz_gorevler || []).length, satirlar(r.tarihsiz_gorevler, "Tarihsiz görev yok.")),
        kutu("konular", "Eskiyen konular", (r.konular || []).length, satirlar(r.konular, "Eskiyen konu yok.")),
        kutu("vadesi", "Tarihi gelen incelemeler", (r.vadesi_gelen || []).length, satirlar(r.vadesi_gelen, "Tarihi gelen inceleme yok.")),
        kutu("notlar", "Son notlar", (r.son_notlar || []).length, satirlar(r.son_notlar, "Son günlerde yeni not yok."), "son 7 gün"),
        kutu("gelen", "Gelen kutusu klasörleri", (g.klasorler || []).length,
          (g.klasorler || []).length ? h("ul.by-satirlar", g.klasorler.map((k) => h("li", h("code.by-satir-yol", k)))) : h("p.by-bos-satir", "İşlenecek klasör yok."))),
      (r.oneriler || []).length ? h("section.kart.by-oneriler", h("div.kart-baslik", h("h3", "Öneriler")), h("ul", r.oneriler.map((o) => h("li", o)))) : null);
  }

  return {
    ad: "beyin", baslik: "Beyin", menu: "Beyin", ikon: "beyin", bolum: "genel", sira: 20,
    ciz(k, parametre) {
      kok = k;
      canli = true;
      oturum.sekme = sekmeAdi(parametre || oturum.sekme);
      ust = h("div.by-ust");
      sekmeSatiri = h("div.by-sekmeler", { role: "tablist", "aria-label": "Beyin bölümleri" });
      govde = h("div#beyin-govde.by-govde", { role: "tabpanel", tabindex: "-1" });
      bosalt(k, h("div.by", ust, sekmeSatiri, govde));
      sekmeleriCiz();
      isImza = (aktifIsAl()?.kimlik || "") + "|" + (aktifIsAl()?.beyin?.kasa || "");
      bagAbone?.();
      bagAbone = kabukAbone(() => {
        const imza = (aktifIsAl()?.kimlik || "") + "|" + (aktifIsAl()?.beyin?.kasa || "");
        if (canli && imza !== isImza) { isImza = imza; onbellek.clear(); yukle(); }
      });
      yukle();
    },
    parametre(p) { sekmeDegistir(p); },
    birak() { canli = false; nesil++; bagAbone?.(); bagAbone = null; },
  };
}

// ---------------------------------------------------------------- Kurallar düzenleyici
function kurallarEkrani() {
  let canli = false, nesil = 0, bagAbone = null, isKimlik = "";

  async function ciz(kok) {
    const bu = ++nesil;
    const is = aktifIsAl();
    isKimlik = is?.kimlik || "";
    if (!is) {
      bosalt(kok, h("div.bos-durum.orta", h("h3", "Bir iş seçin"), h("p", "Kurallar işe özeldir. Sol menüden bir iş seçin; modeller o işte çalışırken bu kuralları görür.")));
      return;
    }
    bosalt(kok, h("div.yukleniyor", h("span.donen"), "Kurallar okunuyor…"));
    let r;
    try { r = await istek("kural.oku", { is: is.kimlik }); }
    catch (e) { if (bu === nesil && canli) { bosalt(kok, h("div.by-serit.hata", e?.message || "Kurallar okunamadı")); hataTost(e, "Kurallar okunamadı"); } return; }
    if (bu !== nesil || !canli) return;
    duzenleyici(kok, is, r);
  }

  function duzenleyici(kok, is, ilk) {
    const durum = { sha: ilk.sha256 ?? null, kayitli: ilk.icerik || "", yer: ilk.yer, kaynak: ilk.kaynak, uyari: ilk.uyari || null, genel: ilk.genel || [] };
    const taslak = taslaklar.get(is.kimlik);
    let taslakGeri = false;
    const alan = h("textarea#kurallar-metin.ku-editor", { spellcheck: "false", "aria-label": "Kurallar.md içeriği", placeholder: "Bu işte modellerin uyması gereken kuralları madde madde yazın…\n\n- Her zaman Türkçe yaz\n- Testleri çalıştırmadan bitti deme" });
    alan.value = durum.kayitli;
    if (taslak && taslak.sha === durum.sha && taslak.metin !== durum.kayitli) { alan.value = taslak.metin; taslakGeri = true; }

    const yerChip = h("span.by-chip.ku-yer", h("i.by-nokta.iyi"));
    const degisti = h("span.ku-degisti", { hidden: true }, "Kaydedilmemiş değişiklik");
    const sayac = h("span.ku-sayac.soluk");
    const kaydet = h("button#kurallar-kaydet.dugme.birincil", { type: "button", on: { click: kaydetFn } }, "Kaydet", h("span.kisa", kisayolMetni("S")));
    const gerial = h("button#kurallar-gerial.dugme", { type: "button", on: { click: () => { alan.value = durum.kayitli; guncelle(); alan.focus(); } } }, "Geri al");
    const serit = h("div.by-seritler");
    const genelKutu = h("div.ku-genel-liste");

    function yerCiz() {
      bosalt(yerChip, h("i.by-nokta.iyi"), durum.yer === "beyin" ? "Beyin kasası" : "Yerel dosya", h("code", durum.kaynak || ""));
      yerChip.title = durum.kaynak || "";
    }
    function seritCiz() {
      bosalt(serit,
        durum.uyari === "beyin_yok" ? h("div.by-serit.uyari", { role: "status" }, "Bu iş Beyin'e bağlı ama kasa bulunamadı; kurallar yerel dosyaya yazılıyor.") : null,
        taslakGeri ? h("div.by-serit.bilgi", { role: "status" }, "Kaydedilmemiş taslağınız geri yüklendi.") : null,
        durum.cakisma ? h("div#kurallar-cakisma.by-serit.uyari", { role: "alert" },
          h("span", "Dosya değişti, yeniden yükle. Kurallar siz düzenlerken başka bir yerde güncellenmiş."),
          h("button.dugme.kucuk", { type: "button", id: "kurallar-yukle", on: { click: () => yenidenYukle(false) } }, "Yeniden yükle"),
          h("button.dugme.kucuk", { type: "button", id: "kurallar-koru", title: "Güncel dosyayı alır, yazdığınız metni korur; kaydedince dosyanın yerine geçer", on: { click: () => yenidenYukle(true) } }, "Metnimi koru")) : null);
    }
    function guncelle() {
      const kirli = alan.value !== durum.kayitli;
      degisti.hidden = !kirli;
      kaydet.disabled = !kirli;
      gerial.disabled = !kirli;
      sayac.textContent = `${alan.value.length.toLocaleString("tr-TR")} karakter`;
      if (kirli) taslaklar.set(is.kimlik, { sha: durum.sha, metin: alan.value }); else taslaklar.delete(is.kimlik);
    }
    async function yenidenYukle(metniKoru) {
      try {
        const y = await istek("kural.oku", { is: is.kimlik });
        const benim = alan.value;
        Object.assign(durum, { sha: y.sha256 ?? null, kayitli: y.icerik || "", yer: y.yer, kaynak: y.kaynak, uyari: y.uyari || null, genel: y.genel || [], cakisma: false });
        alan.value = metniKoru ? benim : durum.kayitli;
        taslakGeri = false;
        yerCiz(); seritCiz(); genelCiz(); guncelle();
      } catch (e) { hataTost(e, "Kurallar okunamadı"); }
    }
    async function kaydetFn() {
      if (alan.value === durum.kayitli) return;
      await bekleyen(kaydet, async () => {
        try {
          const s = await istek("kural.yaz", { is: is.kimlik, icerik: alan.value, sha256: durum.sha });
          Object.assign(durum, { sha: s.sha256 ?? null, kayitli: alan.value, yer: s.yer || durum.yer, kaynak: s.kaynak || durum.kaynak, cakisma: false });
          taslakGeri = false;
          yerCiz(); seritCiz(); guncelle();
          tost("Kurallar kaydedildi", durum.yer === "beyin" ? "Beyin kasası" : "Yerel dosya");
        } catch (e) {
          if (e?.kod === "cakisma") { durum.cakisma = true; seritCiz(); document.getElementById("kurallar-yukle")?.focus(); return; }
          hataTost(e, "Kurallar kaydedilemedi");
        }
      });
      guncelle(); // bekleyen() düğmeyi yeniden açar; kirli durumuna göre tekrar ayarla
    }
    function genelCiz() {
      bosalt(genelKutu, durum.genel.length
        ? durum.genel.map((g) => h("div.ku-genel", h("code.ku-genel-kaynak", { title: g.kaynak }, g.kaynak), h("pre.ku-genel-metin", g.metin)))
        : h("p.by-bos-satir", durum.yer === "beyin" ? "Beyin kasasında genel kural bulunamadı." : "Genel kurallar Beyin kasası bağlı işlerde gösterilir."));
    }

    alan.addEventListener("input", guncelle);
    alan.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") { e.preventDefault(); kaydetFn(); }
      else if (e.key === "Tab" && !e.shiftKey && !e.metaKey && !e.ctrlKey && !e.altKey) {
        // Girinti: odağı kaybetmek yerine iki boşluk ekle; Esc ile Tab sonra odağı bırakır.
        e.preventDefault();
        const { selectionStart: a, selectionEnd: b } = alan;
        alan.setRangeText("  ", a, b, "end");
        guncelle();
      }
    });

    bosalt(kok, h("div.ku",
      h("div.ku-ust",
        h("div.ku-baslik", h("h2", "Kurallar"), h("p", `${is.ad} işinde çalışan her model bu kuralları oturum başında görür; değişiklik yeni oturumlarda geçerli olur.`))),
      h("div.ku-arac", yerChip, h("div.ku-eylem", degisti, sayac, gerial, kaydet)),
      serit,
      h("div.ku-govde",
        h("section.kart.ku-editor-kart", h("div.kart-baslik", h("h3", "Bu işin kuralları"), h("span.sag.soluk", "Markdown")), alan),
        h("aside.kart.ku-genel-kart", { "aria-label": "Genel kurallar" },
          h("div.kart-baslik", h("h3", "Genel kurallar"), h("span.rozet.cerceve", "salt okunur")),
          genelKutu))));
    yerCiz(); seritCiz(); genelCiz(); guncelle();
  }

  return {
    ad: "kurallar", baslik: "Kurallar", menu: "Kurallar", ikon: "kurallar", bolum: "bu_iste", sira: 20,
    ciz(kok) {
      canli = true;
      bagAbone?.();
      bagAbone = kabukAbone(() => { if (canli && (aktifIsAl()?.kimlik || "") !== isKimlik) ciz(kok); });
      return ciz(kok);
    },
    birak() { canli = false; nesil++; bagAbone?.(); bagAbone = null; },
  };
}

ekranKaydet(beyinEkrani());
ekranKaydet(kurallarEkrani());
