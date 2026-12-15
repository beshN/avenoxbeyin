// Faz 2 eki: video için sahte servis uzantısı. `dosya.bilgi` ffprobe'un verebileceği biçimde bilgi döner.
const MP4_UZ = /\.(mp4|mov|webm|mkv|avi|m4v)$/i;
const SES_UZ = /\.(mp3|wav|ogg|m4a|flac|aac)$/i;
const MIME = { mp4: "video/mp4", mov: "video/quicktime", webm: "video/webm", mkv: "video/x-matroska", avi: "video/x-msvideo", m4v: "video/x-m4v",
  mp3: "audio/mpeg", wav: "audio/wav", ogg: "audio/ogg", m4a: "audio/mp4", flac: "audio/flac", aac: "audio/aac" };

// Gerçek servis testinde taşıyıcı `ekle` taşımaz (dosya.bilgi gerçek servisten gelir); o zaman kayıt atlanır.
if (typeof window.sahteServis?.ekle === "function") window.sahteServis.ekle({
  "dosya.bilgi": ({ is, yol }, onceki) => {
    const uz = (String(yol).split(".").pop() || "").toLowerCase();
    const video = MP4_UZ.test(yol), ses = SES_UZ.test(yol);
    if (!video && !ses) {
      if (onceki) return onceki({ is, yol });
      return { tur: "metin", boyut: 0, mime: "text/plain", sure: null, genislik: null, yukseklik: null, kodek: null, ffprobe: false };
    }
    const klasor = window.sahteServis.isler.find((i) => i.kimlik === is)?.klasor || "";
    return { tur: video ? "video" : "ses", boyut: video ? 8400000 : 3200000, mime: MIME[uz] || "application/octet-stream",
      sure: video ? 83.4 : 192.6, genislik: video ? 1920 : null, yukseklik: video ? 1080 : null, kodek: video ? "h264" : "mp3",
      ffprobe: true, mutlak: klasor + "/" + yol };
  },
});
export {};
