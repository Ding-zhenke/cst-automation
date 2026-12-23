import importlib.util
from pathlib import Path

import pytest


script = Path(__file__).resolve().parents[1] / "skills/cst-blender/scripts/views.py"
spec = importlib.util.spec_from_file_location("blender_views", script)
views = importlib.util.module_from_spec(spec)
spec.loader.exec_module(views)


def test_documented_plans():
    text = (script.parents[1] / "references/views.md").read_text(encoding="utf-8")
    plans = text.split("~~~json\n")[1:]
    assert len(plans) == 5
    for plan in plans:
        views.validate(views.json.loads(plan.split("~~~")[0]))


def test_selection():
    names = ["S:Outer", "S:Pin", "Cap"]
    changes = [{"match": ["S:*"]}, {"match": ["Cap"]}]
    assert [x for _, x in views.resolve(changes, names)] == [names[:2], ["Cap"]]
    with pytest.raises(ValueError, match="Overlapping"):
        list(views.resolve(changes + [{"match": ["S:Pin"]}], names))
    with pytest.raises(ValueError, match="No mesh"):
        list(views.resolve([{"match": ["cap"]}], names))


@pytest.mark.parametrize("bad", [
    {"move": []}, {"views": [{"id": "bad"}]}, {"restore": True, "moves": [{}]},
    {"materials": [{"match": ["X"], "name": "m", "rgb": [1, 1, 1], "ior": 0}]},
    {"materials": [{"match": ["X"], "name": "m", "rgb": [1, 1, 1], "transmission": 1.2}]},
    {"materials": [{"match": ["X"], "name": "m", "rgb": [1, 1, 1], "transparent_shadow": True}]},
    {"materials": [{"match": ["X"], "name": "m", "rgb": [1, 1, 1], "transmission": 1, "metallic": 1}]},
    {"render": "no"}, {"samples": 4}, {"studio": True}, {"hide": []},
    {"moves": [{"match": ["X"], "mm": [1, 2, float("nan")]}]},
    {"materials": [{"match": ["X"], "name": "m", "rgb": [1, 2, 3]}]},
    {"materials": [{"match": ["X"], "name": "m", "library": "b", "rgb": [1, 1, 1]}]},
])
def test_reject_invalid_plan(bad):
    with pytest.raises(ValueError):
        views.validate(bad)


def test_camera_ids_and_projection():
    p = dict(id="overview", center_mm=[0, 0, 1], width_mm=1, px=[200, 100], angles_deg=[0, 0])
    assert views.basis([0, 0]) == ((1, 0, 0), (0, 0, 1), (0, -1, 0))
    for other in ("OVERVIEW", "../escape"):
        with pytest.raises(ValueError):
            views.validate({"views": [p, dict(p, id=other)]})


def test_reuse_directory_refused(tmp_path, monkeypatch):
    source = tmp_path / "test.blend"
    source.write_bytes(b"preserve")
    monkeypatch.setattr(views.sys, "argv", [
        "views.py", "--input", str(source), "--output", str(tmp_path), "--blender", "unused"])
    with pytest.raises(FileExistsError):
        views.main()
    assert source.read_bytes() == b"preserve"


def test_reopen_contract():
    a = dict(matrix=[0]*16, hidden=False, slots=["a"], vertices=8, faces=6,
             bounds_mm=[0, 1, 0, 1, 0, 1])
    b = dict(a, slots=["b"], hidden=True, matrix=[0]*11+[.005]+[0]*4,
             bounds_mm=[0, 1, 0, 1, 5, 6])
    views.check({"a": a}, {"a": b}, {"a": [0, 0, 5]}, {"a": {0: "b"}}, 1000, ["a"])
    with pytest.raises(ValueError):
        views.check({"a": a}, {"a": b}, {}, {"a": {0: "b"}}, 1000, ["a"])
    with pytest.raises(ValueError):
        views.check({"a": a}, {"a": dict(a, faces=4)}, {}, {}, 1000, [])
