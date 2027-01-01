# This fixed worker runs from the verified per-batch package on the ADS host.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$report = Join-Path $root 'returning'
New-Item -ItemType Directory -Path $report -ErrorAction Stop | Out-Null
$phase = 'configuration'
try {
    $job = Get-Content -LiteralPath "$PSScriptRoot/job.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $wrapper = Join-Path $PSScriptRoot 'invoke_ads_python.ps1'
    $options = @{}
    if ($job.ads_root) { $options.AdsRoot = $job.ads_root }
    $queue = Join-Path $PSScriptRoot 'q'
    $slot = Join-Path (Join-Path $queue $job.batch) $job.resource
    $phase = 'preflight'
    $probe = Join-Path $report 'preflight.json'
    & $wrapper @options -Script "$PSScriptRoot/ads_preflight.py" -ScriptArgs @('--output',$probe) *> "$report/preflight.log"
    if ($LASTEXITCODE -ne 0 -or (Get-Content -LiteralPath $probe -Raw -Encoding UTF8 | ConvertFrom-Json).status -ne 'ok') {
        throw 'ADS preflight failed'
    }
    $phase = 'simulation'
    $arguments = @('--queue',$queue,'--batch',$job.batch,'--resource',$job.resource,
                   '--sha256',$job.sha256,'--scratch',"$root/w")
    & $wrapper @options -Script "$PSScriptRoot/run_ads_batch.py" -ScriptArgs $arguments *> "$report/worker.log"
    $code = $LASTEXITCODE
    if ($code -notin @(0,2)) { throw "ADS worker exited with $code" }
    foreach ($file in @('packet.zip','receipt.json')) {
        Copy-Item -LiteralPath "$slot/result/$file" -Destination $report
    }
    $state = @{phase='complete'; code=$code}
}
catch {
    $state = @{phase=$phase; code=1; error=$_.Exception.Message}
}
$state | ConvertTo-Json | Set-Content -LiteralPath "$report/node.json" -Encoding UTF8
Rename-Item -LiteralPath $report -NewName 'result'
exit $state.code
