// Tauri arka ucuna ince katman. Tüm `isci` çağrıları buradan geçer.

const tauri = () => window.__TAURI__;
const invoke = (...a) => tauri().core.invoke(...a);

// --json desteklemeyen alt komut yok; ama "ajan" gibi grup komutlarında bayrak sona eklenir.
export class IsciHatasi extends Error {
  constructor(mesaj, { kod, veri, stderr } = {}) {
    super(mesaj);
    this.kod = kod;
    this.veri = veri;
    this.stderr = stderr;
  }
}

function hataMetni(kod, veri, stderr) {
  if (veri && typeof veri === "object" && veri.hata) return String(veri.hata);
  const s = (stderr || "").trim();
  if (s) return s.split("\n").slice(-6).join("\n");
  return `isci ${kod} koduyla çıktı.`;
}

/**
 * isci <args> --json çalıştırır.
 * Dönen: { kod, veri, stderr }. kod 0/1/3 JSON taşıyabilir; kod 2 ya da JSON yoksa IsciHatasi atar.
 * secenek.basarisizKabul: kod 1 ve 3'ü hata saymaz (varsayılan true; iş/denetim başarısızlığı veri taşır).
 */
export async function isci(args, { girdi = null, json = true, basarisizKabul = true } = {}) {
  const tam = json && !args.includes("--json") ? [...args, "--json"] : args;
  let sonuc;
  try {
    sonuc = await invoke("isci", { args: tam, girdi });
  } catch (e) {
    throw new IsciHatasi(typeof e === "string" ? e : e?.message || "Arka uca ulaşılamadı.", { kod: -1 });
  }
  const { kod, stdout, stderr } = sonuc;
  let veri = null;
  const metin = (stdout || "").trim();
  if (metin) {
    try { veri = JSON.parse(metin); }
    catch {
      // Bazı komutlar JSON'dan önce satır basabilir: son JSON nesnesini dene.
      const i = metin.lastIndexOf("\n{");
      if (i >= 0) { try { veri = JSON.parse(metin.slice(i + 1)); } catch { /* yok */ } }
    }
  }
  if (kod === 2 || (kod !== 0 && veri == null) || (kod !== 0 && !basarisizKabul)) {
    throw new IsciHatasi(hataMetni(kod, veri, stderr), { kod, veri, stderr });
  }
  if (veri == null && json) veri = {};
  return { kod, veri, stderr };
}

export const ortam = () => invoke("ortam");
export const cliKur = () => invoke("cli_kur");
export const klasorAc = (yol) => invoke("klasor_ac", { yol });
/** Dosyayı varsayılan uygulamasıyla açar (ör. sistem video oynatıcısı); yalnız mutlak yollu var olan dosya. */
export const dosyaAc = (yol) => invoke("dosya_ac", { yol });

export async function klasorSec(baslangic) {
  const d = tauri().dialog;
  if (!d?.open) throw new Error("Klasör seçici kullanılamıyor.");
  const v = await d.open({ directory: true, multiple: false, defaultPath: baslangic || undefined });
  return Array.isArray(v) ? v[0] : v;
}

export const denemeMi = () => !!window.__ISCI_DENEME__;
