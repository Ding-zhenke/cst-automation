"""Reconciliation uses a fresh observation from the original worker."""
from types import SimpleNamespace
import threading

import pytest

from tpc_service.errors import ServiceError
from tpc_service.sessions import SessionManager, idle
from tpc_service.sessions.native import Runtime, file_digest
from tpc_service.sessions.store import read, write


@pytest.mark.parametrize('running,code', [(True, 'session_busy'), (None, 'session_idle_unknown'),
                                         (False, None)])
def test_reconcile_observes_owned_de_and_never_trusts_flag(tmp_path, monkeypatch, running, code):
    manager = SessionManager(tmp_path)
    ref = manager.ensure('test', 'new')
    sid = ref['session_id']
    folder = tmp_path / sid
    runtime = Runtime(folder, 'cst')
    path = tmp_path / 'owned.cst'
    path.write_bytes(b'baseline')
    identity = {'pid': 123, 'started': 7, 'image': 'cst'}
    worker = dict(identity, pid=456)
    runtime.update(status='needs_reconcile', worker=worker, environment=identity,
                   worker_capabilities=['session-idle-v1'],
                   projects={'p': {'path': str(path), 'saved': True}})
    model = SimpleNamespace(is_solver_running=lambda timeout: running)
    handle = SimpleNamespace(model3d=model, filename=lambda: str(path))
    runtime.handles['p'] = handle
    runtime.app = SimpleNamespace(project=SimpleNamespace(pid=123, list_open_projects=lambda: [str(path)],
                                  get_open_project=lambda name: handle))
    monkeypatch.setattr('tpc_service.sessions.store.alive', lambda item: item in (identity, worker))
    monkeypatch.setattr('cst_solver.dialogs.check_dialogs', lambda **kw: None)
    monkeypatch.setattr(manager, '_launch', lambda *args, **kwargs: None)
    write(folder/'idle-observation.json', {'token':'stale', 'em_idle':True})
    stop = threading.Event()
    def poll():
        while not stop.wait(.01):
            if (folder/'idle-request.json').exists():
                idle.respond(runtime, runtime.state())
                break
    thread = threading.Thread(target=poll)
    thread.start()
    try:
        def resolve():
            return manager.reconcile(sid, ref['credential'], 'Reviewed original error',
                                     {'p': file_digest(path)}, **({'confirm_idle': True} if code else {}))
        if code:
            with pytest.raises(ServiceError) as exc:
                resolve()
            assert exc.value.code == code
            assert runtime.state()['status'] == 'needs_reconcile'
        else:
            result = resolve()
            assert result['status'] == 'ready'
            review = result['last_resolution']
            assert review['idle_asserted_by_caller'] is False
            assert review['idle_check']['projects'] == {'p': 'em_idle'}
            assert review['idle_verified'] is False
    finally:
        stop.set()
        thread.join(2)


def test_pending_queue_cannot_be_released_by_reconcile(tmp_path):
    manager = SessionManager(tmp_path, backend='fake')
    ref = manager.ensure('queue', 'new')
    folder = tmp_path / ref['session_id']
    runtime = Runtime(folder, 'fake')
    runtime.update(status='needs_reconcile')
    write(folder/'jobs'/'wait.json', {'job_id':'wait', 'status':'queued'})
    with pytest.raises(ServiceError) as error:
        manager.reconcile(ref['session_id'], ref['credential'], 'Review', {}, confirm_idle=True)
    assert error.value.code == 'session_busy'
    assert read(folder/'jobs'/'wait.json')['status'] == 'queued'


@pytest.mark.parametrize('running,code', [(True, 'session_busy'), (None, 'session_idle_unknown')])
def test_idle_preflight_does_not_create_uncertain_write(tmp_path, monkeypatch, running, code):
    from unittest.mock import Mock
    from tpc_service.sessions import operations, worker, workflow
    state = {'status': 'ready', 'projects': {}, 'launch_intent': False}
    record = {'project_id': 'p', 'path': str(tmp_path/'p.cst'), 'workflow': {'version': 1}}
    state['projects']['p'] = record
    model = SimpleNamespace(is_solver_running=lambda timeout: running)
    app = SimpleNamespace(cst_file=SimpleNamespace(model3d=model))
    runtime = SimpleNamespace(backend='cst', folder=tmp_path, state=lambda: state,
                              project=lambda key: (app, record))
    job = dict(job_id='job', operation='circuit', params={
        'project_id': 'p', 'kind': 'build', 'settings': {'operation': 'disable_tasks'}})
    invalidate = Mock()
    monkeypatch.setattr(workflow, 'invalidate', invalidate)
    with pytest.raises(ServiceError) as error:
        operations._execute_operation(runtime, job)
    assert error.value.code == code
    worker._finish_failed_job(job, {'code': code, 'message': str(error.value)}, state)
    invalidate.assert_not_called()
    assert state['status'] == 'ready' and job['status'] == 'failed'
    assert job['completion_evidence']['reason'] == 'idle_check_rejected_before_write'
