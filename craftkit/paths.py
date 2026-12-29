"""Where CraftKit keeps things.

APP  - read-only resources (ui/). In a packaged .exe these live in the bundle.
HOME - writable files (settings.json, servers.json, servers/, runtimes/). The CraftKit folder.
When running from source both are the CraftKit folder. A packaged .exe that still sits in this folder's
dist/CraftKit uses the CraftKit folder too, so the app and the source version share one set of servers and a
rebuild never wipes them. A copy of the .exe folder taken elsewhere keeps its data beside the .exe.
UI   - the page's files: APP's ui/, except for a .exe built in place, which reads the CraftKit folder's ui/.
"""
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
APP = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parent.parent


def _home():
    if not FROZEN:
        return APP
    exe_dir = Path(sys.executable).resolve().parent
    built_in_place = exe_dir.parent.name == "dist" and (exe_dir.parent.parent / "craftkit").is_dir()
    return exe_dir.parent.parent if built_in_place else exe_dir


HOME = _home()
# A .exe built in place shows this folder's ui/ rather than its bundled copy, so a change to the page needs no rebuild.
UI = HOME / "ui" if FROZEN and HOME != Path(sys.executable).resolve().parent and (HOME / "ui" / "index.html").is_file() else APP / "ui"
ICON = APP / "ui" / "icon.ico"
SERVERS = HOME / "servers"          # default home for servers CraftKit creates
SETTINGS = HOME / "settings.json"
REGISTRY = HOME / "servers.json"    # the servers CraftKit knows about (its own and imported ones)
RUNTIMES = HOME / "runtimes"        # Java runtimes CraftKit downloaded, one folder per major version
CACHE = HOME / "cache"              # version lists and other things that can be fetched again
CHALLENGES = HOME / "challenges"    # the library of challenge plugins (craftkit/challenges.py)
VERSION = "1.0"
