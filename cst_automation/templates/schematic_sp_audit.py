"""CST DS Python result template: audit an explicit complex SP matrix.

This file is deliberately self-contained: only stdlib and CST's own tbpp are
required in the CST interpreter. Configure it with the SDK-free writer, or edit
DEFAULT_SETTINGS_JSON before importing the .rtpy in the official Post dialog.
It neither exports Touchstone nor resolves structural parameter combinations.
"""

import hashlib
import json
import math
from pathlib import Path
import re


DEFAULT_SETTINGS_JSON = "{}"


def _checked_settings(settings):
    required = {"output_directory", "task_name", "port_order", "matrix_tree_paths", "frequency_unit"}
    if not isinstance(settings, dict) or set(settings) != required:
        raise ValueError("SP audit settings must contain exactly: " + ", ".join(sorted(required)))
    root = settings["output_directory"]
    if not isinstance(root, str) or not root or not Path(root).is_absolute():
        raise ValueError("output_directory must be an explicit absolute directory")
    task = settings["task_name"]
    if (not isinstance(task, str) or not task or task.startswith("Tasks\\")
            or any(not part or part in (".", "..") for part in task.split("\\"))
            or any(c in task for c in "/\r\n\0")):
        raise ValueError("task_name must be the actual task path relative to Tasks")
    ports = settings["port_order"]
    if (not isinstance(ports, list) or not ports
            or any(not isinstance(port, str) or not port.strip() for port in ports)
            or len(set(ports)) != len(ports)):
        raise ValueError("port_order must contain unique nonempty physical port/mode labels")
    matrix = settings["matrix_tree_paths"]
    n = len(ports)
    if (not isinstance(matrix, list) or len(matrix) != n
            or any(not isinstance(row, list) or len(row) != n for row in matrix)):
        raise ValueError("matrix_tree_paths must be a square output-port by input-port matrix")
    prefix = "Tasks\\" + task + "\\S-Parameters\\"
    flat = [path for row in matrix for path in row]
    if (any(not isinstance(path, str) or not path.startswith(prefix) or path == prefix
            or any(c in path for c in "\r\n\0") for path in flat)
            or len(set(flat)) != n * n):
        raise ValueError("Every matrix element must use a unique path under the explicit SP task")
    if settings["frequency_unit"] not in ("Hz", "kHz", "MHz", "GHz", "THz"):
        raise ValueError("frequency_unit must be the verified native frequency unit")
    return settings


def define(settings):
    """Persist caller configuration; declare one audited-sample count result."""
    from cst.tbpp import TemplateSettings

    if not settings:
        settings.update(json.loads(DEFAULT_SETTINGS_JSON))
    _checked_settings(settings)
    return TemplateSettings(result_type="0D", eval_type="single_run")


def _finite_array(result, axis):
    values = list(result.GetArray(axis))
    if any(isinstance(v, bool) for v in values):
        raise ValueError("Boolean SP samples are invalid")
    values = [float(value) for value in values]
    if not values or any(not math.isfinite(value) for value in values):
        raise ValueError("SP samples must be nonempty and finite")
    return values


def _audit(eval_params, calling_app, prj, settings):
    """Read only the supplied positive ID. Never guess current/last/max IDs."""
    _checked_settings(settings)
    result_id = eval_params.result_id
    if not isinstance(result_id, str) or not re.fullmatch(r"Schematic:RunID:[1-9][0-9]*", result_id):
        raise ValueError("SP audit requires a positive Schematic Result ID from the framework")
    project = Path(prj.filename())
    if not project.is_absolute() or project.suffix.lower() != ".cst":
        raise ValueError("SP audit requires an explicit saved project filename")
    tree = calling_app.ResultTree
    paths = [path for row in settings["matrix_tree_paths"] for path in row]
    # Check the entire matrix before reading any curve. Do not use a subset of
    # ports or a different ID to repair missing data.
    for path in paths:
        if result_id not in list(tree.GetResultIDsFromTreeItem(path)):
            raise ValueError("Framework Result ID is not stored for: " + path)
    curves = []
    grid = None
    for path in paths:
        result = tree.GetResultFromTreeItem(path, result_id)
        if result is None:
            raise ValueError("Missing native complex SP curve: " + path)
        if result.GetXUnit() != settings["frequency_unit"]:
            raise ValueError("Native frequency unit differs from configured unit: " + path)
        if result.GetYUnit() not in ("", "1"):
            raise ValueError("SP input must be a dimensionless complex coefficient: " + path)
        x, reals, imags = [_finite_array(result, axis) for axis in ("x", "yre", "yim")]
        if len(x) != len(reals) or len(x) != len(imags):
            raise ValueError("SP curve arrays have different lengths: " + path)
        if x[0] < 0 or any(a >= b for a, b in zip(x, x[1:])):
            raise ValueError("SP frequency axis must be nonnegative and strictly increasing")
        if grid is None:
            grid = x
        elif grid != x:
            raise ValueError("SP matrix frequency grids differ; audit does not interpolate")
        curves.append({"tree_path": path, "real": reals, "imag": imags})
    return {
        "schema": "cst-schematic-sp-audit-v1",
        "project_path": str(project),
        "template_name": str(eval_params.name),
        "result_domain": "schematic",
        "callback_result_id": result_id,
        "source_result_id": result_id,
        "task_name": settings["task_name"],
        "port_order": settings["port_order"],
        "matrix_order": "output_port_rows_input_port_columns",
        "frequency_unit": settings["frequency_unit"],
        "frequency": grid,
        "curves_row_major": curves,
        "parameter_combination": None,
        "parameter_association_status": "requires_saved_result_parameter_lookup",
        "freshness_verified": False,
        "em_update_verified": False,
        "source_impedance_verified": False,
        "touchstone_exported": False,
        "fields_exported": False,
    }


def evaluate(eval_params, calling_app, prj, settings):
    """Write an immutable run/data audit, returning the number of complex samples.

    A callback identity is not proof that the SP task or linked 3D block has
    recomputed. Resolve stored parameters and execution provenance separately.
    """
    report = _audit(eval_params, calling_app, prj, settings)
    canonical = json.dumps(report, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    report["audit_sha256"] = digest
    payload = (json.dumps(report, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2) + "\n").encode("utf-8")
    root = Path(settings["output_directory"]).resolve()
    root.mkdir(parents=True, exist_ok=True)
    run = report["source_result_id"].rsplit(":", 1)[1]
    destination = root / ("schematic-run-" + run + "-" + digest + ".json")
    if destination.resolve().parent != root:
        raise ValueError("Audit destination escaped its configured directory")
    try:
        with destination.open("xb") as stream:
            stream.write(payload)
    except FileExistsError:
        if destination.read_bytes() != payload:
            raise ValueError("Existing audit differs; refusing to replace it")
    result = calling_app.Result0D("")
    result.SetData(len(report["frequency"]) * len(report["curves_row_major"]))
    return result
