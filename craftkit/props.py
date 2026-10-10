"""server.properties: read it, and change values without disturbing the rest of the file.

Command line (from the CraftKit folder):
    python -m craftkit.props <server folder>
    python -m craftkit.props <server folder> max-players=10 pvp=false
"""
import argparse
from pathlib import Path

from . import configs

NAME = "server.properties"
GAMEMODES = ["survival", "creative", "adventure", "spectator"]
DIFFICULTIES = ["peaceful", "easy", "normal", "hard"]
# The settings shown with friendly controls: key, label, help, kind (text | int | bool | pick), default, extras
FIELDS = [
    ("Basics", [
        ("motd", "Server message", "The line players see under the server's name in their list.", "text", "A Minecraft Server", {}),
        ("max-players", "Player limit", "How many can be online at once.", "int", 20, {"min": 1, "max": 500}),
        ("gamemode", "Game mode", "The mode new players start in.", "pick", "survival", {"options": GAMEMODES}),
        ("force-gamemode", "Force the game mode", "Players are put back in the default mode every time they join.", "bool", False, {}),
        ("difficulty", "Difficulty", "", "pick", "easy", {"options": DIFFICULTIES}),
        ("hardcore", "Hardcore", "One life: players become spectators when they die.", "bool", False, {}),
        ("pvp", "Players can hurt each other", "", "bool", True, {}),
    ]),
    ("Who can join", [
        ("white-list", "Whitelist only", "Only players on the whitelist can join.", "bool", False, {}),
        ("enforce-whitelist", "Kick players taken off the whitelist", "", "bool", False, {}),
        ("online-mode", "Check accounts with Mojang", "Leave on. Off lets anyone join under any name, including cracked clients.", "bool", True, {}),
        ("server-port", "Port", "The port players connect to. 25565 is the default and needs no typing.", "int", 25565, {"min": 1, "max": 65535}),
        ("player-idle-timeout", "Kick idle players after (minutes)", "0 never kicks.", "int", 0, {"min": 0, "max": 1440}),
    ]),
    ("World", [
        ("view-distance", "View distance (chunks)", "How far players see. Lower is lighter on the server.", "int", 10, {"min": 3, "max": 32}),
        ("simulation-distance", "Simulation distance (chunks)", "How far from a player mobs, crops and machines keep working.", "int", 10, {"min": 3, "max": 32}),
        ("spawn-protection", "Spawn protection (blocks)", "Only operators can build this close to spawn. 0 switches it off.", "int", 16, {"min": 0, "max": 256}),
        ("allow-nether", "Nether", "", "bool", True, {}),
        ("allow-flight", "Allow flying", "Stops players being kicked for flying, which some mods need.", "bool", False, {}),
        ("spawn-monsters", "Monsters spawn", "", "bool", True, {}),
        ("level-seed", "World seed", "Only used when a new world is made.", "text", "", {}),
        ("generate-structures", "Villages, temples and other structures", "Only affects chunks that haven't been made yet.", "bool", True, {}),
    ]),
    ("Advanced", [
        ("enable-command-block", "Command blocks", "", "bool", False, {}),
        ("max-world-size", "World size limit (blocks from the centre)", "", "int", 29999984, {"min": 1, "max": 29999984}),
        ("max-tick-time", "Stop the server if one tick takes longer than (ms)", "-1 never stops it.", "int", 60000, {"min": -1, "max": 600000}),
        ("enable-status", "Show in the server list", "", "bool", True, {}),
        ("hide-online-players", "Hide who is online from the server list", "", "bool", False, {}),
    ]),
]


def fields():
    """FIELDS as JSON for the page."""
    return [{"group": g, "fields": [{"key": k, "label": label, "help": h, "kind": kind, "default": d, **more}
                                    for k, label, h, kind, d, more in rows]} for g, rows in FIELDS]


def read(folder):
    """{key: value} of the folder's server.properties ({} when the file isn't there yet)."""
    try:
        text = (Path(folder) / NAME).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    out = {}
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith(("#", "!")) and "=" in s:
            k, _, v = s.partition("=")
            out[k.strip()] = v.strip()
    return out


class Raw(str):
    """A value that is already written the way the file wants it (escapes and all)."""


def _text(value):
    if isinstance(value, Raw):
        return str(value)
    return ("true" if value else "false") if isinstance(value, bool) else str(value).replace("\n", "\\n")


def write(folder, changes):
    """Set these keys, keeping every other line (and comment) as it is. Missing keys are added at the end."""
    path = Path(folder) / NAME
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = ["#Minecraft server properties"]
    left = {str(k): _text(v) for k, v in changes.items()}
    for i, line in enumerate(lines):
        s = line.strip()
        if s and not s.startswith(("#", "!")) and "=" in s:
            k = s.partition("=")[0].strip()
            if k in left:
                lines[i] = f"{k}={left.pop(k)}"
    lines += [f"{k}={v}" for k, v in left.items()]
    if path.exists():
        configs.keep_copy(folder, path)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return read(folder)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("set", nargs="*", help="key=value")
    a = ap.parse_args()
    got = write(a.folder, dict(x.split("=", 1) for x in a.set)) if a.set else read(a.folder)
    for k, v in got.items():
        print(f"{k}={v}")


if __name__ == "__main__":
    main()
