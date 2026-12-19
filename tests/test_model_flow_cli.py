"""CLI contract tests using local input files and no CST or ADS sessions."""
import json

import pytest

from cst_automation.__main__ import main as offline
from cst_automation.model_plan import prepare_build
from tpc_service.sessions import build_recovery
from tpc_service.sessions.__main__ import main as sessions


def test_prepare_build_emits_plan_with_bound_preview(tmp_path, capsys):
    preview = tmp_path / '预览.svg'
    preview.write_text('<svg><rect width="2" height="2"/></svg>', encoding='utf-8')
    stages = [
        dict(kind='parameters', calls=[dict(method='set_units'),
             dict(method='para', args=['side', 2], kwargs=dict(expression='边长 (mm)'))]),
        dict(kind='geometry', calls=[dict(method='create_brick', args=[0, 'side'] * 3 + ['cube'])],
             expect=dict(solids={'component1:cube': {'material': 'PEC', 'volume': 8}})),
    ]
    path = tmp_path / 'stages.json'
    path.write_text(json.dumps(stages, ensure_ascii=False), encoding='utf-8-sig')
    assert offline(['prepare-build', '--stages', str(path), '--preview', str(preview)]) == 0
    assert json.loads(capsys.readouterr().out) == prepare_build(stages, preview=preview)


def test_review_handoff_uses_actual_route_and_rejects_mismatch(tmp_path, capsys):
    path = tmp_path / 'handoff.json'
    source = dict(project_id='sample', run_id=7, port_order=['a', 'b'], reference_ohm=50,
                  fmin_hz=1e9, fmax_hz=3e9)
    path.write_text(json.dumps(dict(route='cst', source=source, target=source)), encoding='utf-8-sig')
    args = ['review-handoff', '--input', str(path)]
    assert offline(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['route'] == 'cst' and result['run_id'] == 7 and not result['solver_verified']
    for value in ([], {}, dict(route='ads', source=source, target=dict(source, run_id=8))):
        path.write_text(json.dumps(value), encoding='utf-8')
        assert offline(args) == 2
        assert json.loads(capsys.readouterr().out)['error']['code'] == 'invalid_arguments'


@pytest.mark.parametrize('flags,timeout,recover', [
    ([], 600, False), (['--recover-draft', '--timeout', '1.5'], 1.5, True),
])
def test_wait_build_requires_explicit_recovery(tmp_path, monkeypatch, capsys, flags, timeout, recover):
    reference = tmp_path / 'owner.json'
    reference.write_text(json.dumps(dict(root=str(tmp_path), session_id='original', credential='secret')),
                         encoding='utf-8')

    def wait(manager, sid, credential, job_id, **options):
        assert manager.backend == 'fake'
        assert (sid, credential, job_id) == ('original', 'secret', 'build-1')
        assert options == dict(timeout=timeout, recover_draft=recover)
        return dict(status='failed', recovery=dict(action='review_required', discarded=False))

    monkeypatch.setattr(build_recovery, 'wait_build_job', wait)
    args = ['--root', str(tmp_path), '--reference', str(reference), '--backend', 'fake',
            'wait-build', '--job-id', 'build-1', *flags]
    assert sessions(args) == 0
    captured = capsys.readouterr()
    assert 'secret' not in captured.out + captured.err
    result = json.loads(captured.out)
    assert result['status'] == 'failed' and result['recovery']['action'] == 'review_required'
