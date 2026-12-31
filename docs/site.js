/* CraftKit site: pixel icons, night sky, scroll reveals, XP bar, pixel tooltips, page tour. */
document.documentElement.classList.remove("no-js");

/* ---------- pixel icons: 12 x 12 grids, one letter per pixel, "." is empty ---------- */
const HEAD = [
  "KKKKKKKKKKKK",
  "KhhhhhhhhhhK",
  "KhhhhhhhhhhK",
  "KhssshhssshK",
  "KssssssssssK",
  "KsWesssseWsK",
  "KssssSSssssK",
  "KssssssssssK",
  "KsssmmmmsssK",
  "KssssssssssK",
  "KSSSSSSSSSSK",
  "KKKKKKKKKKKK",
];
const ICONS = {
  grass: { p: { G: "#5fc43c", g: "#3f9b2a", d: "#8a5a35", D: "#6b4426", K: "#2a1a0e" }, g: [
    "GGGGGGGGGGGG",
    "GgGGGgGGGgGG",
    "gGgGgGgGGgGg",
    "dgDdgdDgdDgd",
    "DddDdddDddDd",
    "dDdddDddddDd",
    "ddddDddDdddd",
    "dDdddddddDdd",
    "ddDdDdddDddd",
    "dddddDdddddD",
    "DdddddddDddd",
    "ddDddDdddddd",
  ] },
  chest: { p: { K: "#2e1b0c", b: "#b97a33", B: "#8b5a22", y: "#f2d25a", Y: "#b8901d" }, g: [
    ".KKKKKKKKKK.",
    "KbbbbbbbbbbK",
    "KbBBBBBBBBbK",
    "KbBBBBBBBBbK",
    "KKKKKyyKKKKK",
    "KbbbbyYbbbbK",
    "KbBBBBBBBBbK",
    "KbBBBBBBBBbK",
    "KbBBBBBBBBbK",
    "KbBBBBBBBBbK",
    "KbbbbbbbbbbK",
    "KKKKKKKKKKKK",
  ] },
  compass: { p: { K: "#24242c", s: "#9aa3ad", w: "#ece7d9", r: "#d9412b", k: "#3a3a46" }, g: [
    "....KKKK....",
    "..KKssssKK..",
    ".KsswwwwssK.",
    ".KswwwwwrsK.",
    "KswwwwwrrwsK",
    "KswwwwrrwwsK",
    "KswwwkkwwwsK",
    "KswwkkwwwwsK",
    ".KskwwwwwsK.",
    ".KsswwwwssK.",
    "..KKssssKK..",
    "....KKKK....",
  ] },
  clock: { p: { K: "#2a210c", y: "#f0c43a", w: "#fbf5e2" }, g: [
    "....KKKK....",
    "..KKyyyyKK..",
    ".KyywwwwyyK.",
    ".KywwwKwwyK.",
    "KywwwwKwwwyK",
    "KywwwwKwwwyK",
    "KywwwwKKKwyK",
    "KywwwwwwwwyK",
    ".KywwwwwwyK.",
    ".KyywwwwyyK.",
    "..KKyyyyKK..",
    "....KKKK....",
  ] },
  heart: { p: { K: "#3a0d0a", r: "#e0362c", w: "#ff9d8f" }, g: [
    "............",
    "..KK....KK..",
    ".KrrK..KrrK.",
    "KrwrrKKrrrrK",
    "KrwrrrrrrrrK",
    "KrrrrrrrrrrK",
    ".KrrrrrrrrK.",
    "..KrrrrrrK..",
    "...KrrrrK...",
    "....KrrK....",
    ".....KK.....",
    "............",
  ] },
  map: { p: { K: "#3b2c12", p: "#ecdcaa", P: "#c7ae72", g: "#5fae4a", b: "#4a8ee0", r: "#d9412b" }, g: [
    "KKKKKKKKKKKK",
    "KppppPppbbpK",
    "KpggpPpbbbpK",
    "KpgggPppbbpK",
    "KppggPpppppK",
    "KPPPPPPPPPPK",
    "KpppbPppggpK",
    "KppbbPpgggpK",
    "KpbbbPpgrgpK",
    "KppbpPppggpK",
    "KppppPpppppK",
    "KKKKKKKKKKKK",
  ] },
  terminal: { p: { K: "#0b0e14", C: "#3b4250", c: "#1d2230", G: "#4ade80" }, g: [
    "KKKKKKKKKKKK",
    "KCCCCCCCCCCK",
    "KCccccccccCK",
    "KCcGccccccCK",
    "KCccGcccccCK",
    "KCcccGccccCK",
    "KCccGcccccCK",
    "KCcGccGGGcCK",
    "KCccccccccCK",
    "KCccccccccCK",
    "KCCCCCCCCCCK",
    "KKKKKKKKKKKK",
  ] },
  emerald: { p: { K: "#063d1f", e: "#2fd36b", E: "#169a4a", w: "#bfffd6" }, g: [
    ".....KK.....",
    "....KweK....",
    "...KweeeK...",
    "..KweeeeEK..",
    ".KweeeeeEEK.",
    "KweeeeeeeEEK",
    "KeeeeeeeEEEK",
    ".KeeeeeEEEK.",
    "..KeeeEEEK..",
    "...KeEEEK...",
    "....KEEK....",
    ".....KK.....",
  ] },
  book: { p: { K: "#1d0f33", P: "#6b3fc0", p: "#8a5ee0", w: "#efe8d6", y: "#f2d25a" }, g: [
    ".KKKKKKKKKK.",
    "KPPPPPPPPPwK",
    "KPpPPPPPPPwK",
    "KPpPPyyPPPwK",
    "KPpPyPPyPPwK",
    "KPpPPyyPPPwK",
    "KPpPPPPPPPwK",
    "KPpPPPPPPPwK",
    "KPpPPPPPPPwK",
    "KPPPPPPPPPwK",
    "KKKKKKKKKKwK",
    ".KKKKKKKKKK.",
  ] },
  crate: { p: { K: "#2e1b0c", b: "#b98a4a", B: "#94693a", s: "#7c818c" }, g: [
    ".KKKKKKKKKK.",
    "KbbbbbbbbbbK",
    "KBBBBBBBBBBK",
    "KKKKKKKKKKKK",
    "KbBbBbBbBbBK",
    "KbBbBbBbBbBK",
    "KssssssssssK",
    "KbBbBbBbBbBK",
    "KbBbBbBbBbBK",
    "KbBbBbBbBbBK",
    "KKKKKKKKKKKK",
    "............",
  ] },
  lava: { p: { K: "#3a1206", o: "#ff8a1f", O: "#ffd23f", R: "#d9411e" }, g: [
    "KKKKKKKKKKKK",
    "KoOooooOoooK",
    "KOOOooOOOooK",
    "KoooRoooooRK",
    "KoRRRooRooRK",
    "KooRoooRRooK",
    "KOooooOooOoK",
    "KoOOooooOOoK",
    "KRooRRooooRK",
    "KoooRoooRooK",
    "KooOooOOoooK",
    "KKKKKKKKKKKK",
  ] },
  die: { p: { K: "#1b1d24", w: "#f5f5f2", g: "#c8ccd4", r: "#d9412b" }, g: [
    ".KKKKKKKKKK.",
    "KwwwwwwwwwwK",
    "KwrrwwwwrrwK",
    "KwrrwwwwrrwK",
    "KwwwwwwwwwwK",
    "KwwwwrrwwwwK",
    "KwwwwrrwwwwK",
    "KwwwwwwwwwwK",
    "KwrrwwwwrrwK",
    "KwrrwwwwrrwK",
    "KggggggggggK",
    ".KKKKKKKKKK.",
  ] },
  slots: { p: { K: "#26262c", s: "#8b8b93", r: "#d9412b", b: "#4a8ee0", y: "#f0c43a", g: "#3fbf5a" }, g: [
    "KKKKKKKKKKKK",
    "KsssssKssssK",
    "KsrrssKsbbsK",
    "KsrrssKsbbsK",
    "KsssssKssssK",
    "KKKKKKKKKKKK",
    "KsssssKssssK",
    "KsyyssKsggsK",
    "KsyyssKsggsK",
    "KsssssKssssK",
    "KsssssKssssK",
    "KKKKKKKKKKKK",
  ] },
  paper: { p: { K: "#3a3a44", w: "#f4f1e6", l: "#9aa3b5" }, g: [
    ".KKKKKKKK...",
    ".KwwwwwwKK..",
    ".KwwwwwwKwK.",
    ".KwllllwKKKK",
    ".KwwwwwwwwwK",
    ".KwllllllwwK",
    ".KwwwwwwwwwK",
    ".KwllllllwwK",
    ".KwwwwwwwwwK",
    ".KwllllwwwwK",
    ".KwwwwwwwwwK",
    ".KKKKKKKKKKK",
  ] },
  fabric: { p: { K: "#3b3426", b: "#e3d7b8", B: "#bfae86" }, g: [
    "KKKKKKKKKKKK",
    "KbBbBbBbBbBK",
    "KBbBbBbBbBbK",
    "KbBbBbBbBbBK",
    "KBbBbBbBbBbK",
    "KbBbBbBbBbBK",
    "KBbBbBbBbBbK",
    "KbBbBbBbBbBK",
    "KBbBbBbBbBbK",
    "KbBbBbBbBbBK",
    "KBbBbBbBbBbK",
    "KKKKKKKKKKKK",
  ] },
  anvil: { p: { K: "#15171c", a: "#4a4f5a", A: "#6f7684" }, g: [
    "............",
    ".KKKKKKKKKK.",
    "KAAAAAAAAAAK",
    "KaaaaaaaaaaK",
    ".KKaaaaaaKK.",
    "...KaaaaK...",
    "...KaaaaK...",
    "..KaaaaaaK..",
    ".KAAAAAAAAK.",
    ".KaaaaaaaaK.",
    ".KKKKKKKKKK.",
    "............",
  ] },
  fox: { p: { K: "#2a1406", o: "#e8772e", w: "#f6efe6", e: "#1b1b1b" }, g: [
    "KK........KK",
    "KoK......KoK",
    "KooK....KooK",
    "KoooKKKKoooK",
    "KooooooooooK",
    "KoeooooooeoK",
    "KowooooooowK",
    "KwwwwKKwwwwK",
    ".KwwwwwwwwK.",
    "..KKwwwwKK..",
    "....KKKK....",
    "............",
  ] },
  phone: { p: { K: "#0b0e14", d: "#2a2f3a", g: "#34d399", w: "#9aa3ad" }, g: [
    "..KKKKKKKK..",
    "..KddddddK..",
    "..KdggggdK..",
    "..KdggggdK..",
    "..KdggggdK..",
    "..KdggggdK..",
    "..KdggggdK..",
    "..KdggggdK..",
    "..KddddddK..",
    "..KddwwddK..",
    "..KddddddK..",
    "..KKKKKKKK..",
  ] },
  head: { p: { K: "#1a120c", h: "#4a2e1a", s: "#e3ab7c", S: "#c98c5c", W: "#ffffff", e: "#2f6fd0", m: "#8a4a3a" }, g: HEAD },
  head2: { p: { K: "#1a120c", h: "#e2c25a", s: "#b87a4b", S: "#98603a", W: "#ffffff", e: "#2b8a3e", m: "#5e2e22" }, g: HEAD },
  head3: { p: { K: "#1a120c", h: "#c6352b", s: "#f0c4a0", S: "#d7a27a", W: "#ffffff", e: "#7a4a2a", m: "#a0503e" }, g: HEAD },
};

function pixelSvg(name) {
  const icon = ICONS[name];
  if (!icon) return "";
  let rects = "";
  icon.g.forEach((row, y) => {
    for (let x = 0; x < row.length;) {
      const c = row[x];
      let w = 1;
      while (row[x + w] === c) w++;
      if (c !== ".") rects += `<rect x="${x}" y="${y}" width="${w}" height="1" fill="${icon.p[c]}"/>`;
      x += w;
    }
  });
  return `<svg viewBox="0 0 12 12" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${rects}</svg>`;
}
function drawIcons(root) {
  root.querySelectorAll(".px[data-px]").forEach(el => { el.innerHTML = pixelSvg(el.dataset.px); });
}

/* ---------- night sky: square stars, a fixed seed so they don't jump between visits ---------- */
function drawSky() {
  const sky = document.getElementById("sky");
  if (!sky) return;
  let seed = 7;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const frag = document.createDocumentFragment();
  for (let i = 0; i < 90; i++) {
    const s = document.createElement("i");
    s.className = "star" + (rnd() > .85 ? " big" : "");
    s.style.left = (rnd() * 100).toFixed(2) + "%";
    s.style.top = (Math.pow(rnd(), 1.6) * 62).toFixed(2) + "%";
    s.style.setProperty("--d", (3 + rnd() * 5).toFixed(1) + "s");
    s.style.setProperty("--dl", (-rnd() * 8).toFixed(1) + "s");
    frag.appendChild(s);
  }
  sky.appendChild(frag);
}

/* ---------- reveal on scroll (siblings come in one after another) ---------- */
function reveals() {
  const items = document.querySelectorAll(".reveal");
  items.forEach(el => {
    const sibs = [...el.parentElement.children].filter(c => c.classList.contains("reveal"));
    const i = sibs.indexOf(el);
    el.style.transitionDelay = Math.min(i, 6) * 70 + "ms";
  });
  if (!("IntersectionObserver" in window)) { items.forEach(el => el.classList.add("in")); return; }
  const io = new IntersectionObserver(entries => {
    entries.forEach(e => {
      if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
    });
  }, { rootMargin: "0px 0px -8% 0px", threshold: .08 });
  items.forEach(el => io.observe(el));
}

/* ---------- XP bar: scroll progress, with a level number ---------- */
function xpBar() {
  const fill = document.getElementById("xp-fill");
  const level = document.getElementById("xp-level");
  let ticking = false;
  const update = () => {
    const max = document.documentElement.scrollHeight - innerHeight;
    const p = max > 0 ? Math.min(1, scrollY / max) : 0;
    fill.style.width = (p * 100).toFixed(2) + "%";
    const lv = Math.round(p * 30);
    level.textContent = lv;
    level.classList.toggle("on", lv > 0);
    ticking = false;
  };
  addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(update); } }, { passive: true });
  addEventListener("resize", update);
  if ("ResizeObserver" in window) new ResizeObserver(update).observe(document.body);
  update();
}

/* ---------- pixel tooltips ---------- */
function tooltips() {
  const tip = document.getElementById("tip");
  let cur = null;
  const show = el => {
    cur = el;
    tip.textContent = el.dataset.tip;
    tip.hidden = false;
    const r = el.getBoundingClientRect();
    const t = tip.getBoundingClientRect();
    const below = el.dataset.tipAt === "below" || r.top - t.height - 10 < 70;
    let x = r.left + r.width / 2 - t.width / 2;
    x = Math.max(8, Math.min(x, innerWidth - t.width - 8));
    const y = below ? r.bottom + 10 : r.top - t.height - 10;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
    requestAnimationFrame(() => tip.classList.add("on"));
  };
  const hide = () => { cur = null; tip.classList.remove("on"); };
  document.addEventListener("mouseover", e => {
    const el = e.target.closest("[data-tip]");
    if (el && el !== cur) show(el); else if (!el && cur) hide();
  });
  document.addEventListener("focusin", e => { const el = e.target.closest("[data-tip]"); if (el) show(el); });
  document.addEventListener("focusout", hide);
  addEventListener("scroll", () => { if (cur) hide(); }, { passive: true });
}

/* ---------- the page tour ---------- */
const TOUR = [
  { img: "home", label: "Home", px: "emerald", cap: "<b>Home</b> shows the running server, how friends can join, and your backups at a glance. Every page is in the sidebar, or a Ctrl+K away." },
  { img: "console", label: "Console", px: "terminal", cap: "<b>Console</b>: live output with coloured levels, filters for errors, chat and joins, and a command box that remembers what you typed." },
  { img: "connect", label: "Connect", px: "compass", cap: "<b>Connect</b> says whether friends outside your home can join, with one next step if not: port forwarding, a tunnel or a stable address." },
  { img: "mods", label: "Mods & Plugins", px: "book", cap: "<b>Mods &amp; Plugins</b>: what's installed, whether it fits this server's version, and updates one by one or all at once." },
  { img: "worlds", label: "Worlds", px: "grass", cap: "<b>Worlds</b>: switch the active world, import a single-player save, edit game rules and the spawn point, pre-generate and trim chunks." },
  { img: "backups", label: "Backups", px: "chest", cap: "<b>Backups</b>: zip the worlds now or on a schedule, prune old ones, restore, and copy every backup to a second place." },
  { img: "players", label: "Players", px: "head", cap: "<b>Players</b>: everyone seen, whitelist, operators, bans and kicks, and game mode, teleport and items for players online." },
  { img: "performance", label: "Performance", px: "clock", cap: "<b>Performance</b>: TPS, tick time, processor and memory on small graphs, and a one-minute profile to find lag." },
  { img: "remote", label: "Phone remote", px: "phone", cap: "<b>Phone remote</b>: start, stop and watch the server from your phone on your home Wi-Fi, behind an access code." },
];
function tour() {
  const tabs = document.getElementById("tour-tabs");
  const img = document.getElementById("tour-img");
  const cap = document.getElementById("tour-cap");
  tabs.innerHTML = TOUR.map((t, i) =>
    `<button class="tab" role="tab" type="button" aria-selected="${i === 0}" data-i="${i}"><i class="px" data-px="${t.px}"></i>${t.label.replace("&", "&amp;")}</button>`
  ).join("");
  drawIcons(tabs);
  const pick = i => {
    const t = TOUR[i];
    tabs.querySelectorAll(".tab").forEach(b => b.setAttribute("aria-selected", String(+b.dataset.i === i)));
    cap.innerHTML = t.cap;
    const src = `img/${t.img}.webp`;
    if (img.getAttribute("src") === src) return;
    img.classList.add("swap");
    const pre = new Image();
    pre.onload = () => { img.src = src; img.alt = t.label + " page"; img.classList.remove("swap"); };
    pre.src = src;
  };
  tabs.addEventListener("click", e => { const b = e.target.closest(".tab"); if (b) pick(+b.dataset.i); });
  tabs.addEventListener("keydown", e => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const cur = +tabs.querySelector('[aria-selected="true"]').dataset.i;
    const next = (cur + (e.key === "ArrowRight" ? 1 : TOUR.length - 1)) % TOUR.length;
    pick(next);
    tabs.querySelector(`[data-i="${next}"]`).focus();
  });
  // warm the cache once the tour is near
  const io = new IntersectionObserver(es => {
    if (es.some(e => e.isIntersecting)) { TOUR.forEach(t => { new Image().src = `img/${t.img}.webp`; }); io.disconnect(); }
  }, { rootMargin: "400px" });
  io.observe(tabs);
  pick(0);
}

/* ---------- keep screenshots on whole pixels: a centred frame can land on x.5, which blurs their text ---------- */
function snapShots() {
  document.querySelectorAll(".window img").forEach(img => {
    img.style.translate = "";
    const r = img.getBoundingClientRect();
    const fix = v => (Math.round(v * devicePixelRatio) - v * devicePixelRatio) / devicePixelRatio;
    const dx = fix(r.left), dy = fix(r.top);
    if (Math.abs(dx) > .01 || Math.abs(dy) > .01) img.style.translate = `${dx}px ${dy}px`;
  });
}
addEventListener("load", snapShots);
document.addEventListener("transitionend", e => { if (e.target.querySelector?.(".window img") || e.target.matches?.(".window")) snapShots(); });
addEventListener("resize", () => requestAnimationFrame(snapShots));

drawIcons(document);
drawSky();
if (document.getElementById("tour-tabs")) tour();
reveals();
xpBar();
tooltips();
