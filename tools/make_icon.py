"""Draw CraftKit's icon (a block on a green tile) into ui/icon.png and ui/icon.ico.

    python tools/make_icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

UI = Path(__file__).resolve().parent.parent / "ui"
GREEN, WHITE = (68, 131, 97, 255), (255, 255, 255, 255)


def draw(size=256):
    big = size * 4                                    # draw large, then shrink for smooth edges
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius=big // 5, fill=GREEN)
    c, r, w = big / 2, big * 0.30, max(2, big // 18)
    top, mid, low = c - r, c - r / 2, c + r / 2
    left, right, bottom = c - r * 0.87, c + r * 0.87, c + r
    d.line([(c, top), (right, mid), (right, low), (c, bottom), (left, low), (left, mid), (c, top)], fill=WHITE, width=w, joint="curve")
    d.line([(left, mid), (c, c), (right, mid)], fill=WHITE, width=w, joint="curve")
    d.line([(c, c), (c, bottom)], fill=WHITE, width=w)
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    icon = draw(256)
    icon.save(UI / "icon.png")
    icon.save(UI / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
    print("wrote", UI / "icon.png", "and icon.ico")
