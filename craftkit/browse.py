"""The whole server folder: list any folder in it, read and save its text files, rename, delete (to the Recycle
Bin) and make files and folders, and say where the disk space goes.

Every path the page sends is checked with files.inside. A few things are left to the pages that look after them:
worlds are deleted on the Worlds page (which backs them up first), the EULA is agreed to in its dialog, and
nothing under a world or that the server has open is changed while it runs.

Command line (from the CraftKit folder):
    python -m craftkit.browse <server folder> [folder inside it]
    python -m craftkit.browse <server folder> usage
"""
import argparse
import json
import os
import time
from pathlib import Path

from . import backups, configs, files, packs

MAX_BYTES = configs.MAX_BYTES
MAX_ITEMS = 3000
# files that open as text, beyond the config kinds
TEXT = {*configs.KINDS, ".log", ".mcfunction", ".bat", ".cmd", ".sh", ".md", ".csv", ".xml", ".js", ".zs", ".snbt", ".lang", ".html", ".css"}
READ_ONLY = {".log"}                                 # the server writes these; editing them helps nobody
MANIFEST = packs.MANIFEST                            # what a modpack installed
KEPT = {"eula.txt": "The EULA is agreed to in the dialog that appears when the server starts.",
        "session.lock": "The server uses this file to mark a world as open.",
        MANIFEST: "CraftKit keeps this file to update the modpack later.",
        "backups": "This folder holds the server's backups. Open it to manage what is inside."}
_cache = {}                                          # server folder -> (when, usage)
USAGE_SECONDS = 300


def _rel(folder, p):
    return p.relative_to(Path(folder).resolve()).as_posix()


def where(folder, rel):
    """The path a relative path names ("" is the server folder itself)."""
    rel = str(rel or "").strip("/\\")
    return files.inside(folder, rel) if rel else Path(folder).resolve()


def _worlds(folder):
    return {w.name.casefold() for w in backups.worlds(folder)}


def locked(folder, p, running, change=True):
    """Why this file or folder can't be renamed or deleted (change) or written to right now, or ""."""
    parts = [x.casefold() for x in p.relative_to(Path(folder).resolve()).parts]
    if not parts:
        return "That is the server's folder itself."
    if len(parts) == 1 and parts[0] in KEPT or parts[-1] in ("session.lock", MANIFEST):
        return KEPT.get(parts[-1], KEPT.get(parts[0], ""))
    worlds = _worlds(folder)
    if parts[0] in worlds:
        if len(parts) == 1 and change:
            return "Delete or switch worlds on the Worlds page, which backs them up first."
        if running:
            return "The server is running and has this world open. Stop it first."
    if running and parts[-1].endswith(".jar"):
        return "The server is running and has this file open. Stop it first."
    return ""


def listing(folder, rel="", running=False):
    """One folder's contents: {"path", "items": [{name, path, dir, size, modified, text, locked}]}, folders first."""
    base = where(folder, rel)
    if not base.is_dir():
        raise ValueError("That folder isn't there any more")
    items = []
    with os.scandir(base) as found:
        for e in found:
            if len(items) >= MAX_ITEMS:
                break
            try:
                link = e.is_symlink() or e.is_junction()
                is_dir = e.is_dir(follow_symlinks=False) and not link
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            p = base / e.name
            items.append({"name": e.name, "path": _rel(folder, p), "dir": is_dir, "size": 0 if is_dir else st.st_size,
                          "modified": int(st.st_mtime), "text": not is_dir and not link and p.suffix.lower() in TEXT,
                          "locked": "This is a link to somewhere else." if link else locked(folder, p, running)})
    items.sort(key=lambda i: (not i["dir"], i["name"].lower()))
    return {"path": "" if base == Path(folder).resolve() else _rel(folder, base), "items": items}


def read_text(folder, rel, running=False):
    """A text file for the editor: {path, kind, text, read_only (why it can't be saved, or "")}."""
    p = where(folder, rel)
    if not p.is_file() or p.suffix.lower() not in TEXT:
        raise ValueError("That file can't be opened as text here")
    if p.stat().st_size > MAX_BYTES:
        raise ValueError("That file is too big to open here")
    raw = p.read_bytes()
    if b"\0" in raw:
        raise ValueError("That file isn't text")
    try:
        text, clean = raw.decode("utf-8"), True
    except UnicodeDecodeError:
        text, clean = raw.decode("cp1252", errors="replace"), False
    why = "Log files are written by the server, so they open read-only." if p.suffix.lower() in READ_ONLY \
        else "This file isn't saved as UTF-8 text, so saving it here could damage it. It opens read-only." if not clean \
        else locked(folder, p, running, change=False)
    return {"path": _rel(folder, p), "kind": configs.KINDS.get(p.suffix.lower(), "text"), "text": text.replace("\r\n", "\n"), "read_only": why}


def write_text(folder, rel, text, running=False):
    """Save a text file, keeping its line endings and a copy of how it was. Config kinds are checked first."""
    p = where(folder, rel)
    suffix = p.suffix.lower()
    if suffix not in TEXT or suffix in READ_ONLY or p.is_dir():
        raise ValueError("That file can't be saved from here")
    why = locked(folder, p, running, change=False)
    if why:
        raise ValueError(why)
    crlf = False
    if p.exists():
        if read_text(folder, rel)["read_only"]:
            raise ValueError("That file can't be saved from here")
        crlf = b"\r\n" in p.read_bytes()
    problem = configs.check(configs.KINDS.get(suffix, "text"), text)
    if problem:
        raise ValueError(f"Line {problem['line']}: {problem['message']}" if problem["line"] else problem["message"])
    if p.exists():
        configs.keep_copy(folder, p)
    text = text.replace("\r\n", "\n")
    p.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


def make(folder, rel, name, is_dir=False):
    """A new empty file or folder called name inside rel. Returns its relative path."""
    parent = where(folder, rel)
    p = files.inside(parent, str(name).strip(), "That name")
    if p.parent != parent:
        raise ValueError("Type a name, not a path")
    if p.exists():
        raise ValueError("Something with that name is already there")
    if len(_rel(folder, p).split("/")) == 1 and p.name.casefold() in KEPT:
        raise ValueError(KEPT[p.name.casefold()])
    if is_dir:
        p.mkdir()
    elif p.suffix.lower() not in TEXT - READ_ONLY:
        raise ValueError("New files made here are text files: end the name with .txt, .yml, .json or similar")
    else:
        p.write_bytes(b"")
    return _rel(folder, p)


def rename(folder, rel, name, running=False):
    """Give a file or folder a new name (in the same folder). Returns its new relative path."""
    p = where(folder, rel)
    why = locked(folder, p, running)
    if why:
        raise ValueError(why)
    new = files.inside(p.parent, str(name).strip(), "That name")
    if new.parent != p.parent:
        raise ValueError("Type a name, not a path")
    if new.exists() and not os.path.samefile(new, p):           # a change of capitals only is fine
        raise ValueError("Something with that name is already there")
    if len(_rel(folder, new).split("/")) == 1 and new.name.casefold() in KEPT:
        raise ValueError(KEPT[new.name.casefold()])
    os.rename(p, p.with_name(str(name).strip()))
    return _rel(folder, p.with_name(str(name).strip()))


def delete(folder, rel, running=False):
    """Move a file or folder to the Recycle Bin."""
    p = where(folder, rel)
    why = locked(folder, p, running)
    if why:
        raise ValueError(why)
    files.recycle(p)


# top-level names by what they are; anything else is "other"
_GROUPS = [("content", "Mods, plugins and their settings", {"mods", "plugins", "config", "defaultconfigs", "kubejs", "resourcepack", "resourcepacks"}),
           ("logs", "Logs and crash reports", {"logs", "crash-reports", "debug"}),
           ("program", "The server program", {"libraries", "versions", "cache", "bundler", ".fabric", ".mixin.out", "web"})]


def usage(folder, fresh=False):
    """Where the space goes: {"rows": [{key, label, size, page, note}], "total", "free", "disk"}. Kept for five minutes."""
    folder = Path(folder).resolve()
    got = _cache.get(str(folder))
    if got and not fresh and time.time() - got[0] < USAGE_SECONDS:
        return got[1]
    sizes = {}
    with os.scandir(folder) as found:
        for e in found:
            sizes[e.name] = files.size(e.path)
    names = {w.name for w in backups.worlds(folder)}
    rows, used = [], set()
    for w in sorted(names):
        if any(w.endswith(s) and w[:-len(s)] in names for s in ("_nether", "_the_end")):
            continue
        mine = [w, *(w + s for s in ("_nether", "_the_end") if w + s in names)]
        used.update(mine)
        rows.append({"key": "world", "label": f"World: {w}", "size": sum(sizes.get(n, 0) for n in mine), "page": "worlds",
                     "note": "with its Nether and End folders" if len(mine) > 1 else ""})
    b = folder / backups.FOLDER
    if b.is_dir():
        used.add(backups.FOLDER)
        zips = sum(f.stat().st_size for f in b.glob("*.zip"))
        rest = sizes.get(backups.FOLDER, 0) - zips
        rows.append({"key": "backups", "label": "Backups", "size": sizes.get(backups.FOLDER, 0), "page": "backups",
                     "note": f"{len(list(b.glob('*.zip')))} world backups" + (f", and {_mb(rest)} of kept config, player and pack files" if rest > 1_000_000 else "")})
    for key, label, members in _GROUPS:
        mine = [n for n in sizes if (n.lower() in members or (key == "program" and n.lower().endswith(".jar"))) and n not in used]
        if mine:
            used.update(mine)
            rows.append({"key": key, "label": label, "size": sum(sizes[n] for n in mine), "page": "", "note": ""})
    other = sum(v for n, v in sizes.items() if n not in used)
    if other:
        rows.append({"key": "other", "label": "Everything else", "size": other, "page": "", "note": ""})
    rows.sort(key=lambda r: -r["size"])
    free, disk = files.disk(folder)
    out = {"rows": rows, "total": sum(sizes.values()), "free": free, "disk": disk, "drive": folder.drive, "when": int(time.time())}
    _cache[str(folder)] = (time.time(), out)
    return out


def _mb(n):
    return f"{n / 1048576:.0f} MB" if n < 1073741824 else f"{n / 1073741824:.1f} GB"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("rel", nargs="?", default="")
    a = ap.parse_args()
    print(json.dumps(usage(a.folder) if a.rel == "usage" else listing(a.folder, a.rel), indent=1))


if __name__ == "__main__":
    main()
