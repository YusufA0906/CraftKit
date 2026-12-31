"""Make old plugin jars run on a new Minecraft version without their source code, by exact, small changes.

Most old plugins need nothing: Paper translates renamed names (potion effects, particles, enchantments, entity types,
attributes) for plugins built against an old API by itself. What it can't translate is fixed here, per jar:

    text    a line of a text file in the jar (blocks.txt, plugin.yml)
    consts  a whole text constant of a compiled class: a name, or the name of a class or method that moved
    lines   one line of a multi-line text constant (a list of item names kept as one string)
    bytes   an exact run of code bytes, swapped for another of the same length
    compass start automatic tracking and retain manual compass updates
    commands inherit tab completion for known plugin and command classes

Apart from those, a class is byte-for-byte what it was. A fix whose target isn't found changes nothing, so a jar
that is already new, or a different build under the same name, passes through untouched.

Command line (from the CraftKit folder):
    python -m craftkit.jarpatch <jar or folder of jars> <folder for the patched copies>
"""
import argparse
import re
import struct
import zipfile
from pathlib import Path

# Found by loading each plugin on Paper 26.3 and checking every API call it makes against that server's API.
FIXES = {
    "ManHunt": {"compass": ("georgenotfound/manhunt/ManHunt.class", "2c2db900400100b900440200", "2a2ab900040300")},
    "AssassinHunt": {"compass": ("georgenotfound/assassinhunt/AssassinHunt.class", "2c2db900520100b900560200", "2a2ab900060300")},
    "UltimateTag": {"compass": ("me/yusufali/ultimateTag/UltimateTag.class", "2c1904b900ef0100b900f30200", "2a2ab9001e0300")},
    # two block and item names changed: GRASS_PATH (1.17) and SCUTE (1.20.5)
    "BlockShuffle": {"text": {"blocks.txt": {"GRASS_PATH": "DIRT_PATH"}}},
    "RandomBlockLook": {"text": {"blocks.txt": {"GRASS_PATH": "DIRT_PATH"}}},
    "ItemDropRandomizer": {"lines": {"SCUTE": "TURTLE_SCUTE"}},
    # the event moved from Spigot's package to Bukkit's own in 1.20.5
    "MinecraftButOnTop": {"consts": {"org/spigotmc/event/entity/EntityDismountEvent": "org/bukkit/event/entity/EntityDismountEvent",
                                     "Lorg/spigotmc/event/entity/EntityDismountEvent;": "Lorg/bukkit/event/entity/EntityDismountEvent;",
                                     "(Lorg/spigotmc/event/entity/EntityDismountEvent;)V": "(Lorg/bukkit/event/entity/EntityDismountEvent;)V"}},
    # the server no longer keeps its copy of commons-io under its own package name
    "WorldChanger": {"consts": {"org/bukkit/craftbukkit/libs/org/apache/commons/io/FileUtils": "org/apache/commons/io/FileUtils"}},
    # Neither uses ProtocolLib itself; LibsDisguises did, and no longer does. LibsDisguises dropped setShowName(boolean);
    # both call it with false, so the call goes to another on/off setter whose "off" is already the default.
    "EnderdragonBattle": {"text": {"plugin.yml": {"depend: [LibsDisguises, ProtocolLib]": "depend: [LibsDisguises]"}},
                          "consts": {"setShowName": "setKeepDisguiseOnPlayerDeath"}},
    # also: a sheep disguise's colour now comes back as a DyeColor directly, so the conversion call after it is taken
    # out (its three bytes become "do nothing") and the first call's return type is renamed to match
    "WorldContoller": {"text": {"plugin.yml": {"depend: [LibsDisguises, ProtocolLib]": "depend: [LibsDisguises]"}},
                       "compass": ("georgenotfound/supermobs/SuperMobs.class", "2c2db900cd0100b901340200", "2ab80012b900130300"),
                       "bytes": {"georgenotfound/supermobs/SuperMobs.class": [("b60187b60188", "b60187000000")]},
                       "consts": {"setShowName": "setKeepDisguiseOnPlayerDeath",
                                  "()Lme/libraryaddict/disguise/disguisetypes/AnimalColor;": "()Lorg/bukkit/DyeColor;"}},
}
NEEDS_MC = (1, 20, 5)               # the patched jars use names that exist from this Minecraft version on


def plugin_name(jar):
    """The name in a jar's plugin.yml, or "" when it isn't a plugin."""
    try:
        with zipfile.ZipFile(jar) as z:
            m = re.search(r"(?m)^name:\s*['\"]?([\w.\- ]+?)['\"]?\s*$", z.read("plugin.yml").decode("utf-8", "replace"))
            return m.group(1).strip() if m else ""
    except (KeyError, OSError, zipfile.BadZipFile):
        return ""


def _constants(data):
    """Return text constants with offsets, and the end of the constant pool."""
    n = struct.unpack(">H", data[8:10])[0]
    out, i, at = [], 1, 10
    while i < n:
        t = data[at]
        if t == 1:
            ln = struct.unpack(">H", data[at + 1:at + 3])[0]
            out.append((at, data[at + 3:at + 3 + ln]))
            at += 3 + ln
        elif t in (3, 4):
            at += 5
        elif t in (5, 6):
            at += 9
            i += 1                                          # longs and doubles take two slots
        elif t in (7, 8, 16, 19, 20):
            at += 3
        elif t in (9, 10, 11, 12, 17, 18):
            at += 5
        elif t == 15:
            at += 4
        else:
            raise ValueError(f"unknown constant type {t}")
        i += 1
    return out, at


COMPASS = "craftkit/TrackingCompass"

# Limit superclass changes to inspected builds. Keep the original command
# executors and permissions, including the separate executor in WorldChanger.
COMMAND_CLASSES = {
    name: f"georgenotfound/{name.lower()}/{name}.class"
    for name in ("AssassinHunt", "BlockShuffle", "DeathSwap", "DropMultiplier", "EnderdragonBattle",
                 "GravityBlocks", "GravityFlipper", "LavaRain", "ManHunt", "MinecraftAlwaysFlying",
                 "MinecraftBlackhole", "MinecraftButOnTop", "MinecraftForcefield", "NetherOnly",
                 "RandomBlockLook", "SiameseTrios", "WorldChanger")
}
COMMAND_CLASSES.update({
    "UltimateTag": "me/yusufali/ultimateTag/UltimateTag.class",
    "WorldContoller": "georgenotfound/worldcontroller/WorldContoller.class",
    "Tornados": "dev/sprock/tornados/commons/command/BukkitCommand.class",
})


def _commands(data, name, archive):
    if name == "Tornados":
        helper = "TornadoCommand"
        swaps = {"org/bukkit/command/Command": "craftkit/TornadoCommand"}
        if b"tabComplete" not in data:
            return data, None
    else:
        helper = "ChallengeCommands"
        swaps = {"org/bukkit/plugin/java/JavaPlugin": "craftkit/ChallengeCommands",
                 "onEnable": "enableChallenge"}
        if b"onTabComplete" in data or b"setTabCompleter" in data:
            return data, None
    if f"craftkit/{helper}.class" in archive.namelist():
        return data, None
    changed, count = _patch_class(data, swaps, None)
    return (changed, helper) if count == len(swaps) else (data, None)


def _redirect(data, old, prefix, method, descriptor):
    """Replace a five-byte invokeinterface with invokestatic and two NOPs, preserving branch offsets."""
    _, end = _constants(data)
    if data.count(old, end) != 1:
        return data

    def utf8(value):
        return struct.pack(">BH", 1, len(value)) + value

    n = struct.unpack_from(">H", data, 8)[0]
    extra = (utf8(COMPASS.encode()) + struct.pack(">BH", 7, n) + utf8(method)
             + utf8(descriptor) + struct.pack(">BHH", 12, n + 2, n + 3)
             + struct.pack(">BHH", 10, n + 1, n + 4))
    new = prefix + struct.pack(">BHH", 0xb8, n + 5, 0)
    return data[:8] + struct.pack(">H", n + 6) + data[10:end] + extra + data[end:].replace(old, new)


def _patch_compass(data, pattern, registration):
    # Accept the original build and the earlier click-only patch.
    if b"setCompassTarget" not in data or b"registerEvents" not in data:
        return data
    original = data
    if COMPASS.encode() not in data:
        old = bytes.fromhex(pattern)
        # Load event (local 1) instead of player (2), keeping target.getLocation().
        data = _redirect(data, old, b"\x2b" + old[1:-5], b"point",
                         b"(Lorg/bukkit/event/player/PlayerInteractEvent;Lorg/bukkit/Location;)V")
        if data == original:
            return original
    old = bytes.fromhex(registration)
    patched = _redirect(data, old, old[:-5], b"register",
                        b"(Lorg/bukkit/plugin/PluginManager;Lorg/bukkit/event/Listener;Lorg/bukkit/plugin/Plugin;)V")
    return original if patched == data else patched


def _patch_class(data, swaps, lines):
    """The class with some text constants replaced. Returns (new bytes, how many were replaced)."""
    out, last, count = bytearray(), 0, 0
    for at, raw in _constants(data)[0]:
        text = raw.decode("utf-8", "replace")
        new = swaps.get(text)
        if new is None and lines and "\n" in text:
            changed = "\n".join(lines.get(x, x) for x in text.split("\n"))
            new = changed if changed != text else None
        if new is None:
            continue
        nb = new.encode("utf-8")
        out += data[last:at] + b"\x01" + struct.pack(">H", len(nb)) + nb
        last = at + 3 + len(raw)
        count += 1
    return bytes(out + data[last:]), count


def patch(src, dest, fix=None):
    """Copy a jar to dest with its fix applied (the one for its plugin name unless given). Returns what was changed,
    as a list of lines; an empty list means the copy is identical."""
    name = plugin_name(src) if fix is None else None
    fix = FIXES.get(name, {}) if fix is None else fix
    command_class = COMMAND_CLASSES.get(name)
    report = []
    part = Path(dest).with_name(Path(dest).name + ".part")
    try:
        with zipfile.ZipFile(src) as zin, zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zout:
            compass_class, pattern, registration = fix.get("compass", (None, None, None))
            patched = None
            if compass_class in zin.namelist():
                original = zin.read(compass_class)
                patched = _patch_compass(original, pattern, registration)
                if patched != original:
                    zout.write(Path(__file__).with_name("TrackingCompass.class"), COMPASS + ".class")
                    report.append(f"{compass_class}: automatic compass tracking")
                else:
                    patched = None
            for item in zin.infolist():
                if patched and item.filename == COMPASS + ".class":
                    continue
                data = patched if patched and item.filename == compass_class else zin.read(item.filename)
                if item.filename in fix.get("text", {}):
                    text = data.decode("utf-8")
                    for old, new in fix["text"][item.filename].items():
                        text, n = re.subn(rf"(?m)^{re.escape(old)}(?=\r?$)", new, text)
                        if n:
                            report.append(f"{item.filename}: {old} -> {new}")
                    data = text.encode("utf-8")
                elif item.filename.endswith(".class") and (fix.get("consts") or fix.get("lines") or fix.get("bytes")):
                    for old, new in fix.get("bytes", {}).get(item.filename, []):
                        old, new = bytes.fromhex(old), bytes.fromhex(new)
                        if data.count(old) == 1 and len(old) == len(new):
                            data = data.replace(old, new)
                            report.append(f"{item.filename}: {len(old)} bytes of code")
                    data, n = _patch_class(data, fix.get("consts", {}), fix.get("lines"))
                    if n:
                        report.append(f"{item.filename}: {n} name{'' if n == 1 else 's'}")
                if item.filename == command_class:
                    data, helper = _commands(data, name, zin)
                    if helper:
                        zout.write(Path(__file__).with_name(helper + ".class"), f"craftkit/{helper}.class")
                        report.append(f"{item.filename}: command completion")
                zout.writestr(item, data)
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dest")
    a = ap.parse_args()
    src, dest = Path(a.src), Path(a.dest)
    dest.mkdir(parents=True, exist_ok=True)
    for jar in ([src] if src.is_file() else sorted(src.glob("*.jar"))):
        print(jar.name, "->", patch(jar, dest / jar.name) or "unchanged")


if __name__ == "__main__":
    main()
