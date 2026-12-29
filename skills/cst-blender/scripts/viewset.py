"""Lock or redraw a project-local set of verified Blender views."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys

import views


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def local(root, value):
    """Only accept relative paths confined to the named directory."""
    if not isinstance(value, str) or not value or Path(value).anchor or ":" in value:
        raise ValueError(f"Expected relative name: {value}")
    path = (root/value).resolve()
    path.relative_to(root)
    return path


def inspect_set(folder):
    index = folder/"views.json"
    spec = views.read(index)
    views.fields(spec, ("jobs", "assets", "outputs"), ("jobs",))
    jobs, inputs = {}, {index}
    if not isinstance(spec["jobs"], list) or not spec["jobs"]:
        raise ValueError("Expected jobs")
    for job in spec["jobs"]:
        keys = ("id", "scene", "plan", "meshes")
        views.fields(job, keys, keys)
        name = job["id"]
        if (not isinstance(name, str) or not re.fullmatch("[a-z][a-z0-9_-]{0,39}", name)
                or name in jobs):
            raise ValueError("Use unique lower-case job IDs")
        if type(job["meshes"]) is not int or job["meshes"] < 1:
            raise ValueError("Invalid mesh count")
        scene, recipe = (local(folder, job[k]) for k in ("scene", "plan"))
        if scene.suffix.lower() != ".blend" or recipe.suffix.lower() != ".json":
            raise ValueError("Expected .blend and .json")
        plan = views.read(recipe)
        views.validate(plan)
        if not plan.get("render", True):
            raise ValueError("View sets require rendering")
        for mat in plan.get("materials", []):
            if "library" in mat:
                library = local(recipe.parent, mat["library"])
                inputs.add(library)
        inputs.update((scene, recipe))
        images = [v["id"]+".png" for v in plan.get("views", [])] or ["current.png"]
        jobs[name] = (scene, recipe, job["meshes"], images, plan)
    for key in ("assets", "outputs"):
        if not isinstance(spec.get(key, []), list):
            raise ValueError(f"Expected {key} list")
    outputs = spec.get("outputs", [])
    if outputs:
        inputs.add(local(folder, "compose.py"))
        for item in outputs:
            path = local(folder, item)
            if path.name != item or path.suffix.lower() != ".png":
                raise ValueError("Composed outputs must be PNG basenames")
        if len(set(p.lower() for p in outputs)) != len(outputs):
            raise ValueError("Duplicate outputs")
    for asset in spec.get("assets", []):
        inputs.add(local(folder, asset))
    locked = {p.relative_to(folder).as_posix(): sha(p) for p in sorted(inputs)}
    return jobs, outputs, locked


def check_image(path, size=None):
    from PIL import Image, ImageChops
    with Image.open(path) as image:
        if image.format != "PNG" or (size and list(image.size) != size):
            raise ValueError(f"Unexpected PNG format or dimensions: {path.name}")
        rgba = image.convert("RGBA")
        white = Image.new("RGB", image.size, "white")
        rgb = white.copy()
        rgb.paste(rgba, mask=rgba.getchannel("A"))
        if not ImageChops.difference(rgb, white).getbbox() or all(
                lo == hi for lo, hi in rgb.getextrema()):
            raise ValueError(f"Empty image: {path.name}")
        return {"px": list(image.size), "rgba_sha256": hashlib.sha256(rgba.tobytes()).hexdigest()}


def render(folder, dest, jobs, outputs, exe, locked):
    dest.mkdir(parents=True, exist_ok=False)
    report = {"inputs": locked, "jobs": {}, "images": {}}
    for name, (scene, recipe, meshes, images, plan) in jobs.items():
        part = dest/name
        part.mkdir()
        views.background(exe, views.__file__, part, [scene, part, recipe])
        receipt = views.read(part/"report.json")
        if (receipt.get("reopened") is not True or receipt["meshes"] != meshes
                or receipt["images"] != images):
            raise ValueError(f"Check {name}/report.json")
        sizes = {v["id"]+".png": v["px"] for v in plan.get("views", [])}
        report["jobs"][name] = {im: check_image(part/im, sizes.get(im)) for im in images}
        if not outputs:
            report["images"].update({name+"/"+k: v for k, v in report["jobs"][name].items()})
    if outputs:
        # Only run an explicitly trusted local compositor, never a shell command from JSON.
        if sha(folder/"compose.py") != locked["compose.py"]:
            raise ValueError("Compositor changed")
        with (dest/"compose.log").open("wb") as log:
            result = subprocess.run([sys.executable, "-B", str(folder/"compose.py"), str(dest)],
                                    cwd=dest, stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise ValueError(f"Check {dest/'compose.log'}")
        for output in outputs:
            report["images"][output] = check_image(local(dest, output))
    if inspect_set(folder)[2] != locked:
        raise ValueError("Inputs changed during render")
    views.write(dest/"report.json", report)
    print(f"OK jobs={len(jobs)} views={sum(map(len, report['jobs'].values()))} "
          f"images={len(report['images'])} output={dest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--lock", action="store_true")
    mode.add_argument("--output", type=Path)
    parser.add_argument("--blender")
    parser.add_argument("--compose", action="store_true", help="Trust the reviewed local compose.py")
    args = parser.parse_args()
    folder = args.folder.resolve(strict=True)
    jobs, outputs, locked = inspect_set(folder)
    lock = folder/"views.lock.json"
    if args.lock:
        if lock.exists():
            raise FileExistsError(lock)
        views.write(lock, locked)
        print(f"Locked {len(jobs)} jobs, {len(locked)} inputs")
        return
    if views.read(lock) != locked:
        raise ValueError("Inputs changed. Review and lock a new revision.")
    if outputs and not args.compose:
        raise ValueError("Review compose.py and pass --compose for trusted local layouts")
    exe = views.find_blender(args.blender)
    if not exe:
        raise ValueError("Set --blender or BLENDER_EXE")
    render(folder, args.output.resolve(), jobs, outputs, exe, locked)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"View set failed: {exc}") from exc
