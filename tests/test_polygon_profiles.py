"""No SDK. Verify generated profile history and full-batch input preflight."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from cst_solver import setup as CstSetup
from tpc_service.errors import ServiceError
from tpc_service.sessions.model_api import dispatch


@pytest.fixture
def app():
    obj = object.__new__(CstSetup)
    obj.history = []
    obj.cst_file = SimpleNamespace(model3d=SimpleNamespace(
        add_to_history=lambda label, code: obj.history.append(code)))
    return obj


def test_sheet_closes_once_and_preserves_formulas(app):
    points = [['-W/2', 0], ['W/2', 0], ['W/2', 'L'], ['-W/2', 'L']]
    original = deepcopy(points)
    dispatch(app, [{'method': 'create_polygon_sheet', 'args': [points, 'trace'],
                    'kwargs': dict(curve='profiles', component='metal',
                                   material='Copper (annealed)', z='h+gap')}])
    assert points == original
    polygon, sheet, shift = app.history
    assert '.Point "-W/2", "0"' in polygon
    assert polygon.count('.LineTo') == 4
    assert '.LineTo "-W/2", "0"' in polygon
    assert 'With CoverCurve' in sheet and '.Curve "profiles:trace"' in sheet
    assert '.Component "metal"' in sheet and '.Material "Copper (annealed)"' in sheet
    assert '.Name "metal:trace"' in shift and '.Vector "0", "0", "h+gap"' in shift


def test_numeric_closed_prism_uses_no_extra_translation(app):
    dispatch(app, [{'method': 'create_polygon_prism',
                    'kwargs': dict(points=((0, 0), [3, 0], [0, 2], ['0', 0.0]),
                                   name='wedge', thickness=-2, z='0')}])
    polygon, prism = app.history
    assert polygon.count('.LineTo') == 3
    assert '.Thickness "-2"' in prism
    assert '.Curve "curve1:wedge"' in prism


def test_cut_translates_tool_before_subtract_in_target_component(app):
    dispatch(app, [{'method': 'cut_polygon',
                    'args': ['plate', [[0, 0], ['x', 0], [0, 'y']], 'slot', 'h+2*dz'],
                    'kwargs': dict(component='housing', z='-dz')}])
    polygon, tool, shift, cut = app.history
    assert '.LineTo "x", "0"' in polygon
    assert '.Thickness "h+2*dz"' in tool and '.Component "housing"' in tool
    assert '.Vector "0", "0", "-dz"' in shift
    assert 'Solid.Subtract "housing:plate", "housing:slot"' in cut


@pytest.mark.parametrize('change', [
    dict(points=[]), dict(points=[[0, 0], [1, 1], [0, 0]]),
    dict(points=[[0, 0], [1, 0], [2, 0]]),
    dict(points=[[0, 0], [1, 1], [1, 1], [0, 1]]),
    dict(points=[[0, 0], [1, 1], [0, 1, 2]]),
    dict(points=[[0, 0], [1, 1], [0, 'w+']]),
    dict(points=[[0, 0], [1, False], [0, 1]]),
    dict(thickness=None), dict(thickness=0), dict(thickness='0.0'),
    dict(z=float('nan')), dict(z='1e999'), dict(z='h";'),
    dict(name='plate'), dict(target='component:plate'),
    dict(component=''), dict(curve='outer:part'), dict(material='a"b'),
])
def test_bad_tool_stops_before_any_history(app, change):
    kwargs = dict(target='plate', points=[[0, 0], [1, 0], [0, 1]],
                  name='tool', thickness=1)
    kwargs.update(change)
    with pytest.raises(ValueError):
        app.cut_polygon(**kwargs)
    with pytest.raises(ServiceError) as error:
        dispatch(app, [{'method': 'new_curve', 'args': ['profiles']},
                       {'method': 'cut_polygon', 'kwargs': kwargs}])
    assert error.value.code == 'invalid_session_argument'
    assert app.history == []
