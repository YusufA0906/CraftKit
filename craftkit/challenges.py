"""Challenges: a library of game-mode plugins (Manhunt, Death Swap, Block Shuffle and the like) that can be switched
on and off per server.

The jars live in the app's challenges/ folder. They get there with import_folder(), which copies them from wherever
the owner keeps the originals, passing each through jarpatch so that old ones run on a new Minecraft version. The
originals are never changed. On a server, a challenge is simply its jar in plugins/. A few are CraftKit's own: their
source is in challenges-src/ and tools/build_challenges.py builds them straight into challenges/.

What each one is and how it is used comes from CATALOGUE, keyed by the name in the jar's plugin.yml; a jar that isn't
listed still shows up, under its own name.

Command line (from the CraftKit folder):
    python -m craftkit.challenges import <folder of jars>
    python -m craftkit.challenges list
"""
import argparse
import json
import re
import shutil
import zipfile
from pathlib import Path

from . import files, jarpatch, net, paths

HELPERS = {"ProtocolLib", "LibsDisguises", "packetevents"}       # other plugins some challenges lean on, not challenges
LIBSDISGUISES = "https://api.github.com/repos/libraryaddict/LibsDisguises/releases/latest"
# plugin name -> (title, what it is, how to use it, extras)
#   always: it is active whenever it is installed (no start command)     needs: helper plugins it requires
#   warn: something the owner should know before using it
CATALOGUE = {
    "ManHunt": ("Manhunt", "One player runs, the others hunt. Each hunter gets a compass that automatically tracks the nearest runner.",
                "/hunter add <name> · /hunter remove <name>", {}),
    "AssassinHunt": ("Assassin", "Like Manhunt, with an assassin instead of hunters: they kill in one hit, but can't move while the runner is looking at them. Their compass automatically tracks the nearest runner.",
                     "/assassin add <name> · /assassin remove <name>", {}),
    "DeathSwap": ("Death Swap", "Two paired players swap places every few minutes. Set a trap where you stand and hope the other one dies from it.",
                  "/deathswap add <player 1> <player 2> · /deathswap start · /deathswap stop · /deathswap remove <player>", {}),
    "BlockShuffle": ("Block Shuffle", "Every round each player is told a block to find and stand on before the time runs out.",
                     "/blockshuffle start · /blockshuffle stop · /blockshuffle pause", {}),
    "UltimateTag": ("Ultimate Tag", "Paired players take turns hunting each other in timed rounds, with a compass that automatically tracks their opponent.",
                    "/ultimatetag add <player 1> <player 2> · /ultimatetag start <hunter> · /ultimatetag remove <player>", {}),
    "SharedHealth": ("Shared health", "Everyone shares one health and hunger bar: what hurts, heals or feeds one player does the same to all, and one death kills everyone.",
                     "/sharedhealth start · /sharedhealth stop", {}),
    "InventoryShuffle": ("Inventory shuffle", "Every few minutes each player's whole inventory, armour included, goes to another player. Alone, your slots are scrambled instead.",
                         "/invshuffle start [seconds] · /invshuffle now · /invshuffle stop", {}),
    "SiameseTrios": ("Three players, one body", "Three players play as one: one moves, one breaks blocks, one attacks.",
                     "/siamesetrios add <mover> <breaker> <attacker> · /siamesetrios remove <player>", {}),
    "MinecraftButOnTop": ("One on top of the other", "One player rides on another's head for the whole game.",
                          "/butontop add <lower player> <upper player> · /butontop remove <player>", {}),
    "ItemDropRandomizer": ("Random drops", "Everything that is broken or killed drops a random item instead of its own.", "", {"always": True}),
    "DropMultiplier": ("Drop multiplier", "Blocks and mobs drop many times what they normally do.", "/count <amount>", {"always": True}),
    "RandomBlockLook": ("Random block look", "The block you look at turns into a random block.", "/randomblocklook start · /randomblocklook stop", {}),
    "GravityBlocks": ("Gravity blocks", "Blocks around the players fall like sand.", "/gravityblocks start · /gravityblocks stop", {}),
    "GravityFlipper": ("Gravity flipper", "Gravity turns upside down every so often.", "/gravity start · /gravity stop", {}),
    "LavaRain": ("Lava rain", "Lava falls from the sky around the players.", "/lavarain start · /lavarain stop · /lavarain pause", {}),
    "RisingLava": ("Rising lava", "Lava rises one layer at a time from the bottom of the world, around every player. Whoever dies watches the rest; the last one alive wins.",
                   "/risinglava start [seconds per layer] [starting height] · /risinglava pause · /risinglava stop",
                   {"warn": "The lava stays in the world after it is stopped. Use it on a server made for it."}),
    "RuleRoulette": ("Rule roulette", "Every few minutes a new rule is drawn (no jumping, don't touch grass, keep moving and more). Breaking it costs two hearts.",
                     "/roulette start [minutes] · /roulette skip · /roulette stop", {}),
    "MinecraftAlwaysFlying": ("Always flying", "Players are kept in the air, gliding, the whole time.", "/alwaysflying (switches it on and off)", {}),
    "MinecraftForcefield": ("Forcefield", "Each player has a forcefield around them.", "/forcefield start · /forcefield stop", {}),
    "MinecraftBlackhole": ("Black hole", "A black hole that grows and swallows the world around it.",
                           "/blackhole start [size] (where you are looking) · /blackhole stop · /blackhole stopworld", {}),
    "SpeedsterMinecraft": ("Speedster", "Players keep getting faster.", "/speed start · /speed stop · /speed pause", {}),
    "Tornados": ("Tornados", "Tornados that pull up blocks and mobs, and can chase a player.",
                 "/tornado spawn · /tornado spawnFollower · /tornado stop · /tornado speed [amount]", {}),
    "ZombieApocalypse": ("Zombie apocalypse", "Zombies come in special kinds (fast, strong, jumping, exploding and more).", "", {"always": True}),
    "WorldChanger": ("World changer", "Makes a set of worlds and moves everyone to the next one every so often.",
                     "/worldchanger generate <how many> · /worldchanger start · /worldchanger stop · /worldchanger clearworlds",
                     {"warn": "It makes its own extra worlds in the server's folder (worldchanger_...), and clearworlds deletes those."}),
    "NetherOnly": ("Nether only", "A speedrun where the overworld is the Nether, with a timer.", "/reset",
                   {"warn": "Its /reset command deletes the server's worlds and makes new ones. Only use it on a server made for it."}),
    "EnderdragonBattle": ("Ender Dragon battle", "One player becomes the Ender Dragon and fights the others, who get a slayer kit.",
                          "/enderdragonbattle set <player> · /enderdragonbattle remove <player> · /enderdragonbattle kit · /enderdragonbattle toggleglow",
                          {"needs": ["LibsDisguises"]}),
    "WorldContoller": ("World controller", "One player controls the world against the others: turning into mobs, changing the time, throwing things at them. Their compass automatically tracks the nearest non-controller.",
                       "/controller add <name> · /controller remove <name> · /controller toggleglow", {"needs": ["LibsDisguises"]}),
}


def folder():
    return paths.CHALLENGES


def _api_version(jar):
    try:
        with zipfile.ZipFile(jar) as z:
            m = re.search(r"(?m)^api-version:\s*['\"]?([\d.]+)", z.read("plugin.yml").decode("utf-8", "replace"))
            return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)
    except (KeyError, OSError, zipfile.BadZipFile, ValueError):
        return (0,)


def library():
    """The challenges in the app's library: [{id, file, title, about, how, always, needs, warn, known}], known ones first."""
    out = []
    d = folder()
    for jar in sorted(d.glob("*.jar")) if d.is_dir() else []:
        name = jarpatch.plugin_name(jar)
        if not name or name in HELPERS:
            continue
        title, about, how, more = CATALOGUE.get(name, (name, "", "", {}))
        out.append({"id": name, "file": jar.name, "title": title, "about": about, "how": how, "always": bool(more.get("always")),
                    "needs": list(more.get("needs", [])), "warn": more.get("warn", ""), "known": name in CATALOGUE})
    order = list(CATALOGUE)
    return sorted(out, key=lambda c: (order.index(c["id"]) if c["known"] else len(order), c["title"].lower()))


def import_folder(src, log=lambda text: None):
    """Copy the plugin jars of a folder into the library, patched where an old one needs it. The originals aren't
    touched. Returns {"added": [{name, changes}], "skipped": [{file, why}]}."""
    src, d = Path(src), folder()
    if not src.is_dir():
        raise ValueError("That folder doesn't exist")
    d.mkdir(parents=True, exist_ok=True)
    best, skipped = {}, []
    for jar in sorted(src.glob("*.jar")):
        name = jarpatch.plugin_name(jar)
        if not name:
            skipped.append({"file": jar.name, "why": "not a plugin (no plugin.yml in it)"})
        elif name in HELPERS:
            skipped.append({"file": jar.name, "why": f"it is {name}, a helper plugin and not a challenge"})
        elif name in best and _api_version(best[name]) >= _api_version(jar):
            skipped.append({"file": jar.name, "why": f"another file is a newer build of {name}"})
        else:
            if name in best:
                skipped.append({"file": best[name].name, "why": f"another file is a newer build of {name}"})
            best[name] = jar
    added = []
    for name, jar in sorted(best.items()):
        log(f"Adding {name} ...")
        changes = jarpatch.patch(jar, d / f"{name}.jar")
        added.append({"name": name, "changes": changes})
    return {"added": added, "skipped": skipped}


def installed(server_folder):
    """{plugin name: its jar} for the plugins in a server's plugins folder (switched-off ones included)."""
    d = Path(server_folder) / "plugins"
    out = {}
    for p in sorted(d.iterdir()) if d.is_dir() else []:
        if p.is_file() and p.name.removesuffix(".disabled").lower().endswith(".jar"):
            name = jarpatch.plugin_name(p)
            if name:
                out.setdefault(name, p)
    return out


def status(server_folder):
    """The library with, on each challenge, whether this server has it (on) and which helper plugins are missing."""
    have = installed(server_folder)
    out = library()
    for c in out:
        c["on"] = c["id"] in have and not have[c["id"]].name.endswith(".disabled")
        c["missing"] = [n for n in c["needs"] if n not in have]
    return out


def add(server_folder, name):
    """Put a challenge's jar in the server's plugins folder. Returns the helper plugins it needs that aren't there."""
    c = next((x for x in library() if x["id"] == name), None)
    if not c:
        raise ValueError("That challenge isn't in the library")
    have = installed(server_folder)
    d = Path(server_folder) / "plugins"
    d.mkdir(parents=True, exist_ok=True)
    if name in have:
        p = have[name]
        if p.name.endswith(".disabled"):                    # it was switched off on Mods & Plugins: switch it back on
            p.rename(p.with_name(p.name.removesuffix(".disabled")))
    else:
        shutil.copyfile(folder() / c["file"], d / c["file"])
    return [n for n in c["needs"] if n not in have]


def remove(server_folder, name):
    """Take a challenge off a server: its jar goes to the Recycle Bin. Its settings folder, if any, stays."""
    p = installed(server_folder).get(name)
    if p:
        files.recycle(p)


def fetch_libsdisguises(server_folder, log=print, progress=lambda done, total: None, cancelled=lambda: False):
    """Download the current LibsDisguises into the server's plugins folder (from its GitHub releases).
    LibsDisguises downloads one more plugin itself, PacketEvents, the first time the server starts."""
    rel = net.get_json(LIBSDISGUISES, timeout=20)
    asset = next((a for a in rel.get("assets", []) if a["name"].lower().endswith(".jar")), None)
    if not asset:
        raise ValueError("LibsDisguises has no download in its latest release")
    log(f"Downloading LibsDisguises {rel.get('tag_name', '')} ...")
    d = Path(server_folder) / "plugins"
    d.mkdir(parents=True, exist_ok=True)
    return net.download(asset["browser_download_url"], d / "LibsDisguises.jar", progress=progress, cancelled=cancelled)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("import", "list"))
    ap.add_argument("folder", nargs="?")
    a = ap.parse_args()
    print(json.dumps(import_folder(a.folder, print) if a.cmd == "import" else library(), indent=1))


if __name__ == "__main__":
    main()
