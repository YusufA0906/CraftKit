"""Java runtimes: find one of the right version on this PC, or download it (Eclipse Temurin).

Command line (from the CraftKit folder):
    python -m craftkit.java find 21
    python -m craftkit.java ensure 21
"""
import argparse
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from . import net, paths

ADOPTIUM = "https://api.adoptium.net/v3"
NO_WINDOW = 0x08000000

_system = None


def major_of(java_exe):
    """The major version a 64-bit java.exe reports (8 for "1.8.0_x"), or None."""
    try:
        out = subprocess.run([str(java_exe), "-version"], capture_output=True, text=True, timeout=15,
                             creationflags=NO_WINDOW)
        text = out.stderr + out.stdout
        if "64-Bit" not in text:                         # a 32-bit Java can't give a server enough memory
            return None
        m = re.search(r'version "(\d+)(?:\.(\d+))?', text)
        return (int(m.group(2)) if m.group(1) == "1" else int(m.group(1))) if m else None
    except Exception:
        return None


def system_javas():
    """{major: java.exe} for the Javas already installed (PATH, JAVA_HOME and the usual folders)."""
    global _system
    if _system is None:
        import os
        found = [shutil.which("java"), os.environ.get("JAVA_HOME") and Path(os.environ["JAVA_HOME"]) / "bin" / "java.exe"]
        for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            for vendor in ("Java", "Eclipse Adoptium", "Microsoft", "Zulu"):
                d = Path(root or "") / vendor
                if root and d.is_dir():
                    found += list(d.glob("*/bin/java.exe"))
        _system = {}
        for exe in found:
            if exe and Path(exe).is_file():
                m = major_of(exe)
                if m:
                    _system.setdefault(m, str(Path(exe).resolve()))
    return _system


def find(major):
    """A java.exe of exactly this major version: CraftKit's own download first, then one installed on the PC."""
    own = paths.RUNTIMES / str(major) / "bin" / "java.exe"
    if own.is_file():
        return str(own)
    return system_javas().get(int(major))


def ensure(major, log=print, progress=lambda done, total: None, cancelled=lambda: False):
    """find(), downloading the runtime when it's missing. Returns the java.exe path."""
    major = int(major)
    exe = find(major)
    if exe:
        return exe
    available = net.get_json(f"{ADOPTIUM}/info/available_releases")["available_releases"]
    use = major if major in available else min((v for v in available if v > major), default=max(available))
    exe = find(use)
    if exe:
        return exe
    assets = net.get_json(f"{ADOPTIUM}/assets/latest/{use}/hotspot",
                          {"os": "windows", "architecture": "x64", "image_type": "jre"})
    if not assets:
        raise RuntimeError(f"No Java {use} download was found for Windows")
    pkg = assets[0]["binary"]["package"]
    log(f"Downloading Java {use} ({pkg['size'] // 1048576} MB) ...")
    zip_path = net.download(pkg["link"], paths.RUNTIMES / pkg["name"], sha256=pkg.get("checksum"),
                            progress=progress, cancelled=cancelled)
    target, tmp = paths.RUNTIMES / str(use), paths.RUNTIMES / f"{use}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    log(f"Unpacking Java {use} ...")
    progress(0, 0)
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
        inner = [p for p in tmp.iterdir() if p.is_dir()]           # the zip holds one folder, e.g. jdk-21.0.4+7-jre
        shutil.rmtree(target, ignore_errors=True)
        (inner[0] if len(inner) == 1 else tmp).rename(target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        zip_path.unlink(missing_ok=True)
    exe = target / "bin" / "java.exe"
    if not exe.is_file():
        raise RuntimeError(f"Java {use} unpacked, but java.exe wasn't in it")
    return str(exe)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("find", "ensure", "list"))
    ap.add_argument("major", nargs="?", type=int)
    a = ap.parse_args()
    if a.cmd == "list":
        print(system_javas())
    else:
        print((find if a.cmd == "find" else ensure)(a.major))


if __name__ == "__main__":
    main()
