param([string]$Python="python",[string]$MakeNSIS="makensis",[string]$ExtraPath="")
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$extra=@();if($ExtraPath){$extra=@("--paths",$ExtraPath)}
& $Python -m PyInstaller --noconfirm --clean --onedir --windowed --name WTBRMonitor --icon app.ico --add-data "app.ico;." --add-data "ocr.ps1;." --add-data "air_rb_catalog.json;." --add-data "voice-kokoro;voice-kokoro" --hidden-import comtypes.stream --hidden-import comtypes.client --exclude-module numpy --exclude-module matplotlib --exclude-module scipy --exclude-module IPython @extra launcher.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Copy-Item README.md,CHANGELOG.md,THIRD-PARTY-NOTICES.md -Destination dist\WTBRMonitor
Copy-Item THIRD-PARTY-LICENSES -Destination dist\WTBRMonitor -Recurse -Force
if (Get-Command $MakeNSIS -ErrorAction SilentlyContinue) {
    & $MakeNSIS installer.nsi
    if ($LASTEXITCODE -ne 0) { throw "NSIS failed" }
}
