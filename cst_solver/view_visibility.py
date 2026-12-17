"""Bounded Windows UI Automation fallback for the modeler's Axes checkbox."""
import json
import os
import subprocess


_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$request = $env:CST_VIEW_REQUEST | ConvertFrom-Json
$p = Get-Process -Id $request.pid
$hwnd = $p.MainWindowHandle
function Assert-Owner {
    $p.Refresh()
    if ($p.ProcessName -notlike 'CST*' -or $hwnd -eq 0 -or $p.MainWindowHandle -ne $hwnd -or
        $p.StartTime.ToUniversalTime().ToFileTimeUtc().ToString() -cne $request.started) {
        throw 'CST main window identity changed'
    }
}
Assert-Owner
$window = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
function Find-Visible([string]$name) {
    $condition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::NameProperty, $name)
    $window.FindAll([System.Windows.Automation.TreeScope]::Descendants, $condition) |
        Where-Object { $_.Current.ProcessId -eq $request.pid -and $_.Current.IsEnabled -and
                       -not $_.Current.IsOffscreen -and $_.Current.Name -ceq $name }
}
function Read-Pair {
    $axes = @(Find-Visible 'Axes')
    $box = @(Find-Visible 'Bounding Box')
    if ($axes.Count -ne 1 -or $box.Count -ne 1) { return }
    $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
    if (-not [System.Windows.Automation.Automation]::Compare(
        $walker.GetParent($axes[0]), $walker.GetParent($box[0]))) { return }
    foreach ($item in @($axes[0], $box[0])) {
        if ($item.Current.ControlType.ProgrammaticName -notin @('ControlType.CheckBox','ControlType.Button')) {
            throw 'Unexpected visibility control'
        }
        $item.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
    }
}
$restore = $null
try {
    $pair = @(Read-Pair)
    if ($pair.Count -ne 2) {
        $tabs = @(Find-Visible 'View' | Where-Object {
            $_.Current.ControlType -eq [System.Windows.Automation.ControlType]::TabItem })
        if ($tabs.Count -ne 1) { throw 'View tab unavailable' }
        $tab = $tabs[0].GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        $group = $tab.Current.SelectionContainer
        $selection = $group.GetCurrentPattern([System.Windows.Automation.SelectionPattern]::Pattern).Current.GetSelection()
        if ($tab.Current.IsSelected -or $selection.Count -ne 1) { throw 'Visibility controls unavailable' }
        $restore = $selection[0].GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        Assert-Owner
        $tab.Select()
        $pair = @(Read-Pair)
    }
    if ($pair.Count -ne 2) { throw 'Unique adjacent visibility controls required' }
    $changed = $false
    Assert-Owner
    if ($pair[0].Current.ToggleState.ToString() -ceq 'Off') {
        $pair[0].Toggle()
        $changed = $true
        Start-Sleep -Milliseconds 120
    }
    Assert-Owner
    @{axes=$pair[0].Current.ToggleState.ToString(); box=$pair[1].Current.ToggleState.ToString();
      axes_changed=$changed} | ConvertTo-Json -Compress
} finally {
    if ($restore -and $tab.Current.IsSelected) { Assert-Owner; $restore.Select() }
}
'''


def ensure_axes(identity):
    """Use a paired, enabled Axes/Bounding Box control only. Never send keys."""
    pid, started = identity['pid'], identity['started']
    if type(pid) is not int or pid <= 0 or type(started) is not int or started <= 0:
        raise ValueError('Exact Windows PID and creation time required')
    powershell = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'),
                              'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    request = json.dumps(dict(pid=pid, started=str(started)))
    result = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command', _SCRIPT],
                            creationflags=0x08000000, capture_output=True, timeout=6,
                            encoding='utf-8', errors='replace', env=dict(os.environ, CST_VIEW_REQUEST=request))
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[:512] or 'Visibility controls unavailable')
    return json.loads(result.stdout.lstrip('\ufeff'))
