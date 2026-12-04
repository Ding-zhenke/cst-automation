from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cst_solver.simulation.solver import SolverMixin
from tpc_service.errors import ServiceError
from tpc_service.sessions import optimizer
from tpc_service.sessions.store import write
from tpc_service.sessions.validation import validate


PARAMETERS = {f'p{i}': {'min': i, 'max': i + 2, 'initial': i + 1} for i in range(6)}
GOALS = [
    dict(s_parameter='S1,1', operator='<', target_db=-15, band=[135, 150], weight=2),
    dict(s_parameter='S2,1', operator='>', target_db=-1, band=[137, 148], weight=1),
]
SETTINGS = dict(parameters=PARAMETERS, goals=GOALS, max_evaluations=30)


def test_separate_native_macros_support_multivariable_trf_and_complex_db_goals():
    class App(SolverMixin):
        pass

    model = Mock()
    app = App()
    app.cst_file = SimpleNamespace(model3d=model)
    result = app.configure_optimizer(**SETTINGS)
    code = model._execute_vba_code.call_args.args[0]
    assert ' .Start\n' not in code
    assert '.SetOptimizerType "Trust_Region"' in code
    assert '.SetMaxEval 30, "Trust_Region"' in code
    assert '.SetDataStorageStrategy "All"' in code
    assert code.count('.SelectParameter "') == 6
    assert code.count('.SetGoalScalarType "magdb20"') == 2
    assert '1D Results\\S-Parameters\\S2,1' in code
    assert '.SetGoalRange 137.0, 148.0' in code
    assert '.SetGoalOperator ">"' in code
    assert '.SetGoalWeight 2.0' in code
    assert result['parameter_readback_verified'] and not result['goal_readback_verified']

    app.start_optimizer(parameters=PARAMETERS)
    code = model._execute_vba_code.call_args.args[0]
    assert '.GetParameterInitOfVaryingParameter(i)' in code
    assert code.count(' .Start\n') == 1
    assert '.Set' not in code
    model.add_to_history.assert_not_called()
    model.run_solver.assert_not_called()


@pytest.mark.parametrize('change', [
    dict(max_evaluations=True),
    dict(max_evaluations=1),
    dict(parameters={'p': dict(min=3, initial=5, max=4)}),
    dict(goals=[{**GOALS[0], 'band': [150, 140]}]),
    dict(goals=[{**GOALS[0], 'weight': float('nan')}]),
    dict(goals=[{**GOALS[0], 's_parameter': 'S1,1"\n.Start'}]),
])
def test_configuration_validation_before_queue(change):
    with pytest.raises(ServiceError):
        validate(optimizer.CONFIGURE, {'project_id': 'p', **SETTINGS, **change})


def test_launch_requires_original_configuration_at_exact_saved_digest(tmp_path, monkeypatch):
    monkeypatch.setattr(optimizer, 'alive', lambda worker: bool(worker))
    model = tmp_path / 'model.cst'
    model.write_text('saved')
    digest = optimizer.file_digest(model)
    state = {'projects': {'p': {'path': str(model), 'saved_digest': digest}},
             'worker': {'pid': 123}, 'worker_capabilities': [optimizer.CAPABILITY]}
    params = {'project_id': 'p', 'mode': optimizer.MODE, 'config_job_id': 'config'}
    validate('solve', params)
    with pytest.raises(ServiceError, match='successful configuration'):
        optimizer.preflight(tmp_path, state, 'cst', 'solve', params)
    receipt = {'operation': optimizer.CONFIGURE, 'status': 'succeeded',
               'params': {'project_id': 'p', **SETTINGS}, 'result': {'saved_digest': digest}}
    write(tmp_path / 'jobs/config.json', receipt)
    assert optimizer.preflight(tmp_path, state, 'cst', 'solve', params) == receipt
    model.write_text('changed')
    with pytest.raises(ServiceError, match='current saved digest'):
        optimizer.preflight(tmp_path, state, 'cst', 'solve', params)
    state['worker_capabilities'] = []
    with pytest.raises(ServiceError, match='compatible owning worker'):
        optimizer.preflight(tmp_path, state, 'cst', 'solve', params)


def test_worker_dispatch_config_saves_receipt_without_solver_or_rebuild(tmp_path, monkeypatch):
    from tpc_service.sessions.operations import _execute_operation
    from tpc_service.sessions.store import read

    path = str(tmp_path / 'model.cst')
    project = {'path': path}
    app = Mock()
    app.cst_file.filename.return_value = path
    app.cst_file.model3d.is_solver_running.return_value = False
    app.configure_optimizer.return_value = {'configured': True, 'started': False}
    runtime = SimpleNamespace(folder=tmp_path, backend='cst',
                              project=lambda project_id: (app, project),
                              save=Mock(return_value={'saved_digest': 'saved'}))
    monkeypatch.setattr(optimizer, '_positive_ids', lambda path: {3})
    result = _execute_operation(runtime, {
        'job_id': 'config', 'operation_id': 'config', 'fingerprint': 'payload',
        'operation': optimizer.CONFIGURE, 'params': {'project_id': 'p', **SETTINGS},
    })
    assert result['saved'] and result['run_ids_after'] == [3]
    assert read(tmp_path / 'checkpoints/config.json')['fingerprint'] == 'payload'
    app.configure_optimizer.assert_called_once_with(**SETTINGS)
    app.start_optimizer.assert_not_called()
    app.validate_model.assert_not_called()
