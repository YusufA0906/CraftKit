"""Package CraftKit as a Windows app: dist/CraftKit/CraftKit.exe (no Python needed to run it).

Run from the CraftKit folder:   python tools/build_exe.py
Needs:  pip install pyinstaller

Built in place, the .exe keeps using this folder's settings, servers and Java runtimes (see craftkit/paths.py), so
rebuilding never touches them. Copied somewhere else, the dist/CraftKit folder is self-contained and keeps its data
beside CraftKit.exe.
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "CraftKit"
EXCLUDE = ["torch", "numpy", "scipy", "pandas", "matplotlib", "IPython", "jupyter", "notebook", "pytest", "tkinter"]


def main():
    try:
        import PyInstaller.__main__
    except ImportError:
        sys.exit("PyInstaller isn't installed. Run:  pip install pyinstaller")

    work = Path(tempfile.gettempdir()) / "craftkit-build"
    dist = ROOT / "dist"
    args = [
        str(ROOT / f"{NAME}.pyw"),
        "--name", NAME,
        "--windowed",                         # no console window
        "--onedir",                           # starts fast; onefile would unpack everything on every launch
        "--icon", str(ROOT / "ui" / "icon.ico"),
        "--add-data", f"{ROOT / 'ui'};ui",
        "--add-data", f"{ROOT / 'craftkit' / 'TrackingCompass.class'};craftkit",
        "--add-data", f"{ROOT / 'craftkit' / 'ChallengeCommands.class'};craftkit",
        "--add-data", f"{ROOT / 'craftkit' / 'TornadoCommand.class'};craftkit",
        "--collect-submodules", "craftkit",
        "--hidden-import", "pystray._win32",      # the tray icon's Windows backend is loaded by name
        "--hidden-import", "nbtlib",              # Inventories
        "--hidden-import", "yaml",                # reading plugin.yml
        "--hidden-import", "psutil",              # Performance
        "--hidden-import", "qrcode.image.svg",    # the phone remote's QR code
        "--distpath", str(dist),
        "--workpath", str(work),
        "--specpath", str(work),
        "--noconfirm",
        "--clean",
        "--log-level", "WARN",
    ]
    for mod in EXCLUDE:
        args += ["--exclude-module", mod]
    PyInstaller.__main__.run(args)

    exe = dist / NAME / f"{NAME}.exe"
    size = sum(f.stat().st_size for f in (dist / NAME).rglob("*") if f.is_file())
    print(f"\nBuilt {exe}  ({size / 1e6:.0f} MB in total)")


if __name__ == "__main__":
    main()
