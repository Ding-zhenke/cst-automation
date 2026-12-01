"""Export immutable study snapshots without opening CST or dereferencing run 0."""
import hashlib
import json
import math
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np

from cst_automation.touchstone import FREQUENCY_UNITS, write_touchstone
from .results import task_result_path


def export_study_touchstone(reader, output_dir, *, matrix_results, port_order,
                           reference_ohm, frequency_unit, case_ids=None):
    if (not isinstance(matrix_results, (list, tuple)) or not 1 <= len(matrix_results) <= 128
            or any(not isinstance(row, (list, tuple)) or len(row) != len(matrix_results)
                   for row in matrix_results)):
        raise ValueError('matrix_results must be a complete square matrix of result names')
    names = [name for row in matrix_results for name in row]
    if any(not isinstance(name, str) or not name.strip() for name in names) or len(set(names)) != len(names):
        raise ValueError('Each matrix entry needs a distinct explicit result name')
    n = len(matrix_results)
    if (not isinstance(port_order, (list, tuple)) or len(port_order) != n
            or any(not isinstance(p, str) or not p.strip() or any(c in p for c in '\n\r\x00') for p in port_order)
            or len(set(port_order)) != n):
        raise ValueError('port_order must contain one unique label for each matrix port')
    if frequency_unit not in FREQUENCY_UNITS:
        raise ValueError('An explicit supported frequency_unit is required')
    if type(reference_ohm) not in (int, float) or not math.isfinite(reference_ohm) or reference_ohm <= 0:
        raise ValueError('reference_ohm must be finite and positive')
    rows = reader.list_cases()
    if len({row['case_id'] for row in rows}) != len(rows):
        raise ValueError('Study case IDs are ambiguous')
    points = reader.manifest['spec']['points']
    if len(rows) > len(points) or any(row['parameters'] != point['values'] for row, point in zip(rows, points)):
        raise ValueError('Study case parameters do not match the planned point sequence')
    if case_ids is None:
        if (reader.manifest['status'] != 'succeeded' or not rows
                or len(rows) != len(reader.manifest['spec']['points'])
                or any(row['status'] != 'succeeded' for row in rows)):
            raise ValueError('A complete successful study is required; select case_ids explicitly for a partial export')
        case_ids = [row['case_id'] for row in rows]
    elif (not isinstance(case_ids, (list, tuple)) or not case_ids
          or any(not isinstance(cid, str) for cid in case_ids) or len(set(case_ids)) != len(case_ids)):
        raise ValueError('case_ids must be a nonempty list of unique case IDs')
    task = reader.manifest['spec']['task']
    definitions = {r['name']: r['tree_path'] for r in task['results']}
    if len(definitions) != len(task['results']) or any(not task_result_path(path, task['name']) for path in definitions.values()):
        raise ValueError('Study definitions must have unique names within the selected schematic task')
    if any(name not in definitions for name in names):
        raise ValueError('Matrix names must identify the study task results')
    destination = Path(output_dir).resolve()
    if destination.exists():
        raise FileExistsError('Export destination already exists: ' + str(destination))
    prepared = []
    # Validate every selected case before creating output, including archive hashes.
    for cid in case_ids:
        case = reader.case(cid)
        row_metadata = next(row for row in rows if row['case_id'] == cid)
        if case['case_id'] != cid or case['parameters'] != row_metadata['parameters'] or case['status'] != row_metadata['status']:
            raise ValueError('Archived case identity differs from the study manifest')
        if case['status'] != 'succeeded':
            raise ValueError('Cannot export an unsuccessful study case: ' + cid)
        native_paths, sources, frequency, matrix = [], [], None, None
        for i, row in enumerate(matrix_results):
            for j, name in enumerate(row):
                curve = reader.read_curve(cid, name)
                if curve.get('domain') != 'schematic' or curve['tree_path'] != definitions[name]:
                    raise ValueError('Matrix must contain original schematic task results')
                native_parameters = curve.get('parameters')
                if native_parameters is not None:
                    if not isinstance(native_parameters, dict):
                        raise ValueError('Archived source parameters must be a mapping')
                    for parameter, definition in reader.manifest['spec']['parameters'].items():
                        # A block-property alias is not a native global parameter.
                        if 'block' in definition or parameter not in native_parameters:
                            continue
                        actual = native_parameters[parameter]
                        if (type(actual) not in (int, float) or not math.isfinite(actual)
                                or not math.isclose(actual, case['parameters'][parameter], rel_tol=1e-10, abs_tol=0.)):
                            raise ValueError('Archived curve parameters contradict the study case')
                dimensionless = curve['y_unit'] in ('1', 'dimensionless') or (
                    curve['y_unit'] == '' and '\\S-Parameters\\' in curve['tree_path'])
                if curve['x_unit'] != frequency_unit or not dimensionless:
                    raise ValueError('Matrix requires matching frequency units and dimensionless S values')
                x, y = np.asarray(curve['x'], dtype=float), np.asarray(curve['y'], dtype=complex)
                if (x.ndim != 1 or not x.size or y.shape != x.shape or not np.isfinite(x).all()
                        or np.any(x < 0) or not np.all(np.diff(x) > 0) or not np.isfinite(y).all()):
                    raise ValueError('Matrix curves require finite samples on an increasing frequency grid')
                if frequency is None:
                    frequency = x
                    matrix = np.empty((len(x), n, n), dtype=complex)
                elif not np.array_equal(frequency, x):
                    raise ValueError('Matrix entries have different frequency grids')
                matrix[:, i, j] = y
                native_paths.append(curve['tree_path'])
                sources.append({'result_name': name, 'tree_path': curve['tree_path'],
                                'source_run_id': curve['run_id'],
                                'source_parameters': curve.get('parameters'),
                                'archive_sample_digest': curve.get('archive_sample_digest')})
        if len(set(native_paths)) != n * n:
            raise ValueError('Matrix entries must reference distinct source curves')
        runs = [source['source_run_id'] for source in sources]
        if any(type(run) is not int or run < 0 for run in runs) or len(set(runs)) != 1:
            raise ValueError('Every matrix entry in an archived case must have the same explicit source Run ID')
        digest = next(row['sha256'] for row in rows if row['case_id'] == cid)
        prepared.append((cid, frequency, matrix, {'case_id': cid, 'parameters': case['parameters'],
            'archive_case_sha256': digest, 'sources': sources}))
    manifest = {'schema_version': 1, 'source_kind': 'immutable_study_snapshot', 'domain': 'schematic',
                'batch_path': str(reader.path), 'project_path': reader.manifest['project_path'],
                'batch_id': reader.manifest['batch_id'], 'study_status': reader.manifest['status'],
                'parameter_definitions': reader.manifest['spec']['parameters'],
                'task': reader.manifest['spec']['task']['name'], 'matrix_results': matrix_results,
                'port_order': list(port_order), 'reference_ohm': reference_ohm,
                'reference_impedance_evidence': 'caller_asserted_existing_normalization',
                'renormalized': False, 'frequency_unit': frequency_unit,
                'partial_selection': len(case_ids) != len(points) or set(case_ids) != {row['case_id'] for row in rows},
                'native_run_0_reread': False, 'native_validation_performed_by_export': False,
                'solver_verified': False, 'execution_identity_verified': False, 'cases': []}
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f'.{destination.name}.', dir=str(destination.parent)))
    try:
        for cid, frequency, matrix, record in prepared:
            target = stage / f'{cid}.s{n}p'
            write_touchstone(target, frequency, matrix, reference_ohm, frequency_unit=frequency_unit,
                             comments=[f'Archived schematic study case {cid}', 'Port order: ' + ', '.join(port_order)])
            record.update(file=target.name, sha256=hashlib.sha256(target.read_bytes()).hexdigest())
            manifest['cases'].append(record)
        (stage / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2,
                                                       allow_nan=False), encoding='utf-8')
        os.rename(stage, destination)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return {'output_dir': str(destination), 'manifest_path': str(destination / 'manifest.json'),
            'case_count': len(manifest['cases']), 'port_count': n, 'source_kind': manifest['source_kind']}
