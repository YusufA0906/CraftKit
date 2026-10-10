"""The text config files of a server (its own, and its plugins' and mods'): list, read, check and save.

Every save is checked first (YAML, TOML and JSON must parse) and the file as it was is copied to
backups/configs/ before it is replaced.

Command line (from the CraftKit folder):
    python -m craftkit.configs <server folder>
    python -m craftkit.configs <server folder> check plugins/Chunky/config.yml
"""
import argparse
import json
import shutil
import time
from pathlib import Path

from . import files

KINDS = {".yml": "yaml", ".yaml": "yaml", ".toml": "toml", ".json": "json", ".json5": "text", ".properties": "properties",
         ".conf": "text", ".cfg": "text", ".txt": "text", ".ini": "text", ".mcmeta": "json"}
MAX_BYTES = 1_000_000
MAX_FILES = 1500
ROOT_SKIP = {"usercache.json", "version_history.json", "eula.txt", "craftkit-pack.json"}    # written by the server or CraftKit, or handled elsewhere
FOLDERS = ("config", "plugins", "defaultconfigs", "kubejs")


def _ok(p):
    try:
        return p.is_file() and p.suffix.lower() in KINDS and p.stat().st_size <= MAX_BYTES
    except OSError:
        return False


def tree(folder):
    """[{path (relative, with /), size, group}] of the editable files, grouped by where they sit."""
    folder = Path(folder)
    out = [{"path": p.name, "size": p.stat().st_size, "group": "Server"} for p in sorted(folder.iterdir()) if _ok(p) and p.name not in ROOT_SKIP]
    for name in FOLDERS:
        base = folder / name
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if len(out) >= MAX_FILES:
                return out
            if _ok(p) and "bStats" not in p.parts and not any(part.startswith(".") for part in p.relative_to(folder).parts):
                rel = p.relative_to(folder)
                group = rel.parts[1] if name == "plugins" and len(rel.parts) > 2 else name
                out.append({"path": rel.as_posix(), "size": p.stat().st_size, "group": group})
    return out


def resolve(folder, rel):
    """The file a relative path names, refusing anything outside the server folder or not a config file."""
    try:
        p = files.inside(folder, rel)
    except ValueError:
        p = None
    if p is None or p.suffix.lower() not in KINDS:
        raise ValueError("That isn't one of this server's config files")
    return p


def read(folder, rel):
    p = resolve(folder, rel)
    if p.stat().st_size > MAX_BYTES:
        raise ValueError("That file is too big to edit here")
    return {"path": rel, "kind": KINDS[p.suffix.lower()], "text": p.read_text(encoding="utf-8", errors="replace")}


def check(kind, text):
    """None when the text parses, else {"line", "message"} (line counts from 1; 0 when unknown)."""
    try:
        if kind == "yaml":
            import yaml
            list(yaml.safe_load_all(text))
        elif kind == "toml":
            import tomllib
            tomllib.loads(text)
        elif kind == "json":
            json.loads(text)
    except Exception as e:
        mark = getattr(e, "problem_mark", None)
        line = mark.line + 1 if mark is not None else getattr(e, "lineno", 0) or 0
        message = getattr(e, "problem", None) or getattr(e, "msg", None) or str(e).splitlines()[0]
        return {"line": int(line), "message": str(message)[:200]}
    return None


def save(folder, rel, text):
    """Check and write a config file, keeping a copy of the old one. Returns the copy's path."""
    p = resolve(folder, rel)
    problem = check(KINDS[p.suffix.lower()], text)
    if problem:
        raise ValueError(f"Line {problem['line']}: {problem['message']}" if problem["line"] else problem["message"])
    kept = keep_copy(folder, p)
    p.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    return kept


def keep_copy(folder, path):
    """Copy a file into backups/configs/ before it is changed."""
    path = Path(path)
    d = Path(folder) / "backups" / "configs"
    d.mkdir(parents=True, exist_ok=True)
    rel = path.resolve().relative_to(Path(folder).resolve()).as_posix().replace("/", "__")
    dest = d / f"{time.strftime('%Y-%m-%d_%H-%M-%S')}__{rel}"
    if path.exists():
        shutil.copy2(path, dest)
    return str(dest)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("cmd", nargs="?", choices=("check",))
    ap.add_argument("rel", nargs="?")
    a = ap.parse_args()
    if a.cmd:
        got = read(a.folder, a.rel)
        print(check(got["kind"], got["text"]) or "ok")
    else:
        for f in tree(a.folder):
            print(f"{f['group']:18} {f['size']:>8}  {f['path']}")


if __name__ == "__main__":
    main()
