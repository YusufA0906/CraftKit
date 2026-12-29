"""CraftKit: run and manage Minecraft servers from one window.

Double-click this file to open the app; there's no console window.
"""
import os
import sys
from pathlib import Path

# pythonw has no console; anything that prints would crash without these
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _window_background(theme):
    """The page colour the window starts with, so a dark theme doesn't flash white while the page loads."""
    if theme == "glass":
        return "#1c2334"                             # --backdrop in ui/app.css
    dark = theme == "dark"
    if theme == "system":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                dark = winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except Exception:
            dark = False
    return "#0d0e10" if dark else "#fafbfc"          # --side in ui/app.css (the canvas takes it)


def main():
    try:
        import webview
    except ImportError:
        import tkinter.messagebox
        tkinter.messagebox.showerror("CraftKit", "CraftKit needs pywebview.\n\nOpen a terminal in the CraftKit "
                                                 "folder and run:\n    pip install -r requirements.txt")
        return

    from craftkit import instance, paths, titlebar
    from craftkit.webapp import Api

    # dragged onto the icon, or typed after the name (made absolute here: the open copy has another working folder)
    files = [os.path.abspath(a) for a in sys.argv[1:] if not a.startswith("--")]
    if not instance.claim():                         # already open: hand the files over and bring it to the front
        instance.send(files)
        return

    try:   # own taskbar button and icon, instead of being grouped under Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CraftKit.App")
    except Exception:
        pass

    api = Api()
    width, height, maximized = api.window_geometry()      # Settings > Window size
    look = api.get_settings()
    background = _window_background(look.get("theme", "system"))
    window = webview.create_window("CraftKit", str(paths.UI / "index.html"), js_api=api,
                                   width=width, height=height, maximized=maximized, min_size=(900, 640),
                                   background_color=background)
    api._window = window
    titlebar.install(window)                        # no Windows title bar: the page reaches the top edge and draws its own
    # the window's edge (and the title bar, where Windows still draws it) starts in the page's colour too; the page
    # asks again once it has drawn its theme
    def shown():
        if look.get("theme") == "glass":
            api.window_tint("glass", look.get("backdrop", ""))
        else:
            api._tint(background)

    window.events.shown += shown
    api._watch_window()
    window.events.loaded += api._bind_drop          # files dropped on the content pages, with their real paths
    try:
        instance.listen(api._arrived)               # a later launch hands its files to this one
    except OSError:
        pass
    if files:
        api.open_with(files)

    # While a server is running, or with Settings > Appearance > Keep running in the tray on, closing the window
    # only hides it: CraftKit stays in the tray.
    quitting = []

    def quit_app():
        quitting.append(True)
        api._shutdown()                              # saves the world and stops the server
        window.destroy()

    def closing():
        if quitting:
            return
        if api._runner.active:
            window.hide()
            api._notify("CraftKit is still running", f"{api._runner.server['name']} stays up. "
                        "Use the tray icon to open CraftKit or quit.")
            return False
        if api._load()["tray"]:
            window.hide()
            api._notify("CraftKit is still running", "Use the tray icon to open CraftKit or quit.")
            return False

    try:
        from craftkit.tray import Tray
        tray = Tray(on_show=api._front,on_stop=api._runner.stop, on_quit=quit_app, is_running=lambda: api._runner.active)
        tray.start()
        api._tray = tray                             # alerts raise their notifications through it
    except Exception:                                # no tray (pystray missing): closing asks nothing and stops the server
        tray = None
    if tray:
        window.events.closing += closing
    webview.start(icon=str(paths.ICON) if paths.ICON.exists() else None)
    api._shutdown()
    if tray:
        tray.stop()


if __name__ == "__main__":
    main()
