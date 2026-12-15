// Modeller ekranının "Giriş yap" düğmesi: CLI'nın kendi giriş komutunu kullanıcının terminal penceresinde açar.
// Yalnız sabit, izinli komutlar kabul edilir; kullanıcı girdisi komuta karışmaz. Parola/jeton İşçi'den geçmez,
// giriş tarayıcıda ve CLI'nın kendi arayüzünde yapılır. API anahtarı ile giriş komutları izin tablosunda yoktur.

use std::path::Path;
use std::process::Stdio;

/// İzinli giriş komutları (Python tarafındaki GIRIS_KOMUTU ile uyumlu): abonelik girişi, API anahtarı yok.
const IZINLI: &[&[&str]] = &[
    &["claude", "auth", "login"],
    &["claude", "auth", "login", "--claudeai"],
    &["codex", "login"],
    &["codex", "login", "--device-auth"],
    &["agy", "login"],
    &["agy", "login", "--no-browser"],
];

/// Komut, izinli tablodaki bir girişle birebir aynı mı?
pub fn izinli_komut(komut: &[String]) -> bool {
    IZINLI.iter().any(|i| i.len() == komut.len() && i.iter().zip(komut).all(|(a, b)| a == b))
}

/// Kabuk/AppleScript içine güvenle konacak metin: izinli komutlar yalnız `[a-z-]` içerir; yine de savunmacı.
fn guvenli(parca: &str) -> bool {
    !parca.is_empty() && parca.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_' || c == '.')
}

/// Verilen işletim sisteminde komutu bir terminal penceresinde açan argv (saf işlev; ilk aday).
/// "macos": osascript ile Terminal; "windows": cmd /c start; diğer: Linux terminal adaylarının ilki.
#[cfg_attr(not(test), allow(dead_code))]
pub fn terminal_argv(isletim: &str, komut: &[String]) -> Vec<String> {
    adaylar(isletim, komut).into_iter().next().unwrap_or_default()
}

/// Sırayla denenecek terminal argv adayları (Linux'ta kurulu olana düşmek için birkaç tane).
pub fn adaylar(isletim: &str, komut: &[String]) -> Vec<Vec<String>> {
    let s = |v: &[&str]| v.iter().map(|x| x.to_string()).collect::<Vec<String>>();
    let metin = komut.join(" ");
    match isletim {
        "macos" => vec![{
            let mut a = s(&["osascript", "-e"]);
            a.push(format!("tell application \"Terminal\" to do script \"{metin}\""));
            a.extend(s(&["-e", "tell application \"Terminal\" to activate"]));
            a
        }],
        "windows" => vec![{
            let mut a = s(&["cmd", "/c", "start", "", "cmd", "/k"]);
            a.extend(komut.iter().cloned());
            a
        }],
        _ => {
            let ek = |taban: &[&str]| {
                let mut a = s(taban);
                a.extend(komut.iter().cloned());
                a
            };
            vec![
                ek(&["x-terminal-emulator", "-e"]),
                ek(&["gnome-terminal", "--"]),
                ek(&["konsole", "-e"]),
                ek(&["xterm", "-e"]),
            ]
        }
    }
}

fn isletim() -> &'static str {
    if cfg!(target_os = "macos") {
        "macos"
    } else if cfg!(windows) {
        "windows"
    } else {
        "linux"
    }
}

/// Giriş komutunu terminalde açar. Yalnız izinli komutlar; aksi halde `Err`.
#[tauri::command]
pub fn terminalde_ac(komut: Vec<String>) -> Result<(), String> {
    if !izinli_komut(&komut) || !komut.iter().all(|p| guvenli(p)) {
        return Err("Bu komut terminalde açılamaz.".into());
    }
    let mut son_hata = String::from("Terminal uygulaması bulunamadı.");
    for argv in adaylar(isletim(), &komut) {
        let Some((program, args)) = argv.split_first() else { continue };
        let mut c = crate::yeni_komut(Path::new(program));
        c.args(args).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        match c.spawn() {
            Ok(_) => return Ok(()),
            Err(e) => son_hata = format!("Terminal açılamadı ({program}): {e}"),
        }
    }
    Err(son_hata)
}

#[cfg(test)]
mod testler {
    use super::*;

    fn v(p: &[&str]) -> Vec<String> {
        p.iter().map(|x| x.to_string()).collect()
    }

    #[test]
    fn macos_osascript_terminal() {
        let a = terminal_argv("macos", &v(&["claude", "auth", "login"]));
        assert_eq!(a[0], "osascript");
        assert_eq!(a[1], "-e");
        assert_eq!(a[2], "tell application \"Terminal\" to do script \"claude auth login\"");
        assert_eq!(a[3], "-e");
        assert_eq!(a[4], "tell application \"Terminal\" to activate");
        assert_eq!(a.len(), 5);
    }

    #[test]
    fn windows_cmd_start() {
        assert_eq!(
            terminal_argv("windows", &v(&["codex", "login"])),
            v(&["cmd", "/c", "start", "", "cmd", "/k", "codex", "login"])
        );
    }

    #[test]
    fn linux_terminal_zinciri() {
        let k = v(&["agy", "login"]);
        assert_eq!(terminal_argv("linux", &k), v(&["x-terminal-emulator", "-e", "agy", "login"]));
        let hepsi = adaylar("linux", &k);
        let ilkler: Vec<&str> = hepsi.iter().map(|a| a[0].as_str()).collect();
        assert_eq!(ilkler, ["x-terminal-emulator", "gnome-terminal", "konsole", "xterm"]);
        assert_eq!(hepsi[1], v(&["gnome-terminal", "--", "agy", "login"]));
        assert_eq!(hepsi[2], v(&["konsole", "-e", "agy", "login"]));
        assert_eq!(hepsi[3], v(&["xterm", "-e", "agy", "login"]));
    }

    #[test]
    fn izinli_komutlar() {
        assert!(izinli_komut(&v(&["claude", "auth", "login"])));
        assert!(izinli_komut(&v(&["claude", "auth", "login", "--claudeai"])));
        assert!(izinli_komut(&v(&["codex", "login"])));
        assert!(izinli_komut(&v(&["agy", "login"])));
    }

    #[test]
    fn izinsiz_komutlar() {
        assert!(!izinli_komut(&v(&["claude", "-c", "rm -rf"])));
        assert!(!izinli_komut(&v(&["bash"])));
        assert!(!izinli_komut(&v(&[])));
        assert!(!izinli_komut(&v(&["claude", "auth", "login", "--console"])));
        assert!(!izinli_komut(&v(&["claude", "auth", "logout"])));
        assert!(!izinli_komut(&v(&["codex", "login", "--with-api-key"])));
        assert!(!izinli_komut(&v(&["codex", "logout"])));
        assert!(!izinli_komut(&v(&["claude", "auth", "login", "; rm -rf /"])));
        assert!(!izinli_komut(&v(&["claude;rm", "auth", "login"])));
        assert!(terminalde_ac(v(&["bash"])).is_err());
        assert!(terminalde_ac(v(&["codex", "login", "--with-api-key"])).is_err());
    }

    #[test]
    fn guvenli_parcalar() {
        assert!(guvenli("--claudeai"));
        assert!(!guvenli("a b"));
        assert!(!guvenli("a\"b"));
        assert!(!guvenli(""));
    }
}
