# Challenge plugins

## Session record · 2026-12-30

| Commit | Change |
| --- | --- |
| `93d6672`, `653f8d6` | Published four built-in JARs and 23 community builds. The owner confirmed permission for those 23 patched builds. |
| `6ea2a8b` | Replaced the homepage section with a [Plugins page](https://yusufa0906.github.io/CraftKit/plugins.html). |
| `5b6a72b` | Added automatic compass tracking. This commit also contains the desktop UX audit, screenshots, brand assets and launch configurations. |
| `0db1bf5` | Updated 23 JARs for command completion and corrected the command listings. Verified all 27 public downloads against the release files. |

## Where the files live

- The desktop app scans **only the top level** of `challenges/`. Its catalog in `craftkit/challenges.py` uses the name in `plugin.yml`. Preserve the spelling `WorldContoller` in identifiers and filenames.
- Shared Health, Inventory Shuffle, Rule Roulette and Rising Lava have source directories in `challenges-src/` and tracked JARs in `challenges/`. Other top-level JARs are private local imports.
- `challenges/community/` holds 23 separately prepared public copies. A fresh clone won't automatically load that subfolder into the app. Keep new imports separate from the approved downloads. The public Ultimate Tag JAR omits a personal Maven output path. Preserve that cleanup when updating it.
- Each server has independent copies in `plugins/`. Changing the library or the website does not update an installed JAR.

## Tracking behavior

The original plugins called `Player.setCompassTarget`, which sent a spawn-position update on the tested Paper build. `craftkit/jarpatch.py` redirects the click handler and listener registration to `TrackingCompass.java`. The helper sets item-specific lodestone coordinates without requiring a physical lodestone.

Every five ticks (about 250 ms at 20 TPS), it checks the hotbar and offhand. It skips physical lodestone compasses and avoids rewriting unchanged coordinates. Right-click remains available. A target must be online and in the same world for automatic updates. Without a valid target the last coordinates can remain on the item.

| Game | Automatic target |
| --- | --- |
| Manhunt | Nearest non-hunter |
| Assassin Hunt | Nearest non-assassin |
| Ultimate Tag | Paired opponent during an active fight |
| World Controller | Nearest non-controller |

The helper reads the original role sets or Ultimate Tag's fight API. When upgrading a third-party build, recheck class names, fields, methods and the byte patterns in `FIXES`. A successful server start alone does not prove the patch matched.

## Command completion

- `COMMAND_CLASSES` targets 19 imported Bukkit plugins plus Tornados. `ChallengeCommands.java` runs the original enable method as `enableChallenge`, then registers completion while preserving the command executors. `TornadoCommand.java` handles Tornados' custom command fallback.
- Inventory Shuffle, Rising Lava and Rule Roulette gained numeric suggestions in their own sources. Shared Health and Speedster already completed their commands. Random Drops and Zombie Apocalypse have no commands. Always Flying and Nether Only take no arguments.
- Player arguments respect visibility and exclude players already selected for a pair or trio. Numeric suggestions are examples. Lava Rain handles only `start` and `stop`. One on Top of the Other also accepts `/butontop swap`.

## Build and release

Run from the project root. The helper build uses JDK 21 and the cached Paper 1.20.6 API. The compatibility tests used Paper 26.3 build 278 with Java 25.

```powershell
python tools/build_challenges.py TrackingCompass ChallengeCommands TornadoCommand
python -m craftkit.jarpatch challenges/community cache/challenge-review
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

The second command checks existing public builds. **Already patched JARs can retain their embedded helpers.** Rebuilding a helper updates the tracked `craftkit/*.class` resource only. To ship changed code, patch clean originals into a staging directory or explicitly replace the matching embedded class in a staged copy. Inspect the patch report and compare embedded class bytes with the rebuilt resources. Preserve other fixes and the sanitized metadata. Running the build with no names also rebuilds the four built-in games. `tools/build_exe.py` bundles all three helper classes for future imports.

1. Test staged JARs on an isolated, disposable Paper server. World Controller and Ender Dragon Battle need LibsDisguises and PacketEvents. Test Nether Only separately because it can block logins during generation. Its `/reset` deletes worlds.
2. Back up installed copies. Replace stopped-server JARs directly or use the running server's configured Paper update folder. Check for stale staged updates. After restart verify the active JARs and startup log.
3. Update the public copies, [README](README.md) links and `docs/plugins.html` together. The static list uses `plugins.js` for search and category filtering, `plugins.css` for layout, and the shared site assets. Keep the Plugins navbar link visible on mobile and preserve redirects from `#challenges` and `#more-plugins`.
4. GitHub Pages deploys `main:/docs`. After deployment check all 27 download URLs against public file bytes, not just HTTP status. Check alphabetical order, search by command, category selection, clear filters, expandable details and narrow widths down to 320 px.

## Regression checks performed

- All four tracking games passed two-player checks for initial selection, movement, offhand updates and role removal. The Minecraft 26.3 client showed the needle turn as the target moved between left and right without clicking.
- The completion pass used an operator and a second online player. Check `/hunter a`, `/hunter add T`, `/ultimatetag add HunterTwo `, `/tornado sp`, `/risinglava start 15 ` and namespaced commands. Verify incomplete and extra arguments separately. Nether Only's registered command was checked without executing it.
- After adding completion, Manhunt's compass still received the runner's coordinates. The full four-game visual pass preceded the completion update.
