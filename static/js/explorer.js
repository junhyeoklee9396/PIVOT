import * as THREE from 'three';
import { OrbitControls } from './OrbitControls.js';
import { GLTFLoader } from './GLTFLoader.js';
import { OBJECTS, METHODS, KEYS, densityColor } from './objects.js';

const VERSION = new URL(import.meta.url).search;   // set in index.html by tools/stamp.py

// Plays precomputed Drake rollouts in three panes: true densities, PIVOT, and the chosen baseline.
const $ = id => document.getElementById(id);
const stage = $('stage');
const paneEls = [...stage.querySelectorAll('.pane')];
const slider = $('value');
const HOLD = 1.3;                          // seconds to rest on the last frame before looping

let data = null, obj = 0, value = OBJECTS[0].start, time = 0, visible = false, last = 0;
let playing = !matchMedia('(prefers-reduced-motion:reduce)').matches;
const shown = [0, 1, 2];                   // index into METHODS for each pane
let panes = [];

let renderer, controls;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 10);
try {
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
} catch (e) {
  stage.classList.add('nogl');
}
if (renderer) {
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setScissorTest(true);
  stage.style.position = 'relative';
  renderer.domElement.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';   // never let the canvas size its own container
  stage.prepend(renderer.domElement);
  scene.add(new THREE.AmbientLight(0xffffff, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.4);
  sun.position.set(0.5, 1.2, 0.9);
  scene.add(sun);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.enablePan = false;
  controls.enableZoom = false;             // keep the page scrollable over the viewer
  renderer.domElement.style.touchAction = 'pan-y';
  controls.maxPolarAngle = Math.PI / 2 - 0.02;
  controls.addEventListener('change', draw);
  const ro = new ResizeObserver(() => frame(false));
  ro.observe(stage);
}

const runOf = (method, v = value) => data.runs.find(r => r.object === OBJECTS[obj].key && r.method === KEYS[method] && r.value === v);
const valuesOf = () => data.runs.filter(r => r.object === OBJECTS[obj].key && r.method === 'gt').map(r => r.value);

function frame(reset) {
  if (!renderer) return;
  const w = paneEls[0].clientWidth, h = paneEls[0].clientHeight, o = OBJECTS[obj];
  if (!w || !h) return;
  renderer.setSize(stage.clientWidth, stage.clientHeight, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  const target = new THREE.Vector3(...o.target);
  const half = THREE.MathUtils.degToRad(camera.fov / 2);
  const dist = o.fit / Math.sin(Math.min(half, Math.atan(Math.tan(half) * camera.aspect)));
  const dir = reset ? new THREE.Vector3(...o.view) : camera.position.clone().sub(controls.target);
  if (dir.lengthSq() < 1e-8) dir.set(...o.view);
  controls.target.copy(target);
  camera.position.copy(target).addScaledVector(dir.normalize(), dist);
  controls.update();
  draw();
}

function slabMesh(size) {
  const geo = new THREE.BoxGeometry(...size);
  const mesh = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ color: 0xe9e2d6 }));
  mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: 0xb9ad98 })));
  return mesh;
}

// Each part mesh is fetched once and shared by the three panes.
const loader = new GLTFLoader(), cache = {};
const shape = url => cache[url] ??= loader.loadAsync(url + VERSION).then(g => {
  let geo;
  g.scene.traverse(n => { if (n.isMesh) geo = n.geometry; });
  geo.computeVertexNormals();
  return geo;
});

function buildPane() {
  const o = OBJECTS[obj];
  const root = new THREE.Group();
  root.rotation.x = -Math.PI / 2;           // the simulation is z up
  scene.add(root);
  const floor = new THREE.Group();
  const slab = slabMesh(o.slab.size);
  slab.position.set(...o.slab.pos);
  floor.add(slab);
  root.add(floor);
  const body = new THREE.Group();
  root.add(body);
  const mats = o.parts.map(p => {
    const mat = new THREE.MeshLambertMaterial({ side: THREE.DoubleSide, flatShading: !!o.boxes });
    shape(p.glb).then(geo => {
      const mesh = new THREE.Mesh(geo, mat);
      if (o.boxes) mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: 0x09134f })));
      body.add(mesh);
      draw();
    });
    return mat;
  });
  const push = new THREE.Mesh(new THREE.SphereGeometry(0.012, 20, 14), new THREE.MeshLambertMaterial({ color: 0xb3261e }));
  root.add(push);
  return { root, floor, body, mats, push };
}

function build() {
  const o = OBJECTS[obj], vals = valuesOf();
  panes.forEach(p => {
    scene.remove(p.root);
    p.root.traverse(n => n.material?.dispose());
  });
  panes = paneEls.map(buildPane);
  value = o.start;
  slider.max = vals.length - 1;
  slider.value = vals.indexOf(value);
  $('condName').textContent = o.condition;
  $('friction').textContent = data.mu[o.key].toFixed(2);
  paint();
  frame(true);
}

function paint() {
  const o = OBJECTS[obj];
  const text = o.condition + ' ' + value + o.unit;
  $('condValue').textContent = value + o.unit;
  slider.setAttribute('aria-valuetext', text);
  const truth = runOf(0).outcome;
  panes.forEach((pane, k) => {
    const m = shown[k], run = runOf(m), el = paneEls[k];
    const first = valuesOf().find(v => runOf(m, v).outcome === o.event);
    const out = el.querySelector('.outcome');
    out.textContent = o.says[run.outcome];
    out.classList.toggle('differs', run.outcome !== truth);
    el.querySelector('.limit').textContent = first === undefined ? o.never : o.limit(first + o.unit);
    el.querySelector('ul').innerHTML = o.parts.map(p => {
      const e = p.err[m];
      return `<li><i style="background:${densityColor(p.rho[m])}"></i>${p.name} ${p.rho[m].toFixed(3)}${e === null ? '' : ` <span>${e.toFixed(1)}% error</span>`}</li>`;
    }).join('');
    pane.mats.forEach((mat, i) => mat.color.set(densityColor(o.parts[i].rho[m])));
    pane.floor.rotation.y = o.key === 'lamp' ? THREE.MathUtils.degToRad(value) : 0;
    pane.push.visible = !!run.push;
    pane.run = run;
  });
  $('baseName').textContent = METHODS[shown[2]];
  $('viewNote').textContent = METHODS[shown[2]] === 'PhysX-Omni' ? 'PhysX-Omni generates its own geometry; here its densities are put on the same shapes.'
    : METHODS[shown[2]] === 'Water' ? 'Water gives every part 1.0 g/cm³, the setting the paper uses before PIVOT.' : '';
  time = playing ? 0 : 99;
  pose();
}

const qa = new THREE.Quaternion(), qb = new THREE.Quaternion();
function pose() {
  const N = 8;
  panes.forEach(p => {
    const f = p.run.frames, n = f.length / N;
    const t = Math.min(time * data.fps, n - 1), i = Math.min(Math.floor(t), n - 2), u = t - i;
    const at = (k, c) => f[k * N + c] / 1e4, mix = c => at(i, c) + (at(i + 1, c) - at(i, c)) * u;
    p.body.position.set(mix(0), mix(1), mix(2));
    qa.set(at(i, 4), at(i, 5), at(i, 6), at(i, 3)).normalize();
    qb.set(at(i + 1, 4), at(i + 1, 5), at(i + 1, 6), at(i + 1, 3)).normalize();
    p.body.quaternion.copy(qa).slerp(qb, u);
    if (p.run.push) {
      p.push.position.set(...p.run.push);
      p.push.position[OBJECTS[obj].key === 'laptop' ? 'x' : 'y'] += mix(7);
    }
  });
  draw();
}

function draw() {
  if (!renderer || !panes.length) return;
  const H = stage.clientHeight;
  panes.forEach((pane, k) => {
    const el = paneEls[k], w = el.clientWidth, h = el.clientHeight, x = el.offsetLeft + el.clientLeft, y = H - el.offsetTop - el.clientTop - h;
    panes.forEach(o => { o.root.visible = o === pane; });
    renderer.setViewport(x, y, w, h);
    renderer.setScissor(x, y, w, h);
    renderer.render(scene, camera);
  });
}

function tick(now) {
  if (!visible || !playing) { last = 0; return; }
  if (last) time += Math.min(0.1, (now - last) / 1000);
  last = now;
  const length = Math.max(...panes.map(p => p.run.frames.length)) / 8 / data.fps;
  if (time > length + HOLD) time = 0;
  pose();
  requestAnimationFrame(tick);
}
const start = () => { if (data && visible && playing && !last) { last = performance.now(); requestAnimationFrame(tick); } };

function choices(boxEl, names, pick) {
  names.forEach((n, i) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = n;
    b.setAttribute('aria-pressed', i === 0);
    b.addEventListener('click', () => {
      [...boxEl.children].forEach(x => x.setAttribute('aria-pressed', x === b));
      pick(i);
    });
    boxEl.append(b);
  });
}

function setPlaying(on) {
  playing = on;
  $('play').textContent = on ? 'Pause' : 'Play';
  if (on && time > 90) time = 0;
  start();
}

stage.classList.add('wait');
const response = await fetch(new URL('./rollouts.json' + VERSION, import.meta.url));
data = await response.json();
stage.classList.remove('wait');
choices($('pickObject'), OBJECTS.map(o => o.test), i => { obj = i; build(); });
choices($('pickMethod'), METHODS.slice(2), i => { shown[2] = i + 2; paint(); });
slider.addEventListener('input', () => { value = valuesOf()[slider.value]; paint(); });
$('play').addEventListener('click', () => setPlaying(!playing));
$('resetView').addEventListener('click', () => frame(true));
build();
setPlaying(playing);
const seen = new IntersectionObserver(es => { visible = es[0].isIntersecting; start(); }, { threshold: 0.1 });
seen.observe(stage);
