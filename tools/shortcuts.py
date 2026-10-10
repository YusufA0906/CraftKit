"""Create (or remove) the CraftKit shortcut on the Desktop.

Run from the CraftKit folder:
    python tools/shortcuts.py            create / update it, pointing at dist/CraftKit/CraftKit.exe
    python tools/shortcuts.py --source   point it at CraftKit.pyw (run with pythonw) instead
    python tools/shortcuts.py --remove   delete it

Re-run it after moving the CraftKit folder.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "CraftKit"


def _desktop():
    """The Desktop folder as Windows reports it (handles OneDrive desktops)."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
                         capture_output=True, text=True, check=True)
    return Path(out.stdout.strip())


def create(source=False):
    exe = ROOT / "dist" / NAME / f"{NAME}.exe"
    if source:
        target, args, workdir = Path(sys.executable).with_name("pythonw.exe"), f'"{ROOT / "CraftKit.pyw"}"', ROOT
    elif exe.exists():
        target, args, workdir = exe, "", exe.parent
    else:
        sys.exit(f"{exe} doesn't exist yet - build it first with: python tools/build_exe.py")
    lnk = _desktop() / f"{NAME}.lnk"
    ps = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CK_LNK); "
          "$s.TargetPath = $env:CK_TARGET; $s.Arguments = $env:CK_ARGS; $s.WorkingDirectory = $env:CK_DIR; "
          "$s.IconLocation = $env:CK_ICON + ',0'; $s.Description = 'CraftKit - run and manage Minecraft servers'; $s.Save()")
    env = {**os.environ, "CK_LNK": str(lnk), "CK_TARGET": str(target), "CK_ARGS": args, "CK_DIR": str(workdir),
           "CK_ICON": str(ROOT / "ui" / "icon.ico")}
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, check=True)
    print("Shortcut:", lnk, "->", target, args)


def remove():
    lnk = _desktop() / f"{NAME}.lnk"
    lnk.unlink(missing_ok=True)
    print("Removed", lnk)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--source", action="store_true")
    a = ap.parse_args()
    remove() if a.remove else create(a.source)
