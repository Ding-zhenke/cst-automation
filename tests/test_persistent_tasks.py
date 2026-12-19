"""Persistent controller API, including a real background controller with fake SDK."""
import json
from pathlib import Path
import time

import pytest

from cst_automation.model_plan import prepare_build
from tpc_service.errors import ServiceError
from tpc_service.sessions import SessionManager, tasks
from tpc_service.sessions.build_recovery import wait_build_job
from tpc_service.sessions.store import read, write
from tpc_service.sessions.task_steps import _diagnosis


@pytest.fixture
def case(tmp_path):
    preview = tmp_path / 'array.svg'
    preview.write_text('<svg><rect width="2" height="2"/></svg>')
    stages = [dict(kind='parameters', calls=[dict(method='set_units'),
              dict(method='para', args=['edge_mm', 2], kwargs={'expression': 'edge (mm)'})]),
              dict(kind='geometry', calls=[
                  dict(method='create_brick', args=[0, 'edge_mm'] * 3 + ['block'])],
                  expect=dict(solids={'component1:block': dict(volume=8)}))]
    plan = prepare_build(stages, preview=preview)
    manager = SessionManager(tmp_path, backend='fake')
    ref = manager.ensure('test', 'test')
    owner = (manager, ref['session_id'], ref['credential'], 'array')
    return owner, plan


def test_cross_process_worker_receipts_and_cleanup(case):
    owner, plan = case
    manager, sid, key, task = owner
    try:
        result = tasks.start_build(*owner, plan, reviewed_digest=plan['digest'], recover_draft=True)
        assert result['status'] == 'queued'
        again = tasks.start_build(*owner, plan, reviewed_digest=plan['digest'], recover_draft=True)
        assert again['input_digest'] == result['input_digest']
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            snapshot = tasks.task_status(*owner)
            if snapshot['status'] not in ('queued', 'running'):
                break
            time.sleep(.1)
        assert snapshot['status'] == 'completed', snapshot
        assert not snapshot['native_verified'] and not snapshot['solver_started']
        assert len(snapshot['attempts']) == 1
        jobs = [manager.job(sid, key, job_id) for job_id in snapshot['attempts'][0]['jobs']]
        assert [j['operation'] for j in jobs] == [
            'create_project', 'model_api', 'inspect', 'model_api', 'inspect']
        assert len(manager.status(sid, key)['jobs']) == 5
        assert tasks.resume_task(*owner)['status'] == 'completed'
        assert tasks.clean_task(*owner)['status'] == 'cleaned'
        assert tasks.clean_task(*owner)['cleanup']['projects'][task]['files_deleted']
        assert not Path(snapshot['path']).exists()
        assert key not in json.dumps(snapshot)
        assert key not in (manager._folder(sid) / 'tasks' / task / 'task.json').read_text(encoding='utf8')
    finally:
        close = manager.submit(sid, key, 'finish', 'close')
        assert wait_build_job(manager, sid, key, close['job_id'], timeout=30)['status'] == 'succeeded'


def test_controller_interruption_keeps_task_and_rejects_conflicts(case, monkeypatch):
    owner, plan = case
    manager, sid, key, tid = owner
    directory = tasks._directory(*owner)

    def launch(manager, credential, directory, state):
        state.update(status='queued', controller=None, generation='new')
        tasks._save(directory, state)
        return tasks._public(state)

    monkeypatch.setattr(tasks, '_launch', launch)
    assert tasks.start_build(*owner, plan, reviewed_digest=plan['digest'])['status'] == 'interrupted'
    with pytest.raises(ValueError, match='another plan'):
        tasks.start_build(*owner, plan, reviewed_digest=plan['digest'], recover_draft=True)
    with pytest.raises(ValueError, match='existing task'):
        tasks.start_build(manager, sid, key, 'second', plan, reviewed_digest=plan['digest'])
    with pytest.raises(ServiceError):
        tasks.task_status(manager, sid, 'wrong', tid)
    with pytest.raises(ValueError):
        tasks.clean_task(*owner)
    with pytest.raises(ValueError):
        tasks.resume_task(*owner, repair=plan)
    # A delayed launcher from a previous generation cannot consume the replacement plan.
    tasks._run(str(manager.root), 'fake', sid, key, tid, 'old')
    assert not manager.status(sid, key)['jobs']
    state = read(directory / 'task.json')
    state['controller'] = tasks.process_identity(tasks.os.getpid())
    write(directory / 'task.json', state)
    assert tasks.stop_task(*owner)['status'] == 'stopping'
    tasks._run(str(manager.root), 'fake', sid, key, tid, 'new')
    assert tasks.task_status(*owner)['status'] == 'paused'
    Path(plan['preview']).write_text('different')
    with pytest.raises(ValueError, match='review'):
        tasks.resume_task(*owner)
    assert not manager.status(sid, key)['jobs']


def test_bad_digest_never_publishes_a_task(case):
    owner, plan = case
    with pytest.raises(ValueError, match='review'):
        tasks.start_build(*owner, plan, reviewed_digest='0'*64)
    assert not (tasks._directory(*owner) / 'task.json').exists()


def test_missing_tool_reports_exact_failed_call():
    diagnostic = dict(stage='model_api.calls[1].subtract',
                      message='Shape does not exist: component1:missing_tool')
    result = _diagnosis(dict(job_id='failed', error=dict(code='session_operation_failed',
                                                          details=dict(diagnostics=diagnostic))))
    assert result['category'] == 'missing_shape'
    assert result['stage'] == diagnostic['stage']
    assert 'missing_tool' in result['message']


def test_durable_task_discovery():
    from cst_automation.discovery import describe_api
    entries = describe_api('后台建模')['matches']
    assert {item['import_path'].split('.')[-1] for item in entries} == set(tasks.__all__)
    assert all(item['metadata_status'] == 'curated' for item in entries)
    assert any(item['import_path'].endswith('.start_build')
               for item in describe_api('参数化建模')['matches'])


def test_source_linked_repair_uses_actual_failure_and_new_revision(case, tmp_path, monkeypatch):
    owner, plan = case
    directory = tasks._directory(*owner)
    source = tmp_path / 'array.py'
    source.write_text("def generate():\n    return dict(method='create_brick')\n")
    def launch(manager, key, directory, state):
        state.update(status='queued', controller=None)
        tasks._save(directory, state)
        return tasks._public(state)
    monkeypatch.setattr(tasks, '_launch', launch)
    with pytest.raises(ValueError, match='one initial plan'):
        tasks.start_build(*owner, plan, reviewed_digest=plan['digest'], recover_draft=True,
                          source=source, generator='generate', repairs=[plan])
    start = tasks.start_build(*owner, plan, reviewed_digest=plan['digest'], recover_draft=True,
                              source=source, generator='generate')
    assert start['repair_count'] == 0 and 'stages' not in start['source']
    state = tasks._read(directory)
    state.update(status='needs_repair', stage_index=1)
    state['attempts'].append(dict(discarded=True, failed_job_id='bad', discard_job_id='closed',
        plan_digest=plan['digest'], diagnosis={'stage':'model_api.calls[0].create_brick'}))
    tasks._save(directory, state)
    report = tasks.resume_task(*owner)
    assert report['repair_context']['source_location']['candidate_lines'] == [2]
    assert report['repair_context']['failed_stage'] == plan['stages'][1]
    plan['stages'][1]['calls'][0]['args'][1] = '2*edge_mm/2'
    fix = prepare_build(plan['stages'], preview=plan['preview'])
    with pytest.raises(ValueError, match='different failure'):
        tasks.resume_task(*owner, repair=fix, repair_for='another', repair_note='new formula')
    with pytest.raises(ValueError, match='linked source'):
        tasks.resume_task(*owner, repair=fix, repair_for='bad', repair_note='new formula')
    source.write_text("def generate():\n    return dict(method='create_brick', xmax='2*edge_mm/2')\n")
    with pytest.raises(ValueError, match='diagnosis'):
        tasks.resume_task(*owner, repair=fix, repair_for='bad')
    assert tasks.task_status(*owner)['repair_count'] == 0
    result = tasks.resume_task(*owner, repair=fix, repair_for='bad', repair_note='new formula')
    assert result['repair_count'] == 1
    assert result['source']['sha256'] != start['source']['sha256']
    assert result['attempts'][0]['correction']['plan_digest'] == fix['digest']
