"""Bounded signature lookup without constructing a CST or service object."""
import inspect


def describe_api(query, *, limit=10):
    """Find installed public method signatures by name (case insensitive).

    Coverage includes setup, Result, circuit APIs, RunService and SessionManager.
    This is software discovery only, not live-worker or native CST validation.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError('query must be a nonempty method name or name fragment')
    if type(limit) is not int or not 1 <= limit <= 25:
        raise ValueError('limit must be an integer from 1 to 25')
    from cst_solver import Result, setup
    from cst_solver.circuit import CircuitAPI, CircuitResult, StudyResult
    from tpc_service import RunService
    from tpc_service.sessions import SessionManager
    from tpc_service.sessions.model_api import METHODS

    classes = {'setup': setup, 'Result': Result, 'RunService': RunService,
               'SessionManager': SessionManager, 'CircuitAPI': CircuitAPI,
               'CircuitResult': CircuitResult, 'StudyResult': StudyResult}
    needle = query.strip().casefold()
    matches = []
    for owner, cls in classes.items():
        for name, method in inspect.getmembers(cls, inspect.isfunction):
            if name.startswith('_'):
                continue
            qualified = f'{owner}.{name}'
            if needle not in qualified.casefold():
                continue
            signature = inspect.signature(method)
            parameters = list(signature.parameters.values())
            if parameters and parameters[0].name in ('self', 'cls'):
                signature = signature.replace(parameters=parameters[1:])
            doc = inspect.getdoc(method) or ''
            entry = {'name': qualified, 'signature': str(signature),
                     'module': method.__module__, 'documentation': doc[:2000],
                     'documentation_truncated': len(doc) > 2000}
            if owner == 'setup':
                entry['session_model_api_allowed'] = name in METHODS
            rank = 0 if needle == qualified.casefold() else 1 if needle == name.casefold() else 2
            matches.append((rank, qualified, entry))
    matches.sort(key=lambda item: (item[0], item[1]))
    return {'query': query.strip(), 'coverage': list(classes),
            'matches': [item[2] for item in matches[:limit]],
            'total_matches': len(matches), 'truncated': len(matches) > limit,
            'evidence': 'installed Python signatures only; no CST or live-worker validation',
            'guide': 'docs/guides/api-discovery.md'}
