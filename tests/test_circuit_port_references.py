"""Reference-terminal configuration preserves topology and physical port count."""
import copy
from types import SimpleNamespace

import pytest

from cst_solver.circuit.api import CircuitAPI
from cst_solver.circuit.adapter import CircuitError


@pytest.fixture
def rig(tmp_path):
    path = tmp_path / 'cell.cst'
    path.write_bytes(b'fixture')
    state = {'enabled': False, 'kind': 'CST Microwave Studio Schematic Block',
             'files': [str(path.resolve())], 'nets': [], 'unknown': [], 'connected': False,
             'nonref': 2, 'setter_calls': []}

    def pins():
        names = ['1', '2'] + (['1_ref', '2_ref'] if state['enabled'] else [])
        return [{'pin_name': name, 'display_pin_name': name, 'pin_index': i,
                 'port_index': i, 'reference': 'unknown', 'mode': 'unknown'} for i, name in enumerate(names)]

    def setter(value):
        state['setter_calls'].append(value)
        state['enabled'] = value

    native = SimpleNamespace(DoesExist=lambda: True,
        GetDifferentialPorts=lambda: state['enabled'], SetDifferentialPorts=setter,
        GetNumberOfPorts=lambda: len(pins()), GetNumberOfPins=lambda: len(pins()),
        GetNumberOfNonReferencePorts=lambda: state['nonref'],
        IsPinConnected=lambda index: state['connected'])
    snapshot = lambda: {'blocks': [{'name': 'cell', 'type': state['kind'],
        'files': list(state['files']), 'pins': pins()}], 'nets': copy.deepcopy(state['nets']),
        'unknown': list(state['unknown'])}
    adapter = SimpleNamespace(inspect=snapshot, select=lambda kind, name: native)
    app = SimpleNamespace(cst_file=SimpleNamespace(filename=lambda: str(path)))
    return CircuitAPI(app, adapter=adapter), state, native, path


def expose(api, **changes):
    return api.expose_em_port_references('cell', expected_pins=['1', '2'],
        **dict(allow_layout_reset=True, **changes))


def test_exposes_reference_pins_with_explicit_layout_reset(rig):
    api, state, _, _ = rig
    out = expose(api)
    assert state['setter_calls'] == [True]
    assert out['native_pin_readback_verified'] is True and out['changed'] is True
    assert out['before']['nonreference_port_count'] == out['after']['nonreference_port_count'] == 2
    assert [p['pin_name'] for p in out['after']['pins']] == ['1', '2', '1_ref', '2_ref']
    assert out['after']['nets'] == []
    assert out['em_port_mapping_verified'] is False and out['solver_verified'] is False


def test_existing_reference_state_is_observed_without_mutating_connected_block(rig):
    api, state, _, _ = rig
    state.update(enabled=True, connected=True)
    out = api.expose_em_port_references('cell', expected_pins=['1', '2', '1_ref', '2_ref'])
    assert out['changed'] is False and state['setter_calls'] == []


@pytest.mark.parametrize('problem', ['no_reset_permission', 'connected_pin', 'connected_net',
    'unknown_nets', 'missing_pins', 'external_source', 'file_block', 'changed_pins', 'missing_getter'])
def test_preflight_refuses_before_native_mutation(rig, problem):
    api, state, native, path = rig
    kwargs = {'expected_pins': ['1', '2'], 'allow_layout_reset': True}
    if problem == 'no_reset_permission':
        kwargs['allow_layout_reset'] = False
    elif problem == 'connected_pin':
        state['connected'] = True
    elif problem == 'connected_net':
        state['nets'] = [{'name': 'net', 'subnets': [[('Block', 'cell', 0), ('Block', 'R', 0)]]}]
    elif problem == 'unknown_nets':
        state['unknown'] = [{'field': 'nets', 'error': 'native unavailable'}]
    elif problem == 'missing_pins':
        api.adapter.inspect = lambda: {'blocks': [{'name': 'cell', 'type': state['kind'],
            'files': state['files'], 'pins': None}], 'nets': []}
    elif problem == 'external_source':
        state['files'] = [str(path.parent / 'other.cst')]
    elif problem == 'file_block':
        state['kind'] = 'CSTMWSFile'
    elif problem == 'changed_pins':
        kwargs['expected_pins'] = ['2', '1']
    elif problem == 'missing_getter':
        del native.GetNumberOfNonReferencePorts
    with pytest.raises(CircuitError) as caught:
        api.expose_em_port_references('cell', **kwargs)
    assert caught.value.code == 'circuit_topology_invalid'
    assert state['setter_calls'] == []


@pytest.mark.parametrize('failure', ['setter', 'state', 'port_count', 'nets'])
def test_partial_native_change_is_reported_without_retry(rig, failure):
    api, state, native, _ = rig
    setter = native.SetDifferentialPorts
    def fail(value):
        setter(value)
        if failure == 'setter':
            raise RuntimeError('partial native write')
        if failure == 'state':
            state['enabled'] = False
        elif failure == 'port_count':
            state['nonref'] = 3
        elif failure == 'nets':
            state['nets'] = [{'name': 'unexpected', 'subnets': []}]
    native.SetDifferentialPorts = fail
    with pytest.raises(CircuitError) as caught:
        expose(api)
    assert caught.value.code == 'circuit_build_partial'
    assert caught.value.details['attempted'] is True and state['setter_calls'] == [True]


def test_standalone_service_cannot_open_project_for_port_reference_mutation(rig):
    from tpc_service.circuit import register_circuit_handlers
    _, _, _, path = rig
    handlers = {}
    service = SimpleNamespace(workdir=str(path.parent), register_workflow=lambda name, routes, **kw: handlers.update(routes))
    register_circuit_handlers(service, app_factory=lambda path: pytest.fail('Must use the owned project'))
    out = handlers['build'](project={'path': str(path)}, params={'operation': 'expose_em_port_references',
        'block_name': 'cell', 'expected_pins': ['1', '2'], 'allow_layout_reset': True}, job={'kind': 'build'}, backend=None)
    assert out['ok'] is False and out['error']['code'] == 'circuit_spec_invalid'


def test_owned_build_saves_configured_project_without_solving(rig):
    from tpc_service.circuit import register_circuit_handlers
    api, state, _, path = rig
    calls, handlers = [], {}
    app = SimpleNamespace(circuit=api, save=lambda: calls.append('save'), close=lambda: None)
    service = SimpleNamespace(workdir=str(path.parent), register_workflow=lambda name, routes, **kw: handlers.update(routes))
    register_circuit_handlers(service, app_factory=lambda target: app,
                              authorized_project_path=str(path), borrowed_project=True)
    out = handlers['build'](project={'path': str(path)}, params={'operation': 'expose_em_port_references',
        'block_name': 'cell', 'expected_pins': ['1', '2'], 'allow_layout_reset': True}, job={'kind': 'build'}, backend=None)
    assert out['ok'] is True and out['saved'] is True
    assert calls == ['save'] and state['setter_calls'] == [True]


def test_port_reference_request_rejects_invalid_data_without_native_api():
    api = CircuitAPI(SimpleNamespace(cst_file=None))
    for pins in (None, [], ['1', '1'], ['bad\nname']):
        with pytest.raises(ValueError):
            api.expose_em_port_references('cell', expected_pins=pins, allow_layout_reset=True)
