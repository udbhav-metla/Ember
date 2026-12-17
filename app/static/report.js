// Memory report: proof that the memory helps. A scripted run (memory vs none) and this maintainer's real answers.
import { api, esc } from "./util.js";
import { pct } from "./ui.js";

const W = 560, H = 220, P = { l: 40, r: 16, t: 12, b: 28 };

function chart(series, n) {
  const sx = (i) => P.l + (n > 1 ? i / (n - 1) : 0) * (W - P.l - P.r);
  const sy = (v) => P.t + (1 - v) * (H - P.t - P.b);
  const grid = [0, 0.25, 0.5, 0.75, 1].map((v) => `<line class="grid" x1="${P.l}" x2="${W - P.r}" y1="${sy(v)}" y2="${sy(v)}"/>
    <text class="axis" x="${P.l - 8}" y="${sy(v) + 4}" text-anchor="end">${v * 100}%</text>`).join("");
  const ticks = Array.from({ length: n }, (_, i) => `<text class="axis" x="${sx(i)}" y="${H - 8}" text-anchor="middle">${i + 1}</text>`).join("");
  const lines = series.map((s) => `<path class="line ${s.cls}" d="${s.values.map((v, i) => `${i ? "L" : "M"}${sx(i).toFixed(1)},${sy(v).toFixed(1)}`).join("")}"/>
    ${s.values.map((v, i) => `<circle class="dot ${s.cls}" cx="${sx(i)}" cy="${sy(v)}" r="4"><title>${s.name}, answer ${i + 1}: ${pct(v)} changed</title></circle>`).join("")}`).join("");
  return `<svg class="report-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(series.map((s) => `${s.name}: from ${pct(s.values[0])} to ${pct(s.values.at(-1))}`).join("; "))}">${grid}${ticks}${lines}</svg>`;
}

const avg = (a) => a.reduce((s, v) => s + v, 0) / (a.length || 1);

export async function openReport(project) {
  const dlg = document.querySelector("#panel-dialog");
  dlg.innerHTML = '<div class="writing"><span class="spinner"></span> Reading the memory report</div>';
  dlg.showModal();
  let data;
  try { data = await api(`/api/report?project_repo=${encodeURIComponent(project)}`); }
  catch (e) { dlg.innerHTML = `<p>${esc(e.message)}</p>`; return; }
  const parts = ['<h2>Memory report</h2>'];
  const d = data.demo;
  if (d && d.rounds.length > 1) {
    const mem = d.rounds.map((r) => r.with_memory), gen = d.rounds.map((r) => r.without_memory);
    const k = Math.min(3, Math.floor(mem.length / 2));
    parts.push(`<p>A scripted maintainer answered ${d.rounds.length} real questions with fixed habits (${esc(d.editor)}). After each answer Ember learned. The same questions were drafted with memory off for comparison.</p>
      <div class="legend"><span class="key mem">With memory</span><span class="key gen">Without memory</span></div>
      ${chart([{ name: "Without memory", cls: "gen", values: gen }, { name: "With memory", cls: "mem", values: mem }], mem.length)}
      <dl class="report-figs">
        <div><dt>With memory, first ${k}</dt><dd>${pct(avg(mem.slice(0, k)))}</dd></div>
        <div><dt>With memory, last ${k}</dt><dd>${pct(avg(mem.slice(-k)))}</dd></div>
        <div><dt>Without memory, last ${k}</dt><dd>${pct(avg(gen.slice(-k)))}</dd></div>
      </dl>`);
  } else {
    parts.push('<p>No scripted run yet. Run <code>scripts/learning_demo.py</code> to measure memory against no memory on the same questions.</p>');
  }
  const real = data.replies.map((r) => r.edit_ratio);
  parts.push(real.length > 1
    ? `<h3>Your own answers</h3>${chart([{ name: "Your edits", cls: "mem", values: real }], real.length)}`
    : `<h3>Your own answers</h3><p>${real.length ? `One answer so far, ${pct(real[0])} changed.` : "None yet."} The line appears after two.</p>`);
  parts.push('<div class="dialog-actions"><button class="btn" type="button" data-close>Close</button></div>');
  dlg.innerHTML = parts.join("");
  dlg.querySelector("[data-close]").onclick = () => dlg.close();
}
