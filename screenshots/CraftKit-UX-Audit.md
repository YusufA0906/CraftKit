# CraftKit desktop UX audit

**Design recommendation**  Keep the desktop shell. Rework the first session around creating a server, inviting the right people and protecting the world. The biggest risk is that the interface gives a confident answer without making clear which server, connection or plugin that answer covers.

I inspected all 160 PNGs individually, comparing corresponding views across Dark, Light, Glass and full-height Dark. I used native-resolution content crops, pixel comparisons of repeated regions and whole-window references. Standard captures measure 1240 × 840 and tall captures measure 1240 × 1900. The [review index](CraftKit-Review-Index.md) links every file. Priorities reflect likely consequences for a non-technical host and are design judgments.

**Live check**  I launched the Windows app from a temporary source copy with no registered servers. It opened directly to Guided setup. The first-run view had no existing server inspector, leaving a wide empty column. The risk of editing an existing server applies specifically when adding another server. At the shorter live window height, Modded was only partly visible and scrollbars appeared. Ctrl+K opened the Go to dialog, verified in the Windows accessibility tree. Other desktop input interrupted the session. I did not verify subsequent wizard steps, Escape, server operation or network access.

**Before sharing these images**  The full-height 05b raw editor shows a populated management secret. The test capture shows management disabled. The address screen also contains a public IP and some paths show a Windows username. Redact these in public copies. The report does not reproduce the values.

**Coverage exceptions**  In Light, Glass and full-height Dark, the 06 and 08 files already have Browse selected. Pixel comparison confirmed that their results match 06b and 08b. Recapture those six files with Installed selected. The tall About capture also appears to be mid-transition. The standard Dark reference shows the settled state.

## Fix first

### 1. Separate creating a server from editing one

[Standard wizard](light/02b_servers_new-server-wizard.png) · [Full-height wizard](dark-full-height/02b_servers_new-server-wizard.png) · [Server list](dark/02_servers.png)

“Survival with friends” appears as a new play style, the selected server's editable name and the server currently running in the footer. An owner could reasonably enter the new name in the existing server's field. The full-height capture reveals that Cancel and manual setup sit below the standard viewport. Four equally weighted toolbar buttons compete with the wizard, and the server count wraps onto its own line.

- Give **Create server** one dedicated workspace. Replace the inspector with a read-only summary of the new draft. Keep the running server identified in the footer.
- Offer **Guided setup** as the default, **Manual setup** as an alternative and a single **Import** menu with folder and ZIP options. Keep Cancel visible. If selecting a play style advances immediately, give each row a forward arrow.
- On review, show the new name, player limit, version and engine. Put Java arguments and memory overrides under Advanced.

**Pass condition**  With one server running, an owner can name a second server, identify which one Stop affects, and cancel without editing the first. The exit action stays visible at standard height.

### 2. Distinguish running from reachable

[Home](dark/01_home.png) · [Addresses](dark/17a_connect_addresses.png) · [Port forwarding](light/17b_connect_port-forwarding.png) · [Tunnels](light/17c_connect_tunnels.png)

The startup toast says “Players can join now.” Connect shows “Port closed” beside a public address with the same Copy treatment as local addresses. A running process alone cannot support the broader promise. These captures show different moments, so the issue is the wording and action hierarchy.

| Situation | Suggested message | Leading action |
|---|---|---|
| Process started | Server running | View join options |
| Same Wi-Fi | For players on your home network | Copy local address |
| Outside access unknown | Outside access hasn't been checked | Check access |
| Direct port closed, no active tunnel | Direct connection unavailable | Set up outside access |
| Verified working route | Friends outside your home can use this address | Copy join address |

Keep diagnostic values available in details. Treat an active tunnel independently from the direct port. Keep the existing explanation of the external test beside its action.

**Pass condition**  An owner can tell which address to send to a friend on another network, or explain why there isn't a verified one yet.

### 3. Give compatibility feedback a clear scope

[Browse plugins](dark/06b_mods-plugins_browse.png) · [Installed plugins](dark/06_mods-plugins_installed.png)

A green “Everything fits this server” sits beside a SkinsRestorer result that has no listed test for 26.3. Even if the green check covers only installed plugins, its placement invites a broader reading.

Move the installed summary to Installed and name the checked set, for example **4 installed plugins checked**. On Browse, put **Untested on 26.3** next to the affected action and use **Review** for uncertain results. Explain the newest tested version there. Keep untested and known incompatible distinct.

**Pass condition**  A user can identify the uncertain result and explain what the green check covered before installing anything.

## Improve the everyday workspace

### 4. Make Home useful after setup

[Home at standard height](dark/01_home.png) · [Entire Home](dark-full-height/01_home.png) · [First-server help](dark/23_help.png)

All eight fully visible shortcut descriptions in the first two groups end in ellipses. The server summary leaves most of the right column empty. The sidebar ends at Backups with no obvious hint that Connect, monitoring and Settings follow. The Help page already gives a better sequence for the first session.

Use the existing two columns for the following content, in order.

| Main area | Side area |
|---|---|
| **Survival with friends** · Running · 3 online · Paper 26.3 | **Join options** · Home network and outside access status |
| **Invite players** · View console · Manage players | **World backups** · No backups yet · Back up now |
| Pending changes and recent warnings, only when present | Last successful backup and next scheduled run, when available |

When no server exists, lead with Create and Import. Keep the full directory in the sidebar and Ctrl+K. Move Connect near Servers, pin Settings and Help, and show a scroll indicator when destinations overflow. Reveal the selected item when navigating via search. Replace “Players / Players” with the server name and current page where applicable.

**Pass condition**  At 1240 × 840, a returning owner can find join options and backup status without scrolling or knowing a shortcut.

### 5. Make the most useful local action easiest to see

[Backups](dark/16_backups.png) · [Settings backup](dark/22d_settings_backup.png) · [History](dark/12_history.png) · [Players](dark/10_players.png)

The bright red Stop button consistently draws more attention than the small grey **Back up now**. History already places its action beside its empty-state explanation. Reuse that pattern.

- Put **Create first backup** in the empty panel. After success, show the latest copy, its time and the next scheduled run. Rename Settings → Backup to **Transfer app settings** and promote the existing exclusion of server folders to a short line next to Export.
- Keep Stop in its predictable location with a quieter outlined treatment. Verify the stop interaction with players online. If there is no safeguard, show the affected server and player count before disconnecting them.
- Separate **Add to whitelist** from **Make operator** and **Ban**. Explain elevated access in plain language and show the target name when confirming consequential actions.

### 6. Show when a change becomes effective

[Properties](dark-full-height/05_properties.png) · [Challenges](dark-full-height/09_challenges.png) · [Datapacks](dark/08_datapacks.png) · [Tuning](dark-full-height/19_tuning.png)

The notices explain different rules well, but they scroll away. A green switch can mean enabled now or enabled after the next start. Tuning offers to apply 16 changes before the owner has seen the whole list.

- Mark changed rows with **Pending restart** or **Reload required**. Keep a persistent count with **Review changes** near the server bar. Clear it after successful application.
- Move Basics and Who can join ahead of artwork and resource packs. Consolidate the message editor and the similar Server message field, or clarify their different effects.
- In Tuning, retain before and after values, summarize player-visible tradeoffs and keep the selected count accessible at the bottom. Explain how to revert.
- Clarify the Challenges “Always on” badges beside off switches. If the badge means automatic behavior once enabled, say **Runs continuously when enabled**.

## Visual system and accessibility

| Evidence | Design change |
|---|---|
| [Glass Connect](glass/17a_connect_addresses.png) compared with [Dark Connect](dark/17a_connect_addresses.png) | The small orange “Port closed” label blends into the pink backdrop. A screenshot pixel sample estimates about 3.0 to 1 against the median badge surface. Give warnings an opaque surface and verify a 4.5 to 1 design target for normal text on every backdrop. This estimate is not a formal compliance result. |
| [Glass Console](glass/03_console.png) and [Glass Properties](glass/05_properties.png) | Keep the aurora around the window edges. Increase opacity behind logs, forms and tables. Match the compact header in Dark so switching appearance preserves working space. |
| [Dark Downloads](dark/22c_settings_downloads.png) and [Stable address](dark/17d_connect_stable-address.png) | Bright white credential fields break the dark input pattern. Apply the same background, border, placeholder and focus styles to sensitive fields. |
| [Console](dark/03_console.png) and [Mods browser](dark/06b_mods-plugins_browse.png) | Start with 14 px body text, 13 px secondary text and 32–36 px controls. Test at Windows scaling before standardizing. Give search more width, label download counts and offer full descriptions on selection. |
| [Datapacks](dark/08_datapacks.png) and [Modpacks](dark/07_modpacks.png) | Datapacks lists Modrinth and CurseForge for search but mentions Spigot for links and JAR files for drops. Verify accepted sources and file types per action, then label them explicitly. |

## Preserve

- The persistent server name, state and player count give owners a reliable reference across pages.
- The play-style choices and location-based address labels translate technical decisions into familiar questions.
- Console filters, command history hints and the [command palette](dark/24_command-palette.png) support experienced users without requiring beginners to memorize shortcuts.
- Files explains what happens to [previous configurations](dark/04_files_config-files.png) and [deleted files](dark/04b_files_all-files.png). Reuse that recovery language for other consequential actions.

## Validate in the running app

1. Ask a first-time host to create a second server, invite someone outside the house and make a first backup. Record wrong turns, requests for help and which address they choose.
2. Ask a returning host to identify an untested plugin, change a setting and explain what is live before restarting.
3. Repeat with keyboard only and at 125% and 150% Windows scaling. Check visible focus, scrolling to focused controls, Escape behavior, palette focus return, and whether notifications obscure actions.
4. Recheck Players, Stats, Inventories and Performance with real activity. The supplied stand-in process can explain discrepancies between online counts, empty records and missing metrics. Treat these as test cases, not confirmed defects.

Static captures cannot establish response time, keyboard behavior, screen-reader output, existing confirmations or actual network reachability.
