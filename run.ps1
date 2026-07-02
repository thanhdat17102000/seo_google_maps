# Run SEO Google Search dashboard — single instance, clean port, health check
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Port = 8767
$HostAddr = "127.0.0.1"
$LockFile = Join-Path $Root ".server.lock"
$LogDir = Join-Path $Root "logs"
$LogFile = Join-Path $LogDir "app.log"

function Stop-PortListeners {
    param([int]$ListenPort)
    try {
        $conns = Get-NetTCPConnection -LocalPort $ListenPort -State Listen -ErrorAction SilentlyContinue
        foreach ($c in $conns) {
            $procId = $c.OwningProcess
            if ($procId -and $procId -ne 0) {
                Write-Host "Stopping process $procId on port $ListenPort..."
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            }
        }
    } catch {
        Write-Host "Port cleanup note: $_"
    }
    Start-Sleep -Milliseconds 500
}

function Test-ServerHealth {
    param([string]$Url, [int]$MaxAttempts = 10)
    for ($i = 1; $i -le $MaxAttempts; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($resp.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Seconds 1
    }
    return $false
}

function Rotate-LogFile {
    param([string]$Path, [int]$Keep = 7)
    if (-not (Test-Path $Path)) { return }
    $dir = Split-Path $Path -Parent
    $base = Split-Path $Path -Leaf
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $archived = Join-Path $dir "${base}.$stamp"
    Move-Item -Path $Path -Destination $archived -Force -ErrorAction SilentlyContinue
    Get-ChildItem -Path $dir -Filter "${base}.*" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -Skip $Keep |
        Remove-Item -Force -ErrorAction SilentlyContinue
}

# Prevent double-start via lock file
if (Test-Path $LockFile) {
    $oldPid = Get-Content $LockFile -ErrorAction SilentlyContinue
    if ($oldPid -and (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) {
        Write-Host "Server already running (PID $oldPid). Stop it first or delete $LockFile"
        exit 1
    }
    Remove-Item $LockFile -Force -ErrorAction SilentlyContinue
}

Stop-PortListeners -ListenPort $Port

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }
Rotate-LogFile -Path $LogFile

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Host "Virtual env not found. Run: python -m venv .venv; pip install -r requirements.txt"
    exit 1
}

Set-Location (Join-Path $Root "backend")

$proc = Start-Process -FilePath $Python `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", $HostAddr, "--port", "$Port", "--reload" `
    -RedirectStandardOutput $LogFile `
    -RedirectStandardError $LogFile `
    -PassThru `
    -WindowStyle Hidden

$proc.Id | Set-Content $LockFile
Write-Host "Started uvicorn PID $($proc.Id) on http://${HostAddr}:${Port}/"
Write-Host "Log: $LogFile"

$healthUrl = "http://${HostAddr}:${Port}/health"
if (Test-ServerHealth -Url $healthUrl) {
    Write-Host "Health check OK: $healthUrl"
} else {
    Write-Host "Warning: health check failed — server may still be starting. Check $LogFile"
}

Write-Host "Press Ctrl+C in this window does NOT stop the server. To stop:"
Write-Host "  Stop-Process -Id $($proc.Id) -Force; Remove-Item '$LockFile'"
