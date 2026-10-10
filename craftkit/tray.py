"""The system tray icon: CraftKit keeps running there while the window is closed and a server is up, or always with
"Keep running in the tray" on."""
from . import paths


class Tray:
    def __init__(self, on_show, on_stop, on_quit, is_running):
        import pystray
        from PIL import Image

        item = pystray.MenuItem
        self._icon = pystray.Icon("CraftKit", Image.open(paths.UI / "icon.png"), "CraftKit", pystray.Menu(
            item("Show CraftKit", lambda: on_show(), default=True),
            item("Stop the server", lambda: on_stop(), enabled=lambda _: is_running()),
            pystray.Menu.SEPARATOR,
            item(lambda _: "Quit (stops the server)" if is_running() else "Quit", lambda: on_quit())))

    def start(self):
        self._icon.run_detached()

    def title(self, text):
        self._icon.title = text[:120]

    def notify(self, title, text):
        try:
            self._icon.notify(text, title)
        except Exception:
            pass

    def stop(self):
        try:
            self._icon.stop()
        except Exception:
            pass
