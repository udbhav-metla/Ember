// Shared UI helpers for the maintainer app.
const $ = (s, el = document) => el.querySelector(s);

export const ICONS = {
  github: '<svg viewBox="0 0 16 16"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>',
  youtube: '<svg viewBox="0 0 16 16"><path d="M15.67 4.15a2 2 0 00-1.41-1.42C13.02 2.4 8 2.4 8 2.4s-5.02 0-6.26.33A2 2 0 00.33 4.15 21 21 0 000 8a21 21 0 00.33 3.85 2 2 0 001.41 1.42C2.98 13.6 8 13.6 8 13.6s5.02 0 6.26-.33a2 2 0 001.41-1.42A21 21 0 0016 8a21 21 0 00-.33-3.85zM6.4 10.4V5.6L10.56 8 6.4 10.4z"/></svg>',
  forum: '<svg viewBox="0 0 16 16"><path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z" stroke-linejoin="round"/></svg>',
  ask: '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M6.2 6.3a1.9 1.9 0 113 1.5c-.7.4-1.2.8-1.2 1.6" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/><circle cx="8" cy="11.6" r=".8"/></svg>',
};
export const SOURCE_NAME = { github: "GitHub issue", youtube: "YouTube comment", forum: "Forum thread", ask: "Public page question" };

export function toast(text, kind = "good", action) {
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

export const pct = (x) => `${Math.round(x * 100)}%`;

// Word-level share of the draft that changed, the same measure the server stores.
export function changed(a, b) {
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
