"""Scoped 3D building and explicit discard of one returned, failed draft."""
from contextlib import contextmanager, nullcontext
import re

from tpc_service.errors import ServiceError
from .diagnostics import exception_repr, mark_stage
from .native import file_digest
from .project_lifecycle import path_key
from .store import alive, assert_environment_unclaimed, identifier, lock, read

CAPABILITY = 'model-build-v1'
DISCARD = 'discard_failed_build'
REFUSED = 'session_build_discard_refused'


def is_build(runtime, job):
    from .model_api import settings_only
    params = job['params']
    return runtime.backend == 'cst' and (
        (job['operation'] == 'history' and params.get('domain', 'model3d') == 'model3d')
        or (job['operation'] == 'model_api' and not settings_only(params['calls'])))


def is_draft(record):
    return bool(record.get('build_origin_job_id') and not record.get('workflow')
                and not record.get('source_path') and not record.get('adoption_review'))


def check_monitor(runtime):
    failure = getattr(getattr(runtime, 'dialog_monitor', None), 'failure', None)
    if failure:
        raise ServiceError('cst_dialog_blocked', 'Build stopped before save after monitor failure',
                           diagnostics=failure, saved=False)


def before_call(runtime, index, method):
    check_monitor(runtime)
    mark_stage(runtime, f'model_api.calls[{index}].{method}')


@contextmanager
def scope(runtime, app, job, record):
    check_monitor(runtime)
    if is_draft(record):
        state = runtime.state()
        job['build_attempt'] = dict(worker=state['worker'], environment=state['environment'],
                                    saved_digest=record['saved_digest'], path=record['path'],
                                    origin=record['build_origin_job_id'])
    quiet = getattr(getattr(app, 'project', None), 'quiet_mode_enabled', None)
    with quiet() if callable(quiet) else nullcontext():
        yield callable(quiet)


def reset_view(runtime, app, *, final=False):
    mark_stage(runtime, 'model.reset_view')
    visibility = {}
    try:
        app.cst_file.model3d.Plot.DrawBox(True)
        visibility['box_requested'] = True
    except Exception as exc:
        visibility.update(box_requested=False, box_error=exception_repr(exc))
    # Check once on the first build in this tab, then again at explicit handoff.
    # Keep the expensive UIA call out of intermediate batches.
    if final or getattr(runtime, '_checked_view_tab', None) is not getattr(app, 'cst_file', None):
        from cst_solver.view_visibility import ensure_axes
        try:
            identity = runtime.state()['environment']
            target = path_key(app.cst_file.filename())
            if not alive(identity) or path_key(app.project.active_project().filename()) != target:
                raise RuntimeError('Target is no longer active')
            runtime._checked_view_tab = app.cst_file
            visibility.update(ensure_axes(identity))
            if not alive(identity) or path_key(app.project.active_project().filename()) != target:
                raise RuntimeError('Active project changed during visibility check')
            visibility['verified'] = visibility.get('axes') == visibility.get('box') == 'On'
        except Exception as exc:
            visibility.update(verified=False, axes_error=exception_repr(exc))
    try:
        app.reset_view()
    except Exception as exc:
        # Preserve the validated geometry even if the camera is unavailable.
        return dict(returned=False, error=exception_repr(exc), visibility=visibility)
    return dict(returned=True, visibility=visibility)


def fit_open_tab(runtime, project_id):
    from .read_review import borrow_open_project
    state = runtime.state()
    record = state['projects'].get(project_id)
    if (runtime.backend != 'cst' or state.get('status') != 'ready'
            or CAPABILITY not in state.get('worker_capabilities', ())
            or not record or record.get('tab_closed')):
        raise ServiceError('session_view_unavailable', 'Reset View requires an open owned project')
    app, handle, _ = borrow_open_project(runtime, state['environment'], record['path'])
    app.cst_file = handle
    handle.activate()
    result = reset_view(runtime, app, final=True)
    if not result['returned']:
        raise ServiceError('session_view_unavailable', 'Camera reset failed', view_reset=result)
    return dict(project_id=project_id, view_reset=result, saved=False, backend='cst')


def validate(params):
    fields = {'project_id', 'failed_job_id', 'expected_digest', 'confirm_idle',
              'confirm_discard', 'review_note'}
    if (set(params) != fields or params['confirm_idle'] is not True
            or params['confirm_discard'] is not True or not isinstance(params['review_note'], str)
            or not 0 < len(params['review_note'].strip()) <= 1000
            or not isinstance(params['expected_digest'], str)
            or not re.fullmatch('[0-9a-f]{64}', params['expected_digest'])):
        raise ServiceError('invalid_session_argument', 'Exact draft, digest, idle and discard review required')
    identifier(params['project_id'])
    identifier(params['failed_job_id'])


def require(ok, message):
    if not ok:
        raise ServiceError(REFUSED, message)


def _returned_error(failed, pid):
    from cst_solver.qt_history_error import TITLES
    error = failed['error']
    details = error.get('details', {})
    diagnostic = details.get('diagnostics') or {}
    first = (details.get('session_monitor') or {}).get('first_failure')
    if first:
        dialogs = first.get('dialogs') or []
        if not (first.get('state') == 'blocked_by_dialog' and first.get('target_pid') == pid
                and len(dialogs) == 1 and dialogs[0].get('pid') == pid
                and dialogs[0].get('title') in TITLES):
            return False
        if error['code'] == 'cst_dialog_blocked':
            return details.get('saved') is False and diagnostic == first
    if error['code'] == 'session_geometry_unverified':
        validation = details.get('validation') or {}
        return (details.get('saved') is False and details.get('execution_returned') is True
                and validation.get('rebuild_performed') is True and validation.get('rebuild_returned') is True)
    return (error['code'] == 'session_operation_failed'
            and diagnostic.get('job_id') == failed['job_id']
            and diagnostic.get('operation') == failed['operation']
            and diagnostic.get('exception_type') == 'RuntimeError'
            and diagnostic.get('message_truncated') is False
            and re.fullmatch(r'An error occurred while trying to execute add_to_history:\r?\n'
                             r'\(&H[0-9a-fA-F]{8}\) [\s\S]+\r?\n\([^\r\n]+\)\s*',
                             diagnostic.get('message', '')) is not None)


def _preflight(runtime, job):
    params = job['params']
    validate(params)
    state = runtime.state()
    require(runtime.backend == 'cst' and state['status'] == 'needs_reconcile'
            and CAPABILITY in state.get('worker_capabilities', ())
            and not any(state.get(k) for k in ('launch_intent', 'uncertain_jobs', 'close_requested', 'worker_upgrade')),
            'Only the owning fenced worker may discard a failed build')
    project_id = params['project_id']
    record = state['projects'].get(project_id)
    expected = params['expected_digest']
    require(record and record.get('project_id') == project_id and is_draft(record)
            and not record.get('tab_closed') and record.get('saved') is True
            and record.get('saved_digest') == expected and file_digest(record['path']) == expected,
            'Original open MWS draft and unchanged baseline required')
    identity = state['environment']
    failed = read(runtime.folder / 'jobs' / (params['failed_job_id'] + '.json')) or {}
    require(failed.get('job_id') == params['failed_job_id'] and failed.get('session_id') == state['session_id']
            and failed.get('status') == 'failed' and failed.get('finished_at')
            and failed.get('params', {}).get('project_id') == project_id and is_build(runtime, failed)
            and failed.get('error') and failed['error'] == state.get('last_error')
            and failed.get('build_attempt') == dict(worker=state['worker'], environment=identity,
                saved_digest=expected, path=record['path'], origin=record['build_origin_job_id'])
            and alive(identity) and alive(state['worker']) and _returned_error(failed, identity['pid']),
            'Exact returned build failure, owner and draft required')
    with lock(runtime.folder.parent / 'registry.lock'):
        assert_environment_unclaimed(runtime.folder.parent, state['session_id'], identity)
        for path in (runtime.folder / 'jobs').glob('*.json'):
            other = read(path)
            if other['job_id'] != job['job_id']:
                require(other['status'] not in ('running', 'queued', 'needs_reconcile'),
                        'Other accepted or uncertain work prevents discard')
    return record, identity


def discard(runtime, job):
    from cst_solver.dialogs import check_dialogs
    from .read_review import borrow_open_project
    mark_stage(runtime, 'model.discard_preflight')
    record, identity = _preflight(runtime, job)
    path, pid = record['path'], identity['pid']
    target = path_key(path)
    check_dialogs('before draft review', pid=pid)
    app, handle, opened = borrow_open_project(runtime, identity, path)
    require(handle.model3d.is_solver_running(timeout=5) is False, 'Model3D must be idle')
    check_dialogs('before draft close', pid=pid)
    require(not getattr(getattr(runtime, 'dialog_monitor', None), 'failure', None),
            'Dialog diagnostics changed during discard')
    require(alive(identity) and path_key(handle.filename()) == target
            and file_digest(path) == record['saved_digest'], 'Draft identity or baseline changed')
    mark_stage(runtime, 'model.close_without_save')
    runtime.handles.pop(record['project_id'], None)
    runtime._checked_view_tab = None
    handle.close()
    check_dialogs('after draft close', pid=pid)
    if (not alive(identity) or file_digest(path) != record['saved_digest']
            or {path_key(p) for p in app.project.list_open_projects()} != opened.keys() - {target}):
        raise ServiceError('session_build_discard_unverified', 'Inspect original close, tabs and baseline')
    return dict(project_id=record['project_id'], failed_job_id=job['params']['failed_job_id'],
                saved_digest=record['saved_digest'], saved=False, tab_closed=True, retired=True,
                environment_closed=False, files_deleted=False, discarded_unsaved_changes=True)


def finish(state, job):
    """Publish retirement only after native close and the final dialog check."""
    project_id = job['params']['project_id']
    record = state['projects'].pop(project_id)
    record.update(tab_closed=True, discarded_by=job['job_id'])
    state.setdefault('retired_projects', {})[project_id] = record
    state['status'] = 'ready'
