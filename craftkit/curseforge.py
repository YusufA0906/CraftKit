"""CurseForge: search and downloads through its official API, which needs the owner's own API key.

The key comes from https://console.curseforge.com and is typed into Settings. Some projects forbid downloads
through the API; those come back with "manual": the page to fetch the file from by hand.
"""
from . import net

API = "https://api.curseforge.com/v1"
GAME = 432                                              # Minecraft
CLASS = {"mod": 6, "plugin": 5, "modpack": 4471, "datapack": 6945}
LOADER = {"forge": 1, "fabric": 4, "quilt": 5, "neoforge": 6}


def _get(key, path, params=None):
    if not key:
        raise ValueError("Add your CurseForge API key in Settings first")
    try:
        return net.get_json(API + path, params, timeout=25, headers={"x-api-key": key, "Accept": "application/json"})["data"]
    except Exception as e:
        if "403" in str(e):
            raise ValueError("CurseForge refused the API key. Check it in Settings.")
        raise


def search(key, query, kind, engine="", mc="", offset=0, limit=20):
    params = {"gameId": GAME, "classId": CLASS[kind], "searchFilter": query, "index": offset, "pageSize": limit,
              "sortField": 2, "sortOrder": "desc"}                # 2 = popularity
    if mc:
        params["gameVersion"] = mc
    if engine in LOADER and kind in ("mod", "modpack"):
        params["modLoaderType"] = LOADER[engine]
    data = _get(key, "/mods/search", params)
    hits = [{"id": str(m["id"]), "slug": m["slug"], "title": m["name"], "description": m.get("summary", ""),
             "author": ", ".join(a["name"] for a in m.get("authors", [])[:2]), "downloads": int(m.get("downloadCount", 0)),
             "icon": (m.get("logo") or {}).get("thumbnailUrl") or "", "source": "curseforge",
             "url": (m.get("links") or {}).get("websiteUrl") or ""} for m in data]
    return hits, len(data) == limit


def _file_item(mod, f, dependency=False):
    sha1 = next((h["value"] for h in f.get("hashes", []) if h.get("algo") == 1), None)
    item = {"project": str(mod["id"]), "title": mod["name"], "version": f.get("displayName", ""), "filename": f["fileName"],
            "url": f.get("downloadUrl"), "sha1": sha1, "size": f.get("fileLength", 0), "dependency": dependency,
            "file_id": f.get("id"), "date": f.get("fileDate", "")}
    if not item["url"]:                                    # the author doesn't allow downloads outside CurseForge
        item["manual"] = f"{(mod.get('links') or {}).get('websiteUrl', '')}/files/{f['id']}"
    return item


def resolve(key, project, engine="", mc="", kind="mod", _seen=None):
    """Like modrinth.resolve: the newest fitting file of a project and of everything it requires."""
    seen = _seen if _seen is not None else set()
    if str(project) in seen:
        return []
    seen.add(str(project))
    mod = _get(key, f"/mods/{project}")
    params = {"pageSize": 20}
    if mc:
        params["gameVersion"] = mc
    if engine in LOADER and kind == "mod":
        params["modLoaderType"] = LOADER[engine]
    found = _get(key, f"/mods/{project}/files", params)
    if not found:
        raise ValueError(f"{mod['name']} has no file for {engine.capitalize()} {mc}".strip())
    f = found[0]
    out = [_file_item(mod, f, _seen is not None)]
    for dep in f.get("dependencies", []):
        if dep.get("relationType") == 3:                   # required
            try:
                out += resolve(key, dep["modId"], engine, mc, kind, seen)
            except ValueError as e:
                out.append({"project": str(dep["modId"]), "title": str(e), "missing": True, "dependency": True})
    return out


def details(key, project):
    """What a project's page says: {text (HTML), versions}."""
    return {"text": _get(key, f"/mods/{project}/description") or "", "versions": []}


def pack_files(key, manifest):
    """The download list of a CurseForge modpack manifest: [{filename, url | manual, sha1, ...}]."""
    wanted = [f for f in manifest.get("files", []) if f.get("required", True)]
    if not wanted:
        return []
    r = net._session.post(API + "/mods/files", json={"fileIds": [f["fileID"] for f in wanted]}, timeout=60,
                          headers={"x-api-key": key, "Accept": "application/json"})
    r.raise_for_status()
    got = {f["id"]: f for f in r.json()["data"]}
    r = net._session.post(API + "/mods", json={"modIds": sorted({f["projectID"] for f in wanted})}, timeout=60,
                          headers={"x-api-key": key, "Accept": "application/json"})
    r.raise_for_status()
    mods = {m["id"]: m for m in r.json()["data"]}
    return [_file_item(mods.get(f["projectID"], {"id": f["projectID"], "name": str(f["projectID"])}), got[f["fileID"]])
            for f in wanted if f["fileID"] in got]
