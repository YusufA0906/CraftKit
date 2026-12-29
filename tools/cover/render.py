"""Render tools/cover/cover.html to docs/img/cover.png (1280 x 640 at 2x) with headless Microsoft Edge.

Run from the CraftKit folder:  python tools/cover/render.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PAGE = ROOT / "tools" / "cover" / "cover.html"
OUT = ROOT / "docs" / "img" / "cover.png"
EDGE = [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")]


def main():
    edge = next((e for e in EDGE if e.is_file()), None)
    if not edge:
        sys.exit("Microsoft Edge wasn't found.")
    with tempfile.TemporaryDirectory() as profile:      # a profile of its own, so an open Edge isn't disturbed
        subprocess.run([
            str(edge), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            f"--user-data-dir={profile}", "--allow-file-access-from-files",
            "--force-device-scale-factor=2", "--window-size=1280,640", "--virtual-time-budget=8000",
            f"--screenshot={OUT}", PAGE.as_uri(),
        ], check=True, timeout=120)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
