"""Exercise the generated model sources without an SDK, worker or project."""
import json
import runpy
import sys
from xml.etree import ElementTree

import pytest

from cst_automation.model_plan import prepare_build
from tpc_service.sessions.task_source import capture_source


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


@pytest.mark.parametrize('template', ['microstrip', 'periodic-cell'])
def test_model_script_generates_reviewable_source_linked_plan(tmp_path, monkeypatch, capsys, template):
    from cst_automation.scaffold_model import write_project

    write_project(tmp_path, template)
    script = tmp_path / 'model.py'
    output = tmp_path / 'output'
    assert not (output / 'plan.json').exists()
    monkeypatch.setattr(sys, 'argv', [str(script), '--summary'])
    runpy.run_path(str(script), run_name='__main__')
    summary = json.loads(capsys.readouterr().out)
    plan = read(output / 'plan.json')
    assert summary['digest'] == plan['digest']
    assert plan == prepare_build(read(output / 'stages.json'), preview=output / 'preview.svg')
    assert all(capture_source(script, 'generate', plan)['methods'].values())
    assert not list(tmp_path.rglob('*.cst'))
    parameters, materials, geometry, ports, settings = plan['stages']
    assert all(c['kwargs']['expression'] for c in parameters['calls'][1:])
    assert materials['calls'][0]['args'][:2] == ['Substrate', 'eps_r']
    assert geometry['expect']['solids']['component1:board']['material'] == 'Substrate'
    assert settings['calls'][-1]['args'] == ['fmin', 'fmax']
    if template == 'microstrip':
        assert [c['method'] for c in ports['calls']] == [
            'pick_clear', 'set_edge', 'set_edge', 'create_discrete_face_port'] * 2
        assert ports['inspect']['discrete_port_ids'] == [1, 2]
    else:
        boundary, background, *floquet = ports['calls']
        assert [boundary['method'], background['method']] == ['boundary', 'set_background']
        assert all(background['kwargs'][face] == 'air_gap' for face in ('zmin_space', 'zmax_space'))
        assert all(c['method'] == 'create_floquet_port' for c in floquet)
        assert [c['args'] for c in floquet] == [['Zmin', 2], ['Zmax', 2]]
        assert [c['method'] for c in settings['calls']] == ['set_frequency_range']
        assert ports['unverified']
        assert all(boundary['kwargs'][face] == 'unit cell'
                   for face in ('xmin', 'xmax', 'ymin', 'ymax'))
        assert all(boundary['kwargs'][face] == 'open' for face in ('zmin', 'zmax'))


@pytest.mark.parametrize('template', ['microstrip', 'periodic-cell'])
def test_edited_dimensions_drive_preview_formula_and_native_checks(tmp_path, template):
    from cst_automation.scaffold_model import write_project

    write_project(tmp_path, template)
    generate = runpy.run_path(str(tmp_path / 'model.py'))['generate']
    initial = generate()
    path = tmp_path / 'inputs.json'
    inputs = read(path)
    inputs.update(sub_h=1.2, metal_t=0.05)
    if template == 'microstrip':
        inputs.update(board_l=24, board_w=10, strip_w=2, port_z=65)
        name, volume = 'strip', 2.4
    else:
        inputs.update(period=10, patch_w=6)
        name, volume = 'patch', 1.8
    path.write_text(json.dumps(inputs), encoding='utf-8')
    plan = generate()
    assert plan['preview_sha256'] != initial['preview_sha256']
    assert plan == generate()
    svg = ElementTree.parse(plan['preview'])
    board = svg.find(".//*[@id='top-board']")
    metal = svg.find(f".//*[@id='top-{name}']")
    assert float(metal.get('height')) / float(board.get('height')) == pytest.approx(
        0.2 if template == 'microstrip' else 0.6)
    geometry, ports = plan['stages'][2:4]
    assert geometry['expect']['solids']['component1:' + name]['volume'] == pytest.approx(volume)
    assert geometry['calls'][-1]['args'][4:6] == ['sub_h', 'sub_h+metal_t']
    if template == 'microstrip':
        native = ports['expect']['discrete_ports']
        assert native['1']['start'] == [-12, 0, 1.2]
        assert native['2']['end'] == [12, 0, 0]
        assert native['2']['properties']['impedance_ohms'] == 65
        assert ports['calls'][1]['args'] == [
            '-board_l/2', '-strip_w/2', 'sub_h', '-board_l/2', 'strip_w/2', 'sub_h']


@pytest.mark.parametrize('template,bad', [
    ('microstrip', {'strip_w': 20, 'board_w': 10}),
    ('periodic-cell', {'period': 8, 'patch_w': 8}),
    ('microstrip', {'fmax': 1, 'fmin': 2}),
    ('periodic-cell', {'sub_h': False}),
    ('microstrip', {'board_l': float('nan')}),
    ('periodic-cell', {'unknown': 5}),
])
def test_invalid_inputs_never_produce_a_plan(tmp_path, template, bad):
    from cst_automation.scaffold_model import write_project

    write_project(tmp_path, template)
    path = tmp_path / 'inputs.json'
    path.write_text(json.dumps({**read(path), **bad}), encoding='utf-8')
    with pytest.raises(ValueError):
        runpy.run_path(str(tmp_path / 'model.py'))['generate']()
    assert not (tmp_path / 'output' / 'plan.json').exists()


def test_floquet_boundary_prefix_still_requires_a_model_band(tmp_path):
    from cst_automation.scaffold_model import write_project

    write_project(tmp_path, 'periodic-cell')
    plan = runpy.run_path(str(tmp_path / 'model.py'))['generate']()
    with pytest.raises(ValueError, match='model band'):
        prepare_build(plan['stages'][:-1], preview=plan['preview'])
    plan['stages'][3]['calls'] = plan['stages'][3]['calls'][:2]
    with pytest.raises(ValueError, match='Floquet'):
        prepare_build(plan['stages'], preview=plan['preview'])
