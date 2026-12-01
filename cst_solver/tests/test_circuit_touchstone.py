"""Saved schematic exports: explicit matrices, immutable cases and no run fallback."""
import hashlib
import json
from types import SimpleNamespace

import pytest

from cst_solver.circuit.adapter import CircuitError
from cst_solver.circuit.results import CircuitResult


@pytest.fixture
def source(tmp_path, monkeypatch):
    path = tmp_path / "loaded.cst"
    path.write_text("offline fixture", encoding="utf-8")
    paths = [[r"Tasks\LoadedSP\S-Parameters\S1,1", r"Tasks\LoadedSP\S-Parameters\S1,2"],
             [r"Tasks\LoadedSP\S-Parameters\S2,1", r"Tasks\LoadedSP\S-Parameters\S2,2"]]
    parameters = {3: {"gap": 0.2, "state": 0, "R": 2.0}, 8: {"gap": 0.3, "state": 1, "R": 2000.0}}
    items = {}
    for row in range(2):
        for column in range(2):
            for run in (3, 8):
                values = [complex(10 * row + column + run / 10, 0.3), complex(20 * row + column, -0.4)]
                items[paths[row][column], run] = SimpleNamespace(
                    run_id=run, xlabel="Frequency / GHz", ylabel="",
                    get_xdata=lambda: [32., 38.], get_ydata=lambda values=values: values,
                    get_ref_imp_data=lambda: [[75., 75.], [75., 75.]])
    run_lists = {path: [0, 8, 3] for row in paths for path in row}
    module = SimpleNamespace(
        get_tree_items=lambda: list(run_lists), get_run_ids=lambda tree: run_lists[tree],
        get_parameter_combination=lambda run: parameters[run],
        get_result_item=lambda tree, run_id, load_impedances=False: items[tree, run_id])
    project = SimpleNamespace(get_schematic=lambda: module, get_3d=lambda: pytest.fail("raw EM must never be consulted"))
    import cst_solver.circuit.results as target
    monkeypatch.setattr(target, "_load_cst_module", lambda name: SimpleNamespace(ProjectFile=lambda *a, **k: project))
    options = dict(matrix_paths=paths, port_order=["external TM", "external TE"],
                   reference_ohm=75., frequency_unit="GHz")
    return SimpleNamespace(reader=CircuitResult(path), options=options, paths=paths,
                           items=items, parameters=parameters, run_lists=run_lists)


def data_rows(path):
    return [[float(value) for value in line.split()] for line in path.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith(("!", "#"))]


def test_single_preserves_complex_port_order_reference_and_native_identity(source, tmp_path):
    output = tmp_path / "loaded.s2p"
    result = source.reader.export_touchstone(output, run_id=8, expected_parameters={"gap": .3, "state": 1}, **source.options)
    row = data_rows(output)[0]
    assert row == [32., .8, .3, 10.8, .3, 1.8, .3, 11.8, .3]  # S11,S21,S12,S22
    assert "# GHz S RI R 75" in output.read_text(encoding="utf-8")
    meta = json.loads((tmp_path / "loaded.s2p.json").read_text(encoding="utf-8"))
    assert meta == result["metadata"]
    assert meta["domain"] == "schematic" and meta["source_kind"] == "native_saved_run"
    assert meta["port_order"] == source.options["port_order"]
    assert meta["parameters"] == source.parameters[8] and meta["run_id"] == 8
    assert meta["renormalized"] is False and meta["execution_identity_verified"] is False
    assert meta["sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert all(item["normalization"]["source"] == "native_and_caller" for item in meta["curves"])


def test_sweep_retains_geometry_and_device_state_for_each_run(source, tmp_path):
    output = tmp_path / "sweep"
    result = source.reader.export_touchstone_sweep(output, parameter_names=["gap", "state"],
        expected_parameters={"3": {"gap": .2, "state": 0}, "8": {"gap": .3, "state": 1}}, **source.options)
    assert [case["run_id"] for case in result["cases"]] == [3, 8]
    assert [case["parameters"] for case in result["cases"]] == [source.parameters[3], source.parameters[8]]
    assert result["case_count"] == 2 and len(result["artifacts"]) == 3
    assert json.loads((output / "manifest.json").read_text(encoding="utf-8"))["matrix_paths"] == source.paths
    for case in result["cases"]:
        assert case["sha256"] == hashlib.sha256((output / case["file"]).read_bytes()).hexdigest()


def test_partial_native_run_coverage_is_not_silently_intersected(source, tmp_path):
    source.run_lists[source.paths[1][1]] = [0, 3]
    with pytest.raises(CircuitError, match="coverage is incomplete"):
        source.reader.export_touchstone_sweep(tmp_path / "all", **source.options)
    assert not (tmp_path / "all").exists()
    result = source.reader.export_touchstone_sweep(tmp_path / "subset", run_ids=[3], **source.options)
    assert result["case_count"] == 1
    with pytest.raises(CircuitError, match="coverage is incomplete"):
        source.reader.export_touchstone_sweep(tmp_path / "missing", run_ids=[8], **source.options)


@pytest.mark.parametrize("fault", ["missing_tree", "wrong_run", "grid", "frequency_unit", "db", "nonfinite",
                                    "reference", "complex_reference", "no_parameters", "missing_parameter", "expected_state"])
def test_invalid_or_incomplete_cases_publish_nothing(source, tmp_path, fault):
    output = tmp_path / "bad"
    path = source.paths[1][0]
    item = source.items[path, 8]
    kwargs = {}
    if fault == "missing_tree":
        del source.run_lists[path]
    elif fault == "wrong_run":
        item.run_id = 3
    elif fault == "grid":
        item.get_xdata = lambda: [32., 37.]
    elif fault == "frequency_unit":
        item.xlabel = "Frequency / MHz"
    elif fault == "db":
        item.ylabel = "Magnitude / dB"
    elif fault == "nonfinite":
        item.get_ydata = lambda: [1., float("nan")]
    elif fault == "reference":
        item.get_ref_imp_data = lambda: [75., 50.]
    elif fault == "complex_reference":
        item.get_ref_imp_data = lambda: [75.+1j]
    elif fault == "no_parameters":
        source.parameters[8] = {}
    elif fault == "missing_parameter":
        kwargs["parameter_names"] = ["not_stored"]
    elif fault == "expected_state":
        kwargs["expected_parameters"] = {3: {"state": 0}, 8: {"state": 0}}
    with pytest.raises(CircuitError):
        source.reader.export_touchstone_sweep(output, **kwargs, **source.options)
    assert not output.exists()
    assert not list(tmp_path.glob(".bad.*"))


@pytest.mark.parametrize("run", [0, -1, True, 3.0, "3"])
def test_single_requires_positive_integer_run(source, tmp_path, run):
    with pytest.raises(CircuitError):
        source.reader.export_touchstone(tmp_path / "bad.s2p", run_id=run, **source.options)


@pytest.mark.parametrize("field,value", [("matrix_paths", [["x"]]), ("port_order", ["same", "same"]),
                                        ("reference_ohm", 0), ("frequency_unit", "unknown")])
def test_invalid_matrix_contract(source, tmp_path, field, value):
    with pytest.raises(CircuitError):
        source.reader.export_touchstone(tmp_path / "bad.s2p", run_id=3, **{**source.options, field: value})


def test_caller_reference_is_explicit_when_sdk_cannot_supply_it(source, tmp_path):
    for item in source.items.values():
        del item.get_ref_imp_data
    result = source.reader.export_touchstone(tmp_path / "caller.s2p", run_id=3, **source.options)
    assert all(entry["normalization"] == {"source": "caller", "native_reference_status": "unavailable"}
               for entry in result["metadata"]["curves"])


def test_native_reference_loading_is_requested(source, tmp_path):
    loaded = []

    def get_item(tree, run_id, load_impedances=False):
        if load_impedances:
            loaded.append(tree)
        return source.items[tree, run_id]

    source.reader.module.get_result_item = get_item
    source.reader.export_touchstone(tmp_path / "loaded_reference.s2p", run_id=3, **source.options)
    assert loaded == [path for row in source.paths for path in row]


def test_existing_outputs_are_preserved(source, tmp_path):
    output = tmp_path / "existing.s2p"
    sidecar = tmp_path / "existing.s2p.json"
    sidecar.write_text("preserve", encoding="utf-8")
    with pytest.raises(CircuitError):
        source.reader.export_touchstone(output, run_id=3, **source.options)
    assert not output.exists() and sidecar.read_text(encoding="utf-8") == "preserve"
    with pytest.raises(CircuitError):
        source.reader.export_touchstone_sweep(tmp_path, **source.options)


def test_write_failure_never_publishes_partial_sweep(source, tmp_path, monkeypatch):
    import cst_automation.touchstone as target
    original = target.write_touchstone

    def fail_second(path, *args, **kwargs):
        if path.name.startswith("run_8"):
            raise OSError("simulated disk failure")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(target, "write_touchstone", fail_second)
    with pytest.raises(OSError, match="disk failure"):
        source.reader.export_touchstone_sweep(tmp_path / "failed", **source.options)
    assert not (tmp_path / "failed").exists() and not list(tmp_path.glob(".failed.*"))


def test_full_three_port_matrix_uses_external_order_without_two_port_assumption(source, tmp_path):
    paths = [[f"Tasks\\LoadedSP\\S-Parameters\\S{row},{column}" for column in range(1, 4)] for row in range(1, 4)]
    source.reader.module.get_tree_items = lambda: [path for row in paths for path in row]
    source.reader.module.get_run_ids = lambda path: [3]
    source.reader.module.get_result_item = lambda tree, run_id: SimpleNamespace(
        run_id=3, xlabel="Frequency / GHz", ylabel="", get_xdata=lambda: [1.],
        get_ydata=lambda: [complex(int(tree[-3]), int(tree[-1]))])
    output = tmp_path / "external.s3p"
    source.reader.export_touchstone(output, matrix_paths=paths, port_order=["TM", "TE", "higher mode"],
        reference_ohm=75., frequency_unit="GHz", run_id=3)
    flattened = [number for row in data_rows(output) for number in row]
    assert flattened == [1.] + [number for row in range(1, 4) for column in range(1, 4) for number in (row, column)]


@pytest.mark.parametrize("expected", [{3: {"state": 0}}, {"03": {"state": 0}, "8": {"state": 1}},
                                       {3: {}, 8: {"state": 1}}, {3: {"state": 0}, "3": {"state": 0}, 8: {"state": 1}}])
def test_expected_run_mapping_must_be_complete_and_unambiguous(source, tmp_path, expected):
    with pytest.raises(CircuitError):
        source.reader.export_touchstone_sweep(tmp_path / "bad", expected_parameters=expected, **source.options)
