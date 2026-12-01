"""Saved schematic result access; never falls back to 3D or run zero."""
import csv
import hashlib
import json
import math
import os
import shutil
import tempfile
from pathlib import Path

from cst_solver.environment import _load_cst_module
from .adapter import CircuitError


def _json_parameters(parameters):
    """Preserve native values, refusing opaque or non-finite identities."""
    import numpy as np

    def convert(value):
        if isinstance(value, np.generic):
            value = value.item()
        if isinstance(value, dict):
            if any(not isinstance(key, str) or not key for key in value):
                raise ValueError("Parameter names must be nonempty strings")
            return {key: convert(item) for key, item in value.items()}
        if isinstance(value, (list, tuple, np.ndarray)):
            return [convert(item) for item in value]
        if isinstance(value, complex):
            return {"real": convert(value.real), "imag": convert(value.imag)}
        if value is None or isinstance(value, (str, bool, int)):
            return value
        if isinstance(value, float) and math.isfinite(value):
            return value
        raise ValueError("Unsupported or non-finite parameter value")

    try:
        return convert(parameters)
    except (TypeError, ValueError) as exc:
        raise CircuitError("circuit_result_read_failed", str(exc)) from exc


def _touchstone_request(matrix_paths, port_order, reference_ohm, frequency_unit):
    from cst_automation.touchstone import FREQUENCY_UNITS

    if (not isinstance(port_order, (list, tuple)) or not 1 <= len(port_order) <= 128
            or any(not isinstance(name, str) or not name.strip()
                   or any(c in name for c in "\r\n\x00") for name in port_order)
            or len(set(port_order)) != len(port_order)):
        raise CircuitError("circuit_result_read_failed", "port_order requires unique nonempty port labels")
    n = len(port_order)
    if (not isinstance(matrix_paths, (list, tuple)) or len(matrix_paths) != n
            or any(not isinstance(row, (list, tuple)) or len(row) != n for row in matrix_paths)):
        raise CircuitError("circuit_result_read_failed", "matrix_paths must be a complete square matrix matching port_order")
    paths = [path for row in matrix_paths for path in row]
    if (any(not isinstance(path, str) or not path.strip()
            or any(c in path for c in "\r\n\x00") for path in paths)
            or len(set(paths)) != n * n):
        raise CircuitError("circuit_result_read_failed", "Each S matrix entry needs its own explicit result tree path")
    if (type(reference_ohm) not in (int, float) or not math.isfinite(reference_ohm)
            or reference_ohm <= 0 or frequency_unit not in FREQUENCY_UNITS):
        raise CircuitError("circuit_result_read_failed", "A positive real reference_ohm and explicit supported frequency_unit are required")
    return paths


def _positive_runs(runs):
    if (not isinstance(runs, (list, tuple)) or not runs
            or any(type(run) is not int or run <= 0 for run in runs)
            or len(set(runs)) != len(runs)):
        raise CircuitError("circuit_result_read_failed", "Positive unique stored Run IDs are required; Current Run 0 is not exportable")
    return sorted(runs)


def quantity_values(values, explicit_unit=None):
    units = set()
    numbers = []
    array_unit = getattr(values, "unit", explicit_unit)
    for item in values:
        unit = getattr(item, "unit", array_unit)
        if unit is None:
            raise CircuitError("circuit_result_read_failed", "Result unit is unknown; no inferred unit substituted")
        units.add(str(unit))
        value = complex(getattr(item, "value", item))
        if not math.isfinite(value.real) or not math.isfinite(value.imag):
            raise CircuitError("circuit_result_read_failed", "Non-finite result sample")
        numbers.append(value)
    if len(units) != 1 or not numbers:
        raise CircuitError("circuit_result_read_failed", "Empty curve or inconsistent units")
    return numbers, units.pop()


def task_result_path(path, task_name):
    return path.startswith((task_name + '\\', 'Tasks\\' + task_name + '\\'))


def axis_unit(item, axis, tree_path):
    label = str(getattr(item, axis + 'label', '')).strip()
    if ' / ' in label:
        unit = label.rsplit(' / ', 1)[1].strip()
        if unit:
            return unit
    if axis == 'y' and not label and '\\S-Parameters\\' in tree_path:
        return '1'
    return None


class CircuitResult:
    def __init__(self, path):
        self.path = str(Path(path).resolve())
        if not Path(self.path).is_file():
            raise CircuitError("circuit_result_read_failed", "Saved project not found", path=self.path)
        try:
            self.project = _load_cst_module("cst.results").ProjectFile(self.path, allow_interactive=True)
            self.module = self.project.get_schematic()
        except Exception as exc:
            raise CircuitError("circuit_result_read_failed", str(exc), path=self.path) from exc

    def get_tree_items(self, *, task_name=None):
        try:
            items = [str(item) for item in self.module.get_tree_items()]
            return [p for p in items if task_name is None or task_result_path(p, task_name)]
        except Exception as exc:
            raise CircuitError("circuit_result_read_failed", str(exc)) from exc

    def get_run_ids(self, tree_path):
        if tree_path not in self.get_tree_items():
            raise CircuitError("circuit_result_read_failed", "Result tree item not found", tree_path=tree_path)
        return list(self.module.get_run_ids(tree_path))

    def get_parameter_combination(self, run_id):
        if type(run_id) is not int:
            raise CircuitError("circuit_result_read_failed", "run_id must be an integer")
        try:
            return dict(self.module.get_parameter_combination(run_id))
        except Exception as exc:
            raise CircuitError("circuit_result_read_failed", str(exc), run_id=run_id) from exc

    def read_curve(self, tree_path, *, run_id):
        if type(run_id) is not int or run_id not in self.get_run_ids(tree_path):
            raise CircuitError("circuit_result_read_failed", "Requested run is unavailable", tree_path=tree_path, run_id=run_id)
        try:
            item = self.module.get_result_item(tree_path, run_id=run_id)
            native_run = getattr(item, "run_id", run_id)
            if native_run != run_id:
                raise CircuitError("circuit_result_read_failed", "Result item returned a different Run ID",
                                   tree_path=tree_path, run_id=run_id, native_run_id=native_run)
            x, xu = quantity_values(item.get_xdata(), axis_unit(item, 'x', tree_path))
            y, yu = quantity_values(item.get_ydata(), axis_unit(item, 'y', tree_path))
            if len(x) != len(y) or any(v.imag != 0 for v in x):
                raise CircuitError("circuit_result_read_failed", "Axis mismatch or complex x axis")
            samples = [[a.real, b.real, b.imag] for a, b in zip(x, y)]
            digest = hashlib.sha256(json.dumps(samples, allow_nan=False).encode()).hexdigest()
            return {"x": [v.real for v in x], "y": y, "x_unit": xu, "y_unit": yu,
                    "domain": "schematic", "project_path": self.path, "tree_path": tree_path, "run_id": run_id,
                    "parameters": self.get_parameter_combination(run_id), "sample_digest": digest,
                    "amplitude_convention": "unknown", "current_direction": "unknown", "fft_window": "unknown"}
        except CircuitError:
            raise
        except Exception as exc:
            raise CircuitError("circuit_result_read_failed", str(exc), tree_path=tree_path, run_id=run_id) from exc

    def export_csv(self, tree_path, destination, *, run_id):
        path = Path(destination).resolve()
        meta_path = Path(str(path) + ".json")
        if path.suffix.lower() != ".csv" or path.exists() or meta_path.exists() or path == Path(self.path):
            raise CircuitError("circuit_result_read_failed", "Export requires a new .csv and new metadata path; no overwrite", destination=str(path))
        curve = self.read_curve(tree_path, run_id=run_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow([f'x [{curve["x_unit"]}]', f'y_real [{curve["y_unit"]}]', f'y_imag [{curve["y_unit"]}]'])
            writer.writerows((x, y.real, y.imag) for x, y in zip(curve["x"], curve["y"]))
        metadata = {k: v for k, v in curve.items() if k not in ("x", "y")}
        with meta_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(metadata, ensure_ascii=False, indent=2))
        return {"metadata": metadata, "artifacts": [str(path.resolve()), str(meta_path.resolve())]}

    def _touchstone_case(self, matrix_paths, *, run_id, reference_ohm,
                        frequency_unit, parameter_names=None, expected_parameters=None):
        import numpy as np

        parameters = _json_parameters(self.get_parameter_combination(run_id))
        if not isinstance(parameters, dict) or not parameters:
            raise CircuitError("circuit_result_read_failed", "Stored parameter combination is missing", run_id=run_id)
        if parameter_names is not None:
            missing = [name for name in parameter_names if name not in parameters]
            if missing:
                raise CircuitError("circuit_result_read_failed", "Required stored parameters are missing",
                                   run_id=run_id, missing=missing)
        expected = None
        if expected_parameters is not None:
            if not isinstance(expected_parameters, dict) or not expected_parameters:
                raise CircuitError("circuit_result_read_failed", "expected_parameters must be a nonempty parameter mapping")
            expected = _json_parameters(expected_parameters)
            mismatched = [key for key, value in expected.items()
                          if key not in parameters or parameters[key] != value]
            if mismatched:
                raise CircuitError("circuit_result_read_failed", "Stored parameters do not match the requested case",
                                   run_id=run_id, mismatched=mismatched)

        n = len(matrix_paths)
        frequencies, matrix, curves = None, None, []
        for row, paths in enumerate(matrix_paths):
            for column, tree_path in enumerate(paths):
                curve = self.read_curve(tree_path, run_id=run_id)
                if _json_parameters(curve["parameters"]) != parameters:
                    raise CircuitError("circuit_result_read_failed", "Stored parameters changed during export", run_id=run_id)
                dimensionless = curve["y_unit"] in ("1", "dimensionless") or (
                    curve["y_unit"] == "" and "\\S-Parameters\\" in tree_path)
                if curve["x_unit"] != frequency_unit or not dimensionless:
                    raise CircuitError("circuit_result_read_failed", "S data must be dimensionless and use the requested frequency unit",
                                       tree_path=tree_path, run_id=run_id,
                                       x_unit=curve["x_unit"], y_unit=curve["y_unit"])
                axis = np.asarray(curve["x"], dtype=float)
                if np.any(axis < 0) or not np.all(np.diff(axis) > 0):
                    raise CircuitError("circuit_result_read_failed", "Frequency axis must be nonnegative and strictly increasing",
                                       tree_path=tree_path, run_id=run_id)
                if frequencies is None:
                    frequencies = axis.copy()
                    matrix = np.empty((len(axis), n, n), dtype=complex)
                elif not np.array_equal(axis, frequencies):
                    raise CircuitError("circuit_result_read_failed", "S matrix frequency axes differ", tree_path=tree_path, run_id=run_id)
                matrix[:, row, column] = curve["y"]
                # Ask for native references explicitly. Older SDK signatures may
                # omit this option; unknown data remains a caller assertion, never
                # a guessed 50-ohm default. Conflicting available data is rejected.
                normalization = {"source": "caller", "native_reference_status": "unavailable"}
                try:
                    item = self.module.get_result_item(tree_path, run_id=run_id, load_impedances=True)
                except TypeError as exc:
                    normalization["native_reference_load_error"] = f"{type(exc).__name__}: {exc}"
                    item = self.module.get_result_item(tree_path, run_id=run_id)
                if getattr(item, "run_id", run_id) != run_id:
                    raise CircuitError("circuit_result_read_failed", "Reference read returned a different Run ID", run_id=run_id)
                getter = getattr(item, "get_ref_imp_data", None)
                if callable(getter):
                    try:
                        native_reference = getter()
                    except Exception as exc:
                        normalization["native_reference_error"] = f"{type(exc).__name__}: {exc}"
                    else:
                        if native_reference is not None and np.size(native_reference):
                            try:
                                reference = np.asarray(native_reference, dtype=complex)
                            except (TypeError, ValueError) as exc:
                                raise CircuitError("circuit_result_read_failed", "Unrecognized native reference impedance data",
                                                   tree_path=tree_path, run_id=run_id) from exc
                            if (not np.isfinite(reference).all() or np.any(reference.imag != 0)
                                    or not np.all(reference.real == reference_ohm)):
                                raise CircuitError("circuit_result_read_failed", "Native S-wave reference conflicts with scalar reference_ohm; no renormalization performed",
                                                   tree_path=tree_path, run_id=run_id)
                            normalization = {"source": "native_and_caller", "native_reference_status": "verified",
                                             "native_reference_impedance": reference.real.tolist()}
                curves.append({"row": row + 1, "column": column + 1, "tree_path": tree_path,
                               "sample_digest": curve["sample_digest"], "normalization": normalization})
        metadata = {"run_id": run_id, "parameters": parameters,
                    "expected_parameters": expected, "samples": len(frequencies),
                    "fmin": float(frequencies[0]), "fmax": float(frequencies[-1]), "curves": curves}
        return metadata, frequencies, matrix

    def _touchstone_manifest(self, matrix_paths, port_order, reference_ohm, frequency_unit):
        return {"schema_version": 1, "status": "complete", "domain": "schematic",
                "source_kind": "native_saved_run",
                "project_path": self.path, "port_count": len(port_order), "port_order": list(port_order),
                "matrix_paths": [list(row) for row in matrix_paths], "reference_ohm": float(reference_ohm),
                "frequency_unit": frequency_unit, "renormalized": False, "wave_definition": "unknown",
                "solver_verified": False, "execution_identity_verified": False}

    def export_touchstone(self, destination, *, matrix_paths, port_order, reference_ohm,
                         frequency_unit, run_id, expected_parameters=None):
        """Export an explicit saved schematic S matrix and its identity sidecar.

        Rows are response ports and columns are excitation ports, both in
        ``port_order``. Paths must be discovered with ``get_tree_items``. The
        supplied real reference must match native S waves; no renormalization,
        solve, raw-EM substitution or Current Run fallback is performed.
        """
        from cst_automation.touchstone import write_touchstone

        _touchstone_request(matrix_paths, port_order, reference_ohm, frequency_unit)
        _positive_runs([run_id])
        path = Path(destination).resolve()
        meta_path = Path(str(path) + ".json")
        if path.suffix.lower() != f".s{len(port_order)}p" or path.exists() or meta_path.exists():
            raise CircuitError("circuit_result_read_failed", "Export needs a new matching .sNp and metadata path; no overwrite",
                               destination=str(path))
        case, frequencies, matrix = self._touchstone_case(matrix_paths, run_id=run_id,
            reference_ohm=reference_ohm, frequency_unit=frequency_unit, expected_parameters=expected_parameters)
        metadata = {**self._touchstone_manifest(matrix_paths, port_order, reference_ohm, frequency_unit), **case}
        path.parent.mkdir(parents=True, exist_ok=True)
        # Read/validate the complete matrix before publishing any output.
        write_touchstone(path, frequencies, matrix, reference_ohm, frequency_unit=frequency_unit,
                         comments=(f"CST schematic Run ID: {run_id}", "Port order: " + json.dumps(list(port_order)),
                                   "Parameters: " + json.dumps(case["parameters"], ensure_ascii=False, sort_keys=True)))
        metadata.update(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        with meta_path.open("x", encoding="utf-8") as stream:
            json.dump(metadata, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        return {"metadata": metadata, "artifacts": [str(path), str(meta_path)]}

    def export_touchstone_sweep(self, output_dir, *, matrix_paths, port_order, reference_ohm,
                               frequency_unit, run_ids=None, parameter_names=None, expected_parameters=None):
        """Export stored schematic sweep points, retaining every native parameter.

        With ``run_ids=None`` all matrix paths must have identical positive run
        sets. An explicit subset still requires every selected run on every path.
        ``parameter_names`` asserts geometry/device-state parameter presence; it
        never drops other stored parameters. ``expected_parameters`` optionally
        maps every selected run (integer or decimal-string key) to its expected
        parameter subset, rejecting missing or mismatched cases. Existing output
        directories are refused; incomplete batches are never published.
        """
        from cst_automation.touchstone import write_touchstone

        paths = _touchstone_request(matrix_paths, port_order, reference_ohm, frequency_unit)
        if parameter_names is not None and (not isinstance(parameter_names, (list, tuple)) or not parameter_names
                or any(not isinstance(name, str) or not name.strip() for name in parameter_names)
                or len(set(parameter_names)) != len(parameter_names)):
            raise CircuitError("circuit_result_read_failed", "parameter_names must contain unique nonempty names")
        destination = Path(output_dir).resolve()
        if destination.exists():
            raise CircuitError("circuit_result_read_failed", "Output directory exists; no overwrite", destination=str(destination))
        available = []
        for path in paths:
            native_runs = self.get_run_ids(path)
            if (not isinstance(native_runs, (list, tuple))
                    or any(type(run) is not int or run < 0 for run in native_runs)
                    or len(set(native_runs)) != len(native_runs)):
                raise CircuitError("circuit_result_read_failed", "Invalid native Run ID list", tree_path=path)
            available.append(_positive_runs([run for run in native_runs if run != 0]))
        selected = available[0] if run_ids is None else _positive_runs(run_ids)
        if any((runs != selected if run_ids is None else not set(selected).issubset(runs)) for runs in available):
            raise CircuitError("circuit_result_read_failed", "S matrix stored Run ID coverage is incomplete; no intersection or old-run fallback")
        expected_by_run = {}
        if expected_parameters is not None:
            if not isinstance(expected_parameters, dict):
                raise CircuitError("circuit_result_read_failed", "expected_parameters must map every selected Run ID to parameters")
            for key, value in expected_parameters.items():
                if type(key) is int:
                    run = key
                elif isinstance(key, str) and key.isascii() and key.isdecimal() and str(int(key)) == key:
                    run = int(key)
                else:
                    raise CircuitError("circuit_result_read_failed", "Expected Run ID keys must be positive integers or canonical decimal strings")
                if run in expected_by_run or not isinstance(value, dict) or not value:
                    raise CircuitError("circuit_result_read_failed", "Expected cases require unique Run IDs and nonempty parameter mappings")
                expected_by_run[run] = value
            if set(expected_by_run) != set(selected):
                raise CircuitError("circuit_result_read_failed", "Expected parameter cases must exactly cover selected Run IDs")
        cases = [self._touchstone_case(matrix_paths, run_id=run, reference_ohm=reference_ohm,
                                      frequency_unit=frequency_unit, parameter_names=parameter_names,
                                      expected_parameters=expected_by_run.get(run)) for run in selected]
        destination.parent.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=f".{destination.name}.", dir=str(destination.parent)))
        try:
            records = []
            for case, frequencies, matrix in cases:
                filename = f"run_{case['run_id']}.s{len(port_order)}p"
                output = stage / filename
                write_touchstone(output, frequencies, matrix, reference_ohm, frequency_unit=frequency_unit,
                    comments=(f"CST schematic Run ID: {case['run_id']}", "Port order: " + json.dumps(list(port_order)),
                              "Parameters: " + json.dumps(case["parameters"], ensure_ascii=False, sort_keys=True)))
                records.append({**case, "file": filename, "sha256": hashlib.sha256(output.read_bytes()).hexdigest()})
            manifest = {**self._touchstone_manifest(matrix_paths, port_order, reference_ohm, frequency_unit),
                        "parameter_names": list(parameter_names) if parameter_names is not None else None,
                        "case_count": len(records), "cases": records}
            (stage / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                                 encoding="utf-8")
            os.rename(stage, destination)
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise
        return {**manifest, "output_dir": str(destination),
                "artifacts": [str(destination / record["file"]) for record in records] + [str(destination / "manifest.json")]}
