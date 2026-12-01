"""Public file workflow contracts: validation, provenance and bounded results."""

import csv
import hashlib
import json
from pathlib import Path

import pytest


def _recipe():
    from cst_automation.recipes import analyze_s_parameter_file
    return analyze_s_parameter_file


def _csv(tmp_path, rows=None):
    path = tmp_path / 'source.csv'
    with path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['freq_GHz', 'S1,1', 'S2,1'])
        writer.writerows(rows or [[1, -20, -1], [2, -25, -2],
                                 [3, -5, -3], [4, -22, -4]])
    return path


def test_error_envelope_retains_context_and_retryability():
    from cst_automation.errors import AutomationError
    error = AutomationError('invalid_arguments', 'Choose an existing column',
                            retryable=False, stage='validate', metric='S3,1',
                            next_step='Select a column from the CSV header')
    expected = {'code': 'invalid_arguments',
                'message': 'Choose an existing column', 'retryable': False,
                'details': {'stage': 'validate', 'metric': 'S3,1',
                            'next_step': 'Select a column from the CSV header'}}
    assert error.to_dict() == expected
    assert error.as_dict() == expected
    error.to_dict()['details']['metric'] = 'changed'
    assert error.to_dict() == expected


def test_recipe_persists_full_data_and_analysis_with_provenance(tmp_path):
    source = _csv(tmp_path)
    result = _recipe()(source, output_dir=tmp_path / 'reports', metric='S1,1',
                       threshold_db=-10, resonance_kind='min', title='Example')
    assert result['ok'] is True
    assert result['source'] == {
        'kind': 'csv', 'path': str(source.resolve()),
        'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}
    assert result['summary'] == {
        'metric': 'S1,1', 'n_points': 4, 'analysis_band_ghz': [1.0, 4.0],
        'value_range_db': [-25.0, -5.0], 'n_bands': 2,
        'total_bandwidth_ghz': 1.0, 'n_resonances': 1}
    paths = {item['kind']: Path(item['path']) for item in result['artifacts']}
    assert set(paths) == {'json', 'csv', 'html'}
    assert all(path.is_absolute() and path.is_file() for path in paths.values())
    analysis = json.loads(paths['json'].read_text(encoding='utf-8'))
    assert analysis['data_source'] == result['source']
    assert [(b['fmin_ghz'], b['fmax_ghz']) for b in analysis['bands']] == [
        (1.0, 2.0), (4.0, 4.0)]
    assert analysis['resonances'][0]['freq_ghz'] == 2.0
    with paths['csv'].open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.reader(handle))
    assert rows == [['freq_GHz', 'S1,1', 'S2,1'], ['1.0', '-20.0', '-1.0'],
                    ['2.0', '-25.0', '-2.0'], ['3.0', '-5.0', '-3.0'],
                    ['4.0', '-22.0', '-4.0']]
    assert 'Example' in paths['html'].read_text(encoding='utf-8')


def test_recipe_response_remains_bounded_for_many_disjoint_bands(tmp_path):
    source = _csv(tmp_path, [[index + 1, -20 if index % 2 else -5, -1]
                             for index in range(2000)])
    result = _recipe()(source, output_dir=tmp_path / 'reports', metric='S1,1',
                       threshold_db=-10, resonance_kind='min')
    assert result['summary']['n_bands'] == 1000
    assert len(json.dumps(result, ensure_ascii=False)) < 4000
    assert 'bands' not in result['summary']
    assert 'resonances' not in result['summary']


@pytest.mark.parametrize('options', [
    {'metric': ''}, {'metric': 'missing'}, {'threshold_db': True},
    {'threshold_db': float('nan')}, {'threshold_db': float('inf')},
    {'criterion': 'sideways'}, {'band': [4, 1]}, {'band': [1]},
    {'band': [1, float('inf')]}, {'max_gap_ghz': 0},
    {'min_prominence_db': -1}, {'resonance_kind': 'sideways'},
])
def test_invalid_options_create_no_artifacts(tmp_path, options):
    from cst_automation.errors import AutomationError
    source = _csv(tmp_path)
    output = tmp_path / 'absent'
    kwargs = {'metric': 'S1,1', 'threshold_db': -10, **options}
    with pytest.raises(AutomationError) as caught:
        _recipe()(source, output_dir=output, **kwargs)
    assert caught.value.code == 'invalid_arguments'
    assert caught.value.to_dict()['details']['stage'] == 'validate'
    assert caught.value.to_dict()['details']['next_step']
    assert not output.exists()


@pytest.mark.parametrize('rows', [
    [[1, -20, -1], [1, -20, -1]],
    [[2, -20, -1], [1, -20, -1]],
    [[1, -20, -1], [float('inf'), -20, -1]],
    [[1, float('nan'), -1], [2, -20, -1]],
    [[1, -20, float('inf')], [2, -20, -1]],
])
def test_malformed_series_does_not_become_a_successful_report(tmp_path, rows):
    from cst_automation.errors import AutomationError
    source = _csv(tmp_path, rows)
    output = tmp_path / 'absent'
    with pytest.raises(AutomationError) as caught:
        _recipe()(source, output_dir=output, metric='S1,1', threshold_db=-10)
    assert caught.value.code == 'analysis_failed'
    assert not output.exists()


def test_missing_file_keeps_not_found_error_and_writes_nothing(tmp_path):
    from cst_automation.errors import AutomationError
    output = tmp_path / 'absent'
    with pytest.raises(AutomationError) as caught:
        _recipe()(tmp_path / 'missing.csv', output_dir=output,
                  metric='S1,1', threshold_db=-10)
    assert caught.value.code == 'not_found'
    assert not output.exists()


def test_repeated_recipe_retains_all_earlier_artifacts(tmp_path):
    source = _csv(tmp_path)
    kwargs = {'output_dir': tmp_path / 'reports', 'metric': 'S1,1',
              'threshold_db': -10}
    first = _recipe()(source, **kwargs)
    earlier = {item['path']: Path(item['path']).read_bytes()
               for item in first['artifacts']}
    second = _recipe()(source, **kwargs)
    assert set(earlier).isdisjoint(item['path'] for item in second['artifacts'])
    assert all(Path(path).read_bytes() == content
               for path, content in earlier.items())


def test_band_filter_does_not_truncate_saved_full_curves(tmp_path):
    source = _csv(tmp_path)
    result = _recipe()(source, output_dir=tmp_path / 'reports', metric='S1,1',
                       threshold_db=-10, band=(1, 2))
    assert result['summary']['n_points'] == 2
    assert result['summary']['analysis_band_ghz'] == [1.0, 2.0]
    csv_path = next(a['path'] for a in result['artifacts'] if a['kind'] == 'csv')
    with open(csv_path, encoding='utf-8-sig', newline='') as handle:
        assert len(list(csv.reader(handle))) == 5


@pytest.mark.parametrize('text', [
    'freq_GHz,S11\n1,-20\nbad,-5\n3,-20\n',
    'freq_GHz,S11\n1,-20\n2,-5,extra\n3,-20\n',
    'freq_GHz,S11,S11\n1,-20,-5\n2,-20,-5\n',
    'freq_MHz,S11\n1000,-20\n2000,-20\n',
])
def test_csv_rows_and_unit_labels_are_validated_before_publication(tmp_path, text):
    from cst_automation.errors import AutomationError
    source = tmp_path / 'malformed.csv'
    source.write_text(text, encoding='utf-8')
    output = tmp_path / 'absent'
    with pytest.raises(AutomationError) as caught:
        _recipe()(source, output_dir=output, metric='S11', threshold_db=-10)
    assert caught.value.code == 'analysis_failed'
    assert not output.exists()


@pytest.mark.parametrize('raw_value', ['nan', 'NaN', 'inf', '+inf', '-inf'])
def test_raw_nonfinite_linear_samples_are_rejected_before_conversion(tmp_path, raw_value):
    from cst_automation.errors import AutomationError
    source = tmp_path / 'linear.csv'
    source.write_text(f'freq_GHz,S11\n1,{raw_value}\n2,0.1\n3,0.2\n',
                      encoding='utf-8')
    output = tmp_path / 'absent'
    with pytest.raises(AutomationError) as caught:
        _recipe()(source, output_dir=output, metric='S11', threshold_db=-10)
    assert caught.value.code == 'analysis_failed'
    assert caught.value.to_dict()['details']['stage'] == 'validate'
    assert not output.exists()
