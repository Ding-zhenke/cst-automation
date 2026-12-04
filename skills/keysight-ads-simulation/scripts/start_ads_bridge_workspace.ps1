[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$AdsAgent,
    [Parameter(Mandatory)][string]$Workspace,
    [Parameter(Mandatory)][string]$AdsInstance,
    [Parameter(Mandatory)][string]$Slot,
    [int]$PreviousPid = 0,
    [switch]$SeparateTask
)

$agentPath = (Resolve-Path -LiteralPath $AdsAgent -ErrorAction Stop).Path
$workspacePath = (Resolve-Path -LiteralPath $Workspace -ErrorAction Stop).Path
if (-not $env:ADS_AGENT_HOME) { throw 'Set ADS_AGENT_HOME to the configured bridge state directory.' }

$python = Join-Path (Split-Path $agentPath) 'python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Use ads-agent.exe from the isolated Bridge Python environment.'
}
$settings = Get-ItemProperty -LiteralPath 'HKCU:\Software\Keysight\EEsof License Configuration' -ErrorAction SilentlyContinue
$savedProduct = $settings.ADS_PRODSEL_PREVIOUS

$previousProduct = $env:ADS_PRODSEL_PREVIOUS
$previousAutostart = $env:ADS_PRODSEL_AUTOSTART
try {
    $env:ADS_PRODSEL_PREVIOUS = $savedProduct
    $env:ADS_PRODSEL_AUTOSTART = 'TRUE'
    $arguments = @('-B', (Join-Path $PSScriptRoot 'manage_ads_main.py'),
                   $workspacePath, $AdsInstance, $Slot, '--previous-pid', [string]$PreviousPid)
    if ($SeparateTask) { $arguments += '--separate-task' }
    & (Join-Path $PSScriptRoot 'invoke_hidden.ps1') -Executable $python -ArgumentList $arguments
    $launchExitCode = $LASTEXITCODE
}
finally {
    $env:ADS_PRODSEL_PREVIOUS = $previousProduct
    $env:ADS_PRODSEL_AUTOSTART = $previousAutostart
}
exit $launchExitCode
