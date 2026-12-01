"""Explicit Design Studio routes running exclusively on RunService's worker."""
import logging
import json
import copy
from pathlib import Path
from uuid import uuid4

from cst_solver.circuit.adapter import CircuitError
from tpc_service.backends.base import ok_result, fail_result, artifact


def validate_network_transient(adapter, name):
    """Reject anything except an independently selected native transient leaf."""
    task = adapter.task(name)
    if (task.get('name') != name or task.get('type', '').lower() != 'transient'
            or task.get('properties', {}).get('circuit simulator', '').lower() != 'cst'):
        raise CircuitError('circuit_mode_unsupported', 'Native network transient task required')
    tasks = adapter.inspect()['tasks']
    names = [row['name'] for row in tasks]
    if names.count(name) != 1 or any(n.startswith(name + '\\') for n in names):
        raise CircuitError('circuit_topology_invalid', 'Target must be a unique task with no children')
    return task


def contained(root, path):
    root = Path(root).resolve()
    path = (root / Path(path)).resolve()
    if path != root and root not in path.parents:
        raise CircuitError("circuit_spec_invalid", "Path must remain inside service workdir", path=str(path))
    return path


def register_circuit_handlers(service, *, replace=False, app_factory=None, authorized_project_path=None, borrowed_project=False):
    """Register routes; an optional trusted host grant scopes one project only.

    The grant is not a request parameter and does not change input/output roots.
    """
    project_scope = None
    if authorized_project_path is not None:
        if not Path(authorized_project_path).is_absolute():
            raise ValueError('Authorized project path must be absolute')
        project_scope = Path(authorized_project_path).resolve()
    if type(borrowed_project) is not bool or (borrowed_project and (app_factory is None or project_scope is None)):
        raise ValueError('Borrowed project requires an explicit factory and exact trusted path')
    if app_factory is None:
        def app_factory(path):
            from cst_solver import setup
            return setup(path)

    allowed = {"build": {"configure_task_execution", "set_position", "disable_tasks", "configure", "configure_transient_task", "configure_steady_state_task", "configure_em_time_settings", "configure_task_ports", "configure_nonlinear_model", "stage_postprocessing_template", "register_postprocessing_template", "inspect", "read_results", "read_run_parameters", "read_sp_impedances", "package"},
               "solve": {"run_task", "run_network_transient"}, "study": {"parameter_sequence", "run_parameter_study"}}

    allowed['build'].add('add_builtin_result_template')
    allowed['build'].add('expose_em_port_references')

    def handle(*, project, params, job, backend):
        app = None
        try:
            operation = params.get("operation")
            if operation not in allowed.get(job["kind"], set()):
                raise CircuitError("circuit_spec_invalid", "Unknown kind/operation combination")
            if operation == 'expose_em_port_references':
                if not borrowed_project or set(params) - {'operation', 'workflow', 'block_name', 'expected_pins', 'allow_layout_reset'}:
                    raise CircuitError('circuit_spec_invalid', 'Port references require the owning session and explicit settings')
                from cst_automation.circuit_port_references import validate_request
                try:
                    validate_request(params.get('block_name'), expected_pins=params.get('expected_pins'),
                                     allow_layout_reset=params.get('allow_layout_reset', False))
                except ValueError as exc:
                    raise CircuitError('circuit_spec_invalid', str(exc)) from exc
            if operation == 'disable_tasks':
                from cst_automation.task_disable import normalize
                normalize(params)
                if not borrowed_project:
                    raise CircuitError('circuit_unavailable', 'Task disable requires the owning borrowed session')
            if project_scope is None:
                path = contained(service.workdir, project["path"])
            else:
                path = Path(project['path']).resolve()
                if path != project_scope:
                    raise CircuitError('circuit_spec_invalid', 'Project does not match the trusted host grant')
            if operation == 'read_run_parameters':
                if not borrowed_project:
                    raise CircuitError('circuit_unavailable', 'Run parameter query requires the owning borrowed session')
                from cst_automation.run_parameter_bridge import prepare_run_parameter_query
                if params.get('confirm_idle') is not True:
                    raise CircuitError('circuit_spec_invalid', 'Owning caller must confirm idle before querying')
                # Validate the fixed ID and binding before any native opening.
                prepare_run_parameter_query(path, params.get('result_id'), receipt_root=Path(service.workdir).resolve())
            if operation == 'read_sp_impedances':
                if not borrowed_project or set(params) != {'operation', 'task_name', 'ports', 'confirm_idle'} or params.get('confirm_idle') is not True:
                    raise CircuitError('circuit_spec_invalid', 'Owned project and exact idle review fields required')
                from cst_automation.sp_impedance_bridge import build_impedance_query
                build_impedance_query(path, params['task_name'], params['ports'], receipt_root=Path(service.workdir).resolve())
            if operation == 'run_parameter_study':
                from cst_automation.circuit_studies import normalize_parameter_study
                try:
                    normalize_parameter_study(params.get('spec'))
                except ValueError as exc:
                    raise CircuitError('circuit_spec_invalid', str(exc)) from exc
            if operation == "configure":
                from cst_automation.circuit_schema import validate_circuit_spec
                validate_circuit_spec(params.get("spec"), defer_references=True)
            if operation == 'configure_transient_task':
                from cst_automation.circuit_tasks import transient_settings
                transient_settings(params.get('settings'))
                name = params.get('task_name')
                if not isinstance(name, str) or not name.strip() or any(c in name for c in '\r\n\x00') or type(params.get('create', False)) is not bool:
                    raise CircuitError('circuit_spec_invalid', 'Explicit task name and boolean create required')
            if operation == 'configure_steady_state_task':
                from cst_automation.circuit_tasks import steady_state_settings
                from cst_automation.circuit_configuration import configuration_name, require
                steady_state_settings(params.get('settings'))
                configuration_name(params.get('task_name'))
                require(type(params.get('create', False)) is bool, 'create must be boolean')
            if operation == 'configure_em_time_settings':
                from cst_automation.em_time import normalize_em_time_settings
                normalize_em_time_settings(params.get('settings'))
            if operation == 'configure_task_ports':
                from cst_automation.circuit_configuration import configuration_name
                from cst_automation.circuit_ports import task_port_settings
                configuration_name(params.get('task_name'))
                configuration_ports = copy.deepcopy(params.get('ports'))
                if isinstance(configuration_ports, dict):
                    for row in configuration_ports.values():
                        signal = row.get('signal') if isinstance(row, dict) else None
                        if isinstance(signal, dict) and signal.get('type') == 'import' and isinstance(signal.get('file'), str):
                            signal['file'] = str(contained(service.workdir, signal['file']))
                task_port_settings(configuration_ports)
            if operation == 'set_position':
                import math
                kind, name, position = params.get('kind'), params.get('name'), params.get('position')
                coordinate_space = params.get('coordinate_space', 'cst')
                if (kind not in ('Block', 'ExternalPort') or not isinstance(name, str) or not name.strip()
                        or any(c in name for c in '\r\n\x00') or not isinstance(position, (list, tuple))
                        or len(position) != 2 or coordinate_space not in ('cst', 'native')
                        or any(type(v) not in (int, float) or not math.isfinite(v) for v in position)
                        or (coordinate_space == 'cst' and any(not 0 < v < 100000 for v in position))
                        or (coordinate_space == 'native' and any(not -50000 < v < 50000 for v in position))):
                    raise CircuitError('circuit_spec_invalid', 'Existing object and two coordinates in the selected coordinate space required')
            if operation == 'configure_task_execution':
                from cst_solver.circuit.task_execution import normalize
                normalize(params.get('task_name'), params.get('expected_type'), params.get('parallelization'), params.get('result_options'))
            if operation == 'configure_nonlinear_model':
                from cst_automation.circuit_configuration import configuration_name, require
                from cst_automation.circuit_models import nonlinear_model_settings
                configuration_name(params.get('block_name'))
                require(type(params.get('create', False)) is bool, 'create must be boolean')
                configuration_settings = copy.deepcopy(params.get('settings'))
                if isinstance(configuration_settings, dict) and configuration_settings.get('kind') == 'spice' and isinstance(configuration_settings.get('file'), str):
                    configuration_settings['file'] = str(contained(service.workdir, configuration_settings['file']))
                nonlinear_model_settings(configuration_settings)
            if operation == 'stage_postprocessing_template':
                from cst_automation.result_templates import validate_python_result_template
                template_source = params.get('template_source')
                if not isinstance(template_source, str) or not template_source.strip():
                    raise CircuitError('circuit_spec_invalid', 'template_source must be an explicit workdir path')
                configuration_source = contained(service.workdir, template_source)
                if configuration_source.suffix.lower() not in ('.py', '.rtpy') or not configuration_source.is_file():
                    raise CircuitError('circuit_spec_invalid', 'An existing .py or .rtpy template_source inside workdir is required')
                try:
                    validate_python_result_template(configuration_source.read_text(encoding='utf-8'))
                except (OSError, UnicodeDecodeError, ValueError) as exc:
                    raise CircuitError('circuit_spec_invalid', str(exc), template_source=str(configuration_source)) from exc
                group, name = params.get('group'), params.get('name')
                if not isinstance(group, str) or not group.strip() or not isinstance(name, str) or not name.strip():
                    raise CircuitError('circuit_spec_invalid', 'Explicit template group and name are required')
            if operation == 'register_postprocessing_template':
                from cst_automation.template_registration import prepare_python_result_registration
                configuration_source = contained(service.workdir, params['template_source'])
                prepare_python_result_registration(configuration_source,
                    eval_type=params.get('eval_type', 'single_run'),
                    **{key: params[key] for key in ('result_name', 'template_name', 'group', 'result_type', 'settings')})
            if operation in ("read_results", "package"):
                contained(service.workdir, params["destination"])
            if operation == 'run_network_transient':
                if not borrowed_project:
                    raise CircuitError('circuit_unavailable', 'Standalone transient requires its owning session')
                if (not isinstance(params.get('task_name'), str) or not params['task_name']
                    or not isinstance(params.get('expected_results'), list) or not params['expected_results']
                    or set(params) - {'operation', 'task_name', 'expected_results', 'note'}):
                    raise CircuitError('circuit_spec_invalid', 'Explicit transient task/results required; MOR and cancellation are unsupported')
            if operation in ("run_task", "parameter_sequence"):
                if not isinstance(params.get("task_name"), str) or not params["task_name"] or params.get("mode") not in ("network", "transient_cosim"):
                    raise CircuitError("circuit_spec_invalid", "Explicit task_name and valid mode required")
                selectors=params.get('result_selectors')
                if selectors is not None and (not borrowed_project or operation!='run_task'
                        or selectors!=['11','12','21','22'] or params.get('expected_results')!=[]
                        or params.get('mode')!='network' or params.get('reuse','never')!='never'):
                    raise CircuitError('circuit_spec_invalid','Four static SP selectors require the owned network task')
                if operation == "run_task" and not params.get("expected_results") and selectors is None:
                    raise CircuitError("circuit_spec_invalid", "Required result paths/run IDs must be explicit")
            if operation == "read_results":
                from cst_solver.circuit.results import CircuitResult
                dest = contained(service.workdir, params["destination"])
                report = CircuitResult(str(path)).export_csv(params["tree_path"], str(dest), run_id=params["run_id"])
                return ok_result(saved=True, result_summary=report["metadata"], artifacts=[artifact(p) for p in report["artifacts"]])
            if operation == 'stage_postprocessing_template':
                from cst_automation.result_templates import stage_python_result_template
                try:
                    report = stage_python_result_template(
                        str(configuration_source), str(contained(service.workdir, 'cst_template_library')),
                        group=group, name=name)
                except (OSError, ValueError) as exc:
                    raise CircuitError('circuit_spec_invalid', str(exc), template_source=str(configuration_source)) from exc
                return ok_result(saved=True, result_summary={**report, 'project_modified': False},
                                 artifacts=[artifact(report['path'], kind='rtpy_template')])
            if not borrowed_project:
                from tpc_service.sessions.workflow import reject_unowned_route
                from tpc_service.errors import ServiceError
                try:
                    reject_unowned_route(path)
                except ServiceError as exc:
                    raise CircuitError(exc.code, str(exc), **exc.details) from exc
            app = app_factory(str(path))
            if getattr(backend, "dialog_monitoring", False):
                from cst_solver.environment import environment_pid
                backend.dialog_pid = environment_pid(getattr(app, "project", None))
            if operation == 'add_builtin_result_template':
                options = {key: value for key, value in params.items() if key not in ('operation', 'workflow')}
                report = app.add_builtin_result_template(**options)
                return ok_result(saved=True, result_summary=report, artifacts=[artifact(str(path), kind='project')])
            # EM configuration must also work on a plain 3D project without schematic access.
            if operation == 'read_run_parameters':
                from cst_solver.circuit.native import read_project_run_parameters
                report = read_project_run_parameters(app.cst_file, params['result_id'], expected_project_path=str(path),
                    receipt_root=contained(service.workdir, 'run_parameter_queries'), confirm_idle=True)
                return ok_result(saved=False, result_summary={'run_parameters': report, 'solver_verified': False},
                                 artifacts=[artifact(report['artifact_path'], kind='run_parameter_query')])
            if operation == 'read_sp_impedances':
                from cst_solver.circuit.native import read_project_sp_impedances
                report = read_project_sp_impedances(app.cst_file, params['task_name'], params['ports'],
                    expected_project_path=str(path), receipt_root=contained(service.workdir, 'sp_impedance_queries'), confirm_idle=True)
                return ok_result(saved=False, result_summary={'sp_impedances': report, 'solver_verified': False},
                                 artifacts=[artifact(report['artifact_path'], kind='sp_impedance_query')])
            api = app.circuit if operation != 'configure_em_time_settings' else None
            if operation == "inspect":
                return ok_result(saved=False, result_summary={"circuit_readback": api.inspect(), "solver_verified": False})
            if operation == 'register_postprocessing_template':
                report = api.register_python_result_template(
                    params['parent_task'], params['hb_task'], params['post_task'], str(configuration_source),
                    **{key: params[key] for key in ('result_name', 'template_name', 'group', 'result_type', 'settings')},
                    create=params.get('create', False), conflict=params.get('conflict', 'error'),
                    eval_type=params.get('eval_type', 'single_run'),
                    expected_registration_sha256=params.get('expected_registration_sha256'))
                return ok_result(saved=report['saved'], result_summary=report,
                    artifacts=[artifact(str(path), kind='project'), artifact(report['audit_path'], kind='registration_audit')])
            if operation in ("expose_em_port_references", "configure_task_execution", "set_position", "disable_tasks", "configure", 'configure_transient_task', 'configure_steady_state_task', 'configure_em_time_settings', 'configure_task_ports', 'configure_nonlinear_model'):
                try:
                    if operation == 'expose_em_port_references':
                        report = api.expose_em_port_references(params['block_name'], expected_pins=params['expected_pins'],
                            allow_layout_reset=params.get('allow_layout_reset', False))
                    elif operation == 'configure_task_execution':
                        report = api.configure_task_execution(params['task_name'], params['expected_type'], parallelization=params.get('parallelization'), result_options=params.get('result_options'))
                    elif operation == 'set_position':
                        if params.get('coordinate_space') == 'native':
                            report = api.set_position(params['kind'], params['name'], params['position'],
                                                      coordinate_space='native')
                        else:
                            report = api.set_position(params['kind'], params['name'], params['position'])
                    elif operation == 'disable_tasks':
                        report = api.disable_tasks(params['tasks'], confirm_idle=params['confirm_idle'], review_note=params['review_note'])
                    elif operation == 'configure_em_time_settings':
                        from cst_solver.simulation.em_time import EMTimeConfigurationError
                        try:
                            report = app.configure_em_time_settings(params['settings'])
                        except EMTimeConfigurationError as exc:
                            code = 'circuit_build_partial' if exc.code == 'em_time_configuration_partial' else 'circuit_unavailable'
                            raise CircuitError(code, str(exc), **exc.details) from exc
                    elif operation == 'configure':
                        report = api.apply(params['spec'])
                    elif operation == 'configure_steady_state_task':
                        report = api.configure_steady_state_task(params['task_name'], params['settings'], create=params.get('create', False))
                    elif operation == 'configure_task_ports':
                        report = api.configure_task_ports(params['task_name'], configuration_ports)
                    elif operation == 'configure_nonlinear_model':
                        report = api.configure_nonlinear_model(params['block_name'], configuration_settings, create=params.get('create', False))
                    else:
                        report = api.configure_transient_task(params['task_name'], params['settings'], create=params.get('create', False))
                except CircuitError as exc:
                    if exc.code != "circuit_build_partial":
                        raise
                    token = uuid4().hex
                    partial = dict(exc.details)
                    partial.update(stage=exc.details.get('stage', 'apply'), error=str(exc), saved=False)
                    try:
                        app.save()
                        partial["saved"] = True
                    except Exception as save_error:
                        partial["save_error"] = str(save_error)
                    if api is None:
                        partial.update(readback=None, readback_status='unsupported')
                    else:
                        try: partial["readback"] = api.inspect()
                        except Exception as read_error: partial["readback_error"] = str(read_error)
                    try: partial["messages"] = [str(m) for m in app.get_messages()]
                    except Exception as message_error: partial["message_error"] = str(message_error)
                    audit = path.parent / path.stem / "circuit_failures" / (token + ".json")
                    audit.parent.mkdir(parents=True, exist_ok=True)
                    audit.write_text(json.dumps(partial, ensure_ascii=False, indent=2), encoding="utf-8")
                    return fail_result(exc.code, str(exc), saved=partial["saved"], run_identity={"run_token": token},
                                       result_summary={"partial_build": partial}, artifacts=[artifact(str(audit), kind="failure_audit"), artifact(str(path), kind="partial_project")])
                try:
                    app.save()
                except Exception as exc:
                    if operation != 'disable_tasks':
                        raise
                    # Native changes already happened. Preserve their readback even
                    # when saving fails; never retry the save or configuration here.
                    token = uuid4().hex
                    partial = dict(report, stage='save', saved=False, save_error=str(exc))
                    audit = path.parent / path.stem / 'circuit_failures' / (token + '.json')
                    artifacts = []
                    try:
                        audit.parent.mkdir(parents=True, exist_ok=True)
                        audit.write_text(json.dumps(partial, ensure_ascii=False, indent=2), encoding='utf-8')
                        artifacts.append(artifact(str(audit), kind='failure_audit'))
                    except Exception as audit_error:
                        partial['audit_error'] = str(audit_error)
                    return fail_result('circuit_build_partial', 'Task settings changed but save failed',
                        saved=False, run_identity={'run_token': token},
                        result_summary={'partial_build': partial}, artifacts=artifacts)
                return ok_result(saved=True, result_summary=report, artifacts=[artifact(str(path), kind="project")])
            if operation == "package":
                dest = contained(service.workdir, params["destination"])
                report = api.bundle(str(dest))
                return fail_result("circuit_result_unverified", "Copies staged; live link relocation/reopen is pending", saved=False,
                                   result_summary=report, artifacts=[artifact(p) for p in report["artifacts"]])
            if operation == 'run_parameter_study':
                report = api.run_parameter_study(params['spec'])
                artifacts = [artifact(report['manifest_path'], kind='study_manifest'),
                             artifact(report['batch_path'], kind='study_archive')]
                if report['status'] == 'succeeded':
                    return ok_result(saved=report['saved'], result_summary=report, artifacts=artifacts)
                error = (report.get('errors') or [{}])[0]
                return fail_result(error.get('code', 'circuit_result_unverified'),
                    error.get('message', 'Parameter study not verified'), saved=report.get('saved', False),
                    result_summary=report, artifacts=artifacts)
            if operation == "parameter_sequence":
                points = params.get("points", [])
                if not isinstance(points, list) or not 1 <= len(points) <= 100:
                    raise CircuitError("circuit_spec_invalid", "Parameter sequence requires 1..100 explicit points")
                reports = []
                for point in points:
                    api.set_properties(point["block_name"], point["properties"], units=point["units"])
                    result = api.run_checked(params["task_name"], mode=params["mode"], expected_results=point["expected_results"], reuse="never")
                    reports.append(result)
                    if result["status"] != "succeeded":
                        return _outcome(result, reports)
                return ok_result(saved=True, result_summary={"points": reports})
            if operation == 'run_network_transient':
                validate_network_transient(api.adapter, params['task_name'])
                result = api.run_checked(params['task_name'], mode='network', expected_results=params['expected_results'],
                                         reuse='never', note=params.get('note', ''))
                return _outcome(result)
            selector_options = {'result_selectors': params['result_selectors']} if 'result_selectors' in params else {}
            result = api.run_checked(params["task_name"], mode=params["mode"], expected_results=params["expected_results"],
                                     reuse=params.get("reuse", "never"), note=params.get("note", ""), **selector_options)
            return _outcome(result)
        except CircuitError as exc:
            return fail_result(exc.code, str(exc), **exc.details)
        except (KeyError, TypeError, ValueError) as exc:
            return fail_result("circuit_spec_invalid", f"{type(exc).__name__}: {exc}")
        except Exception as exc:
            return fail_result("backend_failed", f"{type(exc).__name__}: {exc}")
        finally:
            if app is not None:
                try:
                    app.close()  # Existing attach ownership policy is preserved.
                except Exception:
                    logging.getLogger(__name__).exception("Circuit session cleanup failed; preserving operation evidence")

    service.register_workflow("circuit", {kind: handle for kind in allowed}, replace=replace)


def _outcome(result, sequence=None):
    common = {"saved": result.get("saved", False),
              "run_identity": {"run_token": result["run_token"], "task_name": result.get("task_name"), "mode": result.get("mode")},
              "result_summary": {"circuit_outcome": result, "points": sequence},
              "artifacts": [artifact(result["audit_path"], kind="run_audit")] if result.get("audit_path") else []}
    if result["status"] == "succeeded":
        return ok_result(**common)
    error = (result.get("errors") or [{}])[0]
    return fail_result(error.get("code", "circuit_result_unverified"), error.get("message", "Circuit run not verified"), **common)
