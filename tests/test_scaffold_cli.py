"""Scaffolding and session inspection must work without a native install."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

from cst_automation.__main__ import main
from tpc_service.sessions import SessionManager, task_cli


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('cli', [main, task_cli.main])
def test_catalog_and_brief_lookup_without_session(cli, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli(['scaffold', 'list']) == 0
    kinds = json.loads(capsys.readouterr().out)['kinds']
    assert set(kinds) == {'project', 'sweep', 'analysis', 'model'}
    assert cli(['scaffold', 'describe', 'model']) == 0
    model = json.loads(capsys.readouterr().out)
    assert set(model['templates']) == {'microstrip', 'periodic-cell'}
    assert model['default'] in model['templates']
    assert 'output/plan.json' in model['outputs']
    assert cli(['api', '扫参', '--brief', '--limit', '1']) == 0
    data = json.loads(capsys.readouterr().out)
    assert data['truncated'] and len(data['matches']) == 1
    assert data['matches'][0]['name'] in {'setup.configure_sweep', 'setup.configure_discrete_sweep'}
    assert 'parameters' in data['matches'][0]['signature']
    assert 'documentation' not in data['matches'][0]
    assert data['matches'][0]['preconditions']
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('name, module', [
    ('inspect_owned_run', 'cst_solver.run_status'), ('read_saved_options', 'cst_solver.mesh_input')])
def test_brief_finds_diagnostic_apis(name, module, capsys):
    assert main(['api', name, '--brief']) == 0
    match = json.loads(capsys.readouterr().out)['matches'][0]
    assert match['import_path'] == f'{module}.{name}'
    assert match['signature'].startswith('(')


@pytest.mark.parametrize('name', ['check_workflow', 'check_cases'])
def test_discovery_points_to_real_skill_script(name, capsys):
    assert main(['api', name, '--brief']) == 0
    script = json.loads(capsys.readouterr().out)['scripts'][0]
    path = ROOT / script['path']
    assert path.is_file() and path.stem == name
    assert 'manifest' in script['usage']


def test_init_refuses_unrecognized_template_or_existing_destination(tmp_path, capsys):
    target = tmp_path / 'existing'
    assert main(['init', 'project', str(target), '--template', 'grid']) == 2
    assert not target.exists()
    target.mkdir()
    assert main(['init', 'project', str(target)]) == 1
    assert not list(target.iterdir())
    previous = target / 'workflow.json'
    previous.write_bytes(b'important')
    assert main(['init', 'project', str(target)]) == 1
    assert previous.read_bytes() == b'important'


@pytest.mark.parametrize('kind, template', [
    ('project', 'workflow'), ('model', 'microstrip'), ('model', 'periodic-cell'),
    ('sweep', 'two-state'), ('sweep', 'grid'), ('analysis', 'sparameter')])
def test_advertised_starters_have_local_inputs_and_no_initial_results(kind, template, tmp_path, capsys):
    root = tmp_path / '新建' / template
    assert task_cli.main(['init', kind, str(root), '--template', template]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert all((root / file).is_file() for file in receipt['inputs'])
    assert (root / receipt['command'].split()[1]).is_file()
    assert not list((root / 'output').iterdir())


def _run_project(root, *args, success=True):
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING='utf-8')
    result = subprocess.run(
        [sys.executable, '-B', str(root / 'project.py'), *args], cwd=root.parent,
        capture_output=True, encoding='utf-8', env=env, timeout=30,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    assert (result.returncode == 0) == success, (result.stdout, result.stderr)
    return json.loads(result.stdout)


def test_project_starts_with_no_authorization_or_evidence(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert task_cli.main(['init', 'project']) == 0
    root = tmp_path / 'project'
    assert Path(json.loads(capsys.readouterr().out)['directory']) == root
    workflow = json.loads((root / 'workflow.json').read_text(encoding='utf-8'))
    check = runpy.run_path(str(ROOT / 'skills/cst-sessions/scripts/check_workflow.py'))['check']
    result = check(workflow, 'before_em', root)
    assert result['blockers'][0]['code'] == 'missing_observation'
    assert not result['consistent']
    summary = _run_project(root, '--summary')
    assert summary['session_status'] is None
    assert json.loads((root / 'output/summary.json').read_text(encoding='utf-8')) == summary
    assert _run_project(root, '--status', success=False)['ok'] is False


def test_project_reads_only_original_session_and_keeps_credentials_external(tmp_path):
    root = tmp_path / '项目 1'
    assert main(['init', 'project', str(root), '--template', 'workflow']) == 0
    session_root = tmp_path / 'sessions'
    manager = SessionManager(session_root, backend='fake')
    ref = manager.ensure('original', 'initial')
    reference = tmp_path / 'private.json'
    reference.write_text(json.dumps(ref), encoding='utf-8')
    manifest = root / 'workflow.json'
    workflow = json.loads(manifest.read_text(encoding='utf-8'))
    workflow['identity'] = {'project_id': 'demo', 'recovery_reference': str(reference)}
    manifest.write_text(json.dumps(workflow), encoding='utf-8')
    local = root / 'local.json'
    local.write_text(json.dumps(dict(session_root=str(session_root), backend='fake',
                                     request_id='never-submitted')), encoding='utf-8')
    status = _run_project(root, '--status')
    assert status['session_id'] == ref['session_id'] and status['session_status'] == 'allocated'
    assert status['submission_state'] == 'not_found'
    assert not status['project_registered']
    assert json.loads((root / 'output/history.jsonl').read_text(encoding='utf-8')) == status
    assert ref['credential'] not in json.dumps(status)
    assert manager.status(ref['session_id'], ref['credential'])['jobs'] == []
    jobs = session_root / ref['session_id'] / 'jobs'
    jobs.mkdir(exist_ok=True)
    job = dict(job_id='job-1', params={'project_id': 'demo'}, status='running',
               operation='solve', result={'large_or_sensitive': ref['credential']})
    (jobs / 'job-1.json').write_text(json.dumps(job), encoding='utf-8')
    local.write_text(json.dumps(dict(session_root=str(session_root), backend='fake',
                                     job_id='job-1')), encoding='utf-8')
    status = _run_project(root, '--status')
    assert status['job_id'] == 'job-1' and status['job_status'] == 'running'
    assert status['pending_jobs'] == 1
    assert ref['credential'] not in (root / 'output/history.jsonl').read_text(encoding='utf-8')
    workflow['identity']['project_id'] = 'another'
    manifest.write_text(json.dumps(workflow), encoding='utf-8')
    assert _run_project(root, '--status', success=False)['ok'] is False
    wrong = tmp_path / 'wrong'
    local.write_text(json.dumps(dict(session_root=str(wrong), backend='fake')), encoding='utf-8')
    assert _run_project(root, '--status', success=False)['ok'] is False
    assert not wrong.exists()
