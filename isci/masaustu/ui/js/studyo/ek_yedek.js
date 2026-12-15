// Faz 2 eki: kota dolunca / hata olunca yedek model önerisi (yedek_oneri kartı) ve model geçişi ayracı (model_gecisi).
// Otomatik geçiş yoktur: kart yalnız kullanıcı "Evet" / "Başka model" dediğinde `yedek.karar` çağırır.
// Dışarıdan gelen metin (son istek, model adı) yalnız metin düğümü olarak basılır.
import { h, ikon, isciCip, ISCILER, saatMetni, hataTost } from "../temel.js";
import { kartKaydet, kayitliEkranlar } from "./kayit.js";

const ad = (m) => ISCILER[m]?.ad || m || "Model";
const KISA = 140;

// Hata türüne göre durum cümlesi ("Claude Code kotası doldu"); ek almayan, ad-tamlaması kalıpları.
const NEDEN = {
  kota: (m) => `${ad(m)} kotası doldu`,
  giris: (m) => `${ad(m)} için giriş gerekiyor`,
  kurulu_degil: (m) => `${ad(m)} bu bilgisayarda kurulu değil`,
  ag: (m) => `${ad(m)} şu an yanıt vermiyor (ağ hatası)`,
  protokol: (m) => `${ad(m)} ile iletişim kurulamadı`,
  diger: (m) => `${ad(m)} bu adımda hata verdi`,
};
const BASLIK = { kota: "Kota doldu", giris: "Giriş gerekiyor", kurulu_degil: "Model kurulu değil", ag: "Bağlantı sorunu", protokol: "İletişim hatası", diger: "Model hata verdi" };

const kisalt = (s, n = KISA) => { const t = String(s || "").replace(/\s+/g, " ").trim(); return t.length > n ? t.slice(0, n - 1) + "…" : t; };

function modelleriGit() {
  const hedef = kayitliEkranlar().some((e) => e.ad === "modeller") ? "modeller" : "ayarlar";
  window.isciGit?.(hedef);
}

function yedekKarti(olay, baglam) {
  const kok = h("div.ak-oge.ak-yedek", { role: "group", "aria-label": "Yedek model önerisi", dataset: { oge: "yedek", kimlik: olay.kimlik } });
  let son = olay;
  let mesgul = false; // ilk tıklamada hemen kilit: çift tık ikinci istek göndermez

  const baslik = h("div.yedek-baslik");
  const metin = h("div.yedek-metin");
  const istek = h("div.yedek-istek");
  const alt = h("div.yedek-alt");
  const sonuc = h("div.yedek-sonuc", { role: "status" });
  kok.append(baslik, metin, istek, alt, sonuc);

  const dugmeler = [];
  const kilitle = (b) => { for (const d of dugmeler) d.disabled = b; };

  async function karar(secim, model) {
    if (mesgul || kok.classList.contains("cevaplandi")) return;
    mesgul = true;
    kilitle(true);
    kok.classList.add("isleniyor");
    try {
      const r = await baglam.istek("yedek.karar", { oturum: baglam.oturum, oneri: son.kimlik, karar: secim, ...(model ? { model } : {}) });
      if (r?.durum === "zaten_cevaplandi") { kapat("zaten"); return; }
      // Sunucu cevap olayını da yayınlar (guncelle çağırır); gecikirse yerelde kilitli kalsın.
      if (!kok.classList.contains("cevaplandi")) guncelle({ ...son, durum: secim === "bekle" ? "bekle" : "kabul", yedek: model || son.yedek });
    } catch (e) {
      mesgul = false;
      kilitle(false);
      hataTost(e, "Yedek model seçilemedi");
    } finally {
      kok.classList.remove("isleniyor");
    }
  }

  function kapat(durum) {
    kok.classList.add("cevaplandi");
    kok.dataset.durum = durum;
    kilitle(true);
    alt.hidden = true;
    sonuc.hidden = false;
    sonuc.textContent = durum === "kabul" ? `${ad(son.yedek)} ile sürdürüldü` : durum === "bekle" ? "Beklemede: model değişmedi" : "Bu öneri zaten cevaplandı";
  }

  function ciz() {
    const adaylar = Array.isArray(son.adaylar) ? son.adaylar : [];
    const yok = !son.yedek;
    kok.dataset.hataTuru = son.hata_turu || "diger";
    kok.classList.toggle("yok", yok);
    dugmeler.length = 0;
    baslik.replaceChildren(h("span.yedek-ikon", ikon("bilgi")), h("strong", yok ? "Yedek model yok" : BASLIK[son.hata_turu] || BASLIK.diger),
      isciCip(son.model));
    const neden = (NEDEN[son.hata_turu] || NEDEN.diger)(son.model);
    const sifirla = son.hata_turu === "kota" && son.sifirlanma ? ` (sıfırlanma ${saatMetni(son.sifirlanma).replace(/^bugün /, "")})` : "";
    metin.textContent = yok
      ? `${neden}${sifirla}. Kullanabileceğiniz başka bir model bulunamadı: bu iş için izinli, kurulu, girişli ve kotası dolu olmayan model yok.`
      : `${neden}${sifirla}. Bu adımı ${ad(son.yedek)} ile sürdüreyim mi?`;
    istek.hidden = !son.son_istek;
    istek.replaceChildren(h("span.yedek-istek-etiket", "Yeniden gönderilecek istek"), h("q.yedek-istek-metin", { title: son.son_istek || "" }, kisalt(son.son_istek)));
    if (yok) istek.hidden = true;

    const evet = h("button.dugme.birincil.kucuk", { type: "button", dataset: { karar: "kabul" }, on: { click: () => karar("kabul") } }, `Evet, ${ad(son.yedek)} ile sürdür`);
    const bekle = h("button.dugme.kucuk", { type: "button", dataset: { karar: "bekle" }, on: { click: () => karar("bekle") } }, yok ? "Tamam" : "Bekle");
    const git = h("button.dugme.kucuk", { type: "button", dataset: { karar: "modeller" }, on: { click: modelleriGit } }, "Modeller ekranına git");
    if (yok) alt.replaceChildren(git, bekle), dugmeler.push(bekle);
    else {
      dugmeler.push(evet, bekle);
      const parcalar = [evet, bekle];
      if (adaylar.length > 1) {
        const sec = h("select.yedek-sec", { "aria-label": "Başka model" }, adaylar.map((m) => h("option", { value: m }, ad(m))));
        sec.value = adaylar.find((m) => m !== son.yedek) || adaylar[0];
        const baska = h("button.dugme.kucuk", { type: "button", dataset: { karar: "baska" }, on: { click: () => karar("baska", sec.value) } }, "Başka model");
        dugmeler.push(sec, baska);
        parcalar.push(h("span.yedek-baska", sec, baska));
      }
      alt.replaceChildren(...parcalar);
    }
    alt.hidden = false;
    sonuc.hidden = true;
  }

  function guncelle(yeni) {
    son = { ...son, ...yeni };
    ciz();
    if (son.durum && son.durum !== "bekliyor") kapat(son.durum);
    else { mesgul = false; kok.classList.remove("cevaplandi"); delete kok.dataset.durum; }
  }
  kok.guncelle = guncelle;
  guncelle(olay);
  return kok;
}

function gecisAyraci(olay, baglam) {
  const neden = olay.neden === "yedek" ? "yedek model" : olay.neden && olay.neden !== "kullanici" ? olay.neden : "";
  const kok = h("div.ak-oge.model-gecisi", { role: "separator", "aria-label": `Model geçişi: ${ad(olay.onceki)} → ${ad(olay.yeni)}`, dataset: { oge: "model-gecisi", onceki: olay.onceki || "", yeni: olay.yeni || "" } },
    h("span.cizgi"),
    h("span.gecis-icerik", isciCip(olay.onceki), h("span.gecis-ok", { "aria-hidden": "true" }, "→"), isciCip(olay.yeni),
      neden ? h("span.gecis-neden", neden) : null),
    h("span.cizgi"));
  if (baglam?.canli) {
    // Üst çubuktaki model seçici ve oturum meta'sı yeni modeli göstersin.
    try { const m = baglam.meta?.(); if (m) m.model = olay.yeni; } catch { /* meta yok */ }
    queueMicrotask(() => {
      const sec = kok.closest(".sohbet")?.querySelector(".model-secici");
      if (sec && [...sec.options].some((o) => o.value === olay.yeni)) sec.value = olay.yeni;
    });
  }
  return kok;
}

kartKaydet("yedek_oneri", yedekKarti);
kartKaydet("model_gecisi", gecisAyraci);
