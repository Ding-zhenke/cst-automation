"""Offline fixed scenario corpus for a fresh wheel; no native CST or LLM claims."""
import importlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

assert sys.prefix != sys.base_prefix
assert 'include-system-site-packages = false' in (Path(sys.prefix) / 'pyvenv.cfg').read_text()
assert not os.environ.get('PYTHONPATH')
assert importlib.util.find_spec('mcp') is None
assert importlib.util.find_spec('cst_mcp') is None
distribution = importlib.metadata.distribution('cst-automation')
assert not any(str(p).startswith('cst_mcp/') for p in distribution.files)
before = list(sys.path)
modules = [importlib.import_module(n) for n in (
    'cst_solver', 'cst_automation', 'tpc_service', 'cst_automation.analysis',
    'cst_automation.reporting', 'cst_automation.recipes', 'cst_automation.discovery',
    'cst_automation.templates', 'cst_automation.templates.schematic_sp_audit')]
paths = {m.__name__: str(Path(m.__file__).resolve()) for m in modules}
assert all(Path(p).is_relative_to(Path(sys.prefix).resolve()) for p in paths.values()), paths
assert before == sys.path and 'cst' not in sys.modules

from cst_automation.process import hidden_console_flags
from cst_automation.discovery import describe_api
from cst_automation.recipes import analyze_s_parameter_file
from cst_automation.templates import write_schematic_sp_audit_template
from tpc_service import ServiceError
from tpc_service.sessions import SessionManager

records = []
def record(name, **evidence):
    records.append({'scenario': name, 'passed': True, **evidence})

result = describe_api('CircuitResult.export_touchstone', limit=1)
assert result['matches'][0]['name'] == 'CircuitResult.export_touchstone'
assert 'reference_ohm' in result['matches'][0]['signature']
assert describe_api('analyze_s_parameter_file')['matches']
record('api-discovery', lookup_bytes=len(json.dumps(result).encode()), evidence=result['evidence'])
cli = subprocess.run([sys.executable, '-B', '-m', 'cst_automation', 'api',
                      'SessionManager.request_status', '--limit', '1'],
                     capture_output=True, text=True, timeout=15,
                     creationflags=hidden_console_flags())
assert cli.returncode == 0, cli.stderr
assert json.loads(cli.stdout)['matches'][0]['name'] == 'SessionManager.request_status'
record('api-cli', exit_code=cli.returncode)
source = Path.cwd() / 'synthetic-fixture.csv'
source.write_text('freq_GHz,"S1,1"\n1,-12\n2,-15\n3,-2\n', encoding='utf-8')
result = analyze_s_parameter_file(source, output_dir=Path.cwd() / 'reports',
                                  metric='S1,1', threshold_db=-10)
assert result['summary']['n_bands'] == 1
assert result['summary']['total_bandwidth_ghz'] == 1
assert all(Path(item['path']).is_file() for item in result['artifacts'])
record('csv-report', source_kind='synthetic_fixture', artifacts=result['artifacts'])
template = write_schematic_sp_audit_template(Path.cwd() / 'wheel-sp-audit.rtpy', settings={
    'output_directory': str(Path.cwd() / 'audit'), 'task_name': 'LoadedSP',
    'port_order': ['verified external port'],
    'matrix_tree_paths': [[r'Tasks\LoadedSP\S-Parameters\S1,1']], 'frequency_unit': 'GHz'})
assert template['validation']['executed'] is False and template['native_cst_binding_required'] is True
record('sp-template', executed=False, native_cst_binding_required=True)
config = Path.cwd() / 'missing.json'
config.write_text(json.dumps({'CST_INSTALL_PATH': str(Path.cwd() / 'missing')}))
env = dict(os.environ, CST_CONFIG_FILE=str(config))
for key in ('CST_INSTALL_PATH', 'CST_PYTHON_LIB', 'CST_MATERIAL_LIB'):
    env.pop(key, None)
doctor = subprocess.run([sys.executable, '-B', '-m', 'cst_solver', 'doctor', '--json'],
                        env=env, capture_output=True, text=True, timeout=15,
                        creationflags=hidden_console_flags())
assert doctor.returncode == 1, doctor.stderr
assert json.loads(doctor.stdout)['status'] == 'unavailable'
record('missing-sdk-diagnostics', expected_exit_code=1)

manager = SessionManager(str(Path.cwd() / 'sessions'), backend='fake')
ref = manager.ensure('wheel-offline-fixture', 'ensure-fixture')
sid, credential = ref['session_id'], ref['credential']
assert manager.status(sid, credential)['worker'] is None
try:
    manager.submit(sid, credential, 'invalid', 'unknown-operation')
except ServiceError as exc:
    assert exc.details['submission_state'] == 'not_submitted'
    record('invalid-before-launch', error=exc.to_dict())
else:
    raise AssertionError('Invalid submission accepted')

def wait_job(job_id):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        job = manager.job(sid, credential, job_id)
        if job['status'] in ('succeeded', 'failed', 'interrupted'):
            assert job['status'] == 'succeeded', job
            return job
        time.sleep(.05)
    raise AssertionError('Fake worker did not finish within 20 seconds')

try:
    job = manager.submit(sid, credential, 'start-fixture', 'start')
    wait_job(job['job_id'])
    assert manager.submit(sid, credential, 'start-fixture', 'start')['job_id'] == job['job_id']
    assert manager.request_status(sid, credential, 'start-fixture')['job']['job_id'] == job['job_id']
    assert manager.resume(sid, credential)['session_id'] == sid
    record('owned-submit-status-resume', backend='fake', duplicate_jobs=0, job_id=job['job_id'])
finally:
    wait_job(manager.close(sid, credential, 'close-fixture')['job_id'])

assert 'cst' not in sys.modules and 'mcp' not in sys.modules
report = {'python': sys.version, 'package_paths': paths, 'version': distribution.version,
          'mcp_sdk_installed': False, 'mcp_package_shipped': False, 'native_cst_executed': False,
          'scenarios': records, 'llm_metrics': {'total_tokens': None, 'first_attempt_success_rate': None,
          'reason': 'No controlled model harness run; lookup bytes are not tokens.'}}
Path('release-smoke.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
