# CraftKit

A Windows desktop app (pywebview) for running Minecraft: Java Edition servers: a Python backend in `craftkit/` behind
one `Api` class, and a single-page UI in `ui/` (`index.html`, `app.js`, `app.css`, and `help.js`, the Help page's text). Sibling of ForgeKit
(`../ForgeKit`), whose design system it copies. GitHub Pages publishes `docs/` from `main`.

## Read first
| For | Read |
|---|---|
| What the app does (for people on GitHub) | `README.md` |
| Folder layout, what CraftKit adds to a server folder, command lines | `DEVELOPING.md` |
| Challenge JARs, helpers, regression checks and public downloads | `CHALLENGES.md` |
| The UI's components and design tokens | `../ForgeKit/.claude/skills/forgekit-new-tool/references/architecture.md` (sections 4 and 5 apply here too) |

## How the app is put together
- **A page = five places**: a module in `craftkit/`, methods on `Api` in `craftkit/webapp.py`, a sidebar button plus
  `<section class="page" id="page-<id>">` in `ui/index.html`, a `PAGES` entry, a hook in `go()` and its functions
  in `ui/app.js`, and a section in `ui/help.js`. Home tiles and the Ctrl+K palette are built from the sidebar.
- **Help**: `ui/help.js` is only text (`HELP`, one section per page with a row per control); `hpRender()` in
  `app.js` draws and searches it. F1 and the top-bar `?` open the section whose `page` is the open page.
- **One running server**: `runner.Runner` owns the Java process. State changes are events
  (`{type: "state", ...}`); console lines wait in the runner and `Api.poll()` drains them. Other modules listen with
  `runner.on_line` / `runner.on_state`.
- **Slow work** (downloads, installs, backups) goes through `Api._run_task(label, fn)`: one at a time, reporting
  `{type: "task", state: start | log | progress | done | error | cancelled}`. The page routes results in `onTask()` by
  what the result holds (`server`, `content`, `backup`, `restored`, `tunnel`).
- **Server list**: `servers.json` (`craftkit/servers.py`). Per-server options (memory, flags, backup schedule) live in
  its record. App settings and secrets live in `settings.json`; `get_settings` returns only `has_*` flags for secrets.
- **Themes**: a theme is a `:root[data-theme="<name>"]` token block in `ui/app.css` (every per-theme token: there is
  no fallback), a button in the Theme row, the name in `THEMES` (`craftkit/webapp.py` and `ui/app.js`) and the
  window's starting colour in `CraftKit.pyw`. Glass also has a section of rules at the end of `app.css` and its
  picture in `ui/themes/`; it blurs through `::before` layers, because `backdrop-filter` on a pane would make it the
  frame for the `position: fixed` things inside it. A Glass picture is a file in `ui/themes/`, a `[data-backdrop]`
  rule in the Glass section and its name in `BACKDROPS` (`webapp.py` and `app.js`); the choice is `backdrop` in
  `settings.json`. The pictures are other people's artwork saved for the owner's own use, not ours to hand out.
  The phone remote has its own copy of the light and dark colours.
- **The title bar** is the page's (`.winbar`): `craftkit/titlebar.py` takes Windows' one off by answering
  `WM_NCCALCSIZE` from a window procedure of its own (Python runs for every message the window gets: keep it short,
  never raise), and holds the window's size on restore, where WinForms would add the missing caption back. The page
  only draws its strip when `Api.window_chrome` says so. Thin pieces at the top of the strip resize through
  `Api.window_edge`; the window's edge line takes the page's colour through `Api.window_tint` (`CANVAS` in
  `webapp.py`, the same values as `--canvas`). Anything `position: fixed` at the top right sits under the
  three buttons: start it below `var(--win-h)`.
- **Motion**: timings are the `--t-*`, `--t-out`, `--t-page` and `--rise` tokens in `app.css`; motion made in code
  uses the constants under "fades" at the top of `app.js`: keep the two in step. One observer fades anything shown
  or hidden through its `hidden` attribute, so new pages get it free. Lists filled through `paint()` / `setHtml()`
  animate row changes, telling rows apart by their `data-` attributes (over 80 rows are simply written). Windows'
  "Animation effects" switch turns it all off.
- **Three layers in `app.css`**: the rules up to "theme: light and dark" are the plain base, and what Glass builds
  on. That section draws Light and Dark (ForgeKit's design system: sheets, cards, green accent, area glow) inside
  `:where(:root:not([data-theme="glass"]))`, so each rule weighs the same as the base rule it replaces. A change to
  how Light and Dark look goes there; a change to the base also changes Glass. When a new base rule sets something
  that section also sets with the same weight (a one-class modifier of `.card`, `.btn`, `.up-row`), the section
  wins: name the modifier there too. A page with no split layout is `class="page boxed"` (the page itself is the card).
- **The server bar** (`#jobbar`: `updateBar()`, `barAction()`) is on every page: at the foot of the page in Glass, and
  in the sidebar under the server switcher (`#srv-box`, `srvRender()`, `pickServer()`) in Light and Dark, where
  `placeBar()` moves it. Likewise `headActs()` moves a page's elements marked `data-head` into the page header
  (`#page-acts`) in Light and Dark, and back for Glass. The nodes move, so their listeners and ids stay. The SaaS
  layout's rules are the "SaaS frame" section of `app.css`, just before Glass.
- **Live vs stopped**: many actions work both ways. `Api._live(id)` decides: running means console commands, stopped
  means editing files (`players.change`, `worlds.edit` / `worlds.live_commands`).
- **Other small servers**: `restapi.py` (read-only numbers, token), `remote.py` (the phone page `ui/remote.html`, access
  code, session cookie) and `packhost.py` (serves the running server's resource pack, one exact path). The first two
  are off by default and take their actions from `Api` methods. The remote is LAN only unless the owner opens it
  through `Api.remote_outside` (an `ngrok http` tunnel, kept apart from the Minecraft tunnels in `Api._tunnels`);
  requests through the tunnel are refused while `Remote.outside` is off.
- **From outside** (`instance.py`): the launcher claims a per-account name; a later launch sends its file paths over
  a named pipe (JSON) and exits. `Api._arrived` brings the window forward and `Api.open_with` sorts the files into an
  `opened` event; the page installs nothing without its usual dialogs. Test code must rename `instance.NAME`. The
  `tray` setting only changes what the launcher's `closing()` does; the tray icon is always there.
- **Things that watch in the background**: `alerts.Alerts` (rules every 30 s while a server runs; raises through
  `Api._alert`: event, tray notification, `alert` webhook), `ddns.Updater` (DuckDNS every five minutes while on) and
  `Api.content_updates` (update counts for the sidebar badges, an `updates` event). Tick speed for alerts comes from
  `Telemetry.watch` / `last_tps`, which leaves `tps`, `mspt` and `history` as they were (empty unless someone looks).
- **Files page** (`browse.py`): the config tree is still `configs.py`; All files and Disk use are `browse.py`, with
  its own text-file set (don't add to `configs.KINDS`, that changes the config tree) and its own refusals.
- **Where a plugin came from**: Modrinth recognises files by their hash. For what it doesn't know, `content.note_source`
  writes `craftkit-content.json` in the server folder when a file is downloaded from SpigotMC or Hangar, and
  `content.check` asks that site for a newer version. `content_search` with source `all` asks every site at once.
- **Modpacks** (`packs.py`): `plan()` reads a pack without touching anything, `install()` and `update()` place files
  and write `craftkit-pack.json` in the server folder (kept there, not in the server record, so copies keep it).
  An update compares three versions of each file (on disk, old pack, new pack): a file still as the old pack shipped
  is replaced or removed; one changed on disk is kept (listed if the new pack changed it too); one the owner removed
  stays removed unless the new pack changed it; a switched-off mod stays off.
- **Challenges** (`challenges.py`, `jarpatch.py`): a library of challenge plugins in `challenges/` beside the app (the
  owner's own jars, no source code), listed with `CATALOGUE` texts keyed by the name in `plugin.yml`. On a server a
  challenge is its jar in `plugins/`. `jarpatch.FIXES` holds the exact changes that make the old ones load on a new
  Minecraft version (text lines, class constants, one run of code bytes); a fix whose target isn't found changes
  nothing. To find what a new jar needs: load it on a scratch Paper server and check its API calls against that
  server's API jar; Paper already translates most renamed names for old plugins (`FieldRename`).
- **CraftKit's own challenges** (`challenges-src/<Name>/`, built by `tools/build_challenges.py` into `challenges/`):
  four plugins with source. They need a `CATALOGUE` entry like any other, and no `jarpatch` entry. In their code,
  name nothing whose name changed between Minecraft versions (attributes are looked up by key, sounds are Adventure
  keys); the build compiles against the oldest API they claim (`API` in the script) with warnings as errors.
- **Crashes**: a server that exits by itself before it was ever up counts as crashed whatever its exit code
  (`runner._read`). `crash.explain` is rules only; unknown crashes show their key lines, never a guess.
- **Installers**: Forge and NeoForge install by running their own installer jar (`engines.fetch_installer`,
  `engines.run_installer`), for a server or for the game. NeoForge's Minecraft version is read from its own version
  number (`engines._neoforge`).
- **Minecraft versions**: never hardcode what a version needs. Java comes from Mojang's version JSON
  (`engines.java_major`); `level.dat` layouts differ by version (`worlds._rules_tag`, `nbtedit.NEW_ITEMS`).

## Rules that are easy to get wrong
- These pages change real worlds and player data. Test only on servers you created in the scratchpad, never on the
  owner's servers.
- **The EULA**: `runner.accept_eula` is called only from the owner's click in the dialog. Never write `eula=true`
  for one of the owner's servers. The owner agreed (2026-10-03) to accept it for throwaway test servers only.
- Back up before anything that can lose data (engine switch, restore, world delete, player data edit, trimming),
  and delete through `files.recycle()` (Recycle Bin). Deleted outright: scheduled backups (label `auto`) when pruned,
  region files emptied by trimming (the world is zipped first), and half-made copies when a clone or import fails.
- Config files are copied to `backups/configs/` before every save or tuning change (`configs.keep_copy`);
  `props.write` does it itself, so every writer of `server.properties` is covered.
- Preserve the original challenge JARs in Downloads. Keep local imports private. The owner confirmed redistribution
  permission for the 23 builds under `challenges/community/` on 2026-12-30. See `CHALLENGES.md` for the release workflow.
- Agreements are the owner's click, never ours: the Minecraft EULA, and BlueMap's `accept-download`.
- A spark profile is uploaded to spark's own site; the dialog says so before it runs.
- Removing a server from the list never touches its folder.
- Paths that come back from the page, or out of a pack or zip, are checked to be inside the server's folder. Use
  `files.inside(folder, rel)` for anything new (it also refuses `D:x`, `a:b`, device names and links that lead out);
  `Api._inside`, `backups.restore` and `backup_delete` keep their own "direct child of one folder" checks.
- A modpack never writes `eula.txt`, `server.properties`, the player lists, or into a world or `backups/`
  (`packs.NEVER`, `packs._allowed`).
- **Single player** (`craftkit/client.py`) changes the Minecraft Launcher's `launcher_profiles.json`. Test it only on
  a scratch launcher folder with a hand-made profiles file, never on the owner's `.minecraft`. It adds its own
  `craftkit-` entries, restores every other entry to what it was before the loader's installer ran, backs the file up
  first (`craftkit-backups/` in that folder, newest 20 kept), and refuses while the launcher is open (it rewrites the
  file when it closes). The launcher folder is `client_launcher_dir` in `settings.json`.
- Don't open router ports, start tunnels, call the outside reachability test, or update a real DuckDNS name while
  testing: they change the owner's router or contact outside services. They run on the owner's click only. In the
  harness, point `ddns.URL` at a local listener and replace `upnp.discover` / `open_port` / `close_port`.
- The tunnel to the phone remote is never started by the app itself (not at launch, not after a settings change or
  import): every start is the owner's click, and any change to the remote's settings ends it.
- A settings import never drops or renumbers a listed server (the backup scheduler looks the running one up by id),
  and brings the remote, REST API and stable address back switched off.
- Secrets (CurseForge key, ngrok token, DuckDNS token) are never logged, emitted in events or returned to the page.
  A `requests` error's own text holds the address it called, token included: catch it and say something plain
  (`ddns.update`).
- No `print` in app code (the app runs under `pythonw`); report through `log` / `progress`. Command-line `main()`s
  may print.
- The .exe built in this folder reads `ui/` from this folder (`paths.UI`), so page changes need no rebuild but a new
  `Api` method does: `api()` in `app.js` says so when a method is missing.
- Paths come from `craftkit/paths.py`, never `__file__`. Files use LF line endings.
- UI: no colour literals or gradients in new CSS (a new one is a token; tints are `color-mix` of a token, as
  `--accent-soft` and the `--area-*` set are), escape with `esc()` before `innerHTML`, class names must not
  collide with shared ones (`.info`, `.note`, `.badge` already mean something).
- Git Bash paths (`/c/Users/...`) are not Windows paths: pass `C:\...` paths to Python.

## Checking
- `python -m pyflakes craftkit CraftKit.pyw`, `node --check ui/app.js` and
  `node --check ui/help.js`. There is no test suite.
- The UI is checked in a browser harness: a small HTTP server that serves `ui/` and forwards `/api/<method>` to an
  `Api`, with `webapp.SETTINGS` and `paths.REGISTRY` pointed at scratch files (the same idea as ForgeKit's harness,
  architecture.md section 7). It has no real window, so pickers, the tray and file drops don't work there.
- A stand-in "server" (a Python script that prints log lines and answers `stop`, `list`, `crash`, `hang`) tests the
  running state quickly: register it with `java` set to `python.exe` and `extra_args` set to the script. Have it
  answer `tps` in Paper's format to test alerts (and print only plain ASCII: its output pipe is cp1252).
- Challenge plugins are tested on scratch Paper servers bound to 127.0.0.1 with RCON for console commands, and in
  play with mineflayer bots in offline mode (it lags behind the newest Minecraft version, so that one is load-tested
  only). Switch mobs off first, and give each run fresh ground: leftovers from one test change the next.
- The Bash tool halves doubled backslashes and can choke on long quoted heredocs: write patch scripts to the
  scratchpad with the Write tool and run them, rather than piping Python with regexes or Windows paths through Bash.
- When a page or setting is added or changed, update the page's section in `ui/help.js` (row names are the labels
  the page shows), and `README.md`'s feature list if what the page does changed. Say what was and wasn't tested
  in your reply; there is no test log file.
