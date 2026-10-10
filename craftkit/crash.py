"""Why did the server stop? Reads the newest crash report and the console's last lines and names known causes.

Rules only: when nothing matches, the key lines are returned as they are instead of a guess.

Command line (from the CraftKit folder):
    python -m craftkit.crash <server folder> [--engine paper]
"""
import argparse
import re
from pathlib import Path

from . import content

FRESH = 180                         # a crash report older than this (seconds before now) belongs to an earlier crash
# (pattern, title, explanation, page that fixes it). {1} in the text is the pattern's first group.
RULES = [
    (r"UnsupportedClassVersionError|compiled by a more recent version of the Java Runtime|Unsupported Java detected|requires Java (\d+)|requires running the server with Java \d+|class file version \d+",
     "Wrong Java version", "The server was started with a Java version it can't run on. CraftKit picks Java from the server's Minecraft "
     "version, so check that the version shown on the Servers page is the one this server really is.", "servers"),
    (r"FAILED TO BIND TO PORT|Failed to bind to port|Address already in use",
     "The port is already in use", "Another program (often another copy of this server) is using the server's port. Close it, or change the "
     "port on the Properties page.", "props"),
    (r"session\.lock: already locked|already locked \(possibly by other Minecraft instance",
     "The world is open in another server", "Another running server has this world open. Stop that one first.", None),
    (r"OutOfMemoryError|Could not reserve enough space|There is insufficient memory for the Java Runtime|GC overhead limit exceeded",
     "Out of memory", "The server ran out of memory, or asked for more than this PC could give. Change the memory sliders on the Servers page.", "servers"),
    (r"requires (?:any version|version [^,]+?) of (?:mod )?'?([\w\- ]+?)'?,? which is missing",
     "A mod needs {1}", "A mod can't load because {1} isn't installed. Install it on the Mods & Plugins page.", "content"),
    (r"Missing or unsupported mandatory dependencies|Mod \S+ requires (\S+) .* or above",
     "A mod is missing something it needs", "Forge stopped because a mod's required mod is missing or too old. The Mods & Plugins page lists which.", "content"),
    (r"Unknown/missing dependency plugins: \[([^\]]+)\]|UnknownDependencyException: (?:Unknown/missing dependency plugins: )?\[?([\w\-, ]+)",
     "A plugin needs {1}", "A plugin didn't load because {1} isn't installed. Install it on the Mods & Plugins page.", "content"),
    (r"DuplicateModsFoundException|Duplicate mods? found|duplicate mod id",
     "The same mod is installed twice", "Two files hold the same mod. Remove the older one on the Mods & Plugins page.", "content"),
    (r"Incompatible mods? found|Mod resolution encountered an incompatible mod set|is incompatible with|requires version .* of minecraft, but only the wrong version is present",
     "A mod doesn't fit this server", "A mod was made for a different Minecraft version or loader. The Mods & Plugins page marks which.", "content"),
    (r"saved with a newer version|Tried to load a DUMMY|newer version of [Mm]inecraft|Server attempted to load chunk saved with newer version",
     "The world is from a newer Minecraft version", "This world was last opened by a newer version than the server runs now, and can't be opened by an older one. "
     "Switch the server back to that version on the Servers page, or restore an older backup.", "servers"),
    (r"Exception reading .*level\.dat|Failed to load level\.dat|is in the wrong location; relocating|Corrupt(?:ed)? chunk|Region file .* is truncated",
     "Part of the world is damaged", "The server found damaged world files. Restore a backup from before the damage on the Backups page.", "backups"),
    (r"You need to agree to the EULA", "The EULA hasn't been accepted", "Start the server from CraftKit and it will show the EULA to agree to.", None),
    (r"Unable to access jarfile|Error: Could not find or load main class",
     "The server's jar is missing", "The file that starts the server isn't in its folder. Reinstall the engine on the Servers page.", "servers"),
]
_FRAME = re.compile(r"^\s+at ([\w.$]+)\(")
_NOT_MODS = ("java.", "jdk.", "sun.", "javax.", "net.minecraft.", "com.mojang.", "org.bukkit.", "io.papermc.", "org.spigotmc.",
             "net.fabricmc.loader", "net.minecraftforge.fml", "net.neoforged.", "cpw.mods.", "org.apache.", "io.netty.", "com.google.", "it.unimi.", "org.spongepowered.")


def newest_report(folder, since=0):
    """The newest crash report written after `since` (a timestamp), or None."""
    d = Path(folder) / "crash-reports"
    found = sorted(d.glob("crash-*.txt"), key=lambda p: p.stat().st_mtime) if d.is_dir() else []
    return found[-1] if found and found[-1].stat().st_mtime >= since else None


def _blamed(server, lines):
    """Installed mods or plugins whose code appears in the stack trace."""
    kind = content.kind_for(server.get("engine", ""))
    if not kind:
        return []
    frames = [m.group(1).lower() for m in map(_FRAME.match, lines) if m]
    frames = [f for f in frames if not f.startswith(_NOT_MODS)]
    out = []
    for it in content.installed(server, kind):
        key = re.sub(r"[^a-z0-9]", "", (it["id"] or it["name"]).lower())
        if len(key) >= 4 and any(key in f.replace("_", "").replace("-", "") for f in frames) and it["name"] not in out:
            out.append(it["name"])
    return out[:4]


def explain(server, console, since=0):
    """{"causes": [{title, text, fix}], "blamed": [names], "report": path, "lines": [key lines]}."""
    report = newest_report(server["path"], since)
    text = list(console)[-400:]
    if report:
        text += report.read_text(encoding="utf-8", errors="replace").splitlines()[:400]
    joined = "\n".join(text)
    causes = []
    for pattern, title, body, fix in RULES:
        m = re.search(pattern, joined)
        if m:
            what = next((g for g in m.groups() if g), "") if m.groups() else ""
            causes.append({"title": title.replace("{1}", what.strip() or "something"), "text": body.replace("{1}", what.strip() or "it"), "fix": fix})
    blamed = _blamed(server, text)
    key = [l.strip()[:300] for l in text if re.search(r"\b(ERROR|FATAL|SEVERE)\b|Exception|^Caused by:|^Description:", l)]
    return {"causes": causes[:3], "blamed": blamed, "report": str(report) if report else "", "lines": list(dict.fromkeys(key))[-8:]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--engine", default="paper")
    a = ap.parse_args()
    log = Path(a.folder) / "logs" / "latest.log"
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []
    got = explain({"path": a.folder, "engine": a.engine}, lines)
    for c in got["causes"]:
        print(f"* {c['title']}: {c['text']}")
    print("blamed:", got["blamed"], "| report:", got["report"])
    print("\n".join(got["lines"]))


if __name__ == "__main__":
    main()
