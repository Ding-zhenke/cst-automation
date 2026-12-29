"""Exercise the manager entry point entirely through synthetic on-disk receipts."""

import os
from pathlib import Path

import pytest

from tpc_service.errors import ServiceError
from tpc_service.sessions import SessionManager
from tpc_service.sessions.native import file_digest
from tpc_service.sessions.store import read, write


def native_close(session_id, **changes):
    row = dict(job_id='job-close', session_id=session_id, sequence=3, operation='close_project',
               params={'project_id': 'probe'}, status='succeeded', error=None,
               result=dict(project_id='probe', saved=True, tab_closed=True, retired=False,
                           environment_closed=False, backend='cst'))
    row.update(changes)
    return row


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    manager = SessionManager(str(tmp_path / 'sessions'), backend='cst')
    ref = manager.ensure('owner', 'owner')
    sid = ref['session_id']
    folder = manager.root / sid
    path = tmp_path / 'project' / 'probe.cst'
    path.parent.mkdir()
    path.write_bytes(b'reviewed CST data')
    companion = path.with_suffix('')
    companion.mkdir()
    (companion / 'evidence.txt').write_text('keep')
    checksum = file_digest(path)
    project = dict(project_id='probe', path=str(path), lifetime='working', saved=True,
                   tab_closed=True, saved_digest=checksum, source_path=None,
                   path_authorization={'working_path': str(path), 'operation': 'adopt_project'})
    state_path = folder / 'session.json'
    state = read(state_path)
    state.update(status='ready', projects={'probe': project}, sequence=3)
    write(state_path, state)
    write(folder / 'jobs/job-close.json', native_close(sid))
    monkeypatch.setattr(manager, '_launch', lambda *a, **kw: pytest.fail('Native worker launch'))
    request = dict(session_id=sid, credential=ref['credential'], project_id='probe', working_path=path,
                   expected_digest=checksum, close_job_id='job-close', confirm_idle=True,
                   confirm_tab_closed=True, confirm_process_project=True, review_note='Approved process copy')
    return manager, folder, path, request


@pytest.mark.parametrize('issue', [None, 'missing_id', 'reason', 'implicit', 'still_registered'])
def test_last_tab_verified_exit(scenario, issue):
    manager, folder, path, request = scenario
    journal = folder / 'jobs/job-close.json'
    job = read(journal)
    identity = dict(pid=42, started=1, image='cst')
    job['params']['release_if_empty'] = issue != 'implicit'
    job['result'].update(environment_closed=True, released_environment=identity,
                         release_reason='already_exited' if issue == 'reason' else 'exit_verified')
    if issue == 'missing_id':
        identity.pop('started')
    if issue == 'still_registered':
        state = folder / 'session.json'
        write(state, dict(read(state), environment=identity))
    write(journal, job)
    if issue:
        with pytest.raises(ServiceError, match='verified native exit'):
            manager.retire_closed_working_project(**request)
    else:
        assert manager.retire_closed_working_project(**request)['retired']
    assert read(journal) == job and path.exists()


def test_offline_receipt_and_idempotency(scenario):
    manager, folder, path, request = scenario
    close_path = folder / 'jobs/job-close.json'
    before_close = close_path.read_bytes()
    manager_state = read(folder / 'session.json')
    out = manager.retire_closed_working_project(**request)
    assert out['retired'] and out['already_closed'] and not out['already_retired']
    assert not out['files_deleted'] and not out['idle_verified']
    assert out['close_job_id'] == 'job-close'
    assert Path(out['companion_directory']) == path.with_suffix('')
    new_state = read(folder / 'session.json')
    assert new_state['projects'] == {}
    assert new_state['worker'] == manager_state['worker']
    assert new_state['environment'] == manager_state['environment']
    review = new_state['retired_projects']['probe']['retirement_review']
    assert len(review['close_receipt_digest']) == 64
    assert close_path.read_bytes() == before_close
    assert file_digest(path) == request['expected_digest']
    assert (path.with_suffix('') / 'evidence.txt').read_text() == 'keep'
    path.unlink()  # Independent synthetic caller cleanup.
    assert manager.retire_closed_working_project(**request) == dict(out, already_retired=True)
    assert read(folder / 'session.json') == new_state
    with pytest.raises(ServiceError, match='different scope'):
        manager.retire_closed_working_project(**dict(request, review_note='different request'))


@pytest.mark.parametrize('issue', [
    'credential', 'path', 'relative', 'digest', 'changed_file', 'grant', 'active_tab', 'temporary',
    'approval', 'closed_approval', 'idle_approval', 'fenced', 'unknown', 'launch', 'handoff', 'dialog',
    'queued', 'running', 'needs_reconcile', 'stop_pending', 'close_missing', 'close_failed',
    'already_closed', 'offline_close', 'close_wrong_project', 'superseded', 'alias_record',
    'foreign_project', 'foreign_retired', 'foreign_source', 'pending_claim', 'hardlink', 'linked_data',
])
def test_retirement_refuses_without_editing_registry_or_results(scenario, issue):
    manager, folder, path, request = scenario
    state_path = folder / 'session.json'
    state = read(state_path)
    record = state['projects']['probe']
    close = read(folder / 'jobs/job-close.json')
    if issue == 'credential':
        request['credential'] = 'wrong'
    if issue == 'path':
        request['working_path'] = path.with_name('different.cst')
    if issue == 'relative':
        request['working_path'] = Path('probe.cst')
    if issue == 'digest':
        request['expected_digest'] = '0' * 64
    if issue == 'changed_file':
        path.write_bytes(b'new')
    if issue == 'grant':
        record.pop('path_authorization')
    if issue == 'active_tab':
        record['tab_closed'] = False
    if issue == 'temporary':
        record['lifetime'] = 'temporary'
    if issue in ('approval', 'closed_approval', 'idle_approval'):
        key = {'approval': 'confirm_process_project', 'closed_approval': 'confirm_tab_closed',
               'idle_approval': 'confirm_idle'}[issue]
        request[key] = False
    if issue == 'fenced':
        state['status'] = 'needs_reconcile'
    if issue == 'unknown':
        state['uncertain_jobs'] = ['unknown']
    if issue == 'launch':
        state['launch_intent'] = True
    if issue == 'handoff':
        state['worker_upgrade'] = {'phase': 'starting'}
    if issue == 'dialog':
        state['runtime_diagnostics'] = {'state': 'blocked_by_dialog'}
    if issue in ('queued', 'running', 'needs_reconcile'):
        write(folder / 'jobs/job-other.json', dict(close, job_id='job-other', sequence=4, status=issue))
    if issue == 'stop_pending':
        write(folder / 'model3d_abort/stop.json', {'pending': True})
    if issue == 'close_missing':
        request['close_job_id'] = 'job-missing'
    if issue == 'close_failed':
        close.update(status='failed', error={'code': 'cst_dialog_blocked'})
    if issue == 'already_closed':
        close['result']['already_closed'] = True
    if issue == 'offline_close':
        close['result']['backend'] = 'fake'
    if issue == 'close_wrong_project':
        close['params']['project_id'] = 'another'
    if issue == 'superseded':
        write(folder / 'jobs/job-new-close.json', dict(close, job_id='job-new-close', sequence=4))
    if issue == 'alias_record':
        state['projects']['alias'] = dict(record, project_id='alias')
    if issue.startswith('foreign_') or issue == 'pending_claim':
        ref = manager.ensure('other', 'other')
        other_folder = manager.root / ref['session_id']
        other_state = read(other_folder / 'session.json')
        if issue == 'pending_claim':
            write(other_folder / 'jobs/job-adopt.json', dict(
                job_id='job-adopt', session_id=ref['session_id'], operation='adopt_project', status='failed',
                params={'project_id':'foreign', 'working_path':str(path), 'authorize_working_path':True}))
        else:
            group = 'retired_projects' if issue == 'foreign_retired' else 'projects'
            other = dict(record, project_id='foreign')
            if issue == 'foreign_source':
                other.update(path=str(path.with_name('foreign.cst')), source_path=str(path))
            other_state[group] = {'foreign': other}
            write(other_folder / 'session.json', other_state)
    if issue in ('hardlink', 'linked_data'):
        alias = path.with_name('alias.cst') if issue == 'hardlink' else path.with_suffix('') / 'alias'
        os.link(path, alias)
    write(state_path, state)
    write(folder / 'jobs/job-close.json', close)
    before = state_path.read_bytes(), path.read_bytes()
    with pytest.raises(ServiceError):
        manager.retire_closed_working_project(**request)
    assert (state_path.read_bytes(), path.read_bytes()) == before
