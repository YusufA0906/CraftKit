"""Player statistics, read from the world's own stats and advancements files (no server needed).

Command line (from the CraftKit folder):
    python -m craftkit.stats <server folder>
"""
import argparse
import json
from pathlib import Path

from . import players

TICKS_PER_HOUR = 72000
_TIME = ("minecraft:play_time", "minecraft:play_one_minute")          # the second is its name before 1.17 (it always counted ticks)


def _top(d, n=5):
    return [[k.split(":")[-1].replace("_", " "), v] for k, v in sorted((d or {}).items(), key=lambda kv: -kv[1])[:n]]


def one(path):
    """The numbers in one player's stats file."""
    try:
        s = json.loads(Path(path).read_text(encoding="utf-8")).get("stats", {})
    except (OSError, ValueError):
        return None
    custom = s.get("minecraft:custom", {})
    ticks = next((custom[k] for k in _TIME if k in custom), 0)
    cm = sum(v for k, v in custom.items() if k.endswith("_one_cm"))
    return {"hours": round(ticks / TICKS_PER_HOUR, 1), "deaths": custom.get("minecraft:deaths", 0),
            "mob_kills": custom.get("minecraft:mob_kills", 0), "player_kills": custom.get("minecraft:player_kills", 0),
            "mined": sum(s.get("minecraft:mined", {}).values()), "placed": sum(v for k, v in s.get("minecraft:used", {}).items()),
            "crafted": sum(s.get("minecraft:crafted", {}).values()), "km": round(cm / 100000, 1), "jumps": custom.get("minecraft:jump", 0),
            "damage_dealt": custom.get("minecraft:damage_dealt", 0) // 10, "damage_taken": custom.get("minecraft:damage_taken", 0) // 10,
            "by": {k[len("minecraft:"):-len("_one_cm")].replace("_", " "): round(v / 100000, 1)
                   for k, v in sorted(custom.items(), key=lambda kv: -kv[1]) if k.endswith("_one_cm") and v >= 10000},
            "top_mined": _top(s.get("minecraft:mined")), "top_killed": _top(s.get("minecraft:killed")),
            "killed_by": _top(s.get("minecraft:killed_by")), "top_used": _top(s.get("minecraft:used"))}


def advancements(path):
    """How many advancements a player has finished (recipes unlocked don't count)."""
    try:
        got = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    return sum(1 for k, v in got.items() if isinstance(v, dict) and v.get("done") and "recipes/" not in k)


def overview(folder):
    """[{uuid, name, ...numbers}] for every player with a stats file in the active world, most played first."""
    world = players.world_folder(folder)
    names = {p["uuid"]: p["name"] for p in players.overview(folder)["players"]}
    out = []
    d = world / "stats"
    for f in d.glob("*.json") if d.is_dir() else []:
        got = one(f)
        if got:
            out.append({"uuid": f.stem, "name": names.get(f.stem, f.stem[:8]), "advancements": advancements(world / "advancements" / f.name), **got})
    return sorted(out, key=lambda p: -p["hours"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    for p in overview(ap.parse_args().folder):
        print(f"{p['name']:18} {p['hours']:>7} h  deaths {p['deaths']:<4} mined {p['mined']:<7} {p['km']} km  adv {p['advancements']}")


if __name__ == "__main__":
    main()
