"""Failed dispatch must retain its original durable request, never imply retry."""
import json

import pytest

from tpc_service.errors import ServiceError
from tpc_service.sessions import SessionManager
from tpc_service.sessions.store import write


def test_invalid_request_reports_no_submission(tmp_path):
    manager = SessionManager(str(tmp_path), backend='fake')
    ref = manager.ensure('test', 'ensure')
    with pytest.raises(ServiceError) as caught:
        manager.submit(ref['session_id'], ref['credential'], 'invalid', 'unknown')
    error = caught.value.to_dict()
    assert error['code'] == 'unknown_session_operation'
    assert error['details']['submission_state'] == 'not_submitted'
    assert error['details']['stage'] == 'validation'
    assert not list(tmp_path.rglob('job-*.json'))


def test_launch_failure_preserves_receipt_and_same_request(tmp_path, monkeypatch):
    manager = SessionManager(str(tmp_path), backend='fake')
    ref = manager.ensure('test', 'ensure')
    attempts = []
    def fail_launch(*args):
        attempts.append(True)
        raise OSError('launcher reply lost')
    monkeypatch.setattr(manager, '_launch', fail_launch)
    with pytest.raises(ServiceError) as caught:
        manager.submit(ref['session_id'], ref['credential'], 'original', 'start')
    error = caught.value.to_dict()
    assert error['details']['submission_state'] == 'submitted'
    assert error['details']['stage'] == 'dispatch'
    assert error['retryable'] is False
    assert 'original' in error['details']['next_step']
    receipt = manager.request_status(ref['session_id'], ref['credential'], 'original')
    assert receipt['job']['job_id'] == error['details']['job_id']
    repeated = manager.submit(ref['session_id'], ref['credential'], 'original', 'start')
    assert repeated['job_id'] == receipt['job']['job_id']
    assert len(attempts) == 1


def test_missing_receipt_does_not_claim_safe_to_retry(tmp_path):
    manager = SessionManager(str(tmp_path), backend='fake')
    ref = manager.ensure('test', 'ensure')
    result = manager.request_status(ref['session_id'], ref['credential'], 'unobserved')
    assert result['submission_state'] == 'not_found'
    assert result['job'] is None
    assert 'retry' in result['next_step']


@pytest.mark.parametrize('lost_part', ['journal', 'alias'])
def test_missing_old_journal_or_index_lookup_never_says_not_submitted(tmp_path, monkeypatch, lost_part):
    from tpc_service.sessions import manager as module
    from tpc_service.sessions.store import digest
    manager = SessionManager(str(tmp_path), backend='fake')
    ref = manager.ensure('test', 'ensure')
    monkeypatch.setattr(manager, '_launch', lambda *args: None)
    job = manager.submit(ref['session_id'], ref['credential'], 'original', 'start')
    folder = tmp_path / ref['session_id']
    (folder / 'jobs' / (job['job_id'] + '.json')).unlink()
    if lost_part == 'alias':
        (folder / 'requests' / (digest('original') + '.json')).unlink()
    monkeypatch.setattr(manager, '_launch', lambda *args: pytest.fail('Never replay'))
    with pytest.raises(ServiceError) as caught:
        manager.submit(ref['session_id'], ref['credential'], 'original', 'start')
    assert caught.value.code == 'session_job_journal_missing'
    assert caught.value.details['submission_state'] == 'unknown'
    assert caught.value.details['stage'] == 'receipt_lookup'
    assert 'do not' in caught.value.details['next_step']
    assert caught.value.retryable is False


def test_cli_preserves_actionable_error_without_credential(tmp_path, monkeypatch, capsys):
    from tpc_service.sessions.__main__ import main
    manager = SessionManager(str(tmp_path / 'sessions'), backend='fake')
    ref = manager.ensure('cli', 'ensure')
    reference = tmp_path / 'reference.json'
    write(reference, ref)
    args = ['--root', str(manager.root), '--backend', 'fake', '--reference', str(reference)]
    assert main(args + ['submit', '--request-id', 'bad', '--operation', 'unknown']) == 1
    stderr = capsys.readouterr().err
    error = json.loads(stderr)
    assert error['error'] == error['code'] == 'unknown_session_operation'
    assert error['details']['submission_state'] == 'not_submitted'
    assert error['details']['request_id'] == 'bad'
    assert ref['credential'] not in stderr
    assert main(args + ['request', '--request-id', 'bad']) == 0
    assert json.loads(capsys.readouterr().out)['submission_state'] == 'not_found'
