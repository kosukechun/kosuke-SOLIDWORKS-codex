[CmdletBinding()]
param([string]$PythonExe="python",[switch]$SkipNative)
$ErrorActionPreference="Stop"
$Root=Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    & $PythonExe -c "import sys,struct; assert sys.version_info[:2]>=(3,13); assert struct.calcsize('P')==8"
    if ($LASTEXITCODE -ne 0) { throw "Use maintained x64 Python 3.13 or 3.14 on BUILD PC" }
    & $PythonExe -m pip install --upgrade -r requirements.txt -r requirements-build.txt "pyinstaller>=6.15,<7" "mcp[cli]>=1.26,<2"
    if ($LASTEXITCODE -ne 0) { throw "Build dependency installation failed" }
    & $PythonExe -m pip check
    if ($LASTEXITCODE -ne 0) { throw "Dependency check failed" }
    & $PythonExe -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw "Python tests failed" }
    if (-not $SkipNative) {
        & $PythonExe setup_native.py build_ext --inplace
        if ($LASTEXITCODE -ne 0) { throw "Native build failed; build PC needs MSVC" }
        & $PythonExe -c "from swbridge import _native; print(_native.__file__)"
        if ($LASTEXITCODE -ne 0) { throw "Native import failed" }
    }
    & dotnet publish .\core\SolidWorksBridge\SolidWorksBridge.csproj -c Release -r win-x64 --self-contained true -o .\dist\csharp
    if ($LASTEXITCODE -ne 0) { throw ".NET 10 self-contained worker publish failed" }
    & $PythonExe -m PyInstaller --noconfirm --clean --onedir --console --name swbridge --paths $Root --distpath .\dist\portable --workpath .\build\portable --specpath .\build --collect-all mcp --collect-all swbridge --collect-all pydantic --collect-all pydantic_core --collect-all pydantic_settings --copy-metadata mcp --copy-metadata pydantic --hidden-import anyio._backends._asyncio .\scripts\portable_entry.py
    if ($LASTEXITCODE -ne 0) { throw "Portable Python application build failed" }
    $Package=Join-Path $Root "dist\portable\swbridge"
    New-Item -ItemType Directory -Force "$Package\dist\csharp" | Out-Null
    Copy-Item .\dist\csharp\* "$Package\dist\csharp" -Recurse -Force
    Copy-Item .\scripts\START_SETUP.cmd,.\scripts\CHECK_CONNECTION.cmd,.\README.md,.\AGENTS.md $Package
    Copy-Item .\docs "$Package\docs" -Recurse -Force
    New-Item -ItemType Directory -Force "$Package\work\demo" | Out-Null
    & $PythonExe -m pip freeze | Set-Content "$Package\build-dependencies.txt" -Encoding utf8
    & dotnet --info | Set-Content "$Package\dotnet-build-info.txt" -Encoding utf8
    $Env:SWBRIDGE_WORKSPACE="$Package\work"
    $Env:SWBRIDGE_BACKEND="mock"
    $Env:SWBRIDGE_ALLOW_WRITE="1"
    if (-not $SkipNative) { $Env:SWBRIDGE_NATIVE_MODE="required" }
    & "$Package\swbridge.exe" verify
    if ($LASTEXITCODE -ne 0) { throw "Portable worker protocol check failed" }
    & $PythonExe .\scripts\verify-portable.py "$Package\swbridge.exe"
    if ($LASTEXITCODE -ne 0) { throw "Frozen MCP smoke failed" }
    # Don't package synthetic test outputs or company data. Artifact retains all DLLs.
    $Zip=Join-Path $Root "dist\kosuke-solidworks-windows-x64.zip"
    if (Test-Path $Zip) { Remove-Item $Zip }
    Compress-Archive -Path "$Package\*" -DestinationPath $Zip -CompressionLevel Optimal
    if (-not (Test-Path $Zip)) { throw "ZIP creation failed" }
    $Hash=(Get-FileHash $Zip -Algorithm SHA256).Hash.ToLowerInvariant()
    "$Hash  kosuke-solidworks-windows-x64.zip" | Set-Content "$Zip.sha256" -Encoding ascii
    Write-Host "Portable package created and smoke-tested: $Zip"
} finally { Pop-Location }
