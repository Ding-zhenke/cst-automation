"""Host-side captions, projected callouts and scale bars for the assembly GIF."""
from functools import lru_cache
import math

from PIL import Image, ImageDraw, ImageFont

INK = "#162f41"
TEAL = "#006e70"
MUTED = "#435c6a"
PAPER = "#f6f8f8"


def fonts(plan, root):
    def find(key, fallback):
        name = plan.get(key, fallback)
        path = root/name
        return str(path) if path.is_file() else name

    regular = find("font", "msyh.ttc")
    bold = find("bold_font", regular if "font" in plan else "msyhbd.ttc")

    @lru_cache(None)
    def load(size, strong=False):
        name = bold if strong else regular
        try:
            return ImageFont.truetype(name, size)
        except OSError as exc:
            raise ValueError(f"Set font / bold_font to a readable font file: {name}") from exc
    return load


def scale(width, pixels):
    target = width * .16
    power = 10**math.floor(math.log10(target))
    size = min((power*m for m in (1, 2, 5, 10)), key=lambda v: abs(v-target))
    text = f"{size:g} mm" if size >= 1 else f"{size*1000:g} μm"
    return text, pixels * size/width


def overlay(plan, frame, load, viewport, project):
    """Supersample text and leader lines separately from the native Cycles render."""
    width, height = plan["px"]
    w, h = viewport
    panel = width-w
    k = 2
    u = k*width/1024
    layer = Image.new("RGBA", (width*k, height*k))
    draw = ImageDraw.Draw(layer)
    shot = plan["shots"][frame["shot"]]
    x = round(38*u)

    def font(size, strong=False):
        return load(round(size*u), strong)

    def line(x0, y0, x1, y1, color, thickness=1):
        draw.line((x0, y0, x1, y1), fill=color, width=max(1, round(thickness*u)))

    def text(y, value, size, color, strong=False):
        face = font(size, strong)
        if draw.textlength(value, font=face) > panel*k - 1.45*x:
            raise ValueError(f"Shorten the line or add a caption line break: {value}")
        draw.text((x, round(y*h*k)), value, font=face, fill=color, anchor="lm")

    text(.093, plan["project"], 17, INK, True)
    n, index = len(plan["shots"]), frame["shot"]
    line(x, .154*h*k, panel*k-x, .154*h*k, "#cad5da")
    line(x, .154*h*k, x+(panel*k-2*x)*(index+1)/n, .154*h*k, TEAL, 3)
    text(.352, f"{index+1:02}   /   {n:02}", 16, TEAL, True)
    text(.443, shot["title"], 34, INK, True)
    for j, row in enumerate(shot.get("caption", "").splitlines()):
        text(.553 + j*.055, row, 18, MUTED)

    if frame["key"]:
        label, length = scale(frame["width_mm"], w)
        y = round(h*k*.896)
        line(x, y, x+length*k, y, INK, 2)
        for tick in (x, x+length*k):
            line(tick, y-5*u, tick, y+5*u, INK, 2)
        text(.844, label, 15, INK, True)
        tags = []
        face = font(16, True)
        for tag in shot.get("labels", []):
            tx, ty = tag["xy"]
            px, py = project(shot, tag, plan)
            ax, ay = (panel+px)*k, py*k
            bx, by = (panel+tx*w)*k, ty*h*k
            line(ax, ay, bx, by, "#ffffff", 3)
            line(ax, ay, bx, by, INK, 1.3)
            r = round(4.6*u)
            draw.ellipse((ax-r, ay-r, ax+r, ay+r), fill=TEAL, outline="white", width=round(1.6*u))
            pad = draw.textlength(tag["text"], font=face)/2+10*u
            rect = (bx-pad, by-15*u, bx+pad, by+15*u)
            if rect[0] < panel*k or rect[1] < 0 or rect[2] > width*k or rect[3] > h*k:
                raise ValueError(f"Label outside view: {tag['text']}")
            tags.append((rect, bx, by, tag["text"]))
        for rect, bx, by, value in tags:
            draw.rounded_rectangle(rect, radius=4*u, fill="white")
            draw.text((bx, by), value, font=face, fill=INK, anchor="mm")
    return layer.resize((width, height), Image.Resampling.LANCZOS)


def compose(plan, frame, dest, labels):
    width, height = plan["px"]
    with Image.open(dest/frame["file"]) as image:
        canvas = Image.new("RGB", (width, height), PAPER)
        rgba = image.convert("RGBA")
        canvas.paste(rgba, (width-image.width, 0), rgba.getchannel("A"))
    canvas.paste(labels, (0, 0), labels.getchannel("A"))
    return canvas
