"""Portable template behavior with fake CST objects, never native CST calls."""

import hashlib
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest

from cst_automation.result_templates import stage_python_result_template
from cst_automation.templates import write_schematic_sp_audit_template
from cst_automation.templates import schematic_sp_audit as template


def settings_for(tmp_path):
    return {
        "output_directory": str(tmp_path / "audit"),
        "task_name": r"Sweep\LoadedSP",
        "port_order": ["incident mode", "transmitted mode"],
        "matrix_tree_paths": [
            [rf"Tasks\Sweep\LoadedSP\S-Parameters\S{i},{j}" for j in (1, 2)]
            for i in (1, 2)
        ],
        "frequency_unit": "GHz",
    }


class Curve:
    def __init__(self):
        self.arrays = {"x": [1.0, 2.0], "yre": [0.25, 0.5], "yim": [-0.1, -0.2]}
        self.xunit, self.yunit = "GHz", ""

    def GetArray(self, axis):
        return self.arrays[axis]

    def GetXUnit(self):
        return self.xunit

    def GetYUnit(self):
        return self.yunit


class Tree:
    def __init__(self, settings):
        self.curves = {path: Curve() for row in settings["matrix_tree_paths"] for path in row}
        self.ids = {path: ["Schematic:RunID:3", "Schematic:RunID:41"] for path in self.curves}
        self.reads = []

    def GetResultIDsFromTreeItem(self, path):
        return self.ids[path]

    def GetResultFromTreeItem(self, path, result_id):
        self.reads.append((path, result_id))
        return self.curves[path]


class App:
    def __init__(self, settings):
        self.ResultTree = Tree(settings)
        self.counts = []

    def Result0D(self, name):
        assert name == ""
        return SimpleNamespace(SetData=self.counts.append)


def inputs(tmp_path):
    settings = settings_for(tmp_path)
    return (SimpleNamespace(result_id="Schematic:RunID:3", name="SP audit"),
            App(settings), SimpleNamespace(filename=lambda: str(tmp_path / "model.cst")), settings)


def test_reads_exact_framework_id_and_preserves_all_complex_matrix_entries(tmp_path):
    params, app, project, settings = inputs(tmp_path)
    template.evaluate(params, app, project, settings)
    files = list((tmp_path / "audit").glob("*.json"))
    assert len(files) == 1
    report = json.loads(files[0].read_text(encoding="utf-8"))
    assert [rid for _, rid in app.ResultTree.reads] == [params.result_id] * 4
    assert report["curves_row_major"][0]["imag"] == [-0.1, -0.2]
    assert report["parameter_combination"] is None
    assert report["parameter_association_status"] == "requires_saved_result_parameter_lookup"
    assert report["freshness_verified"] is False
    assert report["em_update_verified"] is False
    assert report["touchstone_exported"] is False
    assert app.counts == [8]
    digest = report.pop("audit_sha256")
    canonical = json.dumps(report, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    assert digest == hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_repeat_is_idempotent_but_changed_data_with_same_run_is_preserved(tmp_path):
    args = inputs(tmp_path)
    template.evaluate(*args)
    template.evaluate(*args)
    assert len(list((tmp_path / "audit").glob("*.json"))) == 1
    next(iter(args[1].ResultTree.curves.values())).arrays["yre"][0] = 0.75
    template.evaluate(*args)
    assert len(list((tmp_path / "audit").glob("*.json"))) == 2


@pytest.mark.parametrize("rid", ["Schematic:RunID:0", "3D:RunID:3", "", None, 3, "Schematic:RunID:03"])
def test_no_zero_current_foreign_or_guessed_run(tmp_path, rid):
    params, app, project, settings = inputs(tmp_path)
    params.result_id = rid
    with pytest.raises(ValueError, match="positive Schematic"):
        template.evaluate(params, app, project, settings)
    assert not app.ResultTree.reads
    assert not (tmp_path / "audit").exists()


def test_missing_common_id_never_falls_back_to_larger_available_id(tmp_path):
    params, app, project, settings = inputs(tmp_path)
    app.ResultTree.ids[next(iter(app.ResultTree.curves))] = ["Schematic:RunID:41"]
    with pytest.raises(ValueError, match="not stored"):
        template.evaluate(params, app, project, settings)
    assert not app.ResultTree.reads
    assert not (tmp_path / "audit").exists()


@pytest.mark.parametrize("problem", ["grid", "nonfinite", "length", "frequency_unit", "dB", "missing"])
def test_incomplete_or_incompatible_matrix_is_not_archived(tmp_path, problem):
    args = inputs(tmp_path)
    curve = list(args[1].ResultTree.curves.values())[-1]
    if problem == "grid":
        curve.arrays["x"] = [1.0, 2.1]
    elif problem == "nonfinite":
        curve.arrays["yre"][0] = float("nan")
    elif problem == "length":
        curve.arrays["yim"] = [0.1]
    elif problem == "frequency_unit":
        curve.xunit = "MHz"
    elif problem == "dB":
        curve.yunit = "dB"
    else:
        args[1].ResultTree.curves[list(args[1].ResultTree.curves)[-1]] = None
    with pytest.raises(ValueError):
        template.evaluate(*args)
    assert not (tmp_path / "audit").exists()


def test_configured_template_is_standalone_and_stage_is_not_registration(tmp_path, monkeypatch):
    settings = settings_for(tmp_path)
    destination = tmp_path / "configured.py"
    receipt = write_schematic_sp_audit_template(destination, settings=settings)
    source = destination.read_text(encoding="utf-8")
    assert "import cst_automation" not in source and "import cst_solver" not in source
    assert receipt["native_cst_binding_required"] is True
    assert receipt["template_execution_verified"] is False
    with pytest.raises(FileExistsError):
        write_schematic_sp_audit_template(destination, settings=settings)
    fake_tbpp = ModuleType("cst.tbpp")
    fake_tbpp.TemplateSettings = SimpleNamespace
    monkeypatch.setitem(sys.modules, "cst.tbpp", fake_tbpp)
    namespace = {}
    exec(compile(source, str(destination), "exec"), namespace)
    persistent = {}
    declared = namespace["define"](persistent)
    assert persistent == settings
    assert declared.result_type == "0D" and declared.eval_type == "single_run"
    staged = stage_python_result_template(destination, tmp_path / "library", group="Audits", name="SP audit")
    assert Path(staged["path"]).read_text(encoding="utf-8") == source
    assert staged["native_cst_binding_required"] is True
    assert staged["solver_verified"] is False


@pytest.mark.parametrize("problem", ["relative_output", "mixed_task", "duplicate_path", "nonsquare", "duplicate_port"])
def test_bad_configuration_rejected_before_creating_template(tmp_path, problem):
    settings = settings_for(tmp_path)
    if problem == "relative_output":
        settings["output_directory"] = "relative"
    elif problem == "mixed_task":
        settings["matrix_tree_paths"][0][0] = r"Tasks\Other\S-Parameters\S1,1"
    elif problem == "duplicate_path":
        settings["matrix_tree_paths"][0][0] = settings["matrix_tree_paths"][1][1]
    elif problem == "nonsquare":
        settings["matrix_tree_paths"].pop()
    else:
        settings["port_order"] = ["same", "same"]
    destination = tmp_path / "must_not_exist" / "template.rtpy"
    with pytest.raises(ValueError):
        write_schematic_sp_audit_template(destination, settings=settings)
    assert not destination.parent.exists()
