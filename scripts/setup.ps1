[CmdletBinding()]
param(
    [string]$PythonExe = "python",
    [string]$OfflineWheelhouse = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    & $PythonExe -c "import sys,struct; assert (3,11)<=sys.version_info[:2]<(3,15), 'Python 3.11-3.14 required'; assert struct.calcsize('P')==8, '64-bit Python required'"
    if ($LASTEXITCODE -ne 0) { throw "Python verification failed" }
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        & $PythonExe -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "venv creation failed" }
    }
    $Py = Join-Path $Root ".venv\Scripts\python.exe"
    if ($OfflineWheelhouse) {
        $Wheels = (Resolve-Path $OfflineWheelhouse).Path
        & $Py -m pip install --no-index --find-links $Wheels -r requirements.txt
    } else {
        & $Py -m pip install -r requirements.txt
    }
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
    & $Py -m pip check
    if ($LASTEXITCODE -ne 0) { throw "Dependency check failed" }
    New-Item -ItemType Directory -Force -Path "work" | Out-Null
    Write-Host "Installed. Run scripts\mcp-config.ps1 to print Codex settings."
} finally {
    Pop-Location
}
