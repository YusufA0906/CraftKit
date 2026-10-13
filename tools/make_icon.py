"""Draw CraftKit's icon (ui/icon.ico + ui/icon.png): an emerald rounded square with a solid block, lit from above.

Run from the CraftKit folder:  python tools/make_icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
S = 1024                                    # draw big, then shrink for crisp small sizes
BACK = (20, 156, 106), (9, 104, 68)          # the app's accent, a touch lighter at the top and deeper at the foot
# the block of the sidebar logo (.logo in ui/index.html and ui/remote.html, drawn larger there), on a 24 x 24
# grid: top, left, right
MID = (12, 12)
FACES = [
    ([(12, 5), (18.06, 8.5), MID, (5.94, 8.5)], (255, 255, 255)),
    ([(5.94, 8.5), MID, (12, 19), (5.94, 15.5)], (196, 233, 216)),
    ([MID, (18.06, 8.5), (18.06, 15.5), (12, 19)], (132, 207, 174)),
]
SEAMS = [(5.94, 8.5), (18.06, 8.5), (12, 19)]   # the three edges that meet in the middle
SIZES = [16, 24, 32, 48, 64, 128, 256]
SMALL = 32                                  # up to this size the block is drawn larger, without hairline or seams


def gradient(top, bottom):
    """Vertical gradient from top to bottom, S x S."""
    g = Image.new("RGB", (1, 256))
    g.putdata([tuple(round(a + (b - a) * y / 255) for a, b in zip(top, bottom)) for y in range(256)])
    return g.resize((S, S), Image.BICUBIC)


def draw(scale=1.0, detail=True):
    """The icon at S x S. `scale` is the block's size against the 24 grid filling the square; `detail` adds the
    lit edge and the seams between the faces, which only blur the small sizes."""
    def at(p):
        return tuple(round((0.5 + (v - 12) / 24 * scale) * S) for v in p)

    plate = Image.new("L", (S, S), 0)
    box = (0, 0, S - 1, S - 1)
    radius = int(S * 0.23)
    ImageDraw.Draw(plate).rounded_rectangle(box, radius=radius, fill=255)
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(gradient(*BACK), (0, 0), plate)

    if detail:                              # a faint lit edge
        edge = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(edge).rounded_rectangle(box, radius=radius, outline=(255, 255, 255, 30), width=S // 128)
        icon = Image.alpha_composite(icon, edge)

    for points, colour in FACES:
        face = Image.new("L", (S, S), 0)
        d = ImageDraw.Draw(face)
        d.polygon([at(p) for p in points], fill=255)
        if detail:                          # the tile shows through between the faces
            for end in SEAMS:
                d.line([at(MID), at(end)], fill=0, width=S // 64)
        icon.paste(Image.new("RGB", (S, S), colour), (0, 0), face)
    return icon


def main():
    big, small = draw(), draw(scale=1.16, detail=False)
    frames = [(small if n <= SMALL else big).resize((n, n), Image.LANCZOS) for n in SIZES]
    out = ROOT / "ui"
    frames[-1].save(out / "icon.png")
    frames[-1].save(out / "icon.ico", sizes=[(n, n) for n in SIZES], append_images=frames[:-1])
    print("wrote", out / "icon.ico", "and", out / "icon.png")


if __name__ == "__main__":
    main()
