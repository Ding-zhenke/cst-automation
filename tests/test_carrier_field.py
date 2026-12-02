import json

import numpy as np
import pytest

from cst_automation.carrier_field import export_field_basis, reconstruct_field


def field(path, kind="E", value=2, reverse=False, repeat=False):
    unit = "V/m" if kind == "E" else "A/m"
    header = " ".join(f"{kind}{axis}{part} [{unit}]" for axis in "xyz" for part in ("Re", "Im"))
    points = [1, 2, 1] if repeat else [1, 2]
    if reverse:
        points.reverse()
    rows = [f"{i} 0 0 {value*i} 0 0 0 0 0" + (" 4" if kind == "K" else "") for i in points]
    path.write_text("x [um] y [um] z [um] " + header + (" Area [um^2]" if kind == "K" else "")
                    + "\n------\n" + "\n".join(rows), encoding="utf-8")


@pytest.mark.parametrize("kind", ["E", "K"])
def test_phase_normalization_reordered_grid_and_native_check(tmp_path, kind):
    field(tmp_path / "left.txt", kind, repeat=kind == "K")
    field(tmp_path / "right.txt", kind, value=4, reverse=True, repeat=kind == "K")
    spec = {"em_id": "model-A", "run_id": 1, "frequency_GHz": 10,
            "reference_wave": "peak", "field_phasor": "peak",
            "ports": [{"port": p, "reference_ohm": 50, "a_ref": ref, "path": file}
                      for p, ref, file in [("R", [0, 2], "right.txt"), ("L", [2, 0], "left.txt")]]}
    basis = tmp_path / "basis.json"
    basis.write_text(json.dumps(spec))
    (tmp_path / "waves.csv").write_text("direction,port,frequency_GHz,reference_ohm,a_re_sqrt_W_rms,a_im_sqrt_W_rms\n"
                                       "forward,L,10,50,0,1\nforward,R,10,50,1,0\n")
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"em_id":"model-A", "frequency_GHz":10, "direction":"forward",
                                "drive_port":"L", "wave":"rms", "csv":"waves.csv"}))
    out = tmp_path / "out.npz"
    receipt = reconstruct_field(basis, case, out)
    with np.load(out) as data:
        np.testing.assert_allclose(data["field"][:, 0], -np.sqrt(2) * data["coordinates"][:, 0])
        assert receipt["points"] == (3 if kind == "K" else 2)
    with pytest.raises(FileExistsError):
        reconstruct_field(basis, case, out)
    with pytest.raises(ValueError, match="units or spatial grid|different field quantity"):
        field(tmp_path / "other.txt", "H")
        reconstruct_field(basis, case, tmp_path / "bad.npz", native_reference=tmp_path/"other.txt")
    assert not (tmp_path/"bad.npz").exists()
    del spec["ports"][0]["path"]
    basis.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match="Missing field basis"):
        reconstruct_field(basis, case, tmp_path/"bad.npz")


def test_export_basis_completes_only_when_all_leaves_export(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import hashlib
    import cst_solver

    project = tmp_path / "saved.cst"
    project.write_bytes(b"saved")
    run_ids = [0, 3]
    monkeypatch.setattr(cst_solver, "Result", lambda _: SimpleNamespace(get_all_run_ids=lambda: run_ids))

    class App:
        cst_file = SimpleNamespace(model3d=SimpleNamespace(is_solver_running=lambda: False),
                                   filename=lambda: str(project))
        def export_complex_field_ascii(self, tree, path, **options):
            from pathlib import Path
            if tree.endswith("[2]"):
                raise ValueError("Missing native leaf")
            field(Path(path))

    port = {"port": "1", "a_ref": [1, 0], "reference_ohm": 50,
            "tree": r"2D/3D Results\E-Field\e-field (f=3) [1]"}
    spec = {"em_id": "net", "run_id": 3, "frequency_GHz": 3, "reference_wave": "peak",
            "project_sha256": hashlib.sha256(b"saved").hexdigest(), "field_phasor": "peak",
            "ports": [port, dict(port, port="2", tree=r"2D/3D Results\E-Field\e-field (f=3) [2]")]}
    folder = tmp_path/"published"
    with pytest.raises(ValueError, match="Missing native leaf"):
        export_field_basis(App(), spec, folder)
    assert not folder.exists()
    spec["ports"].pop()
    run_ids.append(4)
    with pytest.raises(ValueError, match="run selection"):
        export_field_basis(App(), spec, folder)
    run_ids.pop()
    with pytest.raises(ValueError, match="conflicts"):
        export_field_basis(App(), dict(spec, frequency_GHz=2), folder)
    with pytest.raises(ValueError, match="conflicts"):
        export_field_basis(App(), dict(spec, ports=[dict(port, port="17")]), folder)
    saved = json.loads(export_field_basis(App(), spec, folder).read_text())
    assert saved["ports"][0]["tree"] == port["tree"] and len(saved["ports"][0]["sha256"]) == 64
