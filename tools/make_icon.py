"""Draw CraftKit's icon (ui/icon.ico + ui/icon.png): the "Cutaway" mark, a block seen from a corner with a C cut
out of it, in two greens on a deep green rounded square.

The same mark is the sidebar logo (.logo in ui/index.html and ui/remote.html) and the site's logo (docs/img/), drawn
there as SVG from the paths in MARK_SVG; keep them in step with the polygons below.

Run from the CraftKit folder:  python tools/make_icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
S = 1024                                    # draw big, then shrink for crisp small sizes
BACK = (22, 52, 46), (13, 31, 28)            # the tile: a touch lighter at the top
HI, LO = (69, 230, 165), (23, 170, 126)     # the lit faces and the face underneath

# The mark on a grid where the block's corners are 10 from its middle (an upright hexagon, 8.66 wide each way).
LIGHT = [(0, -10), (8.66, -5), (4.3, -2.4), (0, -4.6), (-4, -2.3), (-4, 2.3), (-8.66, 5), (-8.66, -5)]
DARK = [(-8.66, 5), (-4, 2.3), (0, 4.6), (4.3, 2.4), (8.66, 5), (0, 10)]
GEM = [(1.25, 0), (4.64, -1.95), (8, 0), (4.64, 1.95)]
SHAPES = [(LIGHT, HI), (DARK, LO), (GEM, HI)]
MARK_SVG = ('<svg viewBox="-11 -11 22 22">'
            '<path class="hi" d="M0-10 8.66-5 4.3-2.4 0-4.6-4-2.3-4 2.3-8.66 5-8.66-5z"/>'
            '<path class="lo" d="M-8.66 5-4 2.3 0 4.6 4.3 2.4 8.66 5 0 10z"/>'
            '<path class="hi" d="M1.25 0 4.64-1.95 8 0 4.64 1.95z"/></svg>')

SIZES = [16, 24, 32, 48, 64, 128, 256]
SMALL = 32                                  # up to this size the mark fills more of the tile and the edge is left out


def gradient(top, bottom):
    """Vertical gradient from top to bottom, S x S."""
    g = Image.new("RGB", (1, 256))
    g.putdata([tuple(round(a + (b - a) * y / 255) for a, b in zip(top, bottom)) for y in range(256)])
    return g.resize((S, S), Image.BICUBIC)


def draw(fill=0.64, detail=True):
    """The icon at S x S. `fill` is the mark's height against the tile's; `detail` adds a faint lit edge, which only
    blurs the small sizes."""
    def at(p):
        return tuple(S / 2 + v / 20 * fill * S for v in p)

    plate = Image.new("L", (S, S), 0)
    box = (0, 0, S - 1, S - 1)
    radius = int(S * 0.23)
    ImageDraw.Draw(plate).rounded_rectangle(box, radius=radius, fill=255)
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(gradient(*BACK), (0, 0), plate)

    if detail:
        edge = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(edge).rounded_rectangle(box, radius=radius, outline=(255, 255, 255, 26), width=S // 128)
        icon = Image.alpha_composite(icon, edge)

    for points, colour in SHAPES:
        face = Image.new("L", (S, S), 0)
        ImageDraw.Draw(face).polygon([at(p) for p in points], fill=255)
        icon.paste(Image.new("RGB", (S, S), colour), (0, 0), face)
    return icon


def main():
    big, small = draw(), draw(fill=0.78, detail=False)
    frames = [(small if n <= SMALL else big).resize((n, n), Image.LANCZOS) for n in SIZES]
    out = ROOT / "ui"
    frames[-1].save(out / "icon.png")
    frames[-1].save(out / "icon.ico", sizes=[(n, n) for n in SIZES], append_images=frames[:-1])
    print("wrote", out / "icon.ico", "and", out / "icon.png")


if __name__ == "__main__":
    main()
