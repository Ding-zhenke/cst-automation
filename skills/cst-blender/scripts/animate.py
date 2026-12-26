"""Make an annotated, looping assembly GIF from a static, separated .blend."""
import math
from pathlib import Path
import sys

# Blender's --python does not put the script directory on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import views
    if "bpy" not in sys.modules:
        import gif_labels
finally:
    sys.path.pop(0)


def viewport(plan):
    w, h = plan["px"]
    return round(w * .69), h


def setup(plan):
    """Use the existing static recipe and its save/reopen checks for the exploded pose."""
    spec = {k: plan[k] for k in ("moves", "materials", "studio", "samples") if k in plan}
    first = next(s for s in plan["shots"] if s["explode"] == 1)
    return dict(spec, render=False, views=[camera(first, plan, "Exploded")])


def camera(shot, plan, name):
    return dict(id=name, px=list(viewport(plan)), **{
        k: shot[k] for k in ("center_mm", "width_mm", "angles_deg")})


def check_duration(value, key, minimum=0):
    if not minimum <= views.vector([value], 1)[0] <= 60:
        raise ValueError(key)
    return value


def check_text(value):
    if not isinstance(value, str) or not value.strip() or "\n" in value or "\r" in value:
        raise ValueError("Expected a single line of text")


def validate(plan):
    views.fields(plan, ("project", "px", "fps", "shots", "moves", "materials", "studio",
                        "samples", "font", "bold_font", "preview", "loop_fade"),
                 ("project", "px", "shots"))
    w, h = views.vector(plan["px"], 2)
    if not (type(w) is type(h) is int and 480 <= w <= 3840 and h > 0 and 1.25 <= w/h <= 2.1):
        raise ValueError("Expected landscape px, width 480–3840, aspect ratio 1.25–2.1")
    fps = plan.get("fps", 15)
    if type(fps) is not int or not 1 <= fps <= 50:
        raise ValueError("fps")
    if type(plan.get("preview", False)) is not bool:
        raise ValueError("preview")
    check_duration(plan.get("loop_fade", 0), "loop_fade")
    shots = plan["shots"]
    if not isinstance(shots, list) or len(shots) < 2:
        raise ValueError("Provide assembly and exploded shots")
    check_text(plan["project"])
    for key in ("font", "bold_font"):
        if key in plan:
            check_text(plan[key])
    for i, shot in enumerate(shots):
        required = ("title", "center_mm", "width_mm", "angles_deg", "explode")
        views.fields(shot, required + ("caption", "hide", "travel", "fade", "hold", "labels"), required)
        check_text(shot["title"])
        if not isinstance(shot.get("caption", ""), str) or len(shot.get("caption", "").splitlines()) > 4:
            raise ValueError("Use up to four caption lines")
        views.validate({"views": [camera(shot, plan, "Shot")]})
        if not 0 <= views.vector([shot["explode"]], 1)[0] <= 1:
            raise ValueError("explode")
        if "hide" in shot:
            views.validate({"hide": shot["hide"]})
        check_duration(shot.get("hold", 2), "hold", .1)
        travel = check_duration(shot.get("travel", 0), "travel")
        fade = check_duration(shot.get("fade", 0), "fade")
        if (travel and fade) or (not i and (travel or fade)):
            raise ValueError("Use travel or fade only on an incoming shot")
        if travel and round(travel*fps) < 2:
            raise ValueError("Increase travel or fps to include a motion frame")
        if travel and shots[i-1].get("hide") != shot.get("hide"):
            raise ValueError("Use a cut or fade when visibility changes")
        if not isinstance(shot.get("labels", []), list):
            raise ValueError("labels")
        for tag in shot.get("labels", []):
            keys = ("text", "at_mm", "xy")
            views.fields(tag, keys, keys)
            check_text(tag["text"])
            views.vector(tag["at_mm"], 3)
            if not all(0 <= v <= 1 for v in views.vector(tag["xy"], 2)):
                raise ValueError("xy")
            if not all(0 <= v < limit for v, limit in zip(project(shot, tag, plan), viewport(plan))):
                raise ValueError(f"Leader outside view: {tag['text']}")
    if shots[0]["explode"] != 0 or not any(
            a["explode"] < 1 and b["explode"] == 1 and b.get("travel") for a, b in zip(shots, shots[1:])):
        raise ValueError("Start assembled and travel to an exploded pose")
    views.validate(setup(plan))


def project(shot, tag, plan):
    w, h = viewport(plan)
    delta = [x-y for x, y in zip(tag["at_mm"], shot["center_mm"])]
    right, up, _ = views.basis(shot["angles_deg"])

    def pixels(axis):
        return sum(a*b for a, b in zip(delta, axis)) * w / shot["width_mm"]

    return w/2 + pixels(right), h/2 - pixels(up)


def tween(a, b, t):
    """Ease the rigid offsets. Keep the point of interest in frame during a macro zoom."""
    t = t*t*(3-2*t)
    start, end = a["width_mm"], b["width_mm"]
    if a["explode"] == b["explode"] and not math.isclose(start, end):
        width = start*(end/start)**t
        pan = (width-start)/(end-start)
    else:
        width, pan = start+(end-start)*t, t
    return dict(explode=a["explode"]+(b["explode"]-a["explode"])*t,
                width_mm=width,
                center_mm=[x+(y-x)*pan for x, y in zip(a["center_mm"], b["center_mm"])],
                angles_deg=[x+((y-x+180) % 360-180)*t for x, y in zip(a["angles_deg"], b["angles_deg"])])


def steps(seconds, fps):
    """GIF frame delays are integral centiseconds. Round cumulative time only."""
    total = round(seconds*100)
    n = max(1, round(seconds*fps))
    for j in range(n):
        yield j/n, (round((j+1)*total/n)-round(j*total/n))*10


def timeline(plan):
    fps = plan.get("fps", 15)
    frames = []
    for i, shot in enumerate(plan["shots"]):
        if not plan.get("preview") and shot.get("travel"):
            for t, delay in steps(shot["travel"], fps):
                if t:
                    frames.append(dict(shot=i, ms=delay, key=False, **tween(plan["shots"][i-1], shot, t)))
                else:
                    frames[-1]["ms"] += delay
        pose = {k: shot[k] for k in ("center_mm", "angles_deg", "width_mm", "explode")}
        frames.append(dict(shot=i, ms=round(shot.get("hold", 2)*100)*10, key=True, **pose))
    return frames


def render(src, dest, recipe):
    import bpy
    from mathutils import Matrix, Vector
    plan = views.read(recipe)
    validate(plan)
    views.write(dest/"plan.json", plan)
    report = views.prepare_scene(src, dest, recipe, setup(plan))
    scene = bpy.context.scene
    unit = report["mm_per_unit"]
    objects = {o.get("cst_name", o.name): o for o in scene.objects if o.type == "MESH"}
    original = {n for n, o in objects.items() if o.hide_render}
    motions = {}
    for name, obj in objects.items():
        shift = views.vector(list(obj.get("explode_mm", (0, 0, 0))), 3)
        if any(shift):
            if obj.parent or obj.constraints or obj.animation_data:
                raise ValueError(f"Expected static unparented mesh: {name}")
            motions[name] = obj.location.copy(), Vector(shift)/unit
    if not motions.keys() - original:
        raise ValueError("Supply moves or use an exploded scene with visible explode_mm offsets")
    hides = []
    for shot in plan["shots"]:
        hide = set(original)
        if "hide" in shot:
            _, selected = next(views.resolve([{"match": shot["hide"]}], objects))
            hide.update(selected)
        if len(hide) == len(objects):
            raise ValueError(f"No visible meshes: {shot['title']}")
        hides.append(hide)
    if not any(b.get("travel") and b["explode"] > a["explode"] and motions.keys() - hidden
               for a, b, hidden in zip(plan["shots"], plan["shots"][1:], hides[1:])):
        raise ValueError("All moving parts hidden during explosion")
    frames = timeline(plan)
    cam = scene.camera
    scene.render.use_compositing = scene.render.use_sequencer = False
    scene.render.use_motion_blur = False
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.use_file_extension = True
    folder = dest/"frames"
    folder.mkdir()
    last = None
    for j, frame in enumerate(frames):
        i = frame["shot"]
        if last != i:
            for name, obj in objects.items():
                obj.hide_render = name in hides[i]
            last = i
        for name, (end, offset) in motions.items():
            objects[name].location = end - (1-frame["explode"])*offset
        bpy.context.view_layer.update()
        axes = views.basis(frame["angles_deg"])
        ctr = Vector(frame["center_mm"])/unit
        # Keep the entire assembly inside the clipping range, even at microscopic widths.
        width = frame["width_mm"]/unit
        radius = max(width, max((obj.matrix_world @ Vector(c) - ctr).length
                                for n, obj in objects.items() if n not in hides[i] for c in obj.bound_box))
        cam.data.clip_start, cam.data.clip_end = .001*radius, 6*radius
        cam.location = ctr + Vector(axes[2])*(2.5*radius)
        cam.rotation_euler = Matrix(axes).transposed().to_euler()
        cam.data.ortho_scale = width
        frame["file"] = f"frames/{j:05}.png"
        scene.render.filepath = str(dest/frame["file"])
        bpy.ops.render.render(write_still=True)
        if not (dest/frame["file"]).is_file():
            raise RuntimeError(f"Missing rendered frame {j}")
    views.write(dest/"timeline.json", frames)
    report.update(offsets_mm={n: list(objects[n]["explode_mm"]) for n in motions},
                  hidden_by_shot=[sorted(x) for x in hides], rendered=len(frames))
    views.write(dest/"render.json", report)


def preflight(plan, root):
    validate(plan)
    load = gif_labels.fonts(plan, root)
    for i, shot in enumerate(plan["shots"]):
        gif_labels.overlay(plan, dict(shot=i, key=True, width_mm=shot["width_mm"]),
                           load, viewport(plan), project)


def encode(plan, root, dest):
    from PIL import Image
    frames = views.read(dest/"timeline.json")
    report = views.read(dest/"render.json")
    load = gif_labels.fonts(plan, root)
    preview = plan.get("preview", False)
    w, h = plan["px"]
    small = min(512, w)
    row = round(small*h/w)
    sheet = Image.new("RGB", (small*2, row*((len(plan["shots"])+1)//2)), "white")
    images, delays = [], []

    def append(image, ms):
        images.append(image.quantize(colors=256))
        delays.append(ms)

    def fade(a, b, duration):
        if duration:
            for t, delay in steps(duration, plan.get("fps", 15)):
                if t:
                    append(Image.blend(a, b, t), delay)
                else:
                    delays[-1] += delay

    first = previous = last = None
    for frame in frames:
        index = frame["shot"]
        if frame["key"] or index != last:
            labels = gif_labels.overlay(plan, frame, load, viewport(plan), project)
        image = gif_labels.compose(plan, frame, dest, labels)
        if frame["key"]:
            sheet.paste(image.resize((small, row), Image.Resampling.LANCZOS),
                        (index % 2 * small, index // 2 * row))
        if not preview:
            if previous is None:
                first = image
            elif index != last:
                fade(previous, image, plan["shots"][index].get("fade"))
            append(image, frame["ms"])
            previous = image
        last = index
    sheet.save(dest/"storyboard.png")
    report["images"] = ["storyboard.png"]
    if not preview:
        fade(previous, first, plan.get("loop_fade"))
        path = dest/"assembly.gif"
        images[0].save(path, save_all=True, append_images=images[1:], duration=delays,
                       loop=0, optimize=False, disposal=1)
        with Image.open(path) as gif:
            total = 0
            if gif.n_frames < 2 or gif.info.get("loop") != 0 or gif.size != (w, h):
                raise ValueError("Check GIF loop, frame count and size")
            for j in range(gif.n_frames):
                gif.seek(j)
                gif.load()
                total += gif.info["duration"]
            if total != sum(delays):
                raise ValueError("GIF duration changed")
            report.update(gif_frames=gif.n_frames, duration_ms=total, px=[w, h])
        report["images"].append(path.name)
    views.write(dest/"report.json", report)
    return report


if __name__ == "__main__":
    if "--" in sys.argv and "bpy" in sys.modules:
        render(*(Path(v) for v in sys.argv[sys.argv.index("--")+1:]))
    else:
        dest, recipe = views.launch(__file__, __doc__, preflight, require_plan=True)
        report = encode(views.read(dest/"plan.json"), recipe.parent, dest)
        print(f"rendered={report['rendered']} gif_frames={report.get('gif_frames', 0)} "
              f"report={dest/'report.json'}")
