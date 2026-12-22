"""Local CLI. Recovery references are files, not global active-session settings."""
import argparse
import json
from pathlib import Path
import secrets
import sys

from .manager import SessionManager
from .store import lock, read, write
from cst_solver.failures import structured_error


def main(argv=None):
    parser = argparse.ArgumentParser(description='Explicit persistent CST conversation sessions')
    parser.add_argument('--root', required=True, help='Authorized absolute session root')
    parser.add_argument('--backend', choices=('cst', 'fake'), default='cst')
    parser.add_argument('--reference', required=True, help='Private absolute reference file for this conversation')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('ensure')
    sub.add_parser('status')
    sub.add_parser('resume')
    upgrade = sub.add_parser('begin-worker-upgrade')
    upgrade.add_argument('--confirm-idle', action='store_true', default=None, help=argparse.SUPPRESS)
    upgrade.add_argument('--require-capability', action='append', default=None)
    sub.add_parser('finish-worker-upgrade')
    native_handoff = sub.add_parser('begin-native-worker-handoff')
    native_handoff.add_argument('--review-file', required=True)
    failed_static_handoff = sub.add_parser('begin-failed-static-worker-handoff')
    failed_static_handoff.add_argument('--review-file', required=True)
    dead_static_recovery = sub.add_parser('begin-dead-static-worker-recovery')
    dead_static_recovery.add_argument('--review-file', required=True)
    static_accept = sub.add_parser('accept-completed-static-recovery')
    static_accept.add_argument('--review-file', required=True)
    sub.add_parser('finish-native-worker-handoff')
    archive_recovery = sub.add_parser('begin-model3d-archive-recovery')
    archive_recovery.add_argument('--review-file', required=True)
    sub.add_parser('finish-model3d-archive-recovery')
    archive_drift = sub.add_parser('review-model3d-archive-drift')
    archive_drift.add_argument('--review-file', required=True)
    archive_postopen = sub.add_parser('review-model3d-archive-postopen')
    archive_postopen.add_argument('--review-file', required=True)
    recovery = sub.add_parser('recover-native-worker-handoff')
    recovery.add_argument('--review-file', required=True)
    bind = sub.add_parser('bind-workflow')
    bind.add_argument('--project-id', required=True)
    bind.add_argument('--spec-file', required=True)
    bind.add_argument('--expected-revision')
    submit = sub.add_parser('submit')
    submit.add_argument('--request-id', required=True)
    submit.add_argument('--operation', required=True)
    submit.add_argument('--params-file', help='UTF-8 JSON file containing operation params')
    submit.add_argument('--operation-id')
    job = sub.add_parser('job')
    job.add_argument('--job-id', required=True)
    wait_build = sub.add_parser('wait-build', help='Follow a single owned modeling job')
    wait_build.add_argument('--job-id', required=True)
    wait_build.add_argument('--timeout', type=float, default=600, help='Polling budget in seconds')
    wait_build.add_argument('--recover-draft', action='store_true',
                            help='Allow recovery and discard of this disposable failed build')
    request = sub.add_parser('request', help='Read original request receipt without resubmission')
    request.add_argument('--request-id', required=True)
    close = sub.add_parser('close')
    close.add_argument('--request-id', required=True)
    reconcile = sub.add_parser('reconcile')
    reconcile.add_argument('--review-file', required=True, help='JSON arguments from explicit human scene review')
    args = parser.parse_args(argv)
    stage = 'input'
    submission_state = 'not_submitted'
    try:
        reference = Path(args.reference)
        if not reference.is_absolute():
            raise ValueError('Reference path must be absolute')
        manager = SessionManager(args.root, backend=args.backend)
        if args.command == 'ensure':
            # Persist launch binding before ensure: retry can recover even if ensure reply is lost.
            with lock(reference.with_suffix(reference.suffix + '.lock')):
                value = read(reference)
                if value is None:
                    value = {'binding': 'conversation-' + secrets.token_hex(16),
                             'request_id': secrets.token_hex(16)}
                    write(reference, value)
                if 'session_id' not in value:
                    value.update(manager.ensure(value['binding'], value['request_id']))
                    write(reference, value)
            result = {'session_id': value['session_id'], 'reference': str(reference), 'started_cst': False}
        else:
            value = read(reference)
            if not value or value.get('root') != str(manager.root):
                raise ValueError('Reference is missing or belongs to a different root; run ensure with its original root')
            sid, credential = value['session_id'], value['credential']
            stage = args.command
            submission_state = 'unknown'
            if args.command == 'status':
                result = manager.status(sid, credential)
            elif args.command == 'resume':
                result = manager.resume(sid, credential)
            elif args.command == 'begin-worker-upgrade':
                result = manager.begin_worker_upgrade(sid, credential, confirm_idle=args.confirm_idle,
                                                      required_capabilities=args.require_capability)
            elif args.command == 'finish-worker-upgrade':
                result = manager.finish_worker_upgrade(sid, credential)
            elif args.command == 'begin-native-worker-handoff':
                result = manager.begin_native_worker_handoff(sid, credential, **read(args.review_file))
            elif args.command == 'begin-failed-static-worker-handoff':
                result = manager.begin_failed_static_worker_handoff(sid, credential, **read(args.review_file))
            elif args.command == 'begin-dead-static-worker-recovery':
                result = manager.begin_dead_static_worker_recovery(sid, credential, **read(args.review_file))
            elif args.command == 'accept-completed-static-recovery':
                result = manager.accept_completed_static_recovery(sid, credential, **read(args.review_file))
            elif args.command == 'finish-native-worker-handoff':
                result = manager.finish_native_worker_handoff(sid, credential)
            elif args.command == 'begin-model3d-archive-recovery':
                result = manager.begin_model3d_archive_recovery(sid, credential, **read(args.review_file))
            elif args.command == 'finish-model3d-archive-recovery':
                result = manager.finish_model3d_archive_recovery(sid, credential)
            elif args.command == 'review-model3d-archive-drift':
                result = manager.review_model3d_archive_drift(sid, credential, **read(args.review_file))
            elif args.command == 'review-model3d-archive-postopen':
                result = manager.review_model3d_archive_postopen(sid, credential, **read(args.review_file))
            elif args.command == 'recover-native-worker-handoff':
                result = manager.recover_native_worker_handoff(sid, credential, **read(args.review_file))
            elif args.command == 'bind-workflow':
                result = manager.bind_workflow(sid, credential, args.project_id, read(args.spec_file),
                                               expected_revision=args.expected_revision)
            elif args.command == 'job':
                result = manager.job(sid, credential, args.job_id)
            elif args.command == 'wait-build':
                from .build_recovery import wait_build_job
                result = wait_build_job(manager, sid, credential, args.job_id,
                                        timeout=args.timeout, recover_draft=args.recover_draft)
            elif args.command == 'request':
                result = manager.request_status(sid, credential, args.request_id)
            elif args.command == 'close':
                result = manager.close(sid, credential, args.request_id)
            elif args.command == 'reconcile':
                result = manager.reconcile(sid, credential, **read(args.review_file))
            else:
                params = read(args.params_file) if args.params_file else {}
                result = manager.submit(sid, credential, args.request_id, args.operation, params,
                                        operation_id=args.operation_id)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        details = dict(getattr(exc, 'details', {}))
        details.setdefault('stage', stage)
        details.setdefault('submission_state', submission_state)
        details.setdefault('next_step', 'Inspect the original reference and request/job status before recovery; do not replay unknown writes.')
        if getattr(args, 'request_id', None):
            details.setdefault('request_id', args.request_id)
        error = structured_error(getattr(exc, 'code', 'session_cli_failed'), str(exc),
                                 retryable=getattr(exc, 'retryable', False), **details)
        # Keep the original CLI error-code alias while sharing the API envelope.
        print(json.dumps({'error': error['code'], **error},
                         ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
