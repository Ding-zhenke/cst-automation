import copy
import json
import os
import subprocess
import time

import pytest


def snapshot():
    return dict(pid=70, hwnd=90, creation_time='100', root_id='1,2', owner_hwnd=80,
                owner_pid=70, title='CST MICROWAVE STUDIO 2026',
                body='Inconsistent model information.\nPlease perform a structure update before start editing.',
                complete=True, observed_at=time.time(), unsupported_controls=[], controls=[
                    dict(id='1,3', name='Ok', kind='ControlType.Button', enabled=True, selected=None)])


def test_acknowledge_observed_cst_warning(monkeypatch):
    from cst_solver import qt_structure_update as dialog

    observed = snapshot()
    calls = []
    def bridge(request):
        calls.append(request)
        return observed if len(calls) == 1 else {'action_requested': True}
    monkeypatch.setattr(dialog, '_bridge', bridge)
    fresh = dialog.inspect(pid=70, hwnd=90, expected_creation_time='100')
    result = dialog.acknowledge(fresh, authorization_note='Confirm the read-only warning')
    assert [r['action'] for r in calls] == ['inspect_structure_update', 'acknowledge_structure_update']
    assert calls[1]['snapshot'] == fresh
    assert result['action_requested'] is True


@pytest.mark.parametrize('change', [
    {'body': 'Save changes?'}, {'owner_pid': 71}, {'complete': False}, {'observed_at': 0},
    {'unsupported_controls': ['ControlType.Edit']}, {'controls': []},
    {'controls': [{'id': '1,3', 'kind': 'ControlType.Button', 'name': 'Start', 'enabled': True}]},
])
def test_other_prompts_are_never_acknowledged(monkeypatch, change):
    from cst_solver import qt_structure_update as dialog

    monkeypatch.setattr(dialog, '_bridge', lambda r: pytest.fail('UIA requested'))
    observed = dict(snapshot(), **change)
    with pytest.raises(ValueError):
        dialog.acknowledge(observed, authorization_note='Confirm exact warning')


@pytest.mark.skipif(os.name != 'nt', reason='PowerShell comparison without desktop')
@pytest.mark.parametrize('changed', [None, 'owner_hwnd', 'root_id', 'body', 'controls'])
def test_live_readback_must_match_reviewed_snapshot(changed):
    from cst_solver.result_cache_dialog import _GUARD_SCRIPT

    expected = snapshot()
    actual = copy.deepcopy(expected)
    if changed == 'controls':
        actual['controls'].append(dict(actual['controls'][0], id='1,4', name='Cancel'))
    elif changed:
        actual[changed] = 81 if changed == 'owner_hwnd' else 'Changed'
    code = _GUARD_SCRIPT + (
        "\n$ErrorActionPreference='Stop'; $a=$env:EXPECTED | ConvertFrom-Json; "
        "$b=$env:ACTUAL | ConvertFrom-Json; Assert-StructureUpdateSnapshot $b $a | ConvertTo-Json -Compress"
    )
    ps = os.path.join(os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    result = subprocess.run([ps, '-NoProfile', '-NonInteractive', '-Command', code],
                            env=dict(os.environ, EXPECTED=json.dumps(expected), ACTUAL=json.dumps(actual)),
                            capture_output=True, timeout=5, creationflags=0x08000000)
    assert (result.returncode == 0) == (changed is None), result.stderr
    if changed is None:
        assert json.loads(result.stdout)['name'] == 'Ok'
