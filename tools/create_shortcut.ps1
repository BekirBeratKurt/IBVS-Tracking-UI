# Masaüstüne "IBVS TrackBot" kısayolu oluşturur (konsol penceresi açmadan, pythonw ile).
# Proje klasörü taşınırsa bu betiği yeniden çalıştırmak yeterli.
#
# Kullanım (proje klasöründe):
#   powershell -ExecutionPolicy Bypass -File tools\create_shortcut.ps1

$root = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$icon = Join-Path $root "assets\icon.ico"

if (-not (Test-Path $pythonw)) {
    Write-Error "Sanal ortam bulunamadı: $pythonw"
    exit 1
}

$desktop = [Environment]::GetFolderPath("Desktop")   # OneDrive masaüstü de olsa doğru klasör
$lnkPath = Join-Path $desktop "IBVS TrackBot.lnk"

$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($lnkPath)
$lnk.TargetPath = $pythonw
$lnk.Arguments = "-m app.main"
$lnk.WorkingDirectory = $root
$lnk.Description = "IBVS TrackBot komuta kontrol arayüzü"
if (Test-Path $icon) { $lnk.IconLocation = "$icon,0" }
$lnk.Save()

Write-Output "Kısayol oluşturuldu: $lnkPath"
