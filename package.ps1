<#
.SYNOPSIS
  Packs BARREL into one zip file for a demonstration on another computer.

.DESCRIPTION
  The zip holds the application, the built interface, the current public data and the trained
  models. It never holds your keys, saved work or imported prices. The other computer needs
  Windows and Python 3.12 or newer. It does not need Node.js.

.EXAMPLE
  ./package.ps1
.EXAMPLE
  ./package.ps1 -WithPythonPackages
.EXAMPLE
  ./package.ps1 -Test
#>
param(
    [switch]$WithPythonPackages,
    [switch]$Test
)
. "$PSScriptRoot\tools\scripts\common.ps1"
Install-Backend
Build-Interface
$script = Join-Path $Root 'tools\package_demo.py'
$command = @('-X', 'utf8', $script)
if ($WithPythonPackages) { $command += '--with-python-packages' }
Say 'Packing...'
& $VenvPython $command
if ($LASTEXITCODE -ne 0) { Quit 'The package was not built. See the message above.' }
if ($Test) {
    $zip = Get-ChildItem (Join-Path $Root 'output\package\*.zip') | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
    Say 'Starting the package in a temporary folder...'
    & $VenvPython -X utf8 $script --test $zip.FullName
    if ($LASTEXITCODE -ne 0) { Quit 'The package did not pass its check. See the message above.' }
}
exit 0
