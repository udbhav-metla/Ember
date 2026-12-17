import { paintIcons } from "./icons.js";
import { ICONS, SOURCE_NAME, changed, pct, toast } from "./ui.js";
import { openReport } from "./report.js";
import { openBand } from "./band-ui.js";
import { api, ago, esc, md, safeUrl } from "./util.js";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
paintIcons();
// memory feedback: the drawn ember in the top bar flares when memory is used or grows
const flare = () => { const b = $("#memory-btn"); b.classList.remove("flare"); void b.offsetWidth; b.classList.add("flare"); };
const scene = { setCount() {}, recall: flare, learn: flare };
const shell = $(".shell");

const state = { clusters: [], project: localStorage.getItem("ember.project") || "", projects: [], items: [], status: "new", source: "all", selected: null, detail: null, memory: null, memTab: "voice", polling: null, drafted: false };

// every maintainer API call is scoped to the project being viewed
const q = (path) => `${path}${path.includes("?") ? "&" : "?"}project_repo=${encodeURIComponent(state.project)}`;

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

const clusterOf = (id) => state.clusters.find((c) => c.items.includes(id));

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
        ${i.status === "new" && clusterOf(i.id) ? `<span class="repeat" title="Asked by ${clusterOf(i.id).items.length} people">Asked ${clusterOf(i.id).items.length} times</span>` : ""}
        <div class="item-meta"><span>${esc(i.author)}</span><span>${ago(i.created_at)}</span></div>
      </div>
    </li>`).join("");
}

async function loadInbox() {
  const data = await api(q("/api/inbox"));
  state.items = data.items;
  $("#public-link").href = `/ask/${data.repo}`;
  api(q("/api/clusters")).then((c) => { state.clusters = c.clusters; renderList(); }).catch(() => {});
  renderList();
  return data.items.length;
}

async function loadProjects() {
  const data = await api("/api/projects");
  state.projects = data.projects;
  if (!data.projects.some((p) => p.repo === state.project)) state.project = data.default;
  $("#project").innerHTML = data.projects.map((p) => `<option value="${esc(p.repo)}">${esc(p.repo)}</option>`).join("")
    + '<option value="__add">Add a project</option>';
  $("#project").value = state.project;
}

async function switchProject(repo) {
  state.project = repo;
  localStorage.setItem("ember.project", repo);
  $("#project").value = repo;
  state.items = []; state.selected = null; state.detail = null; state.drafted = false; state.memory = null;
  $("#question").hidden = true; $("#guide").hidden = false;
  const faq = $("#faq-btn");
  faq.disabled = false; faq.classList.remove("done"); faq.textContent = "Import docs";
  renderList();
  await loadMemory();
  for (let i = 0; i < 20 && !(await loadInbox()); i++) await new Promise((r) => setTimeout(r, 2500)); // new projects fetch in the background
}

$("#project").addEventListener("change", (e) => {
  if (e.target.value === "__add") { e.target.value = state.project; $("#project-dialog").showModal(); $("#project-repo").focus(); return; }
  switchProject(e.target.value);
});
$("#project-form").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "save") return;
  e.preventDefault();
  const btn = $("#project-save");
  btn.disabled = true;
  try {
    const p = await api("/api/projects", { method: "POST", body: { repo: $("#project-repo").value.trim() } });
    $("#project-dialog").close();
    $("#project-repo").value = "";
    await loadProjects();
    toast(`Added ${p.repo}. Fetching its questions`);
    switchProject(p.repo);
  } catch (err) { toast(err.message, "bad"); }
  btn.disabled = false;
});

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
      ${item.url ? `<a href="${esc(safeUrl(item.url))}" target="_blank" rel="noopener">Open original</a>` : ""}
    </div>
    <h2>${esc(item.title)}</h2>
    ${item.status === "new" && clusterOf(item.id) ? `<p class="note repeat-note"><i data-icon="people"></i><span>${clusterOf(item.id).items.length - 1} other open question${clusterOf(item.id).items.length > 2 ? "s ask" : " asks"} the same thing. Answer this one and Ember opens ${clusterOf(item.id).items.length > 2 ? "them" : "it"} next, drafted from your answer</span></p>` : ""}
    <div class="q-body md" id="q-body">${md(item.body || "No description")}</div>
    <button class="linkish" id="q-more" type="button" hidden>Show full question</button>
    <section class="draft-zone" id="draft-zone"></section>`;
  paintIcons($("#question"));
  const body = $("#q-body");
  if (body.scrollHeight > 170) {
    $("#q-more").hidden = false;
    $("#q-more").onclick = () => { body.classList.toggle("open"); $("#q-more").textContent = body.classList.contains("open") ? "Show less" : "Show full question"; };
  } else body.classList.add("open");
  if (reply) return renderAnswered(reply);
  renderDraftZone(draft, generic);
}

function checkList(checks) {
  if (!checks.length) return "";
  const bad = checks.filter((c) => !c.ok);
  return `<details class="checks" ${bad.length ? "open" : ""}>
    <summary>${bad.length === 1 ? "1 command or link isn't in your past answers or docs. Check it before sending" : bad.length ? `${bad.length} commands or links aren't in your past answers or docs. Check them before sending` : checks.length === 1 ? "The command or link comes from your past answers or docs" : `All ${checks.length} commands and links come from your past answers or docs`}</summary>
    <ul>${checks.map((c) => `<li class="${c.ok ? "ok" : "unverified"}"><span>${c.ok ? "Found" : c.asker ? "Only in the question" : "Not found"}</span><code>${esc(c.text)}</code></li>`).join("")}</ul>
  </details>`;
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
    ${checkList(draft.checks || [])}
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
  // a repeat of the question just answered comes first, drafted straight away from the fresh answer
  const twin = clusterOf(fromId)?.items.find((id) => id !== fromId && state.items.find((i) => i.id === id)?.status === "new");
  if (twin) { select(twin).then(() => { if (state.selected === twin && !state.detail?.draft) makeDraft(); }); return; }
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
    state.memory = await api(q("/api/memory"));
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
    const out = await api(q("/api/sync"), { method: "POST" });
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
    const out = await api(q("/api/import-docs"), { method: "POST" });
    toast(out.imported ? `Imported ${out.imported} sections of the docs` : "No FAQ or README found for this project");
    scene.learn(Math.min(out.imported, 30));
    await loadMemory();
    startLearningPoll();
  } catch (err) {
    toast(err.message, "bad");
    btn.disabled = false; btn.textContent = "Import docs";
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
    await api(q("/api/teach"), { method: "POST", body: { text: $("#teach-text").value.trim() } });
    $("#teach-text").value = "";
    dialog.close();
    toast("Saved to memory");
    scene.learn(1);
    startLearningPoll();
  } catch (err) { toast(err.message, "bad"); }
  btn.disabled = false;
});

$("#band-btn").addEventListener("click", () => openBand(state.project));
$("#report-btn").addEventListener("click", () => openReport(state.project));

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
  if (typing || dialog.open || $("#project-dialog").open || e.ctrlKey || e.metaKey || e.altKey) return;
  const items = visibleItems();
  const idx = items.findIndex((i) => i.id === state.selected);
  const move = (n) => { if (n) { e.preventDefault(); select(n.id); $(`.item[data-id="${CSS.escape(n.id)}"]`)?.scrollIntoView({ block: "nearest" }); } };
  if (e.key === "j" || e.key === "ArrowDown") move(items[Math.min(idx + 1, items.length - 1)]);
  if (e.key === "k" || e.key === "ArrowUp") move(items[Math.max(idx - 1, 0)]);
  if (e.key === "d" && $("#draft-btn")) makeDraft();
});

// ---------- boot ----------
renderList();
(async function boot() {
  try {
    await loadProjects();
    await switchProject(state.project);
  } catch (e) { toast(`Couldn't load the inbox: ${e.message}`, "bad"); }
})();
setInterval(loadMemory, 60000);
