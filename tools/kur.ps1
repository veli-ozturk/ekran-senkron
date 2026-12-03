param([string]$Proje = "C:\Users\eeeve\Documents\EkranSenkron")
# Ekran Senkron kurulumu (yönetici olarak çalışır).
$ErrorActionPreference = 'Stop'
$hedef = Join-Path $Proje 'uygulama'
New-Item -ItemType Directory -Force $hedef | Out-Null
Get-Process 'Ekran Senkron' -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep 1
Copy-Item (Join-Path $Proje 'dist\Ekran Senkron.exe') $hedef -Force

# TRCC ile çakışmayı önle: açılış görevini devre dışı bırak (silmez), çalışıyorsa kapat
$t = Get-ScheduledTask -TaskName 'TRCCAppStartup' -ErrorAction SilentlyContinue
if ($t) { Disable-ScheduledTask -TaskName 'TRCCAppStartup' | Out-Null }
Get-Process TRCC, USBLCD, USBLCDNEW -ErrorAction SilentlyContinue | Stop-Process -Force

# Kullanıcının Başlangıç klasörüne kısayol
$startup = 'C:\Users\eeeve\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut("$startup\Ekran Senkron.lnk")
$s.TargetPath = Join-Path $hedef 'Ekran Senkron.exe'
$s.WorkingDirectory = $hedef
$s.Save()
"kuruldu: $hedef | TRCC gorevi: $((Get-ScheduledTask -TaskName 'TRCCAppStartup' -ErrorAction SilentlyContinue).State) | kisayol: $(Test-Path "$startup\Ekran Senkron.lnk")" |
  Set-Content (Join-Path $Proje 'uygulama\kurulum.txt') -Encoding UTF8
