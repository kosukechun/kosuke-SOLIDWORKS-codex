[CmdletBinding()]
param(
    [string]$Workspace = "",
    [string]$PartTemplate = "",
    [string]$ComsolExe = "",
    [switch]$EnableWrite,
    [switch]$Mock,
    [switch]$LegacyPython,
    [switch]$PythonNet,
    [switch]$RequireNative,
    [string]$CSharpWorker = "",
    [string]$AssemblyTemplate = "",
    [string]$FfmpegExe = "",
    [ValidateRange(30,86400)][int]$WorkerTimeoutSec = 180
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "Run scripts\setup.ps1 first." }
if (-not $Workspace) { $Workspace = Join-Path $Root "work" }
$Workspace = (Resolve-Path $Workspace).Path
$Backend = if ($Mock) {"mock"} else {"solidworks"}
$Write = if ($EnableWrite) {"1"} else {"0"}
$Engine = if ($LegacyPython) {"python"} else {"csharp"}
$Transport = if ($PythonNet) {"pythonnet"} else {"stdio"}
$NativeMode = if ($RequireNative) {"required"} else {"auto"}
function ConvertTo-TomlString([string]$Value) {
    ConvertTo-Json -InputObject $Value -Compress
}
"[mcp_servers.solidworks]"
"command = $(ConvertTo-TomlString $Py)"
'args = ["-m", "swbridge.server"]'
"cwd = $(ConvertTo-TomlString $Root)"
"startup_timeout_sec = 30"
"tool_timeout_sec = $($WorkerTimeoutSec + 30)"
"enabled = true"
""
"[mcp_servers.solidworks.env]"
"SWBRIDGE_WORKSPACE = $(ConvertTo-TomlString $Workspace)"
"SWBRIDGE_BACKEND = $(ConvertTo-TomlString $Backend)"
"SWBRIDGE_ALLOW_WRITE = $(ConvertTo-TomlString $Write)"
"SWBRIDGE_CAD_ENGINE = $(ConvertTo-TomlString $Engine)"
"SWBRIDGE_CSHARP_TRANSPORT = $(ConvertTo-TomlString $Transport)"
"SWBRIDGE_NATIVE_MODE = $(ConvertTo-TomlString $NativeMode)"
if ($CSharpWorker) {
    $CSharpWorker = (Resolve-Path $CSharpWorker).Path
    "SWBRIDGE_CSHARP_WORKER = $(ConvertTo-TomlString $CSharpWorker)"
}
"SWBRIDGE_WORKER_TIMEOUT_SEC = $(ConvertTo-TomlString ([string]$WorkerTimeoutSec))"
'PYTHONUTF8 = "1"'
if ($PartTemplate) {
    $PartTemplate = (Resolve-Path $PartTemplate).Path
    "SWBRIDGE_PART_TEMPLATE = $(ConvertTo-TomlString $PartTemplate)"
}
if ($ComsolExe) {
    $ComsolExe = (Resolve-Path $ComsolExe).Path
    "SWBRIDGE_COMSOL_EXE = $(ConvertTo-TomlString $ComsolExe)"
}
if ($AssemblyTemplate) {
    $AssemblyTemplate = (Resolve-Path $AssemblyTemplate).Path
    "SWBRIDGE_ASSEMBLY_TEMPLATE = $(ConvertTo-TomlString $AssemblyTemplate)"
}

if ($FfmpegExe) {
    $FfmpegExe = (Resolve-Path $FfmpegExe).Path
    "SWBRIDGE_FFMPEG_EXE = $(ConvertTo-TomlString $FfmpegExe)"
}
