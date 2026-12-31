"""Command-line controls for a persistent modeling plan on its original session."""
import argparse
import json
import math
from pathlib import Path
import sys
import time

from cst_solver.failures import structured_error
from .manager import SessionManager
from .store import identifier


def _parse(argv):
    # Permit session options on either side of the command. Defaults on a
    # subparser must not overwrite the original reference or backend.
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    common.add_argument('--root', type=Path, help='Absolute session root')
    common.add_argument('--reference', type=Path, help='Existing private session reference file')
    common.add_argument('--backend', choices=('cst', 'fake'), help='Session backend (default cst)')
    parser = argparse.ArgumentParser(prog='cst', parents=[common], allow_abbrev=False,
                                     description='Manage an owned CST modeling task without solving',
                                     epilog='Offline commands (no session needed): cst init KIND [DIR], '
                                            'cst scaffold list, cst scaffold describe KIND, cst api QUERY [--brief], '
                                            'cst magus [QUERY] [--band-ghz LOW HIGH]')
    sub = parser.add_subparsers(dest='command', required=True)

    def command(name, description):
        child = sub.add_parser(name, help=description, description=description,
                               parents=[common], allow_abbrev=False)
        child.add_argument('--task', required=True, help='Stable task ID and initial draft ID')
        return child

    build = command('build', 'Start a reviewed modeling plan in the background')
    build.add_argument('--plan', required=True, type=Path, help='JSON output of prepare-build')
    build.add_argument('--reviewed-digest', required=True, help='Digest retained at design review')
    build.add_argument('--working-path', help='Authorized absolute path for the new CST draft')
    build.add_argument('--source', type=Path, help='Absolute path of the modeling Python file')
    build.add_argument('--generator', help='Function producing the modeling stages')
    build.add_argument('--recover-draft', action='store_true',
                       help='Allow automated discard. Later clean also deletes successful scratch drafts.')
    build.add_argument('--repair-plan', action='extend', nargs='+', type=Path, default=[],
                       help='Prepared corrections in order, for disposable drafts only')
    command('status', 'Read one task snapshot')
    watch = command('watch', 'Follow changes until the task stops advancing')
    watch.add_argument('--interval', type=float, default=1, help='Polling interval in seconds')
    watch.add_argument('--timeout', type=float, help='Observation budget in seconds (default unlimited)')
    command('stop', 'Request a pause at the next stage boundary')
    resume = command('resume', 'Continue the same task on its original session')
    for action in (build, resume):
        action.add_argument('--follow', action='store_true',
                            help='Wait for completion or an action such as needs_repair')
    resume.add_argument('--repair-for', help='Job ID from the latest repair_context')
    resume.add_argument('--repair-note', help='Diagnosis and change made in the modeling source')
    resume.add_argument('--repair-plan', type=Path, action='append',
                        help='One prepared correction for a failed draft')
    command('clean', 'Close task projects. For --recover-draft, delete scratch model.cst and '
            'companion directories, including successful scratch drafts. Preserve --working-path '
            'files and ordinary successful projects.')
    args = parser.parse_args(argv)
    for name in ('root', 'reference'):
        if not hasattr(args, name):
            parser.error(f'--{name} is required')
    return args


def _object(path):
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError(f'Expected a JSON object in {path}')
    return value


def _owner(args):
    if not args.reference.is_absolute() or not args.root.is_absolute():
        raise ValueError('Use absolute paths for --root and --reference')
    ref = _object(args.reference)
    if not args.root.is_dir() or ref.get('root') != str(args.root.resolve()):
        raise ValueError('Use the original session root and matching reference')
    if not isinstance(ref.get('credential'), str) or not ref['credential']:
        raise ValueError('Missing session credential in the private reference')
    manager = SessionManager(args.root, backend=getattr(args, 'backend', 'cst'))
    return manager, identifier(ref.get('session_id')), ref['credential'], identifier(args.task)


def _options(args):
    if args.command == 'build':
        if args.repair_plan and not args.recover_draft:
            raise ValueError('Repair plans require explicit --recover-draft')
        extra = {}
        if args.source is not None or args.generator is not None:
            extra.update(source=args.source, generator=args.generator)
        return dict(plan=_object(args.plan), reviewed_digest=args.reviewed_digest, **extra,
                    recover_draft=args.recover_draft, working_path=args.working_path,
                    repairs=[_object(p) for p in args.repair_plan])
    if args.command == 'resume':
        if not args.repair_plan:
            if args.repair_note is not None or args.repair_for is not None:
                raise ValueError('Supply --repair-plan together with the diagnosis')
            return {}
        if len(args.repair_plan) != 1:
            raise ValueError('Resume accepts a single prepared correction')
        options = dict(repair=_object(args.repair_plan[0]))
        if args.repair_note is not None or args.repair_for is not None:
            options.update(repair_note=args.repair_note, repair_for=args.repair_for)
        return options
    if args.command == 'watch':
        if not math.isfinite(args.interval) or args.interval <= 0:
            raise ValueError('Use a finite positive polling interval')
        if args.timeout is not None and (not math.isfinite(args.timeout) or args.timeout < 0):
            raise ValueError('Use a finite nonnegative timeout')
    return {}


def _watch(status, args, owner):
    deadline = None if args.timeout is None else time.monotonic() + args.timeout
    previous = None
    while True:
        snapshot = status(*owner)
        if snapshot != previous:
            print(json.dumps(snapshot, ensure_ascii=False), flush=True)
            previous = snapshot
        if snapshot['status'] not in ('queued', 'running', 'stopping'):
            return 0
        delay = args.interval
        if deadline is not None:
            delay = min(delay, deadline - time.monotonic())
            if delay <= 0:
                return 124
        time.sleep(delay)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ('init', 'scaffold', 'api', 'magus'):
        from cst_automation.__main__ import main as offline_main
        return offline_main(argv)
    args = _parse(argv)
    stage = 'input'
    submission = 'not_submitted'
    try:
        owner = _owner(args)
        options = _options(args)
        from . import tasks
        stage = args.command
        if stage == 'watch':
            return _watch(tasks.task_status, args, owner)
        control = {'build': tasks.start_build, 'status': tasks.task_status,
                   'resume': tasks.resume_task, 'stop': tasks.stop_task, 'clean': tasks.clean_task}
        if stage != 'status':
            submission = 'unknown'
        result = control[stage](*owner, **options)
        if getattr(args, 'follow', False):
            while result['status'] in ('queued', 'running', 'stopping'):
                time.sleep(1)
                result = tasks.task_status(*owner)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        details = dict(getattr(exc, 'details', {}))
        details.setdefault('stage', stage)
        details.setdefault('submission_state', submission)
        details.setdefault('task_id', args.task)
        details.setdefault('next_step', 'Check the original reference and task status before retrying.')
        error = structured_error(getattr(exc, 'code', 'task_cli_failed'), str(exc),
                                 retryable=getattr(exc, 'retryable', False), **details)
        print(json.dumps({'error': error['code'], **error}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
