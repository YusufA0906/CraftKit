"""Worlds: what a server folder holds, which one is loaded, and each world's rules and spawn point.

A world is a folder with a level.dat. Paper keeps the Nether and the End in <world>_nether and <world>_the_end;
those are listed as part of their world, not as worlds of their own.

Command line (from the CraftKit folder):
    python -m craftkit.worlds <server folder>
"""
import argparse
import json
import re
import shutil
import zipfile
from pathlib import Path

from . import backups, files, net, paths, props

SIDES = ("_nether", "_the_end")
# game rules worth a friendly name (old camelCase and new snake_case spellings share one label)
RULE_LABELS = {
    "pvp": "Players can hurt each other", "keepinventory": "Keep items after dying", "mobgriefing": "Mobs can change blocks (creepers, endermen)",
    "doweathercycle": "Weather changes", "advanceweather": "Weather changes", "dodaylightcycle": "Day and night pass", "advancetime": "Day and night pass",
    "domobspawning": "Mobs spawn", "spawnmobs": "Mobs spawn", "dofiretick": "Fire spreads", "firespreadradiusaroundplayer": "Fire spread radius around players",
    "falldamage": "Fall damage", "naturalregeneration": "Health regenerates by itself", "naturalhealthregeneration": "Health regenerates by itself",
    "doinsomnia": "Phantoms spawn", "spawnphantoms": "Phantoms spawn", "showdeathmessages": "Show death messages", "announceadvancements": "Announce advancements",
    "showadvancementmessages": "Announce advancements", "playerssleepingpercentage": "Players who must sleep to skip the night (%)",
    "randomtickspeed": "Random tick speed (crop growth)", "spawnradius": "Spawn area radius", "respawnradius": "Spawn area radius",
    "doimmediaterespawn": "Respawn without the death screen", "immediaterespawn": "Respawn without the death screen",
    "commandblockoutput": "Command blocks write to chat", "maxentitycramming": "Entities that can share a block",
}
FIRST = ["pvp", "keepinventory", "doweathercycle", "advanceweather", "dodaylightcycle", "advancetime", "mobgriefing", "domobspawning", "spawnmobs"]


def _key(rule):
    return rule.split(":")[-1].replace("_", "").lower()


def _level(world):
    import nbtlib
    return nbtlib.load(Path(world) / "level.dat")


def _rules_tag(data):
    """The game rules compound of a level.dat (it was renamed in 1.21.11), or None."""
    return data.get("game_rules") if "game_rules" in data else data.get("GameRules")


def _rule_value(v):
    """(kind, value) of a stored rule: old files hold strings, new ones bytes and ints."""
    from nbtlib import Byte, String
    if isinstance(v, Byte):
        return "bool", bool(v)
    if isinstance(v, String):
        return ("bool", str(v) == "true") if str(v) in ("true", "false") else ("int", int(v) if re.fullmatch(r"-?\d+", str(v)) else str(v))
    return "int", int(v)


def describe(world):
    """One world: rules, spawn point, seed and the Minecraft version that last opened it."""
    world = Path(world)
    out = {"name": world.name, "path": str(world), "title": "", "rules": [], "spawn": None, "seed": "", "version": "", "last_played": 0}
    try:
        data = _level(world)["Data"]
    except Exception:
        return {**out, "broken": True}
    rules = _rules_tag(data) or {}
    for name, v in rules.items():
        kind, value = _rule_value(v)
        out["rules"].append({"rule": str(name), "label": RULE_LABELS.get(_key(str(name)), ""), "kind": kind, "value": value})
    out["rules"].sort(key=lambda r: (FIRST.index(_key(r["rule"])) if _key(r["rule"]) in FIRST else 99, not r["label"], r["label"] or r["rule"]))
    if "spawn" in data and "pos" in data["spawn"]:
        out["spawn"] = [int(x) for x in data["spawn"]["pos"]]
    elif "SpawnX" in data:
        out["spawn"] = [int(data["SpawnX"]), int(data["SpawnY"]), int(data["SpawnZ"])]
    out["seed"] = str(int(data.get("WorldGenSettings", {}).get("seed", data.get("RandomSeed", 0))))
    out["version"] = str(data.get("Version", {}).get("Name", ""))
    out["title"] = str(data.get("LevelName", ""))
    out["last_played"] = int(data.get("LastPlayed", 0)) // 1000
    return out


def listing(folder):
    """{"active": level-name, "worlds": [...]} for a server folder; sizes include each world's Nether and End folders."""
    folder = Path(folder)
    active = props.read(folder).get("level-name") or "world"
    found = backups.worlds(folder)
    names = {w.name for w in found}
    out = []
    for w in found:
        if any(w.name.endswith(s) and w.name[:-len(s)] in names for s in SIDES):
            continue                                      # the Nether or End of another world
        sides = [w.name + s for s in SIDES if w.name + s in names]
        d = describe(w)
        d.update(active=w.name == active, folders=[w.name, *sides], size=sum(files.size(folder / n) for n in [w.name, *sides]))
        out.append(d)
    out.sort(key=lambda w: (not w["active"], w["name"].lower()))
    return {"active": active, "worlds": out, "active_exists": active in names}


def valid_name(name):
    return bool(re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", name or ""))


def set_active(folder, name, seed=None):
    """Make the server load this world next time it starts (a name with no folder yet makes a new world then)."""
    if not valid_name(name):
        raise ValueError("World names use letters, digits, - and _ only")
    changes = {"level-name": name}
    if seed is not None:
        changes["level-seed"] = str(seed)
    props.write(folder, changes)


def delete(folder, name):
    """Back up a world, then move it (with its Nether and End folders) to the Recycle Bin."""
    folder = Path(folder)
    world = next((w for w in listing(folder)["worlds"] if w["name"] == name), None)
    if not world:
        raise ValueError("That world isn't in this server's folder")
    saved = backups.snapshot(folder, f"before-deleting-{name}", lambda *_: None, only=world["folders"])
    for n in world["folders"]:
        files.recycle(folder / n)
    return str(saved) if saved else ""


def edit(folder, name, rules=None, spawn=None):
    """Change a stopped world's game rules and spawn point in its level.dat (a copy of the file is kept beside it)."""
    from nbtlib import Byte, Int, IntArray, String
    world = files.inside(folder, name, "That world")
    level = _level(world)
    data = level["Data"]
    tag = _rules_tag(data)
    for rule, value in (rules or {}).items():
        if tag is None or rule not in tag:
            raise ValueError(f"This world has no rule called {rule}")
        old = tag[rule]
        if isinstance(old, String):
            tag[rule] = String(("true" if value else "false") if isinstance(value, bool) else str(int(value)))
        elif isinstance(old, Byte):
            tag[rule] = Byte(1 if value else 0)
        else:
            tag[rule] = Int(int(value))
    if spawn:
        x, y, z = (int(v) for v in spawn)
        if "spawn" in data and "pos" in data["spawn"]:
            data["spawn"]["pos"] = IntArray([x, y, z])
        else:
            data["SpawnX"], data["SpawnY"], data["SpawnZ"] = Int(x), Int(y), Int(z)
    shutil.copy2(world / "level.dat", world / "level.dat_craftkit_old")
    level.save()
    return describe(world)


# ---------- bringing a world in ----------

def sources(game_folders):
    """Single-player worlds in these game folders' saves: [{name, title, path, version, last_played, size, game}], newest first."""
    out, seen = [], set()
    for game in game_folders:
        saves = Path(game) / "saves"
        if not saves.is_dir() or saves.resolve() in seen:
            continue
        seen.add(saves.resolve())
        for w in backups.worlds(saves):
            d = describe(w)
            out.append({"name": w.name, "title": d["title"] or w.name, "path": str(w), "version": d["version"],
                        "last_played": d["last_played"], "size": files.size(w), "game": str(game), "broken": bool(d.get("broken"))})
    return sorted(out, key=lambda w: -w["last_played"])


def safe_name(text):
    """A world folder name the server accepts, made from any name: "New World (2)" becomes New_World_2."""
    return re.sub(r"[^A-Za-z0-9-]+", "_", str(text or "")).strip("_")[:36] or "world"


def free_name(folder, name):
    """name, or name_2, name_3 ... so that it clashes with no world here nor with one's Nether and End folders."""
    folder, name = Path(folder), safe_name(name)
    if name.endswith(SIDES):                                # would be listed as another world's Nether or End
        name += "_world"
    pick, n = name, 2
    while any((folder / (pick + s)).exists() for s in ("", *SIDES)):
        pick, n = f"{name}_{n}", n + 1
    return pick


def _zip_worlds(z):
    """The worlds in a zip: {folder inside the zip ("" when the zip itself is the world): [its Nether and End folders]}."""
    tops = {n[:-len("level.dat")].rstrip("/") for n in z.namelist() if n == "level.dat" or n.endswith("/level.dat")}
    out = {}
    for t in tops:
        if not any(t.endswith(s) and t[:-len(s)] in tops for s in SIDES):
            out[t] = [t + s for s in SIDES if t and t + s in tops]
    return out


def inspect_source(src):
    """What a folder or zip would bring in: {name, title, version, size, kind}. Raises ValueError when it holds no single world."""
    src = Path(src)
    if src.is_dir():
        if not (src / "level.dat").is_file():
            raise ValueError("That folder isn't a Minecraft world (it has no level.dat)")
        d = describe(src)
        return {"name": safe_name(src.name), "title": d["title"] or src.name, "version": d["version"], "size": files.size(src), "kind": "folder"}
    if not src.is_file() or not zipfile.is_zipfile(src):
        raise ValueError("Pick a world's folder, or a .zip that holds one")
    with zipfile.ZipFile(src) as z:
        found = _zip_worlds(z)
        if not found:
            raise ValueError("That zip doesn't hold a Minecraft world (no level.dat in it)")
        if len(found) > 1:
            raise ValueError("That zip holds several worlds (" + ", ".join(sorted(Path(t).name or "?" for t in found)[:6])
                             + "). Unpack it and import the one you want as a folder.")
        top = next(iter(found))
        mine = [top, *found[top]]
        size = sum(i.file_size for i in z.infolist() if not top or any(i.filename.startswith(m + "/") for m in mine))
        tmp = paths.CACHE / "world-import" / "level.dat"       # level.dat is read from a copy; the zip isn't unpacked yet
        version = title = ""
        try:
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(z.read(f"{top}/level.dat" if top else "level.dat"))
            d = describe(tmp.parent)
            version, title = d["version"], d["title"]
        except Exception:
            pass
        finally:
            tmp.unlink(missing_ok=True)
    return {"name": safe_name(Path(top).name or src.stem), "title": title or Path(top).name or src.stem, "version": version, "size": size, "kind": "zip"}


def newer_than(world_version, server_mc):
    """True when the world was last saved by a newer Minecraft than the server runs, False when not, None when unknown."""
    from . import engines
    try:
        order = engines._order()
    except Exception:
        return None
    if world_version not in order or server_mc not in order:
        return None
    return order[world_version] < order[server_mc]          # the list runs newest first


def import_world(folder, src, name="", log=print, progress=lambda done, total: None, cancelled=lambda: False):
    """Copy a world folder, or unpack a world zip, into the server folder under a free name. Returns that name.
    Nothing already there is touched, and the world is not made active."""
    folder, src = Path(folder), Path(src)
    info = inspect_source(src)
    name = free_name(folder, name or info["name"])
    if info["size"] > files.disk(folder)[0] - 200_000_000:
        raise ValueError("There isn't enough free disk space for that world")
    made = []
    try:
        if info["kind"] == "folder":
            log(f"Copying {src.name} ...")

            def ignore(directory, names):
                if cancelled():
                    raise net.Cancelled()
                return [n for n in names if n == "session.lock"]

            made.append(folder / name)
            shutil.copytree(src, folder / name, ignore=ignore)
        else:
            with zipfile.ZipFile(src) as z:
                top, sides = next(iter(_zip_worlds(z).items()))
                dests = {top: name, **{s: name + s[len(top):] for s in sides}}
                todo = [i for i in z.infolist() if not i.is_dir() and (not top or any(i.filename.startswith(t + "/") for t in dests))]
                log(f"Unpacking {len(todo)} files ...")
                for n in dests.values():
                    made.append(folder / n)
                    (folder / n).mkdir()
                for i, item in enumerate(todo, 1):
                    if cancelled():
                        raise net.Cancelled()
                    t = next((t for t in dests if t and item.filename.startswith(t + "/")), "")
                    rel = item.filename[len(t) + 1:] if t else item.filename
                    if rel.rsplit("/", 1)[-1] != "session.lock":
                        out = files.inside(folder / dests[t], rel, "A file path in the zip")
                        out.parent.mkdir(parents=True, exist_ok=True)
                        with z.open(item) as a, open(out, "wb") as b:
                            shutil.copyfileobj(a, b)
                    if i % 50 == 0 or i == len(todo):
                        progress(i, len(todo))
    except BaseException:
        for d in made:
            shutil.rmtree(d, ignore_errors=True)            # only ever the half-made copy
        raise
    return name


def live_commands(name, active, rules=None, spawn=None):
    """Console commands that make the same changes on a running server. Worlds other than the main one are reached
    through their dimension (Multiverse registers each world as minecraft:<name>)."""
    prefix = "" if name == active else f"execute in minecraft:{name.lower()} run "
    out = []
    for rule, value in (rules or {}).items():
        v = ("true" if value else "false") if isinstance(value, bool) else str(int(value))
        out.append(f"{prefix}gamerule {rule.removeprefix('minecraft:')} {v}")
    if spawn:
        out.append(f"{prefix}setworldspawn {int(spawn[0])} {int(spawn[1])} {int(spawn[2])}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    got = listing(ap.parse_args().folder)
    for w in got["worlds"]:
        w["rules"] = f"{len(w['rules'])} rules"
    print(json.dumps(got, indent=1))


if __name__ == "__main__":
    main()
