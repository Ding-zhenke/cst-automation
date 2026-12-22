"""Clean one stopped build through its own session receipts, never via global CST state."""
from pathlib import Path
import shutil

from tpc_service.errors import ServiceError
from .build_recovery import wait_build_job
from .diagnostics import exception_repr
from .external_retirement import ACTIVE, _check_claims, _check_project_paths, _read_jobs
from .formal_paths import working_path
from .model_build import DISCARD
from .store import identifier, lock, read
from .task_progress import draft_id


def _require(ok, reason):
    if not ok:
        raise ServiceError('task_cleanup_refused', reason)


def _idle(manager, folder, credential):
    session = manager._state(folder, credential)
    event = session.get('runtime_diagnostics') or {}
    _require(session['status'] == 'ready' and not any(session.get(k) for k in
             ('uncertain_jobs', 'launch_intent', 'close_requested', 'worker_upgrade'))
             and event.get('state', 'clear') == 'clear' and not event.get('attention_required'),
             'Original session must be ready without unresolved work or dialogs')
    jobs = _read_jobs(folder, session['session_id'])
    _require(not any(job['status'] in ACTIVE for job in jobs.values()), 'Session has unfinished work')
    return session, jobs


def _claims(folder, session, jobs, project_id, path):
    # The external retirement helper skips the active registration only.
    retired = dict(session.get('retired_projects', {}))
    retired.pop(project_id, None)
    _check_claims(folder, dict(session, retired_projects=retired), jobs, project_id, path, own=True)
    for state_path in folder.parent.glob('ses-*/session.json'):
        other = state_path.parent
        if other != folder:
            with lock(other / 'state.lock'):
                _check_claims(other, read(state_path), _read_jobs(other, other.name),
                              project_id, path, own=False)


def _target(folder, session, jobs, state, index, attempt):
    task_id = identifier(state['task_id'])
    pid = identifier(attempt['project_id'])
    origin = jobs[attempt['jobs'][0]]
    params = origin['params']
    record = session['projects'].get(pid) or session.get('retired_projects', {}).get(pid)
    _require(pid == draft_id(task_id, index)
             and origin['request_id'] == f'build:{task_id}:{index}:0:create'
             and origin['operation'] == 'create_project' and origin['status'] == 'succeeded'
             and params['project_id'] == pid and params.get('project_type', 'MWS') == 'MWS'
             and record and record['project_id'] == pid and record['saved'] is True
             and not any(record.get(k) for k in ('adoption_review', 'source_path', 'workflow'))
             and (session['backend'] == 'fake' or record.get('build_origin_job_id') == origin['job_id']),
             'Expected task-owned draft created in this session')
    path = Path(record['path'])
    _require(path == working_path(folder, params) == Path(origin['result']['project']['path'])
             and path == Path(attempt['path']), 'Draft path changed since creation')
    explicit = 'working_path' in params
    if explicit:
        expected = Path(state['working_path'])
        if index:
            expected = expected.with_name(expected.stem + f'-retry{index}.cst')
        _require(path == expected.resolve() and record['path_authorization']['operation'] == 'create_project',
                 'Explicit working path differs from task')
    else:
        _require(not state.get('working_path') and not record.get('path_authorization')
                 and path == folder / 'projects' / pid / 'model.cst', 'Unexpected process path')
    if attempt.get('environment') and session.get('environment'):
        _require(attempt['environment'] == session['environment'], 'Original DE changed')
    discard = record.get('discarded_by')
    if discard:
        closed = jobs[discard]
        result = closed['result']
        failed = jobs[result['failed_job_id']]
        _require(discard == attempt.get('discard_job_id') and attempt.get('discarded') is True
                 and closed['operation'] == DISCARD and closed['status'] == 'succeeded'
                 and result['project_id'] == pid and result['tab_closed'] is True
                 and result['retired'] is True and result['saved'] is False
                 and result['failed_job_id'] in attempt['jobs']
                 and failed['status'] == 'failed' and failed['params']['project_id'] == pid
                 and result['saved_digest'] == record['saved_digest']
                 and record.get('tab_closed') is True and pid not in session['projects'],
                 'Missing original discard receipt')
    else:
        _require(index == len(state['attempts']) - 1 and not attempt.get('discarded')
                 and state['status'] != 'needs_repair', 'Missing discard of previous attempt')
    # Saving while closing may change the CST archive hash. Only our completed
    # close, identified by its stable request, can account for that transition.
    close_id = f'cleanup:{task_id}:{index}:close'
    previous = next((j for j in jobs.values() if j['request_id'] == close_id), None)
    if previous is None:
        _require(attempt['saved_digest'] == record['saved_digest'], 'Draft changed since task stopped')
    else:
        _require(previous['operation'] == 'close_project' and previous['status'] == 'succeeded'
                 and previous['params'] == dict(project_id=pid, release_if_empty=True)
                 and record.get('tab_closed') is True, 'Prior close not confirmed')
    _check_project_paths(path, record['saved_digest'])
    _claims(folder, session, jobs, pid, path)
    return dict(path=str(path), discard_job_id=discard, close_request=close_id,
                disposable=not explicit and state.get('recover_draft') is True)


def _close(manager, sid, key, request, project_id, evidence, save, **params):
    payload = dict(project_id=project_id, **params)
    if params.get('retire'):
        prior = manager.request_status(sid, key, request)['job']
        if prior and prior.get('params', {}).get('confirm_idle') is True:
            payload['confirm_idle'] = True  # Match pre-upgrade request fingerprints.
    job = manager.submit(sid, key, request, 'close_project', payload)
    tag = 'retire' if params.get('retire') else 'close'
    evidence[tag + '_job_id'] = job['job_id']
    save()
    done = wait_build_job(manager, sid, key, job['job_id'])
    result = done.get('result') or {}
    evidence[tag] = result
    _require(done['request_id'] == request and done['params'] == payload
             and done['operation'] == 'close_project' and done['status'] == 'succeeded'
             and result.get('project_id') == project_id and result.get('tab_closed') is True
             and result.get('saved') is True, f'Unverified {tag} receipt for {project_id}')
    if params.get('retire'):
        _require(result.get('retired') is True and result.get('already_closed') is True
                 and result.get('files_deleted') is False and result.get('saved_digest') == params['expected_digest'],
                 'Retirement evidence missing')
    else:
        _require(result.get('environment_closed') is True
                 or result.get('release_reason') in ('registered_tabs_remain', 'no_registered_environment'),
                 'DE exit or other registered tabs could not be confirmed')
    save()


def _remove(manager, folder, key, pid, evidence, save):
    # Exclude new registered claims between the final checks and the two
    # explicit removals. Keep all sibling files, plan inputs and journals.
    with lock(manager.root / 'registry.lock'), lock(folder / 'state.lock'):
        session, jobs = _idle(manager, folder, key)
        record = session['retired_projects'][pid]
        path = folder / 'projects' / pid / 'model.cst'
        _require(pid not in session['projects'] and record['tab_closed'] is True
                 and path == Path(record['path']) == Path(evidence['path'])
                 and record['saved_digest'] == evidence['saved_digest']
                 and (record.get('discarded_by') or record['retirement_review']['job_id'])
                 == (evidence['discard_job_id'] or evidence['retire_job_id']),
                 'Task retirement changed before cleanup')
        _claims(folder, session, jobs, pid, path)
        paired = _check_project_paths(path, record['saved_digest'])
        evidence['delete_pending'] = True
        save()
        if paired:
            companion = Path(paired).resolve(strict=True)
            _require(companion == path.with_suffix(''), 'Unexpected companion directory')
            shutil.rmtree(companion)
        path.unlink()
        _require(not path.exists() and not path.with_suffix('').exists(), 'Process files still present')
        evidence.update(delete_pending=False, files_deleted=True)
        save()


def cleanup(manager, session_id, credential, state, save):
    """Run under the caller's task lock. A clean request ends use of disposable scratch files."""
    if state['status'] == 'cleaned':
        return state
    prior = state['status']
    if prior == 'needs_review':
        prior = state.get('cleanup', {}).get('prior_status')
    _require(prior in ('completed', 'failed', 'needs_repair', 'paused'), 'Stop the task first')
    _require(prior != 'paused' or state.get('recover_draft') is True,
             'Cleaning a paused draft requires disposal authorization')
    folder = manager._folder(session_id)
    report = state.setdefault('cleanup', {'prior_status': prior, 'projects': {}})
    report.pop('error', None)
    state['status'] = prior
    targets = report['projects']
    try:
        attempts = state['attempts']
        if (attempts and not attempts[-1]['jobs'] and state['status'] == 'paused'
                and state.get('step') == 'create' and not state.get('request_id')):
            attempts = attempts[:-1]
        if not attempts:
            _require(state['status'] == 'paused' and not state.get('request_id'), 'No known task drafts')
            state['status'] = 'cleaned'
            save()
            return state
        with lock(manager.root / 'registry.lock'), lock(folder / 'state.lock'):
            session, jobs = _idle(manager, folder, credential)
            for index, attempt in enumerate(attempts):
                pid = identifier(attempt['project_id'])
                evidence = targets.setdefault(pid, {'files_deleted': False})
                if evidence.get('files_deleted'):
                    continue
                if evidence.get('delete_pending'):
                    path = folder / 'projects' / pid / 'model.cst'
                    if not path.exists() and not path.with_suffix('').exists():
                        evidence.update(delete_pending=False, files_deleted=True)
                        continue
                evidence.update(_target(folder, session, jobs, state, index, attempt))
        save()
        for index, attempt in enumerate(attempts):
            pid = attempt['project_id']
            evidence = targets[pid]
            if evidence.get('files_deleted'):
                continue
            if not evidence['discard_job_id'] or index == len(attempts) - 1:
                _close(manager, session_id, credential, evidence['close_request'], pid,
                       evidence, save, release_if_empty=True)
            session = manager._state(folder, credential)
            record = session['projects'].get(pid) or session['retired_projects'][pid]
            _require(record.get('tab_closed') is True, 'Missing tab closure registration')
            evidence['saved_digest'] = record['saved_digest']
            if evidence['disposable'] and not evidence['discard_job_id']:
                _close(manager, session_id, credential, f"cleanup:{state['task_id']}:{index}:retire", pid,
                       evidence, save, retire=True, expected_digest=record['saved_digest'],
                       review_note='Task clean requested for disposable session scratch')
        # Close the final tab before file cleanup. An open handle or failed
        # removal of a previous draft must not leave an extra DE running.
        for attempt in attempts:
            pid = attempt['project_id']
            evidence = targets[pid]
            if evidence['disposable'] and not evidence.get('files_deleted'):
                _remove(manager, folder, credential, pid, evidence, save)
        state['status'] = 'cleaned'
    except Exception as exc:
        report['error'] = exception_repr(exc)
        state['status'] = 'needs_review'
    save()
    return state
