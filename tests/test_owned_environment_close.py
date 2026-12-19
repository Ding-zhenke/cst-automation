"""Offline DE ownership and closure tests. No native SDK calls."""
from types import SimpleNamespace

import pytest

from tpc_service.errors import ServiceError
from tpc_service.sessions import SessionManager, environment_close as release
from tpc_service.sessions.native import Runtime, file_digest
from tpc_service.sessions.validation import validate


@pytest.fixture
def de(tmp_path, monkeypatch):
    manager = SessionManager(str(tmp_path.resolve()))
    binding = manager.ensure('test', 'test')
    runtime = Runtime(tmp_path / binding['session_id'], 'cst')
    identity = dict(pid=17, started=11, image='CST')
    path = tmp_path / 'owned.cst'
    path.write_bytes(b'baseline')
    record = dict(path=str(path), saved=True, saved_digest=file_digest(path), project_id='p')
    runtime.update(environment=identity, status='ready', projects={'p': record})
    opened = [str(path)]
    events = []
    de = SimpleNamespace(runtime=runtime, manager=manager, binding=binding, identity=identity,
                         path=str(path), opened=opened, events=events, live=True, busy=False)
    def close():
        events.append('DE')
        de.live = False
    def close_tab():
        events.append('tab')
        opened.remove(str(path))
    tab = SimpleNamespace(filename=lambda: str(path), close=close_tab, activate=lambda: None,
                          model3d=SimpleNamespace(is_solver_running=lambda timeout: de.busy))
    project = SimpleNamespace(pid=17, close=close, list_open_projects=lambda: opened,
                              get_open_project=lambda p: tab)
    runtime.app = SimpleNamespace(project=project)
    runtime.environment = lambda: pytest.fail('close must never start a DE or restore tabs')
    runtime.project = lambda *args: pytest.fail('close must never reopen a project')
    def save(app, key):
        assert app.cst_file is tab and key == 'p'
        events.append('save')
        return record
    runtime.save = save
    monkeypatch.setattr(release, 'alive', lambda i: de.live and i == identity)
    return de


def run(de, op='close_project', **params):
    return de.runtime.execute(dict(job_id='close', operation=op, params=params))


def test_release_last_tab_and_leave_session_reusable(de):
    result = run(de, project_id='p', release_if_empty=True)
    assert de.events == ['save', 'tab', 'DE']
    assert result['environment_closed'] and result['released_environment'] == de.identity
    state = de.runtime.state()
    assert state['status'] == 'ready' and state['environment'] is None
    assert state['projects']['p']['tab_closed'] and de.runtime.app is None
    again = run(de, project_id='p', release_if_empty=True)
    assert again['release_reason'] == 'no_registered_environment'
    assert len(de.events) == 3


def test_retired_failed_draft_can_release_empty_environment(de):
    de.opened.clear()
    record = de.runtime.state()['projects']['p']
    de.runtime.update(projects={}, retired_projects={'p': dict(record, tab_closed=True)})
    result = run(de, project_id='p', release_if_empty=True)
    assert result['already_closed'] and result['environment_closed'] and de.events == ['DE']


def test_default_keeps_environment_until_explicit_close(de):
    assert not run(de, project_id='p')['environment_closed']
    assert run(de, 'close')['release_reason'] == 'exit_verified'
    assert de.events == ['save', 'tab', 'DE']


def test_close_all_saves_only_active_project(de):
    records = de.runtime.state()['projects']
    records['old'] = dict(tab_closed=True, path='gone.cst')
    de.runtime.update(projects=records)
    assert run(de, 'close')['saved_projects'] == ['p']
    assert de.events == ['save', 'DE']


def test_leave_foreign_tab_open(de):
    de.opened.append(de.path + '.other')
    with pytest.raises(ServiceError, match='Open tabs differ'):
        run(de, 'close')
    assert not de.events
    result = run(de, project_id='p', release_if_empty=True)
    assert result['release_reason'] == 'native_tabs_remain' and not result['environment_closed']
    assert de.events == ['save', 'tab']


def test_missing_or_busy_tab_never_reopened(de):
    de.busy = True
    with pytest.raises(ServiceError, match='idle'):
        run(de, 'close')
    de.opened.clear()
    with pytest.raises(ServiceError, match='not open'):
        run(de, project_id='p', release_if_empty=True)
    assert not de.events


def test_surviving_process_never_reported_closed(de, monkeypatch):
    monkeypatch.setattr(release, 'EXIT_TIMEOUT', 0)
    de.runtime.app.project.close = lambda: None
    with pytest.raises(ServiceError, match='still running'):
        run(de, project_id='p', release_if_empty=True)
    assert de.runtime.state()['environment'] == de.identity


def test_absent_process_and_ambiguous_identity(de, monkeypatch):
    de.live = False
    original = release.alive
    def denied(identity):
        raise PermissionError('identity unavailable')
    monkeypatch.setattr(release, 'alive', denied)
    with pytest.raises(PermissionError):
        run(de, 'close')
    monkeypatch.setattr(release, 'alive', original)
    result = run(de, 'close')
    assert result['already_exited'] and not result['saved'] and not de.events


def test_idle_release_is_explicit_and_separate_from_offline_retirement():
    for params in ({'release_if_empty': 1}, {'release_if_empty': True, 'retire': True}):
        with pytest.raises(ServiceError):
            validate('close_project', dict(project_id='p', **params))
