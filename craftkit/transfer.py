"""Copy servers around: duplicate one, save one as a template, export one as a zip and bring a zip in.

Command line (from the CraftKit folder):
    python -m craftkit.transfer export <server folder> <zip>
    python -m craftkit.transfer import <zip> <new folder>
"""
import argparse
import shutil
import zipfile
from pathlib import Path

from . import backups, files, net

SKIP = {"backups", "logs", "cache", "crash-reports"}                    # never copied: big, and rebuilt or not needed
PLAYER_FILES = {"usercache.json", "whitelist.json", "ops.json", "banned-players.json", "banned-ips.json"}


def _skipped(folder, template):
    """Top-level names left out of a copy of this server folder."""
    skip = set(SKIP)
    if template:                                                       # a template carries settings and mods, no worlds or players
        skip |= {w.name for w in backups.worlds(folder)} | PLAYER_FILES
    return skip


def clone(folder, dest, template=False, log=print, cancelled=lambda: False):
    """Copy a server folder to dest (which must not exist yet)."""
    folder, dest = Path(folder), Path(dest)
    skip = _skipped(folder, template)

    def ignore(directory, names):
        if cancelled():
            raise net.Cancelled()
        return [n for n in names if (Path(directory) == folder and n in skip) or n == "session.lock"]

    log(f"Copying {folder.name} ...")
    try:
        shutil.copytree(folder, dest, ignore=ignore)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)                        # only ever the half-made copy
        raise
    return dest


def export_zip(folder, dest, log=print, progress=lambda done, total: None, cancelled=lambda: False):
    """Zip a server folder (without backups, logs and caches) so it can be moved to another PC."""
    folder, dest = Path(folder), Path(dest)
    skip = _skipped(folder, False)
    todo = [f for top in folder.iterdir() if top.name not in skip
            for f in ([top] if top.is_file() else top.rglob("*")) if f.is_file() and f.name != "session.lock"]
    part = dest.with_name(dest.name + ".part")
    log(f"Zipping {len(todo)} files ...")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for i, f in enumerate(todo, 1):
                if cancelled():
                    raise net.Cancelled()
                z.write(f, f.relative_to(folder))
                if i % 50 == 0 or i == len(todo):
                    progress(i, len(todo))
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)
    return dest


def import_zip(zip_path, dest, log=print, progress=lambda done, total: None, cancelled=lambda: False):
    """Unpack an exported server into dest (which must not exist yet). A single wrapping folder is stripped."""
    dest = Path(dest)
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        tops = {n.split("/", 1)[0] for n in names}
        strip = len(tops) == 1 and all("/" in n for n in names)        # everything sits in one folder inside the zip
        log(f"Unpacking {len(names)} files ...")
        try:
            for i, n in enumerate(names, 1):
                if cancelled():
                    raise net.Cancelled()
                dest.mkdir(parents=True, exist_ok=True)
                out = files.inside(dest, n.split("/", 1)[1] if strip else n, "A file path in the zip")
                out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(n) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                if i % 50 == 0 or i == len(names):
                    progress(i, len(names))
        except BaseException:
            shutil.rmtree(dest, ignore_errors=True)                    # only ever the half-unpacked copy
            raise
    return dest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("export", "import"))
    ap.add_argument("src")
    ap.add_argument("dest")
    a = ap.parse_args()
    print((export_zip if a.cmd == "export" else import_zip)(a.src, a.dest))


if __name__ == "__main__":
    main()
