"""Alerts: tell the owner when the running server is in trouble.

Four rules, checked every half minute while a server runs: the tick speed stays low, this PC's memory is nearly
full, the disk the server is on is running out, and the worlds haven't been backed up for a while. An alert is
raised once, then not again for half an hour, however long the trouble lasts.

Memory is the whole PC's, on purpose. The server's own share can't be read from outside Java: Windows only knows
the size of the process, which is normally bigger than the memory the server was allowed (-Xmx).
"""
import threading
import time
from collections import deque
from pathlib import Path

from . import backups, files

EVERY = 30                          # seconds between checks
COOLDOWN = 1800                     # seconds before the same alert is raised again
STALE = 150                         # a tick speed older than this many seconds says nothing about now
DEFAULTS = {"on": False, "tps": {"on": True, "below": 15, "minutes": 2}, "memory": {"on": True, "percent": 90},
            "disk": {"on": True, "free_gb": 5}, "backup": {"on": True, "hours": 24}}
LIMITS = {"below": (5, 19.5), "minutes": (1, 30), "percent": (50, 99), "free_gb": (1, 500), "hours": (1, 720)}


def clean(conf):
    """The alert settings with every value present and inside its limits."""
    conf = conf if isinstance(conf, dict) else {}
    out = {"on": bool(conf.get("on"))}
    for rule, base in DEFAULTS.items():
        if rule == "on":
            continue
        got = conf.get(rule) if isinstance(conf.get(rule), dict) else {}
        out[rule] = {"on": bool(got.get("on", base["on"]))}
        for k, default in base.items():
            if k != "on":
                lo, hi = LIMITS[k]
                try:
                    out[rule][k] = max(lo, min(float(got.get(k, default)), hi))
                except (TypeError, ValueError):
                    out[rule][k] = default
                if out[rule][k] == int(out[rule][k]):
                    out[rule][k] = int(out[rule][k])
    return out


def _ago(seconds):
    hours = seconds / 3600
    return f"{hours:.0f} hours" if hours < 48 else f"{hours / 24:.0f} days"


class Alerts:
    """conf: () -> the settings (see clean). raise_: (key, title, text) is called when an alert goes off."""

    def __init__(self, runner, telemetry, conf, raise_):
        self._runner, self._telemetry, self._conf, self._raise = runner, telemetry, conf, raise_
        self._low_since = 0             # when the tick speed first dropped below the line
        self._full = 0                  # checks in a row that found the memory nearly full
        self._last = {}                 # rule -> when it last went off
        self.active = {}                # rule -> {title, text, when}: what is wrong right now
        self.notes = {}                 # rule -> a line for the page (e.g. why the tick speed can't be measured)
        self.recent = deque(maxlen=20)  # the alerts raised lately, newest last
        runner.on_state.append(self._state)
        threading.Thread(target=self._loop, daemon=True).start()

    def _state(self, state, server):
        if state in ("starting", "stopped", "crashed"):
            self._low_since = self._full = 0
            self.active, self.notes = {}, {}
            self._telemetry.watch = False

    def _loop(self):
        while True:
            time.sleep(EVERY)
            try:
                self.check()
            except Exception:
                pass

    def check(self, now=None, memory=None):
        """One round of the rules. Returns the keys of the alerts that went off. (now, memory: for tests.)"""
        now = now or time.time()
        c, r, t = clean(self._conf()), self._runner, self._telemetry
        up = c["on"] and r.state == "running" and r.server
        t.watch = bool(up and c["tps"]["on"])
        if not up:
            self.active, self.notes = {}, {}
            return []
        name, wrong = r.server["name"], {}
        # tick speed
        if c["tps"]["on"]:
            if t.unanswered >= 3:
                self.notes["tps"] = "This server doesn't report its tick speed in the console, so it can't be watched."
            elif t.last_tps and now - t.last_tps[1] < STALE:
                self.notes.pop("tps", None)
                value = t.last_tps[0]
                if value < c["tps"]["below"]:
                    self._low_since = self._low_since or t.last_tps[1]
                    if now - self._low_since >= c["tps"]["minutes"] * 60:
                        wrong["tps"] = ("The server is running slowly", f"{name} has been at about {value:.1f} ticks per second (20 is normal) "
                                        f"for {_ago_minutes(now - self._low_since)}. The Performance page can find what is slowing it down.")
                else:
                    self._low_since = 0
        # this PC's memory
        if c["memory"]["on"]:
            if memory is None:
                import psutil
                memory = psutil.virtual_memory().percent
            self._full = self._full + 1 if memory >= c["memory"]["percent"] else 0
            if self._full >= 2:                         # two checks in a row: a moment's peak isn't worth an alert
                wrong["memory"] = ("This PC's memory is nearly full", f"{memory:.0f}% of the PC's memory is in use. {name} may slow down or stop. "
                                   "Close other programs, or give the server less memory on the Servers page.")
        # the disk the server is on
        if c["disk"]["on"]:
            free = files.disk(r.server["path"])[0]
            if free < c["disk"]["free_gb"] * 1073741824:
                wrong["disk"] = ("The disk is nearly full", f"Only {free / 1073741824:.1f} GB is left on {Path(r.server['path']).drive or 'the disk'}. "
                                 "A server can't save its world on a full disk. The Files page shows what takes the space.")
        # backups
        if c["backup"]["on"] and now - r.since >= 600 and backups.worlds(r.server["path"]):
            newest = max((f.stat().st_mtime for f in (Path(r.server["path"]) / backups.FOLDER).glob("*.zip")), default=0)
            if now - max(newest, r.since if not newest else 0) >= c["backup"]["hours"] * 3600:
                wrong["backup"] = ("No backup lately", f"{name}'s worlds were last backed up {_ago(now - newest)} ago." if newest
                                   else f"{name} has been running for {_ago(now - r.since)} and has never been backed up.")
        raised = []
        self.active = {k: {"key": k, "title": title, "text": text, "when": self.active.get(k, {}).get("when", int(now))} for k, (title, text) in wrong.items()}
        for k, (title, text) in wrong.items():
            if now - self._last.get(k, 0) >= COOLDOWN:
                self._last[k] = now
                self.recent.append({"key": k, "title": title, "text": text, "when": int(now), "server": name})
                raised.append(k)
                self._raise(k, title, text)
        return raised


def _ago_minutes(seconds):
    m = max(1, round(seconds / 60))
    return f"{m} minute{'' if m == 1 else 's'}"
