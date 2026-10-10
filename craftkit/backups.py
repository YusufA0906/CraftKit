"""World backups: zip a server's worlds into its backups folder, prune old ones, and restore one.

Backups are named <date>_<time>[-label].zip. The ones a schedule makes carry the label "auto"; only those are
pruned. Restoring first backs up the worlds as they are, and moves them to the Recycle Bin.

Command line (from the CraftKit folder):
    python -m craftkit.backups snapshot <server folder> [label]
    python -m craftkit.backups list <server folder>
"""
import argparse
import re
import time
import zipfile
from pathlib import Path, PurePosixPath

from . import files

FOLDER = "backups"
AUTO = "auto"
_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{2})-(\d{2})-(\d{2})(?:-(.+))?\.zip$")


def worlds(server_folder):
    """The world folders in a server folder (anything holding a level.dat)."""
    return sorted(p for p in Path(server_folder).iterdir() if p.is_dir() and (p / "level.dat").exists())


def snapshot(server_folder, label="", log=print, only=None, console=None):
    """Zip the worlds (or just the ones named in only) into backups/. Returns the zip, or None when there is no world.

    console: {"send": fn(command), "wait": fn(pattern, seconds) -> bool} for a running server, so the world is flushed
    to disk and not written to while it is being copied.
    """
    server_folder = Path(server_folder)
    found = [w for w in worlds(server_folder) if not only or w.name in only]
    if not found:
        return None
    name = time.strftime("%Y-%m-%d_%H-%M-%S") + (f"-{label}" if label else "") + ".zip"
    dest = server_folder / FOLDER / name
    dest.parent.mkdir(exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    if console:
        console["send"]("save-off")
        console["send"]("save-all flush")
        if not console["wait"](r"Saved the game|Saved the world", 90):
            log("The server didn't confirm the save in time; backing up anyway.")
    log(f"Backing up {', '.join(w.name for w in found)} ...")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for world in found:
                for f in world.rglob("*"):
                    if f.is_file() and f.name != "session.lock":
                        try:
                            z.write(f, f.relative_to(server_folder))
                        except (OSError, ValueError):
                            pass                      # a file the server is holding open; the next backup gets it
        part.rename(dest)
    finally:
        part.unlink(missing_ok=True)
        if console:
            console["send"]("save-on")
    return dest


def listing(server_folder):
    """The backups of a server, newest first: [{file, path, size, when, label, auto, worlds}]."""
    d = Path(server_folder) / FOLDER
    out = []
    for p in d.glob("*.zip") if d.is_dir() else []:
        m = _NAME.match(p.name)
        if not m:
            continue
        try:
            when = time.mktime(time.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}:{m.group(4)}", "%Y-%m-%d %H:%M:%S"))
            with zipfile.ZipFile(p) as z:
                tops = sorted({n.split("/", 1)[0] for n in z.namelist()})
        except (ValueError, OSError, zipfile.BadZipFile):
            continue
        out.append({"file": p.name, "path": str(p), "size": p.stat().st_size, "when": int(when), "label": m.group(5) or "",
                    "auto": m.group(5) == AUTO, "worlds": tops})
    return sorted(out, key=lambda b: -b["when"])


def prune(server_folder, keep):
    """Delete the oldest scheduled backups beyond the newest `keep`. Backups made by hand are never touched."""
    auto = [b for b in listing(server_folder) if b["auto"]]
    gone = auto[max(1, int(keep)):]
    for b in gone:
        Path(b["path"]).unlink(missing_ok=True)
    return [b["file"] for b in gone]


def copy_out(backup, dest_folder, keep=None):
    """Copy a backup to a second place (another drive, a synced folder). keep: prune scheduled copies there to this many."""
    import shutil
    dest_folder = Path(dest_folder)
    dest_folder.mkdir(parents=True, exist_ok=True)
    part = dest_folder / (Path(backup).name + ".part")
    try:
        shutil.copyfile(backup, part)
        part.replace(dest_folder / Path(backup).name)
    finally:
        part.unlink(missing_ok=True)
    if keep:
        auto = sorted((p for p in dest_folder.glob("*.zip") if (m := _NAME.match(p.name)) and m.group(5) == AUTO), reverse=True)
        for old in auto[max(1, int(keep)):]:
            old.unlink(missing_ok=True)
    return dest_folder / Path(backup).name


def restore(server_folder, backup, log=print):
    """Put a backup's worlds back. The worlds it replaces are backed up first, then moved to the Recycle Bin."""
    server_folder, backup = Path(server_folder), Path(backup)
    if backup.resolve().parent != (server_folder / FOLDER).resolve():
        raise ValueError("That backup doesn't belong to this server")
    with zipfile.ZipFile(backup) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        for n in names:
            rel = PurePosixPath(n)
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError("The backup holds an unsafe file path")
        tops = sorted({n.split("/", 1)[0] for n in names})
        present = [t for t in tops if (server_folder / t).exists()]
        saved = snapshot(server_folder, "before-restore", log, only=present) if present else None
        for t in present:
            files.recycle(server_folder / t)
        log(f"Restoring {', '.join(tops)} ...")
        z.extractall(server_folder, names)
    return {"worlds": tops, "saved": str(saved) if saved else ""}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("snapshot", "list"))
    ap.add_argument("folder")
    ap.add_argument("label", nargs="?", default="")
    a = ap.parse_args()
    if a.cmd == "snapshot":
        print(snapshot(a.folder, a.label))
    else:
        for b in listing(a.folder):
            print(b["file"], b["size"] // 1024, "KB", b["worlds"])


if __name__ == "__main__":
    main()
