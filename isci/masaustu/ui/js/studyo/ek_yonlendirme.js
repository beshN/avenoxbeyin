// Tur içi yönlendirme: model çalışırken yazılan mesajı turu durdurmadan çalışan tura iletir (`oturum.yonlendir`).
// Tur sürerken giriş alanında iki yol vardır: "Sıraya ekle" (Gönder; tur bitince gider) ve "Yönlendir" (şimdi, tura).
// Kısayol: tur sürerken Ctrl/Cmd+Enter yönlendirir. Akışta yönlendirme mesajı "Yönlendirme" rozetiyle görünür
// (servisin `kullanici` olayındaki `yonlendirme` alanı; sohbet.js çizer).
import { h, ikon, tost, hataTost } from "../temel.js";
import { girisKancasiKaydet } from "./kayit.js";

const IPUCU = "Turu durdurmadan çalışan modele ilet (Ctrl+Enter)";

girisKancasiKaydet(({ kutu, giris, baglam }) => {
  const sohbet = () => giris.closest(".sohbet");
  const turde = () => !!sohbet()?.classList.contains("turde");
  let mesgul = false;

  async function yonlendir() {
    const metin = kutu.value.trim();
    if (!metin || kutu.disabled || mesgul) { kutu.focus(); return; }
    mesgul = true;
    dugme.disabled = true;
    kutu.value = "";
    kutu.dispatchEvent(new Event("input")); // yükseklik ayarı
    try {
      const r = await baglam.istek("oturum.yonlendir", { oturum: baglam.oturum, metin });
      if (r?.yontem === "kes_gonder") {
        tost("Yönlendiriliyor", "Bu model çalışan tura mesaj eklemeyi desteklemiyor: adım kesilip yönlendirmeyle hemen sürdürülüyor.", "iyi");
      }
    } catch (e) {
      if (!kutu.value) { kutu.value = metin; kutu.dispatchEvent(new Event("input")); }
      hataTost(e, "Yönlendirilemedi");
    } finally {
      mesgul = false;
      dugme.disabled = false;
    }
  }

  const dugme = h("button.dugme.kucuk.yonlendir-dugme", { type: "button", title: IPUCU, "aria-label": "Yönlendir: " + IPUCU,
    on: { click: yonlendir } }, ikon("skill"), "Yönlendir");
  const gonder = giris.querySelector(".gonder");
  (gonder?.parentNode || giris).insertBefore(dugme, gonder || null);

  const tus = (e) => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing || !(e.ctrlKey || e.metaKey) || !turde()) return;
    e.preventDefault();
    e.stopImmediatePropagation(); // sohbet.js'in Enter=Gönder (sıraya ekle) işleyicisi çalışmasın
    yonlendir();
  };
  kutu.addEventListener("keydown", tus);
  return () => { kutu.removeEventListener("keydown", tus); dugme.remove(); };
});
