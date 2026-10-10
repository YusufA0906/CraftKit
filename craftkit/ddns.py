"""Dynamic DNS: keep a name (yourname.duckdns.org) pointing at this home's public address, which providers change
now and then. Friends then join with the name instead of an IP address.

Only DuckDNS for now. It works out the address itself from where the request comes from, so nothing about this PC
is sent except the name and the account's token. The token is a secret: it never appears in an error or a log.

Command line (from the CraftKit folder):
    python -m craftkit.ddns <name> <token>
"""
import argparse
import re
import threading
import time

from . import net

URL = "https://www.duckdns.org/update"
SUFFIX = ".duckdns.org"
EVERY = 300                         # seconds between updates while it is on
_NAME = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")


def clean(text):
    """The DuckDNS name from whatever was typed (myname, myname.duckdns.org, https://myname.duckdns.org/), or ""."""
    name = re.sub(r"^https?://", "", str(text or "").strip().lower()).split("/")[0].split(":")[0].removesuffix(SUFFIX)
    return name if _NAME.fullmatch(name) else ""


def update(name, token):
    """Tell DuckDNS this name lives here now. Raises ValueError with a reason that is safe to show."""
    try:
        r = net._session.get(URL, params={"domains": name, "token": token, "ip": ""}, timeout=15)
        answer = r.text.strip()[:2]
    except Exception:                                  # the exception's own text holds the address, token included
        raise ValueError("DuckDNS couldn't be reached. Check the internet connection.") from None
    if answer != "OK":
        raise ValueError("DuckDNS refused the update. Check the name and the token (both are on duckdns.org after signing in).")


class Updater:
    """Updates the name every EVERY seconds while conf() says it is on. conf: () -> (on, name, token)."""

    def __init__(self, conf):
        self._conf = conf
        self.last = {"when": 0, "ok": None, "error": ""}
        threading.Thread(target=self._loop, daemon=True).start()

    def now(self):
        on, name, token = self._conf()
        if not (name and token):
            self.last = {"when": int(time.time()), "ok": False, "error": "Add the name and its token first."}
            return self.last
        try:
            update(name, token)
            self.last = {"when": int(time.time()), "ok": True, "error": ""}
        except ValueError as e:
            self.last = {"when": int(time.time()), "ok": False, "error": str(e)}
        return self.last

    def _loop(self):
        while True:
            time.sleep(20)
            try:
                on, name, token = self._conf()
                if on and name and token and time.time() - self.last["when"] >= EVERY:
                    self.now()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("token")
    a = ap.parse_args()
    update(clean(a.name), a.token)
    print("updated", clean(a.name) + SUFFIX)


if __name__ == "__main__":
    main()
