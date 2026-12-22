import * as THREE from 'three';
import { OrbitControls } from './OrbitControls.js';
import { GLTFLoader } from './GLTFLoader.js';
import { OBJECTS, densityColor } from './objects.js';

const VERSION = new URL(import.meta.url).search;   // set in index.html by tools/stamp.py

// The articulated asset: part meshes, joints and part masses, with the center of mass of the whole object.
const $ = id => document.getElementById(id);
const stage = $('assetStage');
const PIVOT = 1;                           // column of rho in objects.js
const dot = stage.querySelector(':scope>.com');
const assets = await (await fetch(new URL('../models/assets.json' + VERSION, import.meta.url))).json();

const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(30, 1, 0.01, 10);
let renderer, controls, obj = 0, groups = [], angles = [], root = null;
let sweep = !matchMedia('(prefers-reduced-motion:reduce)').matches, visible = false, clock = 0, last = 0;
try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); } catch (e) { sweep = false; }
if (renderer) {
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  stage.style.position = 'relative';
  renderer.domElement.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';   // never let the canvas size its own container
  stage.prepend(renderer.domElement);
  scene.add(new THREE.AmbientLight(0xffffff, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.4);
  sun.position.set(0.5, 1.2, 0.9);
  scene.add(sun);
  const grid = new THREE.GridHelper(1.4, 28, 0xb9c3d6, 0xdde3ee);
  grid.position.y = -0.001;
  scene.add(grid);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.enablePan = controls.enableZoom = false;
  renderer.domElement.style.touchAction = 'pan-y';
  controls.maxPolarAngle = Math.PI / 2 - 0.02;
  controls.addEventListener('change', draw);
  const ro = new ResizeObserver(() => frame(false));
  ro.observe(stage);
}

const loader = new GLTFLoader(), cache = {};
const shape = url => cache[url] ??= loader.loadAsync(url + VERSION).then(g => {
  let geo;
  g.scene.traverse(n => { if (n.isMesh) geo = n.geometry; });
  geo.computeVertexNormals();
  return geo;
});

function frame(reset) {
  if (!renderer) return;
  const w = stage.clientWidth, h = stage.clientHeight, v = OBJECTS[obj].assetView;
  if (!w || !h) return;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  const half = THREE.MathUtils.degToRad(camera.fov / 2);
  const dist = v.fit / Math.sin(Math.min(half, Math.atan(Math.tan(half) * camera.aspect)));
  const dir = reset ? new THREE.Vector3(...v.from) : camera.position.clone().sub(controls.target);
  if (dir.lengthSq() < 1e-8) dir.set(...v.from);
  controls.target.set(...v.target);
  camera.position.copy(controls.target).addScaledVector(dir.normalize(), dist);
  controls.update();
  draw();
}

// Parts form a chain. Every mesh is stored in the exported pose, so a part's transform is the product
// of the turns of all joints before it, each about its axis in that pose.
function place() {
  const a = assets[OBJECTS[obj].key];
  const m = new THREE.Matrix4(), t = new THREE.Matrix4(), back = new THREE.Matrix4(), turn = new THREE.Matrix4();
  groups.forEach((g, i) => {
    if (i) {
      const j = a.joints[i - 1], o = j.origin;
      turn.makeRotationAxis(new THREE.Vector3(...j.axis), THREE.MathUtils.degToRad(angles[i - 1] - j.zero));
      m.multiply(t.makeTranslation(...o)).multiply(turn).multiply(back.makeTranslation(-o[0], -o[1], -o[2]));
    }
    g.matrix.copy(m);
  });
  draw();
}

function com() {
  const a = assets[OBJECTS[obj].key], sum = new THREE.Vector3(), c = new THREE.Vector3();
  let mass = 0;
  a.parts.forEach((p, i) => {
    const m = p.volume * OBJECTS[obj].parts[i].rho[PIVOT];
    sum.addScaledVector(c.set(...p.com).applyMatrix4(groups[i].matrix), m);
    mass += m;
  });
  return sum.divideScalar(mass);
}

function draw() {
  if (!renderer || !root) return;
  renderer.render(scene, camera);
  const v = root.localToWorld(com()).project(camera);
  dot.style.transform = `translate(${(v.x + 1) / 2 * stage.clientWidth}px,${(1 - v.y) / 2 * stage.clientHeight}px) translate(-50%,-50%)`;
}

function build() {
  const o = OBJECTS[obj], a = assets[o.key];
  if (root) { scene.remove(root); root.traverse(n => n.material?.dispose()); }
  root = new THREE.Group();
  root.rotation.x = -Math.PI / 2;          // the meshes are z up
  scene.add(root);
  root.updateMatrixWorld(true);
  groups = o.parts.map(p => {
    const g = new THREE.Group();
    g.matrixAutoUpdate = false;
    root.add(g);
    shape(p.glb).then(geo => {
      g.add(new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ color: densityColor(p.rho[PIVOT]), side: THREE.DoubleSide, flatShading: !!o.boxes })));
      if (o.boxes) g.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: 0x09134f })));
      draw();
    });
    return g;
  });
  angles = a.joints.map(j => j.zero);
  clock = 0;
  $('assetJoints').innerHTML = a.joints.map((j, i) =>
    `<label><span>${j.label}</span><output>${j.zero}°</output><input type="range" id="assetJoint${obj}${i}" min="${j.min}" max="${j.max}" value="${j.zero}"></label>`).join('');
  $('assetJoints').querySelectorAll('input').forEach((el, i) => el.addEventListener('input', () => {
    sweep = false;                         // the visitor takes over
    angles[i] = +el.value;
    el.previousElementSibling.textContent = el.value + '°';
    place();
  }));
  let total = 0;
  $('assetParts').innerHTML = o.parts.map((p, i) => {
    const v = a.parts[i].volume * 1e6, m = v * p.rho[PIVOT];
    total += m;
    return `<tr><th scope="row"><i style="background:${densityColor(p.rho[PIVOT])}"></i>${p.name}</th><td>${v.toFixed(0)}</td><td>${p.rho[PIVOT].toFixed(3)}</td><td>${m.toFixed(0)}</td></tr>`;
  }).join('') + `<tr class="sum"><th scope="row">Whole</th><td></td><td></td><td>${total.toFixed(0)}</td></tr>`;
  place();
  frame(true);
}

// Until someone moves a slider, the joints swing gently to show that the object is articulated.
function tick(now) {
  if (!visible || !sweep) { last = 0; return; }
  if (last) clock += Math.min(0.1, (now - last) / 1000);
  last = now;
  const inputs = $('assetJoints').querySelectorAll('input');
  assets[OBJECTS[obj].key].joints.forEach((j, i) => {
    const room = Math.min(28, j.max - j.zero, j.zero - j.min);
    angles[i] = j.zero + room * Math.sin(clock * (i ? 1.1 : 0.8));
    inputs[i].value = angles[i];
    inputs[i].previousElementSibling.textContent = Math.round(angles[i]) + '°';
  });
  place();
  requestAnimationFrame(tick);
}

OBJECTS.forEach((o, i) => {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = o.name;
  b.setAttribute('aria-pressed', i === 0);
  b.addEventListener('click', () => {
    [...$('assetPick').children].forEach(x => x.setAttribute('aria-pressed', x === b));
    obj = i;
    build();
  });
  $('assetPick').append(b);
});
build();
const seen = new IntersectionObserver(es => {
  visible = es[0].isIntersecting;
  if (visible && sweep && !last) requestAnimationFrame(tick);
}, { threshold: 0.2 });
seen.observe(stage);
