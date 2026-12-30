"""Blank F-solver sampling limits use the model band without freezing it."""
import hashlib
import json
from types import SimpleNamespace

import pytest

from cst_solver.parameters import ParametersMixin
from cst_solver.simulation.solver import SolverMixin
from tpc_service.errors import ServiceError
from tpc_service.sessions.model_api import dispatch, uses_fd_inherited_band


class App(ParametersMixin, SolverMixin):
    def __init__(self):
        self.history = []
        model = SimpleNamespace(add_to_history=lambda title, code: self.history.append(code))
        self.cst_file = SimpleNamespace(model3d=model)


def call(start, stop, spacing='automatic', keyword=False):
    row = dict(start=start, stop=stop, spacing=spacing, samples=3)
    settings = dict(sampling_intervals=[row])
    return dict(method='configure_fd_frequency',
                **({'kwargs': {'settings': settings}} if keyword else {'args': [settings]}))


def test_two_automatic_rows_inherit_parameterized_band():
    app = App()
    calls = [{'method': 'set_frequency_range', 'args': ['fmin', 'fmax']},
             {'method': 'configure_fd_frequency', 'args': [dict(
                 replace_intervals=True, sampling_intervals=[
                     dict(start=None, stop=None, spacing='automatic', samples=1, adaptation=True),
                     dict(start='', stop='', spacing='automatic', samples=None, adaptation=False)])]}]
    report = dispatch(app, json.loads(json.dumps(calls)))['configuration_receipts'][0]['receipt']
    assert len(app.history) == 2
    assert 'Solver.FrequencyRange "fmin", "fmax"' in app.history[0]
    assert app.history[1].splitlines() == [
        'FDSolver.ResetSampleIntervals "all"',
        'FDSolver.AddSampleInterval "", "", "1", "Automatic", True',
        'FDSolver.AddSampleInterval "", "", "", "Automatic", False']
    for row in report['requested']['sampling_intervals']:
        assert row['start'] is row['stop'] is None
    assert report['readback_verified'] is report['sampling_verified'] is False


@pytest.mark.parametrize('spacing,native', [('linear', 'Equidistant'), ('automatic', 'Automatic'),
                                            ('logarithmic', 'Logarithmic')])
@pytest.mark.parametrize('start,stop,limits', [(None, 260, '"", "260"'), (18, '', '"18", ""')])
def test_one_blank_and_one_fixed_limit(spacing, native, start, stop, limits):
    app = App()
    calls = [call(start, stop, spacing, keyword=True)]
    assert uses_fd_inherited_band(calls)
    dispatch(app, calls)
    assert app.history == [f'FDSolver.AddSampleInterval {limits}, "3", "{native}", False']


def test_zero_and_fixed_limits_remain_explicit():
    app = App()
    assert not uses_fd_inherited_band([call(0, 260)])
    dispatch(app, [call(0, None)])
    assert app.history == ['FDSolver.AddSampleInterval "0", "", "3", "Automatic", False']


@pytest.mark.parametrize('start,stop,spacing', [
    (None, None, 'single'), (1, '', 'single'), (' ', None, 'automatic'),
    (None, 'fmax', 'automatic'), (False, None, 'linear'), (None, 0, 'linear'),
    (0, None, 'logarithmic'), (None, float('inf'), 'automatic')])
def test_invalid_interval_prevents_any_batch_write(start, stop, spacing):
    bad = call(start, stop, spacing)
    if spacing == 'single':
        bad['args'][0]['sampling_intervals'][0]['samples'] = 1
    app = App()
    with pytest.raises(ServiceError):
        dispatch(app, [call(None, None), bad])
    assert not app.history


@pytest.mark.parametrize('keyword', [False, True])
def test_old_worker_rejected_before_queue_and_before_execution(tmp_path, monkeypatch, keyword):
    from tpc_service.sessions import manager as module
    from tpc_service.sessions.operations import execute
    from tpc_service.sessions.store import read, write

    manager = module.SessionManager(str(tmp_path), backend='fake')
    ref = manager.ensure('band', 'ensure')
    folder = tmp_path / ref['session_id']
    state = read(folder / 'session.json')
    state.update(status='ready', worker={'pid': 123},
                 worker_capabilities=['solver-settings-no-rebuild-v1', 'content-bound-settings-history-v1'])
    write(folder / 'session.json', state)
    monkeypatch.setattr(module, 'alive', lambda *a: True)
    monkeypatch.setattr(manager, '_launch', lambda *a: pytest.fail('Worker launch'))
    calls = [call(1, 2), call('', None, keyword=keyword)]
    digest = hashlib.sha256(json.dumps(calls, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    params = dict(project_id='p', stage_id='band', calls=calls, preview_digest=digest)
    with pytest.raises(ServiceError) as exc:
        manager.submit(ref['session_id'], ref['credential'], 'band', 'model_api', params)
    assert exc.value.code == 'workflow_worker_upgrade_required'
    assert not list((folder / 'jobs').glob('*.json'))
    runtime = SimpleNamespace(folder=folder, backend='cst', state=lambda: state,
                              project=lambda *a: pytest.fail('Project access'))
    with pytest.raises(ServiceError) as exc:
        execute(runtime, dict(operation='model_api', params=params))
    assert exc.value.code == 'workflow_worker_upgrade_required'
    state['worker_capabilities'].append('fd-inherit-model-band-v1')
    write(folder / 'session.json', state)
    monkeypatch.setattr(manager, '_launch', lambda *a: None)
    job = manager.submit(ref['session_id'], ref['credential'], 'band', 'model_api', params)
    assert job['status'] == 'queued'
