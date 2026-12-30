<#
.SYNOPSIS
  Downloads the latest public data and publishes it if it passes every check.

.DESCRIPTION
  A failed refresh never damages the data you already have. BARREL can stay open while this runs.

  -Force     rebuilds the data even if no source has changed.
  -Offline   rebuilds it from the files already on this computer, without a download.
  -Only      refreshes only the sources you name. The other data stays as it is.
  -Fallback  builds the small reference set, for when nothing can be downloaded. It never
             replaces downloaded data.

  The exit code tells a scheduler how it ended:
    0  Everything was done.
    1  There is no new data. The data you had stays in use.
    2  The data is live, but something failed: a source, or a step that updates the models.
       The messages say what. The next refresh tries it again.

.EXAMPLE
  ./refresh.ps1
.EXAMPLE
  ./refresh.ps1 -Force
.EXAMPLE
  ./refresh.ps1 -Only weather, rates
#>
param(
    [switch]$Force,
    [switch]$Offline,
    [switch]$Fallback,
    [string[]]$Only
)
. "$PSScriptRoot\tools\scripts\common.ps1"
Install-Backend
$command = @('-m', 'barrel.ingest.build')
if ($Force) { $command += '--force' }
if ($Offline) { $command += '--offline' }
if ($Fallback) { $command += '--fallback' }
if ($Only) { $command += '--only'; $command += $Only }
exit (Invoke-Backend $command)
