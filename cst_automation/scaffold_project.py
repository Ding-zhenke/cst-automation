"""Editable project checklist and a local reader for original session receipts."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path


_LAUNCHER = '''from pathlib import Path

from cst_automation.scaffold_project import main


if __name__ == '__main__':
    raise SystemExit(main(Path(__file__).resolve().parent))
'''

_README = """# 工程清单与原会话回执

安装 cst-automation 后，在本目录运行 `python project.py --summary`。脚本列出阶段和
缺少观测的要求，不核验文件内容或证据时效。每次成功查询更新 output/summary.json，
并向 output/history.jsonl 追加一行记录。

在 workflow.json 中填写原 project_id 和原私有引用的绝对路径 recovery_reference。
引用文件留在本目录之外，不要复制凭据。按实际要求修改 inputs、stages、requirements
及其 depends_on。示例中的两个端口仅演示格式。

使用仓库或插件中的 skills/cst-sessions/scripts/check_workflow.py 核对清单。
采集证据时传入 `workflow.json --basis port_count`，在 observations.port_count
记录当时的 basis_sha256、证据文件 path、sha256 和 JSON 指针 pointer。
在依赖阶段前传入 `workflow.json --stage before_em`。要求或输入变更后重新核验证据。

查询已有会话时，在 local.json 填写原 session_root 绝对路径和 backend，
按需填写原 request_id 或 job_id。运行 `python project.py --status` 只查原记录，
不会启动 worker 或提交任务。pending_jobs 统计整个会话中排队、运行和待核对的任务。
缺少回执时不能推断可以重试，仍需核对原任务、在途写入和已保存基线。
"""


def write_project(root: Path, template: str):
    if template != 'workflow':
        raise ValueError('Expected workflow template')
    workflow = {
        'schema_version': 1,
        'identity': {'project_id': 'REPLACE_PROJECT_ID', 'recovery_reference': 'REPLACE_WITH_ABSOLUTE_PATH'},
        'inputs': {'geometry_revision': 'example-A'},
        'stages': {'before_em': ['port_count']},
        'requirements': {'port_count': {'expected': 2, 'depends_on': ['geometry_revision']}},
        'observations': {},
    }
    config = {'session_root': '', 'backend': 'cst', 'request_id': None, 'job_id': None}
    (root / 'output').mkdir()
    for name, data in [('workflow.json', workflow), ('local.json', config)]:
        (root / name).write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    (root / 'project.py').write_text(_LAUNCHER, encoding='utf-8')
    (root / 'README.md').write_text(_README, encoding='utf-8')
    (root / '.gitignore').write_text('local.json\noutput/\n', encoding='utf-8')


def _read(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('Expected a JSON object')
    return data


def _status(identity, config):
    from tpc_service.sessions import SessionManager
    from tpc_service.sessions.store import identifier

    project = identifier(identity['project_id'])
    root, reference = Path(config['session_root']), Path(identity['recovery_reference'])
    if project == 'REPLACE_PROJECT_ID' or not root.is_absolute() or not reference.is_absolute():
        raise ValueError('Set project_id, absolute session_root and recovery_reference first')
    ref = _read(reference)
    if not root.is_dir() or ref.get('root') != str(root.resolve()):
        raise ValueError('Use the original session root and matching private reference')
    owner = identifier(ref['session_id']), ref['credential']
    manager = SessionManager(root, backend=config['backend'])
    session = manager.status(*owner)
    result = {'session_id': session['session_id'], 'session_status': session['status'],
              'project_registered': project in session['projects'],
              'pending_jobs': sum(j['status'] in ('queued', 'running', 'needs_reconcile')
                                  for j in session['jobs'])}
    request_id, job_id = config.get('request_id'), config.get('job_id')
    if request_id and job_id:
        raise ValueError('Use one original request_id or job_id at a time')
    job = None
    if request_id:
        receipt = manager.request_status(*owner, request_id)
        result['submission_state'] = receipt['submission_state']
        job = receipt['job']
    elif job_id:
        job = manager.job(*owner, job_id)
    if job:
        if job['params'].get('project_id') != project:
            raise ValueError('Receipt does not identify the selected project')
        result.update(job_id=job['job_id'], job_status=job['status'], operation=job['operation'])
    return result


def main(root: Path, argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--summary', action='store_true', help='List local checklist items (default)')
    action.add_argument('--status', action='store_true', help='Also query the original session records')
    args = parser.parse_args(argv)
    try:
        workflow = _read(root / 'workflow.json')
        identity = workflow['identity']
        summary = {
            'ok': True, 'observed_at': datetime.now(timezone.utc).isoformat(),
            'project_id': identity['project_id'], 'session_status': None,
            'stages': list(workflow['stages']),
            'missing_observations': sorted(set(workflow['requirements']) - set(workflow['observations'])),
            'scope': 'Inventory only. No evidence validation, execution or retry authorization.',
        }
        if args.status:
            summary.update(_status(identity, _read(root / 'local.json')))
        output = root / 'output'
        output.mkdir(exist_ok=True)
        line = json.dumps(summary, ensure_ascii=False)
        (output / 'summary.json').write_text(line + '\n', encoding='utf-8')
        with (output / 'history.jsonl').open('a', encoding='utf-8') as history:
            history.write(line + '\n')
    except Exception as exc:
        print(json.dumps({'ok': False, 'error': str(exc), 'submission_state': 'not_submitted'}))
        return 1
    print(line)
    return 0
