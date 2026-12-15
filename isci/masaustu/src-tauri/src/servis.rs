// İşçi Stüdyo oturum servisi köprüsü: Python servisini (studyo/servis.py) kalıcı bir alt süreç olarak
// çalıştırır. UI ile servis arasında satır başına bir JSON taşır: stdout satırları `servis-olay` olayı
// olur, `servis_gonder` komutu satırı stdin'e yazar. Çökerse sınırlı sayıda yeniden başlatır.
use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter, Manager};

const OLAY_ADI: &str = "servis-olay";
const COKME_PENCERESI: Duration = Duration::from_secs(60);
const COKME_SINIRI: usize = 3;
const YENIDEN_BASLATMA_BEKLEME: Duration = Duration::from_secs(1);
const KAPANIS_BEKLEME: Duration = Duration::from_secs(5);
const STDERR_TAMPON_BAYT: usize = 64 * 1024;
const COKME_STDERR_KARAKTER: usize = 2000;

/// 60 sn'lik pencerede en çok 3 yeniden başlatmaya izin verir. İzin verilirse zamanı kaydeder.
fn cokme_izni(gecmis: &mut VecDeque<Instant>, simdi: Instant) -> bool {
    while let Some(ilk) = gecmis.front() {
        if simdi.saturating_duration_since(*ilk) > COKME_PENCERESI {
            gecmis.pop_front();
        } else {
            break;
        }
    }
    if gecmis.len() >= COKME_SINIRI {
        return false;
    }
    gecmis.push_back(simdi);
    true
}

/// stderr'in son `sinir` baytını tutan tampon.
struct StderrTampon {
    bayt: VecDeque<u8>,
    sinir: usize,
}

impl StderrTampon {
    fn yeni(sinir: usize) -> Self {
        StderrTampon { bayt: VecDeque::new(), sinir }
    }

    fn ekle(&mut self, veri: &[u8]) {
        self.bayt.extend(veri.iter().copied());
        while self.bayt.len() > self.sinir {
            self.bayt.pop_front();
        }
    }

    /// Son `n` karakter (UTF-8 kesilmesinden doğan bozuk baş karakterler `replace` ile süzülür).
    fn son_karakterler(&self, n: usize) -> String {
        let (a, b) = self.bayt.as_slices();
        let mut hepsi = Vec::with_capacity(self.bayt.len());
        hepsi.extend_from_slice(a);
        hepsi.extend_from_slice(b);
        let metin = String::from_utf8_lossy(&hepsi);
        let karakterler: Vec<char> = metin.trim_start_matches('\u{FFFD}').chars().collect();
        let bas = karakterler.len().saturating_sub(n);
        karakterler[bas..].iter().collect()
    }
}

/// stdout'tan okunan ham satırı UTF-8'e çevirir; boş satırı atlar.
fn satir_coz(ham: &[u8]) -> Option<String> {
    let metin = String::from_utf8_lossy(ham);
    let metin = metin.trim_end_matches(['\r', '\n']);
    if metin.trim().is_empty() {
        None
    } else {
        Some(metin.to_string())
    }
}

/// stdin'e yazılacak satırı hazırlar: tek satır olmalı, sonuna `\n` eklenir.
fn satir_hazirla(satir: &str) -> Result<String, String> {
    let k = satir.trim_end_matches(['\r', '\n']);
    if k.trim().is_empty() {
        return Err("boş satır gönderilemez".into());
    }
    if k.contains('\n') || k.contains('\r') {
        return Err("satır tek satır olmalı (JSON içinde satır sonu yok)".into());
    }
    Ok(format!("{k}\n"))
}

fn coktu_olayi(stderr_son: &str) -> String {
    serde_json::json!({"olay": "servis.coktu", "veri": {"stderr": stderr_son}}).to_string()
}

fn durdu_olayi() -> String {
    serde_json::json!({"olay": "servis.durdu", "veri": {}}).to_string()
}

pub struct Servis {
    stdin: Mutex<Option<ChildStdin>>,
    cocuk: Mutex<Option<Child>>,
    kapaniyor: AtomicBool,
}

impl Servis {
    fn yeni() -> Arc<Servis> {
        Arc::new(Servis { stdin: Mutex::new(None), cocuk: Mutex::new(None), kapaniyor: AtomicBool::new(false) })
    }

    /// Servisi başlatır ve izleyici iş parçacığını açar. Durum Tauri'ye eklenir (`servis_gonder` için).
    pub fn baslat(app: &AppHandle) {
        let servis = Servis::yeni();
        app.manage(servis.clone());
        let app = app.clone();
        std::thread::spawn(move || servis.izle(&app));
    }

    fn komut_hazirla() -> Result<(PathBuf, PathBuf), String> {
        let o = crate::ortam_al();
        if let Some(h) = o.hata {
            return Err(h);
        }
        let python = PathBuf::from(o.python.ok_or("Python bulunamadı")?);
        let servis_betigi = PathBuf::from(&o.betik)
            .parent()
            .map(|p| p.join("studyo").join("servis.py"))
            .ok_or("servis betiği yolu hesaplanamadı")?;
        if !servis_betigi.is_file() {
            return Err(format!("Stüdyo servisi bulunamadı: {}", servis_betigi.display()));
        }
        Ok((python, servis_betigi))
    }

    /// Süreci başlatır, çıkana kadar bekler, çökmeyi bildirir, sınır içinde yeniden başlatır.
    fn izle(self: &Arc<Self>, app: &AppHandle) {
        let mut gecmis: VecDeque<Instant> = VecDeque::new();
        loop {
            if self.kapaniyor.load(Ordering::SeqCst) {
                return;
            }
            let tampon = Arc::new(Mutex::new(StderrTampon::yeni(STDERR_TAMPON_BAYT)));
            match self.calistir(app, &tampon) {
                Ok(()) => {}
                Err(e) => tampon.lock().unwrap().ekle(format!("{e}\n").as_bytes()),
            }
            if self.kapaniyor.load(Ordering::SeqCst) {
                return;
            }
            let son = tampon.lock().unwrap().son_karakterler(COKME_STDERR_KARAKTER);
            let _ = app.emit(OLAY_ADI, coktu_olayi(&son));
            if !cokme_izni(&mut gecmis, Instant::now()) {
                let _ = app.emit(OLAY_ADI, durdu_olayi());
                return;
            }
            std::thread::sleep(YENIDEN_BASLATMA_BEKLEME);
        }
    }

    /// Tek bir süreç ömrü: başlat, stdout'u yay, bitene kadar bekle.
    fn calistir(&self, app: &AppHandle, tampon: &Arc<Mutex<StderrTampon>>) -> Result<(), String> {
        let (python, betik) = Servis::komut_hazirla()?;
        let mut c = crate::yeni_komut(&python);
        c.arg("-u").arg(&betik);
        c.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        let mut cocuk = c.spawn().map_err(|e| format!("Servis başlatılamadı ({}): {e}", python.display()))?;
        let stdout = cocuk.stdout.take().ok_or("stdout alınamadı")?;
        let stderr = cocuk.stderr.take().ok_or("stderr alınamadı")?;
        *self.stdin.lock().unwrap() = cocuk.stdin.take();
        *self.cocuk.lock().unwrap() = Some(cocuk);

        let tampon_t = tampon.clone();
        let hata_okuyucu = std::thread::spawn(move || {
            let mut r = stderr;
            let mut blok = [0u8; 4096];
            while let Ok(n) = r.read(&mut blok) {
                if n == 0 {
                    break;
                }
                tampon_t.lock().unwrap().ekle(&blok[..n]);
            }
        });

        let mut okuyucu = BufReader::new(stdout);
        let mut ham = Vec::new();
        loop {
            ham.clear();
            match okuyucu.read_until(b'\n', &mut ham) {
                Ok(0) | Err(_) => break,
                Ok(_) => {
                    if let Some(satir) = satir_coz(&ham) {
                        let _ = app.emit(OLAY_ADI, satir);
                    }
                }
            }
        }
        let _ = hata_okuyucu.join();
        // Süreç sonlanana kadar kilidi tutmadan bekle (kapat() öldürebilsin).
        loop {
            let bitti = match self.cocuk.lock().unwrap().as_mut() {
                Some(c) => !matches!(c.try_wait(), Ok(None)),
                None => true,
            };
            if bitti {
                break;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        *self.stdin.lock().unwrap() = None;
        *self.cocuk.lock().unwrap() = None;
        Ok(())
    }

    fn gonder(&self, satir: &str) -> Result<(), String> {
        let veri = satir_hazirla(satir)?;
        let mut kilit = self.stdin.lock().unwrap();
        let stdin = kilit.as_mut().ok_or("Stüdyo servisi çalışmıyor")?;
        stdin.write_all(veri.as_bytes()).map_err(|e| format!("servise yazılamadı: {e}"))?;
        stdin.flush().map_err(|e| format!("servise yazılamadı: {e}"))
    }

    /// Pencere kapanırken: stdin'i kapat (servis kendi çıkar), 5 sn sonra hâlâ yaşıyorsa öldür.
    pub fn kapat(self: &Arc<Self>) {
        if self.kapaniyor.swap(true, Ordering::SeqCst) {
            return;
        }
        *self.stdin.lock().unwrap() = None;
        let servis = self.clone();
        std::thread::spawn(move || {
            let bitis = Instant::now() + KAPANIS_BEKLEME;
            while Instant::now() < bitis {
                let yasiyor = match servis.cocuk.lock().unwrap().as_mut() {
                    Some(c) => matches!(c.try_wait(), Ok(None)),
                    None => false,
                };
                if !yasiyor {
                    return;
                }
                std::thread::sleep(Duration::from_millis(100));
            }
            if let Some(c) = servis.cocuk.lock().unwrap().as_mut() {
                let _ = c.kill();
            }
        });
    }
}

#[tauri::command]
pub async fn servis_gonder(servis: tauri::State<'_, Arc<Servis>>, satir: String) -> Result<(), String> {
    servis.gonder(&satir)
}

#[cfg(test)]
mod testler {
    use super::*;

    #[test]
    fn uc_cokmeye_izin_dorduncuye_ret() {
        let mut g = VecDeque::new();
        let t0 = Instant::now();
        assert!(cokme_izni(&mut g, t0));
        assert!(cokme_izni(&mut g, t0 + Duration::from_secs(1)));
        assert!(cokme_izni(&mut g, t0 + Duration::from_secs(2)));
        assert!(!cokme_izni(&mut g, t0 + Duration::from_secs(3)));
    }

    #[test]
    fn ret_kaydi_sismez_pencere_gecince_tekrar_izin() {
        let mut g = VecDeque::new();
        let t0 = Instant::now();
        for s in 0..3 {
            assert!(cokme_izni(&mut g, t0 + Duration::from_secs(s)));
        }
        assert!(!cokme_izni(&mut g, t0 + Duration::from_secs(10)));
        assert!(cokme_izni(&mut g, t0 + Duration::from_secs(61)));
    }

    #[test]
    fn pencere_sinirinda_eski_kayit_dusmez() {
        let mut g = VecDeque::new();
        let t0 = Instant::now();
        for _ in 0..3 {
            assert!(cokme_izni(&mut g, t0));
        }
        assert!(!cokme_izni(&mut g, t0 + Duration::from_secs(60)));
        assert!(cokme_izni(&mut g, t0 + Duration::from_secs(61)));
    }

    #[test]
    fn stderr_tamponu_son_baytlari_tutar() {
        let mut t = StderrTampon::yeni(10);
        t.ekle(b"0123456789");
        t.ekle(b"abc");
        assert_eq!(t.son_karakterler(100), "3456789abc");
        assert_eq!(t.son_karakterler(3), "abc");
    }

    #[test]
    fn stderr_tamponu_utf8_kesilmesini_tolere_eder() {
        let mut t = StderrTampon::yeni(8);
        t.ekle("İşçi 😀 ok".as_bytes());
        let s = t.son_karakterler(2000);
        assert!(s.ends_with("ok"));
        assert!(!s.starts_with('\u{FFFD}'));
    }

    #[test]
    fn satir_cozme_turkce_emoji_ve_crlf() {
        let ham = "{\"m\":\"İşler 😀\"}\r\n".as_bytes();
        assert_eq!(satir_coz(ham).as_deref(), Some("{\"m\":\"İşler 😀\"}"));
        assert_eq!(satir_coz(b"\n"), None);
        assert_eq!(satir_coz(b"  \r\n"), None);
        // Geçersiz UTF-8 çökertmez
        assert!(satir_coz(&[b'a', 0xff, b'\n']).unwrap().starts_with('a'));
    }

    #[test]
    fn satir_hazirlama() {
        assert_eq!(satir_hazirla("{\"a\":1}").unwrap(), "{\"a\":1}\n");
        assert_eq!(satir_hazirla("{\"a\":1}\n").unwrap(), "{\"a\":1}\n");
        assert!(satir_hazirla("a\nb").is_err());
        assert!(satir_hazirla("").is_err());
    }

    #[test]
    fn olay_kurucular_gecerli_json() {
        let v: serde_json::Value = serde_json::from_str(&coktu_olayi("hata \"x\"\nsatır İ")).unwrap();
        assert_eq!(v["olay"], "servis.coktu");
        assert_eq!(v["veri"]["stderr"], "hata \"x\"\nsatır İ");
        let d: serde_json::Value = serde_json::from_str(&durdu_olayi()).unwrap();
        assert_eq!(d["olay"], "servis.durdu");
    }
}
