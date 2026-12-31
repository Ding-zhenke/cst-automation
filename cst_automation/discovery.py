"""Bounded installed-API lookup; never construct a CST or service object."""
import copy
import importlib
import inspect


# This is a coverage list, not a second parameter/schema registry. Signatures
# and public members always come from the installed implementation.
_CLASSES = {
    'setup': 'cst_solver', 'Result': 'cst_solver', 'RunService': 'tpc_service',
    'SessionManager': 'tpc_service.sessions', 'CircuitAPI': 'cst_solver.circuit',
    'CircuitResult': 'cst_solver.circuit', 'StudyResult': 'cst_solver.circuit',
}
_MODULES = (
    'cst_automation.magus',
    'cst_automation.model_plan', 'cst_automation.parameterization', 'cst_automation.cosimulation',
    'tpc_service.sessions.build_runner', 'tpc_service.sessions.build_recovery', 'tpc_service.sessions.tasks',
    'cst_automation.analysis', 'cst_automation.reporting', 'cst_automation.recipes',
    'cst_automation.curves', 'cst_automation.touchstone', 'cst_automation.s2p',
    'cst_automation.circuit_schema', 'cst_automation.circuit_studies',
    'cst_automation.circuit_ports', 'cst_automation.material_snapshot',
    'cst_automation.templates', 'cst_solver.environment', 'cst_solver.host',
    'cst_solver.window_capture', 'cst_solver.run_status', 'cst_solver.mesh_input',
    'cst_automation.isolator_bands', 'cst_automation.carrier_field', 'cst_automation.sparameter_mirror',
)
_CONTRACT_FIELDS = ('units', 'minimal_example', 'preconditions', 'output',
                    'evidence_level', 'action_class', 'worker_requirement',
                    'common_errors', 'validation_entrypoint')


def _targets():
    for name, module_name in _CLASSES.items():
        cls = getattr(importlib.import_module(module_name), name)
        path = f'{module_name}.{name}'
        yield name, path, cls, 'class', None
        for member_name, method in inspect.getmembers(cls, inspect.isroutine):
            if not member_name.startswith('_'):
                yield f'{name}.{member_name}', f'{path}.{member_name}', method, 'method', name
    for module_name in _MODULES:
        module = importlib.import_module(module_name)
        exported = getattr(module, '__all__', None)
        for name in sorted(exported if exported is not None else vars(module)):
            if name.startswith('_'):
                continue
            value = getattr(module, name)
            if not inspect.isfunction(value):
                continue
            if exported is None and value.__module__ != module_name:
                continue
            path = f'{module_name}.{name}'
            yield path, path, value, 'function', None


def _describe(name, path, target, kind, owner, contracts, model_methods):
    signature = inspect.signature(target)
    parameters = list(signature.parameters.values())
    if kind == 'method' and parameters and parameters[0].name in ('self', 'cls'):
        signature = signature.replace(parameters=parameters[1:])
    doc = inspect.getdoc(target) or ''
    entry = {'name': name, 'import_path': path, 'kind': kind,
             'defined_path': f'{target.__module__}.{target.__qualname__}',
             'signature': str(signature), 'module': target.__module__,
             'documentation': doc[:2000], 'documentation_truncated': len(doc) > 2000,
             'parameters': [{
                 'name': p.name, 'kind': p.kind.name,
                 'required': p.default is inspect.Parameter.empty and p.kind not in
                     (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD),
                 'default': None if p.default is inspect.Parameter.empty else repr(p.default)[:500],
                 'annotation': None if p.annotation is inspect.Parameter.empty else
                     inspect.formatannotation(p.annotation)[:500],
             } for p in signature.parameters.values()]}
    entry.update({field: None for field in _CONTRACT_FIELDS})
    entry['metadata_status'] = 'curated' if path in contracts else 'unknown'
    entry.update(copy.deepcopy(contracts.get(path, {})))
    if owner == 'setup':
        entry['session_model_api_allowed'] = name.rsplit('.', 1)[-1] in model_methods
    return entry


def describe_api(query, *, limit=10, brief=False):
    """Find installed public signatures or a curated scenario (case insensitive).

    Search covers the returned class/module coverage list. ``scenarios`` links
    common workflows to a small metadata registry, not duplicated schemas.
    Parameters are inspected from real callables. Unknown semantic metadata is
    explicitly null. Script references are relative to a repository or plugin
    root and need not exist in a wheel. Brief mode omits long descriptions.
    This lookup neither calls APIs nor validates a live worker.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError('query must be a nonempty API name, name fragment or scenario')
    if type(limit) is not int or not 1 <= limit <= 25:
        raise ValueError('limit must be an integer from 1 to 25')
    if type(brief) is not bool:
        raise ValueError('brief must be a boolean')
    from .api_contracts import CONTRACTS, SCENARIOS, SCRIPTS
    from tpc_service.sessions.model_api import METHODS
    needle = query.strip().casefold()
    scenarios = [scenario for scenario in SCENARIOS if any(
        needle in text.casefold() for text in
        (scenario['id'], scenario['title'], *scenario['aliases']))]
    scenario_paths = {path for scenario in scenarios for path in scenario['entrypoints']}
    matches = []
    for name, path, target, kind, owner in _targets():
        names = (name.casefold(), path.casefold(),
                 f'{target.__module__}.{target.__qualname__}'.casefold())
        if not any(needle in value for value in names) and path not in scenario_paths:
            continue
        rank = (0 if needle in names else
                1 if needle == name.rsplit('.', 1)[-1].casefold() else
                2 if path in scenario_paths else 3)
        matches.append((rank, name, (name, path, target, kind, owner)))
    matches.sort(key=lambda item: (item[0], item[1]))
    entries = [_describe(*item[2], CONTRACTS, METHODS) for item in matches[:limit]]
    scripts = [dict(script) for script in SCRIPTS if needle in script['path'].casefold()]
    summary = {'query': query.strip(), 'total_matches': len(matches), 'truncated': len(matches) > limit,
               'scripts': scripts[:limit], 'scripts_truncated': len(scripts) > limit,
               'evidence': 'installed Python signatures only; no CST or live-worker validation'}
    if brief:
        fields = ('name', 'import_path', 'signature', 'action_class', 'preconditions', 'session_model_api_allowed')
        return {**summary, 'matches': [{k: item[k] for k in fields if k in item} for item in entries]}
    return {**summary, 'coverage': list(_CLASSES),
            'module_coverage': list(_MODULES), 'matches': entries,
            'scenarios': [{'id': scenario['id'], 'title': scenario['title'],
                           'entrypoints': list(scenario['entrypoints'])}
                          for scenario in scenarios[:limit]],
            'total_scenarios': len(scenarios), 'scenarios_truncated': len(scenarios) > limit,
            'guide': 'docs/guides/api-discovery.md'}
