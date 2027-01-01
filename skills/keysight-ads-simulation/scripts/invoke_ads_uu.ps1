# Use the installed UU bridge and its isolated Python. No service installation.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $Run,
    [Parameter(ParameterSetName='Send', Mandatory)][string] $Plan,
    [Parameter(ParameterSetName='Resume', Mandatory)][switch] $Resume,
    [int] $WaitSeconds = 3600,
    [switch] $CheckPeer,
    [string] $UUScripts
)
$ErrorActionPreference = 'Stop'
if (-not $UUScripts) {
    $homeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
    $UUScripts = Join-Path $homeDir 'plugins/cache/uu-file-bridge-local/uu-file-bridge/0.8.10/skills/uu-transfer/scripts'
}
$UUScripts = (Resolve-Path -LiteralPath $UUScripts).Path
$Run = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Run)
if ($Plan) {
    $Plan = (Resolve-Path -LiteralPath $Plan).Path
    if (Test-Path -LiteralPath $Run) { throw 'Run directory already exists. Resume the original job.' }
}
elseif (!(Test-Path -LiteralPath (Join-Path $Run 'uu.json'))) { throw 'Missing original UU batch' }
$python = Join-Path $env:LOCALAPPDATA 'UUFileBridge/runtime/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
    Import-Module (Join-Path $UUScripts 'UUFileBridge.psm1') -Force
    $probe = Invoke-UUBridge doctor
    if ($LASTEXITCODE -ne 0 -or !(($probe | ConvertFrom-Json).logged_in)) {
        Write-Output $probe
        exit 1
    }
}
$options = @('-I','-X','utf8','-B',"$PSScriptRoot/ads_uu.py",$Run,'--uu-scripts',$UUScripts,'--wait',"$WaitSeconds")
if ($Plan) { $options += @('--plan',$Plan) }
if ($CheckPeer) { $options += '--check-peer' }
& "$PSScriptRoot/invoke_hidden.ps1" -Executable $python -ArgumentList $options
exit $LASTEXITCODE
