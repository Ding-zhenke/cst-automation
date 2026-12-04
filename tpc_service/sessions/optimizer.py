"""Native 3D optimization on the owning worker and registered project."""

from pathlib import Path

from cst_solver.run_contract import JsonlSink, RunContract, cst_result_probe, run_log_path
from cst_solver.run_status import _log_tail, _observe
from cst_solver.simulation.optimizer import optimizer_code
from tpc_service.errors import ServiceError
from .diagnostics import mark_stage
from .native import file_digest
from .store import alive, identifier, read, write


CONFIGURE = 'configure_optimizer'
MODE = 'native_optimizer'
CAPABILITY = 'native-3d-optimizer-v1'
CONFIG_KEYS = {'parameters', 'goals', 'max_evaluations', 'domain_accuracy'}


def requested(operation, params):
    return operation == CONFIGURE or (operation == 'solve' and params.get('mode') == MODE)


def _settings(params):
    return {key: params[key] for key in CONFIG_KEYS if key in params}


def validate(operation, params):
    common = {'project_id', 'depends_on'}
    try:
        if operation == CONFIGURE:
            if set(params) - (common | CONFIG_KEYS):
                raise ValueError('Unsupported Optimizer configuration field')
            optimizer_code(**_settings(params))
        else:
            if set(params) - (common | {'mode', 'config_job_id', 'note'}):
                raise ValueError('Unsupported Optimizer launch field')
            identifier(params.get('config_job_id'))
            if not isinstance(params.get('note', ''), str):
                raise ValueError('Optimizer launch note must be text')
    except (TypeError, ValueError) as exc:
        raise ServiceError('invalid_session_argument', str(exc)) from exc


def preflight(folder, state, backend, operation, params):
    if backend != 'cst':
        raise ServiceError('offline_solver_unavailable', 'Optimizer requires a native owning worker')
    if not alive(state.get('worker')) or CAPABILITY not in state.get('worker_capabilities', []):
        raise ServiceError('workflow_worker_upgrade_required', 'Optimizer requires the compatible owning worker')
    project = state.get('projects', {}).get(params['project_id'])
    if not project or project.get('tab_closed') or not project.get('saved_digest'):
        raise ServiceError('project_not_registered', 'Optimizer requires an open, saved 3D project')
    from .workflow import marker
    if project.get('workflow') or marker(project['path']).exists():
        raise ServiceError('workflow_route_unsupported', 'Optimizer requires a standalone owning project route')
    if project.get('project_type', 'MWS') != 'MWS':
        raise ServiceError('invalid_session_argument', 'Optimizer requires a 3D MWS project')
    if operation == CONFIGURE:
        return None
    receipt = read(folder / 'jobs' / (identifier(params['config_job_id']) + '.json')) or {}
    outcome = receipt.get('result') or {}
    digest = project['saved_digest']
    if (receipt.get('status') != 'succeeded' or receipt.get('operation') != CONFIGURE
            or receipt.get('params', {}).get('project_id') != params['project_id']
            or outcome.get('saved_digest') != digest or file_digest(project['path']) != digest):
        raise ServiceError('session_dependency_incomplete',
                           'Optimizer launch requires its successful configuration job at the current saved digest')
    return receipt


def _positive_ids(path):
    probe = cst_result_probe(path)
    if 'run_ids' not in probe or probe.get('error'):
        raise ServiceError('session_optimizer_results_unverified', '3D Run IDs unavailable', result_probe=probe)
    return {i for i in probe['run_ids'] if i > 0}


def _run_ids(before, after):
    return dict(run_ids_before=sorted(before), run_ids_after=sorted(after),
                new_run_ids=sorted(after - before), missing_run_ids=sorted(before - after))


def execute(runtime, job, app, project):
    operation, params = job['operation'], job['params']
    path, project_id = project['path'], params['project_id']
    mark_stage(runtime, 'optimizer.preflight_native')
    if (Path(app.cst_file.filename()).resolve() != Path(path).resolve()
            or app.cst_file.model3d.is_solver_running(timeout=5) is not False):
        raise ServiceError('session_optimizer_not_idle', 'Verify project identity and native solver idle state')
    before = _positive_ids(path)
    if operation == CONFIGURE:
        mark_stage(runtime, 'optimizer.configure')
        outcome = app.configure_optimizer(**_settings(params))
        saved = runtime.save(app, project_id)
        outcome.update(_run_ids(before, _positive_ids(path)))
        if outcome['missing_run_ids']:
            raise ServiceError('session_optimizer_results_unverified', 'Saved configuration lost prior Run IDs',
                               outcome=outcome)
    else:
        receipt = preflight(runtime.folder, runtime.state(), runtime.backend, operation, params)
        log_before = _observe(lambda: _log_tail(path))
        mark_stage(runtime, 'optimizer.start')
        contract = RunContract(path, sink=JsonlSink(run_log_path(path)), tag='setup.start_optimizer')
        outcome = contract.run_and_record(
            lambda: app.start_optimizer(parameters=receipt['params']['parameters']),
            note=params.get('note', ''), read_messages=app.get_messages,
            read_prior_messages=app.get_messages, message_source='sdk_pending_queue',
        )
        outcome.update(config_job_id=receipt['job_id'],
                       native_model_log_before=log_before, native_model_log=_observe(lambda: _log_tail(path)))
        if (outcome.get('execution_returned') is not True
                or app.cst_file.model3d.is_solver_running(timeout=5) is not False):
            raise ServiceError('session_optimizer_unverified', 'Native Optimizer return or idle state requires review',
                               outcome=outcome)
        saved = runtime.save(app, project_id)
        outcome.update(_run_ids(before, _positive_ids(path)))
        if outcome['status'] != 'succeeded' or outcome['missing_run_ids'] or not outcome['new_run_ids']:
            raise ServiceError('session_solve_unverified', 'Optimizer result evidence requires review',
                               outcome=outcome, project_id=project_id, saved=True,
                               saved_digest=saved['saved_digest'], execution_returned=True)
    result = dict(outcome, backend='cst', project_id=project_id, saved=True,
                  saved_digest=saved['saved_digest'], optimizer_converged='unverified')
    checkpoint = dict(result, job_id=job['job_id'], operation_id=job['operation_id'],
                      fingerprint=job['fingerprint'])
    write(runtime.folder / 'checkpoints' / (job['job_id'] + '.json'), checkpoint)
    return result
