// Band AI desktop: send the inbox digest to the maintainers' Band room.
import { api, esc } from "./util.js";
import { toast } from "./ui.js";

export async function openBand(project) {
  const dlg = document.querySelector("#panel-dialog");
  const q = `?project_repo=${encodeURIComponent(project)}`;
  dlg.innerHTML = '<div class="writing"><span class="spinner"></span> Checking Band</div>';
  dlg.showModal();
  let st;
  try { st = await api(`/api/band${q}`); }
  catch (e) { dlg.innerHTML = `<p>${esc(e.message)}</p>`; return; }
  const setup = st.ready ? "" : `
    <p class="band-setup">${esc(st.reason)}.${st.rooms.length ? " Your rooms:" : ""}</p>
    ${st.rooms.length ? `<ul class="band-rooms">${st.rooms.map((r) => `<li><code>${esc(r.id)}</code> ${esc(r.name)}</li>`).join("")}</ul>
      <p>Add <code>EMBER_BAND_ROOM=&lt;id&gt;</code> to <code>.env</code> and restart Ember.</p>` : ""}`;
  dlg.innerHTML = `
    <h2>Send to Band</h2>
    <p>Ember posts this digest to your team's Band room. Public questions it can't answer are posted there too.</p>
    <pre class="band-preview">${esc(st.preview)}</pre>
    ${setup}
    <div class="dialog-actions">
      <button class="btn quiet" type="button" data-close>Close</button>
      <button class="btn primary" type="button" id="band-send" ${st.ready ? "" : "disabled"}>Post digest</button>
    </div>`;
  dlg.querySelector("[data-close]").onclick = () => dlg.close();
  dlg.querySelector("#band-send").onclick = async (e) => {
    e.target.disabled = true;
    try { await api(`/api/band/digest${q}`, { method: "POST" }); toast("Posted to Band"); dlg.close(); }
    catch (err) { toast(err.message, "bad"); e.target.disabled = false; }
  };
}
