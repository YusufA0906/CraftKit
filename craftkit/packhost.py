"""Serves a server's resource pack to its players.

Minecraft downloads a server's resource pack from a link in server.properties, so the zip has to be reachable over
HTTP. This is the smallest possible web server for that: it answers GET for the exact paths it was given
(/<server id>/<sha1>.zip) and nothing else, and it only runs while a server that has a pack is running.
"""
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEFAULT_PORT = 25591


class PackHost:
    def __init__(self):
        self._srv = None
        self._files = {}                    # url path -> file on disk
        self.port = None
        self.error = ""

    @property
    def running(self):
        return self._srv is not None

    def serve(self, files, port):
        """Answer for exactly these paths ({"/id/sha1.zip": path}) on this port. Returns True when it is listening."""
        self._files = {k: Path(v) for k, v in files.items()}
        if self._srv and self.port == port:
            return True
        self.stop(keep=True)
        host = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 30

            def log_message(self, *args):
                pass

            def _answer(self, body):
                f = host._files.get(self.path)
                if not f or not f.is_file():
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(f.stat().st_size))
                self.end_headers()
                if body:
                    with open(f, "rb") as src:
                        shutil.copyfileobj(src, self.wfile)

            def do_GET(self):
                self._answer(True)

            def do_HEAD(self):
                self._answer(False)

        try:
            self._srv = ThreadingHTTPServer(("0.0.0.0", int(port)), Handler)
        except OSError:
            self._srv, self.error = None, f"Port {port} is in use by another program. Pick another port for the resource pack."
            return False
        self._srv.daemon_threads = True
        self.port, self.error = int(port), ""
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        return True

    def stop(self, keep=False):
        srv, self._srv = self._srv, None
        if not keep:
            self._files = {}
        if srv:
            srv.shutdown()
            srv.server_close()
