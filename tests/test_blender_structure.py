import json
from pathlib import Path
import runpy
from types import SimpleNamespace

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[1] / "skills/cst-blender"
tool = SimpleNamespace(**runpy.run_path(str(ROOT / "scripts/structure.py")))
views = tool.views


def example():
    return json.loads((ROOT / "references/structure.md").read_text(encoding="utf-8")
                      .split("```json")[1].split("```")[0])


def test_discovery(monkeypatch, tmp_path):
    for key in ("ProgramW6432", "ProgramFiles", "LOCALAPPDATA", "BLENDER_EXE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(views.shutil, "which", lambda _: None)
    assert views.find_blender() is None
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    for version in ("4.9", "4.10"):
        binary = tmp_path / "Blender Foundation" / ("Blender "+version) / "blender.exe"
        binary.parent.mkdir(parents=True)
        binary.touch()
    assert views.find_blender() == str(binary)
    monkeypatch.setattr(views.shutil, "which", lambda _: "on-path")
    assert views.find_blender() == "on-path"
    monkeypatch.setenv("BLENDER_EXE", str(binary))
    assert views.find_blender() == str(binary)
    with pytest.raises(FileNotFoundError):
        views.find_blender(tmp_path / "missing")


def test_preview_and_projection():
    spec = example()
    meshes = tool.assemble(spec)
    plan, visible, tags = tool.layout(spec, meshes, True)
    assert len(visible) == 6 and plan["samples"] == 4
    assert plan["views"][0]["px"] == [720, 480]
    assert tags["assembly"][0]["text"] == "硅芯片"
    for shot in plan["views"]:
        xy = tool.project(np.vstack([m[0] for m in visible.values()]), shot)[:, :2]
        assert np.all(xy > 0) and np.all(xy < shot["px"])
    spec.update(moves=[dict(match=["Chip"], mm=[0, 0, 3])], hide=["Via"])
    _, visible, _ = tool.layout(spec, meshes, False)
    assert "Via" not in visible
    assert visible["Chip"][0][:, 2].min() == pytest.approx(3.86)
    assert meshes["Chip"][0][:, 2].min() == pytest.approx(.86)


@pytest.mark.parametrize("keep", ["low", "high"])
def test_section_caps_and_winding(keep):
    spec = example()
    spec["parts"] = [spec["parts"][0], spec["parts"][4]]
    spec["section"] = dict(axis="x", mm=4.8, keep=keep)
    for vertices, faces, _ in tool.assemble(spec).values():
        assert np.allclose(vertices[faces[-1], 0], 4.8)
        edges = [(i, j) for f in faces for i, j in zip(f, f[1:]+f[:1])]
        assert sorted(edges) == sorted((j, i) for i, j in edges)
        p, q, r = vertices[faces[-1][:3]]
        assert np.cross(q-p, r-p)[0] * (1 if keep == "low" else -1) > 0


@pytest.mark.parametrize("change", [
    {"box": [0]*6}, {"material": "missing"}, {"name": "Chip"}, {"bad": 0},
    {"box": [0, 0, float("nan"), 1, 2, 3]},
])
def test_invalid_parts(change):
    spec = example()
    spec["parts"][0].update(change)
    with pytest.raises(ValueError):
        tool.assemble(spec)


def test_cache_identity(tmp_path):
    spec = example()
    key = tool.cache_key(spec)
    base = tmp_path/"base.blend"
    base.write_bytes(b"original")
    views.write(tmp_path/"report.json", dict(base=str(base), geometry_key=key,
                                            base_sha256=tool.digest(base)))
    spec.update(views=[dict(id="detail")], hide=["Pad"])
    assert tool.reuse_base(tmp_path, tool.cache_key(spec)) == base
    spec["parts"][0]["box"][0] += 1
    with pytest.raises(ValueError, match="changed"):
        tool.reuse_base(tmp_path, tool.cache_key(spec))
    base.write_bytes(b"edited")
    with pytest.raises(ValueError, match="changed"):
        tool.reuse_base(tmp_path, key)


def test_auto_fallback_occlusion_and_no_overwrite(tmp_path, monkeypatch, capsys):
    image = pytest.importorskip("PIL.Image")
    monkeypatch.setattr(views, "find_blender", lambda _: None)
    args = SimpleNamespace(input=tmp_path/"spec.json", output=tmp_path/"out",
                           preview=True, backend="auto", reuse=None, blender=None)
    spec = dict(parts=[dict(name="top", box=[0, 0, 1, 1, 1, 1], material="pcb"),
                       dict(name="base", box=[0, 0, 0, 1, 1, 1], material="copper")],
                views=[dict(id="v", preset="top", px=[100, 100])])
    views.write(args.input, spec)
    tool.run(args)
    assert capsys.readouterr().out.count("\n") == 1
    assert views.read(args.output/"report.json")["backend"] == "python"
    with image.open(args.output/"v.png") as im:
        r, g, b = im.getpixel((50, 50))
        assert g > max(r, b)
    with pytest.raises(FileExistsError):
        tool.run(args)
    args.backend = "blender"
    with pytest.raises(ValueError, match="Blender required"):
        tool.run(args)
