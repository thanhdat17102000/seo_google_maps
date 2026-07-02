# Backup seo.db
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Db = Join-Path $Root "seo.db"
$BackupDir = Join-Path $Root "backups"
if (-not (Test-Path $BackupDir)) { New-Item -ItemType Directory -Path $BackupDir | Out-Null }
if (-not (Test-Path $Db)) { Write-Host "No seo.db found"; exit 1 }
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$Dest = Join-Path $BackupDir "seo.$Stamp.db"
Copy-Item $Db $Dest
Get-ChildItem $BackupDir -Filter "seo.*.db" | Sort-Object LastWriteTime -Descending | Select-Object -Skip 14 | Remove-Item -Force
Write-Host "Backed up to $Dest"
