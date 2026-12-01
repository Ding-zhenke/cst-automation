import json

import pytest

from cst_solver.circuit.study_results import StudyResult, create_archive, finish_archive, store_case


@pytest.fixture
def archive(tmp_path):
    results = [{'name': f's{i}{j}', 'tree_path': f'Tasks\\SP\\S-Parameters\\S{i},{j}', 'run_id': 0}
               for i in (1, 2) for j in (1, 2)]
    spec = {'name': 'loaded', 'parameters': {'width': {'scope': 'em', 'unit': 'mm'}},
            'points': [{'values': {'width': 1}}, {'values': {'width': 2}}],
            'task': {'name': 'SP', 'results': results}}
    batch = create_archive(tmp_path / 'model.cst', spec)
    for index in (1, 2):
        store_case(batch, {'case_id': f'p{index:04d}', 'parameters': {'width': index},
                          'status': 'succeeded', 'curves': {r['name']: {
                              'tree_path': r['tree_path'], 'run_id': 0, 'domain': 'schematic',
                              'x': [32., 38.], 'x_unit': 'GHz', 'y_unit': '',
                              'y': [[index * (n + 1), .1], [index * (n + 1), .2]]}
                              for n, r in enumerate(results)}})
    finish_archive(batch, 'succeeded')
    return StudyResult(batch)


def export(reader, target, **overrides):
    options = dict(matrix_results=[['s11', 's12'], ['s21', 's22']],
                   port_order=['TE', 'TM'], frequency_unit='GHz', reference_ohm=50)
    options.update(overrides)
    return reader.export_touchstone_sweep(target, **options)


def test_snapshot_export_never_opens_native_and_preserves_cases(archive, tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Native reader must never be used')
    monkeypatch.setattr('cst_solver.circuit.study_results.CircuitResult', forbidden)
    result = export(archive, tmp_path / 'export')
    manifest = json.loads((tmp_path / 'export/manifest.json').read_text())
    assert result['case_count'] == 2
    assert manifest['source_kind'] == 'immutable_study_snapshot'
    assert [c['parameters']['width'] for c in manifest['cases']] == [1, 2]
    assert not manifest['native_run_0_reread']
    data = (tmp_path / 'export/p0001.s2p').read_text().splitlines()[3].split()
    assert [float(data[i]) for i in (1, 3, 5, 7)] == [1, 3, 2, 4]
    with pytest.raises(FileExistsError):
        export(archive, tmp_path / 'export')


def test_rejects_partial_batch_unless_successful_subset_selected(archive, tmp_path):
    finish_archive(archive.path, 'failed')
    reader = StudyResult(archive.path)
    with pytest.raises(ValueError, match='complete successful'):
        export(reader, tmp_path / 'refused')
    assert not (tmp_path / 'refused').exists()
    assert export(reader, tmp_path / 'subset', case_ids=['p0001'])['case_count'] == 1


def test_checks_all_digests_before_any_output(archive, tmp_path):
    (archive.path / 'p0002/case.json').write_text('{}')
    with pytest.raises(ValueError, match='digest mismatch'):
        export(archive, tmp_path / 'refused')
    assert not (tmp_path / 'refused').exists()


@pytest.mark.parametrize('override', [
    {'matrix_results': [['s11', 's12']]},
    {'matrix_results': [['s11', 's12'], ['s21', 's11']]},
    {'matrix_results': [['s11', 's12'], ['s21', 'absent']]},
    {'frequency_unit': 'MHz'}, {'port_order': ['TE', 'TE']}, {'reference_ohm': True},
    {'case_ids': ['p9999']}, {'case_ids': []},
])
def test_rejects_ambiguous_or_incompatible_matrix(archive, tmp_path, override):
    with pytest.raises(ValueError):
        export(archive, tmp_path / 'refused', **override)
    assert not (tmp_path / 'refused').exists()


@pytest.mark.parametrize('change', ['domain', 'grid', 'unit', 'finite', 'status', 'case_identity', 'source_run', 'source_parameters'])
def test_rejects_bad_archived_curves_even_with_valid_case_digest(archive, tmp_path, change):
    import hashlib
    path = archive.path / 'p0002/case.json'
    case = json.loads(path.read_text())
    curve = case['curves']['s22']
    if change == 'domain':
        curve['domain'] = '3d'
    elif change == 'grid':
        curve['x'][1] = 39
    elif change == 'unit':
        curve['y_unit'] = 'V'
    elif change == 'finite':
        curve['y'][0][0] = float('inf')
    elif change == 'case_identity':
        case['parameters']['width'] = 3
    elif change == 'source_run':
        curve['run_id'] = 8
    elif change == 'source_parameters':
        curve['parameters'] = {'width': 99.}
    else:
        case['status'] = 'failed'
    path.write_text(json.dumps(case))
    archive.manifest['cases'][1]['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        export(archive, tmp_path / 'refused')
    assert not (tmp_path / 'refused').exists()


def test_rejects_plan_identity_and_task_definition_mismatches(archive, tmp_path):
    archive.manifest['cases'][0]['parameters']['width'] = 3
    with pytest.raises(ValueError, match='planned point'):
        export(archive, tmp_path / 'bad_parameters')
    archive.manifest['cases'][0]['parameters']['width'] = 1
    archive.manifest['spec']['task']['name'] = 'UnrelatedTask'
    with pytest.raises(ValueError, match='selected schematic task'):
        export(archive, tmp_path / 'bad_task')


def test_export_failure_does_not_publish_a_partial_final_directory(archive, tmp_path, monkeypatch):
    import cst_solver.circuit.study_touchstone as target
    original = target.write_touchstone

    def fail_second(path, *args, **kwargs):
        if path.name.startswith('p0002'):
            raise OSError('simulated disk failure')
        return original(path, *args, **kwargs)

    monkeypatch.setattr(target, 'write_touchstone', fail_second)
    with pytest.raises(OSError, match='disk failure'):
        export(archive, tmp_path / 'failed')
    assert not (tmp_path / 'failed').exists()
    assert not list(tmp_path.glob('.failed.*'))
