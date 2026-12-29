"use strict";
/* CraftKit web UI. Talks to Python through window.pywebview.api (see craftkit/webapp.py).
   The shell (navigation, toasts, palette, dialogs, settings) is ForgeKit's, from PageForge/ui/app.js. */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// write a list only when it really changed, so an unchanged one doesn't flash or lose its hover state
// swap: a list with no rows to tell apart (the Help text) fades as a whole when it changes
function setHtml(el, html, swap = false) { if (el._html !== html) { paint(el, html, swap); el._html = html; } }
// motion made in code (CSS motion is switched off by the stylesheet) follows Windows' "Animation effects" setting
const calm = matchMedia("(prefers-reduced-motion: reduce)");
function replay(el, cls) { el.classList.remove(cls); void el.offsetWidth; el.classList.add(cls); }
// FLIP: let the children of box glide to wherever change() leaves them
function flip(box, change) {
  if (calm.matches) return change();
  const was = new Map([...box.children].map(c => [c, c.getBoundingClientRect()]));
  change();
  for (const c of box.children) {
    const a = was.get(c), b = c.getBoundingClientRect();
    if (a && a.height && b.height && a.top !== b.top)
      c.animate([{ transform: `translateY(${a.top - b.top}px)` }, { transform: "none" }], MOVE);
  }
}

/* ---------- fades ---------- */
// The timings of motion made in code, in step with --t-2, --t-out and --ease in app.css.
const EASE = "cubic-bezier(.2, 0, 0, 1)";
const MOVE = { duration: 240, easing: EASE }, FADE_IN = { duration: 240, easing: EASE }, FADE_OUT = { duration: 130, easing: EASE };
const ROW_IN = [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }];
function fadeIn(el) { el.animate([{ opacity: 0 }, { opacity: 1 }], FADE_IN); }

// Fill a list so that it changes smoothly: rows are told apart by their data- attributes; the ones that stay glide to
// their new place, new ones fade in, and the ones that are gone fade out where they were. The first fill arrives row
// after row. Long lists, and lists nobody can see, are simply written.
const PAINT_MAX = 80, GONE_MAX = 12;
const rowKey = c => Object.values(c.dataset).join("|");
function paint(el, html, swap = false) {
  if (calm.matches || document.hidden || !el.offsetParent || el.childElementCount > PAINT_MAX) { el.innerHTML = html; return; }
  const first = !el.childElementCount, was = new Map();
  for (const c of el.children) {
    const k = rowKey(c);
    if (k && !c.classList.contains("row-out")) was.set(k, { node: c, top: c.offsetTop });
  }
  el.innerHTML = html;
  const kids = [...el.children];
  if (kids.length > PAINT_MAX) return;
  let n = 0;
  for (const c of kids) {
    const k = rowKey(c), old = k && was.get(k);
    if (old) {
      was.delete(k);
      const dy = old.top - c.offsetTop;
      if (dy) c.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], MOVE);
    } else if (first || k) c.animate(ROW_IN, { ...FADE_IN, delay: first ? Math.min(n++, 10) * 22 : 0, fill: "backwards" });
  }
  if (swap && !first && !kids.some(rowKey)) fadeIn(el);
  if (!was.size || was.size > GONE_MAX || getComputedStyle(el).position === "static") return;
  for (const { node, top } of was.values()) {          // el is positioned (.row-out's rule in app.css), so top is within it
    node.classList.add("row-out");
    node.inert = true;
    node.style.top = top + "px";
    el.prepend(node);
    node.animate([{ opacity: 1 }, { opacity: 0 }], { ...FADE_OUT, fill: "forwards" });
    setTimeout(() => node.remove(), FADE_OUT.duration);
  }
}

// Everything that is shown or hidden through its hidden attribute fades: in where it appears, and out from the place
// it had (lifted out of the layout first, so what takes its place doesn't wait for it). Panels with their own motion
// (.reveal, the dialog, the palette, toasts, pages) are left alone. Fades are ended by a timer, not by the animation:
// a window that isn't being drawn (hidden in the tray) never finishes one.
const OWN_MOTION = ".reveal, .page, .toast, .toast-more, option", OWN_MOTION_IN = ".modal-back, .palette-back, #toasts";
const LIFTED = ["position", "left", "top", "width", "height", "margin"];
const BLOCK_TAG = /^(DIV|SECTION|ASIDE|ARTICLE|HEADER|FOOTER|NAV|MAIN|FORM|P|PRE|UL|OL|H[1-6])$/;
function unfade(el) {
  const f = el._fade;
  if (!f) return;
  el._fade = null;
  clearTimeout(f.timer);
  f.anim.cancel();
  el.classList.remove("fade-out");
  LIFTED.forEach(p => el.style.removeProperty(p));
}
function fadeAway(el) {
  el.classList.add("fade-out");                         // shown again for the length of the fade
  // an inline thing with no display of its own would come back as a block, the wrong size: it just goes
  if (getComputedStyle(el).display === "block" && !BLOCK_TAG.test(el.tagName)) return el.classList.remove("fade-out");
  const at = el.getBoundingClientRect();
  if (!at.width && !at.height) return el.classList.remove("fade-out");       // inside something that isn't showing
  Object.assign(el.style, { position: "absolute", left: "0", top: "0", width: at.width + "px", height: at.height + "px", margin: "0" });
  const now = el.getBoundingClientRect();               // wherever "0, 0" turned out to be, move back from there
  el.style.left = at.left - now.left + "px";
  el.style.top = at.top - now.top + "px";
  el._fade = { anim: el.animate([{ opacity: 1 }, { opacity: 0 }], { ...FADE_OUT, fill: "forwards" }), timer: setTimeout(() => unfade(el), FADE_OUT.duration) };
}
new MutationObserver(list => {
  const was = new Map();
  for (const m of list) if (!was.has(m.target)) was.set(m.target, m.oldValue !== null);
  for (const [el, hid] of was) {
    if (hid === el.hidden || el.matches(OWN_MOTION) || el.closest(OWN_MOTION_IN)) continue;
    unfade(el);
    if (calm.matches || document.hidden) continue;
    if (el.hidden) fadeAway(el); else fadeIn(el);
  }
}).observe(document.body, { attributes: true, attributeFilter: ["hidden"], attributeOldValue: true, subtree: true });
const icon = {
  check: '<svg viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
  x: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  play: '<svg viewBox="0 0 24 24"><path d="M8 5.5v13l11-6.5z" class="fill"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  open: '<svg viewBox="0 0 24 24"><path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
  folder: '<svg viewBox="0 0 24 24"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>',
  copy: '<svg viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>',
};

let ready;
const pyReady = new Promise(r => (ready = r));
window.addEventListener("pywebviewready", () => ready());
if (window.pywebview && window.pywebview.api) ready();
// The .exe built in this folder shows these files straight from ui/, so the page can be newer than the program.
let staleTold = false;
async function api(name, ...args) {
  await pyReady;
  const fn = window.pywebview.api[name];
  if (typeof fn !== "function") {
    if (!staleTold) { staleTold = true; toast("CraftKit needs a rebuild", "This page is newer than the program. Close CraftKit and run build.bat in its folder.", "err", null, 15000); }
    return { error: "This needs a rebuild: close CraftKit and run build.bat in its folder." };
  }
  return fn(...args);
}
// small things the page remembers between runs (the open page, the chosen tab of a page)
const recall = key => { try { return localStorage.getItem("ck-" + key) || ""; } catch { return ""; } };
const remember = (key, v) => { try { localStorage.setItem("ck-" + key, v); } catch { } };

/* ---------- state ---------- */
const S = { settings: {}, page: "home", servers: [], current: null, ramTotal: 0, task: null, taskText: "",
  status: { state: "stopped", id: null, name: "", since: 0, players: [], exit_code: null, killed: false } };

// The bottom bar is the server bar on every page (Start / Stop), so pages carry no action of their own.
const PAGES = {
  home: { title: "Home", sub: "", action: null },
  servers: { title: "Servers", sub: "Create a server or import one you already have, and pick the one to run.", action: null },
  console: { title: "Console", sub: "The server's live output, with filters and a box for commands.", action: null },
  configs: { title: "Files", sub: "The server's config files with a check before every save, every other file in its folder, and where the disk space goes.", action: null },
  tuning: { title: "Tuning", sub: "Well-known settings that make a busy server run smoother, each explained and undoable.", action: null },
  props: { title: "Properties", sub: "The server's own settings: game mode, difficulty, player limit, who can join.", action: null },
  content: { title: "Mods & Plugins", sub: "What is installed, whether it fits this server, and more to add from Modrinth, CurseForge, SpigotMC and Hangar.", action: null },
  packs: { title: "Modpacks", sub: "Turn a whole modpack into a new server in one go.", action: null },
  challenges: { title: "Challenges", sub: "Manhunt, Death Swap, Block Shuffle and other challenge games: switch them on and off for this server.", action: null },
  datapacks: { title: "Datapacks", sub: "Datapacks in the server's world: add, switch off, and reload without a restart.", action: null },
  stats: { title: "Stats", sub: "Play time, deaths, blocks mined and more for everyone who has played on this server.", action: null },
  map: { title: "Map", sub: "A live 3D map of the world, in CraftKit and in any browser at home.", action: null },
  players: { title: "Players", sub: "Who has joined, the whitelist, operators and bans.", action: null },
  history: { title: "History", sub: "What was said in chat, and who joined and left, from the server's past log files.", action: null },
  inventories: { title: "Inventories", sub: "Edit an offline player's items, ender chest and position.", action: null },
  worlds: { title: "Worlds", sub: "The worlds in this server's folder: pick the active one, set its rules, and pre-generate the map.", action: null },
  backups: { title: "Backups", sub: "Zipped copies of your worlds, made by hand or on a schedule, and a way back to any of them.", action: null },
  connect: { title: "Connect", sub: "How friends join: your addresses, port forwarding and tunnels.", action: null },
  perf: { title: "Performance", sub: "How the running server is doing: tick speed, processor, memory and who is online.", action: null },
  automation: { title: "Automation", sub: "Let other tools read the server's numbers, and get told when something happens.", action: null },
  settings: { title: "Settings", sub: "Make CraftKit work the way you like.", action: null },
  client: { title: "Single player", sub: "Fabric, Forge or NeoForge for your own game, ready to play from the Minecraft Launcher.", action: null },
  help: { title: "Help", sub: "How to use CraftKit, and what every page and setting does.", action: null },
};

/* ---------- navigation ---------- */
// keep: the open page is only being refreshed (the server went up or down), so it stays where it is scrolled
function go(page, keep = false) {
  const fresh = page !== S.page, pages = $(".pages");
  const old = fresh && !calm.matches && !document.hidden ? $(".page.active") : null;
  const at = old && { top: old.offsetTop - pages.scrollTop, left: old.offsetLeft, width: old.offsetWidth, height: old.offsetHeight };
  S.page = page;
  remember("page", page);
  if (fresh && page !== "home") hdVisit(page);
  $$(".page.leaving").forEach(pageGone);
  $$(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.page === page));
  navShowActive(page);
  navPill(true);
  $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + page));
  const P = PAGES[page];
  $("#page-title").textContent = P.title;
  $("#page-sub").textContent = P.sub;
  $("#insp-toggle").hidden = !$(`#page-${page} .options:not([hidden])`);
  // breadcrumb, page icon and area colour all come from the page's sidebar item
  const item = $(`.nav-item[data-page="${page}"]`), folder = item?.closest(".nav-group");
  $("#page-icon").innerHTML = item ? $("svg", item).outerHTML : "";
  const name = item ? $("span", item).textContent : P.title, group = folder ? $(".nav-head span", folder).textContent : "";
  $("#crumb").innerHTML = `<span class="crumb-icon" aria-hidden="true">${$("#page-icon").innerHTML}</span>`
    + (group && group !== name ? `<span>${esc(group)}</span><i>/</i>` : "")          // never "Players / Players"
    + `<b>${esc(name)}</b>`;
  $(".main").dataset.page = page;
  if (folder) $(".main").dataset.group = folder.dataset.group; else delete $(".main").dataset.group;
  if (!keep) pages.scrollTop = 0;
  markScrolled();
  if (old && at.height) {                                // the page being left fades out where it was, under the new one
    Object.assign(old.style, { top: at.top + "px", left: at.left + "px", width: at.width + "px",
      height: Math.max(0, Math.min(at.height, pages.clientHeight - at.top)) + "px" });
    old.classList.add("leaving");
    old._gone = setTimeout(() => pageGone(old), FADE_OUT.duration);
  }
  if (fresh) { replay($(".page-head"), "head-in"); replay($("#crumb"), "head-in"); }
  headActs();
  fitInspector();
  if (page === "home") renderHome();
  if (page === "settings") renderSettings();
  if (page === "console") { coFollow(); $("#co-cmd").focus(); }
  if (page === "servers") svUpdates();
  if (page === "props") prOpen();
  if (page === "stats") stOpen();
  if (page === "map") mpOpen();
  if (page === "configs") cfOpen();
  if (page === "tuning") tnOpen();
  if (page === "connect") cnOpen();
  if (page === "perf") pfOpen();
  if (page === "automation") auOpen();
  if (page === "worlds") wdOpen();
  if (page === "backups") bkOpen();
  if (page === "content") CT.open();
  if (page === "datapacks") DP.open();
  if (page === "challenges") chOpen();
  if (page === "packs") { if (!seg("pk-source")) markSeg("pk-source", recall("seg-pk-source") === "curseforge" ? "curseforge" : "modrinth"); pkRender(); pkMine(true); }
  if (page === "players") plOpen();
  if (page === "inventories") ivOpen();
  if (page === "history") hsOpen();
  if (page === "client") clOpen();
  if (page === "help") hpRender();
}
/* ---------- the frame in Light and Dark ----------
   Glass keeps the server bar at the foot of the page and each page's buttons where the page puts them. Light and Dark
   are laid out like a SaaS dashboard: the server bar sits in the sidebar under the server switcher, and the buttons
   marked data-head go up into the page header, on the right. The nodes themselves move (their listeners go with
   them); a comment left in each one's place is where it goes back to. */
const flat = () => document.documentElement.dataset.theme !== "glass";
function placeBar() {
  const bar = $("#jobbar"), box = flat() ? $("#srv-box") : $(".main");
  if (bar.parentElement !== box) box.append(bar);
  headActs();
}
function headActs() {
  const box = $("#page-acts");
  for (const el of [...box.children]) { el._home?.replaceWith(el); delete el._home; }
  if (!flat()) return;
  for (const el of $$(`#page-${S.page} [data-head]`)) {
    el._home = document.createComment("data-head");
    el.replaceWith(el._home);
    box.append(el);
  }
}
// The switcher: the selected server, its state as a dot, and a menu of every server.
function srvRender() {
  const c = running() ? S.servers.find(x => x.id === S.status.id) : cur(), st = S.status;
  $("#srv-name").textContent = c ? c.name : "No server yet";
  $("#srv-kind").textContent = c ? kindOf(c) : "Create one to get started";
  $("#srv-dot").className = "srv-dot " + (!c ? "" : st.id !== c.id ? "" : st.state === "running" ? "run" : st.state === "crashed" ? "bad" : st.state === "stopped" ? "" : "busy");
}
function pickServer(id) {
  if (id === S.current) return;
  S.current = id; api("set_current", id);
  svRender(); updateBar();
  if (UPD.for !== S.current) updatesLook();
  go(S.page, true);                                      // the open page shows the new server
}
$("#srv-switch").addEventListener("click", e => {
  const state = s => S.status.id === s.id && S.status.state !== "stopped" ? ` · ${S.status.state}` : "";
  popMenu(e.currentTarget, [
    ...S.servers.map(s => ({ label: (s.id === S.current ? "✓ " : "") + s.name, sub: kindOf(s) + state(s), run: () => pickServer(s.id) })),
    ...(S.servers.length ? ["-"] : []),
    { label: "New server…", run: () => { go("servers"); wzOpen(true); } },
    { label: "Manage servers", run: () => go("servers") },
  ]);
});

function pageGone(p) {
  clearTimeout(p._gone);
  p.classList.remove("leaving");
  ["top", "left", "width", "height"].forEach(k => p.style.removeProperty(k));
}
$$(".nav-item").forEach(b => b.addEventListener("click", () => go(b.dataset.page)));

// The sidebar's highlight is one piece that slides to the open page's item. It glides when the page changes and
// simply stays on its item while the sidebar itself moves (a folder opening, the rail, an item hidden in Settings).
const pill = document.createElement("div");
pill.className = "nav-pill";
$(".nav").prepend(pill);
$(".nav").classList.add("pill");
function navPill(glide) {
  const nav = $(".nav"), item = $(".nav-item.active", nav);
  if (!item || !item.offsetHeight) return pill.classList.remove("shown");
  const y = Math.round(item.getBoundingClientRect().top - nav.getBoundingClientRect().top + nav.scrollTop);
  pill.classList.toggle("still", !glide || !pill.classList.contains("shown"));
  pill.style.setProperty("--y", y + "px");
  pill.style.setProperty("--h", item.offsetHeight + "px");
  pill.style.setProperty("--g", getComputedStyle(item).getPropertyValue("--g") || "var(--accent-text)");
  pill.classList.add("shown");
}
const pillWatch = new ResizeObserver(() => navPill(false));
$$(".nav-group, .nav > .nav-item").forEach(g => pillWatch.observe(g));

/* narrow windows: the sidebar becomes an icon rail (auto below 1150 px, or pinned with the button) */
const railAuto = matchMedia("(max-width: 1150px)");
let railMode = "auto";
try { railMode = localStorage.getItem("ck-rail") || "auto"; } catch { }
function applyRail() {
  const on = railMode === "rail" || (railMode === "auto" && railAuto.matches);
  document.documentElement.classList.toggle("rail", on);
  $("#rail-toggle").title = on ? "Show the full sidebar" : "Collapse the sidebar to icons";
  $("#rail-toggle").setAttribute("aria-label", $("#rail-toggle").title);
}
railAuto.addEventListener("change", applyRail);
$("#rail-toggle").addEventListener("click", () => {
  railMode = document.documentElement.classList.contains("rail") ? "open" : "rail";
  try { localStorage.setItem("ck-rail", railMode); } catch { }
  applyRail();
});
$$(".nav-item").forEach(b => { b.title ||= $("span", b).textContent; });        // names as tooltips in the rail
applyRail();

/* the inspector (a page's options) can be tucked away: top-bar button or Ctrl+\ */
let inspOff = false;
try { inspOff = localStorage.getItem("ck-inspector") === "off"; } catch { }
function applyInspector() {
  document.documentElement.classList.toggle("no-insp", inspOff);
  $("#insp-toggle").classList.toggle("on", !inspOff);
  $("#insp-toggle").title = `${inspOff ? "Show" : "Hide"} the options (Ctrl+\\)`;
}
function toggleInspector() {
  if ($("#insp-toggle").hidden) return;
  inspOff = !inspOff;
  try { localStorage.setItem("ck-inspector", inspOff ? "off" : "on"); } catch { }
  applyInspector();
}
// The inspector is only as tall as the room below wherever it sits, so its last options never slide under the bottom bar.
// Measured at most once a frame (it runs on every scroll), and written only when the number changes.
let inspFrame = 0, inspPad = null;
function fitInspector() { if (!inspFrame) inspFrame = requestAnimationFrame(fitNow); }
function fitNow() {
  inspFrame = 0;
  const pages = $(".pages"), opt = $(".page.active .options");
  if (!opt) return;
  inspPad ??= parseFloat(getComputedStyle(pages).paddingTop);
  const above = Math.max(0, Math.round(opt.parentElement.getBoundingClientRect().top - pages.getBoundingClientRect().top - inspPad)) + "px";
  if (opt._off !== above) opt.style.setProperty("--insp-off", opt._off = above);
}
$(".pages").addEventListener("scroll", fitInspector, { passive: true });
// past the page's own header, the top bar gains a hairline and the page's icon (light and dark draw them: app.css)
function markScrolled() { $(".main").classList.toggle("scrolled", $(".pages").scrollTop > $(".page-head").offsetHeight - 12); }
$(".pages").addEventListener("scroll", markScrolled, { passive: true });
// a page is measured while it is still rising in; measure again once it has landed
$(".pages").addEventListener("animationend", e => { if (e.animationName === "rise") fitInspector(); });
const inspWatch = new ResizeObserver(fitInspector);
inspWatch.observe($(".pages"));
$$(".split").forEach(s => inspWatch.observe(s));
$("#insp-toggle").addEventListener("click", toggleInspector);
$("#tb-search").addEventListener("click", () => openPalette());
applyInspector();

/* sidebar folders: open/closed is remembered */
let navOpen = {};
try { navOpen = JSON.parse(localStorage.getItem("ck-nav-open") || "{}"); } catch { }
function navSet(group, open) {
  group.classList.toggle("open", open);
  $(".nav-head", group).setAttribute("aria-expanded", open);
  navOpen[group.dataset.group] = open;
  try { localStorage.setItem("ck-nav-open", JSON.stringify(navOpen)); } catch { }
}
function navShowActive(page) {
  $$(".nav-group").forEach(g => {
    const has = !!$(`.nav-item[data-page="${page}"]`, g);
    g.classList.toggle("has-active", has);
    if (has && !g.classList.contains("open")) navSet(g, true);       // never hide the page you're on
  });
  // a page opened from the palette or a link may sit below the part of the list in view: bring it in
  const item = $(`.nav .nav-item[data-page="${page}"]`), nav = item?.closest(".nav");
  if (item && nav.scrollHeight > nav.clientHeight) setTimeout(() => { item.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" }); navFade(); }, 260);
}
// When the list is longer than the sidebar, its foot fades out: there is more below.
function navFade() { const n = $(".nav"); n.classList.toggle("more-below", n.scrollTop + n.clientHeight < n.scrollHeight - 4); }
$(".nav").addEventListener("scroll", navFade, { passive: true });
new ResizeObserver(navFade).observe($(".nav"));
$$(".nav-group").forEach(g => {
  if (navOpen[g.dataset.group] === false) navSet(g, false);
  $(".nav-head", g).addEventListener("click", () => navSet(g, !g.classList.contains("open")));
});

/* ---------- segmented controls ---------- */
function seg(name) { return $(`.seg[data-name="${name}"] button.on`)?.dataset.v; }
function markSeg(name, v) {
  $$(`.seg[data-name="${name}"] button`).forEach(b => b.classList.toggle("on", b.dataset.v === String(v)));
  $$(`.seg[data-name="${name}"]`).forEach(segThumb);
}
// The chosen option's fill is one sliding piece (.seg.thumb::before). A control on a page that isn't showing has no
// size yet; the observer below places it when the page opens, and again whenever the control changes size.
function segThumb(s) {
  if (!s.offsetWidth) return;
  const b = $("button.on", s);
  s.classList.toggle("still", !s.classList.contains("thumb"));       // the first placement doesn't slide
  s.classList.add("thumb");
  s.style.setProperty("--x", (b ? b.offsetLeft : 0) + "px");
  s.style.setProperty("--w", (b ? b.offsetWidth : 0) + "px");
}
const segWatch = new ResizeObserver(list => list.forEach(e => segThumb(e.target)));
$$(".seg[data-name]").forEach(s => segWatch.observe(s));
function setSeg(name, v) { markSeg(name, v); segChanged(name); }
$$(".seg").forEach(s => s.addEventListener("click", e => {
  const b = e.target.closest("button");
  if (b && !b.disabled) setSeg(s.dataset.name, b.dataset.v);
}));
const SEG_KEPT = ["ct-view", "ct-source", "dp-view", "dp-source", "pk-source"];      // reopened as they were left
function segChanged(name) {
  if (SEG_KEPT.includes(name)) remember("seg-" + name, seg(name));
  if (name === "set-theme" && S.settings.theme !== seg("set-theme")) setTheme(seg("set-theme"));
  if (name === "sv-new-engine") {
    $("#sv-new-hint").textContent = SV_HINT[seg(name)] || "";
    svFill($("#sv-new-mc"), seg(name), $("#sv-new-snap").checked, $("#sv-new-mc").value);
  }
  if (name === "pr-view") prOpen();
  if (name === "wz-engine") { $("#wz-pl-field").hidden = seg(name) !== "paper"; $("#wz-engine-hint").textContent = SV_HINT[seg(name)] || ""; svFill($("#wz-mc"), seg(name), false, $("#wz-mc").value); }
  if (name === "cf-view") { $("#cf-q").value = ""; cfOpen(); }
  if (name === "tn-preset") tnOpen();
  if (name === "st-sort") stRender();
  if (name === "ct-view" || name === "ct-source") { CT.render(); if (seg("ct-view") === "browse" && (name === "ct-source" || !CT.C.searched)) CT.search(false); }
  if (name === "dp-view" || name === "dp-source") { DP.render(); if (seg("dp-view") === "browse" && (name === "dp-source" || !DP.C.searched)) DP.search(false); }
  if (name === "pk-source") { pkRender(); if (PK.searched) pkSearch(false); }
  if (name === "pl-view") plRender();
  if (name === "hs-kind") hsOpen();
  if (name === "cl-loader") { $("#cl-hint").textContent = CL_HINT[seg(name)] || ""; svFill($("#cl-mc"), seg(name), false, $("#cl-mc").value); }
  if (name === "sv-engine") svFill($("#sv-mc"), seg(name), $("#sv-snap").checked, cur()?.mc).then(svSwitchBox);
}

/* ---------- theme ---------- */
const media = matchMedia("(prefers-color-scheme: dark)");
const THEMES = ["light", "dark", "glass", "system"];     // the same list as THEMES in craftkit/webapp.py
function applyTheme(choice) {
  if (!THEMES.includes(choice)) choice = "system";
  document.documentElement.dataset.theme = choice === "system" ? (media.matches ? "dark" : "light") : choice;
  markSeg("set-theme", choice);
  $("#set-backdrop-row").hidden = choice !== "glass";
  remember("theme", choice);                             // init() paints with it before the settings arrive
  tintWindow();
  placeBar();
}
// The title bar takes the colour of the page under it. Asked quietly: a program built before this just keeps its own.
function tintWindow() {
  const root = document.documentElement.dataset;
  pyReady.then(() => window.pywebview.api.window_tint?.(root.theme, root.backdrop || "")).catch(() => { });
}
// The Glass theme's picture: the name picks a --picture rule in app.css, for the page and for its own button.
const BACKDROPS = { aurora: "Aurora", mist: "Mist", cabin: "Cabin", moonlight: "Moonlight", sunset: "Sunset" };   // the same names as BACKDROPS in craftkit/webapp.py
$("#set-backdrop").innerHTML = Object.entries(BACKDROPS).map(([k, label]) =>
  `<button data-backdrop="${k}" title="${esc(label)}" aria-label="${esc(label)}"></button>`).join("");
function applyBackdrop(name) {
  if (!BACKDROPS[name]) name = "aurora";
  document.documentElement.dataset.backdrop = name;
  $$("#set-backdrop button").forEach(b => { b.classList.toggle("on", b.dataset.backdrop === name); b.setAttribute("aria-pressed", b.dataset.backdrop === name); });
  $("#set-backdrop-note").textContent = `The picture behind the panes: ${BACKDROPS[name]}.`;
  remember("backdrop", name);
  tintWindow();
}
$("#set-backdrop").addEventListener("click", e => {
  const name = e.target.closest("button")?.dataset.backdrop;
  if (!name || name === S.settings.backdrop) return;
  S.settings.backdrop = name;
  fadeTheme(S.settings.theme, name);
  api("set_settings", { backdrop: name });
});
// a change of theme cross-fades (not the first paint, which init() does with applyTheme directly)
function fadeTheme(choice, backdrop) {
  const apply = () => { applyTheme(choice); if (backdrop) applyBackdrop(backdrop); };
  if (!document.startViewTransition || calm.matches || document.hidden) return apply();
  const t = document.startViewTransition(apply);
  t.ready.catch(() => { });                              // skipped (the window got hidden): the theme is applied anyway
  t.finished.catch(() => { });
}
media.addEventListener("change", () => fadeTheme(S.settings.theme || "system"));
function setTheme(choice) {
  S.settings.theme = choice;
  fadeTheme(choice);
  api("set_settings", { theme: choice });
}

/* ---------- the window's own title bar ---------- */
// Shown when the program took Windows' title bar off (craftkit/titlebar.py). Asked quietly, like tintWindow().
function applyChrome(st) {
  const root = document.documentElement.dataset;
  if (st?.own) root.chrome = "own"; else delete root.chrome;
  winMax(!!st?.maximized);
}
function winMax(on) {
  if (on) document.documentElement.dataset.max = ""; else delete document.documentElement.dataset.max;
  const label = on ? "Restore" : "Maximise";
  $("#win-max").title = label; $("#win-max").setAttribute("aria-label", label);
}
function askChrome() {
  pyReady.then(() => window.pywebview.api.window_chrome?.()).then(applyChrome).catch(() => applyChrome(null));
}
$("#winbar").addEventListener("click", e => {
  const which = e.target.closest("[data-win]")?.dataset.win;
  if (which) api("window_button", which);
});
$("#winbar").addEventListener("mousedown", e => {
  const edge = e.target.dataset?.edge;
  if (edge && e.button === 0) { e.preventDefault(); api("window_edge", edge); }
});

/* ---------- bottom bar, toasts ---------- */
const statusEl = $("#status"), statusMsg = $("#status-msg"), bar = $("#bar");          // the status line itself is drawn by updateBar()
const progress = $(".progress");
let progTimer = null;
function setProgress(frac) {
  clearTimeout(progTimer);
  progress.classList.remove("fin");
  progress.classList.toggle("indeterminate", frac === null);
  bar.style.width = frac === null ? "" : Math.round(frac * 100) + "%";
}
// a task ended: the strip fades away (after filling up, when the task worked) and is emptied once it can't be seen
function endProgress(ok) {
  if (ok) setProgress(1);
  progress.classList.remove("indeterminate");
  progress.classList.add("fin");
  clearTimeout(progTimer);
  progTimer = setTimeout(() => { bar.style.width = "0%"; }, 700);
}

// At most TOAST_MAX show at once (older ones fold into "+N more"); hovering a toast pauses its timer.
const TOAST_MAX = 3;
function toast(title, sub = "", kind = "ok", action = null, ms = 5000) {
  const t = document.createElement("div");
  t.className = "toast " + kind;
  t.innerHTML = `<div class="grow"><div class="tt">${esc(title)}</div>${sub ? `<div class="ts">${esc(sub)}</div>` : ""}</div>`;
  if (action) {
    const b = document.createElement("button");
    b.className = "btn sm" + (kind === "ok" ? " primary" : "");
    b.textContent = action.label;
    b.onclick = () => { action.fn(); close(); };
    t.append(b);
  }
  const x = document.createElement("button");
  x.className = "icon-btn"; x.innerHTML = icon.x; x.title = "Close"; x.onclick = () => close();
  t.append(x);
  flip($("#toasts"), () => { $("#toasts").append(t); toastStack(); });
  let left = ms, since = Date.now(), timer = setTimeout(close, ms);
  t.addEventListener("mouseenter", () => { clearTimeout(timer); left -= Date.now() - since; });
  t.addEventListener("mouseleave", () => { since = Date.now(); timer = setTimeout(close, Math.max(1500, left)); });
  function close() {
    clearTimeout(timer);
    if (t.classList.contains("out")) return;
    t.classList.add("out");
    setTimeout(() => flip($("#toasts"), () => { t.remove(); toastStack(); }), 200);
  }
}
function toastStack() {
  const box = $("#toasts"), all = $$(".toast:not(.out)", box), extra = all.length - TOAST_MAX;
  if (extra <= 0) box.classList.remove("expanded");
  const open = box.classList.contains("expanded");
  all.forEach((t, i) => { t.hidden = !open && i < extra; });           // the oldest fold away first
  let more = $(".toast-more", box);
  if (extra > 0 && !open) {
    if (!more) {
      more = document.createElement("button");
      more.className = "toast-more";
      more.onclick = () => { box.classList.add("expanded"); toastStack(); };
      box.prepend(more);
    }
    more.textContent = `+${extra} more`;
  } else more?.remove();
}

/* ---------- events from Python ---------- */
// Python queues events; the page fetches them a few times a second. Each event is handled on its own (one failing
// handler can't swallow the rest), and a watchdog restarts polling if it ever stops.
// Fast (300 ms) while events are arriving; slower when idle (1 s in front, 2.5 s in the background).
let lastPoll = 0, polling = false, pollTimer = null, lastEvents = 0;
function pollDelay() {
  if (S.task || running() || Date.now() - lastEvents < 3000) return 300;
  return document.hasFocus() && document.visibilityState === "visible" ? 1000 : 2500;
}
async function pollLoop() {
  if (polling) return;
  polling = true;
  clearTimeout(pollTimer);
  lastPoll = Date.now();
  try {
    const events = await api("poll");
    if (events.length) lastEvents = Date.now();
    for (const e of events) {
      try { handleEvent(e); } catch (err) { console.error("CraftKit event", e, err); }
    }
  } catch (err) { /* window closing */ }
  finally {
    polling = false;
    pollTimer = setTimeout(pollLoop, pollDelay());
  }
}
function pollSoon() { if (!polling) { clearTimeout(pollTimer); pollTimer = setTimeout(pollLoop, 30); } }
window.addEventListener("focus", pollSoon);
setInterval(() => { if (Date.now() - lastPoll > 6000) { polling = false; pollLoop(); } }, 2000);

function handleEvent(e) {
  if (e.type === "console") return coAppend(e.lines);
  if (e.type === "state") return onState(e);
  if (e.type === "window") return winMax(e.maximized);
  if (e.type === "task") return onTask(e);
  if (e.type === "pregen") return wdPregen(e);
  if (e.type === "lag") { LG.data = e; lgRender(); return toast("The profile is ready", "", "ok", { label: "Open", fn: () => api("open_url", e.link) }, 10000); }
  if (e.type === "restart") return e.gave_up ? toast(`${e.name} keeps crashing`, "It crashed four times in ten minutes, so CraftKit stopped restarting it. The Console page shows why.", "err", { label: "Console", fn: () => go("console") }, 20000)
    : toast(`Restarting ${e.name} in ${e.seconds} seconds`, `Attempt ${e.attempt} of 3 after a crash.`, "info", null, 9000);
  if (e.type === "tunnel") {
    if (CN.data) { CN.data.tunnels[e.kind] = e; if (S.page === "connect") cnRender(); }
    if (e.state === "on") toast(`${e.kind === "playit" ? "playit.gg" : "ngrok"} tunnel is on`, `Players join with ${e.address}`, "ok", { label: "Copy", fn: () => copyText(e.address, "Address copied") }, 10000);
    if (e.state === "claim") toast("Link playit.gg to your account", "Open the link, sign in, and add a Minecraft Java tunnel.", "info", { label: "Open", fn: () => api("open_url", e.claim) }, 20000);
    if (e.state === "error") toast("The tunnel stopped", e.error, "err", null, 10000);
    return;
  }
  if (e.type === "network") return S.page === "connect" && cnOpen();
  if (e.type === "updates") return updatesShow(e);
  if (e.type === "remote_tunnel") {
    if (S.page === "automation") auOpen();
    if (e.state === "on") toast("The phone remote is open to the outside", e.address, "info", null, 8000);
    if (e.state === "error") toast("The phone remote's tunnel stopped", e.error, "err", null, 10000);
    return;
  }
  if (e.type === "alert") {
    toast(e.title, e.text, "err", e.key === "backup" ? { label: "Backups", fn: () => go("backups") } : e.key === "disk" ? { label: "Files", fn: () => { go("configs"); setSeg("cf-view", "disk"); } }
      : e.key === "tps" ? { label: "Performance", fn: () => go("perf") } : null, 20000);
    if (S.page === "automation") alOpen();
    return;
  }
  if (e.type === "wizard") return toast(`${e.name} didn't keep ${plural(e.dropped.length, "setting")}`, e.dropped.map(d => `${d.key}: wanted ${d.wanted}, ${d.now ? "is " + d.now : "not used by this Minecraft version"}`).join(" · ")
    + ". Newer Minecraft versions moved some settings into game rules, on the Worlds page.", "info", { label: "Properties", fn: () => go("props") }, 20000);
  if (e.type === "backup") {
    if (e.error) return toast("An automatic backup failed", e.error, "err", null, 10000);
    if (e.copy_error) toast("The backup was made, but its second copy wasn't", e.copy_error, "err", null, 10000);
    toast("Automatic backup made", `${e.server} · ${fmtSize(e.size)}${e.pruned ? ` · ${plural(e.pruned, "old backup")} removed` : ""}`, "info", null, 4000);
    return S.page === "backups" && bkOpen();
  }
  if (e.type === "dropped") {
    if (S.page === "packs") return pkFromFile(e.paths[0]);
    if (!cur()) return toast("Pick a server first", "Dropped files go into the selected server.", "info");
    return api("content_add_paths", S.current, e.paths).then(contentAdded);
  }
  if (e.type === "opened") return openedFiles(e);
}

// Files CraftKit was started with (Api.open_with): they go where a drop would.
async function openedFiles(e) {
  if (e.skipped.length) toast(`CraftKit can't open ${e.skipped.length === 1 ? e.skipped[0] : plural(e.skipped.length, "file")}`, "It takes .jar and .zip files for a server, and .mrpack or .zip modpacks.", "info", null, 8000);
  if (e.content.length) {
    if (!cur()) toast("Pick a server first", "Files opened with CraftKit go into the selected server.", "info");
    else { go("content"); contentAdded(await api("content_add_paths", S.current, e.content)); }
  }
  if (e.packs.length) { go("packs"); pkFromFile(e.packs[0]); }
}

/* ---------- confirm dialog ---------- */
// details: optional HTML shown under the text (a list of what is about to happen); escape it yourself
function confirmBox(title, text, okLabel = "OK", danger = false, details = "") {
  return new Promise(resolve => {
    const m = $("#modal"), ok = $("#modal-ok"), cancel = $("#modal-cancel");
    $("#modal-title").textContent = title;
    $("#modal-text").textContent = text;
    $("#modal-details").innerHTML = details; $("#modal-details").hidden = !details;
    ok.textContent = okLabel;
    ok.className = "btn " + (danger ? "danger-solid" : "primary");
    $("#modal-input").hidden = true;
    m.hidden = false;
    cancel.focus();
    const key = e => { if (e.key === "Escape") done(false); };
    const done = v => {
      m.hidden = true;
      ok.onclick = cancel.onclick = m.onclick = null;
      document.removeEventListener("keydown", key);
      resolve(v);
    };
    ok.onclick = () => done(true);
    cancel.onclick = () => done(false);
    m.onclick = e => { if (e.target === m) done(false); };
    document.addEventListener("keydown", key);
  });
}

function promptBox(title, text, value = "", okLabel = "Save") {
  return new Promise(resolve => {
    const m = $("#modal"), ok = $("#modal-ok"), cancel = $("#modal-cancel"), inp = $("#modal-input");
    $("#modal-title").textContent = title;
    $("#modal-text").textContent = text;
    ok.textContent = okLabel; ok.className = "btn primary";
    $("#modal-details").hidden = true;
    inp.hidden = false; inp.value = value;
    m.hidden = false;
    inp.focus(); inp.select();
    const key = e => { if (e.key === "Escape") done(null); if (e.key === "Enter" && e.target === inp) done(inp.value.trim() || null); };
    const done = v => {
      m.hidden = true;                                 // the input is hidden by the next confirmBox, not mid-fade
      ok.onclick = cancel.onclick = m.onclick = null;
      document.removeEventListener("keydown", key);
      resolve(v);
    };
    ok.onclick = () => done(inp.value.trim() || null);
    cancel.onclick = () => done(null);
    m.onclick = e => { if (e.target === m) done(null); };
    document.addEventListener("keydown", key);
  });
}

// A small menu under a button. items: {label, sub?, danger?, run} or "-" for a line between groups. A second click on
// the button, a click elsewhere or Escape closes it; arrow keys move between its items.
function popMenu(anchor, items) {
  const open = $(".menu-pop.pop-menu");
  if (open) { open._close(); if (open._for === anchor) return; }
  const m = document.createElement("div");
  m.className = "menu-pop pop-menu"; m.setAttribute("role", "menu"); m._for = anchor;
  m.innerHTML = items.map((it, i) => it === "-" ? `<div class="menu-sep"></div>`
    : `<button class="menu-item${it.danger ? " danger" : ""}" role="menuitem" data-i="${i}"><span>${esc(it.label)}</span>${it.sub ? `<small class="muted">${esc(it.sub)}</small>` : ""}</button>`).join("");
  document.body.append(m);
  const r = anchor.getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(r.right - m.offsetWidth, innerWidth - m.offsetWidth - 8)) + "px";
  m.style.top = (r.bottom + m.offsetHeight + 8 > innerHeight ? Math.max(8, r.top - m.offsetHeight - 4) : r.bottom + 4) + "px";
  anchor.setAttribute("aria-expanded", "true");
  const out = e => { if (!m.contains(e.target) && !anchor.contains(e.target)) close(); };
  const key = e => {
    const btns = $$(".menu-item", m), at = btns.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); anchor.focus(); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); btns[(at + (e.key === "ArrowDown" ? 1 : -1) + btns.length) % btns.length].focus(); }
    else if (e.key === "Tab") close();
  };
  const close = m._close = () => {
    m.remove(); anchor.setAttribute("aria-expanded", "false");
    document.removeEventListener("mousedown", out, true); document.removeEventListener("keydown", key, true);
  };
  m.addEventListener("click", e => { const b = e.target.closest("[data-i]"); if (b) { close(); items[+b.dataset.i].run(); } });
  document.addEventListener("mousedown", out, true); document.addEventListener("keydown", key, true);
  $(".menu-item", m)?.focus();
}

/* ================= Keyboard: command palette, shortcuts, Escape ================= */
const SHORTCUTS = [["Ctrl+K", "Jump to anything (this list)"], ["Ctrl+Enter", "Start or stop the server"],
  ["Ctrl+H", "Home"], ["Ctrl+,", "Settings"], ["F1", "Help for the page you are on"], ["Esc", "Close the top panel"]];
const PAL = { items: [], sel: 0 };
function palItems() {
  const items = [];
  for (const b of $$(".nav .nav-item:not([hidden])")) {
    const page = b.dataset.page, group = b.closest(".nav-group") ? $(".nav-head span", b.closest(".nav-group")).textContent : "Page";
    items.push({ kind: group, label: $("span", b).textContent, sub: PAGES[page].sub, icon: $("svg", b).outerHTML, run: () => go(page) });
  }
  const set = (label, sub, sel) => items.push({ kind: "Setting", label, sub, run: () => setShow(sel) });
  set("Theme: light, dark, Glass or match Windows", "Settings › Appearance", '[data-name="set-theme"] button.on');
  if (S.settings.theme === "glass") set("Glass picture", "Settings › Appearance", "#set-backdrop button.on");
  set("Window size", "Settings › Appearance", "#set-window");
  set("Folder for new servers", "Settings › Servers", "#set-dir-change");
  set("CurseForge API key", "Settings › Downloads", "#set-cf");
  set("ngrok authtoken", "Settings › Downloads", "#set-ng");
  set("Windows notifications", "Settings › Appearance", "#set-notify");
  set("Keep running in the tray", "Settings › Appearance", "#set-tray");
  const act = (label, sub, run, when = true) => when && items.push({ kind: "Action", label, sub, run });
  act("Open the servers folder", S.settings.servers_dir || "", () => api("open_servers_dir"));
  act(`Switch to ${document.documentElement.dataset.theme === "dark" ? "light" : "dark"} theme`, "", () =>
    setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  act("Switch to Glass theme", "", () => setTheme("glass"), document.documentElement.dataset.theme !== "glass");
  act(`${$("#action").textContent} ${running() ? S.status.name : cur()?.name || ""}`.trim(), "Ctrl+Enter", barAction, !S.task);
  act("New server", "Pick a play style and get sensible settings", () => { go("servers"); wzOpen(true); });
  act("New server, set up myself", "Pick the engine and version yourself", () => { go("servers"); svForm(true); });
  act("Import a server folder", "Servers", () => { go("servers"); svImportFolder(); });
  act("Open the selected server's folder", cur()?.path || "", () => api("open_server_folder", S.current), !!cur());
  for (const h of HELP) items.push({ kind: "Help", label: `Help: ${h.title}`, sub: hpPlain(h.intro), run: () => hpOpen(h.id) });
  return items;
}
function palScore(q, text) {             // every typed letter in order; earlier and word-start matches score higher
  if (!q) return 1;
  text = text.toLowerCase();
  let at = 0, score = 0;
  for (const ch of q) {
    const i = text.indexOf(ch, at);
    if (i < 0) return 0;
    score += i === at ? 3 : (i === 0 || " ›·-_/".includes(text[i - 1])) ? 2 : 1;
    at = i + 1;
  }
  return score + (text.startsWith(q) ? 10 : 0);
}
function palRender() {
  const q = $("#pal-q").value.trim().toLowerCase();
  if (q === "?") {
    PAL.items = [];
    $("#pal-list").innerHTML = `<div class="pal-group">Keyboard shortcuts</div>` +
      SHORTCUTS.map(([k, d]) => `<div class="pal-row static"><span class="grow">${esc(d)}</span>${k.split("+").map(x => `<kbd>${esc(x)}</kbd>`).join("")}</div>`).join("");
    return;
  }
  // names first; descriptions count too, but less, and only whole words
  const inSub = it => q.length > 2 && new RegExp("\\b" + q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).test((it.sub || "").toLowerCase());
  PAL.items = palItems().filter(it => q || it.kind !== "Help").map(it => ({ ...it, score: palScore(q, it.label + " " + it.kind) || (inSub(it) ? 2 : 0) }))
    .filter(it => it.score > 0).sort((a, b) => q ? b.score - a.score : 0).slice(0, 40);
  PAL.sel = Math.min(PAL.sel, Math.max(0, PAL.items.length - 1));
  let group = "";
  $("#pal-list").innerHTML = PAL.items.map((it, i) => {
    const head = !q && it.kind !== group ? `<div class="pal-group">${esc((group = it.kind))}</div>` : "";
    return head + `<div class="pal-row ${i === PAL.sel ? "sel" : ""}" data-i="${i}">${it.icon || ""}<span class="grow ellipsis">${esc(it.label)}
      ${it.sub ? `<small class="muted">${esc(it.sub)}</small>` : ""}</span>${q ? `<span class="pal-kind">${esc(it.kind)}</span>` : ""}</div>`;
  }).join("") || `<div class="pal-empty muted">Nothing matches. Type ? for the shortcuts.</div>`;
  $(".pal-row.sel", $("#pal-list"))?.scrollIntoView({ block: "nearest" });
}
function openPalette() {
  $("#palette").hidden = false;
  $("#pal-q").value = ""; PAL.sel = 0; palRender(); $("#pal-q").focus();
}
function closePalette() { $("#palette").hidden = true; }
function palRun(i) {
  const it = PAL.items[i]; if (!it) return;
  closePalette(); it.run();
}
$("#pal-q").addEventListener("input", () => { PAL.sel = 0; palRender(); });
$("#pal-q").addEventListener("keydown", e => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    PAL.sel = (PAL.sel + (e.key === "ArrowDown" ? 1 : -1) + PAL.items.length) % Math.max(1, PAL.items.length);
    $$("#pal-list .pal-row[data-i]").forEach(r => r.classList.toggle("sel", +r.dataset.i === PAL.sel));
    $("#pal-list .pal-row.sel")?.scrollIntoView({ block: "nearest" });
  } else if (e.key === "Enter") { e.preventDefault(); palRun(PAL.sel); }
});
$("#pal-list").addEventListener("click", e => { const r = e.target.closest(".pal-row[data-i]"); if (r) palRun(+r.dataset.i); });
$("#palette").addEventListener("mousedown", e => { if (e.target === $("#palette")) closePalette(); });

document.addEventListener("keydown", e => {
  if (!$("#modal").hidden) return;                                   // the confirm box handles its own keys
  const ctrl = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (e.key === "Escape") return closePalette();
  if (ctrl && k === "k") { e.preventDefault(); return $("#palette").hidden ? openPalette() : closePalette(); }
  if (!$("#palette").hidden) return;
  if (ctrl && e.key === "Enter") { e.preventDefault(); return barAction(); }
  if (ctrl && e.key === "\\") { e.preventDefault(); return toggleInspector(); }
  if (ctrl && k === "h") { e.preventDefault(); return go("home"); }
  if (ctrl && e.key === ",") { e.preventDefault(); return go("settings"); }
  if (e.key === "F1") { e.preventDefault(); return helpFor(S.page); }
});

/* ================= Home ================= */
// A dashboard of the selected server: how it is doing, what needs a look, what happened lately, how friends join and
// the last backup. The pages follow as small shortcuts (the sidebar has them all too). Start and Stop live only in the
// server bar, so Home never has a second one.
const HOME = { id: null, at: 0, net: null, bk: null, tel: null, telAt: 0, act: null, upd: null };
function renderHome() {
  const hr = new Date().getHours();
  const c = running() ? S.servers.find(s => s.id === S.status.id) : cur();
  if (S.page === "home") {                              // a plain title; the greeting is the line under it
    $("#page-title").textContent = "Overview";
    $("#page-sub").innerHTML = `${hr < 5 ? "Working late" : hr < 12 ? "Good morning" : hr < 18 ? "Good afternoon" : "Good evening"}. ${c ? `Here is how ${esc(c.name)} is doing.` : "Let's set up a server."} <kbd>Ctrl</kbd><kbd>K</kbd> jumps anywhere.`;
  }
  hdLinks();
  $("#hd-pair").hidden = $("#home-join-card").hidden = $("#home-bk-card").hidden = !c;
  if (c && HOME.id !== c.id) {
    const lines = n => Array.from({ length: n }, (_, i) => `<i class="hd-skel line" style="width:${[90, 60, 75][i % 3]}%"></i>`).join("");
    setHtml($("#home-join"), lines(3)); setHtml($("#home-bk"), lines(2)); setHtml($("#hd-warn"), lines(3)); setHtml($("#hd-activity"), lines(3));
  }
  if (!c) {
    setHtml($("#hd-overview"), `<div class="hd-empty"><h2>Set up your first server</h2>
      <p class="muted">Make one in a few steps, or bring in a server folder you already have. CraftKit downloads what it needs.</p>
      <div class="row gap-s"><button class="btn primary" data-do="new">New server</button><button class="btn" data-do="import">Import a folder…</button></div></div>`);
    return;
  }
  hdOverview(c);
  homeExtras(c);
}
function hdOverview(c) {
  const st = S.status, live = running() && st.id === c.id, t = live ? HOME.tel : null;
  const state = live ? st.state : st.id === c.id && st.state === "crashed" ? "crashed" : "stopped";
  const badge = { running: ["ok", "Running"], starting: ["warn", "Starting"], stopping: ["warn", "Stopping"], crashed: ["bad", "Crashed"], stopped: ["", "Stopped"] }[state] || ["", state];
  const dash = "—", secs = live && st.since ? Date.now() / 1000 - st.since : 0;
  const up = !secs ? dash : secs < 60 ? "<1 min" : secs < 3600 ? `${Math.floor(secs / 60)} min` : `${Math.floor(secs / 3600)} h ${Math.floor(secs % 3600 / 60)} min`;
  const gb = mb => (mb / 1024).toFixed(1).replace(/\.0$/, "");
  const wait = live && !t, skel = '<i class="hd-skel" aria-label="Loading"></i>';   // numbers not in yet: a placeholder
  const tps = t?.tps != null ? t.tps.toFixed(1) : wait ? skel : dash;
  const tiles = [
    ["Players online", live ? String(st.players.length) : dash, live && st.players.length ? '<button class="hd-more" data-go="players">View players</button>' : live ? "Nobody yet" : ""],
    ["Up for", up, ""],
    ["Tick speed", tps, t?.tps != null ? (t.tps >= 19.5 ? "Smooth" : t.tps >= 15 ? "A little behind" : "Struggling") : live && t ? "No reading yet" : ""],
    ["Memory", t?.ram_mb ? `${gb(t.ram_mb)} GB` : wait ? skel : dash, `of ${gb(t?.ram_max_mb || c.ram_max || 0)} GB allowed`],
  ];
  setHtml($("#hd-overview"), `<div class="hd-head">
      <div class="grow"><div class="hd-name ellipsis">${esc(c.name)}</div><div class="muted hd-kind">${esc(kindOf(c))}</div></div>
      <span class="badge-s ${badge[0]}">${badge[1]}</span>
      <div class="row gap-s"><button class="btn sm" data-go="console">Console</button><button class="btn sm" data-go="servers">Server settings</button></div></div>
    <div class="hd-metrics">${tiles.map(([k, v, sub]) => `<div class="hd-metric"><span class="muted">${k}</span><b>${v === skel ? v : esc(v)}</b><small class="muted">${sub.startsWith("<button") ? sub : esc(sub) || "&nbsp;"}</small></div>`).join("")}</div>
    ${live ? "" : `<p class="muted hd-note">${state === "crashed" ? "It stopped by itself. The Console says why." : "Stopped. Press Start to bring it online; numbers appear while it runs."}</p>`}`);
}
// Join options, the last backup, the numbers, warnings and recent activity: fetched again when the server changes,
// or after half a minute (the numbers every ten seconds while it runs).
async function homeExtras(c) {
  const fresh = HOME.id !== c.id || Date.now() - HOME.at > 30000, live = running() && S.status.id === c.id;
  const telFresh = live && Date.now() - HOME.telAt > 10000;
  if (HOME.id !== c.id) Object.assign(HOME, { tel: null, act: null });
  const asks = [];
  if (fresh) {
    HOME.id = c.id; HOME.at = Date.now();
    asks.push(Promise.all([api("network_status", c.id, false), api("backups_list", c.id), api("history_search", c.id, "", "", "", 0)]).then(([net, bk, act]) => {
      if (HOME.id !== c.id) return;
      HOME.net = net.error ? null : net; HOME.bk = bk.error ? null : bk; HOME.act = act.error ? null : act;
    }));
  }
  if (telFresh) { HOME.telAt = Date.now(); asks.push(api("telemetry_get").then(t => { HOME.tel = t.error ? null : t; })); }
  if (!live) HOME.tel = null;
  if (asks.length) { await Promise.all(asks); if (HOME.id !== c.id || S.page !== "home") return; hdOverview(c); }
  const d = HOME.net, b = HOME.bk;
  let tested = null;
  if (d) {
    const port = d.port === 25565 ? "" : ":" + d.port, t = Object.values(d.tunnels).find(x => x.address);
    tested = CN.test && d.public_ip && CN.test.addr === d.public_ip + port ? CN.test : null;
    setHtml($("#home-join"), `<div class="hj-row"><span class="grow"><b>Home network</b><small class="muted">Same Wi-Fi or router as this PC</small></span>
        <code>${esc(d.lan_ip + port)}</code><button class="icon-btn" data-copy="${esc(d.lan_ip + port)}" title="Copy">${icon.copy}</button></div>
      <div class="hj-row"><span class="grow"><b>Outside your home</b><small class="muted">${t ? `Through ${t.kind === "playit" ? "playit.gg" : "ngrok"}` : tested?.online ? "Checked from outside" : tested ? "A test from outside got no answer" : "Not checked yet"}</small></span>
        ${t ? `<code>${esc(t.address)}</code><button class="icon-btn" data-copy="${esc(t.address)}" title="Copy">${icon.copy}</button>`
          : tested?.online ? `<code>${esc(tested.addr)}</code><button class="icon-btn" data-copy="${esc(tested.addr)}" title="Copy">${icon.copy}</button>`
          : `<button class="btn sm" data-go="connect">Set up</button>`}</div>`);
  }
  if (b) {
    const last = b.items[0], every = { 30: "every 30 minutes", 60: "every hour", 180: "every 3 hours", 360: "every 6 hours", 720: "every 12 hours", 1440: "once a day" }[b.every];
    setHtml($("#home-bk"), last ? `<div class="hj-row"><span class="grow"><b>Last backup</b><small class="muted">${esc(fmtWhen(last.when))} · ${esc(fmtSize(last.size))}</small></span></div>
        <p class="muted home-note">${every ? `Automatic backups run ${every} while the server is running.` : "Automatic backups are off."}</p>
        <div class="row gap-s home-acts"><button class="btn sm" data-do="backup">Back up now</button></div>`
      : `<p class="muted home-note">No backups yet. A backup is a zipped copy of the worlds you can go back to.</p>
        <div class="row gap-s home-acts"><button class="btn primary sm" data-do="backup">Create first backup</button></div>`);
  }
  // what needs a look, worst first; each with the page that deals with it
  const w = [], st = S.status;
  if (st.id === c.id && st.state === "crashed") w.push(["bad", `Stopped unexpectedly (exit code ${st.exit_code})`, "The Console says what went wrong.", "console", "Console"]);
  for (const a of (live && HOME.tel?.alerts) || []) w.push(["bad", a.title, a.text, "perf", "Performance"]);
  if (tested && !tested.online) w.push(["warn", "Friends outside can't reach the server", "A test from outside got no answer.", "connect", "Connect"]);
  if (b) {                                              // one row for backups, whatever is wrong with them
    const none = !b.items.length, old = !none && Date.now() / 1000 - b.items[0].when > 7 * 86400;
    const head = none ? "No backups yet" : old ? "Last backup over a week ago" : "Automatic backups are off";
    const sub = [none || old ? "" : "", b.every ? "" : none || old ? "Automatic backups are off too." : "The world isn't saved while it runs."].join("") || fmtWhen(b.items[0].when);
    if (none || old || !b.every) w.push([none || old ? "warn" : "", head, sub, "backups", "Set up"]);
  }
  if (PR.pendingFor === c.id && PR.pending.size) w.push(["warn", `${plural(PR.pending.size, "setting")} wait for a restart`, [...PR.pending.keys()].slice(0, 3).map(prLabel).join(", ") + (PR.pending.size > 3 ? " …" : ""), "props", "Review"]);
  if (SV.updates[c.id]) w.push(["", `A newer ${ENGINE[c.engine] || "server"} build is out`, `Build ${SV.updates[c.id]} for Minecraft ${c.mc}.`, "servers", "Servers"]);
  const u = HOME.upd && HOME.upd.server === c.id ? HOME.upd : null;
  if (u?.content) w.push(["", `${plural(u.content, "update")} for mods and plugins`, "Newer versions are waiting.", "content", "Mods & Plugins"]);
  if (u?.datapacks) w.push(["", `${plural(u.datapacks, "datapack update")}`, "Newer versions are waiting.", "datapacks", "Datapacks"]);
  setHtml($("#hd-warn"), w.length ? w.slice(0, 5).map(([lv, head, sub, page, label]) => `<div class="hd-row">
      <span class="hd-dot ${lv}"></span><span class="grow"><b>${esc(head)}</b><small class="muted">${esc(sub)}</small></span>
      <button class="btn ghost sm" data-go="${page}">${esc(label)}</button></div>`).join("")
    : `<div class="hd-row"><span class="hd-dot ok"></span><span class="grow"><b>Nothing needs your attention</b><small class="muted">Backups, updates and alerts are all in order.</small></span></div>`);
  // the latest joins, leaves and chat from the server's logs
  const ev = HOME.act?.events || [];
  setHtml($("#hd-activity"), HOME.act?.need_scan ? `<p class="muted home-note">The older logs haven't been read yet. Open History to read them once.</p>`
    : !ev.length ? `<p class="muted home-note">Nothing yet. Joins, leaves and chat show up here once players have been on.</p>`
    : ev.slice(0, 6).map(e => `<div class="hd-row hd-act"><span class="hd-when muted">${esc(hdAgo(e.t))}</span>
        <span class="grow ellipsis">${e.kind === "chat" ? `<b>${esc(e.player)}</b> <span class="muted">${esc(e.text)}</span>` : `<b>${esc(e.player)}</b> <span class="muted">${e.kind === "join" ? "joined" : "left"}</span>`}</span></div>`).join(""));
}
// Frequently used pages first (counted on this PC); All pages opens the full list, straight from the sidebar.
const HD_DEFAULT = ["console", "players", "props", "content", "connect", "backups", "worlds", "perf"];
function hdVisit(page) { try { const v = JSON.parse(localStorage.getItem("ck-visits") || "{}"); v[page] = (v[page] || 0) + 1; localStorage.setItem("ck-visits", JSON.stringify(v)); } catch { /* private mode */ } }
function hdLinks() {
  let v = {}; try { v = JSON.parse(localStorage.getItem("ck-visits") || "{}"); } catch { /* none */ }
  const items = $$(".nav .nav-item:not([hidden])").filter(b => b.dataset.page !== "home"), byPage = Object.fromEntries(items.map(b => [b.dataset.page, b]));
  const used = Object.keys(v).filter(p => byPage[p]).sort((a, b) => v[b] - v[a]);
  const top = (used.length >= 4 ? used : [...used, ...HD_DEFAULT.filter(p => !used.includes(p))]).filter(p => byPage[p]).slice(0, 8);
  const all = $("#home-tools").classList.contains("all");
  const link = b => { const g = b.closest(".nav-group")?.dataset.group;
    return `<button class="hd-link" data-page="${b.dataset.page}"${g ? ` data-group="${g}"` : ""} title="${esc(PAGES[b.dataset.page]?.sub || "")}">
      <span class="ht-icon">${$("svg", b).outerHTML}</span><span>${$("span", b).innerHTML}</span></button>`; };
  $(".hd-links-head").textContent = all ? "All pages" : used.length >= 4 ? "Frequently used" : "Jump to";
  $("#hd-all").textContent = all ? "Show fewer" : "All pages";
  setHtml($("#home-tools"), (all ? items : top.map(p => byPage[p])).map(link).join(""));
}
$("#hd-all").addEventListener("click", () => { $("#home-tools").classList.toggle("all"); hdLinks(); });
const hdAgo = t => { const s = Date.now() / 1000 - t; return s < 60 ? "just now" : s < 3600 ? `${Math.floor(s / 60)} min ago` : s < 86400 ? `${Math.floor(s / 3600)} h ago` : `${Math.floor(s / 86400)} d ago`; };
setInterval(() => { if (S.page === "home" && running() && !document.hidden) renderHome(); }, 10000);
$("#page-home").addEventListener("click", async e => {
  const cp = e.target.closest("[data-copy]"); if (cp) return copyText(cp.dataset.copy, "Address copied");
  const l = e.target.closest(".hd-link"); if (l) return go(l.dataset.page);
  const g = e.target.closest("[data-go]"); if (g) return go(g.dataset.go);
  const b = e.target.closest("[data-do]"); if (!b) return;
  if (b.dataset.do === "new") { go("servers"); wzOpen(true); }
  else if (b.dataset.do === "import") { go("servers"); svImportFolder(); }
  else if (b.dataset.do === "backup") { const r = await api("backup_now", HOME.id); if (r.error) toast("Couldn't back up", r.error, "err"); else { HOME.at = 0; pollSoon(); } }
});

/* ================= Settings ================= */
// The sections are tabs: the list beside them (built from the section headings) shows one at a time.
// Connect and Automation work the same way. tabs() returns the function that shows section i.
function tabs(nav, cards) {
  const show = i => {
    cards.forEach((c, n) => { c.hidden = n !== i; });
    $$("button", nav).forEach((b, n) => b.classList.toggle("on", n === i));
  };
  nav.innerHTML = cards.map((c, i) => `<button data-i="${i}">${esc(c.dataset.tab || $("h2", c).firstChild.textContent.trim())}</button>`).join("");
  nav.addEventListener("click", e => {
    const b = e.target.closest("[data-i]");
    if (b) { show(+b.dataset.i); $(".pages").scrollTop = 0; }
  });
  show(0);
  return show;
}
const setCards = $$("#page-settings .card"), setTab = tabs($("#set-nav"), setCards);
const cnCards = $$("#page-connect .card"), cnTab = tabs($("#cn-nav"), cnCards);
const auCards = $$("#page-automation .card"), auTab = tabs($("#au-nav"), auCards);
// open Settings on the tab that holds a control, and put the cursor there
function setShow(sel) {
  const el = $(sel);
  go("settings");
  setTab(setCards.indexOf(el.closest(".card")));
  el.focus();
}
function renderSettings() {
  const st = S.settings;
  markSeg("set-theme", st.theme);
  applyBackdrop(st.backdrop);
  $("#set-notify").checked = st.notify;
  $("#set-tray").checked = st.tray && st.has_tray; $("#set-tray").disabled = !st.has_tray;
  $("#set-tray-note").textContent = st.has_tray ? "Closing the window hides CraftKit next to the clock instead of quitting; the tray icon opens or quits it. While a server runs it stays there either way."
    : "The tray icon isn't available here, so closing the window quits CraftKit.";
  $("#set-dir").textContent = st.servers_dir; $("#set-dir").title = st.servers_dir;
  $("#set-dir-reset").hidden = st.servers_dir === st.default_servers_dir;
  $("#set-cf-note").textContent = st.has_curseforge_key ? "A key is saved, so CurseForge search and modpacks are on. Paste a new one to replace it."
    : "Needed to search and install from CurseForge. It is free: sign in at console.curseforge.com, create a key, and paste it here.";
  $("#set-cf-clear").hidden = !st.has_curseforge_key;
  $("#set-ng-note").textContent = st.has_ngrok_token ? "A token is saved. Paste a new one to replace it." : "Needed for the ngrok tunnel on the Connect page. You get it from your ngrok dashboard.";
  $("#set-ng-clear").hidden = !st.has_ngrok_token;
  $("#set-version").textContent = st.version;
  $("#set-app-folder").textContent = st.app_folder; $("#set-app-folder").title = st.app_folder;
  renderWindowSetting();
}
/* ----- window size ----- */
const WIN_LABEL = { remember: "Remember the last size", compact: "Compact", standard: "Standard", large: "Large", xl: "Extra large", maximized: "Maximized (fill the screen)", custom: "Custom…" };
function renderWindowSetting() {
  const st = S.settings, [sw, sh] = st.screen, [minW, minH] = st.window_min, maxH = sh - 48;
  const fit = ([w, h]) => [Math.max(minW, Math.min(w, sw)), Math.max(minH, Math.min(h, maxH))];
  $("#set-window").innerHTML = Object.entries(WIN_LABEL).map(([k, label]) => {
    let text = label;
    if (st.window_presets[k]) {
      const [w, h] = st.window_presets[k], [fw, fh] = fit([w, h]);
      text += ` · ${w} × ${h}` + (fw !== w || fh !== h ? ` (fits as ${fw} × ${fh})` : "");
    }
    return `<option value="${k}">${esc(text)}</option>`;
  }).join("");
  $("#set-window").value = st.window;
  const now = st.window_now ? `Now ${st.window_now[0]} × ${st.window_now[1]}. ` : "";
  $("#set-window-note").textContent = `${now}Your screen is ${sw} × ${sh}. Changes apply right away.`;
  $("#set-window-custom-row").hidden = st.window !== "custom";
  $("#set-win-w").value = st.window_size[0]; $("#set-win-h").value = st.window_size[1];
  $("#set-win-w").min = minW; $("#set-win-w").max = sw; $("#set-win-h").min = minH; $("#set-win-h").max = maxH;
  $("#set-window-limits").textContent = `Width ${minW}–${sw}, height ${minH}–${maxH} (Windows' scaled pixels).`;
}
async function applyWindow(changes, msg) {
  await api("set_settings", changes);
  const r = await api("apply_window");
  S.settings = await api("get_settings");
  renderWindowSetting();
  if (r.error) return toast("Couldn't resize the window", r.error, "err");
  toast(msg, r.applied && !r.maximized ? `${r.width} × ${r.height}` : r.applied ? "" : "It will be used the next time CraftKit opens.", "info", null, 2500);
}
$("#set-window").addEventListener("change", () => {
  const v = $("#set-window").value;
  if (v === "custom") { $("#set-window-custom-row").hidden = false; $("#set-win-w").focus(); return; }
  applyWindow({ window: v }, v === "remember" ? "CraftKit will open at the size you leave it" : `Window size: ${WIN_LABEL[v]}`);
});
$("#set-win-apply").addEventListener("click", () => {
  const w = Math.round(+$("#set-win-w").value), h = Math.round(+$("#set-win-h").value);
  if (!w || !h) return toast("Type a width and a height", "For example 1280 × 800.", "info", null, 3000);
  applyWindow({ window: "custom", window_size: [w, h] }, "Window size: custom");
});
["#set-win-w", "#set-win-h"].forEach(s => $(s).addEventListener("keydown", e => e.key === "Enter" && $("#set-win-apply").click()));
async function saveSetting(changes, msg = "Saved") {
  await api("set_settings", changes);
  S.settings = await api("get_settings");
  toast(msg, "", "info", null, 1800);
}
$("#set-dir-change").addEventListener("click", async () => {
  const f = await api("choose_servers_dir");
  if (f) { S.settings = await api("get_settings"); renderSettings(); }
});
$("#set-dir-open").addEventListener("click", () => api("open_servers_dir"));
$("#set-dir-reset").addEventListener("click", async () => {
  await saveSetting({ servers_dir: S.settings.default_servers_dir }, "New servers will go in the default folder");
  renderSettings();
});
$("#set-app-open").addEventListener("click", () => api("open_app_folder"));
$("#set-export").addEventListener("click", async () => {
  const secrets = $("#set-exp-secrets").checked;
  if (secrets && !await confirmBox("Include the secrets?", "The zip will hold your CurseForge key, ngrok and DuckDNS tokens, the REST API token, the phone remote's access code and your webhook links, readable by anyone who opens it. Keep it somewhere private.", "Include them", true)) return;
  const r = await api("settings_export", secrets);
  if (r.cancelled) return;
  if (r.error) return toast("Couldn't export", r.error, "err");
  toast("Settings exported", `${r.exported} · ${plural(r.servers, "server")} in the list${r.secrets ? " · with secrets" : " · without keys and tokens"}`, "ok",
    { label: "Show", fn: () => api("open_folder", r.exported.replace(/[\\/][^\\/]*$/, "")) }, 9000);
});
$("#set-import").addEventListener("click", async () => {
  if (!await confirmBox("Import settings?", "The settings in the zip replace the ones here, except this PC's own folders and window size. Its servers are added to the list where their folders exist on this PC. The phone remote, REST API and stable address come back switched off.", "Choose the zip…")) return;
  settingsImported(await api("settings_import"));
});
async function settingsImported(r) {
  if (r.cancelled) return;
  if (r.error) return toast("Couldn't import", r.error, "err", null, 9000);
  S.settings = await api("get_settings");
  applyTheme(S.settings.theme); renderSettings();
  await refreshServers();
  toast("Settings imported", `${r.added.length ? `${plural(r.added.length, "server")} added: ${r.added.join(", ")}.` : "No servers were added."} The settings from before are in ${r.kept_copy}.`, "ok", null, 12000);
  if (r.missing.length) toast(`${plural(r.missing.length, "server")} left out`, `Their folders aren't on this PC: ${r.missing.join(" · ")}. Copy a server's folder over (or import its zip on the Servers page), then import again.`, "info", null, 25000);
}
$("#set-notify").addEventListener("change", e => saveSetting({ notify: e.target.checked }, e.target.checked ? "Windows notifications are on" : "Windows notifications are off"));
$("#set-tray").addEventListener("change", e => saveSetting({ tray: e.target.checked }, e.target.checked ? "Closing the window now hides CraftKit in the tray" : "Closing the window quits CraftKit, unless a server is running"));
$("#set-cf-save").addEventListener("click", async () => {
  const key = $("#set-cf").value.trim(); if (!key) return $("#set-cf").focus();
  await saveSetting({ curseforge_key: key }, "CurseForge key saved");
  $("#set-cf").value = ""; renderSettings();
});
$("#set-cf-clear").addEventListener("click", async () => { await saveSetting({ curseforge_key: "" }, "CurseForge key removed"); renderSettings(); });
$("#set-ng-save").addEventListener("click", async () => {
  const token = $("#set-ng").value.trim(); if (!token) return $("#set-ng").focus();
  await saveSetting({ ngrok_token: token }, "ngrok token saved");
  $("#set-ng").value = ""; renderSettings();
});
$("#set-ng-clear").addEventListener("click", async () => { await saveSetting({ ngrok_token: "" }, "ngrok token removed"); renderSettings(); });

/* ================= Server bar ================= */
const ENGINE = { vanilla: "Vanilla", paper: "Paper", fabric: "Fabric", forge: "Forge", neoforge: "NeoForge" };
const cur = () => S.servers.find(s => s.id === S.current) || null;
const running = () => ["starting", "running", "stopping"].includes(S.status.state);
const fmtRam = mb => `${+(mb / 1024).toFixed(1)} GB`;
const fmtUp = s => s < 60 ? "under a minute" : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.floor(s % 3600 / 60)} min`;
const kindOf = s => `${ENGINE[s.engine] || "Server"}${s.mc ? " " + s.mc : ""}`;

function updateBar() {
  const a = $("#action"), st = S.status, c = cur();
  let text, cls = "", label = "Start", danger = false;
  if (S.task) { text = S.taskText || S.task; cls = "busy"; }
  else if (running()) {
    const n = st.players.length;
    text = st.state === "starting" ? `${st.name} is starting…`
      : st.state === "stopping" ? `${st.name} is saving and stopping…`
      : `${st.name} is running · ${n} player${n === 1 ? "" : "s"} · up ${fmtUp(Date.now() / 1000 - st.since)}`;
    cls = st.state === "running" ? "run" : "busy";
  } else if (!c) text = "No server yet";
  else if (st.state === "crashed" && st.id === c.id) { text = `${c.name} stopped unexpectedly (exit code ${st.exit_code})`; cls = "bad"; }
  else text = `${c.name} · ${kindOf(c)} · stopped`;
  // in the sidebar the switcher above already names the server: say only what it is doing
  if (flat() && !S.task) text = running() ? (st.state === "starting" ? "Starting…" : st.state === "stopping" ? "Saving and stopping…"
      : `Running · ${plural(st.players.length, "player")} · up ${fmtUp(Date.now() / 1000 - st.since)}`)
    : !c ? "Create or import a server to start." : st.state === "crashed" && st.id === c.id ? `Stopped unexpectedly (exit code ${st.exit_code})` : "Stopped";
  if (running()) { label = st.state === "stopping" ? "Force stop" : "Stop"; danger = true; }
  else if (!c) label = "New server";
  const now = "status-text ellipsis " + cls;            // the dot stays put (it is animated), only the words change
  if (statusEl.className !== now) { statusEl.className = now; if (!calm.matches) fadeIn(statusMsg); }
  if (statusMsg.textContent !== text) statusMsg.textContent = text;
  a.textContent = label;
  a.disabled = !!S.task;
  a.classList.toggle("stop", danger);                   // red words on an outline: there, but not the loudest thing on the page
  a.classList.toggle("primary", !danger);
  $("#task-cancel").hidden = !S.task;
  $("#run-dot").hidden = !running();
  srvRender();
}
setInterval(() => { if (S.status.state === "running" && !S.task) updateBar(); }, 30000);

async function barAction() {
  if (S.task) return;
  if (S.status.state === "stopping") {
    if (await confirmBox("Force the server to stop?", "It is still saving. Ending it now can lose the last few minutes of the world.", "Force stop", true)) api("kill_server");
    return;
  }
  if (running()) {
    const on = S.status.players;                       // nobody is cut off by surprise: name the server and who is on it
    if (S.status.state === "running" && on.length && !await confirmBox(`Stop ${S.status.name}?`,
      `${plural(on.length, "player")} ${on.length === 1 ? "is" : "are"} online and will be disconnected: ${on.slice(0, 6).join(", ")}${on.length > 6 ? ` and ${on.length - 6} more` : ""}. The world is saved first.`, "Stop server", true)) return;
    api("stop_server"); return pollSoon();
  }
  const c = cur();
  if (!c) { go("servers"); return wzOpen(true); }
  startServer(c.id);
}
async function startServer(id, force = false) {
  const r = await api("start_server", id, force);
  if (r.problems) {
    const names = [...new Set(r.problems.map(p => p.name))];
    if (!await confirmBox(`${plural(names.length, r.kind)} won't work on this server`, "The server will probably start without them, or stop with an error. You can fix them on the Mods & Plugins page.", "Start anyway", false,
      r.problems.slice(0, 8).map(p => `<div><b>${esc(p.name)}</b> · ${esc(p.text)}</div>`).join("") + (r.problems.length > 8 ? `<div>and ${r.problems.length - 8} more</div>` : ""))) return;
    return startServer(id, true);
  }
  if (r.need_eula) {
    const asked = confirmBox("Minecraft's EULA", "To run a Minecraft server you have to agree to Mojang's End User Licence Agreement. Pressing I agree records your agreement in this server's eula.txt.", "I agree", false,
      `<button class="btn sm" id="eula-open">Read the EULA</button>`);
    $("#eula-open").onclick = () => api("open_url", "https://aka.ms/MinecraftEULA");
    if (!await asked) return;
    const ok = await api("accept_eula", id);
    if (ok.error) return toast("Couldn't write eula.txt", ok.error, "err");
    return startServer(id, force);
  }
  if (r.error) return toast("Couldn't start", r.error, "err");
  pollSoon();
}
$("#action").addEventListener("click", barAction);
$("#task-cancel").addEventListener("click", () => api("cancel_task"));

function onTask(e) {
  if (e.state === "start") { S.task = e.label; S.taskText = e.label + "…"; setProgress(null); }
  else if (e.state === "log") S.taskText = e.text;
  else if (e.state === "progress") return setProgress(e.total ? e.done / e.total : null);
  else {
    S.task = null; endProgress(e.state !== "error" && e.state !== "cancelled");
    if (e.state === "error") toast("That didn't work", e.text, "err", null, 10000);
    else if (e.state === "cancelled") toast("Cancelled", e.label, "info", null, 3000);
    else if (e.result?.analysis) trimAnalysed(e.result);
    else if (e.result?.trimmed) { toast(`Trimmed ${e.result.world}`, `${e.result.trimmed.chunks.toLocaleString()} chunks removed, ${fmtSize(e.result.trimmed.bytes)} freed. The backup from before is on the Backups page.`, "ok", null, 9000);
      $("#wd-tr-run").hidden = true; $("#wd-tr-result").textContent = ""; if (S.page === "worlds") wdOpen(); }
    else if (e.result?.tunnel) { if (S.page === "connect") cnOpen(); }
    else if (e.result?.challenge) { toast("Challenge added", `${e.result.fetched} was downloaded with it. It fetches one more plugin itself, PacketEvents, the first time the server starts.`, "ok", null, 9000); if (S.page === "challenges") chOpen(); }
    else if (e.result?.remote_tunnel) { if (S.page === "automation") auOpen(); }
    else if (e.result?.pack_updated) {
      const u = e.result.pack_updated;
      toast("Modpack updated", `${u.name} ${u.was} → ${u.version} · ${plural(u.written, "file")} added or replaced, ${u.removed} removed. The worlds were backed up first.`, "ok", { label: "Start", fn: () => startServer(S.current) }, 10000);
      if (u.kept.length) toast(`${plural(u.kept.length, "file")} kept as you have them`, `The new version changes them too, and so did you or the server: ${u.kept.slice(0, 6).join(", ")}${u.kept.length > 6 ? " and more" : ""}.`, "info", null, 20000);
      if (u.manual.length) toast(`${plural(u.manual.length, "mod")} must be added by hand`, u.manual.map(m => m.title).join(", ") + ". Their authors only allow downloads from CurseForge itself; put the files in the server's mods folder.", "info",
        { label: "Open page", fn: () => api("open_url", u.manual[0].url) }, 20000);
      updatesLook(true); if (S.page === "packs") pkMine(true);
    }
    else if (e.result && "history" in e.result) { toast(e.result.history ? `${plural(e.result.history, "log file")} read` : "The logs were already read", "", "ok", null, 3000); if (S.page === "history") hsOpen(); }
    else if (e.result?.imported) { toast("World imported", `${e.result.title} is in this server's folder as ${e.result.imported}. Use Make active to load it the next time the server starts.`, "ok", S.page === "worlds" ? null : { label: "Worlds", fn: () => go("worlds") }, 9000);
      WD.sel = e.result.imported; if (S.page === "worlds") wdOpen(); }
    else if (e.result?.content) { contentDone(e.result); if (S.page === "worlds") wdOpen(); if (S.page === "map") mpOpen(); }
    else if (e.result?.backup) { HOME.at = 0; if (S.page === "home") renderHome(); if (e.result.copy_error) toast("The backup was made, but its second copy wasn't", e.result.copy_error, "err", null, 10000);
      toast("Backup made", e.result.backup, "ok", S.page === "backups" ? null : { label: "Backups", fn: () => go("backups") }); if (S.page === "backups") bkOpen(); }
    else if (e.result?.restored) { toast("World restored", `${e.result.worlds.join(", ")} · the previous state was backed up first.`, "ok", null, 7000); if (S.page === "backups") bkOpen(); if (S.page === "worlds") wdOpen(); }
    else if (e.result?.exported) toast("Server exported", e.result.exported, "ok", { label: "Show", fn: () => api("open_folder", e.result.exported.replace(/[\\/][^\\/]*$/, "")) }, 9000);
    else if (e.result?.client) {
      toast(`${e.result.client.name} is ready`, "Open the Minecraft Launcher, pick it in the list next to Play, and press Play.", "ok",
        { label: "Open mods folder", fn: () => api("open_folder", e.result.client.mods) }, 12000);
      if (S.page === "client") clOpen();
    }
    else if (e.result?.server && !e.result.started) {
      if (e.result.manual?.length) toast(`${plural(e.result.manual.length, "mod")} must be added by hand`, e.result.manual.map(m => m.title).join(", ") + ". Their authors only allow downloads from CurseForge itself; put the files in the server's mods folder.", "info",
        { label: "Open page", fn: () => api("open_url", e.result.manual[0].url) }, 20000);
      if (e.result.left_out?.length) toast(`${plural(e.result.left_out.length, "plugin")} couldn't be added`, e.result.left_out.join(" · ") + ". Look for them on the Mods & Plugins page.", "info", null, 15000);
      if (e.result.updated) delete SV.updates[e.result.server.id];
      toast(e.result.updated ? "Server updated" : e.result.backup ? "Engine switched" : e.result.copied ? "Copy ready" : "Server ready", `${e.result.server.name} · ${kindOf(e.result.server)}`
        + (e.result.backup ? " · worlds backed up first" : ""), "ok", { label: "Start", fn: () => startServer(e.result.server.id) }, 8000);
    }
    refreshServers();
  }
  updateBar();
}
function onState(e) {
  const before = S.status;
  S.status = e;
  if (e.state === "starting" && e.since !== CO.since) { coReset(); CO.since = e.since; }
  // running isn't reachable: say who can join for certain, and where the rest is shown
  if (before.state === "starting" && e.state === "running") toast(`${e.name} is running`, "Players on this PC and your home network can join. Connect shows whether friends elsewhere can.", "ok",
    S.page === "connect" ? null : { label: "Join options", fn: () => go("connect") }, 8000);
  if (e.state === "crashed") coCrash(e.id);
  if (e.state === "starting") { $("#co-crash").hidden = true; if (PR.pendingFor === e.id) PR.pending.clear(); if (PR.restartFor === e.id) PR.restartFor = null; }
  if (PR.restartFor === e.id && e.state === "crashed") PR.restartFor = null;
  else if (PR.restartFor === e.id && e.state === "stopped") setTimeout(() => startServer(e.id), 300);   // Restart server: stopped, start again
  if (S.page === "props") prPend();
  if (e.state === "crashed") toast(`${e.name} stopped unexpectedly`, `Exit code ${e.exit_code}. The console shows why.`, "err", S.page === "console" ? null : { label: "Console", fn: () => go("console") }, 12000);
  if (e.state === "stopped" && before.state === "stopping") toast(`${e.name} ${e.killed ? "was ended" : "stopped"}`, e.killed ? "It didn't get to finish saving." : "The world was saved.", "info", null, 3500);
  updateBar();
  if (before.state !== e.state) svRender();
  if (S.page === "players") plOpen();                  // someone joined or left, or the server went up or down
  if (S.page === "props" && before.state !== e.state) prOpen();
  if (before.state !== e.state && ["worlds", "backups", "content", "datapacks", "challenges", "connect", "map", "tuning", "configs"].includes(S.page)) go(S.page, true);
  if (S.page === "perf") pfTick();
  if (S.page === "home") renderHome();
}

/* ================= Servers ================= */
const SV = { versions: {}, shown: "", updates: {} };
async function svUpdates() { SV.updates = await api("updates_check"); svRender(); }
const SV_HINT = { vanilla: "Mojang's own server. No plugins or mods.", paper: "Fast, and runs plugins. The usual choice.",
  fabric: "Runs Fabric mods.", forge: "Runs Forge mods. Installing takes a few minutes.",
  neoforge: "Runs NeoForge mods (most newer modpacks). Installing takes a few minutes." };

async function refreshServers() {
  const r = await api("list_servers");
  S.servers = r.servers; S.status = r.status; S.ramTotal = r.ram_total; S.task = r.task;
  S.current = r.servers.some(s => s.id === r.current) ? r.current : (r.servers[0]?.id || null);
  svRender(); updateBar();
  if (S.page === "home") renderHome();
  if (UPD.for !== S.current) { updatesShow(null); updatesLook(); }
}
async function svVersions(engine, snap) {
  const key = engine + (snap ? "+" : "");
  if (!SV.versions[key]) {
    const r = await api("engine_versions", engine, snap);
    if (r.error) { toast("Couldn't load the version list", r.error, "err"); return []; }
    SV.versions[key] = r.versions;
  }
  return SV.versions[key];
}
// fill a version <select>; want: the version to keep chosen when the list has it
async function svFill(sel, engine, snap, want) {
  const tok = sel._tok = (sel._tok || 0) + 1;
  sel.disabled = true; sel.innerHTML = "<option>Loading…</option>";
  const list = await svVersions(engine, snap);
  if (sel._tok !== tok) return;
  sel.innerHTML = list.map(v => `<option>${esc(v)}</option>`).join("") || "<option value=''>None available</option>";
  if (want && list.includes(want)) sel.value = want;
  sel.disabled = !list.length;
}
function svRender() {
  $("#sv-count").textContent = S.servers.length ? `· ${S.servers.length}` : "";
  $("#sv-empty").hidden = S.servers.length > 0 || !$("#sv-form").hidden || !$("#sv-wiz").hidden;
  setHtml($("#sv-list"), S.servers.map(s => {
    const live = running() && S.status.id === s.id;
    return `<div class="up-row sv-row ${s.id === S.current ? "sel" : ""}" data-id="${s.id}"><span class="sv-pick"></span>
      <span class="grow"><span class="t ellipsis">${esc(s.name)}</span><small class="muted ellipsis path" title="${esc(s.path)}">${esc(s.path)}</small></span>
      ${live ? `<span class="badge-s ${S.status.state === "running" ? "ok" : "warn"}">${S.status.state === "running" ? "Running" : S.status.state === "starting" ? "Starting" : "Stopping"}</span>` : ""}
      ${SV.updates[s.id] ? `<span class="badge-s info" title="Build ${esc(SV.updates[s.id])} is out; this server has ${esc(s.build)}">Update</span>` : ""}
      <span class="badge-s">${esc(kindOf(s))}</span><span class="badge-s">${fmtRam(s.ram_max)}</span></div>`;
  }).join(""));
  svInspector();
  svCreating();
}
function svInspector() {
  const c = cur();
  $("#sv-options").hidden = !c;
  $("#insp-toggle").hidden = S.page !== "servers" || !c;
  if (!c) { SV.shown = ""; return; }
  const max = Math.floor(S.ramTotal / 512) * 512, live = running() && S.status.id === c.id;
  $("#sv-max").max = $("#sv-min").max = max;
  if (document.activeElement !== $("#sv-name")) $("#sv-name").value = c.name;
  $("#sv-max").value = c.ram_max; $("#sv-min").value = c.ram_min;
  $("#sv-max-val").textContent = fmtRam(c.ram_max); $("#sv-min-val").textContent = fmtRam(c.ram_min);
  $("#sv-flags").checked = c.flags; $("#sv-auto").checked = !!c.auto_restart;
  $("#sv-update-box").hidden = !SV.updates[c.id];
  if (SV.updates[c.id]) $("#sv-update").textContent = `Update ${ENGINE[c.engine]} to build ${SV.updates[c.id]}`;
  if (document.activeElement !== $("#sv-args")) $("#sv-args").value = c.extra_args || "";
  $("#sv-note").textContent = live ? "This server is running. Memory and Java changes apply the next time it starts."
    : c.ram_max > S.ramTotal * .75 ? `That leaves little memory for Windows: this PC has ${fmtRam(S.ramTotal)}.` : "";
  const sig = [c.id, c.engine, c.mc].join("|");
  if (SV.shown !== sig) {                              // only when the selection (or its engine) really changed
    SV.shown = sig;
    markSeg("sv-engine", c.engine);
    $("#sv-snap").checked = false;
    svFill($("#sv-mc"), c.engine, false, c.mc).then(svSwitchBox);
  }
  svSwitchBox();
}
function svSwitchBox() {
  const c = cur(), e = seg("sv-engine"), mc = $("#sv-mc").value;
  const differs = !!c && !$("#sv-mc").disabled && !!mc && (e !== c.engine || mc !== c.mc);
  $("#sv-switch-box").hidden = !differs;
  if (differs) $("#sv-switch").textContent = `Install ${ENGINE[e]} ${mc}`;
}
// Making a new server takes the whole page: the list and the selected server's inspector step aside, so a name typed
// for the new one can't land in the old one's fields. Cancel sits at the top, where it stays in view.
function svCreating() {
  const on = !$("#sv-form").hidden || !$("#sv-wiz").hidden;
  $("#page-servers").classList.toggle("creating", on);
  $("#sv-title").textContent = on ? "New server" : "Your servers";
  $("#sv-count").hidden = on;
  $(".sv-tools").hidden = on;                            // also when it sits in the page header
  $("#sv-create-cancel").hidden = !on || !S.servers.length;
  $("#insp-toggle").hidden = S.page !== "servers" || on || !cur();
}
function svForm(open) {
  $("#sv-form").hidden = !open;
  if (open) $("#sv-wiz").hidden = true;
  $("#sv-empty").hidden = open || S.servers.length > 0;
  svCreating();
  if (!open) return;
  if (!seg("sv-new-engine")) setSeg("sv-new-engine", "paper");
  $("#sv-new-name").focus();
}
/* ----- the guided way to a new server: play style, players and version, then a summary of what will be set ----- */
const WZ = { opts: null, step: 1, style: null, plan: null };
const WZ_ICON = { survival: '<path d="M14.5 4 20 9.5 9.5 20H4v-5.5z"/><path d="m12 6.5 5.5 5.5"/>', creative: '<path d="M4 20h16M6 20V9l6-5 6 5v11M10 20v-5h4v5"/>',
  challenge: '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>', hardcore: '<path d="M12 20.5s-7.5-4.6-7.5-10A4.2 4.2 0 0 1 12 8a4.2 4.2 0 0 1 7.5 2.5c0 5.4-7.5 10-7.5 10z"/>', peaceful: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4"/>',
  modded: '<path d="M10 3h4v3a2 2 0 1 0 4 0h3v5h-2a2 2 0 1 0 0 4h2v6H3v-6h2a2 2 0 1 0 0-4H3V6h3a2 2 0 1 0 4 0z"/>' };
async function wzOpen(open = true) {
  $("#sv-wiz").hidden = !open;
  if (open) $("#sv-form").hidden = true;
  $("#sv-empty").hidden = open || S.servers.length > 0;
  svCreating();
  if (!open) return;
  $("#wz-name").value = "";
  WZ.opts ??= await api("wizard_options");
  $("#wz-styles").innerHTML = WZ.opts.styles.map(s => `<button class="wz-style" data-id="${s.id}"><span class="ht-icon"><svg viewBox="0 0 24 24">${WZ_ICON[s.id] || ""}</svg></span>
    <span class="ht-text"><b>${esc(s.name)}</b><small class="muted">${esc(s.about)}</small></span>
    <svg viewBox="0 0 24 24" class="wz-go" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg></button>`).join("");
  $(`.seg[data-name="wz-size"]`).innerHTML = WZ.opts.sizes.map(s => `<button data-v="${s.id}">${esc(s.label)}</button>`).join("");
  markSeg("wz-size", "few");
  $("#wz-pl").innerHTML = (WZ.opts.starters || []).map(p => `<button class="chip" data-id="${esc(p.id)}" title="${esc(p.about)}">${esc(p.name)}</button>`).join("");
  wzStep(1);
}
function wzStep(n) {
  WZ.step = n;
  for (const i of [1, 2, 3]) $("#wz-" + i).hidden = i !== n;
  $$("#wz-steps span").forEach(s => s.classList.toggle("on", +s.dataset.n === n));
  $("#wz-back").hidden = n === 1; $("#wz-next").hidden = n !== 2; $("#wz-create").hidden = n !== 3;
  if (n === 2) $("#wz-name").focus();
}
function wzStyle(id) {
  const s = WZ.opts.styles.find(x => x.id === id);
  WZ.style = s;
  if (!$("#wz-name").value.trim() || WZ.opts.styles.some(x => $("#wz-name").value.startsWith(x.name))) {
    let name = s.name, n = 2;                           // never the name of a server already in the list
    while (S.servers.some(x => x.name === name)) name = `${s.name} ${n++}`;
    $("#wz-name").value = name;
  }
  $(`.seg[data-name="wz-engine"]`).innerHTML = s.engines.map(e => `<button data-v="${e}">${ENGINE[e]}</button>`).join("");
  $("#wz-engine-label").textContent = id === "modded" ? "Mod loader" : "Engine";
  $("#wz-engine-field").hidden = s.engines.length < 2;
  $("#wz-ch-field").hidden = id !== "challenge";
  if (id === "challenge") api("challenges_list", null).then(r => {
    const items = r.items || [];
    $("#wz-ch").innerHTML = items.map(i => `<button class="chip ${i.id === "ManHunt" ? "on" : ""}" data-id="${esc(i.id)}" title="${esc(i.about)}">${esc(i.title)}</button>`).join("");
    $("#wz-ch-hint").textContent = items.length ? "Click the ones you want. Each is used with its own command once the server runs; the Challenges page lists them."
      : "Your library is empty. Add your challenge plugins on the Challenges page first, or create the server now and switch them on later.";
  });
  setSeg("wz-engine", s.engines[0]);
  wzStep(2);
}
async function wzAnswers() {
  return { style: WZ.style.id, size: seg("wz-size"), engine: seg("wz-engine"), friends_only: $("#wz-friends").checked, name: $("#wz-name").value.trim(), mc: $("#wz-mc").value,
    challenges: WZ.style.id === "challenge" ? $$("#wz-ch .chip.on").map(b => b.dataset.id) : [],
    plugins: seg("wz-engine") === "paper" ? $$("#wz-pl .chip.on").map(b => b.dataset.id) : [] };
}
$("#wz-ch").addEventListener("click", e => { const b = e.target.closest(".chip"); if (b) b.classList.toggle("on"); });
$("#wz-pl").addEventListener("click", e => { const b = e.target.closest(".chip"); if (b) b.classList.toggle("on"); });
$("#wz-styles").addEventListener("click", e => { const b = e.target.closest(".wz-style"); if (b) wzStyle(b.dataset.id); });
$("#wz-back").addEventListener("click", () => wzStep(WZ.step - 1));
$("#sv-create-cancel").addEventListener("click", () => { wzOpen(false); svForm(false); });
$("#wz-manual").addEventListener("click", () => svForm(true));
$("#sv-guided").addEventListener("click", () => wzOpen(true));
$("#wz-next").addEventListener("click", async () => {
  const a = await wzAnswers();
  if (!a.name) { $("#wz-name").focus(); return toast("Give the server a name", "", "info", null, 2500); }
  if (!a.mc || $("#wz-mc").disabled) return toast("Pick a Minecraft version", "", "info", null, 2500);
  const p = await api("wizard_plan", a);
  if (p.error) return toast("Couldn't work that out", p.error, "err");
  WZ.plan = p;
  $("#wz-sum-text").textContent = `${a.name}: a ${ENGINE[p.engine]} ${a.mc} server set up as “${p.style}”. CraftKit downloads it and sets these before it first starts:`;
  const picked = $$("#wz-ch .chip.on").map(b => b.textContent);
  const plugins = a.plugins.length ? $$("#wz-pl .chip.on").map(b => b.textContent) : [];
  $("#wz-sum").innerHTML = [...p.summary, ...(a.style === "challenge" ? [{ label: "Challenges", value: picked.join(", ") || "none yet" }] : []),
    ...(plugins.length ? [{ label: "Plugins", value: plugins.join(", ") }] : [])]
    .map(r => `<div><span class="muted">${esc(r.label)}</span><b>${esc(r.value)}</b></div>`).join("");
  wzStep(3);
});
$("#wz-name").addEventListener("keydown", e => e.key === "Enter" && $("#wz-next").click());
$("#wz-create").addEventListener("click", async () => {
  const r = await api("create_server", await wzAnswers());
  if (r.error) return toast("Couldn't create it", r.error, "err");
  $("#wz-name").value = ""; wzOpen(false); pollSoon();
});

async function svSave(changes) {
  const c = cur(); if (!c) return;
  const r = await api("update_server", c.id, changes);
  if (r.error) return toast("Couldn't save", r.error, "err");
  Object.assign(c, r.server);
  svRender(); updateBar();
}
// also handy from the console in the browser harness, where there is no folder picker
async function svImportPath(path) {
  const r = await api("inspect_folder", path);
  if (r.error) return toast("Couldn't import", r.error, "err");
  if (!r.jars.length && !r.launch.args) return toast("That doesn't look like a server folder", "There is no server jar in it.", "err");
  const what = r.engine ? `It looks like ${ENGINE[r.engine]}${r.mc ? " " + r.mc : ""}.` : "CraftKit couldn't tell which engine it uses, so set that after importing.";
  if (!await confirmBox(`Import "${r.name}"?`, `${what} The folder stays where it is and nothing in it is changed.`, "Import", false,
    r.notes.map(n => `<div>${esc(n)}</div>`).join(""))) return;
  const got = await api("import_server", { path: r.path, name: r.name, engine: r.engine, mc: r.mc, build: r.build, jar: r.launch.args ? "" : (r.launch.jar || r.jars[0]) });
  if (got.error) return toast("Couldn't import", got.error, "err");
  await refreshServers();
  toast("Imported", `${got.server.name} · ${kindOf(got.server)}`, "ok");
}
async function svImportFolder() { const f = await api("pick_folder"); if (f) svImportPath(f); }
async function svImportZip() { const r = await api("server_import_zip"); if (r.error) toast("Couldn't import", r.error, "err"); else if (!r.cancelled) pollSoon(); }
$("#sv-import").addEventListener("click", e => popMenu(e.currentTarget, [
  { label: "A server folder…", sub: "A server you already have on this PC. It stays where it is.", run: svImportFolder },
  { label: "An exported zip…", sub: "A server exported from CraftKit, on this PC or another.", run: svImportZip }]));
$("#sv-new").addEventListener("click", () => wzOpen(true));
$("#sv-new-snap").addEventListener("change", () => svFill($("#sv-new-mc"), seg("sv-new-engine"), $("#sv-new-snap").checked, $("#sv-new-mc").value));
$("#sv-create").addEventListener("click", async () => {
  const name = $("#sv-new-name").value.trim(), mc = $("#sv-new-mc").value;
  if (!name) { $("#sv-new-name").focus(); return toast("Give the server a name", "", "info", null, 2500); }
  if (!mc || $("#sv-new-mc").disabled) return toast("Pick a Minecraft version", "", "info", null, 2500);
  const r = await api("create_server", { name, engine: seg("sv-new-engine"), mc });
  if (r.error) return toast("Couldn't create it", r.error, "err");
  $("#sv-new-name").value = ""; svForm(false); pollSoon();
});
$("#sv-new-name").addEventListener("keydown", e => e.key === "Enter" && $("#sv-create").click());
$("#sv-list").addEventListener("click", e => {
  const row = e.target.closest(".sv-row"); if (!row || row.dataset.id === S.current) return;
  S.current = row.dataset.id; api("set_current", S.current);
  svRender(); updateBar();
});
$("#sv-name").addEventListener("change", e => e.target.value.trim() ? svSave({ name: e.target.value }) : svInspector());
$("#sv-args").addEventListener("change", e => svSave({ extra_args: e.target.value }));
$("#sv-flags").addEventListener("change", e => svSave({ flags: e.target.checked }));
$("#sv-auto").addEventListener("change", e => svSave({ auto_restart: e.target.checked }));
$("#sv-update").addEventListener("click", async () => {
  const c = cur();
  if (!await confirmBox(`Update ${c.name}?`, `${ENGINE[c.engine]} goes from build ${c.build} to ${SV.updates[c.id]} for the same Minecraft version. Your worlds are backed up first.`, "Update")) return;
  const r = await api("change_engine", c.id, c.engine, c.mc);
  r.error ? toast("Couldn't update", r.error, "err") : pollSoon();
});
async function svClone(template) {
  const c = cur();
  const name = await promptBox(template ? "Save as a template" : "Duplicate this server", template ? "The copy keeps the engine, settings and mods, without the world or the player lists."
    : "A full copy in its own folder, worlds included. Backups and logs are left out.", `${c.name} ${template ? "template" : "copy"}`, template ? "Save template" : "Duplicate");
  if (!name) return;
  const r = await api("server_clone", c.id, name, template);
  r.error ? toast("Couldn't copy it", r.error, "err") : pollSoon();
}
async function svExport() { const r = await api("server_export", S.current); if (r.error) toast("Couldn't export", r.error, "err"); else if (!r.cancelled) pollSoon(); }
async function svRemove() {
  const c = cur();
  if (!await confirmBox(`Remove ${c.name} from the list?`, "Its folder, worlds and settings stay on disk exactly as they are. You can import it again later.", "Remove")) return;
  const r = await api("remove_server", c.id);
  if (r.error) return toast("Couldn't remove it", r.error, "err");
  refreshServers();
}
$("#sv-more").addEventListener("click", e => popMenu(e.currentTarget, [
  { label: "Open folder", run: () => api("open_server_folder", S.current) },
  { label: "Duplicate…", sub: "A full copy, to try changes safely", run: () => svClone(false) },
  { label: "Save as template…", sub: "Same engine, settings and mods; no world or players", run: () => svClone(true) },
  { label: "Export zip…", sub: "One zip to move this server to another PC", run: svExport },
  "-",
  { label: "Remove from list…", sub: "The folder stays on disk", danger: true, run: svRemove }]));
$("#sv-max").addEventListener("input", e => { $("#sv-max-val").textContent = fmtRam(+e.target.value); });
$("#sv-min").addEventListener("input", e => { $("#sv-min-val").textContent = fmtRam(+e.target.value); });
$("#sv-max").addEventListener("change", e => svSave({ ram_max: +e.target.value, ram_min: Math.min(+$("#sv-min").value, +e.target.value) }));
$("#sv-min").addEventListener("change", e => svSave({ ram_min: +e.target.value, ram_max: Math.max(+$("#sv-max").value, +e.target.value) }));
$("#sv-mc").addEventListener("change", svSwitchBox);
$("#sv-snap").addEventListener("change", () => svFill($("#sv-mc"), seg("sv-engine"), $("#sv-snap").checked, $("#sv-mc").value).then(svSwitchBox));
$("#sv-switch").addEventListener("click", async () => {
  const c = cur(), e = seg("sv-engine"), mc = $("#sv-mc").value;
  if (!await confirmBox(`Install ${ENGINE[e]} ${mc} into ${c.name}?`, c.engine !== e
    ? `Mods and plugins made for ${ENGINE[c.engine] || "the old engine"} won't load on ${ENGINE[e]}. Your worlds are zipped into the backups folder first.`
    : "Worlds opened by a newer version can't go back to an older one. Your worlds are zipped into the backups folder first.", "Install")) return;
  const r = await api("change_engine", c.id, e, mc);
  if (r.error) return toast("Couldn't switch", r.error, "err");
  pollSoon();
});
$("#sv-relabel").addEventListener("click", async () => { SV.shown = ""; await svSave({ engine: seg("sv-engine"), mc: $("#sv-mc").value }); toast("Label updated", "Nothing was downloaded.", "info", null, 2500); });

/* ================= Console ================= */
const CO = { lines: [], filter: "all", re: null, since: 0, hist: [], hi: -1, n: { error: 0, warn: 0 } };
const CO_MAX = 5000, CO_DOM = 2000;
const coOut = $("#co-out");

function coParse(text) {
  const head = text.slice(0, 64);
  const level = text.startsWith("> ") ? "cmd" : text.startsWith("[CraftKit]") ? "ck"
    : /\b(ERROR|SEVERE|FATAL)\b/.test(head) || /^\s+at |^Caused by:|Exception\b/.test(text) ? "error"
    : /\bWARN(ING)?\b/.test(head) ? "warn" : "info";
  const kind = /\]: (\[Not Secure\] )?<[^>]+> /.test(text) ? "chat" : /\]: \w{1,16} (joined|left) the game/.test(text) ? "players" : "";
  return { text, level, kind };
}
// colours: time and thread are dimmed, the level is tinted, and names, "quotes" and numbers stand out in the message
function coMsg(msg) {
  let out = "", at = 0;
  for (const m of msg.matchAll(/<\w{1,16}>|"[^"\n]*"|\b\d+(?:\.\d+)*(?:ms|MB|GB|%)?\b/g)) {
    out += esc(msg.slice(at, m.index)) + `<span class="${m[0][0] === "<" ? "cn" : m[0][0] === '"' ? "cq" : "cd"}">${esc(m[0])}</span>`;
    at = m.index + m[0].length;
  }
  return out + esc(msg.slice(at));
}
function coHtml(l) {
  const m = l.text.match(/^\[(\d{2}:\d{2}:\d{2})(?: ([A-Z]+))?\](?: \[([^\]]*?)\/([A-Z]+)\])?(?: \[[^\]]*\])?: ([\s\S]*)$/);
  const cls = `cl l-${l.level}${l.kind === "players" ? " join" : ""}`;
  if (!m || l.level === "cmd" || l.level === "ck") return `<div class="${cls}">${esc(l.text)}</div>`;
  const level = m[2] || m[4] || "";
  return `<div class="${cls}"><span class="ct">[${m[1]}${m[3] ? " " + esc(m[3]) : ""}]</span> ${level ? `<span class="cv">${level}</span> ` : ""}${coMsg(m[5])}</div>`;
}
const coMatch = l => (CO.filter === "all" || l.level === CO.filter || l.kind === CO.filter) && (!CO.re || CO.re.test(l.text));
function coCounts() {
  $("#co-n-error").textContent = CO.n.error || ""; $("#co-n-warn").textContent = CO.n.warn || "";
  $("#co-empty").hidden = CO.lines.length > 0;
}
// Lines out of view have a guessed height until they are drawn, so the end moves once more after the first jump:
// following jumps now and again on the next frame.
function coFollow() {
  if (!$("#co-follow").checked) return;
  coOut.scrollTop = coOut.scrollHeight;
  requestAnimationFrame(() => { if ($("#co-follow").checked) coOut.scrollTop = coOut.scrollHeight; });
}
// New lines wait in coWait and reach the page once a frame: one insert, one trim, one scroll, however many arrived.
let coWait = [], coFrame = 0;
function coAppend(lines) {
  const add = lines.map(coParse);
  for (const l of add) if (CO.n[l.level] !== undefined) CO.n[l.level]++;
  CO.lines.push(...add);
  if (CO.lines.length > CO_MAX) CO.lines.splice(0, CO.lines.length - CO_MAX);
  coWait.push(...add.filter(coMatch));
  if (coWait.length > CO_DOM) coWait.splice(0, coWait.length - CO_DOM);
  coCounts();
  // a hidden window gets no frames, so it uses a timer
  if (!coFrame) coFrame = document.hidden ? setTimeout(coFlush, 250) : requestAnimationFrame(coFlush);
}
function coFlush() {
  coFrame = 0;
  const add = coWait;
  coWait = [];
  if (add.length >= CO_DOM) return coRender();
  coOut.insertAdjacentHTML("beforeend", add.map(coHtml).join(""));
  const extra = coOut.childElementCount - CO_DOM;
  if (extra > 0) {
    const r = document.createRange();
    r.setStartBefore(coOut.firstElementChild); r.setEndAfter(coOut.children[extra - 1]);
    r.deleteContents();
  }
  coFollow();
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && coWait.length) coFlush(); });
function coRender() {
  coWait = [];
  coOut.innerHTML = CO.lines.filter(coMatch).slice(-CO_DOM).map(coHtml).join("");
  coCounts(); coFollow();
}
// after a crash: what went wrong, in plain words, above the console
const CRASH_FIX = { servers: "Open Servers", props: "Open Properties", content: "Open Mods & Plugins", backups: "Open Backups" };
async function coCrash(id) {
  const r = await api("crash_explain", id), box = $("#co-crash");
  if (r.error || S.status.state !== "crashed") return;
  const what = r.causes.map(c => `<div class="cc-cause"><div class="grow"><b>${esc(c.title)}</b><p>${esc(c.text)}</p></div>${c.fix ? `<button class="btn sm" data-go="${c.fix}">${CRASH_FIX[c.fix]}</button>` : ""}</div>`).join("");
  box.innerHTML = `<div class="cc-head"><span class="grow">${r.causes.length ? "What went wrong" : "The server stopped unexpectedly"}</span>
      ${r.report ? `<button class="btn ghost sm" data-folder="${esc(r.report.replace(/[\\/][^\\/]*$/, ""))}">Crash reports folder</button>` : ""}<button class="icon-btn" data-close title="Hide">${icon.x}</button></div>${what}
    ${r.blamed.length ? `<div>The error passed through <b>${esc(r.blamed.join(", "))}</b>. Updating or removing ${r.blamed.length > 1 ? "them" : "it"} is the first thing to try.</div>` : ""}
    ${!r.causes.length && r.lines.length ? `<div>CraftKit doesn't recognise this one. The lines that matter:</div><div class="cc-lines">${esc(r.lines.join("\n"))}</div>` : ""}`;
  box.hidden = false;
}
$("#co-crash").addEventListener("click", e => {
  if (e.target.closest("[data-close]")) return $("#co-crash").hidden = true;
  const go_ = e.target.closest("[data-go]"), folder = e.target.closest("[data-folder]");
  if (go_) go(go_.dataset.go);
  if (folder) api("open_folder", folder.dataset.folder);
});
function coReset() { CO.lines = []; CO.n = { error: 0, warn: 0 }; coRender(); }
$("#co-chips").addEventListener("click", e => {
  const c = e.target.closest(".chip"); if (!c) return;
  CO.filter = c.dataset.f;
  $$("#co-chips .chip").forEach(x => x.classList.toggle("on", x === c));
  coRender();
});
$("#co-regex").addEventListener("input", e => {
  const v = e.target.value.trim();
  let re = null, bad = false;
  if (v) { try { re = new RegExp(v, "i"); } catch { bad = true; } }
  e.target.classList.toggle("bad", bad);
  e.target.title = bad ? "That isn't a valid regular expression yet" : "";
  if (!bad) { CO.re = re; clearTimeout(CO.reTimer); CO.reTimer = setTimeout(coRender, 120); }
});
$("#co-clear").addEventListener("click", coReset);
$("#co-follow").addEventListener("change", coFollow);
// scrolling up stops following; scrolling back to the bottom resumes it
// (only a scroll the owner made counts: the page's own jumps to the end, and heights settling, are not a wish to stop)
let coTouched = 0, coHeld = false;
for (const ev of ["wheel", "keydown", "touchstart"]) coOut.addEventListener(ev, () => { coTouched = Date.now(); }, { passive: true });
coOut.addEventListener("pointerdown", () => { coHeld = true; });                 // dragging the scrollbar
for (const ev of ["pointerup", "pointercancel", "blur"]) window.addEventListener(ev, () => { if (coHeld) { coHeld = false; coTouched = Date.now(); } });
coOut.addEventListener("scroll", () => {
  if (!coHeld && Date.now() - coTouched > 1500) return;
  $("#co-follow").checked = coOut.scrollHeight - coOut.scrollTop - coOut.clientHeight < 40;
}, { passive: true });

const coHistKey = () => "ck-hist-" + (S.status.id || S.current || "none");
function coHist() { try { return JSON.parse(localStorage.getItem(coHistKey()) || "[]"); } catch { return []; } }
async function coSend() {
  const inp = $("#co-cmd"), text = inp.value.trim();
  if (!text) return;
  if (!running()) return toast("No server is running", "Start one, then send commands here.", "info", null, 3000);
  const r = await api("send_command", text);
  if (r.error) return toast("Couldn't send it", r.error, "err");
  const h = coHist().filter(x => x !== text); h.push(text);
  try { localStorage.setItem(coHistKey(), JSON.stringify(h.slice(-100))); } catch { }
  inp.value = ""; CO.hi = -1; $("#co-follow").checked = true; pollSoon();
}
$("#co-send").addEventListener("click", coSend);
$("#co-cmd").addEventListener("keydown", e => {
  if (e.key === "Enter") return coSend();
  if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
  const h = coHist(); if (!h.length) return;
  e.preventDefault();
  if (CO.hi < 0) { if (e.key === "ArrowDown") return; CO.draft = e.target.value; CO.hi = h.length; }
  CO.hi += e.key === "ArrowUp" ? -1 : 1;
  if (CO.hi >= h.length) { CO.hi = -1; e.target.value = CO.draft || ""; return; }
  CO.hi = Math.max(0, CO.hi);
  e.target.value = h[CO.hi];
});

/* ================= Properties ================= */
const PR = { data: null };
const noServer = (emptyEl, textEl, what) => {            // the shared "pick a server first" empty state
  const c = cur();
  $(emptyEl).hidden = !!c;
  if (!c) $(textEl).textContent = `Create or pick a server on the Servers page to ${what}.`;
  return !c;
};
async function prOpen() {
  if (!seg("pr-view")) markSeg("pr-view", "friendly");
  if (noServer("#pr-empty", "#pr-empty-text", "change its settings")) { PR.data = null; return prRender(); }
  const r = await api("get_properties", S.current);
  if (r.error) return toast("Couldn't read the settings", r.error, "err");
  PR.data = r; prRender();
}
function prRender() {
  const d = PR.data, raw = seg("pr-view") === "raw";
  $("#pr-list").hidden = !d || raw; $("#pr-raw-box").hidden = !d || !raw;
  $("#pr-look").hidden = !d || raw; $("#pr-body").hidden = !d || raw;
  if (d && !raw) { lkOpen(); rpOpen(); }
  $("#pr-head").textContent = d ? cur().name : "Settings";
  const note = !d ? "" : !d.exists ? "This server hasn't started yet, so it has no settings file. What you set here is used when it first starts."
    : d.live ? "The server is running. Changes are saved now and take effect after a restart." : "";
  $("#pr-note-text").textContent = note; $("#pr-note").hidden = !note;
  prPend();
  if (!d) return;
  if (raw) { $("#pr-raw").value = d.raw; return; }
  const v = d.values, has = f => !d.exists || f.key in v, val = f => f.key in v ? v[f.key] : String(f.default);
  const control = f => f.kind === "bool" ? `<label class="toggle"><input type="checkbox" data-k="${f.key}" ${val(f) === "true" || val(f) === "True" ? "checked" : ""}><i></i></label>`
    : f.kind === "pick" ? `<select data-k="${f.key}">${f.options.map(o => `<option value="${esc(o)}" ${o === val(f) ? "selected" : ""}>${esc(prCap(o))}</option>`).join("")}</select>`
    : f.kind === "int" ? `<input class="num" type="number" data-k="${f.key}" min="${f.min}" max="${f.max}" value="${esc(val(f))}">`
    : `<input class="set-input" data-k="${f.key}" value="${esc(val(f))}" spellcheck="false">`;
  $("#pr-list").innerHTML = d.fields.map(g => [g.group, g.fields.filter(has)]).filter(g => g[1].length).map(([name, fs]) =>
    `<div class="card pr-sec"><h2>${esc(name)}</h2>${fs.map(f => `<div class="set-row"><div><b>${esc(f.label)}${PR.pending.has(f.key) ? ` <span class="badge-s warn pr-pending" title="Saved while the server was running: it takes effect at the next start">After restart</span>` : ""}</b>${f.help ? `<p class="muted">${esc(f.help)}</p>` : ""}</div>${control(f)}</div>`).join("")}</div>`).join("");
  prNav(); prFind();
}
const prCap = o => /^[a-z]+$/.test(o) ? o[0].toUpperCase() + o.slice(1) : o;     // survival → Survival; anything odd as it is
const prShow = (k, v) => { const f = PR.data?.fields.flatMap(g => g.fields).find(x => x.key === k);
  return v == null || v === "" ? "empty" : f?.kind === "bool" ? (String(v).toLowerCase() === "true" ? "On" : "Off") : f?.kind === "pick" ? prCap(String(v)) : String(v); };
const prLabel = k => PR.data?.fields.flatMap(g => g.fields).find(x => x.key === k)?.label || k;
// The section list on the left: every section of the page, the one in view marked as you scroll.
function prNav() {
  const secs = $$("#pr-list > .card, #pr-look > .card");
  secs.forEach((s, i) => { s.dataset.sec = i; });
  setHtml($("#pr-nav-list"), secs.map((s, i) => `<button class="pr-nav-item" data-sec="${i}">${esc($("h2", s).textContent)}</button>`).join(""));
  prSpy();
}
function prSpy() {
  if (S.page !== "props") return;
  const top = $(".pages").getBoundingClientRect().top + 90, secs = $$("#pr-list > .card, #pr-look > .card").filter(s => !s.hidden && s.offsetParent);
  let on = secs[0]; for (const s of secs) if (s.getBoundingClientRect().top <= top) on = s;
  $$(".pr-nav-item").forEach(b => b.classList.toggle("active", !!on && b.dataset.sec === on.dataset.sec));
}
$(".pages").addEventListener("scroll", () => { if (S.page === "props") prSpy(); }, { passive: true });
$("#pr-nav-list").addEventListener("click", e => {
  const b = e.target.closest(".pr-nav-item"); if (!b) return;
  $(`[data-sec="${b.dataset.sec}"].card`)?.scrollIntoView({ block: "start", behavior: calm.matches ? "auto" : "smooth" });
});
// Find a setting: rows whose name, description or file key match; sections with none fold away.
function prFind() {
  const q = $("#pr-find").value.trim().toLowerCase();
  let any = false;
  $$("#pr-list > .card, #pr-look > .card").forEach(sec => {
    let n = 0;
    $$(".set-row", sec).forEach(r => { const hit = !q || (r.textContent + " " + ($("[data-k]", r)?.dataset.k || "")).toLowerCase().includes(q); r.hidden = !hit; n += hit; });
    const title = $("h2", sec).textContent.toLowerCase().includes(q);
    if (title && q) $$(".set-row", sec).forEach(r => { r.hidden = false; n++; });
    sec.hidden = !!q && !n; any = any || !sec.hidden;
    $(`.pr-nav-item[data-sec="${sec.dataset.sec}"]`)?.toggleAttribute("hidden", sec.hidden);
  });
  $("#pr-none").hidden = any;
  prSpy();
}
$("#pr-find").addEventListener("input", prFind);
$("#pr-find").addEventListener("keydown", e => { if (e.key === "Escape" && e.target.value) { e.stopPropagation(); e.target.value = ""; prFind(); } });
// Settings saved while the server runs wait for its next start; a start (or another server) clears them.
// key -> { from, to }: a setting put back to what it was is no longer pending.
PR.pending = new Map();
function prMark(k, from, to) {
  const was = PR.pending.get(k), start = was ? was.from : from;
  if (String(start ?? "") === String(to ?? "")) PR.pending.delete(k); else PR.pending.set(k, { from: start, to });
}
function prPend() {
  const n = PR.pendingFor === S.current ? PR.pending.size : 0, again = PR.restartFor && PR.restartFor === S.current;
  $("#pr-pend").hidden = !n && !again || !PR.data;
  $("#pr-pend-count").textContent = again ? "Restarting…" : `${plural(n, "change")} pending`;
  $("#pr-restart").disabled = !!again || !running() || S.status.id !== PR.pendingFor || S.status.state !== "running";
  $("#pr-review").disabled = !!again;
}
const prWho = () => { const on = S.status.players;
  return on.length ? ` ${plural(on.length, "player")} ${on.length === 1 ? "is" : "are"} online and will be disconnected: ${on.slice(0, 6).join(", ")}${on.length > 6 ? ` and ${on.length - 6} more` : ""}.` : ""; };
async function prRestart(asked = false) {
  const st = S.status;
  if (!running() || st.id !== PR.pendingFor) return;
  if (!asked && !await confirmBox(`Restart ${st.name}?`, `The world is saved, then the server stops and starts again with the new settings.${prWho()}`, "Restart server", !!st.players.length)) return;
  PR.restartFor = st.id; prPend();
  api("stop_server"); pollSoon();
}
$("#pr-restart").addEventListener("click", () => prRestart());
$("#pr-review").addEventListener("click", async () => {
  const rows = [...PR.pending].map(([k, c]) => `<div class="pr-chg"><b>${esc(prLabel(k))}</b><span class="muted">${esc(prShow(k, c.from))}</span><span class="pr-arrow">→</span><span>${esc(prShow(k, c.to))}</span></div>`).join("");
  const live = $("#pr-restart").disabled ? "" : prWho();
  const ok = await confirmBox(`${plural(PR.pending.size, "change")} waiting for a restart`, `These are saved in the settings file. The server reads them when it starts.${live}`, $("#pr-restart").disabled ? "OK" : "Restart server", !!live, rows);
  if (ok && !$("#pr-restart").disabled) prRestart(true);
});
$("#pr-list").addEventListener("change", async e => {
  const el = e.target.closest("[data-k]"); if (!el) return;
  let value = el.type === "checkbox" ? el.checked : el.value;
  if (el.type === "number") {
    value = Math.round(+value);
    if (Number.isNaN(value) || value < +el.min || value > +el.max) { toast("That's outside the allowed range", `${el.min} to ${el.max}`, "info", null, 3000); return prRender(); }
  }
  const before = PR.data.values[el.dataset.k];
  const r = await api("set_properties", S.current, { [el.dataset.k]: value });
  if (r.error) return toast("Couldn't save", r.error, "err");
  PR.data.values = r.values; PR.data.exists = true;
  if (r.live) {
    if (PR.pendingFor !== S.current) { PR.pending.clear(); PR.pendingFor = S.current; }
    prMark(el.dataset.k, before, r.values[el.dataset.k]); prRender();
  }
  if (!r.live) toast("Saved", "", "info", null, 1500);      // while it runs, the pending bar says it
});
$("#pr-raw-save").addEventListener("click", async () => {
  const before = { ...PR.data.values }, id = S.current;
  const r = await api("set_properties_raw", id, $("#pr-raw").value);
  if (r.error) return toast("Couldn't save", r.error, "err");
  toast("File saved", r.live ? "It takes effect when the server restarts." : "", "info", null, 3000);
  await prOpen();
  if (r.live && PR.data && S.current === id) {                // every line the edit changed waits for the restart too
    if (PR.pendingFor !== id) { PR.pending.clear(); PR.pendingFor = id; }
    for (const k of new Set([...Object.keys(before), ...Object.keys(PR.data.values)])) if (before[k] !== PR.data.values[k]) prMark(k, before[k], PR.data.values[k]);
    prPend();
  }
});
$("#pr-raw-reset").addEventListener("click", () => { $("#pr-raw").value = PR.data.raw; });

/* ================= Players ================= */
const PL = { data: null };
const PL_EMPTY = { all: "No players yet. Everyone who joins shows up here.", online: "Nobody is online.", whitelist: "The whitelist is empty. Add a name above.",
  ops: "There are no operators. Add a name above to give someone full control.", banned: "Nobody is banned." };
async function plOpen() {
  if (!seg("pl-view")) markSeg("pl-view", "all");
  if (noServer("#pl-empty", "#pl-empty-text", "manage its players")) { PL.data = null; setHtml($("#pl-list"), ""); return; }
  const r = await api("players_overview", S.current);
  if (r.error) return toast("Couldn't read the player lists", r.error, "err");
  PL.data = r; plRender();
}
function plRender() {
  const d = PL.data; if (!d) return;
  const view = seg("pl-view") || "all", list = d.players.filter(p => view === "all" || p[view]);
  $("#pl-count").textContent = `${list.length} of ${d.players.length}`;
  $("#pl-wl").checked = d.whitelist_on;
  $("#pl-note").textContent = d.online_mode ? "" : "This server doesn't check accounts with Mojang, so anyone can join under any name. A whitelist protects much less in that mode.";
  const btn = (act, label, danger) => `<button class="btn ghost sm ${danger ? "danger" : ""}" data-act="${act}">${label}</button>`;
  setHtml($("#pl-list"), list.map(p => `<div class="up-row pl-row" data-name="${esc(p.name)}" data-uuid="${p.uuid}">
      <span class="pl-face">${esc(p.name[0].toUpperCase())}</span>
      <span class="grow"><span class="t ellipsis">${esc(p.name)}</span><small class="muted ellipsis">${p.online ? "Online now" : p.last_seen ? "Last seen " + new Date(p.last_seen * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "Hasn't joined yet"}</small></span>
      ${p.online ? `<span class="badge-s ok">Online</span>` : ""}${p.ops ? `<span class="badge-s info">Operator</span>` : ""}${p.whitelist ? `<span class="badge-s run">Whitelisted</span>` : ""}${p.banned ? `<span class="badge-s bad">Banned</span>` : ""}
      ${p.named ? `<span class="acts">${p.online ? btn("do", "Actions") : ""}${p.has_data ? btn("inv", "Inventory") : ""}${btn("whitelist", p.whitelist ? "Unwhitelist" : "Whitelist")}${btn("ops", p.ops ? "Remove operator" : "Make operator")}
        ${p.online ? btn("kick", "Kick", true) : ""}${btn("banned", p.banned ? "Pardon" : "Ban", !p.banned)}</span>` : ""}</div>`).join(""));
  $("#pl-empty").hidden = list.length > 0;
  $("#pl-empty-text").textContent = PL_EMPTY[view];
  plDo();
}
// Actions on one online player live in the inspector, so the list can redraw (someone joins) without emptying what was typed.
function plDo(name = PL.who) {
  const online = PL.data ? PL.data.players.filter(p => p.online).map(p => p.name) : [];
  PL.who = online.includes(name) ? name : null;
  $("#pl-do").hidden = !PL.who;
  if (!PL.who) return;
  $("#pl-do-name").textContent = `${PL.who} · online`;
  const to = $("#pl-do-to"), was = to.value;
  to.innerHTML = `<option value="@spawn">The world's spawn point</option>` + online.filter(n => n !== PL.who).map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join("") + `<option value="@xyz">Coordinates…</option>`;
  if ([...to.options].some(o => o.value === was)) to.value = was;
  $("#pl-do-xyz").hidden = to.value !== "@xyz";
}
async function plAct(action, args, done) {
  const r = await api("player_action", S.current, PL.who, action, args);
  if (r.error) return toast("Couldn't do that", r.error, "err");
  toast(done, PL.who, "info", null, 2500);
  return true;
}
$("#pl-do-to").addEventListener("change", () => { $("#pl-do-xyz").hidden = $("#pl-do-to").value !== "@xyz"; });
$("#pl-do-gm").addEventListener("click", () => plAct("gamemode", { mode: $("#pl-do-mode").value }, `Game mode set to ${$("#pl-do-mode").value}`));
$("#pl-do-tp").addEventListener("click", () => {
  const to = $("#pl-do-to").value;
  if (to !== "@xyz") return plAct("tp", { to }, to === "@spawn" ? "Teleported to spawn" : `Teleported to ${to}`);
  const [x, y, z] = ["x", "y", "z"].map(k => $("#pl-do-" + k).value.trim());
  if ([x, y, z].some(v => v === "" || Number.isNaN(+v))) return toast("Type three numbers", "X, Y and Z.", "info", null, 2500);
  plAct("tp", { x: +x, y: +y, z: +z }, `Teleported to ${x} ${y} ${z}`);
});
$("#pl-do-give").addEventListener("click", () => {
  const item = $("#pl-do-item").value.trim(), count = Math.round(+$("#pl-do-count").value) || 1;
  if (!item) return $("#pl-do-item").focus();
  plAct("give", { item, count }, `Gave ${count} × ${item}`);
});
$("#pl-do-tell").addEventListener("click", async () => {
  const text = $("#pl-do-text").value.trim();
  if (!text) return $("#pl-do-text").focus();
  if (await plAct("tell", { text }, "Message sent")) $("#pl-do-text").value = "";
});
$("#pl-do-text").addEventListener("keydown", e => e.key === "Enter" && $("#pl-do-tell").click());
$("#pl-do-item").addEventListener("keydown", e => e.key === "Enter" && $("#pl-do-give").click());
async function plChange(which, name, add) {
  let reason = "";
  if (which === "banned" && add) {
    reason = await promptBox(`Ban ${name}?`, "They are removed from the server and can't come back. The reason is shown to them.", "Banned by an operator.", "Ban");
    if (!reason) return;
  }
  if (which === "ops" && add && !await confirmBox(`Make ${name} an operator?`, `${name} gets full control of the server in game: every command, including giving items, changing game modes, banning players, making other operators and stopping the server. Only do this for someone you trust completely.`, "Make operator")) return;
  const r = await api("player_change", S.current, which, name, add, reason);
  if (r.error) return toast("Couldn't do that", r.error, "err");
  const done = { whitelist: ["Taken off the whitelist", "Added to the whitelist"], ops: ["No longer an operator", "Now an operator"], banned: ["Pardoned", "Banned"] }[which][+add];
  toast(done, name, "info", null, 2500);
  setTimeout(plOpen, r.live ? 700 : 0);                // a running server writes its lists a moment after the command
}
$("#pl-list").addEventListener("click", async e => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  const row = b.closest(".pl-row"), name = row.dataset.name, p = PL.data.players.find(x => x.uuid === row.dataset.uuid), act = b.dataset.act;
  if (act === "inv") { go("inventories"); return ivOpen(p.uuid); }
  if (act === "do") { plDo(PL.who === name ? null : name); if (PL.who && inspOff) toggleInspector(); return; }
  if (act === "kick") {
    const why = await promptBox(`Kick ${name}?`, "They can join again straight away. The reason is shown to them.", "Kicked by an operator.", "Kick");
    if (!why) return;
    const r = await api("player_kick", S.current, name, why);
    return r.error ? toast("Couldn't kick", r.error, "err") : setTimeout(plOpen, 700);
  }
  plChange(act, name, !p[act]);
});
$(".pl-add").addEventListener("click", e => {
  const b = e.target.closest("[data-add]"); if (!b) return;
  const name = $("#pl-name").value.trim();
  if (!/^\w{1,16}$/.test(name)) { $("#pl-name").focus(); return toast("Type a player name", "Up to 16 letters, digits and underscores.", "info", null, 3000); }
  $("#pl-name").value = "";
  plChange(b.dataset.add, name, true);
});
$("#pl-wl").addEventListener("change", async e => {
  const r = await api("set_whitelist", S.current, e.target.checked);
  if (r.error) return toast("Couldn't change it", r.error, "err");
  toast(e.target.checked ? "Whitelist is on" : "Whitelist is off", e.target.checked ? "Only whitelisted players can join." : "Anyone can join.", "info", null, 3000);
  plOpen();
});

/* ================= History ================= */
// Chat, joins and leaves from the server's log files, newest first. Archived logs are read once, as a task.
const HS = { events: [], token: 0, timer: null };
const hsDay = t => new Date(t * 1000).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
async function hsOpen(older = false) {
  if (!seg("hs-kind")) markSeg("hs-kind", "all");
  $("#hs-scan").hidden = true;
  if (noServer("#hs-empty", "#hs-empty-text", "search its chat and see who joined when")) { $("#hs-body").hidden = true; return; }
  const token = ++HS.token, kind = seg("hs-kind"), q = $("#hs-q").value.trim(), who = $("#hs-player").value;
  const r = await api("history_search", S.current, q, kind === "all" ? "" : kind, who, older && HS.events.length ? HS.events.at(-1).t : 0);
  if (token !== HS.token) return;
  if (r.error) return toast("Couldn't read the logs", r.error, "err");
  $("#hs-body").hidden = !!r.need_scan; $("#hs-empty").hidden = !r.need_scan;
  if (r.need_scan) {
    $("#hs-empty-text").textContent = `This server has ${plural(r.need_scan, "archived log")} that CraftKit hasn't read yet. Reading them takes a moment the first time; after that only new ones are read.`;
    $("#hs-scan").hidden = false;
    return;
  }
  HS.events = older ? [...HS.events, ...r.events] : r.events;
  const sel = $("#hs-player");
  sel.innerHTML = `<option value="">Every player</option>` + r.players.map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
  sel.value = r.players.includes(who) ? who : "";
  $("#hs-count").textContent = r.total ? `${fmtN(r.total)} lines from ${plural(r.files, "log file")}` : "";
  let day = "";
  const html = HS.events.map((e, i) => {
    const d = hsDay(e.t), head = d !== day ? `<div class="up-ghead"><span class="gname">${esc((day = d))}</span></div>` : "";
    return head + `<div class="up-row hs-row" data-i="${e.t}-${i}"><span class="num hs-time">${new Date(e.t * 1000).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</span>
      <span class="grow"><span><b>${esc(e.player)}</b> ${e.kind === "chat" ? esc(e.text) : `<span class="muted">${e.kind === "join" ? "joined" : "left"}</span>`}</span></span></div>`;
  }).join("");
  if (older) $("#hs-list").innerHTML = html; else setHtml($("#hs-list"), html);
  $("#hs-list")._html = html;
  $("#hs-none").hidden = HS.events.length > 0;
  $("#hs-none").textContent = r.total ? "Nothing matches." : "This server's logs hold no chat, joins or leaves yet.";
  $("#hs-more").hidden = !r.more;
}
$("#hs-q").addEventListener("input", () => { clearTimeout(HS.timer); HS.timer = setTimeout(hsOpen, 250); });
$("#hs-player").addEventListener("change", () => hsOpen());
$("#hs-more").addEventListener("click", () => hsOpen(true));
$("#hs-scan").addEventListener("click", async () => { const r = await api("history_scan", S.current); r.error ? toast("Couldn't read the logs", r.error, "err") : pollSoon(); });

/* ================= Inventories ================= */
// IV.box: {inv: {slot: item}, ender: {slot: item}} as edited; IV.was: the same as loaded (to mark what changed)
const IV = { uid: null, data: null, box: { inv: {}, ender: {} }, was: "", sel: null, players: [] };
const IV_ARMOUR = [[103, "Helmet"], [102, "Chest"], [101, "Legs"], [100, "Boots"], [-106, "Off hand"]];
const IV_OLD_ARMOUR = 4325;                              // before 1.21.5 armour sits in the inventory list itself
const ivName = id => id.replace(/^minecraft:/, "").replace(/_/g, " ");
async function ivOpen(uid) {
  if (noServer("#iv-empty", "#iv-empty-text", "edit its players' inventories")) { $("#iv-body").hidden = $("#iv-side").hidden = true; $("#iv-player").innerHTML = ""; return; }
  const o = await api("players_overview", S.current);
  if (o.error) return toast("Couldn't read the players", o.error, "err");
  IV.players = o.players.filter(p => p.has_data);
  $("#iv-player").innerHTML = IV.players.map(p => `<option value="${p.uuid}">${esc(p.name)}${p.online ? " (online)" : ""}</option>`).join("");
  IV.uid = [uid, IV.uid, IV.players[0]?.uuid].find(u => IV.players.some(p => p.uuid === u)) || null;
  $("#iv-empty").hidden = !!IV.uid;
  $("#iv-empty-text").textContent = "No player has joined this server yet. Their inventories show up here once they have.";
  $("#iv-body").hidden = $("#iv-side").hidden = !IV.uid;
  if (IV.uid) { $("#iv-player").value = IV.uid; await ivLoad(); }
}
async function ivLoad() {
  const r = await api("player_data", S.current, IV.uid);
  if (r.error) return toast("Couldn't read that player", r.error, "err");
  const d = IV.data = r.data, map = list => Object.fromEntries(list.map(i => [i.slot, { ...i }]));
  IV.box = { inv: map(d.inventory), ender: map(d.ender) }; IV.was = JSON.stringify(IV.box); IV.sel = null;
  $("#iv-dim").innerHTML = [...new Set([...r.dimensions, d.dimension])].map(x => `<option value="${esc(x)}">${esc(ivName(x))}</option>`).join("");
  $("#iv-dim").value = d.dimension;
  [$("#iv-x").value, $("#iv-y").value, $("#iv-z").value] = d.pos.map(Math.round);
  $("#iv-xp").value = d.xp_level;
  IV.side = ivSide();
  ivRender();
}
const ivSide = () => JSON.stringify([$("#iv-x").value, $("#iv-y").value, $("#iv-z").value, $("#iv-dim").value, $("#iv-xp").value]);
const ivDirty = () => JSON.stringify(IV.box) !== IV.was || ivSide() !== IV.side;
function ivRender() {
  const p = IV.players.find(x => x.uuid === IV.uid), was = JSON.parse(IV.was), old = IV.data.data_version < IV_OLD_ARMOUR;
  $("#iv-head").textContent = `${p.name}'s inventory`;
  $("#iv-note").textContent = p.online ? `${p.name} is online. You can look, but changes can only be saved while they are off the server.` : "";
  const slot = (c, s, tag = "") => {
    const it = IV.box[c][s], changed = JSON.stringify(it) !== JSON.stringify(was[c][s]);
    return `<button class="iv-slot ${IV.sel?.c === c && IV.sel.s === s ? "sel" : ""} ${changed ? "changed" : ""} ${it?.extra ? "extra" : ""}" data-c="${c}" data-s="${s}"
      title="${it ? esc(it.id + (it.summary ? " · " + it.summary : "")) : "Empty"}">${tag ? `<span class="tag">${tag}</span>` : ""}${it ? esc(ivName(it.id)) + (it.count > 1 ? `<span class="n">${it.count}</span>` : "") : ""}</button>`;
  };
  const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
  $("#iv-hotbar").innerHTML = range(0, 8).map(s => slot("inv", s)).join("");
  $("#iv-main").innerHTML = range(9, 35).map(s => slot("inv", s)).join("");
  $("#iv-armour").hidden = !old;
  $("#iv-armour-label").textContent = old ? "Armour and off hand" : "Armour and off hand can't be edited for this Minecraft version yet.";
  $("#iv-armour").innerHTML = old ? IV_ARMOUR.map(([s, tag]) => slot("inv", s, tag)).join("") : "";
  $("#iv-ender").innerHTML = range(0, 26).map(s => slot("ender", s)).join("");
  const it = IV.sel && IV.box[IV.sel.c][IV.sel.s];
  $("#iv-slot-name").textContent = IV.sel ? `${IV.sel.c === "ender" ? "ender chest" : "inventory"} ${IV.sel.s}` : "none";
  $("#iv-set").disabled = $("#iv-clear").disabled = $("#iv-item").disabled = $("#iv-count").disabled = !IV.sel;
  $("#iv-extra").textContent = it?.extra ? `This item carries extra data (${it.summary}). It is kept as long as the item itself isn't swapped for another.` : "";
  $("#iv-save").disabled = !ivDirty() || p.online; $("#iv-revert").disabled = !ivDirty();
}
$("#iv-body").addEventListener("click", e => {
  const b = e.target.closest(".iv-slot"); if (!b) return;
  IV.sel = { c: b.dataset.c, s: +b.dataset.s };
  const it = IV.box[IV.sel.c][IV.sel.s];
  $("#iv-item").value = it ? it.id.replace(/^minecraft:/, "") : ""; $("#iv-count").value = it ? Math.min(64, it.count) : 1;
  $("#iv-count-val").textContent = $("#iv-count").value;
  ivRender();
});
$("#iv-count").addEventListener("input", e => { $("#iv-count-val").textContent = e.target.value; });
$("#iv-set").addEventListener("click", () => {
  const id = $("#iv-item").value.trim().toLowerCase().replace(/ /g, "_");
  if (!/^[a-z0-9_.\-/]+(:[a-z0-9_.\-/]+)?$/.test(id)) { $("#iv-item").focus(); return toast("Type an item name", "For example diamond_pickaxe or minecraft:bread.", "info", null, 3000); }
  const full = id.includes(":") ? id : "minecraft:" + id, old = IV.box[IV.sel.c][IV.sel.s], same = old?.id === full;
  IV.box[IV.sel.c][IV.sel.s] = { slot: IV.sel.s, id: full, count: +$("#iv-count").value, extra: same && old.extra, summary: same ? old.summary : "" };
  ivRender();
});
$("#iv-item").addEventListener("keydown", e => e.key === "Enter" && $("#iv-set").click());
$("#iv-clear").addEventListener("click", () => { delete IV.box[IV.sel.c][IV.sel.s]; ivRender(); });
["#iv-x", "#iv-y", "#iv-z", "#iv-dim", "#iv-xp"].forEach(s => $(s).addEventListener("input", ivRender));
$("#iv-revert").addEventListener("click", ivLoad);
$("#iv-player").addEventListener("change", async e => {
  if (ivDirty() && !await confirmBox("Leave without saving?", "The changes to this player's inventory haven't been saved.", "Discard changes", true)) { e.target.value = IV.uid; return; }
  IV.uid = e.target.value; ivLoad();
});
$("#iv-save").addEventListener("click", async () => {
  const items = c => Object.values(IV.box[c]).map(i => ({ slot: i.slot, id: i.id, count: i.count }));
  const r = await api("save_player_data", S.current, IV.uid, { inventory: items("inv"), ender: items("ender"),
    pos: [+$("#iv-x").value, +$("#iv-y").value, +$("#iv-z").value], dimension: $("#iv-dim").value, xp_level: +$("#iv-xp").value });
  if (r.error) return toast("Couldn't save", r.error, "err", null, 8000);
  toast("Saved", "A copy of the old file is in the server's backups/playerdata folder.", "ok", null, 5000);
  ivLoad();
});

/* ================= Mods & Plugins, Datapacks ================= */
const fmtN = n => n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? Math.round(n / 1e3) + "k" : String(n);
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
// Files dragged in from Explorer: Python gets the real paths (Api._bind_drop) and sends a "dropped" event;
// the page only has to accept the drop and show where it will land.
function dropTarget(page) {
  const files = e => e.dataTransfer.types.includes("Files");
  page.addEventListener("dragover", e => { if (files(e)) { e.preventDefault(); page.classList.add("dropping"); } });
  page.addEventListener("dragleave", e => { if (!page.contains(e.relatedTarget)) page.classList.remove("dropping"); });
  page.addEventListener("drop", e => { page.classList.remove("dropping"); if (files(e)) { e.preventDefault(); setTimeout(pollSoon, 150); } });
}
const SOURCE = { all: "every site", modrinth: "Modrinth", curseforge: "CurseForge", spigot: "SpigotMC", hangar: "Hangar" };
const sourceNote = (src, failed = []) => failed.length ? `${failed.map(f => SOURCE[f]).join(" and ")} didn't answer, so ${failed.length > 1 ? "they are" : "it is"} missing from this list.`
  : src === "curseforge" && !S.settings.has_curseforge_key ? "CurseForge needs your own API key. Add it under Settings › Downloads."
  : src === "all" ? `Every site CraftKit can search${S.settings.has_curseforge_key ? "" : " (CurseForge joins in once its key is added under Settings)"}. A name that several have is shown once.`
  : src === "spigot" ? "SpigotMC can't narrow a search to your Minecraft version, so a plugin that doesn't list it gets a warning. Paid plugins aren't listed."
  : src === "hangar" ? "PaperMC's own plugin site." : "";
const notTested = (h, mc) => `Not marked as tested on Minecraft ${mc}${h.tested ? ` (newest listed: ${h.tested})` : ""}.`;
// site: also say which site a row is from (the All search)
const hitRow = (h, right, site = false) => `<div class="up-row ct-hit" data-id="${esc(h.id)}" data-source="${h.source}" data-title="${esc(h.title)}" title="Click for details">
    <span class="ct-icon" ${h.icon ? `style="background-image:url('${esc(encodeURI(h.icon))}')"` : ""}></span>
    <span class="grow"><span class="t ellipsis">${esc(h.title)} <small class="muted">${h.author ? "by " + esc(h.author) : ""}${site ? `${h.author ? " · " : ""}${SOURCE[h.source] || ""}` : ""}</small></span>
      <small class="muted desc" title="${esc(h.description)}">${esc(h.description)}</small>
</span>
    <span class="num" title="Downloads from ${esc(SOURCE[h.source] || "its site")}">${fmtN(h.downloads)}<small>downloads</small></span>${right}</div>`;
// What a search result is, before installing it: the site's own text and what an install would fetch for this server.
async function hitDetails(h, kindArg, installed) {
  const shown = confirmBox(h.title, h.description || "", installed ? "Installed" : "Install", false, `<div class="ct-detail" id="ct-detail"><p class="muted">Looking it up on ${esc(SOURCE[h.source] || "its site")}…</p></div>`);
  $("#modal-ok").disabled = true;
  const mine = hitDetails.n = (hitDetails.n || 0) + 1;
  api("content_details", S.current, kindArg, h.id, h.source).then(d => {
    const box = $("#ct-detail"); if (!box || $("#modal").hidden || mine !== hitDetails.n) return;    // closed, or another one is open by now
    if (d.error) { box.innerHTML = `<p class="why bad">${esc(d.error)}</p>`; return; }
    const files = d.install.filter(i => !i.missing && !i.manual), manual = d.install.filter(i => i.manual), missing = d.install.filter(i => i.missing);
    const v = d.versions, range = !v.length ? "" : v.length === 1 ? v[0] : `${v[0]} to ${v[v.length - 1]}`;
    box.innerHTML = `<div class="ct-facts">
        ${h.author ? `<div><span class="muted">By</span><b>${esc(h.author)}</b></div>` : ""}
        <div><span class="muted">From</span><b>${esc(SOURCE[h.source] || h.source)} · ${fmtN(h.downloads)} downloads</b></div>
        ${range ? `<div><span class="muted">Minecraft versions it lists</span><b>${esc(range)}</b></div>` : ""}
        ${files.length ? `<div><span class="muted">Installs</span><b>${files.map(i => esc(`${i.title} ${i.version}`.trim()) + (i.dependency ? " (needed by it)" : "")).join("<br>")}</b></div>` : ""}</div>
      ${d.problem ? `<p class="why bad">${esc(d.problem)}</p>` : ""}
      ${d.fits === false ? `<p class="why warn">${esc(notTested(d, d.mc))}</p>` : ""}
      ${manual.length ? `<p class="why warn">${esc(manual.map(i => i.title).join(", "))} can't be downloaded for you: the author keeps the file on their own page.</p>` : ""}
      ${missing.length ? `<p class="why bad">${esc(missing.map(i => i.title).join(" · "))}</p>` : ""}
      ${d.text ? `<div class="ct-about">${esc(d.text)}</div>` : ""}
      ${h.url ? `<div class="row gap-s"><button class="btn ghost sm" id="ct-detail-page">Open its page</button></div>` : ""}`;
    if (h.url) $("#ct-detail-page").onclick = () => api("open_url", h.url);
    $("#modal-ok").disabled = installed || !!d.problem || !files.length;
  });
  const yes = await shown;
  $("#modal-ok").disabled = false;
  return yes;
}

// One controller per page. kindArg "auto" = whatever the server's engine loads (plugins on Paper, mods on Fabric, Forge and NeoForge).
function contentPage(pfx, page, kindArg) {
  const C = { items: [], kind: null, live: false, folder: "", error: "", hits: [], more: false, q: "", searched: false, token: 0, pages: 0, failed: [] };
  const el = id => $(`#${pfx}-${id}`);
  const first = $(`.seg[data-name="${pfx}-source"] button`).dataset.v;      // the source a page starts on: its first button
  const same = h => h.title.toLowerCase().replace(/[^a-z0-9]/g, "") || h.id;
  const noun = () => C.kind === "datapack" ? "datapack" : C.kind === "plugin" ? "plugin" : "mod";

  async function open() {
    const kept = (name, start) => { markSeg(name, recall("seg-" + name) || start); if (!seg(name)) markSeg(name, start); };
    if (!seg(`${pfx}-view`)) kept(`${pfx}-view`, "installed");
    if (!seg(`${pfx}-source`)) kept(`${pfx}-source`, first);
    const token = ++C.token;
    if (!cur()) { Object.assign(C, { items: [], kind: null, error: `Create or pick a server on the Servers page to manage its ${kindArg === "datapack" ? "datapacks" : "mods and plugins"}.` }); return render(); }
    for (const online of [false, true]) {              // show what is on disk at once, then add Modrinth's update and version checks
      const r = await api("content_list", S.current, kindArg, online);
      if (token !== C.token) return;
      if (r.error) { Object.assign(C, { items: [], kind: null, error: r.error }); return render(); }
      Object.assign(C, { items: r.items, kind: r.kind, live: r.live, folder: r.folder, error: "" });
      render();
      if (!online && seg(`${pfx}-view`) === "browse" && !C.searched) search(false);     // reopened on Browse
    }
  }
  function render() {
    const browse = seg(`${pfx}-view`) === "browse" && !C.error, n = C.items.length;
    el("browse").hidden = !browse; el("list").hidden = browse || !!C.error;
    el("count").textContent = C.error ? "" : `${n} installed`;
    const ups = C.items.filter(i => i.update).length;
    el("update-all").hidden = browse || !ups;
    el("update-all").textContent = `Update all (${ups})`;
    el("add").disabled = el("recheck").disabled = el("folder").disabled = el("url-go").disabled = !!C.error;
    // Spigot and Hangar only have plugins: they are offered on a Paper server and nowhere else
    const extra = $$(`.seg[data-name="${pfx}-source"] button`).filter(b => b.dataset.v === "spigot" || b.dataset.v === "hangar");
    const lost = C.kind && C.kind !== "plugin" && extra.some(b => b.classList.contains("on"));
    if (lost || extra.some(b => b.hidden !== (C.kind !== "plugin"))) {
      extra.forEach(b => { b.hidden = C.kind !== "plugin"; });
      markSeg(`${pfx}-source`, lost ? first : seg(`${pfx}-source`));
      if (lost) { C.hits = []; C.more = false; C.searched = false; C.failed = []; }
    }
    el("q").placeholder = `Search ${SOURCE[seg(`${pfx}-source`)] || "Modrinth"} for ${noun()}s for ${cur() ? kindOf(cur()) : "your server"}…`;
    el("source-note").textContent = sourceNote(seg(`${pfx}-source`), browse ? C.failed : []);
    el("note").textContent = C.error || !C.live ? "" : C.kind === "datapack" ? "The server is running. Press Reload to apply datapack changes without a restart."
      : `The server is running. ${C.kind === "plugin" ? "Plugins" : "Mods"} you add, remove or switch off take effect after a restart.`;
    if (pfx === "dp") el("reload").disabled = !C.live;
    // The check covers what is installed, and says so: it sits with the Installed list, never beside search results.
    const bad = C.items.filter(i => i.problems.some(p => p.level === "bad")).length, warn = C.items.filter(i => i.problems.length).length - bad;
    el("health").hidden = !n || !!C.error || browse;
    el("health").className = "sh-health " + (bad ? "bad" : warn ? "warn" : "ok");
    el("health").innerHTML = `<span class="sh-dot"></span><span class="grow"><b>${bad ? `${plural(bad, noun())} won't work` : warn ? `${plural(warn, noun())} worth a look` : n === 1 ? `The installed ${noun()} fits` : `All ${n} installed ${noun()}s fit`}</b>
      <small class="muted">Checked: the ${plural(n, `installed ${noun()}`)} against ${cur() ? esc(kindOf(cur())) : "this server"}.</small></span>`;
    if (browse) {
      const all = seg(`${pfx}-source`) === "all", mc = cur()?.mc || "";
      // a result that doesn't list this Minecraft version is never one click from installing: Review opens its details first
      paint(el("results"), C.hits.map(h => hitRow(h, got(h) ? `<span class="badge-s ok">Installed</span>`
        : h.fits === false ? `<span class="badge-s warn" title="${esc(notTested(h, mc))}">Untested on ${esc(mc)}</span><button class="btn sm" data-act="review">Review…</button>`
        : `<button class="btn sm" data-act="install">Install</button>`, all)).join(""));
      el("more").hidden = !C.more;
      el("empty").hidden = C.hits.length > 0;
      el("empty-text").textContent = C.searched ? "Nothing matches that search for this server's engine and version." : `Search for a ${noun()}, or leave the box empty and press Search to see the most popular ones.`;
      return;
    }
    paint(el("list"), C.items.map(it => `<div class="up-row ct-row ${it.enabled ? "" : "off"}" data-path="${esc(it.path)}">
        <label class="toggle" title="${it.enabled ? "Switch off (kept in the folder, not loaded)" : "Switch on"}"><input type="checkbox" ${it.enabled ? "checked" : ""}><i></i></label>
        <span class="grow"><span class="t ellipsis">${esc(it.name)} <small class="muted">${esc(it.version)}</small></span><small class="muted ellipsis">${esc(it.file)}</small>
          ${it.problems.map(p => `<small class="why ${p.level}">${esc(p.text)}</small>`).join("")}</span>
        <span class="acts">${it.update ? `<button class="btn sm" data-act="update" title="Downloads ${esc(it.update.filename)} and moves the old file to the Recycle Bin">Update to ${esc(it.update.version)}</button>` : ""}
          ${C.live && C.kind === "plugin" && it.enabled && it.commands.length ? `<button class="btn ghost sm" data-act="reload" data-cmd="${esc(it.commands[0])}" title="Sends &quot;${esc(it.commands[0])} reload&quot; to the console. Only plugins with their own reload command respond; the rest need a restart.">Try reload</button>` : ""}
          <button class="icon-btn danger" data-act="remove" title="Move to the Recycle Bin">${icon.trash}</button></span></div>`).join(""));
    el("empty").hidden = n > 0;
    el("empty-text").textContent = C.error || `No ${noun()}s installed. Browse to find some, or drop files here.`;
  }
  async function search(more) {
    if (C.error) return;
    if (!more) { C.q = el("q").value.trim(); C.hits = []; C.pages = 0; }
    el("go").disabled = true;
    const asked = C.asked = (C.asked || 0) + 1, src = seg(`${pfx}-source`);
    // every site at once goes by page (each site has its own count); one site goes by how many rows are shown
    const r = await api("content_search", S.current, kindArg, C.q, src, src === "all" ? C.pages : more ? C.hits.length : 0);
    if (asked !== C.asked) return;                     // a newer search (another source, another word) is on its way
    el("go").disabled = false;
    if (r.error) return toast("Search failed", r.error, "err");
    const shown = new Set(src === "all" ? C.hits.map(same) : []);
    C.hits.push(...r.items.filter(h => !shown.has(same(h)))); C.more = r.more; C.searched = true; C.pages++; C.failed = r.failed || [];
    render();
  }
  // Spigot and Hangar have their own ids, so what is installed is matched by name there
  const got = h => C.items.some(i => i.project && i.project === h.id) || ((h.source === "spigot" || h.source === "hangar") && C.items.some(i => String(i.name).toLowerCase() === h.title.toLowerCase()));
  const install = async h => {
    const r = await api("content_install", S.current, kindArg, h.id, h.source, h.title);
    r.error ? toast("Couldn't install", r.error, "err") : pollSoon();
  };
  const item = e => C.items.find(i => i.path === e.target.closest(".ct-row")?.dataset.path);
  el("list").addEventListener("change", async e => {
    const it = item(e); if (!it) return;
    const r = await api("content_toggle", S.current, kindArg, it.path, e.target.checked);
    if (r.error) toast("Couldn't switch it", r.error, "err");
    open();
  });
  el("list").addEventListener("click", async e => {
    const b = e.target.closest("[data-act]"), it = b && item(e); if (!it) return;
    if (b.dataset.act === "remove") {
      if (!await confirmBox(`Remove ${it.name}?`, `${it.file} goes to the Recycle Bin. Its settings folder, if it has one, is left alone.`, "Remove", true)) return;
      const r = await api("content_remove", S.current, kindArg, it.path);
      if (r.error) return toast("Couldn't remove it", r.error, "err");
      toast("Moved to the Recycle Bin", it.file, "info", null, 3000);
      return open();
    }
    if (b.dataset.act === "update") {
      const r = await api("content_update", S.current, kindArg, it.path, it.update);
      return r.error ? toast("Couldn't update", r.error, "err") : pollSoon();
    }
    if (b.dataset.act === "reload") {
      const r = await api("content_reload", S.current, C.kind, b.dataset.cmd);
      r.error ? toast("Couldn't send it", r.error, "err") : toast(`Sent "${b.dataset.cmd} reload"`, "The console shows whether the plugin took it.", "info", { label: "Console", fn: () => go("console") });
    }
  });
  el("results").addEventListener("click", async e => {
    const row = e.target.closest(".up-row"), h = row && C.hits.find(x => x.id === row.dataset.id && x.source === row.dataset.source);
    if (!h) return;
    if (e.target.closest("[data-act=install]")) return install(h);
    if (await hitDetails(h, kindArg, got(h))) install(h);      // anywhere else on the row: what it is, first
  });
  el("update-all").addEventListener("click", async () => {
    const ups = C.items.filter(i => i.update);
    if (!await confirmBox(`Update ${plural(ups.length, noun())}?`, "Each newer version is downloaded and the file it replaces goes to the Recycle Bin.", "Update all", false,
      ups.slice(0, 10).map(i => `<div><b>${esc(i.name)}</b> · ${esc(i.version || "?")} → ${esc(i.update.version)}</div>`).join("") + (ups.length > 10 ? `<div>and ${ups.length - 10} more</div>` : ""))) return;
    const r = await api("content_update_all", S.current, kindArg);
    r.error ? toast("Couldn't update", r.error, "err", null, 8000) : pollSoon();
  });
  el("go").addEventListener("click", () => search(false));
  el("q").addEventListener("keydown", e => e.key === "Enter" && search(false));
  el("more").addEventListener("click", () => search(true));
  el("recheck").addEventListener("click", open);
  el("folder").addEventListener("click", () => api("open_folder", C.folder));
  el("add").addEventListener("click", async () => contentAdded(await api("content_pick", S.current)));
  const fromUrl = async () => {
    const url = el("url").value.trim(); if (!url) return el("url").focus();
    const r = await api("content_from_url", S.current, url);
    if (r.error) return toast("Couldn't use that link", r.error, "err", null, 8000);
    el("url").value = ""; pollSoon();
  };
  el("url-go").addEventListener("click", fromUrl);
  el("url").addEventListener("keydown", e => e.key === "Enter" && fromUrl());
  dropTarget($(`#page-${page}`));
  return { C, open, render, search };
}
const CT = contentPage("ct", "content", "auto"), DP = contentPage("dp", "datapacks", "datapack");
const contentRefresh = () => { if (S.page === "content") CT.open(); if (S.page === "datapacks") DP.open(); };
$("#dp-reload").addEventListener("click", async () => {
  const r = await api("content_reload", S.current, "datapack");
  r.error ? toast("Couldn't reload", r.error, "err") : toast("Reloading datapacks", "The console shows the result.", "info", { label: "Console", fn: () => go("console") });
});
// a finished install or update (the result of content_install / content_update / content_from_url)
function contentDone(r) {
  if (r.all) {
    if (r.installed.length) toast(`Updated ${plural(r.installed.length, "file")}`, r.installed.join(", "), "ok", null, 7000);
    else if (!r.failed.length) toast("Everything is up to date", "", "info", null, 3000);
    if (r.failed.length) toast(`${plural(r.failed.length, "update")} didn't work`, r.failed.join(" · "), "err", null, 12000);
    if (r.broken.length) toast("Something won't work after these updates", r.broken.slice(0, 4).join(" · "), "err", null, 15000);
  } else if (r.installed.length) toast(`Installed ${plural(r.installed.length, "file")}`, r.installed.join(", "), "ok", null, 7000);
  else if (r.skipped.length && !r.manual.length && !r.missing.length) toast("Already installed", r.skipped.join(", "), "info");
  if (r.missing.length) toast("Something it needs has no fitting version", r.missing.join(" · "), "err", null, 12000);
  if (r.manual.length) toast(`${plural(r.manual.length, "file")} can't be downloaded for you`, r.manual.map(m => m.title).join(", ") + ". The author only allows downloads from their own page.", "info",
    { label: "Open page", fn: () => api("open_url", r.manual[0].url) }, 15000);
  contentRefresh(); updatesLook(true);
}
// How many updates wait for the selected server, as numbers beside the pages in the sidebar. Python looks them up
// in the background and answers with an "updates" event; the answer is kept for six hours.
const UPD = { for: null };
function updatesShow(u) {
  if (u) HOME.upd = u;                                    // Home lists them under Needs attention
  const mine = u && u.server === S.current;
  $("#nb-content").textContent = mine && u.content ? u.content : "";
  $("#nb-datapacks").textContent = mine && u.datapacks ? u.datapacks : "";
  $("#nb-packs").textContent = mine && u.pack ? "1" : "";
}
async function updatesLook(fresh = false) {
  UPD.for = S.current;
  if (!S.current) return updatesShow(null);
  const r = await api("content_updates", S.current, fresh);
  if (!r.checking) updatesShow(r);
}
setInterval(() => updatesLook(), 6 * 3600 * 1000);
// files that were dropped or picked (the result of content_add_paths / content_pick)
function contentAdded(r) {
  if (r.error) return toast("Couldn't add the files", r.error, "err");
  const ok = r.added.filter(a => a.to), bad = r.added.filter(a => a.error), pack = r.added.find(a => a.modpack);
  if (ok.length) toast(`Added ${plural(ok.length, "file")}`, ok.map(a => `${a.name} → ${a.kind}s`).join(", "), "ok");
  if (bad.length) toast(`${plural(bad.length, "file")} left out`, bad.map(a => `${a.name}: ${a.error}`).join(" · "), "err", null, 10000);
  if (pack) toast("That's a modpack", "A modpack becomes its own server.", "info", { label: "Install it", fn: () => { go("packs"); pkFromFile(pack.modpack); } }, 10000);
  contentRefresh();
}

/* ================= Challenges ================= */
// A library of challenge plugins kept in the app's folder; on a server a challenge is its jar in plugins/.
const CH = { data: null };
async function chOpen() {
  const r = await api("challenges_list", S.current);
  if (r.error) return toast("Couldn't read the challenges", r.error, "err");
  CH.data = r; chRender();
}
function chRender() {
  const d = CH.data, c = cur(), n = d.items.length, can = !!c && d.paper;
  $("#ch-count").textContent = n ? `· ${n}${can ? ` · ${d.items.filter(i => i.on).length} on this server` : ""}` : "";
  $("#ch-note").textContent = !n ? "" : !c ? "Create or pick a server on the Servers page to switch challenges on. The guided setup has a Challenges and Manhunt style that does both."
    : !d.paper ? `${c.name} is a ${ENGINE[d.engine] || d.engine} server. Challenges are plugins, and plugins need Paper: make a Paper server, or switch this one's engine on the Servers page.`
    : d.old ? `${c.name} runs Minecraft ${d.mc}. These challenges were brought up to date for Minecraft 1.20.5 and newer, so some won't load on it.`
    : d.live ? "The server is running. A challenge you switch on is loaded the next time the server starts; switching one off needs the server stopped."
    : "Switch on the ones you want, then start the server. Players use the commands shown; most need operator rights.";
  paint($("#ch-list"), d.items.map(i => `<div class="up-row ch-row ${i.on ? "" : "off"}" data-id="${esc(i.id)}">
      <label class="toggle" title="${can ? (i.on ? "Take it off this server" : "Put it on this server") : ""}"><input type="checkbox" ${i.on ? "checked" : ""} ${can ? "" : "disabled"}><i></i></label>
      <span class="grow"><span class="t">${esc(i.title)}</span>${i.about ? `<small class="muted">${esc(i.about)}</small>` : ""}
        ${i.how ? `<small class="ch-how">${esc(i.how)}</small>` : ""}${i.warn ? `<small class="why warn">${esc(i.warn)}</small>` : ""}</span>
      ${i.always ? `<span class="badge-s warn" title="It has no start command: it is active whenever it is on the server">Runs whenever on</span>` : ""}
      ${i.needs.map(x => `<span class="badge-s info" title="Downloaded for you when you switch this on">Needs ${esc(x)}</span>`).join("")}</div>`).join(""));
  $("#ch-empty").hidden = n > 0;
  $("#ch-empty-text").textContent = "No challenges in the library yet. Press Add from a folder… and pick the folder that holds your challenge plugins (.jar files). They are copied here, and old ones are brought up to date on the way; your originals aren't changed.";
}
$("#ch-list").addEventListener("change", async e => {
  const row = e.target.closest(".ch-row"), i = row && CH.data.items.find(x => x.id === row.dataset.id);
  if (!i) return;
  const on = e.target.checked;
  if (on && i.warn && !await confirmBox(`Switch on ${i.title}?`, i.warn, "Switch on", true)) return chRender();
  if (on && i.missing.length && !await confirmBox(`${i.title} needs ${i.missing.join(" and ")}`, "CraftKit downloads the current LibsDisguises from its GitHub page into this server's plugins folder. LibsDisguises then downloads one more plugin itself, PacketEvents, the first time the server starts.", "Download and switch on")) return chRender();
  const r = await api("challenge_set", S.current, i.id, on);
  if (r.error) { toast("Couldn't do that", r.error, "err", null, 8000); return chOpen(); }
  if (r.started) return pollSoon();
  toast(on ? `${i.title} is on` : `${i.title} is off`, on ? (r.live ? "Restart the server to load it." : i.how || "It is active as soon as the server starts.") : "Its file is in the Recycle Bin.", "info", null, on ? 6000 : 3000);
  chOpen();
});
$("#ch-folder").addEventListener("click", () => api("challenges_open"));
$("#ch-import").addEventListener("click", async () => {
  const r = await api("challenges_import");
  if (r.cancelled) return;
  if (r.error) return toast("Couldn't add them", r.error, "err");
  const fixed = r.added.filter(a => a.changes.length);
  toast(`${plural(r.added.length, "challenge")} in the library`, fixed.length ? `${plural(fixed.length, "old one")} brought up to date: ${fixed.map(a => a.name).join(", ")}.` : "", "ok", null, 9000);
  if (r.skipped.length) toast(`${plural(r.skipped.length, "file")} left out`, r.skipped.map(s => `${s.file}: ${s.why}`).join(" · "), "info", null, 15000);
  chOpen();
});

/* ================= Modpacks ================= */
const PK = { hits: [], more: false, q: "", searched: false };
function pkRender() {
  $("#pk-source-note").textContent = sourceNote(seg("pk-source"));
  paint($("#pk-results"), PK.hits.map(h => hitRow(h, `<button class="btn sm" data-act="install">Create server</button>`)).join(""));
  $("#pk-more").hidden = !PK.more;
  $("#pk-empty").hidden = PK.hits.length > 0;
  if (PK.searched) $("#pk-empty-text").textContent = "No modpack matches that search.";
}
async function pkSearch(more) {
  if (!more) { PK.q = $("#pk-q").value.trim(); PK.hits = []; }
  $("#pk-go").disabled = true;
  const r = await api("pack_search", PK.q, seg("pk-source"), more ? PK.hits.length : 0);
  $("#pk-go").disabled = false;
  if (r.error) return toast("Search failed", r.error, "err");
  PK.hits.push(...r.items); PK.more = r.more; PK.searched = true;
  pkRender();
}
async function pkInstall(o, title, about) {
  const name = await promptBox("Name the new server", `${about} It gets its own folder; your other servers aren't touched.`, title, "Create server");
  if (!name) return;
  const r = await api("pack_install", { ...o, name });
  r.error ? toast("Couldn't start", r.error, "err") : pollSoon();
}
async function pkFromFile(path) {
  const info = path ? { path, name: path.split(/[\\/]/).pop().replace(/\.(mrpack|zip)$/i, "") } : await api("pack_pick");
  if (!info) return;
  if (info.error) return toast("Couldn't read that pack", info.error, "err");
  pkInstall({ path: info.path }, info.name, info.mc ? `${info.name} is a ${ENGINE[info.engine] || info.engine} pack for Minecraft ${info.mc} with ${plural(info.files, "file")}.` : "The pack is built into a new server.");
}
// the pack the selected server was made from, and a newer version of it when there is one
async function pkMine(check = false) {
  const none = !cur(), r = none ? {} : await api("pack_info", S.current, false);
  $("#pk-mine").hidden = !r.pack;
  if (!r.pack) return;
  PK.mine = r;
  const p = r.pack, from = { modrinth: "from Modrinth", curseforge: "from CurseForge", file: "installed from a file" }[p.source];
  const text = extra => { $("#pk-mine-text").textContent = `${p.name} ${p.version} · ${ENGINE[p.engine] || p.engine} ${p.mc} · ${from} · ${plural(p.files, "file")}. ${extra}`; };
  text(p.source === "file" ? "Packs from a file aren't checked for newer versions: update with a newer file." : check ? "Checking for a newer version…" : "");
  $("#pk-up").hidden = true;
  if (!check || p.source === "file") return;
  const c = await api("pack_info", S.current, true);
  if (c.error || !c.pack || PK.mine !== r) return;
  PK.mine = c;
  const u = c.update;
  text(c.note ? `Couldn't check for a newer version: ${c.note}` : !u ? "This is the newest version." : u.manual ? `Version ${u.version} is out, but its author only allows downloads from CurseForge itself. Download it there and use Update from a file.`
    : `Version ${u.version} is out.`);
  $("#pk-up").hidden = !u || !!u.manual;
  if (u) $("#pk-up").textContent = `Update to ${u.version}`;
}
const PK_UPDATE = "The worlds are backed up first. Files the pack installed are replaced by the new version's; files you changed or added yourself are kept, and the replaced files are zipped into the server's backups/packs folder.";
async function pkUpdate(path, title, mc) {
  const p = PK.mine.pack, other = !!mc && !mc.split(", ").includes(PK.mine.server_mc);
  if (!await confirmBox(`Update ${p.name} to ${title}?`, PK_UPDATE + (other ? ` This version is for Minecraft ${mc}: the server is moved to it, and its worlds can't go back to an older Minecraft afterwards.` : ""), "Update", other)) return;
  const r = await api("pack_update", S.current, path);
  r.error ? toast("Couldn't update the pack", r.error, "err", null, 9000) : pollSoon();
}
$("#pk-up").addEventListener("click", () => pkUpdate(null, PK.mine.update.version, PK.mine.update.mc));
$("#pk-up-file").addEventListener("click", async () => {
  const info = await api("pack_update_pick", S.current);
  if (!info) return;
  if (info.error) return toast("Couldn't read that pack", info.error, "err");
  if (info.name !== PK.mine.pack.name && !await confirmBox("Is this the same pack?", `This server was made from ${PK.mine.pack.name}, and the file is ${info.name}. Updating with a different pack removes the old pack's files.`, "It is the same pack", true)) return;
  pkUpdate(info.path, `${info.version || "this file"}`, info.mc);
});
$("#pk-go").addEventListener("click", () => pkSearch(false));
$("#pk-q").addEventListener("keydown", e => e.key === "Enter" && pkSearch(false));
$("#pk-more").addEventListener("click", () => pkSearch(true));
$("#pk-file").addEventListener("click", () => pkFromFile());
$("#pk-results").addEventListener("click", e => {
  const b = e.target.closest("[data-act=install]"); if (!b) return;
  const row = b.closest(".up-row");
  pkInstall({ source: row.dataset.source, project: row.dataset.id }, row.dataset.title, "The pack's newest version is downloaded and built into a new server.");
});
dropTarget($("#page-packs"));

/* ================= Worlds ================= */
const WD = { data: null, sel: null, all: false };
const fmtSize = n => n < 1048576 ? `${Math.max(1, Math.round(n / 1024))} KB` : n < 1073741824 ? `${(n / 1048576).toFixed(1)} MB` : `${(n / 1073741824).toFixed(2)} GB`;
const fmtWhen = t => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const wdWorld = () => WD.data?.worlds.find(w => w.name === WD.sel) || null;
async function wdOpen() {
  if (noServer("#wd-empty", "#wd-empty-text", "manage its worlds")) { WD.data = null; $("#wd-list").innerHTML = ""; $("#wd-options").hidden = true; $("#wd-note").textContent = ""; return; }
  const r = await api("worlds_list", S.current);
  if (r.error) return toast("Couldn't read the worlds", r.error, "err");
  WD.data = r;
  if (!wdWorld()) WD.sel = r.worlds[0]?.name || null;
  wdRender();
}
function wdRender() {
  const d = WD.data; if (!d) return;
  const h = d.helpers, paper = d.engine === "paper";
  $("#wd-count").textContent = d.worlds.length ? `· ${d.worlds.length}` : "";
  $("#wd-note").innerHTML = !d.active_exists && d.worlds.length ? `The server is set to load <b>${esc(d.active)}</b>, which doesn't exist yet. It is created the next time the server starts.`
    : paper && !h.multiverse ? `Paper loads one world at a time. To keep several loaded at once (and switch between them in game), install Multiverse-Core. <button class="btn sm" id="wd-mv-install">Install Multiverse-Core</button>`
    : !paper ? `${ENGINE[d.engine] || "This engine"} loads one world at a time: the active one. The others wait on disk.` : "";
  paint($("#wd-list"), d.worlds.map(w => `<div class="up-row sv-row wd-row ${w.name === WD.sel ? "sel" : ""}" data-name="${esc(w.name)}"><span class="sv-pick"></span>
      <span class="grow"><span class="t ellipsis">${esc(w.name)}</span><small class="muted ellipsis">${[w.version && "Minecraft " + w.version, fmtSize(w.size), w.last_played ? "played " + fmtWhen(w.last_played) : "", w.folders.length > 1 ? "with its Nether and End" : ""].filter(Boolean).map(esc).join(" · ")}</small></span>
      <span class="acts">${paper && h.multiverse && d.live && !w.active ? `<button class="btn ghost sm" data-act="load">Load</button><button class="btn ghost sm" data-act="unload">Unload</button>` : ""}
        ${w.active ? "" : `<button class="btn ghost sm" data-act="activate">Make active</button>`}<button class="btn ghost sm" data-act="backup">Back up</button><button class="btn ghost sm danger" data-act="delete">Delete</button></span>
      ${w.active ? `<span class="badge-s ok">Active</span>` : ""}</div>`).join(""));
  $("#wd-empty").hidden = d.worlds.length > 0;
  $("#wd-empty-text").textContent = "No world yet. One is made the first time the server starts.";
  const mvNew = paper && h.multiverse && d.live;
  $("#wd-new-env-field").hidden = !mvNew;
  $("#wd-new-hint").textContent = mvNew ? "Multiverse creates the world now and keeps it loaded beside the others." : d.live ? "The server is running, so the new world can't be loaded now. Stop the server first."
    : "The world is made the next time the server starts, and becomes the active one. The current world stays on disk.";
  $("#wd-create").disabled = d.live && !mvNew;
  wdInspector();
}
function wdInspector() {
  const w = wdWorld(), d = WD.data;
  $("#wd-options").hidden = !w; $("#insp-toggle").hidden = S.page !== "worlds" || !w;
  if (!w) return;
  if (WD.trimFor !== w.name) { WD.trimFor = w.name; $("#wd-tr-run").hidden = true; $("#wd-tr-result").textContent = ""; }
  $("#wd-tr-run").disabled = d.live; $("#wd-tr-run").title = d.live ? "Stop the server first" : "";
  $("#wd-sel").textContent = `${w.name}${d.live && (w.active || d.helpers.multiverse) ? " · changes apply now" : d.live ? " · stop the server to change it" : ""}`;
  if (![$("#wd-x"), $("#wd-y"), $("#wd-z")].includes(document.activeElement) && w.spawn) [$("#wd-x").value, $("#wd-y").value, $("#wd-z").value] = w.spawn;
  const shown = w.rules.filter(r => WD.all || r.label);
  $("#wd-rules").innerHTML = shown.map(r => r.kind === "bool"
    ? `<label class="toggle" title="${esc(r.rule)}"><input type="checkbox" data-rule="${esc(r.rule)}" ${r.value ? "checked" : ""}><i></i><span>${esc(r.label || r.rule.replace(/^minecraft:/, ""))}</span></label>`
    : `<label class="wd-rule" title="${esc(r.rule)}"><span>${esc(r.label || r.rule.replace(/^minecraft:/, ""))}</span><input type="number" data-rule="${esc(r.rule)}" value="${esc(r.value)}"></label>`).join("")
    || `<small class="muted">${w.broken ? "This world's level.dat can't be read." : "Start the server once to see this world's rules."}</small>`;
  $("#wd-more").textContent = WD.all ? "Show the common rules only" : `Show every rule (${w.rules.length})`;
  $("#wd-more").hidden = !w.rules.length;
  // pre-generation needs Chunky, and a running server to do the work
  const h = d.helpers;
  $("#wd-pg-need").hidden = h.chunky; $("#wd-pg").hidden = !h.chunky;
  $("#wd-pg-need-text").textContent = h.can_install ? "Generating the map ahead of time stops the lag when players explore. It needs the free Chunky add-on." : "Pre-generating needs the Chunky add-on, which a Vanilla server can't load. Switch to Paper, Fabric, Forge or NeoForge to use it.";
  $("#wd-pg-install").hidden = !h.can_install;
  $("#wd-pg-start").disabled = !d.live;
  $("#wd-pg-start").title = d.live ? "" : "Start the server first: it does the generating";
  wdPregen(d.pregen);
  $("#wd-pg-radius").dispatchEvent(new Event("input"));
}
function wdPregen(p) {
  if (WD.data) WD.data.pregen = p;
  $("#wd-pg-prog").hidden = !p; $("#wd-pg-cancel").hidden = !p || p.done;
  if (!p) return;
  $("#wd-pg-bar").style.width = p.percent + "%";
  $("#wd-pg-text").textContent = p.done ? `Finished ${p.world}.` : `${p.world}: ${p.percent.toFixed(1)}% done${p.eta ? `, about ${p.eta} left` : ""}`;
}
async function wdEdit(rules, spawn) {
  const r = await api("world_edit", S.current, WD.sel, rules, spawn);
  if (r.error) { toast("Couldn't change it", r.error, "err"); return wdOpen(); }
  toast("Saved", r.live ? "Sent to the running server." : "", "info", null, 2000);
  if (r.world) Object.assign(wdWorld(), r.world);
  else if (rules) for (const [k, v] of Object.entries(rules)) wdWorld().rules.find(x => x.rule === k).value = v;
  if (spawn && r.live) wdWorld().spawn = spawn;
}
$("#wd-list").addEventListener("click", async e => {
  const row = e.target.closest(".wd-row"); if (!row) return;
  const name = row.dataset.name, act = e.target.closest("[data-act]")?.dataset.act;
  if (!act) { WD.sel = name; return wdRender(); }
  if (act === "backup") { const r = await api("backup_now", S.current, WD.data.worlds.find(w => w.name === name).folders); return r.error ? toast("Couldn't back up", r.error, "err") : pollSoon(); }
  if (act === "load" || act === "unload") { const r = await api("world_mv", S.current, act, name); return r.error ? toast("Couldn't do that", r.error, "err") : toast(act === "load" ? "Loading" : "Unloading", name, "info", null, 2500); }
  if (act === "activate") {
    const r = await api("world_activate", S.current, name);
    if (r.error) return toast("Couldn't switch", r.error, "err");
    toast(`${name} is now the active world`, "It loads the next time the server starts.", "ok");
  }
  if (act === "delete") {
    if (!await confirmBox(`Delete the world ${name}?`, "It is backed up first, then moved to the Recycle Bin together with its Nether and End.", "Delete", true)) return;
    const r = await api("world_delete", S.current, name);
    if (r.error) return toast("Couldn't delete it", r.error, "err");
    toast("World deleted", "A backup was made first; it is on the Backups page.", "info", { label: "Backups", fn: () => go("backups") });
  }
  wdOpen();
});
$("#wd-note").addEventListener("click", async e => {
  if (!e.target.closest("#wd-mv-install")) return;
  const r = await api("content_install", S.current, "auto", "multiverse-core", "modrinth", "Multiverse-Core");
  r.error ? toast("Couldn't install", r.error, "err") : pollSoon();
});
$("#wd-pg-install").addEventListener("click", async () => {
  const r = await api("content_install", S.current, "auto", "chunky", "modrinth", "Chunky");
  r.error ? toast("Couldn't install", r.error, "err") : pollSoon();
});
$("#wd-new").addEventListener("click", () => { $("#wd-form").hidden = !$("#wd-form").hidden; $("#wd-import").hidden = true; if (!$("#wd-form").hidden) { if (!seg("wd-new-env")) markSeg("wd-new-env", "normal"); $("#wd-new-name").focus(); } });
$("#wd-new-cancel").addEventListener("click", () => { $("#wd-form").hidden = true; });
/* ----- import a single-player world ----- */
async function wdSources() {
  $("#wd-imp-text").textContent = "Looking for single-player worlds…";
  const r = await api("world_sources", S.current);
  if (r.error) return toast("Couldn't look for worlds", r.error, "err");
  $("#wd-imp-text").textContent = r.worlds.length ? `Single-player worlds in ${r.launcher} and your CraftKit game setups. Importing copies one into this server's folder; the original stays where it is.`
    : `No single-player worlds were found in ${r.launcher}. Pick a world's folder or a zip instead.`;
  paint($("#wd-imp-list"), r.worlds.map(w => `<div class="up-row busy" data-path="${esc(w.path)}"><span class="grow"><span class="t ellipsis">${esc(w.title)}</span>
      <small class="muted ellipsis">${[w.title !== w.name && w.name, w.version && "Minecraft " + w.version, fmtSize(w.size), w.last_played ? "played " + fmtWhen(w.last_played) : ""].filter(Boolean).map(esc).join(" · ")}</small></span>
      ${w.newer ? `<span class="badge-s bad" title="This server runs Minecraft ${esc(r.mc)}, which can't open a newer world">Newer than this server</span>` : `<button class="btn sm" data-act="import">Import</button>`}</div>`).join(""));
}
async function wdImport(path, sure = false) {
  const r = await api("world_import", S.current, path, "", sure);
  if (r.ask) return await confirmBox("Import this world?", r.ask, "Import") && wdImport(path, true);
  if (r.error) return toast("Couldn't import it", r.error, "err", null, 10000);
  $("#wd-import").hidden = true; pollSoon();
}
$("#wd-imp").addEventListener("click", () => { $("#wd-import").hidden = !$("#wd-import").hidden; $("#wd-form").hidden = true; if (!$("#wd-import").hidden) wdSources(); });
$("#wd-imp-close").addEventListener("click", () => { $("#wd-import").hidden = true; });
$("#wd-imp-list").addEventListener("click", e => { const b = e.target.closest("[data-act]"); if (b) wdImport(b.closest(".up-row").dataset.path); });
for (const zip of [true, false]) $(zip ? "#wd-imp-zip" : "#wd-imp-folder").addEventListener("click", async () => { const p = await api("world_pick", zip); if (p) wdImport(p); });
$("#wd-create").addEventListener("click", async () => {
  const name = $("#wd-new-name").value.trim(), seed = $("#wd-new-seed").value.trim(), d = WD.data;
  if (!/^[A-Za-z0-9_-]{1,40}$/.test(name)) { $("#wd-new-name").focus(); return toast("Give the world a name", "Letters, digits, - and _ only.", "info", null, 3000); }
  if (d.worlds.some(w => w.name.toLowerCase() === name.toLowerCase())) return toast("A world with that name exists", "", "info", null, 3000);
  const mv = d.engine === "paper" && d.helpers.multiverse && d.live;
  const r = mv ? await api("world_mv", S.current, "create", name, seg("wd-new-env"), seed) : await api("world_activate", S.current, name, seed);
  if (r.error) return toast("Couldn't create it", r.error, "err");
  toast(mv ? `Creating ${name}` : `${name} will be created`, mv ? "The console shows when it is ready." : "Start the server to generate it.", "ok");
  $("#wd-form").hidden = true; $("#wd-new-name").value = $("#wd-new-seed").value = "";
  setTimeout(wdOpen, mv ? 6000 : 0);
});
$("#wd-rules").addEventListener("change", e => {
  const el = e.target.closest("[data-rule]"); if (!el) return;
  if (el.type === "number" && !/^-?\d+$/.test(el.value.trim())) return wdInspector();
  wdEdit({ [el.dataset.rule]: el.type === "checkbox" ? el.checked : +el.value });
});
$("#wd-more").addEventListener("click", () => { WD.all = !WD.all; wdInspector(); });
$("#wd-spawn").addEventListener("click", () => {
  const p = [$("#wd-x"), $("#wd-y"), $("#wd-z")].map(i => Math.round(+i.value));
  if (p.some(Number.isNaN)) return toast("Type three whole numbers", "X, Y and Z.", "info", null, 2500);
  wdEdit(null, p);
});
$("#wd-pg-radius").addEventListener("input", e => {
  const r = +e.target.value, chunks = Math.round((2 * r / 16) ** 2);
  $("#wd-pg-val").textContent = `${r.toLocaleString()} blocks · about ${fmtN(chunks)} chunks`;
});
$("#wd-pg-start").addEventListener("click", async () => {
  const w = wdWorld(), radius = +$("#wd-pg-radius").value;
  if (radius > 4000 && !await confirmBox("That's a big area", `About ${fmtN(Math.round((2 * radius / 16) ** 2))} chunks. It can take a long time and several GB of disk space. The server stays usable meanwhile.`, "Start")) return;
  const world = WD.data.engine === "paper" ? w.name : "minecraft:overworld";
  const r = await api("pregen", S.current, "start", { world, radius, x: w.spawn?.[0] || 0, z: w.spawn?.[2] || 0, border: $("#wd-pg-border").checked });
  if (r.error) return toast("Couldn't start", r.error, "err");
  wdPregen({ world, percent: 0, eta: "", done: false }); pollSoon();
});
$("#wd-pg-cancel").addEventListener("click", async () => { const r = await api("pregen", S.current, "cancel"); if (r.error) toast("Couldn't cancel", r.error, "err"); else wdPregen(null); });

/* ================= Backups ================= */
const BK = { data: null };
async function bkOpen() {
  if (noServer("#bk-empty", "#bk-empty-text", "back up its worlds")) { BK.data = null; $("#bk-list").innerHTML = ""; $("#bk-count").textContent = ""; $("#bk-first").hidden = true; return; }
  const r = await api("backups_list", S.current);
  if (r.error) return toast("Couldn't read the backups", r.error, "err");
  BK.data = r; bkRender();
}
function bkRender() {
  const d = BK.data; if (!d) return;
  $("#bk-count").textContent = d.items.length ? `· ${d.items.length} · ${fmtSize(d.total)}` : "";
  $("#bk-every").value = String(d.every); $("#bk-keep").value = d.keep; $("#bk-keep-val").textContent = d.keep;
  $("#bk-copy").textContent = d.copy_to || "Nowhere else yet."; $("#bk-copy-clear").hidden = !d.copy_to;
  $("#bk-note").textContent = d.every && !d.live ? "Automatic backups are on. They start once the server is running." : "";
  const tag = b => b.auto ? `<span class="badge-s run">Automatic</span>` : b.label ? `<span class="badge-s">${esc(b.label.replace(/-/g, " "))}</span>` : `<span class="badge-s info">Yours</span>`;
  paint($("#bk-list"), d.items.map(b => `<div class="up-row bk-row" data-path="${esc(b.path)}">
      <span class="grow"><span class="t">${esc(fmtWhen(b.when))}</span><small class="muted ellipsis">${esc(b.worlds.join(", "))}</small></span>
      <span class="acts"><button class="btn ghost sm" data-act="restore">Restore</button><button class="icon-btn danger" data-act="delete" title="Move to the Recycle Bin">${icon.trash}</button></span>
      ${tag(b)}<span class="num">${fmtSize(b.size)}</span></div>`).join(""));
  $("#bk-empty").hidden = d.items.length > 0;
  $("#bk-first").hidden = d.items.length > 0;
  $("#bk-empty-text").textContent = "No backups yet. A backup is a zipped copy of this server's worlds that you can go back to. Make the first one now, and switch on automatic backups on the right.";
  $("#bk-keep-note").textContent = `Counts automatic backups only: when a new one is made, the oldest beyond this number are deleted.${d.every ? "" : " Automatic backups are off, so nothing is deleted now."} Backups you make yourself are never deleted for you.`;
}
const bkNow = async () => { const r = await api("backup_now", S.current); r.error ? toast("Couldn't back up", r.error, "err") : pollSoon(); };
$("#bk-now").addEventListener("click", bkNow);
$("#bk-first").addEventListener("click", bkNow);
$("#bk-list").addEventListener("click", async e => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  const item = BK.data.items.find(x => x.path === b.closest(".bk-row").dataset.path);
  if (b.dataset.act === "delete") {
    if (!await confirmBox("Delete this backup?", `${fmtWhen(item.when)} · ${fmtSize(item.size)}. It goes to the Recycle Bin.`, "Delete", true)) return;
    const r = await api("backup_delete", S.current, item.path);
    if (r.error) toast("Couldn't delete it", r.error, "err");
    return bkOpen();
  }
  if (!await confirmBox(`Go back to ${fmtWhen(item.when)}?`, `${item.worlds.join(", ")} will be replaced by this backup. The worlds as they are now are backed up first, then moved to the Recycle Bin.`, "Restore")) return;
  const r = await api("backup_restore", S.current, item.path);
  r.error ? toast("Couldn't restore", r.error, "err") : pollSoon();
});
const bkSchedule = async () => {
  const r = await api("backup_schedule", S.current, +$("#bk-every").value, +$("#bk-keep").value);
  if (r.error) return toast("Couldn't save", r.error, "err");
  toast(+$("#bk-every").value ? "Automatic backups are on" : "Automatic backups are off", +$("#bk-every").value ? `Keeping the newest ${$("#bk-keep").value}.` : "", "info", null, 2500);
  bkOpen();
};
$("#bk-every").addEventListener("change", bkSchedule);
$("#bk-keep").addEventListener("input", e => { $("#bk-keep-val").textContent = e.target.value; });
$("#bk-keep").addEventListener("change", bkSchedule);
$("#bk-copy-choose").addEventListener("click", async () => {
  const r = await api("backup_copy_set", S.current, true);
  if (r.error) return toast("Couldn't set it", r.error, "err");
  if (!r.cancelled) { toast("Backups will also be copied", r.copy_to, "ok"); bkOpen(); }
});
$("#bk-copy-clear").addEventListener("click", async () => { await api("backup_copy_set", S.current, false); toast("No longer copying backups elsewhere", "The copies already made stay where they are.", "info"); bkOpen(); });
$("#bk-folder").addEventListener("click", () => BK.data && api("open_folder", BK.data.folder));

/* ================= Connect ================= */
const CN = { data: null, token: 0 };
const copyText = (text, what = "Copied") => { api("copy_text", text); toast(what, text, "info", null, 2000); };
async function cnOpen() {
  const none = noServer("#cn-empty", "#cn-empty-text", "see how players can join it");
  $("#cn-body").hidden = none;
  if (none) return;
  const token = ++CN.token;
  for (const look of [false, true]) {                  // addresses at once; the router's answer a moment later
    if (look) $("#cn-upnp-text").textContent = "Asking the router…";
    const r = await api("network_status", S.current, look);
    if (token !== CN.token) return;
    if (r.error) return toast("Couldn't read the network", r.error, "err");
    CN.data = { ...r, looked: look };
    cnRender();
  }
}
function cnRender() {
  const d = CN.data; if (!d) return;
  const port = d.port === 25565 ? "" : ":" + d.port, open = d.forwarded_to === d.lan_ip;
  $("#cn-note").textContent = d.live ? "" : "The server is stopped, so nobody can join right now. These are the addresses it will have.";
  const row = (title, addr, sub, extra = "") => `<div class="cn-addr"><div class="grow"><b>${title}</b> ${extra}<p class="muted">${sub}</p></div>
    ${addr ? `<code>${esc(addr)}</code><button class="btn ghost sm" data-copy="${esc(addr)}">Copy</button>` : ""}</div>`;
  const tunnels = Object.values(d.tunnels).filter(t => t.address);
  const pub = d.public_ip ? d.public_ip + port : "", tested = CN.test && CN.test.addr === pub ? CN.test : null;
  // Running isn't the same as reachable: say which address a friend elsewhere should get, or why there isn't one yet.
  // A tunnel is its own way in, whatever the router does.
  const tname = t => t.kind === "playit" ? "playit.gg" : "ngrok";
  const out = tunnels.length ? { cls: "ok", head: `Friends outside your home can join through ${tname(tunnels[0])}`, sub: "Send them the tunnel address below.", copy: tunnels[0].address }
    : tested?.online ? { cls: "ok", head: "Friends outside your home can use your public address", sub: `It answered a test from outside ${fmtWhen(tested.when)}.`, copy: pub }
    : tested ? { cls: "bad", head: "Friends outside your home can't join yet", sub: `A test from outside got no answer ${fmtWhen(tested.when)}. A tunnel gets around a closed port, a firewall and a provider without a public address.`, act: "Set up outside access" }
    : !d.looked ? { cls: "", head: "Checking your router…", sub: "" }
    : !d.router ? { cls: "warn", head: "Outside access is unknown", sub: "The router didn't answer, so CraftKit can't tell whether the port is open.", act: "Set up outside access" }
    : open ? { cls: "warn", head: "Outside access hasn't been checked", sub: "The port is open on your router. A test from outside shows whether a friend can really reach it.", act: "Check access" }
    : { cls: "warn", head: "Friends outside your home can't join yet", sub: "The port isn't open on your router and no tunnel is running. Players on your home network can join.", act: "Set up outside access" };
  $("#cn-outside").className = `sh-health cn-outside ${out.cls}`;
  $("#cn-outside").innerHTML = `<span class="sh-dot"></span><span class="grow"><b>${esc(out.head)}</b>${out.sub ? `<small class="muted">${esc(out.sub)}</small>` : ""}</span>
    ${out.copy ? `<button class="btn sm" data-copy="${esc(out.copy)}">Copy join address</button>` : out.act ? `<button class="btn sm" data-outside="1">${esc(out.act)}</button>` : ""}`;
  const usable = tested ? tested.online : open;
  $("#cn-addresses").innerHTML = row("On this PC", "localhost" + port, "For you, when Minecraft runs on the same computer as the server.")
    + row("On your home network", d.lan_ip + port, "For anyone on the same Wi-Fi or router as this PC.")
    + row("From outside your home", usable ? pub : "", !d.looked ? "Asking the router…" : !d.router ? "The router didn't answer, so its public address isn't known. " + esc(d.router_note)
      : open ? `${esc(pub)} · friends outside your home use this. The port is open on your router.` : `${esc(pub || "Your public address")} only works once the port is open on your router (Port forwarding), so it isn't one to send yet.`,
      d.looked && d.router ? `<span class="badge-s ${open ? "ok" : "warn"}">${open ? "Port open" : "Not usable yet"}</span>` : "")
    + (d.ddns.on ? row("With your own name", open ? d.ddns.host + port : "", `${open ? "" : esc(d.ddns.host + port) + " · "}Stays the same when your public address changes. Like the address above, it needs the port open on your router.`) : "")
    + tunnels.map(t => row(`Through ${tname(t)}`, t.address, "Works from anywhere, without touching the router.", `<span class="badge-s ok">Tunnel on</span>`)).join("");
  $("#cn-test-last").hidden = !tested;
  if (tested) {
    $("#cn-test-last").className = `cn-test-last ${tested.online ? "ok" : "bad"}`;
    $("#cn-test-last").textContent = `Last test, ${fmtWhen(tested.when)}: ${tested.online ? `reachable${tested.version ? " · " + tested.version : ""}` : "no answer"}.`;
  }
  ddRender();
  const b = $("#cn-upnp");
  b.disabled = !d.looked || !d.router;
  b.textContent = open ? "Close port" : "Open port";
  b.dataset.on = open ? "0" : "1";
  $("#cn-upnp-head").textContent = `Port ${d.port} on your router`;
  $("#cn-upnp-text").textContent = !d.looked ? "Asking the router…"
    : !d.router ? "CraftKit couldn't reach the router's automatic port forwarding (UPnP). Switch UPnP on in the router's settings, forward the port by hand to " + d.lan_ip + ", or use a tunnel."
    : open ? "Open, and pointing at this PC. CraftKit closes it again when the server stops."
    : d.forwarded_to ? `The router sends this port to ${d.forwarded_to}, which isn't this PC (${d.lan_ip}). Opening it here points it at this PC.`
    : "Closed. Opening it lets friends outside your home join. Windows may also ask to let Java through the firewall the first time.";
  for (const kind of ["playit", "ngrok"]) {
    const t = d.tunnels[kind], on = ["starting", "claim", "on"].includes(t.state), badge = $(`#cn-${kind}-badge`);
    badge.textContent = { off: "Off", starting: "Starting", claim: "Needs linking", on: "On", error: "Stopped" }[t.state];
    badge.className = "badge-s " + ({ on: "ok", claim: "warn", starting: "run", error: "bad" }[t.state] || "");
    const needsToken = kind === "ngrok" && !d.has_ngrok_token && !on;
    $(`#cn-${kind}`).textContent = on ? "Stop" : needsToken ? "Add authtoken…" : "Start";
    $(`#cn-${kind}`).dataset.setup = needsToken ? "1" : "";
    $(`#cn-${kind}-copy`).hidden = !t.address;
    $(`#cn-${kind}-text`).textContent = t.state === "error" ? t.error
      : t.state === "on" ? `Players join with ${t.address}`
      : t.state === "claim" ? "Link this PC to your playit.gg account in the browser, then add a Minecraft Java tunnel there."
      : t.state === "starting" ? "Connecting…"
      : kind === "playit" ? "Free, and made for game servers. The first start downloads its small agent program and asks you to link it to a playit.gg account in your browser."
      : d.has_ngrok_token ? "Uses your ngrok account. The address changes every time on the free plan." : "Needs your own ngrok authtoken: add it under Settings › Downloads. ngrok asks for a card on file for this kind of tunnel.";
  }
  $("#cn-playit-link").hidden = d.tunnels.playit.state !== "claim";
}
$("#cn-refresh").addEventListener("click", cnOpen);
$("#cn-addresses").addEventListener("click", e => { const b = e.target.closest("[data-copy]"); if (b) copyText(b.dataset.copy, "Address copied"); });
$("#cn-outside").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.copy) return copyText(b.dataset.copy, "Join address copied");
  cnTab(1); $(".pages").scrollTop = 0;                  // Port forwarding: opening the port, the test (which says what it sends where), tunnels after it
  (CN.data?.forwarded_to === CN.data?.lan_ip ? $("#cn-test") : $("#cn-upnp")).focus();
});
$("#cn-upnp").addEventListener("click", async e => {
  const on = e.target.dataset.on === "1", d = CN.data;
  if (on && !await confirmBox(`Open port ${d.port} on your router?`, "Anyone who knows your public address can then reach the Minecraft server on this PC. Switch on the whitelist if only friends should join. CraftKit closes the port again when the server stops.", "Open port")) return;
  e.target.disabled = true;
  const r = await api("upnp_set", S.current, on);
  if (r.error) toast(on ? "The router didn't open the port" : "The router didn't close the port", r.error, "err", null, 9000);
  else toast(on ? "Port opened" : "Port closed", on ? `Friends can join with ${r.public_ip}${d.port === 25565 ? "" : ":" + d.port}` : "", "ok");
  cnOpen();
});
$("#cn-test").addEventListener("click", async e => {
  const d = CN.data, addr = d?.public_ip ? d.public_ip + (d.port === 25565 ? "" : ":" + d.port) : "";
  if (!addr) return toast("No public address to test", "The router didn't report one. Use a tunnel, or check the router.", "info");
  if (!d.live) return toast("Start the server first", "A stopped server can't answer the test.", "info");
  e.target.disabled = true; e.target.textContent = "Testing…";
  const r = await api("reach_test", addr);
  e.target.disabled = false; e.target.textContent = "Run test";
  if (r.error) return toast("The test couldn't run", r.error, "err");
  CN.test = { addr, online: !!r.online, version: r.version || "", when: Date.now() / 1000 }; cnRender();
  r.online ? toast("Reachable from outside", `${addr} answered${r.version ? " · " + r.version : ""}.`, "ok", null, 8000)
    : toast("Not reachable from outside", "The port is closed, the firewall is blocking Java, or your provider doesn't give you a public address. A tunnel gets around all three.", "err", null, 12000);
});
for (const kind of ["playit", "ngrok"]) {
  $(`#cn-${kind}`).addEventListener("click", async e => {
    if (e.currentTarget.dataset.setup) return setShow("#set-ng");
    const on = ["starting", "claim", "on"].includes(CN.data.tunnels[kind].state);
    const r = on ? await api("tunnel_stop", kind) : await api("tunnel_start", kind, S.current);
    if (r.error) return toast("Couldn't start the tunnel", r.error, "err", kind === "ngrok" ? { label: "Settings", fn: () => setShow("#set-ng") } : null);
    pollSoon(); setTimeout(cnOpen, 800);
  });
  $(`#cn-${kind}-copy`).addEventListener("click", () => copyText(CN.data.tunnels[kind].address, "Address copied"));
}
$("#cn-playit-link").addEventListener("click", () => api("open_url", CN.data.tunnels.playit.claim));

/* ----- a name that follows the public address (DuckDNS) ----- */
function ddRender() {
  const d = CN.data?.ddns; if (!d) return;
  $("#dd-on").checked = d.on;
  if (document.activeElement !== $("#dd-name")) $("#dd-name").value = d.name;
  $("#dd-state").textContent = d.on ? `On. ${d.host} is updated every five minutes while CraftKit is open.` : d.name && d.has_token ? "Off. Switching on sends your public address, name and token to DuckDNS every five minutes."
    : `Off. Save ${!d.name && !d.has_token ? "your name and token" : !d.name ? "your name" : "your token"} above first.`;
  $("#dd-on").disabled = !d.on && !(d.name && d.has_token);
  $("#dd-token-note").textContent = d.has_token ? "A token is saved. Paste a new one to replace it." : "Shown at the top of duckdns.org after you sign in. It is kept on this PC and only ever sent to DuckDNS.";
  $("#dd-token-clear").hidden = !d.has_token;
  $("#dd-last").textContent = !d.last.when ? "Not updated yet." : d.last.ok ? `Worked ${fmtWhen(d.last.when)}.` : `Failed ${fmtWhen(d.last.when)}: ${d.last.error}`;
  $("#dd-now").disabled = !(d.name && d.has_token);
}
async function ddSet(changes, done) {
  const r = await api("ddns_set", changes);
  if (r.error) { toast("Couldn't change it", r.error, "err"); return ddRender(); }
  CN.data.ddns = r; cnRender();
  if (done) toast(done, "", "info", null, 2000);
  if (r.on && r.last.ok === false) toast("DuckDNS didn't take the update", r.last.error, "err", null, 9000);
}
$("#dd-on").addEventListener("change", async e => {
  if (e.target.checked && !await confirmBox("Keep the name up to date?", "CraftKit will contact duckdns.org every five minutes while it is open, so the name keeps pointing at your home's public address. DuckDNS sees that address, your name and your token.", "Switch on")) { e.target.checked = false; return; }
  ddSet({ on: e.target.checked });
});
$("#dd-name-save").addEventListener("click", () => ddSet({ name: $("#dd-name").value.trim() }, "Name saved"));
$("#dd-name").addEventListener("keydown", e => e.key === "Enter" && $("#dd-name-save").click());
$("#dd-token-save").addEventListener("click", async () => {
  const token = $("#dd-token").value.trim(); if (!token) return $("#dd-token").focus();
  await ddSet({ token }, "Token saved"); $("#dd-token").value = "";
});
$("#dd-token-clear").addEventListener("click", () => ddSet({ token: "" }, "Token removed"));
$("#dd-now").addEventListener("click", async e => {
  e.target.disabled = true;
  CN.data.ddns = await api("ddns_now"); cnRender();
  const last = CN.data.ddns.last;
  last.ok ? toast("Name updated", CN.data.ddns.host, "ok", null, 3000) : toast("DuckDNS didn't take the update", last.error, "err", null, 9000);
});

/* ================= Performance ================= */
const PF = { timer: null, busy: false };
function spark(svg, values, top) {                     // a tiny line chart of the last few minutes, redrawn in place
  const v = values.filter(x => x != null), [area, line] = svg.children;
  if (v.length < 2) { area.setAttribute("d", ""); line.setAttribute("d", ""); return; }
  const hi = Math.max(top, ...v), pts = v.map((y, i) => `${(i / (v.length - 1) * 120).toFixed(1)},${(30 - y / hi * 28).toFixed(1)}`);
  area.setAttribute("d", `M0,32 L${pts.join(" L")} L120,32Z`);
  line.setAttribute("d", `M${pts.join(" L")}`);
}
const PF_TILES = ["Ticks per second", "Time per tick", "Processor", "Memory", "Players", "Up for"];
function pfOpen() { lgPoll(); clearInterval(PF.timer); PF.timer = setInterval(pfTick, 3000); pfTick(); }
async function pfTick() {
  if (S.page !== "perf") { clearInterval(PF.timer); PF.timer = null; return; }
  if (PF.busy || document.visibilityState !== "visible") return;
  PF.busy = true;
  let t; try { t = await api("telemetry_get"); } finally { PF.busy = false; }
  const up = t.state === "running";
  $("#pf-lag").hidden = !up;
  $("#pf-empty").hidden = up; $("#pf-tiles").hidden = !up; $("#pf-players-card").hidden = !up || !t.players.length;
  $("#pf-note").textContent = !up ? "" : t.tps == null && t.history.length > 3
    ? (["forge", "neoforge", "paper"].includes(t.engine) ? "Waiting for the server to report its tick speed…" : "This Minecraft version doesn't report its tick speed in the console (it needs 1.20.3 or newer), so only processor and memory are shown.")
    : "";
  $("#pf-alerts").hidden = !t.alerts.length;
  setHtml($("#pf-alerts"), t.alerts.map(a => `<div class="pf-alert" data-key="${a.key}"><b>${esc(a.title)}</b><span>${esc(a.text)}</span></div>`).join(""));
  if (!up) return;
  const h = t.history, col = k => h.map(x => x[k]);
  // the tiles are built once; every tick only changes their numbers and charts, so nothing flashes
  const box = $("#pf-tiles");
  if (!box.childElementCount) box.innerHTML = PF_TILES.map((label, i) => `<div class="sh-tile"><div class="sh-tl">${label}</div><div class="sh-big"></div><div class="sh-sub ellipsis"></div>
    ${i < 5 ? '<svg class="spark" viewBox="0 0 120 32" preserveAspectRatio="none"><path class="area"/><path class="line"/></svg>' : ""}</div>`).join("");
  const tile = (big, sub, values, top) => ({ big, sub, values, top });
  const tpsWord = t.tps == null ? "" : t.tps >= 19.5 ? "running smoothly" : t.tps >= 15 ? "a little behind" : "struggling";
  [
    tile(t.tps == null ? "–" : t.tps.toFixed(1), t.tps == null ? "not reported" : `of 20 · ${tpsWord}`, col("tps"), 20),
    tile(t.mspt == null ? "–" : t.mspt.toFixed(1) + " ms", t.mspt == null ? "not reported" : "under 50 ms keeps 20 TPS", col("mspt"), 50),
    tile(t.cpu == null ? "–" : Math.round(t.cpu) + "%", "of this PC, used by the server", col("cpu"), 100),
    tile(t.ram_mb == null ? "–" : fmtRam(t.ram_mb), t.ram_max_mb ? `allowed up to ${fmtRam(t.ram_max_mb)}, plus Java's own overhead` : "", col("ram"), t.ram_max_mb || 1024),
    tile(String(t.players.length), t.players.length ? "online now" : "nobody online", col("players"), 5),
    tile(fmtUp(t.uptime), "since the server started"),
  ].forEach((d, i) => {
    const el = box.children[i];
    $(".sh-big", el).textContent = d.big; $(".sh-sub", el).textContent = d.sub;
    if (d.values) spark($(".spark", el), d.values, d.top);
  });
  $("#pf-online").textContent = `· ${t.players.length}`;
  setHtml($("#pf-players"), t.players.map(n => `<div class="up-row pl-row" data-name="${esc(n)}"><span class="pl-face">${esc(n[0].toUpperCase())}</span><span class="grow"><span class="t">${esc(n)}</span></span>
    <span class="num">${t.pings[n] != null ? t.pings[n] + " ms" : t.spark ? "measuring…" : ""}</span></div>`).join(""));
}

/* ----- lag finder ----- */
const LG = { data: null, timer: null };
function lgRender() {
  const d = LG.data, running = d?.state === "running";
  $("#pf-lag-run").disabled = running;
  $("#pf-lag-prog").hidden = !running;
  $("#pf-lag-out").hidden = !d || running && !d.health.length;
  if (!d) return;
  if (running) $("#pf-lag-bar").style.width = Math.min(100, (Date.now() / 1000 - d.started) / d.seconds * 100) + "%";
  $("#pf-lag-text").textContent = running ? "Profiling… keep playing as usual so the slow parts show up." : d.state === "failed" ? "spark didn't return a profile. It needs an internet connection to upload it."
    : "Done. The full profile opens in spark's viewer: look for the widest bars under Server thread.";
  $("#pf-lag-open").hidden = !d.link;
  // spark's bar graphs are drawn with block characters that don't survive the console; drop those lines
  const health = d.health.filter(l => !/^\s*\[[^\w\]]*\]\s*$/.test(l)).join("\n");
  $("#pf-lag-health").hidden = !health; $("#pf-lag-health").textContent = health;
  $("#pf-lag-facts").hidden = !d.facts.length; $("#pf-lag-facts").textContent = d.facts.join("\n");
}
async function lgPoll() {
  LG.data = await api("lag_get"); lgRender();
  clearTimeout(LG.timer);
  if (LG.data?.state === "running") LG.timer = setTimeout(lgPoll, 1500);
}
$("#pf-lag-run").addEventListener("click", async () => {
  if (!await confirmBox("Profile the server for a minute?", "CraftKit asks spark to record where the server spends its time. spark uploads the recording to its own website (spark.lucko.me) to show it; it holds plugin, mod and world names, not chat or player data.", "Start")) return;
  const r = await api("lag_start", S.status.id, 60);
  if (r.error === "needs_spark") return toast("This needs the spark add-on", "It is free, and measures the server from the inside.", "info", { label: "Install spark", fn: async () => { const x = await api("content_install", S.status.id, "auto", "spark", "modrinth", "spark"); x.error ? toast("Couldn't install", x.error, "err") : pollSoon(); } }, 12000);
  if (r.error) return toast("Couldn't start", r.error, "err");
  LG.data = r; lgRender(); lgPoll();
});
$("#pf-lag-open").addEventListener("click", () => api("open_url", LG.data.link));

/* ================= Automation ================= */
const AU = { data: null };
async function auOpen() { AU.data = await api("automation_get"); auRender(); alOpen(); }
function auRender() {
  const rm = AU.data.remote;
  $("#rm-on").checked = rm.on;
  if (document.activeElement !== $("#rm-port")) $("#rm-port").value = rm.port;
  $("#rm-state").textContent = rm.error ? rm.error : rm.running ? "On. Anyone on your home network who has the access code can use it." : "Off.";
  $("#rm-link").hidden = !rm.running;
  $("#rm-url").textContent = rm.url; $("#rm-code").textContent = rm.code; $("#rm-qr").innerHTML = rm.qr;       // the QR is our own SVG
  const o = rm.outside, open = o.state === "on", busy = o.state === "starting";
  $("#rm-out-row").hidden = !rm.running;
  $("#rm-out-badge").textContent = open ? "Open" : busy ? "Opening" : o.state === "error" ? "Stopped" : "Closed";
  $("#rm-out-badge").className = "badge-s " + (open ? "warn" : busy ? "run" : o.state === "error" ? "bad" : "");
  $("#rm-out-text").textContent = open ? "Open. Anyone with the link and the access code can use the remote from anywhere, until you close it or quit CraftKit."
    : busy ? "Connecting…" : o.state === "error" ? o.error
    : rm.has_ngrok_token ? "Goes through your ngrok account, over HTTPS. It stays open only until you close it or quit CraftKit, and is never opened again by itself."
    : "Needs your own ngrok authtoken: add it under Settings › Downloads.";
  $("#rm-out-info").hidden = $("#rm-out-copy").hidden = !open;
  $("#rm-out-url").textContent = o.url; $("#rm-out-qr").innerHTML = open ? o.qr : "";
  $("#rm-out").textContent = open || busy ? "Close" : "Open to the outside";
  const a = AU.data.api, base = `http://${a.lan ? a.lan_ip : "127.0.0.1"}:${a.port}`;
  $("#au-on").checked = a.on; $("#au-lan").checked = a.lan;
  if (document.activeElement !== $("#au-port")) $("#au-port").value = a.port;
  $("#au-state").textContent = a.error ? a.error : a.running ? `Listening at ${base}` : "Off.";
  $("#au-token-row").hidden = $("#au-paths").hidden = !a.token;
  $("#au-paths").innerHTML = ["/status   state, name, uptime, players online", "/metrics  TPS, time per tick, processor, memory", "/players  who is online, with ping where the server reports it", "/history  the last half hour of samples"]
    .map(l => `<div>GET ${esc(base)}${esc(l)}</div>`).join("");
  const ev = AU.data.events;
  paint($("#au-hooks"), AU.data.webhooks.map((h, i) => `<div class="au-hook" data-i="${i}">
      <div class="row gap-s"><span class="badge-s ${h.format === "discord" ? "info" : ""}">${h.format === "discord" ? "Discord" : "JSON"}</span><span class="url grow">${esc(h.url.length > 70 ? h.url.slice(0, 48) + "…" + h.url.slice(-14) : h.url)}</span>
        <button class="btn ghost sm" data-act="test">Send a test</button><button class="icon-btn danger" data-act="remove" title="Remove">${icon.trash}</button></div>
      <div class="chips">${Object.entries(ev).map(([k, label]) => `<button class="chip ${h.events.includes(k) ? "on" : ""}" data-ev="${k}">${esc(label)}</button>`).join("")}</div></div>`).join("")
    || `<p class="muted cn-lead">No webhooks yet.</p>`);
}
const auRemote = async changes => { AU.data = await api("remote_set", changes); auRender(); if (AU.data.remote.error) toast("The phone remote couldn't start", AU.data.remote.error, "err"); };
$("#rm-on").addEventListener("change", async e => {
  if (e.target.checked && !await confirmBox("Switch on the phone remote?", "Anyone on your home network who has the access code can start and stop the server and type console commands. It can't be reached from outside your home unless you also open it to the outside, below.", "Switch on")) { e.target.checked = false; return; }
  auRemote({ on: e.target.checked });
});
$("#rm-port").addEventListener("change", e => auRemote({ port: +e.target.value || 25590 }));
$("#rm-copy").addEventListener("click", () => copyText(`${AU.data.remote.url}#${AU.data.remote.code}`, "Link copied"));
$("#rm-new").addEventListener("click", async () => {
  if (await confirmBox("Make a new access code?", "Phones that are signed in now are signed out and need the new code.", "New code")) { await auRemote({ new_code: true }); toast("New access code made", "", "info", null, 2000); }
});
$("#rm-out").addEventListener("click", async () => {
  const o = AU.data.remote.outside;
  if (["on", "starting"].includes(o.state)) { AU.data = await api("remote_outside", false); return auRender(); }
  if (!await confirmBox("Open the phone remote to the outside?", "Anyone who has the link and the access code can then start and stop the server, type console commands and read the latest console lines (which can show players' names and IP addresses), from anywhere. "
    + "ngrok, the company that carries the connection, can see what passes through it. A new, longer access code is made, so phones signed in now sign in again. It stays open until you close it or quit CraftKit.", "Open", true)) return;
  const r = await api("remote_outside", true);
  if (r.error) return toast("Couldn't open it", r.error, "err", AU.data.remote.has_ngrok_token ? null : { label: "Settings", fn: () => setShow("#set-ng") }, 9000);
  pollSoon(); auOpen();
});
$("#rm-out-copy").addEventListener("click", () => copyText(`${AU.data.remote.outside.url}/#${AU.data.remote.code}`, "Link copied"));
const auApi = async changes => { AU.data = await api("api_set", changes); auRender(); if (AU.data.api.error) toast("The API couldn't start", AU.data.api.error, "err"); };
$("#au-on").addEventListener("change", e => auApi({ on: e.target.checked }));
$("#au-lan").addEventListener("change", e => auApi({ lan: e.target.checked }));
$("#au-port").addEventListener("change", e => auApi({ port: +e.target.value || 25580 }));
$("#au-copy").addEventListener("click", () => { api("copy_text", AU.data.api.token); toast("Token copied", "", "info", null, 1800); });
$("#au-new").addEventListener("click", async () => {
  if (await confirmBox("Make a new token?", "Anything using the old token stops working until you give it the new one.", "Make a new one")) { await auApi({ new_token: true }); toast("New token made", "", "info", null, 2000); }
});
const auHooks = async hooks => { AU.data = await api("webhooks_set", hooks); auRender(); };
$("#au-add").addEventListener("click", async () => {
  const url = $("#au-url").value.trim(), before = AU.data.webhooks.length;
  if (!/^https:\/\/\S+\.\S+/.test(url)) { $("#au-url").focus(); return toast("Paste a link that starts with https://", "", "info", null, 3000); }
  await auHooks([...AU.data.webhooks, { url, events: [] }]);
  if (AU.data.webhooks.length > before) { $("#au-url").value = ""; toast("Webhook added", "It gets every event. Click an event to switch it off.", "info", null, 4000); }
});
$("#au-url").addEventListener("keydown", e => e.key === "Enter" && $("#au-add").click());
$("#au-hooks").addEventListener("click", async e => {
  const box = e.target.closest(".au-hook"); if (!box) return;
  const i = +box.dataset.i, hooks = AU.data.webhooks.map(h => ({ ...h, events: [...h.events] })), chip = e.target.closest("[data-ev]"), act = e.target.closest("[data-act]")?.dataset.act;
  if (chip) {
    const k = chip.dataset.ev, on = hooks[i].events.includes(k);
    if (on && hooks[i].events.length === 1) return toast("Keep at least one event", "Or remove the webhook.", "info", null, 2500);
    hooks[i].events = on ? hooks[i].events.filter(x => x !== k) : [...hooks[i].events, k];
    return auHooks(hooks);
  }
  if (act === "remove") { hooks.splice(i, 1); return auHooks(hooks); }
  if (act === "test") { const r = await api("webhook_test", i); r.error ? toast("The test didn't arrive", r.error, "err", null, 8000) : toast("Test sent", "Check the other end.", "ok", null, 3000); }
});

/* ----- alerts (a tab of Automation) ----- */
const AL = { data: null };
async function alOpen() { AL.data = await api("alerts_get"); alRender(); }
function alRender() {
  const d = AL.data, c = d.conf;
  $("#al-on").checked = c.on;
  $("#al-state").textContent = !c.on ? "Off." : d.running ? "On, and watching the running server." : "On. Nothing is checked until a server is running.";
  for (const el of $$("#page-automation [data-rule]")) {
    const v = c[el.dataset.rule][el.dataset.k];
    if (el.type === "checkbox") el.checked = v; else if (document.activeElement !== el) el.value = v;
    el.disabled = !c.on;
  }
  $("#al-tps-note").textContent = d.notes.tps || "While this is on, the server is asked for its tick speed once a minute; the question shows up in the server's own log file.";
  setHtml($("#al-recent"), d.recent.length ? `<div class="up-ghead"><span class="gname">Raised lately</span></div>` + d.recent.map(a => `<div class="up-row al-row" data-when="${a.when}-${a.key}">
      <span class="grow"><span class="t">${esc(a.title)}</span><small class="muted">${esc(a.text)}</small></span><span class="num">${esc(fmtWhen(a.when))}</span></div>`).join("") : "");
}
async function alSave() {
  const c = JSON.parse(JSON.stringify(AL.data.conf));
  c.on = $("#al-on").checked;
  for (const el of $$("#page-automation [data-rule]")) c[el.dataset.rule][el.dataset.k] = el.type === "checkbox" ? el.checked : +el.value;
  AL.data = await api("alerts_set", c); alRender();
}
$("#al-on").addEventListener("change", async e => {
  await alSave();
  if (e.target.checked) toast("Alerts are on", AL.data.notify && AL.data.has_tray ? "You get a message here and a Windows notification." : "You get a message here. Windows notifications are switched off in Settings › Appearance.", "info", null, 4000);
});
$$("#page-automation [data-rule]").forEach(el => el.addEventListener("change", alSave));

/* ================= Config files ================= */
// Three views of one server folder: its config files (grouped, checked before saving), every file (one folder at a
// time), and where the disk space goes. The editor is shared: CF.mode says which of the first two opened the file.
const CF = { files: [], rel: null, mode: "config", kind: "text", saved: "", checkTimer: null, badLine: 0, dir: "", items: [], pick: null, readOnly: "" };
const cfText = $("#cf-text"), cfHl = $("#cf-hl");
const cfDirty = () => CF.rel != null && cfText.value !== CF.saved;
const cfAll = () => seg("cf-view") === "all";
const cfBase = p => p.split("/").pop();
// what Rename, Delete and Show in Explorer act on: the open file, else the picked one, else the open folder
const cfTarget = () => CF.rel ?? CF.pick ?? CF.dir;
async function cfOpen() {
  const none = noServer("#cf-empty", "#cf-empty-text", "see and edit its files");
  if (!seg("cf-view")) markSeg("cf-view", "configs");
  const view = seg("cf-view");
  $("#cf-bar").hidden = none;
  $("#cf-layout").hidden = none || view === "disk";
  $("#cf-disk").hidden = none || view !== "disk";
  if (none) return;
  if (CF.server !== S.current) { CF.server = S.current; CF.dir = ""; CF.pick = null; cfShow(null); }
  $("#cf-crumbs").hidden = $("#cf-new").hidden = view !== "all";
  if (view === "disk") return cfDisk(false);
  if (view === "all") return cfList();
  const r = await api("configs_tree", S.current);
  if (r.error) return toast("Couldn't list the files", r.error, "err");
  CF.files = r.files; CF.live = r.live;
  if (CF.rel && CF.mode === "config" && !cfDirty() && !r.files.some(f => f.path === CF.rel)) cfShow(null);
  cfTree(); cfHead();
}
async function cfList(dir = CF.dir) {
  const r = await api("files_list", S.current, dir);
  if (r.error) return dir ? cfList("") : toast("Couldn't list the files", r.error, "err");
  if (r.path !== CF.dir) { CF.pick = null; $("#cf-q").value = ""; }
  CF.dir = r.path; CF.items = r.items; CF.live = r.live;
  cfTree(); cfHead();
}
// the heading and buttons above the editor, and the words shown when no file is open
function cfHead() {
  const all = cfAll(), target = cfTarget(), open = CF.rel != null;
  $("#cf-name").textContent = open ? CF.rel : all && target ? target : "Pick a file";
  $("#cf-file-acts").hidden = !all || !target;
  $("#cf-revert").hidden = $("#cf-save").hidden = open && !!CF.readOnly;
  const item = CF.items.find(i => i.path === CF.pick);
  $("#cf-pick-text").textContent = !all ? "Pick a file on the left. Every save is checked first, and the old version is kept in the server's backups/configs folder."
    : item ? `${item.name} isn't a text file (${fmtSize(item.size)}), so it can't be opened here. It can be renamed, deleted or shown in Explorer.`
    : "Pick a file on the left to open it, or a folder to look inside. Deleted files go to the Recycle Bin.";
}
function cfTree() {
  const q = $("#cf-q").value.trim().toLowerCase();
  if (cfAll()) {
    const parts = CF.dir ? CF.dir.split("/") : [];
    $("#cf-crumbs").innerHTML = [`<button data-dir="">${esc(cur()?.name || "Server")}</button>`, ...parts.map((p, i) => `<i>/</i><button data-dir="${esc(parts.slice(0, i + 1).join("/"))}">${esc(p)}</button>`)].join("");
    const list = CF.items.filter(i => !q || i.name.toLowerCase().includes(q));
    return paint($("#cf-tree"), list.map(i => i.dir
      ? `<button class="cf-file cf-row" data-dir="${esc(i.path)}" title="${esc(i.locked || i.path)}">${icon.folder}<span class="grow ellipsis">${esc(i.name)}</span></button>`
      : `<button class="cf-file cf-row ${i.path === CF.rel || i.path === CF.pick ? "on" : ""} ${i.text ? "" : "cf-bin"}" data-rel="${esc(i.path)}" title="${esc(i.locked || i.path)}"><span class="grow ellipsis">${esc(i.name)}</span><small>${fmtSize(i.size)}</small></button>`).join("")
      || `<p class="muted cn-lead">${CF.items.length ? "No file matches." : "This folder is empty."}</p>`);
  }
  const list = CF.files.filter(f => !q || f.path.toLowerCase().includes(q));
  let group = null;
  paint($("#cf-tree"), list.map(f => (f.group !== group ? `<div class="cf-group">${esc((group = f.group))}</div>` : "")
    + `<button class="cf-file ${f.path === CF.rel ? "on" : ""}" data-rel="${esc(f.path)}" title="${esc(f.path)}">${esc(f.path.split("/").slice(f.group === "Server" ? 0 : f.path.startsWith("plugins/") ? 2 : 1).join("/") || f.path)}</button>`).join("")
    || `<p class="muted cn-lead">${CF.files.length ? "No file matches." : "This server has no config files yet. Start it once and they appear."}</p>`);
}
// colours: comments, keys, strings, numbers and true/false, one line at a time
function cfColour(line, kind) {
  if (kind === "text") return esc(line);
  const hash = kind !== "json" && /^\s*[#!]/.test(line) || /^\s*\/\//.test(line);
  if (hash) return `<span class="c">${esc(line)}</span>`;
  const m = kind === "json" ? line.match(/^(\s*)("(?:[^"\\]|\\.)*")(\s*:)(.*)$/) : kind === "properties" ? line.match(/^(\s*)([^=:#\s][^=:]*?)(\s*[=:])(.*)$/)
    : line.match(/^(\s*(?:-\s+)?)([\w.\-"' ]+?)(\s*[:=])(\s.*|)$/);
  const val = v => {
    let out = "", at = 0;
    for (const x of v.matchAll(/"(?:[^"\\]|\\.)*"|'[^']*'|\s#.*$|\b(?:true|false|null|yes|no|on|off)\b|-?\b\d+(?:\.\d+)?\b/gi)) {
      const t = x[0], cls = t[0] === '"' || t[0] === "'" ? "s" : /^\s#/.test(t) ? "c" : /^-?\d/.test(t) ? "n" : "b";
      out += esc(v.slice(at, x.index)) + `<span class="${cls}">${esc(t)}</span>`; at = x.index + t.length;
    }
    return out + esc(v.slice(at));
  };
  return m ? `${esc(m[1])}<span class="k">${esc(m[2])}</span>${esc(m[3])}${val(m[4])}` : val(line);
}
function cfPaint() {
  const lines = cfText.value.split("\n");
  cfHl.innerHTML = lines.map(l => cfColour(l, CF.kind)).join("\n") + "\n";
  $("#cf-gutter").innerHTML = lines.map((_, i) => i + 1 === CF.badLine ? `<span class="bad">${i + 1}</span>` : i + 1).join("\n");
  cfScroll();
  $("#cf-save").disabled = $("#cf-revert").disabled = !cfDirty();
  $("#cf-state").textContent = cfDirty() ? "Not saved" : "";
}
function cfScroll() { cfHl.scrollTop = cfText.scrollTop; cfHl.scrollLeft = cfText.scrollLeft; $("#cf-gutter").scrollTop = cfText.scrollTop; }
async function cfCheck() {
  if (CF.rel == null) return;
  const r = await api("config_check", CF.kind, cfText.value), p = r.problem;
  CF.badLine = p?.line || 0;
  $("#cf-problem").textContent = p ? `${p.line ? `Line ${p.line}: ` : ""}${p.message}. The file can't be saved until this is fixed.` : "";
  cfPaint();
}
const cfLeave = async () => !cfDirty() || confirmBox("Leave without saving?", `The changes to ${CF.rel} haven't been saved.`, "Discard changes", true);
async function cfShow(rel, mode = cfAll() ? "file" : "config") {
  if (rel === null) { CF.rel = null; CF.readOnly = ""; $("#cf-editor").hidden = true; $("#cf-pick").hidden = false; $("#cf-problem").textContent = ""; $("#cf-save").disabled = $("#cf-revert").disabled = true; $("#cf-state").textContent = ""; return cfHead(); }
  if (!await cfLeave()) return;
  const r = await api(mode === "file" ? "file_read" : "config_read", S.current, rel);
  if (r.error) return toast("Couldn't open it", r.error, "err");
  Object.assign(CF, { rel, mode, kind: r.kind, saved: r.text.replace(/\r\n/g, "\n"), badLine: 0, pick: null, readOnly: r.read_only || "" });
  cfText.value = CF.saved; cfText.scrollTop = 0; cfText.readOnly = !!CF.readOnly;
  $("#cf-editor").hidden = false; $("#cf-pick").hidden = true; $("#cf-problem").textContent = CF.readOnly;
  cfTree(); cfPaint(); cfHead();
}
$("#cf-tree").addEventListener("click", async e => {
  const b = e.target.closest(".cf-file"); if (!b) return;
  if (b.dataset.dir != null) return cfList(b.dataset.dir);
  if (b.dataset.rel === CF.rel) return;
  if (!b.classList.contains("cf-bin")) return cfShow(b.dataset.rel);
  if (!await cfLeave()) return;                          // not text: it is picked, so it can be renamed or deleted
  cfShow(null); CF.pick = b.dataset.rel; cfTree(); cfHead();
});
$("#cf-crumbs").addEventListener("click", e => { const b = e.target.closest("[data-dir]"); if (b) { CF.pick = null; cfList(b.dataset.dir); } });
$("#cf-q").addEventListener("input", cfTree);
for (const folder of [false, true]) $(folder ? "#cf-new-folder" : "#cf-new-file").addEventListener("click", async () => {
  const where = CF.dir || "the server's folder";
  const name = await promptBox(folder ? "New folder" : "New file", folder ? `A new, empty folder in ${where}.` : `A new, empty text file in ${where}. End the name with .txt, .yml, .json or similar.`, "", "Create");
  if (!name) return;
  const r = await api("file_new", S.current, CF.dir, name, folder);
  if (r.error) return toast("Couldn't make it", r.error, "err");
  await cfList(folder ? r.path : CF.dir);
  if (!folder) cfShow(r.path);
});
$("#cf-reveal").addEventListener("click", () => api("files_reveal", S.current, cfTarget()));
$("#cf-rename").addEventListener("click", async () => {
  const target = cfTarget(), name = await promptBox(`Rename ${cfBase(target)}`, "It stays in the same folder.", cfBase(target), "Rename");
  if (!name || name === cfBase(target)) return;
  if (target === CF.rel && !await cfLeave()) return;
  const r = await api("file_rename", S.current, target, name);
  if (r.error) return toast("Couldn't rename it", r.error, "err");
  if (target === CF.rel) { CF.saved = cfText.value; await cfShow(r.path, "file"); }
  if (target === CF.pick) CF.pick = r.path;
  cfList(target === CF.dir ? r.path : CF.dir);
});
$("#cf-delete").addEventListener("click", async () => {
  const target = cfTarget(), isDir = target === CF.dir && target !== CF.rel && target !== CF.pick;
  if (!await confirmBox(`Delete ${cfBase(target)}?`, isDir ? "The folder and everything in it are moved to the Recycle Bin." : "It is moved to the Recycle Bin.", "Delete", true)) return;
  const r = await api("file_delete", S.current, target);
  if (r.error) return toast("Couldn't delete it", r.error, "err", null, 8000);
  toast("Moved to the Recycle Bin", target, "info", null, 3000);
  if (target === CF.rel) { CF.saved = cfText.value; cfShow(null); }
  CF.pick = null;
  cfList(isDir ? target.split("/").slice(0, -1).join("/") : CF.dir);
});

/* ----- disk use ----- */
const DISK_WARN = 5 * 1073741824;
async function cfDisk(fresh) {
  if (fresh) $("#cf-disk-total").textContent = "· measuring…";
  const r = await api("disk_usage", S.current, fresh);
  if (r.error) return toast("Couldn't measure the folder", r.error, "err");
  $("#cf-disk-total").textContent = `· ${fmtSize(r.total)}`;
  $("#cf-diskbar").innerHTML = r.rows.filter(x => x.size).map(x => `<i data-k="${esc(x.key)}" style="flex-grow:${Math.max(x.size / (r.total || 1), .004).toFixed(4)}" title="${esc(x.label)} · ${fmtSize(x.size)}"></i>`).join("");
  $("#cf-disk-free").innerHTML = `${fmtSize(r.free)} free of ${fmtSize(r.disk)} on ${esc(r.drive || "this drive")}`
    + (r.free < DISK_WARN ? ` <span class="badge-s warn">Running low</span>` : "") + `<span class="muted"> · measured ${esc(fmtWhen(r.when))}</span>`;
  paint($("#cf-disk-rows"), r.rows.map(x => `<div class="up-row cf-drow" data-label="${esc(x.label)}"><i class="cf-dot" data-k="${esc(x.key)}"></i>
    <span class="grow"><span class="t">${esc(x.label)}</span>${x.note ? `<small class="muted">${esc(x.note)}</small>` : ""}</span>
    ${x.page ? `<button class="btn ghost sm" data-go="${x.page}">${x.page === "worlds" ? "Worlds" : "Backups"}</button>` : ""}<span class="num">${fmtSize(x.size)}</span></div>`).join(""));
}
$("#cf-disk-refresh").addEventListener("click", () => cfDisk(true));
$("#cf-disk-rows").addEventListener("click", e => { const b = e.target.closest("[data-go]"); if (b) go(b.dataset.go); });
cfText.addEventListener("input", () => { cfPaint(); clearTimeout(CF.checkTimer); CF.checkTimer = setTimeout(cfCheck, 500); });
cfText.addEventListener("scroll", cfScroll, { passive: true });
cfText.addEventListener("keydown", e => {
  if (e.key === "Tab") { e.preventDefault(); cfText.setRangeText("  ", cfText.selectionStart, cfText.selectionEnd, "end"); cfText.dispatchEvent(new Event("input")); }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); $("#cf-save").click(); }
});
$("#cf-revert").addEventListener("click", () => { cfText.value = CF.saved; cfCheck(); });
$("#cf-save").addEventListener("click", async () => {
  if (!cfDirty() || CF.readOnly) return;
  const r = await api(CF.mode === "file" ? "file_save" : "config_save", S.current, CF.rel, cfText.value);
  if (r.error) { toast("Not saved", r.error, "err", null, 8000); return cfCheck(); }
  CF.saved = cfText.value; cfPaint();
  if (cfAll()) cfList();
  toast("Saved", r.live ? "Most plugins and mods read their config when the server starts, so restart it (or use the plugin's reload command)." : "The old version is in backups/configs.", "ok", null, r.live ? 6000 : 3000);
});

/* ================= Server list look (on the Properties page) ================= */
// Minecraft's sixteen chat colours: fixed by the game, so they are data here rather than theme tokens
const MC_COLOR = { 0: "#000000", 1: "#0000AA", 2: "#00AA00", 3: "#00AAAA", 4: "#AA0000", 5: "#AA00AA", 6: "#FFAA00", 7: "#AAAAAA",
  8: "#555555", 9: "#5555FF", a: "#55FF55", b: "#55FFFF", c: "#FF5555", d: "#FF55FF", e: "#FFFF55", f: "#FFFFFF" };
const LK = { saved: "" };
$$(".mc-sw").forEach(b => { b.style.background = MC_COLOR[b.dataset.code]; });
function lkHtml(text) {                                 // section-sign codes to coloured spans, the way the game draws them
  return text.split("\n").slice(0, 2).map(line => {
    let out = "", color = MC_COLOR[7], st = {};
    for (const part of line.split(/(§[0-9a-fk-or])/i)) {
      const code = /^§(.)$/.exec(part)?.[1].toLowerCase();
      if (code) { if (MC_COLOR[code]) { color = MC_COLOR[code]; st = {}; } else if (code === "r") { color = MC_COLOR[7]; st = {}; } else st[code] = true; continue; }
      if (part) out += `<span style="color:${color};${st.l ? "font-weight:700;" : ""}${st.o ? "font-style:italic;" : ""}${st.n || st.m ? `text-decoration:${[st.n && "underline", st.m && "line-through"].filter(Boolean).join(" ")};` : ""}">${esc(part)}</span>`;
    }
    return out || " ";
  }).join("\n");
}
function lkPaint() {
  $("#lk-lines").innerHTML = lkHtml($("#lk-text").value);
  $("#lk-save").disabled = $("#lk-text").value === LK.saved;
}
function lkIcon(data) {
  for (const id of ["#lk-icon", "#lk-prev-icon"]) $(id).style.backgroundImage = data ? `url("${data}")` : "";
  $("#lk-remove").hidden = !data;
}
async function lkOpen() {
  const r = await api("look_get", S.current);
  if (r.error) return;
  LK.saved = r.motd; $("#lk-text").value = r.motd; $("#lk-name").textContent = cur().name;
  lkIcon(r.icon); lkPaint();
}
$("#lk-text").addEventListener("input", e => {
  const lines = e.target.value.split("\n");
  if (lines.length > 2) e.target.value = lines.slice(0, 2).join("\n");            // the server list shows two lines
  lkPaint();
});
$(".lk-tools").addEventListener("click", e => {
  const b = e.target.closest("[data-code]"); if (!b) return;
  const t = $("#lk-text"); t.focus(); t.setRangeText("§" + b.dataset.code, t.selectionStart, t.selectionEnd, "end"); lkPaint();
});
$("#lk-save").addEventListener("click", async () => {
  const r = await api("look_motd", S.current, $("#lk-text").value);
  if (r.error) return toast("Couldn't save", r.error, "err");
  LK.saved = r.motd; $("#lk-text").value = r.motd; lkPaint();
  toast("Message saved", r.live ? "Restart the server for it to show." : "", "ok", null, 3000);
});
$("#lk-pick").addEventListener("click", async () => {
  const r = await api("look_icon", S.current);
  if (r.error) return toast("Couldn't use that picture", r.error, "err");
  if (!r.cancelled) { lkIcon(r.icon); toast("Icon set", r.live ? "Restart the server for it to show." : "", "ok", null, 3000); }
});
$("#lk-remove").addEventListener("click", async () => { const r = await api("look_icon", S.current, true); r.error ? toast("Couldn't remove it", r.error, "err") : lkIcon(""); });

/* ----- resource pack (on the Properties page) ----- */
const RP = { data: null };
async function rpOpen(look = false) {
  const r = await api("respack_get", S.current, look);
  if (r.error) return;
  RP.data = r; rpRender();
}
function rpRender() {
  const d = RP.data, p = d.pack, away = d.host !== "lan";
  $("#rp-name").textContent = p ? p.name : "No resource pack";
  $("#rp-sub").textContent = p ? `${fmtSize(p.size)} · ${d.error || (d.serving ? "being served to players now" : "served while the server runs")}${d.live ? " · restart the server for a new pack or link to reach players" : ""}`
    : d.other ? `The settings point at ${d.other}, which CraftKit doesn't serve. Choosing a zip here replaces that link.` : "Pick a resource pack's .zip file.";
  $("#rp-pick").textContent = p ? "Choose another…" : "Choose a zip…";
  $("#rp-clear").hidden = $("#rp-more").hidden = !p;
  if (!p) return;
  const opt = (k, label, ok = true) => `<option value="${k}" ${ok ? "" : "disabled"}>${esc(label)}</option>`;
  $("#rp-host").innerHTML = opt("lan", `Your home network (${d.hosts.lan})`) + opt("public", `Your public address${d.hosts.public ? ` (${d.hosts.public})` : ""}`)
    + opt("ddns", d.hosts.ddns ? `Your stable address (${d.hosts.ddns})` : "Your stable address (switch it on under Connect)", !!d.hosts.ddns) + opt("custom", "Another address…");
  $("#rp-host").value = d.host;
  $("#rp-custom-row").hidden = d.host !== "custom";
  for (const [id, v] of [["#rp-custom", d.custom], ["#rp-port", d.port], ["#rp-prompt", d.prompt]]) if (document.activeElement !== $(id)) $(id).value = v;
  $("#rp-required").checked = d.required;
  $("#rp-host-note").textContent = away ? `Players anywhere can fetch it, once port ${d.port} is open on your router as well as the server's own port.` : "Only players on your home network get the pack. Others can still join, without it.";
  $("#rp-port-note").textContent = "Where the zip is served on this PC. Not the port players join with.";
  $("#rp-port-open").hidden = !away;
  $("#rp-port-open").textContent = d.port_open ? "Close on the router" : "Open on the router";
  $("#rp-url").textContent = d.url || "No link yet: the address above isn't known.";
  $("#rp-copy").hidden = !d.url;
}
async function rpDone(r, done) {
  if (r.cancelled) return;
  if (r.error) { toast("Couldn't do that", r.error, "err", null, 8000); return rpOpen(); }
  RP.data = r; rpRender();
  toast(done, r.live ? "Restart the server for players to get it." : "", "ok", null, r.live ? 5000 : 2500);
  api("get_properties", S.current).then(x => { if (!x.error && PR.data) PR.data = x; });
}
const rpSet = (changes, done = "Saved") => api("respack_set", S.current, changes).then(r => rpDone(r, done));
$("#rp-pick").addEventListener("click", async () => rpDone(await api("respack_pick", S.current), "Resource pack set"));
$("#rp-clear").addEventListener("click", async () => {
  if (await confirmBox("Stop offering this resource pack?", "The zip goes to the Recycle Bin and its link is taken out of the server's settings.", "Remove", true)) rpDone(await api("respack_clear", S.current), "Resource pack removed");
});
$("#rp-host").addEventListener("change", e => {
  if (e.target.value !== "custom" || RP.data.custom) return rpSet({ host: e.target.value });
  RP.data.host = "custom"; rpRender(); $("#rp-custom").focus();          // nothing is saved until an address is typed
});
$("#rp-custom").addEventListener("change", e => rpSet({ host: "custom", custom: e.target.value }));
$("#rp-port").addEventListener("change", e => rpSet({ port: +e.target.value || 25591 }));
$("#rp-required").addEventListener("change", e => rpSet({ required: e.target.checked }));
$("#rp-prompt").addEventListener("change", e => rpSet({ prompt: e.target.value }));
$("#rp-copy").addEventListener("click", () => copyText(RP.data.url, "Link copied"));
$("#rp-port-open").addEventListener("click", async () => {
  const on = !RP.data.port_open;
  if (on && !await confirmBox(`Open port ${RP.data.port} on your router?`, "Anyone who knows your public address can then download the resource pack from this PC while the server runs. Nothing else is served there. CraftKit closes the port again when the server stops.", "Open port")) return;
  const r = await api("respack_port", S.current, on);
  if (r.error) return toast(on ? "The router didn't open the port" : "The router didn't close the port", r.error, "err", null, 9000);
  RP.data = r; rpRender(); toast(on ? "Port opened" : "Port closed", "", "ok", null, 2500);
});

/* ================= Tuning ================= */
const TN = { data: null };
const TN_FILE = { "server.properties": "Server settings", "bukkit.yml": "Spawning (bukkit.yml)", "spigot.yml": "Entities (spigot.yml)", "config/paper-world-defaults.yml": "Paper world settings" };
async function tnOpen() {
  if (!seg("tn-preset")) markSeg("tn-preset", "medium");
  if (noServer("#tn-empty", "#tn-empty-text", "tune it")) { TN.data = null; $("#tn-list").innerHTML = ""; $("#tn-note").textContent = ""; $("#tn-apply").disabled = true; return; }
  const r = await api("tuning_plan", S.current, seg("tn-preset"));
  if (r.error) return toast("Couldn't read the settings", r.error, "err");
  TN.data = r; tnRender();
}
function tnRender() {
  const d = TN.data, show = v => typeof v === "boolean" ? (v ? "on" : "off") : String(v).toLowerCase().replace(/_/g, " ");
  $("#tn-undo").hidden = !d.can_undo;
  $("#tn-note").textContent = !d.started ? "" : d.engine !== "paper" ? `${ENGINE[d.engine] || "This engine"} only has the basic settings below. Paper adds many more.`
    : d.live ? "The server is running. Changes are saved now and take effect after a restart." : "";
  const groups = [...new Set(d.rows.map(r => r.file))];
  paint($("#tn-list"), groups.map(f => `<div class="up-group"><div class="up-ghead"><span class="gname">${esc(TN_FILE[f] || f)}</span></div>${d.rows.filter(r => r.file === f).map(r =>
    `<label class="up-row tn-row ${r.same ? "same" : ""}"><input type="checkbox" data-id="${r.id}" ${r.same ? "disabled" : "checked"}>
      <span class="grow"><span class="t">${esc(r.label)}</span><small class="muted why">${esc(r.why)}</small></span>
      <span class="tn-change">${r.same ? `${esc(show(r.now))} · already set` : `${esc(show(r.now))} → <b>${esc(show(r.to))}</b>`}</span></label>`).join("")}</div>`).join(""));
  $("#tn-empty").hidden = d.rows.length > 0;
  $("#tn-empty-text").textContent = "This server hasn't started yet, so it has no settings files to tune. Start it once, then come back.";
  tnCount();
}
function tnCount() {
  const n = $$("#tn-list input:checked").length;
  $("#tn-apply").disabled = !n; $("#tn-apply").textContent = n ? `Apply ${plural(n, "change")}` : "Apply";
}
$("#tn-list").addEventListener("change", tnCount);
$("#tn-apply").addEventListener("click", async () => {
  const ids = $$("#tn-list input:checked").map(i => +i.dataset.id);
  const r = await api("tuning_apply", S.current, seg("tn-preset"), ids);
  if (r.error) return toast("Couldn't apply", r.error, "err");
  toast(`${plural(r.changed, "setting")} changed`, r.live ? "Restart the server for them to take effect." : "The files as they were are in backups/configs.", "ok", { label: "Undo", fn: () => $("#tn-undo").click() }, 8000);
  tnOpen();
});
$("#tn-undo").addEventListener("click", async () => {
  const r = await api("tuning_undo", S.current);
  if (r.error) return toast("Couldn't undo", r.error, "err");
  toast(`${plural(r.restored, "setting")} put back`, "", "info", null, 3000);
  tnOpen();
});

/* ================= Stats ================= */
const ST = { players: [], open: null };
const ST_COLS = [["hours", "h played", v => v.toLocaleString() + " h"], ["deaths", "deaths", v => v.toLocaleString()], ["mob_kills", "mob kills", v => v.toLocaleString()],
  ["mined", "blocks mined", v => fmtN(v)], ["km", "travelled", v => v.toLocaleString() + " km"], ["advancements", "advancements", v => v]];
async function stOpen() {
  if (!seg("st-sort")) markSeg("st-sort", "hours");
  if (noServer("#st-empty", "#st-empty-text", "see its players' statistics")) { ST.players = []; $("#st-list").innerHTML = ""; $("#st-count").textContent = ""; return; }
  const r = await api("stats_get", S.current);
  if (r.error) return toast("Couldn't read the statistics", r.error, "err");
  ST.players = r.players; stRender();
}
function stRender() {
  const by = seg("st-sort") || "hours", list = [...ST.players].sort((a, b) => b[by] - a[by]);
  $("#st-count").textContent = list.length ? plural(list.length, "player") : "";
  const box = (title, rows) => rows.length ? `<div><h3>${title}</h3>${rows.map(([k, v]) => `<div><span>${esc(k)}</span><span class="muted">${typeof v === "number" ? v.toLocaleString() : esc(v)}</span></div>`).join("")}</div>` : "";
  const head = list.length ? `<div class="up-row st-head"><span class="pl-face"></span><span class="grow"></span>${ST_COLS.map(([k, label]) => `<span class="num">${label}</span>`).join("")}</div>` : "";
  paint($("#st-list"), head + list.map((p, i) => `<div class="up-row pl-row st-row" data-uuid="${p.uuid}"><span class="pl-face">${i + 1}</span>
      <span class="grow"><span class="t ellipsis">${esc(p.name)}</span></span>
      ${ST_COLS.map(([k, label, f]) => `<span class="num ${k === by ? "on" : ""}" title="${label}">${f(p[k])}</span>`).join("")}</div>`
    + (ST.open === p.uuid ? `<div class="st-detail">${box("Most mined", p.top_mined)}${box("Most killed", p.top_killed)}${box("Killed by", p.killed_by)}${box("Most used", p.top_used)}
        ${box("Travelled (km)", Object.entries(p.by).slice(0, 6))}${box("Other", [["Blocks placed or items used", p.placed], ["Items crafted", p.crafted], ["Jumps", p.jumps], ["Player kills", p.player_kills], ["Damage dealt (hearts)", p.damage_dealt], ["Damage taken (hearts)", p.damage_taken]])}</div>` : "")).join(""));
  $("#st-empty").hidden = list.length > 0;
  $("#st-empty-text").textContent = "No statistics yet. They appear once players have spent time on this server.";
}
$("#st-list").addEventListener("click", e => { const r = e.target.closest(".st-row"); if (r) { ST.open = ST.open === r.dataset.uuid ? null : r.dataset.uuid; stRender(); } });

/* ================= World trimming (in the Worlds inspector) ================= */
const trimLabel = v => +v ? `under ${plural(+v, "minute")} near` : "no time near at all";
$("#wd-tr-min").addEventListener("input", e => { $("#wd-tr-val").textContent = trimLabel(e.target.value); $("#wd-tr-run").hidden = true; $("#wd-tr-result").textContent = ""; });
$("#wd-tr-min").dispatchEvent(new Event("input"));
$("#wd-tr-analyse").addEventListener("click", async () => {
  const r = await api("trim_analyse", S.current, WD.sel, +$("#wd-tr-min").value, 8);
  r.error ? toast("Couldn't analyse", r.error, "err") : pollSoon();
});
function trimAnalysed(r) {
  const a = r.analysis;
  $("#wd-tr-result").textContent = a.removable ? `${a.removable.toLocaleString()} of ${a.chunks.toLocaleString()} chunks in ${r.world} can go, freeing about ${fmtSize(a.bytes)}.`
    : `Nothing to trim: all ${a.chunks.toLocaleString()} chunks of ${r.world} are either used or close to spawn.`;
  $("#wd-tr-run").hidden = !a.removable;
  $("#wd-tr-run").textContent = `Trim ${fmtN(a.removable)} chunks`;
}
$("#wd-tr-run").addEventListener("click", async () => {
  if (!await confirmBox(`Trim ${WD.sel}?`, "The world is backed up first. The chunks found are then removed for good; the only way back is that backup. They are generated afresh if someone goes there.", "Trim", true)) return;
  const r = await api("trim_run", S.current);
  r.error ? toast("Couldn't trim", r.error, "err") : pollSoon();
});

/* ================= Map ================= */
const MP = { data: null };
async function mpOpen() {
  const frame = $("#mp-frame"), show = (text, act) => { $("#mp-empty").hidden = false; frame.hidden = true; $("#mp-head").hidden = true; $("#mp-text").textContent = text; $("#mp-act").hidden = !act; if (act) $("#mp-act").textContent = act; };
  if (!cur()) return show("Create or pick a server on the Servers page to see its map.");
  const d = MP.data = await api("webmap_status", S.current);
  if (d.error) return show(d.error);
  if (!d.installed) return show(d.can_install ? "BlueMap draws the world as a 3D map you can open in a browser, here and on any device at home. It is a free add-on." : "The map needs the BlueMap add-on, which a Vanilla server can't load. Switch to Paper, Fabric, Forge or NeoForge to use it.", d.can_install ? "Install BlueMap" : null);
  if (!d.configured) return show(d.live ? "BlueMap is installed and will be loaded the next time the server starts. Restart the server." : "BlueMap is installed. Start the server once so it writes its settings, then come back.");
  if (!d.accepted) return show("One step left: BlueMap needs to download Minecraft's own textures to draw the map.", "Allow the download");
  if (!d.live) return show("Start the server to see the map. BlueMap draws it while the server runs.");
  $("#mp-empty").hidden = true; frame.hidden = false; $("#mp-head").hidden = false;
  if (frame.dataset.url !== d.url) { frame.dataset.url = d.url; frame.src = d.url; }
}
$("#mp-act").addEventListener("click", async () => {
  const d = MP.data;
  if (!d.installed) { const r = await api("content_install", S.current, "auto", "bluemap", "modrinth", "BlueMap"); return r.error ? toast("Couldn't install", r.error, "err") : pollSoon(); }
  if (!await confirmBox("Let BlueMap download Minecraft's files?", "To draw the map, BlueMap downloads the Minecraft client from Mojang, which holds the textures. By allowing it you confirm you own Minecraft and accept Mojang's EULA.", "I agree", false,
    `<button class="btn sm" id="eula-open">Read the EULA</button>`)) return;
  const r = await api("webmap_accept", S.current);
  if (r.error || !r.accepted) return toast("Couldn't change BlueMap's settings", r.error || "Its settings file didn't have the expected line.", "err");
  toast("BlueMap can draw the map now", d.live ? "It is reloading. The first drawing of a big world takes a while." : "Start the server to see it.", "ok", null, 7000);
  setTimeout(mpOpen, d.live ? 6000 : 0);
});
document.addEventListener("click", e => { if (e.target.id === "eula-open") api("open_url", "https://aka.ms/MinecraftEULA"); });
$("#mp-open").addEventListener("click", () => api("open_local", MP.data.url));
$("#mp-copy").addEventListener("click", () => copyText(MP.data.lan_url, "Link copied"));

/* ================= Single player ================= */
// Fabric, Forge or NeoForge for the owner's own game: installed into the Minecraft Launcher's folder, with an entry
// there that is ready to play. The list is the launcher entries CraftKit made (craftkit/client.py).
const CL = { data: null, game: "" };
const CL_HINT = { fabric: "Light and quick to follow new Minecraft versions. Most performance mods are made for it.",
  forge: "The long-standing loader. Most older mods and modpacks use it. Installing takes a few minutes.",
  neoforge: "Forge's successor. Most newer big mods and modpacks use it. Installing takes a few minutes." };
const CL_BUSY = "The Minecraft Launcher is open. Close it before installing or removing a setup: it rewrites its list of entries when it closes.";
async function clOpen() { CL.data = await api("client_info"); clRender(); }
function clRender() {
  const d = CL.data;
  if (!d) return;
  $("#cl-launcher").textContent = d.launcher;
  $("#cl-launcher-reset").hidden = d.launcher === d.default_launcher;
  $("#cl-problem").textContent = d.problem || (d.running ? CL_BUSY : "");
  $("#cl-new").disabled = !!d.problem;
  if (d.problem) $("#cl-form").hidden = true;
  $("#cl-count").textContent = d.setups.length ? `· ${d.setups.length}` : "";
  setHtml($("#cl-list"), d.setups.map(s => `<div class="up-row cl-row" data-key="${esc(s.key)}"><span class="cl-face">${icon.play}</span>
      <span class="grow"><span class="t ellipsis">${esc(s.name)}</span><small class="muted ellipsis" title="${esc(s.game)}">${esc(s.own_folder ? s.game : "Shares the launcher's folder")}</small></span>
      ${s.installed ? "" : `<span class="badge-s warn" title="The launcher folder no longer has ${esc(s.version)}. Install it again to repair this entry.">Loader missing</span>`}
      <span class="badge-s">${esc(`${ENGINE[s.loader] || ""} ${s.mc}`.trim() || s.version)}</span>
      <span class="acts"><button class="btn sm" data-act="mods">Open mods folder</button>
        <button class="icon-btn" data-act="folder" title="Open folder">${icon.folder}</button>
        <button class="icon-btn danger" data-act="remove" title="Remove from the launcher">${icon.trash}</button></span></div>`).join(""));
  $("#cl-empty").hidden = d.setups.length > 0 || !$("#cl-form").hidden;
}
function clGame(path) {
  CL.game = path || "";
  $("#cl-game").textContent = CL.game || "The launcher's folder, shared with your normal game";
  $("#cl-game").title = CL.game;
  $("#cl-game").classList.toggle("set", !!CL.game);
  $("#cl-game-clear").hidden = !CL.game;
}
function clForm(open) {
  $("#cl-form").hidden = !open;
  clRender();
  if (!open) return;
  if (!seg("cl-loader")) setSeg("cl-loader", "fabric");
  clGame(CL.game);
  $("#cl-name").focus();
}
$("#cl-new").addEventListener("click", () => clForm($("#cl-form").hidden));
$("#cl-cancel").addEventListener("click", () => clForm(false));
$("#cl-game-pick").addEventListener("click", async () => { const p = await api("pick_folder"); if (p) clGame(p); });
$("#cl-game-clear").addEventListener("click", () => clGame(""));
$("#cl-name").addEventListener("keydown", e => e.key === "Enter" && $("#cl-install").click());
$("#cl-install").addEventListener("click", async () => {
  const mc = $("#cl-mc").value, loader = seg("cl-loader");
  if (!mc || $("#cl-mc").disabled) return toast("Pick a Minecraft version", "The version list is still loading, or couldn't be loaded.", "info");
  const r = await api("client_install", { loader, mc, name: $("#cl-name").value, game: CL.game });
  if (r.error) return toast("Couldn't start the install", r.error, "err", null, 9000);
  clForm(false);
  $("#cl-name").value = ""; clGame("");
  pollSoon();
});
$("#cl-launcher-pick").addEventListener("click", async () => {
  const p = await api("pick_folder");
  if (p) { await api("set_settings", { client_launcher_dir: p }); clOpen(); }
});
$("#cl-launcher-reset").addEventListener("click", async () => { await api("set_settings", { client_launcher_dir: "" }); clOpen(); });
$("#cl-list").addEventListener("click", async e => {
  const b = e.target.closest("[data-act]"), s = b && CL.data.setups.find(x => x.key === b.closest(".cl-row").dataset.key);
  if (!s) return;
  if (b.dataset.act === "mods") return api("open_folder", s.mods);
  if (b.dataset.act === "folder") return api("open_folder", s.game);
  if (!await confirmBox("Remove this setup from the launcher?", `"${s.name}" disappears from the Minecraft Launcher. Its folder, mods and saves stay where they are, and so does the installed loader.`, "Remove", true)) return;
  const r = await api("client_remove", s.key);
  if (r.error) toast("Couldn't remove it", r.error, "err", null, 9000);
  clOpen();
});
window.addEventListener("focus", () => { if (S.page === "client") clOpen(); });      // the launcher may have been closed meanwhile

/* ================= Help ================= */
// The text is HELP in ui/help.js. `code` and [[keys]] are its only markup, and it is escaped before they are read.
// The sections are tabs: the list on the left shows one at a time. A search shows every row that matches instead.
const HP = { sel: HELP[0].id };
const hpText = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\[\[(.+?)\]\]/g, "<kbd>$1</kbd>");
const hpPlain = s => s.replace(/`|\[\[|\]\]/g, "");
function hpRender() {
  const words = $("#hp-q").value.toLowerCase().split(/\s+/).filter(Boolean);
  const hit = text => words.every(w => hpPlain(text).toLowerCase().includes(w));
  // a search that matches a section's own words keeps the whole section; otherwise only the rows that match
  const found = !words.length ? HELP : HELP.map(s => {
    if (hit([s.title, s.intro, ...(s.steps || [])].join(" "))) return s;
    const items = s.items.filter(([name, text]) => hit(`${s.title} ${name} ${text}`));
    return items.length ? { ...s, items, steps: null } : null;
  }).filter(Boolean);
  let group = "";
  setHtml($("#hp-nav"), found.map(s => (s.group !== group ? `<div class="hp-group">${esc((group = s.group))}</div>` : "")
    + `<button class="${!words.length && s.id === HP.sel ? "on" : ""}" data-id="${s.id}">${esc(s.title)}</button>`).join(""));
  const shown = words.length ? found : HELP.filter(s => s.id === HP.sel);
  setHtml($("#hp-body"), shown.map(s => `<div class="card">
      <div class="card-head"><h2>${esc(s.title)}</h2>${s.page ? `<button class="btn ghost sm" data-go="${s.page}">Open ${esc(s.title)}</button>` : ""}</div>
      <p class="muted cn-lead">${hpText(s.intro)}</p>
      ${s.steps ? `<ol class="hp-steps">${s.steps.map(t => `<li>${hpText(t)}</li>`).join("")}</ol>` : ""}
      ${s.items.map(([name, text]) => `<div class="set-row"><div><b>${hpText(name)}</b><p class="muted">${hpText(text)}</p></div></div>`).join("")}</div>`).join(""), true);
  $("#hp-empty").hidden = shown.length > 0;
}
// open one section (which ends a search)
function hpShow(id) {
  HP.sel = id;
  $("#hp-q").value = "";
  hpRender();
  $(".pages").scrollTop = 0;
}
function hpOpen(id) { go("help"); if (id) hpShow(id); }
// the help for a page: the top-bar button and F1
function helpFor(page) { hpOpen(HELP.find(s => s.page === page)?.id); }
$("#hp-q").addEventListener("input", hpRender);
$("#hp-nav").addEventListener("click", e => { const b = e.target.closest("[data-id]"); if (b) hpShow(b.dataset.id); });
$("#hp-body").addEventListener("click", e => { const b = e.target.closest("[data-go]"); if (b) go(b.dataset.go); });
$("#help-btn").addEventListener("click", () => helpFor(S.page));

/* ---------- start ---------- */
(async function init() {
  applyTheme(recall("theme") || "system"); applyBackdrop(recall("backdrop"));
  askChrome();
  S.settings = await api("get_settings");
  applyTheme(S.settings.theme); applyBackdrop(S.settings.backdrop);
  await refreshServers();
  const tail = await api("console_tail");
  CO.since = tail.status.since;
  if (tail.lines.length) coAppend(tail.lines);
  go(!S.servers.length ? "servers" : PAGES[recall("page")] && $(`.nav-item[data-page="${recall("page")}"]:not([hidden])`) ? recall("page") : "home");
  if (!S.servers.length) wzOpen(true);                 // the first run starts with the guided setup
  pollLoop();
})();
