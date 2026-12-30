"""Explicit Python modeling calls on the session-owned application only."""
import inspect
from tpc_service.errors import ServiceError

SETTINGS_ONLY_CAPABILITY = 'solver-settings-no-rebuild-v1'
FEM_SETTINGS_CAPABILITY = 'fem-settings-no-rebuild-v1'
FEM_DISCRETE_CAPABILITY = 'fem-discrete-sweep-v1'
MESH_SETTINGS_CAPABILITY = 'mesh-settings-no-rebuild-v1'
MODEL_BAND_CAPABILITY = 'model-band-no-rebuild-v1'
FD_INHERIT_BAND_CAPABILITY = 'fd-inherit-model-band-v1'
HF_TET_ADAPTATION_CAPABILITY = 'hf-tet-adaptation-controls-v1'
HF_TET_ORDER_CAPABILITY = 'hf-tet-order-controls-v1'
HF_TET_CURVATURE_CAPABILITY = 'hf-tet-curvature-order-v1'
HF_TET_CURVATURE_POLICY_CAPABILITY = 'hf-tet-curvature-policy-v1'
PORT_IDENTITY_CAPABILITY = 'port-identity-edit-v1'
POINT_LUMPED_CAPABILITY = 'point-lumped-element-v1'
FACE_LUMPED_CAPABILITY = 'picked-lumped-face-element-v1'
SAT_IMPORT_CAPABILITY = 'sat-import-v1'
TD_EM_SETTINGS_CAPABILITY = 'td-em-settings-v1'
TD_MESH_MINIMUM_STEP_CAPABILITY = 'td-mesh-minimum-step-v1'
FIT_MESH_DENSITY_CAPABILITY = 'fit-mesh-density-v1'
TD_EM_SETTINGS_METHODS = frozenset(('configure_time_solver', 'set_gpu_acceleration',
    'set_parallel_threads', 'set_mesh_adaption', 'set_steady_state_limit', 'set_mesh_auto'))

def uses_fit_mesh_density(calls):
    from cst_solver import setup as CstSetup
    for call in calls:
        if call.get('method') == 'set_mesh_auto':
            bound = inspect.signature(CstSetup.set_mesh_auto).bind(
                None, *call.get('args', []), **call.get('kwargs', {}))
            bound.apply_defaults()
            if bound.arguments['mesh_type'] in ('PBA', 'Hexahedral', 'HexahedralFIT'):
                return True
    return False
SETTINGS_ONLY_METHODS = frozenset(('clear_em_results', 'configure_td_controls',
                                 'configure_fd_excitation', 'configure_fd_linear_solver',
                                 'configure_fd_frequency',
                                 'configure_fd_parallelization', 'configure_tetrahedral_mesh',
                                 'set_frequency_range', 'configure_fem_solver'))


def settings_only(calls):
    return bool(calls) and all(call.get('method') in SETTINGS_ONLY_METHODS for call in calls)


def uses_fd_inherited_band(calls):
    """Detect blank From/To fields after validation, including keyword calls."""
    for call in calls:
        if call['method'] == 'configure_fd_frequency':
            settings = call['args'][0] if call.get('args') else call['kwargs']['settings']
            if any(row[key] in (None, '') for row in settings.get('sampling_intervals', ())
                   for key in ('start', 'stop')):
                return True
    return False


def uses_fem_discrete(calls):
    from cst_solver import setup as CstSetup
    for call in calls:
        if call.get('method') == 'configure_fem_solver':
            bound = inspect.signature(CstSetup.configure_fem_solver).bind(
                None, *call.get('args', []), **call.get('kwargs', {}))
            bound.apply_defaults()
            if bound.arguments['sweep_method'] == 'Discrete samples only':
                return True
    return False


def uses_hf_tet_curvature(calls):
    for call in calls:
        if call.get('method') == 'configure_tetrahedral_mesh':
            settings = call['args'][0] if call.get('args') else call['kwargs']['settings']
            if 'curvature_order' in settings:
                return True
    return False


def uses_hf_tet_curvature_policy(calls):
    for call in calls:
        if call.get('method') == 'configure_tetrahedral_mesh':
            settings = call['args'][0] if call.get('args') else call['kwargs']['settings']
            if 'curvature_policy' in settings:
                return True
    return False


def uses_hf_tet_adaptation_controls(calls):
    """Inspect already validated calls, including keyword-bound settings."""
    for call in calls:
        if call.get('method') == 'configure_tetrahedral_mesh':
            settings = call['args'][0] if call.get('args') else call['kwargs']['settings']
            if set(settings.get('adaptation', {})) & {
                    'singular_edge_refinement', 'snap_to_geometry', 'refinement_type'}:
                return True
    return False


def uses_hf_tet_order_controls(calls):
    for call in calls:
        if call.get('method') == 'configure_fd_linear_solver':
            settings = call['args'][0] if call.get('args') else call['kwargs']['settings']
            if set(settings) & {'tet_order','mixed_order'}:
                return True
    return False


def uses_hf_tet_lf_controls(calls):
    from cst_automation.fd_linear import LF_COMMANDS
    for call in calls:
        if call.get('method') == 'configure_fd_linear_solver':
            settings = call['args'][0] if call.get('args') else call['kwargs']['settings']
            if set(settings) & LF_COMMANDS.keys():
                return True
    return False


def settings_capability(calls):
    if any(call.get('method') == 'set_frequency_range' for call in calls):
        return MODEL_BAND_CAPABILITY
    return (MESH_SETTINGS_CAPABILITY if any(call.get('method') == 'configure_tetrahedral_mesh'
            for call in calls) else SETTINGS_ONLY_CAPABILITY)

METHODS = frozenset(('configure_time_solver','configure_td_controls','configure_fd_excitation','clear_em_results',
    'para','new_material','T_solver','set_gpu_acceleration','set_steady_state_limit',
    'set_parallel_threads','set_mesh_adaption','set_mesh_auto','set_units',
    'new_component','new_curve','square','polyline',
    'extrude','add','subtract','create_elliptical_cylinder',
    'create_brick','cylinder','create_cylinder','create_sphere','create_cone','create_torus',
    'configure_sweep','configure_discrete_sweep','add_sweep_parameter_arbitrary_points',
    'change_material','boundary','set_background',
    'delete_port','rename_port','create_waveguide_port_free','configure_fem_solver','set_frequency_range','configure_fd_linear_solver','replace_port_with_waveguide',
    'create_field_monitor','delete_field_monitor','add_parameter_sweep_sequence','add_sweep_parameter_samples',
    'set_wcs_basis','activate_global_wcs',
    'triangle','create_triangular_prism','hexagon','create_hexagonal_prism','create_wire',
    'create_polygon','create_polygon_sheet','create_polygon_prism','cut_polygon',
    'arc','create_arc','ellipse','create_ellipse','create_circle',
    'create_line','create_spline','create_rectangle_curve','create_polygon_3d',
    'extrude_curve','loft_curves','sweep_curve','cover_curve',
    'insert','intersect','boolean_add','boolean_subtract','boolean_insert','boolean_intersect',
    'translate','rotation','rotate','rotate_port','mirror','scale',
    'pick_clear','pick_face','pick_edge','pick_vertex','pick_endpoint',
    'reset_wcs','rotate_wcs','translate_wcs','set_wcs_origin','store_wcs','restore_wcs',
    'create_component','create_material_custom','create_material_tensor','create_material_full_tensor','create_material_gyrotropic',
    'create_waveguide_port','create_discrete_port','create_discrete_face_port','create_floquet_port','create_lumped_element','create_point_lumped_element','create_lumped_face_element','create_probe',
    'set_boundary','configure_fd_frequency','configure_fd_parallelization','configure_tetrahedral_mesh',
    'delete_solid','delete_curve_item','rotation_face','rotate_face','extrude_face','trace_curve',
    'blend_curve','chamfer_curve','trim_curves','boolean_imprint','blend_edge',
    'set_edge','pick_face_at','pick_edge_at','pick_point_at',
    'align_wcs','wcs_rotate_axis','scale_wcs',
    'rename_solid','rename_component','change_component','change_material_color','import_step','import_sat'))


def _preflight_settings(method, bound):
    """Validate focused configuration payloads before earlier batch mutations."""
    values = dict(bound.arguments)
    values.pop('self', None)
    if method in ('create_polygon_sheet', 'create_polygon_prism', 'cut_polygon'):
        from cst_solver.modeling.primitives import _polygon_profile
        _polygon_profile(method, **values)
    elif method == 'create_floquet_port':
        from cst_solver.simulation.ports import floquet_port_command
        floquet_port_command(**values)
    elif method == 'create_point_lumped_element':
        from cst_solver.simulation.lumped_elements import point_lumped_command
        point_lumped_command(**values)
    elif method == 'create_lumped_face_element':
        from cst_solver.simulation.lumped_elements import face_lumped_command
        face_lumped_command(**values)
    elif method == 'para':
        import math
        from cst_solver.expressions import validate_name, validate_parameter_name, validate_expression
        validate_parameter_name(values['name'])
        value = values['value']
        if type(value) in (int, float):
            if not math.isfinite(value):
                raise ValueError('Parameter value must be finite')
        elif isinstance(value, str):
            validate_expression(value)
        else:
            raise ValueError('Parameter value must be a finite number or CST expression')
        description = values['expression']
        if not isinstance(description, str):
            raise ValueError('Parameter description must be a string')
        if description:
            validate_name(description, kind='parameter description')
        if type(values['log_flag']) is not int or values['log_flag'] != 0:
            raise ValueError('Initial model_api para calls must use log_flag=0; the stage rebuild is managed by the session')
    elif method == 'configure_fem_solver':
        from cst_solver.expressions import check_vba_text
        if (values['sweep_method'] not in ('General purpose', 'Discrete samples only')
                or type(values['mesh_adaption']) is not bool
                or not check_vba_text(str(values['accuracy'])).ok):
            raise ValueError('Invalid FEM solver settings')
    elif method in TD_EM_SETTINGS_METHODS:
        import math
        def number(value, *, integer=False, positive=False):
            if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                raise ValueError('Numeric setting required')
            if isinstance(value, str) and (not value or any(c in value for c in '"\r\n')):
                raise ValueError('Invalid numeric setting')
            try:
                parsed = float(value)
            except (ValueError, OverflowError):
                raise ValueError('Invalid numeric setting')
            if not math.isfinite(parsed) or (positive and parsed <= 0) or (integer and not parsed.is_integer()):
                raise ValueError('Invalid numeric setting')
        if method in ('set_gpu_acceleration', 'set_parallel_threads', 'set_mesh_adaption'):
            if type(values['enable']) is not bool:
                raise ValueError('Enable must be boolean')
        if method == 'set_gpu_acceleration':
            number(values['gpus'], integer=True, positive=True)
        elif method == 'set_parallel_threads':
            number(values['threads'], integer=True, positive=True)
        elif method == 'set_steady_state_limit':
            number(values['db'])
        elif method == 'set_mesh_auto':
            for key in ('lines_per_wavelength', 'lower_mesh_limit', 'ratio_limit'):
                number(values[key], positive=True)
            number(values['smallest_mesh_step'], positive=True)
            if values['mesh_type'] not in ('PBA', 'Tetrahedral', 'Hexahedral', 'HexahedralFIT', 'HexahedralTLM'):
                raise ValueError('Unsupported mesh type')
    elif method == 'clear_em_results':
        if values['confirm_delete'] is not True: raise ValueError('Explicit archived-result deletion confirmation required')
    elif method == 'configure_td_controls':
        from cst_solver.simulation.td_controls import commands
        commands(values['settings'])
    elif method == 'configure_fd_excitation':
        from cst_solver.simulation.td_controls import fd_excitation
        fd_excitation(values['port'],values['mode'])
    elif method == 'import_sat':
        from pathlib import Path
        path = values['filename']
        if (not isinstance(path, str) or any(c in path for c in '"\r\n')
                or not Path(path).is_absolute() or Path(path).suffix.lower() not in ('.sat', '.sab')
                or not Path(path).is_file()):
            raise ValueError('Existing absolute SAT or SAB file required')
        if type(values['tpn']) is not bool and (
                not isinstance(values['tpn'], str) or values['tpn'] not in ('True', 'False')):
            raise ValueError('SAT material option must be True or False')
        if type(values['scale_to_unit']) is not bool:
            raise ValueError('scale_to_unit must be boolean')
    elif method == 'import_step':
        from pathlib import Path
        path = values['filename']
        if not isinstance(path, str) or not Path(path).is_absolute() or Path(path).suffix.lower() not in ('.step', '.stp') or not Path(path).is_file():
            raise ValueError('Existing absolute STEP file required')
        if values['unit'] not in ('mm', 'um', 'nm', 'm', 'cm', 'mil', 'inch'):
            raise ValueError('Unsupported STEP unit')
    elif method == 'create_material_full_tensor':
        from types import SimpleNamespace
        from cst_solver.material.materials import MaterialMixin
        sink = SimpleNamespace(cst_file=SimpleNamespace(model3d=SimpleNamespace(
            add_to_history=lambda *_: None)))
        MaterialMixin.create_material_full_tensor(sink, **values)
    elif method == 'create_discrete_face_port':
        from cst_automation.discrete_face_port import face_port_code
        from cst_solver.simulation.ports import _resolve_legacy_invert_direction
        values['invert_direction'] = _resolve_legacy_invert_direction(
            values['invert_direction'], dict(values.pop('legacy_kwargs')), method)
        face_port_code(**values)
    elif method in ('delete_port', 'rename_port'):
        from cst_solver.simulation.port_replacement import validate_identity_edit
        validate_identity_edit(**values)
    elif method == 'replace_port_with_waveguide':
        from cst_automation.port_replacement import normalize
        normalize(**values)
    elif method == 'configure_fd_linear_solver':
        from cst_automation.fd_linear import linear_solver_code
        linear_solver_code(values['settings'])
    elif method == 'configure_fd_parallelization':
        from cst_solver.simulation.frequency import normalize_fd_parallelization_settings
        normalize_fd_parallelization_settings(values['settings'])
    elif method == 'configure_fd_frequency':
        from cst_solver.simulation.frequency import normalize_fd_frequency_settings
        normalize_fd_frequency_settings(values['settings'])
    elif method == 'configure_tetrahedral_mesh':
        from cst_solver.mesh.mesh import normalize_tetrahedral_mesh_settings
        normalize_tetrahedral_mesh_settings(values['settings'])
    elif method in ('configure_sweep', 'configure_discrete_sweep'):
        from cst_solver.simulation.sweep import sweep_code, discrete_sweep_code
        builder = sweep_code if method == 'configure_sweep' else discrete_sweep_code
        builder(values['sequence_name'], values['parameters'], values['replace_all'])
    elif method == 'add_sweep_parameter_samples':
        from cst_solver.simulation.sweep import samples_command
        samples_command(values['seq_name'], values['param_name'], values['lower_bound'],
                        values['upper_bound'], values['num_steps'], values['logarithmic'],
                        allow_numeric_strings=True)
    elif method == 'add_sweep_parameter_arbitrary_points':
        from cst_solver.simulation.sweep import points_command
        points_command(values['seq_name'], values['param_name'], values['points'])
    elif method == 'add_parameter_sweep_sequence':
        from cst_solver.simulation.sweep import validate_sequence_name
        validate_sequence_name(values['sequence_name'])
    elif method in ('delete_solid', 'delete_curve_item', 'delete_field_monitor'):
        from cst_solver.modeling.booleans import _local_name
        for value in values.values():
            _local_name(value)

def validate_calls(calls):
    from cst_solver import setup as CstSetup
    if not isinstance(calls,list) or not 1 <= len(calls) <= 5000:
        raise ServiceError('invalid_session_argument','Bounded modeling calls required')
    time_solver_settings_seen = False
    for call in calls:
        if not isinstance(call, dict):
            continue
        method = call.get('method')
        if method == 'configure_time_solver':
            if time_solver_settings_seen:
                raise ServiceError('invalid_session_argument', 'Time solver reset must precede solver settings')
            time_solver_settings_seen = True
        elif method in TD_EM_SETTINGS_METHODS - {'set_mesh_auto'}:
            time_solver_settings_seen = True
    replacements = []
    if any(c.get('method') in ('delete_port', 'rename_port') for c in calls if isinstance(c, dict)) and len(calls) != 1:
        raise ServiceError('invalid_session_argument', 'Port identity edit must be a single-call batch')
    for call in calls:
        if (not isinstance(call,dict) or call.get('method') not in METHODS
                or not isinstance(call.get('args',[]),list)
                or not isinstance(call.get('kwargs',{}),dict)
                or set(call)-{'method','args','kwargs'}):
            raise ServiceError('invalid_session_argument','Explicit supported modeling method required')
        try:
            bound = inspect.signature(getattr(CstSetup,call['method'])).bind(
                None,*call.get('args',[]),**call.get('kwargs',{}))
            bound.apply_defaults()
            if 'log_flag' in bound.arguments:
                flag = bound.arguments['log_flag']
                if call['method'] == 'para':
                    if type(flag) is not int or flag != 0:
                        raise ValueError('Initial model_api para calls require log_flag=0')
                elif type(flag) is not int or flag != 1:
                    raise ValueError('Executing model_api calls require log_flag=1')
            _preflight_settings(call['method'], bound)
            if call['method'] == 'replace_port_with_waveguide':
                replacements.append(dict(bound.arguments))
        except (TypeError,AttributeError,ValueError) as exc:
            raise ServiceError('invalid_session_argument','Invalid modeling method signature',method=call['method']) from exc
    if replacements:
        ids = [r['id_val'] for r in replacements]
        preserved = {int(pid) for r in replacements for pid in r['preserve_ports']}
        if len(replacements) != len(calls) or len(ids) != len(set(ids)) or preserved & set(ids):
            raise ServiceError('invalid_session_argument', 'Replacement-only batch requires unique targets disjoint from preserved IDs')

def dispatch(app,calls, *, before_call=None):
    validate_calls(calls)
    receipts = []
    if calls[0]['method'] == 'replace_port_with_waveguide':
        from inspect import signature
        from cst_solver import setup as CstSetup
        from cst_solver.simulation.port_replacement import preflight_batch, PortReplacementError
        replacements = [signature(CstSetup.replace_port_with_waveguide).bind(
            None, *c.get('args', []), **c.get('kwargs', {})).arguments for c in calls]
        try:
            preflight_batch(app, replacements)
        except PortReplacementError as exc:
            raise ServiceError('session_port_replacement_failed', str(exc), receipt=exc.receipt) from exc
    for index, call in enumerate(calls):
        from cst_solver.simulation.port_replacement import PortReplacementError
        if before_call is not None:
            before_call(index, call['method'])
        try:
            result = getattr(app,call['method'])(*call.get('args',[]),**call.get('kwargs',{}))
        except PortReplacementError as exc:
            raise ServiceError('session_port_replacement_failed', str(exc), call_index=index,
                               receipt=exc.receipt, earlier_receipts=receipts) from exc
        if call['method'] in ('delete_port', 'rename_port', 'replace_port_with_waveguide', 'configure_fd_linear_solver', 'configure_fd_frequency', 'configure_fd_parallelization', 'configure_tetrahedral_mesh'):
            receipts.append({'call_index': index, 'method': call['method'], 'receipt': result})
    return {'python_api_calls':len(calls),'methods':sorted({c['method'] for c in calls}),
            'configuration_receipts': receipts}


def verify_replacements(app, receipts):
    from cst_solver.simulation.port_replacement import verify_after_rebuild, PortReplacementError
    try:
        verify_after_rebuild(app, receipts)
    except PortReplacementError as exc:
        raise ServiceError('session_port_replacement_failed', str(exc), receipt=exc.receipt) from exc
