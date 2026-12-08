$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$StateDir = Join-Path $env:LOCALAPPDATA "FIBA Statistics Cloud"
$LogDir = Join-Path $StateDir "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$BackendDir = Join-Path $Root "backend"
$WebDir = Join-Path $Root "web"
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$Requirements = Join-Path $BackendDir "requirements.txt"
$WebModules = Join-Path $WebDir "node_modules"
$BackendLog = Join-Path $LogDir "backend.log"
$BackendErrorLog = Join-Path $LogDir "backend-error.log"
$FrontendLog = Join-Path $LogDir "frontend.log"
$FrontendErrorLog = Join-Path $LogDir "frontend-error.log"
$PidFile = Join-Path $StateDir "processes.json"

function Test-HttpReady([string]$Url, [int]$Seconds = 45) {
    $Until = (Get-Date).AddSeconds($Seconds)
    do {
        try {
            $Response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($Response.StatusCode -ge 200 -and $Response.StatusCode -lt 500) { return $true }
        } catch {}
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $Until)
    return $false
}

try {
    if (-not (Test-Path $BackendDir) -or -not (Test-Path $WebDir)) {
        throw "Project folders backend/ or web/ were not found. Keep this launcher in the project root."
    }

    if (-not (Test-Path $VenvPython)) {
        $Py = Get-Command py.exe -ErrorAction SilentlyContinue
        if (-not $Py) { throw "Python launcher not found. Install Python 3.12 and try again." }
        & py -3.12 -m venv (Join-Path $Root ".venv")
        if ($LASTEXITCODE -ne 0) { throw "Could not create Python 3.12 environment." }
    }

    if (-not (Test-Path (Join-Path $Root ".venv\Scripts\python.exe"))) {
        throw "Python virtual environment is missing its interpreter."
    }

    if (-not (Test-Path (Join-Path $Root ".venv\Lib\site-packages\fastapi"))) {
        Write-Host "Installing backend packages for first launch..." -ForegroundColor Cyan
        & $VenvPython -m pip install -r $Requirements
        if ($LASTEXITCODE -ne 0) { throw "Backend dependency installation failed." }
    }

    if (-not (Get-Command node.exe -ErrorAction SilentlyContinue) -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
        throw "Node.js LTS is required. Install Node.js, then run this shortcut again."
    }

    if (-not (Test-Path $WebModules)) {
        Write-Host "Installing dashboard packages for first launch..." -ForegroundColor Cyan
        Push-Location $WebDir
        try { & npm.cmd install; if ($LASTEXITCODE -ne 0) { throw "Dashboard dependency installation failed." } }
        finally { Pop-Location }
    }

    $BackendAlreadyUp = Test-HttpReady "http://127.0.0.1:8000/health" 2
    $FrontendAlreadyUp = Test-HttpReady "http://127.0.0.1:3000" 2
    $Processes = @()

    if (-not $BackendAlreadyUp) {
        $BackendCommand = "Set-Location -LiteralPath '$BackendDir'; & '$VenvPython' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
        $P = Start-Process powershell.exe -WindowStyle Hidden -PassThru -ArgumentList @(
            "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $BackendCommand
        ) -RedirectStandardOutput $BackendLog -RedirectStandardError $BackendErrorLog
        $Processes += @{ Name = "backend"; Pid = $P.Id }
    }

    if (-not $FrontendAlreadyUp) {
        $FrontendCommand = "Set-Location -LiteralPath '$WebDir'; & npm.cmd run dev -- --hostname 127.0.0.1"
        $P = Start-Process powershell.exe -WindowStyle Hidden -PassThru -ArgumentList @(
            "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $FrontendCommand
        ) -RedirectStandardOutput $FrontendLog -RedirectStandardError $FrontendErrorLog
        $Processes += @{ Name = "frontend"; Pid = $P.Id }
    }

    if (-not (Test-HttpReady "http://127.0.0.1:8000/health" 60)) {
        throw "Backend did not become ready. Check $BackendLog"
    }
    if (-not (Test-HttpReady "http://127.0.0.1:3000" 90)) {
        throw "Dashboard did not become ready. Check $FrontendLog"
    }

    @($Processes) | ConvertTo-Json | Set-Content -Encoding UTF8 $PidFile
    $LauncherPath = Join-Path $Root "FIBA Statistics Cloud.bat"
    $DesktopPath = [Environment]::GetFolderPath("Desktop")
    $ShortcutPath = Join-Path $DesktopPath "FIBA Statistics Cloud.lnk"
    $WshShell = New-Object -ComObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $LauncherPath
    $Shortcut.WorkingDirectory = $Root
    $Shortcut.Description = "Start FIBA Statistics Cloud dashboard"
    $Shortcut.Save()
    Start-Process "http://127.0.0.1:3000"
    Write-Host "FIBA Statistics Cloud is ready." -ForegroundColor Green
    Write-Host "Dashboard: http://127.0.0.1:3000"
    Write-Host "Logs: $LogDir"
} catch {
    Write-Host "FIBA Statistics Cloud could not start:" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
    Write-Host "Logs: $LogDir"
    Read-Host "Press Enter to close"
    exit 1
}
