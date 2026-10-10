"""Tunnels: share a server when the router can't forward a port, through playit.gg or ngrok.

Each tunnel is a small official program that CraftKit downloads into tools/ and runs; its output is read for the
link to claim (playit) and the public address players use.
"""
import io
import json
import os
import re
import subprocess
import threading
import time
import zipfile

from . import net, paths

NO_WINDOW = 0x08000000
TOOLS = paths.HOME / "tools"
PLAYIT_RELEASE = "https://api.github.com/repos/playit-cloud/playit-agent/releases/latest"
NGROK_ZIP = "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-windows-amd64.zip"
_CLAIM = re.compile(r"https://playit\.gg/claim/[\w\-]+")
_PLAYIT_ADDR = re.compile(r"\b([\w\-]+(?:\.[\w\-]+)*\.(?:joinmc\.link|ply\.gg|playit\.gg|at\.ply\.gg)(?::\d{2,5})?)\b")
_NGROK_ADDR = re.compile(r"tcp://([\w\-.]+:\d+)")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def ensure_playit(log=print, progress=lambda done, total: None):
    exe = TOOLS / "playit.exe"
    if not exe.exists():
        rel = net.get_json(PLAYIT_RELEASE, timeout=20)
        asset = next((a for a in rel["assets"] if re.search(r"windows.*(x86_64|amd64).*\.exe$", a["name"], re.I) and "signed" in a["name"].lower()), None) \
            or next((a for a in rel["assets"] if re.search(r"windows.*(x86_64|amd64).*\.exe$", a["name"], re.I)), None)
        if not asset:
            raise RuntimeError("playit.gg has no Windows download in its latest release")
        log(f"Downloading the playit.gg agent {rel.get('tag_name', '')} ...")
        net.download(asset["browser_download_url"], exe, progress=progress)
    return exe


def ensure_ngrok(log=print, progress=lambda done, total: None):
    exe = TOOLS / "ngrok.exe"
    if not exe.exists():
        log("Downloading ngrok ...")
        z = net.download(NGROK_ZIP, TOOLS / "ngrok.zip", progress=progress)
        try:
            with zipfile.ZipFile(io.BytesIO(z.read_bytes())) as f:
                exe.write_bytes(f.read("ngrok.exe"))
        finally:
            z.unlink(missing_ok=True)
    return exe


class Tunnel:
    """One running tunnel program. state: off | starting | claim (playit wants linking) | on | error.

    kind: playit or ngrok carry Minecraft (TCP); ngrok-http carries a web page (the phone remote) over HTTPS.
    event: the type of the events it reports with (the page treats "tunnel" events as Minecraft addresses)."""

    def __init__(self, kind, emit, event="tunnel"):
        self.kind, self._emit, self._event = kind, emit, event
        self._proc = None
        self._stopping = False
        self.state, self.address, self.claim, self.error, self.tail = "off", "", "", "", []

    def status(self):
        return {"kind": self.kind, "state": self.state, "address": self.address, "claim": self.claim, "error": self.error,
                "tail": self.tail[-6:]}

    def _set(self, **changes):
        for k, v in changes.items():
            setattr(self, k, v)
        self._emit(type=self._event, **self.status())

    def start(self, exe, port=25565, token=""):
        if self._proc and self._proc.poll() is None:
            return
        env = dict(os.environ)
        if self.kind.startswith("ngrok"):
            if not token:
                raise ValueError("Add your ngrok authtoken in Settings first")
            env["NGROK_AUTHTOKEN"] = token              # through the environment, so it never shows in a process list
            cmd = [str(exe), "tcp", str(int(port)), "--log", "stdout", "--log-format", "json"]
            if self.kind == "ngrok-http":               # no local inspector: it would keep the access code and session cookie
                cmd = [str(exe), "http", str(int(port)), "--inspect=false", "--log", "stdout", "--log-format", "json"]
        else:
            log = TOOLS / "playit.log"
            log.write_text("", encoding="utf-8")
            cmd = [str(exe), "--log-path", str(log)]
            threading.Thread(target=self._follow, args=(log,), daemon=True).start()
        self.tail, self._stopping = [], False
        self._proc = subprocess.Popen(cmd, cwd=TOOLS, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                      text=True, encoding="utf-8", errors="replace", env=env, creationflags=NO_WINDOW)
        self._set(state="starting", address="", claim="", error="")
        threading.Thread(target=self._read, args=(self._proc,), daemon=True).start()

    def _follow(self, log):
        """playit writes what it is doing to its log file; read that like its output."""
        at = 0
        time.sleep(1)
        while self._proc and self._proc.poll() is None:
            try:
                with open(log, encoding="utf-8", errors="replace") as f:
                    f.seek(at)
                    chunk = f.read()
                    at = f.tell()
            except OSError:
                chunk = ""
            for line in chunk.splitlines():
                self._line(line)
            time.sleep(1)

    def _read(self, proc):
        for raw in proc.stdout:
            self._line(raw)
        code = proc.wait()
        if self._proc is proc:
            self._proc = None
            self._set(state="off" if self._stopping else "error", address="",
                      error="" if self._stopping else (self.error or f"The tunnel program stopped (code {code}). " + " ".join(self.tail[-2:])))

    def _line(self, raw):
        line = _ANSI.sub("", raw).strip()
        if not line:
            return
        shown = line
        if self.kind.startswith("ngrok"):
            j = {}
            try:
                j = json.loads(line)
                shown = j.get("err") or j.get("msg") or line
                if j.get("lvl") in ("eror", "crit") and j.get("err") and j.get("err") != "<nil>":
                    self.error = str(j["err"])[:300]
            except ValueError:
                pass
            if self.kind == "ngrok-http":               # only the line that announces the tunnel: other lines hold https links too
                url = str(j.get("url") or "") if isinstance(j, dict) and j.get("msg") == "started tunnel" else ""
                if url.startswith("https://") and url != self.address:
                    self._set(state="on", address=url)
            else:
                m = _NGROK_ADDR.search(line)
                if m and m.group(1) != self.address:
                    self._set(state="on", address=m.group(1))
        else:
            c = _CLAIM.search(line)
            if c and c.group(0) != self.claim:
                self._set(state="claim", claim=c.group(0))
            m = _PLAYIT_ADDR.search(line)
            if m and "claim" not in line and m.group(1) != self.address:
                self._set(state="on", address=m.group(1), claim="")
        self.tail = (self.tail + [shown[:200]])[-20:]

    def stop(self):
        p = self._proc
        if p and p.poll() is None:
            self._stopping = True
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
