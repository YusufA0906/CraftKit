"""What is installed on a server: plugins, mods and datapacks, and whether they fit it.

Command line (from the CraftKit folder):
    python -m craftkit.content <server folder> --engine paper --mc 1.21.11
"""
import argparse
import hashlib
import html
import json
import re
import shutil
import zipfile
from pathlib import Path

from . import files, modrinth, paths, players

FOLDER = {"plugin": "plugins", "mod": "mods"}
RECORD = "craftkit-content.json"    # in the server's folder: where the files Modrinth doesn't know were downloaded from
SOURCES = ("spigot", "hangar")
_LOOKED = {}
ENGINE_NAME = {"paper": "Paper", "fabric": "Fabric", "forge": "Forge", "neoforge": "NeoForge", "quilt": "Quilt"}
BUILT_IN = {"minecraft", "java", "fabricloader", "fabric-loader", "forge", "neoforge", "quilt_loader"}


def folder_for(server, kind):
    """Where a kind of content lives in this server's folder."""
    root = Path(server["path"])
    return players.world_folder(root) / "datapacks" if kind == "datapack" else root / FOLDER[kind]


def kind_for(engine):
    return {"paper": "plugin", "fabric": "mod", "forge": "mod", "neoforge": "mod"}.get(engine)


def _ver(text):
    """"1.21.11" -> (1, 21, 11); None when it isn't a plain release number."""
    m = re.fullmatch(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(text).strip())
    return tuple(int(x or 0) for x in m.groups()) if m else None


def _fabric_ok(pred, mc):
    """Does a Fabric version predicate (">=1.21", "~1.21.4", "1.21.x", a list = any of) allow this version?"""
    if isinstance(pred, list):
        got = [_fabric_ok(p, mc) for p in pred]
        return True if True in got else (None if None in got else False)
    have = _ver(mc)
    if have is None:
        return None
    for part in str(pred).split():
        m = re.fullmatch(r"(>=|<=|>|<|=|~|\^)?\s*([\dxX*.]+)(?:-.*)?", part)
        if part == "*":
            continue
        if not m:
            return None
        op, raw = m.group(1) or "=", m.group(2)
        if "x" in raw.lower() or "*" in raw:
            lead = tuple(int(x) for x in re.findall(r"\d+", raw.lower().split("x")[0].split("*")[0]))
            if have[:len(lead)] != lead:
                return False
            continue
        want = _ver(raw)
        if want is None:
            return None
        ok = {">=": have >= want, "<=": have <= want, ">": have > want, "<": have < want, "=": have == want,
              "~": have >= want and have[:2] == want[:2], "^": have >= want and have[0] == want[0]}[op]
        if not ok:
            return False
    return True


def _range_ok(rng, mc):
    """Does a Maven range ("[1.20.1,1.21)", "[1.20.1]", "1.20.1") allow this version?"""
    have = _ver(mc)
    if have is None:
        return None
    rng = str(rng).strip()
    if not rng or rng == "*":
        return True
    for lo_b, lo, hi, hi_b in re.findall(r"([\[(])\s*([\d.]*)\s*,\s*([\d.]*)\s*([\])])", rng):
        low, high = _ver(lo) if lo else None, _ver(hi) if hi else None
        if (low is None or have > low or (have == low and lo_b == "[")) and \
           (high is None or have < high or (have == high and hi_b == "]")):
            return True
    exact = re.fullmatch(r"\[?\s*([\d.]+)\s*\]?", rng)
    if exact:
        return have == _ver(exact.group(1)) if rng.startswith("[") else have >= _ver(exact.group(1))
    return False if "," in rng else None


def _yaml(text):
    import yaml
    try:
        got = yaml.safe_load(text)
        return got if isinstance(got, dict) else {}
    except yaml.YAMLError:
        return {}


def inspect(path):
    """What a jar, zip or datapack folder is. Returns {kind, loaders, name, id, version, needs, commands, mc}.

    kind: plugin | mod | datapack | modpack | resourcepack | "" (unknown). mc: {"fabric": predicate, "forge": range,
    "api": plugin api-version, "pack": pack_format}.
    """
    path = Path(path)
    out = {"kind": "", "loaders": [], "name": path.stem, "id": "", "version": "", "needs": [], "commands": [], "mc": {}}
    if path.suffix.lower() == ".mrpack":
        return {**out, "kind": "modpack"}
    if path.is_dir():
        if (path / "pack.mcmeta").exists() and (path / "data").is_dir():
            out.update(kind="datapack", loaders=["datapack"])
        return out
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile):
        return out
    with z:
        names = set(z.namelist())
        text = lambda n: z.read(n).decode("utf-8", "replace")
        for yml, loader in (("paper-plugin.yml", "paper"), ("plugin.yml", "paper")):
            if yml in names:
                y = _yaml(text(yml))
                needs = y.get("depend") or []
                if isinstance(y.get("dependencies"), dict):                      # paper-plugin.yml
                    needs = [k for k, v in (y["dependencies"].get("server") or {}).items() if (v or {}).get("required", True)]
                out.update(kind="plugin", loaders=[loader], name=str(y.get("name") or path.stem), id=str(y.get("name") or ""),
                           version=str(y.get("version") or ""), needs=[str(n) for n in needs],
                           commands=list((y.get("commands") or {}).keys()))
                if y.get("api-version"):
                    out["mc"]["api"] = str(y["api-version"])
                return out
        if "fabric.mod.json" in names:
            try:
                j = json.loads(text("fabric.mod.json"), strict=False)
            except ValueError:
                j = {}
            dep = j.get("depends") or {}
            # Fabric API is one mod made of many small modules ("fabric-...-v1"): needing any of them means needing it
            needs = dict.fromkeys("fabric-api" if k == "fabric" or k.startswith("fabric-") else k for k in dep if k not in BUILT_IN)
            out.update(kind="mod", loaders=["fabric"], name=str(j.get("name") or j.get("id") or path.stem), id=str(j.get("id") or ""),
                       version=str(j.get("version") or ""), needs=list(needs), provides=[str(x) for x in j.get("provides") or []])
            if dep.get("minecraft"):
                out["mc"]["fabric"] = dep["minecraft"]
            if j.get("environment") == "client":
                out["client_only"] = True
        for toml_name, loader in (("META-INF/mods.toml", "forge"), ("META-INF/neoforge.mods.toml", "neoforge")):
            if toml_name in names:
                import tomllib
                try:
                    t = tomllib.loads(text(toml_name))
                except (tomllib.TOMLDecodeError, UnicodeDecodeError):
                    t = {}
                mod = (t.get("mods") or [{}])[0]
                deps = [d for group in (t.get("dependencies") or {}).values() for d in (group if isinstance(group, list) else [])]
                if out["kind"] != "mod":
                    version = str(mod.get("version") or "")
                    out.update(kind="mod", name=str(mod.get("displayName") or mod.get("modId") or path.stem), id=str(mod.get("modId") or ""),
                               version="" if "${" in version else version,
                               needs=[d["modId"] for d in deps if d.get("mandatory", d.get("type") == "required") and d.get("modId") not in BUILT_IN])
                out["loaders"].append(loader)
                rng = next((d.get("versionRange") for d in deps if d.get("modId") == "minecraft"), None)
                if rng:
                    out["mc"][loader] = rng
        if out["kind"] == "mod":
            return out
        if "mcmod.info" in names:                                                # Forge before 1.13
            try:
                info = json.loads(text("mcmod.info"), strict=False)
                info = (info.get("modList") if isinstance(info, dict) else info)[0]
            except (ValueError, IndexError, TypeError, AttributeError):
                info = {}
            out.update(kind="mod", loaders=["forge"], name=str(info.get("name") or path.stem), id=str(info.get("modid") or ""),
                       version=str(info.get("version") or ""))
            if info.get("mcversion"):
                out["mc"]["forge"] = f"[{info['mcversion']}]"
            return out
        if "pack.mcmeta" in names:
            data = any(n.startswith("data/") for n in names)
            out.update(kind="datapack" if data else "resourcepack", loaders=["datapack"] if data else [])
            try:
                out["mc"]["pack"] = json.loads(text("pack.mcmeta"), strict=False).get("pack", {}).get("pack_format")
            except ValueError:
                pass
            return out
        if "modrinth.index.json" in names or "manifest.json" in names:
            out["kind"] = "modpack"
    return out


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def installed(server, kind):
    """The files of one kind in the server's folder, each with what inspect() found."""
    d = folder_for(server, kind)
    out = []
    if not d.is_dir():
        return out
    for p in sorted(d.iterdir(), key=lambda p: p.name.lower()):
        on = not p.name.endswith(".disabled")
        base = p.name.removesuffix(".disabled")
        if p.is_dir() and kind != "datapack":
            continue
        if p.is_file() and not base.lower().endswith((".jar", ".zip")):
            continue
        info = inspect(p)
        if kind == "datapack" and info["kind"] != "datapack":
            continue
        out.append({**info, "file": p.name, "path": str(p), "enabled": on, "is_dir": p.is_dir(),
                    "size": p.stat().st_size if p.is_file() else 0, "sha1": _sha1(p) if p.is_file() else ""})
    return out


def check(server, kind, items=None, online=True):
    """installed() plus, on each item, "problems" [{level: bad | warn, text}] and "update" (a newer Modrinth version)."""
    items = installed(server, kind) if items is None else items
    engine, mc = server.get("engine", ""), server.get("mc", "")
    have = {i["id"].lower() for i in items if i["id"] and i["enabled"]} | {i["name"].lower() for i in items if i["enabled"]} \
        | {p.lower() for i in items if i["enabled"] for p in i.get("provides", [])}
    ids = {}
    for it in items:
        it["problems"], it["update"] = [], None
        bad = lambda text: it["problems"].append({"level": "bad", "text": text})
        warn = lambda text: it["problems"].append({"level": "warn", "text": text})
        if not it["enabled"]:
            continue
        if kind != "datapack":
            if not it["kind"]:
                warn("CraftKit can't tell what this file is.")
            elif it["kind"] != kind:
                bad(f"This is a {it['kind']}, which a {ENGINE_NAME.get(engine, engine)} server doesn't load from this folder.")
            elif engine not in it["loaders"] and not (engine == "paper" and it["kind"] == "plugin"):
                made = " or ".join(ENGINE_NAME.get(x, x) for x in it["loaders"]) or "another loader"
                bad(f"Made for {made}; this server runs {ENGINE_NAME.get(engine, engine)}.")
            if it.get("client_only"):
                warn("This mod only does something on players' own computers; the server doesn't need it.")
        fits = None
        if "fabric" in it["mc"] and engine == "fabric":
            fits, want = _fabric_ok(it["mc"]["fabric"], mc), it["mc"]["fabric"]
        elif engine in ("forge", "neoforge") and engine in it["mc"]:
            fits, want = _range_ok(it["mc"][engine], mc), it["mc"][engine]
        elif "api" in it["mc"]:
            api, now = _ver(it["mc"]["api"]), _ver(mc)
            fits, want = (None if not api or not now else now[:len(str(it["mc"]["api"]).split("."))] >= api[:len(str(it["mc"]["api"]).split("."))]), f"{it['mc']['api']} or newer"
        if fits is False:
            want = " or ".join(want) if isinstance(want, list) else want
            bad(f"Needs Minecraft {want}; this server is {mc}.")
        for need in it["needs"]:
            if need.lower() not in have:
                bad(f"Needs {need}, which isn't installed.")
        if it["id"]:
            ids.setdefault(it["id"].lower(), []).append(it)
    for same in ids.values():
        if len(same) > 1:
            for it in same:
                it["problems"].append({"level": "warn", "text": "Installed twice: " + ", ".join(x["file"] for x in same if x is not it)})
    hashes = [i["sha1"] for i in items if i["sha1"] and i["enabled"]]
    if online and hashes and mc:
        try:
            known = modrinth.identify(hashes)
            newer = modrinth.updates(hashes, engine, mc, kind if kind == "datapack" else "")
        except Exception:
            known, newer = {}, {}
        for it in items:
            v = known.get(it["sha1"])
            if not v:
                continue
            it["project"] = v["project_id"]
            if not it["version"]:
                it["version"] = v.get("version_number", "")
            if mc not in v.get("game_versions", []) and not any(p["text"].startswith("Needs Minecraft") for p in it["problems"]):
                gv = v.get("game_versions", [])
                it["problems"].append({"level": "warn", "text": f"This version was made for Minecraft {gv[0] if len(gv) == 1 else f'{gv[0]} to {gv[-1]}' if gv else '?'}, not {mc}."})
            n = newer.get(it["sha1"])
            if n and n["id"] != v["id"]:
                f = modrinth.primary(n)
                it["update"] = {"version": n["version_number"], "version_id": n["id"], "filename": f["filename"], "url": f["url"],
                                "sha512": f["hashes"].get("sha512")}
    if online and kind == "plugin":
        _source_updates(server, items, mc)
    return items


def _records(server):
    """Where files that Modrinth doesn't know came from: {"plugins/name.jar": {source, project, version, version_id, sha1}}."""
    try:
        got = json.loads((Path(server["path"]) / RECORD).read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _record_key(server, path):
    p = Path(path)
    return f"{p.parent.name}/{p.name.removesuffix('.disabled')}".lower() if p.parent.parent == Path(server["path"]) else ""


def note_source(server, path, item):
    """Remember that a downloaded file came from SpigotMC or Hangar, so a newer version can be found later."""
    key = _record_key(server, path)
    if not key or item.get("source") not in SOURCES or not item.get("project"):
        return
    root = Path(server["path"])
    recs = {k: v for k, v in _records(server).items()                      # entries whose file is gone go as well
            if (root / k).is_file() or (root / (k + ".disabled")).is_file()}
    recs[key] = {"source": item["source"], "project": str(item["project"]), "version": str(item.get("version") or ""),
                 "version_id": str(item.get("version_id") or ""), "sha1": _sha1(path)}
    files.write_atomic(root / RECORD, json.dumps(recs, indent=1))


def _newest(source, project, mc):
    """The newest installable item at a file's own site (kept for ten minutes), or None."""
    import time
    key = (source, project, mc)
    got = _LOOKED.get(key)
    if got and time.time() - got[0] < 600:
        return got[1]
    from . import hangar, spiget
    try:
        it = hangar.resolve(project, mc)[0] if source == "hangar" else spiget.resolve(project)
    except Exception:
        it = None
    _LOOKED[key] = (time.time(), it)
    return it


def _source_updates(server, items, mc):
    """check()'s second pass: updates for files Modrinth doesn't know, from where CraftKit downloaded them."""
    recs = _records(server)
    for it in items:
        rec = recs.get(_record_key(server, it["path"]))
        if not rec or it.get("project") or not it["enabled"] or rec.get("sha1") != it["sha1"]:     # replaced by hand: not ours to judge
            continue
        it["project"], it["source"] = rec["project"], rec["source"]
        if not it["version"]:
            it["version"] = rec.get("version", "")
        new = _newest(rec["source"], rec["project"], mc)
        if not new or not new.get("url"):
            continue
        same = new.get("version_id") == rec.get("version_id") if new.get("version_id") and rec.get("version_id") else new.get("version") == rec.get("version")
        if not same:
            it["update"] = {k: new[k] for k in ("version", "version_id", "filename", "url", "sha256", "source", "project") if new.get(k)}
            it["update"].setdefault("version", "the newest")


def plain(text, limit=2000):
    """A page's description (HTML or Markdown) as plain text, short enough for a dialog."""
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", str(text or ""))
    t = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|ul|ol|blockquote)>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)                             # images
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)                         # links keep their words
    t = re.sub(r"(?m)^\s{0,3}(#{1,6}|>|[-*+]|\d+\.)\s+", "", t)             # headings, quotes, list marks
    t = re.sub(r"(?m)^\s*([-*_=|:]\s*){3,}$", "", t)                       # rules and table lines
    t = re.sub(r"[*_`~]{1,3}", "", t).replace("\r", "").replace("​", "").replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", "\n".join(line.strip() for line in t.split("\n"))).strip()
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + " …"


def add_download(server, kind, item, log=print, progress=lambda done, total: None, cancelled=lambda: False, replaces=None):
    """Download one resolved file (see modrinth.resolve) into the right folder. replaces: an old file to bin after."""
    dest = _download(server, kind, item, log, progress, cancelled, replaces)
    note_source(server, dest, item)
    return dest


def _download(server, kind, item, log, progress, cancelled, replaces):
    from . import net
    d = folder_for(server, kind)
    d.mkdir(parents=True, exist_ok=True)
    log(f"Downloading {item.get('title') or item['filename']} {item.get('version', '')} ...")
    dest = d / Path(item["filename"]).name
    if replaces and dest.exists() and Path(replaces).resolve() == dest.resolve():      # same file name: the old one still goes to the bin
        new = net.download(item["url"], paths.CACHE / "downloads" / dest.name, sha256=item.get("sha256"), sha512=item.get("sha512"), progress=progress, cancelled=cancelled)
        try:
            files.recycle(dest)
            shutil.move(new, dest)
        finally:
            Path(new).unlink(missing_ok=True)
        return dest
    dest = net.download(item["url"], dest, sha256=item.get("sha256"), sha512=item.get("sha512"), progress=progress, cancelled=cancelled)
    if replaces and Path(replaces).resolve() != dest.resolve() and Path(replaces).exists():
        files.recycle(replaces)
    return dest


def add_local(server, paths):
    """Copy dropped files into the folders they belong in. Returns [{name, kind, to | error}]."""
    out = []
    for src in map(Path, paths):
        info = inspect(src)
        kind = info["kind"]
        if kind == "modpack":
            out.append({"name": src.name, "kind": kind, "modpack": str(src)})
        elif kind not in ("plugin", "mod", "datapack"):
            out.append({"name": src.name, "kind": kind, "error": "That's a resource pack. To offer it to players, pick it under Resource pack on the Properties page."
                        if kind == "resourcepack" else "CraftKit doesn't recognise that as a plugin, mod or datapack."})
        else:
            d = folder_for(server, kind)
            d.mkdir(parents=True, exist_ok=True)
            dest = d / src.name
            if src.resolve() != dest.resolve():
                (shutil.copytree if src.is_dir() else shutil.copy2)(src, dest)
            out.append({"name": src.name, "kind": kind, "to": str(dest)})
    return out


def set_enabled(path, on):
    """Switch a file off by renaming it to .disabled (and back on)."""
    p = Path(path)
    target = p.with_name(p.name.removesuffix(".disabled") + ("" if on else ".disabled"))
    if target != p:
        p.rename(target)
    return target


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--engine", default="paper")
    ap.add_argument("--mc", default="")
    ap.add_argument("--kind", default="")
    a = ap.parse_args()
    server = {"path": a.folder, "engine": a.engine, "mc": a.mc}
    for it in check(server, a.kind or kind_for(a.engine) or "datapack"):
        print(it["file"], "|", it["name"], it["version"], "|", [p["text"] for p in it["problems"]], "| update:", (it["update"] or {}).get("version"))


if __name__ == "__main__":
    main()
