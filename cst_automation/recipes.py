"""Offline workflows composed from the public analysis and reporting APIs."""

import csv
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Any, Dict, Optional, Tuple

from cst_automation.analysis import analyze_series, read_series_csv
from cst_automation.errors import AutomationError
from cst_automation.reporting import export_report

__all__ = ['analyze_s_parameter_file']


def _invalid(message: str, **details) -> AutomationError:
    return AutomationError(
        'invalid_arguments', message, stage='validate',
        next_step='Correct the indicated argument and analyze the same CSV.',
        **details)


def _finite_number(value: Any, name: str) -> float:
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value)):
        raise _invalid(f'{name} must be a finite number.', argument=name)
    return float(value)


def _path(value: Any, name: str) -> Path:
    if not isinstance(value, (str, os.PathLike)) or not str(value).strip():
        raise _invalid(f'{name} must be a nonempty filesystem path.', argument=name)
    try:
        return Path(value).expanduser().resolve()
    except (OSError, ValueError, TypeError) as exc:
        raise _invalid(f'{name} is not a usable filesystem path.', argument=name) from exc


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_csv_rows(path: Path) -> int:
    """Validate raw samples before compatibility conversions; return row width."""
    with path.open(newline='', encoding='utf-8-sig') as handle:
        rows = [row for row in csv.reader(handle)
                if row and any(cell.strip() for cell in row)]
    if rows:
        try:
            float(rows[0][0])
        except ValueError:
            header = rows.pop(0)[0].lower().replace('_', '').replace(' ', '')
            if header not in ('freq', 'frequency', 'freqghz', 'frequencyghz', 'fghz'):
                raise AutomationError(
                    'analysis_failed', 'CSV frequency header must identify GHz.',
                    stage='validate', next_step='Export a GHz frequency axis with a freq_GHz header.')
    if not rows:
        raise AutomationError(
            'analysis_failed', 'CSV contains no samples.', stage='validate',
            next_step='Provide a CSV containing a GHz axis and finite S-parameter samples.')
    width = len(rows[0])
    for row in rows:
        try:
            if len(row) != width:
                raise ValueError('wrong column count')
            if not all(math.isfinite(float(cell)) for cell in row):
                raise ValueError('nonfinite raw sample')
        except ValueError as exc:
            raise AutomationError(
                'analysis_failed', 'CSV contains an invalid or nonfinite sample or inconsistent row width.',
                stage='validate', next_step='Correct every CSV row; missing samples cannot be skipped.') from exc
    return width


def analyze_s_parameter_file(
    csv_path: str, *, output_dir: str, metric: str, threshold_db: float,
    criterion: str = 'below', band: Optional[Tuple[float, float]] = None,
    max_gap_ghz: Optional[float] = None,
    resonance_kind: Optional[str] = None, min_prominence_db: float = 0.0,
    title: str = 'CST S-parameter report',
) -> Dict[str, Any]:
    """Analyze one existing CSV column and save full JSON, HTML and CSV artifacts.

    The CSV format is the public ``read_series_csv`` format: first column GHz;
    remaining columns are dB if their name contains ``db`` or any value is
    negative, otherwise linear magnitude converted to dB. ``metric`` selects an
    exact column name. The caller must establish these units; no native result,
    solver status, saved run or convergence is inferred from an exported file.

    This recipe checks finite samples, a strictly increasing frequency axis and
    valid analysis options before creating output. All input curves are retained
    in CSV/HTML; an optional band only restricts the analysis. Full bands and
    resonances are saved in JSON. The return value contains a bounded summary,
    source path/SHA-256 and three artifact references, never sample arrays.
    Each call writes a new child directory beneath ``output_dir``.
    """
    source_path = _path(csv_path, 'csv_path')
    destination = _path(output_dir, 'output_dir')
    if not isinstance(metric, str) or not metric.strip():
        raise _invalid('metric must name an existing CSV column.', argument='metric')
    threshold_db = _finite_number(threshold_db, 'threshold_db')
    min_prominence_db = _finite_number(min_prominence_db, 'min_prominence_db')
    if min_prominence_db < 0:
        raise _invalid('min_prominence_db must be nonnegative.', argument='min_prominence_db')
    if criterion not in ('below', 'above'):
        raise _invalid("criterion must be 'below' or 'above'.", argument='criterion')
    if resonance_kind not in (None, 'min', 'max'):
        raise _invalid("resonance_kind must be 'min', 'max' or None.", argument='resonance_kind')
    if max_gap_ghz is not None:
        max_gap_ghz = _finite_number(max_gap_ghz, 'max_gap_ghz')
        if max_gap_ghz <= 0:
            raise _invalid('max_gap_ghz must be positive.', argument='max_gap_ghz')
    if band is not None:
        if not isinstance(band, (tuple, list)) or len(band) != 2:
            raise _invalid('band must contain two finite GHz bounds.', argument='band')
        band = (_finite_number(band[0], 'band[0]'), _finite_number(band[1], 'band[1]'))
        if band[0] > band[1]:
            raise _invalid('band bounds must be in ascending order.', argument='band')
    if not isinstance(title, str) or not title.strip():
        raise _invalid('title must be a nonempty string.', argument='title')
    if destination.exists() and not destination.is_dir():
        raise _invalid('output_dir must be a directory.', argument='output_dir')

    try:
        before_digest = _digest(source_path) if source_path.is_file() else None
        if before_digest is None:
            raise AutomationError('not_found', f'CSV does not exist: {source_path}',
                                  path=str(source_path))
        row_width = _validate_csv_rows(source_path)
        series = read_series_csv(str(source_path))
        if row_width != len(series['column_names']) + 1:
            raise AutomationError(
                'analysis_failed', 'CSV header and sample column counts do not match.',
                stage='validate', next_step='Correct the CSV header or sample column count.')
        after_digest = _digest(source_path)
    except AutomationError as exc:
        exc.details.setdefault('stage', 'read')
        exc.details.setdefault('next_step', 'Check the source CSV path, encoding and contents.')
        raise
    except (OSError, UnicodeError, ValueError, csv.Error) as exc:
        raise AutomationError(
            'analysis_failed', f'Cannot read source CSV: {exc}', stage='read',
            path=str(source_path), next_step='Check the source CSV path, encoding and contents.') from exc
    if before_digest != after_digest:
        raise AutomationError(
            'analysis_failed', 'The source CSV changed while being read.',
            stage='read', path=str(source_path),
            next_step='Use an immutable completed export and analyze it again.')
    if metric not in series['columns']:
        raise _invalid('metric is not present in the CSV.', metric=metric)
    freqs = series['freqs']
    if (not freqs or not all(math.isfinite(f) for f in freqs)
            or any(right <= left for left, right in zip(freqs, freqs[1:]))):
        raise AutomationError(
            'analysis_failed', 'CSV frequencies must be finite and strictly increasing.',
            stage='validate', next_step='Provide a complete CSV with an increasing GHz axis.')
    for name, values in series['columns'].items():
        if len(values) != len(freqs) or not all(math.isfinite(v) for v in values):
            raise AutomationError(
                'analysis_failed', 'CSV columns must contain one finite value per frequency.',
                stage='validate', metric=name,
                next_step='Correct missing or nonfinite CSV samples before analysis.')
    source = {'kind': 'csv', 'path': str(source_path), 'sha256': after_digest}
    try:
        analysis = analyze_series(
            freqs, series['columns'][metric], metric=metric,
            threshold_db=threshold_db, criterion=criterion, band=band,
            max_gap_ghz=max_gap_ghz, resonance_kind=resonance_kind,
            min_prominence_db=min_prominence_db, data_source=source,
            series_reference={'path': str(source_path), 'sha256': after_digest})
    except AutomationError as exc:
        exc.details.setdefault('stage', 'analyze')
        exc.details.setdefault('next_step', 'Check that the requested band contains CSV samples.')
        raise

    artifact_dir = None
    try:
        destination.mkdir(parents=True, exist_ok=True)
        artifact_dir = Path(tempfile.mkdtemp(prefix='analysis-', dir=str(destination)))
        report = export_report(
            analysis=analysis, workdir=str(destination), out_dir=str(artifact_dir),
            title=title, series=series,
            meta={'Source CSV': str(source_path), 'Source SHA-256': after_digest,
                  'Evidence': 'Offline CSV analysis; native execution and convergence unverified'})
        analysis_path = artifact_dir / 'analysis.json'
        with analysis_path.open('x', encoding='utf-8') as handle:
            json.dump(analysis, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write('\n')
    except (AutomationError, OSError, ValueError) as exc:
        raise AutomationError(
            'report_failed', f'Could not save the complete analysis report: {exc}',
            stage='write', output_dir=str(artifact_dir or destination),
            next_step='Inspect partial artifacts and available disk access before another export.') from exc
    summary = {key: analysis[key] for key in (
        'metric', 'n_points', 'analysis_band_ghz', 'value_range_db',
        'n_bands', 'total_bandwidth_ghz')}
    summary['n_resonances'] = analysis.get('n_resonances', 0)
    return {'ok': True, 'source': source, 'summary': summary,
            'artifacts': [{'kind': 'json', 'path': str(analysis_path)}]
                         + report['artifacts']}
