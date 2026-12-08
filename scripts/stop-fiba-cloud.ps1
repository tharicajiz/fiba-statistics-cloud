$StateDir = Join-Path $env:LOCALAPPDATA "FIBA Statistics Cloud"
$PidFile = Join-Path $StateDir "processes.json"
if (-not (Test-Path $PidFile)) {
    Write-Host "No launcher-owned services were recorded. Existing manually started services were left untouched."
    Read-Host "Press Enter to close"
    exit 0
}
try {
    $Items = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($Item in $Items) {
        $ProcessId = [int]$Item.Pid
        $Proc = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
        if ($Proc) {
            & taskkill.exe /PID $ProcessId /T /F | Out-Null
            Write-Host "Stopped $($Item.Name)."
        }
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    Write-Host "FIBA Statistics Cloud launcher services stopped. Database files were not touched." -ForegroundColor Green
} catch {
    Write-Host "Stop operation encountered an error: $($_.Exception.Message)" -ForegroundColor Red
}
Read-Host "Press Enter to close"
