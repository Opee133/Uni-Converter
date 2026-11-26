"""Draw the Uni-Converter icon: an amber U-turn arrow (U for Uni, the arrow for converting)
on a graphite tile. Run: python make_icon.py <output folder>"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

S = 1024  # drawn large, then scaled down for each icon size
GRAPHITE, EDGE, AMBER = (30, 31, 35, 255), (62, 64, 71, 255), (242, 181, 68, 255)


def icon(size_px: int) -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((36, 36, S - 36, S - 36), radius=232, fill=EDGE)  # faint edge for dark taskbars
    d.rounded_rectangle((54, 54, S - 54, S - 54), radius=216, fill=GRAPHITE)

    w = 150 if size_px <= 32 else 124  # bolder at small sizes so it survives 16 px
    left, right = 312, S - 312
    top, bend = 300, 560
    r, cx = (right - left) / 2, (left + right) / 2
    arrow_base = 470  # where the right stem meets the arrowhead

    # One continuous stroke: down the left stem, round the bottom, up the right stem.
    points = [(left, y) for y in range(top, bend)]
    points += [(cx - r * math.cos(t / 200 * math.pi), bend + r * math.sin(t / 200 * math.pi)) for t in range(201)]
    points += [(right, y) for y in range(bend, arrow_base - 10, -1)]
    for x, y in points:
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=AMBER)

    half = w * 1.45
    tip = arrow_base - half * 1.25
    d.polygon([(right, tip), (right - half, arrow_base), (right + half, arrow_base)], fill=AMBER)
    return img.resize((size_px, size_px), Image.Resampling.LANCZOS)


out = Path(sys.argv[1])
sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
frames = {s: icon(s) for s in sizes}
frames[256].save(out / "icon.ico", sizes=[(s, s) for s in sizes],
                 append_images=[frames[s] for s in sizes if s != 256])
frames[256].save(out / "icon.png")

if len(sys.argv) > 2:  # optional preview sheet: every size on light and dark backgrounds
    sheet = Image.new("RGBA", (760, 420), (240, 241, 243, 255))
    sheet.paste((32, 33, 36, 255), (0, 210, 760, 420))
    x = 20
    for s in (256, 128, 64, 48, 32, 24, 16):
        for y0 in (0, 210):
            sheet.alpha_composite(frames[s], (x, y0 + (210 - s) // 2))
        x += s + 22
    sheet.save(sys.argv[2])
