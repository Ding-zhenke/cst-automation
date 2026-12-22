"""Exercise the generated entry points from outside their project directories."""
import csv
import hashlib
import json
from pathlib import Path
import runpy
import sys
import xml.etree.ElementTree as ET

import pytest


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


@pytest.fixture
def run_script(monkeypatch, capsys):
    def run(path, *options):
        monkeypatch.setattr(sys, 'argv', [str(path), '--summary', *options])
        runpy.run_path(str(path), run_name='__main__')
        output = capsys.readouterr().out
        assert len(output.splitlines()) == 1
        return json.loads(output)
    return run


def test_simultaneous_states_are_two_distinct_sequences_and_reconcilable(tmp_path, run_script):
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'two-state')
    result = run_script(tmp_path / 'sweep.py')
    manifest = read_json(result['manifest'])
    sequences = read_json(result['sequences'])
    assert result['case_count'] == len(sequences) == len(manifest['expected']) == 2
    for seq in sequences:
        assert len(seq['parameters']) >= 2
        assert all(len(axis) == 1 for axis in seq['parameters'].values())
        assert seq['replace_all'] is False
    checker = Path(__file__).parents[1] / 'skills/cst-parameter-study/scripts/check_cases.py'
    reconcile = runpy.run_path(str(checker))['reconcile']
    checked = reconcile(manifest, Path(result['manifest']).parent)
    assert set(checked['review']) == set(manifest['expected'])
    assert not checked['verified']
    assert run_script(tmp_path / 'sweep.py')['manifest'] != result['manifest']


def test_grid_samples_endpoints_zero_and_log_midpoint(tmp_path, run_script):
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'grid')
    result = run_script(tmp_path / 'sweep.py')
    config = read_json(tmp_path / 'sweep.json')
    assert read_json(result['sequences'])[0]['parameters'] == config['axes']
    manifest = read_json(result['manifest'])
    assert result['case_count'] == len(set(manifest['expected'])) == 18
    assert 'L=9mm,R=10ohm,state=0' in manifest['expected']
    assert 'L=10mm,R=100ohm,state=1' in manifest['expected']
    config['axes']['R']['start'] = 0
    (tmp_path / 'sweep.json').write_text(json.dumps(config), encoding='utf-8')
    with pytest.raises(ValueError, match='positive'):
        run_script(tmp_path / 'sweep.py')


def test_sweep_rejects_ambiguous_states(tmp_path, run_script):
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'two-state')
    config = read_json(tmp_path / 'sweep.json')
    config['states'][1]['parameters'] = config['states'][0]['parameters']
    (tmp_path / 'sweep.json').write_text(json.dumps(config), encoding='utf-8')
    with pytest.raises(ValueError, match='duplicate'):
        run_script(tmp_path / 'sweep.py')
    assert not list((tmp_path / 'output').iterdir())


def test_analysis_example_plots_cases_and_preserves_source_identity(tmp_path, run_script):
    from cst_automation.scaffold_analysis import write_project

    write_project(tmp_path, 'sparameter')
    result = run_script(tmp_path / 'analyze.py')
    summary = read_json(result['summary'])
    assert result['case_count'] == len(summary['cases']) == 2
    plot = ET.parse(result['plot'])
    assert len(plot.findall('.//{*}polyline')) >= 2
    scalar, complex_case = summary['cases']
    for case in (scalar, complex_case):
        assert {a['kind'] for a in case['artifacts']} >= {'html', 'csv', 'json'}
        assert all(Path(a['path']).is_file() for a in case['artifacts'])
        assert case['source']['sha256'] == hashlib.sha256(Path(case['source']['path']).read_bytes()).hexdigest()
    assert scalar['summary']['total_bandwidth_ghz'] == pytest.approx(1)
    assert scalar['phase_csv'] is None
    with Path(complex_case['phase_csv']).open(encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    assert float(rows[0]['phase_deg']) == pytest.approx(90)
    assert float(rows[1]['phase_deg']) == pytest.approx(0)


def test_analysis_invalid_axis_does_not_fall_back_to_sample_data(tmp_path, run_script):
    from cst_automation.errors import AutomationError
    from cst_automation.scaffold_analysis import write_project

    write_project(tmp_path, 'sparameter')
    config = read_json(tmp_path / 'analysis.json')
    (tmp_path / config['cases'][0]['csv']).write_text(
        'freq_GHz,S11_dB\n2,-11\n1,-12\n', encoding='utf-8')
    with pytest.raises(AutomationError, match='strictly increasing'):
        run_script(tmp_path / 'analyze.py')
    assert not list((tmp_path / 'output').rglob('summary.json'))


def test_analysis_rejects_boolean_threshold(tmp_path, run_script):
    from cst_automation.errors import AutomationError
    from cst_automation.scaffold_analysis import write_project

    write_project(tmp_path, 'sparameter')
    config = read_json(tmp_path / 'analysis.json')
    config['threshold_db'] = True
    (tmp_path / 'analysis.json').write_text(json.dumps(config), encoding='utf-8')
    with pytest.raises(AutomationError, match='threshold_db'):
        run_script(tmp_path / 'analyze.py')
    assert not list((tmp_path / 'output').rglob('summary.json'))


def test_analysis_keeps_signed_components_and_zero_phase_undefined(tmp_path, run_script):
    from cst_automation.scaffold_analysis import write_project

    write_project(tmp_path, 'sparameter')
    config = read_json(tmp_path / 'analysis.json')
    config['cases'] = [config['cases'][1]]
    (tmp_path / 'analysis.json').write_text(json.dumps(config), encoding='utf-8')
    (tmp_path / config['cases'][0]['csv']).write_text(
        'freq_GHz,S11_re,S11_im\n1,0,0\n2,-0.5,-0.5\n', encoding='utf-8')
    result = run_script(tmp_path / 'analyze.py')
    summary = read_json(result['summary'])
    record = summary['cases'][0]
    assert record['summary']['value_range_db'] == pytest.approx([-300, -3.01029996])
    assert record['input'] == config['cases'][0]
    with Path(record['phase_csv']).open(encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]['phase_deg'] == ''
    assert float(rows[1]['phase_deg']) == pytest.approx(-135)


def test_sweep_rejects_duplicate_json_fields_instead_of_losing_axes(tmp_path, run_script):
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'grid')
    (tmp_path / 'sweep.json').write_text(
        '{"basis":"v1","units":{"L":"mm"},"axes":{"L":[8,9],"L":[10]}}', encoding='utf-8')
    with pytest.raises(ValueError, match='duplicate'):
        run_script(tmp_path / 'sweep.py')


def test_plot_breaks_at_declared_sampling_gaps(tmp_path, run_script):
    from cst_automation.scaffold_analysis import write_project

    write_project(tmp_path, 'sparameter')
    config = read_json(tmp_path / 'analysis.json')
    config['cases'] = [config['cases'][0]]
    config['max_gap_ghz'] = 2
    (tmp_path / 'analysis.json').write_text(json.dumps(config), encoding='utf-8')
    (tmp_path / config['cases'][0]['csv']).write_text(
        'freq_GHz,S11_dB\n1,-11\n2,-13\n10,-12\n11,-14\n', encoding='utf-8')
    result = run_script(tmp_path / 'analyze.py')
    summary = read_json(result['summary'])
    assert summary['cases'][0]['summary']['n_bands'] == 2
    assert len(ET.parse(result['plot']).findall('.//{*}polyline')) == 2
    assert summary['max_gap_ghz'] == 2

def _manifest(path, rows):
    cases = [{'run_id': run_id, 'parameters': parameters} for run_id, parameters in rows]
    path.write_text(json.dumps({'schema_version': 1, 'status': 'complete',
                                'case_count': len(cases), 'cases': cases}), encoding='utf-8')


def test_explicit_export_uses_new_batch_and_matches_by_parameter_not_order(tmp_path, run_script, monkeypatch):
    import cst_solver
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'two-state')
    project = tmp_path / 'saved.cst'
    project.touch()

    class FakeResult:
        def __init__(self, source):
            assert Path(source) == project

        def export_touchstone_sweep(self, destination, **kwargs):
            assert kwargs == dict(port_count=2, reference_ohm=75, frequency_unit='MHz',
                                  parameter_names=['R', 'C'])
            folder = Path(destination)
            assert folder.parent.parent == tmp_path / 'output'
            folder.mkdir()
            _manifest(folder / 'manifest.json', [(3, {'C': 1, 'R': 5}),
                                                 (7, {'C': 0.10000000000000002, 'R': 10000})])

    monkeypatch.setattr(cst_solver, 'Result', FakeResult)
    args = ['--export-project', str(project), '--port-count', '2',
            '--reference-ohm', '75', '--frequency-unit', 'MHz']
    first = run_script(tmp_path / 'sweep.py', *args)
    second = run_script(tmp_path / 'sweep.py', *args)
    assert first['export_manifest'] != second['export_manifest']
    assert first['parameters_match'] is True
    assert read_json(first['matching'])['matched'] == {'R=10000ohm,C=0.1pF': 7, 'R=5ohm,C=1pF': 3}
    assert read_json(first['manifest'])['receipts'] == {}


def test_manifest_difference_reports_missing_and_extra_without_native_access(tmp_path, monkeypatch, capsys):
    import cst_solver
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'two-state')
    monkeypatch.setattr(cst_solver, 'Result', lambda *_: pytest.fail('native access'))
    path = tmp_path / 'manifest.json'
    _manifest(path, [(8, {'R': 99, 'C': 1}), (9, {'R': 5, 'C': 1})])
    script = str(tmp_path / 'sweep.py')
    monkeypatch.setattr(sys, 'argv', [script, '--summary', '--manifest', str(path)])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(script, run_name='__main__')
    assert exc.value.code == 2
    output = json.loads(capsys.readouterr().out)
    assert output['parameters_match'] is False
    matched = read_json(output['matching'])
    assert matched['extra_run_ids'] == [8]
    assert matched['missing'] == ['R=10000ohm,C=0.1pF']


@pytest.mark.parametrize('run_id, params', [
    (0, {'R': 10000, 'C': 0.1}), (1, {'R': 10000, 'C': 0.1}),
    (2, {'R': 5, 'C': 1}), (2, {'R': '10000ohm', 'C': 0.1}), (2, {'R': 5}),
])
def test_manifest_rejects_duplicate_and_unsupported_identity(tmp_path, run_script, run_id, params):
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'two-state')
    path = tmp_path / 'manifest.json'
    _manifest(path, [(1, {'R': 5, 'C': 1}), (run_id, params)])
    with pytest.raises(ValueError):
        run_script(tmp_path / 'sweep.py', '--manifest', str(path))


def test_analysis_forwards_resonance_and_prominence(tmp_path, run_script):
    from cst_automation.scaffold_analysis import write_project

    write_project(tmp_path, 'sparameter')
    config = read_json(tmp_path / 'analysis.json')
    for prominence, expected in [(2, 1), (5, 0)]:
        config.update(resonance_kind='min', min_prominence_db=prominence)
        (tmp_path / 'analysis.json').write_text(json.dumps(config), encoding='utf-8')
        result = run_script(tmp_path / 'analyze.py')
        assert read_json(result['summary'])['cases'][0]['summary']['n_resonances'] == expected


def test_export_requires_all_normalization_options_before_opening(tmp_path, monkeypatch, run_script):
    import cst_solver
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'grid')
    project = tmp_path / 'saved.cst'
    project.touch()
    monkeypatch.setattr(cst_solver, 'Result', lambda *_: pytest.fail('native access'))
    with pytest.raises(ValueError, match='reference-ohm'):
        run_script(tmp_path / 'sweep.py', '--export-project', str(project),
                   '--port-count', '2', '--frequency-unit', 'GHz')
    assert not list((tmp_path / 'output').iterdir())


def test_grid_rejects_tolerance_ambiguity(tmp_path, run_script):
    from cst_automation.scaffold_sweep import write_project

    write_project(tmp_path, 'grid')
    config = {'basis': 'v1', 'units': {'R': 'ohm'}, 'axes': {'R': [1, 1.0000000000005]}}
    (tmp_path / 'sweep.json').write_text(json.dumps(config), encoding='utf-8')
    path = tmp_path / 'manifest.json'
    _manifest(path, [(8, {'R': 1})])
    with pytest.raises(ValueError, match='Ambiguous'):
        run_script(tmp_path / 'sweep.py', '--manifest', str(path))
