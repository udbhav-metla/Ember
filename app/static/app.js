import { createScene } from "./scene.js";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const scene = createScene($("#scene"));
const shell = $(".shell");

const state = { items: [], status: "new", source: "all", selected: null, detail: null, memory: null, memTab: "voice", polling: null, drafted: false };

const ICONS = {
  github: '<svg viewBox="0 0 16 16"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>',
  youtube: '<svg viewBox="0 0 16 16"><path d="M15.67 4.15a2 2 0 00-1.41-1.42C13.02 2.4 8 2.4 8 2.4s-5.02 0-6.26.33A2 2 0 00.33 4.15 21 21 0 000 8a21 21 0 00.33 3.85 2 2 0 001.41 1.42C2.98 13.6 8 13.6 8 13.6s5.02 0 6.26-.33a2 2 0 001.41-1.42A21 21 0 0016 8a21 21 0 00-.33-3.85zM6.4 10.4V5.6L10.56 8 6.4 10.4z"/></svg>',
  forum: '<svg viewBox="0 0 16 16"><path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z" stroke-linejoin="round"/></svg>',
};
const SOURCE_NAME = { github: "GitHub issue", youtube: "YouTube comment", forum: "Forum thread" };

// ---------- helpers ----------
async function api(path, opts = {}) {
  const res = await fetch(path, {
    ...opts,
    headers: { "Content-Type": "application/json" },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail?.[0]?.msg || data.detail || `Request failed (${res.status})`);
  return data;
}

function toast(text, kind = "good", action) {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.append(text);
  if (action) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = action.label;
    b.onclick = () => { action.run(); el.remove(); };
    el.append(b);
  }
  $("#toasts").append(el);
  setTimeout(() => el.remove(), action ? 8000 : kind === "bad" ? 6500 : 3500);
}

const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "#");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const pct = (x) => `${Math.round(x * 100)}%`;

function ago(iso) {
  const t = Date.parse(iso);
  if (!t) return "";
  const s = (Date.now() - t) / 1000;
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  if (s < 86400 * 30) return `${Math.round(s / 86400)}d ago`;
  return new Date(t).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

// Small, safe markdown: escape first, then add code, emphasis, links and lists.
function md(src) {
  const blocks = [];
  const text = esc(src || "").replace(/```[\w-]*\n?([\s\S]*?)```/g, (_, code) => {
    blocks.push(`<pre><code>${code.replace(/\n$/, "")}</code></pre>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  const inline = (s) => s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  const out = [];
  let list = null;
  for (const line of text.split("\n")) {
    const m = line.match(/^\s*(?:[-*•]|(\d+)\.)\s+(.*)$/);
    if (m) {
      const type = m[1] ? "ol" : "ul";
      if (list !== type) { if (list) out.push(`</${list}>`); out.push(`<${type}>`); list = type; }
      out.push(`<li>${inline(m[2])}</li>`);
      continue;
    }
    if (list) { out.push(`</${list}>`); list = null; }
    const h = line.match(/^#{1,6}\s+(.*)$/);
    if (h) out.push(`<h4>${inline(h[1])}</h4>`);
    else if (/^\u0000\d+\u0000$/.test(line.trim())) out.push(line.trim());
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  if (list) out.push(`</${list}>`);
  return out.join("").replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[i]);
}

// Word-level share of the draft that changed, the same measure the server stores.
function changed(a, b) {
  const x = a.trim().split(/\s+/).filter(Boolean), y = b.trim().split(/\s+/).filter(Boolean);
  if (!x.length && !y.length) return 0;
  if (x.length * y.length > 400000) return null;
  let prev = new Array(y.length + 1).fill(0);
  for (let i = 1; i <= x.length; i++) {
    const cur = [0];
    for (let j = 1; j <= y.length; j++) cur[j] = x[i - 1] === y[j - 1] ? prev[j - 1] + 1 : Math.max(prev[j], cur[j - 1]);
    prev = cur;
  }
  return 1 - (2 * prev[y.length]) / (x.length + y.length);
}

// ---------- guide: the three steps a first-time tester follows ----------
function renderGuide() {
  const m = state.memory;
  const done = {
    teach: (m?.total ?? 0) > 0,
    draft: state.drafted || (m?.replies.length ?? 0) > 0,
    answer: (m?.replies.length ?? 0) > 0,
  };
  let next = null;
  $$(".steps li").forEach((li) => {
    const d = done[li.dataset.step];
    li.classList.toggle("is-done", d);
    li.classList.toggle("is-next", !d && !next && (next = li));
  });
  const faq = $("#faq-btn");
  if (done.teach && !faq.disabled) { faq.textContent = "Imported"; faq.classList.add("done"); faq.disabled = true; }
  if (done.answer) {
    $("#guide-title").textContent = "Ember is learning your voice";
    $(".lede").textContent = "Pick another question. Each draft should need fewer changes than the last";
  }
}

// ---------- inbox ----------
function visibleItems() {
  return state.items.filter((i) => i.status === state.status && (state.source === "all" || i.source === state.source));
}

function renderList() {
  const list = $("#item-list");
  const items = visibleItems();
  const count = (s) => state.items.filter((i) => i.status === s).length || "";
  $("#n-new").textContent = count("new");
  $("#n-answered").textContent = count("answered");
  if (!state.items.length) { list.innerHTML = '<li class="skeleton"></li>'.repeat(6); return; }
  if (!items.length) {
    const msg = { new: "Nothing open. Refresh to fetch new questions", answered: "Questions you answer land here", skipped: "Nothing skipped" }[state.status];
    list.innerHTML = `<li class="list-empty">${msg}</li>`;
    return;
  }
  list.innerHTML = items.map((i) => `
    <li class="item" role="option" tabindex="-1" data-id="${esc(i.id)}" aria-selected="${i.id === state.selected}">
      <span class="src ${i.source}" title="${SOURCE_NAME[i.source]}">${ICONS[i.source]}</span>
      <div>
        <div class="item-title">${esc(i.title)}</div>
        <div class="item-meta"><span>${esc(i.author)}</span><span>${ago(i.created_at)}</span></div>
      </div>
    </li>`).join("");
}

async function loadInbox() {
  const data = await api("/api/inbox");
  state.items = data.items;
  $("#repo-link").textContent = data.repo;
  $("#repo-link").href = `https://github.com/${data.repo}`;
  renderList();
  return data.items.length;
}

$("#item-list").addEventListener("click", (e) => {
  const li = e.target.closest(".item");
  if (li) select(li.dataset.id);
});
$$(".segmented button").forEach((b) => b.addEventListener("click", () => {
  state.status = b.dataset.status;
  $$(".segmented button").forEach((x) => x.setAttribute("aria-pressed", x === b));
  renderList();
}));
$("#source").addEventListener("change", (e) => { state.source = e.target.value; renderList(); });

// ---------- question + draft ----------
async function select(id) {
  state.selected = id;
  renderList();
  showPanel("work");
  $("#guide").hidden = true;
  const q = $("#question");
  q.hidden = false;
  q.innerHTML = '<div class="writing"><span class="spinner"></span> Opening</div>';
  try {
    state.detail = await api(`/api/items/${encodeURIComponent(id)}`);
    if (state.selected === id) renderQuestion();
  } catch (e) {
    q.innerHTML = `<p class="writing">${esc(e.message)}</p>`;
  }
}

function renderQuestion() {
  const { item, draft, generic, reply } = state.detail;
  const where = item.source === "youtube" ? ` on "${esc(item.meta.video || "")}"` : item.source === "forum" ? ` on ${esc(item.meta.site || "")}` : "";
  $("#question").innerHTML = `
    <div class="q-meta">
      <span>${SOURCE_NAME[item.source]}${where} by <b>${esc(item.author)}</b>, ${ago(item.created_at)}</span>
      <a href="${esc(safeUrl(item.url))}" target="_blank" rel="noopener">Open original</a>
    </div>
    <h2>${esc(item.title)}</h2>
    <div class="q-body md" id="q-body">${md(item.body || "No description")}</div>
    <button class="linkish" id="q-more" type="button" hidden>Show full question</button>
    <section class="draft-zone" id="draft-zone"></section>`;
  const body = $("#q-body");
  if (body.scrollHeight > 170) {
    $("#q-more").hidden = false;
    $("#q-more").onclick = () => { body.classList.toggle("open"); $("#q-more").textContent = body.classList.contains("open") ? "Show less" : "Show full question"; };
  } else body.classList.add("open");
  if (reply) return renderAnswered(reply);
  renderDraftZone(draft, generic);
}

function renderDraftZone(draft, generic) {
  const zone = $("#draft-zone");
  const skipLabel = state.detail.item.status === "skipped" ? "Move back" : "Skip";
  if (!draft) {
    zone.innerHTML = `
      <div class="editor-actions">
        <button class="btn primary" id="draft-btn" type="button">Draft reply</button>
        <button class="btn quiet" id="skip-btn" type="button">${skipLabel}</button>
      </div>`;
    $("#draft-btn").onclick = () => makeDraft();
    $("#skip-btn").onclick = skipCurrent;
    return;
  }
  const used = draft.recalled.filter((f) => f.used).length;
  zone.innerHTML = `
    ${draft.note ? `<p class="note"><span class="dot" aria-hidden="true"></span><span>${esc(draft.note)}</span></p>` : ""}
    <label class="sr-only" for="editor">Reply draft</label>
    <textarea class="editor" id="editor" spellcheck="true">${esc(draft.text)}</textarea>
    <div class="editor-actions">
      <span class="edit-meter" id="edit-meter">Edit anything that doesn't sound like you</span>
      <span class="spacer"></span>
      <button class="btn quiet" id="skip-btn" type="button">${skipLabel}</button>
      <button class="btn" id="copy-btn" type="button">Copy</button>
      <button class="btn primary" id="answer-btn" type="button">Mark as answered</button>
    </div>
    <div class="more">
      <button class="linkish" id="compare-btn" type="button">Compare without memory</button>
      <button class="linkish" id="redraft-btn" type="button">Draft again</button>
    </div>
    <div id="compare-slot"></div>
    ${draft.recalled.length ? `
    <details class="recalled">
      <summary>Used ${used} of ${draft.recalled.length} recalled memories</summary>
      ${draft.recalled.map((f) => `<div class="fact ${f.used ? "used" : ""}"><span class="dot" aria-hidden="true"></span><div>${esc(f.text)}<small>${f.used ? "Used" : "Recalled"}${f.when ? `, ${esc(f.when)}` : ""}</small></div></div>`).join("")}
    </details>` : ""}`;

  const editor = $("#editor");
  const grow = () => { editor.style.height = "auto"; editor.style.height = `${Math.min(editor.scrollHeight + 4, 600)}px`; };
  grow();
  editor.addEventListener("input", () => {
    grow();
    const c = changed(draft.text, editor.value);
    $("#edit-meter").textContent = c === null ? "Long reply: scored when you mark it answered"
      : c < 0.005 ? "Edit anything that doesn't sound like you" : `${pct(c)} changed`;
  });
  $("#redraft-btn").onclick = () => makeDraft();
  $("#compare-btn").onclick = () => compare(generic);
  $("#copy-btn").onclick = async () => {
    try { await navigator.clipboard.writeText(editor.value); toast("Copied. Paste it into the original thread"); }
    catch { editor.select(); toast("Press Ctrl+C to copy the selected reply", "bad"); }
  };
  $("#answer-btn").onclick = answerCurrent;
  $("#skip-btn").onclick = skipCurrent;
}

async function makeDraft() {
  const id = state.selected;
  $("#draft-zone").innerHTML = '<div class="writing"><span class="spinner"></span> Recalling what you taught it and writing in your voice</div>';
  scene.recall(8);
  try {
    const d = await api(`/api/items/${encodeURIComponent(id)}/draft`, { method: "POST", body: { memory: true } });
    if (state.selected !== id) return;
    state.detail.draft = d;
    state.drafted = true;
    renderGuide();
    if (d.recalled.length) scene.recall(d.recalled.length);
    renderDraftZone(d, state.detail.generic);
    $("#editor")?.focus();
  } catch (e) {
    toast(e.message, "bad");
    renderDraftZone(state.detail.draft, state.detail.generic);
  }
}

async function compare(generic) {
  const slot = $("#compare-slot");
  if (slot.innerHTML) { slot.innerHTML = ""; $("#compare-btn").textContent = "Compare without memory"; return; }
  slot.innerHTML = '<div class="writing"><span class="spinner"></span> Writing the same reply with memory off</div>';
  try {
    if (!generic) {
      generic = await api(`/api/items/${encodeURIComponent(state.selected)}/draft`, { method: "POST", body: { memory: false } });
      state.detail.generic = generic;
    }
    slot.innerHTML = `
      <div class="compare">
        <div><h4>Without memory</h4><div class="md">${md(generic.text)}</div></div>
        <div class="with"><h4>With Ember's memory</h4><div class="md">${md(state.detail.draft.text)}</div></div>
      </div>`;
    $("#compare-btn").textContent = "Hide comparison";
    slot.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
  } catch (e) {
    slot.innerHTML = "";
    toast(e.message, "bad");
  }
}

async function answerCurrent() {
  const editor = $("#editor");
  if (!editor || !state.detail?.draft) return;
  const final = editor.value.trim();
  if (!final) return toast("The reply is empty", "bad");
  const btn = $("#answer-btn");
  btn.disabled = true;
  try {
    const id = state.selected;
    const out = await api(`/api/items/${encodeURIComponent(id)}/answer`, { method: "POST", body: { draft: state.detail.draft.text, final } });
    toast(`Answered with ${pct(out.edit_ratio)} changed. Ember is learning from it`, "good", { label: "See what it learned", run: () => setMemory(true) });
    scene.learn(2);
    const it = state.items.find((i) => i.id === id);
    if (it) it.status = "answered";
    startLearningPoll();
    nextQuestion(id);
  } catch (e) {
    btn.disabled = false;
    toast(e.message, "bad");
  }
}

function renderAnswered(reply) {
  $("#draft-zone").innerHTML = `
    <div class="draft-head"><h3>Your answer</h3></div>
    <div class="sent md">${md(reply.final_text)}</div>
    <div class="sent-stats"><span><b>${pct(reply.edit_ratio)}</b> of the draft changed</span><span>${ago(new Date(reply.sent_at * 1000).toISOString())}</span></div>
    <p class="lesson"><span class="dot" aria-hidden="true"></span><span>${reply.lesson ? esc(reply.lesson) : "Still learning from this edit"}</span></p>`;
}

async function skipCurrent() {
  const id = state.selected;
  const it = state.items.find((i) => i.id === id);
  const restoring = it?.status === "skipped";
  try {
    await api(`/api/items/${encodeURIComponent(id)}/${restoring ? "restore" : "skip"}`, { method: "POST" });
    if (it) it.status = restoring ? "new" : "skipped";
    toast(restoring ? "Moved back to Open" : "Skipped");
    nextQuestion(id);
  } catch (e) { toast(e.message, "bad"); }
}

function nextQuestion(fromId) {
  const list = state.items.filter((i) => state.source === "all" || i.source === state.source);
  const idx = list.findIndex((i) => i.id === fromId);
  const next = list.slice(idx + 1).concat(list.slice(0, idx)).find((i) => i.status === state.status);
  if (next) select(next.id);
  else { state.selected = null; renderList(); $("#question").hidden = true; $("#guide").hidden = false; }
}

// ---------- memory drawer ----------
function setMemory(open) {
  if (innerWidth <= 760) return showPanel(open ? "memory" : "work");
  shell.classList.toggle("show-memory", open);
  $("#memory-btn").setAttribute("aria-expanded", open);
  if (open) $("#memory-close").focus();
}
$("#memory-btn").addEventListener("click", () => setMemory(!shell.classList.contains("show-memory")));
$("#memory-close").addEventListener("click", () => { setMemory(false); $("#memory-btn").focus(); });

async function loadMemory() {
  try {
    state.memory = await api("/api/memory");
  } catch {
    $("#memory-count").textContent = "Memory offline";
    return;
  }
  const m = state.memory;
  $("#memory-count").textContent = m.enabled ? `${m.total.toLocaleString()} memories` : "Memory off";
  $("#memory-btn").classList.toggle("learning", m.learning > 0);
  $("#learning").hidden = !m.learning;
  scene.setCount(m.total);
  renderCurve(m.replies);
  renderMemTab();
  renderGuide();
  if (state.detail?.reply && !state.detail.reply.lesson) {
    const r = m.replies.find((x) => x.item_id === state.detail.item.id);
    if (r?.lesson) { state.detail.reply.lesson = r.lesson; renderAnswered(state.detail.reply); }
  }
  return m;
}

function startLearningPoll() {
  clearInterval(state.polling);
  let ticks = 0;
  state.polling = setInterval(async () => {
    const before = state.memory?.total ?? 0;
    const m = await loadMemory();
    if (m && m.total > before) scene.learn(0);
    if (++ticks > 40 || (m && !m.learning && ticks > 3)) clearInterval(state.polling);
  }, 4000);
}

function renderCurve(replies) {
  const svg = $("#curve");
  const W = 320, H = 110, P = { l: 30, r: 8, t: 8, b: 20 };
  const pts = replies.map((r, i) => ({ x: i, y: r.edit_ratio }));
  const grid = [0, 0.5, 1].map((v) => {
    const y = P.t + (1 - v) * (H - P.t - P.b);
    return `<line class="grid" x1="${P.l}" x2="${W - P.r}" y1="${y}" y2="${y}"/><text class="axis" x="${P.l - 6}" y="${y + 3}" text-anchor="end">${v * 100}%</text>`;
  }).join("");
  if (pts.length < 2) {
    svg.innerHTML = grid;
    $("#curve-summary").textContent = pts.length ? `First answer: ${pct(pts[0].y)} changed. Answer another to see the trend` : "Answer a few questions to see this fall";
    return;
  }
  const sx = (i) => P.l + (i / (pts.length - 1)) * (W - P.l - P.r);
  const sy = (v) => P.t + (1 - v) * (H - P.t - P.b);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`).join("");
  svg.innerHTML = `${grid}<path class="line" d="${line}"/>
    ${pts.map((p, i) => `<circle class="dot" cx="${sx(p.x)}" cy="${sy(p.y)}" r="3.5"><title>Answer ${i + 1}: ${pct(p.y)} changed</title></circle>`).join("")}
    <text class="axis" x="${P.l}" y="${H - 4}">First</text><text class="axis" x="${W - P.r}" y="${H - 4}" text-anchor="end">Latest</text>`;
  const k = Math.min(3, Math.floor(pts.length / 2));
  const avg = (a) => a.reduce((s, p) => s + p.y, 0) / a.length;
  const first = avg(pts.slice(0, k)), latest = avg(pts.slice(-k));
  $("#curve-summary").textContent = latest < first ? `Down from ${pct(first)} to ${pct(latest)}` : `About ${pct(latest)} over your last ${k} answers`;
}

function renderMemTab() {
  const m = state.memory, view = $("#mem-view");
  if (!m) return;
  if (state.memTab === "recent") {
    view.innerHTML = m.recent.length
      ? m.recent.map((f) => `<div class="mem-item">${esc(f.text)}<small>${esc(f.context || f.type || "")}${f.when ? `, ${esc(f.when)}` : ""}</small></div>`).join("")
      : '<p class="hint">Nothing yet</p>';
    return;
  }
  const model = m[state.memTab];
  const learned = model.content && !/no (relevant )?information (is )?available/i.test(model.content);
  const empty = state.memTab === "voice"
    ? "Answer two or three questions, editing the drafts the way you really write. Your style rules show up here"
    : "Import the FAQ or answer a question to start this list";
  view.innerHTML = learned ? `<div class="md">${md(model.content)}</div>` : `<p class="hint">${empty}</p>`;
}

$$(".tabs button").forEach((b) => b.addEventListener("click", () => {
  state.memTab = b.id.replace("tab-", "");
  $$(".tabs button").forEach((x) => x.setAttribute("aria-selected", x === b));
  renderMemTab();
}));

// ---------- actions ----------
$("#sync-btn").addEventListener("click", async () => {
  const btn = $("#sync-btn");
  btn.disabled = true; btn.classList.add("spin");
  try {
    const out = await api("/api/sync", { method: "POST" });
    await loadInbox();
    const failed = Object.entries(out.sources).filter(([, v]) => !v.ok).map(([k]) => k);
    toast(out.added ? `${out.added} new questions` : "No new questions");
    if (failed.length) toast(`Couldn't reach ${failed.join(" and ")}`, "bad");
  } catch (e) { toast(e.message, "bad"); }
  btn.disabled = false; btn.classList.remove("spin");
});

$("#faq-btn").addEventListener("click", async () => {
  const btn = $("#faq-btn");
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Importing';
  try {
    const out = await api("/api/import-faq", { method: "POST" });
    toast(`Imported ${out.imported} FAQ answers`);
    scene.learn(Math.min(out.imported, 30));
    await loadMemory();
    startLearningPoll();
  } catch (err) {
    toast(err.message, "bad");
    btn.disabled = false; btn.textContent = "Import FAQ";
  }
});

const dialog = $("#teach-dialog");
$("#teach-btn").addEventListener("click", () => { dialog.showModal(); $("#teach-text").focus(); });
$("#teach-form").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "save") return;
  e.preventDefault();
  const btn = $("#teach-save");
  btn.disabled = true;
  try {
    await api("/api/teach", { method: "POST", body: { text: $("#teach-text").value.trim() } });
    $("#teach-text").value = "";
    dialog.close();
    toast("Saved to memory");
    scene.learn(1);
    startLearningPoll();
  } catch (err) { toast(err.message, "bad"); }
  btn.disabled = false;
});

// ---------- phones ----------
function showPanel(name) {
  if (innerWidth > 760) return;
  shell.dataset.panel = name;
  $$(".mobile-tabs button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.panel === name));
}
$$(".mobile-tabs button").forEach((b) => b.addEventListener("click", () => showPanel(b.dataset.panel)));

// ---------- keyboard: J/K move, D drafts, Ctrl+Enter answers, Esc closes memory ----------
addEventListener("keydown", (e) => {
  if (e.key === "Escape" && shell.classList.contains("show-memory")) { setMemory(false); return; }
  const typing = /TEXTAREA|INPUT|SELECT/.test(document.activeElement?.tagName);
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && $("#editor")) { e.preventDefault(); answerCurrent(); return; }
  if (typing || dialog.open || e.ctrlKey || e.metaKey || e.altKey) return;
  const items = visibleItems();
  const idx = items.findIndex((i) => i.id === state.selected);
  const move = (n) => { if (n) { e.preventDefault(); select(n.id); $(`.item[data-id="${CSS.escape(n.id)}"]`)?.scrollIntoView({ block: "nearest" }); } };
  if (e.key === "j" || e.key === "ArrowDown") move(items[Math.min(idx + 1, items.length - 1)]);
  if (e.key === "k" || e.key === "ArrowUp") move(items[Math.max(idx - 1, 0)]);
  if (e.key === "d" && $("#draft-btn")) makeDraft();
});

// ---------- boot ----------
renderList();
loadMemory();
(async function boot() {
  try {
    for (let i = 0; i < 15 && !(await loadInbox()); i++) await new Promise((r) => setTimeout(r, 2000)); // first run fetches in the background
  } catch (e) { toast(`Couldn't load the inbox: ${e.message}`, "bad"); }
})();
setInterval(loadMemory, 60000);
