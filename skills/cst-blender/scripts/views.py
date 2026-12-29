"""Small JSON recipes for exported CST assemblies. Standard Python launches Blender."""
import argparse
from collections import Counter
from fnmatch import fnmatchcase
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def find_blender(explicit=None):
    """Prefer a pinned executable, then PATH and versioned Windows installs."""
    pinned = explicit or os.environ.get("BLENDER_EXE")
    if pinned:
        path = Path(pinned).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError(f"Expected Blender executable: {path}")
        return str(path)
    found = shutil.which("blender")
    if found:
        return found
    for variable in ("ProgramW6432", "ProgramFiles", "LOCALAPPDATA"):
        if not os.environ.get(variable):
            continue
        root = Path(os.environ[variable])
        if variable == "LOCALAPPDATA":
            root /= "Programs"
        candidates = (root / "Blender Foundation").glob("Blender */blender.exe")
        versions = [(tuple(map(int, m[1].split("."))), path) for path in candidates
                    if path.is_file() and (m := re.fullmatch(r"Blender (\d+(?:\.\d+)*)", path.parent.name))]
        if versions:
            return str(max(versions)[1])
    return None


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def fields(obj, allowed, required=()):
    if not isinstance(obj, dict) or set(obj) - set(allowed) or set(required) - set(obj):
        raise ValueError(f"Expected {allowed}, required {required}: {str(obj)[:180]}")


def vector(value, length):
    if not isinstance(value, list) or len(value) != length or not all(
            type(v) in (int, float) and math.isfinite(v) for v in value):
        raise ValueError(f"Expected {length} finite numbers")
    return value


def validate(plan):
    fields(plan, ("moves", "materials", "views", "studio", "samples", "render", "restore", "hide"))
    for key in ("studio", "render", "restore"):
        if key in plan and type(plan[key]) is not bool:
            raise ValueError(key)
    if "hide" in plan and (not plan["hide"] or not isinstance(plan["hide"], list)):
        raise ValueError("hide requires a nonempty list of patterns")
    samples = plan.get("samples", 12)
    if type(samples) is not int or not 1 <= samples <= 4096:
        raise ValueError("samples")
    for key in ("moves", "materials", "views"):
        if not isinstance(plan.get(key, []), list):
            raise ValueError(key)
    if plan.get("restore") and plan.get("moves"):
        raise ValueError("Separate restore and moves")
    for change in plan.get("moves", []):
        fields(change, ("match", "mm"), ("match", "mm"))
        vector(change["mm"], 3)
    for change in plan.get("materials", []):
        fields(change, ("match", "library", "name", "rgb", "metallic", "roughness", "transmission", "ior", "transparent_shadow", "slot"),
               ("match", "name"))
        if type(change.get("slot", 0)) is not int or change.get("slot", 0) < 0:
            raise ValueError("slot")
        if type(change.get("transparent_shadow", False)) is not bool:
            raise ValueError("transparent_shadow requires a boolean")
        if change.get("transparent_shadow") and not change.get("transmission"):
            raise ValueError("transparent_shadow requires transmission")
        if "library" in change:
            if any(k in change for k in ("rgb", "metallic", "roughness", "transmission", "ior", "transparent_shadow")):
                raise ValueError("Choose a library material or linear RGB")
        else:
            values = vector(change.get("rgb"), 3) + vector(
                [change.get("metallic", 0), change.get("roughness", .35), change.get("transmission", 0)], 3)
            if not all(0 <= v <= 1 for v in values):
                raise ValueError("PBR values must be in [0,1]")
            if not 1 <= vector([change.get("ior", 1.5)], 1)[0] <= 4:
                raise ValueError("Expected IOR from 1 to 4")
            if change.get("transmission") and change.get("metallic"):
                raise ValueError("Use dielectric transmission with metallic=0")
    labels = set()
    for shot in plan.get("views", []):
        keys = ("id", "center_mm", "width_mm", "px", "angles_deg")
        fields(shot, keys, keys)
        name = shot["id"]
        if (not isinstance(name, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,39}", name)
                or name.lower() in labels):
            raise ValueError("Use unique simple view IDs")
        labels.add(name.lower())
        vector(shot["center_mm"], 3)
        vector(shot["angles_deg"], 2)
        if vector([shot["width_mm"]], 1)[0] <= 0:
            raise ValueError("width_mm")
        if not all(type(v) is int and 4 <= v <= 16384 for v in vector(shot["px"], 2)):
            raise ValueError("Invalid image size")
    if plan.get("studio") and not plan.get("views"):
        raise ValueError("Studio lighting requires explicit views")
    if "samples" in plan and not plan.get("views"):
        raise ValueError("Keep original render settings for material-only edits")


def resolve(changes, names):
    """Reject typos and conflicting edits before mutating the scene."""
    used = set()
    for spec in changes:
        patterns = spec["match"]
        if not isinstance(patterns, list) or not patterns:
            raise ValueError("match requires a nonempty list")
        matches = set()
        for pattern in patterns:
            found = {n for n in names if fnmatchcase(n, pattern)}
            if not found:
                raise ValueError(f"No mesh matching {pattern}")
            matches.update(found)
        keys = {(n, spec.get("slot", 0)) for n in matches}
        if keys & used:
            raise ValueError("Overlapping edits on the same mesh or slot")
        used.update(keys)
        yield spec, sorted(matches)


def basis(angles):
    """Screen right, screen up and unit vector from target toward camera."""
    a, e = map(math.radians, angles)
    x, y, s, c = math.cos(a), math.sin(a), math.sin(e), math.cos(e)
    return (x, y, 0), (-y*s, x*s, c), (y*c, -x*c, s)


def inventory(scene, unit):
    result, objects = {}, {}
    for o in scene.objects:
        if o.type != "MESH":
            continue
        name = o.get("cst_name", o.name)
        if name in result:
            raise ValueError(f"Duplicate identity: {name}")
        objects[name] = o
        xyz = list(zip(*(o.matrix_world @ v.co for v in o.data.vertices)))
        if not xyz:
            raise ValueError(f"Empty mesh: {name}")
        result[name] = dict(bounds_mm=[round(func(axis)*unit, 6) for axis in xyz
                                       for func in (min, max)],
                            matrix=[round(v, 7) for row in o.matrix_world for v in row],
                            hidden=o.hide_render, vertices=len(o.data.vertices),
                            faces=len(o.data.polygons),
                            slots=[s.material.name if s.material else None for s in o.material_slots])
    if not objects:
        raise ValueError("No mesh objects in active scene")
    return objects, result


def material(bpy, spec, root):
    name = spec["name"]
    if "library" in spec:
        path = (root / spec["library"]).resolve(strict=True)
        with bpy.data.libraries.load(str(path), link=False) as (src, dst):
            if name not in src.materials:
                raise ValueError(f"Material missing: {name}")
            dst.materials = [name]
        return dst.materials[0]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*spec["rgb"], 1)
    node = mat.node_tree.nodes.get("Principled BSDF")
    node.inputs["Base Color"].default_value = mat.diffuse_color
    node.inputs["Metallic"].default_value = spec.get("metallic", 0)
    node.inputs["Roughness"].default_value = spec.get("roughness", .35)
    node.inputs["Transmission Weight"].default_value = spec.get("transmission", 0)
    node.inputs["IOR"].default_value = spec.get("ior", 1.5)
    if spec.get("transparent_shadow"):
        # Approximate shadow transmission through clear slabs without photon caustics.
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        mix = nodes.new("ShaderNodeMixShader")
        path = nodes.new("ShaderNodeLightPath")
        glass = nodes.new("ShaderNodeBsdfTransparent")
        path.location = (-340, -500)
        glass.location = (0, -470)
        mix.location = (320, 100)
        output = nodes.get("Material Output")
        output.location = (570, 100)
        links.new(path.outputs["Is Shadow Ray"], mix.inputs[0])
        links.new(node.outputs[0], mix.inputs[1])
        links.new(glass.outputs[0], mix.inputs[2])
        links.new(mix.outputs[0], output.inputs["Surface"])
    return mat


def edit(bpy, objects, unit, plan, root):
    from mathutils import Vector
    moves = list(resolve(plan.get("moves", []), objects))
    colors = list(resolve(plan.get("materials", []), objects))
    if plan.get("restore"):
        moves = [({"mm": [-v for v in o["explode_mm"]]}, [n])
                 for n, o in objects.items() if "explode_mm" in o and any(o["explode_mm"])]
        if not moves:
            raise ValueError("No exploded offsets to restore")
    hidden = []
    if plan.get("hide"):
        _, hidden = next(resolve([{"match": plan["hide"]}], objects))
        for name in hidden:
            objects[name].hide_set(True)
            objects[name].hide_render = True
    moved, painted = {}, {}
    for spec, names in moves:
        for name in names:
            obj = objects[name]
            if obj.parent or obj.constraints or obj.animation_data:
                raise ValueError(f"Expected a static unparented CST mesh: {name}")
            mm = spec["mm"]
            prev = obj.get("explode_mm", (0, 0, 0))
            if any(prev) and not plan.get("restore"):
                raise ValueError(f"Restore {name} before exploding again")
            obj.location += Vector(mm) / unit
            obj["explode_mm"] = [float(a+b) for a, b in zip(prev, mm)]
            moved[name] = mm
    for spec, names in colors:
        mat = material(bpy, spec, root)
        slot = spec.get("slot", 0)
        for name in names:
            obj = objects[name]
            if slot >= len(obj.material_slots):
                raise ValueError(f"Missing material slot {slot}: {name}")
            target = obj.material_slots[slot]
            if obj.data.users > 1:
                target.link = "OBJECT"
            target.material = mat
            painted.setdefault(name, {})[slot] = mat.name
    return moved, painted, hidden

def camera_views(bpy, scene, unit, plan, meshes):
    from mathutils import Matrix, Vector
    shots = []
    points = [o.matrix_world @ Vector(c) for o in meshes if not o.hide_render for c in o.bound_box]
    for shot in plan.get("views", []):
        ctr = Vector(shot["center_mm"]) / unit
        width = shot["width_mm"] / unit
        w, h = shot["px"]
        axes = basis(shot["angles_deg"])
        radius = max([width] + [(p - ctr).length for p in points])
        lens = bpy.data.cameras.new(shot["id"])
        lens.type, lens.sensor_fit = "ORTHO", "HORIZONTAL"
        lens.ortho_scale = width
        lens.clip_start, lens.clip_end = .001*radius, 6*radius
        cam = bpy.data.objects.new(shot["id"], lens)
        scene.collection.objects.link(cam)
        cam.location = ctr + Vector(axes[2]) * (2.5*radius)
        cam.rotation_euler = Matrix(axes).transposed().to_euler()
        cam["view_px"] = [w, h]
        shots.append((cam, shot["id"], w, h))
        if len(shots) == 1 and plan.get("studio"):
            for old in scene.objects:
                if old.type == "LIGHT":
                    old.hide_render = True
            scene.world = bpy.data.worlds.new("Studio")
            scene.world.color = (.36, .39, .44)
            for offset, energy in [((-1, -1, 1.6), 34), ((1, .9, 1), 24), ((0, -1, .18), 8)]:
                light = bpy.data.lights.new("Softbox", "AREA")
                light.shape, light.size, light.energy = "DISK", radius, energy*radius**2
                obj = bpy.data.objects.new(light.name, light)
                scene.collection.objects.link(obj)
                obj.location = ctr + Vector(offset) * radius
                obj.rotation_euler = (-Vector(offset)).to_track_quat("-Z", "Y").to_euler()
    if shots:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = plan.get("samples", 12)
        scene.cycles.use_denoising = True
        scene.render.film_transparent = True
    return shots


def activate(scene, shot):
    scene.camera, _, w, h = shot
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.use_border = False


def check(before, after, moved, painted, unit, hidden):
    if before.keys() != after.keys():
        raise ValueError("Mesh list changed")
    for key, old in before.items():
        new = after[key]
        if key in hidden:
            old = dict(old, hidden=True)
        if key not in moved and key not in painted and new != old:
            raise ValueError(f"Unexpected change: {key}")
        slots = old["slots"].copy()
        for i, name in painted.get(key, {}).items():
            slots[i] = name
        shift = moved.get(key, (0, 0, 0))
        matrix = old["matrix"].copy()
        for i, value in enumerate(shift):
            matrix[i*4+3] += value/unit
        if (slots != new["slots"] or any(old[k] != new[k] for k in ("vertices", "faces", "hidden"))
                or any(not math.isclose(x, y, rel_tol=2e-6, abs_tol=2e-5/unit if key in moved else 1e-7)
                       for x, y in zip(new["matrix"], matrix))
                or any(not math.isclose(x+shift[i//2], y, rel_tol=2e-6, abs_tol=2e-5)
                       for i, (x, y) in enumerate(zip(old["bounds_mm"], new["bounds_mm"])))):
            raise ValueError(f"Unexpected transform, mesh state or material: {key}")


def prepare_scene(src, dest, recipe, plan):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(src), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    unit = float(f"{scene.unit_settings.scale_length * 1000:.7g}")
    objects, before = inventory(scene, unit)
    write(dest/"inventory.json", before)
    summary = dict(meshes=len(objects), mm_per_unit=unit,
                   groups=Counter(n.partition(":")[0] for n in objects))
    if recipe:
        validate(plan)
        moved, painted, hidden = edit(bpy, objects, unit, plan, recipe.parent)
        bpy.context.view_layer.update()
        shots = camera_views(bpy, scene, unit, plan, objects.values())
        if shots:
            activate(scene, shots[0])
        if plan.get("render", True) and not scene.camera:
            raise ValueError("Set views or render=false for a scene without a camera")
        views = [(cam.name, name, w, h) for cam, name, w, h in shots]
        cam_name = scene.camera.name if scene.camera else None
        result = dest/"scene.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(result))
        bpy.ops.wm.open_mainfile(filepath=str(result), load_ui=False, use_scripts=False)
        scene = bpy.context.scene
        if (scene.camera.name if scene.camera else None) != cam_name:
            raise ValueError("Active camera changed")
        _, after = inventory(scene, unit)
        check(before, after, moved, painted, unit, hidden)
        summary.update(moved_mm=moved, materials=painted, hidden=hidden, reopened=True, images=[])
        write(dest/"after.json", after)
        if plan.get("render", True):
            if scene.use_nodes and getattr(scene, "node_tree", None):
                if any(n.type == "OUTPUT_FILE" for n in scene.node_tree.nodes):
                    raise ValueError("Disable external compositor file outputs first")
            scene.render.image_settings.file_format = "PNG"
            scene.render.use_file_extension = True
            for cam, name, w, h in views or [(None, "current", 0, 0)]:
                if cam:
                    activate(scene, (scene.objects[cam], name, w, h))
                image = dest/(name+".png")
                scene.render.filepath = str(image)
                bpy.ops.render.render(write_still=True)
                if not image.is_file():
                    raise ValueError(f"Image missing: {image.name}")
                summary["images"].append(image.name)
    return summary


def run_blender(src, dest, recipe):
    report = prepare_scene(src, dest, recipe, read(recipe) if recipe else None)
    write(dest/"report.json", report)


def background(executable, script, dest, paths):
    command = [executable, "--background", "--factory-startup", "--disable-autoexec",
               "--python-exit-code", "1", "--python", str(Path(script).resolve()), "--",
               *map(str, paths)]
    with (dest/"blender.log").open("wb") as log:
        proc = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode:
        raise SystemExit(f"Blender failed ({proc.returncode}), see {dest/'blender.log'}")


def launch(script, description, check_plan, *, require_plan=False):
    """Run a sibling script in an isolated background Blender process."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--blender")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=require_plan)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.input.resolve(strict=True)
    dest = args.output.resolve()
    if source.suffix.lower() != ".blend":
        parser.error("Expected .blend")
    plan = args.plan.resolve(strict=True) if args.plan else None
    if plan:
        check_plan(read(plan), plan.parent)
    if dest.exists():
        raise FileExistsError(dest)
    executable = find_blender(args.blender)
    if not executable:
        parser.error("Blender missing. Set --blender or BLENDER_EXE.")
    dest.mkdir(parents=True, exist_ok=False)
    background(executable, script, dest, [source, dest] + ([plan] if plan else []))
    return dest, plan


def main():
    dest, _ = launch(__file__, __doc__, lambda data, root: validate(data))
    report = read(dest/"report.json")
    print(f"meshes={report['meshes']} moved={len(report.get('moved_mm', {}))} "
          f"painted={len(report.get('materials', {}))} images={len(report.get('images', []))} "
          f"report={dest/'report.json'}")


if __name__ == "__main__":
    if "--" in sys.argv and "bpy" in sys.modules:
        paths = [Path(v) for v in sys.argv[sys.argv.index("--")+1:]]
        run_blender(paths[0], paths[1], paths[2] if len(paths) == 3 else None)
    else:
        main()
