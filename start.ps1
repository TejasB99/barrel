<#
.SYNOPSIS
  Starts BARREL on this computer and opens it in your browser.

.DESCRIPTION
  The first run creates a private Python environment, builds the interface and downloads the
  public data (about 76 MB). Later runs start in a few seconds. Press Ctrl+C to stop.

  If the first download is blocked, BARREL can start with a small set of reference figures.
  They are not current, so each later start tries the download again.

.EXAMPLE
  ./start.ps1
.EXAMPLE
  ./start.ps1 -Port 9000 -NoBrowser
.EXAMPLE
  ./start.ps1 -Offline
#>
param(
    [int]$Port = 8787,
    [switch]$NoBrowser,
    [switch]$Offline
)
. "$PSScriptRoot\tools\scripts\common.ps1"

function Test-ReferenceSet {
    # True while the only data is the small reference set.
    $curated = Join-Path $Root 'data\curated'
    if (-not (Test-Path "$curated\CURRENT")) { return $false }
    $report = "$curated\$((Get-Content "$curated\CURRENT" -Raw).Trim())\build_report.json"
    if (-not (Test-Path $report)) { return $false }
    return [bool](Get-Content $report -Raw -Encoding UTF8 | ConvertFrom-Json).reference_set
}

function Confirm-ReferenceSet {
    Write-Host ''
    Say 'The data did not download. BARREL can start with a small set of EIA figures from'
    Say 'September to December 2026 instead: stocks by region, and one month of the distillate'
    Say 'balance. They are not current, and the forecasts stay off. The next start tries again.'
    try { return (Read-Host '  Use the reference figures for now? (y/n)') -match '^\s*y' } catch { return $false }
}

Write-Host ''
Write-Host '  BARREL' -ForegroundColor DarkYellow
if ($Offline) { $env:BARREL_OFFLINE = '1' }

# If BARREL is already running, open it. If another program holds the port, use the next free one.
for ($try = 0; $try -lt 20; $try++) {
    $busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if (-not $busy) { break }
    try { $meta = Invoke-RestMethod "http://127.0.0.1:$Port/api/meta" -TimeoutSec 5 } catch { $meta = $null }
    if ($meta -and $meta.app_version) {
        Say "BARREL is already running at http://127.0.0.1:$Port"
        if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$Port" }
        exit 0
    }
    Say "Port $Port is in use by another program."
    $Port++
}

Install-Backend
Build-Interface

foreach ($folder in 'raw', 'curated', 'vintages', 'ledger', 'models', 'user', 'work') {
    New-Item -ItemType Directory -Force -Path (Join-Path $Root "data\$folder") | Out-Null
}
$HasData = Test-Path (Join-Path $Root 'data\curated\CURRENT')
if (-not $HasData -or ((Test-ReferenceSet) -and -not $Offline)) {
    Say 'Downloading public data from EIA. This takes a few minutes.'
    # 0: all done. 1: no data. 2: the data is there, but a smaller source failed. The messages say which.
    if ((Invoke-Backend @('-m', 'barrel.ingest.build')) -eq 1) {
        if ($HasData) { Say 'The data did not download, so BARREL still shows the small reference set.' }
        elseif (-not (Confirm-ReferenceSet)) { Quit 'The data did not download. Check your internet connection and run ./refresh.ps1.' }
        elseif ((Invoke-Backend @('-m', 'barrel.ingest.build', '--fallback')) -ne 0) { Quit 'The reference figures could not be used. See the message above.' }
    }
}

if (-not (Test-ReferenceSet) -and -not (Test-Path (Join-Path $Root 'data\models\weekly'))) {
    Say 'The forecasts are not trained yet. Run ./train.ps1 once (up to an hour). Everything else works without them.'
}

$serve = @('-m', 'barrel.api.main', '--port', "$Port")
if (-not $NoBrowser) { $serve += '--open' }
Say "Starting at http://127.0.0.1:$Port  (press Ctrl+C to stop)"
Write-Host ''
exit (Invoke-Backend $serve)
