"""Review an ordered new MWS build without starting a worker or the SDK."""
import hashlib
import inspect
import json
import math
from pathlib import Path

from .parameterization import review_parameterization

__all__ = ['prepare_build']
_PHASES = ('parameters', 'materials', 'geometry', 'ports', 'settings')
_MATERIALS = {'new_material', 'create_material_custom', 'create_material_tensor',
              'create_material_full_tensor', 'create_material_gyrotropic'}
_PORTS = {'create_discrete_port', 'create_discrete_face_port', 'create_waveguide_port',
          'create_waveguide_port_free', 'create_floquet_port', 'create_lumped_element',
          'create_point_lumped_element', 'create_lumped_face_element', 'rotate_port'}
_SETTINGS = {'boundary', 'set_boundary', 'set_background', 'create_field_monitor', 'create_probe', 'T_solver'}
_EXCLUDED = {'clear_em_results', 'configure_sweep', 'configure_discrete_sweep',
             'add_parameter_sweep_sequence', 'add_sweep_parameter_samples',
             'add_sweep_parameter_arbitrary_points', 'replace_port_with_waveguide',
             'delete_port', 'rename_port', 'delete_field_monitor'}


def _phase(method):
    from tpc_service.sessions.model_api import SETTINGS_ONLY_METHODS, TD_EM_SETTINGS_METHODS
    if method in ('para', 'set_units'):
        return 'parameters'
    if method in _MATERIALS:
        return 'materials'
    if method in _PORTS:
        return 'ports'
    if method in SETTINGS_ONLY_METHODS | TD_EM_SETTINGS_METHODS | _SETTINGS:
        return 'settings'
    if method == 'change_material_color':
        return 'materials'
    if method.startswith('pick_') or method == 'set_edge':
        return None
    return 'geometry'


def _bound(call):
    from cst_solver import setup
    args = inspect.signature(getattr(setup, call['method'])).bind(
        None, *call.get('args', []), **call.get('kwargs', {}))
    args.apply_defaults()
    return args.arguments


def _check_fields(stage, names):
    exceptions = dict(stage.get('fixed', {}))
    for item in review_parameterization(stage['calls'], names):
        key = f"{item['call_index']}.{item['field']}"
        reason = exceptions.pop(key, '')
        if (item['reason'] != 'fixed_geometry' or not isinstance(reason, str)
                or not reason.strip()):
            raise ValueError(f"{stage['kind']} calls[{key}] {item['reason']}: {item['value']}")
    if exceptions:
        raise ValueError(f"Stale fixed-field exceptions: {sorted(exceptions)}")


def prepare_build(stages, *, preview):
    """Return a JSON plan binding preview bytes, stages and expected readbacks.

    Use parameters, optional materials, geometry, optional ports, optional
    settings in order. An EM settings stage requires named band parameters.
    This offline check does not establish approval or native correctness.
    """
    from cst_solver.expressions import validate_expression
    from tpc_service.sessions.inspection import validate_options
    from tpc_service.sessions.model_api import validate_calls

    path = Path(preview).resolve(strict=True)
    if not path.is_file() or not path.stat().st_size:
        raise ValueError('Nonempty model preview required')
    stages = json.loads(json.dumps(stages, allow_nan=False))
    if not isinstance(stages, list) or not stages:
        raise ValueError('Ordered stages required')
    names, materials, imports = set(), {'pec', 'vacuum'}, {}
    band_values = {}
    previous = -1
    geometry = band = needs_band = False
    for index, stage in enumerate(stages):
        if (not isinstance(stage, dict) or not {'kind', 'calls'} <= stage.keys()
                or set(stage) - {'kind', 'calls', 'fixed', 'expect', 'inspect', 'unverified'}):
            raise ValueError('Unknown build stage fields')
        kind, calls = stage['kind'], stage['calls']
        order = _PHASES.index(kind)
        if order < previous or (index == 0) != (kind == 'parameters'):
            raise ValueError('Start with one parameters stage, then follow dependency order')
        previous = order
        validate_calls(calls)
        if kind == 'parameters' and calls[0]['method'] != 'set_units':
            raise ValueError('Set units first')
        discrete_ids = []
        # Floquet modes depend on the cell faces and their reference planes.
        # Keep this exception local to the prefix of a Floquet port stage.
        methods = [call['method'] for call in calls]
        prefix = 0
        if kind == 'ports' and methods[0] in ('boundary', 'set_boundary'):
            prefix = 2 if methods[1:2] == ['set_background'] else 1
            if methods[prefix:prefix+1] != ['create_floquet_port']:
                raise ValueError('Use a ports-stage boundary only before Floquet ports')
        if kind == 'settings' or prefix:
            needs_band = True
        for pos, call in enumerate(calls):
            method = call['method']
            if method in _EXCLUDED or (pos >= prefix and _phase(method) not in (kind, None)):
                raise ValueError(f'{kind} calls[{pos}]: misplaced {method}')
            args = _bound(call)
            if method == 'set_units' and (pos or index):
                raise ValueError('Set units once')
            if method == 'para':
                name = args['name'].casefold()
                if name in names or not args['expression'].strip():
                    raise ValueError(f'Duplicate parameter or missing description: {name}')
                validate_expression(str(args['value']), names)
                names.add(name)
                if name in ('fmin', 'fmax'):
                    try:
                        band_values[name] = float(args['value'])
                    except ValueError:
                        pass  # A derived bound needs native evaluation.
            if method in _MATERIALS:
                materials.add(args['name'].casefold())
            if method in ('create_discrete_port', 'create_discrete_face_port'):
                discrete_ids.append(str(args['id_val']))
            if 'material' in args and str(args['material']).casefold() not in materials:
                raise ValueError(f"Define material before geometry: {args['material']}")
            if method in ('import_step', 'import_sat'):
                source = Path(args['filename'])
                imports[str(source)] = hashlib.sha256(source.read_bytes()).hexdigest()
            if method == 'set_frequency_range':
                if band or (args['fmin'], args['fmax']) != ('fmin', 'fmax'):
                    raise ValueError('Use one set_frequency_range("fmin", "fmax")')
                if len(band_values) == 2 and not 0 <= band_values['fmin'] < band_values['fmax']:
                    raise ValueError('Model band must satisfy 0 <= fmin < fmax')
                band = True
            if method in ('configure_time_solver', 'T_solver') and band:
                raise ValueError('Reset solver before setting model band')
        _check_fields(stage, names)
        expect = stage.get('expect', {})
        query = stage.get('inspect', {})
        if not isinstance(expect, dict) or not isinstance(query, dict) or set(query) - {
                'parameter_names', 'solid_names', 'sample_points', 'discrete_port_ids'}:
            raise ValueError('Use explicit native readback fields')
        validate_options(dict(native_readback=True, **query))
        if set(expect) - {'parameters', 'solids', 'sample_points', 'discrete_ports'}:
            raise ValueError('Unknown native expectation')
        for key in ('parameters', 'solids', 'discrete_ports'):
            checks = expect.get(key, {})
            if not isinstance(checks, dict) or any(not isinstance(v, dict) or not v for v in checks.values()):
                raise ValueError(f'Provide native fields to check for {key}')
        if 'sample_points' in expect:
            points = expect['sample_points']
            if (not isinstance(points, list) or not points or len(points) != len(query.get('sample_points', []))
                    or any(not isinstance(p, dict) or type(p.get('inside')) is not bool for p in points)):
                raise ValueError('Include expected inside flags for each queried sample point')
        if 'solid_names' in query and not set(expect.get('solids', {})) <= set(query['solid_names']):
            raise ValueError('Query each expected solid')
        if kind == 'parameters' and 'parameter_names' in query and not names <= {
                name.casefold() for name in query['parameter_names']}:
            raise ValueError('Query every defined parameter')
        if kind == 'parameters' and not names:
            raise ValueError('Define named design parameters')
        if kind == 'geometry':
            geometry = True
            if (not any(_phase(call['method']) == 'geometry' for call in calls)
                    or not any(expect.get(key) for key in ('solids', 'sample_points'))):
                raise ValueError('Geometry requires named solid or sample point checks')
        if discrete_ids and (not set(discrete_ids) <= set(expect.get('discrete_ports', {}))
                             or not set(discrete_ids) <= set(map(str, query.get('discrete_port_ids', [])))):
            raise ValueError('Include native checks for each discrete port')
        if kind == 'ports' and not expect.get('discrete_ports') and not (
                isinstance(stage.get('unverified'), str) and stage['unverified'].strip()):
            raise ValueError('Check discrete ports or describe the missing native getter')
    if not geometry or (needs_band and not band):
        raise ValueError('Geometry required. EM settings require a model band')
    plan = dict(preview=str(path), preview_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                stages=stages, imports=imports)
    plan['digest'] = hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False,
                                               allow_nan=False).encode()).hexdigest()
    return plan


def _compare(expected, observed, field='native'):
    """Compare selected fields, retaining explicit zero and false expectations."""
    if isinstance(expected, dict):
        if not isinstance(observed, dict) or not expected or not expected.keys() <= observed.keys():
            raise ValueError(f'Missing native field at {field}')
        for key, value in expected.items():
            _compare(value, observed[key], f'{field}.{key}')
    elif isinstance(expected, list):
        if not isinstance(observed, list) or len(expected) != len(observed):
            raise ValueError(f'Length mismatch at {field}')
        for i, value in enumerate(expected):
            _compare(value, observed[i], f'{field}[{i}]')
    elif type(expected) in (float, int) and type(observed) in (float, int):
        if not math.isclose(expected, observed, rel_tol=1e-8, abs_tol=1e-12):
            raise ValueError(f'{field}: expected {expected}, found {observed}')
    elif expected is None or type(expected) is not type(observed) or observed != expected:
        raise ValueError(f'{field}: expected {expected!r}, found {observed!r}')
