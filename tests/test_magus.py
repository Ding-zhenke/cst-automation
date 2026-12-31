"""Synthetic references only. Never ship images or databases from an installation."""
import json
import sqlite3
from contextlib import closing

import pytest

from cst_automation.discovery import describe_api
from cst_automation.magus import lookup_magus
from tpc_service.sessions.task_cli import main

PNG = b'\x89PNG\r\n\x1a\n'


def parameter(name, kind, value):
    return dict(name=name, unitType=kind, value=str(value), shortName=name[0])


def reference(**freq):
    return dict(displayName='Test patch', referenceValue=next(iter(freq), None),
                parameters=[parameter(k, 'Frequency', v) for k, v in freq.items()] + [
                    parameter('width', 'Length', .012), parameter('h', 'Length', .001),
                    parameter('eps', 'Unitless', 3.8), parameter('bend', 'Angle', 45),
                    parameter('count', 'NumberOfItems', 5), parameter('z', 'Impedance', 50)],
                sketches=[dict(name='top.png'), dict(name='side.png')])


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / '示例 #.db'
    with closing(sqlite3.connect(path)) as db:
        def put(attribute, tid, value):
            name = 'attr_class_' + attribute
            db.execute(f'CREATE TABLE IF NOT EXISTS {name} (tid INTEGER, value)')
            db.execute(f'INSERT INTO {name} VALUES (?,?)', (tid, value))
        for i, ref in enumerate((reference(frequency_centre=3e9),
                                 reference(frequency_minimum=5e9, frequency_maximum=7e9)), 1):
            put('component_title', i, 'Rectangular patch <model>')
            put('component_referenceparameters', i, json.dumps(ref))
            put('component_tags', i, 'End-fire radiation')
            put('component_tags', i, 'X-band')
            for j, name in enumerate(['side.png', 'top.png']):
                key = i * 10 + j
                put('component_attach_ids', i, key)
                put('component_attach_filenames', i, name)
                put('dbstorage_data_item_class_id', 100 + key, key)
                put('component_content_data', 100 + key, PNG + name.encode())
        db.commit()
    return path


def test_direct_band_rank_and_ordered_sketches(catalog, tmp_path):
    before = catalog.read_bytes()
    out = tmp_path / 'review'
    result = lookup_magus('矩形贴片 端射', database=catalog, band_ghz=[5, 7], output_dir=out)
    assert catalog.read_bytes() == before
    assert result == json.loads((out / 'parameters.json').read_text(encoding='utf8'))
    direct, estimate = result['matches']
    assert direct['id'] == 2 and direct['match'] == 'direct_band'
    assert direct['parameters']['width']['candidate'] == 12
    assert estimate['length_scale'] == .5
    assert estimate['parameters']['width']['candidate'] == 6
    assert (out / direct['sketches'][0]['file']).read_bytes() == PNG + b'top.png'
    assert '&lt;model&gt;' in (out / 'index.html').read_text(encoding='utf8')
    with pytest.raises(FileExistsError):
        lookup_magus('patch', database=catalog, output_dir=out)


def test_scale_units_and_fixed_thickness(catalog):
    m, = lookup_magus('X-band', database=catalog, component_id=1, frequency_ghz=12,
                      fixed_mm={'h': .05})['matches']
    assert m['match'] == 'scaled' and m['length_scale'] == .25
    p = m['parameters']
    assert p['width']['unit'] == 'mm' and p['width']['candidate'] == 3
    assert p['h']['origin'] == 'fixed' and p['h']['candidate'] == .05
    assert p['frequency_centre']['candidate'] == 12
    for name in ('eps', 'bend', 'count', 'z'):
        assert p[name]['candidate'] == p[name]['original']
    assert m['warnings']


def test_centre_is_not_a_band_and_bandwidth_can_be_insufficient(catalog):
    m, = lookup_magus(database=catalog, component_id=1, band_ghz=(2, 4))['matches']
    assert m['match'] == 'direct_anchor' and m['source_band_ghz'] is None and m['warnings']
    n, = lookup_magus(database=catalog, component_id=2, band_ghz=(8, 16))['matches']
    assert n['length_scale'] == .5 and n['parameters']['frequency_minimum']['candidate'] == 10
    assert any('带宽不足' in w for w in n['warnings'])


def test_reference_cases(tmp_path):
    path = tmp_path / 'design.json'
    def lookup(record, **args):
        path.write_text(json.dumps(record), encoding='utf8')
        return lookup_magus(reference=path, **args)['matches'][0]
    m = lookup(reference(frequency_minimum=2e9), band_ghz=[5, 8])
    assert m['length_scale'] == .4 and m['anchor'] == 'frequency_minimum'
    m = lookup(reference(frequency_centre_1=2e9, frequency_centre_2=5e9), frequency_ghz=5)
    assert m['match'] == 'direct_anchor' and m['anchor'] == 'frequency_centre_2'
    (tmp_path / 'side.png').write_bytes(PNG)
    m = lookup(reference(), frequency_ghz=5, output_dir=tmp_path / 'unknown')
    assert m['match'] == 'unanchored' and m['parameters']['width']['candidate'] is None
    assert 'file' not in m['sketches'][0] and 'file' in m['sketches'][1]
    bad = reference(frequency_centre=1e9)
    bad['sketches'][0]['name'] = '../outside.png'
    with pytest.raises(ValueError):
        lookup(bad, output_dir=tmp_path / 'bad')
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('options', [
    dict(frequency_ghz=-1), dict(frequency_ghz=float('nan')), dict(band_ghz=(0, 1)),
    dict(band_ghz=(2, 1)), dict(band_ghz=(2, 3), frequency_ghz=2.5),
    dict(fixed_mm={'z': 20}, component_id=1), dict(fixed_mm={'foo': 1}, component_id=1),
    dict(fixed_mm={'h': .1}), dict(fixed_mm={'h': float('inf')}, component_id=1),
])
def test_invalid_inputs(catalog, options):
    with pytest.raises(ValueError):
        lookup_magus(database=catalog, **options)


def test_entrypoint_discovery_and_missing_source(catalog, tmp_path, capsys, monkeypatch):
    assert describe_api('天线尺缩')['matches'][0]['import_path'].endswith('magus.lookup_magus')
    assert main(['magus', 'patch', '--database', str(catalog), '--frequency-ghz', '6']) == 0
    assert json.loads(capsys.readouterr().out)['matches'][0]['match'] == 'direct_band'
    assert main(['magus', '--database', str(catalog), '--id', '1', '--fixed-mm', 'h', '.05']) == 0
    assert json.loads(capsys.readouterr().out)['matches'][0]['parameters']['h']['candidate'] == .05
    assert lookup_magus('no-such-structure', database=catalog)['count'] == 0
    monkeypatch.setenv('CST_INSTALL_PATH', str(tmp_path))
    with pytest.raises(FileNotFoundError):
        lookup_magus('patch')
    assert not (tmp_path / 'Examples/antennamagus.db').exists()
