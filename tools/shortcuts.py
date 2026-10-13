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


def _icon():
    """A copy of ui/icon.ico named after its contents (icons/craftkit-1a2b3c4d.ico). Windows caches shortcut
    icons by file path, so a redrawn icon at the same path keeps showing the old picture; a new name doesn't."""
    import hashlib
    import shutil

    src = ROOT / "ui" / "icon.ico"
    folder = ROOT / "icons"
    folder.mkdir(exist_ok=True)
    icon = folder / f"craftkit-{hashlib.md5(src.read_bytes()).hexdigest()[:8]}.ico"
    for old in folder.glob("craftkit-*.ico"):
        if old != icon:
            old.unlink(missing_ok=True)
    if not icon.exists():
        shutil.copyfile(src, icon)
    return icon


def refresh_icons():
    """Have Windows redraw its cached icons. ie4uinit ships with Windows and only rebuilds that cache."""
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "ie4uinit.exe"
    if exe.exists():
        subprocess.run([str(exe), "-show"], check=False)
        print("Refreshed the Windows icon cache.")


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
           "CK_ICON": str(_icon())}
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, check=True)
    print("Shortcut:", lnk, "->", target, args)
    refresh_icons()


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
