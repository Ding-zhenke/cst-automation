"""The CLI uses public offline APIs and emits compact JSON, including errors."""
import importlib
import json
from pathlib import Path

import pytest


def _main():
    try:
        return importlib.import_module('cst_automation.__main__').main
    except ModuleNotFoundError:
        pytest.fail('cst_automation CLI is not implemented')


@pytest.mark.parametrize('query', ['export_touchstone', 'CSV report'])
def test_api_cli_uses_same_bounded_lookup(query, capsys):
    from cst_automation.discovery import describe_api
    assert _main()(['api', query, '--limit', '1']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result == describe_api(query, limit=1)


@pytest.mark.parametrize('args', [
    ['api', 'run', '--limit', '0'], ['api', 'run', '--limit', 'not-a-number'],
    ['api'], ['unknown-command'],
])
def test_invalid_cli_arguments_have_structured_errors(args, capsys):
    assert _main()(args) == 2
    envelope = json.loads(capsys.readouterr().out)
    assert envelope['ok'] is False
    assert set(envelope['error']) == {'code', 'message', 'details', 'retryable'}
    assert envelope['error']['code'] == 'invalid_arguments'
    assert envelope['error']['retryable'] is False


def test_analyze_cli_writes_real_artifacts_and_prints_only_summary(tmp_path, capsys):
    source = tmp_path / 'curves.csv'
    # Quote the metric header containing a comma, matching the CSV reader contract.
    source.write_text('freq_GHz,"S1,1 (dB)"\n1,-5\n2,-20\n3,-5\n', encoding='utf-8')
    destination = tmp_path / 'report'
    assert _main()(['analyze', str(source), '--output-dir', str(destination),
                    '--metric', 'S1,1 (dB)', '--threshold-db', '-10']) == 0
    envelope = json.loads(capsys.readouterr().out)
    assert envelope['ok'] is True
    assert envelope['summary']['n_points'] == 3
    assert envelope['summary']['n_bands'] == 1
    assert len(envelope['artifacts']) == 3
    assert all(Path(item['path']).is_file() for item in envelope['artifacts'])
    assert 'freq' not in envelope and 'bands' not in envelope


def test_analysis_error_preserves_public_envelope(tmp_path, capsys):
    assert _main()(['analyze', str(tmp_path / 'missing.csv'),
                    '--output-dir', str(tmp_path / 'report'), '--metric', 'S11',
                    '--threshold-db', '-10']) == 1
    envelope = json.loads(capsys.readouterr().out)
    assert envelope['ok'] is False
    assert envelope['error']['code'] == 'not_found'
    assert set(envelope['error']) == {'code', 'message', 'details', 'retryable'}
    assert not (tmp_path / 'report').exists()


def test_optional_analysis_flags_affect_saved_results(tmp_path, capsys):
    source = tmp_path / 'curves.csv'
    source.write_text('freq_GHz,S11_db\n1,-5\n2,-20\n3,-5\n4,-5\n5,-25\n', encoding='utf-8')
    assert _main()(['analyze', str(source), '--output-dir', str(tmp_path / 'report'),
                    '--metric', 'S11_db', '--threshold-db', '-10', '--criterion', 'above',
                    '--band', '1', '4', '--max-gap-ghz', '0.5', '--resonance-kind', 'min',
                    '--min-prominence-db', '10', '--title', 'Selected band']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['summary']['n_points'] == 4
    assert result['summary']['n_bands'] == 3
    assert result['summary']['n_resonances'] == 1
    assert result['summary']['total_bandwidth_ghz'] == 0.0
    analysis = json.loads(Path(next(item['path'] for item in result['artifacts']
                                   if item['kind'] == 'json')).read_text(encoding='utf-8'))
    assert analysis['requested_band_ghz'] == [1.0, 4.0]
    assert analysis['criterion']['mode'] == 'above'
