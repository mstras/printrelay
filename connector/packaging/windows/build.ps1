# Build PrintRelay-Connector-Setup.exe on Windows (also used by CI).
# Requires: Python 3.12 x64, Inno Setup 6+ (choco install innosetup)
param(
  [string]$Version = "0.0.0",
  [string]$SumatraVersion = "3.6.1"
)
$ErrorActionPreference = "Stop"
$Version = $Version.TrimStart('v')
$root = Resolve-Path "$PSScriptRoot\..\.."
Set-Location $root

python -m pip install --upgrade pip
python -m pip install pyinstaller pywin32 pystray pillow requests pywebview

python packaging\set_version.py $Version

pyinstaller --noconfirm --clean --noconsole --name PrintRelayConnector `
  --icon packaging\printrelay.ico `
  --hidden-import pystray._win32 --hidden-import win32timezone `
  --collect-submodules printrelay_connector --collect-data printrelay_connector `
  --collect-all webview `
  packaging\entry.py

# Bundle SumatraPDF (GPLv3, https://www.sumatrapdfreader.org) for PDF/image printing
$zip = "$env:TEMP\sumatra.zip"
Invoke-WebRequest "https://www.sumatrapdfreader.org/dl/rel/$SumatraVersion/SumatraPDF-$SumatraVersion-64.zip" -OutFile $zip
Expand-Archive $zip -DestinationPath "$env:TEMP\sumatra" -Force
$exe = Get-ChildItem "$env:TEMP\sumatra" -Filter "SumatraPDF*.exe" | Select-Object -First 1
Copy-Item $exe.FullName "dist\PrintRelayConnector\SumatraPDF.exe"
Copy-Item "packaging\windows\SUMATRA-LICENSE.txt" "dist\PrintRelayConnector\" -ErrorAction SilentlyContinue

$iscc = (Get-Command iscc -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
  $iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
            "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe", "$env:ProgramFiles\Inno Setup 7\ISCC.exe") |
          Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) { throw "Inno Setup (ISCC.exe) not found — choco install innosetup" }
& $iscc "/DAppVersion=$Version" "/DSourceDir=$root\dist\PrintRelayConnector" "packaging\windows\printrelay-connector.iss"
Write-Host "Built dist\PrintRelay-Connector-Setup.exe"
