"""One CraftKit at a time. The first copy to start claims a name; a later one (a second double-click, or files dragged
onto the icon) hands its files to the first and exits, and the first comes to the front.

The hand-off is a named pipe on this PC only, carrying JSON ({"paths": [...]}): nothing is unpickled. Explorer can
start one copy per selected file, so paths that arrive close together are delivered as one batch.
"""
import ctypes
import getpass
import json
import re
import threading
import time
from multiprocessing.connection import Client, Listener

NAME = "CraftKit.App." + re.sub(r"\W", "_", getpass.getuser())      # per Windows account
GATHER = 0.5              # seconds to wait for more files from the same Explorer selection
MAX_MESSAGE = 1 << 20
ALREADY_EXISTS = 183
_held = []                # the mutex handle, kept for the life of the process


def _pipe():
    return rf"\\.\pipe\{NAME}"


def claim():
    """True for the first copy. A later copy gets False and should send() and exit."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel.CreateMutexW(None, False, "Local\\" + NAME)
    first = bool(handle) and ctypes.get_last_error() != ALREADY_EXISTS
    if handle:
        _held.append(handle)
    return first


def send(paths, wait=4.0):
    """Hand files to the copy that is already open (an empty list just brings it to the front). True when it took
    them; it may still be starting, so this retries for `wait` seconds."""
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)       # let the open copy come to the front
    except Exception:
        pass
    end = time.time() + wait
    while True:
        try:
            with Client(_pipe(), "AF_PIPE") as c:
                c.send_bytes(json.dumps({"paths": [str(p) for p in paths]}).encode())
            return True
        except OSError:
            if time.time() > end:
                return False
            time.sleep(0.25)


def listen(arrived):
    """Start answering later copies: arrived(paths) is called (on a background thread) once per batch."""
    listener = Listener(_pipe(), "AF_PIPE")
    pending, lock, timer = [], threading.Lock(), [None]

    def flush():
        with lock:
            paths, pending[:] = list(dict.fromkeys(pending)), []
        try:
            arrived(paths)
        except Exception:
            pass                    # a bad hand-off must not stop the listener

    def serve():
        while True:
            try:
                with listener.accept() as c:
                    got = json.loads(c.recv_bytes(MAX_MESSAGE))
                paths = [p for p in got.get("paths", []) if isinstance(p, str)][:500] if isinstance(got, dict) else []
            except Exception:
                continue            # another program poking the pipe, or a copy that died mid-send
            with lock:
                pending.extend(paths)
                if timer[0]:
                    timer[0].cancel()
                timer[0] = threading.Timer(GATHER, flush)
                timer[0].daemon = True
                timer[0].start()

    threading.Thread(target=serve, daemon=True).start()
    return listener
