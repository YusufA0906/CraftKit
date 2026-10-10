"""Chat, joins and leaves from a server's past log files (logs/*.log.gz and logs/latest.log), searchable.

Each log file is read once: what it holds is kept in CraftKit's cache folder, keyed by the file's name, size and
modified time, so only new or changed logs are read again. A log line carries a time but no date; the date comes
from the file's name (or, for latest.log, from when it was last written), stepping a day whenever the clock in the
file runs backwards.

Command line (from the CraftKit folder):
    python -m craftkit.history <server folder> [words to search for]
"""
import argparse
import calendar
import gzip
import json
import re
import time
from pathlib import Path

from . import net, paths

LATEST = "latest.log"
_ARCHIVE = re.compile(r"(\d{4})-(\d{2})-(\d{2})-\d+\.log\.gz$")
# "[12:00:00] [Server thread/INFO]: text", "[12:00:00 INFO]: text" (Paper) and "[12:00:00] [Server thread/INFO] [mod/Class]: text"
_LINE = re.compile(r"^\[(\d{2}):(\d{2}):(\d{2})[^\]]*\](?: \[[^\]]*\])*: (.*)$")
_CHAT = re.compile(r"^(?:\[Not Secure\] )?<([^<>]{1,40})> (.*)$")
_MOVE = re.compile(r"^(\w{1,16}) (joined|left) the game$")
PAGE = 200
_mem = {}                                             # cache folder -> (signature of its files, every event, oldest first)


def _cache(server_id):
    return paths.CACHE / "history" / re.sub(r"\W", "", str(server_id))


def _logs(folder):
    """The log files worth reading, oldest first: [(path, name, size, modified)]."""
    d = Path(folder) / "logs"
    out = []
    if d.is_dir():
        for p in d.iterdir():
            if p.name == LATEST or _ARCHIVE.match(p.name):
                st = p.stat()
                out.append((p, p.name, st.st_size, int(st.st_mtime)))
    return sorted(out, key=lambda x: (x[1] == LATEST, x[1]))


def _parse(path, name, modified):
    """The events of one log file: [[epoch seconds, "c" | "j" | "l", player, text]]."""
    raw = gzip.open(path, "rb").read() if name.endswith(".gz") else Path(path).read_bytes()
    found, days, last = [], 0, -1
    for line in raw.decode("utf-8", errors="replace").splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        clock = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        if clock < last - 3600:                       # past midnight (an hour's slack: lines aren't always in order)
            days += 1
        last = max(clock, last) if clock >= last - 3600 else clock
        body = m.group(4)
        chat = _CHAT.match(body)
        move = None if chat else _MOVE.match(body)
        if chat:
            found.append([days, clock, "c", chat.group(1), chat.group(2)[:500]])
        elif move:
            found.append([days, clock, "j" if move.group(2) == "joined" else "l", move.group(1), ""])
    m = _ARCHIVE.match(name)
    if m:                                             # the name carries the day the log started on
        start = calendar.timegm((int(m.group(1)), int(m.group(2)), int(m.group(3)), 0, 0, 0))
    else:                                             # latest.log: it was last written today, so it started `days` ago
        t = time.localtime(modified)
        start = calendar.timegm((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0)) - days * 86400
    out = []
    for day, clock, kind, player, text in found:
        d = time.gmtime(start + day * 86400)          # the day as a calendar date, then that local time on it
        out.append([int(time.mktime((d.tm_year, d.tm_mon, d.tm_mday, clock // 3600, clock % 3600 // 60, clock % 60, 0, 0, -1))), kind, player, text])
    return out


def _stale(folder, server_id):
    """The log files whose cached copy is missing or out of date."""
    cache, out = _cache(server_id), []
    for path, name, size, modified in _logs(folder):
        try:
            head = json.loads((cache / f"{name}.json").read_text(encoding="utf-8"))
            if head["size"] == size and head["modified"] == modified:
                continue
        except (OSError, ValueError, KeyError):
            pass
        out.append((path, name, size, modified))
    return out


def _read_in(server_id, todo, log=lambda text: None, progress=lambda done, total: None, cancelled=lambda: False):
    cache = _cache(server_id)
    cache.mkdir(parents=True, exist_ok=True)
    for i, (path, name, size, modified) in enumerate(todo, 1):
        if cancelled():
            raise net.Cancelled()
        log(f"Reading {name} ({i} of {len(todo)}) ...")
        try:
            events = _parse(path, name, modified)
        except (OSError, EOFError, gzip.BadGzipFile):
            events = []                               # a log cut short or still being written: skipped this time
        (cache / f"{name}.json").write_text(json.dumps({"size": size, "modified": modified, "events": events}), encoding="utf-8")
        progress(i, len(todo))


def scan(folder, server_id, log=print, progress=lambda done, total: None, cancelled=lambda: False):
    """Read every new or changed log file into the cache. Returns how many files were read."""
    todo = _stale(folder, server_id)
    _read_in(server_id, todo, log, progress, cancelled)
    return len(todo)


def _events(folder, server_id):
    """Every cached event of the logs that still exist, oldest first."""
    cache = _cache(server_id)
    logs = _logs(folder)
    sig = tuple((name, size, modified) for _, name, size, modified in logs)
    got = _mem.get(str(cache))
    if got and got[0] == sig:
        return got[1]
    out = []
    for _, name, _, _ in logs:
        try:
            out += json.loads((cache / f"{name}.json").read_text(encoding="utf-8"))["events"]
        except (OSError, ValueError, KeyError):
            pass
    out.sort(key=lambda e: e[0])
    _mem[str(cache)] = (sig, out)
    return out


def search(folder, server_id, query="", kind="", player="", before=0):
    """A page of matching events, newest first.

    kind: "" (everything), "chat" or "moves" (joins and leaves). before: only events older than this time (paging).
    Returns {"need_scan": n} when n archived logs haven't been read yet (scan() does that, as a task); otherwise
    {"events": [{t, kind, player, text}], "more", "players", "files", "oldest"}.
    """
    todo = _stale(folder, server_id)
    old = [x for x in todo if x[1] != LATEST]
    if old:
        return {"need_scan": len(old)}
    _read_in(server_id, todo)                         # only latest.log, which changes while the server runs
    events = _events(folder, server_id)
    words = [w for w in str(query or "").lower().split() if w]
    kinds = {"chat": "c", "moves": "jl"}.get(kind, "cjl")
    who = str(player or "").lower()
    out, more = [], False
    for t, k, name, text in reversed(events):
        if before and t >= before or k not in kinds or (who and name.lower() != who):
            continue
        hay = f"{name} {text}".lower()
        if any(w not in hay for w in words):
            continue
        if len(out) == PAGE:
            more = True
            break
        out.append({"t": t, "kind": {"c": "chat", "j": "join", "l": "leave"}[k], "player": name, "text": text})
    names = {}
    for _, _, name, _ in events:
        names[name] = names.get(name, 0) + 1
    return {"events": out, "more": more, "players": sorted(names, key=lambda n: (-names[n], n.lower()))[:200],
            "files": len(_logs(folder)), "oldest": events[0][0] if events else 0, "total": len(events)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("words", nargs="*")
    a = ap.parse_args()
    scan(a.folder, "cli")
    for e in reversed(search(a.folder, "cli", " ".join(a.words))["events"]):
        what = f"<{e['player']}> {e['text']}" if e["kind"] == "chat" else f"{e['player']} {'joined' if e['kind'] == 'join' else 'left'}"
        print(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["t"])), what)


if __name__ == "__main__":
    main()
