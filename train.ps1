<#
.SYNOPSIS
  Trains BARREL's models on the data you have, and tests them on past dates they have not seen.

.DESCRIPTION
  The full run takes up to an hour. BARREL can stay open while it runs. New models are used
  only when their training finishes. If a stage fails, the earlier models stay in use.

  The last step writes MODEL_VALIDATION.md again, with the test results of the new models.

  -Only   trains only the models you name.
  -Quick  trains smaller forecast models, for a fast check.
  -Check  trains nothing. It records the estimate for the next report and checks the models
          you have. A refresh does the same by itself.

.EXAMPLE
  ./train.ps1
.EXAMPLE
  ./train.ps1 -Only nowcast, fairvalue
.EXAMPLE
  ./train.ps1 -Quick
.EXAMPLE
  ./train.ps1 -Check
#>
param(
    [ValidateSet('forecasts', 'nowcast', 'fairvalue', 'signals')][string[]]$Only,
    [switch]$Quick,
    [switch]$Check
)
. "$PSScriptRoot\tools\scripts\common.ps1"
Install-Backend
if (-not (Test-Path (Join-Path $Root 'data\curated\CURRENT'))) {
    Quit 'There is no data to train on yet. Run ./refresh.ps1 first.'
}
$command = @('-m', 'barrel.training')
if ($Quick) { $command += '--quick' }
if ($Check) { $command += '--check' }
if ($Only) { $command += '--only'; $command += $Only }
exit (Invoke-Backend $command)
