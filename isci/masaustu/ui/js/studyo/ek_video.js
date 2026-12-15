// Faz 2 eki: video ve ses önizleme oynatıcısı. Kayıtlar kayit.js üzerinden yapılır; paylaşılan dosyaya dokunulmaz.
// Oynatıcı dosyayı yerel yoldan açar (asset protokolü); içerik servisten geçmez. Oynatılamazsa sistem oynatıcısına yönlendirir.
import { h, bosalt, ikon, tost, hataTost, tabanAd } from "../temel.js";
import { istek } from "../servis.js";
import { klasorAc } from "../api.js";
import { onizlemeKaydet } from "./kayit.js";

const VIDEO_UZ = /\.(mp4|mov|webm|mkv|avi|m4v)$/i;
const SES_UZ = /\.(mp3|wav|ogg|m4a|flac|aac)$/i;
const HIZLAR = [0.5, 0.75, 1, 1.25, 1.5, 2];
const hizMetni = (x) => String(x).replace(".", ",") + "×";
const iki = (n) => String(n).padStart(2, "0");

export function sureMetni(sn) {
  if (typeof sn !== "number" || !Number.isFinite(sn) || sn < 0) return null;
  const t = Math.round(sn), s = t % 60, d = Math.floor(t / 60) % 60, sa = Math.floor(t / 3600);
  return sa ? `${sa}:${iki(d)}:${iki(s)}` : `${d}:${iki(s)}`;
}
export function boyutMetni(n) {
  if (typeof n !== "number" || n < 0) return null;
  return n >= 1073741824 ? (n / 1073741824).toFixed(1).replace(".", ",") + " GB"
    : n >= 1048576 ? (n / 1048576).toFixed(1).replace(".", ",") + " MB"
      : n >= 1024 ? Math.round(n / 1024) + " KB" : n + " B";
}

// İş klasörüne göre göreli yoldan mutlak yol (onizleme.js'deki ile aynı ayraç kuralı).
const mutlakYol = (klasor, yol) => {
  const ayrac = /\\/.test(klasor) && !/\//.test(klasor) ? "\\" : "/";
  return klasor.replace(/[\\/]+$/, "") + ayrac + String(yol || "").replace(/^[\\/]+/, "").replace(/[\\/]/g, ayrac);
};

/** Oynatıcı: sahne (video/audio) + denetim çubuğu (hız, döngü, sistem oynatıcısı) + bilgi çubuğu. */
function oynatici(is_, yol, tur, ilk = {}) {
  const ses = tur === "ses";
  const kok = h("div.video-kutu", { tabindex: "0", dataset: { tur }, role: "group",
    "aria-label": (ses ? "Ses" : "Video") + " oynatıcı: " + tabanAd(yol),
    title: "Boşluk: oynat/duraklat · ←/→: 5 sn · ↑/↓: ses · M: sessiz · L: döngü" });
  const sahne = h("div.video-sahne", { dataset: { tur } });
  const denetim = h("div.video-denetim", { hidden: true });
  const bilgiCubugu = h("div.video-bilgi");
  bosalt(kok, sahne, denetim, bilgiCubugu);

  let bilgi = { boyut: ilk.boyut ?? null, sure: null, genislik: null, yukseklik: null, kodek: null, mime: null };
  let mutlak = ilk.yol || null;
  let medya = null;

  const bilgiCiz = () => {
    const parcalar = [
      ["sure", sureMetni(bilgi.sure), "Süre"],
      ["cozunurluk", !ses && bilgi.genislik && bilgi.yukseklik ? `${bilgi.genislik}×${bilgi.yukseklik}` : null, "Çözünürlük"],
      ["boyut", boyutMetni(bilgi.boyut), "Boyut"],
      ["kodek", bilgi.kodek ? String(bilgi.kodek).toUpperCase() : null, "Kodek"],
    ].filter((p) => p[1]);
    bosalt(bilgiCubugu, parcalar.length
      ? parcalar.map(([alan, deger, etiket]) => h("span.vb-oge", { dataset: { alan }, title: etiket }, deger))
      : h("span.vb-oge.sessiz", "Bilgi okunuyor…"));
  };
  bilgiCiz();

  const acSistem = () => klasorAc(mutlak || mutlakYol(is_.klasor || "", yol)).catch((e) => hataTost(e, "Sistem oynatıcısı açılamadı"));
  const kaydetDugme = () => {
    if (is_.tur !== "uretim") return null;
    const d = h("button.dugme.kucuk.video-kaydet", { type: "button", on: { click: async () => {
      d.disabled = true;
      try {
        const s = await istek("cikti.kaydet", { is: is_.kimlik, yol });
        tost(s?.zaten ? "Zaten çıktılarda" : "Çıktılara kaydedildi", s?.hedef || yol);
      } catch (e) { hataTost(e, "Çıktılara kaydedilemedi"); } finally { d.disabled = false; }
    } } }, ikon("uygula"), "Çıktılara Kaydet");
    return d;
  };

  // Oynatılamayan dosya için sakin geri dönüş: ne olduğunu söyler, sistem oynatıcısı ve kaydetme seçenekleri sunar.
  const yedekGoster = (baslik, aciklama) => {
    kok.classList.add("yedek");
    denetim.hidden = true;
    medya?.pause?.();
    bosalt(sahne, h("div.video-yedek", { role: "status" },
      h("span.video-yedek-ikon", ikon("oynat")),
      h("div.video-yedek-metin", h("strong", baslik), h("span", aciklama)),
      h("div.video-yedek-dugmeler",
        h("button.dugme.kucuk.birincil.video-sistem", { type: "button", on: { click: acSistem } }, ikon("klasor"), "Sistem oynatıcısında aç"),
        kaydetDugme())));
  };

  const denetimKur = () => {
    const hizGrubu = h("div.video-hiz-grup", { role: "group", "aria-label": "Oynatma hızı" },
      HIZLAR.map((x) => h("button.video-hiz", { type: "button", dataset: { hiz: String(x) }, "aria-pressed": String(x === 1),
        on: { click: () => { medya.playbackRate = x; hizEsle(); } } }, hizMetni(x))));
    const dongu = h("button.dugme.sade.kucuk.video-dongu", { type: "button", "aria-pressed": "false", title: "Döngü (L)",
      on: { click: () => { medya.loop = !medya.loop; donguEsle(); } } }, ikon("yenile"), "Döngü");
    const hizEsle = () => { for (const b of hizGrubu.children) b.setAttribute("aria-pressed", String(Number(b.dataset.hiz) === medya.playbackRate)); };
    const donguEsle = () => dongu.setAttribute("aria-pressed", String(medya.loop));
    medya.addEventListener("ratechange", hizEsle);
    bosalt(denetim, hizGrubu, dongu, h("div.bosluk"),
      h("button.dugme.sade.kucuk.ikon-dugme.video-sistem-kucuk", { type: "button", title: "Sistem oynatıcısında aç", "aria-label": "Sistem oynatıcısında aç", on: { click: acSistem } }, ikon("klasor")));
    denetim.hidden = false;
  };

  const medyaKur = () => {
    const cevir = window.__TAURI__?.core?.convertFileSrc;
    if (!cevir) {
      yedekGoster("Bu dosya yalnızca masaüstü uygulamasında oynatılır.", mutlak || mutlakYol(is_.klasor || "", yol));
      return;
    }
    const url = cevir(mutlak || mutlakYol(is_.klasor || "", yol));
    // #t=0.1: tarayıcı ilk kareyi poster olarak gösterir.
    medya = h(ses ? "audio.video-medya" : "video.video-medya", { controls: true, preload: "metadata", src: ses ? url : url + "#t=0.1",
      playsinline: !ses, "aria-label": tabanAd(yol) });
    medya.addEventListener("error", () => yedekGoster(`Bu ${ses ? "ses" : "video"} bu pencerede oynatılamıyor (kodek).`,
      "Dosya bozuk olabilir ya da bu pencere kodekini desteklemiyor. Sistem oynatıcınızda açabilirsiniz."));
    medya.addEventListener("loadedmetadata", () => {
      // ffprobe yoksa süre ve çözünürlüğü oynatıcıdan al.
      let degisti = false;
      if (bilgi.sure == null && Number.isFinite(medya.duration)) { bilgi.sure = medya.duration; degisti = true; }
      if (!ses && bilgi.genislik == null && medya.videoWidth) { bilgi.genislik = medya.videoWidth; bilgi.yukseklik = medya.videoHeight; degisti = true; }
      if (degisti) bilgiCiz();
    });
    bosalt(sahne, medya);
    denetimKur();
  };

  // Klavye: yakalama aşamasında, böylece yerel denetimle çift işlenmez. Düğme/seçim üzerindeyken boşluk onların kendi işi.
  kok.addEventListener("keydown", (e) => {
    if (!medya || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target !== kok && e.target !== medya) return;
    const tus = e.key;
    let yapildi = true;
    if (tus === " " || tus === "k" || tus === "K") { if (medya.paused) medya.play?.().catch(() => {}); else medya.pause(); }
    else if (tus === "ArrowLeft") medya.currentTime = Math.max(0, medya.currentTime - 5);
    else if (tus === "ArrowRight") medya.currentTime = Math.min(Number.isFinite(medya.duration) ? medya.duration : Infinity, medya.currentTime + 5);
    else if (tus === "ArrowUp") medya.volume = Math.min(1, Math.round((medya.volume + 0.1) * 10) / 10);
    else if (tus === "ArrowDown") medya.volume = Math.max(0, Math.round((medya.volume - 0.1) * 10) / 10);
    else if (tus === "m" || tus === "M") medya.muted = !medya.muted;
    else if (tus === "l" || tus === "L") { medya.loop = !medya.loop; denetim.querySelector(".video-dongu")?.setAttribute("aria-pressed", String(medya.loop)); }
    else yapildi = false;
    if (yapildi) { e.preventDefault(); e.stopPropagation(); }
  }, true);

  // Bilgi: dosya.bilgi (ffprobe varsa süre/çözünürlük/kodek). Hata oynatmayı engellemez.
  const bilgiyi = istek("dosya.bilgi", { is: is_.kimlik, yol }).then((b) => {
    if (!b) return;
    bilgi = { ...bilgi, boyut: b.boyut ?? bilgi.boyut, sure: b.sure ?? bilgi.sure, genislik: b.genislik ?? bilgi.genislik,
      yukseklik: b.yukseklik ?? bilgi.yukseklik, kodek: b.kodek ?? bilgi.kodek, mime: b.mime };
    if (b.mutlak && !mutlak) mutlak = b.mutlak;
    bilgiCiz();
  }).catch(() => { bilgiCiz(); });

  if (mutlak) medyaKur();
  else { // büyük dosya: servis yol vermedi; mutlak yolu bilgiden al
    bosalt(sahne, h("div.on-not", "Yükleniyor…"));
    bilgiyi.then(() => medyaKur());
  }
  return kok;
}

onizlemeKaydet("video", (is_, yol, s) => oynatici(is_, yol, "video", { yol: s?.yol, boyut: s?.boyut }));
onizlemeKaydet("ses", (is_, yol, s) => oynatici(is_, yol, "ses", { yol: s?.yol, boyut: s?.boyut }));
// 25 MB üstü dosyalar `dosya.oku`dan "buyuk" döner (içerik gelmez); video/ses ise yine de yerel yoldan oynatılır.
onizlemeKaydet("buyuk", (is_, yol, s) => {
  const tur = VIDEO_UZ.test(yol) ? "video" : SES_UZ.test(yol) ? "ses" : null;
  return tur ? oynatici(is_, yol, tur, { boyut: s?.boyut }) : null;
});
