# İşçi Stüdyo masaüstü paketini KENDİ Windows bilgisayarında derler (GitHub Actions gerekmez, ücretsiz).
# Kullanım (depo kökünden, PowerShell):  powershell -ExecutionPolicy Bypass -File isci\araclar\paketle.ps1 [-Test] [-SistemPython]
#   -Test          önce Python ve arayüz testlerini çalıştırır
#   -SistemPython  uygulamanın içine Python gömmez (sistemdeki Python kullanılır)
# Gerekenler: Node.js 18+, Rust (rustup, MSVC araç zinciri: "Visual Studio Build Tools" C++), Python 3.10+, git.
param([switch]$Test, [switch]$SistemPython)
$ErrorActionPreference = "Stop"
$Kok = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$eksik = @()
foreach ($k in @("node", "npm", "cargo", "rustc", "git")) { if (-not (Get-Command $k -ErrorAction SilentlyContinue)) { $eksik += $k } }
$Py = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $Py) { $Py = (Get-Command py -ErrorAction SilentlyContinue) }
if (-not $Py) { $eksik += "python" }
if ($eksik.Count -gt 0) {
  Write-Host "Eksik araçlar: $($eksik -join ', ')" -ForegroundColor Red
  Write-Host "Kurulum: winget install OpenJS.NodeJS.LTS Rustlang.Rustup Python.Python.3.13 Git.Git Microsoft.VisualStudio.2022.BuildTools"
  exit 1
}
$Py = $Py.Source
$Hedef = ((& rustc -vV) | Where-Object { $_ -like "host:*" }) -replace "host:\s*", ""
Write-Host "==> Hedef: $Hedef"
function Calistir($ad, [scriptblock]$is) { & $is; if ($LASTEXITCODE -ne 0) { throw "$ad başarısız (çıkış $LASTEXITCODE)" } }
if ($Test) {
  Write-Host "==> Python testleri"
  Push-Location (Join-Path $Kok "isci"); try { Calistir "Python testleri" { & $Py -m unittest discover -s tests -t . } } finally { Pop-Location }
}
Set-Location (Join-Path $Kok "isci\masaustu")
Write-Host "==> Tauri CLI (npm ci)"
Calistir "npm ci" { npm ci --no-audit --no-fund }
if ($Test) {
  Write-Host "==> Arayüz duman testleri (Playwright chromium gerekir)"
  foreach ($f in Get-ChildItem ui-test\duman*.mjs) { Calistir $f.Name { node $f.FullName | Out-Null } }
}
if (-not $SistemPython) {
  Write-Host "==> Gömülü Python indiriliyor"
  Calistir "python_hazirla" { & $Py ..\araclar\python_hazirla.py --hedef $Hedef }
  Calistir "tauri build" { npx tauri build --config src-tauri/tauri.python.json }
} else {
  Calistir "tauri build" { npx tauri build }
}
Write-Host ""
Write-Host "Bitti. Kurulum dosyaları: $Kok\isci\masaustu\src-tauri\target\release\bundle\" -ForegroundColor Green
Get-ChildItem -Recurse src-tauri\target\release\bundle -Include *.msi, *-setup.exe -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
