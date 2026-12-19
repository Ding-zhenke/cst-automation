"""Exercise reviewed staging, original receipt handling and bounded corrections."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from cst_automation.model_plan import prepare_build
from cst_automation.discovery import describe_api
from tpc_service.sessions import build_runner as runner
from tpc_service.sessions.validation import validate


@pytest.fixture
def plan(tmp_path):
    preview = tmp_path / 'board.svg'
    preview.write_text('<svg><rect width="2" height="2"/></svg>')
    stages = [
        dict(kind='parameters', calls=[dict(method='set_units')] + [
            dict(method='para', args=[name, value], kwargs=dict(expression=desc))
            for name, value, desc in [('side', 2, 'edge (mm)'), ('fmin', 0, 'low (GHz)'),
                                      ('fmax', 10, 'high (GHz)')]]),
        dict(kind='geometry', calls=[dict(method='create_brick', args=[0, 'side'] * 3 + ['cube'])],
             expect=dict(solids={'component1:cube': dict(material='PEC', volume=8)})),
        dict(kind='settings', calls=[dict(method='set_frequency_range', args=['fmin', 'fmax'])])]
    return prepare_build(stages, preview=preview)


@pytest.mark.parametrize('mode', ['swap', 'literal', 'typo', 'material', 'band', 'check', 'description'])
def test_reject_before_submission(plan, mode):
    stages = plan['stages']
    args = stages[1]['calls'][0]['args']
    if mode == 'swap':
        stages.reverse()
    elif mode == 'material':
        stages[1]['calls'][0]['kwargs'] = {'material': 'Missing'}
    elif mode == 'band':
        stages[-1]['calls'][0]['args'] = [0, 10]
    elif mode == 'typo':
        args[1] = 'sied'
    elif mode == 'literal':
        args[1] = 2
    elif mode == 'description':
        stages[0]['calls'][1]['kwargs'] = {}
    else:
        del stages[1]['expect']
    with pytest.raises(ValueError):
        prepare_build(stages, preview=plan['preview'])


def test_reject_inverted_numeric_band(plan):
    plan['stages'][0]['calls'][2]['args'][1] = 11
    with pytest.raises(ValueError, match='fmin < fmax'):
        prepare_build(plan['stages'], preview=plan['preview'])


def test_exception_scoped_to_one_field(plan):
    stages = plan['stages']
    stages[1]['calls'][0]['args'][1] = 2
    stages[1]['fixed'] = {'0.xmax': 'Mechanical datum'}
    assert prepare_build(stages, preview=plan['preview'])['digest'] != plan['digest']


@pytest.fixture
def manager(tmp_path, monkeypatch):
    state = dict(status='ready', projects={}, worker_capabilities=[runner.RELEASE],
                 worker={'pid': 2}, environment={'pid': 3})
    monkeypatch.setattr(runner, 'alive', lambda identity: True)
    fake = SimpleNamespace(_folder=lambda sid: tmp_path, _state=lambda *_: state,
                           calls=[], jobs={}, fail=False, volume=8)

    def submit(sid, key, req, op, params):
        validate(op, params)
        pid = params['project_id']
        fake.calls.append((pid, op))
        if params.get('depends_on'):
            assert params['depends_on'] == [list(fake.jobs.values())[-1]['operation_id']]
        project = state['projects'].setdefault(pid, dict(path=pid+'.cst', saved_digest='file'))
        if op == 'create_project':
            result = dict(project=project)
        elif op == 'model_api':
            result = dict(saved=True, saved_digest='file',
                          geometry_validation=dict(rebuild_ok=True, rebuild_returned=True))
        elif op == 'inspect':
            result = dict(readback_verified=True, project=project, native_readback=dict(
                native_executed=True, parameters={k: dict(value=v) for k,v in
                [('side', 2), ('fmin', 0), ('fmax', 10)]},
                solids={'component1:cube': dict(volume=fake.volume, material='PEC')}))
        else:
            assert op == 'close_project' and params['release_if_empty']
            result = dict(environment_closed=True)
        job = dict(job_id=req, request_id=req, operation=op, operation_id=params.get('stage_id', req),
                   params=params, result=result, status='succeeded')
        fake.jobs[req] = job
        return job

    def wait(manager, sid, key, jid, **options):
        job = fake.jobs[jid]
        if fake.fail and jid == 'p-s1-geometry':
            assert options['recover_draft']
            return dict(job, status='failed', recovery=dict(discarded=fake.fail == 'discarded'),
                        build_attempt={k: state[k] for k in ('worker', 'environment')})
        return job

    fake.submit = submit
    monkeypatch.setattr(runner, 'wait_build_job', wait)
    return fake


def run(manager, plan, **options):
    return runner.run_build(manager, 'sid', 'key', 'p', plan,
                            reviewed_digest=plan['digest'], **options)


def test_prevent_reusing_changed_preview(plan, manager):
    from pathlib import Path
    Path(plan['preview']).write_text('replaced')
    with pytest.raises(ValueError, match='review'):
        run(manager, plan)
    assert not manager.calls


def test_readbacks_before_settings(plan, manager):
    assert run(manager, plan)['completed']
    assert [op for pid, op in manager.calls] == [
        'create_project', 'model_api', 'inspect', 'model_api', 'inspect', 'model_api']


def test_wrong_native_volume_stops_next_stage(plan, manager):
    manager.volume = 7
    result = run(manager, plan)
    assert not result['completed'] and 'volume' in result['reason']
    assert manager.calls[-1][1] == 'inspect'


def test_repair_after_confirmed_discard_only(plan, manager):
    manager.fail = 'discarded'
    stages = deepcopy(plan['stages'])
    stages[1]['calls'][0]['method'] = 'square'
    corrected = prepare_build(stages, preview=plan['preview'])
    result = run(manager, plan, recover_draft=True, repair=lambda job: (corrected, corrected['digest']))
    assert result['completed'] and result['project_id'] == 'p-retry'
    assert len(result['attempts']) == 2 and not result['solver_started']


@pytest.mark.parametrize('change', ['environment', 'material', 'settings'])
def test_repair_preserves_owner_and_design(plan, manager, change):
    manager.fail = 'discarded'
    stages = deepcopy(plan['stages'])
    stages[1]['calls'][0]['method'] = 'square'
    if change == 'material':
        stages[1]['calls'][0]['kwargs'] = {'material': 'Vacuum'}
    if change == 'settings':
        stages.pop()
    corrected = prepare_build(stages, preview=plan['preview'])

    def repair(job):
        if change == 'environment':
            manager._state()['environment'] = {'pid': 4}
        return corrected, corrected['digest']

    with pytest.raises(ValueError):
        run(manager, plan, recover_draft=True, repair=repair)
    assert sum(op == 'create_project' for _, op in manager.calls) == 1


@pytest.mark.parametrize('failure', ['unknown', 'discarded'])
def test_stop_without_duplicate_build(plan, manager, failure):
    manager.fail = failure
    result = run(manager, plan, recover_draft=True)
    assert not result['completed']
    assert sum(op == 'create_project' for _, op in manager.calls) == 1
    assert (manager.calls[-1][1] == 'close_project') == (failure == 'discarded')


@pytest.mark.parametrize('query', ['参数化建模', '场路联合', '无人值守', '多边形'])
def test_find_entrypoints(query):
    data = describe_api(query)
    assert set(data['scenarios'][0]['entrypoints']) <= {m['import_path'] for m in data['matches']}
    for match in data['matches']:
        assert match['metadata_status'] == 'curated'
        assert match['minimal_example'] and match['action_class'] and match['worker_requirement']
