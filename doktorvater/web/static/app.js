// Dark pages unless the player chose light ones (Game menu).
try { if (localStorage.getItem("dv-theme") === "light") document.documentElement.classList.add("light"); } catch (_) {}

// Doktorvater in the browser: a thin interface over the engine, which runs in worker.js.
// It reads the game only through the player view the bridge sends (never hidden values).
"use strict";

// ---------------------------------------------------------------------------------------------
// Utilities
// ---------------------------------------------------------------------------------------------
const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (x, d = 0) => `${(x * 100).toFixed(d)}%`;
const num = (x, d = 1) => (x == null ? "" : Number(x).toFixed(d));
const money = (x) => `${Math.round(x).toLocaleString("en")} ℳ`;
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "");
const nice = (s) => String(s ?? "").replace(/_/g, " ");
const lastName = (n) => String(n).split(" ").slice(-1)[0];
const TERM_SHORT = ["W", "S", "V"];
const termLabel = (i) => `${Math.floor(i / 3)} ${TERM_SHORT[i % 3]}`;
const tip = (text) => (text ? ` data-tip="${esc(text)}"` : "");
const stripTags = (html) => String(html).replace(/<[^>]*>/g, " ");

function meter(frac, big = false) {
  const f = Math.max(0, Math.min(1, frac || 0));
  return `<div class="meter${big ? " big" : ""}"><i style="width:${(f * 100).toFixed(1)}%"></i></div>`;
}

function toast(text, kind = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = text;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), kind === "error" ? 6000 : 3500);
}

// ---------------------------------------------------------------------------------------------
// The engine, in a worker
// ---------------------------------------------------------------------------------------------
const worker = new Worker("worker.js");
let nextId = 1;
const waiting = new Map();
worker.onmessage = (e) => {
  const m = e.data;
  if (m.status) return bootStatus(m);
  const w = waiting.get(m.id);
  if (!w) return;
  waiting.delete(m.id);
  m.ok ? w.resolve(m.result) : w.reject(new Error(m.error));
};
function call(op, ...args) {
  return new Promise((resolve, reject) => {
    const id = nextId++;
    waiting.set(id, { resolve, reject });
    worker.postMessage({ id, op, args });
  });
}

// ---------------------------------------------------------------------------------------------
// Saves, in this browser (IndexedDB)
// ---------------------------------------------------------------------------------------------
const store = {
  db: null,
  async open() {
    if (this.db) return this.db;
    this.db = await new Promise((resolve, reject) => {
      const r = indexedDB.open("doktorvater", 1);
      r.onupgradeneeded = () => r.result.createObjectStore("saves");
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    });
    return this.db;
  },
  async get(key) {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      const r = db.transaction("saves").objectStore("saves").get(key);
      r.onsuccess = () => resolve(r.result || null);
      r.onerror = () => reject(r.error);
    });
  },
  async put(key, value) {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction("saves", "readwrite");
      tx.objectStore("saves").put(value, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  },
};

// ---------------------------------------------------------------------------------------------
// Glossary: hover text
// ---------------------------------------------------------------------------------------------
const STATS = [
  ["insight", "Insight", "How important your findings are. Innate; peaks young. Hidden: you see an estimate."],
  ["rigor", "Rigor", "Whether your findings are true. Trainable. Hidden: you see an estimate."],
  ["breadth", "Breadth", "Working outside your own field: neighbouring programs cost less."],
  ["erudition", "Erudition", "Learning that accumulates with every term of work. Loses value when a paradigm falls."],
  ["sitzfleisch", "Sitzfleisch", "Capacity for sustained work: how many work-months you have each term."],
  ["forbearance", "Forbearance", "Tolerance for scutwork. Low Forbearance makes teaching and administration cost more, and some of it quietly slips back into research."],
  ["charm", "Charm", "Relationships, and what happens in the room: friendships, lobbying, recruiting."],
  ["inspiration", "Inspiration", "Multiplies your students' output."],
  ["respectability", "Respectability", "Standing with officials and ministries: appointments, petitions, elections."],
];
const ACTIONS = [
  ["research", "Research", "Work on your current problem (or reading widely, if you have none)."],
  ["read", "Reading", "Finding problems worth working on: reading brings open questions to light."],
  ["advise", "Advise", "Time with your doctoral students, split by the attention you give each. Trains them, sharpens your estimates of them and builds affinity."],
  ["lecture", "Lecture (extra)", "Lecturing beyond what your post requires: fees, and a following among students."],
  ["fundraise", "Fundraise", "Money for stipends and apparatus."],
  ["cultivate", "Cultivate", "Cultivating patrons and officials: favor, spent on lobbying and petitions."],
  ["correspond", "Correspondence", "Letters keep friendships alive and bring news of what rivals are working on."],
  ["administration", "Administration", "Faculty business: influence over appointments."],
];
const ACTION_LABEL = Object.fromEntries(ACTIONS.map(([k, l]) => [k, l]));
const POSITION_TIP = {
  student: "A doctoral student.",
  privatdozent: "An unpaid lecturer with the right to teach, living on fees and waiting for a chair.",
  extraordinarius: "An extraordinary professor: salaried, but without a full chair's power or pay.",
  ordinarius: "A full professor holding a chair: votes on appointments and doctorates.",
  emeritus: "Retired, still publishing if they like.",
  none: "No academic post.",
};
const G = {
  importance: "Importance as the world estimates it. The truth is hidden until the Reckoning.",
  confidence: "How far the world believes it. Building on a finding raises it; failures and replications can lower it. Below 10% it counts as refuted.",
  monthsLeft: "Research-months still needed at your current rate.",
  yours: "Your progress on it (kept if you switch away).",
  others: "Others said to be working on it, and how far along, as heard.",
  difficulty: "How hard the problem is, from 1 to 12.",
  tested: "Results built on it, and replications made public (✓ confirmed in print, ✗ attacked in print). Hover for who.",
  doubt: "What you privately think of it: a doubt from reading it or building on it, or your own replication's reading. Nobody else knows.",
  affinity: "How much they consider themselves yours. Below 40 they won't carry on your work or count as your heir.",
  stake: "Your lineage's share of everyone's visible contribution to the program.",
  health: "Of the last twenty years' results, how many have been built on versus refuted. Progressive programs attract people; degenerating ones lose them.",
  strain: "Your reading of the strain on a paradigm: noisy, and sharper with Insight and Rigor.",
  reputation: "A journal's standing. A good venue adds prestige and belief.",
  friendship: "Your friendship with them: friends above 40, rivals below −20.",
  contribution: "Estimated contribution: importance × confidence × credit share, over published findings.",
  insightEst: "Your estimate of their Insight, ± its uncertainty. Sharpens as you advise or work with them.",
  rigorEst: "Your estimate of their Rigor, ± its uncertainty.",
  venue: "Where it was printed. Private printing counts for less.",
  rests: "The findings it builds on. If they fall, it may fall with them.",
};
const LOG_ROUTINE = new Set(["info", "research", "student", "near_tie", "vacancy_candidate", "lobbying", "trait"]);

// ---------------------------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------------------------
let V = null; // the latest player view
let META = { rush_threshold: 0.8, epigraphs: {}, glossary: { traits: {}, backgrounds: {} } };
const traitTip = (id) => META.glossary?.traits?.[id] || "";
const traitSpan = (id, label) => `<span class="has-tip"${tip(traitTip(id))}>${esc(label)}</span>`;

// A Faust line for a turning point (content/epigraphs.yaml): Goethe's German first, our own gloss below.
function epigraphHtml(id) {
  const e = id && META.epigraphs ? META.epigraphs[id] : null;
  if (!e) return "";
  return `<blockquote class="epigraph" lang="de"><div class="de">${esc(e.german).replace(/\n/g, "<br>")}</div>
    <div class="gloss" lang="en">${esc(e.gloss)}</div><div class="who" lang="en">${esc(e.speaker)}</div></blockquote>`;
}
const LOG = [];
const UI = {
  tab: "research",
  auto: false,
  busy: false,
  tables: {}, // id -> {sort, asc, filter}
  tableOpts: {},
  detail: null, // Programs tab: {kind: "program"|"paradigm", id}
  showedReckoning: false,
  lastAutosave: 0,
  modalOpen: false,
  drawer: null,
};

const chars = () => (V ? V.characters : {});
function who(id, fallback) {
  const c = chars()[id];
  const name = c ? c.name : fallback ?? id;
  if (!c && !(V && V.player.id === id)) return esc(name);
  return `<span class="who" data-act="char" data-id="${esc(id)}">${esc(name)}</span>`;
}
function inLineage() {
  return new Set((V ? V.lineage : []).map((n) => n.id));
}

// ---------------------------------------------------------------------------------------------
// Tables: sortable, filterable, scrollable
// ---------------------------------------------------------------------------------------------
// opts: {id, cols: [{label, tip, num, sort(r), cell(r)}], rows, rowId(r), rowAct(r)->"act", rowClass(r),
//        filter: bool, empty, short, limit}
function table(opts) {
  UI.tableOpts[opts.id] = opts;
  const st = (UI.tables[opts.id] ||= { sort: null, asc: false, filter: "" });
  const bar = opts.filter
    ? `<div class="toolbar">${opts.title ? `<span>${opts.title}</span>` : ""}<span class="grow"></span>
       <input type="search" data-filter="${opts.id}" placeholder="filter…" value="${esc(st.filter)}"${tip("Show only rows containing this text")}></div>`
    : opts.title ? `<div class="toolbar"><span>${opts.title}</span></div>` : "";
  return `${bar}<div id="tbl-${opts.id}">${tableBody(opts)}</div>`;
}
function tableBody(opts) {
  const st = UI.tables[opts.id];
  let rows = opts.rows.map((r) => ({ r, cells: opts.cols.map((c) => c.cell(r)) }));
  if (st.filter) {
    const q = st.filter.toLowerCase();
    rows = rows.filter((x) => stripTags(x.cells.join(" ")).toLowerCase().includes(q));
  }
  if (st.sort != null && opts.cols[st.sort]) {
    const col = opts.cols[st.sort];
    const key = col.sort || ((r) => stripTags(col.cell(r)).trim().toLowerCase());
    rows.sort((a, b) => {
      const x = key(a.r), y = key(b.r);
      const c = x < y ? -1 : x > y ? 1 : 0;
      return st.asc ? c : -c;
    });
  }
  const total = rows.length;
  const limit = opts.limit || 800;
  rows = rows.slice(0, limit);
  const head = opts.cols
    .map((c, i) => `<th class="${c.num ? "num " : ""}${st.sort === i ? "sorted" + (st.asc ? " asc" : "") : ""}" data-act="sort" data-table="${opts.id}" data-col="${i}"${tip(c.tip)}>${esc(c.label)}</th>`)
    .join("");
  const body = rows
    .map(({ r, cells }) => {
      const act = opts.rowAct ? opts.rowAct(r) : null;
      const id = opts.rowId ? opts.rowId(r) : "";
      const cls = [act ? "clickable" : "", opts.rowClass ? opts.rowClass(r) : ""].join(" ").trim();
      const attrs = act ? ` data-act="${act}" data-id="${esc(id)}"` : "";
      return `<tr class="${cls}"${attrs}>${cells.map((h, i) => `<td class="${opts.cols[i].num ? "num" : opts.cols[i].wrap ? "wrap" : ""}">${h}</td>`).join("")}</tr>`;
    })
    .join("");
  const more = total > limit ? `<div class="count">Showing ${limit} of ${total}; filter to narrow.</div>` : "";
  if (!total) return `<div class="empty">${esc(opts.empty || "Nothing here.")}</div>`;
  return `<div class="tablewrap${opts.short ? " short" : ""}"><table class="data"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>${more}`;
}
function rerenderTable(id) {
  const opts = UI.tableOpts[id];
  const el = document.getElementById(`tbl-${id}`);
  if (opts && el) el.innerHTML = tableBody(opts);
}

// ---------------------------------------------------------------------------------------------
// Character panel (left)
// ---------------------------------------------------------------------------------------------
function stressTip(p) {
  const head = "Stress costs work-months: ×0.95 from 25, ×0.85 from 50, ×0.7 from 75 (and the risk of being unable to work). " +
    "Acting against your nature or convictions raises it; quiet vacations, friends nearby and time bring it down.";
  const notes = (p.stress_notes || []).slice(0, 10).map((n) => `${n.date_label}: ${n.amount > 0 ? "+" : ""}${n.amount} ${n.reason}`);
  return notes.length ? `${head}\n\nRecently:\n${notes.join("\n")}` : head;
}

// A position, or the career outside the universities someone took instead (10, M10.4).
function posText(x) {
  if (x.career) return `<span${tip("A life outside the universities. The work goes on; a strong enough record can bring a call to a chair.")}>${esc(x.career.toLowerCase())}</span>`;
  if (x.occupation) return `<span${tip("Left the universities for a living outside research.")}>${esc(x.occupation.toLowerCase())}</span>`;
  return `<span${tip(POSITION_TIP[x.position])}>${esc(x.position)}</span>`;
}

function renderCharacter() {
  const p = V.player;
  const uni = V.universities[p.university_id || ""];
  const axis = p.romantic_axis;
  const lean = axis > 0.15 ? "Romantic" : axis < -0.15 ? "Rationalist" : "between Romantic and Rationalist";
  const est = Object.values(V.findings).reduce(
    (s, f) => s + (f.published_term != null ? f.importance_estimate * f.confidence * (f.authors[p.id] || 0) : 0), 0);
  let h = `<div class="char-name">${esc(p.name)}</div>
    <div class="char-sub">${p.career ? `${esc(p.career)} (${esc(cap(p.discipline_id))})` : p.position === "none" ? `Without a post (${esc(cap(p.discipline_id))})` : `<span${tip(POSITION_TIP[p.position])}>${cap(p.position)}</span> of ${cap(p.discipline_id)}`},
      ${esc(uni ? uni.name : "no university")}<br>
      Age ${p.age}${p.alive ? "" : ` (died ${p.death_year})`} · <span class="has-tip"${tip(META.glossary?.backgrounds?.[p.background] || "")}>${esc(nice(p.background))}</span> · ${esc(p.registered_religion)}<br>
      <span${tip("Political ideology, and how firmly held. It colours how officials and colleagues see you, and which petitions you'll sign.")}>${esc(cap(nice(p.ideology)))} (conviction ${pct(p.conviction)})</span> · ${lean}<br>
      Traits: ${p.traits.map((t) => traitSpan(t, cap(t))).join(", ") || "—"}${p.contract_firm ? `<br><span${tip("A contract with industry: money each year for a share of your research months; what you find under it appears later, and the firm may hire your students away.")}>Under contract with ${esc(p.contract_firm)}</span>` : ""}${p.commission ? `<br><span${tip("A seat on a ministerial commission: money and some standing each year, for a share of your research months.")}>On ${esc(p.commission)}</span>` : ""}</div>
    <table class="stats">`;
  for (const [k, label, t] of STATS) {
    const v = p.stats[k];
    h += `<tr${tip(t)}><td>${label}</td><td class="num">${num(v)}</td><td class="bar">${meter(v / 20)}</td></tr>`;
  }
  h += `</table><div class="kv">
    <span${tip("Standing in the field. Earned by publishing; fades over time.")}>Prestige</span><span class="v">${num(p.prestige)}</span>
    <span>Money</span><span class="v">${money(p.money)}</span>
    <span${tip("Favor with patrons and officials / influence in faculty business. Spent on lobbying and petitions.")}>Favor / influence</span><span class="v">${num(p.favor)} / ${num(p.influence)}</span>
    <span${tip(G.contribution)}>Est. contribution</span><span class="v">${num(est)}</span>
    <span${tip(stressTip(p))}>Stress</span><span class="v ${["", "", "yellow", "red"][p.stress_level]}">${num(p.stress, 0)} · ${esc(p.stress_word)}</span>`;
  if (p.episode_terms_left) h += `<span class="red bold" style="grid-column:1/span 2">Unwell: ${p.episode_terms_left} more term(s) of very little work</span>`;
  if (p.patron) h += `<span${tip(p.patron_tip || "")}>Patron</span><span class="v">${esc(p.patron)}</span>`;
  if (p.circle) h += `<span${tip("Where your Cultivate months go (Allocation tab).")}>Circle</span><span class="v">${esc((p.circles.find((c) => c.id === p.circle) || {}).name || p.circle)}</span>`;
  if (V.offices && V.offices.player_offices.length)
    h += `<span${tip(V.offices.player_offices.join("\n"))}>Offices</span><span class="v">${num(V.offices.office_months, 2)} mo/term</span>`;
  if (p.budget) {
    const b = p.budget;
    h += `<div class="rule"></div>
      <span${tip("Work-months available each term, set by Sitzfleisch.")}>Work-months/term</span><span class="v">${num(b.work_months, 2)}</span>
      <span${tip("Obligatory teaching, which comes off the top.")}>Teaching</span><span class="v">${num(b.teaching_months, 2)}</span>
      <span${tip("How much dull work costs you, from Forbearance.")}>Scutwork cost</span><span class="v">×${num(b.scutwork_multiplier, 2)}</span>
      <span>Income/term</span><span class="v">${money(b.income_per_term)}</span>
      <span>Household need/term</span><span class="v">${money(b.household_need_per_term)}</span>`;
    if (b.in_debt) h += `<span class="red bold" style="grid-column:1/span 2">In debt: worry costs work-months</span>`;
  }
  h += `</div>`;
  h += timesHtml();
  if (V.can_retire && !V.game_over)
    h += `<p style="margin-top:12px"><button data-act="retire"${tip("Retire as emeritus and continue as an heir from your lineage.")}>Retire…</button></p>`;
  $("#character").innerHTML = h;
}

// D1: the world's weather, and how the public sees you.
function standingText(list) {
  return list.map((s) => `<span${tip(`${s.name}: ${s.word} (${s.band}). How this part of the educated public sees you: it moves lecture audiences, a ministry's goodwill (a ministry trusts its own camp) and a little of a faculty's vote. It isn't prestige.`)}>${esc(s.name)}: ${esc(s.word)}</span>`).join(" · ");
}

function timesHtml() {
  let h = "";
  const warm = (V.currents || []).filter((c) => c.temperature >= 40).slice(0, 4);
  if (warm.length) {
    h += `<h3 class="times"${tip("The debates of the day, hottest first. Hot ones bring events and public declarations, make work that speaks to them count for more, and push colleagues who disagree apart.")}>The times</h3><ul class="times">`;
    for (const c of warm) {
      h += `<li${tip(`${c.name}: ${c.poles[0]} against ${c.poles[1].toLowerCase()}.\nYou: ${c.position_word}.`)}><span class="${c.hot ? "red" : "yellow"}">${esc(c.word)}</span> ${esc(c.name.toLowerCase())}<br><span class="muted">you: ${esc(c.position_word)}</span></li>`;
    }
    h += `</ul>`;
  }
  const st = V.public_standing || [];
  h += `<div class="standing"><span class="muted"${tip("How the educated public sees you, by camp. Public stands (petitions, declarations, protests) and work on debated questions move it.")}>In public:</span> ${st.length ? standingText(st) : `<span class="muted">little known</span>`}</div>`;
  return h;
}

// ---------------------------------------------------------------------------------------------
// Tabs
// ---------------------------------------------------------------------------------------------
const TABS = [
  ["research", "Research"],
  ["programs", "Programs"],
  ["results", "Results"],
  ["allocation", "Allocation"],
  ["students", "Students"],
  ["lineage", "Lineage"],
  ["literature", "Literature"],
  ["colleagues", "Colleagues"],
  ["universities", "Universities"],
  ["offices", "Offices"],
  ["reckoning", "Reckoning"],
];

function renderTabs() {
  const held = Object.values(V.findings).filter((f) => f.held && V.player.id in f.authors).length;
  const badge = { results: held };
  $("#tabs").innerHTML = TABS.map(([id, label]) =>
    `<button class="${UI.tab === id ? "active" : ""}" data-act="tab" data-id="${id}">${label}${badge[id] ? `<span class="badge">${badge[id]}</span>` : ""}</button>`).join("");
}

function render() {
  if (!V) return;
  if (V.game_over && !UI.showedReckoning) {
    UI.showedReckoning = true;
    UI.tab = "reckoning";
  }
  const over = V.game_over ? ` <span class="over">— game over (${esc(V.game_over)})</span>` : "";
  $("#date").innerHTML = esc(V.date_label) + over;
  renderCharacter();
  renderTabs();
  renderTab();
  updateButtons();
  if (UI.drawer) openCharacter(UI.drawer, true);
}

function renderTab() {
  const body = $("#tab-body");
  const scroll = body.scrollTop;
  const wraps = [...body.querySelectorAll(".tablewrap")].map((w) => w.scrollTop);
  body.innerHTML = (TAB_RENDER[UI.tab] || (() => ""))();
  body.scrollTop = scroll;
  body.querySelectorAll(".tablewrap").forEach((w, i) => (w.scrollTop = wraps[i] || 0));
}

function updateButtons() {
  const can = V && !V.game_over && !V.pending_decisions.length;
  $("#btn-next").disabled = !can || UI.auto || UI.busy;
  const a = $("#btn-auto");
  a.disabled = !V || (!can && !UI.auto);
  a.textContent = UI.auto ? "Stop" : "Auto-advance";
  a.classList.toggle("active", UI.auto);
}

// --- Research ---------------------------------------------------------------------------------
function problemTip(p) {
  const lines = [`${p.program_name} · ${p.discipline_id} · ${p.type}${p.minor ? " · minor" : ""}`,
    `Importance ≈ ${num(p.importance_estimate)}, difficulty ${num(p.difficulty)}`];
  const req = p.requires.map((r) => V.problems[r]?.name).filter(Boolean);
  if (req.length) lines.push(`Builds on: ${req.join("; ")}`);
  if (p.equipment_multiplier !== 1) lines.push(`Apparatus here: research ×${num(p.equipment_multiplier, 2)}`);
  if (p.needs_equipment.length) lines.push(`Your university lacks ${p.needs_equipment.join(", ")}.`);
  if (p.founds) lines.push(`Would found ${p.founds}. Too early, and you'll be taken for a crank.`);
  if (p.anomaly_of) lines.push(`An anomaly for ${p.anomaly_of}.`);
  if (p.prize) lines.push(`Prize question: ${p.prize}.`);
  if (p.fieldwork) lines.push(`Only in the field: ${p.fieldwork}.`);
  return lines.join("\n");
}

function canRush() {
  const id = V.player.current_problem_id;
  if (!id || V.game_over || V.player.joined_lead || !V.problems[id]) return false;
  return V.problems[id].player_progress >= META.rush_threshold;
}

function currentProblemCard() {
  const p = V.player;
  if (!p.alive) return `<div class="card">—</div>`;
  let h = `<div class="card">`;
  if (p.replicating_finding_id) {
    const f = V.findings[p.replicating_finding_id];
    const name = f ? `${f.author_names.join(", ")}’s “${f.problem_name}”` : "a finding";
    h += `<div class="cyan">Replicating ${esc(name)}: ${num(p.replication_months_left)} research-months left (this comes first).</div>`;
  }
  if (p.away) h += `<div class="cyan bold">${esc(p.away)}${p.away_problem_id && !p.joined_lead && !V.game_over ? ` <button class="small" data-act="come-home"${tip("End the stay now: home for the next term. Your progress is kept.")}>Come home</button>` : ""}</div>`;
  if (!p.current_problem_id) {
    return h + `<div><i>Reading widely (no problem). Pick one from the table below.</i></div></div>`;
  }
  const pr = V.problems[p.current_problem_id];
  if (!pr) return h + `<div><i>Your problem can't be worked on for now. Pick another from the table below.</i></div></div>`;
  h += `<div class="title"${tip(problemTip(pr))}>${esc(pr.name)}</div>`;
  if (p.joined_lead) h += `<div class="cyan">Working on ${esc(p.joined_lead)}'s problem: they lead and divide the credit.</div>`;
  h += `<div class="muted">${esc(pr.program_name)} · ${esc(pr.discipline_id)} · ${esc(pr.type)} · importance ≈ ${num(pr.importance_estimate)}</div>
    <div class="line" style="display:flex;gap:10px;align-items:center"><div style="flex:1">${meter(pr.player_progress, true)}</div>
    <b>${pct(pr.player_progress)}</b>${pr.player_months_left != null ? `<span class="muted">~${Math.max(0, pr.player_months_left).toFixed(0)} research-months to go</span>` : ""}</div>`;
  if (pr.needs_equipment.length) h += `<div class="line red bold">Your university lacks ${esc(pr.needs_equipment.join(", "))}: no progress here.</div>`;
  else if (pr.equipment_multiplier > 1) h += `<div class="line muted">Apparatus here: research ×${num(pr.equipment_multiplier, 2)}, ahead of the period's norm.</div>`;
  else if (pr.equipment_multiplier < 1) h += `<div class="line yellow">Apparatus here: research ×${num(pr.equipment_multiplier, 2)}, behind the period's norm.</div>`;
  if (pr.founds) h += `<div class="line magenta">This would found ${esc(pr.founds)}. Too early, and you'll be taken for a crank.</div>`;
  else if (pr.anomaly_of) h += `<div class="line magenta">An anomaly for ${esc(pr.anomaly_of)}: solving it may save the paradigm, or sink it.</div>`;
  if (pr.prize) h += `<div class="line yellow">A prize question: ${esc(pr.prize)}. A solution before then wins it; the best essay may.</div>`;
  if (pr.fieldwork && p.away_problem_id !== pr.id) {
    h += `<div class="line yellow">Only in the field: ${esc(pr.fieldwork)}. Nothing moves on it at home.
      <button class="small" data-act="fieldwork" data-id="${esc(pr.id)}" ${pr.fieldwork_blocked || V.game_over ? "disabled" : ""}${tip(pr.fieldwork_blocked ? "You can't: " + pr.fieldwork_blocked : "Set out: away from lectures, offices and students at home for the whole time.")}>Set out…</button></div>`;
  }
  if (p.team.length)
    h += `<div class="line">Working with you: <span class="cyan">${p.team.map((m) =>
      `${who(m.id, m.name)} (${m.role === "hands" ? "hands" : "colleague"}${m.same_university ? "" : ", by letter"}, ${pct(m.work_share)} of the work)`).join(", ")}</span></div>`;
  const rum = Object.entries(pr.rumors);
  h += rum.length
    ? `<div class="line">Also said to be working on it: <span class="yellow">${rum.map(([c, f]) => `${who(c)} (~${pct(f)})`).join(", ")}</span></div>`
    : `<div class="line muted">Nobody else is known to be working on it.</div>`;
  return h + `</div>`;
}

function tabResearch() {
  const w = V.workshop;
  const ended = !!V.game_over;
  let h = currentProblemCard();
  h += `<div class="toolbar">
    <button data-act="rush" ${canRush() ? "" : "disabled"}${tip("Publish an unfinished result now: less sound, but out before your rivals. Possible from " + pct(META.rush_threshold) + " progress." + (V.player.rush_stress ? "\n\n" + V.player.rush_stress : ""))}>Rush publication</button>
    <button data-act="read-widely" ${V.player.current_problem_id && V.player.alive ? "" : "disabled"}${tip("Drop your current problem (progress is kept) and read widely instead.")}>Read widely instead</button>
    <button data-act="equipment" ${w && !ended ? "" : "disabled"}${tip("Buy apparatus for your university out of your own pocket.")}>Apparatus…</button>
    <button data-act="petition" ${w && !ended && !w.petition_locked_reason ? "" : "disabled"}${tip(w && w.petition_locked_reason ? w.petition_locked_reason : "Petition the ministry for an institute.")}>Petition for an institute…</button>
  </div>`;
  const rows = Object.values(V.problems).filter((p) => p.attemptable || (p.needs_equipment.length && !p.closed));
  rows.sort((a, b) => (a.id !== V.player.current_problem_id) - (b.id !== V.player.current_problem_id)
    || b.player_progress - a.player_progress || b.importance_estimate - a.importance_estimate);
  const cur = V.player.current_problem_id;
  h += table({
    id: "problems",
    title: "<b>Open problems</b> <span class=hint>— click a row to work on it (progress on others is kept)</span>",
    filter: true,
    rows,
    rowId: (p) => p.id,
    rowAct: (p) => (p.needs_equipment.length || p.id === cur ? null : "choose-problem"),
    rowClass: (p) => (p.id === cur ? "current selected" : p.needs_equipment.length ? "dim" : ""),
    empty: "You know of no open problems you can attempt. Put time into reading.",
    cols: [
      { label: "Problem", wrap: true, cell: (p) => {
        let s = `<span${tip(problemTip(p))}>${p.id === cur ? "▶ " : ""}${esc(p.name)}</span>`;
        if (p.founds) s += `<span class="tag magenta"${tip("Its solution would found " + p.founds)}>★ founds ${esc(p.founds)}</span>`;
        else if (p.anomaly_of && !p.closed) s += `<span class="tag magenta"${tip("An anomaly: it strains " + p.anomaly_of)}>◆ anomaly</span>`;
        if (p.prize && !p.closed) s += `<span class="tag yellow"${tip("Prize question: " + p.prize)}>§ prize</span>`;
        if (p.fieldwork) s += `<span class="tag cyan"${tip("Only in the field: " + p.fieldwork)}>⚑ field</span>`;
        if (p.needs_equipment.length) s += ` <span class="dim">[needs ${esc(p.needs_equipment.join(", "))}]</span>`;
        return s;
      }, sort: (p) => p.name },
      { label: "Importance≈", tip: G.importance, num: true, cell: (p) => num(p.importance_estimate), sort: (p) => p.importance_estimate },
      { label: "Months left", tip: G.monthsLeft, num: true, cell: (p) => (p.player_months_left == null ? "—" : Math.max(0, p.player_months_left).toFixed(0)), sort: (p) => p.player_months_left ?? 1e9 },
      { label: "Yours", tip: G.yours, num: true, cell: (p) => (p.player_progress ? pct(p.player_progress) : ""), sort: (p) => p.player_progress },
      { label: "Others", wrap: true, tip: G.others, cell: (p) => Object.entries(p.rumors).map(([c, f]) => `${who(c, lastName(chars()[c]?.name || c))} ${pct(f)}`).join(", "), sort: (p) => Math.max(0, ...Object.values(p.rumors)) },
      { label: "Discipline", cell: (p) => esc(p.discipline_id) },
      { label: "Program", wrap: true, cell: (p) => esc(p.program_name) },
      { label: "Difficulty", tip: G.difficulty, num: true, cell: (p) => num(p.difficulty), sort: (p) => p.difficulty },
    ],
  });
  return h;
}

// --- Programs ---------------------------------------------------------------------------------
const STANCE_CLASS = { converts: "green", waits: "", resists: "red" };
const STRAIN_CLASS = { quiet: "muted", murmurs: "", strained: "yellow", "in crisis": "red bold" };
const HEALTH_CLASS = { progressive: "green", degenerating: "red", young: "muted", quiet: "muted" };

function paradigmStatus(pv) {
  if (pv.status === "challenging") return `<span class="magenta">challenging since ${pv.founded_year}${pv.crank ? " (crank?)" : ""}</span>`;
  if (pv.status === "adopted") return `<span class="green">won the chairs ${pv.adopted_year}</span>`;
  if (pv.status === "superseded") return `<span class="muted">superseded</span>`;
  if (pv.status === "dormant") return `<span class="muted">not yet founded</span>`;
  return "reigning";
}

function tabPrograms() {
  const order = { challenging: 0, reigning: 1, adopted: 1, dormant: 2, superseded: 3 };
  const pars = V.paradigms.filter((pv) => pv.status !== "dormant" || pv.hinge)
    .sort((a, b) => order[a.status] - order[b.status] || a.name.localeCompare(b.name));
  const progs = Object.values(V.programs).sort((a, b) => b.lineage_stake - a.lineage_stake || a.name.localeCompare(b.name));
  if (!UI.detail && progs.length) UI.detail = { kind: "program", id: progs[0].id };
  const sel = UI.detail || {};
  let left = table({
    id: "paradigms", title: "<b>Paradigms</b> <span class=hint>— click for detail</span>", short: true, rows: pars,
    rowId: (pv) => pv.id, rowAct: () => "show-paradigm",
    rowClass: (pv) => (sel.kind === "paradigm" && sel.id === pv.id ? "selected" : ""),
    empty: "No paradigm in your fields is contested yet.",
    cols: [
      { label: "Paradigm", cell: (pv) => esc(pv.name) },
      { label: "Fields", cell: (pv) => esc(pv.disciplines.join(", ")) },
      { label: "Status", cell: paradigmStatus },
      { label: "Strain", tip: G.strain, cell: (pv) => `<span class="${STRAIN_CLASS[pv.strain_label] || ""}">${esc(pv.strain_label || "")}</span>` },
      { label: "Converted", tip: "Ordinarii in the field who have converted. It wins at half.", cell: (pv) => (pv.status === "challenging" ? `${pv.converts}/${pv.chairs}` : "") },
      { label: "Your stand", cell: (pv) => `<span class="${STANCE_CLASS[pv.player_stance] || ""}">${esc(pv.player_stance || "")}</span>` },
    ],
  });
  left += table({
    id: "programs", title: "<b>Research programs</b>", rows: progs, rowId: (p) => p.id, rowAct: () => "show-program",
    rowClass: (p) => (sel.kind === "program" && sel.id === p.id ? "selected" : ""),
    cols: [
      { label: "Program", wrap: true, cell: (p) => esc(p.name) },
      { label: "Fields", cell: (p) => esc(p.discipline_ids.map((d) => d.slice(0, 4)).join(", ")) },
      { label: "Published", num: true, cell: (p) => String(p.published), sort: (p) => p.published },
      { label: "Milestones", tip: "Milestones reached, and the findings needed for the next.", cell: (p) => {
        const nxt = p.milestones_reached < p.milestones.length ? p.milestones[p.milestones_reached] : null;
        return `${p.milestones_reached}/${p.milestones.length}${nxt ? ` → ${nxt}` : ""}`; }, sort: (p) => p.milestones_reached },
      { label: "Lineage stake", tip: G.stake, cell: (p) => (p.lineage_stake > 0 ? `<span class="${p.lineage_stake >= 0.5 ? "green bold" : p.lineage_stake >= 0.2 ? "green" : ""}">${pct(p.lineage_stake)}</span>` : ""), sort: (p) => p.lineage_stake },
      { label: "Yours", num: true, cell: (p) => (p.player_stake ? pct(p.player_stake) : ""), sort: (p) => p.player_stake },
      { label: "Health", tip: G.health, cell: (p) => `<span class="${HEALTH_CLASS[p.health] || ""}">${esc(p.health)}</span>` },
      { label: "Known open", num: true, tip: "Open questions you know of.", cell: (p) => String(p.known_open), sort: (p) => p.known_open },
    ],
  });
  let right = "";
  if (sel.kind === "paradigm") {
    const pv = V.paradigms.find((x) => x.id === sel.id);
    right = pv ? paradigmDetail(pv) : "";
  } else if (sel.kind === "program") {
    const pr = V.programs[sel.id];
    right = pr ? programDetail(pr) : "";
  }
  return `<div class="split"><div>${left}</div><div>${right}</div></div>`;
}

function programDetail(pr) {
  let h = `<h2>${esc(pr.name)}</h2><p>Health: <span class="${HEALTH_CLASS[pr.health] || ""}">${esc(pr.health)}</span>`;
  if (!["young", "quiet"].includes(pr.health))
    h += ` — of the last twenty years' results, ${pct(pr.built_on_share)} have been built on, ${pct(pr.refuted_share)} refuted.`;
    if (pr.attacks_recent) h += ` ${pr.attacks_recent} public ${pr.attacks_recent === 1 ? "attack" : "attacks"} on its results in that time.`;
  h += `</p>`;
  if (pr.paradigm) h += `<p class="muted">Paradigm: ${esc(pr.paradigm)} (${esc(pr.paradigm_status)})</p>`;
  h += `<p class="hint"><i>Only questions you know of are listed; others may be out there. Reading, your students, colleagues and friends bring more to light.</i></p>`;
  if (pr.solved_minor) h += `<p class="hint">${pr.solved_minor} minor results in this program are not listed one by one.</p>`;
  h += `<div class="tree">`;
  for (const q of pr.problems) {
    const pad = `padding-left:${Math.min(q.depth, 6) * 18}px`;
    if (q.status === "solved") {
      const whoS = q.authors.map(lastName).join(", ");
      const conf = q.confidence != null ? `, ${pct(q.confidence)} confidence` : "";
      h += `<div class="q solved${q.lineage ? " lineage" : ""}" style="${pad}">✓ ${esc(q.name)} <span class="muted">(${esc(whoS)}${conf}, importance ≈ ${num(q.importance_estimate)})</span></div>`;
    } else {
      const p = V.problems[q.problem_id];
      const t = p ? tip(problemTip(p)) : "";
      h += `<div class="q open" style="${pad}"><span${t}>○ ${q.minor ? esc(q.name) : `<b>${esc(q.name)}</b>`}</span> <span class="${q.working.length ? "cyan" : "muted"}">importance ≈ ${num(q.importance_estimate)}${q.working.length ? " · working on it: " + esc(q.working.join(", ")) : ""}</span>
        ${p && p.attemptable && q.problem_id !== V.player.current_problem_id ? `<button class="small" data-act="choose-problem" data-id="${esc(q.problem_id)}">work on it</button>` : ""}</div>`;
    }
  }
  return h + `</div>`;
}

function paradigmDetail(pv) {
  let h = `<h2>${esc(pv.name)}</h2><p class="muted">${esc(pv.disciplines.join(", "))}</p><p>Status: ${paradigmStatus(pv)}</p>`;
  if (pv.programs.length) h += `<p class="muted">Programs: ${esc(pv.programs.join(", "))}</p>`;
  if (pv.challenged_by && pv.strain_label)
    h += `<p>Strain, as you read it: <span class="${STRAIN_CLASS[pv.strain_label] || ""}">${esc(pv.strain_label)}</span>. ${esc(pv.challenged_by)} waits in the wings. Anomalies left open, anomalies solved the wrong way and refutations strain a paradigm; Insight and Rigor sharpen your reading. Found the challenger before the strain is real and you'll be taken for a crank.</p>`;
  if (pv.challenges) {
    if (pv.hinge) h += `<p>Its founding question: “${esc(pv.hinge)}”.</p>`;
    else if (pv.status === "dormant") h += `<p class="muted">Its founding question is not known to you yet.</p>`;
    if (pv.founder) h += `<p>Founded by ${esc(pv.founder)} in ${pv.founded_year}${pv.crank ? ", to cries of crankery" : ""}.</p>`;
  }
  if (pv.status === "challenging") {
    h += `<p><b>The campaign:</b> ${pv.converts} of ${pv.chairs} ordinarii in the field have converted; it wins at half. Each chair weighs the evidence, its own stake in the old programs, age, its teacher's side and its feelings about the founder, every year. Your students in chairs lean your way.</p>
      <p>Your stand: <span class="${STANCE_CLASS[pv.player_stance] || "muted"}">${esc(pv.player_stance || (pv.can_declare ? "undeclared" : "no say (not teaching in the field)"))}</span></p>`;
    if (pv.can_declare && !V.game_over)
      h += `<div class="toolbar">
        <button data-act="stance" data-id="${esc(pv.id)}" data-x="converts"${tip("Early converts are paid when it wins.")}>Convert to ${esc(pv.name)}</button>
        <button data-act="stance" data-id="${esc(pv.id)}" data-x="waits">Wait and see</button>
        <button data-act="stance" data-id="${esc(pv.id)}" data-x="resists"${tip("Those still resisting when it wins lose standing.")}>Defend ${esc(pv.challenges)}</button></div>`;
    h += table({
      id: "stances", short: true, rows: pv.stances, cols: [
        { label: "Stand", cell: (s) => `<span class="${STANCE_CLASS[s.stance] || ""}">${esc(s.stance)}</span>` },
        { label: "Chair", wrap: true, cell: (s) => esc(s.name) + (s.founder ? ` <span class="magenta">(founder)</span>` : "") + (s.lineage ? ` <span class="cyan">(your lineage)</span>` : "") },
        { label: "University", cell: (s) => esc(s.university || "") },
      ],
    });
  }
  return h;
}

// --- Results ----------------------------------------------------------------------------------
function testedText(f) {
  const parts = [];
  if (f.built_on) parts.push(`${f.built_on} built on`);
  if (f.replications.length) {
    const ok = f.replications.filter((r) => r.confirmed).length;
    const bad = f.replications.length - ok;
    parts.push(`✓${ok}${bad ? ` ✗${bad}` : ""}`);
  }
  if (f.patched) parts.push(`patched ×${f.patched}`);
  if (f.rehabilitated) parts.push("rehabilitated");
  const who_ = [...(f.supporters || []).map((n) => `confirmed by ${n}`), ...(f.attackers || []).map((n) => `attacked by ${n}`)];
  const txt = parts.join(" · ") || "untested";
  return who_.length ? `<span${tip(who_.join("\n"))}>${txt}</span>` : txt;
}
function findingStatus(f) {
  let s = f.held ? "HELD" : f.in_press ? "in press" : f.withdrawn ? "withdrawn" : f.scooped ? "scooped" : f.refuted ? "REFUTED" : "published";
  if (f.rushed) s += " (rushed)";
  return s;
}

function tabResults() {
  const mine = Object.values(V.findings).filter((f) => V.player.id in f.authors).sort((a, b) => b.completed_term - a.completed_term);
  return `<p class="hint">Your results. A held result grows in importance while you hold it, but a rival may publish first. Publishing sends it to the best journal in its field that will take it.</p>` + table({
    id: "findings", filter: true, rows: mine, rowId: (f) => f.id,
    rowClass: (f) => (f.refuted ? "dim" : ""),
    empty: "No results yet.",
    cols: [
      { label: "Status", cell: (f) => {
        const s = findingStatus(f);
        const cls = f.held ? "yellow bold" : f.refuted ? "red" : f.scooped ? "red" : f.in_press ? "cyan" : "";
        return `<span class="${cls}">${esc(s)}</span>`; } },
      { label: "", cell: (f) => (f.held && !V.game_over ? `<button class="small primary" data-act="publish" data-id="${esc(f.id)}">Publish</button>` : "") },
      { label: "Problem", wrap: true, cell: (f) => esc(f.problem_name) },
      { label: "Importance≈", tip: G.importance, num: true, cell: (f) => num(f.importance_estimate, 2), sort: (f) => f.importance_estimate },
      { label: "Confidence", tip: G.confidence, num: true, cell: (f) => pct(f.confidence), sort: (f) => f.confidence },
      { label: "Tested", tip: G.tested, cell: (f) => (f.published_term != null ? testedText(f) : "") },
      { label: "Rivals (as heard)", wrap: true, tip: G.others, cell: (f) => {
        if (!f.held) return "";
        const heard = Object.entries(V.problems[f.problem_id]?.rumors || {}).sort((a, b) => b[1] - a[1]);
        if (!heard.length) return `<span class="muted">none known</span>`;
        const danger = heard.some(([, x]) => x >= 0.8);
        return `<span class="${danger ? "red" : ""}">${heard.map(([c, x]) => `${who(c, lastName(chars()[c]?.name || c))} ~${pct(x)}`).join(", ")}</span>`; } },
      { label: "Venue", tip: G.venue, cell: (f) => venueText(f.venue) },
      { label: "Type", cell: (f) => esc(f.type) },
      { label: "Completed", cell: (f) => termLabel(f.completed_term), sort: (f) => f.completed_term },
      { label: "Published", cell: (f) => (f.published_term != null ? termLabel(f.published_term) : ""), sort: (f) => f.published_term ?? 1e9 },
    ],
  });
}
function venueText(v) {
  if (!v) return "";
  if (v === "printed privately") return `<span class="yellow">privately</span>`;
  if (v === "proceedings") return `<span class="muted">proceedings</span>`;
  return esc(v);
}

// --- Allocation -------------------------------------------------------------------------------
function tabAllocation() {
  const a = V.player.allocation;
  const b = V.player.budget;
  let h = `<p class="hint">How you split the time left after obligations. Drag the sliders (they're normalized to 100%), then apply. The months column shows what each action got this term.</p><div class="alloc">`;
  h += `<b>Action</b><b></b><b class="pct">Share</b><b class="mo">Months</b><b class="mo"${tip("What this row does to your stress in a term like the next one (negative is relief), from your temperament.")}>Stress</b>`;
  for (const [k, label, t] of ACTIONS) {
    const v = Math.round((a[k] || 0) * 100);
    const s = b && b.stress_by_action ? b.stress_by_action[k] : undefined;
    const sTxt = s ? `<span class="${s > 0 ? "red" : "green"}">${s > 0 ? "+" : ""}${num(s, 1)}</span>` : "";
    h += `<span${tip(t)}>${label}</span><input type="range" min="0" max="100" step="1" value="${v}" data-alloc="${k}">
      <span class="pct" id="alloc-pct-${k}">${v}%</span><span class="mo">${b ? num(b.months[k] || 0, 2) : ""}</span><span class="mo">${sTxt}</span>`;
  }
  h += `</div><div class="toolbar" style="margin-top:12px"><button class="primary" data-act="apply-alloc">Apply allocation</button>
    <button data-act="reset-alloc">Undo changes</button><span class="hint" id="alloc-note"></span></div>`;
  if (b) {
    h += `<div class="card" style="max-width:720px;margin-top:14px">
      <div>Next term (${esc(V.date_label)}): <b>${num(b.work_months, 2)}</b> work-months, ${num(b.teaching_months, 2)} on obligatory teaching (scutwork ×${num(b.scutwork_multiplier, 2)}).</div>`;
    if (b.slipped_months > 0) h += `<div class="yellow">Low Forbearance: ${num(b.slipped_months, 2)} months of scutwork will slip into research.</div>`;
    h += `<div>Income ${money(b.income_per_term)} vs. household need ${money(b.household_need_per_term)} per term.</div>`;
    if (b.stress_multiplier < 1) h += `<div class="yellow">Stress leaves you ×${num(b.stress_multiplier, 2)} of your work-months.</div>`;
    h += `</div>`;
  }
  const cs = V.player.circles || [];
  if (cs.length) {
    h += `<h3 style="margin-top:18px"${tip("Where your Cultivate months go. Cultivating always brings favor and friends at your university; a circle adds Charm or Inspiration (slowly), standing with its camp of the public, friends of like taste, and now and then an encounter with the world beyond the faculty.")}>Circle</h3><div class="toolbar">`;
    h += `<button class="${!V.player.circle ? "primary" : ""}" data-act="circle" data-id="">None in particular</button>`;
    for (const c of cs)
      h += `<button class="${V.player.circle === c.id ? "primary" : ""}" data-act="circle" data-id="${esc(c.id)}"${c.locked ? " disabled" : ""}${tip(c.description + (c.locked ? `\n(${c.locked})` : ""))}>${esc(c.name)}</button>`;
    h += `</div>`;
  }
  const q = V.interaction_queue || [];
  h += `<h3 style="margin-top:18px">Plans for next term</h3>`;
  if (!q.length) h += `<p class="hint">Nothing planned. Open a person (click a name) to write to them, visit, reconcile, mentor a student closely…</p>`;
  else {
    const res = (b && b.reserved_months) || {};
    h += `<p class="hint">Paid in order from the pools, over several terms if a pool is thin: ${Object.entries(res).map(([k, m]) => `${esc(POOL_LABEL[k] || k)} ${num(m, 2)} mo still owed, ${num((b.months[k] || 0), 2)} a term`).join(", ")}.</p>`;
    h += `<ul class="queued">${q.map((x) => `<li>${esc(x.name)}: ${who(x.target_id, x.target_name)}${x.detail ? ` (${esc(x.detail)})` : ""} · ${num(x.cost, 2)} mo ${esc(POOL_LABEL[x.pool] || x.pool)}${x.waiting ? ` <span class="yellow">${esc(x.waiting)}</span>` : ""} <button class="small" data-act="cancel-interaction" data-id="${esc(x.id)}">Cancel</button></li>`).join("")}</ul>`;
  }
  return h;
}
function allocationSliders() {
  const vals = {};
  document.querySelectorAll("[data-alloc]").forEach((el) => (vals[el.dataset.alloc] = Number(el.value)));
  return vals;
}
function updateAllocPct() {
  const vals = allocationSliders();
  const total = Object.values(vals).reduce((s, x) => s + x, 0) || 1;
  for (const k in vals) {
    const el = document.getElementById(`alloc-pct-${k}`);
    if (el) el.textContent = `${Math.round((vals[k] / total) * 100)}%`;
  }
  const note = $("#alloc-note");
  if (note) note.textContent = "Not applied yet.";
}

// --- Students ---------------------------------------------------------------------------------
function tabStudents() {
  const team = new Set(V.player.team.map((m) => m.id));
  let h = `<p><b>Doctoral students: ${V.students.length} of ${V.student_capacity} places.</b> ${V.student_capacity === 0 ? "Your position doesn't allow you to take students. " : ""}
    <span class="hint">Insight and Rigor are estimates: they sharpen as you advise. Affinity below 40 means they won't carry on your work; it grows with advising and falls if a student gets under a quarter-month of your time in a term. Raise Advise on the Allocation tab; Attention splits it between students. New candidates come each summer vacation; stipends are paid from your money.</span></p>`;
  const styles = V.player.advising_styles || [];
  if (styles.length > 1)
    h += `<div class="toolbar"><span${tip("How you advise all your students. Each style changes what an advised month does; some students take to it, some chafe.")}>Advising style:</span> ${styles.map(([id, name, desc]) => `<button class="${V.player.advising_style === id ? "primary" : ""}" data-act="style" data-id="${esc(id)}"${tip(desc)}>${esc(name)}</button>`).join("")}</div>`;
  h += table({
    id: "students", rows: V.students, rowId: (s) => s.id, empty: "You have no students.",
    cols: [
      { label: "Name", cell: (s) => who(s.id, s.name) },
      { label: "Age", num: true, cell: (s) => String(s.age), sort: (s) => s.age },
      { label: "Insight≈", tip: G.insightEst, num: true, cell: (s) => estText(s.estimates.insight), sort: (s) => s.estimates.insight?.mean ?? 0 },
      { label: "Rigor≈", tip: G.rigorEst, num: true, cell: (s) => estText(s.estimates.rigor), sort: (s) => s.estimates.rigor?.mean ?? 0 },
      { label: "Breadth", num: true, cell: (s) => num(s.stats_visible.breadth), sort: (s) => s.stats_visible.breadth },
      { label: "Charm", num: true, cell: (s) => num(s.stats_visible.charm), sort: (s) => s.stats_visible.charm },
      { label: "Affinity", tip: G.affinity, num: true, cell: (s) => `<span class="${s.affinity < 40 ? "red" : "green"}">${s.affinity.toFixed(0)}</span>`, sort: (s) => s.affinity },
      { label: "Advised", tip: "Your advising time with them last term.", num: true, cell: (s) => `${num(s.advised_months_last_term, 2)} mo`, sort: (s) => s.advised_months_last_term },
      { label: "Attention", tip: "Their weight in splitting your advising time.", cell: (s) => V.game_over ? `×${s.advising_weight}` :
        `<button class="small" data-act="attention" data-id="${esc(s.id)}" data-x="0.5"${tip("Less attention")}>−</button> ×${s.advising_weight} <button class="small" data-act="attention" data-id="${esc(s.id)}" data-x="2"${tip("More attention")}>+</button>`, sort: (s) => s.advising_weight },
      { label: "Doctorate", cell: (s) => {
        if (s.terms_until_eligible > 0) {
          const n = s.terms_until_eligible;
          return `in ${n} term${n !== 1 ? "s" : ""}${s.has_publication ? "" : ", needs a result"}`;
        }
        return s.has_publication ? `<span class="green">ready</span>` : `<span class="yellow">needs a result (${s.terms_until_gives_up} terms left)</span>`; } },
      { label: "Funding", cell: (s) => (s.self_funded ? "own means" : "stipend") },
      { label: "Progress", num: true, cell: (s) => (s.current_problem_id && !team.has(s.id) ? pct(s.progress) : ""), sort: (s) => s.progress },
      { label: "Problem", wrap: true, cell: (s) => (team.has(s.id) ? `<span class="cyan">your hands</span>` : esc(s.current_problem_name || "—")) },
      { label: "", cell: (s) => (V.game_over ? "" : `<button class="small" data-act="assign" data-id="${esc(s.id)}">Assign…</button>`) },
    ],
  });
  return h;
}
function estText(e) {
  return e ? `${e.mean.toFixed(0)} ± ${e.sd.toFixed(0)}` : "?";
}

// --- Lineage ----------------------------------------------------------------------------------
function tabLineage() {
  const w = V.lineage_weights;
  const names = ["own work", "students", "grandstudents", "deeper"];
  const parts = w.map((x, i) => `${names[Math.min(i, 3)]} ×${x}`).join(", ");
  let h = `<p><b>Estimated lineage score: ${num(V.lineage_estimated_score)}</b> <span class="hint">(${esc(parts)}; estimates only). ▶ you · ◆ played before · grey: dead.</span>
    ${V.can_retire && !V.game_over ? `<button data-act="retire">Retire…</button>` : ""}</p>`;
  const sc = V.school;
  if (sc) h += `<p${tip("The genealogy below is permanent: everyone you and your students advised. Your school is the living part of it that still works with you: students who drift far from their teacher and have students or a chair of their own may found schools of their own, friendly or hostile. You are asked about what concerns your school.")}><b>${esc(sc.name)}</b>: ${sc.living_members} living, ${sc.members_in_posts} in posts, ${esc(sc.cohesion)}${sc.head ? `, led by ${esc(sc.head)}` : ""}.${sc.cadets.length ? ` Schools that split from it: ${esc(sc.cadets.join("; "))}.` : ""}</p>`;
  h += table({
    id: "lineage", filter: true, rows: V.lineage, rowId: (n) => n.id,
    rowClass: (n) => (n.is_player ? "current" : n.alive ? "" : "dim"),
    cols: [
      { label: "Scholar", cell: (n) => `<span style="padding-left:${n.depth * 16}px">${n.is_player ? "▶ " : n.was_player ? "◆ " : ""}${who(n.id, n.name)}</span>`, sort: (n) => n.name },
      { label: "Lived", cell: (n) => (n.death_year ? `${n.birth_year}–${n.death_year}` : `b. ${n.birth_year}`), sort: (n) => n.birth_year },
      { label: "Position", cell: (n) => (n.alive ? posText(n) : "†") },
      { label: "University", cell: (n) => esc(n.university || "—") },
      { label: "Discipline", cell: (n) => esc(n.discipline_id) },
      { label: "School", cell: (n) => (n.school === "your school" ? "" : `<span class="${/hostile|apostate/.test(n.school || "") ? "red" : "hint"}">${esc(n.school || "")}</span>`) },
      { label: "Affinity", tip: G.affinity, num: true, cell: (n) => (n.depth === 0 ? "" : n.affinity_to_advisor.toFixed(0)), sort: (n) => n.affinity_to_advisor },
      { label: "Prestige", num: true, cell: (n) => n.prestige.toFixed(0), sort: (n) => n.prestige },
      { label: "Contribution≈", tip: G.contribution, num: true, cell: (n) => (n.estimated_contribution ? num(n.estimated_contribution) : ""), sort: (n) => n.estimated_contribution },
    ],
  });
  const schools = Object.entries(V.schools || {});
  if (schools.length)
    h += `<h3${tip("Other professors' academic families large enough that people speak of them as schools: your rivals' dynasties.")}>Other schools</h3><ul>${schools.map(([root, name]) => `<li>${esc(cap(name))}${name.startsWith("the school of") ? "" : `, founded by ${esc(root)}`}</li>`).join("")}</ul>`;
  return h;
}

// --- Literature -------------------------------------------------------------------------------
function tabLiterature() {
  const lin = inLineage();
  const rows = Object.values(V.findings)
    .filter((f) => f.published_term != null && (f.discipline_id === V.player.discipline_id || Object.keys(f.authors).some((a) => lin.has(a))))
    .sort((a, b) => (b.published_term || 0) - (a.published_term || 0));
  let h = `<p><b>Published work in your field and your lineage's.</b> <span class="hint">Confidence moves as findings are tested: each result built on them that works raises it; unexplained failures lower everything they rested on; replications move it most. Below 10% a finding counts as refuted. Click a row to replicate it (2–4 research-months). A replication gives you a private reading, never certainty: noise, your apparatus and your feelings about the author all play a part. Then you choose: keep it to yourself, confirm it, write to the author, hand it to someone, or attack it in print. You can attack only what you have real reason to doubt.</span></p>`;
  if (V.player.replicating_finding_id) h += `<div class="toolbar"><button data-act="stop-replication">Stop replicating</button></div>`;
  h += table({
    id: "literature", filter: true, rows, limit: 600, rowId: (f) => f.id,
    rowAct: (f) => (f.refuted || V.player.id in f.authors || V.game_over ? null : "replicate"),
    rowClass: (f) => (f.refuted ? "dim" : ""),
    cols: [
      { label: "Status", cell: (f) => f.refuted ? `<span class="red">refuted</span>` : f.id === V.player.replicating_finding_id ? `<span class="cyan">replicating</span>`
        : Object.keys(f.authors).some((a) => lin.has(a)) ? `<span class="green">lineage</span>` : "" },
      { label: "Finding", wrap: true, cell: (f) => esc(f.problem_name) + (f.core ? ` <span class="hint"${tip("One of the results its program stands on: attacking it is attacking a school.")}>core</span>` : "") + (f.reception ? ` <span class="hint"${tip("A philosophical system: no experiment settles it. Its standing rises and falls with the debates of the day, its school's chairs and its disciples; in the long run, with whether it holds together.")}>${esc(f.reception)}</span>` : "") },
      { label: "Your view", tip: G.doubt, wrap: true, cell: (f) => f.my_doubt ? `<span class="${/against|doubt|unease/.test(f.my_doubt) ? "yellow" : ""}">${esc(f.my_doubt)}</span>` : "", sort: (f) => (f.my_doubt ? 1 : 0) },
      { label: "Authors", cell: (f) => Object.keys(f.authors).map((a, i) => who(a, lastName(f.author_names[i] || a))).join(", ") },
      { label: "Published", cell: (f) => termLabel(f.published_term || 0), sort: (f) => f.published_term },
      { label: "Venue", tip: G.venue, cell: (f) => venueText(f.venue) },
      { label: "Confidence", tip: G.confidence, num: true, cell: (f) => `<span class="${f.confidence < 0.3 ? "red" : f.confidence < 0.6 ? "yellow" : ""}">${pct(f.confidence)}</span>`, sort: (f) => f.confidence },
      { label: "Importance≈", tip: G.importance, num: true, cell: (f) => num(f.importance_estimate, 2), sort: (f) => f.importance_estimate },
      { label: "Tested", tip: G.tested, cell: testedText },
      { label: "Rests on", wrap: true, tip: G.rests, cell: (f) => esc(f.depends_on.map((d) => V.findings[d]?.problem_name).filter(Boolean).join("; ")) },
      { label: "Discipline", cell: (f) => esc(f.discipline_id) },
    ],
  });
  return h;
}

// --- Colleagues -------------------------------------------------------------------------------
function tabColleagues() {
  const team = new Set(V.player.team.map((m) => m.id));
  const people = Object.values(V.characters).filter((c) => c.alive && c.id !== V.player.id && (c.position !== "none" || c.career))
    .sort((a, b) => (team.has(b.id) - team.has(a.id)) || b.prestige - a.prestige);
  return `<p class="hint">The living scholars you know of: in the universities, and doctors still at work outside them in fields near yours. Invite a friend onto your problem: they add their months and share the credit you give them. Click a name for more.</p>` + table({
    id: "colleagues", filter: true, rows: people, rowId: (c) => c.id,
    cols: [
      { label: "Name", cell: (c) => (team.has(c.id) ? `<span class="cyan bold">⚒ </span>` : "") + who(c.id, c.name), sort: (c) => c.name },
      { label: "Age", num: true, cell: (c) => String(c.age), sort: (c) => c.age },
      { label: "Position", cell: (c) => posText(c) },
      { label: "University", cell: (c) => esc(V.universities[c.university_id]?.name || "—") },
      { label: "Discipline", cell: (c) => esc(c.discipline_id) },
      { label: "Prestige", num: true, cell: (c) => c.prestige.toFixed(0), sort: (c) => c.prestige },
      { label: "Friendship", tip: G.friendship, num: true, cell: (c) => friendText(V.friendships[c.id] || 0), sort: (c) => V.friendships[c.id] || 0 },
      { label: "Ideology", cell: (c) => esc(nice(c.ideology)) },
      { label: "Insight≈", tip: G.insightEst, num: true, cell: (c) => estText(c.estimates.insight), sort: (c) => c.estimates.insight?.mean ?? 0 },
      { label: "Rigor≈", tip: G.rigorEst, num: true, cell: (c) => estText(c.estimates.rigor), sort: (c) => c.estimates.rigor?.mean ?? 0 },
      { label: "Traits", wrap: true, cell: (c) => c.traits.map((t) => traitSpan(t, t)).join(", ") },
      { label: "", cell: (c) => V.game_over ? "" : team.has(c.id)
        ? `<button class="small" data-act="end-collab" data-id="${esc(c.id)}">End</button>`
        : `<button class="small" data-act="invite" data-id="${esc(c.id)}"${tip("Invite onto your current problem")}>Invite</button>` },
    ],
  });
}
function friendText(f) {
  if (f >= 40) return `<span class="green">friend ${f >= 0 ? "+" : ""}${f.toFixed(0)}</span>`;
  if (f <= -20) return `<span class="red">rival ${f.toFixed(0)}</span>`;
  return Math.abs(f) >= 1 ? `${f > 0 ? "+" : ""}${f.toFixed(0)}` : "";
}

// --- Universities -----------------------------------------------------------------------------
function tabUniversities() {
  let h = `<p class="hint">Chairs are filled by each university's full professors, the term after they fall vacant: by reputation, Respectability, friendships with them and with the candidate's teachers, and lobbying. Strong universities call professors away from weaker ones; ministries fund chairs where their universities fall behind.</p>`;
  if (V.vacancies.length) {
    h += `<h3>Open now <span class="hint">(decided next term; best-known candidates first)</span></h3><ul>`;
    for (const vac of V.vacancies) {
      const rank = vac.rank === "ordinarius" ? "chair" : "extraordinary professorship";
      const people = vac.candidate_ids.filter((c) => chars()[c]).sort((a, b) => chars()[b].prestige - chars()[a].prestige);
      const names = people.slice(0, 6).map((c) => who(c)).join(", ") + (people.length > 6 ? ` and ${people.length - 6} more` : "");
      const backed = vac.player_lobbied_for.filter((c) => chars()[c]).map((c) => who(c));
      h += `<li>${esc(vac.university_name)}, ${rank} of ${esc(vac.discipline_id)}: ${names || "no candidates yet"}${backed.length ? ` — <span class="cyan">you backed ${backed.join(", ")}</span>` : ""}</li>`;
    }
    h += `</ul>`;
  }
  const rows = [];
  for (const u of Object.values(V.universities)) {
    for (const d of Object.keys(u.prestige_by_discipline).sort()) rows.push({ u, d });
  }
  h += table({
    id: "universities", filter: true, rows, rowId: (r) => `${r.u.id}:${r.d}`,
    rowClass: (r) => (r.u.id === V.player.university_id && r.d === V.player.discipline_id ? "current" : ""),
    cols: [
      { label: "University", cell: (r) => `<span${tip(`${r.u.state}${r.u.institutes.length ? "\nInstitutes: " + r.u.institutes.join(", ") : ""}${Object.keys(r.u.equipment).length ? "\nApparatus: " + Object.entries(r.u.equipment).map(([k, l]) => `${nice(k)} ${l}`).join(", ") : ""}`)}>${esc(r.u.name)}</span>`, sort: (r) => r.u.name },
      { label: "State", cell: (r) => esc(r.u.state) },
      { label: "Discipline", cell: (r) => esc(r.d) },
      { label: "Prestige", num: true, cell: (r) => r.u.prestige_by_discipline[r.d].toFixed(0), sort: (r) => r.u.prestige_by_discipline[r.d] },
      { label: "Chairs", tip: "Full chairs, plus extraordinary professorships.", cell: (r) => {
        const ch = r.u.chairs.filter((c) => c.discipline_id === r.d);
        const full = ch.filter((c) => c.rank === "ordinarius").length;
        return ch.length > full ? `${full} + ${ch.length - full} extr.` : String(full); } },
      { label: "Vacant", num: true, cell: (r) => { const n = V.vacancies.filter((v) => v.university_id === r.u.id && v.discipline_id === r.d).length; return n ? String(n) : ""; } },
      { label: "Holders", wrap: true, cell: (r) => r.u.chairs.filter((c) => c.discipline_id === r.d && c.holder_id).map((c) => who(c.holder_id)).join(", ") },
    ],
  });
  return h;
}

// --- Offices ----------------------------------------------------------------------------------
function tabOffices() {
  const o = V.offices;
  if (!o) return "";
  let h = o.player_offices.length
    ? `<p><b>Your offices:</b> ${esc(o.player_offices.join("; "))} (${num(o.office_months, 2)} months a term).</p>`
    : `<p><i>You hold no office. Editorships are offered to the best placed when they fall vacant; academies elect from the eminent.</i></p>`;
  if (o.nobel_nomination) h += `<p class="cyan">You have nominated ${esc(o.nobel_nomination)} for the next Nobel Prize.</p>`;
  h += `<h3>Journals</h3><p class="hint">A finding goes to the best journal in its field that will take it; a good venue adds prestige and belief, and counts for more in a paradigm fight.</p>`;
  h += table({
    id: "journals", rows: o.journals, rowId: (j) => j.id, rowClass: (j) => (j.player_editor ? "current" : ""),
    cols: [
      { label: "Journal", wrap: true, cell: (j) => esc(j.name) + (j.vindicated.length ? ` <span class="tag"${tip("Famous rejections:\n" + j.vindicated.join("\n"))}>${j.vindicated.length} famous rejection${j.vindicated.length > 1 ? "s" : ""}</span>` : "") },
      { label: "Fields", cell: (j) => esc(j.disciplines.join(", ")) },
      { label: "Since", num: true, cell: (j) => String(j.founded), sort: (j) => j.founded },
      { label: "Editor", cell: (j) => (j.editor_id ? who(j.editor_id, j.editor) : esc(j.editor || "—")) + (j.editor_since ? ` <span class="muted">since ${j.editor_since}</span>` : "") },
      { label: "Reputation", tip: G.reputation, num: true, cell: (j) => j.reputation.toFixed(0), sort: (j) => j.reputation },
      { label: "Printed", num: true, cell: (j) => String(j.printed), sort: (j) => j.printed },
      { label: "Leaning", tip: "The editor's side in a live paradigm fight.", cell: (j) => `<span class="magenta">${esc(j.leaning || "")}</span>` },
      { label: "", cell: (j) => (j.player_editor && !V.game_over ? `<button class="small" data-act="resign" data-id="${esc(j.id)}"${tip("The next best-placed colleague takes it.")}>Give it up…</button>` : "") },
    ],
  });
  h += `<h3>Academies</h3>` + table({
    id: "academies", rows: o.academies, rowClass: (a) => (a.player_member ? "current" : ""),
    cols: [
      { label: "Academy", cell: (a) => esc(a.name) },
      { label: "City", cell: (a) => esc(a.city) },
      { label: "Founded", num: true, cell: (a) => String(a.founded) },
      { label: "Seats", num: true, cell: (a) => `${a.members.length}/${a.seats}` },
      { label: "Your school", tip: "Living members from your lineage.", num: true, cell: (a) => String(a.lineage_members || "") },
      { label: "Members", wrap: true, cell: (a) => esc(a.members.map(lastName).join(", ")) },
    ],
  });
  h += `<h3>Prize questions</h3>` + table({
    id: "prizes", filter: true, short: true, rows: o.prizes, empty: "No prize questions posed yet.",
    cols: [
      { label: "Posed", num: true, cell: (q) => String(q.posed_year), sort: (q) => q.posed_year },
      { label: "Academy", cell: (q) => esc(q.academy.replace(" of Sciences", "")) },
      { label: "Question", wrap: true, cell: (q) => esc(q.problem_name) },
      { label: "Deadline", num: true, cell: (q) => String(q.deadline_year), sort: (q) => q.deadline_year },
      { label: "Prize", num: true, cell: (q) => money(q.money), sort: (q) => q.money },
      { label: "Outcome", wrap: true, cell: (q) => q.status === "open" ? `<span class="yellow">open</span>` : q.status === "lapsed" ? `<span class="muted">lapsed</span>`
        : `<span class="${q.lineage ? "green" : ""}">${q.status === "awarded" ? "solved" : "best essay"}: ${esc(q.winners.join(", "))}</span>` },
    ],
  });
  if (o.nobels.length || V.date.year >= 1895) {
    h += `<h3>Nobel Prizes</h3>` + table({
      id: "nobels", rows: o.nobels, empty: "The first prizes are awarded in 1901.",
      cols: [
        { label: "Year", num: true, cell: (n) => String(n.year), sort: (n) => n.year },
        { label: "Field", cell: (n) => esc(n.discipline_id) },
        { label: "Laureate", cell: (n) => `<span class="${n.lineage ? "green" : ""}">${who(n.laureate_id, n.laureate)}</span>` },
      ],
    });
  }
  return h;
}

// --- Reckoning --------------------------------------------------------------------------------
function tabReckoning() {
  const r = V.reckoning;
  if (!r) return `<p><i>Posterity's verdict comes when the game ends: which findings were sound, what they were really worth, and who got credit they didn't deserve (or lost credit they did).</i></p>`;
  let h = `<h2 class="reckoning-title">The Reckoning</h2>${epigraphHtml("reckoning")}<p>Lineage score as the world saw it: <b>${num(r.lineage_score_estimated)}</b> &nbsp; As it really was: <b>${num(r.lineage_score_revealed)}</b></p>
    <p class="hint"><i>Contribution and the ledger are never combined: the record keeps both.</i></p>`;
  const consequences = [];
  h += `<div class="tablewrap"><table class="data reck"><thead><tr><th>Scholar</th><th class="num">Believed</th><th class="num">Real</th><th>The ledger</th></tr></thead><tbody>`;
  for (const n of r.lineage) {
    const cls = n.revealed_contribution > n.estimated_contribution * 1.25 + 0.1 ? "green" : n.revealed_contribution < n.estimated_contribution * 0.75 - 0.1 ? "red" : "";
    const ledger = n.ledger.filter((e) => !["consequence", "accomplishment"].includes(e.kind) && !e.group).map((e) => {
      const whoS = e.affected.length ? ` (${e.affected.slice(0, 4).join(", ")}${e.affected.length > 4 ? "…" : ""})` : "";
      return `<div class="${e.kind === "omission" ? "omission" : "act"}">${e.year}: ${esc(e.text + whoS)}</div>`;
    }).join("");
    n.ledger.filter((e) => ["consequence", "accomplishment"].includes(e.kind)).forEach((e) => consequences.push([n.name, e]));
    h += `<tr><td><span style="padding-left:${n.depth * 14}px">${who(n.character_id, n.name)}</span></td><td class="num">${num(n.estimated_contribution)}</td>
      <td class="num ${cls}">${num(n.revealed_contribution)}</td><td class="ledger">${ledger}</td></tr>`;
  }
  h += `</tbody></table></div>`;
  if (r.omission_groups.length) {
    h += `<h3>Silences shared</h3><p class="hint">Omissions many of your lineage shared, by event and year. Each name is also on the record above.</p>`;
    h += r.omission_groups.map((g) => `<details class="omission-group"><summary><b>${esc(g.title)}, ${g.year}:</b> ${esc(g.text)}</summary>
      <div class="names">${g.member_ids.map((id, i) => who(id, g.members[i])).join(", ")}</div></details>`).join("");
  }
  if (consequences.length) h += `<h3>What the work became in other hands</h3><ul>${consequences.map(([n, e]) => `<li>${esc(n)}: ${esc(e.text)}</li>`).join("")}</ul>`;
  if (r.favors.length) h += `<h3>Favors done for the school</h3><ul>${r.favors.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  const passed = (V.offices ? V.offices.nobels : []).filter((n) => n.passed_over);
  if (passed.length) h += `<h3>Passed over in Stockholm</h3><ul>${passed.map((n) => `<li>${n.year}, ${esc(n.discipline_id)}: the prize went to ${esc(n.laureate)}; posterity would have chosen ${esc(n.passed_over)}.</li>`).join("")}</ul>`;
  const flist = (title, items, cls) => `<h3 class="${cls}">${title}</h3>` + (items.length ? `<ul>${items.map((f) =>
    `<li>${esc(f.authors.join(", "))}: “${esc(f.problem_name)}” (importance ${num(f.importance_revealed)}, believed ${num(f.importance_estimate)}, confidence ${pct(f.confidence)})</li>`).join("")}</ul>` : `<p class="muted">none</p>`);
  h += flist("Sound work the world threw out (credit lost)", r.wrongly_refuted, "green");
  h += flist("Errors the world still believes", r.undetected_errors, "red");
  h += flist("Your lineage's errors", r.lineage_findings.filter((f) => !f.sound), "red");
  return h;
}

const TAB_RENDER = {
  research: tabResearch, programs: tabPrograms, results: tabResults, allocation: tabAllocation, students: tabStudents,
  lineage: tabLineage, literature: tabLiterature, colleagues: tabColleagues, universities: tabUniversities,
  offices: tabOffices, reckoning: tabReckoning,
};

// ---------------------------------------------------------------------------------------------
// Character drawer
// ---------------------------------------------------------------------------------------------
const SOURCE_TIP = {
  advised: "You advised them", examination: "At their examination", collaborated: "You worked together",
  colleague: "A colleague at your university", letter: "From their letters", visit: "From a visit",
  public: "On the public record", rumor: "Second-hand: a rumor", inherited: "Your teacher knew it (inherited)",
  yourself: "Yourself", reputation: "Their reputation only",
};
const POOL_LABEL = { correspond: "Correspondence", cultivate: "Cultivation", advise: "Advising", administration: "Administration" };

async function openCharacter(id, quiet = false) {
  if (!V) return;
  UI.drawer = id;
  const pv = JSON.parse(await call("person", id));
  if (UI.drawer !== id) return;  // another drawer was opened meanwhile
  if (!pv) { UI.drawer = null; $("#drawer-root").innerHTML = ""; return; }
  UI.person = pv;
  $("#drawer-root").innerHTML = `<div class="drawer">${personHtml(pv)}</div>`;
}

function personHtml(c) {
  const rel = (r) => (r >= 0.85 ? "" : r >= 0.6 ? " (fairly sure)" : " (uncertain)");
  let h = `<button class="close small" data-act="close-drawer">✕</button>
    <h2 style="margin-top:0">${esc(c.name)}</h2>
    <p class="muted">${c.alive ? `Age ${c.age}` : `Died ${c.death_year}`} · ${posText(c)} of ${esc(c.discipline_name)}${c.university_name && !c.career ? `, ${esc(c.university_name)}` : ""}<br>
    ${c.school ? `Of ${esc(c.school)} · ` : ""}${c.contract_firm ? `Under contract with ${esc(c.contract_firm)} · ` : ""}${c.commission ? `On ${esc(c.commission)} · ` : ""}
    ${esc(c.registered_religion)} · from ${esc(c.origin)} · ${esc(cap(nice(c.ideology)))}</p>
    <div class="kv"><span>Prestige</span><span class="v">${num(c.prestige)}</span>`;
  if (c.public_standing && c.public_standing.length) h += `<span${tip("What the newspapers make of them: public, and rough.")}>In public</span><span class="v">${c.public_standing.map((s) => `${esc(s.name)}: ${esc(s.word)}`).join("; ")}</span>`;
  if (c.friendship != null) h += `<span${tip(G.friendship)}>Friendship with you</span><span class="v">${friendText(c.friendship) || "0"}</span>`;
  if (c.mood) h += `<span${tip(c.mood_reliability === "approximate" ? "Your impression; it may be off." : "How they seem to you.")}>State of mind</span><span class="v">${esc(c.mood)}${c.mood_reliability === "approximate" ? "?" : ""}</span>`;
  h += `</div>`;

  // Gifts
  h += `<h3>Gifts</h3><table class="stats">`;
  for (const [k, label, t] of STATS) {
    if (c.estimate_ranges[k] && !c.is_player) {
      const [lo, hi] = c.estimate_ranges[k];
      h += `<tr${tip(t + "\nA likely range; source: " + (SOURCE_TIP[c.estimate_source] || c.estimate_source))}><td>${label}</td><td class="num">${num(lo, 0)}–${num(hi, 0)}</td><td class="bar">${meter((lo + hi) / 40)}</td></tr>`;
    } else if (c.stats_visible[k] != null) {
      h += `<tr${tip(t)}><td>${label}</td><td class="num">${num(c.stats_visible[k])}</td><td class="bar">${meter(c.stats_visible[k] / 20)}</td></tr>`;
    }
  }
  h += `</table>`;

  // Character
  h += `<h3>Character</h3>`;
  if (!c.traits.length) h += `<p class="muted">You know nothing yet of what they are like.</p>`;
  else h += `<ul class="facts">${c.traits.map((f) =>
    `<li><b class="has-tip"${tip(traitTip(f.key))}>${esc(f.name)}</b>${rel(f.reliability)}${f.evidence ? `: <span class="muted">${esc(f.evidence)}</span>` : ""}
     <span class="src"${tip(SOURCE_TIP[f.source] || f.source)}>${esc(f.source)}${f.via_name ? `, via ${esc(f.via_name)}` : ""}</span></li>`).join("")}</ul>`;

  // Work
  h += `<h3>Work</h3>`;
  h += c.work ? `<p>Working on “${esc(c.work)}” <span class="muted">(${esc(c.work_source)})</span></p>` : `<p class="muted">You don't know what they are working on.</p>`;
  if (c.findings.length) {
    const fs = [...c.findings].reverse();
    h += `<ul>${fs.slice(0, 12).map(([fid, name, yr, imp, refuted]) =>
      `<li${refuted ? ' class="muted"' : ""}>“${esc(name)}”, ${yr}, importance ≈ ${num(imp, 2)}${refuted ? " (refuted)" : ""}</li>`).join("")}</ul>`;
    if (fs.length > 12) h += `<p class="muted">and ${fs.length - 12} more.</p>`;
  }

  // Record
  if (c.record.length) h += `<h3>Record</h3><ul class="record">${c.record.map((r) => `<li><span class="yr">${r.year}</span> ${esc(r.text)}</li>`).join("")}</ul>`;

  // People
  const ppl = [];
  if (c.advisor) ppl.push(`Doctorate under ${who(c.advisor[0], c.advisor[1])}.`);
  if (c.students.length) ppl.push(`Students: ${c.students.map(([i, n]) => who(i, n)).join(", ")}.`);
  if (c.known_friends.length) ppl.push(`Friends: ${c.known_friends.map(([i, n]) => who(i, n)).join(", ")}.`);
  if (c.known_rivals.length) ppl.push(`Rivals: ${c.known_rivals.map(([i, n]) => who(i, n)).join(", ")}.`);
  if (c.hopes) ppl.push(`Hopes for: ${esc(c.hopes)}.`);
  if (ppl.length || c.history.length) {
    h += `<h3>People</h3>${ppl.map((x) => `<p>${x}</p>`).join("")}`;
    if (c.history.length) h += `<p class="muted">Between you: ${c.history.map(esc).join("; ")}.</p>`;
  }
  h += `<p><button class="small" data-act="log-person" data-id="${esc(c.name)}"${tip("Filter the chronicle to entries naming them")}>Show in the chronicle</button></p>`;

  // Actions
  if (c.actions.length) {
    h += `<h3>Do something</h3><p class="hint">Paid next term from the pool's months (see Allocation). What's left of a pool works as before. A touch is cheap and keeps a friendship from fading at a distance; engage costs more and does more; invest is large and may start something.</p>`;
    if (c.queued.length) h += `<ul class="queued">${c.queued.map((q) => `<li>Planned: ${esc(q.name)}${q.detail ? ` (${esc(q.detail)})` : ""}${q.waiting ? ` <span class="yellow">${esc(q.waiting)}</span>` : ""} <button class="small" data-act="cancel-interaction" data-id="${esc(q.id)}">Cancel</button></li>`).join("")}</ul>`;
    h += `<div class="actions">`;
    for (const a of c.actions) {
      const cost = (a.pool === "research" ? "at once" : `${num(a.cost, 2)} mo ${esc(POOL_LABEL[a.pool] || a.pool)}`)
        + (a.tier ? ` · ${esc(a.tier)}` : "") + (a.repeat < 1 ? ` · <span class="yellow" title="You have already been in touch this term: further gains are smaller.">×${num(a.repeat, 2)} this term</span>` : "");
      let extra = "";
      if (!a.locked && a.needs.includes("finding_id"))
        extra += `<select data-param="finding_id">${c.held_findings.map((f) => `<option value="${esc(f.id)}">${esc(f.label)}</option>`).join("")}</select>`;
      if (!a.locked && a.needs.includes("vacancy_id")) {
        const vacs = a.id === "lobby_against" ? c.vacancies.filter((v) => v.candidates.some(([i]) => i === c.id)) : c.vacancies;
        extra += `<select data-param="vacancy_id">${vacs.map((v) => `<option value="${esc(v.id)}">${esc(v.label)}</option>`).join("")}</select>`;
        if (a.needs.includes("candidate_id")) {
          const cands = vacs.length ? vacs[0].candidates : [];
          extra += `<select data-param="candidate_id">${cands.map(([i, n]) => `<option value="${esc(i)}">${esc(n)}</option>`).join("")}</select>`;
        }
      }
      h += `<div class="action${a.locked ? " locked" : ""}" data-interaction="${esc(a.id)}">
        <button class="small" data-act="interact" data-id="${esc(a.id)}"${a.locked ? " disabled" : ""}${tip(a.description + (a.stress ? `\n\n${a.stress}` : "") + (a.locked ? `\n\nNot now: ${a.locked}` : ""))}>${esc(a.name)}</button>
        <span class="muted">${cost}${a.locked ? ` · ${esc(a.locked)}` : ""}</span>${extra}</div>`;
    }
    h += `</div>`;
  }
  return h;
}

// ---------------------------------------------------------------------------------------------
// Dialogs
// ---------------------------------------------------------------------------------------------
function choose(title, prompt, options, cancellable = true, epigraph = null) {
  return new Promise((resolve) => {
    UI.modalOpen = true;
    const root = $("#modal-root");
    const opts = options.map((o, i) => `<button data-choice="${i}" ${o.enabled === false ? "disabled" : ""}${tip(o.tip)}>${esc(o.label)}${o.enabled === false && o.locked_reason ? `<span class="locked">${esc(o.locked_reason)}</span>` : ""}</button>`).join("");
    root.innerHTML = `<div class="backdrop"><div class="modal">${title ? `<h2>${esc(title)}</h2>` : ""}${epigraphHtml(epigraph)}<div class="prompt">${esc(prompt)}</div>
      <div class="options">${opts}</div>${cancellable ? `<div class="footer"><button data-choice="cancel">Cancel (Esc)</button></div>` : ""}</div></div>`;
    const done = (v) => { root.innerHTML = ""; UI.modalOpen = false; UI.modalCancel = null; resolve(v); };
    UI.modalCancel = cancellable ? () => done(null) : null;
    root.querySelectorAll("[data-choice]").forEach((b) => b.addEventListener("click", () => {
      const k = b.dataset.choice;
      done(k === "cancel" ? null : options[Number(k)].id);
    }));
  });
}

function shattering(decision) {
  return new Promise((resolve) => {
    UI.modalOpen = true;
    const threshold = Number(decision.payload.looked_away_seconds ?? 2);
    const opened = performance.now();
    const root = $("#modal-root");
    root.innerHTML = `<div class="backdrop shatter"><div class="box"><h2>${esc(decision.payload.title || "")}</h2><p>${esc(decision.prompt)}</p><button data-choice="go">Continue</button></div></div>`;
    const close = () => {
      root.innerHTML = "";
      UI.modalOpen = false;
      UI.modalCancel = null;
      resolve((performance.now() - opened) / 1000 < threshold ? "looked_away" : "seen");
    };
    UI.modalCancel = close;
    root.querySelector("[data-choice]").addEventListener("click", close);
  });
}

async function handlePending() {
  if (UI.showingDecision || !V || !V.pending_decisions.length) return;
  UI.showingDecision = true;
  try {
    const d = V.pending_decisions[0];
    const choice = d.kind === "shattering" ? await shattering(d) : await choose(d.payload.title || "", d.prompt, d.options, false, d.epigraph);
    if (choice != null) await command({ type: "resolve_decision", decision_id: d.id, option_id: choice }, false);
  } finally {
    UI.showingDecision = false;
  }
  if (V.pending_decisions.length) return handlePending();
}

// ---------------------------------------------------------------------------------------------
// Talking to the engine
// ---------------------------------------------------------------------------------------------
async function refresh() {
  const v = JSON.parse(await call("view"));
  appendLog(v.log_from, v.log);
  V = v;
  render();
}

async function command(cmd, pending = true) {
  if (UI.busy && pending) return false;
  const r = JSON.parse(await call("command", JSON.stringify(cmd)));
  if (!r.ok) toast(r.error, "error");
  await refresh();
  if (pending) handlePending();
  return r.ok;
}

async function nextTerm() {
  if (UI.busy || UI.auto || !V || V.game_over || V.pending_decisions.length) return explainBlocked();
  UI.busy = true;
  updateButtons();
  try {
    await call("advance", 1);
    await refresh();
  } finally {
    UI.busy = false;
    updateButtons();
  }
  await maybeAutosave();
  handlePending();
}

async function autoAdvance() {
  if (UI.auto) { UI.auto = false; return; }
  if (UI.busy || !V || V.game_over || V.pending_decisions.length) return explainBlocked();
  UI.auto = true;
  UI.busy = true;
  updateButtons();
  toast("Auto-advancing until something needs you (A or Esc stops).");
  let n = 0;
  try {
    while (UI.auto) {
      await call("advance", 1);
      const t = JSON.parse(await call("tick"));
      appendLog(t.log_from, t.log);
      $("#date").textContent = t.date_label;
      n++;
      if (!t.can_advance) break;
      if (n % 3 === 0) await refresh();
    }
  } catch (e) {
    toast(e.message, "error");
  } finally {
    UI.auto = false;
    UI.busy = false;
  }
  await refresh();
  await maybeAutosave(true);
  handlePending();
}

function explainBlocked() {
  if (!V) return;
  if (V.game_over) toast(`The game is over (${V.game_over}). See the Reckoning.`);
  else if (V.pending_decisions.length) handlePending();
}

async function saveTo(key, label) {
  const text = await call("save");
  await store.put(key, { text, date_label: V.date_label, name: V.player.name, saved_at: Date.now() });
  if (label) toast(`Saved (${V.date_label}).`);
}
async function maybeAutosave(force = false) {
  if (!V) return;
  if (!force && Date.now() - UI.lastAutosave < 60000) return;
  UI.lastAutosave = Date.now();
  try { await saveTo("auto"); } catch (e) { console.warn("autosave failed", e); }
}
async function loadText(text) {
  UI.auto = false;
  const r = JSON.parse(await call("load", text));
  LOG.length = 0;
  $("#log").innerHTML = "";
  UI.showedReckoning = false;
  UI.detail = null;
  UI.drawer = null;
  $("#drawer-root").innerHTML = "";
  appendLog(r.view.log_from, r.view.log);
  V = r.view;
  render();
  if (r.warning) toast(r.warning);
  handlePending();
}
async function newGame(seed, bookmark = null) {
  UI.auto = false;
  LOG.length = 0;
  $("#log").innerHTML = "";
  UI.showedReckoning = false;
  UI.detail = null;
  UI.drawer = null;
  $("#drawer-root").innerHTML = "";
  UI.tab = "research";
  const v = JSON.parse(await call("new", seed, bookmark));
  appendLog(v.log_from, v.log);
  V = v;
  render();
  await maybeAutosave(true);
  handlePending();
}

// ---------------------------------------------------------------------------------------------
// The chronicle (log)
// ---------------------------------------------------------------------------------------------
function logMatches(e) {
  const q = $("#log-filter").value.trim().toLowerCase();
  if (q && !e.text.toLowerCase().includes(q)) return false;
  if ($("#log-notable").checked && LOG_ROUTINE.has(e.kind)) return false;
  return true;
}
function entryHtml(e) {
  return `<div class="entry ${esc(e.kind)}"><span class="t">${TERM_SHORT[e.term_index % 3]}</span>${esc(e.text)}${epigraphHtml(e.epigraph)}</div>`;
}
function appendLog(from, entries) {
  if (from === 0 && LOG.length) { LOG.length = 0; $("#log").innerHTML = ""; }
  if (from > LOG.length) return; // shouldn't happen
  LOG.length = from;
  const box = $("#log");
  const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  let html = "";
  let lastYear = box.dataset.lastYear ? Number(box.dataset.lastYear) : null;
  for (const e of entries) {
    LOG.push(e);
    if (!logMatches(e)) continue;
    const y = Math.floor(e.term_index / 3);
    if (y !== lastYear) { html += `<div class="yearmark">${y}</div>`; lastYear = y; }
    html += entryHtml(e);
  }
  box.dataset.lastYear = lastYear ?? "";
  if (html) box.insertAdjacentHTML("beforeend", html);
  while (box.childElementCount > 4000) box.firstElementChild.remove();
  if (atBottom) box.scrollTop = box.scrollHeight;
}
function rerenderLog() {
  const box = $("#log");
  let html = "";
  let lastYear = null;
  const shown = LOG.filter(logMatches).slice(-3000);
  for (const e of shown) {
    const y = Math.floor(e.term_index / 3);
    if (y !== lastYear) { html += `<div class="yearmark">${y}</div>`; lastYear = y; }
    html += entryHtml(e);
  }
  box.innerHTML = html || `<div class="empty">Nothing matches.</div>`;
  box.dataset.lastYear = lastYear ?? "";
  box.scrollTop = box.scrollHeight;
}

// ---------------------------------------------------------------------------------------------
// Actions (clicks on [data-act])
// ---------------------------------------------------------------------------------------------
const ACT = {
  next: nextTerm,
  auto: autoAdvance,
  tab: (d) => { UI.tab = d.id; renderTabs(); renderTab(); $("#tab-body").scrollTop = 0; },
  sort: (d) => {
    const st = UI.tables[d.table];
    const col = Number(d.col);
    if (st.sort === col) { if (!st.asc) st.asc = true; else { st.sort = null; st.asc = false; } }
    else { st.sort = col; st.asc = false; }
    rerenderTable(d.table);
  },
  char: (d) => openCharacter(d.id),
  "log-person": (d) => {
    document.body.classList.remove("nolog");
    $("#log-filter").value = d.id;
    rerenderLog();
  },
  "close-drawer": () => { UI.drawer = null; $("#drawer-root").innerHTML = ""; },
  interact: async (d, el) => {
    if (d.id === "invite_collaborator") return command({ type: "invite_collaborator", character_id: UI.drawer }, false);
    const row = el.closest("[data-interaction]");
    const params = {};
    row.querySelectorAll("[data-param]").forEach((s) => { if (s.value) params[s.dataset.param] = s.value; });
    const ok = await command({ type: "queue_interaction", interaction_id: d.id, target_id: UI.drawer, params }, false);
    if (ok) toast("Planned for next term.");
  },
  "cancel-interaction": (d) => command({ type: "cancel_interaction", queue_id: d.id }, false),
  "choose-problem": (d) => command({ type: "choose_problem", problem_id: d.id }),
  "read-widely": () => command({ type: "choose_problem", problem_id: null }),
  rush: () => command({ type: "rush_publication" }),
  publish: (d) => command({ type: "publish_finding", finding_id: d.id }),
  "show-program": (d) => { UI.detail = { kind: "program", id: d.id }; renderTab(); },
  "show-paradigm": (d) => { UI.detail = { kind: "paradigm", id: d.id }; renderTab(); },
  stance: (d) => command({ type: "declare_stance", paradigm_id: d.id, stance: d.x }),
  attention: (d) => {
    const s = V.students.find((x) => x.id === d.id);
    if (!s) return;
    const w = Math.min(8, Math.max(0.125, s.advising_weight * Number(d.x)));
    return command({ type: "set_advising_weight", student_id: d.id, weight: w });
  },
  assign: (d) => assignProblem(d.id),
  invite: (d) => command({ type: "invite_collaborator", character_id: d.id }),
  "end-collab": (d) => command({ type: "end_collaboration", character_id: d.id }),
  "stop-replication": () => command({ type: "stop_replication" }),
  replicate: (d) => offerReplication(d.id),
  equipment: offerEquipment,
  petition: offerPetition,
  "come-home": () => command({ type: "come_home" }),
  circle: (d) => command({ type: "set_circle", circle_id: d.id || null }, false),
  style: (d) => command({ type: "set_advising_style", style_id: d.id }, false),
  fieldwork: async (d) => {
    const pr = V.problems[d.id];
    if (!pr) return;
    const opts = [{ id: "alone", label: "Go alone" }];
    if (V.students.length > 1) opts.push({ id: "all", label: `Take all ${V.students.length} of your students` });
    for (const s of V.students) opts.push({ id: s.id, label: `Take ${s.name}` });
    const c = await choose("Fieldwork", `Set out for ${pr.name}? ${pr.fieldwork}. You stay until the work is done or your money runs out, or until you choose to come home. While away you give no lectures (and earn no lecture fees), hold no offices and advise nobody at home; letters count for less. A professor needs leave: favor with the ministry, or it costs standing. Students who come along learn fast and grow close, and share the dangers.`, opts);
    if (c == null) return;
    const ids = c === "alone" ? [] : c === "all" ? V.students.map((s) => s.id) : [c];
    command({ type: "start_fieldwork", problem_id: pr.id, student_ids: ids });
  },
  resign: async (d) => {
    const j = V.offices.journals.find((x) => x.id === d.id);
    const c = await choose("Give up an editorship", `Give up the ${j.name}? The next best-placed colleague takes it.`, [{ id: "yes", label: `Give up the ${j.name}` }, { id: "no", label: "Keep it" }]);
    if (c === "yes") command({ type: "resign_editorship", journal_id: d.id });
  },
  retire: async () => {
    const c = await choose("Retire", "Retire as emeritus and hand on the work? You will choose an heir from your lineage to continue as.", [{ id: "yes", label: "Retire" }, { id: "no", label: "Not yet" }]);
    if (c === "yes") command({ type: "retire" });
  },
  "apply-alloc": async () => {
    const vals = allocationSliders();
    if (!Object.values(vals).some((x) => x > 0)) return toast("Put some time somewhere.", "error");
    if (await command({ type: "set_allocation", allocation: vals })) toast("Allocation applied.");
  },
  "reset-alloc": () => renderTab(),
  save: async () => { if (V) await saveTo("quick", true); },
  load: async () => {
    const s = await store.get("quick");
    if (!s) return toast("No save in this browser yet.", "error");
    const c = await choose("Load", `Load your save (${s.name}, ${s.date_label})? Anything since then is lost.`, [{ id: "yes", label: "Load it" }, { id: "no", label: "Keep playing" }]);
    if (c !== "yes") return;
    await loadText(s.text);
    toast(`Loaded ${s.date_label}.`);
  },
  "game-menu": (d, el) => gameMenu(el),
  "toggle-log": () => {
    document.body.classList.toggle("nolog");
    localStorage.setItem("dv-nolog", document.body.classList.contains("nolog") ? "1" : "");
    $("#btn-log").classList.toggle("active", !document.body.classList.contains("nolog"));
    if (V) renderTab();
  },
};

async function offerReplication(fid) {
  const f = V.findings[fid];
  const p = V.player;
  let current = "";
  if (p.replicating_finding_id) {
    const cur = V.findings[p.replicating_finding_id];
    if (cur) current = ` This replaces your replication of “${cur.problem_name}”.`;
  }
  const prompt = `Replicate ${f.author_names.join(", ")}’s “${f.problem_name}” (confidence ${pct(f.confidence)}, importance ≈ ${num(f.importance_estimate, 2)})? It takes 2–4 of your research-months before anything else. A failure to reproduce it will cost them confidence and cost you their friendship.${current}`;
  const c = await choose("Replicate", prompt, [{ id: "yes", label: "Replicate it" }, { id: "no", label: "Never mind" }]);
  if (c === "yes") command({ type: "start_replication", finding_id: fid });
}

async function offerEquipment() {
  const w = V.workshop;
  if (!w) return;
  const options = w.offers.map((o) => {
    const serves = o.program_names.join(", ");
    const label = o.next_cost == null
      ? `${o.name}: level ${o.level} of ${o.max_level} (serves ${serves})`
      : `${o.name}: level ${o.level} → ${o.level + 1} for ${Math.round(o.next_cost).toLocaleString("en")} marks (+${pct(o.per_level)} on ${serves}; upkeep ${Math.round(o.upkeep_per_level).toLocaleString("en")} a level a year)`;
    return { id: o.kind_id, label, enabled: o.locked_reason == null, locked_reason: o.locked_reason };
  });
  const insts = w.institutes.length ? ` Institutes here: ${w.institutes.join(", ")}.` : "";
  const prompt = `Apparatus at ${w.university_name}. It belongs to the university: it speeds research on the programs it serves, some questions can't be attempted without it, and it stays behind if you move. The university pays upkeep from its apparatus fund; unpaid apparatus decays.${insts} Buy the next level out of your own pocket?`;
  const c = await choose("Apparatus", prompt, options);
  if (c) command({ type: "buy_equipment", kind_id: c });
}

async function offerPetition() {
  const w = V.workshop;
  if (!w || w.petition_locked_reason) return;
  const prompt = `Petition the ministry for a ${w.institute_name} at ${w.university_name}? It costs ${w.petition_prestige.toFixed(0)} prestige whatever the answer. Your chance, given your Respectability, favor and influence and the state's generosity: about ${pct(w.petition_chance)}. An institute brings apparatus, a yearly budget toward its upkeep, and salaried assistant posts that keep your doctors in academia while they wait for a chair.`;
  const c = await choose("Petition for an institute", prompt, [{ id: "yes", label: "Petition the ministry" }, { id: "no", label: "Not now" }]);
  if (c === "yes") command({ type: "petition_institute" });
}

async function assignProblem(sid) {
  const s = V.students.find((x) => x.id === sid);
  const disc = V.characters[sid]?.discipline_id;
  const mine = V.player.current_problem_id;
  let open = Object.values(V.problems).filter((p) => !p.closed && p.id !== s.current_problem_id && p.id !== mine && !p.needs_equipment.length);
  open.sort((a, b) => (a.discipline_id !== disc) - (b.discipline_id !== disc) || b.importance_estimate - a.importance_estimate);
  open = open.slice(0, 20).sort((a, b) => a.program_name.localeCompare(b.program_name) || b.importance_estimate - a.importance_estimate);
  const options = [];
  if (mine && V.problems[mine] && !V.player.team.some((m) => m.id === sid))
    options.push({ id: mine, label: `▶ Your own problem, “${V.problems[mine].name}”: work as your hands. Their months add to yours (more so in experimental fields, and with Rigor); they share the credit you give them.` });
  for (const p of open) {
    const others = Object.entries(p.rumors).filter(([c]) => c !== sid).map(([c, f]) => `${lastName(chars()[c]?.name || c)} ${pct(f)}`).join(", ");
    options.push({ id: p.id, label: `${p.name} · ${p.program_name} · importance ≈ ${num(p.importance_estimate)}, difficulty ${num(p.difficulty)}${others ? ` · also on it: ${others}` : ""}` });
  }
  const c = await choose(`Set ${s.name} to work`, "On which problem?", options);
  if (c) command({ type: "assign_student_problem", student_id: sid, problem_id: c });
}

function gameMenu(anchor) {
  const old = document.querySelector(".menu");
  if (old) { old.remove(); return; }
  const r = anchor.getBoundingClientRect();
  const m = document.createElement("div");
  m.className = "menu";
  m.style.top = `${r.bottom + 4}px`;
  m.style.right = `${window.innerWidth - r.right}px`;
  m.innerHTML = `<button data-m="new">New game…</button><button data-m="download">Save to a file…</button><button data-m="upload">Load from a file…</button><button data-m="keys">Keyboard shortcuts</button><button data-m="fewer"${tip("At most this many choices reach you a term; the rest are settled by your temperament and listed in the chronicle.")}>Ask me less (now ${V ? V.prompt_cap : 3} a term)</button><button data-m="more">Ask me more</button><button data-m="theme">${document.documentElement.classList.contains("light") ? "Dark pages" : "Light pages"}</button>`;
  document.body.appendChild(m);
  const close = () => m.remove();
  setTimeout(() => document.addEventListener("click", close, { once: true }), 0);
  m.addEventListener("click", async (e) => {
    const k = e.target.dataset.m;
    if (k === "fewer" || k === "more") {
      const cap = Math.max(2, Math.min(5, (V ? V.prompt_cap : 3) + (k === "more" ? 1 : -1)));
      await command({ type: "set_prompt_cap", cap });
      toast(`At most ${cap} choices a term will be put to you.`);
    } else if (k === "theme") {
      const light = document.documentElement.classList.toggle("light");
      try { localStorage.setItem("dv-theme", light ? "light" : "dark"); } catch (_) {}
    } else if (k === "new") {
      const marks = JSON.parse(await call("bookmarks"));
      const b = await choose("New game", "Where do you start? (Later starts play the world up to their year first: the first time, that takes a minute or more.)",
        marks.map((x) => ({ id: x.id, label: `${x.year}, ${x.university}: ${x.name} (${x.discipline})` })));
      if (b == null) return;
      const seed = prompt("Seed (any number; the same seed gives the same game):", String(Math.floor(Math.random() * 100000)));
      if (seed != null && seed.trim() !== "" && !isNaN(Number(seed))) {
        if (marks.find((x) => x.id === b)?.prerun) toast("Playing the world up to the start…");
        await newGame(Number(seed), b);
      }
    } else if (k === "download") {
      const text = await call("save");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
      a.download = `doktorvater-${V.date_label.replace(/\s+/g, "-").toLowerCase()}.json`;
      a.click();
      URL.revokeObjectURL(a.href);
    } else if (k === "upload") {
      $("#file-input").click();
    } else if (k === "keys") {
      choose("Keyboard shortcuts", "N  next term\nA  auto-advance (A or Esc stops)\nS  save to this browser\nL  load the last save\nEsc  close a dialog or the side panel\n\nHover over almost anything for an explanation. Click a person's name to see what you know of them. Click a column header to sort.", [{ id: "ok", label: "OK" }]);
    }
  });
}

// ---------------------------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------------------------
document.addEventListener("click", async (e) => {
  const el = e.target.closest("[data-act]");
  if (!el || el.disabled || UI.modalOpen) return;
  const f = ACT[el.dataset.act];
  if (!f) return;
  try { await f(el.dataset, el); } catch (err) { toast(err.message, "error"); console.error(err); }
});
document.addEventListener("input", (e) => {
  const t = e.target;
  if (t.dataset.filter) { UI.tables[t.dataset.filter].filter = t.value; rerenderTable(t.dataset.filter); }
  if (t.dataset.alloc) updateAllocPct();
  if (t.id === "log-filter") rerenderLog();
});
$("#log-notable").addEventListener("change", rerenderLog);
$("#file-input").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  try { await loadText(await file.text()); toast(`Loaded ${file.name}.`); } catch (err) { toast(err.message, "error"); }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (UI.auto) { UI.auto = false; return; }
    if (UI.modalOpen && UI.modalCancel) { UI.modalCancel(); return; }
    if (UI.drawer) { ACT["close-drawer"](); return; }
    document.querySelector(".menu")?.remove();
    return;
  }
  if (UI.modalOpen || e.ctrlKey || e.metaKey || e.altKey) return;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName) && document.activeElement.type !== "range") return;
  const k = e.key.toLowerCase();
  if (k === "n") ACT.next();
  else if (k === "a") ACT.auto();
  else if (k === "s") ACT.save();
  else if (k === "l") ACT.load();
});

if (localStorage.getItem("dv-nolog")) document.body.classList.add("nolog");
$("#btn-log").classList.toggle("active", !document.body.classList.contains("nolog"));

// Tooltips: anything with data-tip.
const tipEl = $("#tooltip");
let tipTarget = null;
document.addEventListener("mouseover", (e) => {
  const t = e.target.closest("[data-tip]");
  if (t === tipTarget) return;
  tipTarget = t;
  if (!t || !t.dataset.tip) { tipEl.style.display = "none"; return; }
  tipEl.textContent = t.dataset.tip;
  tipEl.style.display = "block";
});
document.addEventListener("mousemove", (e) => {
  if (tipEl.style.display !== "block") return;
  const pad = 14;
  let x = e.clientX + pad, y = e.clientY + pad;
  const w = tipEl.offsetWidth, h = tipEl.offsetHeight;
  if (x + w > window.innerWidth - 8) x = e.clientX - w - pad;
  if (y + h > window.innerHeight - 8) y = e.clientY - h - pad;
  tipEl.style.left = `${x}px`;
  tipEl.style.top = `${y}px`;
});
document.addEventListener("mouseleave", () => (tipEl.style.display = "none"));

// ---------------------------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------------------------
async function bootStatus(m) {
  const st = $("#boot-status");
  if (m.status === "failed") {
    st.innerHTML = `<span class="red">Couldn't start the game: ${esc(m.error)}</span><br><span class="hint">The first visit needs an internet connection to fetch Python (about 10 MB). Run it with <code>uv run python -m doktorvater.web</code>, not by opening the file.</span>`;
    return;
  }
  if (m.status !== "ready") { st.textContent = m.status; return; }
  META = JSON.parse(await call("meta"));
  $("#boot-epigraph").innerHTML = epigraphHtml("title");
  st.textContent = "";
  const auto = await store.get("auto").catch(() => null);
  const quick = await store.get("quick").catch(() => null);
  const box = $("#boot-actions");
  const ago = (t) => new Date(t).toLocaleString();
  let h = "";
  if (auto) h += `<button class="primary" data-boot="auto">Continue: ${esc(auto.name)}, ${esc(auto.date_label)}<br><span class="hint" style="color:inherit;opacity:.8">autosaved ${esc(ago(auto.saved_at))}</span></button>`;
  if (quick) h += `<button data-boot="quick">Load your save: ${esc(quick.name)}, ${esc(quick.date_label)}</button>`;
  const marks = JSON.parse(await call("bookmarks"));
  h += `<div class="bookmarks">${marks.map((x, i) => `<label class="bookmark"${tip(x.description)}><input type="radio" name="bookmark" value="${esc(x.id)}" ${i ? "" : "checked"}>
      <b>${x.year}, ${esc(x.university)}</b> · ${esc(x.name)} <span class="hint">${esc(x.founder)}, ${esc(x.discipline)}${x.prerun ? " · the world is played up to " + x.year + " first" : ""}</span></label>`).join("")}</div>
    <div class="row"><button class="${auto ? "" : "primary"}" data-boot="new">New game</button> <label class="hint">seed <input type="number" id="boot-seed" value="${Math.floor(Math.random() * 100000)}"></label></div>
    <button data-boot="file">Load a save file…</button>`;
  box.innerHTML = h;
  box.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-boot]");
    if (!b) return;
    if (!b.matches("button")) return;
    box.querySelectorAll("button").forEach((x) => (x.disabled = true));
    st.textContent = "Starting…";
    try {
      if (b.dataset.boot === "auto") await loadText(auto.text);
      else if (b.dataset.boot === "quick") await loadText(quick.text);
      else if (b.dataset.boot === "new") {
        const mark = box.querySelector("input[name=bookmark]:checked")?.value || null;
        if (marks.find((x) => x.id === mark)?.prerun) st.textContent = "Playing the world up to the start (a minute or more the first time)…";
        await newGame(Number($("#boot-seed").value) || 1, mark);
      }
      else if (b.dataset.boot === "file") { $("#file-input").click(); box.querySelectorAll("button").forEach((x) => (x.disabled = false)); st.textContent = ""; return; }
      $("#boot").remove();
    } catch (err) {
      st.innerHTML = `<span class="red">${esc(err.message)}</span>`;
      box.querySelectorAll("button").forEach((x) => (x.disabled = false));
    }
  });
  // A file chosen from the boot screen: once loaded, the boot screen goes.
  $("#file-input").addEventListener("change", () => setTimeout(() => { if (V) $("#boot")?.remove(); }, 300));
}
