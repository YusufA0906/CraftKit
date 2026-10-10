"""Server engines: which Minecraft versions each one has, and how to install one into a folder.

Command line (from the CraftKit folder):
    python -m craftkit.engines versions paper
    python -m craftkit.engines install paper 1.21.4 servers/test
"""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path

from . import net, paths

ENGINES = {"vanilla": "Vanilla", "paper": "Paper", "fabric": "Fabric", "forge": "Forge", "neoforge": "NeoForge"}
MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
PAPER = "https://fill.papermc.io/v3/projects/paper"
FABRIC = "https://meta.fabricmc.net/v2/versions"
FORGE_PROMOS = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge"
NEOFORGE_VERSIONS = "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge"
NEOFORGE_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"
CACHE_SECONDS = 3600
NO_WINDOW = 0x08000000             # CREATE_NO_WINDOW

_mem = {}


def _cached(name, url):
    """A version list, kept for an hour in memory and on disk (so the pickers open instantly and work offline)."""
    now = time.time()
    if name in _mem and now - _mem[name][0] < CACHE_SECONDS:
        return _mem[name][1]
    f = paths.CACHE / f"{name}.json"
    try:
        if now - f.stat().st_mtime < CACHE_SECONDS:
            data = json.loads(f.read_text(encoding="utf-8"))
            _mem[name] = (f.stat().st_mtime, data)
            return data
    except (OSError, ValueError):
        pass
    try:
        data = net.get_json(url)
    except Exception:
        if f.exists():                                   # offline: an old list beats none
            return json.loads(f.read_text(encoding="utf-8"))
        raise
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data), encoding="utf-8")
    _mem[name] = (now, data)
    return data


def manifest():
    return _cached("mojang_manifest", MANIFEST)["versions"]


def _order():
    """Every Minecraft version id, newest first, to sort the other engines' lists by."""
    return {v["id"]: i for i, v in enumerate(manifest())}


def version_meta(mc):
    """Mojang's description of one version (server jar, Java it needs)."""
    v = next((x for x in manifest() if x["id"] == mc), None)
    if not v:
        raise ValueError(f"Minecraft {mc} isn't in Mojang's version list")
    f = paths.CACHE / "versions" / f"{mc}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    data = net.get_json(v["url"])
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data), encoding="utf-8")
    return data


def java_major(mc):
    """The Java version Mojang ships with this Minecraft version (8 for anything that doesn't say)."""
    try:
        return int(version_meta(mc).get("javaVersion", {}).get("majorVersion") or 8)
    except Exception:
        return 8


def _neoforge():
    """NeoForge's builds by Minecraft version, each list newest first with finished builds ahead of betas.

    A NeoForge version names its Minecraft version: 21.1.209 is for 1.21.1 and 21.0.167 for 1.21; since Minecraft
    counts in years, 26.1.2.114 is for 26.1.2 and 26.2.0.88 for 26.2. Only versions Mojang lists are kept.
    """
    known, out = _order(), {}
    for v in _cached("neoforge", NEOFORGE_VERSIONS)["versions"]:
        m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?(-beta)?", v)
        if not m:
            continue                                     # alphas for snapshots, April Fools builds
        a, b, c, d, beta = m.groups()
        if d is None:
            mc, n = f"1.{a}.{b}" if b != "0" else f"1.{a}", int(c)
        else:
            mc, n = f"{a}.{b}.{c}" if c != "0" else f"{a}.{b}", int(d)
        if mc in known:
            out.setdefault(mc, []).append((not beta, n, v))
    return {mc: [v for _, _, v in sorted(got, reverse=True)] for mc, got in out.items()}


def versions(engine, snapshots=False):
    """Minecraft versions this engine can install, newest first."""
    if engine == "vanilla":
        kinds = ("release", "snapshot") if snapshots else ("release",)
        return [v["id"] for v in manifest() if v["type"] in kinds]
    order = _order()
    if engine == "paper":
        ids = [v for family in _cached("paper", PAPER)["versions"].values() for v in family]
        if not snapshots:
            ids = [v for v in ids if not re.search(r"-(rc|pre|snapshot)", v)]
    elif engine == "fabric":
        ids = [v["version"] for v in _cached("fabric_game", FABRIC + "/game") if snapshots or v["stable"]]
    elif engine == "forge":
        ids = list({k.rsplit("-", 1)[0] for k in _cached("forge_promos", FORGE_PROMOS)["promos"]})
    elif engine == "neoforge":
        ids = list(_neoforge())
    else:
        raise ValueError(f"Unknown engine: {engine}")
    return sorted(dict.fromkeys(ids), key=lambda v: order.get(v, len(order)))


def latest(engine, mc):
    """The newest build of an engine for a Minecraft version ("" when it has none, or the list can't be reached)."""
    try:
        if engine == "paper":
            return str(_cached(f"paper_latest_{mc}", f"{PAPER}/versions/{mc}/builds/latest")["id"])
        if engine == "fabric":
            loaders = _cached("fabric_loader", FABRIC + "/loader")
            return next((x for x in loaders if x["stable"]), loaders[0])["version"]
        if engine == "forge":
            promos = _cached("forge_promos", FORGE_PROMOS)["promos"]
            return promos.get(f"{mc}-recommended") or promos.get(f"{mc}-latest") or ""
        if engine == "neoforge":
            return (_neoforge().get(mc) or [""])[0]
    except Exception:
        pass
    return ""


def install(engine, mc, folder, java=None, log=print, progress=lambda done, total: None, cancelled=lambda: False,
            build=None):
    """Put the engine's server files in folder. Returns {"engine", "mc", "build", "launch"}.

    build: a specific Fabric loader, Forge or NeoForge version (a modpack names one); otherwise the recommended one.

    launch is {"jar": name} or {"args": relative path of an @argument file}. Worlds and settings in the folder are
    not touched. java: the java.exe to run Forge's or NeoForge's installer with.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    get = lambda url, name, **sums: net.download(url, folder / name, progress=progress, cancelled=cancelled, **sums)
    if engine == "vanilla":
        server = version_meta(mc).get("downloads", {}).get("server")
        if not server:
            raise ValueError(f"Mojang doesn't offer a server for Minecraft {mc}")
        name = f"minecraft_server.{mc}.jar"
        log(f"Downloading the Minecraft {mc} server ...")
        get(server["url"], name, sha1=server.get("sha1"))
        return {"engine": engine, "mc": mc, "build": "", "launch": {"jar": name}}
    if engine == "paper":
        build = net.get_json(f"{PAPER}/versions/{mc}/builds/latest")
        d = build["downloads"]["server:default"]
        log(f"Downloading Paper {mc} build {build['id']} ...")
        get(d["url"], d["name"], sha256=d.get("checksums", {}).get("sha256"))
        return {"engine": engine, "mc": mc, "build": str(build["id"]), "launch": {"jar": d["name"]}}
    if engine == "fabric":
        loaders = net.get_json(f"{FABRIC}/loader/{mc}")
        if not loaders:
            raise ValueError(f"Fabric doesn't support Minecraft {mc}")
        loader = build or next((x for x in loaders if x["loader"]["stable"]), loaders[0])["loader"]["version"]
        installers = _cached("fabric_installer", FABRIC + "/installer")
        installer = next((x for x in installers if x["stable"]), installers[0])["version"]
        name = f"fabric-server-mc.{mc}-loader.{loader}-launcher.{installer}.jar"
        log(f"Downloading Fabric {loader} for Minecraft {mc} ...")
        get(f"{FABRIC}/loader/{mc}/{loader}/{installer}/server/jar", name)
        return {"engine": engine, "mc": mc, "build": loader, "launch": {"jar": name}}
    if engine in ("forge", "neoforge"):
        if not java:
            raise ValueError(f"{ENGINES[engine]}'s installer needs Java")
        installer, build, full = fetch_installer(engine, mc, folder, build, log, progress, cancelled)
        log(f"Running {ENGINES[engine]}'s installer (this downloads its libraries and can take a few minutes) ...")
        progress(0, 0)
        run_installer(java, installer, ["--installServer"] if engine == "forge" else ["--install-server", "."], folder,
                      cancelled, ENGINES[engine])
        launch = forge_launch(folder, full) if engine == "forge" else neoforge_launch(folder, full)
        return {"engine": engine, "mc": mc, "build": build, "launch": launch}
    raise ValueError(f"Unknown engine: {engine}")


def fetch_installer(engine, mc, folder, build=None, log=print, progress=lambda done, total: None, cancelled=lambda: False):
    """Download Forge's or NeoForge's installer jar into folder. Returns (its path, the build, the full version name).

    The same jar installs a server or the game itself, depending on how it is run (run_installer).
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    get = lambda url, name: net.download(url, folder / name, progress=progress, cancelled=cancelled)
    if engine == "neoforge":
        build = build or latest("neoforge", mc)
        if not build:
            raise ValueError(f"NeoForge doesn't support Minecraft {mc}")
        log(f"Downloading NeoForge {build} for Minecraft {mc} ...")
        return get(f"{NEOFORGE_MAVEN}/{build}/neoforge-{build}-installer.jar", f"neoforge-{build}-installer.jar"), build, build
    promos = _cached("forge_promos", FORGE_PROMOS)["promos"]
    build = build or promos.get(f"{mc}-recommended") or promos.get(f"{mc}-latest")
    if not build:
        raise ValueError(f"Forge doesn't support Minecraft {mc}")
    full = f"{mc}-{build}"
    log(f"Downloading Forge {build} for Minecraft {mc} ...")
    try:
        jar = get(f"{FORGE_MAVEN}/{full}/forge-{full}-installer.jar", f"forge-{full}-installer.jar")
    except net.Cancelled:
        raise
    except Exception:                                    # a few old builds repeat the Minecraft version in the name
        full = f"{mc}-{build}-{mc}"
        jar = get(f"{FORGE_MAVEN}/{full}/forge-{full}-installer.jar", f"forge-{full}-installer.jar")
    return jar, build, full


def run_installer(java, installer, args, cwd, cancelled=lambda: False, name="The"):
    """Run an installer jar to the end, then remove it and its log. Its last lines are the error when it fails."""
    installer = Path(installer)
    try:
        p = subprocess.Popen([str(java), "-jar", str(installer), *args], cwd=cwd, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                             creationflags=NO_WINDOW)
        tail = []
        for line in p.stdout:
            tail = (tail + [line.rstrip()])[-15:]
            if cancelled():
                p.kill()
                p.wait()                                 # until it has let go of its own jar
                raise net.Cancelled()
        if p.wait() != 0:
            raise RuntimeError(f"{name} installer failed:\n" + "\n".join(tail))
    finally:
        for junk in (installer, installer.with_name(installer.name + ".log"), Path(cwd) / (installer.name + ".log")):
            try:
                junk.unlink(missing_ok=True)
            except OSError:
                pass                                     # still held for a moment; the next install replaces it


def neoforge_launch(folder, version):
    """How an installed NeoForge starts: always an @args file."""
    args = Path("libraries/net/neoforged/neoforge") / version / "win_args.txt"
    if not (Path(folder) / args).exists():
        raise RuntimeError("NeoForge installed, but its start file wasn't found")
    return {"args": args.as_posix()}


def forge_launch(folder, full):
    """How an installed Forge starts: an @args file (1.17+), else its own jar."""
    folder = Path(folder)
    args = Path("libraries/net/minecraftforge/forge") / full / "win_args.txt"
    if (folder / args).exists():
        return {"args": args.as_posix()}
    jars = sorted(p.name for p in folder.glob(f"forge-{full}*.jar") if "installer" not in p.name)
    for want in ("shim", "universal", ""):
        for j in jars:
            if want in j:
                return {"jar": j}
    raise RuntimeError("Forge installed, but its server jar wasn't found")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("versions")
    v.add_argument("engine", choices=ENGINES)
    v.add_argument("--snapshots", action="store_true")
    i = sub.add_parser("install")
    i.add_argument("engine", choices=ENGINES)
    i.add_argument("mc")
    i.add_argument("folder")
    i.add_argument("--java")
    a = ap.parse_args()
    if a.cmd == "versions":
        got = versions(a.engine, a.snapshots)
        print(len(got), "versions:", " ".join(got[:40]), "..." if len(got) > 40 else "")
    else:
        print(install(a.engine, a.mc, a.folder, java=a.java), "· needs Java", java_major(a.mc))


if __name__ == "__main__":
    main()
