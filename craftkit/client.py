"""Single player: install Fabric, Forge or NeoForge into the Minecraft Launcher, as an entry that is ready to play.

The loader's own installer does the installing. CraftKit then adds one entry (a "profile") to the launcher's
launcher_profiles.json that starts that loader, optionally in a game folder of its own (its own mods, saves and
settings). The profiles file is copied to craftkit-backups/ in the launcher folder before every change.

Command line (from the CraftKit folder; --launcher is always given, so a test never lands in the real one):
    python -m craftkit.client install fabric 1.21.4 --launcher D:\\test\\.minecraft --game D:\\test\\game --name Test
    python -m craftkit.client list --launcher D:\\test\\.minecraft
    python -m craftkit.client remove craftkit-1a2b3c4d --launcher D:\\test\\.minecraft
"""
import argparse
import json
import os
import shutil
import time
import uuid
from pathlib import Path

from . import engines, net, paths

LOADERS = {"fabric": "Fabric", "forge": "Forge", "neoforge": "NeoForge"}
PROFILES = "launcher_profiles.json"
BACKUPS = "craftkit-backups"
KEEP_BACKUPS = 20
OURS = "craftkit-"                     # the keys of the launcher entries CraftKit made
LAUNCHERS = {"minecraftlauncher.exe", "minecraft.exe"}


def default_launcher():
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / ".minecraft"


def check_launcher(launcher):
    """"" when the folder is a Minecraft Launcher folder that can be changed now, else what is wrong with it."""
    launcher = Path(launcher)
    if not (launcher / PROFILES).is_file():
        return ("That folder has no launcher_profiles.json. Open the Minecraft Launcher once (it makes the file), "
                "or pick the folder the launcher really uses.")
    try:
        _read(launcher)
    except ValueError:
        return "The launcher's launcher_profiles.json can't be read."
    return ""


def launcher_running():
    """True while the Minecraft Launcher is open. It rewrites its profiles file when it closes, undoing our change."""
    import psutil

    try:
        return any((p.info["name"] or "").lower() in LAUNCHERS for p in psutil.process_iter(["name"]))
    except Exception:
        return False


def _read(launcher):
    data = json.loads((Path(launcher) / PROFILES).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("profiles", {}), dict):
        raise ValueError("Not a launcher profiles file")
    return data


def _write(launcher, data):
    f = Path(launcher) / PROFILES
    tmp = f.with_name(PROFILES + ".craftkit")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, f)


def _keep_copy(launcher):
    """Copy the profiles file aside before it is changed; the oldest copies beyond KEEP_BACKUPS go."""
    folder = Path(launcher) / BACKUPS
    folder.mkdir(exist_ok=True)
    made = folder / f"launcher_profiles {time.strftime('%Y-%m-%d %H-%M-%S')} {uuid.uuid4().hex[:4]}.json"
    shutil.copy2(Path(launcher) / PROFILES, made)
    for old in sorted(folder.glob("launcher_profiles *.json"))[:-KEEP_BACKUPS]:
        old.unlink(missing_ok=True)
    return made


def _versions(launcher):
    d = Path(launcher) / "versions"
    return {p.name for p in d.iterdir() if (p / f"{p.name}.json").is_file()} if d.is_dir() else set()


def _describe(launcher, version):
    """(loader, Minecraft version) of an installed launcher version, from its name and its own json."""
    low = version.lower()
    loader = "fabric" if low.startswith("fabric-loader") else "neoforge" if "neoforge" in low else "forge" if "forge" in low else ""
    try:
        mc = str(json.loads((Path(launcher) / "versions" / version / f"{version}.json").read_text(encoding="utf-8")).get("inheritsFrom") or "")
    except (OSError, ValueError):
        mc = ""
    return loader, mc


def setups(launcher):
    """The launcher entries CraftKit made, newest first: [{key, name, version, loader, mc, game, mods, installed}]."""
    launcher = Path(launcher)
    try:
        profiles = _read(launcher).get("profiles", {})
    except (OSError, ValueError):
        return []
    out = []
    for key, p in profiles.items():
        if not key.startswith(OURS) or not isinstance(p, dict):
            continue
        version = str(p.get("lastVersionId") or "")
        loader, mc = _describe(launcher, version)
        game = Path(p.get("gameDir") or launcher)
        out.append({"key": key, "name": str(p.get("name") or version), "version": version, "loader": loader, "mc": mc,
                    "game": str(game), "mods": str(game / "mods"), "own_folder": bool(p.get("gameDir")),
                    "installed": version in _versions(launcher), "created": str(p.get("created") or "")})
    return sorted(out, key=lambda s: s["created"], reverse=True)


def install(loader, mc, launcher, game=None, name="", java=None, log=print, progress=lambda done, total: None,
            cancelled=lambda: False, build=None):
    """Install a loader into the launcher folder and add an entry for it. Returns the entry, as setups() lists it.

    game: a folder of its own for this entry's mods, saves and settings (None: the launcher's folder, shared with
    the normal game). java: the java.exe to run the installer with (the game itself uses the launcher's Java).
    """
    if loader not in LOADERS:
        raise ValueError(f"Unknown loader: {loader}")
    launcher = Path(launcher).resolve()
    problem = check_launcher(launcher)
    if problem:
        raise ValueError(problem)
    if not java:
        raise ValueError(f"{LOADERS[loader]}'s installer needs Java")
    game = Path(game).resolve() if game else None
    if game == launcher:
        game = None
    before, had = (launcher / PROFILES).read_bytes(), _versions(launcher)
    _keep_copy(launcher)
    downloads = paths.CACHE / "downloads"
    try:
        if loader == "fabric":
            loaders = net.get_json(f"{engines.FABRIC}/loader/{mc}")
            if not loaders:
                raise ValueError(f"Fabric doesn't support Minecraft {mc}")
            build = build or next((x for x in loaders if x["loader"]["stable"]), loaders[0])["loader"]["version"]
            installers = engines._cached("fabric_installer", engines.FABRIC + "/installer")
            tool = next((x for x in installers if x["stable"]), installers[0])
            log(f"Downloading Fabric {build} for Minecraft {mc} ...")
            jar = net.download(tool["url"], downloads / f"fabric-installer-{tool['version']}.jar", progress=progress, cancelled=cancelled)
            args, expect = ["client", "-dir", str(launcher), "-mcversion", mc, "-loader", build, "-noprofile"], f"fabric-loader-{build}-{mc}"
        else:
            jar, build, full = engines.fetch_installer(loader, mc, downloads, build, log, progress, cancelled)
            args = ["--installClient", str(launcher)] if loader == "forge" else ["--install-client", str(launcher)]
            expect = f"{mc}-forge-{build}" if loader == "forge" else f"neoforge-{build}"
        log(f"Running {LOADERS[loader]}'s installer (this downloads the game's files and can take a few minutes) ...")
        progress(0, 0)
        engines.run_installer(java, jar, args, downloads, cancelled, LOADERS[loader])
        now = _versions(launcher)
        made = sorted(v for v in now - had if _describe(launcher, v)[0] == loader) or ([expect] if expect in now else [])
        if not made:
            raise RuntimeError(f"{LOADERS[loader]}'s installer finished, but the launcher folder has no new version from it. "
                               "Very old versions can only be installed with the installer's own window.")
        version = made[-1]
    except BaseException:
        (launcher / PROFILES).write_bytes(before)        # whatever the installer did to the entries is undone
        raise
    # The installer adds (or repoints) a general entry of its own; the entries go back to what they were, plus ours.
    data = json.loads(before.decode("utf-8"))
    profiles = data.setdefault("profiles", {})
    same = lambda p: p.get("lastVersionId") == version and (Path(p["gameDir"]).resolve() if p.get("gameDir") else None) == game
    key = next((k for k, p in profiles.items() if k.startswith(OURS) and isinstance(p, dict) and same(p)), None) or OURS + uuid.uuid4().hex[:8]
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
    entry = {**profiles.get(key, {"created": stamp, "icon": "Crafting_Table", "type": "custom"}),
             "name": name.strip() or f"{LOADERS[loader]} {mc}", "lastUsed": stamp, "lastVersionId": version}
    if game:
        (game / "mods").mkdir(parents=True, exist_ok=True)
        entry["gameDir"] = str(game)
    else:
        (launcher / "mods").mkdir(exist_ok=True)
    profiles[key] = entry
    _write(launcher, data)
    log(f"Added \"{entry['name']}\" to the Minecraft Launcher.")
    return {**next(s for s in setups(launcher) if s["key"] == key), "build": build}


def remove(launcher, key):
    """Take one of CraftKit's entries out of the launcher. Its game folder and the installed loader stay."""
    if not str(key).startswith(OURS):
        raise ValueError("That entry wasn't made by CraftKit")
    data = _read(launcher)
    if key not in data.get("profiles", {}):
        raise ValueError("That entry isn't in the launcher any more")
    _keep_copy(launcher)
    del data["profiles"][key]
    _write(launcher, data)
    return True


def main():
    from . import java

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install")
    i.add_argument("loader", choices=LOADERS)
    i.add_argument("mc")
    i.add_argument("--game")
    i.add_argument("--name", default="")
    r = sub.add_parser("remove")
    r.add_argument("key")
    for p in (i, r, sub.add_parser("list")):
        p.add_argument("--launcher", required=True)
    a = ap.parse_args()
    if a.cmd == "install":
        runtime = java.ensure(engines.java_major(a.mc), print, lambda done, total: None, lambda: False)
        print(install(a.loader, a.mc, a.launcher, a.game, a.name, runtime))
    elif a.cmd == "remove":
        print(remove(a.launcher, a.key))
    else:
        for s in setups(a.launcher):
            print(s)


if __name__ == "__main__":
    main()
