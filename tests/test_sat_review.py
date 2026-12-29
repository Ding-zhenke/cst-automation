"""The SAT exception must fail closed without opening a new tab or replaying calls."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cst_automation.model_plan import prepare_build
from cst_solver import dialogs, environment
from tpc_service.sessions import idle, sat_review as review
from tpc_service.sessions.store import digest, write
from tpc_service.sessions.task_steps import _request


@pytest.fixture
def case(tmp_path, monkeypatch):
    source = tmp_path / 'part.sat'
    source.write_bytes(b'CAD')
    preview = tmp_path / 'review.png'
    preview.write_bytes(b'preview')
    path = tmp_path / 'test.cst'
    path.write_bytes(b'saved')
    saved = review.file_digest(path)
    stages = [
        dict(kind='parameters', calls=[dict(method='set_units'),
             dict(method='para', args=['gap', 1], kwargs=dict(expression='spacing (mm)'))]),
        dict(kind='geometry', calls=[dict(method='import_sat', args=[str(source)])],
             expect=dict(solids={'default:part': dict(volume=8)})),
        dict(kind='geometry', calls=[dict(method='rename_solid', args=['default:part', 'cube']),
             dict(method='change_component', args=['default:cube', 'Metal']),
             dict(method='change_material', args=['Metal:cube', 'PEC'])],
             expect=dict(solids={'Metal:cube': dict(material='PEC', volume=8)}))]
    plan = prepare_build(stages, preview=preview)
    env = dict(pid=9, started=11)
    owner = dict(worker=dict(pid=7), environment=env)
    record = dict(project_id='draft', path=str(path), build_origin_job_id='create',
                  saved=True, saved_digest=saved)
    request = 'build:draft:0:1:model'
    task = dict(task_id='draft', session_id=tmp_path.name, project_id='draft', path=str(path),
                status='running', step='model', stage_index=1, previous='check', build_owner=owner,
                job_id='import', request_id=request, plan=plan, saved_digest='old',
                reviewed_digest=plan['digest'], repairs=[],
                attempts=[dict(plan_digest=plan['digest'], project_id='draft', discarded=False,
                               jobs=['create', 'inspect', 'import'])])
    operation, params = _request(task, stages[1], tmp_path, plan)
    job = dict(operation=operation, params=params, session_id=tmp_path.name, sequence=4,
               job_id='import', request_id=request, operation_id=params['stage_id'], status='running',
               fingerprint=digest(dict(operation=operation, params=params)),
               build_attempt=dict(owner, origin='create', path=str(path), saved_digest='old'))
    before = dict(native_executed=True, errors=[], solids={'ref': dict(material='PEC', volume=8.)})
    previous = dict(session_id=tmp_path.name, operation='inspect', job_id='inspect', sequence=3,
                    status='succeeded', operation_id='check', params=dict(project_id='draft', native_readback=True),
                    result=dict(project=dict(record, saved_digest='old'), readback_verified=True, native_readback=before))
    checkpoint = dict(job_id='import', operation_id=job['operation_id'], fingerprint=job['fingerprint'],
                      project_id='draft', saved=True, saved_digest=saved, geometry_validation=dict(
                          rebuild_returned=True, rebuild_ok=True, messages=[], status='success',
                          message_summary=dict(error=0, warning=0)))
    write(tmp_path/'tasks/draft/task.json', task)
    write(tmp_path/'checkpoints/import.json', checkpoint)
    write(tmp_path/'jobs/inspect.json', previous)
    write(tmp_path/'jobs/import.json', job)
    result = dict(checkpoint, backend='cst', methods=['import_sat'], python_api_calls=1)
    state = dict(owner, session_id=tmp_path.name, status='ready', sequence=4, projects={'draft': record})
    handle = SimpleNamespace(filename=lambda: str(path))
    runtime = SimpleNamespace(folder=tmp_path, backend='cst', state=lambda: state,
                              app=SimpleNamespace(project=object(), cst_file=handle), handles={'draft': handle})
    common = dict(body='', buttons=[], read_errors=[], truncated=False, has_progress=False)
    window = dict(common, title='CST DESIGN ENVIRONMENT 2026', owner_class='Qt683QWindowIcon',
                  pid=9, owner_pid=9, hwnd=1, owner=2, process_creation_time='11', owner_creation_time='11',
                  process_identity=dict(pid=9, creation_time='11', status='known'), modal=True, visible=True,
                  is_dialog=True, classification='dialog', blocking=True, responding=True,
                  error_code='cst_dialog_unknown', text_readable=False, text_source='uia', text_view='raw',
                  read_attempts=[dict(common, view=v, status='read') for v in ('control', 'raw')])
    window['class'] = window['owner_class']
    final = dict(label='import', target_pid=9, attention_required=False, dialogs=[], state='clear')
    event = dict(final, state='blocked_by_dialog', attention_required=True, dialogs=[window], scope_confirmed=True)
    monitor = dialogs.DialogMonitor('import', timeout=None, pid=9, on_event=lambda e: None)
    for value in (event, event, final):
        monitor._publish(value)
    guard = SimpleNamespace(failure=None)
    monkeypatch.setattr(dialogs.DialogMonitor, '__enter__', lambda self: guard)
    monkeypatch.setattr(dialogs.DialogMonitor, '__exit__', lambda *args: None)
    monkeypatch.setattr(review, 'alive', lambda e: e == env)
    monkeypatch.setattr(review, 'process_identity', lambda pid: owner['worker'])
    monkeypatch.setattr(environment, 'environment_pid', lambda project: 9)
    monkeypatch.setattr(idle, 'observe', lambda *a: {'draft': 'em_idle'})
    data = dict(before, solids={**before['solids'], 'default:part': dict(material='default', volume=8.)})
    inspect = Mock(return_value=data)
    monkeypatch.setattr(review, 'inspect_native', inspect)
    return SimpleNamespace(run=lambda: review.review(runtime, job, result, monitor, final),
                           state=state, job=job, monitor=monitor, final=final, guard=guard, data=data,
                           window=monitor.failure['dialogs'][0], inspect=inspect, path=path, source=source,
                           previous=previous, result=result, task=task)


def test_verified_once_keeps_original_evidence(case):
    evidence = case.run()
    assert evidence['verified'] and evidence['failure_events'] == 1
    assert evidence['first_failure'] == case.monitor.failure and evidence['final_snapshot'] == case.final
    assert evidence['imported'] == {'default:part': dict(volume=8., material='default')}
    assert case.inspect.call_count == 1
    assert case.inspect.call_args.args[1] == dict(native_readback=True, project_id='draft')


@pytest.mark.parametrize('problem', ['button', 'body', 'read_error', 'owner', 'persistent', 'second',
                                     'scope', 'queue', 'changed', 'cad', 'sequence', 'worker', 'checkpoint',
                                     'partial', 'error', 'cursor', 'other_method', 'stopped', 'review'])
def test_refuse_before_native_read(case, problem, tmp_path):
    if problem == 'button':
        case.window['buttons'] = ['OK']
    elif problem == 'body':
        case.window['read_attempts'][0]['body'] = 'History Error'
    elif problem == 'read_error':
        case.window['read_errors'] = ['timeout']
    elif problem == 'owner':
        case.window['owner_creation_time'] = '12'
    elif problem == 'persistent':
        case.final.update(case.monitor.failure)
    elif problem == 'second':
        case.monitor._publish(dict(state='monitor_error'))
        case.monitor._publish(case.final)
    elif problem == 'scope':
        case.final['target_pid'] = 99
    elif problem == 'queue':
        write(tmp_path/'jobs/other.json', dict(job_id='other', status='queued'))
    elif problem == 'changed':
        case.path.write_bytes(b'drift')
    elif problem == 'cad':
        case.source.write_bytes(b'drift')
    elif problem == 'sequence':
        case.state['sequence'] += 1
    elif problem == 'worker':
        case.state['worker'] = dict(pid=22)
    elif problem == 'checkpoint':
        case.result['saved_digest'] = 'changed'
    elif problem == 'partial':
        case.previous['params']['solid_names'] = ['ref']
        write(tmp_path/'jobs/inspect.json', case.previous)
    elif problem == 'error':
        case.result['geometry_validation']['messages'] = ['failed']
        write(tmp_path/'checkpoints/import.json', {k: v for k, v in case.result.items()
              if k not in ('backend', 'methods', 'python_api_calls')})
    elif problem == 'cursor':
        write(tmp_path/'tasks/draft/task.json', dict(case.task, step='inspect'))
    elif problem == 'review':
        write(tmp_path/'tasks/draft/task.json', dict(case.task, reviewed_digest='changed'))
    elif problem == 'other_method':
        case.job['params']['calls'][0]['method'] = 'import_step'
    elif problem == 'stopped':
        case.state['status'] = 'needs_reconcile'
    with pytest.raises(ValueError):
        case.run()
    case.inspect.assert_not_called()


@pytest.mark.parametrize('problem', ['missing', 'extra', 'previous', 'volume', 'material', 'read_error',
                                     'dialog', 'race'])
def test_refuse_incomplete_or_changed_readback(case, problem):
    solids = case.data['solids']
    if problem == 'missing':
        solids.pop('default:part')
    elif problem == 'extra':
        solids['copy'] = solids['default:part']
    elif problem == 'previous':
        solids['ref']['material'] = 'Vacuum'
    elif problem == 'volume':
        solids['default:part']['volume'] = 7
    elif problem == 'material':
        solids['default:part']['material'] = ''
    elif problem == 'read_error':
        case.data['errors'] = ['failed']
    elif problem == 'dialog':
        case.guard.failure = dict(state='monitor_error')
    elif problem == 'race':
        def changed(*args):
            case.path.write_bytes(b'changed')
            return case.data
        case.inspect.side_effect = changed
    with pytest.raises(ValueError):
        case.run()
    assert case.inspect.call_count == 1


def test_no_unchecked_placeholder_or_incorrect_expected_material():
    with pytest.raises(ValueError):
        review._check_assignments({'component:part'}, dict(calls=[]))
    with pytest.raises(ValueError):
        review._delta(dict(calls=[], expect=dict(solids={'cube': dict(material='PEC', volume=8)})),
                      {}, dict(native_executed=True, errors=[], solids={'cube': dict(material='Vacuum', volume=8)}), 'sha')
