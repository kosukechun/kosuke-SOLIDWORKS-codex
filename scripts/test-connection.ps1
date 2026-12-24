$ErrorActionPreference = "Stop"
# Windows PowerShell 5.1, same user and interactive session as SOLIDWORKS.
$sw = $null
try {
    $sw = [Runtime.InteropServices.Marshal]::GetActiveObject("SldWorks.Application")
    Write-Output ("Connected: " + $sw.RevisionNumber())
} catch {
    Write-Error ("Cannot attach to running SOLIDWORKS. Start it under the same Windows user/session. " + $_.Exception.Message)
} finally {
    if ($null -ne $sw) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($sw) }
}
