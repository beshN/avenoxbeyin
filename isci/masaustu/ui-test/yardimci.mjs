// Ortak UI duman testi yardımcısı: statik sunucu + Playwright (duman.mjs düzeni).
// Kullanım: const t = await baslat(); ... t.kontrol(ad, kosul); await t.bitir();
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";
import http from "node:http";
import fs from "node:fs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const burasi = path.dirname(fileURLToPath(import.meta.url));
const uiKok = path.resolve(burasi, "../ui");
export const cikti = path.join(burasi, "cikti");
fs.mkdirSync(cikti, { recursive: true });

const TURLER = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8" };

/** baslat({genislik, yukseklik}) -> {sayfa, kontrol(ad, kosul, ayrinti?), konsolHatalari, bitir()} */
export async function baslat({ genislik = 1360, yukseklik = 800, gotoYap = true } = {}) {
  const sunucu = http.createServer((req, res) => {
    const yol = path.join(uiKok, decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/^\/$/, "/index.html"));
    if (!yol.startsWith(uiKok) || !fs.existsSync(yol)) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { "content-type": TURLER[path.extname(yol)] || "application/octet-stream" });
    fs.createReadStream(yol).pipe(res);
  });
  await new Promise((r) => sunucu.listen(0, "127.0.0.1", r));
  const adres = `http://127.0.0.1:${sunucu.address().port}/index.html`;
  const tarayici = await chromium.launch();
  const baglam = await tarayici.newContext({ viewport: { width: genislik, height: yukseklik }, deviceScaleFactor: 1 });
  const sayfa = await baglam.newPage();
  const konsolHatalari = [];
  sayfa.on("console", (m) => { if (m.type() === "error") konsolHatalari.push(m.text()); });
  sayfa.on("pageerror", (e) => konsolHatalari.push(String(e)));
  if (gotoYap) await sayfa.goto(adres);

  let basarisiz = 0;
  const kontrol = (ad, kosul, ayrinti = "") => {
    if (kosul) console.log("  ok   " + ad);
    else { console.log("  FAIL " + ad + (ayrinti ? " — " + ayrinti : "")); basarisiz++; }
  };
  const bitir = async (ad = "duman testi") => {
    await tarayici.close().catch(() => {});
    sunucu.close();
    console.log(basarisiz ? `\n${basarisiz} kontrol BAŞARISIZ` : `\n${ad} GEÇTİ`);
    process.exit(basarisiz ? 1 : 0);
  };
  return { sayfa, adres, kontrol, konsolHatalari, bitir };
}

/** Sayfadaki servis istemcisi üzerinden bir yöntem çağırır. */
export const servisIstek = (sayfa, yontem, params = {}) =>
  sayfa.evaluate(async ([y, p]) => { const { istek } = await import("/js/servis.js"); return istek(y, p); }, [yontem, params]);

/** Mock servise bir oturum olayı enjekte eder (günlüğe yazar ve oturum.olay yayınlar). */
export const olayYay = (sayfa, oturum, olay) => servisIstek(sayfa, "__test.olay", { oturum, olay });
