[CmdletBinding()]
param(
    [switch]$SkipNative,
    [switch]$WithPythonNet,
    [string]$OfflineWheelhouse = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    $Py = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not (Test-Path $Py)) { throw "Run scripts\setup.ps1 first." }
    if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
        throw ".NET 10 SDK required on build PC (or deploy matching approved build outputs)"
    }
    & dotnet --version
    # Self-contained build: the target host does not need a separate .NET SDK or runtime.
    & dotnet publish .\core\SolidWorksBridge\SolidWorksBridge.csproj -c Release -r win-x64 --self-contained true -o .\dist\csharp
    if ($LASTEXITCODE -ne 0) { throw "C# publish failed" }
    $pipOptions=@()
    if ($OfflineWheelhouse) {
        $pipOptions=@("--no-index","--find-links",(Resolve-Path $OfflineWheelhouse).Path)
    }
    if (-not $SkipNative) {
        & $Py -m pip install @pipOptions -r requirements-build.txt
        if ($LASTEXITCODE -ne 0) { throw "Build dependencies failed" }
        & $Py setup_native.py build_ext --inplace
        if ($LASTEXITCODE -ne 0) { throw "Cython C++ build failed; install approved MSVC C++ build tools" }
        & $Py -c "from swbridge import _native; print('C++ extension loaded:',_native.__file__)"
        if ($LASTEXITCODE -ne 0) { throw "Native import failed" }
    }
    if ($WithPythonNet) {
        & $Py -m pip install @pipOptions -r requirements-pythonnet.txt
        if ($LASTEXITCODE -ne 0) { throw "Python.NET installation failed" }
    }
    # Worker protocol ping is independent of SolidWorks.
    '{"id":1,"method":"ping","args":{}}' | .\dist\csharp\SolidWorksBridge.exe
    if ($LASTEXITCODE -ne 0) { throw "C# worker launch failed" }
    Write-Host "Build complete. Configure MCP with scripts\mcp-config.ps1."
} finally { Pop-Location }
