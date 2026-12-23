from types import SimpleNamespace
import pytest
from cst_solver.simulation.solver import SolverMixin
from tpc_service.sessions.validation import validate
from tpc_service.errors import ServiceError


def test_native_sweep_executes_outside_history_without_rebuild():
    class App(SolverMixin): pass
    app=App(); calls=[]
    def forbidden(*a, **k): pytest.fail("No history, rebuild, or ordinary solve")
    app.cst_file=SimpleNamespace(model3d=SimpleNamespace(
        _execute_vba_code=lambda code: calls.append(code), add_to_history=forbidden,
        run_solver=forbidden, full_history_rebuild=forbidden))
    app.run_parameter_sweep()
    assert calls == ['Sub Main\nWith ParameterSweep\n .StartActiveSolver True\n .Start\nEnd With\nEnd Sub']


@pytest.mark.parametrize('mode', ['native_parameter_sweep', 'solver'])
def test_solve_validates_explicit_execution_modes(mode):
    validate('solve', {'project_id':'p','mode':mode})


@pytest.mark.parametrize('mode', ['native', '', None, True])
def test_solve_rejects_unknown_execution_mode(mode):
    with pytest.raises(ServiceError): validate('solve', {'project_id':'p','mode':mode})


def test_native_mode_rejects_old_worker_before_queue_or_launch(tmp_path, monkeypatch):
    from tpc_service.sessions import manager as module
    from tpc_service.sessions.store import read, write
    manager=module.SessionManager(str(tmp_path),backend='cst')
    ref=manager.ensure('sweep','sweep'); folder=tmp_path/ref['session_id']
    state=read(folder/'session.json')
    state.update(status='ready',worker={'pid':123},worker_capabilities=[])
    write(folder/'session.json',state)
    monkeypatch.setattr(module,'alive',lambda *a:True)
    monkeypatch.setattr(manager,'_launch',lambda *a:pytest.fail('No launch'))
    with pytest.raises(ServiceError) as caught:
        manager.submit(ref['session_id'],ref['credential'],'req','solve',
                       {'project_id':'p','mode':'native_parameter_sweep'})
    assert caught.value.code=='workflow_worker_upgrade_required'
    assert not list((folder/'jobs').glob('*.json'))


def test_native_mode_rejects_bound_workflow_before_native_access(tmp_path):
    from tpc_service.sessions.workflow import preflight
    state={'projects':{'p':{'workflow':{'spec':{}},'path':str(tmp_path/'m.cst')}},'backend':'cst'}
    with pytest.raises(ServiceError,match='[Nn]ative'):
        preflight(tmp_path,state,'solve',{'project_id':'p','mode':'native_parameter_sweep'})


@pytest.mark.parametrize('mode,expected', [(None,'solver'),('native_parameter_sweep','sweep')])
def test_session_solve_dispatches_explicit_executor_and_saves_without_rebuild(tmp_path,mode,expected):
    from tpc_service.sessions.operations import _execute_operation
    events=[]
    def checked(kind):
        events.append(kind); return {'status':'succeeded'}
    app=SimpleNamespace(cst_file=SimpleNamespace(model3d=SimpleNamespace(is_solver_running=lambda **kw: False)),
        run_checked=lambda **kw:checked('solver'),
        run_parameter_sweep_checked=lambda **kw:checked('sweep'))
    record={'path':str(tmp_path/'m.cst')}
    runtime=SimpleNamespace(folder=tmp_path,backend='cst',project=lambda p:(app,record),
        save=lambda *a: events.append('save') or {'saved_digest':'s'})
    params={'project_id':'p'}
    if mode is not None: params['mode']=mode
    result=_execute_operation(runtime,{'operation':'solve','params':params})
    assert events == [expected,'save']
    assert result['saved']


def test_native_mode_execution_requires_loaded_capability(tmp_path):
    from tpc_service.sessions.operations import execute
    runtime=SimpleNamespace(folder=tmp_path,backend='cst',state=lambda:{'worker_capabilities':[]})
    with pytest.raises(ServiceError) as caught:
        execute(runtime,{'operation':'solve','params':{'project_id':'p','mode':'native_parameter_sweep'}})
    assert caught.value.code=='workflow_worker_upgrade_required'


def test_lead_lengths_one_sequence_three_cases():
    events = []
    app = SolverMixin()
    app.cst_file = SimpleNamespace(model3d=SimpleNamespace(
        add_to_history=lambda name, code: events.append(code),
        _execute_vba_code=lambda code: events.append(code)))
    app.configure_sweep('FeedLength', {'FeedLen': {
        'mode': 'linear', 'start': 50, 'stop': 150, 'samples': 3}})
    assert len(events) == 1
    assert events[0].count('.AddSequence') == 1
    assert '.AddParameter_Samples "FeedLength", "FeedLen", "50", "150", "3", "False"' in events[0]
    assert '.Start' not in events[0]
    app.run_parameter_sweep()
    assert len(events) == 2 and '.StartActiveSolver True' in events[1]


@pytest.fixture
def configured(tmp_path, monkeypatch):
    from tpc_service.sessions import manager as module
    from tpc_service.sessions.native import file_digest
    from tpc_service.sessions.store import read, write
    from tpc_service.sessions.em_sweep import CAPABILITY, RECEIPT_CAPABILITY
    manager = module.SessionManager(str(tmp_path), backend='cst')
    ref = manager.ensure('lead', 'lead')
    sid = ref['session_id']
    folder = tmp_path / sid
    path = tmp_path / 'fixture.cst'
    path.write_bytes(b'configured')
    state = read(folder / 'session.json')
    baseline = file_digest(path)
    state.update(status='ready', worker={'pid': 123}, worker_capabilities=[CAPABILITY, RECEIPT_CAPABILITY],
                 projects={'p': {'path': str(path), 'saved_digest': baseline}})
    write(folder / 'session.json', state)
    monkeypatch.setattr(module, 'alive', lambda *args: True)
    monkeypatch.setattr(manager, '_launch', lambda *args: None)
    def submit(req, operation, **kw):
        return manager.submit(sid, ref['credential'], req, operation, dict(project_id='p', **kw))
    config = submit('configure', 'configure_sweep', stage_id='feed', sequence_name='length',
                    parameters={'FeedLen': [50, 100, 150]})
    config.update(status='succeeded', result=dict(backend='cst', saved=True, saved_digest=baseline))
    write(folder / 'jobs' / (config['job_id'] + '.json'), config)
    return submit, folder, state, config, path


def test_sweep_receipt_selects_native_once_and_rechecks_before_sdk(configured):
    from tpc_service.sessions.operations import execute
    submit, folder, state, config, path = configured
    kwargs = dict(sweep_config_job_id=config['job_id'])
    run = submit('run', 'solve', **kwargs)
    assert run['params']['mode'] == 'native_parameter_sweep'
    assert submit('run', 'solve', mode='native_parameter_sweep', **kwargs)['job_id'] == run['job_id']
    assert len(list((folder / 'jobs').glob('*.json'))) == 2
    events = []
    model = SimpleNamespace(is_solver_running=lambda **kw: False)
    app = SimpleNamespace(cst_file=SimpleNamespace(model3d=model),
                          run_parameter_sweep_checked=lambda **k: events.append('start') or {'status':'succeeded'})
    runtime = SimpleNamespace(folder=folder, state=lambda: state, backend='cst',
                              project=lambda p: (app, state['projects'][p]),
                              save=lambda a, p: events.append('save') or {'saved_digest':'new'})
    model.is_solver_running = lambda **kw: True
    with pytest.raises(ServiceError) as busy:
        execute(runtime, dict(run))
    assert busy.value.code == 'session_busy' and not events
    model.is_solver_running = lambda **kw: False
    assert execute(runtime, run)['saved']
    assert events == ['start', 'save']
    path.write_bytes(b'changed')
    with pytest.raises(ServiceError) as error:
        execute(runtime, run)
    assert error.value.code == 'session_dependency_incomplete'
    assert events == ['start', 'save']


@pytest.mark.parametrize('bad', ['failed', 'other_project', 'other_operation', 'old_worker',
                                  'other_session', 'stale', 'solver', 'native_optimizer'])
def test_bad_config_rejected_before_queue(configured, bad):
    from tpc_service.sessions.store import write
    submit, folder, state, config, path = configured
    kwargs = dict(sweep_config_job_id=config['job_id'])
    if bad == 'failed':
        config['status'] = 'failed'
    elif bad == 'other_project':
        config['params']['project_id'] = 'another'
    elif bad == 'other_operation':
        config['operation'] = 'inspect'
    elif bad == 'other_session':
        config['session_id'] = 'another'
    elif bad == 'stale':
        path.write_bytes(b'changed')
    elif bad == 'old_worker':
        state['worker_capabilities'] = ['native-em-parameter-sweep-v1']
        write(folder / 'session.json', state)
    else:
        kwargs['mode'] = bad
    write(folder / 'jobs' / (config['job_id'] + '.json'), config)
    with pytest.raises(ServiceError):
        submit('run', 'solve', **kwargs)
    assert len(list((folder / 'jobs').glob('*.json'))) == 1
