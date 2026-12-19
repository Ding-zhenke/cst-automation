"""No desktop, CST, subprocess or existing project access."""
import copy
import time
from types import SimpleNamespace

import pytest

from cst_solver import qt_history_error as qt
from tpc_service.sessions import SessionManager, build_recovery as recovery, model_build, store
from tpc_service.sessions.native import file_digest


@pytest.fixture
def build(tmp_path, monkeypatch):
    manager = SessionManager(tmp_path)
    ref = manager.ensure('owned', 'start')
    sid, key = ref['session_id'], ref['credential']
    folder = manager._folder(sid)
    target = folder / 'model.cst'
    target.write_bytes(b'fixture')
    env = dict(pid=10, started=12345)
    worker = dict(pid=20, started=12346)
    project = dict(project_id='p', build_origin_job_id='created', path=str(target),
                   saved=True, saved_digest=file_digest(target))
    job = dict(job_id='original', session_id=sid, status='running', request_id='req',
               operation='model_api', params=dict(project_id='p', calls=[dict(method='create_brick')]))
    dialog = dict(title='History Error', pid=10, hwnd=42, owner_pid=10,
                  process_creation_time='12345', owner_creation_time='12345')
    event = dict(state='blocked_by_dialog', label='original', target_pid=10,
                 scope_confirmed=True, attention_required=True, dialogs=[dialog])
    state = manager._state(folder, key)
    state.update(worker=worker, environment=env, projects={'p': project}, status='ready',
                 runtime_diagnostics=event, worker_capabilities=[model_build.CAPABILITY])
    def publish():
        store.write(folder / 'session.json', state)
        store.write(folder / 'jobs/original.json', job)
    def fail():
        error = dict(code='cst_dialog_blocked', details=dict(saved=False, diagnostics=event,
                     session_monitor=dict(first_failure=event)))
        state.update(status='needs_reconcile', last_error=error)
        job.update(status='failed', error=error, finished_at=1, build_attempt=dict(
            worker=worker, environment=env, saved_digest=project['saved_digest'], path=str(target), origin='created'))
        publish()
    actions = []
    def submit(s, k, request, op, params):
        assert (s, k, op) == (sid, key, model_build.DISCARD)
        actions.append('discard')
        model_build.validate(params)
        reply = dict(session_id=sid, request_id=request, job_id='retired', operation=op, params=params,
                     status='succeeded', result=dict(project_id='p', failed_job_id='original',
                     saved_digest=project['saved_digest'], saved=False, retired=True, tab_closed=True,
                     environment_closed=False, files_deleted=False))
        model_build.finish(state, reply)
        store.write(folder / 'jobs/retired.json', reply)
        publish()
        return reply
    def snapshot(**kwargs):
        assert kwargs == dict(pid=10, hwnd=42, expected_creation_time='12345')
        return dict(pid=10, hwnd=42, creation_time='12345', title='History Error', root_id='a',
                    complete=True, body='Failed command (Brick.Create)', observed_at=time.time(),
                    controls=[dict(name='OK', enabled=True, kind='ControlType.Button')])
    monkeypatch.setattr(manager, 'submit', submit)
    monkeypatch.setattr(qt, 'inspect', snapshot)
    monkeypatch.setattr(qt, '_bridge', lambda req: actions.append(req['action']) or dict(action_requested=True))
    for module in (recovery, model_build):
        monkeypatch.setattr(module, 'alive', lambda identity: identity in (env, worker))
    def wait(recover=True, timeout=1):
        return recovery.wait_build_job(manager, sid, key, 'original', recover_draft=recover, timeout=timeout)
    publish()
    return SimpleNamespace(**locals())


def test_acknowledge_then_retire_once_and_reuse_receipt(build, monkeypatch):
    monkeypatch.setattr(recovery, 'time', SimpleNamespace(monotonic=time.monotonic, sleep=lambda _: build.fail()))
    result = build.wait()
    assert build.actions == ['acknowledge_history_error', 'discard']
    assert result['recovery']['discarded'] and result['status'] == 'failed'
    assert build.wait()['recovery']['discarded']
    assert build.actions == ['acknowledge_history_error', 'discard']
    assert 'recovery' not in store.read(build.folder / 'jobs/original.json')
    assert store.read(build.folder / 'build_recovery/original.json')['before']['hwnd'] == 42


@pytest.mark.parametrize('change', ['opt_out', 'different_job', 'other_de', 'dialog_pid', 'title',
                                    'more_dialogs', 'adopted', 'imported', 'settings', 'solver',
                                    'uncertain', 'worker', 'owner', 'timeout', 'old_worker', 'owner_time'])
def test_scope_limits(build, change):
    if change == 'different_job': build.event['label'] = 'unrelated'
    if change == 'other_de': build.state['environment'] = dict(pid=10, started=9)
    if change == 'dialog_pid': build.dialog['pid'] = 2
    if change == 'title': build.dialog['title'] = 'Save'
    if change == 'more_dialogs': build.event['dialogs'].append(copy.copy(build.dialog))
    if change == 'adopted': build.project['adoption_review'] = {'authorized': True}
    if change == 'imported': build.project['source_path'] = 'source.cst'
    if change == 'settings': build.job['params']['calls'][0]['method'] = 'set_frequency_range'
    if change == 'solver': build.job['operation'] = 'solve'
    if change == 'uncertain': build.state['uncertain_jobs'] = ['other']
    if change == 'worker': build.state['worker'] = dict(pid=20, started=8)
    if change == 'owner': build.dialog['owner_pid'] = 2
    if change == 'owner_time': build.dialog['owner_creation_time'] = '1'
    if change == 'old_worker': build.state['worker_capabilities'] = []
    build.publish()
    result = build.wait(change != 'opt_out', timeout=0 if change == 'timeout' else .01)
    assert result['recovery']['action'] in ('timeout', 'review_dialog')
    assert not build.actions


def test_pending_call_never_replays_ok(build):
    assert build.wait(timeout=.15)['recovery']['action'] == 'timeout'
    assert build.wait()['recovery']['action'] == 'review_dialog'
    assert build.actions == ['acknowledge_history_error']


@pytest.mark.parametrize('issue', ['status', 'unknown', 'changed_digest', 'opt_out', 'other_job', 'worker'])
def test_refuse_unconfirmed_discard(build, issue):
    build.fail()
    if issue == 'status': build.state['status'] = 'ready'
    if issue == 'unknown': build.job['error']['code'] = 'execution_receipt_missing'
    if issue == 'changed_digest': build.target.write_bytes(b'drift')
    if issue == 'worker': build.state['worker'] = dict(pid=20, started=8)
    if issue == 'other_job': store.write(build.folder / 'jobs/busy.json', dict(job_id='busy', status='queued'))
    build.publish()
    assert not build.wait(issue != 'opt_out')['recovery']['discarded']
    assert not build.actions


def test_success_has_no_side_effects(build):
    build.job.update(status='succeeded', result={'saved': True})
    build.publish()
    assert build.wait()['recovery'] == {'action': 'succeeded', 'discarded': False}
    assert not build.actions


def test_reconnect_to_pending_discard_without_submitting(build):
    build.fail()
    request = 'discard-original'
    params = dict(project_id='p', failed_job_id='original', expected_digest=build.project['saved_digest'],
                  confirm_idle=True, confirm_discard=True,
                  review_note='Authorized disposable MWS draft after returned build failure original')
    store.write(build.folder / 'jobs/recovering.json', dict(
        job_id='recovering', session_id=build.sid, operation=model_build.DISCARD, params=params,
        status='running', request_id=request))
    result = build.wait(timeout=0)
    assert result['recovery']['action'] == 'discard_pending'
    assert result['recovery']['discard_job_id'] == 'recovering'
    assert not build.actions


def test_fresh_window_changed_across_inspection(build, monkeypatch):
    monkeypatch.setattr(qt, 'inspect', lambda **kw: dict(build.snapshot(**kw), hwnd=9))
    assert build.wait()['recovery']['action'] == 'review_dialog'
    assert not build.actions
