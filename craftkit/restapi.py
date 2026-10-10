"""A small read-only web API for outside dashboards: GET /status, /metrics, /players, /history.

Every request needs the token (header "Authorization: Bearer <token>", or ?token=<token>). It listens on this PC
only unless LAN access is switched on.
"""
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class RestApi:
    def __init__(self, telemetry, spark=lambda: False):
        self._telemetry, self._spark = telemetry, spark
        self._server = None
        self.port, self.lan, self.error = 0, False, ""

    @property
    def running(self):
        return self._server is not None

    def start(self, port, token, lan=False):
        self.stop()
        t = self._telemetry
        spark = self._spark

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _reply(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                url = urlparse(self.path)
                given = self.headers.get("Authorization", "").removeprefix("Bearer ").strip() or parse_qs(url.query).get("token", [""])[0]
                if not token or not hmac.compare_digest(given.encode(), token.encode()):
                    return self._reply(401, {"error": "missing or wrong token"})
                t.want(spark())
                snap = t.snapshot()
                route = url.path.rstrip("/") or "/status"
                if route == "/status":
                    return self._reply(200, {k: snap[k] for k in ("state", "name", "uptime")} | {"online": len(snap["players"])})
                if route == "/metrics":
                    return self._reply(200, {k: snap[k] for k in ("state", "tps", "mspt", "cpu", "ram_mb", "ram_max_mb", "uptime")})
                if route == "/players":
                    return self._reply(200, {"online": len(snap["players"]), "players": [{"name": n, "ping": snap["pings"].get(n)} for n in snap["players"]]})
                if route == "/history":
                    return self._reply(200, {"every_seconds": 5, "samples": list(t.history)})
                self._reply(404, {"error": "unknown path", "paths": ["/status", "/metrics", "/players", "/history"]})

        try:
            self._server = ThreadingHTTPServer(("0.0.0.0" if lan else "127.0.0.1", int(port)), Handler)
        except OSError as e:
            self._server, self.error = None, f"Port {port} couldn't be opened ({e.strerror or e})"
            return False
        self.port, self.lan, self.error = int(port), bool(lan), ""
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return True

    def stop(self):
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
