"""File helpers: deleting goes to the Recycle Bin, never straight off the disk; paths that come from the page, a
pack or a zip are checked to stay inside the folder they belong to; folder sizes and free disk space."""
import ctypes
import os
import shutil
from ctypes import wintypes
from pathlib import Path, PurePosixPath

_BAD = set('<>:"|?*')
_DEVICES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MAX_PATH = 240                                     # the Recycle Bin gives up near 260 characters


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", wintypes.LPVOID),
                ("lpszProgressTitle", wintypes.LPCWSTR)]


def recycle(path):
    """Move a file or folder to the Recycle Bin. Raises OSError when Windows refuses."""
    p = Path(path)
    if not p.exists():
        return
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
    op = _SHFILEOPSTRUCTW(None, FO_DELETE, str(p.resolve()) + "\0\0", None,
                          FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI, False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if code or op.fAnyOperationsAborted or p.exists():
        raise OSError(f"Windows couldn't move {p.name} to the Recycle Bin (is it in use?)")


def is_link(path):
    """True for a symbolic link or a junction (a folder that really lives somewhere else)."""
    return os.path.islink(path) or os.path.isjunction(path)


def inside(folder, rel, what="That path"):
    """The file or folder a relative path names inside folder, fully resolved.

    Refuses anything that could land elsewhere or that Windows treats specially: absolute paths, "..", drive letters
    and data streams (a ":" anywhere), device names such as CON or NUL, names ending in a dot or a space, and links
    or junctions that lead out of the folder. Raises ValueError.
    """
    root = Path(folder).resolve()
    text = str(rel).replace("\\", "/")
    parts = PurePosixPath(text).parts
    bad = not parts or text.startswith("/") or ".." in parts
    for part in parts:
        bad = bad or part != part.rstrip(". ") or any(c in _BAD or ord(c) < 32 for c in part) or part.split(".")[0].upper() in _DEVICES
    if bad:
        raise ValueError(f"{what} isn't safe to use: {rel}")
    plain = root.joinpath(*parts)
    p = plain.resolve()
    if root not in p.parents or is_link(plain):
        raise ValueError(f"{what} leads outside the folder: {rel}")
    if len(str(p)) > MAX_PATH:
        raise ValueError(f"{what} is too long for Windows: {rel}")
    return p


def size(path):
    """Bytes a file or folder takes, not following links or junctions."""
    try:
        if not os.path.isdir(path) or is_link(path):
            return os.lstat(path).st_size
    except OSError:
        return 0
    total, todo = 0, [path]
    while todo:
        try:
            with os.scandir(todo.pop()) as found:
                for e in found:
                    try:
                        if e.is_dir(follow_symlinks=False) and not e.is_junction():
                            todo.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


def disk(path):
    """(free bytes, total bytes) of the drive a path is on."""
    p = Path(path)
    while not p.exists() and p.parent != p:
        p = p.parent
    got = shutil.disk_usage(p)
    return got.free, got.total


def write_atomic(path, text):
    """Replace a file's text in one step, so a crash or a second writer never leaves it half-written."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
