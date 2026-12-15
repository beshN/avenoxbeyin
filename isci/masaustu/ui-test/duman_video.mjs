// Faz 2 Task 11 duman testi: video/ses önizleme oynatıcısı (mock servis; Tauri yok, convertFileSrc ve dosya_ac taklit edilir).
// Kullanım: node isci/masaustu/ui-test/duman_video.mjs
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { baslat, servisIstek, cikti } from "./yardimci.mjs";

// Küçük gerçek bir webm (ffmpeg varsa); yoksa oynatma denetimleri atlanır.
const webm = path.join(cikti, "deneme.webm");
let gercekVideo = false;
try {
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15", "-t", "2", "-c:v", "libvpx", "-b:v", "200k", webm]);
  gercekVideo = fs.statSync(webm).size > 0;
} catch { console.log("  not  ffmpeg yok: gerçek oynatma denetimleri atlanır"); }

const t = await baslat();
const { sayfa, kontrol } = t;
try {
  // convertFileSrc taklidi + invoke gözlemi (dosya_ac çağrıları yakalanır). Medya istekleri yerel dosyaya yönlendirilir.
  await sayfa.route("**/__medya/**", async (rota) => {
    if (!gercekVideo) { await rota.fulfill({ status: 404, body: "" }); return; }
    const veri = fs.readFileSync(webm);
    const aralik = /bytes=(\d+)-(\d*)/.exec(rota.request().headers()["range"] || "");
    if (aralik) {
      const b = Number(aralik[1]), s = aralik[2] ? Number(aralik[2]) : veri.length - 1;
      await rota.fulfill({ status: 206, body: veri.subarray(b, s + 1), headers: { "content-type": "video/webm", "accept-ranges": "bytes", "content-range": `bytes ${b}-${s}/${veri.length}` } });
    } else await rota.fulfill({ status: 200, body: veri, headers: { "content-type": "video/webm", "accept-ranges": "bytes" } });
  });
  await sayfa.waitForSelector("#sol .sol-is", { timeout: 5000 });
  await sayfa.evaluate(() => {
    window.__invoke = [];
    const core = window.__TAURI__.core, eski = core.invoke;
    core.invoke = (k, v) => { window.__invoke.push([k, v]); return eski(k, v); };
    core.convertFileSrc = (p) => "/__medya/" + encodeURIComponent(p);
  });
  await sayfa.locator('#sol .sol-is[data-tur="uretim"]').click();
  await sayfa.waitForSelector("#sag .sag-sekme-seridi", { timeout: 5000 });
  const ac = async (yol) => {
    if (await sayfa.locator('#sag .sag-sekme-seridi [data-sekme="onizleme"][aria-selected="true"]').count() === 0)
      await sayfa.click('#sag .sag-sekme-seridi [data-sekme="onizleme"]');
    await sayfa.evaluate((y) => window.dispatchEvent(new CustomEvent("isci:onizleme-ac", { detail: { yol: y } })), yol);
  };
  const _eski_ac = (yol) => sayfa.evaluate((y) => window.dispatchEvent(new CustomEvent("isci:onizleme-ac", { detail: { yol: y } })), yol);

  // ---- 1. video: oynatıcı, bilgi çubuğu, hız, döngü
  await ac("ciktilar/tanitim.mp4");
  await sayfa.waitForSelector("#sag .video-kutu video.video-medya", { timeout: 5000 });
  kontrol("video oynatıcısı çizilir (denetimli, ilk kare posteri)", await sayfa.evaluate(() => {
    const v = document.querySelector("#sag video.video-medya");
    return v.controls && v.preload === "metadata" && v.getAttribute("src").endsWith("#t=0.1") && v.getAttribute("src").includes("/__medya/");
  }));
  await sayfa.waitForSelector('#sag .vb-oge[data-alan="sure"]', { timeout: 5000 });
  // loadedmetadata (gerçek webm) dosya.bilgi yanıtından önce gelebilir: servis bilgisi gelene dek bekle.
  await sayfa.waitForFunction(() => /H264/.test(document.querySelector("#sag .video-bilgi")?.textContent || ""), null, { timeout: 5000 }).catch(() => {});
  const bilgi = await sayfa.locator("#sag .video-bilgi").textContent();
  kontrol("bilgi çubuğu süre, çözünürlük, boyut ve kodeği gösterir", /1:23/.test(bilgi) && /1920×1080/.test(bilgi) && /8,0 MB/.test(bilgi) && /H264/.test(bilgi), bilgi);
  kontrol("hız seçenekleri 0,5×–2×; varsayılan 1×", await sayfa.evaluate(() => {
    const b = [...document.querySelectorAll("#sag .video-hiz")];
    return b.map((x) => x.textContent).join(",") === "0,5×,0,75×,1×,1,25×,1,5×,2×" && b.find((x) => x.getAttribute("aria-pressed") === "true").dataset.hiz === "1";
  }));
  await sayfa.locator('#sag .video-hiz[data-hiz="2"]').click();
  kontrol("hız düğmesi oynatma hızını değiştirir", await sayfa.evaluate(() => document.querySelector("#sag video").playbackRate) === 2
    && await sayfa.locator('#sag .video-hiz[aria-pressed="true"]').getAttribute("data-hiz") === "2");
  await sayfa.locator('#sag .video-hiz[data-hiz="0.5"]').click();
  kontrol("0,5× seçilir", await sayfa.evaluate(() => document.querySelector("#sag video").playbackRate) === 0.5);
  await sayfa.locator("#sag .video-dongu").click();
  kontrol("döngü düğmesi döngüyü açar", await sayfa.evaluate(() => document.querySelector("#sag video").loop) === true
    && await sayfa.locator("#sag .video-dongu").getAttribute("aria-pressed") === "true");

  // ---- 2. klavye
  if (gercekVideo) {
    await sayfa.waitForFunction(() => document.querySelector("#sag video").readyState >= 1, null, { timeout: 8000 });
    kontrol("gerçek dosyadan süre ve çözünürlük (ffprobe yoksa oynatıcıdan)", await sayfa.evaluate(() => document.querySelector("#sag video").videoWidth) === 320);
    await sayfa.locator("#sag .video-kutu").focus();
    await sayfa.keyboard.press("Space");
    await sayfa.waitForFunction(() => !document.querySelector("#sag video").paused, null, { timeout: 5000 });
    kontrol("boşluk tuşu oynatır", true);
    await sayfa.keyboard.press("Space");
    kontrol("boşluk tuşu duraklatır", await sayfa.evaluate(() => document.querySelector("#sag video").paused));
    await sayfa.evaluate(() => { document.querySelector("#sag video").currentTime = 0.5; });
    await sayfa.keyboard.press("ArrowRight");
    kontrol("→ 5 sn ileri sarar (sona kısıtlı)", await sayfa.evaluate(() => document.querySelector("#sag video").currentTime) > 1.5);
    await sayfa.keyboard.press("ArrowLeft");
    kontrol("← geri sarar", await sayfa.evaluate(() => document.querySelector("#sag video").currentTime) < 0.5);
    await sayfa.keyboard.press("ArrowDown");
    kontrol("↓ sesi kısar", Math.abs(await sayfa.evaluate(() => document.querySelector("#sag video").volume) - 0.9) < 0.01);
    await sayfa.keyboard.press("m");
    kontrol("M sessize alır", await sayfa.evaluate(() => document.querySelector("#sag video").muted));
  } else {
    await sayfa.locator("#sag .video-kutu").focus();
    await sayfa.keyboard.press("l");
    kontrol("L döngüyü kapatır", await sayfa.evaluate(() => document.querySelector("#sag video").loop) === false);
  }

  // ---- 3. kodek hatası: geri dönüş + sistem oynatıcısı + Çıktılara Kaydet
  await sayfa.evaluate(() => document.querySelector("#sag video").dispatchEvent(new Event("error")));
  await sayfa.waitForSelector("#sag .video-yedek", { timeout: 3000 });
  kontrol("error olayında kodek iletisi gösterilir", /Bu video bu pencerede oynatılamıyor \(kodek\)/.test(await sayfa.locator("#sag .video-yedek").textContent()));
  kontrol("video öğesi kalkar, denetim çubuğu gizlenir", await sayfa.locator("#sag video").count() === 0 && await sayfa.locator("#sag .video-denetim").isHidden());
  await sayfa.screenshot({ path: path.join(cikti, "video-yedek-acik.png") });
  await sayfa.locator("#sag .video-sistem").click();
  const dosyaCagrilari = () => sayfa.evaluate(() => window.__invoke.filter(([k]) => k === "dosya_ac").map(([, v]) => v.yol));
  kontrol("Sistem oynatıcısında aç dosyayı varsayılan uygulamayla açar (dosya_ac, mutlak yol)",
    (await dosyaCagrilari()).at(-1) === "/Users/ornek/Kanal İşleri/ciktilar/tanitim.mp4", JSON.stringify(await dosyaCagrilari()));
  kontrol("klasör açılmaz (klasor_ac çağrılmaz)",
    await sayfa.evaluate(() => !window.__invoke.some(([k]) => k === "klasor_ac")));
  await sayfa.locator("#sag .video-yedek .video-kaydet").click();
  await sayfa.waitForSelector(".tost", { timeout: 3000 }).catch(() => {});
  kontrol("geri dönüşteki Çıktılara Kaydet cikti.kaydet yollar", /Çıktılara kaydedildi|Zaten çıktılarda/.test(await sayfa.locator(".tost").first().textContent().catch(() => "")));
  // araç çubuğundaki Çıktılara Kaydet (onizleme.js) de çalışır
  await sayfa.evaluate(() => { window.__kaydet = []; window.sahteServis.ekle({ "cikti.kaydet": (p, onceki) => { window.__kaydet.push(p.yol); return onceki(p); } }); });
  await sayfa.locator("#cikti-kaydet").click();
  await sayfa.waitForFunction(() => window.__kaydet.length === 1, null, { timeout: 3000 });
  kontrol("araç çubuğundaki Çıktılara Kaydet video yoluyla çalışır", await sayfa.evaluate(() => window.__kaydet[0]) === "ciktilar/tanitim.mp4");

  // ---- 4. galeri: video ↔ görsel geçişi
  await ac("ciktilar/kapak.png");
  await sayfa.waitForSelector("#sag img.on-gorsel", { timeout: 3000 });
  kontrol("galeri görsele geçer; oynatıcı kalkar", await sayfa.locator("#sag .video-kutu").count() === 0);
  await sayfa.click('#sag [aria-label="Önceki"]');
  await sayfa.waitForSelector("#sag .video-kutu", { timeout: 3000 });
  kontrol("◀ ile videoya dönülür, oynatıcı yeniden kurulur", await sayfa.locator("#sag .video-kutu video").count() === 1
    && (await sayfa.locator("#sag .galeri-ad").textContent()) === "tanitim.mp4");
  await sayfa.click('#sag [aria-label="Sonraki"]');
  await sayfa.waitForSelector("#sag img.on-gorsel", { timeout: 3000 });
  kontrol("▶ ile görsele geçilir", true);

  // ---- 5. ses oynatıcısı, bilgi yoksa (ffprobe yok) oynatıcı verisiyle dolar
  await sayfa.evaluate(() => window.sahteServis.ekle({
    "dosya.bilgi": (p, onceki) => (p.yol === "notlar/ses.mp3" ? { tur: "ses", boyut: 2048, mime: "audio/mpeg", sure: null, genislik: null, yukseklik: null, kodek: null, ffprobe: false, mutlak: "/Users/ornek/Kanal İşleri/notlar/ses.mp3" } : onceki(p)),
  }));
  await ac("notlar/ses.mp3");
  await sayfa.waitForSelector('#sag .video-kutu[data-tur="ses"] audio.video-medya', { timeout: 3000 });
  await sayfa.waitForSelector('#sag .vb-oge[data-alan="boyut"]', { timeout: 3000 });
  const sesBilgi = await sayfa.locator("#sag .video-bilgi").textContent();
  kontrol("ses oynatıcısı çözünürlük göstermez, ffprobe yokken boyutu gösterir", /2 KB/.test(sesBilgi) && !/×/.test(sesBilgi), sesBilgi);
  await sayfa.evaluate(() => document.querySelector("#sag audio").dispatchEvent(new Event("error")));
  kontrol("ses için de geri dönüş iletisi", /Bu ses bu pencerede oynatılamıyor/.test(await sayfa.locator("#sag .video-yedek").textContent()));

  // ---- 6. Tauri yokken (mock) / asset kapsamı dışı: oynatma yerine geri dönüş
  await sayfa.evaluate(() => { delete window.__TAURI__.core.convertFileSrc; });
  await ac("ciktilar/afis-video.mp4");
  await sayfa.waitForSelector("#sag .video-yedek", { timeout: 3000 });
  kontrol("masaüstü uygulaması dışında oynatılmaz, sistem oynatıcısı önerilir",
    /yalnızca masaüstü uygulamasında oynatılır/.test(await sayfa.locator("#sag .video-yedek").textContent()) && await sayfa.locator("#sag .video-sistem").count() === 1);

  // ---- 7. büyük video (dosya.oku "buyuk" döner): yine de oynatılır, içerik gelmez
  await sayfa.evaluate(() => {
    window.__TAURI__.core.convertFileSrc = (p) => "/__medya/" + encodeURIComponent(p);
    window.sahteServis.ekle({
      "dosya.oku": (p, onceki) => (p.yol === "ciktilar/uzun.mp4" ? { tur: "buyuk", boyut: 90 * 1048576 } : onceki(p)),
      "dosya.bilgi": (p, onceki) => (p.yol === "ciktilar/uzun.mp4" ? { tur: "video", boyut: 90 * 1048576, mime: "video/mp4", sure: 600, genislik: 3840, yukseklik: 2160, kodek: "hevc", ffprobe: true, mutlak: "/Users/ornek/Kanal İşleri/ciktilar/uzun.mp4" } : onceki(p)),
    });
  });
  await ac("ciktilar/uzun.mp4");
  await sayfa.waitForSelector("#sag video.video-medya", { timeout: 3000 });
  const uzun = await sayfa.locator("#sag .video-bilgi").textContent();
  kontrol("25 MB üstü video 'çok büyük' notuna düşmez, yerel yoldan oynatılır", /10:00/.test(uzun) && /3840×2160/.test(uzun) && /90,0 MB/.test(uzun) && /HEVC/.test(uzun), uzun);
  kontrol("büyük olmayan türler varsayılan çizimde kalır", await sayfa.evaluate(async () => {
    const m = await import("/js/studyo/onizleme.js");
    window.sahteServis.ekle({ "dosya.oku": (p, onceki) => (p.yol === "x/dev.bin" ? { tur: "buyuk", boyut: 99999999 } : onceki(p)) });
    const kok = m.dosyaGorunumu({ kimlik: "is-1a2b3c4d", klasor: "/x", tur: "uretim" }, "x/dev.bin");
    await new Promise((r) => setTimeout(r, 400));
    return /çok büyük/.test(kok.textContent);
  }));
  kontrol("dosya.bilgi servis yöntemi çağrılır", (await servisIstek(sayfa, "dosya.bilgi", { is: "is-1a2b3c4d", yol: "ciktilar/tanitim.mp4" })).kodek === "h264");

  // ---- ekran görüntüleri (açık/koyu, deviceScaleFactor 1)
  await sayfa.evaluate(() => window.sahteServis.ekle({ "dosya.oku": (p, onceki) => onceki(p) }));
  await ac("ciktilar/tanitim.mp4");
  await sayfa.waitForSelector("#sag video.video-medya", { timeout: 3000 });
  if (gercekVideo) await sayfa.waitForFunction(() => document.querySelector("#sag video").readyState >= 2, null, { timeout: 8000 }).catch(() => {});
  await sayfa.evaluate(() => document.querySelectorAll(".tost").forEach((x) => x.remove()));
  for (const sema of ["light", "dark"]) {
    await sayfa.emulateMedia({ colorScheme: sema });
    await sayfa.waitForTimeout(150);
    await sayfa.screenshot({ path: path.join(cikti, `video-${sema}.png`) });
  }
  await sayfa.evaluate(() => document.querySelector("#sag video").dispatchEvent(new Event("error")));
  await sayfa.waitForSelector("#sag .video-yedek");
  for (const sema of ["light", "dark"]) {
    await sayfa.emulateMedia({ colorScheme: sema });
    await sayfa.waitForTimeout(150);
    await sayfa.screenshot({ path: path.join(cikti, `video-yedek-${sema}.png`) });
  }

  const hatalar = t.konsolHatalari.filter((m) => !/Failed to load resource|net::ERR|__medya/.test(m));
  kontrol("konsolda hata yok", hatalar.length === 0, hatalar.join(" | "));
} catch (e) {
  kontrol("test beklenmedik hata verdi", false, String(e?.stack || e));
}
await t.bitir("video duman testi");
