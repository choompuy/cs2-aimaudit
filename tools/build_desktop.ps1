$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Repo

$Node = (node --version).Trim()
$NodeVersion = [version]($Node.TrimStart('v'))
if ($NodeVersion.Major -ne 24 -or $NodeVersion -lt [version]"24.22.1") { throw "Node.js 24.22.1 or newer (24.x) is required; found $Node" }
$Python = (python --version).Trim()
if ($Python -notmatch '^Python 3\.13\.') { throw "Python 3.13 is required for the desktop build; found $Python" }

Push-Location (Join-Path $Repo "web")
try {
    npm install
    npm run typecheck
    npm test
    npm run build
} finally {
    Pop-Location
}

python -m pip install -r requirements.txt -r requirements-desktop.txt
python -m PyInstaller --clean --noconfirm desktop/CS2-AimAudit.spec

$Exe = Join-Path $Repo "dist\CS2-AimAudit.exe"
if (-not (Test-Path $Exe)) { throw "PyInstaller did not produce $Exe" }
Write-Host "Portable desktop executable: $Exe"
