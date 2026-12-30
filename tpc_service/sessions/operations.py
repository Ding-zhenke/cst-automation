"""Bounded operation registry. No eval, dynamic imports, Python scripts or shell."""
import hashlib
from pathlib import Path

from tpc_service.errors import ServiceError
from .native import file_digest
from .store import contained, identifier, lock, write
from .diagnostics import exception_diagnostics, exception_repr, mark_stage
from .schematic_recovery import OPERATION as SCHEMATIC_RECOVERY, is_native_vba_response
from . import model_build
from .idle import check_solver


def execute(runtime, job):
    mark_stage(runtime, 'operation.dispatch')
    operation, params = job['operation'], job['params']
    from . import workflow
    try:
        from . import optimizer
        if optimizer.requested(operation, params):
            optimizer.validate(operation, params)
            optimizer.preflight(runtime.folder, runtime.state(), runtime.backend, operation, params)
        if operation == 'solve' and params.get('mode') == 'native_parameter_sweep':
            from .em_sweep import preflight as sweep_preflight
            sweep_preflight(runtime.folder, runtime.state(), runtime.backend, params, worker_alive=True)
        if (operation == 'circuit' and params.get('settings', {}).get('operation') == 'read_sp_impedances'
                and 'sp-impedance-read-v1' not in runtime.state().get('worker_capabilities', [])):
            raise ServiceError('workflow_worker_upgrade_required', 'SP impedance query requires a compatible execution worker')
        if (operation == 'circuit' and params.get('settings', {}).get('operation') == 'set_position'
                and 'circuit-position-v1' not in runtime.state().get('worker_capabilities', [])):
            raise ServiceError('workflow_worker_upgrade_required', 'Position update requires a compatible execution worker')
        circuit_settings = params.get('settings', {}) if operation == 'circuit' else {}
        circuit_spec = circuit_settings.get('spec', {}) if circuit_settings.get('operation') == 'configure' else {}
        native_position_requested = (
            (circuit_settings.get('operation') == 'set_position' and
             circuit_settings.get('coordinate_space') == 'native') or
            (circuit_settings.get('operation') == 'configure_nonlinear_model' and
             'native_position' in circuit_settings.get('settings', {})) or
            (circuit_settings.get('operation') == 'configure' and any(
                'native_position' in row for group in ('blocks', 'external_ports')
                for row in circuit_spec.get(group, []) if isinstance(row, dict))) or
            (operation == 'configure_exploratory_linear_sp' and any(
                'native_position' in row for row in params.get('ports', []) if isinstance(row, dict)))
        )
        if (native_position_requested and runtime.backend == 'cst'
                and 'circuit-native-position-v1' not in runtime.state().get('worker_capabilities', [])):
            raise ServiceError('workflow_worker_upgrade_required',
                               'Native schematic coordinates require a compatible execution worker')
        if (operation == 'circuit' and params.get('settings', {}).get('operation') == 'configure_task_execution'
                and 'circuit-task-execution-v1' not in runtime.state().get('worker_capabilities', [])):
            raise ServiceError('workflow_worker_upgrade_required', 'Task execution settings require a compatible execution worker')
        if (operation == 'circuit' and params.get('settings', {}).get('operation') == 'add_builtin_result_template'
                and runtime.backend == 'cst' and 'builtin-result-template-v1' not in runtime.state().get('worker_capabilities', [])):
            raise ServiceError('workflow_worker_upgrade_required', 'Built-in result templates require a compatible execution worker')
        if operation == 'inspect' and 'discrete_port_ids' in params:
            from .inspection import validate_options
            from cst_automation.discrete_ports import CAPABILITY as DISCRETE_READ_CAPABILITY
            validate_options(params)
            if DISCRETE_READ_CAPABILITY not in runtime.state().get('worker_capabilities', []):
                raise ServiceError('workflow_worker_upgrade_required', 'Discrete-port inspection requires a compatible execution worker')
        if operation == 'inspect' and params.get('native_solver_status'):
            from cst_solver.solver_status import CAPABILITY as STATUS_CAPABILITY
            if STATUS_CAPABILITY not in runtime.state().get('worker_capabilities', []):
                raise ServiceError('workflow_worker_upgrade_required', 'Status query requires a compatible execution worker')
        if operation=='inspect' and 'lumped_element_names' in params:
            from .model_api import POINT_LUMPED_CAPABILITY
            if POINT_LUMPED_CAPABILITY not in runtime.state().get('worker_capabilities',[]):
                raise ServiceError('workflow_worker_upgrade_required','Point lumped readback requires a compatible execution worker')
        if operation == 'model_api':
            from .model_api import validate_calls, uses_hf_tet_order_controls, HF_TET_ORDER_CAPABILITY
            validate_calls(params['calls'])
            from .model_api import FD_INHERIT_BAND_CAPABILITY, uses_fd_inherited_band
            if (uses_fd_inherited_band(params['calls'])
                    and FD_INHERIT_BAND_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'Blank FD sampling limits require a compatible execution worker')
            from .model_api import FACE_LUMPED_CAPABILITY
            if (any(c['method'] == 'create_lumped_face_element' for c in params['calls'])
                    and FACE_LUMPED_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'Picked lumped face elements require a compatible execution worker')
            from .model_api import (settings_only, FEM_SETTINGS_CAPABILITY,
                                    FEM_DISCRETE_CAPABILITY, uses_fem_discrete)
            if (uses_fem_discrete(params['calls'])
                    and FEM_DISCRETE_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'Discrete FEM sweep requires a compatible execution worker')
            if (settings_only(params['calls'])
                    and any(c['method'] == 'configure_fem_solver' for c in params['calls'])
                    and FEM_SETTINGS_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'FEM settings require a compatible execution worker')
            from .model_api import (PORT_IDENTITY_CAPABILITY, SAT_IMPORT_CAPABILITY,
                                    TD_EM_SETTINGS_CAPABILITY, TD_EM_SETTINGS_METHODS,
                                    TD_MESH_MINIMUM_STEP_CAPABILITY,
                                    FIT_MESH_DENSITY_CAPABILITY, uses_fit_mesh_density)
            if (uses_fit_mesh_density(params['calls'])
                    and FIT_MESH_DENSITY_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'FIT mesh density requires a compatible execution worker')
            if (any(c['method'] == 'set_mesh_auto' for c in params['calls'])
                    and TD_MESH_MINIMUM_STEP_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'Mesh auto settings require the corrected worker')
            if (any(c['method'] in TD_EM_SETTINGS_METHODS for c in params['calls'])
                    and TD_EM_SETTINGS_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'Time-domain settings require a compatible execution worker')
            if (any(c['method'] == 'import_sat' for c in params['calls'])
                    and SAT_IMPORT_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'SAT import requires a compatible execution worker')
            from .model_api import PORT_IDENTITY_CAPABILITY
            if (any(c['method'] in ('delete_port', 'rename_port') for c in params['calls'])
                    and PORT_IDENTITY_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'Port identity edit requires a compatible worker')
            from .model_api import POINT_LUMPED_CAPABILITY
            if (any(c['method']=='create_point_lumped_element' for c in params['calls'])
                    and POINT_LUMPED_CAPABILITY not in runtime.state().get('worker_capabilities',[])):
                raise ServiceError('workflow_worker_upgrade_required','Point lumped element requires a compatible execution worker')
            from cst_automation.settings_history import CAPABILITY as HISTORY_CAPABILITY, uses_settings_history
            if (uses_settings_history(params['calls'])
                    and HISTORY_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'Content-bound settings history requires a compatible execution worker')
            from .model_api import uses_hf_tet_lf_controls
            from .model_api import uses_hf_tet_curvature, HF_TET_CURVATURE_CAPABILITY
            from .model_api import uses_hf_tet_curvature_policy, HF_TET_CURVATURE_POLICY_CAPABILITY
            if (uses_hf_tet_curvature_policy(params['calls'])
                    and HF_TET_CURVATURE_POLICY_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'HF Tet curvature policy requires a compatible execution worker')
            if (uses_hf_tet_curvature(params['calls'])
                    and HF_TET_CURVATURE_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'HF Tet curvature order requires a compatible execution worker')
            from cst_automation.fd_linear import LF_CAPABILITY
            if (uses_hf_tet_lf_controls(params['calls'])
                    and LF_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'HF Tet LF controls require a compatible execution worker')
            from cst_automation.discrete_face_port import CAPABILITY as FACE_CAPABILITY, METHOD as FACE_METHOD
            if (any(c['method'] == FACE_METHOD for c in params['calls'])
                    and FACE_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'Picked face ports require compatible execution worker')
            if (uses_hf_tet_order_controls(params['calls'])
                    and HF_TET_ORDER_CAPABILITY not in runtime.state().get('worker_capabilities', [])):
                raise ServiceError('workflow_worker_upgrade_required', 'HF Tet order controls require compatible execution worker')
        workflow.preflight(runtime.folder, runtime.state(), operation, params, job=job)
    except ServiceError:
        job['workflow_preflight_rejected'] = True
        raise
    return _execute_operation(runtime, job)


def _idle_preflight(job, handle):
    """Mark only refusals from the getter, before invalidation or any writes."""
    try:
        check_solver(handle)
    except ServiceError:
        job['idle_preflight_rejected'] = True
        raise


def _checked_circuit_params(job, handle):
    params = job['params']
    settings = params['settings']
    if settings.get('confirm_idle', True) is not True:
        raise ServiceError('session_busy', 'Circuit operation reported busy')
    _idle_preflight(job, handle)
    # The low-level bridge still requires preflight by its immediate caller.
    return dict(params, settings=dict(settings, confirm_idle=True))


def _execute_operation(runtime, job):
    """Native dispatch implementation; callers must use the guarded execute entry."""
    from . import workflow
    operation, params = job['operation'], job['params']
    if operation == 'accept_saved_baseline':
        from .saved_baseline import execute as accept_baseline
        return accept_baseline(runtime, job)
    from . import model_exports
    if operation in model_exports.OPERATIONS:
        return model_exports.execute(runtime, job)
    if operation == 'qualify_saved_em':
        from .em_qualification import execute as qualify_saved
        return qualify_saved(runtime, job)
    if operation == 'qualify_exploratory_em':
        from .exploratory_em import execute as qualify_exploratory
        return qualify_exploratory(runtime, job)
    if operation == 'accept_workflow_evidence':
        state = runtime.state()
        project = state['projects'][params['project_id']]
        evidence = workflow.evidence_report(runtime.folder, project, params)
        project['workflow']['evidence'] = evidence
        runtime.update(projects=state['projects'])
        return {'accepted': True, 'revision': project['workflow']['revision'], 'started_cst': False}
    if operation == SCHEMATIC_RECOVERY:
        from .schematic_recovery import recover
        return recover(runtime, job)
    if operation == model_build.DISCARD:
        return model_build.discard(runtime, job)
    if operation == 'reset_view':
        return model_build.fit_open_tab(runtime, params['project_id'])
    if params.get('depends_on'):
        from .job_index import JobIndex
        with lock(runtime.folder / 'state.lock'):
            index = JobIndex.load(runtime.folder)
            for predecessor in params['depends_on']:
                receipt = index.match(operation_id=predecessor)
                if not receipt or receipt['status'] != 'succeeded':
                    raise ServiceError('session_dependency_incomplete', 'Required predecessor stage is not confirmed', predecessor=predecessor)
    if operation == 'close':
        # If a worker was lost during a mutation, closing must not silently discard that state.
        if runtime.state().get('uncertain_jobs') or runtime.state()['launch_intent'] or runtime.state()['status'] == 'needs_reconcile':
            raise ServiceError('session_needs_reconcile', 'Resolve unknown work before closing its environment')
        state = runtime.state()
        if runtime.backend == 'cst':
            from .environment_close import close_owned_environment
            return close_owned_environment(runtime, state)
        if state['environment'] is not None:
            app = runtime.environment()
            for project_id, record in state['projects'].items():
                if record.get('tab_closed'):
                    continue
                app, _ = runtime.project(project_id)
                runtime.save(app, project_id)
            app.project.close()
        return {'closed': True, 'saved': True, 'backend': runtime.backend}
    if operation == 'inspect':
        state = runtime.state()
        if params.get('read_only_review') is True:
            from .read_review import inspect_saved_geometry
            return inspect_saved_geometry(runtime, job)
        if state['status'] == 'needs_reconcile':
            return {'backend': runtime.backend, 'state': 'needs_reconcile', 'projects': state['projects'],
                    'uncertain_jobs': state.get('uncertain_jobs', []), 'readback_verified': False}
        app, record = runtime.project(params['project_id'])
        result = {'project': record, 'backend': runtime.backend, 'readback_verified': False, 'solver_verified': False}
        if runtime.backend == 'cst':
            result['messages'] = [str(m) for m in app.get_messages()]
            if params.get('native_readback'):
                from .inspection import inspect_native
                result['native_readback'] = inspect_native(app, params)
                result['messages'].extend(str(m) for m in app.get_messages())
                result['readback_verified'] = not result['native_readback']['errors'] and not result['messages']
        else:
            result['offline_model'] = app.cst_file
            if params.get('native_readback'):
                result['native_readback'] = {'native_executed': False, 'errors': ['Native queries require CST']}
        return result
    if operation == 'close_project':
        from .validation import validate
        validate(operation, params)
        if params.get('retire') is True:
            from .retirement import retire_closed_project
            return retire_closed_project(runtime, job)
        project_id = params['project_id']
        state = runtime.state()
        record = state['projects'].get(project_id) or state.get('retired_projects', {}).get(project_id)
        if not record:
            raise ServiceError('project_not_registered', 'Cannot close an unregistered project')
        from .environment_close import open_tab_for_close, release_if_empty
        if record.get('tab_closed'):
            receipt = dict(project_id=project_id, tab_closed=True, already_closed=True,
                           retired=project_id in state.get('retired_projects', {}),
                           saved=record.get('saved', False), environment_closed=False, backend=runtime.backend)
            return release_if_empty(runtime, job, receipt)
        if state['backend'] == 'cst':
            app = open_tab_for_close(runtime, record)
        else:
            app, record = runtime.project(project_id)
        record = runtime.save(app, project_id)
        if runtime.backend == 'cst':
            app.cst_file.close()
            from .project_lifecycle import path_key
            if path_key(record['path']) in {path_key(p) for p in app.project.list_open_projects()}:
                raise ServiceError('session_project_close_unverified', 'Owned project is still open after close', project_id=project_id)
        runtime.handles.pop(project_id, None)
        state = runtime.state()
        state['projects'][project_id].update(tab_closed=True)
        retired = record.get('lifetime') == 'temporary'
        if retired:
            state.setdefault('retired_projects', {})[project_id] = state['projects'].pop(project_id)
        runtime.update(projects=state['projects'], retired_projects=state.get('retired_projects', {}))
        receipt = dict(project_id=project_id, tab_closed=True, saved=True,
                       retired=retired, environment_closed=False, backend=runtime.backend)
        return release_if_empty(runtime, job, receipt)
    if operation == 'start':
        runtime.environment()
        return {'environment': runtime.state()['environment'], 'backend': runtime.backend}
    if operation in ('create_project', 'import_project', 'adopt_project'):
        project_id = identifier(params['project_id'])
        state = runtime.state()
        if project_id in state['projects']:
            raise ServiceError('project_exists', 'Project already registered; use the original stage/request')
        project_type = params.get('project_type', 'MWS')
        if project_type not in ('MWS', 'DS'):
            raise ServiceError('invalid_session_argument', 'project_type must be MWS or DS')
        from .formal_paths import check_destination
        path = check_destination(runtime.folder, operation, params)
        if operation == 'adopt_project':
            # Open the reviewed saved file before registering it, without save/copy.
            # A lost native-open receipt is reconciled through the original job.
            app = runtime.environment()
            app.open(str(path))
            if file_digest(path) != params['expected_digest']:
                raise ServiceError('session_digest_mismatch', 'Saved baseline changed during adoption')
            record = {'project_id': project_id, 'path': str(path), 'source_path': None,
                      'saved': True, 'saved_digest': params['expected_digest'],
                      'lifetime': params.get('lifetime', 'working'), 'copy_reason': None,
                      'path_authorization': {'working_path': str(path), 'operation': operation},
                      'adoption_review': {'review_note': params['review_note'],
                                          'expected_digest': params['expected_digest']}}
            state = runtime.state()
            state['projects'][project_id] = record
            runtime.update(projects=state['projects'])
            runtime.handles[project_id] = app.cst_file
            return {'project': record, 'adopted': True, 'saved': False, 'backend': runtime.backend,
                    'readback_verified': False, 'solver_verified': False}
        source = None
        if operation == 'import_project':
            source = str(Path(params['source_path']).resolve())
            if not Path(source).is_file():
                raise ServiceError('project_not_found', 'Source project missing')
            from tpc_service.registry import copy_project
            source_folder = Path(source).with_suffix('').resolve()
            if source_folder == path.parent or source_folder in path.parents:
                raise ServiceError('workdir_escape', 'Import destination cannot be inside source results directory')
            copy_project(source, str(path))
        # Restore only the pre-existing projects. The just-copied import is an
        # initial intent, not a missing saved tab requiring historical review.
        app = runtime.environment()
        state = runtime.state()
        state['projects'][project_id] = {'project_id': project_id, 'path': str(path),
                                          'source_path': source, 'saved': False,
                                          'lifetime': params.get('lifetime', 'working'),
                                          'copy_reason': params.get('copy_reason')}
        if operation == 'create_project' and project_type == 'MWS' and runtime.backend == 'cst':
            state['projects'][project_id]['build_origin_job_id'] = job.get('job_id')
        if 'working_path' in params:
            state['projects'][project_id]['path_authorization'] = {
                'working_path': str(path), 'operation': operation}
        runtime.update(projects=state['projects'])
        path.parent.mkdir(parents=True, exist_ok=True)
        if source:
            app.open(str(path))
        elif project_type == 'DS':
            app.new_circuit_project()
        else:
            app.new_project()
        runtime.handles[project_id] = app.cst_file
        record = runtime.save(app, project_id)
        return {'project': record, 'saved': True, 'backend': runtime.backend,
                'readback_verified': False, 'solver_verified': False}
    if operation == 'circuit' and params.get('settings', {}).get('operation') in ('read_run_parameters', 'read_sp_impedances'):
        # A read probe must not trigger Runtime.project/environment recovery,
        # opening a closed tab, attaching, or creating another environment.
        from .store import alive
        state = runtime.state()
        record = state.get('projects', {}).get(params['project_id'])
        app = getattr(runtime, 'app', None)
        handle = getattr(runtime, 'handles', {}).get(params['project_id'])
        if (runtime.backend != 'cst' or not record or record.get('tab_closed')
                or app is None or handle is None or not alive(state.get('environment'))):
            raise ServiceError('session_query_requires_open_project',
                               'Read query requires the existing live environment and cached owned project')
        runtime.check_saved(record)
        app.cst_file = handle
        return circuit(runtime, app, record, _checked_circuit_params(job, handle))
    if operation == 'initialize_parameters':
        from .initial_parameters import execute as initialize_parameters
        try:
            return initialize_parameters(runtime, job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_initial_parameters_refused', str(exc), original_type=type(exc).__name__) from exc
    if operation == 'capture_failed_static':
        from .static_fenced_recovery import capture
        try:
            return capture(runtime, job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_static_recovery_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'complete_failed_static_task':
        from .static_fenced_recovery import complete_task
        try:
            return complete_task(runtime, job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_static_recovery_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'inspect_failed_static_task':
        from .static_fenced_recovery import inspect_task
        try:
            return inspect_task(runtime, job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_static_recovery_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'exclude_unconnected_self_em':
        from .static_fenced_recovery import exclude_self_em
        try:
            return exclude_self_em(runtime, job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_static_recovery_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'prepare_native_static_sp':
        from .native_static_run import prepare
        try:
            return prepare(runtime,job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_native_static_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'review_native_static_sp':
        from .native_static_run import review
        try:
            return review(runtime,job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_native_static_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'run_native_static_sp':
        from .native_static_run import execute as run_native_static
        try:
            return run_native_static(runtime,job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_native_static_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'read_native_static_sp':
        from .native_static_run import read_positive as read_native_static
        try:
            return read_native_static(runtime,job)
        except ServiceError as exc:
            if exc.code == 'session_static_read_refused':
                raise ServiceError('session_native_static_read_refused',str(exc),original_details=exc.details) from exc
            raise
        except Exception as exc:
            raise ServiceError('session_native_static_read_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'read_fenced_static_impedances':
        from .static_fenced_recovery import read_impedances
        try:
            return read_impedances(runtime, job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_static_recovery_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'run_fenced_static_sp':
        from .static_sp_run import execute as execute_static_run
        try:
            return execute_static_run(runtime, job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_static_run_refused',str(exc),original_type=type(exc).__name__) from exc
    if operation == 'read_fenced_static_sp':
        from .static_sp_run import read_positive
        try:
            return read_positive(runtime, job)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('session_static_read_refused',str(exc),original_type=type(exc).__name__) from exc
    mark_stage(runtime, 'project.acquire')
    if operation == 'prepare_static_sp':
        from .store import alive
        state = runtime.state()
        record = state.get('projects', {}).get(params['project_id'])
        app = getattr(runtime, 'app', None)
        handle = getattr(runtime, 'handles', {}).get(params['project_id'])
        if (runtime.backend != 'cst' or not record or record.get('tab_closed') or app is None or handle is None
                or not alive(state.get('environment'))):
            raise ServiceError('session_query_requires_open_project', 'Static preparation requires the already-open owned project')
        runtime.check_saved(record)
        app.cst_file = handle
        _idle_preflight(job, handle)
    else:
        app, record = runtime.project(params['project_id'])
        if operation == 'circuit' and params['settings'].get('operation') == 'disable_tasks':
            params = _checked_circuit_params(job, app.cst_file)
    contract = record.get('workflow')
    from . import optimizer
    if optimizer.requested(operation, params):
        return optimizer.execute(runtime, job, app, record)
    if operation == 'prepare_exploratory_sp_network':
        from .linear_sp import execute_network
        return execute_network(runtime, job, app)
    if operation == 'configure_exploratory_linear_sp':
        from .linear_sp import execute_setup
        return execute_setup(runtime, job, app)
    if operation == 'run_exploratory_linear_sp':
        from .linear_sp import execute_sp_solve
        return execute_sp_solve(runtime, job, app)
    if operation == 'prepare_hb_embedded_network':
        from .embedded_network import execute as execute_embedded
        return execute_embedded(runtime, job, app)
    if operation in ('fit_em_network', 'update_hb_network'):
        from .em_network import execute as execute_network
        return execute_network(runtime, job, app)
    if contract and operation == 'circuit' and params.get('kind') == 'solve':
        from .em_network import check_hb
        check_hb(runtime.folder, record, app)
    if contract and (operation == 'solve' or (operation == 'circuit' and params.get('kind') == 'solve')):
        workflow.live_checks(app, contract, 'em' if operation == 'solve' else 'hb')
    if contract:
        workflow.invalidate(runtime, job)
    if operation == 'prepare_static_sp':
        from cst_solver.circuit.static_sp import prepare_static_sp
        from cst_solver.circuit.adapter import CircuitError
        try:
            import json
            audit = Path(runtime.folder) / 'static_sp_prepare' / (identifier(job['job_id']) + '.before.json')
            def persist_before(snapshot):
                audit.parent.mkdir(parents=True, exist_ok=True)
                with audit.open('x', encoding='utf-8') as stream:
                    json.dump({'job_id': job['job_id'], 'project_id': params['project_id'],
                               'expected_digest': params['expected_digest'], 'spec': params['spec'],
                               'snapshot': snapshot}, stream, ensure_ascii=False, indent=2, allow_nan=False)
                    stream.flush()
                    import os
                    os.fsync(stream.fileno())
            report = prepare_static_sp(app.circuit.adapter, params['spec'], before_write=persist_before)
            app.circuit._spec = None
            saved = runtime.save(app, params['project_id'])
            if app.circuit.adapter.inspect() != report['after']:
                raise ValueError('Native circuit changed during save')
            if file_digest(record['path']) != saved['saved_digest']:
                raise ValueError('Saved project digest changed')
            report.update(saved=True, saved_digest=saved['saved_digest'], job_id=job['job_id'], before_audit=str(audit),
                          execution_returned=True, geometry_verified=False)
            return report
        except Exception as exc:
            raise ServiceError('session_static_sp_prepare_failed', str(exc),
                               mutation_may_have_occurred=True,
                               partial=getattr(exc, 'details', {})) from exc
    mark_stage(runtime, 'operation.' + operation)
    if operation == 'reload_project':
        reviewed = runtime.state().get('last_resolution', {})
        expected = params.get('expected_digest')
        project_id = params['project_id']
        if (not reviewed.get('human_reviewed') or not expected
                or reviewed.get('project_digests', {}).get(project_id) != expected
                or record.get('saved_digest') != expected or file_digest(record['path']) != expected):
            raise ServiceError('session_review_required', 'Reload requires a matching reviewed saved baseline')
        if runtime.backend != 'cst':
            raise ServiceError('offline_reload_unavailable', 'Native project reload requires CST')
        app.cst_file.close()
        runtime.handles.pop(project_id, None)
        app.open(record['path'])
        runtime.handles[project_id] = app.cst_file
        if file_digest(record['path']) != expected:
            raise ServiceError('session_digest_mismatch', 'Saved baseline changed during native reload')
        return {'reloaded': True, 'saved': False, 'project_id': project_id,
                'saved_digest': expected, 'backend': 'cst', 'solver_verified': False,
                'readback_verified': False}
    if model_build.is_build(runtime, job):
        with model_build.scope(runtime, app, job, record) as quiet:
            api_result, validation = _apply_stage(runtime, job, app, record, building=True)
        model_build.check_monitor(runtime)
        api_result.update(quiet_mode_used=quiet, view_reset=model_build.reset_view(runtime, app))
        model_build.check_monitor(runtime)
        return _save_stage(runtime, job, app, api_result, validation)
    return _apply_stage(runtime, job, app, record, building=False)


def _apply_stage(runtime, job, app, record, *, building):
    operation, params = job['operation'], job['params']
    api_result = {}
    if operation == 'configure_sweep':
        if runtime.backend == 'fake':
            app.cst_file['sweep'] = {k: params[k] for k in ('sequence_name', 'parameters')}
        else:
            app.configure_sweep(params['sequence_name'], params['parameters'], params.get('replace_all', False))
    elif operation == 'model_api':
        from .model_api import dispatch, validate_calls
        validate_calls(params['calls'])
        for call in params['calls']:
            if call['method'] in ('import_step', 'import_sat'):
                from inspect import signature
                from cst_solver import setup as CstSetup
                bound = signature(getattr(CstSetup, call['method'])).bind(None, *call.get('args', []), **call.get('kwargs', {}))
                source = Path(bound.arguments['filename']).resolve(strict=True)
                project = runtime.state()['projects'][params['project_id']]
                parent = Path(project['path']).resolve().parent
                if source.parent != parent:
                    raise ServiceError('invalid_session_argument', 'Import source must be in the registered project directory')
        if runtime.backend == 'fake':
            app.cst_file.setdefault('api_calls', []).extend(params['calls'])
            api_result = {'python_api_calls':len(params['calls']), 'native_executed':False}
        else:
            if building:
                from .material_colors import plan
                calls, colors = plan(params['calls'], record.get('material_colors', {}))
                api_result = dispatch(app, calls, before_call=lambda index, method:
                                      model_build.before_call(runtime, index, method))
                if colors:
                    api_result['material_colors'] = colors
            else:
                api_result = dispatch(app, params['calls'])
    elif operation == 'history':
        mark_stage(runtime, 'history.validate_request')
        domain = params.get('domain', 'model3d')
        if domain not in ('model3d', 'schematic'):
            raise ServiceError('invalid_session_argument', 'history domain must be model3d or schematic')
        code = params['vba']
        if not isinstance(code, str) or not code.strip() or len(code) > 1_000_000:
            raise ServiceError('invalid_session_argument', 'Explicit bounded VBA history required')
        checksum = hashlib.sha256(code.encode()).hexdigest()
        if params.get('preview_digest') != checksum or not params.get('stage_id') or not params.get('name'):
            raise ServiceError('session_preview_required', 'Supply reviewed VBA digest, stage_id and history name')
        if runtime.backend == 'fake':
            key = 'schematic_macros' if domain == 'schematic' else 'history'
            app.cst_file.setdefault(key, []).append({'name': params['name'], 'vba': code})
        elif domain == 'schematic':
            mark_stage(runtime, 'history.submit_schematic')
            try:
                app.cst_file.schematic.execute_vba_code('Sub Main\n' + code + '\nEnd Sub', timeout=None)
            except RuntimeError as exc:
                if not is_native_vba_response(str(exc)):
                    raise
                # Classify before the echoed macro is truncated in the bounded diagnostic.
                raise ServiceError('session_operation_failed', exception_repr(exc),
                                   schematic_call_state='returned_native_vba_error',
                                   diagnostics=exception_diagnostics(exc, runtime, job)) from exc
        else:
            mark_stage(runtime, 'history.submit_model3d')
            app.cst_file.model3d.add_to_history(params['name'], code)
        api_result['domain'] = domain
    elif operation == 'set_parameters':
        values = params['values']
        if not isinstance(values, dict) or not values:
            raise ServiceError('invalid_session_argument', 'Nonempty parameter values required')
        expressions = params.get('expressions', {})
        if (not isinstance(expressions, dict)
                or any(name not in values or not isinstance(text, str)
                       for name, text in expressions.items())):
            raise ServiceError('invalid_session_argument',
                               'expressions must map value keys to description strings')
        if runtime.backend == 'fake':
            app.cst_file['parameters'].update(values)
            app.cst_file.setdefault('parameter_descriptions', {}).update(expressions)
        else:
            for name, value in values.items():
                if name in expressions:
                    app.para(name, value, expression=expressions[name])
                else:
                    app.para(name, value)
    elif operation == 'solve':
        if runtime.backend == 'fake':
            raise ServiceError('offline_solver_unavailable', 'Fake sessions cannot certify a solve')
        if params.get('mode') == 'native_parameter_sweep':
            _idle_preflight(job, app.cst_file)
            runner = app.run_parameter_sweep_checked
        else:
            runner = app.run_checked
        result = runner(project_path=record['path'], note=str(params.get('note', '')))
        saved = runtime.save(app, params['project_id'])
        if result.get('status') != 'succeeded':
            raise ServiceError('session_solve_unverified', 'Solver outcome requires review', outcome=result,
                               project_id=params['project_id'], saved=True, saved_digest=saved.get('saved_digest'),
                               execution_returned=result.get('execution_returned') is True)
        return {'saved': True, 'solver_outcome': result, 'backend': 'cst'}
    elif operation == 'circuit':
        return circuit(runtime, app, record, params)
    else:
        raise ServiceError('unknown_session_operation', 'Unsupported session operation')
    validation = None
    if building:
        model_build.check_monitor(runtime)
    if runtime.backend == 'cst' and not (operation == 'history' and params.get('domain') == 'schematic'):
        mark_stage(runtime, 'model.validate')
        from .model_api import settings_only
        only_settings = operation == 'model_api' and settings_only(params['calls'])
        api_result['settings_only'] = only_settings
        if only_settings:
            validation = app.validate_model(rebuild=False)
            validation.update(validation_scope='settings_message_queue', geometry_verified=False)
        else:
            validation = (app.validate_model(rebuild_mode='parametric')
                          if operation == 'set_parameters' else app.validate_model())
        if building:
            model_build.check_monitor(runtime)
        # CST can return the same informational solver messages on every read.
        # They do not indicate a failed parameter refresh or block a native EM
        # sweep. Keep warnings/errors/unknown messages and a failed Rebuild as
        # blockers, but do not turn an INFO-only queue into a failed job.
        summary = validation.get('message_summary') or {}
        blocking_messages = any(summary.get(level, 0)
                                for level in ('warning', 'error', 'unknown'))
        if blocking_messages or not validation.get('rebuild_ok'):
            if validation.get('rebuild_performed') is True and validation.get('rebuild_returned') is not True:
                raise ServiceError('session_geometry_unverified', 'Rebuild did not return normally; inspect before saving',
                                   validation=validation, project_id=params['project_id'],
                                   saved=False, execution_returned=False)
            if building and model_build.is_draft(record):
                raise ServiceError('session_geometry_unverified', 'Draft validation failed before save',
                                   validation=validation, project_id=params['project_id'],
                                   saved=False, execution_returned=True)
            # Retain the original partial-evidence contract for existing projects and settings.
            saved = runtime.save(app, params['project_id'])
            outcome = dict(project=record['path'], operation=operation, operation_id=job.get('operation_id'),
                           job_id=job.get('job_id'), execution_returned=True, validation_returned=True,
                           validation=validation, saved=True, saved_digest=saved.get('saved_digest'),
                           validation_passed=False, geometry_verified=False)
            raise ServiceError('session_geometry_unverified', 'Rebuild/messages require inspection', validation=validation,
                               project_id=params['project_id'], saved=True, saved_digest=saved.get('saved_digest'),
                               execution_returned=True, geometry_outcome=outcome)
    if runtime.backend == 'cst' and operation == 'model_api':
        from .model_api import verify_replacements
        verify_replacements(app, api_result.get('configuration_receipts', []))
    if runtime.backend == 'cst' and operation == 'set_parameters':
        # Legacy history can contain descriptions; restore metadata after rebuild.
        for name, text in params.get('expressions', {}).items():
            app._set_parameter_description(name, text)
    if building:
        return api_result, validation
    return _save_stage(runtime, job, app, api_result, validation)


def _save_stage(runtime, job, app, api_result, validation):
    params = job['params']
    mark_stage(runtime, 'operation.save')
    options = {'material_colors': api_result['material_colors']} if 'material_colors' in api_result else {}
    record = runtime.save(app, params['project_id'], **options)
    checkpoint = {'job_id': job['job_id'], 'operation_id': job['operation_id'],
                  'fingerprint': job['fingerprint'], 'project_id': params['project_id'],
                  'saved_digest': record['saved_digest'], 'saved': True, 'readback_verified': False,
                  'geometry_validation': validation}
    if 'view_reset' in api_result:
        checkpoint.update(view_reset=api_result['view_reset'], quiet_mode_used=api_result['quiet_mode_used'])
    checkpoint.update(options)
    mark_stage(runtime, 'checkpoint.write')
    write(runtime.folder / 'checkpoints' / (job['job_id'] + '.json'), checkpoint)
    return dict(checkpoint, backend=runtime.backend, solver_verified=False, **api_result)


def circuit(runtime, app, record, params):
    """Reuse existing explicit circuit workflow without its temporary DE lifecycle."""
    from types import SimpleNamespace
    from tpc_service.circuit import register_circuit_handlers
    from .project_lifecycle import path_key

    project_id = record.get('project_id')
    registered = runtime.state().get('projects', {}).get(project_id)
    if (project_id != params.get('project_id') or not registered or
            path_key(record['path']) != path_key(registered['path'])):
        raise ServiceError('session_project_mismatch', 'Circuit project must match the registered session project')
    path = Path(registered['path']).resolve()
    folder = Path(runtime.folder).resolve()
    if path != folder and folder not in path.parents:
        grant = registered.get('path_authorization') or {}
        if (grant.get('operation') not in ('create_project', 'import_project', 'adopt_project') or
                not grant.get('working_path') or path_key(grant['working_path']) != path_key(path)):
            raise ServiceError('session_path_authorization_required', 'Circuit routing requires the exact registered formal path grant')

    class BorrowedApp:
        def __getattr__(self, name):
            return getattr(app, name)

        def close(self):
            pass  # Per-operation release; explicit close_session owns DE lifetime.

    handlers = {}
    service = SimpleNamespace(workdir=str(runtime.folder),
                              register_workflow=lambda name, values, **kw: handlers.update(values))
    register_circuit_handlers(service, app_factory=lambda path: BorrowedApp(), authorized_project_path=str(path), borrowed_project=True)
    kind = params.get('kind', 'build')
    if kind not in handlers:
        raise ServiceError('invalid_session_argument', 'Invalid circuit kind')
    result = handlers[kind](project=record, params=params['settings'], job={'kind': kind}, backend=None)
    if params['settings'].get('operation') in ('register_postprocessing_template', 'add_builtin_result_template'):
        # The real facade reopens the same owned project. Never cache its closed
        # predecessor, including when the registration returned partial evidence.
        if app.cst_file is None:
            runtime.handles.pop(record['project_id'], None)
        else:
            runtime.handles[record['project_id']] = app.cst_file
    if Path(record['path']).is_file():
        # Handler may save partial changes; update the fingerprint, but never certify partial work.
        state = runtime.state()
        state['projects'][record['project_id']]['saved_digest'] = file_digest(record['path'])
        runtime.update(projects=state['projects'])
    if not result.get('ok'):
        details = {}
        if kind == 'solve' and params['settings'].get('operation') == 'run_task':
            receipt = result.get('result_summary', {}).get('circuit_outcome', {})
            details = dict(project_id=project_id,
                           saved=result.get('saved') is True and receipt.get('saved') is True,
                           saved_digest=receipt.get('saved_digest'),
                           execution_returned=receipt.get('execution_returned') is True,
                           execution_receipt=dict(receipt))
        raise ServiceError('session_circuit_failed', 'Circuit operation failed; inspect partial evidence',
                           outcome=result, **details)
    return result
