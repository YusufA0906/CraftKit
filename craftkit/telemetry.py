"""Live numbers for the running server: processor and memory use, players, and tick speed.

Hardware use comes from Windows (psutil) and costs nothing. Tick speed (TPS, and milliseconds per tick) has to be
asked for in the server's console, so it is only asked while someone is looking: the Performance page or the REST
API calls want(), and the questions stop a little after the last call. The questions and their answers are kept
out of the console view.

Alerts can also set watch: then the tick speed is asked for once a minute even when nobody is looking, and kept in
last_tps. What everything else sees (tps, mspt, history) stays as it was: empty unless someone is looking.
"""
import re
import threading
import time
from collections import deque

EVERY = 5                           # seconds between samples
KEEP = 360                          # samples kept (half an hour)
WATCH_EVERY = 60                    # seconds between the questions asked for alerts
# what to type for tick speed, per engine, and how the answers read
PROBES = {"paper": ["tps", "mspt"], "forge": ["forge tps"], "neoforge": ["neoforge tps"], "fabric": ["tick query"], "vanilla": ["tick query"]}
_PAPER_TPS = re.compile(r"TPS from last 1m, 5m, 15m: \*?([\d.]+)")
_MSPT_HEAD = "Server tick times (avg/min/max)"
_MSPT_ROW = re.compile(r"([\d.]+)/[\d.]+/[\d.]+,")
_VANILLA_MSPT = re.compile(r"Average time per tick: ([\d.]+)ms")
_FORGE = re.compile(r"Overall\s*:? Mean tick time: ([\d.]+) ms\. Mean TPS: ([\d.]+)")
_NEOFORGE = re.compile(r"Overall: ([\d.]+) TPS \(([\d.]+) ms/tick\)")        # newer NeoForge; older ones answer like Forge
_PING = re.compile(r"(\w{1,16}) has (?:an? )?(?:average )?ping of (\d+)\s*ms|Player (\w{1,16}) has (\d+)\s*ms ping", re.I)
# lines hidden from the console view while a probe is being answered
MUTE = [r"TPS from last", r"Server tick times \(avg/min/max\)", r"[\d.]+/[\d.]+/[\d.]+, [\d.]+/", r"Average time per tick",
        r"The game is running normally|Target tick rate|Percentiles: P50", r"Mean tick time", r"[\d.]+ TPS \([\d.]+ ms/tick\)", r"ms ping|ping of \d+"]


class Telemetry:
    def __init__(self, runner):
        self._runner = runner
        self.history = deque(maxlen=KEEP)
        self.tps = self.mspt = None
        self.pings = {}
        self._want = 0
        self._spark = False
        self._mspt_next = False             # Paper answers "mspt" on two lines: a heading, then the numbers
        self.watch = False                  # alerts want the tick speed: ask once a minute when nobody is looking
        self.last_tps = None                # (ticks per second, when) of the newest answer, whoever asked
        self.unanswered = 0                 # questions asked for alerts in a row that got no answer (3 = it can't be measured)
        self._asked = 0
        runner.on_line.append(self._line)
        runner.on_state.append(self._state)
        threading.Thread(target=self._loop, daemon=True).start()

    def want(self, spark=False):
        """Someone is looking: keep asking the server for its tick speed for the next 20 seconds."""
        self._want = time.time() + 20
        self._spark = spark

    def _state(self, state, server):
        if state == "starting":
            self.history.clear()
            self.tps = self.mspt = None
            self.pings = {}
            self.last_tps, self.unanswered, self._asked = None, 0, 0

    def _line(self, line):
        answer = False
        m = _PAPER_TPS.search(line)
        if m:
            self.tps, answer = min(20.0, float(m.group(1))), True
        m = _FORGE.search(line)
        if m:
            self.mspt, self.tps, answer = float(m.group(1)), min(20.0, float(m.group(2))), True
        m = _NEOFORGE.search(line)
        if m:
            self.tps, self.mspt, answer = min(20.0, float(m.group(1))), float(m.group(2)), True
        m = _VANILLA_MSPT.search(line)
        if m:
            self.mspt, answer = float(m.group(1)), True
            self.tps = round(min(20.0, 1000 / self.mspt), 2) if self.mspt > 0 else 20.0
        if answer:
            self.last_tps, self.unanswered = (self.tps, time.time()), 0
            if time.time() >= self._want + EVERY:           # asked for alerts only: nobody is looking, so nothing shows
                self.tps = self.mspt = None
        if self._mspt_next:
            self._mspt_next = False
            m = _MSPT_ROW.search(line)
            if m:
                self.mspt = float(m.group(1))
        elif _MSPT_HEAD in line:
            self._mspt_next = True
        m = _PING.search(line)
        if m:
            self.pings[(m.group(1) or m.group(3)).lower()] = int(m.group(2) or m.group(4))

    def _loop(self):
        import psutil
        proc, cores = None, psutil.cpu_count() or 1
        while True:
            time.sleep(EVERY)
            r = self._runner
            p = r._proc
            if r.state != "running" or p is None:
                proc = None
                continue
            try:
                if proc is None or proc.pid != p.pid:
                    proc = psutil.Process(p.pid)
                    proc.cpu_percent(None)
                    continue
                cpu, ram = round(proc.cpu_percent(None) / cores, 1), proc.memory_info().rss // 1048576
            except Exception:
                continue
            if time.time() < self._want:
                try:
                    r.mute(MUTE, 3)
                    for cmd in PROBES.get(r.server.get("engine"), []):
                        r.send(cmd, quiet=True)
                    if self._spark:
                        for name in sorted(r.players)[:20]:
                            r.send(f"spark ping --player {name}", quiet=True)
                except Exception:
                    pass
            else:
                self.tps = self.mspt = None             # stale numbers are worse than none
                if self.watch and self.unanswered < 3 and time.time() - self._asked >= WATCH_EVERY:
                    if self._asked and (not self.last_tps or self.last_tps[1] < self._asked):
                        self.unanswered += 1            # the last question got no answer
                    if self.unanswered < 3:
                        try:
                            r.mute(MUTE, 3)
                            for cmd in PROBES.get(r.server.get("engine"), []):
                                r.send(cmd, quiet=True)
                        except Exception:
                            pass
                        self._asked = time.time()
            self.history.append({"t": int(time.time()), "cpu": cpu, "ram": ram, "tps": self.tps, "mspt": self.mspt,
                                 "players": len(r.players)})

    def snapshot(self):
        r = self._runner
        last = self.history[-1] if self.history else {}
        return {"state": r.state, "name": r.server["name"] if r.server else "", "uptime": int(time.time() - r.since) if r.active else 0,
                "players": sorted(r.players), "pings": {n: self.pings.get(n.lower()) for n in r.players},
                "cpu": last.get("cpu"), "ram_mb": last.get("ram"), "ram_max_mb": int(r.server["ram_max"]) if r.server else None,
                "tps": self.tps, "mspt": self.mspt}
