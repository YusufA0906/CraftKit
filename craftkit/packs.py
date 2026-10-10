"""Modpacks: turn a Modrinth (.mrpack) or CurseForge (.zip) pack into a new server, and update that server to a
newer version of its pack later.

Installing writes craftkit-pack.json into the server folder: which pack and version it is, and every file the pack
put there with its SHA-1. An update compares three things for each file (what is on disk, what the old pack shipped,
what the new pack ships) so that files the owner or the server changed are kept:

    on disk = old pack                    replaced by the new pack's file, or removed if the new pack dropped it
    on disk changed, new pack = old pack  kept (the server rewrote its own config, or the owner edited it)
    on disk changed, new pack changed     kept, and listed for the owner to look at
    gone from disk, new pack = old pack   left gone (the owner removed it)

A pack never writes eula.txt (agreeing is the owner's click), server.properties, the player lists, or anything in a
world or the backups folder.

Command line (from the CraftKit folder):
    python -m craftkit.packs inspect <pack file>
"""
import argparse
import hashlib
import json
import shutil
import time
import zipfile
from pathlib import Path

from . import backups, engines, files, net, paths

MR_LOADERS = {"fabric-loader": "fabric", "forge": "forge", "quilt-loader": "quilt", "neoforge": "neoforge"}
MANIFEST = "craftkit-pack.json"
KEPT_ZIPS = "packs"                                   # backups/packs/: the files an update replaced or removed
NEVER = {"eula.txt", "server.properties", "ops.json", "whitelist.json", "banned-players.json", "banned-ips.json", "usercache.json", MANIFEST, "craftkit-content.json"}


def inspect(pack):
    """{"format": mrpack | curseforge, "name", "version", "mc", "engine", "build", "files": count}."""
    with zipfile.ZipFile(pack) as z:
        names = z.namelist()
        if "modrinth.index.json" in names:
            idx = json.loads(z.read("modrinth.index.json"))
            deps = idx.get("dependencies", {})
            loader = next((k for k in deps if k in MR_LOADERS), None)
            return {"format": "mrpack", "name": idx.get("name", Path(pack).stem), "version": idx.get("versionId", ""),
                    "mc": deps.get("minecraft", ""), "engine": MR_LOADERS.get(loader, "vanilla"), "build": deps.get(loader, ""),
                    "files": len(idx.get("files", []))}
        if "manifest.json" in names:
            m = json.loads(z.read("manifest.json"))
            mc = m.get("minecraft", {})
            loader = next((x["id"] for x in mc.get("modLoaders", []) if x.get("primary")), "") or \
                next((x["id"] for x in mc.get("modLoaders", [])), "")
            engine, _, build = loader.partition("-")
            return {"format": "curseforge", "name": m.get("name", Path(pack).stem), "version": m.get("version", ""),
                    "mc": mc.get("version", ""), "engine": engine or "vanilla", "build": build, "files": len(m.get("files", []))}
    raise ValueError("That file isn't a Modrinth or CurseForge modpack")


def _safe(folder, rel):
    """folder/rel, refusing paths that would land outside the folder."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    return files.inside(folder, rel, "A file path in the pack")


def _sha1(data):
    h = hashlib.sha1()
    if isinstance(data, (bytes, bytearray)):
        h.update(data)
    else:
        with open(data, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def _norm(rel):
    return "/".join(p for p in str(rel).replace("\\", "/").split("/") if p not in ("", "."))


def plan(pack, cf_key=""):
    """What a pack would put in a server folder, without touching anything.

    {"info", "downloads": [{path, url, sha1, sha512, title}], "overrides": {path: name inside the zip},
     "manual": [{title, filename, url}], "skipped": n}
    """
    info = inspect(pack)
    if info["engine"] not in engines.ENGINES:
        raise ValueError(f"This pack needs {info['engine'].capitalize()}, which CraftKit can't run (Vanilla, Paper, Fabric, Forge and NeoForge only)")
    downloads, overrides, manual, skipped = [], {}, [], 0
    with zipfile.ZipFile(pack) as z:
        def take(prefix):
            for n in z.namelist():
                if n.startswith(prefix + "/") and not n.endswith("/"):
                    overrides[_norm(n[len(prefix) + 1:])] = n          # a later folder wins over an earlier one

        if info["format"] == "mrpack":
            listed = json.loads(z.read("modrinth.index.json")).get("files", [])
            want = [f for f in listed if (f.get("env") or {}).get("server") != "unsupported"]
            skipped = len(listed) - len(want)
            for f in want:
                h = f.get("hashes") or {}
                downloads.append({"path": _norm(f["path"]), "url": f["downloads"][0], "sha1": h.get("sha1"), "sha512": h.get("sha512"),
                                  "title": Path(f["path"]).name})
            take("overrides")
            take("server-overrides")
        else:
            from . import curseforge
            m = json.loads(z.read("manifest.json"))
            for it in curseforge.pack_files(cf_key, m):
                if not it.get("url"):
                    manual.append({"title": it["title"], "filename": it["filename"], "url": it["manual"]})
                else:
                    downloads.append({"path": "mods/" + Path(it["filename"]).name, "url": it["url"], "sha1": it.get("sha1"), "sha512": None,
                                      "title": it["filename"]})
            take(m.get("overrides", "overrides"))
    return {"info": info, "downloads": downloads, "overrides": overrides, "manual": manual, "skipped": skipped}


def _allowed(folder, rel):
    """False for the files and folders a pack never writes."""
    parts = rel.casefold().split("/")
    if rel.casefold() in NEVER or parts[0] == backups.FOLDER:
        return False
    return parts[0] not in {w.name.casefold() for w in backups.worlds(folder)} if Path(folder).is_dir() else True


def _fetch(p, stage, log, progress, cancelled):
    """Download a plan's files into stage (checked against the pack's checksums). Returns {path: sha1}."""
    out = {}
    for i, d in enumerate(p["downloads"], 1):
        if cancelled():
            raise net.Cancelled()
        log(f"Downloading {d['title']} ({i} of {len(p['downloads'])}) ...")
        dest = _safe(stage, d["path"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        got = net.download(d["url"], dest, sha1=d.get("sha1"), sha512=d.get("sha512"), cancelled=cancelled)
        out[d["path"]] = d.get("sha1") or _sha1(got)
        progress(i, len(p["downloads"]))
    return out


def read_manifest(folder):
    """What the pack installed in this server folder, or None when it wasn't made from a pack (or before CraftKit kept track)."""
    try:
        m = json.loads((Path(folder) / MANIFEST).read_text(encoding="utf-8"))
        return m if isinstance(m, dict) and isinstance(m.get("files"), dict) else None
    except (OSError, ValueError):
        return None


def _write_manifest(folder, info, source, hashes):
    m = {"name": info["name"], "version": info["version"], "format": info["format"], "engine": info["engine"], "mc": info["mc"],
         "build": info["build"], "source": source or {"kind": "file"}, "installed": int(time.time()), "files": dict(sorted(hashes.items()))}
    files.write_atomic(Path(folder) / MANIFEST, json.dumps(m, indent=1))
    return m


def install(pack, folder, java, cf_key="", log=print, progress=lambda done, total: None, cancelled=lambda: False, source=None):
    """Build a server from a pack in folder. Returns {engine, mc, build, launch, name, manual: [...], skipped: n}.

    source: where the pack came from ({"kind": "modrinth", "project", "version_id", "date"} and the like), kept for updates.
    """
    p = plan(pack, cf_key)
    info, folder = p["info"], Path(folder)
    log(f"Installing {engines.ENGINES[info['engine']]} for Minecraft {info['mc']} ...")
    got = engines.install(info["engine"], info["mc"], folder, java, log, progress, cancelled, build=info["build"] or None)
    stage = folder / ".craftkit-pack"                 # inside the new folder, so moving the files in is instant
    try:
        hashes = _fetch(p, stage, log, progress, cancelled)
        for rel in hashes:
            if _allowed(folder, rel):
                dest = _safe(folder, rel)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(_safe(stage, rel), dest)
        with zipfile.ZipFile(pack) as z:
            for rel, member in p["overrides"].items():
                if _allowed(folder, rel):
                    data = z.read(member)
                    dest = _safe(folder, rel)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                    hashes[rel] = _sha1(data)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    _write_manifest(folder, info, source, {r: h for r, h in hashes.items() if _allowed(folder, r)})
    return {**got, "name": info["name"], "version": info["version"], "manual": p["manual"], "skipped": p["skipped"]}


def _on_disk(folder, rel):
    """(path, sha1) of a pack file as it is now; a mod switched off (x.jar.disabled) is still that mod. (None, None) when gone."""
    for name in (rel, rel + ".disabled"):
        try:
            p = files.inside(folder, name)
        except ValueError:
            return None, None
        if p.is_file():
            return p, _sha1(p)
    return None, None


def update(pack, folder, java, cf_key="", log=print, progress=lambda done, total: None, cancelled=lambda: False, source=None,
           current=None):
    """Bring a server made from a pack to another version of that pack (the server must be stopped).

    current: the server record's {"mc", "build"}; the engine is only reinstalled when the pack needs another.
    Returns {name, version, was, written, removed, kept: [paths], manual, skipped, backup, kept_zip, engine: {...} | None}.
    """
    folder = Path(folder)
    old = read_manifest(folder)
    if not old:
        raise ValueError("CraftKit doesn't know which files this server's pack installed, so it can't update it safely.")
    p = plan(pack, cf_key)
    info = p["info"]
    if info["engine"] != old.get("engine"):
        raise ValueError(f"That pack runs on {engines.ENGINES[info['engine']]}, but this server's pack is for "
                         f"{engines.ENGINES.get(old.get('engine'), old.get('engine'))}. Make a new server from it instead.")
    stage = paths.CACHE / "pack-stage" / f"{int(time.time())}"
    try:
        new = _fetch(p, stage, log, progress, cancelled)                # everything is here before the server is touched
        with zipfile.ZipFile(pack) as z:
            data = {rel: z.read(member) for rel, member in p["overrides"].items()}
        new.update({rel: _sha1(d) for rel, d in data.items()})
        new = {r: h for r, h in new.items() if _allowed(folder, r)}
        progress(0, 0)
        log("Backing up the worlds ...")
        saved = backups.snapshot(folder, "before-pack-update", lambda *_: None)
        was = {r: h for r, h in old["files"].items() if _allowed(folder, r)}
        todo, kept = [], []                            # todo: (rel, the file on disk or None, "write" | "remove")
        for rel in sorted({*was, *new}):
            o, n = was.get(rel), new.get(rel)
            disk, have = _on_disk(folder, rel)
            if have is None:
                if n and n != o:
                    todo.append((rel, None, "write"))           # new in the pack, or changed in it
            elif have == n:
                continue                                        # already what the new pack ships
            elif o is None:
                kept.append(rel)                                # the owner put their own file where the pack wants one
            elif have == o:
                todo.append((rel, disk, "write" if n else "remove"))
            elif n and n != o:
                kept.append(rel)                                # changed on disk and changed in the pack
        zip_name = ""
        gone = [(rel, disk) for rel, disk, _ in todo if disk]
        if gone:                                               # what is about to be replaced or removed, kept as one zip
            d = folder / backups.FOLDER / KEPT_ZIPS
            d.mkdir(parents=True, exist_ok=True)
            kept_zip = d / f"{time.strftime('%Y-%m-%d_%H-%M-%S')}_{_file_part(old.get('name'))}_{_file_part(old.get('version'))}.zip"
            log(f"Keeping the {len(gone)} files this update replaces ...")
            with zipfile.ZipFile(kept_zip, "w", zipfile.ZIP_DEFLATED) as z:
                for rel, disk in gone:
                    z.write(disk, disk.relative_to(folder.resolve()).as_posix())
            zip_name = kept_zip.name
        written = removed = 0
        for rel, disk, what in todo:
            if cancelled() and not written and not removed:
                raise net.Cancelled()
            if what == "remove":
                disk.unlink()                                   # it is in the zip made just above
                removed += 1
                continue
            dest = disk or _safe(folder, rel)                   # a switched-off mod stays switched off
            dest.parent.mkdir(parents=True, exist_ok=True)
            if rel in data:
                dest.write_bytes(data[rel])
            else:
                shutil.copyfile(_safe(stage, rel), dest)
            written += 1
        got = None
        cur = current or {}
        if info["mc"] != cur.get("mc") or (info["build"] and str(info["build"]) != str(cur.get("build"))):
            log(f"Installing {engines.ENGINES[info['engine']]} for Minecraft {info['mc']} ...")
            got = engines.install(info["engine"], info["mc"], folder, java, log, progress, cancelled, build=info["build"] or None)
        _write_manifest(folder, info, source, new)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return {"name": info["name"], "version": info["version"], "was": old.get("version", ""), "written": written, "removed": removed, "kept": kept,
            "manual": p["manual"], "skipped": p["skipped"], "backup": saved.name if saved else "", "kept_zip": zip_name, "engine": got}


def _file_part(text):
    return "".join(c if c.isalnum() or c in "-." else "-" for c in str(text or "pack"))[:40].strip("-.") or "pack"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("inspect",))
    ap.add_argument("pack")
    print(inspect(ap.parse_args().pack))


if __name__ == "__main__":
    main()
