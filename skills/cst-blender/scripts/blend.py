"""Run inside Blender. Coordinates are global, one Blender unit per mm."""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys


def vertices(path):
    """CST WriteCAD emits ASCII here. Also accept standard binary STL."""
    with path.open("rb") as stream:
        header = stream.read(84)
        if len(header) == 84:
            count = struct.unpack_from("<I", header, 80)[0]
            if path.stat().st_size == 84 + count * 50:
                for _ in range(count):
                    coords = struct.unpack("<12fH", stream.read(50))
                    for offset in (3, 6, 9):
                        yield coords[offset:offset + 3]
                return
        stream.seek(0)
        for line in stream:
            fields = line.split()
            if fields and fields[0].lower() == b"vertex":
                yield tuple(map(float, fields[1:]))


def bounds(points):
    box = [math.inf, -math.inf] * 3
    count = 0
    for point in points:
        if len(point) != 3 or not all(map(math.isfinite, point)):
            raise ValueError("Invalid vertex")
        count += 1
        for i, value in enumerate(point):
            box[2*i] = min(box[2*i], value)
            box[2*i+1] = max(box[2*i+1], value)
    if not count:
        raise ValueError("Empty mesh")
    return box, count


def measure(part, folder):
    path = folder / part["file"]
    if path.resolve().parent != folder.resolve() or path.suffix != ".stl":
        raise ValueError("Invalid STL path")
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
        if checksum.hexdigest() != part["sha256"]:
            raise ValueError(f"STL checksum mismatch: {path}")
    box, n = bounds(vertices(path))
    loose = part["loose_mm"]
    # A loose CAD box may extend beyond the tessellated surface.
    if n % 3 or len(loose) != 6 or any(
            (v - limit) * (-1 if i % 2 == 0 else 1) > 1e-5 * max(1, abs(limit))
            for i, (v, limit) in enumerate(zip(box, loose))):
        raise ValueError(f"{part['name']}: STL outside CST bounds {box} vs {loose}")
    return path, box, n // 3


def build(bpy, folder, parts, output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    units = scene.unit_settings
    units.system, units.scale_length, units.length_unit = "METRIC", .001, "MILLIMETERS"
    collections, materials = {}, {}
    for part in parts:
        path, _, _ = measure(part, folder)
        name, mat = part["name"], part["material"]
        component = name.rsplit(":", 1)[0]
        if component not in collections:
            group = bpy.data.collections.new(component)
            group["cst_component"] = component
            scene.collection.children.link(group)
            collections[component] = group
        if mat not in materials:
            material = bpy.data.materials.new(mat)
            material["cst_material"] = mat
            materials[mat] = material
        bpy.ops.object.select_all(action="DESELECT")
        result = bpy.ops.wm.stl_import(filepath=str(path), forward_axis="Y", up_axis="Z",
                                       use_scene_unit=False, global_scale=1.0)
        if "FINISHED" not in result:
            raise RuntimeError(f"Import failed: {name}")
        obj, = bpy.context.selected_objects
        obj.name = obj.data.name = name
        obj["cst_name"], obj["cst_material"] = name, mat
        obj["stl_sha256"] = part["sha256"]
        obj.data.materials.append(materials[mat])
        for group in list(obj.users_collection):
            group.objects.unlink(obj)
        collections[component].objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT")
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(output), check_existing=True):
        raise RuntimeError("Save failed")


def verify(bpy, folder, parts):
    scene = bpy.context.scene
    units = scene.unit_settings
    if (units.system != "METRIC" or units.length_unit != "MILLIMETERS"
            or not math.isclose(units.scale_length, .001, rel_tol=1e-6)):
        raise ValueError("Scene units changed")
    objects = {o["cst_name"]: o for o in scene.objects}
    if len(objects) != len(parts) or len(objects) != len(scene.objects):
        raise ValueError("Object count mismatch")
    rows = []
    for part in parts:
        name = part["name"]
        obj = objects.pop(name)
        group, = obj.users_collection
        material, = obj.data.materials
        if (material["cst_material"] != part["material"] or obj["cst_material"] != part["material"]
                or group["cst_component"] != name.rsplit(":", 1)[0]
                or obj["stl_sha256"] != part["sha256"]):
            raise ValueError(f"Mapping changed for {name}")
        _, expected, faces = measure(part, folder)
        world = obj.matrix_world
        box, count = bounds(world @ v.co for v in obj.data.vertices)
        delta = [abs(a-b) for a, b in zip(box, expected)]
        if len(obj.data.polygons) != faces or any(
                d > 1e-6 * max(1, abs(v)) for d, v in zip(delta, expected)):
            raise ValueError(f"{name}: {len(obj.data.polygons)}/{faces} triangles, bounds {box} vs {expected}")
        rows.append(dict(name=name, object=obj.name, material=part["material"],
                         slot=material.name, vertices=count, triangles=faces,
                         bounds_mm=box, max_error_mm=max(delta),
                         cad_box_delta_mm=max(abs(a-b) for a, b in zip(box, part["loose_mm"]))))
    return dict(blender=bpy.app.version_string, mm_per_unit=1, parts=rows,
                bounds_mm=[func(row["bounds_mm"][i] for row in rows)
                           for i, func in enumerate((min, max)*3)],
                triangles=sum(r["triangles"] for r in rows),
                max_error_mm=max(r["max_error_mm"] for r in rows))


def main():
    import bpy
    mode, manifest, target = sys.argv[sys.argv.index("--")+1:]
    manifest, target = Path(manifest), Path(target)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if data["schema"] != "cst-solids-v1" or data["unit"] != "mm" or not data["parts"]:
        raise ValueError("Expected global CST solids in mm")
    if mode == "build":
        if target.exists():
            raise FileExistsError(target)
        build(bpy, manifest.parent, data["parts"], target)
    elif mode == "check":
        if Path(bpy.data.filepath).resolve() != target:
            raise ValueError("Unexpected reopened scene")
        report = verify(bpy, manifest.parent, data["parts"])
        target.with_suffix(".check.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        raise ValueError(mode)


if __name__ == "__main__":
    main()
