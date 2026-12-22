"""Draw a bottom-up stack in orthographic projection, without a CST connection."""
import argparse
import json
import shutil
import tempfile
from decimal import Decimal
from math import cos, isfinite, pi, sin
from pathlib import Path

import numpy as np


def _numbers(values, count):
    if (not isinstance(values, (list, tuple)) or len(values) != count
            or not all(type(v) in (int, float) and isfinite(v) for v in values)):
        raise ValueError(f"Expected {count} finite coordinates, got {values!r}")
    return values


def _ring(shape):
    """Return a CCW outline, closing it only when drawing."""
    if "rect" in shape:
        x, y, w, h = _numbers(shape["rect"], 4)
        if w <= 0 or h <= 0:
            raise ValueError("Rectangle dimensions must be positive")
        points = [(x, y), (x+w, y), (x+w, y+h), (x, y+h)]
    elif "circle" in shape:
        x, y, r = _numbers(shape["circle"], 3)
        if r <= 0:
            raise ValueError("Circle radius must be positive")
        points = [(x+r*cos(a), y+r*sin(a)) for a in np.arange(64)*pi/32]
    else:
        points = [_numbers(p, 2) for p in shape["polygon"]]
        if len(points) < 3:
            raise ValueError("Polygon needs three points")
    xy = np.array(points, dtype=float)
    if np.array_equal(xy[0], xy[-1]):
        xy = xy[:-1]
    x, y = (xy - xy[0]).T
    area = x @ np.roll(y, -1) - y @ np.roll(x, -1)
    if not area:
        raise ValueError("Degenerate outline")
    return xy if area > 0 else xy[::-1]


def _rings(part, thickness):
    if not isinstance(part, dict):
        raise ValueError("Expected a shape object")
    kind = set(part) - {"holes"}
    if kind == {"ball"} and thickness > 0 and "holes" not in part:
        _numbers(part["ball"], 2)
        return []
    if kind not in ({"rect"}, {"circle"}, {"polygon"}):
        raise ValueError(f"Invalid shape or zero diameter ball: {part!r}")
    rings = [_ring(part)]
    for hole in part.get("holes", []):
        if set(hole) not in ({"rect"}, {"circle"}, {"polygon"}):
            raise ValueError("Expected a planar hole")
        rings.append(_ring(hole)[::-1])
    return rings


def layout(data, gap):
    """Translate entire layers along Z, leaving physical coordinates untouched."""
    _numbers([gap], 1)
    if gap < 0 or not data.get("layers") or not data.get("unit"):
        raise ValueError("Supply layers, a length unit and a nonnegative gap")
    result = []
    previous = -float("inf")
    for i, layer in enumerate(data["layers"]):
        lo, hi = _numbers(layer["z"], 2)
        if hi < lo or lo < previous and not np.isclose(lo, previous, rtol=0, atol=1e-12):
            raise ValueError("Expected non-overlapping layers from bottom to top")
        if not all(layer.get(key) for key in ("parts", "name", "material")):
            raise ValueError("Each layer needs a name, material and parts")
        for part in layer["parts"]:
            _rings(part, hi-lo)
        result.append(dict(layer, z=(lo+i*gap, hi+i*gap)))
        previous = hi
    return result


def example(kind):
    """Synthetic geometry in mm. Dimensions do not describe a customer design."""
    layers = []

    def add(name, material, color, thickness, parts):
        z = layers[-1]["z"][1] if layers else 0
        layers.append(dict(name=name, material=material, color=color,
                           z=[z, round(z+thickness, 8)], parts=parts))

    if kind == "pcb":
        holes = [{"circle": [x, y, .52]} for x in (1.6, 22.4) for y in (1.6, 13.4)]
        plate = [{"rect": [0, 0, 24, 15], "holes": holes}]
        add("Ground plane", "Copper", "#d98a46", .035, plate)
        add("Core", "FR-4", "#489d91", 1.2, plate)
        traces = []
        for y, dy in [(3, 1.8), (6, 1), (9, -1), (12, -1.8)]:
            x = 4 + abs(dy)
            path = [(0, y-.62), (2.5, y-.62), (2.5, y-.22), (x, y-.22),
                    (x+3, y+dy-.22), (15, y+dy-.22), (18, y-.22),
                    (21, y-.22), (21, y-.62), (24, y-.62)]
            traces.append({"polygon": path + [(a, 2*(y+(dy if x+3 <= a <= 15 else 0))-b)
                                               for a, b in reversed(path)]})
        add("Signal traces", "Copper", "#d98a46", .035, traces)
        windows = [{"rect": [x, y-.82, 3, 1.64]} for x in (.1, 20.9) for y in (3, 6, 9, 12)]
        add("Solder mask", "Epoxy", "#226859", .02,
            [{"rect": [0, 0, 24, 15], "holes": holes+windows}])
    else:
        balls = [{"ball": [x, y]} for x in range(1, 10) for y in range(1, 10)
                 if not (3 < x < 7 and 3 < y < 7)]
        add("Solder balls", "SAC305", "#95a9bb", .55, balls)
        add("Substrate", "BT resin", "#288679", .65, [{"rect": [0, 0, 10, 10]}])
        add("Die attach", "Epoxy", "#cf9447", .06, [{"rect": [2, 2, 6, 6]}])
        add("Die", "Silicon", "#456493", .42, [{"rect": [2, 2, 6, 6]}])
        add("Lid", "Nickel-plated Cu", "#9eacbc", .55, [{"rect": [.4, .4, 9.2, 9.2]}])
    return dict(title={"pcb": "PCB", "package": "BGA package"}[kind] + "  /  Example",
                unit="mm", layers=layers)


# View from (+X, -Y, +Z). The horizontal and vertical axes are orthonormal.
_A, _E = pi/6, pi/7
_UV = np.array([[cos(_A), -sin(_A)*sin(_E)], [sin(_A), cos(_A)*sin(_E)]])
_UP = cos(_E)


def _draw_part(ax, rings, ball, z, rgb):
    from matplotlib.patches import Circle, PathPatch, Polygon
    from matplotlib.path import Path as Outline

    lo, hi = z
    edge = rgb * .62
    if ball is not None:
        c = ball @ _UV + [0, (hi+lo)*_UP/2]
        r = (hi-lo)/2
        ax.add_patch(Circle(c, r, color=edge, lw=0))
        for t in np.linspace(.95, .12, 12):
            ax.add_patch(Circle(c + r*(1-t)*np.array([-.36, .48]), r*t,
                                color=edge*t + (1-t)*np.ones(3), lw=0))
        return
    paths = []
    for index, xy in enumerate(rings):
        top = xy @ _UV + [0, hi*_UP]
        path = Outline(np.vstack([top, top[0]]), closed=True)
        if index:
            if (not paths[0].contains_point(top[0])
                    or paths[0].intersects_path(path, filled=False)
                    or any(hole.intersects_path(path) for hole in paths[1:])):
                raise ValueError("Each hole must be inside the part and separate from other holes")
        dz = np.array([0, (hi-lo)*_UP])
        if hi > lo:
            for p, q in zip(top, np.roll(top, -1, axis=0)):
                if q[0] > p[0]:
                    shade = .65 if q[1] < p[1] else .81
                    wall = Polygon([p, q, q-dz, p-dz], fc=rgb*shade, ec=rgb*shade, lw=.22)
                    ax.add_patch(wall)
                    if index:
                        wall.set_clip_path(path, ax.transData)
        paths.append(path)
    ax.add_patch(PathPatch(Outline.make_compound_path(*paths), fc=rgb, ec=edge, lw=.45))


def render(data, output, gap=None):
    """Write a static SVG or PNG. All spacing is expressed in the input unit."""
    from matplotlib import colors, style
    from matplotlib.figure import Figure

    output = Path(output)
    if output.suffix.lower() not in (".svg", ".png"):
        raise ValueError("Select .svg or .png")
    geometry = []
    bounds = []
    for layer in layout(data, 0):
        h = layer["z"][1] - layer["z"][0]
        parts = []
        for part in layer["parts"]:
            rings = _rings(part, h)
            ball = part.get("ball")
            if ball is None:
                points = rings[0] @ _UV
            else:
                points = ball @ _UV + np.array([[-h/2, -h/2], [h/2, h/2]])
            parts.append((rings, ball, points))
            bounds.append(points)
        geometry.append(sorted(parts, key=lambda p: -p[2][:, 1].mean()))
    points = np.vstack(bounds)
    left, bottom = points.min(axis=0)
    right, top = points.max(axis=0)
    span = right-left
    if gap is None:
        gap = float(((top-bottom)*.85 + span*.035)/_UP)
    layers = layout(data, gap)
    bottom += layers[0]["z"][0]*_UP
    top += layers[-1]["z"][1]*_UP
    height = top-bottom
    # Allocate at least two text lines per layer, even at zero display gap.
    label_height = max(height, .115*span*len(layers))
    label_bottom = bottom - (label_height-height)/2
    ink, muted = "#182f46", "#476177"
    unit = data["unit"]
    with style.context(str(Path(__file__).resolve().parents[1]/"assets/research.mplstyle")):
        fig = Figure(figsize=(6.5, max(3, 4.1*height/span + 1.1, .55*len(layers)+1.1)))
        ax = fig.add_axes([.045, .08, .91, .81], aspect="equal")
        ax.set(xlim=(left-.02*span, right+.46*span),
               ylim=(label_bottom-.025*span, label_bottom+label_height+.025*span))
        ax.set_axis_off()
        ax.set_title(data.get("title", "Exploded view"), loc="left",
                     fontweight="bold", color=ink, fontsize=14, pad=12)
        for x in (left, right):
            ax.plot([x, x], [bottom, top], ls=(0, (3, 4)), lw=.6,
                    color="#acbec8", zorder=0)
        labels = []
        for layer, physical, parts in zip(layers, data["layers"], geometry):
            rgb = np.asarray(colors.to_rgb(layer.get("color", "#608eac")))
            for rings, ball, _ in parts:
                _draw_part(ax, rings, ball, layer["z"], rgb)
            xy = np.vstack([p[2] for p in parts])
            x, y = xy[xy[:, 0].argmax()]
            z0, z1 = physical["z"]
            y += _UP*sum(layer["z"])/2
            if parts[0][1] is not None:
                y -= (z1-z0)/2
            labels.append((x, y, rgb, layer["name"], f'{layer["material"]}  /  {z1-z0:.6g} {unit}'))
        for i, (x, y, rgb, name, detail) in enumerate(labels):
            tx = right+.1*span
            ty = label_bottom + (i+.5)*label_height/len(labels)
            ax.plot([x, right+.025*span, tx-.02*span], [y, y, ty],
                    color=muted, lw=.6, marker="o", markevery=[0], ms=3, mfc=rgb)
            for text, delta, size, weight, color in [(name, 6, 10.5, "bold", ink),
                                                       (detail, -7, 9, "normal", muted)]:
                ax.annotate(text, (tx, ty), xytext=(0, delta), textcoords="offset points",
                            va="center", color=color, fontsize=size, weight=weight)
        ax.text(0, 0, f"Added display gap: {gap:.4g} {unit}    /    Labels show physical thickness",
                transform=ax.transAxes, ha="left", va="top", fontsize=9, color=muted)
        fig.savefig(output, dpi=300, bbox_inches="tight", pad_inches=.18)


def init_project(kind, root):
    """Create a movable project, never replacing an existing directory."""
    template = example(kind)
    template.update(origin_z=0, display_gap=None, source=f"Synthetic {kind} example")
    for layer in template["layers"]:
        lo, hi = layer.pop("z")
        layer.update(thickness=round(hi-lo, 8), clearance=0)

    script = Path(__file__).resolve()
    launcher = script.with_name("invoke_hidden.ps1")
    if not launcher.is_file():
        launcher = script.parents[2] / "keysight-ads-simulation/scripts/invoke_hidden.ps1"
    root.mkdir(parents=True, exist_ok=False)
    (root / "scripts").mkdir()
    (root / "assets").mkdir()
    shutil.copyfile(script, root / "scripts" / script.name)
    shutil.copyfile(launcher, root / "scripts" / launcher.name)
    shutil.copyfile(script.parents[1] / "assets/research.mplstyle", root / "assets/research.mplstyle")
    (root / "stackup.json").write_text(json.dumps(template, indent=2), encoding="utf-8")
    (root / "README.md").write_text(
        "# PCB / package exploded view\n\n"
        "Edit stackup.json from bottom to top. Replace the example title, source and geometry. "
        "Use one length unit. Each clearance is real space below that layer. "
        "display_gap is visual only (null for automatic).\n\n"
        "Run from this folder with Python 3.9+, NumPy and Matplotlib. "
        "On Windows set $py to the virtual environment's Python executable.\n\n"
        "```powershell\n"
        "& .\\scripts\\invoke_hidden.ps1 -Executable $py "
        "-ArgumentList @('scripts/exploded_view.py','--build','.')\n"
        "```\n\n"
        "On other platforms run `python scripts/exploded_view.py --build .`. "
        "Rebuilds replace output/layers.json, exploded.png and exploded.svg. "
        "Edit assets/research.mplstyle for local style changes.\n", encoding="utf-8")


def build_project(root):
    """Resolve physical heights once, then render both formats from that snapshot."""
    data = json.loads((root / "stackup.json").read_text(encoding="utf-8-sig"))
    origin = data.pop("origin_z", 0)
    gap = data.pop("display_gap", None)
    _numbers([origin], 1)
    z = Decimal(str(origin))
    for layer in data["layers"]:
        thickness = layer.pop("thickness", None)
        clearance = layer.pop("clearance", 0)
        _numbers([thickness, clearance], 2)
        if "z" in layer or min(thickness, clearance) < 0:
            raise ValueError("Use nonnegative thickness and clearance instead of explicit z")
        lo = z + Decimal(str(clearance))
        z = lo + Decimal(str(thickness))
        layer["z"] = [float(lo), float(z)]

    # Keep the last good files if either renderer rejects this revision.
    with tempfile.TemporaryDirectory(dir=root) as folder:
        stage = Path(folder)
        for suffix in ("png", "svg"):
            render(data, stage / f"exploded.{suffix}", gap)
        (stage / "layers.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        output = root / "output"
        output.mkdir(exist_ok=True)
        for path in stage.iterdir():
            path.replace(output / path.name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--init", choices=["pcb", "package"], help="create a new project directory")
    modes.add_argument("--build", action="store_true", help="rebuild a project directory")
    modes.add_argument("--example", choices=["pcb", "package"], help="write example JSON")
    parser.add_argument("source", nargs="?", type=Path, help="input JSON")
    parser.add_argument("output", type=Path, help="SVG/PNG, example JSON, or project directory")
    parser.add_argument("--gap", type=float, help="extra spacing, in input units")
    args = parser.parse_args(argv)
    if args.init or args.build:
        if args.source or args.gap is not None:
            parser.error("use --init pcb|package DIR or --build DIR, set display_gap in stackup.json")
        if args.init:
            init_project(args.init, args.output)
        else:
            build_project(args.output)
    elif args.example:
        if args.source or args.output.suffix.lower() != ".json" or args.gap is not None:
            parser.error("use --example pcb|package new-file.json")
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(example(args.example), stream, indent=2)
    elif args.source:
        if args.source.resolve() == args.output.resolve():
            raise ValueError("Choose a separate output file")
        render(json.loads(args.source.read_text(encoding="utf-8-sig")), args.output, args.gap)
    else:
        parser.error("provide input JSON or --example")


if __name__ == "__main__":
    main()
