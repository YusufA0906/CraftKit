"""How the server looks in players' server lists: its icon and its message (MOTD)."""
import base64
import re
from pathlib import Path

from . import files, props

ICON = "server-icon.png"


def icon_data(folder):
    """The current icon as a data URL for the page ("" when there is none)."""
    p = Path(folder) / ICON
    if not p.is_file():
        return ""
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()


def set_icon(folder, image):
    """Make any picture the server's icon: cropped to a square from the middle and resized to 64 x 64."""
    from PIL import Image

    with Image.open(image) as im:
        im = im.convert("RGBA")
        side = min(im.size)
        left, top = (im.width - side) // 2, (im.height - side) // 2
        im = im.crop((left, top, left + side, top + side)).resize((64, 64), Image.LANCZOS)
        im.save(Path(folder) / ICON, "PNG")
    return icon_data(folder)


def remove_icon(folder):
    files.recycle(Path(folder) / ICON)


def get_motd(folder):
    """The message as typed: Minecraft's section sign for colours, a real line break between the two lines."""
    raw = props.read(folder).get("motd", "A Minecraft Server")
    raw = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), raw)
    return raw.replace("\\n", "\n").replace("\\:", ":").replace("\\=", "=").replace("\\\\", "\\")


def set_motd(folder, text):
    """Save the message the way server.properties wants it (two lines at most, non-ASCII as \\uXXXX)."""
    lines = str(text).replace("\r", "").split("\n")[:2]
    safe = "\\n".join("".join(c if 31 < ord(c) < 127 and c != "\\" else ("\\\\" if c == "\\" else f"\\u{ord(c):04X}") for c in line) for line in lines)
    props.write(folder, {"motd": props.Raw(safe)})
    return get_motd(folder)
