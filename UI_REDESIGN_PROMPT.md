# CraftKit UI and motion overhaul

I want CraftKit's interface raised from "clean and functional" to something that feels like a finished, premium
desktop product: fluid, responsive to every touch, and alive while a server is running. Approach it as a senior
product designer who also ships the front end, someone who has spent a long time learning which details make an app
feel smooth and which ones are just decoration. I'd rather have your judgement than a checklist followed to the
letter, so where this brief and what you see on screen disagree, trust what you see and tell me.

## What you are working on

CraftKit is a Windows desktop app (pywebview 6 on WebView2) for running Minecraft servers. The whole UI is four
files in `ui/`: `index.html`, `app.css`, `app.js` and `help.js`. It is vanilla HTML, CSS and JavaScript, loaded
from disk with no build step, and it talks to Python through `window.pywebview.api`. There are twenty pages behind
a sidebar, a top bar with a Ctrl+K palette, and a bottom bar that is the server's start/stop control on every page.

Read `CLAUDE.md` first, then `README.md`, then sections 4, 5 and 7 of
`../PageForge/.claude/skills/forgekit-new-tool/references/architecture.md` (the design system and the browser
harness). Then read the four UI files in full before changing anything. `CLAUDE.md`'s rules all apply to this work;
I won't repeat them here.

## Where it stands today

This is not a blank slate, and the existing work is good. Build on it rather than replacing it.

Already there: a token set (`--t-1` to `--t-page`, `--ease`, `--ease-out`, Notion-style colours for light and
dark), a sidebar highlight that slides between items, a sliding thumb on segmented controls, a `flip()` helper, a
staggered page arrival with the old page fading out underneath, `.reveal` panels that animate height through
`interpolate-size`, dialogs and the palette that fade in and out with `@starting-style`, a theme cross-fade through
the View Transitions API, breathing live dots, and a reduced-motion switch. A first motion pass has also added: a
fade in and out for everything toggled through `hidden` (one observer in `app.js`), a keyed `paint()` for lists so
rows enter, leave and move, fading hover actions, and a rail whose labels fade while the icons glide. Read the
"fades" section at the top of `app.js` before adding anything similar.

What I found missing or uneven when I read the code. Confirm each one yourself; these are leads, not a spec:

- A few durations are still hardcoded (toasts, the progress strip) instead of using the tokens.
- Lists that are still written with `innerHTML` directly (Properties, the inventory grid, world rules) don't get the
  row motion.
- There are no loading states at all. Each page's `xxOpen()` awaits Python and then paints. The `.skeleton` CSS
  exists but nothing uses it.
- The server's state changes (stopped, starting, running, stopping, crashed) are the most important moments in
  the app and currently amount to a dot changing colour and a 2px progress line.
- Live numbers on Performance jump from value to value, and sparklines redraw rather than flow.
- Native controls show through: `<select>`, `input[type=range]` (the memory sliders) and the checkboxes in rows.
- Empty states are a grey icon and a sentence.
- `app.css` carries components inherited from ForgeKit that CraftKit never renders (`.video-grid`, `.book-grid`,
  `.drawer`, `.queue-pop`, `.acc-sec`, `.menu-pop`, `.ai-pill` and others). Don't spend effort polishing CSS that
  nothing uses. Leave it in place and list it in your report so I can decide whether to remove it.

## The direction

Keep the calm, warm-neutral, Notion-like base. People leave this app open for hours next to a game, so it should
stay quiet at rest. The improvement comes from craft: depth through layered surfaces and soft shadows, type and
spacing with a clearer hierarchy, controls that respond the instant they are touched, and motion that explains
what just happened. Each sidebar area already has its own colour (`--g`); use it with more confidence so pages
have identity. One blue stays the colour of every action.

If you believe a bolder visual direction would serve the app better, say so and show me on one page before
committing to it. Don't apply it everywhere on your own initiative.

## How the motion should behave

These are the principles I'd hold any design team to. They matter more than any individual animation.

Motion has a job: showing where something came from, where it went, or what changed. If an animation doesn't do
one of those, leave it out. The more often something is seen, the shorter and quieter it should be, so a hover is
nearly instant, a page change is brisk, and only rare moments (a server coming up, a backup finishing, first
launch) get anything expressive.

Never make the user wait for an animation. The response to a click starts in the same frame, and everything that
can be reversed halfway (toggles, panels, hovers, the rail) must be interruptible, which in practice means
transitions rather than keyframes for those. Exits should be faster than entrances, roughly two thirds of the
time.

Animate `transform` and `opacity`. The existing `.reveal` height pattern is fine for small panels; beyond that,
don't animate properties that cause layout. Live data must never shift the layout: reserve space, keep
`tabular-nums`, and tween numbers rather than swapping them.

Reduced motion should keep fades and drop movement, rather than switching everything off as the stylesheet does
now. Motion made in JavaScript already checks `calm`; keep doing that.

Put the system in one place: extend the tokens (an exit duration, a spring-like easing through `linear()` if you
want one, an elevation scale), then build a few small primitives at the top of `app.js` and `app.css` that
everything else uses. The ones I expect you'll need are a keyed list update that can animate rows entering,
leaving and moving; a number tween; a skeleton or placeholder for pages waiting on Python; and a shared way to
show and dismiss floating surfaces. After that, no page should need a hardcoded duration.

## Surfaces to cover

The shell: sidebar, rail collapse, breadcrumb, page header and page transitions. Consider the View Transitions
API for page changes since it is already used for the theme.

The server bar. This is the heart of the app and deserves its best moment. Starting, running, stopping and
crashing should each read clearly at a glance from across the room, and the transition between them should feel
like something physical happened. The task log panel above it should open and close smoothly.

Controls: buttons, icon buttons, inputs, selects, range sliders, toggles, segmented controls, chips and
checkboxes. Every one needs a designed hover, press, focus, disabled and busy state, in both themes.

Lists and rows, as described above, including selection, switched-off items and hover actions.

Floating surfaces: dialogs, the palette, toasts and tooltips. Toasts should stack and restack gracefully.

Feedback: loading, empty, error and success states for every page; copy-to-clipboard confirmation; the file drop
target on the content pages; long tasks with progress.

Then each page on its own terms. A few need particular thought:

- Home should feel like a dashboard for the selected server, not only a list of links.
- On Console, smoothness means performance. It holds up to 2,000 lines in the DOM with `content-visibility`, and
  lines arrive several times a second. Do not animate individual lines. Improve it through scrolling behaviour,
  the follow indicator, filter changes and the crash card.
- Performance should feel live: numbers that tween, sparklines that flow, meters that ease.
- Inventories is a grid of slots that should feel tactile to pick and edit.
- Stats rows expand in place; Tuning shows a before-and-after plan; Backups and world pre-generation show
  progress; Connect has addresses to copy and a reachability test with pending, good and bad outcomes.

`ui/remote.html` (the phone page) is out of scope.

## Constraints

Change only files in `ui/`. The Python side, the `Api` methods and their return shapes stay exactly as they are.

Stay vanilla, with no framework, no build step and nothing fetched from the network. The app runs from
`file://` and is packaged with PyInstaller, so a CDN link would break it offline. CSS and the Web Animations API
are enough for everything above. If you conclude a small vendored library is truly necessary, ask me first.

WebView2 is evergreen Chromium, so modern CSS is available and already in use. You don't need fallbacks for other
browsers.

Keep element ids, `data-page` and `data-group` attributes, and the `#page-content`, `#page-datapacks` and
`#page-packs` sections, because `app.js` and Python's drop handler bind to them. Keep visible labels as they are
where you can; `help.js` documents each control by its label, so any label you change must be changed there too.

The tokens are shared with ForgeKit. Do not edit anything under `../PageForge`. Add new tokens rather than
changing the meaning of existing ones, and list the differences at the end so I can port them.

`CLAUDE.md` says no colour literals or gradients in new CSS. That rule stands. If it blocks something you think
is worth having, describe it in your report rather than working around it.

The window can be as small as 900 by 640 and the sidebar collapses automatically below 1150px wide. Everything
has to hold up there, at 1240 by 840, and at 1680 by 1050, in light and dark.

Keyboard use must stay complete: visible focus on everything, Ctrl+K, F1, Escape closing whatever is on top, and
nothing reachable only by hover.

## How to work

Start by building the browser harness described in `CLAUDE.md` in your scratchpad, with settings and the server
registry pointed at scratch files, and register the stand-in "server" script so you can exercise the running,
stopping and crashed states. Walk every page in both themes before you design anything. Never test against my
real servers, and never click through the EULA, router, tunnel or reachability actions, as `CLAUDE.md` explains.

Then work in three stages.

First, the foundation: tokens and primitives, with the hardcoded durations replaced.

Second, one vertical slice taken all the way to finished: the shell, the server bar, Home, Servers and Console.
Stop there and show me screenshots of each in both themes, with a short description of how the motion behaves,
before going further. This is the point where I'll tell you whether the direction is right, and it is much
cheaper to adjust here than after twenty pages.

Third, once I've agreed, carry the same language across the remaining pages.

## Checking your work

Run `node --check ui/app.js` and `node --check ui/help.js` after changes.

In the harness, check every page in both themes at the three window sizes, with the server stopped, running and
crashed. Record a performance trace while the stand-in server floods the console and the Performance page is
polling; page changes and scrolling should hold 60 frames per second with no long tasks coming from the UI code.
Turn on reduced motion and confirm the app is still clear and nothing is stuck mid-animation. Tab through each
page.

The harness has no real window, so file pickers, the tray, drag-and-drop and window resizing behave differently
there. Launch the real app with `python CraftKit.pyw` for a final pass on those, and say plainly which checks
were done in the harness and which in the real window.

Update `README.md` where what a page shows has changed. Don't rebuild the .exe; I'll do that.

## What I want back

A short report: what changed on each surface; what you verified, and how; anything you could not verify; the new
or changed tokens that ForgeKit doesn't have; the unused inherited CSS you found; and anything you chose not to do
and why. Include screenshots of the main pages in both themes.
