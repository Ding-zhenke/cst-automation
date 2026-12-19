"""Close only an existing, owned DE. Never start CST to perform cleanup."""
import time

from tpc_service.errors import ServiceError
from .diagnostics import mark_stage
from .job_index import JobIndex
from .project_lifecycle import path_key
from .store import alive, assert_environment_unclaimed, lock

CAPABILITY = 'empty-de-release-v1'
EXIT_TIMEOUT = 15.0


def _assert_owner(runtime, identity):
    with lock(runtime.folder.parent / 'registry.lock'):
        state = runtime.state()
        if (state.get('environment') != identity or not alive(identity)
                or state.get('uncertain_jobs') or state.get('launch_intent')):
            raise ServiceError('session_environment_mismatch', 'Original DE ownership is uncertain')
        assert_environment_unclaimed(runtime.folder.parent, state['session_id'], identity)
    if getattr(getattr(runtime, 'dialog_monitor', None), 'failure', None):
        raise ServiceError('cst_dialog_blocked', 'Review the original diagnostic before closing')


def _borrow(runtime, identity):
    from cst_solver.environment import environment_pid
    _assert_owner(runtime, identity)
    app = runtime.app
    if app is None:
        from cst_solver import setup
        app = setup.attach(pid=identity['pid'])
    if environment_pid(app.project) != identity['pid'] or not alive(identity):
        raise ServiceError('session_environment_mismatch', 'Exact live DE required')
    return app


def _tab(runtime, app, record, opened):
    runtime.check_saved(record)
    key = path_key(record['path'])
    if key not in opened:
        raise ServiceError('session_project_mismatch', 'Expected project is not open in the owning DE')
    handle = app.project.get_open_project(opened[key])
    if path_key(handle.filename()) != key:
        raise ServiceError('session_project_mismatch', 'Native tab differs from registered project')
    model = getattr(handle, 'model3d', None)
    if model is not None and model.is_solver_running(timeout=5) is not False:
        raise ServiceError('session_busy', 'Model3D must be idle before closing')
    return handle


def open_tab_for_close(runtime, record):
    """Borrow the target tab, bypassing Runtime.project's reopen-on-demand path."""
    identity = runtime.state()['environment']
    app = _borrow(runtime, identity)
    opened = {path_key(p): p for p in app.project.list_open_projects()}
    handle = _tab(runtime, app, record, opened)
    handle.activate()
    _assert_owner(runtime, identity)
    app.cst_file = handle
    return app


def _forget(runtime):
    runtime.handles.clear()
    runtime.app = runtime._checked_view_tab = None
    runtime.update(environment=None)


def _shutdown(runtime, app, identity, expected):
    mark_stage(runtime, 'environment.close_owned')
    if {path_key(p) for p in app.project.list_open_projects()} != expected:
        raise ServiceError('session_project_mismatch', 'Open tabs changed before DE close')
    _assert_owner(runtime, identity)
    app.project.close()
    mark_stage(runtime, 'environment.verify_exit')
    deadline = time.monotonic() + EXIT_TIMEOUT
    while alive(identity):
        if time.monotonic() >= deadline:
            raise ServiceError('session_environment_close_unverified',
                               'Original DE is still running after close', environment=identity,
                               environment_closed=False)
        time.sleep(.1)
    _forget(runtime)
    return dict(environment_closed=True, released_environment=identity, release_reason='exit_verified')


def release_if_empty(runtime, job, receipt):
    """Release an unused DE while leaving its session and worker reusable."""
    if not job['params'].get('release_if_empty'):
        return receipt
    state = runtime.state()
    identity = state.get('environment')
    if any(not p.get('tab_closed') for p in state['projects'].values()):
        return dict(receipt, release_reason='registered_tabs_remain')
    with lock(runtime.folder / 'state.lock'):
        if any(j['job_id'] != job['job_id'] for j in JobIndex.load(runtime.folder).active_jobs()):
            return dict(receipt, release_reason='other_work_pending')
    if not identity:
        return dict(receipt, release_reason='no_registered_environment')
    if runtime.backend == 'fake':
        _forget(runtime)
        return dict(receipt, environment_closed=True, release_reason='fake_release')
    if not alive(identity):
        _forget(runtime)
        return dict(receipt, environment_closed=True, released_environment=identity, release_reason='already_exited')
    app = _borrow(runtime, identity)
    if list(app.project.list_open_projects()):
        return dict(receipt, release_reason='native_tabs_remain')
    return {**receipt, **_shutdown(runtime, app, identity, set())}


def close_owned_environment(runtime, state):
    """Explicit whole-session close. Only save already open registered tabs."""
    identity = state.get('environment')
    if not identity:
        return dict(closed=True, saved=False, backend='cst', environment_closed=False,
                    release_reason='no_registered_environment')
    if not alive(identity):
        _forget(runtime)
        return dict(closed=True, saved=False, already_exited=True, backend='cst',
                    environment_closed=True, released_environment=identity, release_reason='already_exited')
    app = _borrow(runtime, identity)
    records = {key: p for key, p in state['projects'].items() if not p.get('tab_closed')}
    expected = {path_key(p['path']) for p in records.values()}
    opened = {path_key(p): p for p in app.project.list_open_projects()}
    if len(expected) != len(records) or expected != opened.keys():
        raise ServiceError('session_project_mismatch', 'Open tabs differ from registered active projects')
    handles = {key: _tab(runtime, app, p, opened) for key, p in records.items()}
    for key, handle in handles.items():
        handle.activate()
        _assert_owner(runtime, identity)
        app.cst_file = handle
        runtime.save(app, key)
    return dict(closed=True, saved=True, saved_projects=list(handles), backend='cst',
                **_shutdown(runtime, app, identity, expected))
