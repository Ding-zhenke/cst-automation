"""Exercise task cleanup with real journals and an in-process fake worker only."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from tpc_service.errors import ServiceError
from tpc_service.sessions import SessionManager, model_build
from tpc_service.sessions.native import Runtime
from tpc_service.sessions.store import read, write
from tpc_service.sessions.task_cleanup import cleanup


@pytest.fixture
def task(tmp_path, monkeypatch):
    manager = SessionManager(tmp_path / 'root', backend='fake')
    ref = manager.ensure('test', 'begin')
    sid, key = ref['session_id'], ref['credential']
    folder = manager._folder(sid)
    runtime = Runtime(folder, 'fake')
    runtime.update(status='ready')
    events = []

    def launch(target):
        assert target == folder
        for path in (folder / 'jobs').glob('*.json'):
            job = read(path)
            if job['status'] != 'queued':
                continue
            events.append(job['request_id'])
            job.update(status='running')
            write(path, job)
            job.update(status='succeeded', result=runtime.execute(job))
            write(path, job)

    monkeypatch.setattr(manager, '_launch', launch)
    state = dict(task_id='example', status='completed', attempts=[], working_path=None, recover_draft=True)
    saves = []

    def run():
        return cleanup(manager, sid, key, state, lambda: saves.append(deepcopy(state)))

    def build(explicit=None):
        index = len(state['attempts'])
        pid = 'example' if not index else f'example-retry{index}'
        params = dict(project_id=pid, project_type='MWS')
        if explicit is not None:
            state['working_path'] = str(explicit)
            params.update(working_path=str(explicit), authorize_working_path=True)
        job = manager.submit(sid, key, f'build:example:{index}:0:create', 'create_project', params)
        record = job['result']['project']
        state['project_id'] = pid
        state['attempts'].append(dict(project_id=pid, jobs=[job['job_id']], path=record['path'],
                                      saved_digest=record['saved_digest'], environment=runtime.state()['environment']))
        return Path(record['path'])

    def discard():
        attempt = state['attempts'][-1]
        pid = attempt['project_id']
        failed = f'{pid}-failed'
        job_id = f'{pid}-discard'
        job = dict(job_id=job_id, session_id=sid, status='succeeded', operation=model_build.DISCARD,
                   params=dict(project_id=pid), sequence=100, request_id=job_id, operation_id=job_id,
                   result=dict(project_id=pid, tab_closed=True, saved=False, retired=True,
                               saved_digest=attempt['saved_digest'], failed_job_id=failed))
        attempt['jobs'].append(failed)
        attempt.update(discarded=True, discard_job_id=job_id)
        write(folder / 'jobs' / (failed + '.json'), dict(
            job_id=failed, session_id=sid, status='failed', operation='model_api',
            params=dict(project_id=pid), sequence=99, request_id=failed, operation_id=failed))
        write(folder / 'jobs' / (job_id + '.json'), job)
        current = runtime.state()
        model_build.finish(current, job)
        runtime.handles.pop(pid)
        write(folder / 'session.json', current)

    return SimpleNamespace(**locals())


def test_scratch_close_release_retire_cleanup_and_repeat(task):
    path = task.build()
    paired = path.with_suffix('')
    paired.mkdir()
    (paired / 'result').write_bytes(b'test')
    keep = path.parent / 'notes.txt'
    keep.write_text('unrelated')
    result = task.run()
    assert result['status'] == 'cleaned', result
    entry = result['cleanup']['projects']['example']
    assert entry['close']['environment_closed'] and entry['retire']['retired'] and entry['files_deleted']
    assert task.runtime.state()['environment'] is None
    assert not path.exists() and not paired.exists() and keep.read_text() == 'unrelated'
    assert task.saves[-1] == result
    before = task.events[:]
    assert task.run() == result and task.events == before


@pytest.mark.parametrize('formal', [True, False])
def test_preserve_explicit_and_non_disposable_success(task, tmp_path, formal):
    path = task.build(tmp_path / 'formal.cst' if formal else None)
    task.state['recover_draft'] = formal
    result = task.run()
    assert result['status'] == 'cleaned', result
    assert path.is_file()
    assert task.runtime.state()['projects']['example']['tab_closed']
    assert task.runtime.state()['environment'] is None
    assert not result['cleanup']['projects']['example']['files_deleted']


@pytest.mark.parametrize('final', ['completed', 'needs_repair', 'paused', 'failed'])
def test_multiple_discarded_drafts_share_one_de(task, final):
    paths = []
    for index in range(2):
        paths.append(task.build())
        task.discard()
    if final == 'completed':
        paths.append(task.build())
    if final == 'paused':
        task.state['step'] = 'create'
        task.state['attempts'].append(dict(project_id='example-retry2', jobs=[]))
    task.state['status'] = final
    result = task.run()
    assert result['status'] == 'cleaned', result
    assert all(not path.exists() for path in paths)
    assert sum(event.endswith(':close') for event in task.events) == 1
    assert task.runtime.state()['environment'] is None


def test_pause_before_submission_has_no_side_effects(task):
    task.state.update(status='paused', recover_draft=False)
    with pytest.raises(ServiceError):
        task.run()
    task.state.update(recover_draft=True, step='create', attempts=[dict(project_id='example', jobs=[])])
    assert task.run()['status'] == 'cleaned'
    assert not task.events


def test_leave_other_open_project_and_de_alive(task):
    path = task.build()
    task.manager.submit(task.sid, task.key, 'other', 'create_project', dict(project_id='other'))
    other = task.runtime.state()['projects']['other']
    result = task.run()
    assert result['status'] == 'cleaned', result
    assert result['cleanup']['projects']['example']['close']['release_reason'] == 'registered_tabs_remain'
    assert task.runtime.state()['environment'] and not path.exists()
    assert task.runtime.state()['projects']['other'] == other and Path(other['path']).is_file()


def test_retry_after_cleanup_interruption_uses_original_receipts(task, monkeypatch):
    path = task.build()
    path.with_suffix('').mkdir()
    with monkeypatch.context() as patch:
        def fail(*args):
            raise PermissionError('busy')
        patch.setattr('tpc_service.sessions.task_cleanup.shutil.rmtree', fail)
        assert task.run()['status'] == 'needs_review'
    assert task.runtime.state()['environment'] is None
    before = task.events[:]
    result = task.run()
    assert result['status'] == 'cleaned' and 'error' not in result['cleanup']
    assert not path.exists() and task.events == before


def test_pause_closes_only_when_authorized(task):
    path = task.build()
    task.state.update(status='paused', recover_draft=False)
    with pytest.raises(ServiceError):
        task.run()
    assert path.is_file() and len(task.events) == 1
    task.state['recover_draft'] = True
    assert task.run()['status'] == 'cleaned' and not path.exists()


@pytest.mark.parametrize('change', ['origin', 'owner', 'digest', 'uncertain', 'busy', 'hardlink',
                                    'foreign_source', 'discard', 'working_path', 'job'])
def test_preserve_ambiguous_or_shared_paths(task, tmp_path, change):
    path = task.build()
    paired = path.with_suffix('')
    paired.mkdir()
    if change == 'origin':
        task.state['task_id'] = 'elsewhere'
    elif change == 'owner':
        task.runtime.update(environment={'pid': 7})
    elif change == 'digest':
        path.write_bytes(b'changed')
    elif change == 'uncertain':
        task.runtime.update(uncertain_jobs=['unknown'])
    elif change == 'busy':
        write(task.folder / 'jobs/busy.json', dict(job_id='busy', session_id=task.sid, status='queued'))
    elif change == 'hardlink':
        import os
        os.link(path, tmp_path / 'copy')
    elif change == 'foreign_source':
        other = task.manager.ensure('another', 'begin')
        rt = Runtime(task.manager._folder(other['session_id']), 'fake')
        rt.update(projects=dict(other=dict(source_path=str(paired / 'x.cst'))))
    elif change == 'discard':
        task.discard()
        task.state['attempts'][0]['discard_job_id'] = 'mismatch'
    elif change == 'working_path':
        task.state['working_path'] = str(path)
    else:
        job_file = task.folder / 'jobs' / (task.state['attempts'][0]['jobs'][0] + '.json')
        write(job_file, dict(read(job_file), request_id='other-task'))
    assert task.run()['status'] == 'needs_review'
    assert path.exists() and paired.exists()
    assert task.events == ['build:example:0:0:create']
