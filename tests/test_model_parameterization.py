"""Check model request review and generated History entirely offline."""
from copy import deepcopy
import hashlib
import inspect
import json
from types import SimpleNamespace

import pytest

from cst_automation.parameterization import _FIELDS, review_parameterization
from cst_solver import setup as CstSetup
from tpc_service.sessions.model_api import dispatch
from tpc_service.sessions.validation import validate


def test_review_fields_follow_real_signatures():
    for method, fields in _FIELDS.items():
        assert set(fields) <= inspect.signature(getattr(CstSetup, method)).parameters.keys()


def test_fixed_values_and_numeric_expressions_include_zero_band_but_skip_origin(caplog):
    calls = [
        {"method": "set_frequency_range", "args": [0, "204"]},
        {"method": "square", "args": ["-L/2", "L/2", 0, "(800)-250", "-0.0", 30, "metal"]},
        {"method": "create_polygon", "kwargs": {"data": [[0, "w"], ["2e-3", "w"], ["x", 0]]}},
        {"method": "translate", "args": ["metal", [0, "pitch", "sqr(3)/2"]]},
        {"method": "create_cylinder", "args": [[0, 0], ["r", 0], [0, "h"], "pin"]},
    ]
    original = deepcopy(calls)
    report = review_parameterization(calls)
    assert [(r["call_index"], r["field"], r["reason"]) for r in report] == [
        (0, "fmin", "fixed_band"), (0, "fmax", "fixed_band"),
        (1, "ymax", "fixed_geometry"), (1, "zmax", "fixed_geometry"),
        (2, "data[1][0]", "fixed_geometry"), (3, "vector[2]", "fixed_geometry")]
    checksum = hashlib.sha256(json.dumps(calls, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    validate("model_api", dict(project_id="project", stage_id="settings",
                               calls=calls, preview_digest=checksum))
    assert "fixed_geometry" not in caplog.text
    assert "fixed_band" not in caplog.text
    assert calls == original


def test_parameter_names_and_free_port_range_opt_in():
    calls = [
        {"method": "para", "args": ["fmin", 0], "kwargs": {"expression": "Lower bound (GHz)"}},
        {"method": "set_frequency_range", "kwargs": {"fmin": "Fmin", "fmax": "f0+bw/2"}},
        {"method": "create_waveguide_port_free", "args": [1],
         "kwargs": {"xrange": [0, 0], "yrange": ["-W/2", "W/2"],
                    "zrange": [0, "h"], "orientation": "xmin"}},
    ]
    assert review_parameterization(calls) == []
    calls[2]["kwargs"]["parameterized_ranges"] = False
    assert [r["reason"] for r in review_parameterization(calls)] == ["use_parameterized_ranges"] * 3
    calls[2]["kwargs"]["parameterized_ranges"] = True
    assert review_parameterization(calls, ["f0", "bw", "w", "h"]) == []
    assert review_parameterization(calls, ["f0", "w", "h"]) == [
        dict(call_index=1, method="set_frequency_range", field="fmax",
             value="f0+bw/2", reason="unknown_parameter")]


@pytest.mark.parametrize("value", ["1+", "a; b", ""])
def test_unparsed_inputs_are_visible(value):
    report = review_parameterization([dict(method="set_frequency_range", args=[value, "fmax"])])
    assert [r["reason"] for r in report] == ["unparsed_expression"]


def test_session_keeps_design_expressions_through_history():
    history = []
    app = object.__new__(CstSetup)
    app.cst_file = SimpleNamespace(model3d=SimpleNamespace(
        add_to_history=lambda title, code: history.append(code)))
    calls = [
        dict(method="set_frequency_range", args=["fmin", "fmax"]),
        dict(method="create_brick", args=["-L/2", "L/2", "-W/2", "W/2", 0, "h", "base"]),
        dict(method="create_triangular_prism",
             args=["pitch-gap", "h", ["x0", 0, "h"], [0, 0, 0], "post", "curve1"]),
        dict(method="create_discrete_port", args=[1, ["x0", 0, "h"], ["x0", 0, "h+gap"]]),
    ]
    assert not review_parameterization(calls, ["fmin", "fmax", "L", "W", "pitch", "gap", "x0", "h"])
    dispatch(app, calls)
    assert 'Solver.FrequencyRange "fmin", "fmax"' in history[0]
    assert '.Xrange "-L/2", "L/2"' in history[1]
    assert '.Point "0", "(pitch-gap)/sqr(3)"' in history[2]
    assert '.LineTo "-(pitch-gap)/(2)", "-(pitch-gap)/2/sqr(3)"' in history[2]
    assert '.LineTo "(pitch-gap)/(2)"' in history[2]
    assert '.Vector "x0", "0", "h"' in history[2]
    assert '.SetP2 "False", "x0", "0", "h+gap"' in history[3]
