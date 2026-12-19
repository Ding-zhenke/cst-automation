"""Use the real EM exporter with an SDK-free native result double."""
import json
from types import SimpleNamespace

import pytest

from cst_automation.cosimulation import review_handoff
from cst_solver._result_core import Result


SOURCE = dict(project_id='p1', run_id=7, port_order=['in', 'out'], reference_ohm=50,
              fmin_hz=1e9, fmax_hz=3e9)
TARGET = dict(SOURCE, fmin_hz=1.5e9, fmax_hz=2e9)


def test_native_intrinsic_needs_no_export():
    report = review_handoff('cst', SOURCE, TARGET)
    assert report['network_sha256'] is None
    assert report['solver_verified'] is False
    assert report['run_id'] == 7


def test_native_current_run_needs_same_job_and_saved_revision():
    current = dict(SOURCE, run_id=0)
    with pytest.raises(ValueError):
        review_handoff('cst', current, current)
    current.update(em_job_id='job', saved_digest='a'*64)
    assert review_handoff('cst', current, current)['run_id'] == 0
    with pytest.raises(ValueError, match='saved_digest'):
        review_handoff('cst', current, dict(current, saved_digest='b'*64))


@pytest.mark.parametrize('change', [
    dict(project_id='other'), dict(run_id=True), dict(run_id=8), dict(reference_ohm=75),
    dict(port_order=['out', 'in']), dict(port_order=['in', 'in']),
    dict(fmin_hz=0), dict(fmax_hz=4e9), dict(fmax_hz=float('inf')),
])
def test_common_mismatches(change):
    for route in ('cst', 'ads'):
        with pytest.raises(ValueError):
            review_handoff(route, SOURCE, dict(TARGET, **change))


def export(tmp_path, reference=(50,), ports=2):
    item = SimpleNamespace(run_id=7, xlabel='Frequency (GHz)',
                           get_xdata=lambda: [1, 2, 3], get_ydata=lambda: [0j, 1j, 0j],
                           get_ref_imp_data=lambda: reference)
    result = Result.__new__(Result)
    result.result_module = SimpleNamespace(
        get_run_ids=lambda *args, **kwargs: [7],
        get_result_item=lambda *args, **kwargs: item,
        get_parameter_combination=lambda run_id: {'gap': .3})
    result.last_errors = {}
    folder = tmp_path / 'export'
    data = result.export_touchstone_sweep(folder, port_count=ports, reference_ohm=50, frequency_unit='GHz')
    row = data['cases'][0]
    order = list(range(1, ports+1))
    return (dict(SOURCE, sha256=row['sha256'], port_order=order),
            dict(TARGET, network_path=folder / row['file'], port_order=order),
            folder / 'manifest.json')


@pytest.mark.parametrize('ports', [1, 2, 5])
def test_ads_export_and_byte_identity(tmp_path, ports):
    src, dst, path = export(tmp_path, ports=ports)
    report = review_handoff('ads', src, dst, manifest_path=path)
    assert report['export_reference_observed']
    assert report['network_sha256'] == src['sha256']
    network = dst['network_path']
    network.write_bytes(network.read_bytes() + b'\n')
    with pytest.raises(ValueError, match='hash'):
        review_handoff('ads', src, dst, manifest_path=path)


def test_declared_reference_conflicts_with_native(tmp_path):
    src, dst, path = export(tmp_path, reference=(75,))
    with pytest.raises(ValueError, match='reference'):
        review_handoff('ads', src, dst, manifest_path=path)


def test_unknown_native_reference_and_duplicate_run(tmp_path):
    src, dst, path = export(tmp_path, reference=None)
    assert not review_handoff('ads', src, dst, manifest_path=path)['export_reference_observed']
    manifest = json.loads(path.read_text())
    manifest['cases'] *= 2
    manifest['case_count'] = 2
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='ambiguous'):
        review_handoff('ads', src, dst, manifest_path=path)
