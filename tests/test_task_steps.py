"""Offline controller interruptions, original receipts and progress-based repairs."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from cst_automation.model_plan import prepare_build
from tpc_service.errors import ServiceError
from tpc_service.sessions import task_steps
from tpc_service.sessions.task_progress import draft_id, record_failure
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
    env = SimpleNamespace(state=state, owner=owner, manager=manager, submitted={}, stop_at=None, volume=8,
                          interrupt=None, side=2, failures=0, discard=True, applied=True,
                          preview=preview, snapshots=[], messages=[])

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
                if env.messages:
                    job['error'] = dict(message=env.messages.pop(0))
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
    run.messages = [f'Different failure {i}' for i in range(failure_count)]
    run.state['repairs'] = [run.repair(i) for i in range(1, 4)]
    report = run.advance()
    assert report['status'] == ('needs_repair' if failure_count == 4 else 'completed')
    assert len(report['attempts']) == min(failure_count + 1, 4)
    for attempt in report['attempts'][:failure_count]:
        assert attempt['discarded'] and attempt['environment'] == run.owner['environment']
        assert attempt['failed_job_id'] in attempt['jobs']


@pytest.mark.parametrize('case', ['unchanged', 'different_design', 'not_disposable'])
def test_validate_repair_queue_before_first_native_call(run, case):
    if case == 'unchanged':
        run.state['repairs'] = [run.state['plan']]
    elif case == 'different_design':
        stages = run.repair(1)['stages']
        stages[0]['calls'][1]['args'][1] = 4
        run.state['repairs'] = [prepare_build(stages, preview=run.preview)]
    else:
        run.state.update(recover_draft=False, repairs=[run.repair(1)])
    assert run.advance()['status'] == 'needs_review'
    assert not run.submitted


def test_repeated_error_stops_automatic_queue_and_survives_restart(run):
    run.failures = 2
    run.messages = ['Shape does not exist: tool', ' SHAPE  does not EXIST: tool\n']
    first, second, third = [run.repair(i) for i in range(1, 4)]
    run.state.update(repairs=[first, second, third])
    report = run.advance()
    assert report['status'] == 'needs_repair' and 'No progress' in report['reason']
    assert len(report['attempts']) == 2 and report['repairs'] == [first]
    failed = report['attempts'][-1]
    assert failed['discarded'] and not run.owner['projects']
    assert failed['progress']['repeated_attempt'] == 0
    assert failed['progress']['skipped_digests'] == [second['digest'], third['digest']]
    # Even losing the controller between the discard and final status saves
    # must leave no automatic retries in the journal.
    run.state.clear()
    run.state.update(run.snapshots[-2])
    submitted = list(run.submitted)
    assert run.advance()['status'] == 'needs_repair'
    assert list(run.submitted) == submitted
    run.state['repairs'].append(run.repair(4))
    with pytest.raises(ValueError, match='new diagnosis'):
        task_steps._validate(run.state)
    run.state['repair_notes'] = {run.state['repairs'][-1]['digest']: 'Correct the tool reference'}
    assert run.advance()['status'] == 'completed'


def test_dynamic_corrections_continue_past_tenth_failure_with_long_task_id(run):
    task_id = 'a' * 93
    run.state.update(task_id=task_id, repair_notes={})
    run.failures = 10
    for i in range(10):
        report = run.advance()
        assert report['status'] == 'needs_repair'
        assert report['attempts'][-1]['progress']['stalled'] == (i > 0)
        revision = run.repair(i + 1)
        run.state['repairs'].append(revision)
        run.state['repair_notes'][revision['digest']] = f'Check operand {i}'
    result = run.advance()
    assert result['status'] == 'completed' and len(result['attempts']) == 11
    assert len({a['project_id'] for a in result['attempts']}) == 11
    assert result['attempts'][9]['project_id'] == task_id + '-retry9'
    assert result['project_id'] == draft_id(task_id, 10) != draft_id('b' * 93, 10)
    assert len(result['project_id']) <= 100
    assert list(run.owner['projects']) == [result['project_id']]


def test_cycle_requires_distinct_analysis_and_never_replays_failed_plan(run):
    run.failures = 3
    run.messages = ['Error A', 'Error B', 'Error A']
    one, two, three = [run.repair(i) for i in range(1, 4)]
    run.state.update(repairs=[one, two], repair_notes={one['digest']: 'Create the tool first'})
    result = run.advance()
    assert result['status'] == 'needs_repair'
    assert result['attempts'][-1]['progress']['repeated_attempt'] == 0
    run.state['repairs'].append(one)
    with pytest.raises(ValueError, match='distinct correction'):
        task_steps._validate(run.state)
    run.state['repairs'][-1] = three
    for note in ('  ', ' CREATE   the tool FIRST '):
        run.state['repair_notes'][three['digest']] = note
        with pytest.raises(ValueError, match='new diagnosis'):
            task_steps._validate(run.state)
    assert not run.owner['projects']


def test_new_stage_and_return_to_earlier_failure(run):
    diagnostic = task_steps._diagnosis(dict(job_id='demo', error=dict(message='Error')))
    for stage in (1, 2, 1):
        run.state.update(stage_index=stage)
        run.state['attempts'].append(dict(diagnosis=diagnostic))
        record_failure(run.state)
    first, second, third = [a['progress'] for a in run.state['attempts']]
    assert not first['stalled'] and not second['stalled']
    assert third['stalled'] and third['regressed']


def test_legacy_discarded_receipt_can_accept_new_plan(run):
    run.failures = 1
    assert run.advance()['status'] == 'needs_repair'
    del run.state['attempts'][-1]['progress']
    run.state['repairs'].append(run.repair(1))
    assert run.advance()['status'] == 'completed'


def test_rejected_submission_pauses_and_resume_reuses_original_request(run):
    submit = run.manager.submit

    def reject(sid, key, request, operation, params):
        if operation == 'model_api':
            raise ServiceError('busy', 'Waiting for owner', stage='preflight', request_id=request,
                               operation=operation, submission_state='not_submitted')
        return submit(sid, key, request, operation, params)

    run.manager.submit = reject
    report = run.advance()
    assert report['status'] == 'paused' and not report['request_id'] and not report['job_id']
    error = report['attempts'][0]['submission_error']
    assert error['code'] == 'busy' and error['stage'] == 'preflight'
    assert len(run.submitted) == 1
    run.manager.submit = submit
    assert run.advance()['status'] == 'completed'
    assert error['request_id'] in run.submitted and len(run.submitted) == 5


@pytest.mark.parametrize('details', [
    dict(submission_state='unknown'), dict(submission_state='submitted'),
    dict(submission_state='not_submitted', request_id='other'),
    dict(submission_state='not_submitted', job_id='unexpected'),
])
def test_uncertain_submissions_keep_cursor_and_never_replay(run, details):
    def reject(*args):
        raise ServiceError('error', 'No confirmation', **details)

    run.manager.submit = reject
    report = run.advance()
    assert report['status'] == 'needs_review' and report['request_id']
    assert run.advance()['reason'] == 'Original submission receipt missing'


def test_preserve_recovery_failure_and_validation_messages(run):
    run.failures, run.discard = 1, False
    submit = run.manager.submit

    def failed(*args):
        job = submit(*args)
        if job['status'] == 'failed':
            job['recovery'].update(error='Window identity changed', discard_error=dict(code='busy'))
            messages = [dict(type='info', text='Created material'),
                        dict(type='ERROR', text='Shape does not exist: tool')]
            job['error'] = dict(message='Draft validation failed', details=dict(validation=dict(messages=messages)))
        return job

    run.manager.submit = failed
    report = run.advance()
    assert report['status'] == 'needs_review'
    attempt = report['attempts'][0]
    assert attempt['diagnosis']['stage'] == 'model.validate'
    assert attempt['diagnosis']['category'] == 'missing_shape'
    assert 'tool' in attempt['diagnosis']['message']
    assert attempt['recovery']['error'] == 'Window identity changed'
    assert attempt['recovery']['discard_error'] == dict(code='busy')
