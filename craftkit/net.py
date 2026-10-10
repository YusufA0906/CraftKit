"""Small HTTP helpers: JSON lookups and checked downloads."""
import hashlib
import os
from pathlib import Path

import requests

from . import paths

UA = f"CraftKit/{paths.VERSION} (personal Minecraft server manager)"
_session = requests.Session()
_session.headers["User-Agent"] = UA


class Cancelled(Exception):
    pass


def get_json(url, params=None, timeout=30, headers=None):
    r = _session.get(url, params=params, timeout=timeout, headers=headers)
    r.raise_for_status()
    return r.json()


def download(url, dest, sha1=None, sha256=None, sha512=None, progress=lambda done, total: None,
             cancelled=lambda: False, headers=None):
    """Download to dest through a .part file; the file only appears under its name once its checksum matches."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    want = [(n, v.lower()) for n, v in (("sha1", sha1), ("sha256", sha256), ("sha512", sha512)) if v]
    hashes = {n: hashlib.new(n) for n, _ in want}
    try:
        with _session.get(url, stream=True, timeout=60, headers=headers) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            with open(part, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    if cancelled():
                        raise Cancelled()
                    f.write(chunk)
                    for h in hashes.values():
                        h.update(chunk)
                    done += len(chunk)
                    progress(done, total)
        for name, value in want:
            if hashes[name].hexdigest() != value:
                raise ValueError(f"{dest.name} failed its {name} check (the download was damaged or changed)")
        os.replace(part, dest)
    finally:
        if part.exists():
            part.unlink()
    return dest
