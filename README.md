# CraftKit

<img src="docs/img/icon.png" alt="" width="64" align="right">

Run and manage Minecraft: Java Edition servers from one window on Windows: create a server, start it, let friends
join, install mods and plugins, manage players and worlds, and keep backups, without touching a config file.

**Website: [yusufa0906.github.io/CraftKit](https://yusufa0906.github.io/CraftKit/)** · **[Download the latest release](https://github.com/YusufA0906/CraftKit/releases/latest)** · **[Challenge plugins](#download-challenge-plugins)**

![CraftKit: your Minecraft server, one window](docs/img/cover.png)

## Features

- **Servers**: Vanilla, Paper, Fabric, Forge and NeoForge, any Minecraft version the engine supports. A guided setup
  picks memory and settings from a play style and player count. Import a folder or zip, switch engine or version,
  duplicate, export. Java is downloaded for you.
- **Console**: live, coloured output with filters and command history; a crash gets a plain explanation.
- **Files and properties**: config files with syntax checks, a file browser, disk use, and `server.properties`
  with friendly controls.
- **Connect**: shows whether friends outside your home can join and what to do next: UPnP, an outside
  reachability test, playit.gg and ngrok tunnels, and a DuckDNS name that follows your changing address.
- **Mods & plugins**: search Modrinth, CurseForge (with an API key), SpigotMC and Hangar at once; installs with
  dependencies, compatibility checks, one-click updates. Modrinth and CurseForge modpacks become servers and update
  without losing your own changes.
- **Challenges**: challenge-game plugins switched on and off per Paper server, including four written for CraftKit
  (Shared health, Inventory shuffle, Rising lava, Rule roulette).
- **Players**: whitelist, operators, bans, kick, game mode, teleport, items; stats, chat history, and an offline
  inventory editor.
- **Worlds**: switch, create, import single-player worlds, game rules, pre-generation (Chunky), extra worlds
  (Multiverse), trimming unused chunks, and a live 3D map (BlueMap).
- **Backups**: on demand or on a schedule, with pruning, restore and an offsite copy.
- **Monitor**: TPS, tick time, CPU and memory graphs; a spark lag profile; tuning presets you can undo.
- **Automation**: a phone remote, a read-only REST API, webhooks, and alerts as Windows notifications.
- **Single player**: install Fabric, Forge or NeoForge for your own game, with an entry in the Minecraft Launcher.

Light, Dark and Glass themes; Ctrl+K finds any page, setting or help topic; F1 opens help for the current page.

| | |
|---|---|
| ![Console](docs/img/console.webp) | ![Mods](docs/img/mods-browse.webp) |
| ![Connect](docs/img/connect.webp) | ![Performance](docs/img/performance.webp) |

## Download challenge plugins

Choose from 27 individual JARs. The first four come with CraftKit and also run on standalone Paper servers (Minecraft 1.20.5 or newer).

| Plugin | How to play | Start command | Download |
| --- | --- | --- | --- |
| Shared health | Everyone shares health and hunger. If one player dies, everyone dies. | `/sharedhealth start` | [SharedHealth.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/SharedHealth.jar) |
| Inventory shuffle | Players swap inventories at regular intervals. Solo players get their slots shuffled. | `/invshuffle start` | [InventoryShuffle.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/InventoryShuffle.jar) |
| Rising lava | Survive the rising lava. Use a spare world because the lava stays after the game ends. | `/risinglava start` | [RisingLava.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/RisingLava.jar) |
| Rule roulette | Follow a changing rule or lose two hearts. | `/roulette start` | [RuleRoulette.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/RuleRoulette.jar) |

In CraftKit, enable the game under **Challenges**. For a manual install, stop the server, place the downloaded
JAR in its `plugins/` folder, then start the server. Run the command above as a server operator.

[Browse the source for the four built-in games](challenges-src/)

Try these plugins on a spare Paper server and back up your worlds first. Some games change terrain or start as soon as the server loads.

### Player challenges

| Plugin | Getting started | Download |
| --- | --- | --- |
| Manhunt | `/hunter add <name>` | [ManHunt.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/ManHunt.jar) |
| Assassin Hunt | `/assassin add <name>` | [AssassinHunt.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/AssassinHunt.jar) |
| Ultimate Tag | `/ultimatetag add <player 1> <player 2>`<br>`/ultimatetag start <hunter>`<br>**Requires Paper 1.21 or newer.** | [UltimateTag.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/UltimateTag.jar) |
| Death Swap | `/deathswap add <player 1> <player 2>`<br>`/deathswap start` | [DeathSwap.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/DeathSwap.jar) |
| Block Shuffle | `/blockshuffle start` | [BlockShuffle.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/BlockShuffle.jar) |
| Three players, one body | `/siamesetrios add <mover> <breaker> <attacker>` | [SiameseTrios.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/SiameseTrios.jar) |
| One on top of the other | `/butontop add <lower player> <upper player>` | [MinecraftButOnTop.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/MinecraftButOnTop.jar) |
| World controller | `/controller add <name>`<br>**Requires LibsDisguises and PacketEvents.** | [WorldContoller.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/WorldContoller.jar) |
| Ender Dragon battle | `/enderdragonbattle set <player>`<br>**Requires LibsDisguises and PacketEvents.** | [EnderdragonBattle.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/EnderdragonBattle.jar) |

### Movement and drops

| Plugin | Getting started | Download |
| --- | --- | --- |
| Always flying | `/alwaysflying` | [MinecraftAlwaysFlying.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/MinecraftAlwaysFlying.jar) |
| Forcefield | `/forcefield start` | [MinecraftForcefield.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/MinecraftForcefield.jar) |
| Speedster | `/speed start` | [SpeedsterMinecraft.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/SpeedsterMinecraft.jar) |
| Gravity flipper | `/gravity start` | [GravityFlipper.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/GravityFlipper.jar) |
| Random drops | **Active on install.** | [ItemDropRandomizer.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/ItemDropRandomizer.jar) |
| Drop multiplier | `/count <amount>`<br>**Active on install.** | [DropMultiplier.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/DropMultiplier.jar) |

### World challenges

| Plugin | Getting started | Download |
| --- | --- | --- |
| Gravity blocks | `/gravityblocks start` | [GravityBlocks.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/GravityBlocks.jar) |
| Lava rain | `/lavarain start`<br>**Lava can permanently change the world.** | [LavaRain.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/LavaRain.jar) |
| Black hole | `/blackhole start [size]`<br>**The black hole destroys terrain.** | [MinecraftBlackhole.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/MinecraftBlackhole.jar) |
| Random block look | `/randomblocklook start` | [RandomBlockLook.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/RandomBlockLook.jar) |
| Tornados | `/tornado spawn` | [Tornados.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/Tornados.jar) |
| Zombie apocalypse | **Active on install.** | [ZombieApocalypse.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/ZombieApocalypse.jar) |
| World changer | `/worldchanger generate <how many>`<br>`/worldchanger start`<br>**The clearworlds command deletes the extra worlds this plugin creates.** | [WorldChanger.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/WorldChanger.jar) |
| Nether only | **Use a disposable server. The /reset command deletes its worlds.** | [NetherOnly.jar](https://raw.githubusercontent.com/YusufA0906/CraftKit/main/challenges/community/NetherOnly.jar) |

These additional downloads include compatibility patches. Ultimate Tag uses the me.yusufali package. Tornados credits Sprock. The other 21 plugins use the georgenotfound package.

## Setup

Needs Windows and Python 3.

```
pip install -r requirements.txt
```

Double-click `CraftKit.pyw` to open it. To build a standalone `.exe` and a Desktop shortcut, see
[SETUP.md](SETUP.md).

## REST API

Switch it on under Automation; every request needs the token shown there.

```
curl -H "Authorization: Bearer <token>" http://127.0.0.1:25580/metrics
```

Endpoints: `/status`, `/metrics`, `/players`, `/history`. It listens on this PC only unless LAN access is on.

## Developing

Folder layout and command-line tools: [DEVELOPING.md](DEVELOPING.md).
