"""Durable MWS build cursor. Only the existing session worker touches CST."""
import hashlib
import json
from pathlib import Path

from cst_automation.model_plan import _bound, _compare
from tpc_service.errors import ServiceError
from .build_recovery import wait_build_job
from .build_runner import _checked, _design, _verify
from .formal_paths import working_path
from .model_api import settings_only
from .store import alive, digest
from .task_progress import draft_id, record_failure, validate_strategy


def _validate(state):
    plan = _checked(state['plan'], state['reviewed_digest'])
    repairs = state['repairs']
    if repairs and not state['recover_draft']:
        raise ValueError('Use corrections for disposable drafts only')
    seen = [plan['stages']]
    for candidate in repairs:
        correction = _checked(candidate, candidate['digest'])
        if correction['stages'] in seen or _design(correction) != _design(plan):
            raise ValueError('Use a distinct correction within the reviewed design')
        seen.append(correction['stages'])
    validate_strategy(state)


def _begin(state, plan):
    index = len(state['attempts'])
    pid = draft_id(state['task_id'], index)
    state.update(project_id=pid, step='create', stage_index=0,
                 request_id=None, job_id=None, previous=None, saved_digest=None, path=None)
    state['attempts'].append(dict(project_id=pid, plan_digest=plan['digest'], jobs=[],
                                  discarded=False, unverified=[]))


def _diagnosis(job):
    """Expose the failed generator call even after retirement. Never infer consent to edit."""
    error = job.get('error') or {}
    details = error.get('details') or {}
    diagnostic = details.get('diagnostics') or {}
    validation = details.get('validation') or {}
    messages = validation.get('messages') or []
    message = str(diagnostic.get('message') or error.get('message') or '')
    stage = str(diagnostic.get('stage') or details.get('stage') or ('model.validate' if validation else ''))
    # The service's generic validation error alone omits the native cause.
    for item in messages:
        if isinstance(item, dict):
            if str(item.get('type')).casefold() == 'info':
                continue
            item = item.get('text') or item.get('message') or item
        message += '\n' + str(item)
        if len(message) >= 1500:
            break
    message = message[:1500]
    normalized = ' '.join(message.casefold().split())
    kind, hint = 'model', 'Review the original failing call, parameters and CST messages.'
    if 'shape does not exist' in normalized:
        kind = 'missing_shape'
        hint = 'Check component and local shape names, creation order and consumed boolean tools.'
    elif 'material' in normalized:
        kind = 'material'
        hint = 'Check material spelling and definition before the dependent solid.'
    elif 'parameter' in normalized:
        kind = 'parameter'
        hint = 'Check declared parameter names, expressions and dependency order.'
    elif stage.endswith(('.subtract', '.add', '.intersect', '.insert')):
        kind = 'boolean'
        hint = 'Review operands, overlap and remaining volume against the approved preview.'
    return dict(job_id=job['job_id'], code=error.get('code'), stage=stage, category=kind,
                message=message, next_step=hint)


def _request(state, stage, folder, plan):
    step = state['step']
    params = dict(project_id=state['project_id'])
    if step == 'create':
        params.update(project_type='MWS')
        if state.get('working_path'):
            path = Path(state['working_path'])
            attempt = len(state['attempts']) - 1
            if attempt:
                path = path.with_name(path.stem + f'-retry{attempt}.cst')
            params.update(working_path=str(path), authorize_working_path=True)
        directory = working_path(folder, params).parent
        if any(Path(p).resolve().parent != directory for p in plan['imports']):
            raise ValueError('Imported CAD must be in the draft directory')
        return 'create_project', params

    params.update(depends_on=[state['previous']])
    if step == 'model':
        calls = stage['calls']
        raw = json.dumps(calls, sort_keys=True, ensure_ascii=False).encode()
        params.update(calls=calls, preview_digest=hashlib.sha256(raw).hexdigest(),
                      stage_id=digest([state['project_id'], plan['digest'], state['stage_index']]))
        return 'model_api', params
    if step in ('inspect', 'verify_parameters'):
        params.update(stage.get('inspect', {}), native_readback=True)
        return 'inspect', params
    if step == 'fix_parameters' and stage['kind'] == 'parameters':
        names = state['attempts'][-1]['parameter_repair']
        definitions = [_bound(c) for c in stage['calls'] if c['method'] == 'para']
        params.update(values={p['name']: p['value'] for p in definitions if p['name'] in names},
                      expressions={p['name']: p['expression'] for p in definitions if p['name'] in names})
        return 'set_parameters', params
    raise ValueError('Unknown build cursor')


def _mismatches(stage, result, saved):
    """Only reapply reviewed parameter definitions after a complete, clean observation."""
    data = result.get('native_readback', {})
    if (result.get('readback_verified') is not True or data.get('native_executed') is not True
            or result.get('project', {}).get('saved_digest') != saved or data.get('errors')):
        return []
    mismatches = []
    for call in stage['calls']:
        if call['method'] != 'para':
            continue
        args = _bound(call)
        name, value = args['name'], args['value']
        actual = data.get('parameters', {}).get(name, {})
        if actual.get('value') is None or not str(actual.get('expression', '')).strip():
            return []
        try:
            if isinstance(value, str):
                _compare(value.strip(), str(actual['expression']).strip(), name)
            else:
                _compare(value, actual['value'], name)
        except ValueError:
            mismatches.append(name)
    return mismatches


def _check_owner(session, state, native):
    if (session['status'] not in ('allocated', 'ready') or session.get('uncertain_jobs')
            or session.get('launch_intent') or session.get('worker_upgrade') or session.get('close_requested')):
        raise ValueError('Session is not ready for a new step')
    if native:
        owner = {k: session.get(k) for k in ('worker', 'environment')}
        if state.get('build_owner') and state['build_owner'] != owner:
            raise ValueError('Original worker and DE required')
        if owner['environment'] or state['step'] != 'create' or len(state['attempts']) > 1:
            if not all(alive(identity) for identity in owner.values()):
                raise ValueError('Original worker or DE unavailable')
            state['build_owner'] = owner
    pid = state['project_id']
    record = session['projects'].get(pid)
    if state['step'] == 'create':
        if record or pid in session.get('retired_projects', {}):
            raise ValueError('Draft ID is already registered')
    elif (not record or record.get('tab_closed') or record.get('path') != state['path']
          or record.get('saved_digest') != state['saved_digest'] or not record.get('saved')
          or (native and record.get('build_origin_job_id') != state['attempts'][-1]['jobs'][0])):
        raise ValueError('Original open draft and saved baseline required')


def _observe(state, stage, job, native):
    """Advance only on evidence for the exact saved generation."""
    result, step = job['result'], state['step']
    attempt = state['attempts'][-1]
    if result['backend'] != ('cst' if native else 'fake'):
        raise ValueError('Unexpected worker backend')
    if step == 'create':
        project = result['project']
        if project['project_id'] != state['project_id'] or not result['saved'] or not project['saved_digest']:
            raise ValueError('New project save not verified')
        state.update(path=project['path'], saved_digest=project['saved_digest'], step='model')
        attempt.update(path=state['path'], saved_digest=state['saved_digest'])
        return
    if step in ('model', 'fix_parameters'):
        validation = result.get('geometry_validation') or {}
        rebuild = step == 'fix_parameters' or not settings_only(stage['calls'])
        if (result.get('saved') is not True or not result.get('saved_digest')
                or (native and (validation.get('rebuild_ok') is not True
                    or (rebuild and validation.get('rebuild_returned') is not True)))):
            raise ValueError('Missing save or rebuild')
        state['saved_digest'] = attempt['saved_digest'] = result['saved_digest']
        if step == 'fix_parameters':
            state['step'] = 'verify_parameters'
            return
        if stage.get('unverified'):
            attempt['unverified'].append(stage['unverified'])
        if stage['kind'] == 'settings':
            attempt['unverified'].append('Native solver settings require separate confirmation')
        if stage['kind'] == 'parameters' or stage.get('expect'):
            state['step'] = 'inspect'
            return
    elif native:
        if step == 'inspect' and stage['kind'] == 'parameters':
            wrong = _mismatches(stage, result, state['saved_digest'])
            if wrong:
                attempt['parameter_repair'] = wrong
                state['step'] = 'fix_parameters'
                return
        _verify(stage, result, state['saved_digest'])
    else:
        attempt['unverified'].append('Offline simulation only: ' + stage['kind'])
    state.update(step='model', stage_index=state['stage_index'] + 1)


def advance(manager, session_id, credential, state, save, stopping):
    """Drive a single leased task, persisting its cursor before and after each request."""
    def finish(status, reason=None):
        state.update(status=status, reason=reason)
        save()
        return state

    if state['status'] in ('completed', 'failed', 'cleaned'):
        return state
    native = manager.backend == 'cst'
    state.update(status='running', reason=None, solver_started=False, native_verified=False)
    folder = manager._folder(session_id)
    try:
        _validate(state)
        if not state['attempts']:
            _begin(state, state['plan'])
        while True:
            attempt = state['attempts'][-1]
            index = len(state['attempts']) - 1
            plan = state['repairs'][index - 1] if index else state['plan']
            if attempt['plan_digest'] != plan['digest'] or attempt['project_id'] != state['project_id']:
                raise ValueError('Build cursor does not match its original plan')
            if attempt['discarded']:
                if len(state['repairs']) == index:
                    if attempt.get('progress', {}).get('stalled'):
                        return finish('needs_repair', 'No progress. Reassess the failure and explain a new strategy')
                    return finish('needs_repair', 'Provide a corrected plan after confirmed draft retirement')
                _begin(state, state['repairs'][index])
                save()
                continue
            if state['stage_index'] == len(plan['stages']):
                _check_owner(manager._state(folder, credential), state, native)
                state.update(step='done', native_verified=native and not attempt['unverified'])
                return finish('completed')
            if not state.get('request_id') and stopping():
                return finish('paused')
            stage = plan['stages'][state['stage_index']]
            operation, params = _request(state, stage, folder, plan)
            request = f"build:{state['task_id']}:{index}:{state['stage_index']}:{state['step']}"
            if state.get('request_id'):
                if request != state['request_id']:
                    raise ValueError('Pending request differs from cursor')
                job = manager.request_status(session_id, credential, request)['job']
                if not job:
                    return finish('needs_review', 'Original submission receipt missing')
            else:
                _check_owner(manager._state(folder, credential), state, native)
                state.update(request_id=request, job_id=None)
                save()
                try:
                    job = manager.submit(session_id, credential, request, operation, params)
                except ServiceError as exc:
                    details = exc.details
                    if (details.get('submission_state') != 'not_submitted' or details.get('job_id')
                            or details.get('request_id', request) != request
                            or details.get('operation', operation) != operation):
                        raise
                    attempt['submission_error'] = dict(
                        code=exc.code, stage=details.get('stage'), message=str(exc), request_id=request,
                        submission_state='not_submitted', stage_index=state['stage_index'], operation=operation)
                    state['request_id'] = None
                    return finish('paused', str(exc))
            if (job['request_id'] != request or job['session_id'] != session_id
                    or job['operation'] != operation or job['params'] != params
                    or (state['job_id'] and state['job_id'] != job['job_id'])):
                raise ValueError('Original submission identity mismatch')
            if state['job_id'] is None:
                state['job_id'] = job['job_id']
                attempt['jobs'].append(job['job_id'])
                save()
            if job['status'] in ('queued', 'running'):
                current = manager._state(folder, credential)
                if not alive(current.get('worker')) or job['job_id'] in current.get('uncertain_jobs', ()):
                    return finish('needs_review', 'Check interrupted job on original worker')
            result = wait_build_job(manager, session_id, credential, job['job_id'],
                                    recover_draft=state['recover_draft'] and operation == 'model_api')
            if (result['operation_id'] != job['operation_id'] or result['request_id'] != request
                    or result['operation'] != operation or result['params'] != params):
                raise ValueError('Unexpected job receipt')
            if result['status'] != 'succeeded':
                recovery = result['recovery']
                if result['status'] == 'failed':
                    attempt['diagnosis'] = _diagnosis(result)
                if not (result['status'] == 'failed' and operation == 'model_api'
                        and state['recover_draft'] and recovery['discarded']):
                    attempt['recovery'] = {k: recovery[k] for k in (
                        'action', 'error', 'discard_error', 'discard_job_id', 'discard_request_id') if k in recovery}
                    return finish('needs_review', recovery['action'])
                attempt.update(failed_job_id=result['job_id'], discarded=True,
                               discard_job_id=recovery['discard_job_id'])
                record_failure(state)
            else:
                try:
                    _observe(state, stage, result, native)
                except ValueError:
                    # A completed read with a mismatch can be inspected or
                    # explicitly cleaned. An unfinished write cannot.
                    if (operation == 'inspect' and result['result'].get('readback_verified') is True
                            and result['result']['project']['saved_digest'] == state['saved_digest']):
                        state['mismatched_readback'] = result['job_id']
                    raise
                if operation == 'create_project':
                    session = manager._state(folder, credential)
                    attempt['environment'] = session['environment']
            state.update(previous=result['operation_id'], request_id=None, job_id=None)
            if operation == 'create_project':
                _check_owner(session, state, native)
            save()
    except (ServiceError, ValueError, OSError, KeyError, IndexError, TypeError) as exc:
        return finish('needs_review', str(exc))
