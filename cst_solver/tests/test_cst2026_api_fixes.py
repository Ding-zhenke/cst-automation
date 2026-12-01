"""Regression contracts for the user-reported CST2026 API failures.

These tests capture commands and native dispatch; they never start CST.
"""
from types import SimpleNamespace
from unittest.mock import Mock
import json
import re
import subprocess
import sys

import pytest

from cst_solver.modeling.curves import CurvesMixin
from cst_solver.modeling.wcs import WCSMixin
from cst_solver.simulation.boundary import BoundaryMixin
from cst_solver.simulation.ports import PortMixin
from cst_solver.simulation.solver import SolverMixin
from cst_solver.units import UnitsMixin


class Host(BoundaryMixin, PortMixin, CurvesMixin, WCSMixin, SolverMixin, UnitsMixin):
    def __init__(self):
        self.history = []
        self.sweep = SimpleNamespace(Start=Mock(), EnableSequence=Mock())
        self.cst_file = SimpleNamespace(model3d=SimpleNamespace(
            add_to_history=lambda name, code: self.history.append((name, code)),
            ParameterSweep=self.sweep,
            Units=SimpleNamespace(GetUnit=Mock(return_value='GHz'))),
            schematic=SimpleNamespace(Units=SimpleNamespace(
                SetUnit=Mock(), GetUnit=Mock(return_value='pF'))))


@pytest.mark.parametrize('method', ['boundary', 'set_boundary'])
def test_non_symmetric_boundary_directions_are_not_swapped(method):
    app = Host()
    expected = dict(xmin='electric', xmax='magnetic', ymin='open',
                    ymax='expanded open', zmin='electric', zmax='open')
    getattr(app, method)(**expected)
    actual = {k.lower(): v for k, v in re.findall(
        r'\.(Xmin|Xmax|Ymin|Ymax|Zmin|Zmax)\s+"([^"]+)"', app.history[-1][1])}
    assert actual == expected


@pytest.mark.parametrize('port', ['Zmin', 'zmax'])
def test_floquet_uses_documented_methods_without_resetting_other_port(port):
    app = Host()
    app.create_floquet_port(port, 4, reference_plane_distance='-D')
    code = app.history[-1][1]
    assert f'.Port "{port.capitalize()}"' in code
    assert '.SetNumberOfModesConsidered "4"' in code
    assert '.SetDistanceToReferencePlane "-D"' in code
    for unsupported in ('.PortNumber', '.NumberOfModes ', '.Distance ',
                        '.Create', '.Reset', '.Label', '.Folder'):
        assert unsupported not in code


@pytest.mark.parametrize('port', [1, 2, '1', 'front', '', None])
def test_ambiguous_floquet_port_ids_fail_before_history_dispatch(port):
    app = Host()
    with pytest.raises(ValueError, match='Zmin|Zmax'):
        app.create_floquet_port(port)
    assert app.history == []


@pytest.mark.parametrize('modes', [0, -1, True, 2.5])
def test_invalid_floquet_modes_fail_before_dispatch(modes):
    app = Host()
    with pytest.raises(ValueError):
        app.create_floquet_port('Zmax', modes)
    assert app.history == []


@pytest.mark.parametrize('metadata', [{'label': 'custom'}, {'folder': 'ports'}])
def test_unsupported_floquet_metadata_is_not_silently_discarded(metadata):
    app = Host()
    with pytest.raises(ValueError):
        app.create_floquet_port('Zmax', **metadata)
    assert app.history == []


@pytest.mark.parametrize('temperature,canonical', [
    ('Celsius', 'degC'), ('cELsiUs', 'degC'), ('Kelvin', 'K'),
    ('kelvin', 'K'), ('Fahrenheit', 'degF'), ('K', 'K')])
def test_units_use_setunit_and_accept_legacy_temperature_aliases(temperature, canonical):
    app = Host()
    app.set_units(temperature=temperature)
    code = app.history[-1][1]
    assert '.Reset' not in code
    assert '.SetUnit "Length", "mm"' in code
    assert '.SetUnit "Temperature", "'+canonical+'"' in code
    assert '.SetUnit "Inductance"' not in code
    assert '.SetUnit "Capacitance"' not in code
    electrical = app.cst_file.schematic.Units.SetUnit
    assert electrical.call_count == 5
    electrical.assert_any_call('Inductance', 'nH')
    electrical.assert_any_call('Capacitance', 'pF')


@pytest.mark.parametrize('dimension', ['frequency', 'Frequency', 'FREQUENCY'])
def test_unit_query_uses_official_dimension_getter(dimension):
    app = Host()
    assert app.get_units(dimension) == 'GHz'
    app.cst_file.model3d.Units.GetUnit.assert_called_once_with('Frequency')


def test_electrical_unit_query_uses_schematic_instead_of_model3d():
    app = Host()
    assert app.get_units('Capacitance') == 'pF'
    app.cst_file.schematic.Units.GetUnit.assert_called_once_with('Capacitance')
    app.cst_file.model3d.Units.GetUnit.assert_not_called()


def test_unknown_or_unreadable_units_return_unknown_without_wrong_dispatch():
    app = Host()
    assert app.get_units('made_up') == 'unknown'
    app.cst_file.model3d.Units.GetUnit.assert_not_called()
    app.cst_file.schematic.Units.GetUnit.assert_not_called()
    app.cst_file.model3d.Units.GetUnit.side_effect = RuntimeError('native failure')
    assert app.get_units('length') == 'unknown'
    del app.cst_file.schematic
    assert app.get_units('voltage') == 'unknown'


def test_three_dimensional_line_keeps_z_and_parameter_expressions():
    app = Host()
    app.create_line('x0', 2, '-D', 4, 'y1', 'h+1', name='probe', curve='feed')
    code = app.history[-1][1]
    assert 'With Polygon3D' in code
    assert '.Point "x0", "2", "-D"' in code
    assert '.Point "4", "y1", "h+1"' in code
    assert '.Name "probe"' in code and '.Curve "feed"' in code
    assert '.Point1' not in code and '.Point2' not in code


def test_wcs_reset_resets_definition_as_well_as_activating_global():
    app = Host()
    app.reset_wcs()
    code = app.history[-1][1]
    assert 'WCS.Reset' not in code
    assert '.SetOrigin "0", "0", "0"' in code
    assert '.SetNormal "0", "0", "1"' in code
    assert '.SetUVector "1", "0", "0"' in code
    assert '.ActivateWCS "global"' in code


def test_start_sweep_does_not_use_history_or_reset_sequences():
    app = Host()
    app.start_parameter_sweep()
    app.sweep.Start.assert_called_once_with()
    assert app.history == []


def test_configure_sweep_preserves_existing_sequences_and_starts_separately():
    app = Host()
    app.configure_parameter_sweep('state01')
    app.sweep.Start.assert_called_once_with()
    commands = '\n'.join(c for _, c in app.history)
    assert '.Reset' not in commands and '.SetSequence' not in commands
    assert 'Start' not in commands
    assert '.EnableSequence "state01", "True"' in commands


def test_add_sequence_and_samples_do_not_clear_existing_state():
    app = Host()
    app.add_parameter_sweep_sequence('state10')
    app.add_sweep_parameter_samples('state10', 'w', .2, .4, 3)
    commands = '\n'.join(c for _, c in app.history)
    assert '.Reset' not in commands and 'DeleteAllSequences' not in commands
    assert '.AddSequence "state10"' in commands
    assert '.AddParameter_Samples "state10", "w"' in commands


def test_configure_without_start_never_dispatches_solver():
    app = Host()
    app.configure_parameter_sweep(start=False)
    app.sweep.Start.assert_not_called()
    assert app.history == []


@pytest.mark.parametrize('sequence', ['bad"name', 'line\nbreak', None, 1])
def test_invalid_sweep_sequence_never_writes_or_starts(sequence):
    app = Host()
    with pytest.raises(ValueError):
        app.configure_parameter_sweep(sequence)
    assert app.history == []
    app.sweep.Start.assert_not_called()


def test_doctor_accepts_explicit_json_without_probing_or_starting_CST():
    result = subprocess.run([sys.executable, '-m', 'cst_solver', 'doctor', '--json'],
                            capture_output=True, text=True)
    assert result.returncode in (0, 1), result.stderr
    assert isinstance(json.loads(result.stdout), dict)
