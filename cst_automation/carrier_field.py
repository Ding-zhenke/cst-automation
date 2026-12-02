"""Export and combine saved single-mode CST fields using complex ADS port waves."""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import tempfile
from pathlib import Path

import numpy as np

__all__ = ["export_field_basis", "reconstruct_field"]


def _sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _positive(value):
    if isinstance(value, bool) or not math.isfinite(float(value)) or float(value) <= 0:
        raise ValueError("Expected a finite positive frequency or reference impedance")
    return float(value)


def _ports(spec):
    if not all(isinstance(spec.get(k), (str, int)) and not isinstance(spec[k], bool)
               and str(spec[k]).strip() for k in ("em_id", "run_id")):
        raise ValueError("Specify EM network identity and saved run identity")
    _positive(spec["frequency_GHz"])
    if spec["reference_wave"] not in ("rms", "peak") or spec["field_phasor"] not in ("rms", "peak"):
        raise ValueError("Specify rms or peak for both wave and field")
    ports = {}
    paths = set()
    files = set()
    for port in spec["ports"]:
        key = str(port["port"])
        if not key.strip() or key in ports or port.get("mode", 1) != 1:
            raise ValueError("Expected unique physical port IDs, one mode per port")
        _positive(port["reference_ohm"])
        pair = port["a_ref"]
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("a_ref requires [real, imaginary]")
        ref = complex(*pair)
        if not np.isfinite(ref) or ref == 0:
            raise ValueError("Invalid basis reference incident wave")
        if "tree" in port:
            if not port["tree"].startswith("2D/3D Results\\") or port["tree"] in paths:
                raise ValueError("Expected distinct full tree leaves for individual excitations")
            leaf = port["tree"].rsplit("\\", 1)[-1]
            identity = re.search(r"\(f\s*=\s*([\d.eE+-]+)\s*(GHz|MHz|kHz|Hz)?\s*\)"
                                 r"\s*\[(\d+)(?:\(1\))?\]$", leaf, re.I)
            if not identity:
                raise ValueError(f"Expected a native frequency and single-port excitation in {leaf!r}")
            units = {"ghz": 1., "mhz": 1e-3, "khz": 1e-6, "hz": 1e-9}
            unit = (identity[2] or spec.get("tree_frequency_unit", "GHz")).lower()
            if (unit not in units or not math.isclose(float(identity[1]) * units[unit],
                    float(spec["frequency_GHz"]), abs_tol=1e-9, rel_tol=0) or
                    identity[3] != str(port.get("native_port", key))):
                raise ValueError(f"Native frequency or excitation conflicts with the map for {key}: {leaf}")
            paths.add(port["tree"])
        if "path" in port:
            field_file = Path(port["path"])
            if not port["path"] or field_file in files:
                raise ValueError("Each port needs its own recorded field file")
            files.add(field_file)
        ports[key] = port
    if not ports:
        raise ValueError("No physical ports supplied")
    return ports


def export_field_basis(app, spec, destination, *, step=None, grid=None):
    """Export declared existing field leaves through a caller-owned idle CST app."""
    from cst_solver import Result

    ports = _ports(spec)
    if app.cst_file.model3d.is_solver_running() is not False:
        raise RuntimeError("The saved field export requires an idle owning CST project")
    project = Path(app.cst_file.filename()).resolve()
    project_hash = _sha(project)
    if spec.get("project_sha256") != project_hash:
        raise ValueError("Supply the verified project_sha256 of the open saved CST project")
    run_ids = sorted({int(n) for n in Result(str(project)).get_all_run_ids()})
    positive = [n for n in run_ids if n > 0]
    if (positive or run_ids) != [int(spec["run_id"])]:
        raise ValueError(f"Ambiguous or mismatched saved run selection: native run IDs {run_ids}. "
                         "Supply fields exported from the explicitly selected run.")
    target = Path(destination).resolve()
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        folder = Path(staging) / "basis"
        folder.mkdir()
        manifest = dict(spec, ports=[], project_sha256=project_hash, saved_run_ids=run_ids,
                        sampling={"step": step, "grid": grid})
        for index, port in enumerate(ports.values(), 1):
            item = dict(port)
            if item.get("tree"):
                path = folder / f"field_{index}.txt"
                options = {"step": step} if grid is None else {"step": step, "grid": grid}
                app.export_complex_field_ascii(item["tree"], str(path), **options)
                item.update(path=path.name, sha256=_sha(path))
            elif "path" in item:
                raise ValueError("Supply a native tree leaf for each requested export")
            manifest["ports"].append(item)
        (folder / "basis.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        folder.rename(target)
    return target / "basis.json"


def _read_field(path):
    with path.open(encoding="utf-8-sig") as stream:
        header = stream.readline()
        fields = re.findall(r"(\w+)\s*\[([^]]+)\]", header)
        if re.sub(r"\w+\s*\[[^]]+\]", "", header).strip() or len(fields) not in (9, 10):
            raise ValueError(f"Unsupported field header: {path}")
        labels, units = zip(*fields)
        kind = labels[3][0]
        expected = tuple(kind + axis + part for axis in "xyz" for part in ("Re", "Im"))
        if (labels[:3] != ("x", "y", "z") or kind not in ("E", "H", "K")
                or labels[3:9] != expected or len(set(units[:3])) != 1
                or len(set(units[3:9])) != 1 or units[3] != ("V/m" if kind == "E" else "A/m")
                or (labels[9:] and (kind != "K" or labels[9:] != ("Area",)))):
            raise ValueError(f"Unrecognized complex field columns: {path}")
        values = np.loadtxt((line for line in stream if line.strip() and line.strip().strip("-")),
                            ndmin=2)
    if values.shape[0] == 0 or values.shape[1] != len(labels) or not np.isfinite(values).all():
        raise ValueError(f"Incomplete or non-finite field data: {path}")
    # Some native surface meshes repeat identical facets. Keep their multiplicity.
    grid = values[:, [0, 1, 2, 9]] if len(labels) == 10 else values[:, :3]
    order = np.lexsort(grid.T[::-1])
    grid = grid[order]
    vector = (values[:, 3:9:2] + 1j * values[:, 4:9:2])[order]
    repeated = (grid[1:] == grid[:-1]).all(axis=1)
    if repeated.any() and (kind != "K" or grid.shape[1] != 4 or
                           (vector[1:][repeated] != vector[:-1][repeated]).any()):
        raise ValueError("Ambiguous field samples with repeated spatial keys")
    return (kind, units[0], units[3], *units[9:]), grid, vector


def _waves(path, case, ports, frequency):
    convention = case["wave"]
    if convention not in ("peak", "rms"):
        raise ValueError("Specify peak or rms incident waves")
    keys = [f"a_{part}_sqrt_W_{convention}" for part in ("re", "im")]
    out = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        required = {"direction", "port", "frequency_GHz", "reference_ohm", *keys}
        if len(columns) != len(set(columns)) or not required <= set(columns):
            raise ValueError("Wave file lacks unambiguous physical port/frequency/complex wave columns")
        for row in reader:
            if row["direction"] != case["direction"] or not math.isclose(
                    float(row["frequency_GHz"]), frequency, rel_tol=0, abs_tol=1e-9):
                continue
            port = row["port"]
            if port not in ports or port in out or row.get("mode", "1") != "1":
                raise ValueError(f"Unexpected, duplicate or multimode wave at port {port}")
            if not math.isclose(_positive(row["reference_ohm"]), float(ports[port]["reference_ohm"]),
                                abs_tol=1e-9, rel_tol=1e-12):
                raise ValueError(f"Reference impedance mismatch at {port}")
            out[port] = complex(*(float(row[key]) for key in keys))
            if not np.isfinite(out[port]):
                raise ValueError(f"Non-finite incident wave at {port}")
    if set(out) != set(ports):
        raise ValueError(f"Missing incident waves for ports {sorted(set(ports) - set(out))}")
    return out


def reconstruct_field(basis_file, case_file, output, *, native_reference=None):
    """Combine complex vectors on a common native grid. Save one exclusive NPZ."""
    basis_file, case_file, output = map(Path, (basis_file, case_file, output))
    if output.exists():
        raise FileExistsError(output)
    basis = json.loads(basis_file.read_text(encoding="utf-8-sig"))
    case = json.loads(case_file.read_text(encoding="utf-8-sig"))
    ports = _ports(basis)
    frequency = _positive(case["frequency_GHz"])
    if case["em_id"] != basis["em_id"] or not math.isclose(
            frequency, float(basis["frequency_GHz"]), abs_tol=1e-9, rel_tol=0):
        raise ValueError("Case and basis have different EM identities or physical frequencies")
    wavefile = case_file.parent / case["csv"]
    waves = _waves(wavefile, case, ports, frequency)
    scale = (math.sqrt(2) if basis["reference_wave"] == "peak" else 1) / (
        math.sqrt(2) if case["wave"] == "peak" else 1)
    phaseshift = 1
    if "drive_port" in case:
        drive = waves[str(case["drive_port"])]
        if drive == 0:
            raise ValueError("Drive phase is undefined for a zero wave")
        phaseshift = np.exp(-1j * np.angle(drive))
    receipt = {"em_id": basis["em_id"], "run_id": basis["run_id"], "frequency_GHz": frequency,
               "direction": case["direction"], "field_phasor": basis["field_phasor"],
               "drive_port": case.get("drive_port"), "basis_sha256": _sha(basis_file),
               "case_sha256": _sha(case_file), "waves_sha256": _sha(wavefile), "ports": {}}
    total = grid = signature = None
    for name, port in ports.items():
        factor = waves[name] * scale * phaseshift / complex(*port["a_ref"])
        item = {"factor": [float(factor.real), float(factor.imag)]}
        receipt["ports"][name] = item
        if "path" not in port and factor == 0:
            continue
        if "path" not in port:
            raise ValueError(f"Missing field basis for nonzero input on port {name}")
        path = basis_file.parent / port["path"]
        item["sha256"] = _sha(path)
        if port.get("sha256", item["sha256"]) != item["sha256"]:
            raise ValueError(f"Field file changed for port {name}")
        sig, coordinates, vector = _read_field(path)
        if total is None:
            signature, grid = sig, coordinates
            total = np.zeros_like(vector)
        elif sig != signature or not np.array_equal(coordinates, grid):
            raise ValueError(f"Field quantity, units or spatial grid differs for port {name}")
        total += factor * vector
    if total is None:
        raise ValueError("At least one basis is required to define the output grid")
    receipt.update(quantity=signature[0], coordinate_unit=signature[1], field_unit=signature[2],
                   points=len(grid), area_unit=signature[3] if len(signature) == 4 else None)
    if native_reference is not None:
        path = Path(native_reference)
        sig, coords, ref = _read_field(path)
        if sig != signature or not np.array_equal(grid, coords):
            raise ValueError("Native reference has a different field quantity, unit or grid")
        error = total - ref * phaseshift
        norm = np.linalg.norm(ref)
        receipt["native_comparison"] = {"sha256": _sha(path),
                                         "max_abs_error": float(np.abs(error).max()),
                                         "relative_l2": float(np.linalg.norm(error)/norm) if norm else None}
        if grid.shape[1] == 4:
            if np.any(grid[:, 3] < 0):
                raise ValueError("Negative surface element area")
            area = grid[:, 3, None]
            power = np.sum(area * np.abs(ref)**2)
            receipt["native_comparison"]["area_weighted_relative_l2"] = (
                float(np.sqrt(np.sum(area * np.abs(error)**2) / power)) if power else None)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        temp = Path(directory) / "combined.npz"
        np.savez_compressed(temp, coordinates=grid[:, :3], field=total, magnitude=np.linalg.norm(total, axis=1),
                            receipt=json.dumps(receipt, ensure_ascii=False),
                            **({"area": grid[:, 3]} if grid.shape[1] == 4 else {}))
        # A Windows rename fails if the destination exists and also works on
        # volumes or hosts where creating hard links is restricted.
        if os.name == "nt":
            os.rename(temp, output)
        else:
            os.link(temp, output)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("basis")
    parser.add_argument("case")
    parser.add_argument("output")
    parser.add_argument("--native-reference")
    args = parser.parse_args()
    try:
        result = reconstruct_field(args.basis, args.case, args.output, native_reference=args.native_reference)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f"Field reconstruction failed: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
