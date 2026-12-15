// İşçi masaüstü uygulaması: arayüz (ui/) her işi `isci ... --json` komutuna yaptırır.
// Rust yalnız şunları yapar: Python'u ve İşçi betiğini bulur, kullanıcının PATH'ini kurar (Finder'dan açılan
// macOS uygulamaları ~/.local/bin, Homebrew, nvm yollarını görmez), komutu konsol penceresi açmadan çalıştırır.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::Serialize;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Mutex, OnceLock};
use tauri::Manager;

mod servis;
mod terminal;

static KULLANICI_PATH: OnceLock<String> = OnceLock::new();
static KAYNAK: OnceLock<PathBuf> = OnceLock::new();
static ORTAM: Mutex<Option<Ortam>> = Mutex::new(None);

#[cfg(windows)]
const AYRAC: &str = ";";
#[cfg(not(windows))]
const AYRAC: &str = ":";

#[derive(Clone, Serialize)]
struct Ortam {
    python: Option<String>,
    python_surum: Option<String>,
    betik: String,
    kaynak: Option<String>,
    hata: Option<String>,
    cli_yolu: Option<String>,
    cli_kurulu: bool,
    surum: String,
}

#[derive(Serialize)]
struct Sonuc {
    kod: i32,
    stdout: String,
    stderr: String,
}

#[derive(Serialize)]
struct CliKurulum {
    yol: String,
    not: String,
}

fn ev() -> PathBuf {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" })
        .map(PathBuf::from)
        .unwrap_or_default()
}

fn yeni_komut(program: &Path) -> Command {
    let mut c = Command::new(program);
    c.env("PATH", kullanici_path());
    c.env("PYTHONIOENCODING", "utf-8");
    c.env("PYTHONUTF8", "1");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    c
}

/// Kullanıcının kabukta gördüğü PATH + işçi CLI'larının bilinen kurulum yerleri.
fn kullanici_path() -> &'static str {
    KULLANICI_PATH.get_or_init(|| {
        let mut parcalar: Vec<String> = Vec::new();
        #[cfg(unix)]
        {
            let kabuk = std::env::var("SHELL").unwrap_or_else(|_| "/bin/zsh".into());
            // -l: giriş kabuğu (.zprofile, .bash_profile); -i'siz: etkileşimli dosyalar beklemesin.
            for bayrak in ["-lc", "-ilc"] {
                let cikti = Command::new(&kabuk)
                    .args([bayrak, "printf '%s' \"$PATH\""])
                    .stdin(Stdio::null())
                    .stderr(Stdio::null())
                    .output();
                if let Ok(o) = cikti {
                    if o.status.success() {
                        let p = String::from_utf8_lossy(&o.stdout).to_string();
                        // .zshrc'deki banner vb. karışmasın: son satır
                        if let Some(son) = p.lines().last() {
                            parcalar.extend(son.split(':').map(String::from));
                        }
                    }
                }
                if parcalar.len() > 3 {
                    break;
                }
            }
            let ev = ev();
            for d in [".local/bin", ".npm-global/bin", ".volta/bin", ".bun/bin", ".cargo/bin", "bin"] {
                parcalar.push(ev.join(d).to_string_lossy().into_owned());
            }
            // nvm: en yeni node sürümünün bin klasörü
            if let Ok(okuyucu) = std::fs::read_dir(ev.join(".nvm/versions/node")) {
                let mut surumler: Vec<PathBuf> = okuyucu.flatten().map(|e| e.path()).collect();
                surumler.sort();
                if let Some(s) = surumler.last() {
                    parcalar.push(s.join("bin").to_string_lossy().into_owned());
                }
            }
            for d in ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"] {
                parcalar.push(d.into());
            }
        }
        #[cfg(windows)]
        {
            let v = |k: &str| std::env::var(k).unwrap_or_default();
            parcalar.push(format!("{}\\npm", v("APPDATA")));
            parcalar.push(format!("{}\\Isci\\bin", v("LOCALAPPDATA")));
            parcalar.push(format!("{}\\Programs\\Python\\Launcher", v("LOCALAPPDATA")));
            parcalar.push(format!("{}\\.local\\bin", v("USERPROFILE")));
            if let Ok(okuyucu) = std::fs::read_dir(format!("{}\\Programs", v("LOCALAPPDATA"))) {
                for e in okuyucu.flatten() {
                    let p = e.path();
                    parcalar.push(p.to_string_lossy().into_owned());
                    parcalar.push(p.join("bin").to_string_lossy().into_owned());
                }
            }
        }
        if let Ok(p) = std::env::var("PATH") {
            parcalar.extend(p.split(AYRAC).map(String::from));
        }
        let mut gorulen = std::collections::HashSet::new();
        parcalar.retain(|p| !p.trim().is_empty() && gorulen.insert(p.clone()));
        parcalar.join(AYRAC)
    })
}

fn path_te_bul(ad: &str) -> Option<PathBuf> {
    let uzantilar: Vec<String> = if cfg!(windows) {
        vec![".exe".into(), ".cmd".into(), ".bat".into(), String::new()]
    } else {
        vec![String::new()]
    };
    for d in kullanici_path().split(AYRAC) {
        // Windows Mağazası'nın python.exe yer tutucusu gerçek Python değildir.
        if cfg!(windows) && d.to_lowercase().contains("windowsapps") {
            continue;
        }
        for u in &uzantilar {
            let p = Path::new(d).join(format!("{ad}{u}"));
            if p.is_file() {
                return Some(p);
            }
        }
    }
    None
}

/// Python 3.10+ mı? Sürümü döndürür.
fn python_surumu(python: &Path) -> Option<String> {
    let o = yeni_komut(python)
        .args([
            "-I",
            "-c",
            "import sys;print('%d.%d.%d'%sys.version_info[:3]);sys.exit(0 if sys.version_info>=(3,10) else 3)",
        ])
        .stdin(Stdio::null())
        .output()
        .ok()?;
    let s = String::from_utf8_lossy(&o.stdout).trim().to_string();
    if o.status.success() {
        Some(s)
    } else {
        None
    }
}

fn betik_yolu() -> PathBuf {
    if let Some(k) = KAYNAK.get() {
        let p = k.join("py").join("isci").join("isci_yonet.py");
        if p.is_file() {
            return p;
        }
    }
    // Geliştirme (tauri dev): depodaki kaynak
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../src/isci/isci_yonet.py")
}

fn cli_shim_yolu() -> PathBuf {
    if cfg!(windows) {
        PathBuf::from(std::env::var("LOCALAPPDATA").unwrap_or_default()).join("Isci").join("bin").join("isci.cmd")
    } else {
        ev().join(".local").join("bin").join("isci")
    }
}

fn ortam_hesapla() -> Ortam {
    let betik = betik_yolu();
    let mut adaylar: Vec<(PathBuf, &str)> = Vec::new();
    if let Ok(p) = std::env::var("ISCI_PYTHON") {
        adaylar.push((PathBuf::from(p), "ayar"));
    }
    if let Some(k) = KAYNAK.get() {
        let gomulu = if cfg!(windows) {
            k.join("python").join("python.exe")
        } else {
            k.join("python").join("bin").join("python3")
        };
        adaylar.push((gomulu, "paket"));
    }
    for ad in ["python3", "python"] {
        if let Some(p) = path_te_bul(ad) {
            adaylar.push((p, "sistem"));
        }
    }
    let shim = cli_shim_yolu();
    let mut ortam = Ortam {
        python: None,
        python_surum: None,
        betik: betik.to_string_lossy().into_owned(),
        kaynak: None,
        hata: None,
        cli_yolu: Some(shim.to_string_lossy().into_owned()),
        cli_kurulu: shim.is_file(),
        surum: env!("CARGO_PKG_VERSION").into(),
    };
    for (p, kaynak) in adaylar {
        if !p.is_file() {
            continue;
        }
        if let Some(s) = python_surumu(&p) {
            ortam.python = Some(p.to_string_lossy().into_owned());
            ortam.python_surum = Some(s);
            ortam.kaynak = Some(kaynak.into());
            break;
        }
    }
    if ortam.python.is_none() {
        ortam.hata = Some(
            "Python 3.10 ya da üstü bulunamadı. python.org'dan kurun (Windows'ta \"Add python.exe to PATH\" \
             seçeneğini işaretleyin) ya da ISCI_PYTHON ortam değişkeniyle yolunu verin, sonra uygulamayı yeniden açın."
                .into(),
        );
    } else if !betik.is_file() {
        ortam.hata = Some(format!("İşçi betiği bulunamadı: {}", betik.display()));
    }
    ortam
}

fn ortam_al() -> Ortam {
    let mut kilit = ORTAM.lock().unwrap();
    if kilit.as_ref().map(|o| o.python.is_none()).unwrap_or(true) {
        *kilit = Some(ortam_hesapla());
    }
    kilit.clone().unwrap()
}

#[tauri::command]
async fn ortam() -> Ortam {
    tauri::async_runtime::spawn_blocking(|| {
        let mut o = ortam_al();
        o.cli_kurulu = cli_shim_yolu().is_file();
        o
    })
    .await
    .unwrap_or_else(|e| Ortam {
        python: None,
        python_surum: None,
        betik: String::new(),
        kaynak: None,
        hata: Some(e.to_string()),
        cli_yolu: None,
        cli_kurulu: false,
        surum: env!("CARGO_PKG_VERSION").into(),
    })
}

#[tauri::command]
async fn isci(args: Vec<String>, girdi: Option<String>) -> Result<Sonuc, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let o = ortam_al();
        if let Some(h) = o.hata {
            return Err(h);
        }
        let python = PathBuf::from(o.python.unwrap());
        let mut c = yeni_komut(&python);
        c.arg(&o.betik).args(&args);
        c.stdout(Stdio::piped()).stderr(Stdio::piped());
        c.stdin(if girdi.is_some() { Stdio::piped() } else { Stdio::null() });
        let mut cocuk = c.spawn().map_err(|e| format!("Python başlatılamadı ({}): {e}", python.display()))?;
        if let Some(metin) = girdi {
            if let Some(mut stdin) = cocuk.stdin.take() {
                // Büyük girdide çıktı borusu dolup kilitlenmesin diye ayrı iş parçacığında yaz.
                std::thread::spawn(move || {
                    let _ = stdin.write_all(metin.as_bytes());
                });
            }
        }
        let cikti = cocuk.wait_with_output().map_err(|e| e.to_string())?;
        Ok(Sonuc {
            kod: cikti.status.code().unwrap_or(-1),
            stdout: String::from_utf8_lossy(&cikti.stdout).into_owned(),
            stderr: String::from_utf8_lossy(&cikti.stderr).into_owned(),
        })
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn cli_kur() -> Result<CliKurulum, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let o = ortam_al();
        if let Some(h) = o.hata {
            return Err(h);
        }
        let python = o.python.unwrap();
        let yol = cli_shim_yolu();
        std::fs::create_dir_all(yol.parent().unwrap()).map_err(|e| e.to_string())?;
        let klasor = yol.parent().unwrap().to_string_lossy().into_owned();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let metin = format!(
                "#!/bin/sh\n# İşçi masaüstü uygulamasının kurduğu komut\nexec \"{}\" \"{}\" \"$@\"\n",
                python, o.betik
            );
            std::fs::write(&yol, metin).map_err(|e| e.to_string())?;
            std::fs::set_permissions(&yol, std::fs::Permissions::from_mode(0o755)).map_err(|e| e.to_string())?;
            let path_te = std::env::var("SHELL").ok().map(|_| kullanici_path().split(':').any(|d| d == klasor));
            let not = if path_te == Some(true) {
                "Terminalde `isci` komutu hazır.".to_string()
            } else {
                format!("{klasor} PATH'te değil: kabuk dosyanıza export PATH=\"{klasor}:$PATH\" ekleyin.")
            };
            Ok(CliKurulum { yol: yol.to_string_lossy().into_owned(), not })
        }
        #[cfg(windows)]
        {
            let metin = format!("@echo off\r\n\"{}\" \"{}\" %*\r\n", python, o.betik);
            std::fs::write(&yol, metin).map_err(|e| e.to_string())?;
            // Kullanıcı PATH'ine ekle (setx 1024 karakterde keser; .NET API'si kesmez).
            let ps = format!(
                "$k='{k}';$p=[Environment]::GetEnvironmentVariable('Path','User');if(-not $p){{$p=''}};\
                 if(($p -split ';') -notcontains $k){{[Environment]::SetEnvironmentVariable('Path',($p.TrimEnd(';')+';'+$k).TrimStart(';'),'User')}}",
                k = klasor.replace('\'', "''")
            );
            let durum = yeni_komut(Path::new("powershell"))
                .args(["-NoProfile", "-NonInteractive", "-Command", &ps])
                .status();
            let not = match durum {
                Ok(s) if s.success() => "Kuruldu. Yeni açacağınız terminallerde `isci` komutu hazır.".to_string(),
                _ => format!("Kuruldu, ama PATH'e eklenemedi: {klasor} klasörünü kullanıcı PATH'inize ekleyin."),
            };
            Ok(CliKurulum { yol: yol.to_string_lossy().into_owned(), not })
        }
    })
    .await
    .map_err(|e| e.to_string())?
}

/// İşletim sisteminin "varsayılan uygulamayla aç" aracı. Klasör verilirse dosya yöneticisi, dosya verilirse
/// o türün varsayılan uygulaması (oynatıcı, görüntüleyici) açılır. Kabuk yok: yol tek bir argv öğesidir.
fn varsayilan_acici() -> &'static str {
    if cfg!(windows) {
        "explorer"
    } else if cfg!(target_os = "macos") {
        "open"
    } else {
        "xdg-open"
    }
}

#[tauri::command]
fn klasor_ac(yol: String) -> Result<(), String> {
    let p = PathBuf::from(&yol);
    if !p.exists() {
        return Err(format!("yok: {yol}"));
    }
    yeni_komut(Path::new(varsayilan_acici())).arg(&p).spawn().map(|_| ()).map_err(|e| e.to_string())
}

/// `dosya_ac` yalnız var olan, mutlak yollu bir dosyayı kabul eder (klasör ya da göreli yol değil):
/// göreli yol ya da `-` ile başlayan bir argüman açıcıya seçenek gibi gidemez.
fn dosya_ac_dogrula(yol: &str) -> Result<PathBuf, String> {
    let p = PathBuf::from(yol);
    if !p.is_absolute() {
        return Err(format!("mutlak yol değil: {yol}"));
    }
    if !p.is_file() {
        return Err(format!("dosya yok: {yol}"));
    }
    Ok(p)
}

/// Dosyayı varsayılan uygulamasıyla açar ("Sistem oynatıcısında aç"); klasörünü göstermez.
#[tauri::command]
fn dosya_ac(yol: String) -> Result<(), String> {
    let p = dosya_ac_dogrula(&yol)?;
    yeni_komut(Path::new(varsayilan_acici())).arg(&p).spawn().map(|_| ()).map_err(|e| e.to_string())
}

#[cfg(test)]
mod dosya_ac_testleri {
    use super::*;

    #[test]
    fn yalniz_mutlak_var_olan_dosya() {
        let d = std::env::temp_dir().join(format!("isci-dosya-ac-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        let f = d.join("video kayıt.mp4");
        std::fs::write(&f, b"x").unwrap();
        assert_eq!(dosya_ac_dogrula(f.to_str().unwrap()).unwrap(), f);
        assert!(dosya_ac_dogrula(d.to_str().unwrap()).is_err(), "klasör reddedilir");
        assert!(dosya_ac_dogrula(d.join("yok.mp4").to_str().unwrap()).is_err());
        assert!(dosya_ac_dogrula("video.mp4").is_err(), "göreli yol reddedilir");
        assert!(dosya_ac_dogrula("--help").is_err());
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn acici_kabuk_degil() {
        let a = varsayilan_acici();
        assert!(["explorer", "open", "xdg-open"].contains(&a));
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            if let Ok(k) = app.path().resource_dir() {
                let _ = KAYNAK.set(k);
            }
            // PATH'i arka planda hazırla: ilk komut beklemesin.
            std::thread::spawn(|| {
                let _ = ortam_al();
            });
            // Stüdyo oturum servisi (Python) kalıcı alt süreç olarak başlar.
            servis::Servis::baslat(app.handle());
            Ok(())
        })
        .on_window_event(|pencere, olay| {
            if let tauri::WindowEvent::Destroyed = olay {
                if let Some(s) = pencere.app_handle().try_state::<std::sync::Arc<servis::Servis>>() {
                    s.kapat();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![ortam, isci, cli_kur, klasor_ac, dosya_ac, servis::servis_gonder, terminal::terminalde_ac])
        .run(tauri::generate_context!())
        .expect("İşçi başlatılamadı");
}
