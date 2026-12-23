import hashlib
import json
from pathlib import Path
import runpy
import struct
from types import SimpleNamespace

import pytest

from tpc_service.errors import ServiceError
from tpc_service.sessions import model_exports, solid_export

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/cst-blender/scripts"
blend = runpy.run_path(str(SCRIPTS / "blend.py"))


def test_dispatch_requires_new_capability_and_fixed_destination():
    state = dict(backend="cst", status="ready", projects={"p": {"saved": True}},
                 worker_capabilities=[model_exports.CAPABILITY])
    with pytest.raises(ServiceError):
        model_exports.check_worker(state, "p", model_exports.SOLIDS)
    state["worker_capabilities"].append(model_exports.SOLID_CAPABILITY)
    assert model_exports.check_worker(state, "p", model_exports.SOLIDS)["saved"]
    with pytest.raises(ServiceError):
        model_exports.validate(model_exports.SOLIDS, dict(project_id="p", path="override"))


def test_native_inventory_and_conversion(tmp_path):
    calls = []

    def execute(code, timeout):
        calls.append(code)
        (tmp_path / "inventory.txt").write_text(
            "um\t1\n部件:Pin\tCopper\t-2000\t0\t0\t1000\t0\t0\n", encoding="utf-8")
        (tmp_path / "0.stl").write_bytes(
            bytes(80) + struct.pack("<I12fH", 1, 0, 0, 1, -2, 0, 0, 0, 1, 0, 0, 0, 0, 0))

    handle = SimpleNamespace(model3d=SimpleNamespace(execute_vba_code=execute))
    result = solid_export.export_solids(handle, tmp_path)
    assert len(calls) == 1 and ".WriteCAD" in calls[0] and ".WriteMesh" not in calls[0]
    part, = json.loads(result.read_text(encoding="utf-8"))["parts"]
    assert part["name"] == "部件:Pin" and part["material"] == "Copper"
    path, box, count = blend["measure"](part, tmp_path)
    assert count == 1 and box == part["loose_mm"] == [-2, 0, 0, 1, 0, 0]
    path.write_bytes(b"solid t\n" + b"vertex 20 2 0\n"*3)
    with pytest.raises(ValueError, match="checksum"):
        blend["measure"](part, tmp_path)
    part["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="outside CST"):
        blend["measure"](part, tmp_path)


@pytest.mark.parametrize("header", ["mm\t2", "mm\t0", "bad\t1"])
def test_incomplete_export(tmp_path, header):
    (tmp_path / "inventory.txt").write_text(header + "\nx:y\tPEC\t0\t1\t0\t1\t0\t1\n")
    with pytest.raises(ValueError):
        solid_export.inventory(tmp_path)


def test_two_background_processes(tmp_path, monkeypatch):
    driver = runpy.run_path(str(SCRIPTS / "convert.py"))
    calls = []
    output = tmp_path / "sample.blend"

    def run(args, **kwargs):
        calls.append(args)
        if len(calls) == 2:
            output.with_suffix(".check.json").write_text("{}")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(driver["subprocess"], "run", run)
    driver["convert"]("blender", tmp_path / "manifest.json", output)
    assert [cmd[-3] for cmd in calls] == ["build", "check"]
    assert str(output) in calls[1][:calls[1].index("--python")]
    assert all("--background" in cmd and "--disable-autoexec" in cmd for cmd in calls)
