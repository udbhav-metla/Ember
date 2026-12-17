import { paintIcons } from "./icons.js";
import { api, esc } from "./util.js";

paintIcons();

// ---------- try it: hand the question to the public Ask page ----------
const repoSel = document.querySelector("#try-repo");
api("/api/projects").then(({ projects, default: def }) => {
  repoSel.innerHTML = projects.map((p) => `<option value="${esc(p.repo)}">${esc(p.repo)}</option>`).join("");
  repoSel.value = def;
}).catch(() => { repoSel.innerHTML = '<option value="ollama/ollama">ollama/ollama</option>'; });

document.querySelector("#try-form").addEventListener("submit", (e) => {
  e.preventDefault();
  // the question travels in session storage, never in the URL
  sessionStorage.setItem("ember.ask", document.querySelector("#try-q").value.trim());
  location.href = `/ask/${repoSel.value}`;
});

// ---------- the walkthrough: line-drawn 3D, scrubbed by scroll ----------
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
import("three").then((THREE) => walkthrough(THREE)).catch(() => {}); // no WebGL or offline: the words still tell it

function walkthrough(THREE) {
  const canvas = document.querySelector("#walk");
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true }); } catch { return; }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 120);

  const INK = new THREE.Color("#f3f6fb"), EMBER = new THREE.Color("#f0a15c");
  const inks = [];

  // A stroke that "boils" like hand animation: vertices re-jitter a few times a second, drawn twice with different seeds.
  function inkMaterial(color, seed) {
    const m = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false,
      uniforms: { uColor: { value: color }, uOpacity: { value: 1 }, uStep: { value: 0 }, uSeed: { value: seed }, uAmp: { value: 0.028 } },
      vertexShader: `uniform float uStep, uSeed, uAmp;
        float h(vec3 p) { return fract(sin(dot(p, vec3(12.9898, 78.233, 37.719)) + uSeed * 7.13 + uStep * 3.71) * 43758.5453); }
        void main() {
          vec3 p = position + (vec3(h(position), h(position + 1.3), h(position + 2.7)) - 0.5) * uAmp;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
        }`,
      fragmentShader: `uniform vec3 uColor; uniform float uOpacity; void main() { gl_FragColor = vec4(uColor, uOpacity); }`,
    });
    inks.push(m);
    return m;
  }
  function sketch(geometry, color = INK) {
    const g = new THREE.Group();
    const mats = [inkMaterial(color, Math.random() * 10), inkMaterial(color, Math.random() * 10 + 20)];
    mats.forEach((m) => g.add(new THREE.LineSegments(geometry, m)));
    g.userData.fade = (o) => { mats.forEach((m) => { m.uniforms.uOpacity.value = o; }); g.visible = o > 0.01; };
    return g;
  }
  const edges = (geo) => new THREE.EdgesGeometry(geo);
  const segs = (pts) => new THREE.BufferGeometry().setFromPoints(pts.map((p) => new THREE.Vector3(...p)));
  function ring(r, n = 18, y = 0) {
    const out = [];
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2, b = ((i + 1) / n) * Math.PI * 2;
      out.push([Math.cos(a) * r, y + Math.sin(a) * r, 0], [Math.cos(b) * r, y + Math.sin(b) * r, 0]);
    }
    return out;
  }
  const person = (s = 1) => segs([
    ...ring(0.18 * s, 14, 1.55 * s),
    [0, 1.37 * s, 0], [0, 0.75 * s, 0], [0, 1.2 * s, 0], [-0.32 * s, 0.9 * s, 0], [0, 1.2 * s, 0], [0.32 * s, 0.9 * s, 0],
    [0, 0.75 * s, 0], [-0.22 * s, 0, 0], [0, 0.75 * s, 0], [0.22 * s, 0, 0],
  ]);

  // the desk and the one maintainer behind it
  const world = new THREE.Group();
  scene.add(world);
  const desk = new THREE.Group();
  const top = sketch(edges(new THREE.BoxGeometry(3.2, 0.12, 1.5))); top.position.y = 1;
  desk.add(top);
  for (const [x, z] of [[-1.45, -0.6], [1.45, -0.6], [-1.45, 0.6], [1.45, 0.6]]) {
    const leg = sketch(edges(new THREE.BoxGeometry(0.08, 1, 0.08))); leg.position.set(x, 0.5, z); desk.add(leg);
  }
  const laptop = sketch(segs([[-0.45, 0, 0.3], [0.45, 0, 0.3], [0.45, 0, 0.3], [0.45, 0, -0.25], [0.45, 0, -0.25], [-0.45, 0, -0.25], [-0.45, 0, -0.25], [-0.45, 0, 0.3],
    [-0.45, 0, -0.25], [-0.45, 0.55, -0.4], [-0.45, 0.55, -0.4], [0.45, 0.55, -0.4], [0.45, 0.55, -0.4], [0.45, 0, -0.25]]));
  laptop.position.set(0.5, 1.07, 0.1);
  desk.add(laptop);
  const maintainer = sketch(person(1.15)); maintainer.position.set(0.5, 0, -1.2);
  desk.add(maintainer);
  world.add(desk);

  // the ember: a sketched gem with a soft glow that grows as answers feed it
  const EMBER_AT = new THREE.Vector3(-0.9, 2.7, 0);
  const ember = sketch(edges(new THREE.IcosahedronGeometry(0.42, 1)), EMBER);
  ember.position.copy(EMBER_AT);
  world.add(ember);
  const glowTex = (() => {
    const c = document.createElement("canvas"); c.width = c.height = 128;
    const x = c.getContext("2d"); const g = x.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, "rgba(240,161,92,0.9)"); g.addColorStop(0.35, "rgba(240,161,92,0.3)"); g.addColorStop(1, "rgba(240,161,92,0)");
    x.fillStyle = g; x.fillRect(0, 0, 128, 128);
    return new THREE.CanvasTexture(c);
  })();
  const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
  glow.position.copy(EMBER_AT);
  world.add(glow);

  // question cards: an outline, a question mark and three lines of someone's text
  const cardGeo = segs([
    [-0.26, -0.18, 0], [0.26, -0.18, 0], [0.26, -0.18, 0], [0.26, 0.18, 0], [0.26, 0.18, 0], [-0.26, 0.18, 0], [-0.26, 0.18, 0], [-0.26, -0.18, 0],
    [-0.2, 0.1, 0], [0.12, 0.1, 0], [-0.2, 0.02, 0], [0.18, 0.02, 0], [-0.2, -0.06, 0], [0.04, -0.06, 0],
  ]);
  const answeredGeo = segs([
    [-0.26, -0.18, 0], [0.26, -0.18, 0], [0.26, -0.18, 0], [0.26, 0.18, 0], [0.26, 0.18, 0], [-0.26, 0.18, 0], [-0.26, 0.18, 0], [-0.26, -0.18, 0],
    [-0.12, 0, 0], [-0.03, -0.1, 0], [-0.03, -0.1, 0], [0.16, 0.12, 0],
  ]);
  const rand = (a, b) => a + Math.random() * (b - a);
  const N = 54, VISITORS = 10;
  const visitorAt = [...Array(VISITORS)].map((_, v) => {
    const a = -Math.PI * 0.95 + (v / (VISITORS - 1)) * Math.PI * 0.9;
    return new THREE.Vector3(Math.cos(a) * 6.5, 0, Math.sin(a) * 6.5 + 1);
  });
  const visitors = visitorAt.map((p) => { const f = sketch(person(0.9)); f.position.copy(p); f.lookAt(0, 0, 0); world.add(f); return f; });

  const cards = [...Array(N)].map((_, i) => {
    const g = sketch(cardGeo);
    world.add(g);
    const a = rand(0, Math.PI * 2), r = rand(6, 11);
    const scatter = new THREE.Vector3(Math.cos(a) * r, rand(0.5, 7), Math.sin(a) * r - 2);
    const stack = i % 4, level = Math.floor(i / 4);
    return {
      g, scatter,
      pile: new THREE.Vector3(-1.2 + stack * 0.42 + rand(-0.05, 0.05), 1.08 + level * 0.022, rand(-0.35, 0.45)),
      drift: new THREE.Vector3(scatter.x * 1.3, rand(7, 11), scatter.z * 1.3 - 3),
      inEmber: EMBER_AT.clone().add(new THREE.Vector3(rand(-0.1, 0.1), rand(-0.1, 0.1), rand(-0.1, 0.1))),
      spin: new THREE.Quaternion().setFromEuler(new THREE.Euler(rand(-1, 1), rand(-1.5, 1.5), rand(-0.6, 0.6))),
      pileTwist: new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, 0, rand(-0.5, 0.5))),
      phase: i / N, visitor: visitorAt[i % VISITORS],
    };
  });

  // chapter 4: one fresh question gets a draft; threads show what memory it used
  const draft = sketch(answeredGeo, EMBER);
  world.add(draft);
  const threadGeo = new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(new Float32Array(8 * 6), 3));
  const threads = new THREE.LineSegments(threadGeo, inkMaterial(EMBER, 3));
  world.add(threads);

  // camera stops, one per chapter: hero, flood, repeat, memory, drafts, public
  const SHOTS = [
    [[0, 4.5, 13], [0, 2.2, 0]], [[4, 4.2, 7.5], [-0.2, 1.4, 0]], [[-3, 5.5, 10], [0, 4.5, -1]],
    [[0.5, 3.4, 6], [-0.6, 2.4, 0]], [[3.5, 3.2, 5.8], [-0.2, 1.9, 0]], [[0, 10, 15], [0, 1.2, 0]],
  ].map(([p, t]) => [new THREE.Vector3(...p), new THREE.Vector3(...t)]);
  const LAST = SHOTS.length - 1;
  const emberHeat = [0.12, 0.12, 0.12, 1, 1, 1];
  const cardFade = [0.4, 1, 0.22, 0, 0, 1];

  const markers = [document.querySelector(".hero"), ...document.querySelectorAll(".chapter")];
  const trySection = document.querySelector("#try");
  function progress() {
    const mid = innerHeight / 2;
    const centers = markers.map((el) => { const r = el.getBoundingClientRect(); return r.top + r.height / 2; });
    if (mid <= centers[0]) return 0;
    for (let k = 0; k < centers.length - 1; k++) {
      if (mid < centers[k + 1]) return k + (mid - centers[k]) / (centers[k + 1] - centers[k]);
    }
    return LAST;
  }

  function resize() {
    const w = innerWidth, h = innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // wide: the drawing sits right of the words; narrow: above them
    if (w > 960) camera.setViewOffset(w, h, -w * 0.2, 0, w, h); else { camera.setViewOffset(w, h, 0, h * 0.3, w, h); }
    camera.fov = w > 960 ? 38 : 50;
    camera.updateProjectionMatrix();
  }
  addEventListener("resize", resize);
  resize();

  const smooth = (x) => x * x * (3 - 2 * x);
  const v = new THREE.Vector3(), q = new THREE.Quaternion(), look = new THREE.Vector3();
  const lerpStates = (a, b, f, out) => out.copy(a).lerp(b, f);
  let shown = 0;
  const clock = new THREE.Clock();

  function frame() {
    if (document.hidden) { requestAnimationFrame(frame); return; }
    const t = clock.getElapsedTime();
    const target = progress();
    shown += (target - shown) * (reduce ? 1 : 0.08); // ease toward the scroll position
    const a = Math.min(Math.floor(shown), LAST), b = Math.min(a + 1, LAST);
    let f = smooth(Math.min(Math.max(shown - a, 0), 1));
    if (reduce) f = f < 0.5 ? 0 : 1;
    const w = (k) => (a === k ? 1 - f : 0) + (b === k ? f : 0); // how present chapter k is

    for (const m of inks) m.uniforms.uStep.value = reduce ? 0 : Math.floor(t * 8);

    lerpStates(SHOTS[a][0], SHOTS[b][0], f, camera.position);
    camera.lookAt(lerpStates(SHOTS[a][1], SHOTS[b][1], f, look));

    const heat = emberHeat[a] + (emberHeat[b] - emberHeat[a]) * f;
    const pulse = reduce ? 1 : 1 + Math.sin(t * 2.2) * 0.06;
    glow.scale.setScalar((0.9 + heat * 1.5) * pulse);
    glow.material.opacity = 0.25 + heat * 0.6;
    ember.scale.setScalar(0.7 + heat * 0.5);
    ember.rotation.y = reduce ? 0 : t * 0.4;

    for (const c of cards) {
      const pos = (k) => {
        switch (k) {
          case 0: return v.copy(c.scatter).add(new THREE.Vector3(0, reduce ? 0 : Math.sin(t * 0.6 + c.phase * 20) * 0.15, 0));
          case 1: return v.copy(c.pile);
          case 2: return v.copy(c.drift);
          case 5: { // visitors' questions travel to the ember and come back answered; one in five needs the maintainer
            const u = reduce ? 0.5 : (t * 0.12 + c.phase * 3) % 1;
            const there = c.phase < 0.2 ? new THREE.Vector3(0.5, 1.3, 0.1) : EMBER_AT;
            return v.copy(c.visitor).setY(1.2).lerp(there, u < 0.5 ? u * 2 : 2 - u * 2);
          }
          default: return v.copy(c.inEmber);
        }
      };
      const pa = pos(a).clone(), pb = pos(b).clone();
      c.g.position.copy(pa.lerp(pb, f));
      c.g.position.y += Math.sin(f * Math.PI) * (a !== b ? 0.9 : 0); // cards arc as they fly
      q.copy(a === 1 ? c.pileTwist : c.spin).slerp(b === 1 ? c.pileTwist : c.spin, f);
      c.g.quaternion.copy(q);
      c.g.userData.fade(cardFade[a] + (cardFade[b] - cardFade[a]) * f);
    }

    // the drafted reply flies from the ember to the laptop, threads trailing back to memory
    const d = w(4);
    const u = reduce ? 0.6 : (t * 0.22) % 1;
    draft.position.copy(EMBER_AT).lerp(new THREE.Vector3(0.5, 1.6, 0.25), u);
    draft.lookAt(camera.position);
    draft.userData.fade(d);
    const arr = threadGeo.attributes.position.array;
    for (let k = 0; k < 8; k++) {
      const ang = (k / 8) * Math.PI * 2;
      arr.set([EMBER_AT.x + Math.cos(ang) * 0.4, EMBER_AT.y + Math.sin(ang) * 0.4, EMBER_AT.z, draft.position.x, draft.position.y, draft.position.z], k * 6);
    }
    threadGeo.attributes.position.needsUpdate = true;
    threads.material.uniforms.uOpacity.value = d * 0.55;

    const vis = w(5);
    visitors.forEach((fig) => fig.userData.fade(vis));
    maintainer.userData.fade(1 - vis * 0.3);

    // the drawing steps back once the visitor reaches the form
    const tryTop = trySection.getBoundingClientRect().top;
    canvas.style.opacity = String(1 - 0.85 * Math.min(Math.max((innerHeight - tryTop) / (innerHeight * 0.6), 0), 1));

    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  frame();
}
