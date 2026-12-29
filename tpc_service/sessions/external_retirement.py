"""Offline retirement of an explicitly authorized, already closed working path."""

import os
import re
import stat
import time
from pathlib import Path

from tpc_service.errors import ServiceError
from .formal_paths import PROJECT_OPERATIONS, same_path, working_path as resolve_working_path
from .native import file_digest
from .project_lifecycle import path_key
from .store import digest, identifier, lock, read, write


ACTIVE = {'queued', 'running', 'needs_reconcile'}


def _require(ok, code, message):
    if not ok:
        raise ServiceError(code, message)


def _read_jobs(folder, session_id):
    jobs = {}
    for journal in (folder / 'jobs').glob('*.json'):
        row = read(journal)
        _require(row and row.get('job_id') == journal.stem and row.get('session_id') == session_id,
                 'session_job_journal_missing', 'Missing or mismatched job journal')
        jobs[journal.stem] = row
    entries = (read(folder / 'job-index.json') or {}).get('entries', {})
    _require(set(entries) <= jobs.keys(), 'session_job_journal_missing', 'An indexed job journal is missing')
    return jobs


def _close_receipt(jobs, job_id, project_id):
    # The old native close result carries project ID and flags, but no path or
    # digest. Bind it to the current registration using the latest actual close.
    def actual_close(job):
        result = job.get('result') or {}
        params = job.get('params') or {}
        return (job.get('operation') == 'close_project' and job.get('status') == 'succeeded'
                and not job.get('error') and type(job.get('sequence')) is int
                and params.get('project_id') == result.get('project_id') == project_id
                and params.get('retire', False) is False
                and result.get('backend') == 'cst' and result.get('saved') is True
                and result.get('tab_closed') is True
                and result.get('retired') is False and not result.get('already_closed'))

    latest = max((j for j in jobs.values() if actual_close(j)),
                 key=lambda j: j['sequence'], default={})
    _require(latest.get('job_id') == job_id, 'session_retirement_requires_closed',
             'Supply the latest successful native close_project job for this project')
    return latest


def _unlinked_stat(path):
    attrs = path.lstat()
    _require(not stat.S_ISLNK(attrs.st_mode) and
             not (getattr(attrs, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
             'session_retirement_scope', 'Linked or reparse-point paths cannot be retired')
    _require(not stat.S_ISREG(attrs.st_mode) or attrs.st_nlink == 1,
             'session_retirement_scope', 'A hard-linked file cannot be retired')
    return attrs


def _check_project_paths(path, expected_digest):
    for parent in reversed(path.parents):
        _unlinked_stat(parent)
    before = _unlinked_stat(path)
    _require(stat.S_ISREG(before.st_mode) and path.resolve(strict=True) == path,
             'session_retirement_scope', 'An exact canonical .cst file is required')
    paired = path.with_suffix('')
    try:
        paired_stat = _unlinked_stat(paired)
    except FileNotFoundError:
        paired_stat = None
    if paired_stat is not None:
        _require(stat.S_ISDIR(paired_stat.st_mode), 'session_retirement_scope',
                 'Expected the same-name CST companion directory')
        directories = [paired]
        while directories:
            with os.scandir(directories.pop()) as entries:
                for entry in entries:
                    child = Path(entry.path)
                    info = _unlinked_stat(child)
                    if stat.S_ISDIR(info.st_mode):
                        directories.append(child)
                    else:
                        _require(stat.S_ISREG(info.st_mode), 'session_retirement_scope',
                                 'Special files in the CST companion directory require review')
    matches = file_digest(path) == expected_digest
    after = _unlinked_stat(path)
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    _require(matches and all(getattr(before, field) == getattr(after, field) for field in fields),
             'session_digest_mismatch', 'Reviewed saved .cst differs from disk')
    return str(paired) if paired_stat is not None else None


def _check_claims(folder, state, jobs, project_id, path, *, own):
    paired = Path(path_key(path.with_suffix('')))

    def conflicts(value):
        if not value:
            return False
        other = Path(path_key(value))
        return (same_path(other, path) or other == paired or paired in other.parents
                or (other.suffix.lower() in ('.cst', '.prj') and other.with_suffix('') in path.parents))

    for group in ('projects', 'retired_projects'):
        for identity, record in state.get(group, {}).items():
            if own and group == 'projects' and identity == project_id:
                continue
            if conflicts(record.get('path')) or conflicts(record.get('source_path')):
                raise ServiceError('session_retirement_scope', 'Another project references the process path or companion directory')
    for job in jobs.values():
        if job['operation'] in PROJECT_OPERATIONS and job['status'] in ACTIVE | {'failed'}:
            params = job['params']
            if conflicts(resolve_working_path(folder, params)) or conflicts(params.get('source_path')):
                raise ServiceError('session_retirement_scope', 'An accepted or unresolved project request shares the retirement paths')


def retire(manager, session_id, credential, project_id, *, working_path, expected_digest,
           close_job_id, confirm_idle=None, confirm_tab_closed, confirm_process_project, review_note):
    """Move the exact registration, keeping the native close journal and files intact."""
    folder = manager._folder(session_id)
    identifier(project_id)
    identifier(close_job_id)
    path = Path(working_path) if isinstance(working_path, (str, Path)) else Path()
    _require(path.is_absolute() and '..' not in path.parts and path.suffix.lower() == '.cst'
             and '\x00' not in str(path) and manager.root not in path.parents,
             'invalid_session_argument', 'Supply the absolute external working .cst path')
    _require(isinstance(expected_digest, str) and re.fullmatch(r'[a-f0-9]{64}', expected_digest)
             and isinstance(review_note, str) and 0 < len(review_note.strip()) <= 1000,
             'invalid_session_argument', 'Explicit saved SHA-256 and review note required')
    _require((confirm_idle is None or confirm_idle is True) and confirm_tab_closed is True and confirm_process_project is True,
             'session_review_required', 'Confirm closed tab and process-project scope')
    request = dict(project_id=project_id, working_path=str(path), expected_digest=expected_digest,
                   close_job_id=close_job_id, review_note=review_note)
    fingerprint = digest(request)
    with lock(manager.root / 'registry.lock'), lock(folder / 'state.lock'):
        state = manager._state(folder, credential)
        _require(state['backend'] == 'cst', 'session_backend_mismatch', 'A native CST close receipt is required')
        previous = state.get('retired_projects', {}).get(project_id)
        if previous:
            review = previous.get('retirement_review') or {}
            _require(project_id not in state['projects'] and review.get('request_digest') == fingerprint,
                     'session_retirement_scope', 'Existing retirement has a different scope or receipt')
            return {**review['receipt'], 'already_retired': True}
        diagnostics = state.get('runtime_diagnostics') or {}
        _require(state['status'] == 'ready' and not any(state.get(key) for key in
                 ('uncertain_jobs', 'launch_intent', 'close_requested', 'worker_upgrade'))
                 and diagnostics.get('state', 'clear') == 'clear' and not diagnostics.get('attention_required'),
                 'session_busy', 'Retirement requires a ready session without unknown work or dialog state')
        jobs = _read_jobs(folder, session_id)
        _require(not any(job['status'] in ACTIVE for job in jobs.values()) and not any(
                 (read(p) or {}).get('pending') is True for p in (folder / 'model3d_abort').glob('*.json')),
                 'session_busy', 'Pending work or stop review prevents retirement')
        record = state['projects'].get(project_id, {})
        grant = record.get('path_authorization') or {}
        _require(record.get('project_id') == project_id and record.get('lifetime') == 'working'
                 and Path(record.get('path', '')) == path and Path(grant.get('working_path', '')) == path
                 and grant.get('operation') in PROJECT_OPERATIONS,
                 'session_retirement_scope', 'Retirement requires the exact explicitly registered external working path')
        _require(record.get('saved') is True and record.get('tab_closed') is True,
                 'session_retirement_requires_closed', 'Project must be saved and closed in its current registration')
        _require(record.get('saved_digest') == expected_digest,
                 'session_digest_mismatch', 'Requested digest differs from the registered save')
        closed = _close_receipt(jobs, close_job_id, project_id)
        result = closed['result']
        if result.get('environment_closed') is not False:
            identity = result.get('released_environment')
            _require(result.get('environment_closed') is True and state.get('environment') is None
                     and closed['params'].get('release_if_empty') is True
                     and result.get('release_reason') == 'exit_verified' and isinstance(identity, dict)
                     and type(identity.get('pid')) is int and identity['pid'] > 0
                     and identity.get('started') and identity.get('image'),
                     'session_retirement_requires_closed', 'Missing verified native exit for the last tab')

        _check_claims(folder, state, jobs, project_id, path, own=True)
        for state_path in manager.root.glob('ses-*/session.json'):
            other_folder = state_path.parent
            if other_folder == folder:
                continue
            with lock(other_folder / 'state.lock'):
                other = read(state_path)
                _require(other is not None, 'session_retirement_scope', 'Another registration could not be checked')
                _check_claims(other_folder, other, _read_jobs(other_folder, other_folder.name),
                              project_id, path, own=False)
        try:
            paired = _check_project_paths(path, expected_digest)
        except OSError as exc:
            raise ServiceError('session_retirement_scope', 'Process path or companion directory could not be verified') from exc
        receipt = dict(project_id=project_id, path=str(path), companion_directory=paired,
                       saved=True, saved_digest=expected_digest, tab_closed=True, already_closed=True,
                       retired=True, already_retired=False, close_job_id=close_job_id,
                       environment_closed=False, files_deleted=False,
                       idle_asserted_by_caller=confirm_idle is True, idle_verified=False, backend='cst')
        state.setdefault('retired_projects', {})[project_id] = dict(record, retirement_review={
            'request_digest': fingerprint, 'review_note': review_note, 'expected_digest': expected_digest,
            'idle_asserted_by_caller': confirm_idle is True, 'idle_verified': False,
            'tab_closed_asserted_by_caller': True, 'process_project_asserted_by_caller': True,
            'closed_evidence': 'native_close_project_receipt', 'close_job_id': close_job_id,
            'close_receipt_digest': digest(closed), 'retired_at': time.time(),
            'files_deleted': False, 'receipt': receipt,
        })
        del state['projects'][project_id]
        write(folder / 'session.json', state)
        return receipt
