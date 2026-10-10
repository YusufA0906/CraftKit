"""The live web map (BlueMap): whether it is installed and set up, and where its page is."""
import re
from pathlib import Path

PROJECT = "bluemap"                                     # its name on Modrinth


def _conf_dir(server):
    root = Path(server["path"])
    return root / "plugins" / "BlueMap" if server.get("engine") == "paper" else root / "config" / "bluemap"


def status(server, installed):
    """{installed, configured (its settings exist), accepted (may download what it needs), port, url}."""
    d = _conf_dir(server)
    core, web = d / "core.conf", d / "webserver.conf"
    accepted, port = False, 8100
    if core.is_file():
        accepted = bool(re.search(r"^\s*accept-download\s*:\s*true", core.read_text(encoding="utf-8", errors="replace"), re.M))
    if web.is_file():
        m = re.search(r"^\s*port\s*:\s*(\d+)", web.read_text(encoding="utf-8", errors="replace"), re.M)
        port = int(m.group(1)) if m else port
    return {"installed": installed, "configured": core.is_file(), "accepted": accepted, "port": port, "url": f"http://localhost:{port}/"}


def accept(server):
    """Record the owner's agreement that BlueMap may download Minecraft's client files (covered by Mojang's EULA)."""
    core = _conf_dir(server) / "core.conf"
    text = core.read_text(encoding="utf-8", errors="replace")
    new, n = re.subn(r"^(\s*accept-download\s*:\s*)false", r"\1true", text, flags=re.M)
    if n:
        core.write_text(new, encoding="utf-8")
    return bool(n) or "accept-download: true" in text
