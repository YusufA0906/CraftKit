# Developing CraftKit

## Folder layout

```
CraftKit.pyw        launcher (one instance, window, tray, clean shutdown)
craftkit/           Python package
ui/                 index.html, app.js, app.css, icon; help.js is the Help page's text; remote.html is the phone remote;
                    themes/ holds the Glass theme's pictures
tools/              build_exe.py, build_challenges.py, shortcuts.py, make_icon.py; playit.exe and ngrok.exe on first use;
                    cover/ is the README's cover picture (cover.html, drawn into docs/img/cover.png by render.py)
challenges/         local library and four built-in JARs. community/ contains separate public downloads
challenges-src/     Java sources for four built-in games and three helpers for imported plugins
servers/            default home for servers CraftKit creates (changeable in Settings)
runtimes/           Java runtimes, one folder per major version
cache/              version lists, temporary downloads, and the JDK and Paper API build_challenges.py compiles with
icons/              the Desktop shortcut's copy of icon.ico
docs/               GitHub Pages home and Plugins page (plugins.html, plugins.css, plugins.js)
                    published from Settings > Pages, branch main, folder /docs; preview: python -m http.server -d docs
settings.json       app settings and secrets
servers.json        the servers CraftKit knows about
backups/            copies of settings.json and servers.json made before a settings import
```

Inside each server folder CraftKit adds `backups/` (world zips, plus `playerdata/`, `configs/` and `packs/`: copies
made before an edit), `craftkit-pack.json` for a server made from a modpack, `craftkit-content.json` for plugins
from SpigotMC or Hangar, and `resourcepack/` for a hosted resource pack.

## Command lines

Run from the CraftKit folder. See [Challenge plugins](CHALLENGES.md) for patching, testing and publishing.

```
python tools/build_exe.py                      dist/CraftKit/CraftKit.exe (needs pyinstaller); build.bat does the same
python tools/build_challenges.py [Name ...]    built-in JARs into challenges/ and helper classes into craftkit/
python tools/shortcuts.py [--source | --remove]

python -m craftkit.engines versions paper [--snapshots]
python -m craftkit.engines install paper 1.21.11 servers/test [--java <java.exe>]
python -m craftkit.client install fabric|forge|neoforge 1.21.1 --launcher <launcher folder> [--game <folder>] [--name <name>]
python -m craftkit.client list | remove <key>  --launcher <launcher folder>
python -m craftkit.java list | find 21 | ensure 21
python -m craftkit.servers detect <folder> | list
python -m craftkit.props <server folder> [key=value ...]
python -m craftkit.players <server folder>
python -m craftkit.nbtedit <server folder> <player uuid>
python -m craftkit.modrinth search chunky --engine paper --mc 1.21.11
python -m craftkit.modrinth resolve lithium --engine fabric --mc 1.21.11
python -m craftkit.content <server folder> --engine paper --mc 1.21.11
python -m craftkit.packs inspect <pack file>
python -m craftkit.challenges import <folder of jars> | list
python -m craftkit.jarpatch <jar or folder of jars> <folder for the patched copies>
python -m craftkit.browse <server folder> [folder inside it | usage]
python -m craftkit.history <server folder> [words to search for]
python -m craftkit.presets
python -m craftkit.ddns <name> <token>
python -m craftkit.portable <exported zip>
python -m craftkit.worlds <server folder>
python -m craftkit.backups snapshot <server folder> [label] | list <server folder>
python -m craftkit.upnp status | open 25565 | close 25565
python -m craftkit.crash <server folder> [--engine paper]
python -m craftkit.transfer export <server folder> <zip> | import <zip> <new folder>
python -m craftkit.configs <server folder> [check <file>]
python -m craftkit.tuning <server folder> small|medium|large|default [--engine paper]
python -m craftkit.stats <server folder>
python -m craftkit.regions analyse <world folder> [--minutes 0] [--keep 8]
```
