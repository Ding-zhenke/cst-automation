import json

import pytest

from cst_automation.sparameter_mirror import (
    generate_mirror_vba, main, plan_mirror_excitations, verify_saved_mirror)


SPEC = dict(port_mirror={'1': 2, '2': 1, '3': 4, '4': 3},
            physical_basis='Audited reciprocal linear structure and matching oriented single-mode ports',
            confirmed_equal_phase=True)


def history(tmp_path, *blocks):
    path = tmp_path / 'ModelHistory.json'
    obj = {'history': [dict(caption=f'stage {i}', code=block.splitlines())
                       for i, block in enumerate(blocks)]}
    path.write_text(json.dumps(obj), encoding='utf-8')
    return path


def test_plan_cli_and_required_field_sources(tmp_path, capsys):
    path = tmp_path / 'mirror.json'
    path.write_text(json.dumps(SPEC), encoding='utf-8')
    assert main(['plan', str(path)]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan['planned_excitations'] == [1, 3]
    assert plan['potential_saved_count'] == 2
    assert plan['symmetry_group_count'] == 4
    plan = plan_mirror_excitations(dict(SPEC, required_excitations=[2, 3, 4]))
    assert plan['planned_excitations'] == [2, 3, 4]
    assert plan['mirrored_columns'] == [dict(source=2, mirrored=1)]


@pytest.mark.parametrize('pairs,fixed', [(1, 0), (2, 1), (4, 4), (5, 1), (6, 0)])
def test_mirror_plan_covers_all_rows_with_fixed_ports(pairs, fixed):
    n = 2 * pairs + fixed
    mapping = {i: (2 * pairs + 1 - i if i <= 2 * pairs else i) for i in range(1, n + 1)}
    spec = dict(SPEC, port_mirror=mapping)
    plan = plan_mirror_excitations(spec)
    assert plan['planned_count'] == pairs + fixed
    assert plan['symmetry_group_count'] == generate_mirror_vba(spec).count('.DefSParaSymm')
    assert set(plan['planned_excitations']) | {p['mirrored'] for p in plan['mirrored_columns']} == set(mapping)


def test_plan_without_swaps_and_invalid_inputs():
    plan = plan_mirror_excitations(dict(SPEC, port_mirror={1: 1, 3: 3}))
    assert plan['planned_excitations'] == [1, 3]
    assert plan['potential_saved_count'] == plan['symmetry_group_count'] == 0
    for change in (dict(required_excitations=[5]), dict(required_excitations='1'),
                   dict(confirmed_equal_phase=False), dict(port_mirror={1: 2})):
        with pytest.raises(ValueError):
            plan_mirror_excitations(dict(SPEC, **change))


def test_four_port_mirror_orbits_and_saved_rows(tmp_path):
    code = generate_mirror_vba(SPEC)
    expected = [('1,1', '2,2'), ('3,1', '4,2'), ('4,1', '3,2'), ('3,3', '4,4')]
    for a, b in expected:
        assert f'.DefSParaSymm\n .SPara "{a}"\n .SPara "{b}"' in code
    assert '.StimulationPort' not in code and '.Start' not in code
    report = verify_saved_mirror(history(tmp_path, code), SPEC)
    assert report['matches'] and report['effective_group_count'] == 4
    assert report['groups'][1]['rows'][0]['ports'] == (3, 1)


def test_negative_history_then_later_reset_and_physical_mapping(tmp_path):
    reciprocal = 'With Solver\n .DefSParaSymm\n .SPara "1,3"\n .SPara "3,1"\n .SParaSymmetry "True"\nEnd With'
    first = verify_saved_mirror(history(tmp_path, reciprocal), SPEC)
    assert {'reciprocal_only', 'duplicate_row', 'missing_groups'} <= set(first['issues'])
    saved = history(tmp_path, reciprocal, generate_mirror_vba(SPEC))
    last = verify_saved_mirror(saved, SPEC)
    assert last['matches'] and last['resets'][-1]['previous_groups'] == 1
    other = dict(SPEC, port_mirror={'1': 4, '4': 1, '2': 3, '3': 2})
    assert 'unexpected_group' in verify_saved_mirror(saved, other)['issues']


@pytest.mark.parametrize(('suffix', 'issue'), [
    ('Solver.SParaSymmetry "False"', 'enable_switch_unverified_or_off'),
    ('Solver.ResetSParaSymm', 'missing_groups'),
    ('Solver.Reset', 'enable_switch_unverified_or_off'),
    ('Solver.DefSParaSymm\nSolver.SPara "1,1"\nSolver.SPara "2,2"', 'repeated_reference_rows'),
    ('If control Then\nSolver.ResetSParaSymm\nEnd If', 'unsupported_history'),
    ('If control Then Solver.ResetSParaSymm', 'unsupported_history'),
    ('Solver.SParaSymmetry use_symmetry', 'unsupported_history'),
])
def test_later_operations_affect_the_readback(tmp_path, suffix, issue):
    report = verify_saved_mirror(history(tmp_path, generate_mirror_vba(SPEC), suffix), SPEC)
    assert not report['matches'] and issue in report['issues']


def test_oriented_port_basis_and_complete_numbered_map(tmp_path):
    with pytest.raises(ValueError, match='physical_basis'):
        generate_mirror_vba(dict(SPEC, confirmed_equal_phase=False))
    for invalid in ({'1': 3}, {'1': 2, '2': 2}, {True: 2, '2': 1}):
        with pytest.raises(ValueError):
            generate_mirror_vba(dict(SPEC, port_mirror=invalid))
    saved = history(tmp_path, generate_mirror_vba(SPEC), 'With DiscretePort\n .Reset\nEnd With')
    dsn = tmp_path / 'Model.dsn'
    dsn.write_text('Number of ports: 5\nPortnames: "1" "2" "3" "4" "5"\nModenumbers: 1 1 1 1 1\n')
    assert 'port_map_or_mode_mismatch' in verify_saved_mirror(saved, SPEC)['issues']
    dsn.write_text('Number of ports: 4\nPortnames: "1" "2" "3" "4"\nModenumbers: 1 2 1 1\n')
    assert 'port_map_or_mode_mismatch' in verify_saved_mirror(saved, SPEC)['issues']


def test_preexisting_enable_only_and_cli_exit(tmp_path, capsys):
    specfile = tmp_path / 'mirror.json'
    specfile.write_text(json.dumps(SPEC))
    assert main(['generate', str(specfile)]) == 0
    assert capsys.readouterr().out.strip() == generate_mirror_vba(SPEC)
    saved = history(tmp_path, 'Solver.SParaSymmetry "True"')
    assert main(['verify', str(specfile), str(saved)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report['enabled'] and report['effective_group_count'] == 0 and len(report['missing_groups']) == 4


def test_definite_replacement_supersedes_old_unknown_and_preserves_source(tmp_path):
    saved = history(tmp_path, 'Solver.SParaSymmetry flag\nSolver.SPara "2,1"', generate_mirror_vba(SPEC))
    review = verify_saved_mirror(saved, SPEC)
    assert review['matches']
    assert [item['unresolved'] for item in review['unsupported_statements']] == [[], []]


def test_archive_does_not_substitute_unrelated_companion(tmp_path):
    project = tmp_path / 'A.cst'
    project.write_bytes(b'Unsupported archive')
    companion = project.with_suffix('') / 'Model' / '3D'
    companion.mkdir(parents=True)
    history(companion, generate_mirror_vba(SPEC))
    with pytest.raises(ValueError, match='archive'):
        verify_saved_mirror(project, SPEC)


def test_scoped_inline_if_reset_keeps_both_fields_unknown_until_overwritten(tmp_path):
    generated = generate_mirror_vba(SPEC)
    conditional = 'With Solver\n If True Then .Reset\nEnd With'
    report = verify_saved_mirror(history(tmp_path, generated, conditional), SPEC)
    assert not report['matches'] and report['enabled'] is None and report['effective_group_count'] is None
    assert set(report['unsupported_statements'][0]['unresolved']) == {'enabled', 'groups'}
    partly_resolved = conditional + '\nSolver.SParaSymmetry True'
    report = verify_saved_mirror(history(tmp_path, generated, partly_resolved), SPEC)
    assert report['enabled'] is True and report['unsupported_statements'][0]['unresolved'] == ['groups']
    assert verify_saved_mirror(history(tmp_path, generated, conditional, generated), SPEC)['matches']


def test_compound_statements_continuations_and_comments_obey_vba_order(tmp_path):
    generated = generate_mirror_vba(SPEC)
    off = 'With Solver: .SParaSymmetry False: End With'
    report = verify_saved_mirror(history(tmp_path, generated, off), SPEC)
    assert not report['matches'] and report['enabled'] is False and report['effective_group_count'] == 4
    wrapped = ('With _\n Solver: Debug.Print "it\'s a colon: ""x"": .Reset": Rem .Reset _\n'
               '.SParaSymmetry _\n False: .SParaSymmetry True: End With \' : Solver.Reset')
    report = verify_saved_mirror(history(tmp_path, generated, wrapped), SPEC)
    assert report['matches'] and [event['enabled'] for event in report['enable_history']] == [True, False, True]
    uncertain = 'With Solver: If opt Then .Reset: .SParaSymmetry True: End With'
    report = verify_saved_mirror(history(tmp_path, generated, uncertain), SPEC)
    assert not report['matches'] and report['enabled'] is None and report['effective_group_count'] is None
    ordered = 'With Solver: .SParaSymmetry unknown: .SParaSymmetry True: End With'
    assert verify_saved_mirror(history(tmp_path, generated, ordered), SPEC)['matches']
    reversed_order = 'With Solver: .SParaSymmetry True: .SParaSymmetry unknown: End With'
    assert not verify_saved_mirror(history(tmp_path, generated, reversed_order), SPEC)['matches']
