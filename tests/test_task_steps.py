"""Offline controller interruptions, original receipts and bounded repairs."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from cst_automation.model_plan import prepare_build
from tpc_service.sessions import task_steps
from tpc_service.sessions.validation import validate


@pytest.fixture
def run(tmp_path, monkeypatch):
    preview = tmp_path / 'block.svg'
    preview.write_text('<svg><rect width="2" height="2"/></svg>')
    stages = [
        dict(kind='parameters', calls=[dict(method='set_units'),
            dict(method='para', args=['side', 2], kwargs={'expression': 'edge mm'})]),
        dict(kind='geometry', calls=[dict(method='create_brick', args=[0, 'side'] * 3 + ['cube'])],
             expect=dict(solids={'component1:cube': dict(volume=8)})),
    ]
    plan = prepare_build(stages, preview=preview)
    state = dict(status='queued', task_id='unit', reviewed_digest=plan['digest'], plan=plan,
                 recover_draft=True, attempts=[], repairs=[])
    owner = dict(worker=dict(pid=2), environment=dict(pid=3), status='ready', projects={})
    monkeypatch.setattr(task_steps, 'alive', lambda ident: ident is not None)
    manager = SimpleNamespace(backend='cst', _state=lambda *_: owner, _folder=lambda _: tmp_path)
    env = SimpleNamespace(state=state, owner=owner, submitted={}, stop_at=None, volume=8,
                          interrupt=None, side=2, failures=0, discard=True, applied=True,
                          preview=preview, snapshots=[])

    def submit(sid, key, request, op, params):
        validate(op, params)
        assert request not in env.submitted
        assert op in ('create_project', 'model_api', 'inspect', 'set_parameters')
        project = params['project_id']
        jid = f'job_{len(env.submitted)}'
        job = dict(job_id=jid, request_id=request, operation=op, operation_id=params.get('stage_id', request),
                   params=params, status='succeeded', session_id=sid, recovery=dict(discarded=False))
        result = dict(backend='cst')
        if op == 'create_project':
            assert not owner['projects']
            record = dict(path=project + '.cst', project_id=project, saved=True,
                          saved_digest=jid, build_origin_job_id=jid)
            owner['projects'][project] = record
            result.update(saved=True, project=deepcopy(record))
        else:
            record = owner['projects'][project]
            assert params['depends_on'] == [list(env.submitted.values())[-1]['operation_id']]
            if op == 'inspect':
                result.update(project=deepcopy(record), readback_verified=True,
                              native_readback=dict(native_executed=True,
                                  parameters=dict(side=dict(value=env.side, expression=str(env.side))),
                                  solids={'component1:cube': dict(volume=env.volume)}))
            elif (env.failures and op == 'model_api'
                  and params['calls'][0]['method'] == 'create_brick'):
                env.failures -= 1
                job.update(status='failed', recovery=dict(discarded=env.discard, action='review_required',
                                                         discard_job_id='discard-' + jid))
                if env.discard:
                    owner['projects'].pop(project)
            else:
                if op == 'set_parameters':
                    assert params['values'] == {'side': 2} and params['expressions'] == {'side': 'edge mm'}
                    if env.applied:
                        env.side = 2
                record.update(saved_digest=jid)
                result.update(saved=True, saved_digest=jid,
                              geometry_validation=dict(rebuild_ok=True, rebuild_returned=True))
        job['result'] = result
        env.submitted[request] = job
        if env.interrupt == len(env.submitted):
            raise KeyboardInterrupt()
        return job

    manager.submit = submit
    manager.request_status = lambda sid, key, req: dict(job=env.submitted.get(req))

    def wait(manager, sid, key, jid, **opts):
        job, = [j for j in env.submitted.values() if j['job_id'] == jid]
        assert opts['recover_draft'] == (job['operation'] == 'model_api' and state['recover_draft'])
        return job

    monkeypatch.setattr(task_steps, 'wait_build_job', wait)

    def correction(i):
        changed = deepcopy(stages)
        changed[1]['calls'][0]['args'][1] = f'side*{i}/{i}'
        return prepare_build(changed, preview=preview)

    env.repair = correction
    env.advance = lambda: task_steps.advance(manager, 'sid', 'key', state, lambda: env.snapshots.append(
        deepcopy(state)), lambda: len(env.submitted) == env.stop_at)
    return env


@pytest.mark.parametrize('index', range(1, 6))
def test_controller_exit_between_queue_acceptance_and_receipt_save(run, index):
    run.interrupt = index
    with pytest.raises(KeyboardInterrupt):
        run.advance()
    run.state.clear()
    run.state.update(run.snapshots[-1])
    assert run.state['request_id'] in run.submitted
    done = run.advance()
    assert done['status'] == 'completed' and done['native_verified'] and not done['solver_started']
    assert done['attempts'][0]['jobs'] == [f'job_{i}' for i in range(5)]
    assert run.advance()['status'] == 'completed' and len(run.submitted) == 5


@pytest.mark.parametrize('reason', ['lost', 'uncertain'])
def test_worker_loss_preserves_pending_job_and_never_starts_new_worker(run, reason):
    run.interrupt = 4
    with pytest.raises(KeyboardInterrupt):
        run.advance()
    request = run.state['request_id']
    job = run.submitted[request]
    job['status'] = 'running'
    if reason == 'lost':
        run.owner['worker'] = None
    else:
        run.owner['uncertain_jobs'] = [job['job_id']]
    report = run.advance()
    assert report['status'] == 'needs_review' and len(run.submitted) == 4
    assert report['job_id'] == job['job_id'] and report['request_id'] == request
    # Only a completed original receipt and restored ownership permit progression.
    run.owner.update(worker=dict(pid=2), uncertain_jobs=[])
    job['status'] = 'succeeded'
    assert run.advance()['status'] == 'completed' and len(run.submitted) == 5


@pytest.mark.parametrize('case', ['missing_journal', 'different_request', 'different_owner',
                                  'changed_source', 'changed_baseline', 'normal'])
def test_resume_checks_original_baseline_and_pending_identity(run, case):
    if case in ('missing_journal', 'different_request'):
        run.interrupt = 3
        with pytest.raises(KeyboardInterrupt):
            run.advance()
        request = run.state['request_id']
        if case == 'missing_journal':
            del run.submitted[request]
        else:
            run.submitted[request]['operation'] = 'model_api'
    else:
        run.stop_at = 3
        assert run.advance()['status'] == 'paused'
        run.stop_at = None
        if case == 'different_owner':
            run.owner['environment'] = {'pid': 15}
        if case == 'changed_source':
            run.preview.write_text('changed')
        if case == 'changed_baseline':
            run.owner['projects']['unit']['saved_digest'] = 'other'
    before = list(run.submitted)
    if case == 'normal':
        assert run.advance()['status'] == 'completed' and len(run.submitted) == 5
    else:
        assert run.advance()['status'] == 'needs_review'
        assert list(run.submitted) == before


@pytest.mark.parametrize('applied', [True, False])
def test_correct_one_wrong_parameter_in_place_once(run, applied):
    run.applied, run.side = applied, 3
    report = run.advance()
    assert report['status'] == ('completed' if applied else 'needs_review')
    assert len(report['attempts']) == 1
    assert report['attempts'][0]['parameter_repair'] == ['side']
    assert sum(j['operation'] == 'set_parameters' for j in run.submitted.values()) == 1
    assert len(run.submitted) == (7 if applied else 5)


def test_volume_mismatch_does_not_trigger_rebuild(run):
    run.volume = 10
    report = run.advance()
    assert report['status'] == 'needs_review' and 'volume' in report['reason']
    assert report['mismatched_readback'] == report['job_id']
    assert len(report['attempts']) == 1


@pytest.mark.parametrize('discard', [True, False])
def test_resume_with_later_repair_requires_confirmed_discard(run, discard):
    run.failures, run.discard = 1, discard
    report = run.advance()
    assert report['status'] == ('needs_repair' if discard else 'needs_review')
    run.state['repairs'].append(run.repair(1))
    if discard:
        assert run.advance()['status'] == 'completed'
        assert list(run.owner['projects']) == ['unit-retry1']
    else:
        assert run.advance()['status'] == 'needs_review'
        assert len(report['attempts']) == 1


@pytest.mark.parametrize('failure_count', [1, 3, 4])
def test_discard_and_retry_with_same_environment(run, failure_count):
    run.failures = failure_count
    run.state['repairs'] = [run.repair(i) for i in range(1, 4)]
    report = run.advance()
    assert report['status'] == ('failed' if failure_count == 4 else 'completed')
    assert len(report['attempts']) == min(failure_count + 1, 4)
    for attempt in report['attempts'][:failure_count]:
        assert attempt['discarded'] and attempt['environment'] == run.owner['environment']
        assert attempt['failed_job_id'] in attempt['jobs']


@pytest.mark.parametrize('case', ['unchanged', 'different_design', 'too_many'])
def test_validate_repair_queue_before_first_native_call(run, case):
    if case == 'unchanged':
        run.state['repairs'] = [run.state['plan']]
    elif case == 'different_design':
        stages = run.repair(1)['stages']
        stages[0]['calls'][1]['args'][1] = 4
        run.state['repairs'] = [prepare_build(stages, preview=run.preview)]
    else:
        run.state['repairs'] = [run.repair(i) for i in range(1, 5)]
    assert run.advance()['status'] == 'needs_review'
    assert not run.submitted
