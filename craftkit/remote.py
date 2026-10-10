"""The phone remote: a small web page, served on the home network, to watch and run the server from a phone.

It serves ui/remote.html and a few JSON routes. A visitor types the access code CraftKit shows (or opens the link
with the code in it, which the QR code holds); that is traded for a session cookie. Wrong codes are counted per
address, and five in a row lock that address out for five minutes.

It can also be reached from outside the home, but only while the owner has started a tunnel for it (outside is
True). Requests that came through the tunnel arrive from this PC itself with an X-Forwarded-For header; they are
refused unless outside is on, their wrong codes are counted per forwarded address and against a cap of their own
(so a stranger can't lock the owner out at home), and their sessions are short and end with the tunnel.
"""
import hmac
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import paths

LOCK_AFTER, LOCK_SECONDS = 5, 300
MAX_BODY = 4096
MAX_FAILS = 500                     # addresses remembered for their wrong codes
OUTSIDE_CAP = 30                    # wrong codes from outside, all callers together, per LOCK_SECONDS
SESSION_HOME, SESSION_OUTSIDE = 30 * 86400, 12 * 3600
_LOCAL = ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def qr_svg(text):
    """A QR code of the text as an SVG string ("" when the qrcode library is missing)."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return ""
    import io
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, border=2, box_size=10)
    buf = io.BytesIO()
    img.save(buf)
    svg = buf.getvalue().decode("utf-8")
    return svg[svg.index("<svg"):]                      # without the XML declaration, so it can sit inside a page


class Remote:
    """actions: {"state": fn() -> dict, "start": fn() -> dict, "stop": fn(), "command": fn(text) -> dict}."""

    def __init__(self, actions):
        self._actions = actions
        self._server = None
        self._sessions = {}                 # token -> (through the tunnel?, good until)
        self._fails = {}                    # address -> (count, time of the last wrong code)
        self._outside_fails = []            # times of the wrong codes that came through the tunnel
        self.outside = False                # the owner's tunnel is up: requests through it are let in
        self.port, self.error = 0, ""

    def allow_outside(self, on):
        """Let requests that come through the tunnel in (or stop, which also ends their sessions)."""
        self.outside = bool(on)
        if not on:
            self._sessions = {t: s for t, s in self._sessions.items() if not s[0]}

    @property
    def running(self):
        return self._server is not None

    def start(self, port, code):
        self.stop()
        remote = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 20                    # a caller that goes quiet doesn't keep a thread

            def log_message(self, *a):
                pass

            def _via_tunnel(self):
                """True for a request the tunnel program passed on (it runs on this PC and adds X-Forwarded-For)."""
                return self.client_address[0] in _LOCAL and bool(self.headers.get("X-Forwarded-For"))

            def _send(self, status, body, kind="application/json", cookie=None):
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
                if cookie:
                    out = self._via_tunnel()
                    secure = "; Secure" if out and self.headers.get("X-Forwarded-Proto", "").lower() == "https" else ""
                    self.send_header("Set-Cookie", f"ck={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_OUTSIDE if out else SESSION_HOME}{secure}")
                self.end_headers()
                self.wfile.write(data)

            def _authed(self):
                for part in self.headers.get("Cookie", "").split(";"):
                    k, _, v = part.strip().partition("=")
                    s = remote._sessions.get(v) if k == "ck" else None
                    if s and time.time() < s[1] and s[0] == self._via_tunnel():     # a session stays on the road it was made on
                        return True
                return False

            def _body(self):
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return {}
                if n < 0 or n > MAX_BODY:
                    return {}
                try:
                    got = json.loads(self.rfile.read(n) or b"{}")
                    return got if isinstance(got, dict) else {}
                except ValueError:
                    return {}

            def _shut(self):
                """True (and answered) when the request came through a tunnel the owner hasn't opened."""
                if self._via_tunnel() and not remote.outside:
                    self._send(403, {"error": "The remote isn't open to the outside right now."})
                    return True
                return False

            def do_GET(self):
                if self._shut():
                    return
                path = self.path.split("?")[0]
                if path == "/":
                    return self._send(200, (paths.UI / "remote.html").read_bytes(), "text/html; charset=utf-8")
                if path == "/state":
                    if not self._authed():
                        return self._send(401, {"error": "sign in"})
                    return self._send(200, remote._actions["state"]())
                self._send(404, {"error": "not found"})

            def do_POST(self):
                if self._shut():
                    return
                path, out, now = self.path.split("?")[0], self._via_tunnel(), time.time()
                who = "out:" + self.headers.get("X-Forwarded-For", "").split(",")[-1].strip()[:60] if out else self.client_address[0]
                # only this page may post here: a form on another site can't carry a JSON content type unnoticed,
                # and a script on another site announces itself in Origin
                if "application/json" not in self.headers.get("Content-Type", ""):
                    return self._send(415, {"error": "json only"})
                origin = self.headers.get("Origin")
                if origin and urlparse(origin).netloc.lower() != self.headers.get("Host", "").lower():
                    return self._send(403, {"error": "wrong origin"})
                body = self._body()
                if path == "/login":
                    count, last = remote._fails.get(who, (0, 0))
                    remote._outside_fails = [t for t in remote._outside_fails if now - t < LOCK_SECONDS]
                    if (count >= LOCK_AFTER and now - last < LOCK_SECONDS) or (out and len(remote._outside_fails) >= OUTSIDE_CAP):
                        return self._send(429, {"error": "Too many wrong codes. Try again in a few minutes."})
                    if hmac.compare_digest(str(body.get("code", "")).strip().upper().encode(), code.encode()):
                        remote._fails.pop(who, None)
                        token = secrets.token_urlsafe(24)
                        remote._sessions[token] = (out, now + (SESSION_OUTSIDE if out else SESSION_HOME))
                        return self._send(200, {"ok": True}, cookie=token)
                    if len(remote._fails) >= MAX_FAILS:
                        remote._fails.pop(next(iter(remote._fails)))
                    remote._fails[who] = (count + 1 if now - last < LOCK_SECONDS else 1, now)
                    if out:
                        remote._outside_fails.append(now)
                    return self._send(403, {"error": "That code isn't right."})
                if not self._authed():
                    return self._send(401, {"error": "sign in"})
                if path == "/start":
                    return self._send(200, remote._actions["start"]())
                if path == "/stop":
                    remote._actions["stop"]()
                    return self._send(200, {"ok": True})
                if path == "/command":
                    return self._send(200, remote._actions["command"](str(body.get("text", ""))[:300]))
                self._send(404, {"error": "not found"})

        try:
            self._server = ThreadingHTTPServer(("0.0.0.0", int(port)), Handler)
        except OSError as e:
            self._server, self.error = None, f"Port {port} couldn't be opened ({e.strerror or e})"
            return False
        self.port, self.error = int(port), ""
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return True

    def stop(self):
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        self._sessions.clear()
        self.outside = False
