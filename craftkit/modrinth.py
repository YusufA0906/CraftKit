"""Modrinth: search for plugins, mods, datapacks and modpacks, and pick the right file for a server.

Command line (from the CraftKit folder):
    python -m craftkit.modrinth search chunky --engine paper --mc 1.21.11
    python -m craftkit.modrinth resolve sodium --engine fabric --mc 1.21.11
"""
import argparse
import json
import re

from . import net

API = "https://api.modrinth.com/v2"
# what each engine can load, best match first
LOADERS = {"paper": ["paper", "spigot", "bukkit"], "fabric": ["fabric"], "forge": ["forge"], "neoforge": ["neoforge"], "vanilla": []}
KIND = {"paper": "plugin", "fabric": "mod", "forge": "mod", "neoforge": "mod"}        # the Modrinth project type an engine uses
URL = re.compile(r"modrinth\.com/(?:mod|plugin|datapack|modpack|project)/([\w!@$()`.+,\"\-']+)(?:/version/([\w.+\-]+))?", re.I)


def _loaders(engine, kind):
    return ["datapack"] if kind == "datapack" else LOADERS.get(engine, [])


def search(query, kind, engine="", mc="", offset=0, limit=20):
    """Projects of one kind (plugin | mod | datapack | modpack) that fit the engine and Minecraft version."""
    facets = [[f"project_type:{kind}"]]
    loaders = _loaders(engine, kind)
    if loaders:
        facets.append([f"categories:{x}" for x in loaders])
    if mc:
        facets.append([f"versions:{mc}"])
    if kind in ("mod", "modpack"):
        facets.append(["server_side:required", "server_side:optional"])
    got = net.get_json(f"{API}/search", {"query": query, "facets": json.dumps(facets), "offset": offset, "limit": limit,
                                         "index": "relevance" if query else "downloads"}, timeout=20)
    hits = [{"id": h["project_id"], "slug": h["slug"], "title": h["title"], "description": h["description"],
             "author": h.get("author", ""), "downloads": h.get("downloads", 0), "icon": h.get("icon_url") or "",
             "source": "modrinth", "url": f"https://modrinth.com/{h.get('project_type', kind)}/{h['slug']}"}
            for h in got.get("hits", [])]
    return hits, got.get("total_hits", 0) > offset + len(hits)


def versions(project, engine="", mc="", kind=""):
    """A project's versions that fit, newest first."""
    params = {}
    loaders = _loaders(engine, kind)
    if loaders:
        params["loaders"] = json.dumps(loaders)
    if mc:
        params["game_versions"] = json.dumps([mc])
    return net.get_json(f"{API}/project/{project}/version", params, timeout=20)


def primary(version):
    files = version.get("files") or []
    return next((f for f in files if f.get("primary")), files[0] if files else None)


def _pick(found, loaders):
    """The newest release for the best-matching loader (a Paper build beats a Bukkit one)."""
    for loader in loaders or [None]:
        fit = [v for v in found if loader is None or loader in v.get("loaders", [])]
        best = next((v for v in fit if v.get("version_type") == "release"), fit[0] if fit else None)
        if best:
            return best
    return found[0] if found else None


def resolve(project, engine="", mc="", kind="", version_id=None, _seen=None):
    """The files to install for a project: itself and, recursively, everything it requires.

    Returns [{project, title, version, filename, url, sha512, size, dependency}]; raises when nothing fits.
    """
    seen = _seen if _seen is not None else set()
    meta = net.get_json(f"{API}/project/{project}", timeout=20)
    if meta["id"] in seen:
        return []
    seen.add(meta["id"])
    if version_id:
        version = net.get_json(f"{API}/version/{version_id}", timeout=20)
    else:
        version = _pick(versions(meta["id"], engine, mc, kind), _loaders(engine, kind))
    if not version:
        where = " ".join(x for x in (engine.capitalize(), mc) if x)
        raise ValueError(f"{meta['title']} has no version for {where or 'this server'}")
    f = primary(version)
    out = [{"project": meta["id"], "slug": meta["slug"], "title": meta["title"], "version": version["version_number"],
            "version_id": version["id"], "filename": f["filename"], "url": f["url"], "sha512": f["hashes"].get("sha512"),
            "size": f.get("size", 0), "dependency": _seen is not None}]
    for dep in version.get("dependencies", []):
        if dep.get("dependency_type") == "required" and dep.get("project_id"):
            try:
                out += resolve(dep["project_id"], engine, mc, kind, dep.get("version_id"), seen)
            except ValueError as e:
                out.append({"project": dep["project_id"], "title": str(e), "missing": True, "dependency": True})
    return out


def details(project):
    """What a project's page says: {text (Markdown), versions}."""
    meta = net.get_json(f"{API}/project/{project}", timeout=20)
    return {"text": meta.get("body") or meta.get("description") or "", "versions": meta.get("game_versions") or []}


def identify(hashes):
    """{sha1: version} for the files Modrinth recognises."""
    if not hashes:
        return {}
    r = net._session.post(f"{API}/version_files", json={"hashes": list(hashes), "algorithm": "sha1"}, timeout=30)
    r.raise_for_status()
    return r.json()


def updates(hashes, engine, mc, kind=""):
    """{sha1: newest version that fits the server} for recognised files."""
    if not hashes:
        return {}
    body = {"hashes": list(hashes), "algorithm": "sha1", "game_versions": [mc]}
    loaders = _loaders(engine, kind)
    if loaders:
        body["loaders"] = loaders
    r = net._session.post(f"{API}/version_files/update", json=body, timeout=30)
    r.raise_for_status()
    return r.json()


def from_url(url):
    """(project slug, version number or None) from a modrinth.com link, or None."""
    m = URL.search(url)
    return (m.group(1), m.group(2)) if m else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("search", "resolve"))
    ap.add_argument("query")
    ap.add_argument("--engine", default="paper")
    ap.add_argument("--mc", default="")
    ap.add_argument("--kind", default="")
    a = ap.parse_args()
    kind = a.kind or KIND.get(a.engine, "mod")
    if a.cmd == "search":
        hits, more = search(a.query, kind, a.engine, a.mc)
        for h in hits:
            print(f"{h['slug']:28} {h['downloads']:>10}  {h['title']}")
        print("more:", more)
    else:
        for f in resolve(a.query, a.engine, a.mc, kind):
            print(f)


if __name__ == "__main__":
    main()
