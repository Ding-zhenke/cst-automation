"""Orchestrate reviewed new MWS builds using the original owned-session APIs."""
import hashlib
import json
import math
from pathlib import Path

from cst_automation.model_plan import prepare_build, _bound, _compare
from .build_recovery import wait_build_job
from .environment_close import CAPABILITY as RELEASE
from .model_api import settings_only
from .store import alive, identifier, write

__all__ = ['run_build']


def _checked(plan, reviewed_digest):
    current = prepare_build(plan['stages'], preview=plan['preview'])
    if current != plan or current['digest'] != reviewed_digest:
        raise ValueError('Plan, import or preview changed since review')
    return current


def _verify(stage, readback, saved_digest):
    if (readback.get('readback_verified') is not True
            or readback.get('project', {}).get('saved_digest') != saved_digest):
        raise ValueError('Native inspection missing or on a different saved baseline')
    data = readback['native_readback']
    if data.get('native_executed') is not True or data.get('errors'):
        raise ValueError('Incomplete native observation')
    for call in stage['calls']:
        if call['method'] == 'para':
            args = _bound(call)
            name, value = args['name'], args['value']
            actual = data['parameters'].get(name, {})
            if isinstance(value, str):
                _compare(value.strip(), str(actual.get('expression', '')).strip(), name)
            else:
                _compare(value, actual.get('value'), name)
    if stage.get('expect'):
        _compare(stage['expect'], data)


def _design(plan):
    """Allow changes to construction calls only, preserving all other reviewed inputs."""
    stages = []
    for stage in plan['stages']:
        if stage['kind'] == 'geometry':
            inputs = map(_bound, stage['calls'])
            stage = dict(stage, calls=[args['material'] for args in inputs if 'material' in args])
        stages.append(stage)
    return plan['preview_sha256'], plan['imports'], stages


def run_build(manager, session_id, credential, project_id, plan, *, reviewed_digest,
              working_path=None, recover_draft=False, repair=None, timeout=600):
    """Build one new owned MWS project. No automatic solve or environment takeover.

    recover_draft authorizes retiring this disposable draft after a confirmed
    failure. An optional repair(failed_job) supplies one corrected (plan, digest)
    within the reviewed design, or None. A timeout returns the original job.
    """
    identifier(project_id)
    if (type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0
            or type(recover_draft) is not bool or (repair is not None and
            (not callable(repair) or not recover_draft or len(project_id) > 93))):
        raise ValueError('Invalid timeout, draft policy or repair callback')
    plan = _checked(plan, reviewed_digest)
    folder = manager._folder(session_id)
    attempts = []
    report = dict(attempts=attempts, solver_started=False, completed=False)
    origin = project_id

    def submit(operation, tag, params, recover=False):
        request = f'{project_id}-{tag}'
        job = manager.submit(session_id, credential, request, operation,
                             dict(project_id=project_id, **params))
        current['jobs'].append(job['job_id'])
        result = wait_build_job(manager, session_id, credential, job['job_id'],
                                timeout=timeout, recover_draft=recover)
        if (result['operation'] != operation or result['params']['project_id'] != project_id
                or result['request_id'] != request):
            raise ValueError('Unexpected job identity')
        return result

    for attempt in range(2):
        state = manager._state(folder, credential)
        if attempt and any(state.get(key) != original[key] or not alive(original[key])
                           for key in ('worker', 'environment')):
            raise ValueError('Original worker and DE required for draft correction')
        if (state['status'] not in ('allocated', 'ready') or project_id in state['projects']
                or project_id in state.get('retired_projects', {}) or state.get('uncertain_jobs')
                or state.get('launch_intent') or state.get('worker_upgrade')):
            raise ValueError('Use the original session receipt or an unused draft ID')
        current = dict(project_id=project_id, plan_digest=plan['digest'], jobs=[], unverified=[])
        attempts.append(current)
        create = {'project_type': 'MWS'}
        if working_path is not None:
            create.update(working_path=str(working_path), authorize_working_path=True)
        directory = (Path(working_path).resolve().parent if working_path else
                     folder / 'projects' / project_id)
        if any(Path(p).resolve().parent != directory for p in plan['imports']):
            raise ValueError('Imported CAD must be in the draft directory')
        # Store inputs before submission so a stopped caller can recover the
        # reviewed plan alongside the existing worker journals.
        plan_file = folder / 'build_plans' / f'{project_id}-{plan["digest"]}.json'
        plan_file.parent.mkdir(exist_ok=True)
        write(plan_file, plan)
        current['plan_file'] = str(plan_file)
        job = submit('create_project', 'create', create)
        if job['status'] != 'succeeded':
            return dict(report, stopped=job)
        project = job['result']['project']
        saved = project['saved_digest']
        previous = job['operation_id']
        for i, stage in enumerate(plan['stages']):
            state = manager._state(folder, credential)
            if state['projects'][project_id]['saved_digest'] != saved:
                raise ValueError('Draft changed between stages')
            calls = stage['calls']
            checksum = hashlib.sha256(json.dumps(calls, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            tag = f's{i}-{stage["kind"]}'
            stage_id = hashlib.sha256(f'{project_id}:{plan["digest"]}:{i}'.encode()).hexdigest()
            params = dict(calls=calls, preview_digest=checksum, depends_on=[previous], stage_id=stage_id)
            job = submit('model_api', tag, params, recover_draft)
            if job['status'] != 'succeeded':
                break
            result = job['result']
            validation = result.get('geometry_validation') or {}
            if (result.get('saved') is not True or not result.get('saved_digest')
                    or validation.get('rebuild_ok') is not True or (not settings_only(calls)
                    and validation.get('rebuild_returned') is not True)):
                return dict(report, stopped=job, reason='missing_save_or_rebuild')
            saved, previous = result['saved_digest'], job['operation_id']
            if stage.get('unverified'):
                current['unverified'].append(stage['unverified'])
            if stage['kind'] == 'settings':
                current['unverified'].append('Native solver settings require separate confirmation')
            if stage['kind'] == 'parameters' or stage.get('expect'):
                query = dict(stage.get('inspect', {}), native_readback=True, depends_on=[previous])
                job = submit('inspect', tag + '-inspect', query)
                if job['status'] != 'succeeded':
                    return dict(report, stopped=job)
                try:
                    _verify(stage, job['result'], saved)
                except (KeyError, ValueError) as exc:
                    return dict(report, stopped=job, reason=str(exc))
                previous = job['operation_id']
        else:
            return dict(report, completed=True, project_id=project_id, path=project['path'],
                        saved_digest=saved)
        if not recover_draft or not job.get('recovery', {}).get('discarded'):
            return dict(report, stopped=job)
        current['failed_job_id'] = job['job_id']
        corrected = None
        try:
            if not attempt and repair is not None:
                replacement = repair(job)
                if replacement is not None:
                    candidate = _checked(*replacement)
                    if (candidate['stages'] == plan['stages'] or _design(candidate) != _design(plan)):
                        raise ValueError('Correction must retain reviewed inputs and checks and change the build')
                    original = job['build_attempt']
                    corrected = candidate
        finally:
            if corrected is None:
                state = manager._state(folder, credential)
                if RELEASE in state.get('worker_capabilities', ()):
                    current['release'] = submit('close_project', 'release', {'release_if_empty': True})
                else:
                    current['unverified'].append('Worker lacks empty DE release')
        if corrected is None:
            return dict(report, stopped=job)
        plan = corrected
        project_id = origin + '-retry'
        if working_path is not None:
            path = Path(working_path)
            working_path = path.with_name(path.stem + '-retry.cst')
