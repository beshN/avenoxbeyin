// İlk açılış: model kontrolü, Beyin kasası, ilk iş. Bir kez tamamlanınca localStorage işareti konur.
import { h, bosalt, pencereAc, panoyaKopyala, ikon, hataTost, tost, ISCILER, STUDYO_MODELLERI } from "../temel.js";
import { istek } from "../servis.js";
import { isci, klasorSec } from "../api.js";
import { isSihirbazi } from "./is_sihirbazi.js";

export const ISARET = "isci.ilkAcilisTamam";
const okuIsaret = () => { try { return localStorage.getItem(ISARET) === "1"; } catch { return false; } };
const yazIsaret = () => { try { localStorage.setItem(ISARET, "1"); } catch { /* özel kip */ } };
export const ilkAcilisGerekli = () => !okuIsaret();

const REHBER = {
  claude: "https://docs.claude.com/en/docs/claude-code/setup",
  codex: "https://github.com/openai/codex",
  agy: "https://antigravity.google/",
  opencode: "https://opencode.ai/docs/",
};

export async function ilkAcilis({ zorla = false } = {}) {
  if (!zorla && okuIsaret()) return;
  let ortam = null;
  try { ortam = await istek("ortam.oku"); } catch (e) { hataTost(e, "Ortam okunamadı"); }
  let kasa = ortam?.kasa || null;
  let isVar = false;
  try { isVar = ((await istek("is.liste")) || []).length > 0; } catch { /* sihirbaz yine açılır */ }

  await new Promise((coz) => {
    const govde = h("div.pencere-govde.ilk-govde");
    const devam = h("button.dugme.birincil", { type: "button", id: "ilk-devam", on: { click: () => perde.kapat() } }, isVar ? "Başla" : "İlk işi oluştur");
    const kasaKutu = h("div.ilk-kasa", { id: "ilk-kasa" });

    const modelSatiri = (m) => {
      const b = ortam?.modeller?.[m] || {};
      const durumMetni = !b.kurulu ? "kurulu değil" : b.giris === false ? "giriş yapılmamış" : b.giris == null ? "giriş bilinmiyor" : "hazır";
      const iyi = b.kurulu && b.giris !== false;
      return h("li.ilk-model", { dataset: { model: m, durum: iyi ? "iyi" : "eksik" } },
        h(`i.kota-nokta.${m}`), h("span.etiket", ISCILER[m]?.ad || m), h("span.not", b.kurulu && b.surum ? "v" + b.surum : ""),
        h(`span.rozet.${iyi && b.giris != null ? "iyi" : iyi ? "cerceve" : "uyari"}`, durumMetni),
        !b.kurulu ? h("button.dugme.sade.kucuk", { type: "button", title: REHBER[m], on: { click: () => panoyaKopyala(REHBER[m], "Kurulum rehberi bağlantısı kopyalandı") } }, "Kurulum rehberi") : null);
    };

    const kasaCiz = () => {
      bosalt(kasaKutu, kasa
        ? h("div.not", "Beyin kasası: ", h("bdi", kasa))
        : h("div.ilk-kasa-yok",
          h("p", "Beyin kasası bulunamadı. Belleği ve kuralları saklamak için bir kasa seçebilir ya da Beyin olmadan devam edebilirsiniz."),
          h("div.form-alt",
            h("button.dugme", { type: "button", id: "ilk-kasa-sec", on: { click: async () => {
              try {
                const yol = await klasorSec();
                if (!yol) return;
                await isci(["ayar", "--kasa", yol]);
                kasa = yol;
                tost("Kasa kaydedildi", yol);
                kasaCiz();
              } catch (e) { hataTost(e, "Kasa kaydedilemedi"); }
            } } }, ikon("klasor"), "Var olan kasayı seç"),
            h("button.dugme.sade", { type: "button", id: "ilk-beyinsiz", on: { click: () => bosalt(kasaKutu, h("div.not", "Beyin olmadan devam ediliyor; sonra Ayarlar'dan kasa seçebilirsiniz.")) } }, "Beyin olmadan devam")))
      );
    };
    kasaCiz();

    bosalt(govde, h("h2#ilk-baslik", "İşçi'ye hoş geldiniz"),
      h("p", "İşçi, Claude, Codex, Antigravity ve OpenCode ile bir işin klasöründe sohbet ederek çalışmanızı sağlar. Önce modellerin durumuna bakalım."),
      h("ul.ilk-modeller", STUDYO_MODELLERI.map(modelSatiri)),
      kasaKutu);
    const perde = pencereAc(h("div.pencere.sihirbaz", { id: "ilk-acilis", role: "dialog", "aria-modal": "true", "aria-labelledby": "ilk-baslik" },
      govde, h("div.pencere-alt", devam)), { kapaninca: coz });
    devam.focus();
  });

  if (!isVar) {
    const is = await isSihirbazi();
    if (is) { yazIsaret(); window.isciGit?.("sohbet"); }
    return;
  }
  yazIsaret();
}
