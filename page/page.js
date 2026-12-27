"use strict";
{
const $ = i => document.getElementById(i);
const svg = p => `<svg viewBox="0 0 24 24">${p}</svg>`;
const I = { x: svg('<path d="M6 6l12 12M18 6 6 18"/>'), pin: svg('<path d="M6 10a6 6 0 0 1 12 0c0 5 2 6 2 7H4c0-1 2-2 2-7M10 20.5h4"/>'), down: svg('<path d="m6 9.5 6 6 6-6"/>'),
  theme: svg('<path d="M12 3a9 9 0 1 0 0 18c1.6 0 2-1 1.5-2.2-.6-1.5.3-2.8 2-2.8H18a3 3 0 0 0 3-3c0-5.5-4-10-9-10z"/><path d="M7.5 12h.01M9.5 7.8h.01M14.5 7.8h.01"/>'),
  edit: svg('<path d="M4 20h4L19 9l-4-4L4 16zM13 7l4 4"/>'),
  gear: svg('<circle cx="12" cy="12" r="3.2"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/>'),
  home: svg('<path d="m4 11 8-7 8 7v9h-5v-6H9v6H4z"/>'), list: svg('<path d="M9 7h11M9 12h11M9 17h11M4.5 7h.01M4.5 12h.01M4.5 17h.01"/>'), left: svg('<path d="m14.5 6-6 6 6 6"/>'), right: svg('<path d="m9.5 6 6 6-6 6"/>'),
  spark: svg('<path d="M12 3l2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2z"/>'),
  file: svg('<path d="M6 3h8l4 4v14H6zM9 12h6M9 16h6"/>') };
const WORD = { working: "Working", waiting: "Waiting on you", done: "Done", quiet: "No recent update" };
const STATE = { ask: "waiting", done: "done", work: "working" };
const FLOOR = 6, QUIET = 45, POSTS = 150;   /* desks per floor, minutes until an agent counts as quiet, posts shown in one chat */

/* ---------- the board's data ---------- */
let data = { updated: null, studios: [] }, raw = null, loaded = false;
let P = {}, KIND = {}, A = {}, M = [];
let proj = "all", tab = "all", who = null, sel = null, q = "", view = "chat", open = null, all = false, every = false, floor = 0, older = 1, themed = false, setting = false;
let seen = {}; try { seen = JSON.parse(localStorage.getItem("night-shift-seen")) || {}; } catch {}
const store = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch {} };

/* A post keeps its number while the page is open, so an update can't move what is selected. */
const numbers = new Map(), number = key => numbers.get(key) ?? (numbers.set(key, numbers.size), numbers.size - 1);
const minutes = t => (Date.now() - t) / 6e4;
const cap = t => t && t[0].toUpperCase() + t.slice(1);
const said = s => cap(s.text.replace(/^(working|landing|done|resolved|idle|waiting on you|waiting|ready for review)\.\s*/i, ""));
/* The opening sentence stands in for a title. */
const title = t => { const s = t.match(/^.{12,90}?[.!?](?=\s|$)/)?.[0].replace(/\.$/, "") || t; return s.length > 90 ? s.slice(0, 88).replace(/\s+\S*$/, "") + "…" : s; };

/* Only agents who are still there have a desk. They keep it as others come and go, and move only to clear a floor that isn't needed any more. */
let desk = {}; try { desk = JSON.parse(localStorage.getItem("night-shift-desks")) || {}; } catch {}
function seating(p, list) {
  const here = list.filter(x => x.status !== "done"), key = x => x.session + "|" + (x.id || x.role), had = desk[p] || {}, room = Math.max(1, Math.ceil(here.length / FLOOR)) * FLOOR, out = new Map(), taken = new Set(), now = {};
  for (const x of here) { const n = had[key(x)]; if (Number.isInteger(n) && n >= 0 && n < room && !taken.has(n)) { out.set(x, n); taken.add(n); } }
  let free = 0;
  for (const x of here) { if (!out.has(x)) { while (taken.has(free)) free++; out.set(x, free); taken.add(free); } now[key(x)] = out.get(x); }
  if (JSON.stringify(now) !== JSON.stringify(had)) { desk[p] = now; store("night-shift-desks", desk); }
  return out;
}

function read() {
  P = {}; KIND = {}; A = {}; M = [];
  for (const s of data.studios) {
    let list = s.agents;
    /* A group of single chats shows only its most recent one. */
    if (s.kind === "category" && list.length) { const last = list.reduce((a, b) => b.touched > a.touched ? b : a).session; list = list.filter(a => a.session === last); }
    if (!list.length) continue;
    P[s.id] = s.name; KIND[s.id] = s.kind;
    const desks = seating(s.id, list);
    list.forEach(x => {
      const touched = +new Date(x.touched), steps = x.steps || [], step = steps.find(p => p.state === "working"), done = steps.filter(p => p.state === "done").length;
      const a = A[s.id + "/" + x.name] = { id: s.id + "/" + x.name, p: s.id, seat: desks.get(x) ?? -1, name: x.name, task: x.assignment, lead: x.role !== x.assignment ? x.role : "", touched, steps,
        state: x.status === "working" && minutes(touched) > QUIET ? "quiet" : x.status, count: x.progress || (steps.length > 1 ? { done, of: steps.length, unit: "steps" } : null),
        session: x.session, cloud: x.session.startsWith("cloud:"), chat: x.chat, activity: x.activity, category: x.category || ["", ""], ask: x.status === "waiting" ? x.ask || { kind: "question", text: "", options: [] } : null, to: x.to, asked: x.touched };
      a.now = x.status === "working" ? cap(x.note || step?.text || x.doing || "") : "";
      a.doing = x.status === "working" && x.doing && cap(x.doing) !== a.now ? x.doing : "";
      a.posts = x.snapshots.map((n, i) => {
        const kind = n.status === "waiting" ? "ask" : n.status === "done" ? "done" : "work", text = said(n) || (kind === "ask" ? "Ready for you: " + a.task : a.task);
        return { k: number(a.id + n.time + n.text), a, t: +new Date(n.time), kind, text, title: title(text), images: n.images, files: n.files, item: n.post || n.step, old: kind === "ask" && (i > 0 || x.status !== "waiting"), ready: /^ready for review/i.test(n.text) };
      });
      /* The state at the top of the list is already on the page as "Right now". */
      M.push(...a.posts.filter(m => m.kind !== "work" || m.item || m.images.length || m.text !== a.now && m.text !== a.task));
    });
  }
  M.sort((a, b) => a.t - b.t || a.k - b.k);
}

/* ---------- pictures: the painted rooms and people ---------- */
/* themes.js calls this with the files that passed the check. Whatever the chosen theme lacks comes from the default one. */
let looks = null, SEAT = {}, CAST = [];
window.nightShiftThemes = fresh => {
  if (looks?.key === fresh.key) return;
  looks = fresh; SEAT = {};
  looks.layers = [...new Set([fresh.active, "Default"])].filter(n => fresh.themes[n]).map(n => ({ name: n, ...fresh.themes[n] }));
  for (const room of Object.keys(LAYOUT)) {
    const from = looks.layers.find(t => t.files[room]); if (!from) continue;
    SEAT[room] = LAYOUT[room].map((desk, n) => {
      const own = from.rooms[room]?.[n] || {}, d = { ...desk, ...own };
      if (own.at) { const [, , w, h] = desk.box; d.box = [own.at[0] - w * 300 / 768, own.at[1] - h * 560 / 768, w, h]; d.front = null; }
      if (from.files[`${room}-front-${n}`]) d.front = pic(`${room}-front-${n}`);
      return d;
    });
  }
  CAST = PEOPLE.map(n => n.toLowerCase()).filter(n => pic(n + "-face"));
  if (loaded) draw();
};
/* The address of the first of these pictures that a theme has. */
function pic(...names) {
  for (const t of looks?.layers || []) for (const n of names) if (t.files[n]) return `Themes/${encodeURIComponent(t.name)}/${encodeURIComponent(t.files[n][0])}?${t.files[n][1]}`;
  return "";
}
const sum = s => [...s].reduce((n, c) => (n * 31 + c.charCodeAt(0)) >>> 0, 7);
/* A name and a face belong together. A name without a painted person borrows one. */
const look = a => { const n = a.name.split(" ")[0].toLowerCase(); return CAST.includes(n) || !CAST.length ? n : CAST[sum(a.name) % CAST.length]; };
/* Every project keeps the studio it was first given. The least used one goes to the next project. The basement is for the other chats only. */
const BASEMENT = "studio2";
let rooms = {}; try { rooms = JSON.parse(localStorage.getItem("night-shift-studios")) || {}; } catch {}
const halls = () => Object.keys(SEAT).filter(r => r !== BASEMENT);
function room(p) {
  if (KIND[p] === "category" && SEAT[BASEMENT]) return BASEMENT;
  const names = halls(), chosen = data.rooms?.[p];
  if (names.includes(chosen)) return chosen;
  if (!names.includes(rooms[p])) {
    const used = Object.keys(P).filter(x => x !== p && KIND[x] !== "category").map(x => data.rooms?.[x] || rooms[x]), from = sum(p) % names.length;
    rooms[p] = [...names.slice(from), ...names.slice(0, from)].map(r => [used.filter(u => u === r).length, r]).reduce((a, b) => b[0] < a[0] ? b : a)[1];
    store("night-shift-studios", rooms);
  }
  return rooms[p];
}

/* ---------- small pieces ---------- */
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const clock = t => { const d = new Date(t), h = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); return d.toDateString() === new Date().toDateString() ? h : d.toLocaleDateString([], { month: "short", day: "numeric" }) + ", " + h; };
const ago = t => { const m = minutes(t); return m < 1 ? "just now" : m < 60 ? `${Math.floor(m)} min ago` : clock(t); };
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const dot = s => `<span class="dot ${s}"></span>`;
const team = p => Object.values(A).filter(a => p === "all" || a.p === p);
const n = (p, s) => team(p).filter(a => a.state === s).length;
const av = a => `<span class="av"><img src="${pic(look(a) + "-face-small", look(a) + "-face")}" alt=""></span>`;
const isHome = () => !themed && !setting && proj === "all" && !q && !all;
const isOffice = () => view === "office" && proj !== "all";
const lastOf = a => a.posts[0];
/* How far an agent is, as a bar and in numbers. */
const meter = a => a.count ? `<span class="meter"><span><i style="width:${a.count.done / a.count.of * 100}%"></i></span><span>${a.count.done} of ${a.count.of}${a.count.unit ? " " + esc(a.count.unit) : ""}</span></span>` : "";
const shots = m => m.images.map(src => `<button class="shot" data-shot="${esc(src)}" aria-label="Enlarge picture"><img src="${esc(src)}" alt="Picture posted by ${esc(m.a.name)}"></button>`).join("");
const files = m => m.files.map(f => `<a class="file" href="${esc(f.url)}" target="_blank">${I.file}${esc(f.name)}</a>`).join("");

/* Only what changed is replaced, so an update never makes the page flicker or lose its place. */
const last = {};
/* A half-written note outlives an update of the page around it. */
function draft() {
  const was = $("note"), text = was?.value, from = was?.selectionStart, on = document.activeElement === was;
  return () => { const e = $("note"); if (was && e && e !== was) { e.value = text; if (on) { e.focus({ preventScroll: true }); e.selectionStart = e.selectionEnd = from; } } };
}
function put(id, html) {
  if (last[id] === html) return;
  const e = $(id), held = document.activeElement, back = held && held !== e && e.contains(held) ? [...held.attributes].find(x => x.name.startsWith("data-") || x.name === "id") : null;
  const keep = draft(); last[id] = html; e.innerHTML = html; keep();
  if (back) e.querySelector(`[${back.name}="${CSS.escape(back.value)}"]`)?.focus({ preventScroll: true });
}
function putList(box, items) {
  const keep = draft();
  const had = new Map([...box.children].map(e => [e.dataset.key, e]));
  const kids = items.map(([key, html]) => {
    const e = had.get(String(key)); if (e && e.was === html) return e;
    const t = document.createElement("template"); t.innerHTML = html; const k = t.content.firstElementChild; k.dataset.key = key; k.was = html; return k;
  });
  if (kids.length !== box.children.length || kids.some((k, i) => k !== box.children[i])) {
    const keep = new Set(kids); [...box.children].forEach(e => keep.has(e) || e.remove());
    kids.forEach((k, i) => { if (box.children[i] !== k) box.insertBefore(k, box.children[i] || null); });
  }
  keep();
}

/* ---------- the characters' stats ---------- */
/* stats.py counts them. The game is what comes on top of the plain numbers, and it starts switched off. */
let game = false; try { game = JSON.parse(localStorage.getItem("night-shift-game")) === true; } catch {}
let order = "jobs", pane = "work";   /* the agent panel's tab */
const SKILLS = [["art", "Art"], ["coding", "Coding"], ["writing", "Writing"], ["research", "Research"], ["testing", "Testing"]];
const ORDERS = [["jobs", "Most used"], ["hours", "Most hours"], ["level", "Highest level"]];
const person = name => data.stats?.people?.[name.split(" ")[0]];
const hours = h => h >= 10 ? `${Math.round(h)}h` : `${h}h`;
const bars = p => `<div class="skills">${SKILLS.map(([k, t]) => [t, ...p.skills[k]]).sort((a, b) => b[1] - a[1] || b[2] - a[2]).map(([t, l, x]) => `<span>${t}</span><span class="track"><i style="width:${l ? Math.max(x, 4) : 0}%"></i></span><span>${l ? "Lv " + l : "none"}</span>`).join("")}</div>`;
/* Where a character has worked, behind "Show more". It stays open while that character is looked at. */
let more = "";
const worked = (p, name) => { const open = more === name; return `<button class="link-btn more" data-more="${esc(name)}" aria-expanded="${open}">${open ? "Show less" : "Show more"}</button>${open ? `<h4>Projects, most hours first</h4><ol class="worked">${(p.projects || []).map(([t, h, j, f]) => `<li><b>${esc(t || "Project not recorded")}</b><span>${hours(h)}</span><span>${plural(j, "job", "jobs")}</span><span>${f} finished</span></li>`).join("")}</ol>` : ""}`; };
/* The names don't say what a badge is for, so each one tells: on hover, and from the keyboard. */
const BADGES = { "Clocked In": "Finished a first piece of work", "Closer": "Finished 10 pieces of work", "Powerhouse": "Finished 100 pieces of work", "Regular": "Worked 10 hours", "Veteran": "Worked 100 hours", "Night owl": "Worked between midnight and 5 AM", "All-rounder": "Worked an hour or more in each of the five skills" };
const badge = (b, stop) => `<span data-tip="${esc(BADGES[b] || b)}"${stop ? ` tabindex="0" aria-label="${esc(`${b}: ${BADGES[b] || b}`)}"` : ""}>${esc(b)}</span>`;
function statsBlock(a) {
  const p = person(a.name); if (!p) return "";
  return `<section class="sheet"><h3>${esc(a.name.split(" ")[0])}, all projects</h3><p class="rank"><b>Level ${p.level} ${esc(p.title)}</b>${game ? `<em>${esc(p.mood)}</em>` : ""}</p><span class="track" title="${p.next}% of the way to level ${p.level + 1}"><i style="width:${p.next}%"></i></span>
  <div class="three-nums"><span><b>${p.jobs}</b>${p.jobs === 1 ? "job" : "jobs"}</span><span><b>${hours(p.hours)}</b>worked</span><span><b>${p.finished}</b>finished</span></div>${bars(p)}${game && p.badges.length ? `<div class="badges">${p.badges.map(b => badge(b, true)).join("")}</div>` : ""}${worked(p, a.name.split(" ")[0])}</section>`;
}
/* For choosing a character: what they are best at, and who is best at one kind of work. */
let skill = "";
const KIND_NAME = Object.fromEntries(SKILLS), kindName = a => KIND_NAME[a.category[0]] || "";
/* Which of the five an agent's task counts as, and how the board knows. */
const taskKind = a => { const [k, how] = a.category; return !k ? "The board can't tell what kind of task this is." : how === "guess" ? `This looks like ${k === "art" ? "an" : "a"} ${KIND_NAME[k]} task, guessed from its title.` : `This is ${k === "art" ? "an" : "a"} ${KIND_NAME[k]} task.`; };
const kindButton = a => `<button class="kind${a.category[1] === "guess" ? " guess" : ""}" data-kinds="${esc(a.id)}" title="${esc(taskKind(a))} Click to change it." aria-label="${esc(taskKind(a))} Change it">${kindName(a) ? kindName(a) + (a.category[1] === "guess" ? "?" : "") : "Set category"}</button>`;
const skillOf = name => { const p = person(name); return p && skill ? p.skills[skill] : [0, 0]; };
/* The same figures as the Stats tab, the five skills in one order so the cards can be compared down a column. */
const earned = name => {
  const p = person(name), l = p ? p.level : 0, next = p ? p.next : 0;
  return `<span class="full${p ? "" : " new-face"}"><span class="rank"><em>${p ? `Level ${l} ${esc(p.title)}` : "No work yet"}</em>${p && game ? `<i>${esc(p.mood)}</i>` : ""}</span><span class="track"${p ? ` title="${next}% of the way to level ${l + 1}"` : ""}><i style="width:${next}%"></i></span>
  <span class="counts"><span><b>${p ? p.jobs : 0}</b> ${p?.jobs === 1 ? "job" : "jobs"}</span><span><b>${hours(p ? p.hours : 0)}</b> worked</span><span><b>${p ? p.finished : 0}</b> finished</span></span>
  <span class="skills">${SKILLS.map(([k, t]) => { const [lv, x] = p ? p.skills[k] : [0, 0], on = skill === k ? ' class="on"' : ""; return `<span${on}>${t}</span><span class="track"><i style="width:${lv ? Math.max(x, 4) : 0}%"></i></span><span${on}>${lv ? "Lv " + lv : "none"}</span>`; }).join("")}</span>${p && game && p.badges.length ? `<span class="badges">${p.badges.map(b => badge(b)).join("")}</span>` : ""}</span>`;
};
/* Best at the chosen kind of work first, then by level. Those without any come last, in their usual order. */
const ranked = cast => [...cast].sort((a, b) => {
  const [x, y] = [a, b].map(c => { const name = PEOPLE.find(n => n.toLowerCase() === c), p = person(name); return [...skillOf(name), p ? p.level : 0, p ? p.next : 0]; });
  for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return y[i] - x[i];
  return 0;
});
function rosterRows() {
  const all = Object.entries(data.stats?.people || {}).sort((a, b) => b[1][order] - a[1][order] || b[1].hours - a[1].hours || a[0].localeCompare(b[0]));
  return all.map(([name, p], i) => `<li><small>${i + 1}</small>${av({ name })}<span><b>${esc(name)}</b><small>Level ${p.level} ${esc(p.title)}, ${esc(p.mood.toLowerCase())}</small></span><span class="fig"><b>${p.jobs}</b>${p.jobs === 1 ? "job" : "jobs"}</span><span class="fig"><b>${hours(p.hours)}</b>worked</span><span class="fig"><b>${p.finished}</b>finished</span></li>`).join("") || '<li class="none">Nobody has worked yet.</li>';
}

/* ---------- the page ---------- */
function rail() {
  const row = p => { const w = n(p, "waiting"), k = n(p, "working"); return `<button class="chan" data-p="${esc(p)}" aria-current="${!themed && !setting && proj === p}">${p === "all" ? I.home + "<b>Overview</b>" : `${dot(k ? "working" : w ? "waiting" : n(p, "quiet") ? "quiet" : "done")}<b>${esc(P[p])}</b>${w ? `<em title="${w} waiting on you">${w}</em>` : ""}`}</button>`; };
  const of = kind => Object.keys(P).filter(p => KIND[p] === kind).map(row).join(""), chats = of("category");
  put("chans", row("all") + "<h2>Projects</h2>" + of("project") + (chats && "<h2>Other chats</h2>" + chats) + `<h2>Board</h2><button class="chan" id="toTheme" aria-current="${themed}">${I.theme}<b>Theme</b></button><button class="chan" id="toSettings" aria-current="${setting}">${I.gear}<b>Settings</b></button>${game ? `<button class="chan" id="toRoster">${I.list}<b>Roster</b></button>` : ""}<button class="chan game" id="toGame" role="switch" aria-checked="${game}">${I.spark}<b>Studio game</b><span class="knob"></span></button>`);
  const newest = cloud => Math.max(0, ...team("all").filter(a => a.cloud === cloud).map(a => a.touched)), line = (t, name) => `<p class="${t && minutes(t) < QUIET ? "working" : "quiet"}">${dot("")}${name}<time>${t ? ago(t) : "nothing yet"}</time></p>`;
  put("link", line(newest(false), "Your computer") + (data.repo ? line(newest(true), "Cloud projects") : "") + (data.trouble ? `<p class="stuck">Cloud updates haven't loaded since ${clock(data.trouble)}</p>` : ""));
  const bad = looks?.themes[looks.active]?.problems || []; $("problems").hidden = !bad.length;
  put("problems", bad.length ? `<summary>${plural(bad.length, "file", "files")} in ${esc(looks.active)} can't be used</summary><ul>${bad.slice(0, 30).map(p => `<li>${esc(p)}</li>`).join("")}</ul>` : "");
}
const today = p => M.filter(m => m.kind === "done" && (p === "all" || m.a.p === p) && new Date(m.t).toDateString() === new Date().toDateString()).length;
function hero() {
  put("title", proj === "all" ? (q ? "Search" : "All updates") : esc(P[proj]) + (KIND[proj] === "project" ? `<button class="edit" id="editRoom" title="Choose another studio" aria-label="Choose another studio for ${esc(P[proj])}">${I.edit}</button>` : ""));
  const w = n(proj, "working"), z = n(proj, "quiet"), d = today(proj);
  put("sub", [`<b class="working">${w} working</b>`, z && `<b class="quiet">${z} gone quiet</b>`, `<b class="done">${d}</b> ${d === 1 ? "post" : "posts"} <b class="done">finished</b> today`].filter(Boolean).join(", "));
  const off = isOffice(); $("view").hidden = proj === "all"; document.querySelector("main").classList.toggle("off", off);
  document.querySelectorAll("[data-v]").forEach(b => b.setAttribute("aria-pressed", (b.dataset.v === "office") === off));
  const wall = proj !== "all" && looks && (pic(room(proj) + "-wall") || pic(room(proj)));
  const back = `radial-gradient(60% 95% at 0 100%,#0c0915e6 20%,#0c091500),${wall ? `url("${wall}")` : "var(--sky)"}`;
  if (last.back !== back) $("back").style.backgroundImage = last.back = back;
  $("app").className = "app " + (isHome() ? "at-home" : off ? "at-office" : "at-chat" + (wall ? "" : " at-all"));
}
const asks = () => M.filter(m => m.kind === "ask" && !m.old).reverse();
function pins() {
  const w = asks(), here = m => proj !== "all" && m.a.p === proj; w.sort((x, y) => here(y) - here(x));
  $("need").className = "btn need" + (w.length ? "" : " clear");
  put("need", I.pin + (w.length ? `${w.length}<span>waiting on you</span>` : "<span>Nothing waiting</span>"));
  $("need").setAttribute("aria-label", w.length ? w.length + " waiting on you" : "Nothing waiting");
  put("list", w.length ? w.map(m => `<button class="pin" data-k="${m.k}">${av(m.a)}<span><strong>${esc(m.text)}</strong><small>${esc(m.a.name)}, ${esc(P[m.a.p])}, ${clock(m.t)}</small></span></button>`).join("") : '<p class="none" style="padding:1.2rem">Nobody is waiting on you.</p>');
}
const list = on => { $("list").hidden = !on; $("need").setAttribute("aria-expanded", !!on); };
/* What an agent needs, and the ways to answer it. */
const need = a => a.ask.kind === "review" ? "Wants your OK" : "Has a question";
/* An answer goes straight to the chat when Claude Code on this computer is signed in. Otherwise it is copied, and the chat opens for pasting. */
const direct = a => link?.answers && a.to;
let reply = null;   /* {id, note, error, busy}: the answer being written */
function answers(a) {
  const r = reply?.id === a.id ? reply : null, can = a.ask.options.length && (direct(a) || a.chat);
  if (r?.note) return `<div class="reply"><textarea id="note" rows="2" maxlength="2000" aria-label="What should change?" placeholder="What should change?"${r.busy ? " disabled" : ""}></textarea><div class="opts"><button class="btn go" id="sendNote"${r.busy ? " disabled" : ""}>${r.busy ? "Sending…" : "Send"}</button><button class="btn" id="noNote"${r.busy ? " disabled" : ""}>Cancel</button></div>${r.error ? `<p class="wrong" role="alert">${esc(r.error)}</p>` : ""}</div>`;
  return `<div class="opts">${can ? a.ask.options.map((o, i) => `<button class="btn${i ? "" : " go"}" data-answer="${esc(o)}" data-of="${esc(a.id)}"${r?.busy ? " disabled" : ""}>${r?.busy === o ? "Sending…" : esc(o)}</button>`).join("") : ""}${chatLink(a)}${!a.chat && !can ? '<small class="soft">This chat hasn\'t given its link yet. Open it in the Claude app.</small>' : ""}</div>${r?.error || r?.told ? `<p class="wrong" role="alert">${esc(r.error || r.told)}</p>` : ""}`;
}
async function send(id, answer, note = "") {
  const a = A[id];
  if (a && !direct(a)) {
    const text = answer + "." + (note ? " " + note : "");
    let done = true; try { await navigator.clipboard.writeText(text); } catch { done = false; }
    open_(a.chat); reply = { id, told: done ? `Not sent yet: "${text}" is copied. Paste it in the chat that just opened.` : `Not sent yet. Write "${text}" in the chat that just opened.` }; return draw();
  }
  if (!a || !link) { reply = { id, error: "Night Shift's updater isn't answering. Use Open in Claude." }; return draw(); }
  reply = { id, note: reply?.id === id && reply.note, busy: answer }; draw();
  let error = "";
  try {
    const r = await (await fetch(`http://127.0.0.1:${link.port}/`, { method: "POST", body: JSON.stringify({ key: link.key, studio: a.p, name: a.name, session: a.session, asked: a.asked, answer, note }), signal: AbortSignal.timeout(100000) })).json();
    if (!r.ok) error = "Not sent. " + (r.error || "Something changed in the meantime. Look again.");
  } catch { error = "Not sent. Night Shift's updater isn't answering."; load("link.js"); }
  reply = error ? { id, note: !!note, error } : null; draw(); if (!error) refresh();
}
const open_ = url => window.open(url, "_blank", "noopener");
const chatLink = a => a.chat ? `<a class="btn" href="${esc(a.chat)}" target="_blank" rel="noopener">Open in Claude</a>` : "";
function feed() {
  put("bar", [["all", "All updates"], ["ask", "Questions"], ["done", "Finished"], ["work", "In progress"]].map(([k, t]) => `<button class="tab" data-t="${k}" aria-pressed="${tab === k}">${t}</button>`).join("") + (who ? `<button class="only" id="clearWho">Only ${esc(A[who].name)} ${I.x}</button>` : ""));
  const mine = a => (proj === "all" || a.p === proj) && (!who || a.id === who);
  const hits = M.filter(m => mine(m.a) && (tab === "all" || m.kind === tab) && (!q || `${m.a.name} ${m.a.task} ${m.text} ${P[m.a.p]}`.toLowerCase().includes(q)));
  const shown = hits.slice(-POSTS * older), out = [], place = a => proj === "all" ? `<span>${esc(P[a.p])}</span>` : "", lit = a => a.id === sel ? " mine" : "";
  if (shown.length < hits.length) out.push(["older", '<button class="more-btn" id="older">Show older posts</button>']);
  const since = seen[proj] || 0, first = since ? shown.findIndex(m => m.t > since) : -1;
  shown.forEach((m, i) => {
    if (i === first && i > 0) out.push(["new", '<div class="new">New since you last looked</div>']);
    const s = STATE[m.kind], ask = m.kind === "ask" && !m.old;
    out.push([m.k, `<article class="msg ${s}${ask ? " ask" : ""}${lit(m.a)}" data-by="${esc(m.a.id)}" id="m${m.k}">${av(m.a)}<div><div class="who"><button data-a="${esc(m.a.id)}"><b>${esc(m.a.name)}</b></button><span class="state"${m.old ? ' style="color:var(--soft)"' : ""}>${m.kind === "ask" ? m.old ? "Asked" : "Waiting on you" : m.kind === "done" ? "Finished" : "Working"}</span>${place(m.a)}</div><div class="bubble">${ask ? `<small class="needs">${need(m.a)}</small>` : ""}<span>${esc(m.text)}</span>${shots(m)}${files(m)}${ask ? `${m.a.ask.text && m.a.ask.text !== m.text ? `<p class="q">${esc(m.a.ask.text)}</p>` : ""}${answers(m.a)}` : ""}</div></div><div class="meta"><time>${clock(m.t)}</time></div></article>`]);
  });
  if (game && !q && tab === "all" && !who) {
    /* A new level is told where it was earned, among the posts of that time. */
    const from = shown.length < hits.length && shown[0] ? shown[0].t : 0;
    for (const u of data.stats?.ups || []) {
      const t = +new Date(u.time); if (t < from || proj !== "all" && u.project !== proj) continue;
      const after = shown.find(m => m.t > t), at = after ? out.findIndex(x => x[0] === after.k) : out.length;
      out.splice(at, 0, [`up ${u.who} ${u.level}`, `<div class="new up">${esc(u.who)} reached level ${u.level}</div>`]);
    }
  }
  const busy = q || tab !== "all" && tab !== "work" ? [] : team(proj).filter(a => mine(a) && (a.state === "working" || a.state === "quiet")).sort((a, b) => (a.state === "working") - (b.state === "working") || a.touched - b.touched);
  if (busy.length) out.push(["now", '<div class="new live">Right now</div>']);
  busy.forEach(a => out.push(["now " + a.id, `<article class="msg live ${a.state}${lit(a)}" data-by="${esc(a.id)}">${av(a)}<div><div class="who"><button data-a="${esc(a.id)}"><b>${esc(a.name)}</b></button><span class="state">${WORD[a.state]}</span>${place(a)}</div><div class="bubble"><span class="task">${esc(a.task)}</span>${a.now && a.now !== a.task ? `<span class="now">${esc(a.now)}</span>` : ""}${meter(a)}</div></div><div class="meta"><time>${ago(a.touched)}</time></div></article>`]));
  if (!out.length) out.push(["none", `<p class="none">${loaded ? q || tab !== "all" ? "No updates match. Try another filter." : "Posts appear here as agents finish things." : "Loading…"}</p>`]);
  const f = $("feed"), low = f.scrollHeight - f.scrollTop - f.clientHeight < 60;
  putList($("posts"), out); if (low) bottom();
}
function bottom() { const f = $("feed"), end = () => { f.style.scrollBehavior = "auto"; f.scrollTop = f.scrollHeight; f.style.scrollBehavior = ""; }; end(); stick = true; f.querySelectorAll("img").forEach(i => i.complete || i.addEventListener("load", () => stick && end(), { once: true })); }
let stick = true;
function side() {
  if (!sel) {
    const R = ["waiting", "working", "quiet", "done"], rows = team(proj).sort((p, q) => R.indexOf(p.state) - R.indexOf(q.state) || q.touched - p.touched), few = every ? rows : rows.slice(0, 6);
    put("side", `<div class="team"><h2>${proj === "all" ? "Everyone" : "Agents"}</h2><small>${rows.length}</small><button class="x" id="hideSide" aria-label="Close">${I.x}</button></div><div class="rows">${few.map(a => `<button class="row ${a.state}" data-a="${esc(a.id)}">${av(a)}<span><span class="top">${dot(a.state)}<b>${a.state === "quiet" ? "Quiet" : WORD[a.state]}</b><time>${a.state === "done" ? clock(a.touched) : ago(a.touched)}</time></span><strong>${esc(a.now || (a.state === "waiting" && lastOf(a) ? lastOf(a).title : a.task))}</strong>${a.state === "done" ? "" : meter(a)}<span class="top">${esc(a.name)}${kindName(a) ? ", " + kindName(a) : ""}${proj === "all" ? ", " + esc(P[a.p]) : a.seat >= 0 && floors(proj) > 1 ? ", floor " + (level(a) + 1) : ""}</span></span></button>`).join("")}${rows.length > 6 ? `<button class="more-btn" id="every">${every ? "Show fewer" : `Show all ${rows.length}`}</button>` : ""}</div>`);
    return;
  }
  const a = A[sel], sheet = statsBlock(a), tab = sheet ? pane : "work", key = sel + " " + tab, box = document.querySelector("#side .info"), top = last.who === key && box ? box.scrollTop : 0;
  put("side", `<div class="face"><img src="${pic(look(a) + "-face")}" alt="Portrait of ${esc(a.name)}"><button class="x" id="closeSide" aria-label="Back to all agents">${I.list}</button><div class="walk"><button class="x" data-walk="-1" aria-label="Previous agent">${I.left}</button><button class="x" data-walk="1" aria-label="Next agent">${I.right}</button><button class="x shut" id="hideSide" aria-label="Close">${I.x}</button></div><div class="name ${a.state}"><h2>${esc(a.name)}<button class="edit" data-cast="${esc(a.id)}" title="Choose another character" aria-label="Choose another character for ${esc(a.name)}">${I.edit}</button>${sheet ? `<span class="panes" role="group" aria-label="Show">${[["work", "Work"], ["stats", "Stats"]].map(([k, t]) => `<button data-pane="${k}" aria-pressed="${tab === k}">${t}</button>`).join("")}</span>` : ""}</h2><p>${dot(a.state)}${WORD[a.state]}${kindButton(a)}<em>${proj !== "all" && a.seat >= 0 && floors(a.p) > 1 ? "Floor " + (level(a) + 1) : esc(P[a.p])}, ${a.cloud ? "cloud" : "your computer"}</em></p></div></div>
  <div class="info">${tab === "stats" ? sheet : `<p class="task">${esc(a.task)}</p>${a.now && a.now !== a.task ? `<p class="now">${esc(a.now)}</p>` : ""}${a.doing ? `<p class="doing">${esc(a.doing)}</p>` : ""}${meter(a)}<div class="nums"><span>Updated ${ago(a.touched)}</span></div>
  ${a.ask ? `<div class="wants"><h3>${need(a)}</h3>${a.ask.text ? `<p>${esc(a.ask.text)}</p>` : lastOf(a) ? `<p>${esc(lastOf(a).text)}</p>` : ""}${reply?.id === a.id && reply.note && !isOffice() ? '<p class="soft">Write your note in the chat.</p>' : answers(a)}</div>` : ""}
  ${a.steps.length ? `<h3>Steps</h3><ol class="steps">${a.steps.map(s => `<li class="${s.state}">${esc(s.text)}</li>`).join("")}</ol>` : ""}
  <h3>Posts</h3>${a.posts.slice(0, 60).map(m => {
    const on = open === m.k, more = m.images.length || m.files.length || m.text.replace(/\.$/, "") !== m.title, s = m.old ? "quiet" : STATE[m.kind], head = `<header><b>${m.old ? "Asked" : m.kind === "work" ? "Update" : WORD[STATE[m.kind]]}</b><time>${clock(m.t)}</time></header>`;
    return more ? `<article class="snap ${s}">${dot(s)}<button class="open" data-open="${m.k}" aria-expanded="${on}">${head}<strong>${esc(m.title)}${I.down}</strong></button>${on ? `<div class="more"><p>${esc(m.text)}</p>${shots(m)}${files(m)}<div class="opts"><button class="btn" data-k="${m.k}">Show in chat</button></div></div>` : ""}</article>` : `<article class="snap ${s}">${dot(s)}${head}<p>${esc(m.title)}</p></article>`;
  }).join("") || "<p>No posts yet.</p>"}`}</div>
  <div class="acts">${a.ask ? "" : a.cloud ? chatLink(a) : '<small class="soft">This chat is in the Claude app on your computer.</small>'}<button class="btn" data-only="${esc(a.id)}">${who === a.id ? "Show everyone" : `Only show ${esc(a.name)}`}</button></div>`);
  last.who = key; const now = document.querySelector("#side .info"); if (now) now.scrollTop = top;
}
/* The arrows go through the agents of the open project, or through everyone. */
function walk(d) {
  const T = team(proj), i = T.findIndex(a => a.id === sel); pick(T[(i + d + T.length) % T.length].id);
  document.querySelector(`[data-walk="${d}"]`).focus();
}
/* One selection for both views: their posts light up in the chat, their desk in the office. */
function pick(id, stay) {
  sel = id; open = null; if (who && id) who = id;
  if (id && A[id].seat >= 0) floor = level(A[id]);
  draw(); if (id && !stay && !isOffice()) latest();
}
const latest = () => { const e = [...document.querySelectorAll("[data-by]")].filter(e => e.dataset.by === sel).pop(); if (e) { stick = false; e.scrollIntoView({ block: "center" }); } };
function show(v) { view = v; hash(); draw(); if (v === "chat") sel ? latest() : bottom(); }
const hash = () => { history.replaceState(null, "", "#" + (themed ? "/theme" : setting ? "/settings" : proj === "all" ? "" : encodeURIComponent(proj) + (isOffice() ? "/office" : ""))); };

/* ---------- the painted offices ---------- */
const level = a => Math.floor(a.seat / FLOOR), floors = p => Math.max(0, ...team(p).map(level)) + 1, on = (p, f) => team(p).filter(a => level(a) === f);
/* What is on each monitor: one small moving picture per kind of work. The agent's own word for it counts, or else it is guessed from the task. */
const INK = { studio1: ["#6fe0ff", "#ff6ad0", "#b9a2ff", "#e9e4f7"], studio2: ["#f0dfae", "#8fb4dc", "#a9c79a", "#f2eee4"], studio3: ["#5ff0b0", "#ff8ad4", "#d8f58a", "#e4f5ea"], studio4: ["#ff9a4d", "#ffd08a", "#a9bccb", "#f5ebe2"],
  studio5: ["#7fdcff", "#b8c8ff", "#8ff0e0", "#eef6fb"], studio6: ["#ff7fb0", "#ffb070", "#c9a0ff", "#fbe8ee"], studio7: ["#ffe45c", "#6fa8ff", "#7fe0ff", "#eef0fb"], studio8: ["#4fe8d8", "#ffb066", "#8fb8ff", "#eaf5f2"] };
const WORK = [["testing", /\b(tests?|testing|verif\w*|check\w*|qa|review\w*|audit\w*)\b/i], ["art", /\b(art|paint\w*|draw\w*|icons?|images?|pictures?|portraits?|logos?|sprites?|design\w*|look|video)\b/i], ["research", /\b(research\w*|search\w*|find\w*|explor\w*|investigat\w*|compare\w*|read\w*)\b/i], ["writing", /\b(writ\w*|docs?|document\w*|readme|notes?|plan\w*|report\w*|text|story)\b/i], ["coding", /\b(code|coding|fix\w*|build\w*|implement\w*|refactor\w*|bugs?|api|server|page|site|app|install\w*|deploy\w*)\b/i]];
const SCREEN = { coding: "code", testing: "test", art: "art", research: "research", writing: "write" };
const kindOf = a => SCREEN[a.category[0] || a.activity] || "general";
const rnd = n => { const x = Math.sin(n * 12.9898 + 4.1) * 43758.5453; return x - Math.floor(x); };
const DRAW={
  // an editor: lines are typed at the bottom and the code moves up
  code(g,t,c){
    bar(g,26,8,158,96,'#17131f');bar(g,0,8,26,96,'#201a2b');for(let i=0;i<11;i++)bar(g,4+(i%4?3:0),13+i*8,10+rnd(i)*8,2,i===3?c[3]:'#8a8299');
    const s=t/1.3,L=Math.floor(s),f=s-L,up=Math.min(1,f*5);
    for(let k=-14;k<=0;k++){const n=L+k,y=94+(k+1-up)*6.6;if(y<10)continue;let x=40+Math.floor(rnd(n)*4)*7;bar(g,31,y,4,2,'#5d556e');if(rnd(n+.7)<.12)continue;
      const parts=2+Math.floor(rnd(n+.2)*4);for(let j=0;j<parts;j++){let w=7+rnd(n*3+j)*20;if(!k){const left=40+(f-.1)*170-x;if(left<=0)break;w=Math.min(w,left)}bar(g,x,y,w,2.8,c[Math.floor(rnd(n*7+j)*4)]);x+=w+4}
      if(!k&&t%1<.6)bar(g,x,y-1.5,2,6,'#fff')}
    bar(g,26,8,158,3,'#17131f')},
  // a drawing program: a night skyline is painted stroke by stroke, then the next one starts
  art(g,t,c,seed){
    bar(g,0,8,184,96,'#1c1824');for(let i=0;i<8;i++)bar(g,5,14+i*10,7,6,i===2?c[0]:'#6d647f');
    for(let i=0;i<6;i++)bar(g,164,14+i*7,14,5,[c[0],c[1],c[2],c[3],'#3a2a63','#151022'][i]);for(let i=0;i<4;i++)bar(g,164,62+i*9,14,2.4,'#6d647f');
    const T=17,n=Math.floor(t/T)+seed,p=Math.min(1,(t%T)/14),X=20,Y=13,W=137,H=86,R=9,h=H/R;
    const pic=()=>{const s=g.createLinearGradient(0,Y,0,Y+H);s.addColorStop(0,'#1d1450');s.addColorStop(.45,c[n%2?2:1]);s.addColorStop(.68,c[n%2?1:0]);s.addColorStop(.69,'#171043');s.addColorStop(1,c[n%2?0:1]);g.fillStyle=s;g.fillRect(X,Y,W,H);
      g.fillStyle='#fff3d6';g.beginPath();g.arc(X+30+rnd(n)*76,Y+30,11,0,7);g.fill();
      for(let i=0;i<13;i++){const b=14+rnd(n*9+i)*34,x=X+i*10.6;bar(g,x,Y+H*.69-b,9.4,b,'#140d33');for(let j=0;j<b/7-1;j++)if(rnd(n+i*5+j)>.4)bar(g,x+2+(j%2)*3,Y+H*.69-b+4+j*6,2.6,2.6,c[(i+j)%4])}
      for(let i=0;i<7;i++)bar(g,X+8+rnd(i+n)*100,Y+H*.75+i*3,16+rnd(i)*16,1.4,c[i%4])};
    bar(g,X,Y,W,H,'#3b3358');g.save();g.globalAlpha=.2;pic();g.restore();
    const at=p*R,r=Math.min(R-1,Math.floor(at)),q=p<1?at-r:1,l=r%2?X+W*(1-q):X;
    g.save();g.beginPath();g.rect(X,Y,W,r*h);g.rect(l,Y+r*h,W*q,h+.5);g.clip();pic();g.restore();
    if(p<1){g.fillStyle='#fff';g.beginPath();g.arc(r%2?l:X+W*q,Y+(r+.5)*h,4,0,7);g.fill()}},
  // a browser: results with pictures scroll by, and one line gets marked
  research(g,t,c){
    bar(g,0,8,184,96,'#211d2b');const s=t/3.2,L=Math.floor(s),f=Math.min(1,(s-L)*2.2),e=f*f*(3-2*f);
    for(let k=0;k<4;k++){const n=L+k,y=24+(k-e)*32;const a=g.createLinearGradient(8,y,48,y+26);a.addColorStop(0,c[n%4]);a.addColorStop(1,'#33264f');g.fillStyle=a;g.fillRect(8,y,44,26);bar(g,14,y+15,12+rnd(n)*20,11,'#ffffff40');
      bar(g,60,y+1,60+rnd(n+.3)*40,4.5,c[0]);for(let i=0;i<3;i++){const w=78+rnd(n*4+i)*36;if(k===1&&i===1)bar(g,59,y+8.5+i*6,(w+2)*Math.min(1,Math.max(0,(s-L-.5)*2.4)),5.5,'#ffcf7070');bar(g,60,y+10+i*6,w,2.4,'#c9c2d8')}}
    bar(g,0,8,184,14,'#332c42');bar(g,30,11,118,7,'#efe9f5');for(let i=0;i<3;i++)bar(g,6+i*7,12,4,4,c[i])},
  // a page of text that fills in
  write(g,t,c){
    bar(g,0,8,184,96,'#2a2534');bar(g,0,8,184,8,'#3a3348');for(let i=0;i<8;i++)bar(g,8+i*9,10.5,5,3,i===1?c[0]:'#988fab');
    const s=(t/1.5)%17,L=Math.floor(s),f=s-L,off=Math.max(0,s-9)*7;g.save();g.beginPath();g.rect(0,16,184,88);g.clip();bar(g,40,20-off,104,300,'#f1ecf6');bar(g,50,27-off,52,5,c[0]);
    for(let n=0;n<=L;n++){if(n%5===4)continue;let w=n%5===3?46:76+rnd(n)*8;if(n===L)w*=f;const y=38+n*7-off;bar(g,50,y,w,2.8,'#6b6280');if(n===L&&t%1<.6)bar(g,51+w,y-1.5,1.8,6,'#1c1530')}g.restore()},
  // a terminal: checks pass one after another
  test(g,t,c){
    bar(g,0,8,184,96,'#0f0d14');const s=(t/.62)%30,L=Math.floor(s);for(let k=0;k<11;k++){const n=L-10+k;if(n<0)continue;const y=17+k*6.8,bad=n===13;bar(g,8,y,4,4,bad?'#ff6b6b':'#63e6a5');bar(g,17,y+.6,40+rnd(n)*66,2.8,bad?'#ff9b9b':'#b9b3c7');bar(g,158,y+.6,12+rnd(n+.4)*6,2.8,'#6d647f')}
    bar(g,8,95,168,4,'#2c2638');bar(g,8,95,168*s/30,4,'#63e6a5')},
  // charts for anything else
  general(g,t,c){
    bar(g,0,8,184,96,'#17131f');bar(g,6,14,80,40,'#231d30');bar(g,92,14,86,40,'#231d30');bar(g,6,60,172,38,'#231d30');
    for(let i=0;i<8;i++){const h=8+(Math.sin(t*.5+i*1.7)+1)*12;bar(g,12+i*9,50-h,6,h,c[i%2])}
    for(let i=0;i<4;i++){bar(g,98,21+i*8,18,2.6,'#8a8299');bar(g,122,20+i*8,18+(Math.sin(t*.35+i*2)+1)*15,4.5,c[i])}
    const y=x=>79-Math.sin(x*.07+t*.7)*8-Math.sin(x*.19+t*1.1)*5;g.beginPath();g.moveTo(10,95);for(let x=10;x<=174;x+=4)g.lineTo(x,y(x));g.lineTo(174,95);g.fillStyle=c[0]+'40';g.fill();g.beginPath();for(let x=10;x<=174;x+=4)g.lineTo(x,y(x));g.strokeStyle=c[0];g.lineWidth=2.4;g.stroke()}
};
const bar = (g, x, y, w, h, c) => { g.fillStyle = c; g.fillRect(x, y, w, h); };
const calm = matchMedia("(prefers-reduced-motion:reduce)");
function screens() {
  const t = performance.now() / 1000;
  document.querySelectorAll(".scr").forEach(e => {
    const d = e.dataset, still = d.still || calm.matches; if (e.drawn && (still || !e.offsetParent)) return; e.drawn = true;
    const g = e.getContext("2d"), c = INK[d.room], s = +d.seed; DRAW[d.kind](g, (still ? 9 : t) + s * 3.7, c, s); bar(g, 0, 0, 184, 8, "#2b2438"); bar(g, 0, 0, 184, 2.5, c[3]);
    const v = g.createLinearGradient(0, 0, 184, 104); v.addColorStop(0, "#ffffff1c"); v.addColorStop(.4, "#ffffff00"); v.addColorStop(1, "#00000024"); g.fillStyle = v; g.fillRect(0, 0, 184, 104);
  });
}
let tick = 0; requestAnimationFrame(function run(t) { if (t - tick > 90) { tick = t; screens(); } requestAnimationFrame(run); });
/* The glass is a slanted box: its left edge, its top edge's slope and its height. */
const glass = S => { const [[a, b], [c, d], , [, e]] = S; return `left:${a}%;top:${b}%;width:${c - a}%;height:${(e - b) * .985}%;transform:skewY(${Math.atan2((d - b) * 1632, (c - a) * 2496)}rad)`; };
/* A card shows the floor with the most people at work. */
const busiest = p => { let b = 0; const c = f => on(p, f).length; for (let f = 1; f < floors(p); f++) if (c(f) > c(b)) b = f; return b; };
const place = ([x, y, w, h]) => `left:${x}%;top:${y}%;width:${w}%;height:${h}%`;
/* What stands before a person is the room's own picture again, cut out with the desk's mask. */
const cut = (R, { box: [x, y, w, h], front }) => `background:url(${pic(R)}) ${x / (100 - w) * 100}% ${y / (100 - h) * 100}%/${1e4 / w}% ${1e4 / h}%;-webkit-mask:url(${front}) 0 0/100% 100%;mask:url(${front}) 0 0/100% 100%`;
function paint(p, f) {
  if (!Object.keys(SEAT).length) return "";
  const T = [], R = room(p), D = SEAT[R]; on(p, f).forEach(a => T[a.seat % FLOOR] = a);
  return `<img class="floor" src="${pic(R)}" alt="">` + [0, 1, 2, 3, 4, 5].sort((a, b) => D[a].at[1] - D[b].at[1]).map(i => {
    const a = T[i];
    if (!a) return `<i style="${glass(D[i].screen)}"></i>`;
    return `<canvas class="scr ${a.state}" width="184" height="104" data-kind="${kindOf(a)}" data-room="${R}" data-seed="${a.seat}" ${a.state === "working" ? "" : 'data-still="1"'} style="${glass(D[i].screen)}"></canvas><img src="${pic(`${R}-${look(a)}-desk`, look(a) + "-desk")}" alt="" style="${place(D[i].box)}">${D[i].front ? `<b style="${place(D[i].box)};${cut(R, D[i])}"></b>` : ""}`;
  }).join("");
}
function office() {
  if (!isOffice() || !Object.keys(SEAT).length) { put("stage", ""); put("floors", ""); return; }
  const N = floors(proj); floor = Math.max(0, Math.min(floor, N - 1));
  put("floors", N < 2 ? "" : "<h2>Floors</h2>" + [...Array(N).keys()].reverse().map(f => {
    const c = ["waiting", "working", "quiet"].map(s => [s, on(proj, f).filter(a => a.state === s).length]).filter(x => x[1]);
    return `<button style="--f:${f}" data-f="${f}" aria-pressed="${f === floor}" aria-label="Floor ${f + 1}, ${c.map(x => x[1] + " " + x[0]).join(", ")}"><b>${f + 1}</b>${c.map(([s, k]) => `<span class="${s}">${dot(s)}${k}</span>`).join("")}</button>`;
  }).join(""));
  const spot = n => { const [x, y] = SEAT[room(proj)][n % FLOOR].at; return place([x - 5.91, y - 23.21, 14.77, 27.11]); };
  put("stage", `<div class="room paint">${paint(proj, floor)}${on(proj, floor).map(a => `<button class="seat ${a.seat % FLOOR < 2 ? "behind" : ""}" data-a="${esc(a.id)}" aria-pressed="${sel === a.id}" aria-label="${esc(a.name)}, ${WORD[a.state]}" style="${spot(a.seat)}"><span class="tag ${a.state === "waiting" ? "asking" : ""}">${dot(a.state)}${esc(a.name)}${a.state === "waiting" ? I.pin : ""}${a.state === "working" && a.count ? `<small>${a.count.done}/${a.count.of}</small>` : ""}</span></button>`).join("")}</div>`);
}

/* ---------- the overview ---------- */
function home() {
  if (!isHome()) return;
  const h = new Date().getHours(), k = n("all", "working"), w = asks(), num = c => `<div class="${c}"><b>${n("all", c)}</b><span>${cap(c)}</span></div>`;
  put("hello", `<div><h1>${h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening"}</h1><p>${!team("all").length ? loaded ? "The office is quiet. Agents take a desk when they start working." : "Loading…" : `${k ? `<b class="working">${k}</b> ${k === 1 ? "agent is" : "agents are"} at <b class="working">work</b>` : "Nobody is working right now"}, and ${w.length ? `<b class="waiting">${w.length}</b> ${w.length === 1 ? "is" : "are"} <b class="waiting">waiting</b> on you` : "nobody is waiting on you"}.`}</p></div><div class="three">${num("working")}${num("waiting")}${num("done")}</div>`);
  const tile = p => {
    const T = team(p), f = ["working", "waiting"].filter(s => n(p, s)).map(s => `<span class="${s}">${dot(s)}${n(p, s)} ${s}</span>`).join("") || `<span class="done">${dot("done")}${n(p, "quiet") ? "Quiet" : "All done"}</span>`;
    const lead = T.filter(a => a.state === "working" && a.count).sort((a, b) => b.touched - a.touched)[0];
    return [p, `<button class="tile" data-p="${esc(p)}"><span class="paint" aria-hidden="true">${paint(p, busiest(p))}</span><span class="flag">${f}</span><span class="cap"><span><strong>${esc(P[p])}</strong><small>${plural(T.length, "agent", "agents")}${floors(p) > 1 ? ` on ${floors(p)} floors` : ""}, ${clock(Math.max(...T.map(a => a.touched)))}</small>${lead ? meter(lead) : ""}</span><span class="faces">${T.slice(0, 4).map(a => `<img class="${a.state}" src="${pic(look(a) + "-face-small", look(a) + "-face")}" alt="">`).join("")}${T.length > 4 ? `<i>+${T.length - 4}</i>` : ""}</span></span></button>`];
  };
  const of = kind => Object.keys(P).filter(p => KIND[p] === kind).map(tile), chats = of("category");
  putList($("tiles"), of("project")); $("others").hidden = !chats.length; putList($("chats"), chats);
  put("aside", `<h2>Waiting on you</h2><div class="asks">${w.slice(0, every ? 99 : 4).map(m => `<button data-k="${m.k}">${av(m.a)}<span><strong>${esc(m.a.task)}</strong><span class="txt">${esc(m.text)}</span><small>${esc(m.a.name)}, ${esc(P[m.a.p])}</small></span></button>`).join("") || '<p class="none" style="padding:1rem 0;text-align:left">Nobody is waiting on you.</p>'}</div>${w.length > 4 ? `<button class="more-btn" id="every">${every ? "Show fewer" : `Show all ${w.length}`}</button>` : ""}
  <h2>Latest activity</h2><div class="acty">${M.filter(m => m.kind !== "ask" || m.old).slice(-6).reverse().map(m => `<button data-k="${m.k}">${dot(m.old ? "quiet" : STATE[m.kind])}<span class="l"><b>${esc(m.a.name)}</b><time>${clock(m.t)}</time></span><span class="txt">${esc(m.title)}</span><small>${esc(P[m.a.p])}</small>${m.images[0] ? `<img class="mini" src="${esc(m.images[0])}" alt="">` : ""}</button>`).join("")}</div><button class="more-btn" id="allUp">Show all updates</button>`);
}

/* ---------- the theme: who and what is painted ---------- */
const FACTS = [["look", "Look"], ["wears", "Wears"], ["head", "Head"], ["details", "Details"], ["sits", "Sits"]];
/* One desk of a painted room, close up, with a person at it. */
function closeUp(name, still = true) {
  const R = Object.keys(SEAT)[0], D = R && SEAT[R][0]; if (!D) return "";
  const [x, y, w, h] = [D.box[0] + D.box[2] * .13, D.box[1] + D.box[3] * .14, D.box[2] * .72, D.box[3] * .72];
  return `<span class="paint" style="width:${1e4 / w}%;left:${-x / w * 100}%;top:${-y / h * 100}%"><img class="floor" src="${pic(R)}" alt=""><canvas class="scr" width="184" height="104" data-kind="${["code", "art", "research", "write", "test"][sum(name) % 5]}" data-room="${R}" data-seed="${sum(name) % 6}" ${still ? 'data-still="1"' : ""} style="${glass(D.screen)}"></canvas><img src="${pic(`${R}-${name}-desk`, name + "-desk")}" alt="" style="${place(D.box)}">${D.front ? `<b style="${place(D.box)};${cut(R, D)}"></b>` : ""}</span>`;
}
function theme() {
  if (!looks) return;
  const own = looks.layers[0], all = Object.keys(SEAT), used = users();
  const rooms = all.map((r, i) => {
    const mine = Object.keys(P).filter(p => room(p) === r);
    return `<article class="hall"><button data-shot="${pic(r)}" aria-label="Enlarge studio ${i + 1}"><img src="${pic(r)}" alt="Studio ${i + 1}"></button><p>${mine.map(p => KIND[p] === "project" ? `<button class="link-btn" data-room="${esc(p)}">${esc(P[p])}${I.edit}</button>` : `<span>${esc(P[p])}</span>`).join("") || (r === BASEMENT ? "Basement, for other chats" : "Free")}</p></article>`;
  }).join("");
  put("theme", `<header><h1>${esc(own.name)} theme</h1><p>${plural(CAST.length, "character", "characters")} and ${plural(all.length, "studio", "studios")}. Each name belongs to one face. Click a picture to see it large, or a name with a pencil to change who or what goes there.</p></header>
  <section><h2>Characters</h2><div class="cast">${CAST.map((c, i) => {
    /* The words come from the same theme as the portrait. */
    const from = looks.layers.find(t => t.files[c + "-face"]), f = from?.people?.[c] || {}, name = PEOPLE.find(n => n.toLowerCase() === c);
    return `<article style="--k:${f.color || "#a78bfa"}"><div class="two"><button data-shot="${pic(c + "-face")}" aria-label="Enlarge portrait"><img src="${pic(c + "-face")}" alt="Portrait of ${name}"></button><button class="crop" data-desk="${c}" aria-label="Enlarge ${name} at the desk">${closeUp(c)}</button></div><h3><small>${i + 1}</small>${name}</h3>${f.who ? `<p>${esc(f.who)}</p>` : ""}${f.style ? `<strong>${esc(f.style)}</strong>` : ""}<dl>${FACTS.filter(([k]) => f[k]).map(([k, t]) => `<dt>${t}</dt><dd>${esc(f[k])}</dd>`).join("")}</dl>${(used[c] || []).slice(0, 3).map(a => `<button class="link-btn" data-cast="${esc(a.id)}">${dot(a.state)}<span>${esc(P[a.p])}: ${esc(a.task)}</span>${I.edit}</button>`).join("")}</article>`;
  }).join("")}</div></section><section><h2>Studios</h2><div class="halls">${rooms}</div></section>`);
}
/* Who plays each character now. */
const users = () => { const out = {}; for (const a of Object.values(A)) (out[look(a)] ||= []).push(a); return out; };

/* ---------- choosing a character or a studio ---------- */
/* The page is a plain file, so the live-update service on this computer saves the choice. link.js says how to reach it. */
let link = null, choice = null, want = null;
window.nightShiftLink = l => { link = l; };
function chooser(kind, id) {
  choice = { kind, id }; if (kind === "cast") skill = A[id].category[0]; $("choose").className = "for-" + kind; drawChoice(); $("choose").showModal();
  $("choose").querySelector("[aria-current=true]")?.scrollIntoView({ block: "center" });
}
function drawChoice(note = "") {
  const { kind, id } = choice, say = note ? `<p class="wrong" role="alert">${note}</p>` : "", close = `<button class="x" id="closeChoice" aria-label="Close">${I.x}</button>`;
  if (kind === "kind") {
    const a = A[id];
    put("choose", `<header><div><h2>What kind of task is ${esc(a.name)} on?</h2><p>${esc(a.task)}</p></div>${close}</header>${say}<p class="tasked">${esc(taskKind(a))} The skill points for it go to the one you pick.</p><div class="kinds">${SKILLS.map(([k, t]) => `<button class="btn${a.category[0] === k ? " go" : ""}" data-take="${k}" aria-current="${a.category[0] === k}">${t}</button>`).join("")}</div>`);
  } else if (kind === "roster") {
    put("choose", `<header><div><h2>Roster</h2><p>What each character has earned, in every project.</p></div>${close}</header><div class="sorts">${ORDERS.map(([k, t]) => `<button class="tab" data-order="${k}" aria-pressed="${order === k}">${t}</button>`).join("")}</div><ol class="roster">${rosterRows()}</ol>`);
  } else if (kind === "cast") {
    const a = A[id], used = users(), now = look(a);
    put("choose", `<header><div><h2>Choose a character for ${esc(a.name)}</h2><p>Past tasks and posts change along, but earned stats stay. Picking someone another agent has swaps the two.</p></div>${close}</header>${say}<p class="tasked">${esc(taskKind(a))} <button class="link-btn" data-kinds="${esc(a.id)}">Change${I.edit}</button></p><div class="sorts"><span>Best at</span>${[["", "Anything"], ...SKILLS].map(([k, t]) => `<button class="tab" data-skill="${k}" aria-pressed="${skill === k}">${t}</button>`).join("")}</div><div class="faces-grid">${ranked(CAST).map(c => {
      const name = PEOPLE.find(n => n.toLowerCase() === c), on = [...new Set((used[c] || []).filter(x => x.state !== "done").map(x => P[x.p]))];
      return `<button data-take="${name}" aria-current="${c === now}"><span class="who"><img src="${pic(c + "-face")}" alt=""><b>${name}</b>${c === now ? "<small>Now</small>" : ""}</span>${earned(name)}<span class="on-project">Project: <b>${on.length ? esc(on.join(", ")) : "none"}</b></span></button>`;
    }).join("")}</div>`);
  } else {
    const now = room(id);
    put("choose", `<header><div><h2>Choose a studio for ${esc(P[id])}</h2><p>A project that already has it swaps places.</p></div>${close}</header>${say}<div class="rooms-grid">${halls().map(r => {
      const who = Object.keys(P).filter(p => p !== id && room(p) === r), t = r === now ? "Now" : who.length ? "Swap with " + esc(P[who[0]]) : "Free";
      return `<button data-take="${r}" aria-current="${r === now}"><img src="${pic(r)}" alt="Studio ${r.slice(6)}"><small class="${t === "Free" ? "free" : ""}">${t}</small></button>`;
    }).join("")}</div>`);
  }
}
async function take(value) {
  const { kind, id } = choice, a = A[id]; let ask;
  if (kind === "kind") ask = { studio: a.p, name: a.name, session: a.session, category: value };
  else if (kind === "cast") {
    if (value.toLowerCase() === look(a) && a.name.startsWith(value)) return $("choose").close();
    ask = { studio: a.p, name: a.name, session: a.session, character: value };
  } else {
    const now = room(id), other = Object.keys(P).find(p => p !== id && KIND[p] === "project" && room(p) === value);
    if (value === now) return $("choose").close();
    ask = { rooms: { [id]: value, ...(other ? { [other]: now } : {}) } };
  }
  try {
    if (!link) throw 0;
    const r = await (await fetch(`http://127.0.0.1:${link.port}/`, { method: "POST", body: JSON.stringify({ key: link.key, ...ask }), signal: AbortSignal.timeout(8000) })).json();
    if (!r.ok) throw 0;
    if (r.name && sel === id) want = { from: id, to: a.p + "/" + r.name };
    if (r.name && who === id) who = null;
    $("choose").close(); follow(); refresh();
  } catch { load("link.js"); drawChoice("That couldn't be saved. Night Shift's updater isn't answering. Try again in a moment."); }
}
/* After a change of character, the panel stays with the same agent. */
const follow = () => { if (want && A[want.to]) { const to = want.to; want = null; sel = to; draw(); } };
/* ---------- settings: only this computer, or cloud projects too ---------- */
let form = null;   /* what is being changed: {full, repo, names, busy, error, done, open} */
const slugOf = r => (r.match(/[:/]([^:/]+\/[^/]+?)(?:\.git)?\/?$/) || [])[1] || "";
const rules = f => `Night Shift board (repo ${slugOf(f.repo) || "you/your-repo"}): report status only with night-shift/status.py, per its README. Use this project's name as "project".
- Report first, before any other work, with --activity, --chat and --session. Then on every change: working, waiting on me, done.
- Multi-item work: keep a running count and current item, e.g. "4/30 characters, painting 5".
- Post each finished item separately as it's done, with its picture if visual. Don't wait to be asked.
- Change only your own thread's status file.${f.names ? "\n- If I call someone by name, look the name up in night-shift/names.md in the project folder." : ""}
- Never put passwords, keys or personal details in a status, post or picture.
- Push to main, never force-push. No Claude attribution.`;
function settings() {
  const saved = { full: !!data.repo, repo: data.repo || "", names: !!data.names }, f = form || (form = { ...saved, names: saved.full ? saved.names : true });
  const same = f.full === saved.full && (!f.full || f.repo === saved.repo && f.names === saved.names), off = f.busy ? " disabled" : "";
  const copy = copyBox;
  const away = (url, text) => `<a href="${url}" target="_blank" rel="noopener">${text}</a>`;
  put("theme", `<header><h1>Settings</h1><p>Choose what Night Shift shows, and whether anything leaves this computer.</p></header>${setupList(f)}${startupBox(f)}${reloadBox()}<section class="prefs"><h2>Where agents report</h2>
  <div class="modes" role="radiogroup" aria-label="Where agents report"><button role="radio" data-mode="local" aria-checked="${!f.full}"${off}><strong>Only this computer</strong><span>Shows the chats that run here. Nothing is uploaded. In chat, use a thread's title to talk about it.</span></button>
  <button role="radio" data-mode="full" aria-checked="${f.full}"${off}><strong>Full sync</strong><span>Also shows threads from Projects on claude.ai. They report through a repository of yours, a private folder on GitHub.</span></button></div>
  ${f.full ? `${saved.full ? "" : `<ol class="todo"><li>${away("https://github.com/new?name=night-shift-status&visibility=private", "Create a repository on GitHub")}. Choose <b>Private</b> and turn on <b>Add README</b>, then press Create repository.</li><li>On its page, press the green <b>Code</b> button and copy the address shown there.</li><li>Paste the address here and press Save.</li></ol>`}
  <label class="field"><b>Repository address</b><input id="repo" type="text" spellcheck="false" autocomplete="off" placeholder="https://github.com/you/night-shift-status.git" value="${esc(f.repo)}"${off}></label>
  <label class="tick"><input id="shareNames" type="checkbox"${f.names ? " checked" : ""}${off}><span><b>Share character names</b><br>Puts a small file of names in the repository whenever one changes, so you can ask for Ruby in chat and Claude knows which thread you mean.</span></label>
  <div class="note"><b>Keep it private.</b> Task titles, notes and pictures from your projects are stored in this repository, and its history keeps them. Never put passwords, keys or personal information in your chats or statuses.</div>` : saved.full ? `<div class="note">Threads from Projects leave the board. What is in your repository stays there, and comes back if you turn full sync on again.</div>` : ""}
  <div class="opts"><button class="btn go" id="saveSettings"${off || (same ? " disabled" : "")}>${f.busy ? "Checking the repository…" : same ? "Saved" : "Save"}</button></div>
  ${f.error ? `<p class="wrong" role="alert">${esc(f.error)}</p>` : ""}${f.access ? `<p>If the address is right, this computer may not be signed in to GitHub. Open a terminal, paste this command, press Enter and follow its questions. It needs ${away("https://cli.github.com", "GitHub's command line tool")}.</p>${copy("cmdGit", "gh auth login")}` : ""}${f.open ? '<p class="wrong" role="alert">This repository is public, so everyone can read your statuses. Make it private in its settings on GitHub.</p>' : ""}</section>
  ${saved.full && same ? `<section class="prefs"><h2>Connect a project</h2><p>Do this once for each project on claude.ai.</p><ol class="todo"><li>Open the project on ${away("https://claude.ai", "claude.ai")}, go to its settings and add this repository:${copy("slug", slugOf(saved.repo))}If it isn't in the list, ${away("https://claude.ai/connect-github", "connect GitHub")} and give Claude access to it.</li><li>Paste this into the project's instructions:${copy("rules", rules(saved))}</li><li>Start a thread in that project. It shows up here with its first report.</li></ol></section>
  <section class="prefs"><h2>Answer from the board</h2>${link && link.answers ? "<p>Ready. When you press an answer button, your answer goes straight to that agent's chat.</p>" : `<p>${link && link.claude === false ? `First ${away("https://code.claude.com/docs/en/setup", "install Claude Code")} on this computer. ` : ""}To let answer buttons send straight to an agent's chat, sign in once. Until then a button copies your answer and opens the chat.</p><ol class="todo"><li>Open a terminal, paste this command and press Enter:${copy("cmdClaude", "claude auth login")}</li><li>Sign in with the account you use on claude.ai.</li><li>Come back here and check.</li></ol><div class="opts"><button class="btn go" id="checkSign"${f.checking ? " disabled" : ""}>${f.checking ? "Checking…" : "Check"}</button></div>${f.signed && f.asked ? `<p class="wrong" role="alert">${f.signed}</p>` : ""}`}</section>` : ""}`);
}
/* What this computer has, and how to get what is missing. */
const SETUP = [
  ["claude", "Claude Code", () => `<a href="https://code.claude.com/docs/en/setup" target="_blank" rel="noopener">Install Claude Code</a>. Your Claude account has to include it.`],
  ["git", "Git 2.29 or newer", () => `Get it from <a href="https://git-scm.com/downloads" target="_blank" rel="noopener">git-scm.com</a>.`, 1],
  ["author", "Git knows your name", () => `Put your own name and email in these commands and run them in a terminal. They are stored with every change in your repository. ${copyBox("cmdAuthor", 'git config --global user.name "Your name"\ngit config --global user.email "you@example.com"')}`, 1],
  ["reached", "Your repository answers", () => data.repo ? "The last tries failed. Check your connection, and that this computer still has access to the repository." : "Choose Full sync below and save the address of your repository.", 1],
  ["answers", "Claude Code is signed in, for the answer buttons", () => `See "Answer from the board" below.`, 1]];
const copyBox = (id, text) => `<div class="copy"><pre id="${id}">${esc(text)}</pre><button class="btn go" data-copy="${id}">${form.copied === id ? "Copied" : "Copy"}</button></div>`;
/* One switch: whether the updater starts when the computer does. */
function startupBox(f) {
  const got = f.setup;
  return `<section class="prefs"><h2>Start with my computer</h2><p>Night Shift updates itself as soon as you open a Claude Code chat on this computer. Turn this on to have it updating right after a restart, before any chat.</p>
  <div class="opts"><button class="chan game" id="setStartup" role="switch" aria-checked="${!!got?.startup}" aria-label="Start with my computer"${!got || f.starting ? " disabled" : ""}><span class="knob"></span><b>${f.starting ? "Saving…" : !got ? "Checking…" : got.startup ? "On" : "Off"}</b></button></div>${f.startError ? `<p class="wrong" role="alert">${esc(f.startError)}</p>` : ""}</section>`;
}
async function toggleStartup() {
  const f = form, on = !f.setup.startup; Object.assign(f, { starting: true, startError: "" }); draw();
  try {
    if (!link) throw 0;
    const r = await (await fetch(`http://127.0.0.1:${link.port}/`, { method: "POST", body: JSON.stringify({ key: link.key, startup: on }), signal: AbortSignal.timeout(60000) })).json();
    f.setup.startup = !!r.startup; if (!r.ok) f.startError = r.error || "That couldn't be changed.";
  } catch { f.startError = "That couldn't be changed. Night Shift's updater isn't answering."; load("link.js"); }
  f.starting = false; draw();
}
function setupList(f) {
  const got = f.setup, items = SETUP.filter(x => f.full || !x[3]), miss = got ? items.filter(x => !got[x[0]]).length : 0;
  return `<section class="prefs"><h2>Setup check</h2>${!link || f.silent ? `<p class="wrong" role="alert">Night Shift's updater on this computer isn't answering, so nothing can be checked or saved. Ask Claude Code to open Night Shift, then reload this page.</p>` : !got ? "<p>Checking this computer…</p>" : `<p>${miss ? `${miss} of ${items.length} still missing${f.full ? " for full sync" : ""}.` : "Everything is in place."}</p><ul class="setup">${items.map(([k, name, help]) => `<li class="${got[k] ? "has" : "lacks"}"><i aria-hidden="true">${got[k] ? "✓" : "!"}</i><div><b>${name}</b>${got[k] ? "" : `<span class="sr"> missing</span><div>${help()}</div>`}</div></li>`).join("")}</ul>`}
  <div class="opts"><button class="btn" id="checkSetup"${f.checking ? " disabled" : ""}>${f.checking ? "Checking…" : "Check again"}</button></div></section>`;
}
async function checkSign() {
  const f = form; Object.assign(f, { checking: true, signed: "", silent: false }); draw();
  try {
    if (!link) throw 0;
    const r = await (await fetch(`http://127.0.0.1:${link.port}/`, { method: "POST", body: JSON.stringify({ key: link.key, check: true }), signal: AbortSignal.timeout(60000) })).json();
    f.setup = { ...r.setup, answers: r.answers }; if (r.answers === true) link.answers = true; else f.signed = "Not signed in yet on this computer.";
  } catch { f.silent = true; load("link.js"); }
  f.checking = false; draw();
}
async function saveSettings() {
  const f = form, want = { repo: f.full ? f.repo.trim() : "", names: f.full && f.names };
  if (f.full && !want.repo) { f.error = "Enter the address of your repository."; return draw(); }
  Object.assign(f, { busy: true, error: "", access: false, open: false }); draw();
  try {
    if (!link) throw 0;
    const r = await (await fetch(`http://127.0.0.1:${link.port}/`, { method: "POST", body: JSON.stringify({ key: link.key, ...want }), signal: AbortSignal.timeout(120000) })).json();
    if (r.ok) { f.open = r.public === true; f.repo = want.repo; refresh(); setTimeout(checkSign, 1500); } else { f.error = r.error || "That couldn't be saved."; f.access = !!r.access; if (r.saved) f.repo = want.repo; }
  } catch { f.error = "That couldn't be saved. Night Shift's updater isn't answering."; load("link.js"); }
  f.busy = false; draw();
}
function openSettings() { openTheme(); themed = false; setting = true; form = null; hash(); draw(); $("theme").scrollTop = 0; checkSign(); }
function openTheme() { setting = false; looked(); themed = true; sel = null; q = ""; $("q").value = ""; list(0); hash(); draw(); $("theme").scrollTop = 0; }

/* ---------- drawing and moving around ---------- */
function draw(end) {
  if (!looks && !loaded) return;
  if (proj !== "all" && !P[proj]) { proj = "all"; view = "chat"; }
  if (sel && !A[sel]) sel = null; if (who && !A[who]) who = null;
  if (themed || setting) { document.title = (setting ? "Settings" : "Theme") + " · Night Shift"; $("app").className = "app at-theme"; $("back").style.backgroundImage = last.back = "radial-gradient(60% 95% at 0 100%,#0c0915e6 20%,#0c091500),var(--sky)"; rail(); setting ? settings() : theme(); screens(); return; }
  document.title = (proj === "all" ? "" : P[proj] + " · ") + "Night Shift";
  rail(); hero(); home(); pins(); if (!isHome()) feed(); office(); side(); screens(); if (end) bottom();
}
function go(p) { looked(); themed = setting = false; proj = p; all = every = false; who = null; tab = "all"; q = ""; older = 1; $("q").value = ""; if (p !== "all" && sel && A[sel].p !== p || p === "all") sel = null; floor = sel ? level(A[sel]) : 0; open = null; hash(); draw(1); }
function jump(k) {
  const m = M.find(x => x.k === k); if (!m) return;
  looked(); themed = setting = all = every = false; view = "chat"; open = null; proj = m.a.p; tab = "all"; who = null; q = ""; older = 99; $("q").value = ""; sel = m.a.id; floor = level(m.a); hash(); draw(); $("side").classList.remove("open");
  const e = $("m" + k); if (!e) return bottom(); stick = false; const to = () => e.scrollIntoView({ block: "center", behavior: "instant" }); to(); document.querySelectorAll("#feed img").forEach(i => i.complete || i.addEventListener("load", to, { once: true })); e.classList.add("flash");
}
/* Remember what was on the page, for the line above new posts. */
function looked() { if (loaded && !themed && !setting && !isHome()) { seen[proj] = Date.now(); store("night-shift-seen", seen); } }
addEventListener("visibilitychange", () => { if (document.hidden) looked(); }); addEventListener("pagehide", looked);

document.addEventListener("click", e => {
  const b = e.target.closest("button"); if (!$("list").hidden && !e.target.closest(".pins") || b && b.dataset.k) list(0); if (!b) return; const d = b.dataset;
  if (b.id === "toTheme") openTheme();
  else if (b.id === "toGame") { game = !game; store("night-shift-game", game); draw(); }
  else if (b.id === "toRoster") chooser("roster");
  else if (d.pane) { pane = d.pane; side(); }
  else if (d.skill !== undefined) { skill = d.skill; drawChoice(); }
  else if (d.order) { order = d.order; drawChoice(); }
  else if (d.more) { more = more === d.more ? "" : d.more; draw(); }
  else if (b.id === "toSettings") openSettings();
  else if (d.mode) { form.full = d.mode === "full"; form.error = ""; draw(); if (form.full) $("repo").focus(); }
  else if (b.id === "saveSettings") saveSettings();
  else if (b.id === "setStartup") toggleStartup();
  else if (b.id === "setReload") setReload({ on: !auto.on });
  else if (b.id === "checkSign" || b.id === "checkSetup") { form.asked = b.id === "checkSign"; checkSign(); }
  else if (d.copy) navigator.clipboard.writeText($(d.copy).textContent).then(() => { form.copied = d.copy; draw(); }, () => getSelection().selectAllChildren($(d.copy)));
  else if (b.id === "closeChoice") $("choose").close();
  else if (d.cast) chooser("cast", d.cast);
  else if (d.kinds) { if ($("choose").open) $("choose").close(); chooser("kind", d.kinds); }
  else if (d.room) chooser("room", d.room);
  else if (b.id === "editRoom") chooser("room", proj);
  else if (d.take) take(d.take);
  else if (d.answer) { if (d.answer === "Change it") { reply = { id: d.of, note: true }; draw(); $("note")?.focus(); } else send(d.of, d.answer); }
  else if (b.id === "sendNote") { const t = $("note").value.trim(); if (t) send(reply.id, "Change it", t); else $("note").focus(); }
  else if (b.id === "noNote") { reply = null; draw(); }
  else if (d.p) go(d.p);
  else if (d.desk) { const g = $("big"); g.querySelector("img").hidden = true; put("bigDesk", closeUp(d.desk, false)); $("bigDesk").hidden = false; g.showModal(); screens(); }
  else if (d.k) jump(+d.k);
  else if (d.t) { tab = d.t; feed(); bottom(); }
  else if (d.v) show(d.v);
  else if (d.f) { floor = +d.f; office(); screens(); }
  else if (d.open) { const k = +d.open; open = open === k ? null : k; side(); }
  else if (d.a) { pick(d.a, !!b.closest(".who")); $("side").classList.add("open"); }
  else if (d.walk) walk(+d.walk);
  else if (d.only) { who = who === d.only ? null : d.only; tab = "all"; view = "chat"; if (proj === "all") all = true; hash(); draw(1); }
  else if (d.shot) { const g = $("big"), im = g.querySelector("img"); im.hidden = false; $("bigDesk").hidden = true; im.src = d.shot; im.alt = b.querySelector("img").alt; g.showModal(); }
  else if (b.id === "allUp") { all = true; sel = null; draw(1); }
  else if (b.id === "older") { const f = $("feed"), was = f.scrollHeight; older++; stick = false; feed(); f.scrollTop += f.scrollHeight - was; }
  else if (b.id === "every") { every = !every; draw(); }
  else if (b.id === "need") list($("list").hidden);
  else if (b.id === "clearWho") { who = null; draw(1); }
  else if (b.id === "closeSide") { const id = sel; pane = "work"; pick(null); [...document.querySelectorAll(".row")].find(r => r.dataset.a === id)?.focus(); }
  else if (b.id === "showTeam") { pick(null); $("side").classList.add("open"); }
  else if (b.id === "hideSide") $("side").classList.remove("open");
  else if (b.closest("dialog")) $("big").close();
});
$("choose").addEventListener("click", e => { if (e.target === $("choose")) $("choose").close(); });
$("big").addEventListener("click", e => { if (e.target === $("big")) $("big").close(); });
$("q").addEventListener("input", e => { q = e.target.value.trim().toLowerCase(); if (q) themed = setting = false; draw(1); });
$("theme").addEventListener("input", e => {
  if (e.target.id === "repo") form.repo = e.target.value; else if (e.target.id === "shareNames") form.names = e.target.checked; else return;
  form.error = ""; const at = e.target.selectionStart, id = e.target.id; draw(); const now = $(id); if (now && now !== e.target) { now.focus(); if (id === "repo") now.setSelectionRange(at, at); }
});
$("theme").addEventListener("change", e => {
  if (e.target.id === "reloadEvery") setReload(e.target.value ? { every: +e.target.value, custom: false } : { custom: true });
  else if (e.target.id === "reloadMinutes") { e.target.value = Math.min(1440, Math.max(1, Math.round(+e.target.value) || 1)); setReload({ every: +e.target.value }); }
});
$("feed").addEventListener("wheel", () => { stick = false; }, { passive: true });
document.addEventListener("keydown", e => { if (e.key !== "Escape" || $("big").open || $("choose").open) return; if (!$("list").hidden) { list(0); $("need").focus(); } else if (innerWidth <= 1250) $("side").classList.remove("open"); });
function from() { const [h, v] = location.hash.slice(1).split("/"); let id = "all"; try { id = decodeURIComponent(h) || "all"; } catch {} if (!P[id]) id = "all"; return [id, id !== "all" && v === "office" ? v : "chat"]; }
addEventListener("hashchange", () => { if (location.hash === "#/theme") { if (!themed) openTheme(); return; } if (location.hash === "#/settings") { if (!setting) openSettings(); return; } const [p, v] = from(); if (themed || setting || p !== proj || v !== view) { view = v; go(p); } });

/* data.js calls this; loading it as a script works from a plain file, with no server. */
/* After an update the board has a newer page than the one that is open. As often as chosen in Settings, the page
   looks for that and reloads itself, but not while that would lose something: typed text, an open panel or window,
   or a setting not yet saved. Then it waits until that is closed. Once per version, so that it can't loop. */
const VERSION = "@VERSION@", PRESETS = [1, 5, 30, 60];   /* minutes */
let auto = { on: true, every: 1, custom: false }; try { auto = { ...auto, ...JSON.parse(localStorage.getItem("night-shift-reload")) }; } catch {}
let checked = Date.now();
function renew() {
  if (!auto.on || Date.now() - checked < auto.every * 6e4) return;
  if (!data.page || data.page === VERSION) { checked = Date.now(); return; }
  if (sel || who || q || reply || more || !$("list").hidden || document.querySelector("dialog[open]") || $("side").classList.contains("open")) return;
  if (document.activeElement?.matches("input, textarea, select") || setting && form && (form.busy || form.starting || form.full !== !!data.repo || form.full && form.repo !== data.repo)) return;
  try {
    if (sessionStorage.getItem("night-shift-page") === data.page) return;
    sessionStorage.setItem("night-shift-page", data.page);
  } catch { return; }
  location.reload();
}
function reloadBox() {
  const custom = auto.custom || !PRESETS.includes(auto.every);
  return `<section class="prefs"><h2>Refresh after updates</h2><div class="timed"><button class="chan game" id="setReload" role="switch" aria-checked="${auto.on}" aria-label="Refresh after updates"><span class="knob"></span><b>${auto.on ? "On" : "Off"}</b></button>${auto.on ? `<label>Check every <select id="reloadEvery">${PRESETS.map(m => `<option value="${m}"${!custom && m === auto.every ? " selected" : ""}>${m === 60 ? "hour" : m === 1 ? "minute" : m + " minutes"}</option>`).join("")}<option value=""${custom ? " selected" : ""}>custom time</option></select></label>${custom ? `<label><input id="reloadMinutes" type="number" min="1" max="1440" step="1" value="${auto.every}"> minutes</label>` : ""}` : ""}</div></section>`;
}
const setReload = change => { Object.assign(auto, change); checked = Date.now(); store("night-shift-reload", auto); draw(); };
window.nightShiftData = fresh => {
  const text = JSON.stringify(fresh);
  if (text === raw || !looks) return;
  raw = text; data = fresh; read();
  if (loaded) { draw(); return follow(); }
  loaded = true; [proj, view] = from(); themed = location.hash === "#/theme"; setting = location.hash === "#/settings"; draw(1); if (setting) setTimeout(checkSign, 800); document.fonts?.ready.then(() => isHome() || bottom());
};
let beats = 0;
const load = file => { const s = document.createElement("script"); s.async = false; s.src = file + "?" + Date.now(); s.onload = s.onerror = () => s.remove(); document.head.append(s); };
function refresh() {
  /* Themes change rarely, so they are read every tenth time. */
  (beats++ % 10 ? ["data.js"] : ["themes.js", "link.js", "data.js"]).forEach(load);
  /* "5 min ago" and quiet agents change without any news. */
  if (loaded && beats % 20 === 0) { read(); draw(); }
  if (loaded) renew();
}
refresh(); setInterval(refresh, 1000);
}
/* A picture of your own, icon.png in the board's folder, takes the place of the standard icon. */
const mine = new Image();
mine.onload = () => { document.querySelector('[rel="icon"]').href = mine.src; document.querySelector(".brand img").src = mine.src; };
mine.src = "icon.png";
