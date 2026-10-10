"""SpigotMC plugin pages, through the Spiget API. Only free plugins hosted on SpigotMC itself can be downloaded."""
import base64
import re
from urllib.parse import quote

import requests

from . import net

API = "https://api.spiget.org/v2"
SITE = "https://www.spigotmc.org"
URL = re.compile(r"spigotmc\.org/resources/(?:[^/]*\.)?(\d+)", re.I)


def from_url(url):
    """The resource id in a spigotmc.org link, or None."""
    m = URL.search(url)
    return m.group(1) if m else None


def _num(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def tested(versions, mc=""):
    """(newest Minecraft version a resource lists, whether mc is among them: True, False, or None when it can't be told)."""
    listed = [str(v) for v in versions or [] if _num(v)]
    if not listed:
        return "", None
    newest = max(listed, key=_num)
    want = _num(mc)
    if not want:
        return newest, None
    return newest, any(_num(v) in (want, want[:2]) for v in listed)     # "1.21" covers 1.21.4


def search(query, offset=0, limit=20, mc=""):
    """Free plugins by name, the most downloaded first. Spiget can't narrow a search to a Minecraft version, so each
    hit says whether its author lists mc as tested ("fits", with "tested": the newest version listed)."""
    # Its pages start at 1. offset counts the rows shown so far, which is short of a full page when paid ones were left out.
    params = {"size": limit, "page": -(-offset // limit) + 1, "sort": "-downloads",
              "fields": "id,name,tag,downloads,icon.url,premium,testedVersions"}
    query = re.sub(r"[/\\]+", " ", query).strip()
    try:
        if query:
            got = net.get_json(f"{API}/search/resources/{quote(query, safe='')}", {**params, "field": "name"}, timeout=20)
        else:
            got = net.get_json(f"{API}/resources/free", params, timeout=20)
    except requests.HTTPError as e:
        if e.response is None or e.response.status_code != 404:    # 404 is how Spiget says "nothing matches"
            raise
        got = []
    hits = []
    for r in got:
        if r.get("premium"):
            continue
        newest, fits = tested(r.get("testedVersions"), mc)
        hits.append({"id": str(r["id"]), "slug": str(r["id"]), "title": r.get("name", ""), "description": r.get("tag") or "", "author": "",
                     "downloads": int(r.get("downloads", 0)), "icon": f"{SITE}/{r['icon']['url']}" if (r.get("icon") or {}).get("url") else "",
                     "source": "spigot", "url": f"{SITE}/resources/{r['id']}/", "tested": newest, "fits": fits})
    return hits, len(got) == limit


def resolve(resource_id):
    """One installable item for a Spigot resource; "manual" (its page) when it can't be downloaded for you."""
    r = net.get_json(f"{API}/resources/{resource_id}", timeout=20)
    page = f"{SITE}/resources/{resource_id}/"
    name = re.sub(r"[^\w.\- ]", "", r.get("name", f"resource-{resource_id}")).strip() or f"resource-{resource_id}"
    try:                                                   # which version the download is, so a later one can be noticed
        v = net.get_json(f"{API}/resources/{resource_id}/versions/latest", timeout=20)
    except Exception:
        v = {}
    item = {"project": str(resource_id), "title": r.get("name", name), "version": str(v.get("name") or ""), "version_id": str(v.get("id") or ""),
            "filename": f"{name}.jar", "dependency": False, "source": "spigot"}
    if r.get("premium") or r.get("external") or (r.get("file") or {}).get("type") != ".jar":
        return {**item, "manual": page}
    return {**item, "url": f"{API}/resources/{resource_id}/download"}


def details(resource_id, mc=""):
    """What a resource's page says: {text (HTML), versions, fits}."""
    r = net.get_json(f"{API}/resources/{resource_id}", timeout=20)
    try:
        text = base64.b64decode(r.get("description") or "").decode("utf-8", "replace")
    except Exception:
        text = ""
    newest, fits = tested(r.get("testedVersions"), mc)
    return {"text": text, "versions": [str(v) for v in r.get("testedVersions") or []], "fits": fits, "tested": newest}
