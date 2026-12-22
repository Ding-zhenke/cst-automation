"""Automatic checks on the owning worker. No SDK import or implicit attach."""
import time
from uuid import uuid4

from . import store

from tpc_service.errors import ServiceError


def request_fields(params):
    """Accept the old affirmative flag without inferring any native state from it."""
    fields = set(params)
    if params.get('confirm_idle') is True:
        fields.remove('confirm_idle')
    return fields


def check_solver(handle):
    """Only a negative native getter is EM evidence. DS-only tabs have no Model3D."""
    model = getattr(handle, 'model3d', None)
    if model is None:
        return 'no_model3d'
    for attempt in range(2):
        try:
            running = model.is_solver_running(timeout=5)
        except Exception as exc:
            raise ServiceError('session_idle_unknown', 'Cannot read the owned Model3D solver state') from exc
        if running is False:
            return 'em_idle'
        if not attempt:
            time.sleep(.1)
    if running is True:
        raise ServiceError('session_busy', 'Owned Model3D solver is running')
    raise ServiceError('session_idle_unknown', 'Model3D did not return a boolean solver state')


CAPABILITY = 'session-idle-v1'


def observe(runtime, state):
    """Run only on the owning SDK thread. Never restore, activate or create a tab."""
    from cst_solver.dialogs import check_dialogs
    from cst_solver.environment import environment_pid
    from .project_lifecycle import path_key

    identity = state['environment']
    if not store.alive(identity):
        raise ServiceError('session_environment_mismatch', 'Original environment changed')
    check_dialogs(label='session_idle', pid=identity['pid'])
    app = runtime.app
    if app is None:
        from cst_solver import setup
        app = setup.attach(pid=identity['pid'])
    if environment_pid(app.project) != identity['pid'] or not store.alive(identity):
        raise ServiceError('session_environment_mismatch', 'Environment changed during idle check')
    expected = {path_key(p['path']): key for key, p in state['projects'].items()
                if not p.get('tab_closed')}
    opened = list(app.project.list_open_projects())
    projects = {}
    for path in opened:
        key = expected.get(path_key(path))
        if key is None:
            raise ServiceError('session_idle_unknown', 'Unregistered open tab during idle check')
        handle = app.project.get_open_project(path)
        if path_key(handle.filename()) != path_key(path):
            raise ServiceError('session_environment_mismatch', 'Project changed during idle check')
        projects[key] = check_solver(handle)
    check_dialogs(label='session_idle', pid=identity['pid'])
    if not store.alive(identity) or set(app.project.list_open_projects()) != set(opened):
        raise ServiceError('session_environment_mismatch', 'Environment or tabs changed during idle check')
    return projects


def respond(runtime, state):
    """Answer one short-lived read request between jobs, without changing the queue."""
    request = store.read(runtime.folder / 'idle-request.json')
    if (not request or request.get('expires', 0) <= time.time()
            or request.get('basis') != store.digest(state)
            or request['token'] == getattr(runtime, '_last_idle_token', None)):
        return
    runtime._last_idle_token = request['token']
    reply = dict(token=request['token'], basis=request['basis'])
    try:
        reply['projects'] = observe(runtime, state)
    except Exception as exc:
        reply.update(error=getattr(exc, 'code', 'session_idle_unknown'), message=str(exc))
    store.write(runtime.folder / 'idle-observation.json', reply)


def request_observation(manager, folder, credential):
    """Wait outside the registry and state locks so the worker can finish its job."""
    state = manager._state(folder, credential)
    if (manager.backend != 'cst' or state['status'] not in ('needs_reconcile', 'close_failed')
            or state.get('worker_upgrade') or not store.alive(state.get('environment'))):
        return None
    if not store.alive(state.get('worker')) or CAPABILITY not in state.get('worker_capabilities', ()):
        raise ServiceError('session_idle_unknown', 'Resume the original session with an idle-check capable worker')
    if any(store.read(path)['status'] in ('running', 'queued') for path in (folder/'jobs').glob('*.json')):
        raise ServiceError('session_busy', 'Original jobs are still pending')
    with store.lock(folder/'idle.lock', blocking=False):
        timeout = 15 + 5 * len(state['projects'])
        request = dict(token=uuid4().hex, basis=store.digest(state), expires=time.time() + timeout)
        deadline = time.monotonic() + timeout
        store.write(folder/'idle-request.json', request)
        try:
            while time.monotonic() < deadline:
                reply = store.read(folder/'idle-observation.json', {})
                if reply.get('token') == request['token'] and reply.get('basis') == request['basis']:
                    if 'error' in reply:
                        raise ServiceError(reply['error'], reply['message'])
                    return reply
                if store.digest(manager._state(folder, credential)) != request['basis']:
                    raise ServiceError('session_busy', 'Session changed during idle check')
                time.sleep(.05)
            raise ServiceError('session_idle_unknown', 'No fresh observation from the owning worker')
        finally:
            (folder/'idle-request.json').unlink(missing_ok=True)


def checked_observation(state, reply):
    if state['backend'] == 'cst' and store.alive(state.get('environment')):
        if (not reply or reply['basis'] != store.digest(state) or not store.alive(state.get('worker'))):
            raise ServiceError('session_idle_unknown', 'Missing or stale worker observation')
        return dict(scope='owned_open_tabs', projects=reply['projects'])
    if reply:
        raise ServiceError('session_environment_mismatch', 'Environment exited during idle check')
    return dict(scope='queue_only', projects={})
