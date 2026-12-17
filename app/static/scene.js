// The memory constellation: one point of light per Hindsight memory, around a glowing core.
// recall(n) lights up n points and draws threads to the core; learn() pulls a new spark into the shell.
import * as THREE from "three";

const AMBER = new THREE.Color("#f5b86b");
const GLACIER = new THREE.Color("#9ec5ff");
const DIM = new THREE.Color("#4a5c92");
const MAX_POINTS = 1600;
const DUST = 420;

export function createScene(canvas) {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  } catch {
    return { setCount() {}, recall() {}, learn() {}, focus() {} }; // no WebGL: the glass UI still works
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
  camera.position.set(0, 0, 11);
  const world = new THREE.Group();
  scene.add(world);

  // ---------- core: fresnel glass shell + warm inner glow ----------
  const coreUniforms = { uTime: { value: 0 }, uHeat: { value: 0 } };
  const core = new THREE.Mesh(
    new THREE.IcosahedronGeometry(1.15, 24),
    new THREE.ShaderMaterial({
      uniforms: coreUniforms,
      transparent: true,
      depthWrite: false,
      vertexShader: /* glsl */ `
        uniform float uTime; uniform float uHeat;
        varying vec3 vN; varying vec3 vView; varying float vWave;
        void main() {
          float w = sin(position.x * 3.1 + uTime * 0.9) * sin(position.y * 2.7 + uTime * 0.7) * sin(position.z * 3.3 + uTime * 0.8);
          vWave = w;
          vec3 p = position + normal * w * (0.05 + uHeat * 0.08);
          vec4 mv = modelViewMatrix * vec4(p, 1.0);
          vN = normalize(normalMatrix * normal);
          vView = normalize(-mv.xyz);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: /* glsl */ `
        uniform float uHeat; varying vec3 vN; varying vec3 vView; varying float vWave;
        void main() {
          float fres = pow(1.0 - max(dot(vN, vView), 0.0), 2.4);
          vec3 amber = vec3(0.96, 0.72, 0.42);
          vec3 glacier = vec3(0.62, 0.77, 1.0);
          vec3 inner = amber * (0.35 + 0.25 * vWave + uHeat * 0.6);
          vec3 col = mix(inner, glacier, fres * 0.85);
          float alpha = 0.28 + fres * 0.7 + uHeat * 0.2;
          gl_FragColor = vec4(col, alpha);
        }`,
    })
  );
  world.add(core);
  const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(), color: AMBER, transparent: true, opacity: 0.55, depthWrite: false, blending: THREE.AdditiveBlending }));
  halo.scale.set(5.2, 5.2, 1);
  world.add(halo);

  // ---------- memory points ----------
  const positions = new Float32Array((MAX_POINTS + DUST) * 3);
  const colors = new Float32Array((MAX_POINTS + DUST) * 3);
  const sizes = new Float32Array(MAX_POINTS + DUST);
  const heat = new Float32Array(MAX_POINTS + DUST);
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < MAX_POINTS; i++) {
    // fibonacci shell with jitter so it reads as a constellation, not a grid
    const y = 1 - (i / (MAX_POINTS - 1)) * 2;
    const r = Math.sqrt(1 - y * y);
    const t = golden * i;
    const radius = 2.4 + Math.random() * 1.3;
    positions.set([Math.cos(t) * r * radius, y * radius, Math.sin(t) * r * radius], i * 3);
  }
  for (let i = MAX_POINTS; i < MAX_POINTS + DUST; i++) {
    const v = new THREE.Vector3().randomDirection().multiplyScalar(4.5 + Math.random() * 6);
    positions.set([v.x, v.y, v.z], i * 3);
  }
  const order = shuffle([...Array(MAX_POINTS).keys()]); // which shell slot each new memory fills
  const rank = new Int32Array(MAX_POINTS);
  order.forEach((slot, k) => { rank[slot] = k; });
  const tint = Float32Array.from({ length: MAX_POINTS + DUST }, () => Math.random()); // fixed per point, so repaints don't flicker
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  geo.setAttribute("aSize", new THREE.BufferAttribute(sizes, 1));
  geo.setAttribute("aHeat", new THREE.BufferAttribute(heat, 1));
  const pointsMat = new THREE.ShaderMaterial({
    uniforms: { uPixel: { value: renderer.getPixelRatio() }, uTime: { value: 0 } },
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexColors: true,
    vertexShader: /* glsl */ `
      attribute float aSize; attribute float aHeat; uniform float uPixel; uniform float uTime;
      varying vec3 vColor; varying float vHeat;
      void main() {
        vColor = color; vHeat = aHeat;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        float twinkle = 0.85 + 0.15 * sin(uTime * 1.7 + position.x * 9.0 + position.y * 7.0);
        gl_PointSize = aSize * (1.0 + aHeat * 2.2) * twinkle * uPixel * (26.0 / -mv.z);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */ `
      varying vec3 vColor; varying float vHeat;
      void main() {
        float d = length(gl_PointCoord - 0.5);
        float a = smoothstep(0.5, 0.0, d);
        a = pow(a, 1.3);
        vec3 col = mix(vColor, vec3(1.0, 0.78, 0.48), vHeat);
        gl_FragColor = vec4(col, a * (0.75 + vHeat * 0.25)); // additive blending applies alpha once
      }`,
  });
  const points = new THREE.Points(geo, pointsMat);
  world.add(points);

  // ---------- recall threads ----------
  const threadGeo = new THREE.BufferGeometry();
  const threadPos = new Float32Array(24 * 6);
  threadGeo.setAttribute("position", new THREE.BufferAttribute(threadPos, 3));
  threadGeo.setDrawRange(0, 0);
  const threadMat = new THREE.LineBasicMaterial({ color: AMBER, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
  const threads = new THREE.LineSegments(threadGeo, threadMat);
  world.add(threads);

  let count = 0;
  function paint() {
    for (let i = 0; i < MAX_POINTS + DUST; i++) {
      const isMemory = i < MAX_POINTS && rank[i] < count;
      const c = isMemory ? GLACIER.clone().lerp(AMBER, 0.35 + tint[i] * 0.6) : DIM;
      colors.set([c.r, c.g, c.b], i * 3);
      sizes[i] = i >= MAX_POINTS ? 0.8 + tint[i] * 0.9 : isMemory ? 3.6 + tint[i] * 3 : 0.9;
    }
    geo.attributes.color.needsUpdate = true;
    geo.attributes.aSize.needsUpdate = true;
  }
  paint();

  // ---------- interaction ----------
  const target = { x: 0, y: 0 };
  let dragging = false, last = null, spinY = 0, spinX = 0, vel = 0;
  addEventListener("pointermove", (e) => {
    target.x = (e.clientX / innerWidth - 0.5) * 0.5;
    target.y = (e.clientY / innerHeight - 0.5) * 0.35;
    if (dragging && last) {
      vel = (e.clientX - last.x) * 0.005;
      spinY += vel;
      spinX = THREE.MathUtils.clamp(spinX + (e.clientY - last.y) * 0.004, -0.8, 0.8);
      last = { x: e.clientX, y: e.clientY };
    }
  });
  canvas.addEventListener("pointerdown", (e) => { dragging = true; last = { x: e.clientX, y: e.clientY }; });
  addEventListener("pointerup", () => { dragging = false; last = null; });

  function resize() {
    const w = innerWidth, h = innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    // sit behind the reading pane on wide screens, centred on narrow ones
    // the lamp hangs upper-right of the reply pane, leaving the lower-left calm for text
    world.position.x = w > 760 ? 2.7 : 0;
    world.position.y = w > 760 ? 1.7 : 1.2;
    camera.position.z = w < 760 ? 14 : 11;
  }
  addEventListener("resize", resize);
  resize();

  const clock = new THREE.Clock();
  let threadLife = 0, coreHeat = 0, running = true;
  document.addEventListener("visibilitychange", () => { running = !document.hidden; if (running) loop(); });

  function loop() {
    if (!running) return;
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;
    if (!reduced) {
      if (!dragging) { vel *= 0.95; spinY += vel + dt * 0.05; }
      world.rotation.y += (spinY + target.x - world.rotation.y) * 0.06;
      world.rotation.x += (spinX + target.y - world.rotation.x) * 0.06;
      coreUniforms.uTime.value = t;
      pointsMat.uniforms.uTime.value = t;
    }
    let hot = false;
    for (let i = 0; i < MAX_POINTS; i++) {
      if (heat[i] > 0.001) { heat[i] *= 0.985; hot = true; } else heat[i] = 0;
    }
    if (hot) geo.attributes.aHeat.needsUpdate = true;
    threadLife = Math.max(0, threadLife - dt * 0.35);
    threadMat.opacity = threadLife * 0.6;
    coreHeat += ((threadLife > 0 ? 1 : 0) - coreHeat) * 0.04;
    coreUniforms.uHeat.value = coreHeat;
    halo.material.opacity = 0.45 + coreHeat * 0.4 + Math.sin(t * 1.2) * 0.04;
    renderer.render(scene, camera);
    requestAnimationFrame(loop);
  }
  loop();

  return {
    setCount(n) {
      const next = Math.min(n, MAX_POINTS);
      if (next !== count) { count = next; paint(); }
    },
    // light up n memories and draw threads from them to the core
    recall(n) {
      const lit = Math.max(1, Math.min(n, 24, count || 1));
      const pool = order.slice(0, Math.max(count, lit));
      shuffle(pool);
      for (let k = 0; k < lit; k++) {
        const i = pool[k];
        heat[i] = 1;
        threadPos.set([positions[i * 3], positions[i * 3 + 1], positions[i * 3 + 2], 0, 0, 0], k * 6);
      }
      threadGeo.attributes.position.needsUpdate = true;
      threadGeo.setDrawRange(0, lit * 2);
      threadLife = 1;
      geo.attributes.aHeat.needsUpdate = true;
    },
    // a new memory arrives: flare the newest slots
    learn(added = 2) {
      count = Math.min(count + added, MAX_POINTS);
      paint();
      for (let k = Math.max(0, count - added); k < count; k++) heat[order[k]] = 1;
      geo.attributes.aHeat.needsUpdate = true;
      coreHeat = 1;
    },
  };
}

function shuffle(a) {
  for (let i = a.length - 1; i > 0; i--) { const j = (Math.random() * (i + 1)) | 0; [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

function glowTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grad.addColorStop(0, "rgba(255,255,255,0.9)");
  grad.addColorStop(0.25, "rgba(255,255,255,0.35)");
  grad.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}
