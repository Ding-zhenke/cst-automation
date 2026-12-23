"""Admission for native 3D sweeps on the owning MWS project."""

from tpc_service.errors import ServiceError
from .native import file_digest
from .store import identifier, read

CAPABILITY = 'native-em-parameter-sweep-v1'
RECEIPT_CAPABILITY = 'sweep-config-job-v1'


def preflight(folder, state, backend, params, *, worker_alive):
    if backend != 'cst':
        raise ServiceError('offline_solver_unavailable', 'Native EM sweep requires CST')
    required = {CAPABILITY}
    if 'sweep_config_job_id' in params:
        required.add(RECEIPT_CAPABILITY)
    if not worker_alive or not required.issubset(state.get('worker_capabilities', [])):
        raise ServiceError('workflow_worker_upgrade_required',
                           'Native EM sweep requires a compatible owning worker')
    project = state.get('projects', {}).get(params['project_id'])
    if not project or project.get('tab_closed') or not project.get('saved_digest'):
        raise ServiceError('project_not_registered', 'Sweep requires an open, saved project')
    if project.get('project_type', 'MWS') != 'MWS':
        raise ServiceError('invalid_session_argument', 'Sweep requires a 3D MWS project')
    # Workflow ownership/marker checks also run in workflow.preflight.
    if 'sweep_config_job_id' not in params:
        return
    job_id = identifier(params['sweep_config_job_id'])
    receipt = read(folder / 'jobs' / (job_id + '.json')) or {}
    result = receipt.get('result') or {}
    try:
        current = file_digest(project['path'])
    except OSError as exc:
        raise ServiceError('session_dependency_incomplete', 'Sweep project unavailable') from exc
    if (receipt.get('job_id') != job_id or receipt.get('session_id') != state['session_id']
            or receipt.get('operation') != 'configure_sweep' or receipt.get('status') != 'succeeded'
            or receipt.get('params', {}).get('project_id') != params['project_id']
            or result.get('saved') is not True or result.get('backend') != 'cst'
            or result.get('saved_digest') != project['saved_digest']
            or current != project['saved_digest']):
        raise ServiceError('session_dependency_incomplete',
                           'Sweep requires its successful configuration at the current saved baseline')
