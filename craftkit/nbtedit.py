"""Offline player data: read and change a player's inventory, ender chest and position.

Works on <world>/playerdata/<uuid>.dat. A copy of the file is kept in the server's backups folder before every
save, and nothing is written while that player is online (the server would overwrite it when they leave).

Command line (from the CraftKit folder):
    python -m craftkit.nbtedit <server folder> <uuid>
"""
import argparse
import json
import shutil
import time
from pathlib import Path

from . import players

NEW_ITEMS = 3837                    # data version of 1.20.5: item stacks changed from Count/tag to count/components
DIMENSIONS = ["minecraft:overworld", "minecraft:the_nether", "minecraft:the_end"]
# inventory slot numbers: 0-8 hotbar, 9-35 main; armour and off hand use these numbers before 1.21.5
ARMOUR = {100: "Boots", 101: "Leggings", 102: "Chestplate", 103: "Helmet", -106: "Off hand"}


def _file(folder, uid):
    f = players.world_folder(folder) / "playerdata" / f"{uid}.dat"
    if not f.is_file():
        raise FileNotFoundError("That player has no saved data on this server yet")
    return f


def _item(tag):
    count = tag.get("count", tag.get("Count", 1))
    extra = tag.get("components") or tag.get("tag")
    return {"slot": int(tag.get("Slot", 0)), "id": str(tag.get("id", "")), "count": int(count),
            "extra": bool(extra), "summary": _summary(extra) if extra else ""}


def _summary(extra):
    """A short description of an item's enchantments, name and so on (shown, never edited)."""
    names = [str(k).split(":")[-1].replace("_", " ") for k in extra.keys()]
    return ", ".join(names[:6]) + ("…" if len(names) > 6 else "")


def read(folder, uid):
    import nbtlib

    data = nbtlib.load(_file(folder, uid))
    pos = [float(v) for v in data.get("Pos", [0, 0, 0])]
    equip = data.get("equipment") or {}                       # 1.21.5+: armour and off hand live here
    return {"uuid": uid, "data_version": int(data.get("DataVersion", 0)),
            "inventory": sorted((_item(t) for t in data.get("Inventory", [])), key=lambda i: i["slot"]),
            "ender": sorted((_item(t) for t in data.get("EnderItems", [])), key=lambda i: i["slot"]),
            "equipment": {k: {**_item(v), "slot": k} for k, v in equip.items()},
            "pos": [round(v, 2) for v in pos], "dimension": str(data.get("Dimension", DIMENSIONS[0])),
            "health": float(data.get("Health", 20)), "food": int(data.get("foodLevel", 20)),
            "xp_level": int(data.get("XpLevel", 0)), "gamemode": int(data.get("playerGameType", 0))}


def _make_item(nbtlib, slot, item_id, count, new_format):
    from nbtlib import Byte, Compound, Int, String

    item_id = item_id if ":" in item_id else "minecraft:" + item_id
    tag = Compound({"Slot": Byte(slot), "id": String(item_id)})
    tag["count" if new_format else "Count"] = Int(count) if new_format else Byte(count)
    return tag


def save(folder, uid, changes, online=()):
    """Apply changes to a player's file. Returns the fresh read().

    changes: {"inventory": [{slot, id, count}], "ender": [...]} replace those containers (an existing stack that keeps
    its slot and id keeps its enchantments and other data), plus optional "pos" [x, y, z], "dimension", "health",
    "food", "xp_level", "gamemode".
    """
    import nbtlib
    from nbtlib import Double, Float, Int, List, String

    f = _file(folder, uid)
    name = next((p["name"] for p in players.overview(folder)["players"] if p["uuid"] == uid), "")
    if name and name.lower() in {n.lower() for n in online}:
        raise RuntimeError(f"{name} is online. Their data can only be edited while they are off the server.")
    data = nbtlib.load(f)
    new_format = int(data.get("DataVersion", 0)) >= NEW_ITEMS
    for key, tag_name, slots in (("inventory", "Inventory", range(-106, 104)), ("ender", "EnderItems", range(0, 27))):
        if key not in changes:
            continue
        old = {int(t.get("Slot", 0)): t for t in data.get(tag_name, [])}
        out = []
        for it in changes[key]:
            slot, count, item_id = int(it["slot"]), int(it["count"]), str(it["id"]).strip().lower()
            if slot not in slots or not item_id or not 1 <= count <= 99:
                raise ValueError(f"Slot {slot}: an item needs a name and a count from 1 to 99")
            item_id = item_id if ":" in item_id else "minecraft:" + item_id
            keep = old.get(slot)
            if keep is not None and str(keep.get("id")) == item_id:           # same stack: only the count changes
                k = "count" if "count" in keep else "Count"
                keep[k] = type(keep[k])(count)
                out.append(keep)
            else:
                out.append(_make_item(nbtlib, slot, item_id, count, new_format))
        data[tag_name] = List[nbtlib.Compound](sorted(out, key=lambda t: int(t["Slot"])))
    if "pos" in changes:
        x, y, z = (float(v) for v in changes["pos"])
        if not (abs(x) <= 3e7 and abs(z) <= 3e7 and -2048 <= y <= 4096):
            raise ValueError("That position is outside the world")
        data["Pos"] = List[Double]([Double(x), Double(y), Double(z)])
    if changes.get("dimension"):
        data["Dimension"] = String(changes["dimension"])
    if "health" in changes:
        data["Health"] = Float(max(0.0, min(float(changes["health"]), 1024.0)))
    if "food" in changes:
        data["foodLevel"] = Int(max(0, min(int(changes["food"]), 20)))
    if "xp_level" in changes:
        data["XpLevel"] = Int(max(0, int(changes["xp_level"])))
    if "gamemode" in changes and int(changes["gamemode"]) in (0, 1, 2, 3):
        data["playerGameType"] = Int(int(changes["gamemode"]))
    keep_dir = Path(folder) / "backups" / "playerdata"
    keep_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(f, keep_dir / f"{uid}_{time.strftime('%Y-%m-%d_%H-%M-%S')}.dat")
    data.save()
    return read(folder, uid)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("uuid")
    a = ap.parse_args()
    print(json.dumps(read(a.folder, a.uuid), indent=1))


if __name__ == "__main__":
    main()
