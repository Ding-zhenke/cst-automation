"""Follow one owned job and optionally retire its failed, disposable MWS draft."""
import json
import math
import time
from types import SimpleNamespace

from . import model_build
from .diagnostics import exception_repr
from .store import alive, assert_environment_unclaimed, identifier, lock


def _draft_dialog(manager, state, job):
    """Match a live monitor event. The worker persists build_attempt only on return."""
    from cst_solver.qt_history_error import TITLES

    event = state.get('runtime_diagnostics') or {}
    owner = state.get('environment') or {}
    pid = owner.get('pid')
    project = job['params'].get('project_id')
    record = state['projects'].get(project) or {}
    if not (state.get('status') == 'ready' and job['status'] == 'running'
            and job['session_id'] == state['session_id']
            and model_build.CAPABILITY in state.get('worker_capabilities', ())
            and model_build.is_build(manager, job) and model_build.is_draft(record)
            and record.get('project_id') == project and not record.get('tab_closed')
            and record.get('saved') is True and record.get('saved_digest')
            and not any(state.get(k) for k in ('launch_intent', 'uncertain_jobs', 'worker_upgrade', 'close_requested'))
            and event.get('label') == job['job_id'] and event.get('state') == 'blocked_by_dialog'
            and event.get('scope_confirmed') is True and event.get('target_pid') == pid
            and len(event.get('dialogs') or []) == 1
            and pid and owner.get('started') and alive(owner) and alive(state.get('worker'))):
        return None
    dialog = event['dialogs'][0]
    if (dialog.get('pid') == pid and dialog.get('title') in TITLES
            and type(dialog.get('hwnd')) is int and dialog['hwnd'] > 0
            and dialog.get('owner_pid') == pid
            and dialog.get('process_creation_time') == str(owner['started'])
            and dialog.get('owner_creation_time') == str(owner['started'])):
        return dialog
    return None


def _acknowledge(manager, folder, credential, job, state, dialog, deadline):
    from cst_solver import qt_history_error

    owner = state['environment']
    pid, started = owner['pid'], str(owner['started'])
    snapshot = qt_history_error.inspect(pid=pid, hwnd=dialog['hwnd'], expected_creation_time=started)
    if (snapshot.get('title') != dialog['title'] or snapshot.get('hwnd') != dialog['hwnd']
            or snapshot.get('pid') != pid or snapshot.get('creation_time') != started):
        raise ValueError('History Error identity changed')
    # Reserve a single attempt across restarts and simultaneous waiters. Never
    # hold the worker state lock during the potentially blocking UIA invocation.
    attempt = folder / 'build_recovery' / (identifier(job['job_id']) + '.json')
    current = manager.job(job['session_id'], credential, job['job_id'])
    fresh = manager._state(folder, credential)
    if (fresh.get('environment') != owner or fresh.get('worker') != state['worker']
            or fresh['projects'].get(job['params']['project_id']) != state['projects'][job['params']['project_id']]
            or _draft_dialog(manager, fresh, current) != dialog):
        raise ValueError('Draft, dialog or running job changed during inspection')
    with lock(folder.parent / 'registry.lock'):
        assert_environment_unclaimed(folder.parent, job['session_id'], owner)
    if time.monotonic() >= deadline:
        raise TimeoutError('Build wait budget expired before dialog action')
    attempt.parent.mkdir(exist_ok=True)
    with attempt.open('x', encoding='utf-8') as stream:
        json.dump(dict(job_id=job['job_id'], before=snapshot), stream, ensure_ascii=False)
    return qt_history_error.acknowledge(snapshot, authorization_note=(
        'Authorized disposable draft: allow original failed build ' + job['job_id'] + ' to return'))


def _discard(manager, folder, credential, failed, deadline, recovery):
    sid, jid = failed['session_id'], failed['job_id']
    project = failed['params']['project_id']
    request = 'discard-' + jid
    recovery['discard_request_id'] = request
    prior = manager.request_status(sid, credential, request)['job']
    attempt = failed['build_attempt']
    params = dict(project_id=project, failed_job_id=jid, expected_digest=attempt['saved_digest'],
                  confirm_discard=True,
                  review_note='Authorized disposable MWS draft after returned build failure ' + jid)
    if prior is not None and prior.get('params', {}).get('confirm_idle') is True:
        # Preserve the exact pre-upgrade request when following an old journal.
        params['confirm_idle'] = True
    if prior is None:
        # Reuse the worker's exact journal, identity, disk digest and returned
        # error checks. Worker rechecks them and native idleness before close.
        runtime = SimpleNamespace(backend=manager.backend, folder=folder,
                                  state=lambda: manager._state(folder, credential))
        model_build._preflight(runtime, dict(params=params, job_id=None))
        if time.monotonic() >= deadline:
            return 'timeout'
        prior = manager.submit(sid, credential, request, model_build.DISCARD, params)
    if (prior['operation'] != model_build.DISCARD or prior['params'] != params
            or prior['session_id'] != sid or prior['request_id'] != request):
        return 'review_required'
    recovery['discard_job_id'] = prior['job_id']
    while prior['status'] in ('queued', 'running'):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return 'discard_pending'
        time.sleep(min(.25, remaining))
        prior = manager.job(sid, credential, prior['job_id'])
    result = prior.get('result') or {}
    recovery['discard_result'] = result
    state = manager._state(folder, credential)
    retired = state.get('retired_projects', {}).get(project, {})
    if (prior['status'] == 'succeeded' and result.get('project_id') == project
            and result.get('failed_job_id') == jid and result.get('tab_closed') is True
            and result.get('retired') is True and result.get('environment_closed') is False
            and result.get('saved') is False and result.get('files_deleted') is False
            and result.get('saved_digest') == attempt['saved_digest']
            and retired.get('discarded_by') == prior['job_id'] and retired.get('tab_closed') is True
            and state['status'] == 'ready' and state.get('environment') == attempt['environment']
            and alive(attempt['environment'])):
        recovery['discarded'] = True
        return 'discarded'
    recovery['discard_error'] = prior.get('error')
    return 'review_required'


def wait_build_job(manager, session_id, credential, job_id, *, timeout=600, recover_draft=False):
    """Poll the original job. Opt in only for an authorized disposable new draft.

    Return its unmodified status plus recovery evidence. The timeout is a
    polling budget, never cancellation. Only recovery.discarded permits a
    corrected fresh draft. No build or solve is submitted by this helper.
    """
    if (type(recover_draft) is not bool or type(timeout) not in (int, float)
            or not math.isfinite(timeout) or timeout < 0):
        raise ValueError('Boolean recover_draft and finite nonnegative timeout required')
    deadline = time.monotonic() + timeout
    folder = manager._folder(session_id)
    recovery = dict(discarded=False)

    def finish(action):
        return dict(job, recovery=dict(recovery, action=action))

    while True:
        job = manager.job(session_id, credential, job_id)
        if job.get('session_id') != session_id or job.get('job_id') != job_id:
            return finish('review_required')
        if job['status'] not in ('queued', 'running'):
            if not (recover_draft and job['status'] == 'failed' and job.get('build_attempt')
                    and job.get('error') and model_build.is_build(manager, job)):
                return finish(job['status'])
            try:
                return finish(_discard(manager, folder, credential, job, deadline, recovery))
            except Exception as exc:
                recovery['error'] = exception_repr(exc)
                return finish('review_required')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return finish('timeout')
        state = manager._state(folder, credential)
        event = state.get('runtime_diagnostics') or {}
        # Failure state may be published just before the terminal job receipt.
        # Wait for that receipt rather than handling a stale dialog again.
        if (state.get('status') != 'needs_reconcile' and event.get('label') == job_id
                and event.get('attention_required')):
            if not recover_draft:
                return finish('review_dialog')
            try:
                dialog = _draft_dialog(manager, state, job)
                if not dialog:
                    return finish('review_dialog')
                if 'acknowledgement' not in recovery:
                    recovery['acknowledgement'] = _acknowledge(
                        manager, folder, credential, job, state, dialog, deadline)
                elif recovery['acknowledgement']['before']['hwnd'] != dialog['hwnd']:
                    return finish('review_dialog')
            except Exception as exc:
                recovery['error'] = exception_repr(exc)
                return finish('review_dialog')
        time.sleep(min(.25, remaining))
