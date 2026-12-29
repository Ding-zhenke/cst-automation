"""One bounded observation after a returned SAT import, on the original SDK thread."""
import os

from cst_automation.model_plan import _bound, _compare
from .build_runner import _verify
from .inspection import inspect_native
from .native import file_digest
from .project_lifecycle import path_key
from .store import alive, digest, identifier, process_identity, read

CAPABILITY = 'sat-transient-review-v1'


def single_import(job):
    calls = (job.get('params') or {}).get('calls')
    return (job.get('operation') == 'model_api' and isinstance(calls, list) and len(calls) == 1
            and isinstance(calls[0], dict) and calls[0].get('method') == 'import_sat')


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _blank(first, final, job_id, env):
    pid, started = env['pid'], str(env['started'])
    _require(first['state'] == 'blocked_by_dialog' and first['scope_confirmed'] is True
             and first['attention_required'] is True and not first.get('actions')
             and first['label'] == final['label'] == job_id and first['target_pid'] == final['target_pid'] == pid
             and final['state'] == 'clear' and final['attention_required'] is False and final['dialogs'] == [],
             'Unclear monitor scope or final snapshot')
    window, = first['dialogs']
    _require(window['class'] == window['owner_class'] == 'Qt683QWindowIcon'
             and window['process_identity'] == dict(pid=pid, creation_time=started, status='known')
             and window['is_dialog'] is True and window['classification'] == 'dialog'
             and window['title'] == 'CST DESIGN ENVIRONMENT 2026'
             and window['pid'] == window['owner_pid'] == pid and window['hwnd'] > 0 and window['owner'] > 0
             and window['process_creation_time'] == window['owner_creation_time'] == started
             and window['error_code'] == 'cst_dialog_unknown' and window['responding'] is True
             and window['visible'] is True and window['modal'] is True and window['blocking'] is True
             and window['text_readable'] is False and window['text_source'] == 'uia'
             and window['text_view'] == 'raw', 'Unexpected dialog identity or type')
    attempts = window['read_attempts']
    _require([a['view'] for a in attempts] == ['control', 'raw']
             and all(a['status'] == 'read' for a in attempts)
             and all(a['body'] == '' and a['buttons'] == [] and a['read_errors'] == []
                     and a['truncated'] is False and a['has_progress'] is False for a in [window, *attempts]),
             'Unreadable scan, content, buttons or progress')


def _baseline(runtime, job, result):
    from .task_steps import _request, _validate
    folder = runtime.folder
    request = job['request_id']
    prefix, task_id, attempt, index, step = request.split(':')
    task = read(folder / 'tasks' / identifier(task_id) / 'task.json')
    _require(prefix == 'build' and task['task_id'] == task_id and step == task['step'] == 'model'
             and task['request_id'] == request and task['session_id'] == job['session_id'] == folder.name
             and task['job_id'] in (None, job['job_id']) and task['status'] in ('running', 'stopping')
             and int(index) == task['stage_index'] and int(attempt) == len(task['attempts']) - 1,
             'No matching live task cursor')
    current = task['attempts'][-1]
    plan = task['repairs'][int(attempt)-1] if int(attempt) else task['plan']
    _validate(task)
    _require(current['plan_digest'] == plan['digest'] and current['project_id'] == task['project_id']
             and not current['discarded'], 'Attempt no longer matches the reviewed plan')
    stage = plan['stages'][int(index)]
    _require(stage['kind'] == 'geometry' and stage.get('expect', {}).get('solids')
             and not stage.get('unverified') and not stage.get('inspect', {}).get('discrete_port_ids')
             and _request(task, stage, folder, plan) == (job['operation'], job['params'])
             and job['operation_id'] == job['params']['stage_id']
             and job['fingerprint'] == digest(dict(operation=job['operation'], params=job['params'])),
             'Import stage or its reviewed inputs changed')
    cp = read(folder / 'checkpoints' / (identifier(job['job_id']) + '.json'))
    validation = cp['geometry_validation']
    _require(all(cp[k] == job[k] for k in ('job_id', 'operation_id', 'fingerprint'))
             and all(result[k] == v for k, v in cp.items()) and result['backend'] == 'cst'
             and result['methods'] == ['import_sat'] and result['python_api_calls'] == 1 and cp['saved'] is True
             and cp['project_id'] == task['project_id'] == job['params']['project_id']
             and validation['rebuild_returned'] is True and validation['rebuild_ok'] is True
             and validation['status'] == 'success' and validation['messages'] == []
             and not any(validation['message_summary'].values()), 'Import checkpoint not clean')
    previous_ids = current['jobs']
    previous_id = previous_ids[-2] if previous_ids[-1] == job['job_id'] else previous_ids[-1]
    previous = read(folder / 'jobs' / (identifier(previous_id) + '.json'))
    old = previous['result']
    build = job['build_attempt']
    _require(previous['session_id'] == task['session_id'] and previous['job_id'] == previous_id
             and previous['params']['native_readback'] is True
             and previous['sequence'] + 1 == job['sequence'] and previous['operation'] == 'inspect'
             and previous['status'] == 'succeeded' and previous['operation_id'] == task['previous']
             and previous['params']['project_id'] == old['project']['project_id'] == task['project_id']
             and 'solid_names' not in previous['params'] and old['readback_verified'] is True
             and old['native_readback']['native_executed'] is True and old['native_readback']['errors'] == []
             and old['project']['saved_digest'] == task['saved_digest'] == build['saved_digest']
             and old['project']['path'] == task['path'] == build['path']
             and old['project']['build_origin_job_id'] == build['origin'] == previous_ids[0]
             and task['build_owner'] == {k: build[k] for k in ('worker', 'environment')},
             'Missing complete pre-import snapshot or uncertain ownership')
    solids = old['native_readback']['solids']
    deferred = {name for name, fields in stage['expect']['solids'].items()
                if name not in solids and 'material' not in fields}
    if deferred:
        _require(int(index) + 1 < len(plan['stages']), 'No stage to assign temporary CAD materials')
        _check_assignments(deferred, plan['stages'][int(index) + 1])
    return stage, solids


def _check_assignments(deferred, following):
    """CAD placeholders are allowed only before reviewed material assignments."""
    targets = set(deferred)
    assignments = {}
    for call in following['calls']:
        method = call['method']
        if method not in ('rename_solid', 'change_component', 'change_material'):
            continue
        args = _bound(call)
        name = args.get('old', args.get('model'))
        if name not in targets:
            continue
        if method == 'change_material':
            assignments[name] = args['material']
        else:
            component, _, local = name.rpartition(':')
            targets.remove(name)
            targets.add(args.get('component', component) + ':' + args.get('new', local))
    expected = following.get('expect', {}).get('solids', {})
    _require(len(targets) == len(deferred) and all(
        assignments.get(n) and assignments[n] == expected.get(n, {}).get('material') for n in targets),
        'Missing verified assignment for temporary CAD material')


def _owned(runtime, job, result):
    from .idle import observe
    from cst_solver.environment import environment_pid
    state = runtime.state()
    build = job['build_attempt']
    pid = result['project_id']
    record = state['projects'][pid]
    _require(state['status'] == 'ready' and not any(state.get(k) for k in (
        'uncertain_jobs', 'launch_intent', 'worker_upgrade', 'close_requested'))
        and state['session_id'] == job['session_id'] and state['sequence'] == job['sequence']
        and state['worker'] == build['worker'] == process_identity(os.getpid())
        and state['environment'] == build['environment'] and alive(state['environment'])
        and record['saved'] is True and not record.get('tab_closed') and not record.get('workflow')
        and record['build_origin_job_id'] == build['origin'] and record['path'] == build['path']
        and record['saved_digest'] == result['saved_digest'] == file_digest(record['path']),
        'Worker, queue or saved baseline changed')
    for path in (runtime.folder / 'jobs').glob('*.json'):
        other = read(path)
        if other['job_id'] != job['job_id']:
            _require(other['status'] not in ('queued', 'running', 'needs_reconcile'), 'Other work pending')
    app = runtime.app
    _require(app is not None and environment_pid(app.project) == state['environment']['pid']
             and app.cst_file is runtime.handles[pid]
             and path_key(app.cst_file.filename()) == path_key(record['path']),
             'Original open handle required')
    _require(observe(runtime, state).get(pid) == 'em_idle', 'Original tab is not idle')


def _delta(stage, old, data, saved):
    _verify(stage, dict(readback_verified=True, project=dict(saved_digest=saved), native_readback=data), saved)
    new = data['solids']
    expected = stage['expect']['solids']
    added = expected.keys() - old.keys()
    _require(data['errors'] == [] and added and new.keys() == old.keys() | added,
             'Missing, extra or repeated imported solids')
    if old:
        _compare(old, new)
    _require(all('volume' in expected[n] and new[n]['volume'] > 0
                 and new[n]['material'].strip() not in ('', 'None') for n in added),
             'Missing volume expectation or native material')
    return {name: new[name] for name in sorted(added)}


def review(runtime, job, result, monitor, final):
    """Called only after execute returned and the original monitor stopped."""
    from cst_solver.dialogs import DialogMonitor
    _require(runtime.backend == 'cst' and single_import(job) and monitor.failure_events == 1,
             'Not an isolated SAT monitor event')
    env = job['build_attempt']['environment']
    _blank(monitor.failure, final, job['job_id'], env)
    stage, old = _baseline(runtime, job, result)
    params = dict(stage.get('inspect', {}), project_id=result['project_id'], native_readback=True)
    params.pop('solid_names', None)
    with DialogMonitor(job['job_id'] + ':sat-review', timeout=None, pid=env['pid']) as guard:
        _owned(runtime, job, result)
        data = inspect_native(runtime.app, params)
        imported = _delta(stage, old, data, result['saved_digest'])
        _owned(runtime, job, result)
    _require(guard.failure is None, 'Dialog or scanner failure during inspection')
    return dict(verified=True, saved_digest=result['saved_digest'], previous_count=len(old),
                imported=imported, first_failure=monitor.failure, final_snapshot=final,
                failure_events=monitor.failure_events, message_read_status='not_read_preserve_queue')
