"""Hangar, PaperMC's own plugin site: search and downloads through its public API (no key).

Hangar only has plugins. Some projects keep their files elsewhere (GitHub, mostly); those come back with "manual":
the page to fetch the file from by hand.
"""
import re

from . import net

API = "https://hangar.papermc.io/api/v1"
SITE = "https://hangar.papermc.io"
URL = re.compile(r"hangar\.papermc\.io/([\w.\-]+)/([\w.\-]+)", re.I)
NOT_OWNERS = {"api", "auth", "guidelines", "staff", "tools", "version", "terms", "privacy"}   # site pages, not projects


def from_url(url):
    """The project slug in a hangar.papermc.io link, or None."""
    m = URL.search(url)
    return m.group(2) if m and m.group(1).lower() not in NOT_OWNERS else None


def search(query, mc="", offset=0, limit=20):
    """Paper plugins that fit the Minecraft version, the most downloaded first."""
    params = {"platform": "PAPER", "sort": "-downloads", "limit": limit, "offset": offset}
    if query:
        params["q"] = query
    if mc:
        params["version"] = mc
    got = net.get_json(f"{API}/projects", params, timeout=20)
    hits = [{"id": p["namespace"]["slug"], "slug": p["namespace"]["slug"], "title": p["name"], "description": p.get("description") or "",
             "author": p["namespace"]["owner"], "downloads": int((p.get("stats") or {}).get("downloads", 0)),
             "icon": p.get("avatarUrl") or "", "source": "hangar",
             "url": f"{SITE}/{p['namespace']['owner']}/{p['namespace']['slug']}"} for p in got.get("result", [])]
    return hits, (got.get("pagination") or {}).get("count", 0) > offset + len(hits)


def resolve(project, mc="", _seen=None):
    """Like modrinth.resolve: the newest fitting file of a project and of everything it requires."""
    seen = _seen if _seen is not None else set()
    if str(project).lower() in seen:
        return []
    seen.add(str(project).lower())
    p = net.get_json(f"{API}/projects/{project}", timeout=20)
    slug, page = p["namespace"]["slug"], f"{SITE}/{p['namespace']['owner']}/{p['namespace']['slug']}"
    seen.add(slug.lower())
    params = {"platform": "PAPER", "limit": 1}
    if mc:
        params["platformVersion"] = mc
    # a release before a test build: projects with nightly snapshots have pages of those ahead of the last release
    found = net.get_json(f"{API}/projects/{slug}/versions", {**params, "channel": "Release"}, timeout=20).get("result", []) \
        or net.get_json(f"{API}/projects/{slug}/versions", params, timeout=20).get("result", [])
    if not found:
        raise ValueError(f"{p['name']} has no file for Paper {mc}".strip())
    v = found[0]
    d = (v.get("downloads") or {}).get("PAPER") or {}
    info = d.get("fileInfo") or {}
    item = {"project": slug, "title": p["name"], "version": v.get("name", ""), "filename": info.get("name") or f"{slug}.jar",
            "dependency": _seen is not None, "date": v.get("createdAt", ""), "source": "hangar"}
    if d.get("downloadUrl"):
        item.update(url=d["downloadUrl"], sha256=info.get("sha256Hash"), size=info.get("sizeBytes", 0))
    else:                                                  # the author keeps the file somewhere else
        item["manual"] = d.get("externalUrl") or page
    out = [item]
    for dep in (v.get("pluginDependencies") or {}).get("PAPER") or []:
        if not dep.get("required"):
            continue
        if dep.get("externalUrl") or not dep.get("name"):  # not on Hangar: its own page
            out.append({"project": dep.get("name", ""), "title": dep.get("name") or "A plugin it needs", "filename": f"{dep.get('name', 'plugin')}.jar",
                        "manual": dep.get("externalUrl") or page, "dependency": True})
            continue
        try:
            out += resolve(dep["name"], mc, seen)
        except Exception as e:
            out.append({"project": dep["name"], "title": str(e) if isinstance(e, ValueError) else f"{dep['name']} wasn't found on Hangar",
                        "missing": True, "dependency": True})
    return out


def details(project):
    """What a project's page says: {text (Markdown), versions}."""
    p = net.get_json(f"{API}/projects/{project}", timeout=20)
    try:                                                   # the page itself is served apart from the project, as text
        r = net._session.get(f"{API}/pages/main/{p['namespace']['slug']}", timeout=20)
        text = r.text if r.ok else ""
    except Exception:
        text = ""
    listed = (p.get("supportedPlatforms") or {}).get("PAPER") or []
    return {"text": text or p.get("description") or "", "versions": sorted(listed, key=lambda v: [int(x) for x in re.findall(r"\d+", v)])}
