"""Offline discovery describes the installed API, never native capabilities."""
import importlib
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from cst_automation.discovery import describe_api


def test_signature_lookup_does_not_construct_runtime_objects(monkeypatch, tmp_path):
    from cst_solver import Result, setup
    from cst_solver.circuit import CircuitAPI, CircuitResult, StudyResult
    from tpc_service import RunService
    from tpc_service.sessions import SessionManager
    from tpc_service.sessions.model_api import METHODS

    def forbidden(*args, **kwargs):
        raise AssertionError('discovery must not construct runtime objects')

    for cls in (setup, Result, CircuitAPI, CircuitResult, StudyResult, RunService, SessionManager):
        monkeypatch.setattr(cls, '__init__', forbidden)
    monkeypatch.chdir(tmp_path)
    result = describe_api('setup.create_brick')
    match = result['matches'][0]
    expected = inspect.signature(setup.create_brick)
    expected = expected.replace(parameters=list(expected.parameters.values())[1:])
    assert match['signature'] == str(expected)
    assert match['session_model_api_allowed'] == ('create_brick' in METHODS)
    assert not list(tmp_path.iterdir())


def test_exact_lookup_missing_route_and_bounded_search():
    assert describe_api('Result.get_run_ids')['matches'][0]['name'] == 'Result.get_run_ids'
    bounded = describe_api('run', limit=1)
    assert len(bounded['matches']) == 1 and bounded['truncated']
    assert describe_api('setup.run')['matches'][0]['session_model_api_allowed'] is False
    assert describe_api('no_such_method_749cd5')['matches'] == []
    assert describe_api('_preflight_settings')['matches'] == []


@pytest.mark.parametrize('method', [
    'CircuitAPI.run_parameter_study', 'CircuitResult.export_touchstone_sweep',
    'StudyResult.export_touchstone_sweep',
])
def test_existing_circuit_interfaces_remain_discoverable(method):
    match = describe_api(method)['matches'][0]
    assert match['name'] == method
    assert 'self' not in match['signature']
    assert match['import_path'].endswith('.' + method)


@pytest.mark.parametrize('arguments', [
    {'query': ''}, {'query': 7}, {'query': 'run', 'limit': True},
    {'query': 'run', 'limit': 0}, {'query': 'run', 'limit': 26},
])
def test_invalid_lookup_arguments_fail_before_imports(arguments, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('validation must precede importing discovery targets')

    monkeypatch.setattr(importlib, 'import_module', forbidden)
    with pytest.raises(ValueError):
        describe_api(**arguments)


def test_module_function_has_real_parameters_and_curated_contract():
    from cst_automation.circuit_studies import normalize_parameter_study
    match = describe_api('cst_automation.circuit_studies.normalize_parameter_study')['matches'][0]
    assert match['import_path'] == 'cst_automation.circuit_studies.normalize_parameter_study'
    assert match['signature'] == str(inspect.signature(normalize_parameter_study))
    assert match['parameters'] == [{'name': 'spec', 'kind': 'POSITIONAL_OR_KEYWORD',
        'required': True, 'default': None, 'annotation': None}]
    assert match['metadata_status'] == 'curated'
    assert match['action_class'] == 'offline_validation'
    assert match['worker_requirement'] == {'required': False}


@pytest.mark.parametrize('query, entry', [
    ('原生扫参', 'cst_solver.setup.run_parameter_sweep_checked'),
    ('CSV report', 'cst_automation.recipes.analyze_s_parameter_file'),
    ('diagnostics', 'cst_solver.environment.diagnose_environment'),
    ('owned session', 'tpc_service.sessions.SessionManager.submit'),
    ('port loading', 'cst_solver.circuit.CircuitAPI.link_em'),
    ('circuit study', 'cst_solver.circuit.CircuitAPI.run_parameter_study'),
    ('S export', 'cst_solver.circuit.CircuitResult.export_touchstone_sweep'),
])
def test_scenarios_return_actionable_installed_entrypoints(query, entry):
    result = describe_api(query)
    assert result['scenarios']
    match = next(item for item in result['matches'] if item['import_path'] == entry)
    for key in ('units', 'minimal_example', 'preconditions', 'output',
                'evidence_level', 'action_class', 'worker_requirement', 'common_errors'):
        assert match[key] is not None
    assert match['metadata_status'] == 'curated'


def test_class_import_and_unknown_metadata_are_honest():
    match = describe_api('SessionManager')['matches'][0]
    assert match['kind'] == 'class'
    assert match['import_path'] == 'tpc_service.sessions.SessionManager'
    generic = describe_api('Result.get_run_ids')['matches'][0]
    assert generic['metadata_status'] == 'unknown'
    assert generic['worker_requirement'] is None
    assert generic['units'] is None


@pytest.mark.parametrize('path', [
    'cst_automation.analysis.read_series_csv', 'cst_automation.analysis.analyze_series',
    'cst_automation.reporting.export_report', 'cst_automation.curves.contiguous_bands',
    'cst_automation.templates.write_schematic_sp_audit_template',
])
def test_module_function_signature_is_real_and_importable(path):
    module_name, member_name = path.rsplit('.', 1)
    target = getattr(importlib.import_module(module_name), member_name)
    match = describe_api(path)['matches'][0]
    assert match['kind'] == 'function'
    assert match['signature'] == str(inspect.signature(target))
    assert match['import_path'] == path


def test_defining_module_path_from_traceback_finds_public_method():
    match = describe_api('cst_solver.circuit.api.CircuitAPI.run_parameter_study')['matches'][0]
    assert match['import_path'] == 'cst_solver.circuit.CircuitAPI.run_parameter_study'
    assert match['defined_path'] == 'cst_solver.circuit.api.CircuitAPI.run_parameter_study'


def test_cold_discovery_never_imports_native_sdk_or_writes_workdir(tmp_path):
    script = '''
import importlib.abc
import json
import sys
class RefuseNative(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "cst" or fullname.startswith("cst."):
            raise AssertionError("Native SDK imported during lookup: " + fullname)
sys.meta_path.insert(0, RefuseNative())
from cst_automation.discovery import describe_api
queries = ["CSV report", "diagnostics", "owned session", "port loading", "circuit study", "S export"]
print(json.dumps({query: describe_api(query)["total_matches"] for query in queries}))
'''
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]),
               PYTHONDONTWRITEBYTECODE='1')
    result = subprocess.run([sys.executable, '-B', '-c', script], cwd=tmp_path, env=env,
                            text=True, capture_output=True, timeout=30,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    assert result.returncode == 0, result.stderr
    assert all(count > 0 for count in json.loads(result.stdout).values())
    assert not list(tmp_path.iterdir())
