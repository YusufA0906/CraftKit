# CraftKit UI screenshots

CraftKit is a Windows desktop app (a web page in a pywebview window) for hosting Minecraft: Java Edition servers.
It's for non-technical owners, such as a parent or a friend running a server for a small group.
The window has its own title bar, a sidebar of pages grouped by area, a top bar with breadcrumbs and Ctrl+K search,
and a bottom server bar. The bottom bar holds the server's state and the Start/Stop button on every page.

Every screenshot is at the app's standard window size, 1240 x 840.

Since the redesign, Light and Dark use a SaaS layout: the selected server, Start/Stop and the state sit at the top of
the sidebar instead of in a bottom bar, and each page's main buttons sit at the right of its title. Glass keeps the
older frame with the bottom bar.

| Folder | What it shows |
|---|---|
| `dark/` | Dark theme, every page and every tab of a page |
| `light/` | Light theme, the same views |
| `glass/` | Glass theme (frosted panes over a picture, the "aurora" backdrop), the same views |
| `dark-full-height/` | Dark theme in a 1240 x 1900 window, so each page's lower content is visible too |
| `before/` | The same four sets taken before the changes from `CraftKit-UX-Audit.md` (old numbering) |

The captured state: a server called "Survival with friends" (Paper 26.3) is running with 3 players online, and a
second server is in the list. The data comes from a test copy, not a real game. Its console output and players come
from a stand-in process. That is why Performance shows "waiting for tick speed" and why some numbers are 0.

The files are numbered in sidebar order. A letter suffix (`04b`, `06c`) marks another tab or view of the same page.
Connect moved up beside the Server pages, so the numbers differ from `before/`. Extra views: `02b` the New server
setup (it replaces the list), `02c` the More menu of the selected server, `24` the Ctrl+K palette over Home, and `25`
the Stop dialog shown when players are online.

The router in these shots is a stand-in: `203.0.113.24` and `192.168.1.50` are documentation addresses, not real
ones, and the port reads as closed.
