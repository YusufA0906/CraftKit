"""The running server: one Java process, its console, and a clean way to stop it.

Only one server runs at a time. State changes are reported through emit(type="state", **status()):
starting / running / stopping / stopped / crashed. New console lines wait in the runner until drain() collects
them (the page's poll does), so a burst of output costs one event.
"""
import re
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

NO_WINDOW = 0x08000000
STOP_WAIT = 45                      # seconds a server gets to save and exit before it is killed
KEEP_LINES = 5000
# Aikar's flags: the garbage-collector settings most server hosts use
AIKAR = ["-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200", "-XX:+UnlockExperimentalVMOptions",
         "-XX:+DisableExplicitGC", "-XX:+AlwaysPreTouch", "-XX:G1NewSizePercent=30", "-XX:G1MaxNewSizePercent=40",
         "-XX:G1HeapRegionSize=8M", "-XX:G1ReservePercent=20", "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4",
         "-XX:InitiatingHeapOccupancyPercent=15", "-XX:G1MixedGCLiveThresholdPercent=90",
         "-XX:G1RSetUpdatingPauseTimePercent=5", "-XX:SurvivorRatio=32", "-XX:+PerfDisableSharedMem",
         "-XX:MaxTenuringThreshold=1", "-Dusing.aikars.flags=https://mcflags.emc.gs", "-Daikars.new.flags=true"]
# above 12 GB the same author recommends a larger young generation
AIKAR_BIG = {"-XX:G1NewSizePercent=30": "-XX:G1NewSizePercent=40", "-XX:G1MaxNewSizePercent=40": "-XX:G1MaxNewSizePercent=50",
             "-XX:G1HeapRegionSize=8M": "-XX:G1HeapRegionSize=16M", "-XX:G1ReservePercent=20": "-XX:G1ReservePercent=15",
             "-XX:InitiatingHeapOccupancyPercent=15": "-XX:InitiatingHeapOccupancyPercent=20"}
# the console is read as UTF-8, so Java is told to write it that way (the property names differ between Java versions)
UTF8 = ["-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8", "-Dsun.stdout.encoding=UTF-8", "-Dsun.stderr.encoding=UTF-8"]
_DONE = re.compile(r"\]:? Done \(")
_JOIN = re.compile(r"\]: (\w{1,16}) joined the game")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")          # colour codes some plugins print
_LEFT = re.compile(r"\]: (\w{1,16}) left the game")


def eula_accepted(folder):
    try:
        text = (Path(folder) / "eula.txt").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return bool(re.search(r"^\s*eula\s*=\s*true\s*$", text, re.I | re.M))


def accept_eula(folder):
    """Record that the owner agreed to Minecraft's EULA (only ever called from their click)."""
    stamp = time.strftime("%a %b %d %H:%M:%S %Y")
    (Path(folder) / "eula.txt").write_text(
        "#By changing the setting below to TRUE you are indicating your agreement to our EULA "
        f"(https://aka.ms/MinecraftEULA).\n#{stamp}\neula=true\n", encoding="utf-8")


def jvm_args(server):
    lo, hi = int(server["ram_min"]), int(server["ram_max"])
    args = [f"-Xms{min(lo, hi)}M", f"-Xmx{hi}M", *UTF8]
    if server.get("flags", True):
        args += [AIKAR_BIG.get(f, f) for f in AIKAR] if hi > 12288 else AIKAR
    return args + str(server.get("extra_args") or "").split()


def command(server, java):
    """The full command line that starts this server."""
    launch = server.get("launch") or {}
    cmd = [str(java), *jvm_args(server)]
    if launch.get("args"):
        if (Path(server["path"]) / "user_jvm_args.txt").exists():
            cmd.append("@user_jvm_args.txt")
        cmd.append("@" + launch["args"])
    elif launch.get("jar"):
        cmd += ["-jar", launch["jar"]]
    else:
        raise ValueError("This server has no jar to start. Pick its engine and version on the Servers page.")
    return cmd + ["nogui"]


class Runner:
    def __init__(self, emit):
        self._emit = emit
        self._proc = None
        self._lock = threading.Lock()
        self.server = None                  # the record of the server that is (or was last) running
        self.state = "stopped"
        self.since = 0
        self.players = set()
        self.exit_code = None
        self._killed = False                # the last run was ended by force, so it didn't save
        self.lines = deque(maxlen=KEEP_LINES)
        self._pending = []                  # lines the page hasn't fetched yet
        self._mute, self._mute_until = [], 0   # console lines to keep out of the view for a moment (telemetry's answers)
        self.on_line = []                   # callbacks(line) for other modules (players, telemetry, webhooks)
        self.on_state = []                  # callbacks(state, server)

    @property
    def active(self):
        return self.state in ("starting", "running", "stopping")

    def status(self):
        return {"state": self.state, "id": self.server["id"] if self.server else None,
                "name": self.server["name"] if self.server else "", "since": self.since,
                "players": sorted(self.players), "exit_code": self.exit_code, "killed": self._killed}

    def _out(self, line):
        self.lines.append(line)
        self._pending.append(line)

    def drain(self):
        """The console lines printed since the last call."""
        got, self._pending = self._pending, []
        return got

    def _set(self, state):
        self.state = state
        self._emit(type="state", **self.status())
        for fn in self.on_state:
            try:
                fn(state, self.server)
            except Exception:
                pass

    def start(self, server, java):
        with self._lock:
            if self.active:
                raise RuntimeError(f"{self.server['name']} is already running. Stop it first.")
            folder = Path(server["path"])
            if not folder.is_dir():
                raise FileNotFoundError(f"The server's folder is missing: {folder}")
            cmd = command(server, java)
            self.server, self.players, self.exit_code, self.since = server, set(), None, int(time.time())
            self.lines.clear()
            self._pending = []
            self._proc = subprocess.Popen(cmd, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                          bufsize=1, creationflags=NO_WINDOW)
            self._stop_asked = self._killed = False
            self._set("starting")
            threading.Thread(target=self._read, args=(self._proc,), daemon=True).start()
        return self.status()

    def _read(self, proc):
        for raw in proc.stdout:
            line = _ANSI.sub("", raw.rstrip("\r\n"))
            if not (time.time() < self._mute_until and any(rx.search(line) for rx in self._mute)):
                self._out(line)
            if self.state == "starting" and _DONE.search(line):
                self._set("running")
            m = _JOIN.search(line)
            if m:
                self.players.add(m.group(1))
                self._emit(type="state", **self.status())
            m = _LEFT.search(line)
            if m:
                self.players.discard(m.group(1))
                self._emit(type="state", **self.status())
            for fn in self.on_line:
                try:
                    fn(line)
                except Exception:
                    pass
        self.exit_code = proc.wait()
        self.players = set()
        self._proc = None
        # A server that quits by itself before it was ever up has failed to start, whatever exit code it gives
        # (Paper exits with 0 when its port is taken). One that was up and exits with 0 was stopped from inside the game.
        clean = self._stop_asked or (self.exit_code == 0 and self.state != "starting")
        self._set("stopped" if clean else "crashed")

    def wait_for(self, pattern, seconds):
        """Block until a console line matches the pattern (True), or the time runs out (False)."""
        seen, rx = threading.Event(), re.compile(pattern)

        def look(line):
            if rx.search(line):
                seen.set()

        self.on_line.append(look)
        try:
            return seen.wait(seconds)
        finally:
            self.on_line.remove(look)

    def mute(self, patterns, seconds):
        """Keep lines matching these patterns out of the console view for the next few seconds."""
        self._mute, self._mute_until = [re.compile(p) for p in patterns], time.time() + seconds

    def send(self, text, quiet=False):
        """Type a command into the server's console (quiet: without showing it in the console view)."""
        p = self._proc
        if not p or p.poll() is not None:
            raise RuntimeError("No server is running")
        text = text.strip().lstrip("/")
        if not quiet:
            self._out(f"> {text}")
        p.stdin.write(text + "\n")
        p.stdin.flush()

    def stop(self, wait=False):
        """Ask the server to save and exit; kill it if it hasn't after STOP_WAIT seconds."""
        p = self._proc
        if not p or p.poll() is not None:
            return
        self._stop_asked = True
        if self.state != "stopping":
            self._set("stopping")
            try:
                p.stdin.write("stop\n")
                p.stdin.flush()
            except (OSError, ValueError):
                pass

        def watch():
            try:
                p.wait(STOP_WAIT)
            except subprocess.TimeoutExpired:
                self._out("[CraftKit] The server didn't stop in time, so it was ended.")
                self._killed = True
                p.kill()

        t = threading.Thread(target=watch, daemon=True)
        t.start()
        if wait:
            t.join()
            deadline = time.time() + 5
            while self._proc is not None and time.time() < deadline:      # let the reader thread finish
                time.sleep(0.05)

    def kill(self):
        p = self._proc
        if p and p.poll() is None:
            self._stop_asked = self._killed = True
            self._out("[CraftKit] The server was ended by force.")
            p.kill()
