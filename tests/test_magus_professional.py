"""Synthetic local Professional directory with optional update."""
import json
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import pytest

from cst_automation.magus import lookup_magus
from tpc_service.sessions.task_cli import main


SKETCH = b'''<Canvas Width="200" Height="100" xmlns="urn:test">
<Canvas Canvas.Top="-30"><Path Data="M 10,30 L 100,40 Z" Fill="#80aabbcc"
Stroke="#FF123456" StrokeThickness="2px" StrokeDashArray="3 2"/>
<Ellipse Width="10" Height="12" Canvas.Left="3" Fill="#FFFFFFFF"/></Canvas></Canvas>'''
KEY = 'Planar_(Linear_tapered_slot_MS-fed)'


@pytest.fixture
def installed(tmp_path, monkeypatch):
    monkeypatch.setenv('CST_INSTALL_PATH', str(tmp_path))
    folder = tmp_path / 'AntennaMagus'
    folder.mkdir()
    with ZipFile(folder / 'datastore-professional.dat', 'w') as base:
        base.writestr(f'Antennas/{KEY}/DesignSketches/top.xaml', SKETCH)
        base.writestr(f'Antennas/{KEY}/DesignSketches/side.xaml', SKETCH)
        base.writestr('Antennas/Index.bin', b'')
        base.writestr('Antennas/../DesignSketches/outside.xaml', SKETCH)
        base.writestr('Antennas/Bad/DesignSketches/../outside.xaml', SKETCH)
        base.writestr('Antennas/Other/Information/Images/image.png', b'')
    return folder


def test_overlay_and_static_render(installed, tmp_path):
    with ZipFile(installed / 'delta-professional.dat', 'w') as patch:
        patch.writestr(f'Antennas/{KEY}/DesignSketches/top.xaml', SKETCH.replace(b'200', b'210'))
        patch.writestr('Antennas/Wire_(New)/DesignSketches/top.xaml', SKETCH)
    out = tmp_path / 'figures'
    report = lookup_magus(output_dir=out, band_ghz=[76, 116])
    assert report['catalog_count'] == report['count'] == 2 and report['reference_count'] == 0
    assert report == json.loads((out / 'parameters.json').read_text(encoding='utf8'))
    assert len(report['sources']) == 2
    row = report['matches'][0]
    assert row['catalog_key'] == KEY and row['match'] == 'catalog'
    assert row['length_scale'] is None and not row['parameters'] and not row['reference_ghz']
    top, side = row['sketches']
    assert top['archive'].startswith('delta') and side['archive'].startswith('datastore')
    svg = ET.parse(out / top['file']).getroot()
    assert svg.get('viewBox') == '0 0 210.0 100.0'
    assert svg.find('.//{*}path').get('stroke-dasharray') == '6.0 4.0'
    assert svg.find('.//{*}ellipse').get('cx') == '8.0'
    assert len(list(out.glob('*.svg'))) == 3
    assert '专业版结构图' in (out / 'index.html').read_text(encoding='utf8')
    assert lookup_magus('微带馈电 线性渐变槽')['count'] == 1
    assert lookup_magus('端射 LTSA')['count'] == 1
    assert lookup_magus('endfire')['count'] == 1
    assert lookup_magus(KEY)['count'] == 1
    assert not lookup_magus('Vivaldi')['count']


def test_no_execution_or_path_extraction(installed, tmp_path):
    with ZipFile(installed / 'delta-professional.dat', 'w') as patch:
        for k, data in enumerate((b'<Canvas Width="3" Height="4"><Button/></Canvas>',
                                  b'<!DOCTYPE Canvas>' + SKETCH,
                                  SKETCH.replace(b'#80aabbcc', b'url(https://invalid)'))):
            patch.writestr(f'Antennas/Unsafe/DesignSketches/{k}.xaml', data)
        patch.writestr('Antennas/Unsafe/DesignSketches/../../file.xaml', SKETCH)
    out = tmp_path / 'review'
    row, = lookup_magus('unsafe', output_dir=out)['matches']
    assert len(row['warnings']) == len(row['sketches']) == 3
    assert not list(out.glob('*.svg')) and not (tmp_path / 'file.xaml').exists()


def test_no_protected_member_reads(installed, tmp_path, monkeypatch):
    with ZipFile(installed / 'delta-professional.dat', 'w') as patch:
        patch.writestr(f'Antennas/{KEY}/DesignSketches/top.xaml', b'protected')
    old = ZipFile.infolist

    def mark_protected(self):
        entries = old(self)
        for member in entries:
            if member.filename.endswith('/top.xaml'):
                member.flag_bits |= 1
        return entries

    monkeypatch.setattr(ZipFile, 'infolist', mark_protected)
    row, = lookup_magus('LTSA', output_dir=tmp_path / 'review')['matches']
    assert 'file' not in row['sketches'][0] and '受保护' in row['warnings'][0]
    assert 'file' in row['sketches'][1]


def test_cli_and_explicit_sources(installed, capsys):
    assert main(['magus', '--professional', 'LTSA']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['catalog_count'] == 1 and report['matches'][0]['catalog_key'] == KEY
    with pytest.raises(FileNotFoundError):
        lookup_magus(library='examples')
    with pytest.raises(FileNotFoundError):
        lookup_magus(component_id=1)
    with pytest.raises(ValueError):
        lookup_magus(component_id=1, library='professional')
    with pytest.raises(ValueError):
        lookup_magus(library='bad')
