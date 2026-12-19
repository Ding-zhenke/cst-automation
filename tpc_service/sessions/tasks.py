"""Persistent modeling controllers. Only the existing session worker owns CST."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from cst_automation.process import hidden_console_flags
from .task_steps import _validate, advance
from .task_source import capture_source, source_location
from .formal_paths import check_destination
from .manager import SessionManager
from .store import alive, contained, digest, identifier, lock, process_identity, read, write

__all__ = ['start_build', 'task_status', 'resume_task', 'stop_task', 'clean_task']
_ACTIVE = {'queued', 'running', 'stopping'}


def _directory(manager, session_id, credential, task_id):
    folder = manager._folder(session_id)
    manager._state(folder, credential)
    path = folder / 'tasks' / identifier(task_id)
    if contained(folder, path) != path:
        raise ValueError('Expected an unlinked task directory')
    return path


def _read(directory):
    state = read(directory / 'task.json')
    if (not state or state['task_id'] != directory.name
            or state['session_id'] != directory.parent.parent.name):
        raise ValueError('Unknown task in this session')
    return state


def _save(directory, state):
    state['updated_at'] = time.time()
    write(directory / 'task.json', state)


def _status(state):
    if state['status'] in _ACTIVE and not alive(state.get('controller')):
        return 'interrupted'
    return state['status']


def _public(state):
    result = {k: v for k, v in state.items() if k not in ('plan', 'repairs', 'generation', 'sources')}
    result.update(status=_status(state), repair_count=len(state['repairs']),
                  stage_count=len(state['plan']['stages']))
    if state.get('sources'):
        result['source'] = {k: v for k, v in state['sources'][-1].items() if k not in ('methods', 'stages')}
    if result['status'] == 'needs_repair' and state['attempts']:
        attempt = state['attempts'][-1]
        diagnosis = attempt.get('diagnosis', {})
        index = state['stage_index']
        plan = (state['repairs'] or [state['plan']])[-1]
        stage = plan['stages'][index]
        source = (state.get('sources') or [None])[-1]
        location = source_location(source, index, diagnosis)
        result['repair_context'] = dict(
            failed_job_id=attempt['failed_job_id'], discard_job_id=attempt['discard_job_id'],
            diagnosis=diagnosis, stage_index=index, stage_kind=stage['kind'],
            failed_stage=stage, source_location=location, preview=plan['preview'],
            progress=attempt.get('progress'), failed_plan_digest=attempt['plan_digest'],
            next_action='Diagnose this failure, edit the generator, regenerate and resume the same task.')
    return result


def _exclusive(directory):
    # Session operations are serialized by its worker. Keep complete plans
    # from interleaving during the gaps between those operations.
    for other in directory.parent.glob('*/task.json'):
        if other.parent != directory:
            state = read(other)
            if state['status'] in _ACTIVE or state['status'] in ('needs_review', 'paused', 'needs_repair'):
                raise ValueError('Resume or finish existing task ' + state['task_id'])


def _launch(manager, credential, directory, state):
    state.update(status='queued', generation=uuid4().hex, controller=None)
    state.pop('error', None)
    state.pop('reason', None)
    (directory / 'stop').unlink(missing_ok=True)
    _save(directory, state)
    # A one-use pipe keeps credentials out of logs, disk and process arguments.
    flags = hidden_console_flags(subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0)
    with (directory / 'controller.log').open('ab') as out:
        child = subprocess.Popen(
            [sys.executable, '-B', '-m', __name__],
            cwd=str(Path(__file__).resolve().parents[2]), creationflags=flags,
            start_new_session=os.name != 'nt', stdin=subprocess.PIPE, stdout=out, stderr=out)
    with child.stdin:
        state['controller'] = process_identity(child.pid)
        _save(directory, state)
        child.stdin.write(json.dumps([str(manager.root), manager.backend, state['session_id'],
                                      credential, state['task_id'], state['generation']]).encode())
    return _public(state)


def start_build(manager, session_id, credential, task_id, plan, *, reviewed_digest,
                recover_draft=False, repairs=(), working_path=None, source=None, generator=None):
    """Start one durable new MWS build. An identical start returns the original task."""
    directory = _directory(manager, session_id, credential, task_id)
    if len(task_id) > 93 or type(recover_draft) is not bool:
        raise ValueError('Expected a task ID of up to 93 characters and a boolean recovery flag')
    state = dict(task_id=task_id, session_id=session_id, plan=plan, repairs=list(repairs),
                 reviewed_digest=reviewed_digest, recover_draft=recover_draft,
                 working_path=str(working_path) if working_path is not None else None)
    if len(state['repairs']) > 3:
        raise ValueError('At most three legacy alternatives at initial submission')
    if source is not None or generator is not None:
        if not source or not generator or state['repairs']:
            raise ValueError('Supply source and generator together with one initial plan')
        state['sources'] = [capture_source(source, generator, plan)]
    state['input_digest'] = digest(state)
    with lock(directory.parent / 'control.lock'):
        if (directory / 'task.json').exists():
            previous = _read(directory)
            if previous['input_digest'] != state['input_digest']:
                raise ValueError('Task ID already belongs to another plan')
            return _public(previous)
        _validate(state)
        _exclusive(directory)
        folder = manager._folder(session_id)
        current = manager._state(folder, credential)
        if (current['status'] not in ('allocated', 'ready') or current.get('close_requested')
                or current.get('uncertain_jobs') or current.get('launch_intent')
                or task_id in current['projects'] or task_id in current.get('retired_projects', {})):
            raise ValueError('Expected a ready session and an unused draft ID')
        params = dict(project_id=task_id)
        if working_path is not None:
            params.update(working_path=str(working_path), authorize_working_path=True)
        destination = check_destination(folder, 'create_project', params)
        if recover_draft and working_path is None:
            if plan['imports']:
                raise ValueError('For CAD retries use a new explicit working path beside the imported files')
            inputs = [plan['preview']] + ([source] if source else [])
            if any((folder / 'projects').resolve() in Path(p).resolve().parents for p in inputs):
                raise ValueError('Keep source and preview outside the disposable session projects directory')
        if any(Path(p).resolve().parent != destination.parent for p in plan['imports']):
            raise ValueError('CAD files must be in the registered project directory')
        state.update(created_at=time.time(), attempts=[], solver_started=False)
        return _launch(manager, credential, directory, state)


def task_status(manager, session_id, credential, task_id):
    """Return a snapshot without starting a worker or attaching CST."""
    directory = _directory(manager, session_id, credential, task_id)
    # Writers publish by atomic replace. Watching a long close must not take
    # the control lock away from the next controller or block behind cleanup.
    return _public(_read(directory))


def stop_task(manager, session_id, credential, task_id):
    """Pause before the next submission. Leave in-flight SDK work alone."""
    directory = _directory(manager, session_id, credential, task_id)
    with lock(directory.parent / 'control.lock'):
        state = _read(directory)
        if _status(state) in _ACTIVE:
            (directory / 'stop').touch()
            state['status'] = 'stopping'
            _save(directory, state)
        return _public(state)


def resume_task(manager, session_id, credential, task_id, *, repair=None,
                repair_for=None, repair_note=None):
    """Recover the existing controller journal, never replaying a completed stage."""
    directory = _directory(manager, session_id, credential, task_id)
    with lock(directory.parent / 'control.lock'):
        state = _read(directory)
        status = _status(state)
        if repair is None and (repair_note is not None or repair_for is not None):
            raise ValueError('A repair plan is required with a repair note or failure ID')
        if repair is not None:
            if (status == 'failed' and state.get('reason') == 'Repair limit reached'
                    and state['attempts'] and state['attempts'][-1].get('discarded')):
                status = 'needs_repair'
            if status != 'needs_repair' or not state['attempts'] or not state['attempts'][-1]['discarded']:
                raise ValueError('A correction requires a confirmed discarded draft')
            attempt = state['attempts'][-1]
            if repair_for is not None and repair_for != attempt['failed_job_id']:
                raise ValueError('Correction targets a different failure')
            if repair_note is not None and (not isinstance(repair_note, str) or not repair_note.strip()):
                raise ValueError('Describe the cause and correction')
            if state.get('sources'):
                if not repair_for or not repair_note:
                    raise ValueError('Supply the failed job ID and diagnosis for a source-linked correction')
                last = state['sources'][-1]
                updated = capture_source(last['path'], last['generator'], repair)
                if updated['sha256'] == last['sha256']:
                    raise ValueError('Edit the linked source before regenerating the plan')
                state['sources'].append(updated)
            if repair_note:
                state.setdefault('repair_notes', {})[repair['digest']] = repair_note.strip()
            attempt['correction'] = dict(plan_digest=repair['digest'], note=repair_note,
                                         failed_job_id=attempt['failed_job_id'])
            state['repairs'].append(repair)
        if status == 'needs_repair' and repair is None:
            return _public(state)
        if status not in ('interrupted', 'paused', 'needs_review', 'needs_repair'):
            return _public(state)
        if 'cleanup' in state:
            raise ValueError('Check the original cleanup receipts before proceeding')
        _exclusive(directory)
        _validate(state)
        return _launch(manager, credential, directory, state)


def clean_task(manager, session_id, credential, task_id):
    """Close verified owned projects, releasing the DE only when empty."""
    from .task_cleanup import cleanup
    directory = _directory(manager, session_id, credential, task_id)
    with lock(directory.parent / 'control.lock'):
        state = _read(directory)
        if state['status'] == 'cleaned':
            return _public(state)
        if (state['status'] == 'needs_review' and 'cleanup' not in state and state['recover_draft']
                and state.get('job_id') and state.get('mismatched_readback') == state['job_id']):
            job = manager.job(session_id, credential, state['job_id'])
            if (job['status'] == 'succeeded' and job['operation'] == 'inspect'
                    and job['params']['project_id'] == state['project_id']
                    and job['result'].get('readback_verified') is True
                    and job['result']['project']['saved_digest'] == state['saved_digest']):
                state['status'] = 'failed'
        if state['status'] not in ('failed', 'completed', 'needs_repair', 'paused') and not (
                state['status'] == 'needs_review' and 'cleanup' in state):
            raise ValueError('Resume or pause this build before cleaning')
        _exclusive(directory)
        cleanup(manager, session_id, credential, state, lambda: _save(directory, state))
        return _public(state)


def _run(root, backend, session_id, credential, task_id, generation):
    manager = SessionManager(root, backend=backend)
    directory = _directory(manager, session_id, credential, task_id)
    control = directory.parent / 'control.lock'
    with lock(control):
        state = _read(directory)
        if state['generation'] != generation or state['status'] not in ('queued', 'stopping'):
            return
        # On Windows the virtual environment launcher may have a different PID.
        state['controller'] = process_identity(os.getpid())
        state['status'] = 'stopping' if (directory / 'stop').exists() else 'running'
        _save(directory, state)

    def stopping():
        return (directory / 'stop').exists()

    def save():
        with lock(control):
            if _read(directory)['generation'] != generation:
                raise RuntimeError('Task controller was replaced')
            if stopping() and state['status'] in _ACTIVE:
                state['status'] = 'stopping'
            _save(directory, state)

    try:
        advance(manager, session_id, credential, state, save, stopping)
    except Exception as exc:
        state.update(status='needs_review', error=str(exc), reason=type(exc).__name__)
        save()


if __name__ == '__main__':
    _run(*json.load(sys.stdin))
