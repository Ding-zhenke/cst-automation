"""Owned studies pass the real queue/dispatch gate without weakening contracts."""
import copy

import pytest

from test_workflow_enforcement import setup, bind, submit, runtime_for
from tpc_service.errors import ServiceError
from tpc_service.sessions.store import read, write
from tpc_service.sessions import workflow


def settings():
    return {'operation': 'run_parameter_study', 'spec': {
        'schema_version': 1, 'name': 'structure_scan',
        'parameters': {'gap': {'scope': 'em', 'unit': 'mm'}},
        'points': [{'values': {'gap': 0.2}}, {'values': {'gap': 0.3}}],
        'task': {'name': 'SP', 'mode': 'network', 'results': [
            {'name': 's11', 'tree_path': r'Tasks\SP\S-Parameters\S1,1', 'run_id': 0}]},
        'em': {'results': [{'tree_path': r'1D Results\S-Parameters\S1,1', 'run_id': 0}]},
    }}


def queue(setup, data=None, request='study'):
    return submit(setup, 'circuit', {'kind': 'study', 'settings': data or settings()}, request)


def current_worker(setup):
    state = read(setup[2] / 'session.json')
    state['worker_capabilities'] = [workflow.STUDY_CAPABILITY]
    write(setup[2] / 'session.json', state)


def test_explicit_unbound_study_reaches_same_owned_app(setup, monkeypatch):
    from tpc_service.sessions import operations
    current_worker(setup)
    job = queue(setup)
    assert job['workflow_guard']['kind'] == workflow.STUDY_CAPABILITY
    app = object()
    runtime = runtime_for(setup, app)
    received = []
    monkeypatch.setattr(operations, 'circuit',
        lambda runtime, borrowed, record, params: received.append((borrowed, record['path'], params)) or {'ok': True})
    assert operations.execute(runtime, job) == {'ok': True}
    assert received == [(app, str(setup[3]), job['params'])]


@pytest.mark.parametrize('change', ['missing_spec', 'unknown_setting', 'other_workflow',
    'missing_point_value', 'nonfinite_point', 'missing_em', 'history_run', 'wrong_task_path'])
def test_bad_study_never_queues_or_opens_native(setup, change):
    data = settings()
    if change == 'missing_spec':
        del data['spec']
    elif change == 'unknown_setting':
        data['reuse'] = 'verified'
    elif change == 'other_workflow':
        data['workflow'] = 'another'
    elif change == 'missing_point_value':
        data['spec']['points'][0]['values'] = {}
    elif change == 'nonfinite_point':
        data['spec']['points'][0]['values']['gap'] = float('inf')
    elif change == 'missing_em':
        del data['spec']['em']
    elif change == 'history_run':
        data['spec']['em']['results'][0]['run_id'] = 2
    elif change == 'wrong_task_path':
        data['spec']['task']['results'][0]['tree_path'] = r'Tasks\Other\S1,1'
    with pytest.raises((ServiceError, ValueError)):
        queue(setup, data)
    assert setup[-1] == []
    assert not list((setup[2] / 'jobs').glob('*.json'))


def test_legacy_sequence_remains_guarded(setup):
    with pytest.raises(ServiceError) as caught:
        queue(setup, {'operation': 'parameter_sequence', 'spec': settings()['spec']})
    assert caught.value.code == 'workflow_required'
    assert setup[-1] == []


def test_study_cannot_bypass_bound_workflow(setup):
    bind(setup)
    with pytest.raises(ServiceError) as caught:
        queue(setup)
    assert caught.value.code == 'workflow_route_unsupported'
    assert setup[-1] == []


def test_em_only_contract_still_refuses_study(setup):
    from test_workflow_em_only import em_spec
    manager, ref, *_ = setup
    manager.bind_workflow(ref['session_id'], ref['credential'], 'p', em_spec())
    with pytest.raises(ServiceError) as caught:
        queue(setup)
    assert caught.value.code == 'workflow_route_unsupported'
    assert setup[-1] == []


def test_orphan_ownership_marker_refuses_unbound_study(setup):
    write(workflow.marker(setup[3]), {'session_folder': 'other', 'project_id': 'p'})
    with pytest.raises(ServiceError) as caught:
        queue(setup)
    assert caught.value.code == 'workflow_route_unsupported'
    assert setup[-1] == []


@pytest.mark.parametrize('condition', ['closed', 'unsaved', 'uncertain', 'changed_file', 'busy'])
def test_study_needs_saved_idle_owned_input(setup, condition):
    state = read(setup[2] / 'session.json')
    if condition == 'closed':
        state['projects']['p']['tab_closed'] = True
    elif condition == 'unsaved':
        state['projects']['p']['saved'] = False
    elif condition == 'uncertain':
        state['uncertain_jobs'] = ['unknown']
    elif condition == 'changed_file':
        setup[3].write_bytes(b'external edit')
    elif condition == 'busy':
        submit(setup, 'solve', {}, 'prior')
        setup[-1].clear()
        state = read(setup[2] / 'session.json')
    write(setup[2] / 'session.json', state)
    with pytest.raises(ServiceError):
        queue(setup)
    assert setup[-1] == []


@pytest.mark.parametrize('change', ['spec', 'saved_input', 'capability'])
def test_dispatch_rechecks_before_project_acquisition(setup, change):
    from tpc_service.sessions.operations import execute
    current_worker(setup)
    job = queue(setup)
    if change == 'spec':
        job = copy.deepcopy(job)
        job['params']['settings']['spec']['points'][0]['values']['gap'] = 0.4
    else:
        state = read(setup[2] / 'session.json')
        if change == 'saved_input':
            import hashlib
            setup[3].write_bytes(b'new saved model')
            state['projects']['p']['saved_digest'] = hashlib.sha256(setup[3].read_bytes()).hexdigest()
        else:
            state['worker_capabilities'] = []
        write(setup[2] / 'session.json', state)
    runtime = runtime_for(setup)
    runtime.project = lambda *a: pytest.fail('Gate failure must precede native acquisition')
    with pytest.raises(ServiceError) as caught:
        execute(runtime, job)
    assert caught.value.code == ('workflow_worker_upgrade_required' if change == 'capability' else 'workflow_stale_request')


def test_old_live_worker_rejected_at_submission_without_restart(setup, monkeypatch):
    state = read(setup[2] / 'session.json')
    state['worker'] = {'pid': 123}
    write(setup[2] / 'session.json', state)
    monkeypatch.setattr(workflow, 'alive', lambda identity: True)
    with pytest.raises(ServiceError) as caught:
        queue(setup)
    assert caught.value.code == 'workflow_worker_upgrade_required'
    assert setup[-1] == []
    assert read(setup[2] / 'session.json')['worker'] == {'pid': 123}


def test_session_mcp_uses_same_study_guard(setup, monkeypatch):
    from cst_mcp import tools
    from cst_mcp.session_tools import register_session_tools
    for name in ('TOOL_SPECS', 'HANDLERS', 'READ_TOOLS', 'WRITE_TOOLS'):
        monkeypatch.setattr(tools, name, getattr(tools, name).copy())
    manager, ref, *_ = setup
    register_session_tools(str(manager.root), replace=True)
    identity = {key: ref[key] for key in ('session_id', 'credential')}
    out = tools.dispatch('submit_cst_session_operation', dict(identity, request_id='study-mcp',
        operation='circuit', params={'project_id': 'p', 'kind': 'study', 'settings': settings()}))
    assert out['ok'], out
    jobs = [read(path) for path in (setup[2] / 'jobs').glob('*.json')]
    assert len(jobs) == 1 and jobs[0]['workflow_guard']['spec_digest']


def test_session_cli_uses_same_study_guard(setup, monkeypatch, capsys):
    from tpc_service.sessions.__main__ import main
    from tpc_service.sessions.manager import SessionManager
    manager, ref, folder, *_ = setup
    monkeypatch.setattr(SessionManager, '_launch', lambda *a, **k: None)
    reference, params = folder / 'reference.json', folder / 'study-params.json'
    write(reference, ref)
    write(params, {'project_id': 'p', 'kind': 'study', 'settings': settings()})
    assert main(['--root', str(manager.root), '--reference', str(reference),
        'submit', '--request-id', 'study-cli', '--operation', 'circuit', '--params-file', str(params)]) == 0
    assert 'circuit-parameter-study-v1' in capsys.readouterr().out
    jobs = [read(path) for path in (folder / 'jobs').glob('*.json')]
    assert len(jobs) == 1 and jobs[0]['workflow_guard']['spec_digest']


def reference_settings():
    return {'operation': 'expose_em_port_references', 'block_name': 'cell',
            'expected_pins': ['1', '2'], 'allow_layout_reset': True}


def test_reference_configuration_refuses_old_live_worker_before_queue(setup, monkeypatch):
    state = read(setup[2] / 'session.json')
    state['worker'] = {'pid': 123}
    write(setup[2] / 'session.json', state)
    monkeypatch.setattr(workflow, 'alive', lambda identity: True)
    with pytest.raises(ServiceError) as caught:
        submit(setup, 'circuit', {'kind': 'build', 'settings': reference_settings()})
    assert caught.value.code == 'workflow_worker_upgrade_required' and setup[-1] == []


def test_reference_configuration_rechecks_worker_before_acquisition(setup):
    from tpc_service.sessions.operations import execute
    job = submit(setup, 'circuit', {'kind': 'build', 'settings': reference_settings()})
    runtime = runtime_for(setup)
    runtime.project = lambda *args: pytest.fail('No native acquisition on unsupported worker')
    with pytest.raises(ServiceError) as caught:
        execute(runtime, job)
    assert caught.value.code == 'workflow_worker_upgrade_required'


def test_reference_configuration_uses_same_owned_app(setup, monkeypatch):
    from cst_automation.circuit_port_references import CAPABILITY
    from tpc_service.sessions import operations
    state = read(setup[2] / 'session.json')
    state['worker_capabilities'] = [CAPABILITY]
    write(setup[2] / 'session.json', state)
    job = submit(setup, 'circuit', {'kind': 'build', 'settings': reference_settings()})
    app = object()
    calls = []
    monkeypatch.setattr(operations, 'circuit', lambda runtime, borrowed, record, params: calls.append(borrowed) or {'ok': True})
    assert operations.execute(runtime_for(setup, app), job) == {'ok': True}
    assert calls == [app]
