"""Players: the whitelist, operators and bans of a server, and everyone it has seen.

While the server runs, changes are typed into its console (so they take effect at once). While it is stopped,
the JSON files are edited directly.

Command line (from the CraftKit folder):
    python -m craftkit.players <server folder>
"""
import argparse
import hashlib
import json
import re
import time
import uuid
from pathlib import Path

from . import net, props

LISTS = {"whitelist": "whitelist.json", "ops": "ops.json", "banned": "banned-players.json"}
# console commands for a running server: (list, add or remove) -> command
COMMANDS = {("whitelist", True): "whitelist add {name}", ("whitelist", False): "whitelist remove {name}",
            ("ops", True): "op {name}", ("ops", False): "deop {name}",
            ("banned", True): "ban {name} {reason}", ("banned", False): "pardon {name}"}


ACTIONS = ("kick", "gamemode", "tp", "give", "tell")
_ITEM = re.compile(r"[a-z0-9_.:/\-]{1,100}")


def valid_name(name):
    """The name, trimmed. Raises ValueError unless it is up to 16 letters, digits and underscores."""
    name = str(name or "").strip()
    if not name or not all(c.isalnum() or c == "_" for c in name) or len(name) > 16:
        raise ValueError("Player names are up to 16 letters, digits and underscores")
    return name


def _line(text, limit):
    """Free text made safe to type into the console: one line, no control characters."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(text or "")).split())[:limit]


def command(action, name, **a):
    """The console command that does something to an online player.

    kick: reason. gamemode: mode. tp: to (another player's name) or x, y, z. give: item, count. tell: text.
    """
    name = valid_name(name)
    if action == "kick":
        return f"kick {name} {_line(a.get('reason'), 200)}".strip()
    if action == "gamemode":
        if a.get("mode") not in props.GAMEMODES:
            raise ValueError("Pick a game mode")
        return f"gamemode {a['mode']} {name}"
    if action == "tp":
        if a.get("to"):
            return f"tp {name} {valid_name(a['to'])}"
        try:
            x, y, z = (round(float(a[k]), 2) for k in "xyz")
        except (KeyError, TypeError, ValueError):
            raise ValueError("Give a player to go to, or x, y and z")
        if not all(abs(v) <= 30_000_000 for v in (x, y, z)):
            raise ValueError("Those coordinates are outside the world")
        return f"tp {name} {x:g} {y:g} {z:g}"
    if action == "give":
        item = str(a.get("item") or "").strip().lower().replace(" ", "_")
        if not _ITEM.fullmatch(item):
            raise ValueError("Item names look like diamond_sword or minecraft:oak_log")
        try:
            count = int(a.get("count") or 1)
        except (TypeError, ValueError):
            count = 0
        if not 1 <= count <= 6400:
            raise ValueError("Give between 1 and 6400 items")
        return f"give {name} {item} {count}"
    if action == "tell":
        text = _line(a.get("text"), 200)
        if not text:
            raise ValueError("Type a message")
        return f"tell {name} {text}"
    raise ValueError("Unknown action")


def _read(path):
    try:
        got = json.loads(Path(path).read_text(encoding="utf-8"))
        return got if isinstance(got, list) else []
    except (OSError, ValueError):
        return []


def world_folder(folder):
    return Path(folder) / (props.read(folder).get("level-name") or "world")


def overview(folder, online=()):
    """Everything the Players page shows: the three lists, and every player the server knows."""
    folder = Path(folder)
    lists = {k: _read(folder / f) for k, f in LISTS.items()}
    cache = {e["uuid"]: e.get("name", "") for e in _read(folder / "usercache.json") if e.get("uuid")}
    data = world_folder(folder) / "playerdata"
    seen = {}
    if data.is_dir():
        for f in data.glob("*.dat"):
            seen[f.stem] = f.stat().st_mtime
    for entries in lists.values():
        for e in entries:
            if e.get("uuid"):
                cache.setdefault(e["uuid"], e.get("name", ""))
    marks = {k: {e.get("uuid") for e in v} for k, v in lists.items()}
    online = {n.lower() for n in online}
    known = [{"uuid": u, "name": cache.get(u) or u[:8], "named": bool(cache.get(u)), "last_seen": int(seen.get(u, 0)),
              "has_data": u in seen, "online": (cache.get(u) or "").lower() in online,
              **{k: u in marks[k] for k in LISTS}} for u in {*cache, *seen}]
    known.sort(key=lambda p: (not p["online"], -p["last_seen"], p["name"].lower()))
    p = props.read(folder)
    return {"players": known, "banned": lists["banned"], "whitelist_on": p.get("white-list") == "true",
            "online_mode": p.get("online-mode", "true") != "false"}


def find_uuid(folder, name):
    """(uuid, proper name) of a player: from the server's own cache, else Mojang (or the offline-mode formula)."""
    for e in _read(Path(folder) / "usercache.json"):
        if e.get("name", "").lower() == name.lower():
            return e["uuid"], e["name"]
    if props.read(folder).get("online-mode", "true") == "false":
        h = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
        h[6], h[8] = h[6] & 0x0F | 0x30, h[8] & 0x3F | 0x80
        return str(uuid.UUID(bytes=bytes(h))), name
    try:
        got = net.get_json(f"https://api.mojang.com/users/profiles/minecraft/{name}", timeout=10)
    except Exception:
        raise ValueError(f"No Minecraft account is called {name} (or Mojang couldn't be reached)")
    return str(uuid.UUID(got["id"])), got["name"]


def change(folder, which, name, add, reason="", send=None):
    """Add a player to, or take them off, a list. send: the running server's console, or None when it is stopped."""
    name = valid_name(name)
    if send:
        send(COMMANDS[which, add].format(name=name, reason=reason.replace("\n", " ")).strip())
        return
    path = Path(folder) / LISTS[which]
    entries = _read(path)
    if add:
        uid, proper = find_uuid(folder, name)
        if any(e.get("uuid") == uid for e in entries):
            return
        e = {"uuid": uid, "name": proper}
        if which == "ops":
            e.update(level=4, bypassesPlayerLimit=False)
        elif which == "banned":
            e.update(created=time.strftime("%Y-%m-%d %H:%M:%S %z"), source="CraftKit", expires="forever",
                     reason=reason or "Banned by an operator.")
        entries.append(e)
    else:
        entries = [e for e in entries if e.get("name", "").lower() != name.lower()]
    path.write_text(json.dumps(entries, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    print(json.dumps(overview(ap.parse_args().folder), indent=1))


if __name__ == "__main__":
    main()
