# Shared by start.ps1, refresh.ps1, train.ps1, test.ps1 and package.ps1.
# Works in Windows PowerShell 5.1 and PowerShell 7.

$ErrorActionPreference = 'Stop'
$Root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'
$env:PYTHONUTF8 = '1'

function Say([string]$Text) { Write-Host "  $Text" }

function Quit([string]$Text) {
    Write-Host ''
    Write-Host "  $Text" -ForegroundColor Yellow
    Write-Host ''
    exit 1
}

function Find-Python {
    # Returns the command for a Python that is new enough, as an array.
    $candidates = @(@('py', '-3.13'), @('py', '-3.12'), @('python'), @('python3'))
    foreach ($c in $candidates) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($c | Select-Object -Skip 1) + @('-c', 'import sys; print(sys.version_info >= (3, 12))')
        try { $ok = & $c[0] $rest 2>$null } catch { $ok = '' }
        if ("$ok".Trim() -eq 'True') { return , $c }
    }
    Quit 'BARREL needs Python 3.12 or newer. Install it from https://www.python.org/downloads/ and run this again.'
}

function Install-Backend {
    # Creates the private Python environment, and updates it only when the package list changed.
    if (-not (Test-Path $VenvPython)) {
        Say 'Creating a private Python environment...'
        $py = Find-Python
        & $py[0] (@($py | Select-Object -Skip 1) + @('-m', 'venv', (Join-Path $Root '.venv')))
        if ($LASTEXITCODE -ne 0) { Quit 'Python could not create the environment. See the message above.' }
    }
    $list = Join-Path $Root 'requirements.lock.txt'
    $stamp = Join-Path $Root '.venv\.barrel-packages'
    $hash = (Get-FileHash $list -Algorithm SHA256).Hash
    if ((Test-Path $stamp) -and ((Get-Content $stamp -Raw).Trim() -eq $hash)) { return }
    $wheels = Join-Path $Root 'vendor\wheels'
    if (Test-Path $wheels) {
        Say 'Installing Python packages from the copies in this folder...'
        & $VenvPython -m pip --isolated install --quiet --disable-pip-version-check --no-index --find-links $wheels -r $list
    } else {
        Say 'Installing Python packages...'
        & $VenvPython -m pip --isolated install --quiet --disable-pip-version-check --index-url https://pypi.org/simple -r $list
    }
    if ($LASTEXITCODE -ne 0) { Quit 'The Python packages did not install. Check your internet connection and run this again.' }
    Set-Content -Path $stamp -Value $hash -Encoding ascii
}

function Install-Frontend {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Quit 'This step needs Node.js 20 or newer. Install it from https://nodejs.org/ and run this again.'
    }
    $front = Join-Path $Root 'frontend'
    $stamp = Join-Path $front 'node_modules\.barrel-packages'
    $hash = (Get-FileHash (Join-Path $front 'package-lock.json') -Algorithm SHA256).Hash
    if ((Test-Path $stamp) -and ((Get-Content $stamp -Raw).Trim() -eq $hash)) { return }
    Say 'Installing interface packages...'
    Push-Location $front
    try { & npm ci --no-audit --no-fund --loglevel=error } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { Quit 'The interface packages did not install. Check your internet connection and run this again.' }
    Set-Content -Path $stamp -Value $hash -Encoding ascii
}

function Test-InterfaceCurrent {
    $built = Join-Path $Root 'frontend\dist\index.html'
    if (-not (Test-Path $built)) { return $false }
    $front = Join-Path $Root 'frontend'
    if (-not (Test-Path (Join-Path $front 'src'))) { return $true }
    # Everything that goes into the build: the code, and the files that say how to build it.
    $parts = @(Get-ChildItem (Join-Path $front 'src'), (Join-Path $front 'public') -Recurse -File -ErrorAction SilentlyContinue)
    $parts += Get-ChildItem $front -File
    $newest = $parts | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
    return ($newest.LastWriteTimeUtc -le (Get-Item $built).LastWriteTimeUtc)
}

function Build-Interface([switch]$Force) {
    if ((Test-InterfaceCurrent) -and -not $Force) { return }
    if (-not (Get-Command npm -ErrorAction SilentlyContinue) -and (Test-Path (Join-Path $Root 'frontend\dist\index.html'))) {
        Say 'Node.js is not installed, so BARREL uses the interface that is already built.'
        return
    }
    Install-Frontend
    Say 'Building the interface...'
    Push-Location (Join-Path $Root 'frontend')
    try { & npm run build --silent } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { Quit 'The interface did not build. See the message above.' }
}

function Invoke-Backend([string[]]$Arguments) {
    # Runs a BARREL Python module and returns its exit code. Output goes straight to the screen.
    Push-Location (Join-Path $Root 'backend')
    try { & $VenvPython -X utf8 $Arguments | Out-Host } finally { Pop-Location }
    return $LASTEXITCODE
}
