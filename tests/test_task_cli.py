"""Offline durable task CLI routing. No desktop, native worker or project access."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tpc_service import sessions
from tpc_service.errors import ServiceError
from tpc_service.sessions import task_cli


@pytest.fixture
def cli(tmp_path, monkeypatch):
    ref = tmp_path / '引用.json'
    ref.write_text(json.dumps(dict(root=str(tmp_path.resolve()), session_id='original',
                                   credential='private-value')), encoding='utf-8')
    owner = ['--root', str(tmp_path), '--reference', str(ref), '--backend', 'fake']
    tasks = SimpleNamespace(**{name: Mock(return_value={'status': 'queued'}) for name in (
        'start_build', 'task_status', 'resume_task', 'stop_task', 'clean_task')})
    monkeypatch.setattr(sessions, 'tasks', tasks, raising=False)
    monkeypatch.setattr(task_cli.SessionManager, 'ensure',
                        lambda *a: pytest.fail('CLI must reuse the original reference'))

    def run(command, *args):
        return task_cli.main(owner + [command, '--task', 'demo', *args])

    def file(name):
        path = tmp_path / f'{name}.json'
        path.write_text(json.dumps(dict(digest=name)), encoding='utf-8-sig')
        return str(path)

    return SimpleNamespace(**locals())


def test_build_original_owner_and_ordered_repairs(cli, capsys):
    status = cli.run('build', '--plan', cli.file('草稿'), '--reviewed-digest', 'abc',
                     '--recover-draft', '--repair-plan', cli.file('one'), cli.file('two'),
                     '--repair-plan', cli.file('three'))
    assert status == 0
    manager, sid, key, task = cli.tasks.start_build.call_args.args
    assert (manager.root, manager.backend, sid, key, task) == (
        cli.tmp_path.resolve(), 'fake', 'original', 'private-value', 'demo')
    assert cli.tasks.start_build.call_args.kwargs == dict(
        plan={'digest': '草稿'}, reviewed_digest='abc', recover_draft=True,
        working_path=None, repairs=[dict(digest=x) for x in ('one', 'two', 'three')])
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {'status': 'queued'} and not captured.err


def test_draft_recovery_is_opt_in(cli):
    path = str(cli.tmp_path / 'new.cst')
    assert cli.run('build', '--plan', cli.file('first'), '--reviewed-digest', 'abc',
                   '--working-path', path) == 0
    options = cli.tasks.start_build.call_args.kwargs
    assert options['working_path'] == path and not options['recover_draft']
    assert cli.run('build', '--plan', cli.file('first'), '--reviewed-digest', 'abc',
                   '--repair-plan', cli.file('two')) == 1
    assert cli.tasks.start_build.call_count == 1


@pytest.mark.parametrize('command,control', [
    ('resume', 'resume_task'), ('stop', 'stop_task'), ('status', 'task_status'), ('clean', 'clean_task')])
def test_route_specific_control_after_subcommand(cli, command, control):
    assert task_cli.main([command, '--task', 'demo', *cli.owner]) == 0
    call = getattr(cli.tasks, control).call_args
    assert call.args[0].backend == 'fake' and call.args[1:] == ('original', 'private-value', 'demo')
    assert call.kwargs == {}
    cli.tasks.start_build.assert_not_called()


def test_resume_with_one_correction(cli):
    assert cli.run('resume', '--repair-plan', cli.file('corrected')) == 0
    assert cli.tasks.resume_task.call_args.kwargs == dict(repair={'digest': 'corrected'})
    assert cli.run('resume', '--repair-plan', cli.file('one'), '--repair-plan', cli.file('two')) == 1
    assert cli.tasks.resume_task.call_count == 1
    cli.tasks.start_build.assert_not_called()


@pytest.mark.parametrize('final', ['completed', 'interrupted', 'needs_repair', 'needs_review', 'paused', 'failed'])
def test_watch_emits_changes_and_stops_on_inactive_state(cli, capsys, monkeypatch, final):
    monkeypatch.setattr(task_cli.time, 'sleep', lambda _: None)
    cli.tasks.task_status.side_effect = [dict(status=s) for s in ('queued', 'running', 'running', final)]
    assert cli.run('watch') == 0
    assert [json.loads(line)['status'] for line in capsys.readouterr().out.splitlines()] == [
        'queued', 'running', final]
    cli.tasks.resume_task.assert_not_called()


def test_watch_interruption_and_timeout_leave_worker_alone(cli, capsys):
    assert cli.run('watch', '--timeout', '0') == 124
    assert json.loads(capsys.readouterr().out) == {'status': 'queued'}
    cli.tasks.task_status.side_effect = KeyboardInterrupt
    assert cli.run('watch') == 130
    cli.tasks.stop_task.assert_not_called()
    cli.tasks.clean_task.assert_not_called()


@pytest.mark.parametrize('option,value', [('--timeout', '-1'), ('--timeout', 'nan'),
                                         ('--interval', '0'), ('--interval', 'inf')])
def test_watch_rejects_invalid_times(cli, option, value):
    assert cli.run('watch', option, value) == 1
    cli.tasks.task_status.assert_not_called()


def test_wrong_root_missing_ref_or_bad_plan_fails_before_dispatch(cli, capsys):
    assert cli.run('build', '--plan', cli.file('one'), '--reviewed-digest', 'abc',
                   '--recover-draft', '--repair-plan', str(cli.tmp_path / 'missing.json')) == 1
    err = json.loads(capsys.readouterr().err)
    assert err['details']['submission_state'] == 'not_submitted'
    cli.tasks.start_build.assert_not_called()
    cli.ref.write_text('{"root":"wrong"}')
    assert cli.run('resume') == 1
    cli.ref.unlink()
    assert cli.run('resume') == 1
    cli.tasks.resume_task.assert_not_called()
    assert not cli.ref.exists()


def test_task_failure_details_and_original_code_survive(cli, capsys):
    cli.tasks.stop_task.side_effect = ServiceError('task_busy', 'Busy', stage='dispatch', retryable=True)
    assert cli.run('stop') == 1
    output = capsys.readouterr()
    assert not output.out and 'private-value' not in output.err
    error = json.loads(output.err)
    assert error['code'] == 'task_busy' and error['retryable']
    assert error['details']['task_id'] == 'demo' and error['details']['stage'] == 'dispatch'
    assert error['details']['submission_state'] == 'unknown'


def test_cli_entrypoint_registration():
    config = (Path(__file__).resolve().parents[1] / 'pyproject.toml').read_text(encoding='utf-8')
    assert 'cst = "tpc_service.sessions.task_cli:main"' in config.split('[project.scripts]')[1].split('[')[0]


def test_follow_source_failure_and_resume(cli, capsys, monkeypatch):
    monkeypatch.setattr(task_cli.time, 'sleep', lambda _: None)
    src = cli.tmp_path / 'build.py'
    cli.tasks.task_status.side_effect = [
        dict(status='running'), dict(status='needs_repair', repair_context={'failed_job_id': 'job1'}),
        dict(status='completed')]
    assert cli.run('build', '--plan', cli.file('initial'), '--reviewed-digest', 'initial',
                   '--recover-draft', '--source', str(src), '--generator', 'generate', '--follow') == 0
    options = cli.tasks.start_build.call_args.kwargs
    assert options['source'] == src and options['generator'] == 'generate' and not options['repairs']
    assert json.loads(capsys.readouterr().out)['repair_context']['failed_job_id'] == 'job1'
    assert cli.run('resume', '--repair-plan', cli.file('corrected'), '--repair-for', 'job1',
                   '--repair-note', 'Changed the construction sequence', '--follow') == 0
    assert cli.tasks.resume_task.call_args.kwargs == dict(
        repair={'digest': 'corrected'}, repair_for='job1', repair_note='Changed the construction sequence')
    assert json.loads(capsys.readouterr().out)['status'] == 'completed'
    assert cli.run('resume', '--repair-note', 'no plan') == 1
    assert cli.tasks.resume_task.call_count == 1
