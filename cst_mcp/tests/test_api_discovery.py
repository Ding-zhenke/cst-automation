"""Discovery must describe installed interfaces without starting native work."""
import inspect

import pytest

from cst_automation.discovery import describe_api
from cst_mcp import runtime, tools


def test_signature_lookup_does_not_construct_native_or_service_objects(monkeypatch, tmp_path):
    from cst_solver import Result, setup
    from tpc_service import RunService
    from tpc_service.sessions import SessionManager
    from tpc_service.sessions.model_api import METHODS

    def forbidden(*args, **kwargs):
        raise AssertionError('discovery must not construct runtime objects')

    for cls in (setup, Result, RunService, SessionManager):
        monkeypatch.setattr(cls, '__init__', forbidden)
    monkeypatch.setattr(runtime, 'get_service', forbidden)
    monkeypatch.chdir(tmp_path)
    result = tools.dispatch('get_api_help', {'query': 'setup.create_brick'})
    assert result['ok'] is True
    match = result['api']['matches'][0]
    expected = inspect.signature(setup.create_brick)
    expected = expected.replace(parameters=list(expected.parameters.values())[1:])
    assert match['signature'] == str(expected)
    assert match['session_model_api_allowed'] == ('create_brick' in METHODS)
    assert not list(tmp_path.iterdir())
    assert 'get_api_help' in tools.READ_TOOLS


def test_exact_lookup_missing_route_and_bounded_search():
    assert describe_api('Result.get_run_ids')['matches'][0]['name'] == 'Result.get_run_ids'
    assert describe_api('RUN')['total_matches'] > 1
    bounded = describe_api('run', limit=1)
    assert len(bounded['matches']) == 1 and bounded['truncated']
    assert describe_api('setup.run')['matches'][0]['session_model_api_allowed'] is False
    assert describe_api('no_such_method_749cd5')['matches'] == []
    assert describe_api('_preflight_settings')['matches'] == []


@pytest.mark.parametrize('method', ['CircuitAPI.run_parameter_study',
    'CircuitResult.export_touchstone_sweep', 'StudyResult.export_touchstone_sweep'])
def test_circuit_workflow_interfaces_are_discoverable(method):
    match = describe_api(method)['matches'][0]
    assert match['name'] == method
    assert 'self' not in match['signature']


@pytest.mark.parametrize('arguments', [{}, {'query': ''}, {'query': 7},
                                     {'query': 'run', 'limit': True},
                                     {'query': 'run', 'limit': 0},
                                     {'query': 'run', 'limit': 26}])
def test_lookup_argument_errors_are_structured(arguments):
    result = tools.dispatch('get_api_help', arguments)
    assert result['ok'] is False
    assert result['error']['code'] == 'invalid_arguments'


def test_capabilities_follow_explicit_registration_without_starting_worker(monkeypatch, tmp_path):
    from cst_mcp.circuit_tools import register_circuit_tools
    from cst_mcp.session_tools import register_session_tools
    from tpc_service.sessions.manager import OPERATIONS

    for attr in ('TOOL_SPECS', 'HANDLERS', 'READ_TOOLS', 'WRITE_TOOLS'):
        value = getattr(tools, attr)
        monkeypatch.setattr(tools, attr, value.copy())
    monkeypatch.setattr(runtime, 'get_service', lambda: pytest.fail('unexpected runtime creation'))
    register_session_tools(str(tmp_path / 'sessions'), backend='fake', replace=True)
    register_circuit_tools(replace=True)
    caps = tools.dispatch('get_capabilities')['api_discovery']
    assert caps['sessions_registered'] is True
    assert caps['circuit_registered'] is True
    assert caps['session_operations'] == sorted(OPERATIONS)
    assert {item['name'] for item in caps['tools']} == set(tools.tool_names())
    assert not list((tmp_path / 'sessions').iterdir())
