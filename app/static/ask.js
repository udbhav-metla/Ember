import { icon, paintIcons } from "./icons.js";
import { ago, api, esc, md, safeUrl } from "./util.js";

paintIcons();
const $ = (s) => document.querySelector(s);
const repo = location.pathname.replace(/^\/ask\//, "").replace(/\/$/, "");
let lastQuestion = "";

async function loadPublic() {
  const data = await api(`/api/public/${repo}`);
  document.title = `Ask the ${data.name} maintainers`;
  $("#ask-title").textContent = `Ask the ${data.name} maintainers`;
  $("#ask-sub").innerHTML = `Answers come only from replies the <a href="${esc(safeUrl(`https://github.com/${data.repo}`))}" rel="noopener">${esc(data.repo)}</a> maintainers already approved.`;
  $("#answered").innerHTML = data.answered.length
    ? data.answered.map((a) => `<li><details><summary><span>${esc(a.title)}</span><small>${ago(new Date(a.sent_at * 1000).toISOString())}</small></summary><div class="md">${md(a.final_text)}</div></details></li>`).join("")
    : '<li class="empty">Nothing answered here yet. Questions you send go straight to the maintainers.</li>';
}

function show(html, queued = false) {
  const r = $("#result");
  r.classList.toggle("queued", queued);
  r.innerHTML = html;
  r.hidden = false;
  r.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

async function ask(question, escalate = false) {
  const btn = $("#ask-btn");
  btn.disabled = true;
  btn.querySelector("span").textContent = escalate ? "Sending" : "Looking through past answers";
  btn.querySelector(".ico")?.classList.add("spin");
  try {
    const out = await api("/api/ask", { method: "POST", body: { project: repo, question, escalate } });
    if (out.answered) {
      const sources = out.sources.length
        ? `<details><summary>Built from ${out.sources.length} past ${out.sources.length === 1 ? "reply" : "replies"}</summary><ul>${out.sources.map((s) => `<li>${esc(s.text)}${s.when ? ` <small>(${esc(s.when)})</small>` : ""}</li>`).join("")}</ul></details>`
        : "";
      show(`<div class="result-head">${icon("idea")}<h2>From the maintainers' past answers</h2></div>
        <div class="md">${md(out.answer)}</div>${sources}
        <button class="btn" type="button" id="escalate">${icon("inbox")}Didn't help? Send it to the maintainers</button>`);
      $("#escalate").onclick = () => ask(lastQuestion, true);
    } else if (out.related) {
      show(`<div class="result-head">${icon("idea")}<h2>What the maintainers have said about this</h2></div>
        <p class="note">No single past answer covers it exactly, so here's everything related they've approved.</p>
        <ul class="related">${out.related.map((r) => `<li>${esc(r.text)}${r.when ? ` <small>(${esc(r.when)})</small>` : ""}</li>`).join("")}</ul>
        <button class="btn" type="button" id="escalate">${icon("inbox")}Still stuck? Send it to the maintainers</button>`);
      $("#escalate").onclick = () => ask(lastQuestion, true);
    } else if (out.off_topic) {
      show(`<div class="result-head">${icon("question")}<h2>That isn't about this project</h2></div>
        <p class="note">Ask something about using or building it, and Ember will check the maintainers' past answers.</p>`, true);
    } else {
      show(`<div class="result-head">${icon("inbox")}<h2>Sent to the maintainers' inbox</h2></div>
        <p class="note">${escalate ? "They'll see it with the rest of their open questions." : "Nothing they've answered covers this yet, so it went to them instead of guessing."} Ember never posts for them, so look for their reply where you usually ask.</p>`, true);
    }
  } catch (e) {
    show(`<div class="result-head">${icon("question")}<h2>That didn't go through</h2></div><p class="note">${esc(e.message)}</p>`, true);
  } finally {
    btn.disabled = false;
    btn.querySelector("span").textContent = "Ask";
    btn.querySelector(".ico")?.classList.remove("spin");
  }
}

$("#ask-form").addEventListener("submit", (e) => {
  e.preventDefault();
  lastQuestion = $("#q").value.trim();
  ask(lastQuestion);
});

loadPublic().catch((e) => show(`<div class="result-head">${icon("question")}<h2>This project isn't on Ember</h2></div><p class="note">${esc(e.message)}</p>`, true));

// a question handed over from the home page
const handed = sessionStorage.getItem("ember.ask");
if (handed) {
  sessionStorage.removeItem("ember.ask");
  $("#q").value = handed;
  lastQuestion = handed;
  ask(handed);
}
