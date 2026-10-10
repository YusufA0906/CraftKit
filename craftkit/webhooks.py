"""Webhooks: tell another service when something happens on the server.

A hook is {"url", "events": [...], "format": "discord" | "json"}. Discord hooks get {"content": text}; plain ones
get {"event", "server", "text", "time", ...details}.
"""
import threading
import time

from . import net

EVENTS = {"start": "Server started", "stop": "Server stopped", "crash": "Server crashed", "join": "Player joined",
          "leave": "Player left", "backup": "Backup finished", "alert": "An alert went off"}


def clean(hooks):
    """Hooks as stored: https only, known events, at most 10."""
    out = []
    for h in hooks if isinstance(hooks, list) else []:
        url = str(h.get("url", "")).strip()
        if not url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            continue
        fmt = "discord" if h.get("format") == "discord" or "discord.com/api/webhooks" in url else "json"
        out.append({"url": url, "events": [e for e in h.get("events", []) if e in EVENTS] or list(EVENTS), "format": fmt})
    return out[:10]


def send(hook, event, server, text, details=None):
    """POST one event to one hook. Returns "" or what went wrong."""
    body = {"content": f"**{server}** · {text}"} if hook["format"] == "discord" else \
        {"event": event, "server": server, "text": text, "time": int(time.time()), **(details or {})}
    try:
        r = net._session.post(hook["url"], json=body, timeout=10)
        return "" if r.status_code < 300 else f"The service answered {r.status_code}"
    except Exception as e:
        return str(e).splitlines()[0][:200]


def fire(hooks, event, server, text, details=None):
    """Send an event to every hook that wants it, without making the caller wait."""
    for hook in hooks:
        if event in hook["events"]:
            threading.Thread(target=send, args=(hook, event, server, text, details), daemon=True).start()
