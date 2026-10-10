"""Performance presets: well-known settings that trade a little range or realism for a smoother server.

A preset is a list of single settings, each with its reason. The page shows them next to the current values and the
owner ticks what to apply. The files are copied to backups/configs/ first, and the values they had are remembered so
the last change can be undone.

Command line (from the CraftKit folder):
    python -m craftkit.tuning <server folder> medium --engine paper
"""
import argparse
import json
from pathlib import Path

from . import configs, props

PRESETS = {"small": "Up to 5 players", "medium": "Up to 20 players", "large": "More than 20 players", "default": "Back to Minecraft's defaults"}
P, B, S, W = "server.properties", "bukkit.yml", "spigot.yml", "config/paper-world-defaults.yml"
SP = "world-settings.default."
# (file, key, label, why, default, small, medium, large). None = leave it alone in that preset.
SETTINGS = [
    (P, "view-distance", "View distance (chunks)", "How far players see. The biggest single cost: every chunk in range is loaded and sent.", 10, 12, 10, 7),
    (P, "simulation-distance", "Simulation distance (chunks)", "How far from a player mobs, crops and machines keep running. Lower means far fewer things to tick.", 10, 10, 8, 5),
    (P, "network-compression-threshold", "Compress packets larger than (bytes)", "A higher number spends less processor time compressing small packets.", 256, 256, 256, 512),
    (B, "spawn-limits.monsters", "Monsters per player", "Fewer hostile mobs around each player. Mob farms get slower.", 70, 70, 50, 30),
    (B, "spawn-limits.animals", "Animals per player", "Fewer passive animals spawning naturally.", 10, 10, 8, 6),
    (B, "spawn-limits.ambient", "Bats per player", "Bats do nothing useful.", 15, 5, 2, 1),
    (B, "ticks-per.monster-spawns", "Ticks between monster spawn attempts", "Trying to spawn monsters less often saves time every tick.", 1, 1, 2, 4),
    (S, SP + "entity-activation-range.animals", "Animals stay active within (blocks)", "Animals further away than this mostly stand still.", 32, 32, 24, 16),
    (S, SP + "entity-activation-range.monsters", "Monsters stay active within (blocks)", "Monsters further away than this mostly stand still.", 32, 32, 24, 20),
    (S, SP + "entity-activation-range.misc", "Items and other things stay active within (blocks)", "Dropped items and similar entities far from players are ticked less.", 16, 16, 12, 8),
    (S, SP + "mob-spawn-range", "Mobs spawn within (chunks)", "Keeps natural spawns close to players, where they matter.", 8, 8, 6, 4),
    (S, SP + "merge-radius.item", "Dropped items merge within (blocks)", "Nearby stacks of the same item join into one entity.", 0.5, 2.5, 3.5, 4.0),
    (S, SP + "merge-radius.exp", "Experience orbs merge within (blocks)", "Nearby orbs join into one. -1 leaves it to Minecraft.", -1.0, 3.0, 4.0, 6.0),
    (W, "chunks.max-auto-save-chunks-per-tick", "Chunks saved per tick", "Spreads world saving out so it doesn't cause a stutter.", 24, 24, 12, 8),
    (W, "chunks.prevent-moving-into-unloaded-chunks", "Stop players moving into chunks that aren't loaded", "Avoids lag spikes from fast travel (elytra, boats on ice).", False, False, True, True),
    (W, "collisions.max-entity-collisions", "Entities one entity can push at once", "Crowded mob farms and animal pens cost much less.", 8, 8, 4, 2),
    (W, "entities.armor-stands.tick", "Armour stands are ticked", "Off saves time where many armour stands are used as decoration. They stop reacting to water and pistons.", True, True, True, False),
    (W, "hopper.disable-move-event", "Skip the hopper event plugins listen to", "Large hopper systems get much cheaper. Plugins that protect or log hoppers stop seeing them.", False, False, False, True),
    (W, "tick-rates.grass-spread", "Ticks between grass spreading", "Grass spreads a little slower.", 1, 1, 2, 4),
    (W, "tick-rates.container-update", "Ticks between container screen updates", "Open chests refresh a little less often.", 1, 1, 1, 3),
    (W, "misc.redstone-implementation", "Redstone engine", "Alternate Current is a much faster redstone engine. A few exotic contraptions behave differently.", "VANILLA", "VANILLA", "ALTERNATE_CURRENT", "ALTERNATE_CURRENT"),
]
_COL = {"default": 4, "small": 5, "medium": 6, "large": 7}


def _yaml(path):
    import yaml
    try:
        got = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, yaml.YAMLError):
        return {}


def _get(tree, key):
    for part in key.split("."):
        if not isinstance(tree, dict) or part not in tree:
            return None
        tree = tree[part]
    return tree


def _put(tree, key, value):
    parts = key.split(".")
    for part in parts[:-1]:
        tree = tree[part]
    tree[parts[-1]] = value


def _value(text, like):
    """A server.properties string as the type of the preset's value."""
    if isinstance(like, bool):
        return text == "true"
    try:
        return type(like)(text)
    except (TypeError, ValueError):
        return text


def plan(folder, preset, engine="paper"):
    """What a preset would change: [{id, file, key, label, why, now, to, same}]. Settings a file doesn't have are left out."""
    folder = Path(folder)
    current = props.read(folder)
    trees = {f: _yaml(folder / f) for f in (B, S, W)} if engine == "paper" else {}
    rows = []
    for i, row in enumerate(SETTINGS):
        f, key, label, why = row[:4]
        to = row[_COL[preset]]
        if f == P:
            now = _value(current[key], to) if key in current else None
        else:
            now = _get(trees.get(f, {}), key)
        if now is None or to is None:
            continue
        rows.append({"id": i, "file": f, "key": key, "label": label, "why": why, "now": now, "to": to, "same": str(now).lower() == str(to).lower()})
    return rows


def _write(folder, changes):
    """changes: {file: {key: value}}. Returns the values those keys had, in the same shape."""
    import yaml
    folder = Path(folder)
    old = {}
    for f, values in changes.items():
        path = folder / f
        if f == P:                                          # props.write keeps its own copy
            now = props.read(folder)
            old[f] = {k: _value(now[k], v) for k, v in values.items() if k in now}
            props.write(folder, values)
        else:
            configs.keep_copy(folder, path)
            tree = _yaml(path)
            old[f] = {k: _get(tree, k) for k in values}
            for k, v in values.items():
                _put(tree, k, v)
            path.write_text(yaml.safe_dump(tree, sort_keys=False, default_flow_style=False, allow_unicode=True), encoding="utf-8", newline="\n")
    return old


def apply(folder, preset, ids, engine="paper"):
    """Apply the ticked rows of a preset. Remembers the old values for undo()."""
    rows = [r for r in plan(folder, preset, engine) if r["id"] in set(ids) and not r["same"]]
    changes = {}
    for r in rows:
        changes.setdefault(r["file"], {})[r["key"]] = r["to"]
    if not changes:
        return 0
    old = _write(folder, changes)
    undo_file(folder).write_text(json.dumps(old, indent=1), encoding="utf-8")
    return len(rows)


def undo_file(folder):
    d = Path(folder) / "backups" / "configs"
    d.mkdir(parents=True, exist_ok=True)
    return d / "tuning-undo.json"


def undo(folder):
    """Put back the values the last apply() replaced. Returns how many."""
    f = undo_file(folder)
    try:
        old = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    _write(folder, old)
    f.unlink(missing_ok=True)
    return sum(len(v) for v in old.values())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("preset", choices=PRESETS)
    ap.add_argument("--engine", default="paper")
    a = ap.parse_args()
    for r in plan(a.folder, a.preset, a.engine):
        print(f"{'=' if r['same'] else '>'} {r['label']:52} {str(r['now']):>10} -> {r['to']}")


if __name__ == "__main__":
    main()
