"""Bridge between the web-style UI (ui/) and CraftKit's Python side.

The page calls methods of Api through pywebview (window.pywebview.api.<name>). Quick calls return
JSON straight away; anything that happens later (server output, state changes) is queued as an event
and picked up by poll(), which the page calls a few times a second.
"""
import json
import os
import queue
import re
import subprocess
import threading
import time
from pathlib import Path

from . import (alerts, backups, browse, challenges, client, configs, content, crash, curseforge, ddns, engines, files, hangar, history, jarpatch, java, look, modrinth, nbtedit, net, packhost, packs, paths, players, portable, presets, props,
               regions, remote, restapi, runner, servers, spiget, stats, telemetry, titlebar, transfer, tuning, tunnels, upnp, webhooks, webmap, worlds)

ROOT = paths.HOME                  # settings and the default servers folder live here
SETTINGS = paths.SETTINGS
DEFAULT_SERVERS = paths.SERVERS
WINDOW_PRESETS = {"compact": (1100, 720), "standard": (1240, 840), "large": (1440, 960), "xl": (1680, 1050)}
WINDOW_MODES = ("remember", *WINDOW_PRESETS, "maximized", "custom")
MIN_WINDOW = (900, 640)
THEMES = ("light", "dark", "glass", "system")       # the same list as THEMES in ui/app.js
BACKDROPS = ("aurora", "mist", "cabin", "moonlight", "sunset")     # the Glass theme's pictures, as BACKDROPS in ui/app.js
CANVAS = {"light": "#eceef1", "dark": "#060708"}     # --canvas in ui/app.css: the page colour the title bar takes
GLASS_BACKDROP = "#1c2334"                           # --backdrop in ui/app.css: behind the Glass picture
TASKBAR = 48                      # leave room for the Windows taskbar
_JOIN = re.compile(r"\]: (\w{1,16}) joined the game")
_LEFT = re.compile(r"\]: (\w{1,16}) left the game")
_SPARK_LINK = re.compile(r"https://spark\.lucko\.me/\w+")
_STAMPED = re.compile(r"^\[\d{2}:\d{2}:\d{2}")
_PAPER_FACT = re.compile(r"\]: (Chunks in .*|Total.*|No entities found\.|\s*\d+ .*|.*minecraft:\w+.*)$")
_CHUNKY = re.compile(r"\[Chunky\] Task running for (\S+)\. Processed: (\d+) chunks \(([\d.]+)%\), ETA: ([\d:]+)")


class Api:
    def __init__(self):
        self._window = None                 # set by the launcher (needed for the folder dialog)
        self._tray = None                   # set by the launcher once the tray icon is up (None when there is none)
        self._events = queue.Queue()
        self._lock = threading.Lock()
        self._task = None                   # label of the background task that is running (one at a time)
        self._task_cancel = False
        self._runner = runner.Runner(self._emit)
        self._runner.on_line.append(self._watch_line)
        self._pregen = None                 # the Chunky task the page shows: {world, percent, eta, done}
        self._runner.on_state.append(self._on_state)
        self._telemetry = telemetry.Telemetry(self._runner)
        self._rest = restapi.RestApi(self._telemetry, lambda: bool(self._runner.server and self._helpers(self._runner.server)["spark"]))
        self._tunnels = {k: tunnels.Tunnel(k, self._emit) for k in ("playit", "ngrok")}
        self._lag = None                    # the lag report being gathered: {state, started, seconds, health, facts, link}
        self._trim = None                   # the last trim analysis: {server, world, plan}
        self._crashes = []                  # when the running server crashed lately (auto-restart gives up after three)
        self._upnp_ports = set()            # ports CraftKit opened on the router (closed again when the server stops)
        self._ddns = ddns.Updater(self._ddns_conf)
        self._packhost = packhost.PackHost()  # serves the running server's resource pack, when it has one
        self._alerts = alerts.Alerts(self._runner, self._telemetry, lambda: self._load().get("alerts"), self._alert)
        self._hooks_migrate()
        self._updates = {}                  # server id -> how many content updates wait (content_updates)
        self._updates_busy = set()
        self._api_apply()
        self._remote = remote.Remote({"state": self._remote_state, "start": self._remote_start, "stop": self.stop_server,
                                      "command": self.send_command})
        self._remote_tunnel = tunnels.Tunnel("ngrok-http", self._remote_tunnel_event, event="remote_tunnel")
        self._remote_apply()
        threading.Thread(target=self._schedule_loop, daemon=True).start()

    # ---------- settings ----------

    def _load(self):
        try:
            s = json.loads(SETTINGS.read_text(encoding="utf-8"))
        except Exception:
            s = {}
        if s.get("theme") not in THEMES:
            s["theme"] = "system"
        if s.get("backdrop") not in BACKDROPS:
            s["backdrop"] = BACKDROPS[0]
        if s.get("window") not in WINDOW_MODES:
            s["window"] = "remember"
        size = s.get("window_size")
        if not (isinstance(size, list) and len(size) == 2 and all(isinstance(n, int) for n in size)):
            s["window_size"] = list(WINDOW_PRESETS["standard"])
        s["window_max"] = bool(s.get("window_max"))
        s["notify"] = bool(s.get("notify", True))
        s["tray"] = bool(s.get("tray", False))
        folder = Path(s.get("servers_dir") or DEFAULT_SERVERS)
        if not folder.is_absolute() or not folder.parent.exists():       # the folder was moved or renamed
            folder = DEFAULT_SERVERS
        s["servers_dir"] = str(folder)
        return s

    def _save(self, s):
        with self._lock:
            files.write_atomic(SETTINGS, json.dumps(s, indent=1))

    def get_settings(self):
        s = self._load()
        return {"theme": s["theme"], "backdrop": s["backdrop"], "notify": s["notify"], "tray": s["tray"], "has_tray": self._tray is not None,
                "has_curseforge_key": bool(s.get("curseforge_key")),
                "has_ngrok_token": bool(s.get("ngrok_token")), "has_duckdns_token": bool(s.get("duckdns_token")),
                "servers_dir": s["servers_dir"], "default_servers_dir": str(DEFAULT_SERVERS),
                "version": paths.VERSION, "app_folder": str(ROOT), "frozen": paths.FROZEN,
                "window": s["window"], "window_size": s["window_size"], "window_presets": WINDOW_PRESETS,
                "window_min": MIN_WINDOW, "screen": _screen(), "window_now": self._window_now()}

    def set_settings(self, changes):
        s = self._load()
        for k, v in changes.items():
            if k == "theme" and v in THEMES:
                s["theme"] = v
            elif k == "backdrop" and v in BACKDROPS:
                s["backdrop"] = v
            elif k in ("notify", "tray"):
                s[k] = bool(v)
            elif k in ("curseforge_key", "ngrok_token"):
                s[k] = str(v).strip()
            elif k == "client_launcher_dir":                  # "" = the standard one
                s[k] = str(v or "").strip()
            elif k == "servers_dir":
                s["servers_dir"] = str(v or DEFAULT_SERVERS)
            elif k == "window" and v in WINDOW_MODES:
                s["window"] = v
            elif k == "window_size":
                s["window_size"] = list(_fit(int(v[0]), int(v[1])))
        self._save(s)
        return True

    # ---------- export and import of the settings and the server list ----------

    def settings_export(self, secrets=False):
        """Save the settings and the list of servers as one zip. secrets: also the keys, tokens, access code and webhook links."""
        import webview

        if not self._window:
            return {"cancelled": True}
        got = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=f"CraftKit settings {time.strftime('%Y-%m-%d')}.zip",
                                              file_types=("Zip files (*.zip)",))
        if not got:
            return {"cancelled": True}
        return self.settings_export_to(got if isinstance(got, str) else got[0], secrets)

    def settings_export_to(self, path, secrets=False):
        try:
            dest = Path(path).with_suffix(".zip")
            info = portable.export(dest, json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}, servers.load(), bool(secrets))
        except Exception as e:
            return {"error": _short(e)}
        return {"exported": str(dest), "servers": info["servers"], "secrets": info["secrets"]}

    def settings_import(self, path=None):
        """Take the settings and servers from an exported zip. The present files are copied aside first; servers already in
        the list stay as they are, and servers whose folders aren't on this PC are left out and named."""
        import webview

        if not path:
            if not self._window:
                return {"cancelled": True}
            got = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Zip files (*.zip)",))
            if not got:
                return {"cancelled": True}
            path = got[0]
        if self._task:
            return {"error": f"Wait for \"{self._task}\" to finish first."}
        try:
            got = portable.read(path)
            kept = portable.keep_copy(ROOT / "backups")
            now = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
            self._save(portable.merge_settings(now, got["settings"]))
            self._save(self._load())                       # through the usual clean-up of theme, window and folder
            added, missing = servers.merge(got["servers"], _ram_total())
            self._hooks_migrate()
            self._api_apply()
            self._remote_apply()
        except Exception as e:
            return {"error": _short(e)}
        return {"imported": True, "added": added, "missing": missing, "kept_copy": str(kept), "secrets": bool(got["info"].get("secrets"))}

    def _notify(self, title, text):
        """A Windows notification from the tray icon, unless they are switched off in Settings."""
        if self._tray and self._load()["notify"]:
            self._tray.notify(title, text)

    # ---------- window size ----------

    def window_geometry(self):
        """(width, height, maximized) to open the window with, from the Window size setting."""
        s = self._load()
        mode = s["window"]
        if mode in WINDOW_PRESETS:
            w, h = WINDOW_PRESETS[mode]
        else:
            w, h = s["window_size"]
        maximized = mode == "maximized" or (mode == "remember" and s["window_max"])
        return (*_fit(w, h), maximized)

    def apply_window(self):
        """Resize the open window to the setting now (and centre it)."""
        if not self._window:
            return {"applied": False}
        w, h, maximized = self.window_geometry()
        try:
            if maximized:
                self._window.maximize()
            else:
                self._window.restore()
                self._window.resize(w, h)
                sw, sh = _screen()
                self._window.move(max(0, (sw - w) // 2), max(0, (sh - TASKBAR - h) // 2))
        except Exception as e:
            return {"applied": False, "error": _short(e)}
        return {"applied": True, "width": w, "height": h, "maximized": maximized}

    def _window_now(self):
        try:
            return [self._window.width, self._window.height] if self._window else None
        except Exception:
            return None

    def _watch_window(self):
        """Remember the size the window is closed at (for "Remember last size")."""
        state = {"size": None, "max": self.window_geometry()[2]}

        def resized(width, height):
            if not state["max"] and width >= MIN_WINDOW[0] and height >= MIN_WINDOW[1]:
                state["size"] = (width, height)

        def maximized():
            state["max"] = True
            self._emit(type="window", maximized=True)        # the page's own title bar shows the other button

        def restored():
            state["max"] = False
            self._emit(type="window", maximized=False)

        def closing():
            s = self._load()
            if s["window"] == "remember":
                if state["size"]:
                    s["window_size"] = list(_fit(*state["size"]))
                s["window_max"] = state["max"]
                self._save(s)

        ev = self._window.events
        ev.resized += resized
        ev.maximized += maximized
        ev.restored += restored
        ev.closing += closing

    # ---------- title bar ----------

    def window_tint(self, theme, backdrop=""):
        """Colour the window's edge like the page inside it (the page calls this with the theme it drew: light, dark
        or glass). Where Windows still draws the title bar (craftkit/titlebar.py couldn't take it off), that too."""
        if theme == "glass":
            color = self._picture_top(backdrop if backdrop in BACKDROPS else BACKDROPS[0])
        else:
            color = CANVAS.get(theme)
        return {"applied": bool(color) and self._tint(color, bare=theme == "glass" and titlebar.own(self._window))}

    def window_chrome(self):
        """Whether the page draws the title bar itself (craftkit/titlebar.py), and how the window stands."""
        own = bool(self._window) and titlebar.own(self._window)
        return {"own": own, "maximized": own and titlebar.maximized(self._window)}

    def window_button(self, which):
        """The page's own minimise, maximise and close buttons. Closing goes the usual way: with a server running,
        or Keep running in the tray on, the window hides instead."""
        if not self._window:
            return {"done": False}
        try:
            if which == "min":
                self._window.minimize()
            elif which == "max":
                self._window.restore() if titlebar.maximized(self._window) else self._window.maximize()
            elif which == "close":
                threading.Thread(target=self._window.destroy, daemon=True).start()     # not while this call waits
            else:
                return {"done": False}
        except Exception as e:
            return {"done": False, "error": _short(e)}
        return {"done": True}

    def window_edge(self, edge):
        """Resize by the top edge or a top corner (the pointer went down on the page's strip there)."""
        return {"done": bool(self._window) and titlebar.resize_from(self._window, edge)}

    def _picture_top(self, backdrop):
        """The colour along the top edge of a Glass picture, as the window shows it (centred, filling the window)."""
        try:
            from PIL import Image

            name = "glass" if backdrop == "aurora" else backdrop
            with Image.open(paths.UI / "themes" / f"{name}.jpg") as im:
                im = im.convert("RGB")
                w, h = im.size
                ww, wh = self._window_now() or (w, h)
                scale = max(ww / w, wh / h)              # background-size: cover
                see_w, see_h = min(w, ww / scale), min(h, wh / scale)
                left, top = int((w - see_w) / 2), int((h - see_h) / 2)
                strip = im.crop((left, top, max(left + 1, int(left + see_w)), min(h, top + max(2, h // 100))))
                r, g, b = strip.resize((1, 1), Image.BOX).getpixel((0, 0))
            return f"#{r:02x}{g:02x}{b:02x}"
        except Exception:
            return GLASS_BACKDROP

    def _tint(self, color, bare=False):
        """Give the title bar, its text and the window's edge one colour (Windows 11; older ones keep their own).
        `bare` leaves the edge line out, for a page that is a picture up to the edge."""
        if not self._window or not re.fullmatch(r"#[0-9a-fA-F]{6}", color or ""):
            return False
        try:
            import ctypes

            try:
                hwnd = self._window.native.Handle.ToInt64()
            except Exception:                   # no handle to read: look the window up by its title
                hwnd = ctypes.windll.user32.FindWindowW(None, "CraftKit")
            if not hwnd:
                return False
            r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
            dark = (r * 299 + g * 587 + b * 114) / 1000 < 140
            text = (0xE7, 0xE8, 0xEB) if dark else (0x1F, 0x20, 0x23)

            def put(attribute, value):
                value = ctypes.c_uint(value)
                return ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attribute, ctypes.byref(value),
                                                                  ctypes.sizeof(value))

            ref = lambda rgb: rgb[0] | rgb[1] << 8 | rgb[2] << 16        # COLORREF is 0x00BBGGRR
            put(20, int(dark))                                            # DWMWA_USE_IMMERSIVE_DARK_MODE: light buttons
            put(34, 0xFFFFFFFE if bare else ref((r, g, b)))               # DWMWA_BORDER_COLOR (or DWMWA_COLOR_NONE)
            put(36, ref(text))                                            # DWMWA_TEXT_COLOR
            return put(35, ref((r, g, b))) == 0                           # DWMWA_CAPTION_COLOR
        except Exception:
            return False

    # ---------- folders ----------

    def choose_servers_dir(self):
        import webview

        if not self._window:
            return None
        got = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=self._load()["servers_dir"])
        if got:
            folder = got[0] if isinstance(got, (list, tuple)) else got
            self.set_settings({"servers_dir": folder})
            return folder
        return None

    def open_servers_dir(self):
        d = Path(self._load()["servers_dir"])
        d.mkdir(parents=True, exist_ok=True)
        os.startfile(d)
        return True

    def open_app_folder(self):
        os.startfile(ROOT)
        return True

    def pick_folder(self):
        import webview

        if not self._window:
            return None
        got = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return (got[0] if isinstance(got, (list, tuple)) else got) if got else None

    # ---------- single player ----------

    def _launcher(self):
        return Path(self._load().get("client_launcher_dir") or client.default_launcher())

    def client_info(self):
        d = self._launcher()
        problem = client.check_launcher(d)
        return {"launcher": str(d), "default_launcher": str(client.default_launcher()), "problem": problem,
                "running": client.launcher_running(), "setups": [] if problem else client.setups(d)}

    def client_install(self, o):
        """o: {loader, mc, name, game}; installs the loader into the launcher folder and adds an entry for it."""
        loader, mc, name = o.get("loader"), str(o.get("mc") or ""), str(o.get("name") or "").strip()[:60]
        game = str(o.get("game") or "").strip()
        if loader not in client.LOADERS or not mc:
            return {"error": "Pick a mod loader and a Minecraft version."}
        if game and not Path(game).is_absolute():
            return {"error": "Choose the game folder with the Choose button."}
        d = self._launcher()
        problem = client.check_launcher(d)
        if problem:
            return {"error": problem}
        if client.launcher_running():
            return {"error": "Close the Minecraft Launcher first. It rewrites its list of entries when it closes, which would undo this."}
        name = name or f"{client.LOADERS[loader]} {mc}"

        def work(log, progress, cancelled):
            runtime = java.ensure(engines.java_major(mc), log, progress, cancelled)
            return {"client": client.install(loader, mc, d, game or None, name, runtime, log, progress, cancelled)}

        return self._run_task(f"Setting up {name}", work)

    def client_remove(self, key):
        if client.launcher_running():
            return {"error": "Close the Minecraft Launcher first. It rewrites its list of entries when it closes, which would undo this."}
        try:
            client.remove(self._launcher(), str(key))
        except Exception as e:
            return {"error": _short(e)}
        return {"removed": True}

    def open_local(self, url):
        """Open a page served by this PC (the web map) in the browser."""
        if re.fullmatch(r"http://(localhost|127\.0\.0\.1|\d+\.\d+\.\d+\.\d+):\d{2,5}/?", str(url)):
            os.startfile(url)
            return True
        return False

    def open_url(self, url):
        if str(url).startswith("https://"):
            os.startfile(url)
            return True
        return False

    # ---------- background tasks (downloads, installs) ----------

    def _run_task(self, label, fn):
        """Run fn(log, progress, cancelled) on a thread, one task at a time; it reports through "task" events."""
        with self._lock:
            if self._task:
                return {"error": f"Wait for \"{self._task}\" to finish first."}
            self._task = label
        self._task_cancel = False

        def work():
            log = lambda text: self._emit(type="task", state="log", label=label, text=str(text))
            progress = lambda done, total: self._emit(type="task", state="progress", label=label, done=done, total=total)
            try:
                result = fn(log, progress, lambda: self._task_cancel)
                self._task = None
                self._emit(type="task", state="done", label=label, result=result)
            except net.Cancelled:
                self._task = None
                self._emit(type="task", state="cancelled", label=label)
            except Exception as e:
                self._task = None
                self._emit(type="task", state="error", label=label, text=_short(e))

        self._emit(type="task", state="start", label=label)
        threading.Thread(target=work, daemon=True).start()
        return {"started": True}

    def cancel_task(self):
        self._task_cancel = True
        return True

    # ---------- servers ----------

    def list_servers(self):
        s = self._load()
        return {"servers": servers.load(), "current": s.get("current"), "status": self._runner.status(),
                "engines": engines.ENGINES, "ram_total": _ram_total(), "task": self._task}

    def set_current(self, server_id):
        s = self._load()
        s["current"] = server_id
        self._save(s)
        return True

    def engine_versions(self, engine, snapshots=False):
        try:
            return {"versions": engines.versions(engine, bool(snapshots))}
        except Exception as e:
            return {"error": _short(e)}

    def inspect_folder(self, path):
        p = Path(path or "")
        if not p.is_dir():
            return {"error": "That folder doesn't exist."}
        return {**servers.detect(p), "path": str(p), "name": p.name}

    def import_server(self, o):
        """o: {path, name, engine, mc, build, jar}; adds an existing folder to the list as it is."""
        try:
            found = servers.detect(o["path"])
            launch = {"jar": o["jar"]} if o.get("jar") else found["launch"]
            s = servers.add(o.get("name") or "", o["path"], o.get("engine") or found["engine"] or "vanilla",
                            o.get("mc") or found["mc"], o.get("build") or found["build"], launch)
        except Exception as e:
            return {"error": _short(e)}
        self.set_current(s["id"])
        return {"server": s}

    def wizard_options(self):
        return presets.options()

    def wizard_plan(self, o):
        """What the wizard's answers would set: o is {style, size, engine, friends_only}."""
        try:
            return presets.build(o.get("style"), o.get("size"), _ram_total(), o.get("engine") or "", o.get("friends_only", True))
        except ValueError as e:
            return {"error": _short(e)}

    def create_server(self, o):
        """o: {name, engine, mc}; makes a new folder under the servers folder and installs the engine there.
        With {style, size, friends_only} (the wizard), the play style's settings and memory are set as well."""
        name, engine, mc, plan = str(o.get("name") or "").strip(), o.get("engine"), o.get("mc"), None
        if o.get("style"):
            plan = self.wizard_plan(o)
            if plan.get("error"):
                return plan
            engine = plan["engine"]
        if not name or engine not in engines.ENGINES or not mc:
            return {"error": "Give the server a name, an engine and a version."}

        def work(log, progress, cancelled):
            folder = servers.free_folder(self._load()["servers_dir"], name)
            runtime = java.ensure(engines.java_major(mc), log, progress, cancelled)
            try:
                info = engines.install(engine, mc, folder, runtime, log, progress, cancelled)
            except BaseException:
                if folder.is_dir() and not any(p.is_dir() for p in folder.iterdir()):      # nothing but our downloads
                    for p in folder.iterdir():
                        p.unlink()
                    folder.rmdir()
                raise
            more = {}
            for ch in (o.get("challenges") or []) if plan and plan["engine"] == "paper" else []:
                if "LibsDisguises" in challenges.add(folder, str(ch)):
                    challenges.fetch_libsdisguises(folder, log, progress, cancelled)
            if plan:
                props.write(folder, plan["props"])
                more = {"ram_min": plan["ram_min"], "ram_max": plan["ram_max"], "wizard": {k: props._text(v) for k, v in plan["props"].items()}}
            s = servers.add(name, folder, info["engine"], info["mc"], info["build"], info["launch"], **more)
            self.set_current(s["id"])
            left_out = []                                  # a starter plugin with no version for this Minecraft doesn't stop the server being made
            titles = {i: n for i, n, _ in presets.STARTERS}
            for slug in [x for x in (o.get("plugins") or []) if x in titles] if plan and info["engine"] == "paper" else []:
                if cancelled():
                    break
                try:
                    self._install_items(s, "plugin", modrinth.resolve(slug, "paper", info["mc"], "plugin"), log, progress, cancelled)
                except net.Cancelled:
                    break
                except Exception as e:
                    left_out.append(f"{titles[slug]}: {_short(e)}")
            return {"server": s, "style": plan["style"] if plan else "", "left_out": left_out}

        return self._run_task(f"Creating {name}", work)

    def _wizard_check(self, server):
        """After a wizard-made server's first start: tell the page which of the wizard's settings the server didn't keep."""
        try:
            s = servers.get(server["id"])
            wanted = s.get("wizard")
            if not wanted:
                return
            time.sleep(3)                                  # the server rewrites its settings file while it starts
            servers.update(s["id"], wizard=None)
            gone = presets.dropped(wanted, props.read(s["path"]))
            if gone:
                self._emit(type="wizard", name=s["name"], dropped=gone)
        except Exception:
            pass

    def change_engine(self, server_id, engine, mc):
        """Install another engine or version into a server's folder. The worlds are zipped first."""
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        if self._runner.active and self._runner.server["id"] == server_id:
            return {"error": "Stop the server before changing its engine or version."}
        if engine not in engines.ENGINES or not mc:
            return {"error": "Pick an engine and a version."}

        def work(log, progress, cancelled):
            runtime = java.ensure(engines.java_major(mc), log, progress, cancelled)
            saved = backups.snapshot(s["path"], f"before-{engine}-{mc}", log)
            info = engines.install(engine, mc, s["path"], runtime, log, progress, cancelled)
            old, new = (s.get("launch") or {}).get("jar"), info["launch"].get("jar")
            if engine == s["engine"] and engine in ("paper", "fabric") and old and new and old != new:
                try:
                    files.recycle(Path(s["path"]) / old)               # the build this one replaces
                except OSError:
                    pass
            got = servers.update(server_id, engine=info["engine"], mc=info["mc"], build=info["build"], launch=info["launch"])
            return {"server": got, "backup": str(saved) if saved else "", "updated": engine == s["engine"] and mc == s["mc"]}

        return self._run_task(f"Switching {s['name']} to {engines.ENGINES[engine]} {mc}", work)

    def update_server(self, server_id, changes):
        ok = {}
        total = _ram_total()
        for k, v in changes.items():
            if k == "name" and str(v).strip():
                ok["name"] = str(v).strip()[:60]
            elif k in ("ram_min", "ram_max"):
                ok[k] = max(512, min(int(v), total))
            elif k in ("flags", "auto_restart"):
                ok[k] = bool(v)
            elif k == "extra_args":
                ok["extra_args"] = str(v).strip()
            elif k == "jar":
                ok["launch"] = {"jar": str(v)}
            elif k in ("engine", "mc") and v:                     # correcting what an import guessed; installs nothing
                ok[k] = str(v)
        try:
            s = servers.update(server_id, **ok)
            if s["ram_min"] > s["ram_max"]:
                s = servers.update(server_id, ram_min=s["ram_max"])
        except KeyError as e:
            return {"error": _short(e)}
        return {"server": s}

    def remove_server(self, server_id):
        if self._runner.active and self._runner.server["id"] == server_id:
            return {"error": "Stop the server first."}
        servers.remove(server_id)
        return {"removed": True}

    def open_server_folder(self, server_id):
        try:
            os.startfile(servers.get(server_id)["path"])
        except Exception as e:
            return {"error": _short(e)}
        return True

    # ---------- running ----------

    def start_server(self, server_id, force=False):
        """Start a server. Unless force is set, it first names installed mods or plugins that can't work on it."""
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        if self._runner.active:
            return {"error": f"{self._runner.server['name']} is running. Only one server runs at a time."}
        if not s.get("launch"):
            return {"error": "This server has no jar to start. Pick its engine and version on the Servers page."}
        if not runner.eula_accepted(s["path"]):
            return {"need_eula": True}
        if not s.get("mc") and not s.get("java"):
            return {"error": "Set this server's Minecraft version on the Servers page, so the right Java can be used."}
        kind = content.kind_for(s["engine"])
        if kind and not force:
            try:
                bad = [{"file": it["file"], "name": it["name"], "text": p["text"]} for it in content.check(s, kind, online=False)
                       for p in it["problems"] if p["level"] == "bad"]
            except Exception:
                bad = []
            if bad:
                return {"problems": bad, "kind": kind}
        major = engines.java_major(s["mc"])

        def work(log, progress, cancelled):
            exe = s.get("java") or java.ensure(major, log, progress, cancelled)
            self._runner.start(s, exe)
            return {"started": True}

        return self._run_task(f"Starting {s['name']}", work)

    def accept_eula(self, server_id):
        """Called when the owner agrees to Minecraft's EULA in the dialog."""
        try:
            runner.accept_eula(servers.get(server_id)["path"])
        except Exception as e:
            return {"error": _short(e)}
        return True

    def stop_server(self):
        self._runner.stop()
        return True

    def kill_server(self):
        self._runner.kill()
        return True

    def send_command(self, text):
        try:
            self._runner.send(str(text))
        except Exception as e:
            return {"error": _short(e)}
        return True

    def console_tail(self):
        self._runner.drain()                 # the page is about to get everything, so nothing is "new"
        return {"lines": list(self._runner.lines), "status": self._runner.status()}

    def _live(self, server_id):
        """True when this server is the one that is up right now."""
        return self._runner.state in ("starting", "running") and self._runner.server["id"] == server_id

    # ---------- server.properties ----------

    def get_properties(self, server_id):
        try:
            folder = Path(servers.get(server_id)["path"])
        except KeyError as e:
            return {"error": _short(e)}
        f = folder / props.NAME
        return {"exists": f.exists(), "values": props.read(folder), "fields": props.fields(), "live": self._live(server_id),
                "raw": f.read_text(encoding="utf-8", errors="replace") if f.exists() else ""}

    def set_properties(self, server_id, changes):
        try:
            values = props.write(servers.get(server_id)["path"], changes)
        except Exception as e:
            return {"error": _short(e)}
        return {"values": values, "live": self._live(server_id)}

    def set_properties_raw(self, server_id, text):
        try:
            folder = Path(servers.get(server_id)["path"])
            if (folder / props.NAME).exists():
                configs.keep_copy(folder, folder / props.NAME)
            (folder / props.NAME).write_text(str(text).replace("\r\n", "\n"), encoding="utf-8")
        except Exception as e:
            return {"error": _short(e)}
        return {"values": props.read(folder), "live": self._live(server_id)}

    # ---------- players ----------

    def players_overview(self, server_id):
        try:
            s = servers.get(server_id)
            live = self._live(server_id)
            return {**players.overview(s["path"], self._runner.players if live else ()), "live": live}
        except Exception as e:
            return {"error": _short(e)}

    def player_change(self, server_id, which, name, add, reason=""):
        """Put a player on, or take them off, the whitelist / ops / banned list."""
        if which not in players.LISTS:
            return {"error": "Unknown list"}
        try:
            s = servers.get(server_id)
            live = self._live(server_id)
            players.change(s["path"], which, str(name), bool(add), str(reason or ""), self._runner.send if live else None)
        except Exception as e:
            return {"error": _short(e)}
        return {"live": live}

    def player_kick(self, server_id, name, reason=""):
        try:
            if not self._live(server_id):
                return {"error": "The server isn't running."}
            return self.send_command(players.command("kick", name, reason=reason))
        except ValueError as e:
            return {"error": _short(e)}

    def player_action(self, server_id, name, action, args=None):
        """Something done to a player who is online: game mode, teleport, give an item, send a private message."""
        a = {k: v for k, v in (args or {}).items() if k in ("mode", "to", "x", "y", "z", "item", "count", "text")}
        try:
            s = servers.get(server_id)
            if action not in ("gamemode", "tp", "give", "tell"):
                raise ValueError("Unknown action")
            if self._runner.state != "running" or self._runner.server["id"] != server_id:
                raise ValueError("The server isn't running.")
            if str(name).lower() not in {p.lower() for p in self._runner.players}:
                raise ValueError(f"{name} isn't online any more.")
            if action == "tp" and a.get("to") == "@spawn":
                spawn = next((w["spawn"] for w in worlds.listing(s["path"])["worlds"] if w["active"]), None)
                if not spawn:
                    raise ValueError("The world's spawn point isn't known yet.")
                a = dict(zip("xyz", spawn))
            cmd = players.command(action, name, **a)
            self._runner.send(cmd)
        except Exception as e:
            return {"error": _short(e)}
        return {"sent": cmd}

    # ---------- chat and join history ----------

    def history_search(self, server_id, query="", kind="", player="", before=0):
        try:
            return history.search(servers.get(server_id)["path"], server_id, query, kind, player, int(before or 0))
        except Exception as e:
            return {"error": _short(e)}

    def history_scan(self, server_id):
        """Read the server's archived logs (the first time, and whenever there are new ones)."""
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}

        def work(log, progress, cancelled):
            return {"history": history.scan(s["path"], server_id, log, progress, cancelled)}

        return self._run_task(f"Reading {s['name']}'s logs", work)

    def set_whitelist(self, server_id, on):
        r = self.set_properties(server_id, {"white-list": bool(on)})
        if not r.get("error") and r["live"]:
            self.send_command("whitelist on" if on else "whitelist off")
        return r

    def player_data(self, server_id, uid):
        try:
            return {"data": nbtedit.read(servers.get(server_id)["path"], uid), "dimensions": nbtedit.DIMENSIONS}
        except Exception as e:
            return {"error": _short(e)}

    def save_player_data(self, server_id, uid, changes):
        try:
            online = self._runner.players if self._live(server_id) else ()
            return {"data": nbtedit.save(servers.get(server_id)["path"], uid, changes, online)}
        except Exception as e:
            return {"error": _short(e)}

    # ---------- mods, plugins, datapacks ----------

    def _content(self, server_id, kind, source=""):
        """(server, kind) for a content call; kind "auto" means whatever the server's engine loads."""
        s = servers.get(server_id)
        kind = content.kind_for(s["engine"]) if kind == "auto" else kind
        if kind not in ("plugin", "mod", "datapack"):
            raise ValueError("Vanilla servers can't load mods or plugins. Switch the engine to Paper, Fabric, Forge or NeoForge on the "
                             "Servers page, or use datapacks.")
        if source in ("spigot", "hangar") and kind != "plugin":
            raise ValueError("Spigot and Hangar only have plugins, which need a Paper server.")
        return s, kind

    def _inside(self, s, kind, path):
        """A path the page sent back, checked to be a file in that server's content folder."""
        p, d = Path(path).resolve(), content.folder_for(s, kind).resolve()
        if p.parent != d:
            raise ValueError("That file isn't in this server's folder")
        return p

    def content_list(self, server_id, kind, online=True):
        try:
            s, kind = self._content(server_id, kind)
            return {"items": content.check(s, kind, online=bool(online)), "kind": kind, "live": self._live(server_id),
                    "folder": str(content.folder_for(s, kind))}
        except Exception as e:
            return {"error": _short(e)}

    def content_search(self, server_id, kind, query, source="modrinth", offset=0):
        try:
            s, kind = self._content(server_id, kind, source)
            if source == "all":
                return self._search_all(s, kind, str(query).strip(), int(offset))
            if source == "curseforge":
                hits, more = curseforge.search(self._load().get("curseforge_key", ""), query, kind, s["engine"], s["mc"], int(offset))
            elif source == "spigot":
                hits, more = spiget.search(str(query).strip(), int(offset), mc=s["mc"])
            elif source == "hangar":
                hits, more = hangar.search(str(query).strip(), s["mc"], int(offset))
            else:
                hits, more = modrinth.search(query, kind, s["engine"], s["mc"], int(offset))
        except Exception as e:
            return {"error": _short(e)}
        return {"items": hits, "more": more}

    def _search_all(self, s, kind, query, page, each=10):
        """One page from every site that has this kind of thing, asked at the same time. The sites' own orders are
        woven together (first of each, then second of each ...), and a name that several have is shown once."""
        key = self._load().get("curseforge_key", "")
        jobs = {"modrinth": lambda: modrinth.search(query, kind, s["engine"], s["mc"], page * each, each)}
        if kind == "plugin":
            jobs["hangar"] = lambda: hangar.search(query, s["mc"], page * each, each)
            jobs["spigot"] = lambda: spiget.search(query, page * each, each, s["mc"])
        if key:
            jobs["curseforge"] = lambda: curseforge.search(key, query, kind, s["engine"], s["mc"], page * each, each)
        got, failed = {}, []

        def ask(name, fn):
            try:
                got[name] = fn()
            except Exception:
                failed.append(name)

        threads = [threading.Thread(target=ask, args=j, daemon=True) for j in jobs.items()]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        if not got:
            return {"error": "None of the sites answered. Check the internet connection and try again."}
        hits, seen = [], set()
        for rank in range(each):
            for name in jobs:                              # the order of jobs is the order a shared name is kept in
                found = got.get(name, ([], False))[0]
                if rank < len(found):
                    same = re.sub(r"[^a-z0-9]", "", found[rank]["title"].lower()) or found[rank]["id"]
                    if same not in seen:
                        seen.add(same)
                        hits.append(found[rank])
        return {"items": hits, "more": any(more for _, more in got.values()), "failed": sorted(n for n in jobs if n not in got)}

    def content_details(self, server_id, kind, project, source="modrinth"):
        """What the page shows before an install: the project's own text, the Minecraft versions it lists, and the
        files an install would fetch for this server ("install": the resolved items, or "problem": why there are none)."""
        try:
            s, kind = self._content(server_id, kind, source)
            key = self._load().get("curseforge_key", "")
            if source == "curseforge":
                d, items = curseforge.details(key, project), lambda: curseforge.resolve(key, project, s["engine"], s["mc"], kind)
            elif source == "spigot":
                d, items = spiget.details(project, s["mc"]), lambda: [spiget.resolve(project)]
            elif source == "hangar":
                d, items = hangar.details(project), lambda: hangar.resolve(project, s["mc"])
            else:
                d, items = modrinth.details(project), lambda: modrinth.resolve(project, s["engine"], s["mc"], kind)
        except Exception as e:
            return {"error": _short(e)}
        out = {"text": content.plain(d["text"]), "versions": d["versions"][-40:], "fits": d.get("fits"), "tested": d.get("tested", ""),
               "install": [], "problem": "", "mc": s["mc"]}
        try:
            out["install"] = [{"title": i.get("title", ""), "version": i.get("version", ""), "filename": i.get("filename", ""),
                               "dependency": bool(i.get("dependency")), "manual": i.get("manual", ""), "missing": bool(i.get("missing"))}
                              for i in items()]
        except Exception as e:
            out["problem"] = _short(e)
        return out

    def _install_items(self, s, kind, items, log, progress, cancelled):
        """Download resolved files; returns what the page reports afterwards."""
        have = {i["file"].lower() for i in content.installed(s, kind)}
        done, skipped, manual, missing = [], [], [], []
        for it in items:
            if it.get("missing"):
                missing.append(it["title"])
            elif it.get("manual"):
                manual.append({"title": it["title"], "filename": it["filename"], "url": it["manual"]})
            elif it["filename"].lower() in have:
                skipped.append(it["title"])
            else:
                content.add_download(s, kind, it, log, progress, cancelled)
                done.append(it["title"] + (" (needed by it)" if it.get("dependency") else ""))
        return {"installed": done, "skipped": skipped, "manual": manual, "missing": missing, "content": kind}

    def content_install(self, server_id, kind, project, source="modrinth", title=""):
        """Install a project and everything it requires."""
        try:
            s, kind = self._content(server_id, kind, source)
        except Exception as e:
            return {"error": _short(e)}
        key = self._load().get("curseforge_key", "")

        def work(log, progress, cancelled):
            log(f"Looking up {title or project} and what it needs ...")
            if source == "curseforge":
                items = curseforge.resolve(key, project, s["engine"], s["mc"], kind)
            elif source == "spigot":
                items = [spiget.resolve(project)]
            elif source == "hangar":
                items = hangar.resolve(project, s["mc"])
            else:
                items = modrinth.resolve(project, s["engine"], s["mc"], kind)
            return self._install_items(s, kind, items, log, progress, cancelled)

        return self._run_task(f"Installing {title or project}", work)

    def content_update(self, server_id, kind, path, update):
        """Replace an installed file with the newer version check() found (the old file goes to the Recycle Bin)."""
        try:
            s, kind = self._content(server_id, kind)
            old = self._inside(s, kind, path)
        except Exception as e:
            return {"error": _short(e)}

        def work(log, progress, cancelled):
            content.add_download(s, kind, {"title": old.name, **update}, log, progress, cancelled, replaces=old)
            return {"installed": [update["filename"]], "skipped": [], "manual": [], "missing": [], "content": kind}

        return self._run_task(f"Updating {old.name}", work)

    def content_update_all(self, server_id, kind):
        """Update every installed file that has a newer version (each old file goes to the Recycle Bin)."""
        try:
            s, kind = self._content(server_id, kind)
        except Exception as e:
            return {"error": _short(e)}
        if self._busy(server_id):
            return {"error": "Stop the server first. It has these files open, so they can't be replaced while it runs."}

        def work(log, progress, cancelled):
            log("Checking for updates ...")
            todo = [it for it in content.check(s, kind) if it.get("update")]
            done, failed = [], []
            for i, it in enumerate(todo, 1):
                if cancelled():
                    raise net.Cancelled()
                try:
                    content.add_download(s, kind, {"title": it["name"], **it["update"]}, log, lambda *_: None, cancelled, replaces=it["path"])
                    done.append(f"{it['name']} {it['update']['version']}")
                except net.Cancelled:
                    raise
                except Exception as e:
                    failed.append(f"{it['name']}: {_short(e)}")
                progress(i, len(todo))
            # an update can need something newer than what is installed: say so now, not at the next start
            broken = [f"{it['name']}: {p['text']}" for it in content.check(s, kind, online=False) for p in it["problems"] if p["level"] == "bad"]
            return {"installed": done, "skipped": [], "manual": [], "missing": [], "content": kind, "failed": failed, "broken": broken, "all": True}

        return self._run_task(f"Updating {s['name']}'s {kind}s", work)

    def content_updates(self, server_id, fresh=False):
        """How many updates wait for this server: {content, datapacks, pack}. Looked up in the background (it asks
        Modrinth), kept for six hours, and announced as an "updates" event."""
        got = self._updates.get(server_id)
        if got and not fresh and time.time() - got["when"] < 6 * 3600:
            return got
        if server_id in self._updates_busy:
            return {"checking": True}
        self._updates_busy.add(server_id)

        def work():
            out = {"when": time.time(), "server": server_id, "content": 0, "datapacks": 0, "pack": ""}
            try:
                s = servers.get(server_id)
                kind = content.kind_for(s["engine"])
                if kind:
                    out["content"] = sum(1 for it in content.check(s, kind) if it.get("update"))
                out["datapacks"] = sum(1 for it in content.check(s, "datapack") if it.get("update"))
                m = packs.read_manifest(s["path"])
                newer = self._pack_newer(m) if m else None
                out["pack"] = newer["version"] if newer else ""
            except Exception:
                pass
            finally:
                self._updates_busy.discard(server_id)
            self._updates[server_id] = out
            self._emit(type="updates", **out)

        threading.Thread(target=work, daemon=True).start()
        return {"checking": True}

    def content_from_url(self, server_id, url):
        """Install from a pasted Modrinth, Spigot or Hangar link, or a direct link to a .jar or .zip."""
        url = str(url).strip()
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        if not url.startswith("https://"):
            return {"error": "Paste a link that starts with https://"}
        if "/modpack/" in url:
            return {"error": "That's a modpack. Install it from the Modpacks page; it becomes its own server."}

        def work(log, progress, cancelled):
            mr = modrinth.from_url(url)
            if mr:
                kind = "datapack" if "/datapack/" in url else content.kind_for(s["engine"])
                if not kind:
                    raise ValueError("Vanilla servers can't load mods or plugins; only datapack links work here.")
                version_id = None
                if mr[1]:                                          # a link to one exact version
                    version_id = next((v["id"] for v in modrinth.versions(mr[0]) if v["version_number"] == mr[1] or v["id"] == mr[1]), None)
                return self._install_items(s, kind, modrinth.resolve(mr[0], s["engine"], s["mc"], kind, version_id), log, progress, cancelled)
            sp = spiget.from_url(url)
            if sp:
                if s["engine"] != "paper":
                    raise ValueError("Spigot plugins need a Paper server.")
                return self._install_items(s, "plugin", [spiget.resolve(sp)], log, progress, cancelled)
            hg = hangar.from_url(url)
            if hg:
                if s["engine"] != "paper":
                    raise ValueError("Hangar plugins need a Paper server.")
                return self._install_items(s, "plugin", hangar.resolve(hg, s["mc"]), log, progress, cancelled)
            name = Path(url.split("?")[0]).name
            if not name.lower().endswith((".jar", ".zip")):
                raise ValueError("That link isn't a Modrinth, Spigot or Hangar page, or a .jar or .zip file.")
            log(f"Downloading {name} ...")
            tmp = net.download(url, paths.CACHE / "downloads" / name, progress=progress, cancelled=cancelled)
            try:
                got = content.add_local(s, [tmp])[0]
            finally:
                tmp.unlink(missing_ok=True)
            if got.get("error"):
                raise ValueError(got["error"])
            return {"installed": [name], "skipped": [], "manual": [], "missing": [], "content": got["kind"]}

        return self._run_task("Installing from the link", work)

    def content_add_paths(self, server_id, paths_):
        """Files dropped on the page or picked in the dialog go to the folder they belong in."""
        try:
            return {"added": content.add_local(servers.get(server_id), paths_)}
        except Exception as e:
            return {"error": _short(e)}

    def content_pick(self, server_id):
        import webview

        if not self._window:
            return {"added": []}
        got = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True,
                                              file_types=("Mods, plugins and datapacks (*.jar;*.zip;*.mrpack)", "All files (*.*)"))
        return self.content_add_paths(server_id, list(got)) if got else {"added": []}

    def content_toggle(self, server_id, kind, path, on):
        try:
            s, kind = self._content(server_id, kind)
            content.set_enabled(self._inside(s, kind, path), bool(on))
        except Exception as e:
            return {"error": _short(e)}
        return {"live": self._live(server_id)}

    def content_remove(self, server_id, kind, path):
        try:
            s, kind = self._content(server_id, kind)
            files.recycle(self._inside(s, kind, path))
        except Exception as e:
            return {"error": _short(e)}
        return {"live": self._live(server_id)}

    def content_reload(self, server_id, kind, command=""):
        """Datapacks reload properly. A plugin only reloads if it has its own reload command, which is what is sent."""
        if not self._live(server_id):
            return {"error": "The server isn't running."}
        s = servers.get(server_id)
        if kind == "datapack":
            return self.send_command("minecraft:reload" if s["engine"] == "paper" else "reload")
        if not re.fullmatch(r"[\w:\-]{1,40}", str(command)):
            return {"error": "That plugin has no command to reload it with."}
        return self.send_command(f"{command} reload")

    def open_folder(self, path):
        p = Path(path)
        p.mkdir(parents=True, exist_ok=True)
        os.startfile(p)
        return True

    # ---------- modpacks ----------

    def pack_search(self, query, source="modrinth", offset=0):
        try:
            if source == "curseforge":
                hits, more = curseforge.search(self._load().get("curseforge_key", ""), query, "modpack", offset=int(offset))
            else:
                hits, more = modrinth.search(query, "modpack", offset=int(offset))
        except Exception as e:
            return {"error": _short(e)}
        return {"items": hits, "more": more}

    def pack_pick(self):
        import webview

        if not self._window:
            return None
        got = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Modpacks (*.mrpack;*.zip)",))
        if not got:
            return None
        try:
            return {**packs.inspect(got[0]), "path": got[0]}
        except Exception as e:
            return {"error": _short(e)}

    def pack_install(self, o):
        """o: {name, path} for a pack file on disk, or {name, source, project} to fetch the newest version of one."""
        name = str(o.get("name") or "").strip()
        if not name:
            return {"error": "Give the new server a name."}
        key = self._load().get("curseforge_key", "")

        def work(log, progress, cancelled):
            pack, fetched, source = o.get("path"), False, {"kind": "file"}
            if not pack:
                log("Finding the pack's newest version ...")
                if o.get("source") == "curseforge":
                    it = curseforge.resolve(key, o["project"], kind="modpack")[0]
                    if not it.get("url"):
                        raise ValueError(f"This pack's author doesn't allow downloads through the API. Download it from {it['manual']} "
                                         "and use Install from a file.")
                    sums = {"sha1": it.get("sha1")}
                    source = {"kind": "curseforge", "project": str(o["project"]), "file_id": it.get("file_id"), "date": it.get("date", "")}
                else:
                    found = modrinth.versions(o["project"])
                    if not found:
                        raise ValueError("That pack has no versions")
                    f = modrinth.primary(found[0])
                    it, sums = {"url": f["url"], "filename": f["filename"]}, {"sha512": f["hashes"].get("sha512")}
                    source = {"kind": "modrinth", "project": str(o["project"]), "version_id": found[0]["id"], "date": found[0].get("date_published", "")}
                log(f"Downloading {it['filename']} ...")
                pack = net.download(it["url"], paths.CACHE / "downloads" / Path(it["filename"]).name, progress=progress,
                                    cancelled=cancelled, **sums)
                fetched = True
            try:
                info = packs.inspect(pack)
                if info["engine"] not in engines.ENGINES:
                    raise ValueError(f"This pack needs {info['engine'].capitalize()}, which CraftKit can't run yet.")
                runtime = java.ensure(engines.java_major(info["mc"]), log, progress, cancelled)
                folder = servers.free_folder(self._load()["servers_dir"], name)
                got = packs.install(pack, folder, runtime, key, log, progress, cancelled, source=source)
            finally:
                if fetched:
                    Path(pack).unlink(missing_ok=True)
            s = servers.add(name, folder, got["engine"], got["mc"], got["build"], got["launch"])
            self.set_current(s["id"])
            return {"server": s, "manual": got["manual"], "skipped": got["skipped"], "pack": got["name"]}

        return self._run_task(f"Building {name}", work)

    def _pack_newer(self, m):
        """A newer version of the pack a server was made from, or None: {version, mc, url, filename, sums, source} or
        {version, manual} when its author only allows downloads from CurseForge itself."""
        src = m.get("source") or {}
        if src.get("kind") == "modrinth":
            found = modrinth.versions(src["project"], m.get("engine", ""), kind="mod")
            if not found:
                return None
            # A pack often publishes one build per Minecraft version on the same day. A newer build for this server's
            # own Minecraft version comes first; failing that the pack's newest, but never one for an older Minecraft
            # version (a world can't go back).
            newest = lambda vs: max(vs, key=lambda x: x.get("date_published", ""))
            fresh = lambda x: x["id"] != src.get("version_id") and x.get("date_published", "") > str(src.get("date") or "")
            mc, num = m.get("mc", ""), lambda t: content._ver(t) or ()
            same = [x for x in found if mc in x.get("game_versions", [])]
            v = newest(same) if same and fresh(newest(same)) else newest(found)
            if not fresh(v) or (mc and mc not in v.get("game_versions", []) and max((num(g) for g in v.get("game_versions", [])), default=()) <= num(mc)):
                return None
            f = modrinth.primary(v)
            return {"version": v.get("version_number", ""), "mc": ", ".join(v.get("game_versions", [])[-2:]), "url": f["url"], "filename": f["filename"],
                    "sums": {"sha512": f["hashes"].get("sha512")},
                    "source": {"kind": "modrinth", "project": src["project"], "version_id": v["id"], "date": v.get("date_published", "")}}
        if src.get("kind") == "curseforge":
            it = curseforge.resolve(self._load().get("curseforge_key", ""), src["project"], kind="modpack")[0]
            if it.get("file_id") == src.get("file_id") or str(it.get("date") or "") <= str(src.get("date") or ""):
                return None
            if not it.get("url"):
                return {"version": it["version"], "manual": it["manual"]}
            return {"version": it["version"], "mc": "", "url": it["url"], "filename": it["filename"], "sums": {"sha1": it.get("sha1")},
                    "source": {"kind": "curseforge", "project": src["project"], "file_id": it.get("file_id"), "date": it.get("date", "")}}
        return None

    def pack_info(self, server_id, check=False):
        """The modpack this server was made from (None when there is none, or it was made before CraftKit kept track),
        and with check, whether a newer version is out."""
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        m = packs.read_manifest(s["path"])
        if not m:
            return {"pack": None}
        out = {"pack": {"name": m.get("name", ""), "version": m.get("version", ""), "mc": m.get("mc", ""), "engine": m.get("engine", ""),
                        "source": (m.get("source") or {}).get("kind", "file"), "installed": m.get("installed", 0), "files": len(m["files"])},
               "update": None, "note": "", "live": self._busy(server_id), "server_mc": s["mc"]}
        if check:
            try:
                newer = self._pack_newer(m)
                out["update"] = {k: newer[k] for k in ("version", "mc", "manual") if k in newer} if newer else None
            except Exception as e:
                out["note"] = _short(e)
        return out

    def pack_update_pick(self, server_id):
        """Ask for a newer pack file to update this server with. Returns what it holds, for the page to confirm."""
        import webview

        if not self._window:
            return None
        got = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Modpacks (*.mrpack;*.zip)",))
        if not got:
            return None
        try:
            return {**packs.inspect(got[0]), "path": got[0]}
        except Exception as e:
            return {"error": _short(e)}

    def pack_update(self, server_id, path=None):
        """Update a server to a newer version of its pack: the newest one from where it came from, or a pack file.
        The worlds are backed up first, and files the owner changed are kept."""
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        if self._busy(server_id):
            return {"error": "Stop the server before updating its modpack."}
        m = packs.read_manifest(s["path"])
        if not m:
            return {"error": "CraftKit doesn't know which files this server's pack installed, so it can't update it safely."}
        key = self._load().get("curseforge_key", "")

        def work(log, progress, cancelled):
            pack, fetched, source = path, False, {"kind": "file"}
            if not pack:
                log("Finding the pack's newest version ...")
                newer = self._pack_newer(m)
                if not newer:
                    raise ValueError("This server already has the pack's newest version.")
                if newer.get("manual"):
                    raise ValueError(f"This pack's author doesn't allow downloads through the API. Download it from {newer['manual']} "
                                     "and use Update from a file.")
                log(f"Downloading {newer['filename']} ...")
                pack = net.download(newer["url"], paths.CACHE / "downloads" / Path(newer["filename"]).name, progress=progress,
                                    cancelled=cancelled, **newer["sums"])
                fetched, source = True, newer["source"]
            try:
                info = packs.inspect(pack)
                runtime = java.ensure(engines.java_major(info["mc"]), log, progress, cancelled)
                got = packs.update(pack, s["path"], runtime, key, log, progress, cancelled, source=source,
                                   current={"mc": s["mc"], "build": s.get("build", "")})
            finally:
                if fetched:
                    Path(pack).unlink(missing_ok=True)
            if got["engine"]:
                e = got.pop("engine")
                servers.update(server_id, engine=e["engine"], mc=e["mc"], build=e["build"], launch=e["launch"])
                got["mc"] = e["mc"]
            self._updates.pop(server_id, None)
            return {"pack_updated": got}

        return self._run_task(f"Updating {s['name']}'s modpack", work)

    # ---------- worlds ----------

    def _helpers(self, s):
        """Which helper plugins / mods this server has: they unlock pre-generation, extra worlds and telemetry."""
        kind = content.kind_for(s["engine"])
        names = " ".join(f"{i['id']} {i['name']} {i['file']}".lower() for i in content.installed(s, kind) if i["enabled"]) if kind else ""
        return {"chunky": "chunky" in names, "multiverse": "multiverse" in names,
                "spark": "spark" in names or (s["engine"] == "paper" and (content._ver(s["mc"]) or (0,)) >= (1, 21)),
                "can_install": bool(kind)}

    def worlds_list(self, server_id):
        try:
            s = servers.get(server_id)
            return {**worlds.listing(s["path"]), "live": self._live(server_id), "engine": s["engine"], "helpers": self._helpers(s),
                    "pregen": self._pregen}
        except Exception as e:
            return {"error": _short(e)}

    def world_activate(self, server_id, name, seed=None):
        """Load this world next time (a new name makes a new world then). Only while the server is stopped."""
        try:
            s = servers.get(server_id)
            if self._live(server_id):
                return {"error": "Stop the server first. It can only switch worlds while it is off."}
            worlds.set_active(s["path"], str(name).strip(), seed)
        except Exception as e:
            return {"error": _short(e)}
        return True

    def world_delete(self, server_id, name):
        try:
            s = servers.get(server_id)
            if self._live(server_id):
                return {"error": "Stop the server before deleting a world."}
            return {"backup": worlds.delete(s["path"], name)}
        except Exception as e:
            return {"error": _short(e)}

    def world_edit(self, server_id, name, rules=None, spawn=None):
        """Change a world's game rules or spawn point: through the console while it runs, in level.dat while it is off."""
        try:
            s = servers.get(server_id)
            if self._live(server_id):
                for cmd in worlds.live_commands(name, worlds.listing(s["path"])["active"], rules, spawn):
                    self._runner.send(cmd)
                return {"live": True}
            return {"world": worlds.describe(Path(worlds.edit(s["path"], name, rules, spawn)["path"]))}
        except Exception as e:
            return {"error": _short(e)}

    def world_mv(self, server_id, action, name, env="normal", seed=""):
        """Multiverse-Core on a running Paper server: create, load or unload an extra world."""
        if not self._live(server_id):
            return {"error": "Extra worlds are loaded by the running server. Start it first."}
        if not worlds.valid_name(name) or env not in ("normal", "nether", "the_end") or action not in ("create", "load", "unload"):
            return {"error": "World names use letters, digits, - and _ only."}
        cmd = f"mv {action} {name}" + (f" {env}" if action == "create" else "")
        if action == "create" and re.fullmatch(r"-?\w{1,40}", str(seed or "")):
            cmd += f" --seed {seed}"
        return self.send_command(cmd)

    def pregen(self, server_id, action, o=None):
        """Chunky: pre-generate chunks around a point, and optionally set the world border to match."""
        if not self._live(server_id):
            return {"error": "Chunks are generated by the running server. Start it first."}
        if action == "cancel":
            for cmd in ("chunky cancel", "chunky confirm"):
                self._runner.send(cmd)
            self._pregen = None
            return True
        o = o or {}
        try:
            radius, x, z = max(16, min(int(o["radius"]), 50000)), int(o.get("x", 0)), int(o.get("z", 0))
            world = str(o["world"])
            if not re.fullmatch(r"[\w:\-/.]{1,80}", world):
                raise ValueError
        except (KeyError, ValueError, TypeError):
            return {"error": "Pick a world and a radius."}
        cmds = [f"chunky world {world}", f"chunky center {x} {z}", f"chunky radius {radius}", "chunky start"]
        if o.get("border"):
            cmds = [f"worldborder center {x} {z}", f"worldborder set {radius * 2}"] + cmds
        for cmd in cmds:
            self._runner.send(cmd)
        self._pregen = {"world": world, "percent": 0, "eta": "", "done": False}
        return True

    def _watch_line(self, line):
        """Console lines other features listen for."""
        m = _JOIN.search(line)
        if m:
            self._hook("join", f"{m.group(1)} joined.", player=m.group(1))
        m = _LEFT.search(line)
        if m:
            self._hook("leave", f"{m.group(1)} left.", player=m.group(1))
        lag = self._lag
        if lag and lag["state"] == "running":
            link = _SPARK_LINK.search(line)
            if link:
                lag.update(state="done", link=link.group(0))
                self._emit(type="lag", **lag)
            elif time.time() - lag["started"] < 6:        # the answers to the questions asked at the start
                if not _STAMPED.match(line):
                    if line.strip():
                        lag["health"].append(line.rstrip())
                else:
                    fact = _PAPER_FACT.search(line)
                    if fact and "[spark]" not in line:
                        lag["facts"].append(fact.group(1).strip())
        m = _CHUNKY.search(line)
        if m:
            self._pregen = {"world": m.group(1), "percent": float(m.group(3)), "eta": m.group(4), "done": False}
            self._emit(type="pregen", **self._pregen)
        elif "[Chunky] Task finished" in line and self._pregen:
            self._pregen = {**self._pregen, "percent": 100, "done": True}
            self._emit(type="pregen", **self._pregen)

    # ---------- backups ----------

    def _console(self, server_id):
        """What backups need from a running server (None when it is stopped)."""
        return {"send": self._runner.send, "wait": self._runner.wait_for} if self._runner.state == "running" \
            and self._runner.server["id"] == server_id else None

    def backups_list(self, server_id):
        try:
            s = servers.get(server_id)
            items = backups.listing(s["path"])
            return {"items": items, "every": int(s.get("backup_every", 0)), "keep": int(s.get("backup_keep", 10)),
                    "copy_to": s.get("backup_copy_to", ""),
                    "total": sum(b["size"] for b in items), "live": self._live(server_id), "folder": str(Path(s["path"]) / backups.FOLDER)}
        except Exception as e:
            return {"error": _short(e)}

    def backup_now(self, server_id, only=None):
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}

        def work(log, progress, cancelled):
            progress(0, 0)
            made = backups.snapshot(s["path"], "", log, only=only, console=self._console(server_id))
            if not made:
                raise ValueError("This server has no world yet. Start it once to make one.")
            self._hook("backup", f"Backup finished: {made.name}", file=made.name, size=made.stat().st_size)
            return {"backup": made.name, "copy_error": self._copy_out(s, made)}

        return self._run_task(f"Backing up {s['name']}", work)

    def backup_restore(self, server_id, path):
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        if self._runner.active and self._runner.server["id"] == server_id:
            return {"error": "Stop the server before restoring a backup."}

        def work(log, progress, cancelled):
            progress(0, 0)
            got = backups.restore(s["path"], path, log)
            return {"restored": Path(path).name, **got}

        return self._run_task(f"Restoring {s['name']}", work)

    def backup_delete(self, server_id, path):
        try:
            s = servers.get(server_id)
            if Path(path).resolve().parent != (Path(s["path"]) / backups.FOLDER).resolve():
                raise ValueError("That backup doesn't belong to this server")
            files.recycle(path)
        except Exception as e:
            return {"error": _short(e)}
        return True

    def backup_schedule(self, server_id, every, keep):
        """every: minutes between automatic backups while the server runs (0 = off); keep: how many of those to keep."""
        try:
            servers.update(server_id, backup_every=max(0, int(every)), backup_keep=max(1, min(int(keep), 200)))
        except Exception as e:
            return {"error": _short(e)}
        return True

    def _schedule_loop(self):
        """Automatic backups: while a server runs, zip its worlds every backup_every minutes and prune the old ones."""
        while True:
            time.sleep(20)
            try:
                if self._runner.state != "running" or self._task:
                    continue
                s = servers.get(self._runner.server["id"])
                every = int(s.get("backup_every", 0))
                if not every:
                    continue
                newest = next((b["when"] for b in backups.listing(s["path"]) if b["auto"]), 0)
                if time.time() - max(newest, self._runner.since) < every * 60:
                    continue
                made = backups.snapshot(s["path"], backups.AUTO, lambda *_: None, console=self._console(s["id"]))
                gone = backups.prune(s["path"], int(s.get("backup_keep", 10)))
                if made:
                    self._hook("backup", f"Automatic backup finished: {made.name}", file=made.name, size=made.stat().st_size)
                    self._emit(type="backup", copy_error=self._copy_out(s, made, int(s.get("backup_keep", 10))), file=made.name, size=made.stat().st_size, pruned=len(gone), server=s["name"])
            except Exception as e:
                self._emit(type="backup", error=_short(e))

    # ---------- network ----------

    def _port(self, s):
        try:
            return int(props.read(s["path"]).get("server-port") or 25565)
        except ValueError:
            return 25565

    def network_status(self, server_id, look=True):
        """Addresses and what is open. look: also ask the router (takes a couple of seconds)."""
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        port = self._port(s)
        out = {"lan_ip": upnp.local_ip(), "port": port, "live": self._live(server_id), "public_ip": "", "router": False,
               "forwarded_to": "", "router_note": "", "has_ngrok_token": bool(self._load().get("ngrok_token")),
               "tunnels": {k: t.status() for k, t in self._tunnels.items()}, "ddns": self.ddns_get()}
        if look:
            try:
                router = upnp.discover()
                out.update(router=True, public_ip=upnp.external_ip(router), forwarded_to=upnp.mapping(port, router))
            except Exception as e:
                out["router_note"] = _short(e)
        return out

    def upnp_set(self, server_id, on):
        """Open (or close) the server's port on the router."""
        try:
            port = self._port(servers.get(server_id))
            if on:
                ip = upnp.open_port(port, "CraftKit Minecraft server")
                self._upnp_ports.add(port)
                return {"public_ip": ip, "port": port}
            upnp.close_port(port)
            self._upnp_ports.discard(port)
            return {"closed": True}
        except Exception as e:
            return {"error": _short(e)}

    # ---------- a name that follows the public address (DuckDNS) ----------

    def _ddns_conf(self):
        s = self._load()
        c = s.get("ddns") if isinstance(s.get("ddns"), dict) else {}
        return bool(c.get("on")), ddns.clean(c.get("name")), str(s.get("duckdns_token") or "")

    def ddns_get(self):
        on, name, token = self._ddns_conf()
        return {"on": on and bool(name and token), "name": name, "host": name + ddns.SUFFIX if name else "", "has_token": bool(token),
                "last": self._ddns.last}

    def ddns_set(self, changes):
        """changes: {on, name, token}. Switching it on sends the first update straight away."""
        s = self._load()
        c = dict(s.get("ddns")) if isinstance(s.get("ddns"), dict) else {}
        if "name" in changes:
            name = ddns.clean(changes["name"])
            if changes["name"] and not name:
                return {"error": "That isn't a DuckDNS name. Type the part before .duckdns.org: letters, digits and dashes."}
            c["name"] = name
        if "token" in changes:
            s["duckdns_token"] = str(changes["token"] or "").strip()
        if "on" in changes:
            c["on"] = bool(changes["on"])
        if c.get("on") and not (c.get("name") and s.get("duckdns_token")):
            c["on"] = False
            if changes.get("on"):
                return {"error": "Add your DuckDNS name and token first."}
        s["ddns"] = c
        self._save(s)
        if c.get("on") and ("on" in changes or "name" in changes or "token" in changes):
            self._ddns.now()
        return self.ddns_get()

    def ddns_now(self):
        self._ddns.now()
        return self.ddns_get()

    def reach_test(self, address):
        """Ask an outside service (mcsrvstat.us) whether it can reach the server at this address."""
        if not re.fullmatch(r"[\w.\-]+(:\d{1,5})?", str(address)):
            return {"error": "That isn't an address."}
        try:
            got = net.get_json(f"https://api.mcsrvstat.us/3/{address}", timeout=25)
        except Exception as e:
            return {"error": _short(e)}
        return {"online": bool(got.get("online")), "version": str(got.get("version", "")), "players": (got.get("players") or {}).get("online")}

    def tunnel_start(self, kind, server_id):
        if kind not in self._tunnels:
            return {"error": "Unknown tunnel"}
        try:
            port = self._port(servers.get(server_id))
        except KeyError as e:
            return {"error": _short(e)}
        token = self._load().get("ngrok_token", "")
        if kind == "ngrok" and not token:
            return {"error": "Add your ngrok authtoken under Settings › Downloads first."}
        if kind == "ngrok" and self._remote_tunnel.state in ("starting", "on"):
            return {"error": "ngrok is carrying the phone remote, and a free ngrok account runs one tunnel at a time. Stop that on the "
                             "Automation page, or use playit.gg for Minecraft."}

        def work(log, progress, cancelled):
            exe = (tunnels.ensure_ngrok if kind == "ngrok" else tunnels.ensure_playit)(log, progress)
            self._tunnels[kind].start(exe, port, token)
            return {"tunnel": kind}

        return self._run_task(f"Starting the {'ngrok' if kind == 'ngrok' else 'playit.gg'} tunnel", work)

    def tunnel_stop(self, kind):
        if kind in self._tunnels:
            self._tunnels[kind].stop()
        return True

    def copy_text(self, text):
        subprocess.run("clip", input=str(text), text=True, creationflags=0x08000000)
        return True

    # ---------- performance ----------

    def telemetry_get(self):
        spark = bool(self._runner.server and self._runner.active and self._helpers(self._runner.server)["spark"])
        self._telemetry.want(spark)
        return {**self._telemetry.snapshot(), "history": list(self._telemetry.history)[-120:], "spark": spark,
                "engine": self._runner.server["engine"] if self._runner.server else "", "alerts": list(self._alerts.active.values())}

    def lag_start(self, server_id, seconds=60):
        """Profile the running server with spark for a while, and gather what it says about itself meanwhile."""
        if not self._live(server_id) or self._runner.state != "running":
            return {"error": "Start the server first: there is nothing to measure while it is off."}
        s = servers.get(server_id)
        if not self._helpers(s)["spark"]:
            return {"error": "needs_spark"}
        seconds = max(30, min(int(seconds), 300))
        self._lag = {"state": "running", "started": time.time(), "seconds": seconds, "health": [], "facts": [], "link": ""}
        self._runner.send("spark health", quiet=True)
        if s["engine"] == "paper":
            for world in worlds.listing(s["path"])["worlds"]:
                if world["active"]:
                    for name in world["folders"]:
                        self._runner.send(f"paper chunkinfo {name}", quiet=True)
                        self._runner.send(f"paper entity list * {name}", quiet=True)
        self._runner.send(f"spark profiler start --timeout {seconds}", quiet=True)
        return dict(self._lag)

    def lag_get(self):
        lag = self._lag
        if lag and lag["state"] == "running" and time.time() - lag["started"] > lag["seconds"] + 90:
            lag["state"] = "failed"                        # spark never gave a link (no internet, or the server stopped)
        return dict(lag) if lag else None

    # ---------- REST API and webhooks ----------

    def _api_conf(self, s=None):
        s = s or self._load()
        c = s.get("api") if isinstance(s.get("api"), dict) else {}
        return {"on": bool(c.get("on")), "port": int(c.get("port") or 25580), "lan": bool(c.get("lan")), "token": str(c.get("token") or "")}

    def _api_apply(self):
        c = self._api_conf()
        if c["on"] and c["token"]:
            self._rest.start(c["port"], c["token"], c["lan"])
        else:
            self._rest.stop()

    def _remote_conf(self, s=None):
        s = s or self._load()
        c = s.get("remote") if isinstance(s.get("remote"), dict) else {}
        return {"on": bool(c.get("on")), "port": int(c.get("port") or 25590), "code": str(c.get("code") or "")}

    def _remote_apply(self):
        """(Re)start the phone remote from its settings. Any change ends the tunnel to it: the owner starts that by hand."""
        self._remote_tunnel.stop()
        c = self._remote_conf()
        if c["on"] and c["code"]:
            self._remote.start(c["port"], c["code"])
        else:
            self._remote.stop()

    def remote_set(self, changes, long_code=False):
        """changes: {on, port, new_code}. The access code is made here, never typed (long_code: twelve characters)."""
        import secrets

        s = self._load()
        c = self._remote_conf(s)
        if "port" in changes:
            c["port"] = max(1024, min(int(changes["port"]), 65535))
        if "on" in changes:
            c["on"] = bool(changes["on"])
        if changes.get("new_code") or (c["on"] and not c["code"]):
            c["code"] = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(12 if long_code else 8))
        s["remote"] = c
        self._save(s)
        self._remote_apply()
        return self.automation_get()

    def _remote_tunnel_event(self, **event):
        """The tunnel to the phone remote changed state: outside callers are only let in while it is up."""
        if event.get("state") in ("off", "error"):
            self._remote.allow_outside(False)
        self._emit(**event)

    def remote_outside(self, on):
        """Open (or close) the phone remote to the outside through an ngrok tunnel. Only ever from the owner's click:
        it is never started again by itself. Opening makes a new, longer access code."""
        if not on:
            self._remote_tunnel.stop()
            self._remote.allow_outside(False)
            return self.automation_get()
        token = self._load().get("ngrok_token", "")
        if not self._remote.running:
            return {"error": "Switch on the phone remote first."}
        if not token:
            return {"error": "Add your ngrok authtoken under Settings › Downloads first."}
        if self._tunnels["ngrok"].state in ("starting", "on"):
            return {"error": "ngrok is carrying Minecraft, and a free ngrok account runs one tunnel at a time. Stop that tunnel on the "
                             "Connect page (playit.gg can carry Minecraft instead)."}
        self.remote_set({"new_code": True}, long_code=True)
        if not self._remote.running:
            return {"error": self._remote.error or "The phone remote couldn't restart."}
        port = self._remote.port

        def work(log, progress, cancelled):
            exe = tunnels.ensure_ngrok(log, progress)
            self._remote.allow_outside(True)
            self._remote_tunnel.start(exe, port, token)
            return {"remote_tunnel": True}

        return self._run_task("Opening the phone remote to the outside", work)

    def _remote_state(self):
        """What the phone page shows."""
        r = self._runner
        spark = bool(r.server and r.active and self._helpers(r.server)["spark"])
        self._telemetry.want(spark)
        snap = self._telemetry.snapshot()
        if not r.active:                                   # nothing running: name the server Start would start
            cur = next((x for x in servers.load() if x["id"] == self._load().get("current")), None)
            snap["name"] = cur["name"] if cur else ""
        return {**snap, "console": list(r.lines)[-80:], "task": self._task or ""}

    def _remote_start(self):
        sid = self._load().get("current")
        if not sid:
            return {"error": "No server is picked in CraftKit."}
        got = self.start_server(sid, True)
        if got.get("need_eula"):
            return {"error": "This server's EULA hasn't been accepted yet. Start it once from CraftKit itself."}
        return got

    def automation_get(self):
        s = self._load()
        c = self._api_conf(s)
        rc = self._remote_conf(s)
        url = f"http://{upnp.local_ip()}:{rc['port']}/"
        out = self._remote_tunnel.status()
        return {"remote": {**rc, "running": self._remote.running, "error": self._remote.error, "url": url,
                           "qr": remote.qr_svg(f"{url}#{rc['code']}") if self._remote.running else "",
                           "outside": {"state": out["state"], "url": out["address"], "error": out["error"],
                                       "qr": remote.qr_svg(f"{out['address']}/#{rc['code']}") if out["address"] else ""},
                           "has_ngrok_token": bool(s.get("ngrok_token"))},
                "api": {**c, "running": self._rest.running, "error": self._rest.error, "lan_ip": upnp.local_ip()},
                "webhooks": webhooks.clean(s.get("webhooks")), "events": webhooks.EVENTS}

    def api_set(self, changes):
        """changes: {on, port, lan, new_token}. The token is made here, never typed."""
        import secrets

        s = self._load()
        c = self._api_conf(s)
        if "port" in changes:
            c["port"] = max(1024, min(int(changes["port"]), 65535))
        for k in ("on", "lan"):
            if k in changes:
                c[k] = bool(changes[k])
        if changes.get("new_token") or (c["on"] and not c["token"]):
            c["token"] = secrets.token_urlsafe(24)
        s["api"] = c
        self._save(s)
        self._api_apply()
        return self.automation_get()

    def webhooks_set(self, hooks):
        s = self._load()
        s["webhooks"] = webhooks.clean(hooks)
        self._save(s)
        return self.automation_get()

    def webhook_test(self, index):
        hooks = webhooks.clean(self._load().get("webhooks"))
        try:
            hook = hooks[int(index)]
        except (IndexError, ValueError):
            return {"error": "That webhook isn't in the list any more."}
        err = webhooks.send(hook, "test", "CraftKit", "This is a test from CraftKit. Webhooks are working.")
        return {"error": err} if err else {"sent": True}

    # ---------- alerts ----------

    def _alert(self, key, title, text):
        """An alert went off: tell the page, Windows, and the webhooks."""
        self._emit(type="alert", key=key, title=title, text=text)
        self._notify(title, text)
        self._hook("alert", f"{title}. {text}", kind=key)

    def alerts_get(self):
        return {"conf": alerts.clean(self._load().get("alerts")), "recent": list(self._alerts.recent)[::-1], "notes": dict(self._alerts.notes),
                "running": self._runner.state == "running", "notify": self._load()["notify"], "has_tray": self._tray is not None}

    def alerts_set(self, conf):
        s = self._load()
        s["alerts"] = alerts.clean(conf)
        self._save(s)
        try:
            self._alerts.check()                           # so switching it on or off takes effect at once
        except Exception:
            pass
        return self.alerts_get()

    def _hooks_migrate(self):
        """Once: webhooks that listened to every event there was get the "alert" event as well."""
        s = self._load()
        if s.get("hooks_version") == 2:
            return
        old = set(webhooks.EVENTS) - {"alert"}
        for h in s.get("webhooks") or []:
            if isinstance(h, dict) and set(h.get("events") or []) == old:
                h["events"] = [*h["events"], "alert"]
        s["hooks_version"] = 2
        self._save(s)

    def _hook(self, event, text, **details):
        s = self._load()
        hooks = webhooks.clean(s.get("webhooks"))
        if hooks:
            webhooks.fire(hooks, event, self._runner.server["name"] if self._runner.server else "CraftKit", text, details)

    def _on_state(self, state, server):
        if state in ("starting", "stopped", "crashed"):
            try:
                self._respack_serve()
            except Exception:
                pass
        if state == "running":
            self._hook("start", "The server is up.")
            threading.Thread(target=self._wizard_check, args=(server,), daemon=True).start()
        elif state == "stopped":
            self._hook("stop", "The server stopped.")
        elif state == "crashed":
            self._hook("crash", f"The server stopped unexpectedly (exit code {self._runner.exit_code}).", exit_code=self._runner.exit_code)
            self._after_crash(server)
        if state in ("stopped", "crashed") and self._upnp_ports:       # don't leave the router's door open
            for port in list(self._upnp_ports):
                try:
                    upnp.close_port(port)
                except Exception:
                    pass
            self._upnp_ports.clear()
            self._emit(type="network")

    # ---------- config files ----------

    def configs_tree(self, server_id):
        try:
            return {"files": configs.tree(servers.get(server_id)["path"]), "live": self._live(server_id)}
        except Exception as e:
            return {"error": _short(e)}

    def config_read(self, server_id, rel):
        try:
            return configs.read(servers.get(server_id)["path"], rel)
        except Exception as e:
            return {"error": _short(e)}

    def config_check(self, kind, text):
        return {"problem": configs.check(kind, text)}

    def config_save(self, server_id, rel, text):
        try:
            configs.save(servers.get(server_id)["path"], rel, str(text))
        except Exception as e:
            return {"error": _short(e)}
        return {"live": self._live(server_id)}

    # ---------- every file, and disk space ----------

    def files_list(self, server_id, rel=""):
        try:
            return {**browse.listing(servers.get(server_id)["path"], rel, self._busy(server_id)), "live": self._live(server_id)}
        except Exception as e:
            return {"error": _short(e)}

    def file_read(self, server_id, rel):
        try:
            return browse.read_text(servers.get(server_id)["path"], rel, self._busy(server_id))
        except Exception as e:
            return {"error": _short(e)}

    def file_save(self, server_id, rel, text):
        try:
            browse.write_text(servers.get(server_id)["path"], rel, str(text), self._busy(server_id))
        except Exception as e:
            return {"error": _short(e)}
        return {"live": self._live(server_id)}

    def file_new(self, server_id, rel, name, folder=False):
        try:
            return {"path": browse.make(servers.get(server_id)["path"], rel, name, bool(folder))}
        except Exception as e:
            return {"error": _short(e)}

    def file_rename(self, server_id, rel, name):
        try:
            return {"path": browse.rename(servers.get(server_id)["path"], rel, name, self._busy(server_id))}
        except Exception as e:
            return {"error": _short(e)}

    def file_delete(self, server_id, rel):
        """To the Recycle Bin."""
        try:
            browse.delete(servers.get(server_id)["path"], rel, self._busy(server_id))
        except Exception as e:
            return {"error": _short(e)}
        return True

    def files_reveal(self, server_id, rel=""):
        """Show a file or folder of this server in Explorer."""
        try:
            p = browse.where(servers.get(server_id)["path"], rel)
            if p.is_dir():
                os.startfile(p)
            elif p.exists():
                subprocess.Popen(["explorer", "/select,", str(p)])
        except Exception as e:
            return {"error": _short(e)}
        return True

    def disk_usage(self, server_id, fresh=False):
        try:
            return browse.usage(servers.get(server_id)["path"], bool(fresh))
        except Exception as e:
            return {"error": _short(e)}

    # ---------- bringing a world in ----------

    def world_sources(self, server_id):
        """Single-player worlds in the Minecraft Launcher's folder and in CraftKit's own game setups."""
        try:
            s = servers.get(server_id)
            launcher = self._launcher()
            games = [launcher, *(Path(x["game"]) for x in client.setups(launcher))]
            found = worlds.sources(games)
            for w in found:
                w["newer"] = worlds.newer_than(w["version"], s["mc"])
            return {"worlds": found, "launcher": str(launcher), "mc": s["mc"]}
        except Exception as e:
            return {"error": _short(e)}

    def world_pick(self, zip_file=False):
        """Ask for a world's folder, or a zip that holds one. Returns its path, or None."""
        import webview

        if not self._window:
            return None
        got = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Zip files (*.zip)",)) if zip_file \
            else self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return (got[0] if isinstance(got, (list, tuple)) else got) if got else None

    def world_import(self, server_id, path, name="", sure=False):
        """Copy a single-player world (a folder or a zip) into this server's folder. It isn't made active."""
        try:
            s = servers.get(server_id)
            info = worlds.inspect_source(path)
        except Exception as e:
            return {"error": _short(e)}
        newer = worlds.newer_than(info["version"], s["mc"])
        if newer:
            return {"error": f"That world was last played in Minecraft {info['version']}, which is newer than this server ({s['mc']}). "
                             "An older server can't open it. Update the server on the Servers page first."}
        if newer is None and not sure:
            return {"ask": f"CraftKit can't tell whether Minecraft {info['version'] or '(unknown version)'} is older than this server's "
                           f"{s['mc'] or '(unknown version)'}. A server can't open a world saved by a newer Minecraft."}

        def work(log, progress, cancelled):
            made = worlds.import_world(s["path"], path, str(name or ""), log, progress, cancelled)
            return {"imported": made, "title": info["title"]}

        return self._run_task(f"Importing {info['title']}", work)

    # ---------- icon and message ----------

    def look_get(self, server_id):
        try:
            folder = servers.get(server_id)["path"]
            return {"icon": look.icon_data(folder), "motd": look.get_motd(folder)}
        except Exception as e:
            return {"error": _short(e)}

    def look_icon(self, server_id, remove=False):
        import webview

        try:
            folder = servers.get(server_id)["path"]
            if remove:
                look.remove_icon(folder)
                return {"icon": ""}
            if not self._window:
                return {"cancelled": True}
            got = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Pictures (*.png;*.jpg;*.jpeg;*.webp;*.gif;*.bmp)",))
            if not got:
                return {"cancelled": True}
            return {"icon": look.set_icon(folder, got[0]), "live": self._live(server_id)}
        except Exception as e:
            return {"error": _short(e)}

    def look_motd(self, server_id, text):
        try:
            return {"motd": look.set_motd(servers.get(server_id)["path"], text), "live": self._live(server_id)}
        except Exception as e:
            return {"error": _short(e)}

    # ---------- challenges ----------

    def challenges_list(self, server_id=None):
        """The challenge library, and for a server: which ones it has."""
        try:
            s = servers.get(server_id) if server_id else None
            items = challenges.status(s["path"]) if s else [dict(c, on=False, missing=c["needs"]) for c in challenges.library()]
            mc = content._ver(s["mc"]) if s else None
            return {"items": items, "folder": str(challenges.folder()), "paper": bool(s) and s["engine"] == "paper",
                    "engine": s["engine"] if s else "", "mc": s["mc"] if s else "", "old": bool(mc) and tuple(mc) < jarpatch.NEEDS_MC,
                    "live": bool(s) and self._busy(server_id)}
        except Exception as e:
            return {"error": _short(e)}

    def challenge_set(self, server_id, name, on):
        """Put a challenge on a server, or take it off (its jar goes to the Recycle Bin). A challenge that needs
        LibsDisguises gets the current one downloaded with it."""
        try:
            s = servers.get(server_id)
            if s["engine"] != "paper":
                raise ValueError("Challenges are plugins, and plugins need a Paper server.")
            if not on:
                if self._busy(server_id):
                    raise ValueError("Stop the server first. It has the plugin's file open, so it can't be removed while it runs.")
                challenges.remove(s["path"], str(name))
                return {"on": False}
            missing = challenges.add(s["path"], str(name))
        except Exception as e:
            return {"error": _short(e)}
        if "LibsDisguises" not in missing:
            return {"on": True, "live": self._busy(server_id)}

        def work(log, progress, cancelled):
            challenges.fetch_libsdisguises(s["path"], log, progress, cancelled)
            return {"challenge": str(name), "fetched": "LibsDisguises"}

        return self._run_task("Downloading LibsDisguises", work)

    def challenges_import(self, path=None):
        """Copy the plugin jars of a folder into the library (old ones are patched on the way; the originals stay as they are)."""
        if not path:
            path = self.pick_folder()
            if not path:
                return {"cancelled": True}
        try:
            return challenges.import_folder(path)
        except Exception as e:
            return {"error": _short(e)}

    def challenges_open(self):
        d = challenges.folder()
        d.mkdir(parents=True, exist_ok=True)
        os.startfile(d)
        return True

    # ---------- resource pack ----------

    def _respack(self, s):
        """This server's hosted resource pack settings, with the pack's file ({} values when there is none)."""
        c = s.get("respack") if isinstance(s.get("respack"), dict) else {}
        try:
            f = files.inside(s["path"], c["file"]) if c.get("file") else None
        except ValueError:
            f = None
        return {"file": str(c.get("file") or ""), "sha1": str(c.get("sha1") or ""), "name": str(c.get("name") or ""),
                "host": c.get("host") if c.get("host") in ("lan", "public", "ddns", "custom") else "lan", "custom": str(c.get("custom") or ""),
                "required": bool(c.get("required")), "prompt": str(c.get("prompt") or ""),
                "port": int(c.get("port") or packhost.DEFAULT_PORT), "path": f if f and f.is_file() else None}

    def _respack_hosts(self, look=False):
        """The addresses players could fetch the pack from: {key: address or ""}."""
        public = ""
        if look:
            try:
                public = upnp.external_ip()
            except Exception:
                public = ""
        d = self.ddns_get()
        return {"lan": upnp.local_ip(), "public": public, "ddns": d["host"] if d["on"] else ""}

    def _respack_url(self, s, c, hosts):
        host = c["custom"] if c["host"] == "custom" else hosts.get(c["host"], "")
        return f"http://{host}:{c['port']}/{s['id']}/{c['sha1']}.zip" if host and c["sha1"] else ""

    def _respack_write(self, s, c, hosts):
        """Put the pack's link, checksum, and whether it is required into server.properties."""
        url = self._respack_url(s, c, hosts)
        props.write(s["path"], {"resource-pack": props.Raw(url), "resource-pack-sha1": c["sha1"] if url else "",
                                "require-resource-pack": bool(c["required"] and url),
                                "resource-pack-prompt": props.Raw(json.dumps(c["prompt"]) if c["prompt"] and url else "")})
        return url

    def _respack_serve(self):
        """Serve the running server's pack (and stop serving when nothing with a pack runs)."""
        s = self._runner.server if self._runner.active else None
        c = self._respack(servers.get(s["id"])) if s else None
        if c and c["path"]:
            self._packhost.serve({f"/{s['id']}/{c['sha1']}.zip": c["path"]}, c["port"])
        else:
            self._packhost.stop()

    def respack_get(self, server_id, look=False):
        """look: also ask the router for the public address (takes a moment)."""
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        c, hosts = self._respack(s), self._respack_hosts(bool(look))
        return {"pack": {"name": c["name"], "size": c["path"].stat().st_size, "sha1": c["sha1"]} if c["path"] else None,
                "host": c["host"], "custom": c["custom"], "hosts": hosts, "required": c["required"], "prompt": c["prompt"], "port": c["port"],
                "url": self._respack_url(s, c, hosts) if c["path"] else "", "other": "" if c["path"] else props.read(s["path"]).get("resource-pack", ""),
                "live": self._live(server_id), "serving": self._packhost.running and self._busy(server_id), "error": self._packhost.error,
                "port_open": c["port"] in self._upnp_ports}

    def respack_pick(self, server_id):
        """Pick a resource pack zip. It is copied into the server's folder and its link is written to server.properties."""
        import webview

        if not self._window:
            return {"cancelled": True}
        got = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Resource packs (*.zip)",))
        return self.respack_add(server_id, got[0]) if got else {"cancelled": True}

    def respack_add(self, server_id, path):
        import shutil

        try:
            s = servers.get(server_id)
            src = Path(path)
            if not src.is_file() or content.inspect(src)["kind"] != "resourcepack":
                raise ValueError("That isn't a resource pack: a resource pack is a .zip with a pack.mcmeta and an assets folder in it.")
            old = self._respack(s)
            d = Path(s["path"]) / "resourcepack"
            d.mkdir(exist_ok=True)
            if old["path"]:
                files.recycle(old["path"])
            dest = d / "pack.zip"
            shutil.copyfile(src, dest)
            c = {**{k: old[k] for k in ("host", "custom", "required", "prompt", "port")}, "file": "resourcepack/pack.zip",
                 "sha1": content._sha1(dest), "name": src.name[:80]}
            s = servers.update(server_id, respack=c)
            self._respack_write(s, self._respack(s), self._respack_hosts(c["host"] == "public"))
            if self._busy(server_id):
                self._respack_serve()
        except Exception as e:
            return {"error": _short(e)}
        return self.respack_get(server_id)

    def respack_set(self, server_id, changes):
        """changes: {host, custom, required, prompt, port}."""
        try:
            s = servers.get(server_id)
            c = self._respack(s)
            if not c["path"]:
                raise ValueError("Pick a resource pack first.")
            for k, v in (changes or {}).items():
                if k == "host" and v in ("lan", "public", "ddns", "custom"):
                    c["host"] = v
                elif k == "custom":
                    v = str(v or "").strip().lower()
                    if v and not re.fullmatch(r"[a-z0-9]([a-z0-9.\-]{0,251}[a-z0-9])?", v):
                        raise ValueError("Type a host name or an IP address, without http:// or a port.")
                    c["custom"] = v
                elif k == "required":
                    c["required"] = bool(v)
                elif k == "prompt":
                    c["prompt"] = " ".join(str(v or "").split())[:200]
                elif k == "port":
                    c["port"] = max(1024, min(int(v), 65535))
            hosts = self._respack_hosts(c["host"] == "public")
            if not (c["custom"] if c["host"] == "custom" else hosts.get(c["host"])):
                raise ValueError({"public": "The router didn't report a public address.", "ddns": "Switch on the stable address on the Connect page first.",
                                  "custom": "Type the address players should use."}.get(c["host"], "That address isn't known."))
            s = servers.update(server_id, respack={k: c[k] for k in ("file", "sha1", "name", "host", "custom", "required", "prompt", "port")})
            self._respack_write(s, c, hosts)
            if self._busy(server_id):
                self._respack_serve()
        except Exception as e:
            return {"error": _short(e)}
        return self.respack_get(server_id, c["host"] == "public")

    def respack_clear(self, server_id):
        """Stop offering the pack: the zip goes to the Recycle Bin and the link leaves server.properties."""
        try:
            s = servers.get(server_id)
            c = self._respack(s)
            if c["path"]:
                files.recycle(c["path"])
            s = servers.update(server_id, respack={})
            props.write(s["path"], {"resource-pack": "", "resource-pack-sha1": "", "require-resource-pack": False, "resource-pack-prompt": ""})
            if self._busy(server_id):
                self._respack_serve()
        except Exception as e:
            return {"error": _short(e)}
        return self.respack_get(server_id)

    def respack_port(self, server_id, on):
        """Open (or close) the resource pack's port on the router, for players outside the home."""
        try:
            port = self._respack(servers.get(server_id))["port"]
            if on:
                upnp.open_port(port, "CraftKit resource pack")
                self._upnp_ports.add(port)
            else:
                upnp.close_port(port)
                self._upnp_ports.discard(port)
        except Exception as e:
            return {"error": _short(e)}
        return self.respack_get(server_id)

    # ---------- tuning presets ----------

    def tuning_plan(self, server_id, preset):
        try:
            s = servers.get(server_id)
            if preset not in tuning.PRESETS:
                raise ValueError("Unknown preset")
            return {"rows": tuning.plan(s["path"], preset, s["engine"]), "presets": tuning.PRESETS, "engine": s["engine"],
                    "live": self._live(server_id), "can_undo": tuning.undo_file(s["path"]).exists(),
                    "started": (Path(s["path"]) / "logs").is_dir() or bool(backups.worlds(s["path"]))}
        except Exception as e:
            return {"error": _short(e)}

    def tuning_apply(self, server_id, preset, ids):
        try:
            s = servers.get(server_id)
            return {"changed": tuning.apply(s["path"], preset, [int(i) for i in ids], s["engine"]), "live": self._live(server_id)}
        except Exception as e:
            return {"error": _short(e)}

    def tuning_undo(self, server_id):
        try:
            return {"restored": tuning.undo(servers.get(server_id)["path"]), "live": self._live(server_id)}
        except Exception as e:
            return {"error": _short(e)}

    # ---------- player stats ----------

    def stats_get(self, server_id):
        try:
            return {"players": stats.overview(servers.get(server_id)["path"])}
        except Exception as e:
            return {"error": _short(e)}

    # ---------- world trimming ----------

    def trim_analyse(self, server_id, world, minutes=0, keep=8):
        """Count the chunks players spent at most `minutes` near (outside `keep` chunks around spawn)."""
        try:
            s = servers.get(server_id)
            w = next(x for x in worlds.listing(s["path"])["worlds"] if x["name"] == world)
        except (KeyError, StopIteration):
            return {"error": "That world isn't in this server's folder."}
        spawn = (w["spawn"][0], w["spawn"][2]) if w.get("spawn") else (0, 0)

        def work(log, progress, cancelled):
            log(f"Reading {world}'s chunks ...")
            total = {"chunks": 0, "removable": 0, "bytes": 0, "files": 0, "plan": {}}
            for name in w["folders"]:
                got = regions.analyse(Path(s["path"]) / name, float(minutes), int(keep), spawn, progress, cancelled)
                for k in ("chunks", "removable", "bytes", "files"):
                    total[k] += got[k]
                total["plan"].update(got["plan"])
            self._trim = {"server": server_id, "world": world, "folders": w["folders"], "plan": total.pop("plan")}
            return {"analysis": total, "world": world}

        return self._run_task(f"Analysing {world}", work)

    def trim_run(self, server_id):
        """Remove the chunks the last analysis found. The world is backed up first; the server must be stopped."""
        t = self._trim
        if not t or t["server"] != server_id or not t["plan"]:
            return {"error": "Analyse the world first."}
        if self._runner.active and self._runner.server["id"] == server_id:
            return {"error": "Stop the server before trimming its world."}
        s = servers.get(server_id)

        def work(log, progress, cancelled):
            progress(0, 0)
            saved = backups.snapshot(s["path"], f"before-trimming-{t['world']}", log, only=t["folders"])
            log("Removing unused chunks ...")
            got = regions.trim(t["plan"], log, progress)
            self._trim = None
            return {"trimmed": got, "world": t["world"], "backup": saved.name if saved else ""}

        return self._run_task(f"Trimming {t['world']}", work)

    # ---------- web map ----------

    def webmap_status(self, server_id):
        try:
            s = servers.get(server_id)
            kind = content.kind_for(s["engine"])
            installed = bool(kind) and any("bluemap" in f"{i['id']} {i['name']} {i['file']}".lower() for i in content.installed(s, kind) if i["enabled"])
            return {**webmap.status(s, installed), "live": self._live(server_id), "can_install": bool(kind),
                    "lan_url": f"http://{upnp.local_ip()}:{webmap.status(s, installed)['port']}/"}
        except Exception as e:
            return {"error": _short(e)}

    def webmap_accept(self, server_id):
        """Called when the owner agrees that BlueMap may download Minecraft's client files."""
        try:
            s = servers.get(server_id)
            ok = webmap.accept(s)
            if ok and self._live(server_id):
                self._runner.send("bluemap reload")
            return {"accepted": ok}
        except Exception as e:
            return {"error": _short(e)}

    # ---------- crash recovery ----------

    def _after_crash(self, server):
        """Auto-restart, when the server has it switched on: after 10 seconds, at most three times in ten minutes."""
        try:
            s = servers.get(server["id"])
        except KeyError:
            return
        if not s.get("auto_restart"):
            return
        now = time.time()
        self._crashes = [t for t in self._crashes if now - t < 600] + [now]
        if len(self._crashes) > 3:
            self._emit(type="restart", gave_up=True, name=s["name"])
            return
        self._emit(type="restart", seconds=10, attempt=len(self._crashes), name=s["name"])

        def again():
            if self._runner.state == "crashed" and self._runner.server["id"] == s["id"]:      # nobody stepped in meanwhile
                self.start_server(s["id"], True)

        threading.Timer(10, again).start()

    def crash_explain(self, server_id):
        """What the last crash of this server looks like: known causes, mods named in the trace, the key lines."""
        try:
            s = servers.get(server_id)
            mine = self._runner.server and self._runner.server["id"] == server_id
            return crash.explain(s, self._runner.lines if mine else [], self._runner.since if mine else time.time() - crash.FRESH)
        except Exception as e:
            return {"error": _short(e)}

    # ---------- updates, copies, moving ----------

    def updates_check(self):
        """{server id: newest build} for servers whose engine has a newer build than the one installed."""
        out = {}
        for s in servers.load():
            if s.get("build") and s.get("mc") and s["engine"] in ("paper", "fabric", "forge", "neoforge"):
                newest = engines.latest(s["engine"], s["mc"])
                if newest and newest != str(s["build"]):
                    out[s["id"]] = newest
        return out

    def _busy(self, server_id):
        return self._runner.active and self._runner.server["id"] == server_id

    def server_clone(self, server_id, name, template=False):
        """Duplicate a server (template: without its worlds and player lists) into a new folder."""
        name = str(name or "").strip()
        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        if not name:
            return {"error": "Give the copy a name."}
        if self._busy(server_id) and not template:
            return {"error": "Stop the server first, so its world isn't copied half-saved."}

        def work(log, progress, cancelled):
            progress(0, 0)
            dest = servers.free_folder(self._load()["servers_dir"], name)
            transfer.clone(s["path"], dest, bool(template), log, cancelled)
            keep = {k: s[k] for k in ("ram_min", "ram_max", "flags", "extra_args", "auto_restart") if k in s}
            got = servers.add(name, dest, s["engine"], s["mc"], s.get("build", ""), s.get("launch"), **keep)
            return {"server": got, "copied": True}

        return self._run_task(f"Copying {s['name']}", work)

    def server_export(self, server_id):
        """Save a server as one zip (no backups, logs or caches), to move it to another PC."""
        import webview

        try:
            s = servers.get(server_id)
        except KeyError as e:
            return {"error": _short(e)}
        if self._busy(server_id):
            return {"error": "Stop the server first, so its world isn't zipped half-saved."}
        if not self._window:
            return {"cancelled": True}
        got = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=f"{s['name']}.zip", file_types=("Zip files (*.zip)",))
        if not got:
            return {"cancelled": True}
        dest = Path(got if isinstance(got, str) else got[0]).with_suffix(".zip")

        def work(log, progress, cancelled):
            transfer.export_zip(s["path"], dest, log, progress, cancelled)
            return {"exported": str(dest)}

        return self._run_task(f"Exporting {s['name']}", work)

    def server_import_zip(self, path=None):
        """Bring in a server that was exported as a zip (from this PC or another)."""
        import webview

        if not path:
            if not self._window:
                return {"cancelled": True}
            got = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Zip files (*.zip)",))
            if not got:
                return {"cancelled": True}
            path = got[0]
        src = Path(path)
        if not src.is_file():
            return {"error": "That file doesn't exist."}

        def work(log, progress, cancelled):
            dest = servers.free_folder(self._load()["servers_dir"], src.stem)
            transfer.import_zip(src, dest, log, progress, cancelled)
            found = servers.detect(dest)
            if not found["launch"] and not found["jars"]:
                import shutil
                shutil.rmtree(dest, ignore_errors=True)               # what was just unpacked, nothing else
                raise ValueError("That zip doesn't hold a Minecraft server (no server jar in it).")
            launch = found["launch"] or {"jar": found["jars"][0]}
            got = servers.add(dest.name, dest, found["engine"] or "vanilla", found["mc"], found["build"], launch)
            self.set_current(got["id"])
            return {"server": got, "copied": True, "notes": found["notes"]}

        return self._run_task(f"Importing {src.name}", work)

    def _copy_out(self, s, made, keep=None):
        """Copy a fresh backup to the server's second location. Returns "" or what went wrong (the backup itself is fine)."""
        dest = s.get("backup_copy_to")
        if not dest:
            return ""
        try:
            backups.copy_out(made, dest, keep)
            return ""
        except Exception as e:
            return f"The copy to {dest} failed: {_short(e)}"

    def backup_copy_set(self, server_id, choose=True):
        """Pick (or clear) the second place this server's backups are copied to."""
        import webview

        folder = ""
        if choose:
            if not self._window:
                return {"cancelled": True}
            got = self._window.create_file_dialog(webview.FileDialog.FOLDER)
            if not got:
                return {"cancelled": True}
            folder = str(Path(got[0] if isinstance(got, (list, tuple)) else got) / "CraftKit backups" / servers.get(server_id)["name"])
        try:
            servers.update(server_id, backup_copy_to=folder)
        except KeyError as e:
            return {"error": _short(e)}
        return {"copy_to": folder}

    def _bind_drop(self):
        """Files dropped on the content pages arrive here with their real paths (pywebview DOM events) and go to the
        page as a "dropped" event."""
        from webview.dom import DOMEventHandler

        def on_drop(e):
            got = [f.get("pywebviewFullPath") for f in e.get("dataTransfer", {}).get("files", [])]
            got = [p for p in got if p]
            if got:
                self._emit(type="dropped", paths=got)

        for page in ("content", "datapacks", "packs"):
            try:
                el = self._window.dom.get_element(f"#page-{page}")
                if el:
                    el.events.drop += DOMEventHandler(on_drop, True, True)
            except Exception:
                pass                            # drag-drop is a nicety; the Add files button still works

    # ---------- from outside the app (craftkit/instance.py) ----------

    def _front(self):
        """Bring the window back (from the tray, or from behind other windows)."""
        if not self._window:
            return
        try:
            import ctypes

            self._window.show()
            self._window.restore()
            try:
                hwnd = self._window.native.Handle.ToInt64()
            except Exception:                   # no handle to read: look the window up by its title
                hwnd = ctypes.windll.user32.FindWindowW(None, "CraftKit")
            if hwnd:
                ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
        except Exception:
            pass

    def _arrived(self, paths):
        """CraftKit was started again while open: come to the front and take its files."""
        self._front()
        if paths:
            self.open_with(paths)

    def open_with(self, paths):
        """Files CraftKit was started with. They go where a drop would: a modpack to Modpacks, other .jar and .zip
        files to Mods & Plugins. The page does the rest, so nothing is installed from here."""
        import zipfile

        out = {"packs": [], "content": [], "skipped": []}
        for p in dict.fromkeys(str(p) for p in paths or []):
            path = Path(p)
            try:
                if not path.is_file():
                    continue
                kind = {".mrpack": "packs", ".jar": "content", ".zip": "content"}.get(path.suffix.lower(), "skipped")
                if path.suffix.lower() == ".zip":
                    try:
                        with zipfile.ZipFile(path) as z:
                            if {"manifest.json", "modrinth.index.json"} & set(z.namelist()):
                                kind = "packs"
                    except (zipfile.BadZipFile, OSError):
                        kind = "skipped"
            except OSError:
                continue
            out[kind].append(str(path.resolve()) if kind != "skipped" else path.name)
        if any(out.values()):
            self._emit(type="opened", **out)
        return out

    def _shutdown(self):
        """Save and stop the running server before the app exits, and close what CraftKit opened."""
        self._runner.stop(wait=True)
        for t in self._tunnels.values():
            t.stop()
        self._remote_tunnel.stop()
        self._rest.stop()
        self._remote.stop()
        self._packhost.stop()

    # ---------- events ----------

    def _emit(self, **event):
        self._events.put(event)

    def poll(self):
        out = []
        while True:
            try:
                out.append(self._events.get_nowait())
            except queue.Empty:
                break
        lines = self._runner.drain()
        if lines:
            out.append({"type": "console", "lines": lines})
        return out


def _ram_total():
    """This PC's memory in MB."""
    import psutil

    return psutil.virtual_memory().total // 1048576


def _screen():
    try:
        import ctypes
        u = ctypes.windll.user32
        return [u.GetSystemMetrics(0), u.GetSystemMetrics(1)]
    except Exception:
        return [1920, 1080]


def _fit(w, h):
    """A window size that fits the screen and isn't smaller than the layout allows."""
    sw, sh = _screen()
    return max(MIN_WINDOW[0], min(w, sw)), max(MIN_WINDOW[1], min(h, sh - TASKBAR))


def _short(e):
    return (str(e).strip().splitlines() or [type(e).__name__])[0][:300]
