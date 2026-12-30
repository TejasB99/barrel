<#
.SYNOPSIS
  Runs BARREL's automated tests.

.DESCRIPTION
  Backend tests check the accounting, the data rules and the API. Interface tests check
  formats, shared state and types. Browser tests open the real application; they need
  Playwright, which this script installs into BARREL's own environment the first time.

.EXAMPLE
  ./test.ps1
.EXAMPLE
  ./test.ps1 -Only backend
.EXAMPLE
  ./test.ps1 -Browser
#>
param(
    [ValidateSet('backend', 'interface')][string]$Only,
    [switch]$Browser
)
. "$PSScriptRoot\tools\scripts\common.ps1"
Install-Backend
$failed = @()

if ($Only -ne 'interface') {
    Say 'Backend tests'
    if ((Invoke-Backend @('-m', 'pytest', '-q')) -ne 0) { $failed += 'backend tests' }
}
if ($Only -ne 'backend') {
    Install-Frontend
    Push-Location (Join-Path $Root 'frontend')
    try {
        Say 'Interface types'
        & npm run check --silent
        if ($LASTEXITCODE -ne 0) { $failed += 'interface types' }
        Say 'Interface tests'
        & npm run test --silent
        if ($LASTEXITCODE -ne 0) { $failed += 'interface tests' }
    } finally { Pop-Location }
}
if ($Browser) {
    Build-Interface
    & $VenvPython -c 'import playwright' 2>$null
    if ($LASTEXITCODE -ne 0) {
        Say 'Installing the test browser...'
        & $VenvPython -m pip --isolated install --quiet --disable-pip-version-check --index-url https://pypi.org/simple playwright
        & $VenvPython -m playwright install chromium
    }
    Say 'Browser tests'
    & $VenvPython -X utf8 (Join-Path $Root 'tools\browser_tests.py')
    if ($LASTEXITCODE -ne 0) { $failed += 'browser tests' }
}

Write-Host ''
if ($failed) { Quit ('Failed: ' + ($failed -join ', ') + '.') }
Write-Host '  Every test passed.' -ForegroundColor Green
