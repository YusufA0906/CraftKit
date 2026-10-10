"""Play styles for the new-server wizard: a few answers become an engine, server.properties values and memory.

Nothing here is tied to a Minecraft version: the values are plain server.properties settings, written before the
server first starts. A server keeps the ones it knows and drops the rest; the app reads the file back after the
first start and says which (if any) the server didn't take.

Command line (from the CraftKit folder):
    python -m craftkit.presets
"""
import argparse
import json

from . import props

# id, name, what it is, the engines it can use (first is the default), server.properties values
STYLES = [
    ("survival", "Survival with friends", "The normal game for a small group: gather, build, fight monsters.", ["paper", "vanilla"],
     {"gamemode": "survival", "difficulty": "normal"}),
    ("creative", "Creative building", "Unlimited blocks and flying, with no monsters to interrupt the build.", ["paper", "vanilla"],
     {"gamemode": "creative", "force-gamemode": True, "difficulty": "peaceful", "allow-flight": True}),
    ("hardcore", "Hardcore", "One life each, on the hardest setting. Dying turns a player into a spectator.", ["paper", "vanilla"],
     {"gamemode": "survival", "difficulty": "hard", "hardcore": True}),
    ("peaceful", "Peaceful", "Survival without monsters or fighting between players. Good for young players.", ["paper", "vanilla"],
     {"gamemode": "survival", "difficulty": "peaceful", "pvp": False}),
    ("challenge", "Challenges and Manhunt", "Manhunt, Death Swap, Block Shuffle and the other challenge games from your library. Pick which ones to start with; more can be switched on later on the Challenges page.",
     ["paper"], {"gamemode": "survival", "difficulty": "normal", "allow-flight": True}),
    ("modded", "Modded", "For mods or a modpack. Pick the loader your mods are made for; a modpack is easier from the Modpacks page.",
     ["fabric", "neoforge", "forge"], {"gamemode": "survival", "difficulty": "normal", "allow-flight": True}),
]
# how many play at once: id, label, player limit, memory in MB (plain, modded), view distance, simulation distance
SIZES = [("few", "2 to 5", 8, 3072, 6144, 12, 10), ("some", "6 to 15", 20, 4096, 8192, 10, 8), ("many", "16 or more", 40, 8192, 10240, 8, 6)]
KEEP_FOR_WINDOWS = 4096             # MB left for Windows and the game itself when picking memory


# Plugins the wizard offers for a Paper server: (Modrinth project, name, what it is for). None is picked for you.
STARTERS = [
    ("luckperms", "LuckPerms", "Ranks and permissions: who may use which command."),
    ("essentialsx", "EssentialsX", "The everyday commands: /home, /spawn, /tpa, /warp, kits."),
    ("chunky", "Chunky", "Generates the world ahead of time, so exploring doesn't lag."),
    ("worldedit", "WorldEdit", "Building tools: copy, paste, fill and shape large areas."),
    ("coreprotect", "CoreProtect", "Records who placed or broke what, and can undo griefing."),
    ("simple-voice-chat", "Simple Voice Chat", "Voice chat by distance. Players need the mod in their game too."),
    ("viaversion", "ViaVersion", "Lets players with a newer game version join."),
]


def options():
    """The choices the wizard shows."""
    return {"styles": [{"id": i, "name": n, "about": a, "engines": e} for i, n, a, e, _ in STYLES],
            "sizes": [{"id": s[0], "label": s[1]} for s in SIZES],
            "starters": [{"id": i, "name": n, "about": a} for i, n, a in STARTERS]}


def build(style, size, ram_total, engine="", friends_only=True):
    """What a wizard's answers come to: {"engine", "props", "ram_min", "ram_max", "summary": [{label, value}]}."""
    found = next((s for s in STYLES if s[0] == style), None)
    sz = next((s for s in SIZES if s[0] == size), None)
    if not found or not sz:
        raise ValueError("Pick a play style and how many will play.")
    _, name, _, engines, values = found
    engine = engine if engine in engines else engines[0]
    want = sz[4] if style == "modded" else sz[3]
    ram = max(1024, min(want, max(2048, int(ram_total) - KEEP_FOR_WINDOWS)) // 512 * 512)
    p = {**values, "max-players": sz[2], "view-distance": sz[5], "simulation-distance": sz[6], "spawn-protection": 0,
         "white-list": bool(friends_only), "enforce-whitelist": bool(friends_only)}
    labels = {k: label for _, rows in props.FIELDS for k, label, *_ in rows}
    show = lambda v: ("on" if v else "off") if isinstance(v, bool) else str(v)
    summary = [{"label": "Memory", "value": f"{ram / 1024:g} GB" + ("" if ram >= want else " (less than ideal: this PC has little to spare)")}]
    summary += [{"label": labels.get(k, k), "value": show(v)} for k, v in p.items() if k != "enforce-whitelist"]
    return {"engine": engine, "props": p, "ram_min": min(1024, ram), "ram_max": ram, "summary": summary, "style": name}


def dropped(wanted, now):
    """The settings a server didn't keep after its first start: [{key, wanted, now}] (now is "" when it dropped the key)."""
    out = []
    for k, v in wanted.items():
        text = props._text(v)
        if now.get(k, "").lower() != text.lower():
            out.append({"key": k, "wanted": text, "now": now.get(k, "")})
    return out


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    for s in STYLES:
        for z in SIZES:
            print(json.dumps({k: v for k, v in build(s[0], z[0], 16384).items() if k != "summary"}))


if __name__ == "__main__":
    main()
