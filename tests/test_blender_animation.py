"""Offline checks for the portable Blender animation script and GIF encoder."""
import importlib.util
import json
from pathlib import Path

import pytest

script = Path(__file__).resolve().parents[1] / "skills/cst-blender/scripts/animate.py"
pytest.importorskip("PIL", minversion="9.2")
spec = importlib.util.spec_from_file_location("assembly_animation", script)
anim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(anim)


@pytest.fixture
def plan():
    reference = script.parents[1]/"references/animation.md"
    recipe = json.loads(reference.read_text(encoding="utf-8").split("```json")[1].split("```")[0])
    anim.validate(recipe)
    return recipe


def test_reuses_static_recipe(plan):
    setup = anim.setup(plan)
    anim.views.validate(setup)
    assert not setup["render"]
    assert setup["views"][0]["center_mm"] == plan["shots"][1]["center_mm"]
    assert setup["moves"] == plan["moves"]
    del plan["moves"]
    anim.validate(plan)
    assert "moves" not in anim.setup(plan)


def test_timing_and_zoom(plan):
    frames = anim.timeline(plan)
    assert len([f for f in frames if f["key"]]) == 4
    assert sum(f["ms"] for f in frames) == 13600
    assert all(f["ms"] > 0 and f["ms"] % 10 == 0 for f in frames)
    offsets = [f["explode"] for f in frames if f["shot"] <= 1]
    assert offsets[0] == 0 and offsets[-1] == 1 and offsets == sorted(offsets)
    a, b = plan["shots"][-2:]
    middle = anim.tween(dict(a, angles_deg=[355, 0]), dict(b, angles_deg=[5, 0]), .5)
    assert middle["angles_deg"][0] == 360
    assert middle["width_mm"] == pytest.approx((36*.3)**.5)
    assert len(anim.timeline(dict(plan, preview=True))) == 4


def test_projection_and_scale(plan):
    shot = dict(plan["shots"][0], angles_deg=[0, 0])
    w, h = anim.viewport(plan)
    assert anim.project(shot, {"at_mm": [0, 0, 0]}, plan) == (w/2, h/2)
    assert anim.project(shot, {"at_mm": [15, 2, 3]}, plan) == pytest.approx((w*.75, h/2-.05*w))
    assert anim.gif_labels.scale(.3, 600) == ("50 μm", pytest.approx(100))


@pytest.mark.parametrize("bad", [
    {"fps": True}, {"fps": 0}, {"px": [700, 0]}, {"px": [1024, 1024]}, {"shots": []},
    {"loop_fade": -1}, {"preview": 1}, {"views": []}, {"project": "one\ntwo"}, {"font": None}
])
def test_invalid_plan(plan, bad):
    with pytest.raises(ValueError):
        anim.validate(dict(plan, **bad))


@pytest.mark.parametrize("bad", [
    {"travel": 0}, {"travel": .01}, {"fade": .2}, {"explode": 2}, {"hide": ["Cap"]}, {"hold": -1},
    {"width_mm": 0}, {"labels": [{"at_mm": [0, 0, 999], "xy": [.5, .5], "text": "X"}]},
])
def test_invalid_transition(plan, bad):
    plan["shots"][1].update(bad)
    with pytest.raises(ValueError):
        anim.validate(plan)


def test_gif_round_trip(tmp_path, plan):
    from PIL import Image
    for name in ("msyh.ttc", "DejaVuSans.ttf", "arial.ttf"):
        try:
            anim.gif_labels.fonts({"font": name}, tmp_path)(12)
            break
        except ValueError:
            pass
    else:
        pytest.skip("No local TrueType font")
    plan.update(font=name, px=[512, 300], project="RF", fps=5, loop_fade=.4)
    for i, shot in enumerate(plan["shots"]):
        shot.update(title=f"Part {i}", caption="Demo", labels=[])
        if "travel" in shot:
            shot["travel"] = .6
    anim.preflight(plan, tmp_path)
    frames = anim.timeline(plan)
    for i, frame in enumerate(frames):
        frame["file"] = f"{i}.png"
        Image.new("RGBA", anim.viewport(plan), (i*20, 15, 155, 255)).save(tmp_path/frame["file"])
    anim.views.write(tmp_path/"timeline.json", frames)
    anim.views.write(tmp_path/"render.json", {"reopened": True})
    result = anim.encode(plan, tmp_path, tmp_path)
    assert result["duration_ms"] == sum(f["ms"] for f in frames)+800
    assert result["gif_frames"] == len(frames)+2
    assert result["reopened"] and (tmp_path/"storyboard.png").is_file()
    with Image.open(tmp_path/"assembly.gif") as gif:
        assert gif.size == (512, 300) and gif.info["loop"] == 0
        assert gif.convert("RGB").getpixel((400, 150))[2] == pytest.approx(155, abs=5)
