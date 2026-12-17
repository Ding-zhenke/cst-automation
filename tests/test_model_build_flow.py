"""Offline owner, native call order and failed-build lifecycle tests."""
from contextlib import contextmanager
import hashlib
import json
import os
import subprocess
from types import SimpleNamespace

import pytest

from cst_solver import dialogs
from tpc_service.errors import ServiceError
from tpc_service.sessions import manager, model_build, operations, store, worker
from tpc_service.sessions.native import file_digest
from tpc_service.sessions.validation import validate


@pytest.fixture
def build(tmp_path, monkeypatch):
    path = tmp_path / 'draft.cst'
    path.write_bytes(b'last good stage')
    record = dict(project_id='draft', path=str(path), saved_digest=file_digest(path),
                  saved=True, build_origin_job_id='create')
    state = dict(status='ready', session_id='ses-build', environment={'pid': 10},
                 worker={'pid': 11}, projects={'draft': record}, worker_capabilities=[model_build.CAPABILITY])
    events = []
    opened = [str(path), str(tmp_path / 'other.cst')]

    @contextmanager
    def quiet():
        events.append('quiet')
        try:
            yield
        finally:
            events.append('restore')

    def close():
        events.append('close')
        opened.remove(str(path))

    validation = dict(rebuild_ok=True, rebuild_performed=True, rebuild_returned=True, message_summary={})
    model = SimpleNamespace(is_solver_running=lambda timeout: False,
                            add_to_history=lambda *_: events.append('history'))
    handle = SimpleNamespace(filename=lambda: str(path), close=close, model3d=model,
                             activate=lambda: events.append('activate'))
    environment = SimpleNamespace(pid=10, quiet_mode_enabled=quiet, get_open_project=lambda _: handle,
                                  list_open_projects=lambda: list(opened))
    app = SimpleNamespace(project=environment, cst_file=handle,
                          create_brick=lambda *_: events.append('brick'),
                          reset_view=lambda: events.append('view'),
                          validate_model=lambda: events.append('validate') or validation)
    runtime = SimpleNamespace(app=app, folder=tmp_path, backend='cst', state=lambda: state,
                              handles={'draft': handle}, project=lambda _: (app, record),
                              save=lambda *_: events.append('save') or record,
                              dialog_monitor=SimpleNamespace(failure=None))
    calls = [dict(method='create_brick', args=[0, 1, 0, 1, 0, 1, 'body'])]
    job = dict(operation='model_api', job_id='failed', operation_id='build', session_id='ses-build',
               params=dict(project_id='draft', calls=calls), fingerprint='f', status='running')
    discard = dict(operation=model_build.DISCARD, job_id='discard', params=dict(
        project_id='draft', failed_job_id='failed', expected_digest=record['saved_digest'],
        confirm_idle=True, confirm_discard=True, review_note='Generated draft only, no other edits'))
    monkeypatch.setattr(model_build, 'alive', lambda identity: True)
    monkeypatch.setattr(store, 'alive', lambda identity: True)
    monkeypatch.setattr(dialogs, 'check_dialogs', lambda *args, **kwargs: [])
    return SimpleNamespace(tmp_path=tmp_path, path=path, state=state, events=events, opened=opened,
                           model=model, app=app, environment=environment, validation=validation,
                           runtime=runtime, record=record, job=job, discard=discard)


@pytest.mark.parametrize('history', [False, True])
def test_success_resets_before_save_and_restores_mode(build, history):
    if history:
        build.job.update(operation='history', params=dict(project_id='draft', stage_id='s', name='step',
                         vba='test', preview_digest=hashlib.sha256(b'test').hexdigest()))
    result = operations._execute_operation(build.runtime, build.job)
    assert build.events == ['quiet', 'history' if history else 'brick', 'validate', 'restore', 'view', 'save']
    assert result['quiet_mode_used'] and result['view_reset']['returned']
    assert store.read(build.tmp_path / 'checkpoints/failed.json')['view_reset'] == result['view_reset']


def test_view_error_preserves_validated_model_and_reports_error(build):
    def fail():
        raise RuntimeError('camera failed')
    build.app.reset_view = fail
    result = operations._execute_operation(build.runtime, build.job)
    assert result['saved'] and not result['view_reset']['returned']
    assert 'camera failed' in result['view_reset']['error']


def test_reset_after_reopen_targets_owned_tab_without_history_or_save(build):
    job = dict(operation='reset_view', params={'project_id': 'draft'})
    validate(job['operation'], job['params'])
    result = operations.execute(build.runtime, job)
    assert build.events == ['activate', 'view']
    assert result['view_reset']['returned'] and not result['saved']
    build.record['tab_closed'] = True
    with pytest.raises(ServiceError):
        operations.execute(build.runtime, job)
    assert build.events == ['activate', 'view']


def test_history_error_titles_are_detected_without_generic_ok_matching():
    for title in ('History Error', 'CST MICROWAVE STUDIO - History Error'):
        assert dialogs._is_qt_dialog('Qt683QWindow', title, True)
    assert not dialogs._is_qt_dialog('Qt683QWindow', 'Custom History Error', True)


def test_visibility_is_set_before_fit_and_checked_again_at_handoff(build, monkeypatch):
    from cst_solver import view_visibility
    build.environment.active_project = lambda: build.app.cst_file
    build.model.Plot = SimpleNamespace(DrawBox=lambda value: build.events.append(('box', value)))
    def check(identity):
        assert identity == build.state['environment']
        build.events.append('axes')
        return dict(axes='On', box='On', axes_changed=False)
    monkeypatch.setattr(view_visibility, 'ensure_axes', check)
    result = operations._execute_operation(build.runtime, build.job)
    assert result['view_reset']['visibility']['verified']
    assert build.events[-4:] == [('box', True), 'axes', 'view', 'save']
    operations._execute_operation(build.runtime, build.job)
    assert build.events.count('axes') == 1
    operations.execute(build.runtime, dict(operation='reset_view', params={'project_id': 'draft'}))
    assert build.events[-4:] == ['activate', ('box', True), 'axes', 'view']


@pytest.mark.skipif(os.name != 'nt', reason='Windows PowerShell, mock controls only')
@pytest.mark.parametrize('initial,expected', [('On', False), ('Off', True), ('Indeterminate', False)])
def test_axes_switch_only_if_unchecked(initial, expected):
    from cst_solver.view_visibility import _SCRIPT
    # Run just the decision block with mocked controls, with no desktop or UIA connection.
    test = r'''
    $ErrorActionPreference = 'Stop'
    function Assert-Owner {}
    function Read-Pair {
        $a = [pscustomobject]@{Current=[pscustomobject]@{ToggleState=$env:INITIAL_AXES}}
        $a | Add-Member ScriptMethod Toggle {
            if ($this.Current.ToggleState -ne 'Off') { throw 'Would switch off' }
            $this.Current.ToggleState = 'On'
        }
        $a
        [pscustomobject]@{Current=[pscustomobject]@{ToggleState='On'}}
    }
    ''' + _SCRIPT[_SCRIPT.index('$restore = $null'):]
    exe = os.path.join(os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    result = subprocess.run([exe, '-NoProfile', '-NonInteractive', '-Command', test],
                            env=dict(os.environ, INITIAL_AXES=initial), timeout=10,
                            capture_output=True, text=True, creationflags=0x08000000)
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed['axes_changed'] is expected and observed['box'] == 'On'
    assert observed['axes'] == ('On' if expected else initial)


def test_material_batch_reserves_explicit_colors_and_reuses_prior_without_mutation(build):
    import copy
    from cst_solver.material.materials import MaterialMixin, choose_color
    from tpc_service.sessions.material_colors import plan
    first = choose_color('new', set())
    calls = [dict(method='create_material_custom', args=['new', 2, 1, 0]),
             dict(method='create_material_custom', args=['manual', 4, 1, 0], kwargs=dict(colour=first)),
             dict(method='create_material_custom', args=['earlier', 3, 1, 0, None, 'Normal', None])]
    original = copy.deepcopy(calls)
    build.record['material_colors'] = {'earlier': '#336699'}
    build.job['params']['calls'] = calls
    build.app.create_material_custom = MaterialMixin.create_material_custom.__get__(build.app)
    blocks = []
    build.model.add_to_history = lambda name, code: blocks.append(code)
    def save(app, project_id, *, material_colors):
        assert material_colors == plan(calls, build.record['material_colors'])[1]
        return build.record
    build.runtime.save = save
    result = operations._execute_operation(build.runtime, build.job)
    assert calls == original
    colors = result['material_colors']
    assert colors['manual'] == first and colors['earlier'] == '#336699'
    assert len(set(colors.values())) == len(blocks) == 3
    assert all(b.index('.Colour') < b.index('.Create') for b in blocks)
    assert '.Colour "0.2", "0.4", "0.6"' in blocks[-1]
    assert plan(list(reversed(calls)), build.record['material_colors'])[1] == colors


def fail_stage(b, kind='history'):
    def fail(*args):
        if kind == 'timeout':
            raise TimeoutError('unknown return')
        if kind == 'dialog':
            b.runtime.dialog_monitor.failure = dict(state='blocked_by_dialog', target_pid=10,
                                                     dialogs=[dict(pid=10, title='History Error')])
            return
        raise RuntimeError('An error occurred while trying to execute add_to_history:\n'
                           '(&H80004005) Invalid command\n(Brick.Create)')
    if kind in ('validation', 'unknown'):
        b.validation.update(rebuild_ok=False, rebuild_returned=kind == 'validation', message_summary={'error': 1})
    else:
        b.app.create_brick = fail
        b.job['params']['calls'] *= 2
    with pytest.raises((RuntimeError, TimeoutError)) as caught:
        operations._execute_operation(b.runtime, b.job)
    error = worker._error_for_exception(caught.value, b.runtime, b.job)
    worker._finish_failed_job(b.job, error, b.state, monitor_failure=b.runtime.dialog_monitor.failure)
    store.write(b.tmp_path / 'jobs/failed.json', b.job)
    assert b.state['status'] == 'needs_reconcile'
    assert b.events[-1] == 'restore' and 'save' not in b.events and 'view' not in b.events
    if kind == 'history':
        assert error['details']['diagnostics']['stage'] == 'model_api.calls[0].create_brick'
    if kind == 'dialog':
        assert 'validate' not in b.events
        b.runtime.dialog_monitor.failure = None


@pytest.mark.parametrize('kind', ['history', 'validation', 'dialog'])
def test_only_failed_tab_closed_without_save_then_fresh_build_allowed(build, kind):
    fail_stage(build, kind)
    validate(model_build.DISCARD, build.discard['params'])
    result = operations.execute(build.runtime, build.discard)
    assert result['tab_closed'] and not result['saved'] and not result['files_deleted']
    assert not result['environment_closed'] and build.opened == [str(build.tmp_path / 'other.cst')]
    assert build.events[-1] == 'close' and 'save' not in build.events
    assert file_digest(build.path) == result['saved_digest']
    assert build.state['status'] == 'needs_reconcile'
    model_build.finish(build.state, build.discard)
    assert build.state['status'] == 'ready' and not build.state['projects']
    assert build.state['retired_projects']['draft']['tab_closed']
    assert store.read(build.tmp_path / 'jobs/failed.json')['status'] == 'failed'
    from tpc_service.sessions.project_lifecycle import check_project_intent
    check_project_intent(build.state, [], 'create_project', {'project_id': 'corrected'})
    with pytest.raises(ServiceError):
        operations._execute_operation(build.runtime, build.discard)
    assert build.events.count('close') == 1


@pytest.mark.parametrize('change', ['timeout', 'unknown', 'foreign', 'changed', 'adopted', 'imported',
                                    'workflow', 'busy', 'solver', 'wrong_job', 'other_error', 'pending'])
def test_discard_refuses_unrelated_or_uncertain_state(build, change):
    fail_stage(build, change)
    if change == 'foreign':
        build.environment.pid = 30
    elif change == 'changed':
        build.path.write_bytes(b'external edit')
    elif change == 'adopted':
        build.record['adoption_review'] = {'reason': 'original'}
    elif change == 'imported':
        build.record['source_path'] = 'original.cst'
    elif change == 'workflow':
        build.record['workflow'] = {'revision': 1}
    elif change == 'busy':
        store.write(build.tmp_path / 'jobs/other.json', dict(job_id='other', status='queued'))
    elif change == 'solver':
        build.model.is_solver_running = lambda timeout: True
    elif change == 'wrong_job':
        build.discard['params']['failed_job_id'] = 'other'
    elif change == 'other_error':
        build.state['last_error'] = {'code': 'different'}
    elif change == 'pending':
        build.state['uncertain_jobs'] = ['pending']
    with pytest.raises(ServiceError):
        model_build.discard(build.runtime, build.discard)
    assert 'close' not in build.events and build.state['status'] == 'needs_reconcile'


@pytest.mark.parametrize('field', ['confirm_idle', 'confirm_discard', 'expected_digest', 'review_note'])
def test_explicit_discard_fields_required(build, field):
    params = build.discard['params']
    params.pop(field)
    with pytest.raises(ServiceError):
        validate(model_build.DISCARD, params)


def test_admission_requires_original_capability_and_excludes_competing_work(build, monkeypatch):
    m = manager.SessionManager(build.tmp_path / 'sessions', backend='cst')
    ref = m.ensure('build', 'ensure')
    sid, key = ref['session_id'], ref['credential']
    path = m.root / sid / 'session.json'
    state = store.read(path)
    state.update(status='needs_reconcile', worker={'pid': 9}, worker_capabilities=[])
    store.write(path, state)
    monkeypatch.setattr(manager, 'alive', lambda identity: True)
    monkeypatch.setattr(m, '_launch', lambda *_: pytest.fail('unexpected worker launch'))
    def submit():
        return m.submit(sid, key, 'discard', model_build.DISCARD, build.discard['params'])
    with pytest.raises(ServiceError):
        submit()
    state['worker_capabilities'] = [model_build.CAPABILITY]
    store.write(path, state)
    accepted = submit()
    assert submit()['job_id'] == accepted['job_id']
    with pytest.raises(ServiceError):
        m.submit(sid, key, 'other', 'close')
