# CraftKit

Run and manage Minecraft: Java Edition servers from one window. Double-click `CraftKit.pyw` to open it.

Built like ForgeKit (`../ForgeKit`): a pywebview window, a Python backend behind one `Api` class, and a single-page
UI that uses ForgeKit's design system.

## Setup

```
pip install -r requirements.txt
```

Java is not needed up front: CraftKit downloads the right version (Eclipse Temurin) for each server into `runtimes/`.

## The packaged app

```
python tools/build_exe.py       builds dist/CraftKit/CraftKit.exe (needs: pip install pyinstaller)
python tools/build_challenges.py [Name ...]   builds CraftKit's own challenge plugins into challenges/
python tools/shortcuts.py       puts a CraftKit shortcut to that .exe on the Desktop (--source: to CraftKit.pyw, --remove)
```

The .exe built here keeps using this folder's `settings.json`, `servers.json`, `servers/` and `runtimes/`, so it
shares its servers with `CraftKit.pyw` and a rebuild never wipes them. It also shows this folder's `ui/` rather than
its bundled copy, so a change to the page (`ui/`) shows at the next start with no rebuild; rebuild after changing
the Python code (`build.bat` does it with a double-click). A page that calls something the .exe doesn't have yet
says that a rebuild is needed.

## Pages

| Folder | Page | What it does |
|---|---|---|
| Server | Servers | Create a server (Vanilla, Paper, Fabric, Forge, NeoForge; any Minecraft version the engine supports) by hand or through the guided setup (pick a play style and how many will play; it sets memory and `server.properties`, can add a few well-known plugins to a Paper server, and opens by itself on the first run; New server brings it back, in place of the list, with Cancel beside the heading), or import a folder or an exported zip (the Import menu). Switch engine or version, update to a newer build, set memory, restart after a crash; Java flags under Advanced. The More menu beside Selected server: open folder, duplicate, save as a template, export as a zip, remove from list. |
| | Console | Live output with coloured levels, filter chips, a line filter (regex), and a command box with history. After a crash, a card says what went wrong. |
| | Files | Three views. Config files: the server's, plugins' and mods' config files, with syntax colours and a check before every save. All files: the whole server folder, one folder at a time, to open text files, rename, delete (Recycle Bin) and make files and folders. Disk use: what each world, the backups, the logs and the rest take, and the free space on the drive. |
| | Properties | `server.properties` with friendly controls, (Basics and Who can join first; a setting changed while the server runs is marked After restart, and a bar at the foot counts them, with Review changes and Restart server; a section list on the left with Find a setting), plus the raw file, the server-list icon and message, and a resource pack: pick a zip and CraftKit serves it while the server runs and fills in the link and checksum. |
| Network | Connect | A summary of whether friends outside the home can join (kept apart from whether the server runs) with one next step, addresses to join with (Copy only on one that can work), UPnP port forwarding, an outside reachability test, playit.gg and ngrok tunnels, and a stable address (a DuckDNS name kept pointing at the home's changing public address). |
| Content | Mods & Plugins | What is installed and whether it fits the server (the check names how many installed files it covered, and sits with the Installed list only; a search result that doesn't list this Minecraft version shows Untested on … and Review… instead of Install); search every site at once or one at a time (Modrinth, CurseForge with a key, and on a Paper server SpigotMC and Hangar), a details view before installing, installs with dependencies; updates one by one or all at once, with the number waiting shown in the sidebar; drop files in; install from a link. |
| | Modpacks | Turn a Modrinth `.mrpack` or CurseForge `.zip` pack into a new server, and update that server to a newer version of its pack later (worlds backed up first, your own changes kept). |
| | Datapacks | The active world's datapacks, with reload. |
| | Challenges | A library of challenge-game plugins (Manhunt, Death Swap, Block Shuffle and twenty more from the owner's folder, plus four written for CraftKit: Shared health, Inventory shuffle, Rising lava and Rule roulette), each with what it does and its commands, switched on and off per Paper server. Add from a folder copies your own jars into the library and brings old ones up to date on the way. The guided setup has a Challenges and Manhunt style that makes a server with the ones you tick. |
| Players | Players | Everyone seen, whitelist, operators (made only after a dialog that says what an operator can do), bans, kick, and for players who are online: game mode, teleport, give an item, private message. |
| | Stats | Play time, deaths, kills, blocks mined, distance and advancements per player. |
| | History | Chat, joins and leaves from the server's past log files, searchable, by player and by day. |
| | Inventories | Edit an offline player's items, ender chest, position and level. |
| Worlds | Worlds | Pick the active world, make and delete worlds, import a single-player world (from the launcher's saves, a folder or a zip), game rules, spawn point, pre-generation (Chunky), extra worlds (Multiverse-Core on Paper), trimming chunks nobody used. |
| | Map | A live 3D map of the world (BlueMap), inside CraftKit and in any browser at home. |
| | Backups | Zip the worlds now or on a schedule (Create first backup while there are none), prune old automatic ones, restore, and copy every backup to a second place. |
| Monitor | Performance | TPS, time per tick, processor, memory, players, with small graphs. Find lag: a one-minute spark profile plus chunk and entity counts. |
| | Tuning | Presets of well-known performance settings, each explained, applied row by row and undoable. |
| | Automation | A phone remote (a page for your home network, which can also be opened to the outside through an ngrok tunnel), a read-only REST API, webhooks, and alerts (slow ticks, the PC's memory nearly full, the disk running out, no backup lately) as a message, a Windows notification and a webhook event. |
| Your game | Single player | Install Fabric, Forge or NeoForge for your own game: pick the loader and Minecraft version, optionally a game folder of its own (mods, saves and settings kept apart from the normal game), and get an entry in the Minecraft Launcher that is ready to play. |
| | Help | How to use CraftKit and what every page and setting does: a first-server walkthrough, a glossary, one section per page, and where to look when something goes wrong. The list on the left shows one section at a time; its search shows every matching row instead. The `?` button in the top bar and F1 open the section for the page you are on, and Ctrl+K finds help topics. |

Settings also holds Transfer app settings: export CraftKit's own settings and server list as one zip (keys and tokens only when asked), and import one.

Home is a dashboard of the selected server: its state, players online, uptime, tick speed and memory; Needs attention (a crash, alerts, missing, old or unscheduled backups, updates, friends outside unable to join), each with a link to the page that deals with it; recent joins, leaves and chat from the logs; its join options and world backups (the last one, Back up now). At the foot, the pages opened most on this PC, with All pages for the rest. Grey placeholders stand in while the numbers load. Start and Stop are only in the server bar. With no server it offers New server and Import. In the sidebar, Settings and Help stay at the foot; the list above them scrolls and fades out when there is more below.

Light and Dark are laid out like a SaaS dashboard (Dark is charcoal): one flat sheet, the selected server at the top of the sidebar with a menu to switch servers from any page, the server bar (Start / Stop, the state, a task's progress) under it, icons in each area's colour on neutral surfaces, and a compact page header with the page's main buttons on the right. Glass keeps the server bar at the foot of the page. With players online, Stop asks first and names them. One server runs at a time. Closing the
window while a server runs hides CraftKit in the system tray; Quit from the tray saves the world and stops the server.

**From outside the app**: only one CraftKit runs at a time, so starting it again brings the open window to the
front and hands over any files it was started with. `CraftKit.pyw <files>` does the same: a modpack (`.mrpack`, or
a `.zip` with a pack manifest) opens on Modpacks and asks before installing, other `.jar` and `.zip` files go to
Mods & Plugins of the selected server, as a drop would. With **Keep running in the tray** on (Settings ›
Appearance, off by default), closing the window hides it instead of quitting, server or not; the tray icon opens
or quits it.

**Themes** (Settings › Appearance): Light, Dark, Match Windows, and Glass. Light and Dark follow ForgeKit's design
system (`../ForgeKit/docs/design-system.md`): the sidebar and the page are two rounded sheets on a canvas, content
sits in cards, every action is one green, and each sidebar folder has a colour that marks its open page in the
sidebar, its icons, and a faint glow at the top of its pages. Their rules are the "theme: light and dark" section of
`ui/app.css`, which nothing in Glass reads. Glass is CraftKit's own, made from the
designs in the owner's Minecraft Server Dashboard project: the sidebar and the main area are two frosted panes over a
picture, the open page is an indigo pill, a running or crashed server glows green or red, and tiles lift towards the
pointer. While Glass is on, a **Glass picture** row under the Theme row offers five pictures (in `ui/themes/`: Aurora
is `glass.jpg`, the wallpaper those designs point at, then Mist, Cabin, Moonlight and Sunset, which the owner picked);
the choice is `backdrop` in `settings.json`. They are other people's artwork saved for the owner's own use: they
aren't ours to hand out with the app. To add one, put the file in `ui/themes/`, give it a `[data-backdrop]` rule in
the Glass section of `ui/app.css` and add its name to `BACKDROPS` (`craftkit/webapp.py` and `ui/app.js`); without
its file a picture shows as plain dark blue. The phone remote keeps following the phone's own light
or dark setting, with its own copy of the light and dark colours. A theme is a token block and a section of rules in `ui/app.css`, a button in the Theme row, and an
entry in `THEMES` (`craftkit/webapp.py` and `ui/app.js`) plus the window's starting colour in `CraftKit.pyw`, so the
.exe needs a rebuild before a new theme can be saved.

**The title bar** is the page's own. `craftkit/titlebar.py` takes Windows' title bar off the window (the frame
stays: shadow, resizing by the edges, snapping by dragging or Win+arrows), so the page and the Glass picture reach
the top edge, and the page draws a see-through strip there (`.winbar` in `ui/index.html`) with Minimise, Maximise
and Close. Empty space in the strip moves the window, double-click maximises it and right-click opens the window
menu (WebView2 does that for anything marked `app-region: drag`). The frame's top edge is gone with the title bar,
so thin pieces at the top of the strip start a resize through `Api.window_edge`. Close goes the usual way (the tray
rules above). Hovering Maximise doesn't offer Windows 11's snap layouts; Win+Z does. If the title bar can't be
taken off (an old WebView2), Windows' own stays and the page draws no strip (`Api.window_chrome`). The window's edge
line takes the page's colour through `Api.window_tint` (`CANVAS` in `craftkit/webapp.py`, the same values as
`--canvas`; no line in Glass), and so does Windows' title bar where it is still there (Windows 11 only).

Motion: a page arrives in pieces (its header, then each section, rising in one after another), the sidebar's
highlight slides to the open page, dialogs and the Ctrl+K list fade in and out, panels that open in place (the new-server form,
the crash card) grow and shrink, segmented controls slide, toasts glide into place, the status dot of a live server
breathes, and a change of theme cross-fades. The page being left fades out under the one arriving. Anything shown
or hidden through its `hidden` attribute fades in, and fades out from the place it had (one observer in `app.js`
does this for every page, so new pages get it without code). Lists filled through `paint()` / `setHtml()` change
smoothly: new rows fade in, removed rows fade out, the rest glide to their new place, and a first fill arrives row
after row (rows are told apart by their `data-` attributes; lists over 80 rows are simply written). In the icon rail
the labels fade and the icons glide to the middle. Timings are the `--t-0` / `--t-1` / `--t-2` / `--t-3` /
`--t-out` / `--t-page` tokens in `ui/app.css` (`--rise` is how far an arriving page travels); make them longer or
shorter there. Motion made in code uses the constants under "fades" at the top of `ui/app.js`; keep the two in step.
Switching off "Animation effects" in Windows' accessibility settings switches all of it off. Lists that didn't change
are not redrawn (Home, the server list, players, the Performance tiles), and a page keeps its scroll position when
the server starts or stops. Console lines out of view are not laid out, so opening the Console with a full log is
quick (about 15 ms instead of 250 ms with 2,000 lines); Follow only switches off when you scroll yourself.

## Folder layout

```
CraftKit.pyw        launcher (one instance, window, tray, clean shutdown)
craftkit/           Python package
ui/                 index.html, app.js, app.css, icon; help.js is the Help page's text; remote.html is the phone remote's page;
                    themes/ holds the Glass theme's pictures
tools/make_icon.py  draws ui/icon.png and icon.ico (the block of the sidebar logo; small sizes get their own, simpler drawing)
icons/              the Desktop shortcut's copy of icon.ico, named after its contents so Windows shows a redrawn icon
servers/            default home for servers CraftKit creates (changeable in Settings)
runtimes/           Java runtimes CraftKit downloaded, one folder per major version
cache/              version lists and temporary downloads; cache/jdk and cache/paper-api are what build_challenges.py compiles with
tools/playit.exe, tools/ngrok.exe   tunnel programs, downloaded on first use
settings.json       app settings (also holds the CurseForge key, ngrok and DuckDNS tokens, REST API token and the phone remote's access code)
servers.json        the servers CraftKit knows about
challenges/         the challenge library: plugin jars copied (and, where needed, patched) from the owner's own folder, and CraftKit's own
challenges-src/     source of CraftKit's own challenge plugins, one folder each (plugin.yml and src/)
backups/            copies of settings.json and servers.json made before a settings import
```

Single player works on the Minecraft Launcher's own folder (`%APPDATA%\.minecraft` unless another is picked on the
page; kept in `settings.json` as `client_launcher_dir`). The loader's official installer does the installing.
CraftKit then changes one file there, `launcher_profiles.json`: it adds its own entry (keys starting `craftkit-`),
puts every other entry back exactly as it was before the installer ran, and copies the file to `craftkit-backups/`
in that folder first (the newest 20 copies are kept). It refuses while the launcher is open, because the launcher
rewrites that file when it closes. Removing a setup removes only its entry.

Inside each server folder CraftKit adds `backups/`: world zips, `backups/playerdata/` (copies made before a
player's data is edited), `backups/configs/` (copies made before a config file is saved or tuned, and before any change
to `server.properties`) and `backups/packs/` (the files a modpack update replaced). A server made from a modpack also
gets `craftkit-pack.json` (which pack and version, and every file it installed with its SHA-1; a pack update compares
against it), and a hosted resource pack sits in `resourcepack/`.

How a modpack update decides, file by file, from three versions (on disk, the old pack, the new pack): a file that is
still what the old pack shipped is replaced or removed; a file that changed on disk is kept, silently when the new
pack didn't change it and listed when it did; a file the owner removed stays removed unless the new pack changed it.
A mod that is switched off stays off. A pack never writes `eula.txt`, `server.properties`, the player lists, or
anything in a world or `backups/`.

Paths that come from the page, a pack or a zip all go through `files.inside`, which refuses `..`, drive letters and
data streams (`D:x`, `a:b`), device names (`CON`, `NUL`), names ending in a dot or space, and links that lead out of
the folder.

## Command lines

Run from the CraftKit folder.

```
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

## REST API

Switch it on under Automation. Every request needs the token shown there:

```
curl -H "Authorization: Bearer <token>" http://127.0.0.1:25580/metrics
```

`/status`, `/metrics`, `/players`, `/history`. It listens on this PC only unless LAN access is switched on.

## What has and hasn't been tested

Tested against real servers on this PC: creating Paper, Vanilla, Fabric and Forge (1.20.1 and 1.12.2) servers;
starting and stopping Paper, Vanilla, a Fabric modpack and Forge 1.20.1; Java downloads; engine switch; properties;
whitelist / ops / bans; Modrinth search, install, dependencies, updates and compatibility checks; a Spigot link; a
Modrinth modpack; datapacks; world rules and spawn (stopped and running); backups, pruning and restore; Chunky
pre-generation; Multiverse world creation; telemetry on Paper and Vanilla; the REST API; webhooks to a local endpoint;
UPnP discovery (read-only).

Also tested on real scratch servers: crash explanations (port in use, wrong Java, an incompatible Fabric mod) and the
restart limit; clone, template, export and re-import (the copy started); updating an old Paper build; offsite copies
with pruning; the config editor (a broken YAML file is refused); icon and message; a tuning preset applied and undone
(the server started with it); trimming a world (2,929 chunks removed, the server loaded it); BlueMap installed and
its page served; a spark profile; the phone remote (wrong codes, lockout, sign-in, command, stop).

The Glass theme was checked in the browser harness at 1240 × 840 with a stand-in server: picked in Settings and
saved to `settings.json`, back after a reload with its picture loaded, an unknown theme name refused; Home, Servers,
Console (warning and error lines), Performance, Backups and Settings looked at stopped, running and crashed, with the
Ctrl+K list, a dialog, a toast and the sidebar as a rail; and Dark compared before and after, with none of Glass's
rules reaching it. The other pages, Light side by side, menus, the preview drawer and narrow windows were not looked
at in Glass.

The light and dark design (sheets, cards, the green accent) was checked in the browser harness with a stand-in
server: all pages opened in Dark, and Home, Servers, Console, Performance and Settings in Light; a server stopped,
running and crashed; the guided setup, the Ctrl+K list, a dialog, a toast, the short-window header, and the rail
(icons and the toggle measured in the middle of it, the highlight on its item). Glass was compared before and after
with the old and the new stylesheet in one session, page by page, on every element's computed style: nothing but
animations caught mid-way differed. Not looked at: windows under 1000 px wide in the new design, menus, the other
pages in Light, the phone remote's new colours on a phone, and anything in the real window (its starting colour,
the title bar beside the canvas).

The Glass picture row was checked in the same harness: each of the five pictures picked, loaded behind the panes and
saved to `settings.json`, the choice back after a reload, an unknown name refused, and the row hidden in Dark with no
picture behind the page. Not checked: the row in the real window, and a settings import that carries a choice.

The motion was checked in the browser harness with a stand-in server: dialogs, the palette and in-place panels open
and close to the right end states; the console keeps following through 2,600 lines in a burst and stops when
scrolled up; the Performance tiles and the status dot are updated in place; toasts restack; the theme switches.
The fades were sampled frame by frame there while the harness was drawing: the page being left, a hidden panel
(the Servers options) and a removed server row each run from 1 to 0 in the place they had and are then cleaned up;
the rail's labels fade while the icons move to the middle; all twenty pages were opened in turn, stopped, running
and crashed, with nothing left behind and no errors. Settings sections fading out was only checked by calling the
fade directly (the harness window was hidden by then, and fades are skipped in a hidden window).

The Help page was checked in the browser harness: every page has a section, F1 and the top-bar button land on the
section of the open page, the section list and the search work, and help topics show up in Ctrl+K. Settings
and Help show one section at a time, and Ctrl+K opens a setting on its own section.

NeoForge and single player were tested on throwaway folders: a NeoForge 1.21.1 server created, detected from its
folder, started to "Done", its tick speed read, mods found on Modrinth, and stopped. Fabric (1.21.4, 1.21.1),
Forge (1.20.1) and NeoForge (1.21.1) were each installed into a scratch launcher folder with a hand-made
`launcher_profiles.json`: the loader's version appears under `versions/`, the new entry points at it and at its game
folder, the entry that was already there and the file's other settings are unchanged, a backup copy is made,
installing the same thing again updates the entry instead of adding one, cancelling mid-install leaves the file as
it was, and removing takes out only CraftKit's own entry. The page was driven in the browser harness: install,
list, remove.

The features added in October 2026 were tested on scratch folders, in the browser harness with a stand-in server
unless said otherwise:
- Path checks (`files.inside`): `..`, `D:x`, `a:b`, `CON.txt`, a trailing dot, an absolute path and a junction that
  leads outside are all refused; a modpack holding `eula.txt` no longer accepts the EULA.
- Files: browsing, opening, saving (a CRLF `.bat` keeps its line endings; a non-UTF-8 file and a log open read-only),
  new file and folder, rename, delete; the refusals for world folders, `eula.txt`, the backups folder, and world
  files and jars while the server runs. Disk use against hand-made folders.
- World import: a saves folder, a wrapped zip, a zip with a world plus its Nether and End, a zip that is the world
  itself; refused: several worlds in one zip, no world, an unsafe path (nothing was left behind), a newer world.
- Player actions: the four commands arrive in the stand-in's console; bad item names, bad player names and offline
  players are refused. History: hand-made `.log.gz` files in Vanilla, Paper and modded line styles, a log that
  crosses midnight, a damaged archive, search, the player filter, paging.
- Dynamic DNS against a local stand-in for DuckDNS: the update request, a refused token, an unreachable service (the
  token appears in neither message), and the on / off / update-now flow.
- Update all: a real old plugin (Chunky 1.4.28) installed from Modrinth and updated to the newest fitting version,
  with the count in the sidebar before and after. Modpack update: a hand-made pack in two versions with files served
  locally and the engine install replaced by a stand-in; every row of the three-way table, a switched-off mod, a
  file the owner added, a pack that tries to write into a world and into `backups/`, a Minecraft version change, and
  another loader (refused). Resource pack: the link, checksum, required flag and prompt in `server.properties`, the
  zip fetched from the running host with a matching SHA-1, every other path 404.
- The guided setup: all three steps, then a real Paper 1.21.4 server created through it and started once; it kept
  every value the wizard wrote (the EULA was accepted for that throwaway server only).
- SpigotMC and Hangar as search sources (October 2026), against the real sites on a scratch Paper 1.21.4 folder:
  an empty search, a word, a second page, a search with nothing found; a plugin installed from each (Chunky from
  Hangar with its SHA-256 checked, LuckPerms from SpigotMC), a second install skipped, a plugin whose file is kept
  elsewhere (offered as a page to open), a Hangar plugin with a required plugin (ViaBackwards brings ViaVersion,
  the release rather than the nightly build), a pasted Hangar link, and both sources refused and hidden on a Fabric
  server.
- The polish round (October 2026). Guided setup: a real server made and started once for each engine (Paper 1.21.4,
  26.3 and 1.20.1, Vanilla 1.21.4, Fabric 1.21.4, NeoForge 1.21.1, Forge 1.20.1), each on its own play style; every
  one kept every setting the wizard wrote. The Paper one was made with two starter plugins (an id that isn't on the
  list was ignored), then got ViaBackwards from Hangar (with ViaVersion) and ChunkyBorder from SpigotMC, and all
  five were listed by `plugins` on the running server. The EULA was accepted for those throwaway servers only.
- Updates from SpigotMC and Hangar: stand-in jars recorded as old versions were offered the real newest version,
  counted for the sidebar, and updated one by one and with Update all; a plugin whose newest file is hosted
  elsewhere and a file replaced by hand got no offer. Search in All: two pages against the real sites with no name
  twice, one site made to fail (named in the note, the others shown), a Fabric server (Modrinth only). Details:
  each site's text and file list, a plugin with a missing dependency, an unknown project. The Spigot version
  warning, the page and tabs reopened after a reload, the plugin chips in the wizard, and the "needs a rebuild"
  message when the page calls a method the program doesn't have.
- A real Modrinth modpack (Adrenaserver, Fabric): the build before the newest installed from its file, its origin
  recorded, the newer build found by the check and the sidebar, and the update: six mods replaced, a mod and a
  config change of the owner's kept, the replaced files zipped. That run showed the check offering a build for an
  *older* Minecraft version when a pack publishes several builds on one day; fixed, and the choice tested with
  hand-made version lists (same Minecraft first, a newer one otherwise, never an older one).
- Alerts: each rule with stand-in numbers (cooldown, recovery, stale tick speed, memory needing two checks, disk,
  never backed up, an old backup), then live on the stand-in: slow ticks raised after a minute with the questions
  kept out of the Console, "can't measure" after three unanswered questions, the webhook event at a local endpoint.
- The phone remote behind a tunnel, with the tunnel's headers sent by hand: refused while closed, `Secure` cookie and
  short session while open, sessions that don't cross between home and outside, another site's `Origin` refused, a
  bad `Content-Length`, the outside-only cap on wrong codes while the owner at home still gets in, and outside
  sessions ending when the tunnel closes. ngrok's log lines for an HTTP tunnel were hand-made.
- Settings export with and without secrets, and import into a second app folder: secrets carried or kept, this PC's
  folders kept, servers added where their folders exist and named where they don't, a wrong Java path and offsite
  folder cleared, memory clamped, the remote, REST API and stable address back off, a second import adding nothing.

Challenges (October 2026). The library was filled from the owner's folder of 25 jars: 21 challenge plugins by
GeorgeNotFound built for Minecraft 1.14 to 1.16, Tornados by Sprock, the owner's own Ultimate Tag for 1.21 (kept
instead of the 2020 build of the same plugin), and a ProtocolLib 4.5.0 under another name (left out). There is no
source code for them. How they were brought to Paper 26.3:
- Every method, field and class each jar uses from the plugin API was checked against the 26.3 API. Names that were
  renamed since (potion effects, particles, enchantments, entity types, attributes) are translated by Paper itself
  for plugins built against an old API, so 16 jars needed nothing.
- Seven needed a patch, all in `craftkit/jarpatch.py`: `GRASS_PATH` to `DIRT_PATH` in two block lists, `SCUTE` to
  `TURTLE_SCUTE` in an item list, an event class that moved packages, a file helper that moved packages, and for the
  two that use LibsDisguises: the ProtocolLib requirement dropped (they never used it themselves), a removed setter
  redirected to one with the same effect, and one conversion call taken out. Nothing else in the classes changes.
- Tested on scratch servers: all 23 load, enable without errors and answer their commands from the console on
  Paper 26.3, together with the current LibsDisguises (which downloaded PacketEvents itself). The same through the
  app: a server made with the wizard's Challenges style and every challenge ticked, one switched off and on, started.
- Not tested: any of them in play. No player was on the server, so what happens after `/hunter add`, a swap, a
  disguise and so on was never run, and code that only runs then can still fail. Likely weak spots: the two
  LibsDisguises ones (most changed), World changer and Nether only (they create and delete worlds), and anything
  that assumes the old world height (0 to 255). Also not tested: Minecraft versions other than 26.3 (the patched
  names need 1.20.5 or newer), and several challenges active in one game.

CraftKit's own challenges (October 2026): Shared health, Inventory shuffle, Rising lava and Rule roulette, with their
source in `challenges-src/`. `tools/build_challenges.py` compiles them for Java 21 against the Paper 1.20.6 API (so
nothing newer than Minecraft 1.20.5's line can be used by accident) and writes the jars into `challenges/`; the first
run downloads a JDK and that Paper jar into `cache/`. They have no config files: options are command arguments.
- Tested on scratch Paper servers for 1.20.6, 1.21.11 and 26.3: all four load and enable without errors. From the
  console on 1.20.6 and 26.3 every command answers, including wrong and out-of-range arguments. On 26.3 they were
  loaded together with the other 23 and LibsDisguises: all enable.
- Tested in play with bots (mineflayer, three of them, localhost, offline mode) on 1.20.6 and 1.21.11:
  - Shared health: damage and healing on one player reach the other, hunger is shared, a totem saves both, one death
    kills both and ends the run, and health is separate again afterwards.
  - Inventory shuffle: two players exchange items and armour, a spectator is left out, a player alone is scrambled
    without losing anything, and the timer shuffles by itself.
  - Rule roulette: each of the eight rules, both ways (nobody hurt before breaking it or during the first five
    seconds, two hearts for the one who breaks it, nothing for the other), and nothing after stop. One gap: No
    sprinting was only confirmed on 1.20.6, because on 1.21.11 the server never saw the bot sprint.
  - Rising lava: lava at the starting height in the square around the players, rising on time, the ground not
    replaced, a dead player made a spectator and put back in survival at the end, pause, and the last one alive
    announced with the game stopping itself.
- Through the app's harness: the page lists all 27 with their texts, and Rising lava was switched off and on (with
  its warning) for a scratch server.
- Not tested: real players and a real game client (boss bars, titles and sounds were sent but never seen), Minecraft
  26.3 in play (the bots can't join it), versions between the three, Rising lava from the bottom of a normal world
  with caves (it was run on a flat world, starting at the surface) and what it costs a server with many players,
  natural healing in Shared health with several players (it should count once, not once per player), more than
  three players, and these challenges together with each other or with the older ones in one game.

Not tested, because they need things only the owner has or can do:
- A real DuckDNS update, and whether a friend can join through the name.
- The phone remote through a real ngrok tunnel: the `ngrok http` command line (including `--inspect=false`), the
  address it reports, ngrok's warning page on a first visit, and whether one free account really refuses a second
  tunnel (CraftKit refuses it itself either way).
- Windows notifications for alerts (the tray isn't there in the harness), and the Windows notifications switch.
- The disk and backup alerts on a real server over real time, and the tick-speed watch on Fabric, Forge and
  NeoForge (only Paper's answer format was fed to it here).
- Opening the resource pack's port on the router, and a real game accepting the hosted pack.
- An imported single-player world made active on Paper: whether Paper moves its Nether and End out of the world
  folder by itself, and the player's own inventory (a single-player world keeps it in `level.dat`, a server doesn't
  read it from there).
- Updating a real CurseForge modpack, and a real modpack update that changes the engine's own version.
- The .exe showing `ui/` from this folder (it needs a rebuild and the real window), and whether the real window
  keeps the remembered page between runs the way the browser harness does.
- Starter plugins on Minecraft versions other than 1.21.4, and the details view for CurseForge (it needs a key).
- Player actions and History with real players, and chat that a plugin reformats.
- The pickers for a world folder or zip, a resource pack, a pack file and the settings export and import (they need
  the real window).
- Single player against the real Minecraft Launcher: whether the entry shows up and the game starts from it, the
  check for an open launcher, and the folder pickers (they need the real window).
- Forge for Minecraft versions before 1.13 in single player (old installers may have no command line), NeoForge
  modpacks, and NeoForge servers older or newer than 1.21.1.
- Importing a server that was made elsewhere (only CraftKit's own test servers were imported).
- Anything with a real player online: join / leave tracking, kick, per-player ping, the "online" guard on inventories.
- The inventory editor on a real player file (it was tested on a hand-made file in the 1.21 layout).
- Opening or closing a port on the router, and the outside reachability test.
- playit.gg and ngrok tunnels (they need accounts). playit's output format is a best guess.
- CurseForge search, installs and modpacks (they need an API key).
- The tray icon, file drag-and-drop and folder pickers (they need the real window, not the browser harness).
- The page's own title bar in the owner's window and in the built .exe. Tested in a real window on scratch
  settings: the page reaching the top edge in Glass, Dark and Light, and in Glass and Dark moving the window by the strip, resizing by the top
  edge, Maximise and Restore (back to the same size, several times), minimising and back, and Close. Not tested:
  a second screen with another scaling, starting maximized, Close hiding to the tray, the strip over an open
  dialog or the preview drawer, and the fallback to Windows' title bar.
- The Glass theme in the real window: the window's starting colour, whether the blur stays smooth in WebView2 on a
  long list, and the theme being saved by a rebuilt .exe.
- From outside the app, with the real window: a second launch bringing the window to the front (also out of the
  tray), files dragged onto the .exe, Keep running in the tray hiding the window and the tray icon bringing it back,
  and the tray's Quit. Tested without the window: the claim and hand-off between two processes, how the files are
  sorted, the setting, and the page sending them to Mods & Plugins and Modpacks on a scratch server.
- Fabric and Forge tick speed on versions before 1.20.3, and the scheduled backup timer over a long run.
- Player stats on real stats files (tested on one made by hand), and trimming a world real players used (the test
  world had no visited chunks, so everything outside the spawn margin went).
- The phone remote on an actual phone, and the web map from another device.
- The December 2026 UI pass (after an outside UI audit), in the real window: tested in the browser harness at
  1240 × 840 in Light, Dark and Glass with the stand-in server and scratch servers (New server and Cancel, the Import
  and More menus, Advanced, the Connect summary in its states, Home's join and backup cards, Create first backup,
  the Stop and Make operator dialogs, After restart marks, Untested and Review… on search results). Not tested:
  the menus and the sidebar's scroll fade in WebView2, and the Connect summary against a real router and tunnel.
- The SaaS layout for Light and Dark (server switcher, server bar in the sidebar, page-header buttons): checked in the
  harness at 1240 × 840, including switching theme while a page is open (the bar and buttons move back for Glass).
  Not tested: the real window, the icon rail at narrow widths beyond a look, and a task's progress line in the sidebar.
- Home as a dashboard, charcoal Dark: checked in the harness at 1240 × 840 in Light and Dark with the stand-in
  server running (players, uptime, tick speed and memory tiles; Needs attention with no backups; Recent activity
  before the logs were read; Jump to). Not tested: the crash and alert rows, the updates rows, Recent activity with
  real log events, and the narrow layout below 1180 px beyond the rules. The later pass (Overview title, View players,
  one backup row, aligned columns, Frequently used and All pages, larger type and 34 px controls) was checked the same
  way in Light and Dark; the loading placeholders only in passing (the harness answers quickly).
- Properties' pending bar, section list and Find a setting: checked in the harness in Light, Dark and Glass with the
  stand-in server (changes counted, a setting changed and changed back not counted, Review changes with old and new
  values and the players named, Restart server stopping and starting it again, the bar clearing, search folding
  sections away). The pending list lives in the page: it is forgotten when CraftKit closes. Not tested: a Raw file
  save while running (the diff that marks its changes), and a real server's restart.
- Tuning presets under real load: they are well-known settings, but their effect here was not measured.
- The pickers for the icon, export, zip import and the offsite folder (they need the real window).
- F1 in the real window (WebView2 may keep the key for itself; the top-bar button does the same thing).
- How the motion looks and feels in the real window (the harness drew about one frame a second, so only start and
  end states were checked), with "Animation effects" switched off, and on an old WebView2 (before 129), where panels
  and dialogs should simply appear and disappear at once.
