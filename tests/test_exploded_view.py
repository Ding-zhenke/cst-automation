"""Offline behavior of the portable figure script."""
import importlib.util
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/cst-figures/scripts/exploded_view.py"


@pytest.fixture
def view():
    assert SCRIPT.is_file(), "missing offline exploded-view tool"
    spec = importlib.util.spec_from_file_location("exploded_view", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def board():
    return {"unit": "mm", "layers": [
        {"name": "Core", "material": "FR4", "z": [-1, 0],
         "parts": [{"rect": [0, 0, 12, 6], "holes": [{"circle": [4, 3, .4]}]}]},
        {"name": "Signal", "material": "Cu", "z": [.25, .25],
         "parts": [{"polygon": [[1, 1], [3, 1], [3, 2]]}, {"circle": [4, 3, 1]}]}]}


def test_gap_moves_whole_layer_preserving_real_spacing_and_sheet(view):
    data = board()
    layers = view.layout(data, gap=3)
    assert [row["z"] for row in layers] == [(-1, 0), (3.25, 3.25)]
    assert layers[1]["parts"] == board()["layers"][1]["parts"]
    assert data == board()


@pytest.mark.parametrize("bad", [
    {"z": [0, -.1]}, {"z": [-.5, .5]}, {"z": [0, float("nan")]},
    {"parts": []}, {"parts": [{"circle": [1, 2, -1]}]},
    {"parts": [{"rect": [1, 2, 0, 1]}]}, {"parts": [{"ball": [2, 1]}]},
    {"parts": [{"polygon": [[1, 2], [2, 4], [3, 6]]}]},
    {"parts": [{"rect": [0, 0, 4, 5], "holes": [{"circle": [1, 2, 0]}]}]},
])
def test_reject_invalid_layer(view, bad):
    data = board()
    data["layers"][1].update(bad)
    with pytest.raises(ValueError):
        view.layout(data, gap=2)


@pytest.mark.parametrize("sample", ["pcb", "package"])
def test_export_reusable_example_and_figure(view, sample, tmp_path):
    pytest.importorskip("matplotlib")
    source = tmp_path / "layers.json"
    view.main(["--example", sample, str(source)])
    data = json.loads(source.read_text(encoding="utf8"))
    svg = tmp_path / "view.svg"
    png = tmp_path / "view.png"
    view.main([str(source), str(svg), "--gap", "5"])
    view.main([str(source), str(png)])
    assert png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    labels = " ".join(ET.parse(svg).getroot().itertext())
    for layer in data["layers"]:
        assert layer["name"] in labels and layer["material"] in labels
    assert "mm" in labels and "5 mm" in labels


def test_no_overwrite_of_input_or_invalid_gap(view, tmp_path):
    source = tmp_path / "source.json"
    source.write_text(json.dumps(board()))
    with pytest.raises(ValueError):
        view.main([str(source), str(source)])
    assert json.loads(source.read_text()) == board()
    for gap in (-1, float("inf")):
        with pytest.raises(ValueError):
            view.layout(board(), gap=gap)


def test_hole_walls_stay_inside_opening_and_compact_labels_are_legible(view, tmp_path):
    pytest.importorskip("matplotlib")
    import re

    data = board()
    data["layers"] += [dict(data["layers"][1], name=f"Sheet{i}") for i in range(6)]
    out = tmp_path / "compact.svg"
    view.render(data, out, gap=0)
    root = ET.parse(out).getroot()
    # Inner wall faces need their own clip in addition to the axes rectangle.
    assert any(node.find("{*}path") is not None for node in root.iter("{http://www.w3.org/2000/svg}clipPath"))
    labels = [node for node in root.iter("{http://www.w3.org/2000/svg}text")
              if "".join(node.itertext()).startswith("Sheet")]
    assert len(labels) == 6
    y = sorted(float(node.get("y") or re.search(r"translate\([\d.]+ ([\d.]+)", node.get("transform"))[1])
               for node in labels)
    assert min(b-a for a, b in zip(y, y[1:])) > 23


@pytest.mark.parametrize("hole", [[4, 3, .4], [4, 3, 1.2], [12, 3, 1], [16, 3, 1]])
def test_reject_nested_duplicate_and_outside_holes(view, tmp_path, hole):
    pytest.importorskip("matplotlib")
    data = board()
    data["layers"][0]["parts"][0]["holes"].append({"circle": hole})
    with pytest.raises(ValueError, match="hole"):
        view.render(data, tmp_path / "invalid.svg")


@pytest.mark.parametrize("kind", ["pcb", "package"])
def test_portable_project_rebuild_after_edit(view, kind, tmp_path):
    pytest.importorskip("matplotlib")
    root = tmp_path / "层叠 example"
    view.main(["--init", kind, str(root)])
    source = root / "stackup.json"
    stack = json.loads(source.read_text(encoding="utf-8"))
    assert "Example" in stack["title"]
    stack["origin_z"] = -1
    stack["layers"][0]["thickness"] = .75
    stack["layers"][1]["clearance"] = .125
    stack["display_gap"] = 7
    source.write_text(json.dumps(stack), encoding="utf-8")
    with pytest.raises(FileExistsError):
        view.main(["--init", "pcb", str(root)])
    moved = root.rename(tmp_path / "moved")
    spec = importlib.util.spec_from_file_location("portable", moved / "scripts/exploded_view.py")
    portable = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(portable)
    portable.main(["--build", str(moved)])
    generated = moved / "output"
    data = json.loads((generated / "layers.json").read_text(encoding="utf-8"))
    assert data["layers"][0]["z"] == [-1, -.25]
    assert data["layers"][1]["z"][0] == -.125
    assert data["layers"][1]["parts"] == stack["layers"][1]["parts"]
    assert "7 mm" in " ".join(ET.parse(generated / "exploded.svg").getroot().itertext())
    assert (generated / "exploded.png").read_bytes().startswith(b"\x89PNG")
    assert json.loads((moved / "stackup.json").read_text(encoding="utf-8")) == stack
    stack["layers"][0]["thickness"] = .5
    (moved / "stackup.json").write_text(json.dumps(stack), encoding="utf-8")
    portable.main(["--build", str(moved)])
    assert json.loads((generated / "layers.json").read_text())["layers"][1]["z"][0] == -.375


@pytest.mark.parametrize("bad", [{"thickness": -1}, {"clearance": -1}, {"z": [0, 1]}])
def test_invalid_stack_does_not_replace_outputs(view, tmp_path, bad):
    root = tmp_path / "project"
    view.main(["--init", "pcb", str(root)])
    source = root / "stackup.json"
    stack = json.loads(source.read_text(encoding="utf-8"))
    stack["layers"][1].update(bad)
    source.write_text(json.dumps(stack), encoding="utf-8")
    (root / "output").mkdir()
    previous = root / "output/exploded.png"
    previous.write_bytes(b"existing")
    with pytest.raises(ValueError):
        view.main(["--build", str(root)])
    assert previous.read_bytes() == b"existing"
    assert not (root / "output/layers.json").exists()
