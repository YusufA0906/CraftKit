"""The window without Windows' title bar, so the page (and the Glass picture) reaches the top edge.

The window keeps its normal frame: its shadow, resizing by the edges, snapping, the minimise and maximise animations.
Only the caption is taken out, by answering WM_NCCALCSIZE ourselves, and the page draws its own bar there
(`.winbar` in ui/index.html). WebView2 treats what the page marks `app-region: drag` as the title bar: dragging,
double-click to maximise, right-click for the window menu.

If any part of this can't be set up (an old WebView2, a different renderer), the normal title bar stays and
`own(window)` says so; the page only draws its bar when it does.
"""
import ctypes
from ctypes import wintypes

GWLP_WNDPROC = -4
WM_WINDOWPOSCHANGING = 0x0046
WM_WINDOWPOSCHANGED = 0x0047
SWP_NOSIZE = 0x0001
WM_NCDESTROY = 0x0082
WM_NCCALCSIZE = 0x0083
WM_NCLBUTTONDOWN = 0x00A1
HTTOP, HTTOPLEFT, HTTOPRIGHT = 12, 13, 14
EDGES = {"top": HTTOP, "top-left": HTTOPLEFT, "top-right": HTTOPRIGHT}
FRAME_CHANGED = 0x0020 | 0x0002 | 0x0001 | 0x0004 | 0x0010      # SWP_FRAMECHANGED, and: don't move, size, reorder, activate

_PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class _WINDOWPOS(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("after", wintypes.HWND), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("cx", ctypes.c_int), ("cy", ctypes.c_int), ("flags", wintypes.UINT)]


_windows = {}                      # hwnd -> {"old": the window's own procedure, "proc": ours (kept alive), "own": bool}


def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.SetWindowLongPtrW.restype = ctypes.c_void_p
    u.SetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_void_p)
    u.CallWindowProcW.restype = ctypes.c_ssize_t
    u.CallWindowProcW.argtypes = (ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    u.IsZoomed.argtypes = (wintypes.HWND,)
    u.IsIconic.argtypes = (wintypes.HWND,)
    u.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    u.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
    u.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    return u


def install(window):
    """Call before webview.start(): takes the title bar off `window` just before it is first shown."""
    window.events.before_show += lambda: _before_show(window)


def own(window):
    """True while the page has to draw the title bar itself."""
    return any(w["own"] and w["window"] is window for w in _windows.values())


def maximized(window):
    hwnd = _hwnd(window)
    return bool(hwnd and _user32().IsZoomed(hwnd))


def resize_from(window, edge):
    """Start resizing by the top edge or a top corner, which the frame no longer has: the page calls this when the
    pointer goes down on its own thin strip there."""
    hwnd = _hwnd(window)
    if not hwnd or edge not in EDGES or not own(window):
        return False
    u = _user32()

    def start():
        u.ReleaseCapture()
        u.PostMessageW(hwnd, WM_NCLBUTTONDOWN, EDGES[edge], 0)

    try:
        from System import Action                    # pythonnet, as pywebview uses it
        window.native.BeginInvoke(Action(start))     # the capture can only be let go on the window's own thread
        return True
    except Exception:
        return False


def _hwnd(window):
    try:
        return window.native.Handle.ToInt64()
    except Exception:
        return 0


def _before_show(window):
    """Runs on the window's thread, with the window made but not yet shown."""
    try:
        form = window.native
        hwnd = form.Handle.ToInt64()
        browser = form.browser.webview               # the WebView2 control (missing on other renderers: no change)
        browser.CoreWebView2InitializationCompleted += lambda sender, args: _browser_ready(hwnd, sender, args)
    except Exception:
        return
    u = _user32()
    entry = {"window": window, "own": False, "old": None, "proc": None, "zoomed": False, "hold": None}

    def proc(h, msg, wparam, lparam):
        old = entry["old"]
        try:
            if msg == WM_NCCALCSIZE and wparam and entry["own"]:
                rect = wintypes.RECT.from_address(lparam)        # the window's new outer rectangle
                top, left = rect.top, rect.left
                result = u.CallWindowProcW(old, h, msg, wparam, lparam)
                # the frame's own answer leaves room for the caption: keep its sides and bottom, give the top back.
                # Maximized, the window hangs over the screen's edges by the frame's width, at the top too.
                rect.top = top + (rect.left - left if u.IsZoomed(h) else 0)
                return result
            if msg == WM_WINDOWPOSCHANGED and entry["own"] and not u.IsIconic(h):
                # Coming back from maximized, WinForms sizes the window from the page area it remembered, adding a
                # caption that is no longer there: the window would grow each time. Hold it to the size Windows
                # restored it to while WinForms handles the change.
                was, entry["zoomed"] = entry["zoomed"], bool(u.IsZoomed(h))
                if was and not entry["zoomed"]:
                    now = wintypes.RECT()
                    u.GetWindowRect(h, ctypes.byref(now))
                    entry["hold"] = (now.right - now.left, now.bottom - now.top)
                    try:
                        return u.CallWindowProcW(old, h, msg, wparam, lparam)
                    finally:
                        entry["hold"] = None
            if msg == WM_WINDOWPOSCHANGING and entry["hold"]:
                pos = _WINDOWPOS.from_address(lparam)
                if not pos.flags & SWP_NOSIZE:
                    pos.cx, pos.cy = entry["hold"]
            if msg == WM_NCDESTROY:
                u.SetWindowLongPtrW(h, GWLP_WNDPROC, old)
                _windows.pop(h, None)
        except Exception:
            pass
        return u.CallWindowProcW(old, h, msg, wparam, lparam)

    entry["proc"] = _PROC(proc)
    entry["old"] = u.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, ctypes.cast(entry["proc"], ctypes.c_void_p))
    if not entry["old"]:
        return
    _windows[hwnd] = entry
    _set(hwnd, True)


def _set(hwnd, on):
    entry = _windows.get(hwnd)
    if entry:
        entry["own"] = on
        _user32().SetWindowPos(hwnd, None, 0, 0, 0, 0, FRAME_CHANGED)       # asks for WM_NCCALCSIZE again


def _browser_ready(hwnd, sender, args):
    """WebView2 is up: let the page's drag regions act as the title bar. Without that there would be no way to move
    the window, so the real title bar comes back."""
    try:
        sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
    except Exception:
        _set(hwnd, False)
