"""Render a millimetre assembly spec with Blender or an offline Python preview."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import views
finally:
    sys.path.pop(0)


# Linear RGB and appearance only. All dimensions, including path radii, are mm.
MATERIALS = {
    "gold": dict(rgb=[.89, .52, .10], metallic=.82, roughness=.32),
    "copper": dict(rgb=[.77, .25, .09], metallic=.74),
    "aluminum": dict(rgb=[.61, .65, .70], metallic=.72),
    "silicon": dict(rgb=[.07, .10, .17], metallic=.25, roughness=.24),
    "quartz": dict(rgb=[.45, .72, .94], transmission=.92, ior=1.46,
                   roughness=.06, transparent_shadow=True),
    "pcb": dict(rgb=[.015, .24, .16]),
    "dielectric": dict(rgb=[.68, .77, .85]),
}
ANGLES = {"iso": [45, math.degrees(math.asin(1/math.sqrt(3)))],
          "top": [0, 90], "front": [0, 0], "side": [90, 0]}


def unit(v):
    length = np.linalg.norm(v)
    if length < 1e-10:
        raise ValueError("Repeated path point or reversing tangent")
    return v / length


def sweep(rings):
    """Join consistently oriented rings, including watertight end caps."""
    n = len(rings[0])
    end = (len(rings)-1)*n
    faces = [list(reversed(range(n))), list(range(end, end+n))]
    for start in range(0, end, n):
        for i in range(n):
            a, b = start+i, start+(i+1) % n
            faces.append([a, b, b+n, a+n])
    return np.vstack(rings), faces


def geometry(part):
    common = ("name", "material")
    if "box" in part:
        views.fields(part, common + ("box",), common)
        x, y, z, w, h, d = views.vector(part["box"], 6)
        if min(w, h, d) <= 0:
            raise ValueError("Positive box dimensions required")
        return sweep([[[x, y, t], [x+w, y, t], [x+w, y+h, t], [x, y+h, t]]
                      for t in (z, z+d)])
    keys = common + ("path", "radius")
    views.fields(part, keys, keys)
    path = part["path"]
    radius = views.vector([part["radius"]], 1)[0]
    if radius <= 0 or not isinstance(path, list) or len(path) < 2:
        raise ValueError("Expected positive radius and at least two path points")
    points = np.array([views.vector(p, 3) for p in path], float)
    edges = [unit(v) for v in np.diff(points, axis=0)]
    tangents = [edges[0], *(unit(a+b) for a, b in zip(edges, edges[1:])), edges[-1]]
    u = np.eye(3)[np.argmin(abs(edges[0]))]
    theta = np.linspace(0, 2*math.pi, 48 if len(path) == 2 else 16, endpoint=False)[:, None]
    rings = []
    for p, t in zip(points, tangents):
        u = unit(u - t * (u @ t))
        rings.append(p + radius*(np.cos(theta)*u + np.sin(theta)*np.cross(t, u)))
    return sweep(rings)


def section(vertices, faces, spec):
    """Clip a convex solid and close the cut with an outward-facing cap."""
    axis = "xyz".index(spec["axis"])
    sign = 1 if spec["keep"] == "low" else -1
    d = (vertices[:, axis]-spec["mm"])*sign
    d[np.abs(d) < 1e-12] = 0
    if min(d) >= 0:
        return None
    if max(d) <= 0:
        return vertices, faces
    points, indices, cut, polygons = [], {}, set(), []

    def add(p):
        key = tuple(p.round(12))
        if key not in indices:
            indices[key] = len(points)
            points.append(p)
        return indices[key]

    for face in faces:
        poly = []
        for i, j in zip(face, face[1:]+face[:1]):
            if d[i] <= 0:
                poly.append(add(vertices[i]))
                if d[i] == 0:
                    cut.add(poly[-1])
            if d[i]*d[j] < 0:
                p = vertices[i] + (vertices[j]-vertices[i]) * (d[i]/(d[i]-d[j]))
                poly.append(add(p))
                cut.add(poly[-1])
        if len(poly) >= 3:
            polygons.append(poly)
    center = np.mean([points[i] for i in cut], axis=0)
    a, b = (axis+1) % 3, (axis+2) % 3
    polygons.append(sorted(cut, key=lambda i: sign*math.atan2(
        points[i][b]-center[b], points[i][a]-center[a])))
    return np.array(points), polygons


def assemble(spec):
    views.fields(spec, ("parts", "section", "moves", "hide", "views", "samples", "font"), ("parts",))
    clip = spec.get("section")
    if "section" in spec:
        keys = ("axis", "mm", "keep")
        views.fields(clip, keys, keys)
        views.vector([clip["mm"]], 1)
        if clip["axis"] not in ("x", "y", "z") or clip["keep"] not in ("low", "high"):
            raise ValueError("Invalid section plane")
    meshes, names = {}, set()
    if not isinstance(spec["parts"], list):
        raise ValueError("Expected a parts list")
    for part in spec["parts"]:
        if not isinstance(part, dict):
            raise ValueError("Expected a part object")
        vertices, faces = geometry(part)
        name, mat = part["name"], part["material"]
        if not isinstance(name, str) or not name.strip() or name in names or mat not in MATERIALS:
            raise ValueError(f"Invalid name, duplicate part or unknown material: {name}, {mat}")
        names.add(name)
        if clip:
            clipped = section(vertices, faces, clip)
            if clipped is None:
                continue
            if clipped[0] is not vertices and len(part.get("path", [])) > 2:
                raise ValueError("Split bent wires into straight segments for sectioning")
            vertices, faces = clipped
        meshes[name] = (vertices, faces, mat)
    if not meshes:
        raise ValueError("No parts remaining")
    return meshes


def layout(spec, meshes, preview):
    plan = dict(studio=True, samples=spec.get("samples", 16), views=[])
    for key in ("moves", "hide"):
        if key in spec:
            plan[key] = spec[key]
    views.validate({key: spec[key] for key in ("moves", "hide") if key in spec})
    hidden = set()
    if "hide" in plan:
        _, hidden = next(views.resolve([{"match": plan["hide"]}], meshes))
    shifts = {n: views.vector(s["mm"], 3) for s, names in
              views.resolve(plan.get("moves", []), meshes) for n in names}
    visible = {n: (v+shifts.get(n, 0), f, m) for n, (v, f, m) in meshes.items() if n not in hidden}
    if not visible:
        raise ValueError("All parts hidden")
    points = np.vstack([v for v, _, _ in visible.values()])
    center = (points.min(0)+points.max(0))/2
    shots = spec.get("views", [{"id": "iso"}])
    if not isinstance(shots, list) or not shots:
        raise ValueError("Expected views")
    labels = {}
    for shot in shots:
        views.fields(shot, ("id", "preset", "angles_deg", "px", "center_mm", "width_mm", "labels"), ("id",))
        if "preset" in shot and "angles_deg" in shot:
            raise ValueError("Choose preset or angles_deg")
        angles = views.vector(shot.get("angles_deg", ANGLES.get(shot.get("preset", "iso"))), 2)
        ctr = views.vector(shot.get("center_mm", center.tolist()), 3)
        w, h = views.vector(shot.get("px", [1800, 1200]), 2)
        if not all(type(v) is int and 64 <= v <= 8192 for v in (w, h)):
            raise ValueError("Expected integer pixel dimensions 64..8192")
        x, y = abs((points-ctr) @ np.array(views.basis(angles)[:2]).T).max(0)
        width = shot.get("width_mm", float(2.4*max(x, y*w/h)))
        plan["views"].append(dict(id=shot["id"], angles_deg=angles, center_mm=ctr,
                                  width_mm=width, px=[w, h]))
        tags = labels[shot["id"]] = shot.get("labels", [])
        if not isinstance(tags, list):
            raise ValueError("Expected a labels list")
        for tag in tags:
            keys = ("text", "at_mm", "xy")
            views.fields(tag, keys, keys)
            views.vector(tag["at_mm"], 3)
            if (not isinstance(tag["text"], str) or not tag["text"].strip()
                    or not all(0 <= a <= 1 for a in views.vector(tag["xy"], 2))):
                raise ValueError("Invalid label")
    views.validate(plan)
    if preview:
        plan["samples"] = min(plan["samples"], 4)
        for shot in plan["views"]:
            ratio = min(1, 720/max(shot["px"]))
            shot["px"] = [round(v*ratio) for v in shot["px"]]
    views.validate(plan)
    return plan, visible, labels


def project(vertices, shot):
    w, h = shot["px"]
    axes = np.array(views.basis(shot["angles_deg"]))
    return ((np.asarray(vertices)-shot["center_mm"]) @ axes.T
            * [w/shot["width_mm"], -w/shot["width_mm"], 1] + [w/2, h/2, 0])


def raster(meshes, shot):
    """Opaque triangle preview with a depth buffer, using the same orthographic projection."""
    from PIL import Image
    w, h = shot["px"]
    image = np.full((h, w, 3), 255, dtype=np.uint8)
    depth = np.full((h, w), -np.inf)
    for vertices, faces, mat in meshes.values():
        projected = project(vertices, shot)
        for poly in faces:
            for i in range(1, len(poly)-1):
                idx = [poly[0], poly[i], poly[i+1]]
                p, q, r = projected[idx]
                x0, y0 = np.maximum(0, projected[idx, :2].min(0).astype(int))
                x1, y1 = np.minimum([w, h], np.ceil(projected[idx, :2].max(0)).astype(int))
                if x1 <= x0 or y1 <= y0:
                    continue
                u, v = q-p, r-p
                area = u[0]*v[1]-u[1]*v[0]
                if area >= -1e-10:
                    continue
                a, b, c = vertices[idx]
                diffuse = max(0, unit(np.cross(b-a, c-a)) @ [-.4, -.5, .76])
                rgb = 255*(np.array(MATERIALS[mat]["rgb"])*(.54+.46*diffuse))**(1/2.2)
                for row in range(y0, y1, 128):
                    region = np.s_[row:min(row+128, y1), x0:x1]
                    yy, xx = np.ogrid[region]
                    x, y = xx+.5-p[0], yy+.5-p[1]
                    s, t = (x*v[1]-y*v[0])/area, (y*u[0]-x*u[1])/area
                    z = p[2] + s*u[2] + t*v[2]
                    mask = (s >= -1e-9) & (t >= -1e-9) & (s+t <= 1+1e-9) & (z > depth[region])
                    depth[region][mask] = z[mask]
                    image[region][mask] = rgb
    return Image.fromarray(image)


def annotate(image, shot, tags, font):
    from PIL import ImageDraw, ImageFont
    w, h = image.size
    draw = ImageDraw.Draw(image)
    size = max(10, round(min(w, h)*.033))
    face = ImageFont.truetype(font, size)
    boxes = []
    for tag in tags:
        x, y, _ = project(tag["at_mm"], shot)
        tx, ty = tag["xy"] * np.array([w, h])
        value = tag["text"]
        a, b, c, d = draw.textbbox((tx, ty), value, font=face, anchor="mm")
        pad = size*.27
        rect = (a-pad, b-pad, c+pad, d+pad)
        if (not (0 <= x < w and 0 <= y < h) or min(rect[:2]) < 0 or rect[2] >= w or rect[3] >= h
                or any(l < rect[2] and r > rect[0] and t < rect[3] and bottom > rect[1]
                       for (l, t, r, bottom), *_ in boxes)):
            raise ValueError(f"Label clipped or overlapping: {value}")
        boxes.append((rect, tx, ty, value))
        for color, weight in [("white", .19), ("#16354a", .08)]:
            draw.line((x, y, tx, ty), color, max(1, round(size*weight)))
        draw.ellipse((x-pad, y-pad, x+pad, y+pad), fill="#006e70", outline="white")
    for rect, tx, ty, value in boxes:
        draw.rounded_rectangle(rect, radius=size*.2, fill="white")
        draw.text((tx, ty), value, fill="#16354a", font=face, anchor="mm")


def blender_render(dest):
    import bpy
    spec = views.read(dest/"input.json")
    job = views.read(dest/"job.json")
    base = Path(job["base"])
    if not job["reused"]:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.unit_settings.system = "METRIC"
        scene.unit_settings.scale_length = .001
        scene.unit_settings.length_unit = "MILLIMETERS"
        mats = {}
        for name, (vertices, faces, mat) in assemble(spec).items():
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(vertices.tolist(), [], faces)
            mesh.update()
            if mesh.validate():
                raise ValueError(f"Invalid mesh: {name}")
            obj = bpy.data.objects.new(name, mesh)
            obj["cst_name"] = name
            scene.collection.objects.link(obj)
            if mat not in mats:
                mats[mat] = views.material(bpy, dict(name=mat, **MATERIALS[mat]), dest)
            mesh.materials.append(mats[mat])
        bpy.ops.wm.save_as_mainfile(filepath=str(base))
    plan = dest/"plan.json"
    report = views.prepare_scene(base, dest, plan, views.read(plan))
    views.write(dest/"render.json", report)


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            sha.update(block)
    return sha.hexdigest()


def cache_key(spec):
    geometry_spec = [spec["parts"], spec.get("section"), MATERIALS,
                     Path(__file__).read_text(encoding="utf-8"),
                     Path(views.__file__).read_text(encoding="utf-8")]
    return hashlib.sha256(json.dumps(geometry_spec, sort_keys=True).encode()).hexdigest()


def reuse_base(directory, key):
    report = views.read(directory/"report.json")
    base = Path(report["base"]).resolve(strict=True)
    if (base.suffix.lower() != ".blend" or key != report["geometry_key"]
            or digest(base) != report["base_sha256"]):
        raise ValueError("Geometry or base scene changed. Rebuild without --reuse.")
    return base


def run(args):
    from PIL import Image
    spec = views.read(args.input)
    meshes = assemble(spec)
    plan, visible, labels = layout(spec, meshes, args.preview)
    dest = args.output.resolve()
    if args.backend == "python" and args.blender:
        raise ValueError("Choose --backend python or --blender")
    exe = None if args.backend == "python" else views.find_blender(args.blender)
    if not exe and (args.backend == "blender" or args.reuse):
        raise ValueError("Blender required. Set --blender or BLENDER_EXE.")
    key = cache_key(spec)
    base = reuse_base(args.reuse, key) if args.reuse else dest/"base.blend"
    dest.mkdir(parents=True, exist_ok=False)
    views.write(dest/"input.json", spec)
    views.write(dest/"plan.json", plan)
    report = dict(backend="blender" if exe else "python", meshes=len(meshes),
                  preview=args.preview, reused=bool(args.reuse), geometry_key=key)
    if exe:
        report["base"] = str(base)
        views.write(dest/"job.json", report)
        views.background(exe, __file__, dest, [dest])
        result = views.read(dest/"render.json")
        if result["meshes"] != len(meshes) or result["mm_per_unit"] != 1 or not result["reopened"]:
            raise ValueError("Unexpected Blender readback")
        after = views.read(dest/"after.json")
        for name, (vertices, _, mat) in visible.items():
            bounds = np.array([vertices.min(0), vertices.max(0)]).T.ravel()
            item = after[name]
            if (item["hidden"] or item["slots"] != [mat]
                    or not np.allclose(item["bounds_mm"], bounds, rtol=2e-6, atol=2e-5)):
                raise ValueError(f"Unexpected geometry or material: {name}")
        report.update(result, base_sha256=digest(base))
    report["images"] = []
    for shot in plan["views"]:
        name = shot["id"]
        path = dest/(name+".png")
        if exe:
            with Image.open(path) as raw:
                rgba = raw.convert("RGBA")
                if not rgba.getchannel("A").getbbox():
                    raise ValueError(f"Empty view: {name}")
                image = Image.new("RGB", raw.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
        else:
            image = raster(visible, shot)
            if image.getextrema() == ((255, 255),)*3:
                raise ValueError(f"Empty view: {name}")
        if list(image.size) != shot["px"]:
            raise ValueError(f"Image size mismatch: {name}")
        if labels[name]:
            annotate(image, shot, labels[name], spec.get("font", "msyh.ttc"))
        image.save(path, dpi=(300, 300))
        report["images"].append(path.name)
    views.write(dest/"report.json", report)
    print(f"backend={report['backend']} meshes={len(meshes)} reused={report['reused']} "
          f"images={len(report['images'])} report={dest/'report.json'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--backend", choices=("auto", "python", "blender"), default="auto")
    parser.add_argument("--blender")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--reuse", type=Path, help="Prior verified Blender output directory")
    run(parser.parse_args())


if __name__ == "__main__":
    if "bpy" in sys.modules and "--" in sys.argv:
        blender_render(Path(sys.argv[sys.argv.index("--")+1]))
    else:
        main()
