"""The servers CraftKit knows about: ones it created and folders that were imported.

The list lives in servers.json beside the app. Removing a server from the list never touches its folder.

Command line (from the CraftKit folder):
    python -m craftkit.servers detect <folder>
    python -m craftkit.servers list
"""
import argparse
import json
import re
import threading
import time
import uuid
import zipfile
from pathlib import Path

from . import files, paths

DEFAULTS = {"ram_min": 1024, "ram_max": 4096, "flags": True, "java": "", "extra_args": ""}
_lock = threading.Lock()


def load():
    try:
        got = json.loads(paths.REGISTRY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = []
    return [{**DEFAULTS, **s} for s in got if isinstance(s, dict) and s.get("id") and s.get("path")]


def _save(servers):
    files.write_atomic(paths.REGISTRY, json.dumps(servers, indent=1))


def get(server_id):
    s = next((s for s in load() if s["id"] == server_id), None)
    if not s:
        raise KeyError("That server isn't in the list any more")
    return s


def add(name, path, engine, mc, build="", launch=None, **more):
    """Add a server to the list (the folder must not be listed already). Returns its record."""
    with _lock:
        servers = load()
        path = str(Path(path).resolve())
        if any(Path(s["path"]) == Path(path) for s in servers):
            raise ValueError("That folder is already in the list")
        s = {**DEFAULTS, "id": uuid.uuid4().hex[:8], "name": name.strip() or Path(path).name, "path": path,
             "engine": engine, "mc": mc, "build": build, "launch": launch or {}, "added": int(time.time()), **more}
        _save(servers + [s])
    return s


def update(server_id, **changes):
    with _lock:
        servers = load()
        s = next((s for s in servers if s["id"] == server_id), None)
        if not s:
            raise KeyError("That server isn't in the list any more")
        s.update(changes)
        _save(servers)
    return s


def remove(server_id):
    """Forget a server. Its folder stays exactly as it is."""
    with _lock:
        _save([s for s in load() if s["id"] != server_id])


def merge(incoming, ram_total):
    """Add the servers of an imported list whose folders exist here and aren't listed yet. The ones already listed are
    left exactly as they are. Returns (names added, [name and path of each whose folder is missing])."""
    added, missing = [], []
    with _lock:
        servers = load()
        have = {str(Path(s["path"]).resolve()).casefold() for s in servers}
        ids = {s["id"] for s in servers}
        for s in incoming:
            path = Path(str(s.get("path") or ""))
            if not path.is_absolute():
                continue
            if str(path.resolve()).casefold() in have:
                continue
            if not path.is_dir():
                missing.append(f"{s.get('name') or path.name} ({path})")
                continue
            s = {**DEFAULTS, **{k: v for k, v in s.items() if k != "wizard"}, "path": str(path.resolve())}
            if not s.get("id") or s["id"] in ids:
                s["id"] = uuid.uuid4().hex[:8]
            s["name"] = str(s.get("name") or path.name)
            if s.get("java") and not Path(str(s["java"])).is_file():       # a Java that isn't on this PC
                s["java"] = ""
            if s.get("backup_copy_to") and not Path(str(s["backup_copy_to"])).is_dir():
                s["backup_copy_to"] = ""
            try:
                s["ram_max"] = max(512, min(int(s["ram_max"]), int(ram_total)))
                s["ram_min"] = max(512, min(int(s["ram_min"]), s["ram_max"]))
            except (TypeError, ValueError):
                s["ram_min"], s["ram_max"] = DEFAULTS["ram_min"], DEFAULTS["ram_max"]
            servers.append(s)
            ids.add(s["id"])
            have.add(str(path.resolve()).casefold())
            added.append(s["name"])
        if added:
            _save(servers)
    return added, missing


def free_folder(base, name):
    """A folder under base named after the server that doesn't exist yet."""
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .") or "server"
    p, n = Path(base) / stem, 2
    while p.exists():
        p, n = Path(base) / f"{stem} ({n})", n + 1
    return p


def _jar_version(jar):
    """The Minecraft version a server jar says it is (version.json inside it), or ""."""
    try:
        with zipfile.ZipFile(jar) as z:
            if "version.json" in z.namelist():
                return str(json.loads(z.read("version.json")).get("id", "")).split(" ")[0]
    except (OSError, ValueError, zipfile.BadZipFile):
        pass
    return ""


def detect(folder):
    """Work out what kind of server a folder holds: {"engine", "mc", "build", "launch", "jars", "notes"}.

    engine is "" when it can't tell; jars lists the folder's jars so the owner can pick the one that starts it.
    """
    folder = Path(folder)
    jars = sorted(p.name for p in folder.glob("*.jar"))
    out = {"engine": "", "mc": "", "build": "", "launch": {}, "jars": jars, "notes": []}
    neo = folder / "libraries" / "net" / "neoforged" / "neoforge"
    if neo.is_dir():
        from . import engines
        made = sorted(d.name for d in neo.iterdir() if (d / "win_args.txt").exists())
        if made:
            build = made[-1]
            try:
                mc = next((mc for mc, builds in engines._neoforge().items() if build in builds), "")
            except Exception:                            # offline with no cached list: the owner picks the version
                mc = ""
            out.update(engine="neoforge", mc=mc, build=build,
                       launch={"args": (Path("libraries/net/neoforged/neoforge") / build / "win_args.txt").as_posix()})
            return out
    forge = folder / "libraries" / "net" / "minecraftforge" / "forge"
    builds = sorted((d.name for d in forge.iterdir() if d.is_dir()), reverse=True) if forge.is_dir() else []
    old_forge = [j for j in jars if re.match(r"forge-[\d.]+-[\d.]+.*\.jar$", j) and "installer" not in j]
    if builds or old_forge:
        full = builds[0] if builds else re.match(r"forge-(.+?)(-universal|-shim)?\.jar$", old_forge[0]).group(1)
        mc, _, build = full.partition("-")
        out.update(engine="forge", mc=mc, build=build)
        args = Path("libraries/net/minecraftforge/forge") / full / "win_args.txt"
        if (folder / args).exists():
            out["launch"] = {"args": args.as_posix()}
        elif old_forge:
            out["launch"] = {"jar": old_forge[0]}
        return out
    fabric = [j for j in jars if j.startswith("fabric-server")]
    if fabric or (folder / ".fabric").is_dir():
        m = fabric and re.search(r"mc\.(.+?)-loader\.(.+?)-launcher", fabric[0])
        mc, build = (m.group(1), m.group(2)) if m else ("", "")
        if not mc:
            inner = sorted((folder / ".fabric" / "server").glob("*-server.jar")) if (folder / ".fabric").is_dir() else []
            mc = inner[-1].name.removesuffix("-server.jar") if inner else ""
        out.update(engine="fabric", mc=mc, build=build, launch={"jar": fabric[0]} if fabric else {})
        if not fabric:
            out["notes"].append("The Fabric launcher jar is missing; pick the jar that starts the server.")
        return out
    for j in jars:
        m = re.match(r"(paper|purpur|folia|spigot|craftbukkit)-([\w.]+?)(?:-(\d+))?\.jar$", j, re.I)
        if m:
            kind = m.group(1).lower()
            out.update(engine="paper", mc=m.group(2) or _jar_version(folder / j), build=m.group(3) or "", launch={"jar": j})
            if kind != "paper":
                out["notes"].append(f"This is a {kind.capitalize()} server; CraftKit treats it like Paper (plugins).")
            return out
    for j in jars:
        mc = _jar_version(folder / j)
        if mc:
            paperish = (folder / "plugins").is_dir() or (folder / "bukkit.yml").exists()
            out.update(engine="paper" if paperish else "vanilla", mc=mc, launch={"jar": j})
            return out
    if not jars:
        out["notes"].append("There is no server jar in that folder.")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("detect", "list"))
    ap.add_argument("folder", nargs="?")
    a = ap.parse_args()
    print(json.dumps(detect(a.folder) if a.cmd == "detect" else load(), indent=1))


if __name__ == "__main__":
    main()
