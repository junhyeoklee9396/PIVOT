// Densities (g/cm3) are the labels printed in Fig. 5; errors (%) are Table III.
// Order of rho and err: ground truth, PIVOT, PhysX-Omni, SiPhy, PUGS, density of water.
// Shapes (static/models) and motions (rollouts.json) are written by tools/prepare_meshes.py and tools/simulate.py.

export const METHODS = ['True densities', 'PIVOT (ours)', 'PhysX-Omni', 'SiPhy', 'PUGS', 'Water'];
export const KEYS = ['gt', 'pivot', 'physx', 'siphy', 'pugs', 'water'];

export const OBJECTS = [
  {
    name: 'Stand lamp', key: 'lamp', test: 'Lamp on a ramp', start: 38,
    condition: 'Ramp angle', unit: '°', says: { tips: 'Falls over', slides: 'Slides down', stays: 'Stays in place' }, event: 'tips',
    limit: x => `Falls from ${x} up`, never: 'Does not fall at any angle tested',
    assetView: { from: [0.35, 0.3, 1], target: [0.05, 0.21, 0], fit: 0.37 },
    view: [0.25, 0.3, 1], target: [0.21, 0.03, 0], fit: 0.46,
    slab: { size: [0.66, 0.26, 0.012], pos: [0.1, 0, -0.0065] },
    parts: [
      { name: 'Base', glb: 'static/models/lamp_base.glb', rho: [1.462, 1.437, 1.200, 2.800, 3.099, 1], err: [null, 1.7, 17.9, 91.5, 112.0, null] },
      { name: 'Support', glb: 'static/models/lamp_support.glb', rho: [1.006, 0.695, 2.491, 4.543, 3.126, 1], err: [null, 30.9, 128.7, 351.6, 210.8, null] },
      { name: 'Head', glb: 'static/models/lamp_head.glb', rho: [1.357, 1.092, 1.448, 3.920, 3.326, 1], err: [null, 19.6, 10.5, 188.9, 145.1, null] }
    ]
  },
  {
    name: 'Laptop', key: 'laptop', test: 'Laptop push', start: 17.5,
    condition: 'Push height', unit: ' cm', says: { tips: 'Tips up', slides: 'Slides' }, event: 'tips',
    limit: x => `Tips when pushed at ${x} or higher`, never: 'Does not tip at any height tested',
    assetView: { from: [-0.75, 0.55, 0.9], target: [0.04, 0.07, 0], fit: 0.26 },
    view: [0.45, 0.35, 1], target: [0.13, 0.07, 0], fit: 0.37,
    slab: { size: [0.7, 0.5, 0.012], pos: [0.13, 0, -0.0065] },
    parts: [
      { name: 'Base', glb: 'static/models/laptop_base.glb', rho: [1.390, 1.376, 1.200, 3.026, 1.822, 1], err: [null, 1.0, 8.4, 129.8, 31.1, null] },
      { name: 'Display', glb: 'static/models/laptop_display.glb', rho: [1.053, 0.868, 1.211, 3.026, 1.822, 1], err: [null, 17.6, 53.5, 203.4, 73.1, null] }
    ]
  },
  {
    name: '3-link object', key: 'threelink', test: '3-link push', start: 1.6,
    condition: 'Push force', unit: ' N', says: { slides: 'Moves', stays: 'Does not move' }, event: 'slides',
    limit: x => `Moves from ${x} up`, never: 'Never moves in this range',
    assetView: { from: [0.2, 0.6, 0.9], target: [0.17, 0.05, -0.03], fit: 0.23 },
    view: [0.15, 0.75, 0.8], target: [0.17, 0.03, -0.1], fit: 0.33, boxes: true,
    slab: { size: [0.66, 0.56, 0.012], pos: [0.17, 0.1, -0.0065] },
    parts: [
      { name: 'Link 0', glb: 'static/models/link_0.glb', rho: [0.413, 0.387, 0.750, 1.560, 3.350, 1], err: [null, 6.3, 81.6, 277.8, 711.3, null] },
      { name: 'Link 1', glb: 'static/models/link_1.glb', rho: [0.616, 0.608, 0.750, 1.560, 3.350, 1], err: [null, 1.3, 21.7, 153.2, 443.7, null] },
      { name: 'Link 2', glb: 'static/models/link_2.glb', rho: [0.539, 0.648, 0.750, 1.560, 3.350, 1], err: [null, 20.2, 39.1, 189.3, 521.4, null] }
    ]
  }
];

// Colorbar of Fig. 5: equally spaced ticks, nonlinear density scale.
const TICKS = [0, 0.5, 1, 1.25, 1.5, 3, 4.543];
const RAMP = ['#ffffff', '#c0e4fc', '#84bfee', '#4c8fd5', '#3a63a3', '#233976', '#09134f'];

export function densityColor(rho) {
  let i = 0;
  while (i < TICKS.length - 2 && rho > TICKS[i + 1]) i++;
  const t = Math.min(1, Math.max(0, (rho - TICKS[i]) / (TICKS[i + 1] - TICKS[i])));
  const rgb = h => [1, 3, 5].map(k => parseInt(h.slice(k, k + 2), 16));
  const a = rgb(RAMP[i]), b = rgb(RAMP[i + 1]);
  return '#' + a.map((v, k) => Math.round(v + (b[k] - v) * t).toString(16).padStart(2, '0')).join('');
}
