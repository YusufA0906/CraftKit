"""Export and import of CraftKit's own settings and its list of servers (not the servers' folders: those are
exported one by one from the Servers page).

An export is one zip holding settings.json and servers.json. Keys, tokens, the phone remote's access code and
webhook links are left out unless asked for. An import never removes or renumbers a server that is already listed,
only adds servers whose folders exist on this PC, and leaves this PC's own paths and window size alone. Anything
that listens or calls out (the phone remote, the REST API, the stable address) comes back switched off.

Command line (from the CraftKit folder):
    python -m craftkit.portable <exported zip>
"""
import argparse
import json
import time
import zipfile
from pathlib import Path

from . import paths

INFO = "craftkit-export.json"
SECRETS = ("curseforge_key", "ngrok_token", "duckdns_token")
THIS_PC = ("servers_dir", "client_launcher_dir", "window_size", "window_max", "current")      # never carried over


def without_secrets(settings):
    s = {k: v for k, v in settings.items() if k not in SECRETS}
    if isinstance(s.get("api"), dict):
        s["api"] = {**s["api"], "token": "", "on": False}
    if isinstance(s.get("remote"), dict):
        s["remote"] = {**s["remote"], "code": "", "on": False}
    s.pop("webhooks", None)                             # a webhook link lets anyone post to that channel
    return s


def export(dest, settings, servers, secrets=False):
    """Write the zip. settings: the settings dict; servers: the list of server records."""
    dest = Path(dest)
    info = {"app": "CraftKit", "version": paths.VERSION, "when": int(time.time()), "secrets": bool(secrets), "servers": len(servers)}
    part = dest.with_name(dest.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(INFO, json.dumps(info, indent=1))
            z.writestr("settings.json", json.dumps(settings if secrets else without_secrets(settings), indent=1))
            z.writestr("servers.json", json.dumps(servers, indent=1))
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)
    return info


def read(path):
    """{"info", "settings", "servers"} of an exported zip. Raises ValueError when it isn't one."""
    try:
        with zipfile.ZipFile(path) as z:
            info = json.loads(z.read(INFO))
            settings = json.loads(z.read("settings.json"))
            servers = json.loads(z.read("servers.json"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        raise ValueError("That file isn't a CraftKit settings export.") from None
    if info.get("app") != "CraftKit" or not isinstance(settings, dict) or not isinstance(servers, list):
        raise ValueError("That file isn't a CraftKit settings export.")
    return {"info": info, "settings": settings, "servers": [s for s in servers if isinstance(s, dict) and s.get("path")]}


def merge_settings(now, incoming):
    """This PC's settings after an import: the incoming ones, except what belongs to this PC, with secrets the
    export didn't carry kept as they are, and everything that listens or calls out switched off."""
    out = {k: v for k, v in incoming.items() if k not in THIS_PC}
    for k in THIS_PC:
        if k in now:
            out[k] = now[k]
    for k in SECRETS:
        if not out.get(k) and now.get(k):
            out[k] = now[k]
    for k, secret in (("api", "token"), ("remote", "code")):
        c = dict(out[k]) if isinstance(out.get(k), dict) else {}
        if not c.get(secret) and isinstance(now.get(k), dict):
            c[secret] = now[k].get(secret, "")
        c["on"] = False
        out[k] = c
    if isinstance(out.get("ddns"), dict):
        out["ddns"] = {**out["ddns"], "on": False}
    if "webhooks" not in incoming and "webhooks" in now:
        out["webhooks"] = now["webhooks"]
    return out


def keep_copy(folder):
    """Copy the present settings.json and servers.json into folder/settings-<time>/ before an import. Returns that folder."""
    import shutil
    d = Path(folder) / f"settings-{time.strftime('%Y-%m-%d_%H-%M-%S')}"
    d.mkdir(parents=True, exist_ok=True)
    for f in (paths.SETTINGS, paths.REGISTRY):
        if f.exists():
            shutil.copy2(f, d / f.name)
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("zip")
    got = read(ap.parse_args().zip)
    print(json.dumps({"info": got["info"], "settings": sorted(got["settings"]), "servers": [s.get("name") for s in got["servers"]]}, indent=1))


if __name__ == "__main__":
    main()
