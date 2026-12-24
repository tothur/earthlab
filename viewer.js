import * as THREE from 'three';
import { PLACES, STAGES, VIEWS, STORIES, PATHS, AFTER } from './story.js?v=202612291000';
import { futurePanel, warmth } from './future.js?v=202612291000';

const $ = id => document.getElementById(id);
const clamp = (x, a, b) => Math.min(b, Math.max(a, x)), mix = (a, b, t) => a + (b - a) * t;
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const RAD = Math.PI / 180, RE = 6371.0;                              // km; the scene's unit is the Earth's radius
const DEBUG = new URLSearchParams(location.search).has('debug');
const capture = (el, e) => { try { el.setPointerCapture(e.pointerId); } catch (_) { /* the pointer is already gone */ } };
const pref = (k, v) => { try { if (v === undefined) return localStorage.getItem('earthlab.' + k); localStorage.setItem('earthlab.' + k, v); } catch (_) { return null; } };

performance.setResourceTimingBufferSize?.(3000);
const META = await (window.__meta || fetch('data/meta.json', { cache: 'no-cache' }).then(r => r.json()));
const TC = META.coarse, TL = META.tiles, N = TL.n, TIMES = TC.times, KMAX = TIMES[0], OLD = META.old, KTOP = OLD ? OLD.times[0] : KMAX;      // KMAX: where the finer, younger set begins; KTOP: the start of the timeline
const HAS = Object.fromEntries(['h', 'i', 'c', 'm'].map(k => [k, new Set(Object.entries(TL[k] || {}).flatMap(([z, l]) => l.map(t => `${z}/${t}`)))]));
const used = new Set();                                              // files the workers fetched, for the offline copy
const urlOf = (kind, k) => `data/${kind}/${k}.webp?v=${TL.stamp || 0}`;                 // the build's time: no stale tiles after a rebuild
const LEVELS = Float32Array.from(TL.levels);

/* ---- the future (pipeline/future.py): from today to 2300 the clock runs below zero, a thousandth for a year.  Seven CMIP7 pathways; the ice maps are for 2050, 2100 ... 2300 ---- */
const FU = await (window.__fut || fetch('data/future.json').then(r => r.json())), Y0 = FU.steps[0], Y1 = FU.steps[FU.steps.length - 1], KF = (Y1 - Y0) / 1000, FL = 2 * (FU.steps.length - 1);
const yearOf = k => Math.round(Y0 - Math.min(k, 0) * 1000), kaOf = y => (Y0 - y) / 1000;
let path = FU.paths[pref('path')] ? pref('path') : 'M', pathIn = null;      // the pathway chosen, and the one whose ice is in memory
const futAt = (key, y, i = 0, p = path) => { const S = FU.paths[p][key][i], t = clamp((y - FU.years[0]) / 5, 0, S.length - 1), a = Math.min(Math.floor(t), S.length - 2); return mix(S[a], S[a + 1], t - a); };
const seaSince = (y, i = 0, p = path, key = 'sea') => futAt(key, y, i, p) - futAt(key, Y0, 0, p);                                   // metres above the sea of today
const riseAt = k => k < 0 ? seaSince(Y0 - k * 1000) : 0;
const futLayer = k => { if (k >= 0) return 0; const y = Y0 - k * 1000, T = FU.steps; for (let i = 1; i < T.length; i++) if (y <= T[i]) return i - 1 + (y - T[i - 1]) / (T[i] - T[i - 1]); return T.length - 1; };

/* ---- decoding: images that carry numbers are unpacked off the main thread ---- */
const HALF = Uint16Array.from(LEVELS, v => THREE.DataUtils.toHalfFloat(v));
const WORKER_SRC = `
let HALF, THICK, DIST, HGT;
async function px(url) {
  const r = await fetch(url); if (!r.ok) throw new Error(url + ' ' + r.status);
  const b = await createImageBitmap(await r.blob(), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  const c = new OffscreenCanvas(b.width, b.height), g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(b, 0, 0);
  return g.getImageData(0, 0, b.width, b.height);
}
onmessage = async e => {
  const { id, kind, url, arg, half, thick, dist, hgt } = e.data; if (half) { HALF = half; THICK = thick; DIST = dist; HGT = hgt; return; }
  try {
    const im = await px(url), d = im.data, n = im.width * im.height;
    if (kind === 'h') {
      const h = new Uint16Array(n), s = new Uint8Array(n); let any = 0;
      for (let i = 0, j = 0; i < n; i++, j += 4) { h[i] = HALF[d[j] << 8 | d[j + 1]]; any |= s[i] = d[j + 2]; }
      postMessage({ id, w: im.width, h, s: any ? s : null }, any ? [h.buffer, s.buffer] : [h.buffer]);
    } else if (kind === 'm') {
      const s = new Uint8Array(n * 2); for (let i = 0, j = 0; i < n; i++, j += 4) { s[2 * i] = d[j]; s[2 * i + 1] = d[j + 1]; } postMessage({ id, w: im.width, s }, [s.buffer]);
    } else if (kind === 'edge') {                                      // three layers to a panel -> one byte a texel
      const { cols, rows, layers } = arg, nx = im.width / cols, ny = im.height / rows, o = new Uint8Array(nx * ny * layers); let q = 0;
      for (let l = 0; l < layers; l++) { const t = l / 3 | 0, c = l % 3; for (let y = 0; y < ny; y++) { let j = (((t / cols | 0) * ny + y) * im.width + (t % cols) * nx) * 4 + c; for (let x = 0; x < nx; x++, j += 4) o[q++] = d[j]; } }
      postMessage({ id, nx, ny, o }, [o.buffer]);
    } else if (kind === 'alps') {                                      // panels -> layers of (thickness, distance to the edge)
      const { cols, rows, layers } = arg, nx = im.width / cols, ny = im.height / rows, o = new Uint16Array(nx * ny * layers * 2); let q = 0;
      for (let l = 0; l < layers; l++) for (let y = 0; y < ny; y++) { let j = (((l / cols | 0) * ny + y) * im.width + (l % cols) * nx) * 4; for (let x = 0; x < nx; x++, j += 4) { o[q++] = THICK[d[j] << 8 | d[j + 1]]; o[q++] = DIST[d[j + 2]]; } }
      postMessage({ id, nx, ny, o }, [o.buffer]);
    } else if (kind === 'surf') {                                      // panels -> layers of heights
      const { cols, rows, layers } = arg, nx = im.width / cols, ny = im.height / rows, o = new Uint16Array(nx * ny * layers); let q = 0;
      for (let l = 0; l < layers; l++) for (let y = 0; y < ny; y++) { let j = (((l / cols | 0) * ny + y) * im.width + (l % cols) * nx) * 4; for (let x = 0; x < nx; x++, j += 4) o[q++] = HGT[d[j] << 8 | d[j + 1]]; }
      postMessage({ id, nx, ny, o }, [o.buffer]);
    } else if (kind === 'sheet') {                                     // panels -> RGBA layers
      const { cols, rows, layers } = arg, nx = im.width / cols, ny = im.height / rows, o = new Uint8Array(nx * ny * layers * 4);
      for (let l = 0; l < layers; l++) for (let y = 0; y < ny; y++) { const a = (((l / cols | 0) * ny + y) * im.width + (l % cols) * nx) * 4; o.set(d.subarray(a, a + nx * 4), (l * ny + y) * nx * 4); }
      postMessage({ id, nx, ny, o }, [o.buffer]);
    } else postMessage({ id, w: im.width, ht: im.height, px: d }, [d.buffer]);
  } catch (err) { postMessage({ id, error: String(err) }); }
};`;
const pool = (() => {
  const url = URL.createObjectURL(new Blob([WORKER_SRC], { type: 'text/javascript' })), waiting = new Map(); let next = 0;
  const ws = Array.from({ length: Math.min(6, Math.max(2, (navigator.hardwareConcurrency || 4) >> 1)) }, () => {
    const w = new Worker(url); w.postMessage({ half: HALF, thick: Uint16Array.from({ length: 4096 }, (_, i) => THREE.DataUtils.toHalfFloat(i)), dist: Uint16Array.from({ length: 256 }, (_, i) => THREE.DataUtils.toHalfFloat((i - 128) / 8)), hgt: Uint16Array.from({ length: 8192 }, (_, i) => THREE.DataUtils.toHalfFloat(i - META.south.off)) });
    w.onmessage = e => { const p = waiting.get(e.data.id); waiting.delete(e.data.id); e.data.error ? p[1](new Error(e.data.error)) : p[0](e.data); }; return w;
  });
  return (kind, u, arg) => new Promise((ok, no) => { used.add(new URL(u, location.href).href); const id = next++; waiting.set(id, [ok, no]); ws[id % ws.length].postMessage({ id, kind, arg, url: new URL(u, location.href).href }); });
})();

/* ---- a quick start: the globe opens on one moment, so first only that step is fetched (data/first_*.webp, pipeline/first.py) and stands in
        for all the others; whole() then brings the full sheets.  Until `ready` the clock waits at the first step ---- */
const FIRST = k => `data/first_${k}.webp?v=${TL.stamp || 0}`, one1 = { cols: 1, rows: 1, layers: 1 };
const firstOf = { coarse: pool('raw', FIRST('coarse')), land: pool('sheet', FIRST('land'), one1), alps: pool('alps', FIRST('alps'), one1), na: pool('edge', FIRST('na'), { ...one1, layers: 3 }), eu: pool('edge', FIRST('eu'), { ...one1, layers: 3 }),
  gl: pool('edge', FIRST('southgl'), { ...one1, layers: 3 }), surf: pool('surf', FIRST('souths'), { cols: 2, rows: 1, layers: 2 }) };
const repeat = (o, n) => { const r = new o.constructor(o.length * n); for (let i = 0; i < n; i++) r.set(o, i * o.length); return r; };
const breathe = () => new Promise(r => setTimeout(r));

/* ---- the moving fields (ICE-7G): one array texture, a layer per 500 years: dB, H, M, and today's bare ground ---- */
async function readCoarse(im, cols, L, fields = TC.fields, slim = false) {      // slim: only the half floats are kept
  const { nx, ny, base } = TC, W = im.w, D = im.px, m = nx * ny * 4, F = new Float32Array(slim ? m : L * m), B = new Float32Array(nx * ny), H = new Uint16Array(L * m);
  for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) {
    const a = (y * W + x) * 4 + 2, b = (y * W + cols * nx + x) * 4 + 2; B[y * nx + x] = (D[a] << 8 | D[b]) * base.step + base.off;
  }
  for (let i = 0; i < L; i++) { if (L > 1) await breathe(); for (let k = 0; k < 3; k++) {
    const y0 = Math.floor(i / cols) * ny, x0 = k * cols * nx + (i % cols) * nx, f = fields[k];
    for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) {
      const p = ((y0 + y) * W + x0 + x) * 4; F[(slim ? 0 : i * m) + (y * nx + x) * 4 + k] = (D[p] << 8 | D[p + 1]) * f.step + f.off;
    }
  }
  const o = slim ? 0 : i * m; for (let j = 0; j < nx * ny; j++) F[o + j * 4 + 3] = B[j];
  for (let j = 0; j < m; j++) H[i * m + j] = THREE.DataUtils.toHalfFloat(F[o + j]); }
  return { F: slim ? null : F, H };
}
const coarseTex = (H, L) => { const t = new THREE.DataArrayTexture(H, TC.nx, TC.ny, L); t.format = THREE.RGBAFormat; t.type = THREE.HalfFloatType; t.internalFormat = 'RGBA16F'; t.minFilter = t.magFilter = THREE.LinearFilter; t.wrapS = THREE.RepeatWrapping; t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true; return t; };
/* Two sets of the same kinds of fields: the last 21,000 years, and the 170,000 before (pipeline/old.py), fetched when first asked for.  Everything below that
   takes a time k reads from setOf(k); the shader sees one set at a time (useSet).  The older set's last layers are 21,000 years ago, copied from this one, and today */
const Y = { old: false, times: TIMES }, O = { old: true, times: OLD?.times.slice(0, -1), ready: false }, setOf = k => k > KMAX ? O : Y;
const layerOf = (A, k) => { if (k >= A[0]) return 0; for (let i = 1; i < A.length; i++) if (k >= A[i]) return i - 1 + (A[i - 1] - k) / (A[i - 1] - A[i]); return A.length - 1; };
const coarse = Y.coarse = await (async () => {
  const L = TIMES.length, { nx, ny } = TC, d = await readCoarse(await firstOf.coarse, 1, 1), F = repeat(d.F, L), H = repeat(d.H, L);
  return { tex: coarseTex(H, L), F, H, nx, ny };
})();
const bs = f => { const g = 1 - f; return [g * g * g / 6, (4 - 6 * f * f + 3 * f * f * f) / 6, (4 - 6 * g * g + 3 * g * g * g) / 6, f * f * f / 6]; };
function coarseAt(lon, lat, ka) {                                     // the same smooth interpolation as in the shader: [dB, H, M, B0]
  const e = setOf(ka), { F, H, nx, ny } = e.coarse, v = F ? j => F[j] : j => THREE.DataUtils.fromHalfFloat(H[j]), x = lon + 180 - 0.5, y = 90 - lat - 0.5, ix = Math.floor(x), iy = Math.floor(y), wx = bs(x - ix), wy = bs(y - iy);
  const t = stepAt(ka), l0 = Math.floor(t), l1 = Math.min(l0 + 1, e.times.length - 1), ft = t - l0, o = [0, 0, 0, 0];
  for (let j = 0; j < 4; j++) for (let i = 0; i < 4; i++) {
    const p = (clamp(iy - 1 + j, 0, ny - 1) * nx + ((ix - 1 + i) % nx + nx) % nx) * 4, w = wx[i] * wy[j];
    for (let k = 0; k < 4; k++) o[k] += w * mix(v(l0 * nx * ny * 4 + p + k), v(l1 * nx * ny * 4 + p + k), ft);
  }
  o[0] -= riseAt(ka); return o;
}

/* ---- land and climate of the time (pipeline/vegetation.py), 1 degree, a layer per 500 years.  land: how the colour differs from today's picture
        (log2, r g b); climate: temperature change, its spread, root of the yearly rain; biome: likeliest biome, its share, pollen nearby ---- */
const LAND = META.land, BIO = LAND.biomes.map((name, i) => ({ name, col: ['#0f7a45', '#5aa63c', '#a4cf62', '#2f8f98', '#df9f38', '#f0dc84', '#f7ecd6', '#b3a8dc'][i] })), LS = LAND.scale;
const landTex = (o, L) => { const t = new THREE.DataArrayTexture(o, LAND.nx, LAND.ny, L); t.format = THREE.RGBAFormat; t.type = THREE.UnsignedByteType; t.internalFormat = 'RGBA8'; t.minFilter = t.magFilter = THREE.LinearFilter; t.wrapS = THREE.RepeatWrapping; t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true; return t; };
const [landT, climT, bioT] = await Promise.all(['land', 'climate', 'biome'].map(async k => {
  const { nx, ny } = LAND, o = k === 'land' ? repeat((await firstOf.land).o, TIMES.length) : new Uint8Array(nx * ny * TIMES.length * 4), t = landTex(o, TIMES.length); return { t, o };
}));
Object.assign(Y, { land: landT, clim: climT, bio: bioT });
const stepAt = k => k > KMAX ? layerOf(O.times, k) : clamp((KMAX - k) / (TIMES[0] - TIMES[1]), 0, TIMES.length - 1);      // place among the steps of the set that holds this time
function climateAt(lon, lat, k) {                                     // { dT, sd, rain }: linear between cells and steps
  const { nx, ny } = LAND, x = lon + 179.5, y = clamp(89.5 - lat, 0, ny - 1), i = Math.floor(x), j = Math.min(Math.floor(y), ny - 2), e = setOf(k), T = e.clim.o, L = stepAt(k), l = Math.min(Math.floor(L), e.times.length - 2), v = [0, 0, 0];
  for (const [c, wc] of [[l, 1 - L + l], [l + 1, L - l]]) for (const [a, wa] of [[i, 1 - x + i], [i + 1, x - i]]) for (const [b, wb] of [[j, 1 - y + j], [j + 1, y - j]]) { const p = ((c * ny + b) * nx + (a % nx + nx) % nx) * 4; for (let q = 0; q < 3; q++) v[q] += wc * wa * wb * T[p + q]; }
  const f = (q, s) => q * s[1] + s[0]; return { dT: f(v[0], LS.dT), sd: f(v[1], LS.sd), rain: f(v[2], LS.rain) ** 2 };
}
const bs3 = f => { const g = 1 - f; return [g * g * g / 6, (4 - 6 * f * f + 3 * f * f * f) / 6, (4 - 6 * g * g + 3 * g * g * g) / 6, f * f * f / 6]; };
function biomeAt(lon, lat, k) {                                       // as in the shader: the likeliest biome (0..7) at the nearest step, its share
  const { nx, ny } = LAND, x = lon + 179.5, y = 89.5 - lat, i = Math.floor(x), j = Math.floor(y), wx = bs3(x - i), wy = bs3(y - j), l = Math.round(stepAt(k)), T = setOf(k).bio.o, a = new Float32Array(8); let sh = 0;
  for (let q = 0; q < 4; q++) for (let r = 0; r < 4; r++) { const p = ((l * ny + clamp(j - 1 + q, 0, ny - 1)) * nx + ((i - 1 + r) % nx + nx) % nx) * 4, w = wx[r] * wy[q]; a[T[p]] += w; sh += w * T[p + 1] / 255; }
  let b = 0; for (let q = 1; q < 8; q++) if (a[q] > a[b]) b = q; return { b, share: sh };
}

/* ---- the Alpine icefield (Seguinot et al. 2018): a layer per 1000 years.  A 4 km version at once, the 1 km one when you come near ---- */
const TA = META.alps, alps = Y.alps = { tex: null, fine: false, ages: TA.ages };
const alpsTex = (d, L) => { const t = new THREE.DataArrayTexture(d.o, d.nx, d.ny, L); t.format = THREE.RGFormat; t.type = THREE.HalfFloatType; t.internalFormat = 'RG16F'; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; };
async function loadAlps(fine, first) {
  const d = first ? await firstOf.alps : await pool('alps', `data/${fine ? 'alps' : 'alps_lo'}.webp?v=${TL.stamp || 0}`, { cols: TA.cols, rows: TA.rows, layers: TA.ages.length });
  if (first) d.o = repeat(d.o, TA.ages.length); else if (!fine && alps.fine) return alps.tex;
  const t = alpsTex(d, TA.ages.length);
  alps.tex?.dispose(); Object.assign(alps, { tex: t, d, fine }); return t;
}
await loadAlps(false, true);
const alpsWeight = k => smooth(0, 0.5, k);                            // today's glaciers are in the satellite picture already
function alpsAt(lon, lat, k) {                                        // as in the shader: [distance inside the edge (km), thickness (m)]
  const e = setOf(k).alps, { o, nx, ny } = e.d, x = (lon - TA.west) / (TA.east - TA.west) * nx - 0.5, y = (TA.north - lat) / (TA.north - TA.south) * ny - 0.5; if (x < -0.5 || y < -0.5 || x > nx - 0.5 || y > ny - 0.5 || !alpsWeight(k)) return [-16, 0];
  const L = e.ages.length - 1, l = layerOf(e.ages, k), l0 = Math.floor(l), l1 = Math.min(l0 + 1, L), i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j, r = [0, 0];
  for (const [a, b, w] of [[i, j, (1 - fx) * (1 - fy)], [i + 1, j, fx * (1 - fy)], [i, j + 1, (1 - fx) * fy], [i + 1, j + 1, fx * fy]]) for (const [m, v] of [[l0, 1 - l + l0], [l1, l - l0]]) {
    const p = ((m * ny + clamp(b, 0, ny - 1)) * nx + clamp(a, 0, nx - 1)) * 2; r[0] += w * v * THREE.DataUtils.fromHalfFloat(o[p + 1]); r[1] += w * v * THREE.DataUtils.fromHalfFloat(o[p]);
  }
  return r;
}

/* ---- mapped edges of the great ice sheets (NADI-1, DATED-1): signed distance to the edge, a layer per map, on equal-area grids
        around the pole; the last layer says where the map counts.  12 km cells at once, 6 km when you come near ---- */
const edges = Y.edges = {}; Y.margins = META.margins;
const byteTex = (d, L) => { const t = new THREE.DataArrayTexture(d.o, d.nx, d.ny, L); t.format = THREE.RedFormat; t.type = THREE.UnsignedByteType; t.internalFormat = 'R8'; t.unpackAlignment = 1; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; };
async function loadEdge(k, fine, first) {
  const E = META.margins[k], d = first ? await firstOf[k] : await pool('edge', `data/edge_${k}${fine ? '' : '_lo'}.webp?v=${TL.stamp || 0}`, E);
  if (first) { const n = d.nx * d.ny, o = repeat(d.o.subarray(0, n), E.layers); o.set(d.o.subarray(2 * n), (E.layers - 1) * n); d.o = o; } else if (!fine && edges[k].fine) return edges[k].tex;
  const t = byteTex(d, E.layers);
  edges[k]?.tex.dispose(); edges[k] = { E, tex: t, d, fine }; return t;
}
await Promise.all([loadEdge('na', false, true), loadEdge('eu', false, true)]);
const edgeLayer = (E, k) => layerOf(E.ages, k);
const taper = (H, d) => { const cap = 126 * Math.sqrt(Math.max(d, 0)); return mix(Math.min(Math.max(H, 0.4 * cap), cap), Math.max(H, 0.4 * cap), smooth(25, 90, d)); };
const inward = q => q > 90 ? 90 + (q - 90) * 8 : q;                  // the edge maps' code -> km (see pipeline/margins.py)
function mappedAt(lon, lat, k) {                                      // as in the shader: [distance inside the edge (km), how far the map counts (0..1)]
  let s = 0, w = 0;
  for (const { E, d } of Object.values(setOf(k).edges)) {
    const r = 2 * RE * Math.sin((90 - lat) * RAD / 2), a = (lon - E.lon0) * RAD, x = (r * Math.sin(a) - E.x0) / E.w * d.nx - 0.5, y = (E.y1 + r * Math.cos(a)) / E.h * d.ny - 0.5; if (x < -0.5 || y < -0.5 || x > d.nx - 0.5 || y > d.ny - 0.5) continue;
    const i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j, at = l => { let v = 0; for (const [p, q, u] of [[i, j, (1 - fx) * (1 - fy)], [i + 1, j, fx * (1 - fy)], [i, j + 1, (1 - fx) * fy], [i + 1, j + 1, fx * fy]]) v += u * d.o[(l * d.ny + clamp(q, 0, d.ny - 1)) * d.nx + clamp(p, 0, d.nx - 1)]; return v; };
    const L = edgeLayer(E, k), l0 = Math.floor(L), l1 = Math.min(l0 + 1, E.ages.length - 1), g = at(E.layers - 1) / 255; if (g > w) { w = g; s = mix(inward(at(l0) - 128), inward(at(l1) - 128), L - l0); }
  }
  if (w === 0 && lat > 15 && lat < 50 && lon > -170 && lon < -50) { w = 1; s = -127; }
  return [s, w];
}

/* ---- Antarctica (pipeline/south.py), on a polar plane: distance to the grounding line and height of the ice surface, a layer per 1000 years ---- */
const SO = META.south, SL = SO.ages.length, south = Y.south = { ages: SO.ages, now: SL - 1 };
function southXY(lon, lat) { const c = (90 + lat) * RAD, q = SO.e * Math.cos(c), r = Math.tan(c / 2) / ((1 - q) / (1 + q)) ** (SO.e / 2) / SO.kt, a = lon * RAD; return [r * Math.sin(a), r * Math.cos(a)]; }
async function loadSouth(first) {
  const [g, z] = await (first ? Promise.all([firstOf.gl, firstOf.surf]) : Promise.all([pool('edge', `data/south_gl.webp?v=${TL.stamp || 0}`, SO), pool('surf', `data/south_s.webp?v=${TL.stamp || 0}`, { cols: SO.hcols, rows: SO.hrows, layers: SL })]));
  const m = z.nx * z.ny; if (first) { const n = g.nx * g.ny, o = repeat(z.o.subarray(0, m), SL); o.set(z.o.subarray(m), (SL - 1) * m); g.o = repeat(g.o.subarray(0, n), SO.layers); z.o = o; }
  { const o = new Uint16Array(m * (SL + FL)); o.set(z.o.subarray(0, SL * m)); z.o = o; pathIn = null; }                    // room for the future: ice lost, Greenland and Antarctica in turn
  const T = (d, layers, type, internal) => { const t = new THREE.DataArrayTexture(d.o, d.nx, d.ny, layers); t.format = THREE.RedFormat; t.type = type; t.internalFormat = internal; t.unpackAlignment = 1; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; };
  south.tg?.dispose(); south.ts?.dispose(); Object.assign(south, { g, z, tg: T(g, SO.layers, THREE.UnsignedByteType, 'R8'), ts: T(z, SL + FL, THREE.HalfFloatType, 'R16F') }); return south;
}
async function loadPath() {                                           // the ice of the chosen pathway
  const p = path; if (pathIn === p) return; const d = await pool('surf', `data/f_${p}.webp?v=${FU.stamp}`, { cols: 2, rows: FU.steps.length - 1, layers: FL }); if (p !== path) return;
  south.z.o.set(d.o, SL * d.nx * d.ny); south.ts.needsUpdate = true; pathIn = p; U.uF.value = futLayer(ka); if (probe) { probe.g = null; drawProbe(); } dirty = true;
}
const GB = FU.green, inGreen = (lon, lat) => lat > 58 && lon > -75 && lon < -8;
function lossAt(lon, lat, k) {                                        // metres of ice lost since today, as in the shader; below zero: gained
  if (k >= 0 || pathIn !== path || !(lat < -60 || inGreen(lon, lat))) return 0; const so = lat < -60, n = FU.n, m = n * n, o = south.z.o; let u, v;
  if (so) { const [X, Y] = southXY(lon, lat); u = (X + SO.half) / 2 / SO.half; v = (SO.half - Y) / 2 / SO.half; } else { const r = 2 * RE * Math.sin((90 - lat) * RAD / 2), a = (lon - GB.lon0) * RAD; u = (r * Math.sin(a) - GB.x0) / GB.w; v = (GB.y1 + r * Math.cos(a)) / GB.w; }
  if (u <= 0 || v <= 0 || u >= 1 || v >= 1) return 0; const L = futLayer(k), l0 = Math.floor(L), l1 = Math.min(l0 + 1, FL / 2), x = u * n - 0.5, y = v * n - 0.5, i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j;
  const at = l => { if (!l) return 0; let s = 0; for (const [p, q, w] of [[i, j, (1 - a) * (1 - b)], [i + 1, j, a * (1 - b)], [i, j + 1, (1 - a) * b], [i + 1, j + 1, a * b]]) s += w * THREE.DataUtils.fromHalfFloat(o[(SL + 2 * (l - 1) + (so ? 1 : 0)) * m + clamp(q, 0, n - 1) * n + clamp(p, 0, n - 1)]); return s; };
  return mix(at(l0), at(l1), L - l0);
}
await loadSouth(true);
const southLayer = k => layerOf(setOf(k).south.ages, k);
function southAt(g, lon, lat, k) {                                    // as in the shader; dB: ground against the sea, from ICE-7G
  const dB = coarseAt(lon, lat, k)[0], [X, Y] = southXY(lon, lat), u = (X + SO.half) / 2 / SO.half, v = (SO.half - Y) / 2 / SO.half, e = setOf(k).south, L = southLayer(k), l0 = Math.floor(L), l1 = Math.min(l0 + 1, e.now); let sd = -127, dS = 0, zs = 0;
  if (u > 0 && v > 0 && u < 1 && v < 1) {
    const at = (d, l, f) => { const x = u * d.nx - 0.5, y = v * d.ny - 0.5, i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j; let o = 0; for (const [p, q, w] of [[i, j, (1 - a) * (1 - b)], [i + 1, j, a * (1 - b)], [i, j + 1, (1 - a) * b], [i + 1, j + 1, a * b]]) o += w * f(d.o[(l * d.ny + clamp(q, 0, d.ny - 1)) * d.nx + clamp(p, 0, d.nx - 1)]); return o; }, id = q => q, hf = THREE.DataUtils.fromHalfFloat;
    sd = mix(inward(at(e.g, l0, id) - 128), inward(at(e.g, l1, id) - 128), L - l0); zs = mix(at(e.z, l0, hf), at(e.z, l1, hf), L - l0); dS = zs - at(e.z, e.now, hf);
  }
  const bed = g.h + dB, over = dS - dB, fresh = Math.min(sd - 20 * (1 - smooth(0, 1, k)), g.h > 0 ? (over - 150) * 0.02 : 127), s = Math.max(g.edge, fresh), fl = 0.1148 * g.ice; let z = Math.max(g.h + g.ice, fl) + dS, H = g.ice;
  if (k > KMAX && g.ice > 0 && g.h < 0 && sd <= 0) return zs < 8 ? { s: -1, H: 0, z: 0, dB, sd, fl: false } : { s, H: zs / 0.1148, z: zs, dB, sd, fl: true };      // ice of today that had come afloat, or gone
  if (sd > 0) {
    if (g.h < 0) { const cap = 126 * Math.sqrt(sd), fr = 0.13 * Math.max(-bed, 0); z = Math.max(z, fr); if (g.h + g.ice <= fl) z = clamp(z, fr + 0.3 * cap * (1 - smooth(10, 40, sd)), fr + cap); }
    if (k > 0) H = Math.max(z - bed, 0); else z = Math.max(g.h + g.ice, fl);
  } else z = Math.max(g.h + g.ice, fl);
  if (k < 0 && g.ice > 0) {
    let L = lossAt(lon, lat, k); if (g.h > 0) L = Math.min(L, 0.85 * g.ice); const t = g.ice - L; if (t + 30 * (1 - smooth(0, 15, L)) <= 0) return { s: -1, H: 0, z: 0, dB, sd: -127, fl: false, loss: g.ice };
    const afloat = bed < 0 && t * 0.8852 < -bed; return { s, H: t, z: afloat ? 0.1148 * t : bed + t, dB, sd, fl: s > 0 && afloat, loss: L };
  }
  return { s, H, z, dB, sd, fl: s > 0 && sd <= 0 && g.h + g.ice <= fl + 1 };
}

/* ---- the older set, 12 km cells only: its sources are no finer.  Fetched when the clock first goes beyond 21,000 years; the graphics memory of the set out of use is given back after a while ---- */
let oldJob = null;
function loadOld() {
  if (!OLD || oldJob) return oldJob;
  const v = `?v=${OLD.stamp}`, arg = { cols: OLD.cols, rows: OLD.rows, layers: OLD.times.length }, T = (d, type, internal) => { const t = new THREE.DataArrayTexture(d.o, d.nx, d.ny, d.o.length / d.nx / d.ny); t.format = THREE.RedFormat; t.type = type; t.internalFormat = internal; t.unpackAlignment = 1; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; };
  const sheet = k => pool('sheet', `data/old_${k}.webp${v}`, arg).then(d => ({ t: landTex(d.o, arg.layers), o: d.o })), edge = k => pool('edge', `data/old_${k}.webp${v}`, OLD.margins[k]).then(d => ({ E: OLD.margins[k], d, tex: byteTex(d, OLD.margins[k].layers) })), S = OLD.south;
  return oldJob = Promise.all([pool('raw', `data/old_coarse.webp${v}`).then(im => readCoarse(im, OLD.cols, arg.layers, OLD.fields, true)), sheet('land'), sheet('climate'), sheet('biome'), pool('alps', `data/old_alps.webp${v}`, { ...OLD.alps, layers: arg.layers }), edge('na'), edge('eu'),
    pool('edge', `data/old_southgl.webp${v}`, S), pool('surf', `data/old_souths.webp${v}`, { cols: S.hcols, rows: S.hrows, layers: S.layers })]).then(([c, land, clim, bio, al, na, eu, g, z]) => {
    Object.assign(O, { coarse: { tex: coarseTex(c.H, arg.layers), F: null, H: c.H, nx: TC.nx, ny: TC.ny }, land, clim, bio, alps: { tex: alpsTex(al, arg.layers), d: al, ages: O.times }, edges: { na, eu }, margins: OLD.margins,
      south: { ages: S.ages, now: S.layers - 1, g, z, tg: T(g, THREE.UnsignedByteType, 'R8'), ts: T(z, THREE.HalfFloatType, 'R16F') }, ready: true });
    if (probe) probe.g = null; if (wanted !== null) setTime(wanted);
  }).catch(e => { oldJob = null; oldFail = true; console.warn('older ages', e.message); if (waiting()) { wanted = null; setTime(ka); } });
}
let oldFail = false, idle = 0;
const texturesOf = e => [e.coarse.tex, e.land.t, e.clim.t, e.bio.t, e.alps.tex, e.edges.na.tex, e.edges.eu.tex, e.south.tg, e.south.ts];
function useSet() {                                                    // point the shader at the set that holds this time
  const e = setOf(ka), put = (k, v) => { U[k].value = v; }, box = q => [q.x0, q.y1, q.w, q.h], was = U.uOld.value;
  ['tT', 'tG', 'tK', 'tB', 'tA', 'tNa', 'tEu', 'tSg', 'tSs'].forEach((k, i) => put(k, texturesOf(e)[i]));
  put('uOld', e.old ? 1 : 0); put('uTop', e.times.length - 1); put('uNow', e.old ? e.times.length : e.times.length - 1); put('uAn', e.alps.ages.length - 1); put('uSn', e.south.now);
  U.uNb.value.set(...box(e.margins.na)); U.uEb.value.set(...box(e.margins.eu)); put('uNn', e.margins.na.layers); put('uEn', e.margins.eu.layers);
  if (was !== U.uOld.value) { clearTimeout(idle); idle = setTimeout(() => texturesOf(U.uOld.value ? Y : O).forEach(t => t.dispose()), 20000); }      // comes back by itself when needed
}

/* ---- scene ---- */
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance', preserveDrawingBuffer: DEBUG });
renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.NoToneMapping; renderer.setClearColor(0x020306);
$('stage').appendChild(renderer.domElement);
const canvas = renderer.domElement, scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(36, 1, 0.001, 60);
const dirOf = (lon, lat, out = new THREE.Vector3()) => { const a = lon * RAD, b = lat * RAD, c = Math.cos(b); return out.set(c * Math.cos(a), Math.sin(b), -c * Math.sin(a)); };
const llOf = v => [Math.atan2(-v.z, v.x) / RAD, Math.asin(clamp(v.y / v.length(), -1, 1)) / RAD];

const LM = META.lima, LN = 1 << (LM.levels - 1);                       // the picture's pyramid: LN x LN tiles at the finest level
const one = (data, format, type, internal) => { const t = new THREE.DataTexture(data, 1, 1, format, type); if (internal) t.internalFormat = internal; t.needsUpdate = true; return t; };
const ZERO_S = one(new Uint8Array([0]), THREE.RedFormat, THREE.UnsignedByteType), NO_ICE = one(new Uint8Array([0, 0, 0, 255]), THREE.RGBAFormat, THREE.UnsignedByteType);
const GREY = one(new Uint8Array([70, 72, 60, 255]), THREE.RGBAFormat, THREE.UnsignedByteType); GREY.colorSpace = THREE.SRGBColorSpace;

const U = { tT: { value: coarse.tex }, uL: { value: 0 }, uKa: { value: 0 }, uSun: { value: new THREE.Vector3(1, 0, 0) }, uCam: { value: new THREE.Vector3() }, uKmPx: { value: 10 }, uRelief: { value: 1 }, uCoast: { value: 1 }, uEdge: { value: 1 },
  tA: { value: alps.tex }, uA: { value: new THREE.Vector4(TA.west, TA.north, 1 / (TA.east - TA.west), 1 / (TA.north - TA.south)) }, uAL: { value: 0 }, uAw: { value: 1 }, uMtn: { value: 1 },
  tG: { value: landT.t }, tK: { value: climT.t }, tB: { value: bioT.t }, uVeg: { value: 1 }, uShow: { value: 0 }, uPal: { value: BIO.map(b => { const c = new THREE.Color(b.col); return new THREE.Vector3(c.r, c.g, c.b); }) },
  tNa: { value: edges.na.tex }, tEu: { value: edges.eu.tex }, uNl: { value: 0 }, uEl: { value: 0 },
  uOld: { value: 0 }, uTop: { value: TIMES.length - 1 }, uNow: { value: TIMES.length - 1 }, uAn: { value: TA.ages.length - 1 }, uSn: { value: SL - 1 }, uNb: { value: new THREE.Vector4() }, uEb: { value: new THREE.Vector4() }, uNn: { value: 0 }, uEn: { value: 0 },      // which set is in use, and its sizes
  tSg: { value: south.tg }, tSs: { value: south.ts }, uSl: { value: 0 }, uF: { value: 0 }, uRise: { value: 0 }, uThin: { value: 1 }, tV: { value: null }, tP: { value: null }, uLima: { value: 0 } };
const COARSE_GLSL = `
precision highp sampler2DArray;
uniform sampler2DArray tT; uniform float uL, uTop, uNow, uOld, uRise;                      // uRise: metres of sea level rise since today
// cubic B-spline of ICE-7G's 1 degree cells in four linear reads, for the two steps around this moment
vec4 fieldsAt(vec2 ll) {
  vec2 p = vec2(ll.x + 180.0, 90.0 - ll.y) - 0.5, i = floor(p), f = p - i, g = 1.0 - f;
  vec2 w0 = g * g * g / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0, w3 = f * f * f / 6.0, w2 = 1.0 - w0 - w1 - w3;
  vec2 s0 = w0 + w1, s1 = w2 + w3, n = vec2(${coarse.nx}.0, ${coarse.ny}.0);
  vec2 a = (i - 0.5 + w1 / s0) / n, b = (i + 1.5 + w3 / s1) / n;
  float l0 = floor(uL), l1 = min(l0 + 1.0, uTop), t = uL - l0;
  #define AT(l) (s0.y * (s0.x * textureLod(tT, vec3(a, l), 0.0) + s1.x * textureLod(tT, vec3(b.x, a.y, l), 0.0)) + s1.y * (s0.x * textureLod(tT, vec3(a.x, b.y, l), 0.0) + s1.x * textureLod(tT, vec3(b, l), 0.0)))
  vec4 r = AT(l0); if (t > 0.0) r = mix(r, AT(l1), t); r.x -= uRise; return r;
}
vec4 fieldsToday(vec2 ll) {
  vec2 p = vec2(ll.x + 180.0, 90.0 - ll.y) - 0.5, i = floor(p), f = p - i, g = 1.0 - f;
  vec2 w0 = g * g * g / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0, w3 = f * f * f / 6.0, w2 = 1.0 - w0 - w1 - w3;
  vec2 s0 = w0 + w1, s1 = w2 + w3, n = vec2(${coarse.nx}.0, ${coarse.ny}.0), a = (i - 0.5 + w1 / s0) / n, b = (i + 1.5 + w3 / s1) / n;
  return AT(uNow);
}
`;
const GROUND_GLSL = `
uniform sampler2DArray tA; uniform vec4 uA; uniform float uAL, uAw, uAn;      // the Alps: west, north, 1/width, 1/height (deg); layer; weight
vec2 alpsAt(vec2 ll) {                                                   // x distance inside the edge (km), y thickness (m)
  vec2 p = vec2(ll.x - uA.x, uA.y - ll.y) * uA.zw; if (p.x < 0.0 || p.y < 0.0 || p.x > 1.0 || p.y > 1.0) return vec2(-16.0, 0.0);
  float l = floor(uAL); return mix(textureLod(tA, vec3(p, l), 0.0).yx, textureLod(tA, vec3(p, min(l + 1.0, uAn)), 0.0).yx, uAL - l);
}
uniform float uKa; uniform sampler2D tH, tI; uniform vec4 uTile; uniform vec3 uH, uI;      // tile: west, north, size (deg); texture windows: offset, scale
vec2 win(vec3 w, vec2 uv) { return (1.0 + (w.xy + uv * w.z) * ${N}.0) / ${N + 2}.0; }
// ice here and now: x signed distance to its edge (km), y thickness (m), z surface (m over that time's sea)
uniform sampler2DArray tNa, tEu; uniform float uNl, uEl, uNn, uEn; uniform vec4 uNb, uEb; float gMap;     // gMap: 1 where a mapped edge replaces the model's
vec2 edgeIn(sampler2DArray t, vec4 box, float lon0, float layers, float l, vec2 ll) {
  float r = 2.0 * ${RE.toFixed(1)} * sin(radians(90.0 - ll.y) * 0.5), a = radians(ll.x - lon0); vec2 p = vec2((r * sin(a) - box.x) / box.z, (box.y + r * cos(a)) / box.w);
  if (p.x < 0.0 || p.y < 0.0 || p.x > 1.0 || p.y > 1.0) return vec2(-127.0, 0.0);
  float i = floor(l); vec2 q = vec2(textureLod(t, vec3(p, i), 0.0).r, textureLod(t, vec3(p, min(i + 1.0, layers - 2.0)), 0.0).r) * 255.0 - 128.0; q += max(q - 90.0, 0.0) * 7.0; return vec2(mix(q.x, q.y, l - i), textureLod(t, vec3(p, layers - 1.0), 0.0).r);
}
vec2 mappedAt(vec2 ll) {
  if (ll.y < 15.0) return vec2(-127.0, 0.0);
  vec2 a = edgeIn(tNa, uNb, ${META.margins.na.lon0.toFixed(1)}, uNn, uNl, ll), b = edgeIn(tEu, uEb, ${META.margins.eu.lon0.toFixed(1)}, uEn, uEl, ll);
  vec2 m = a.y > b.y ? a : b; return m.y == 0.0 && ll.y < 50.0 && ll.x > -170.0 && ll.x < -50.0 ? vec2(-127.0, 1.0) : m;
}
float taper(float H, float d) { float cap = 126.0 * sqrt(max(d, 0.0)), a = max(H, 0.4 * cap); return mix(min(a, cap), a, smoothstep(25.0, 90.0, d)); }   // the model's thickness, brought down to the mapped edge as stiff ice would
// Antarctica: distance to the grounding line and height of the surface on a polar plane (km)
uniform sampler2DArray tSg, tSs; uniform float uSl, uSn; float gSd, gFresh, gOver, gSurf, gNew = 0.0;      // gNew: ice that rests on the ground today and was afloat then
uniform float uF; float gLoss = 0.0, gLive = 50.0, gWas = -127.0;        // the future: step (0 today); ice lost here (m); above 0 while ice is left; today's distance inside the edge
float futAt(vec2 p, float side) {                                        // side: 0 Greenland, 1 Antarctica
  if (p.x <= 0.0 || p.y <= 0.0 || p.x >= 1.0 || p.y >= 1.0) return 0.0; float l = floor(uF), m = min(l + 1.0, ${FL / 2}.0);
  return mix(l < 0.5 ? 0.0 : textureLod(tSs, vec3(p, ${SL}.0 + 2.0 * (l - 1.0) + side), 0.0).r, textureLod(tSs, vec3(p, ${SL}.0 + 2.0 * (m - 1.0) + side), 0.0).r, uF - l);
}
float liveOf(float t0, float L) { return t0 - L + 30.0 * (1.0 - smoothstep(0.0, 15.0, L)); }
vec2 southXY(vec2 ll) { float c = radians(90.0 + ll.y), q = ${SO.e} * cos(c), r = tan(c * 0.5) * pow((1.0 + q) / (1.0 - q), ${SO.e / 2}) / ${SO.kt}, a = radians(ll.x); return r * vec2(sin(a), cos(a)); }
vec3 southAt(vec2 ll, vec2 uv, vec4 c, float h) {
  vec2 xy = southXY(ll), p = vec2(xy.x + ${SO.half.toFixed(1)}, ${SO.half.toFixed(1)} - xy.y) / ${(2 * SO.half).toFixed(1)}; float sd = -127.0, dS = 0.0; gSurf = 0.0;
  if (p.x > 0.0 && p.y > 0.0 && p.x < 1.0 && p.y < 1.0) {
    float l = floor(uSl), m = min(l + 1.0, uSn); vec2 g = vec2(textureLod(tSg, vec3(p, l), 0.0).r, textureLod(tSg, vec3(p, m), 0.0).r) * 255.0 - 128.0; g += max(g - 90.0, 0.0) * 7.0; sd = mix(g.x, g.y, uSl - l);
    gSurf = mix(textureLod(tSs, vec3(p, l), 0.0).r, textureLod(tSs, vec3(p, m), 0.0).r, uSl - l); dS = gSurf - textureLod(tSs, vec3(p, uSn), 0.0).r;
  }
  vec4 q = textureLod(tI, win(uI, uv), 0.0) * 255.0; float d0 = (q.b - 128.0) * 0.5, t0 = q.r * 256.0 + q.g, bed = h + c.x, fl = 0.1148 * t0, now = max(h + t0, fl), z = now, H = t0;
  gSd = sd; gOver = dS - c.x; gFresh = min(sd - 20.0 * (1.0 - smoothstep(0.0, 1.0, uKa)), h > 0.0 ? (gOver - 150.0) * 0.02 : 127.0);      // where ice lies on what is sea or rock today
  if (sd > 0.0) {
    z = now + dS; if (h < 0.0) { float cap = 126.0 * sqrt(sd), fr = 0.13 * max(-bed, 0.0); z = max(z, fr); if (h + t0 <= fl) z = clamp(z, fr + 0.3 * cap * (1.0 - smoothstep(10.0, 40.0, sd)), fr + cap); }
    if (uKa > 0.0) H = max(z - bed, 0.0); else z = now;
  }
  if (uOld > 0.5 && t0 > 0.0 && h < 0.0 && sd <= 0.0) { z = gSurf; H = max(z, 0.0) / 0.1148; gLive = z - 8.0; gNew = smoothstep(0.0, 12.0, -sd) * step(fl + 1.0, h + t0); }      // ice of today that had come afloat, or gone
  if (uF > 0.0) {
    float L = futAt(p, 1.0); if (h > 0.0 && t0 > 0.0) L = min(L, 0.85 * t0); gLoss = L; gLive = liveOf(t0 > 0.0 ? t0 : 50.0, L);
    if (t0 > 0.0) { H = max(t0 - L, 0.0); bool afloat = bed < 0.0 && H * 0.8852 < -bed; z = afloat ? 0.1148 * H : bed + H; gSd = mix(sd, clamp((H * 0.8852 + min(bed, 0.0)) * 0.05, -127.0, 127.0), smoothstep(0.0, 0.3, uF)); }
    if (gLive < 0.0) return vec3(-1.0, 0.0, 0.0);
  }
  return vec3(max(d0, gFresh), H, z);
}
vec3 iceAt(vec2 ll, vec2 uv, vec4 c, vec4 c0, float h) {
  gMap = 0.0; gFresh = -127.0; if (ll.y < -60.0) return southAt(ll, uv, c, h);
  vec2 mp = mappedAt(ll); gMap = mp.y;
  vec4 q = textureLod(tI, win(uI, uv), 0.0) * 255.0;
  float d0 = (q.b - 128.0) * 0.5, t0 = q.r * 256.0 + q.g;                // today's ice at 2 km
  float w = (1.0 - smoothstep(15.0, 70.0, abs(c.z - c0.z))) * (1.0 - smoothstep(3.0, 7.0, uKa));   // today's detail, where and while the margin has not moved
  float s = mix(c.z, d0, w), Hc = max(c.y, 0.0) * smoothstep(-20.0, 60.0, c.z);
  float H = mix(Hc, max(t0 + c.y - c0.y, 0.0), w);
  s = clamp(s, -127.0, 127.0); vec3 own = vec3(s, H, mix(c.w + c.x + Hc, h + c.x + H, w));
  if (uF > 0.0 && ll.y > 58.0 && ll.x > -75.0 && ll.x < -8.0 && d0 > -2.0) {      // Greenland's future
    float r = 2.0 * ${RE.toFixed(1)} * sin(radians(90.0 - ll.y) * 0.5), a = radians(ll.x - ${GB.lon0.toFixed(1)}), L = futAt(vec2(r * sin(a) - ${GB.x0.toFixed(1)}, ${GB.y1.toFixed(1)} + r * cos(a)) / ${GB.w.toFixed(1)}, 0.0);
    gLoss = L; gLive = liveOf(t0, L); gWas = d0; own = vec3(min(d0, gLive * 0.1), max(t0 - L, 0.0), own.z - min(L, t0));
  }
  if (uOld > 0.5 && gMap > 0.5 && d0 > 0.0 && ll.y > 58.0 && ll.x > -75.0 && ll.x < -8.0) { gLive = mp.x; gWas = d0; }      // Greenland's edge behind that of today
  if (gMap <= 0.0) return own;
  float Hm = taper(c.y, mp.x); return mix(own, vec3(mp.x, Hm, c.w + c.x + Hm), gMap);
}
`;
const VS = COARSE_GLSL + GROUND_GLSL + `
uniform float uRelief; attribute float skirt; varying vec2 vUv, vLL; varying vec3 vP;
void main() {
  vUv = uv; vLL = vec2(uTile.x + uv.x * uTile.z, uTile.y - uv.y * uTile.z);
  float a = radians(vLL.x), b = radians(vLL.y), c = cos(b); vec3 n = vec3(c * cos(a), sin(b), -c * sin(a));
  float z = 0.0;
  if (uRelief > 0.0) {
    vec4 f = fieldsAt(vLL); float h = textureLod(tH, win(uH, uv), 0.0).r; vec3 ic = iceAt(vLL, uv, f, fieldsToday(vLL), h);
    vec2 al = alpsAt(vLL); z = max(ic.x > 0.0 ? ic.z : h + f.x + (al.x > 0.0 ? al.y * uAw : 0.0), 0.0) * uRelief;
  }
  vP = n; gl_Position = projectionMatrix * viewMatrix * vec4(n * (1.0 + (z / 1000.0) / ${RE.toFixed(1)} - skirt * uTile.z * 0.0006), 1.0);
}`;
const FS = COARSE_GLSL + GROUND_GLSL + `
uniform sampler2D tS, tC, tM; uniform vec3 uC, uM; uniform vec3 uSun, uCam; uniform float uKmPx, uCoast, uEdge, uTexKm, uTexM, uMtn;
varying vec2 vUv, vLL; varying vec3 vP;
vec3 water(float d) {                                                    // clear water over a pale bed, by depth
  vec3 deep = vec3(0.0065, 0.026, 0.075), shelf = vec3(0.020, 0.085, 0.135), shore = vec3(0.060, 0.170, 0.190);
  return mix(mix(shore, shelf, 1.0 - exp(-d / 18.0)), deep, 1.0 - exp(-max(d - 10.0, 0.0) / 260.0));
}
float relief(vec2 g, float k) {                                          // light from the north-west, 45 degrees high; g: slope east, north
  vec3 n = normalize(vec3(-g * k, 1.0)); return clamp(dot(n, normalize(vec3(-0.5, 0.5, 0.7071))) / 0.7071, 0.0, 1.8);
}
uniform sampler2DArray tG, tK, tB; uniform float uVeg, uShow; uniform vec3 uPal[8];
vec4 spline(sampler2DArray t, vec2 ll) {                                 // as fieldsAt, for the land and climate layers
  vec2 p = vec2(ll.x + 180.0, 90.0 - ll.y) - 0.5, i = floor(p), f = p - i, g = 1.0 - f, w0 = g * g * g / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0, w3 = f * f * f / 6.0, w2 = 1.0 - w0 - w1 - w3;
  vec2 s0 = w0 + w1, s1 = w2 + w3, n = vec2(${LAND.nx}.0, ${LAND.ny}.0), a = (i - 0.5 + w1 / s0) / n, b = (i + 1.5 + w3 / s1) / n; float l0 = floor(uL), l1 = min(l0 + 1.0, uTop), k = uL - l0;
  #define LT(l) (s0.y * (s0.x * textureLod(t, vec3(a, l), 0.0) + s1.x * textureLod(t, vec3(b.x, a.y, l), 0.0)) + s1.y * (s0.x * textureLod(t, vec3(a.x, b.y, l), 0.0) + s1.x * textureLod(t, vec3(b, l), 0.0)))
  vec4 r = LT(l0); return (k > 0.0 ? mix(r, LT(l1), k) : r) * 255.0;
}
vec4 biomeAt(vec2 ll) {                                                  // the likeliest biome's colour, with soft borders between cells, and its share
  vec2 p = vec2(ll.x + 180.0, 90.0 - ll.y) - 0.5, i = floor(p), f = p - i, g = 1.0 - f; int l = int(floor(uL + 0.5)); float a[8]; for (int q = 0; q < 8; q++) a[q] = 0.0; float sh = 0.0;
  vec4 wx = vec4(g.x * g.x * g.x, 4.0 - 6.0 * f.x * f.x + 3.0 * f.x * f.x * f.x, 4.0 - 6.0 * g.x * g.x + 3.0 * g.x * g.x * g.x, f.x * f.x * f.x) / 6.0, wy = vec4(g.y * g.y * g.y, 4.0 - 6.0 * f.y * f.y + 3.0 * f.y * f.y * f.y, 4.0 - 6.0 * g.y * g.y + 3.0 * g.y * g.y * g.y, f.y * f.y * f.y) / 6.0;
  for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) { ivec2 c = ivec2(i) + ivec2(x - 1, y - 1); c.x = (c.x + ${LAND.nx}) % ${LAND.nx}; c.y = clamp(c.y, 0, ${LAND.ny - 1}); vec4 q = texelFetch(tB, ivec3(c, l), 0); float w = wx[x] * wy[y]; a[int(q.r * 255.0 + 0.5)] += w; sh += w * q.g; }
  vec3 s = vec3(0.0); float t = 0.0; for (int q = 0; q < 8; q++) { float w = pow(a[q], 12.0); s += w * uPal[q]; t += w; } return vec4(s / max(t, 1e-9), sh);
}
vec3 heat(float d) {                                                     // temperature against today, deg C; the stops of the legend
  vec3 c = mix(vec3(0.86, 0.86, 0.82), vec3(0.42, 0.66, 0.80), smoothstep(0.3, 3.0, -d)); c = mix(c, vec3(0.10, 0.30, 0.62), smoothstep(3.0, 10.0, -d)); c = mix(c, vec3(0.13, 0.05, 0.33), smoothstep(10.0, 25.0, -d)); return mix(c, vec3(0.80, 0.20, 0.06), smoothstep(0.3, 4.0, d));
}
float level(float c) {                                                   // the sea level at which the ocean gets in, from its code (see pipeline/tiles.py)
  return c < 0.5 ? -1e5 : c > 254.5 ? 1e4 : c > 200.5 ? 50.0 + 7.0 * (c - 201.0) : -150.0 + 2.0 * (c - (c > 100.5 ? 101.0 : 1.0));
}
uniform sampler2DArray tV; uniform sampler2D tP; uniform float uLima;    // the Landsat mosaic of Antarctica: loaded tiles, and which of them serves each place
vec4 limaAt(vec2 ll) {
  vec2 xy = southXY(ll), p = vec2(xy.x - ${LM.x0.toFixed(4)}, ${LM.y1.toFixed(4)} - xy.y) / ${(LM.n * LM.km).toFixed(5)}; if (p.x < 0.0 || p.y < 0.0 || p.x >= ${LN}.0 || p.y >= ${LN}.0) return vec4(0.0);
  vec4 e = floor(texelFetch(tP, ivec2(p), 0) * 255.0 + 0.5); return e.r < 0.5 ? vec4(0.0) : textureLod(tV, vec3((1.0 + fract(p / exp2(e.g)) * ${LM.n}.0) / ${LM.n + 2}.0, e.r - 1.0), 0.0);
}
vec3 lossCol(float L) {                                                  // metres of ice lost (warm) or gained (blue); the stops of the legend
  if (L < 0.0) return mix(vec3(0.52, 0.72, 0.90), vec3(0.10, 0.30, 0.66), smoothstep(20.0, 250.0, -L));
  vec3 c = mix(vec3(0.98, 0.80, 0.56), vec3(0.90, 0.38, 0.12), smoothstep(20.0, 120.0, L)); c = mix(c, vec3(0.62, 0.07, 0.10), smoothstep(120.0, 400.0, L)); return mix(c, vec3(0.24, 0.02, 0.12), smoothstep(400.0, 1200.0, L));
}
uniform float uThin;
bool polder(float h, float c) { return h < 0.0 && (c == 76.0 || c == 176.0); }      // ground below the sea, dry behind a barrier that is about as high as the sea of today
float seaToday(vec2 p) {
  float c = floor(texture2D(tS, p).r * 255.0 + 0.5), h = texture2D(tH, p).r; return uF > 0.0 && polder(h, c) ? 0.0 : step(max(h, level(c)), 0.0);
}
float surfAt(vec2 ll) {                                                   // the ice surface through a cubic B-spline, for smooth shading
  vec2 xy = southXY(ll), n = vec2(${SO.hn}.0), p = vec2(xy.x + ${SO.half.toFixed(1)}, ${SO.half.toFixed(1)} - xy.y) / ${(2 * SO.half).toFixed(1)} * n - 0.5, i = floor(p), f = p - i, g = 1.0 - f, w0 = g * g * g / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0, w3 = f * f * f / 6.0, w2 = 1.0 - w0 - w1 - w3;
  vec2 s0 = w0 + w1, s1 = w2 + w3, a = (i - 0.5 + w1 / s0) / n, b = (i + 1.5 + w3 / s1) / n; float l0 = floor(uSl), l1 = min(l0 + 1.0, uSn);
  #define ST(l) (s0.y * (s0.x * textureLod(tSs, vec3(a, l), 0.0).r + s1.x * textureLod(tSs, vec3(b.x, a.y, l), 0.0).r) + s1.y * (s0.x * textureLod(tSs, vec3(a.x, b.y, l), 0.0).r + s1.x * textureLod(tSs, vec3(b, l), 0.0).r))
  return mix(ST(l0), ST(l1), uSl - l0);
}
void main() {
  vec3 n = normalize(vP), v = normalize(uCam - n); float mu = max(dot(n, v), 0.0);
  vec4 c = fieldsAt(vLL), c0 = fieldsToday(vLL); float dB = c.x;
  vec2 uvh = win(uH, vUv); float h = texture2D(tH, uvh).r, code = floor(texture2D(tS, uvh).r * 255.0 + 0.5);
  bool lakes = code > 100.5 && code < 200.5; float lev = level(code);
  float today = uF > 0.0 && polder(h, code) ? 1.0 : max(h, lev), rel = today + dB;      // height over the sea where the sea can come in; barriers are known to a metre
  // slopes from the elevation tile, over a pixel or a cell, whichever is larger
  float coslat = max(cos(radians(vLL.y)), 0.02), stepKm = max(uTexKm, uKmPx * 0.8), px = stepKm / uTexKm / ${N + 2}.0;
  vec2 g = vec2(texture2D(tH, uvh + vec2(px, 0.0)).r - texture2D(tH, uvh - vec2(px, 0.0)).r, texture2D(tH, uvh - vec2(0.0, px)).r - texture2D(tH, uvh + vec2(0.0, px)).r) / (2000.0 * stepKm);
  g.x /= coslat; float lift = mix(1.6, 5.0, smoothstep(0.6, 12.0, uKmPx));
  // land
  float shade = relief(g, lift); vec3 col = texture2D(tC, win(uC, vUv)).rgb * shade * 1.42;
  if (uVeg > 0.0 && uL < uNow) col = min(col * exp2((spline(tG, vLL).rgb * ${LS.gain[1].toFixed(7)} + ${LS.gain[0].toFixed(7)}) * uVeg), vec3(0.95));      // the colour of the time
  if (uShow > 0.5 && uShow < 1.5) { vec4 b = biomeAt(vLL); col = mix(col, b.rgb * mix(0.55, 1.0, clamp(shade, 0.0, 1.2)), mix(0.42, 0.9, smoothstep(0.35, 0.8, b.a))); }
  // sea, and basins cut off from it
  float aa = clamp(fwidth(rel), 0.02, 5.0),                               // capped: a steep hillside is not a shore
     fa = uF + uOld > 0.0 ? max(aa, 0.834) : aa,                                // heights are whole metres: while the sea climbs through one, the cell fills by degrees
     sea = 1.0 - smoothstep(-fa * 0.6, fa * 0.6, min(rel, 60.0)), drowned = uF > 0.0 ? clamp(sea - 1.0 + smoothstep(-aa * 0.6, aa * 0.6, min(today, 60.0)), 0.0, 1.0) : 0.0;
  float depth = max(-(h + dB), 0.0), bay = lakes && sea < 0.5 ? smoothstep(3.0, 7.0, lev - h) : 0.0;
  vec3 wat = water(mix(max(lev - h, 0.0) + 25.0, depth, sea)) * mix(1.0, relief(g, 2.0), 0.35 * exp(-depth / 2500.0));
  vec3 hv = normalize(uSun + v); wat += vec3(0.9, 0.95, 1.0) * (0.012 * pow(max(dot(n, hv), 0.0), 60.0) + 0.05 * pow(max(dot(n, hv), 0.0), 600.0)) * step(0.3, uKmPx);
  col = mix(col, wat, max(sea, bay)); col = mix(col, vec3(0.03, 0.30, 0.86), 0.62 * smoothstep(0.1, 0.6, drowned) * uThin);
  // mountain glaciers as mapped: each range at its largest, not all at one date.  A frost over the land rather than solid ice, gone by 14 ka
  vec2 mt = texture2D(tM, win(uM, vUv)).rg; float cov = mt.g, share = clamp((mt.r - 0.5) * clamp(uTexM / uKmPx, 1.0, 6.0) + 0.5, 0.0, 1.0), then = smoothstep(14.0, 18.0, uKa) * (1.0 - smoothstep(57.0, 71.0, uKa)) * uMtn;
  col = mix(col, vec3(0.74, 0.83, 0.92) * mix(0.42, 1.0, clamp(relief(g, lift) / 1.3, 0.0, 1.0)), 0.74 * share * then * (1.0 - sea));      // in the Alps the moving ice takes over and only the line stays
  // the Alpine icefield
  vec2 al = alpsAt(vLL); float la = max(fwidth(al.x), 0.01), alp = smoothstep(-la * 0.6, la * 0.6, al.x) * uAw;
  if (alp > 0.0) {
    float e = stepKm / 111.195; vec2 gt = vec2(alpsAt(vLL + vec2(e, 0.0)).y - alpsAt(vLL - vec2(e, 0.0)).y, alpsAt(vLL + vec2(0.0, e)).y - alpsAt(vLL - vec2(0.0, e)).y) / (2000.0 * stepKm); gt.x /= coslat;
    vec3 firn = mix(vec3(0.46, 0.57, 0.66), vec3(0.82, 0.87, 0.92), smoothstep(700.0, 2000.0, h + al.y));              // bare ice low down, snow above
    col = mix(col, min(firn * mix(0.50, 1.0, clamp(relief(g + gt, lift * 1.3) / 1.2, 0.0, 1.15)), vec3(0.93)), alp);
  }
  // ice
  vec3 ic = iceAt(vLL, vUv, c, c0, h); bool seam = abs(vLL.y + 60.0) < 2.0 * fwidth(vLL.y); float ia = seam ? 0.01 : max(fwidth(ic.x), 0.01), shore = 0.0, ice = smoothstep(-ia * 0.6, ia * 0.6, ic.x) * mix(1.0, uAw, gMap);      // the small ice caps of today are in the satellite picture
  float gone = 0.0; vec3 left = vec3(0.0);                                // ice of today that has melted: open water or bare ground
  if (uF + uOld > 0.0) { float ga = max(fwidth(gLive), 0.01); gone = 1.0 - smoothstep(-ga * 0.6, ga * 0.6, gLive); left = h + dB < 0.0 ? water(-(h + dB)) : vec3(0.150, 0.125, 0.100) * shade * 1.2; }
  if (vLL.y < -60.0) {
    vec2 dx = dFdx(vLL) * vec2(coslat, 1.0) * 111195.0, dy = dFdy(vLL) * vec2(coslat, 1.0) * 111195.0; float zs = surfAt(vLL), zx = dFdx(zs), zy = dFdy(zs), det = dx.x * dy.y - dx.y * dy.x;
    vec2 gi = abs(det) > 1e-6 ? vec2(zx * dy.y - zy * dx.y, zy * dx.x - zx * dy.x) / det : vec2(0.0); gi *= min(1.0, 0.05 / max(length(gi), 1e-5)); float sh = mix(0.62, 1.0, relief(gi, 17.0) / 1.2);
    vec3 snow = vec3(0.68, 0.72, 0.77); vec4 L = uLima > 0.5 ? limaAt(vLL) : vec4(snow / vec3(1.08, 1.12, 0.95), ice); float fa = seam ? 0.01 : max(fwidth(gFresh), 0.01), fresh = smoothstep(-fa * 0.6, fa * 0.6, gFresh);
    L.rgb = mix(L.rgb, vec3(0.34, 0.58, 0.72) * (0.35 + 0.8 * dot(L.rgb, vec3(0.33))), 0.62 * gNew); shore = smoothstep(0.12, 0.5, fwidth(L.a)); col = mix(col, left, gone * L.a); L.a *= 1.0 - gone; fresh *= 1.0 - gone;
    col = mix(col, min(L.rgb * vec3(1.08, 1.12, 0.95), vec3(0.97)) * sh, L.a);                          // the picture, toned to the snow elsewhere
    float over = fresh * max(1.0 - L.a, smoothstep(80.0, 300.0, abs(gOver))); col = mix(col, snow * sh, over); ice = max(L.a, fresh);      // ice where there is none now, or thick enough to bury what the picture shows
    float e = (1.0 - smoothstep(0.0, 1.4, abs(gFresh) / fa)) * (1.0 - L.a) * (1.0 - gone) + (1.0 - smoothstep(0.0, 1.4, abs(gSd) / max(fwidth(gSd), 0.01))) * L.a * step(h, 0.0) * (1.0 - smoothstep(9.0, 16.0, uKmPx));      // the edge, and the line where the ice comes afloat
    col = mix(col, vec3(0.20, 0.36, 0.52), 0.42 * e * uEdge);
  } else if (ice > 0.0 || gone > 0.0) {
    col = mix(col, left, gone * smoothstep(-0.4, 0.4, gWas));
    vec2 dx = dFdx(vLL) * vec2(coslat, 1.0) * 111195.0, dy = dFdy(vLL) * vec2(coslat, 1.0) * 111195.0; float zs = mix(c.w + c.x + max(c.y, 0.0), ic.z, gMap), zx = dFdx(zs), zy = dFdy(zs), det = dx.x * dy.y - dx.y * dy.x;
    vec2 gi = abs(det) > 1e-6 ? vec2(zx * dy.y - zy * dx.y, zy * dx.x - zx * dy.x) / det : vec2(0.0); gi *= min(1.0, 0.05 / max(length(gi), 1e-5));
    float bare = exp(-max(ic.x, 0.0) / 28.0) * smoothstep(1600.0, 200.0, ic.y);   // darker, bluer ice toward the margin, where summer strips the snow
    vec3 snow = mix(vec3(0.80, 0.85, 0.90), vec3(0.44, 0.55, 0.64), 0.75 * bare) * mix(0.62, 1.0, relief(gi, 17.0) / 1.2);
    col = mix(col, min(snow, vec3(0.93)), ice);
    float e = 1.0 - smoothstep(0.0, 1.4, abs(ic.x) / ia); col = mix(col, vec3(0.30, 0.42, 0.52), 0.35 * e * uEdge);
  }
  if (uF > 0.0) { float lum = clamp(dot(col, vec3(0.3, 0.6, 0.1)) * 1.35, 0.0, 1.1); col = mix(col, lossCol(gLoss) * lum, 0.80 * uThin * ice * (1.0 - gone) * smoothstep(8.0, 45.0, abs(gLoss))); }
  float cw = max(fwidth(cov), 0.004), rim = (1.0 - smoothstep(0.5, 1.5, abs(cov - 0.5) / cw)) * (1.0 - smoothstep(1.2, 5.0, uKmPx)) * then * (1.0 - ice) * (1.0 - sea);
  col = mix(col, mix(vec3(0.62, 0.84, 1.0), vec3(0.03, 0.17, 0.36), alp), 0.75 * rim);
  if (uShow > 1.5) {                                                     // temperature: faint where the change is within twice its spread
    vec4 k = spline(tK, vLL); float dt = k.r * ${LS.dT[1].toFixed(4)} + ${LS.dT[0].toFixed(4)}, sd = k.g * ${LS.sd[1].toFixed(4)}; if (uL > uNow - 0.001) dt = 0.0;
    float grey = dot(col, vec3(0.3, 0.6, 0.1)); col = mix(vec3(grey), heat(dt) * (0.62 + 0.55 * min(grey * 1.6, 0.8)), mix(0.35, 0.86, smoothstep(0.7, 1.3, abs(dt) / max(2.0 * sd, 0.05))));
  }
  // today's coastline, for orientation, wherever the sea has been elsewhere
  if (uCoast > 0.0) {
    vec2 q = vec2(max(uKmPx * 0.75, uTexKm * 0.5) / uTexKm / ${N + 2}.0, 0.0); float here = step(today, 0.0), moved = uF > 0.0 ? smoothstep(0.0, 0.4, uRise) : smoothstep(1.0, 8.0, abs(dB));      // a line where the neighbours differ, not wherever the ground is near zero
    float l = vLL.y < -60.0 ? shore * moved : min(abs(seaToday(uvh + q.xy) - here) + abs(seaToday(uvh - q.xy) - here) + abs(seaToday(uvh + q.yx) - here) + abs(seaToday(uvh - q.yx) - here), 1.0) * moved * (uF > 0.0 ? 1.0 - smoothstep(-0.4, 0.4, gWas) : 1.0);
    col = mix(col, vLL.y < -60.0 ? vec3(0.88, 0.50, 0.20) : vec3(1.0, 0.74, 0.42), 0.5 * l * uCoast * (1.0 - smoothstep(5.0, 25.0, uKmPx) * 0.5));
  }
  // light: a soft sun over the viewer's shoulder, so no part of the Earth in view is in darkness; air thickens toward the edge
  float day = 0.42 + 0.66 * max(dot(n, uSun), 0.0), far = smoothstep(0.02, 0.6, length(uCam) - 1.0), edge = pow(1.0 - mu, 3.0);
  col *= mix(1.0, day, far); col = mix(col, vec3(0.20, 0.42, 0.78) * (0.55 + 0.45 * day), (0.05 + 0.62 * edge) * mix(0.35, 1.0, far));
  gl_FragColor = vec4(col, 1.0);
  #include <colorspace_fragment>
}`;
const patch = (() => {                                                // a 48 x 48 grid with a skirt that hides steps between levels
  const n = 48, uv = [], sk = [], idx = [], at = (i, j) => j * (n + 1) + i;
  for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) { uv.push(i / n, j / n); sk.push(0); }
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) idx.push(at(i, j), at(i, j + 1), at(i + 1, j), at(i + 1, j), at(i, j + 1), at(i + 1, j + 1));
  const rim = []; for (let i = 0; i < n; i++) rim.push(at(i, 0)); for (let j = 0; j < n; j++) rim.push(at(n, j)); for (let i = n; i > 0; i--) rim.push(at(i, n)); for (let j = n; j > 0; j--) rim.push(at(0, j));
  const b = sk.length; rim.forEach(k => { uv.push(uv[2 * k], uv[2 * k + 1]); sk.push(1); });
  rim.forEach((k, i) => { const j = (i + 1) % rim.length; idx.push(k, rim[j], b + i, b + i, rim[j], b + j); });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(sk.length * 3), 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setAttribute('skirt', new THREE.Float32BufferAttribute(sk, 1)); g.setIndex(idx); return g;
})();

/* ---- the tile tree ---- */
const nodes = new Map(); let inFlight = 0, queue = [], frameNo = 0, failed = 0;
function node(z, x, y) {
  const k = `${z}/${x}_${y}`; let n = nodes.get(k); if (n) return n;
  const s = 180 / 2 ** z; n = { k, z, x, y, s, west: -180 + x * s, north: 90 - y * s, tex: {}, state: {}, used: 0, mesh: null };
  const pts = []; for (const a of [0, .5, 1]) for (const b of [0, .5, 1]) pts.push(dirOf(n.west + a * s, n.north - b * s));
  n.c = pts.reduce((p, q) => p.add(q), new THREE.Vector3()).multiplyScalar(1 / 9); n.r = Math.max(...pts.map(p => p.distanceTo(n.c))) + 0.003; if (z === 0) { n.c.set(0, 0, 0); n.r = 1.01; }
  nodes.set(k, n); return n;
}
const parent = n => n.z ? node(n.z - 1, n.x >> 1, n.y >> 1) : null;
const TEXTURE = {
  h: async u => {
    const d = await pool('h', u), t = new THREE.DataTexture(d.h, d.w, d.w, THREE.RedFormat, THREE.HalfFloatType); t.internalFormat = 'R16F'; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true;
    let s = ZERO_S; if (d.s) { s = new THREE.DataTexture(d.s, d.w, d.w, THREE.RedFormat, THREE.UnsignedByteType); s.unpackAlignment = 1; s.needsUpdate = true; } t.unpackAlignment = 1;
    return { t, s, cpu: d };
  },
  i: async u => { const d = await pool('raw', u), t = new THREE.DataTexture(new Uint8Array(d.px.buffer), d.w, d.ht, THREE.RGBAFormat, THREE.UnsignedByteType); t.needsUpdate = true; return { t, cpu: d }; },
  m: async u => { const d = await pool('m', u), t = new THREE.DataTexture(d.s, d.w, d.w, THREE.RGFormat, THREE.UnsignedByteType); t.unpackAlignment = 1; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return { t, cpu: d }; },
  c: async u => {
    const r = await fetch(u); if (!r.ok) throw new Error(u); const b = await createImageBitmap(await r.blob()), t = new THREE.Texture(b);
    t.colorSpace = THREE.SRGBColorSpace; t.flipY = false; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = 8; t.needsUpdate = true; return { t };
  },
};
function want(n, kind, pri) { if (!n.state[kind] && HAS[kind].has(n.k)) { n.state[kind] = 'queued'; queue.push({ n, kind, pri }); } }
function pump() {
  if (!queue.length) return; queue.sort((a, b) => b.pri - a.pri);
  while (inFlight < 12 && queue.length) {
    const { n, kind } = queue.pop(); inFlight++; n.state[kind] = 'loading';
    TEXTURE[kind](urlOf(kind, n.k)).then(r => { n.tex[kind] = r; n.state[kind] = 'ready'; }, e => { n.state[kind] = 'failed'; failed++; console.warn('tile', n.k, kind, e.message); }).finally(() => { inFlight--; dirty = true; });
  }
}
function best(n, kind) {                                              // this tile's texture or its nearest loaded ancestor's, and the window on it
  let ox = 0, oy = 0, sc = 1;
  for (let m = n; m; m = parent(m)) { if (m.tex[kind]) return [m.tex[kind], ox, oy, sc, m.z, m]; ox = (ox + (m.x & 1)) / 2; oy = (oy + (m.y & 1)) / 2; sc /= 2; }
  return null;
}
const tiles = new THREE.Group(); scene.add(tiles);
function dress(n) {
  if (!n.mesh) {
    n.mesh = new THREE.Mesh(patch, new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms: { ...U, tH: { value: null }, tS: { value: ZERO_S }, tI: { value: NO_ICE }, tC: { value: GREY }, tM: { value: ZERO_S }, uM: { value: new THREE.Vector3(0, 0, 1) }, uTexM: { value: 1 }, uH: { value: new THREE.Vector3(0, 0, 1) }, uI: { value: new THREE.Vector3(0, 0, 1) }, uC: { value: new THREE.Vector3(0, 0, 1) }, uTile: { value: new THREE.Vector4(n.west, n.north, n.s, n.z) }, uTexKm: { value: 1 } } }));
    n.mesh.frustumCulled = false; tiles.add(n.mesh);
  }
  const u = n.mesh.material.uniforms, h = best(n, 'h'), c = best(n, 'c'); if (!h) { n.mesh.visible = false; return; }
  u.tH.value = h[0].t; u.tS.value = h[0].s; u.uH.value.set(h[1], h[2], h[3]); u.uTexKm.value = 180 / 2 ** h[4] / N * 111.195;
  if (c) { u.tC.value = c[0].t; u.uC.value.set(c[1], c[2], c[3]); }
  // no ice tile at a level where one was looked for means no ice there today; while it loads, the ancestor stands in
  const i = best(n, 'i'), here = n.z > 4 ? parent(n) : n; if (i && HAS.i.has(here.k)) { u.tI.value = i[0].t; u.uI.value.set(i[1], i[2], i[3]); } else u.tI.value = NO_ICE;
  const m = HAS.m.has(n.k) && best(n, 'm'); if (m) { u.tM.value = m[0].t; u.uM.value.set(m[1], m[2], m[3]); u.uTexM.value = 180 / 2 ** m[4] / N * 111.195; } else u.tM.value = ZERO_S;
  n.mesh.visible = true;
}
/* ---- the picture of Antarctica (LIMA, 240 m) on its own polar plane: the tiles in view sit in one array texture, a small table says which serves where ---- */
const lima = (() => {
  const CAP = Math.max(screen.width, screen.height) < 1000 ? 40 : 64, T = LM.n + 2, has = Object.values(LM.tiles).map(l => new Set(l)), gl = renderer.getContext(), raw = gl.createTexture(), tex = new THREE.DataArrayTexture(null, T, T, CAP), tab = new Uint8Array(LN * LN * 4), table = new THREE.DataTexture(tab, LN, LN, THREE.RGBAFormat, THREE.UnsignedByteType);
  renderer.state.bindTexture(gl.TEXTURE_2D_ARRAY, raw); gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.SRGB8_ALPHA8, T, T, CAP);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, k, v);
  Object.assign(renderer.properties.get(tex), { __webglTexture: raw, __webglInit: true }); U.tV.value = tex; U.tP.value = table; table.needsUpdate = true;
  const at = new Map(), free = Array.from({ length: CAP }, (_, i) => CAP - 1 - i), top = LM.levels - 1, geo = new Map(), key = (l, x, y) => `${l}/${x}_${y}`; let going = 0, asked = [], sum = '';
  const ground = (x, y) => { const r = Math.hypot(x, y), t = r * SO.kt; let c = 2 * Math.atan(t); for (let i = 0; i < 4; i++) { const q = SO.e * Math.cos(c); c = 2 * Math.atan(t * ((1 - q) / (1 + q)) ** (SO.e / 2)); } return dirOf(Math.atan2(x, y) / RAD, c / RAD - 90); };
  const shape = (l, x, y, k) => { let g = geo.get(k); if (!g) { const w = LM.n * LM.km * 2 ** l, p = []; for (const a of [0, .5, 1]) for (const b of [0, .5, 1]) p.push(ground(LM.x0 + (x + a) * w, LM.y1 - (y + b) * w)); const c = p.reduce((a, b) => a.add(b), new THREE.Vector3()).multiplyScalar(1 / 9); g = { c, r: Math.max(...p.map(q => q.distanceTo(c))) + 0.003 }; geo.set(k, g); } return g; };
  function need(l, x, y) { const k = key(l, x, y), t = at.get(k); if (t) { t.used = frameNo; return; } if (has[l].has(`${x}_${y}`)) asked.push([l, k]); }
  function fetchSome() {
    asked.sort((a, b) => b[0] - a[0]);
    for (const [, k] of asked) {
      if (going >= 6) break; if (at.has(k)) continue;
      let layer = free.pop(); if (layer === undefined) { let old = null; for (const [q, t] of at) if (t.ready && t.used < frameNo && q[0] !== String(top) && (!old || t.used < at.get(old).used)) old = q; if (!old) break; layer = at.get(old).layer; at.delete(old); sum = ''; }
      const t = { layer, used: frameNo, ready: false }; at.set(k, t); going++; inFlight++;
      fetch(`data/s/${k}.webp?v=${TL.stamp || 0}`).then(r => { if (!r.ok) throw new Error(r.status); return r.blob(); }).then(b => createImageBitmap(b, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' })).then(b => {
        renderer.state.bindTexture(gl.TEXTURE_2D_ARRAY, raw); for (const [q, v] of [[gl.UNPACK_FLIP_Y_WEBGL, false], [gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false], [gl.UNPACK_ALIGNMENT, 4]]) gl.pixelStorei(q, v);
        gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, layer, T, T, 1, gl.RGBA, gl.UNSIGNED_BYTE, b); b.close(); t.ready = true;
      }).catch(e => { t.failed = true; failed++; console.warn('picture', k, e.message); }).finally(() => { going--; inFlight--; dirty = true; });
    }
  }
  function update(pos, R, pxAng) {                                    // after the frustum is set
    if (Math.asin(clamp(pos.y / R, -1, 1)) / RAD - Math.acos(1 / R) / RAD > -60) return;                    // Antarctica is behind the horizon
    let leaves, f = 1; const hor = 1 / R;
    const walk = (l, x, y) => {
      const k = key(l, x, y); if (l < top) { const g = shape(l, x, y, k); if (g.c.dot(pos) / R + g.r < hor) return; _sph.set(g.c, g.r); if (!frustum.intersectsSphere(_sph)) return; if (!has[l].has(`${x}_${y}`)) { leaves.push([l, x, y, null]); return; }
        if (l === 0 || LM.km * 2 ** l / RE < 1.15 * f * Math.max(g.c.distanceTo(pos) - g.r, R - 1) * pxAng) { leaves.push([l, x, y, k]); return; } }
      for (let b = 0; b < 2; b++) for (let a = 0; a < 2; a++) walk(l - 1, 2 * x + a, 2 * y + b);
    };
    do { leaves = []; walk(top, 0, 0); f *= 1.35; } while (leaves.filter(q => q[3]).length > CAP - 10 && f < 40);
    asked = []; need(top, 0, 0); const root = at.get(key(top, 0, 0)); let s = root?.ready ? 'r' : '';
    for (const q of leaves) { if (q[3]) need(q[0], q[1], q[2]); let [l, x, y] = q; q.src = null; if (q[3]) for (; l <= top; l++, x >>= 1, y >>= 1) { const t = at.get(key(l, x, y)); if (t?.ready) { t.used = frameNo; q.src = [t.layer + 1, l]; break; } } s += `|${q[0]},${q[1]},${q[2]}:${q.src}`; }
    fetchSome(); if (!root?.ready) return; U.uLima.value = 1; if (s === sum) return; sum = s;
    for (let i = 0; i < tab.length; i += 4) { tab[i] = root.layer + 1; tab[i + 1] = top; }
    for (const q of leaves) { const n = 1 << q[0], v = q.src || [0, 0]; for (let y = q[2] * n; y < (q[2] + 1) * n; y++) for (let x = q[1] * n; x < (q[1] + 1) * n; x++) { const i = (y * LN + x) * 4; tab[i] = v[0]; tab[i + 1] = v[1]; } }
    table.needsUpdate = true;
  }
  return { update, at, CAP };
})();
const frustum = new THREE.Frustum(), _m = new THREE.Matrix4(), _sph = new THREE.Sphere(), _q = new THREE.Vector3(); let shown = [];
function selectTiles() {
  frameNo++; for (const n of shown) n.mesh && (n.mesh.visible = false); shown = []; queue = queue.filter(q => { q.n.state[q.kind] = undefined; return false; });
  frustum.setFromProjectionMatrix(_m.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
  const eye = camera.position, R = eye.length(), [clon, clat] = llOf(eye), pxAng = 2 * Math.tan(camera.fov * RAD / 2) / (canvas.clientHeight * pr), hor = 1 / R;
  const walk = n => {
    const dl = ((clon - (n.west + n.s / 2) + 540) % 360) - 180, lon = n.west + n.s / 2 + clamp(dl, -n.s / 2, n.s / 2), lat = clamp(clat, n.north - n.s, n.north), near = dirOf(lon, lat, _q);
    if (n.z > 1 && near.dot(eye) / R < hor - 0.02 && n.c.dot(eye) / R + n.r < hor) return;        // behind the horizon
    _sph.set(n.c, n.r); if (!frustum.intersectsSphere(_sph)) return;
    n.used = frameNo; const dist = Math.max(near.distanceTo(eye), R - 1), texel = n.s / N * RAD, coarseEnough = texel < 1.4 * dist * pxAng;
    want(n, 'h', n.z * 10 + dist); want(n, 'c', n.z * 10 + dist + 1); want(n, 'i', n.z * 10 + dist); want(n, 'm', n.z * 10 + dist);
    if (!coarseEnough && n.z < 5 && n.tex.h) { for (let j = 0; j < 2; j++) for (let i = 0; i < 2; i++) walk(node(n.z + 1, n.x * 2 + i, n.y * 2 + j)); return; }
    dress(n); shown.push(n);
  };
  walk(node(0, 0, 0)); walk(node(0, 1, 0)); pump(); lima.update(eye, R, pxAng);
  if (ka <= KMAX && cam.dist * RE < 5500) for (const [k, lo, la] of [['na', -100, 60], ['eu', 30, 65]]) if (!edges[k].fine && !edges[k].busy && dirOf(lo, la, _q).dot(eye) / R > 0.66) { edges[k].busy = true; loadEdge(k, true).then(t => { useSet(); if (probe) probe.g = null; dirty = true; }, e => console.warn('edge', e)); }
  if (ka <= KMAX && !alps.fine && !alps.busy && cam.dist * RE < 3600 && Math.hypot(clat - 46.5, (((clon - 10.5 + 540) % 360) - 180) * 0.7) < 14) { alps.busy = true; loadAlps(true).then(t => { useSet(); if (probe) probe.g = null; dirty = true; }, e => console.warn('alps', e)); }
  if (nodes.size > 420) for (const [k, n] of [...nodes].sort((a, b) => a[1].used - b[1].used).slice(0, nodes.size - 340)) {
    if (n.z < 2 || n.used === frameNo || Object.values(n.state).includes('loading')) continue;
    for (const t of Object.values(n.tex)) { t.t.image?.close?.(); t.t.dispose(); if (t.s && t.s !== ZERO_S) t.s.dispose(); }
    if (n.mesh) { tiles.remove(n.mesh); n.mesh.material.dispose(); } nodes.delete(k);
  }
}

/* ---- air and stars ---- */
const air = new THREE.Mesh(new THREE.SphereGeometry(1.028, 128, 64), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.BackSide, blending: THREE.AdditiveBlending, uniforms: U,
  vertexShader: 'varying vec3 vW; void main(){ vW = position; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }',
  fragmentShader: `uniform vec3 uCam, uSun; varying vec3 vW;
  void main() { vec3 d = normalize(vW - uCam); float t = -dot(uCam, d); vec3 p = uCam + d * t; float h = (length(p) - 1.0) * ${RE.toFixed(1)};
    float a = exp(-max(h, 0.0) / 26.0) * 0.75 * (0.45 + 0.55 * max(dot(normalize(p), uSun) + 0.35, 0.0)); gl_FragColor = vec4(mix(vec3(0.20, 0.45, 0.95), vec3(0.45, 0.66, 1.0), exp(-max(h, 0.0) / 9.0)) * a, 1.0);
    #include <colorspace_fragment>
  }` })); scene.add(air);
const sky = new THREE.Group(); scene.add(sky); let moving; const moves = new Promise(r => { moving = r; });      // resolved when the time slider works
(async () => {
  while (!document.body.classList.contains('on')) await new Promise(r => setTimeout(r, 50));
  const st = await fetch('data/sky_stars.json').then(r => r.json()), n = st.stars.length, p = new Float32Array(n * 3), c = new Float32Array(n * 4), v = new THREE.Vector3();
  st.stars.forEach(([ra, de, m, bv], i) => { dirOf(ra, de, v).multiplyScalar(40); p.set([v.x, v.y, v.z], i * 3); const w = clamp((bv + 0.3) / 1.9, 0, 1); c.set([mix(.72, 1, Math.min(1, w * 2)), mix(.82, .72, w), mix(1, .45, w), m], i * 4); });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('aS', new THREE.BufferAttribute(c, 4));
  const pts = new THREE.Points(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uPr: { value: 1 } },
    vertexShader: 'attribute vec4 aS; uniform float uPr; varying vec3 vC; void main(){ float f = pow(10.0, -0.4 * (aS.w - 2.0)); vC = aS.rgb * clamp(sqrt(f), 0.10, 1.0); gl_PointSize = uPr * clamp(1.1 + 1.3 * sqrt(f), 1.2, 4.0); gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'varying vec3 vC; void main(){ float r = length(gl_PointCoord - 0.5) * 2.0; gl_FragColor = vec4(vC * smoothstep(1.0, 0.2, r), 1.0); }' }));
  pts.frustumCulled = false; pts.onBeforeRender = () => { pts.material.uniforms.uPr.value = pr; }; sky.add(pts);
  await moves; const mw = await new THREE.TextureLoader().loadAsync('data/sky_mw.webp'); mw.colorSpace = THREE.SRGBColorSpace; mw.wrapS = THREE.RepeatWrapping;
  const m = new THREE.Mesh(new THREE.SphereGeometry(45, 48, 32), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: { t: { value: mw } }, vertexShader: 'varying vec3 vD; void main(){ vD = position; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform sampler2D t; varying vec3 vD; void main(){ vec3 d = normalize(vD); float ra = atan(-d.z, d.x), de = asin(d.y); gl_FragColor = vec4(textureLod(t, vec2(fract(0.5 - ra / 6.2831853), 0.5 + de / 3.1415927), 0.0).rgb * 0.11 + vec3(0.0012, 0.0016, 0.003), 1.0);
    #include <colorspace_fragment>
    }` })); m.renderOrder = -2; m.frustumCulled = false; sky.add(m); dirty = true;
})().catch(e => console.warn('sky', e));

/* ---- the camera: a place on the ground looked at from a distance, with a heading and a tilt; north stays up unless turned ---- */
const cam = { lon: 5, lat: 42, dist: 3.4, head: 0, tilt: 0 }; let laid = false, fly = null, dirty = true, spin = true, pr = 1;
const MIN_D = 45 / RE, MAX_D = 7;
const wrap = l => ((l + 540) % 360 + 360) % 360 - 180;
const tiltMax = () => mix(68, 0, smooth(0.12, 1.4, cam.dist));
const _n = new THREE.Vector3(), _e = new THREE.Vector3(), _no = new THREE.Vector3(), _up = new THREE.Vector3(), _bk = new THREE.Vector3();
function placeCamera() {
  cam.lat = clamp(cam.lat, -89, 89); cam.lon = wrap(cam.lon); cam.dist = clamp(cam.dist, MIN_D, MAX_D); cam.tilt = clamp(cam.tilt, 0, tiltMax());
  dirOf(cam.lon, cam.lat, _n); _e.set(-Math.sin(cam.lon * RAD), 0, -Math.cos(cam.lon * RAD)); _no.crossVectors(_n, _e);
  const a = cam.head * RAD, t = cam.tilt * RAD; _up.copy(_no).multiplyScalar(Math.cos(a)).addScaledVector(_e, Math.sin(a));       // the direction at the top of the view
  _bk.copy(_n).multiplyScalar(Math.cos(t)).addScaledVector(_up, -Math.sin(t));
  camera.position.copy(_n).addScaledVector(_bk, cam.dist); camera.up.copy(_up).multiplyScalar(Math.cos(t)).addScaledVector(_n, Math.sin(t)); camera.lookAt(_n);
  const alt = camera.position.length() - 1; camera.near = Math.max(alt * 0.2, 0.0004); camera.far = 60; camera.updateProjectionMatrix(); camera.updateMatrixWorld();
  U.uCam.value.copy(camera.position); U.uKmPx.value = 2 * Math.tan(camera.fov * RAD / 2) * Math.max(alt, cam.dist * 0.6) * RE / (canvas.clientHeight * pr || 1);
  U.uSun.value.copy(camera.position).normalize().addScaledVector(_up, 0.42).addScaledVector(_q.crossVectors(_up, _n), -0.5).normalize();
}
const _ray = new THREE.Raycaster(), _nd = new THREE.Vector2(), _globe = new THREE.Sphere(new THREE.Vector3(), 1);
function groundUnder(x, y) {                                          // lon/lat of the ground at a point of the screen, or null beyond the edge
  const r = canvas.getBoundingClientRect(); _nd.set((x - r.left) / r.width * 2 - 1, 1 - (y - r.top) / r.height * 2); _ray.setFromCamera(_nd, camera);
  const p = _ray.ray.intersectSphere(_globe, _q); return p ? llOf(p) : null;
}
function hold(ll, x, y) {                                             // turn the Earth so that this place is under this point of the screen
  for (let k = 0; k < 6; k++) { const g = groundUnder(x, y); if (!g) return; const a = wrap(ll[0] - g[0]), b = ll[1] - g[1]; if (Math.abs(a) + Math.abs(b) < 1e-5) return; cam.lon += a; cam.lat += b; placeCamera(); }
}
function flyTo(v, dur = 2.4) {
  const d1 = v.km ? v.km / RE : cam.dist; fly = { t: 0, dur, a: { ...cam }, b: { lon: v.lon, lat: v.lat, dist: d1, head: v.head || 0, tilt: v.tilt || 0 }, sep: dirOf(cam.lon, cam.lat).angleTo(dirOf(v.lon, v.lat)) }; stopSpin();
}
function stepFly(dt) {
  if (!fly) return; fly.t += dt / fly.dur; const s = smooth(0, 1, fly.t), { a, b } = fly;
  cam.lon = a.lon + wrap(b.lon - a.lon) * s; cam.lat = mix(a.lat, b.lat, s); cam.head = wrap(a.head + wrap(b.head - a.head) * s); cam.tilt = mix(a.tilt, b.tilt, s);
  cam.dist = Math.exp(mix(Math.log(a.dist), Math.log(b.dist), s)) + Math.sin(Math.PI * s) * Math.min(fly.sep * 0.7, 1.2) * smooth(3, 0.6, Math.max(a.dist, b.dist)); dirty = true;
  if (fly.t >= 1) { Object.assign(cam, b); fly = null; }
}
const stopSpin = () => { spin = false; $('tSpin').setAttribute('aria-pressed', 'false'); };
const pts = new Map(); let grab = null, moved = 0, pinch = null;
canvas.addEventListener('contextmenu', e => e.preventDefault());
document.addEventListener('selectstart', e => { const t = e.target.nodeType === 1 ? e.target : e.target.parentElement; if (pts.size || !t?.closest('.p-body')) e.preventDefault(); });      // Safari on the iPad otherwise turns some drags into Select All
canvas.addEventListener('pointerdown', () => getSelection()?.removeAllRanges());
canvas.addEventListener('pointerdown', e => {
  capture(canvas, e); pts.set(e.pointerId, [e.clientX, e.clientY]); fly = null; stopSpin(); moved = 0;
  if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), a: Math.atan2(b[1] - a[1], b[0] - a[0]) }; grab = null; return; }
  grab = e.button === 2 || e.shiftKey || e.ctrlKey ? { turn: true } : { ll: groundUnder(e.clientX, e.clientY) };
});
canvas.addEventListener('pointermove', e => {
  if (!pts.has(e.pointerId)) return; const p = pts.get(e.pointerId), dx = e.clientX - p[0], dy = e.clientY - p[1]; moved += Math.abs(dx) + Math.abs(dy); pts.set(e.pointerId, [e.clientX, e.clientY]);
  if (pinch && pts.size === 2) {
    const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]), an = Math.atan2(b[1] - a[1], b[0] - a[0]), mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, ll = groundUnder(mx, my);
    cam.dist *= pinch.d / Math.max(d, 1); cam.head -= wrap((an - pinch.a) / RAD); pinch = { d, a: an }; placeCamera(); if (ll) hold(ll, mx, my);
  } else if (grab?.turn) { cam.head = wrap(cam.head + dx * 0.3); cam.tilt = clamp(cam.tilt - dy * 0.25, 0, tiltMax()); }
  else if (grab) {
    if (grab.ll && groundUnder(e.clientX, e.clientY)) hold(grab.ll, e.clientX, e.clientY);
    else { cam.lon -= dx * 0.2; cam.lat += dy * 0.2; placeCamera(); grab.ll = groundUnder(e.clientX, e.clientY); }
  }
  placeCamera(); dirty = true;
});
const drop = e => { if (!pts.delete(e.pointerId)) return; if (e.type === 'pointerup' && moved < 5 && !pinch && grab && !grab.turn) { const s = siteUnder(e.clientX, e.clientY), g = s ? [s[1], s[0]] : groundUnder(e.clientX, e.clientY); g ? setProbe(g) : setProbe(null); } if (!pts.size) { grab = null; pinch = null; } };
addEventListener('pointerup', drop); addEventListener('pointercancel', drop);
canvas.addEventListener('wheel', e => { e.preventDefault(); fly = fit = null; stopSpin(); const ll = groundUnder(e.clientX, e.clientY); cam.dist = clamp(cam.dist * Math.exp(clamp(e.deltaY * (e.deltaMode ? 20 : 1), -160, 160) * (e.ctrlKey ? 0.008 : 0.0022)), MIN_D, MAX_D); placeCamera(); if (ll) hold(ll, e.clientX, e.clientY); placeCamera(); dirty = true; }, { passive: false });
canvas.addEventListener('dblclick', e => { const g = groundUnder(e.clientX, e.clientY); if (g) flyTo({ lon: g[0], lat: g[1], km: Math.max(cam.dist * RE * 0.45, 200) }, 1.2); });

/* ---- time ---- */
let ka = KMAX, playing = false, until = 0, glide = null;
const seriesAt = (k, key) => { if (k > KMAX) { const S = key === 'sea' ? OLD.sea : OLD.series.map(q => [q.ka, q[key]]), t = layerOf(S.map(q => q[0]), k), i = Math.min(Math.floor(t), S.length - 2); return mix(S[i][1], S[i + 1][1], t - i); }
  const S = META.series, t = clamp((KMAX - k) / 0.5, 0, S.length - 1), i = Math.min(Math.floor(t), S.length - 2); return mix(S[i][key], S[i + 1][key], t - i); };
const fmt = n => Math.round(n).toLocaleString('en-US');
const dateText = k => { if (yearOf(k) > Y0) return String(yearOf(k)); const d = k > KMAX ? 100 : 10, y = Math.round(k * 1000 / d) * d; return y < 5 ? 'Today' : `${fmt(y)} years ago`; };
const calendar = k => { if (yearOf(k) > Y0) return `in ${yearOf(k) - Y0} year${yearOf(k) - Y0 > 1 ? 's' : ''}`; const y = 1950 - k * 1000; if (k > KMAX) return `marine isotope stage ${k >= 130 ? '6' : k >= 115 ? '5e' : k >= 71 ? '5a–d' : k >= 57 ? '4' : k >= 29 ? '3' : '2'}`; return k < 0.005 ? '' : y > 0 ? `about ${Math.round(y / 10) * 10} CE` : `about ${fmt(Math.round(-y / 50) * 50)} BCE`; };
/* the slider: thousands of years ago -> place from left to right.  Each stretch has its own scale; a thin line marks where it changes */
const P0 = OLD ? 0.77 : 0.68, KNOTS = [...(OLD ? [[KTOP, 0], [138, 0.085], [115, 0.225], [KMAX, 0.325]] : [[KMAX, 0]]), [0, P0], [-KF, 1]], PO = OLD ? 0.325 : 0;
const X = k => { let i = 1; while (i < KNOTS.length - 1 && k < KNOTS[i][0]) i++; const [a, p] = KNOTS[i - 1], [b, q] = KNOTS[i]; return (p + (a - k) / (a - b) * (q - p)) * 100; };
const kAt = x => { const v = clamp(x / 100, 0, 1); if (Math.abs(v - P0) < 0.004) return 0; if (PO && Math.abs(v - PO) < 0.002) return KMAX; let i = 1; while (i < KNOTS.length - 1 && v > KNOTS[i][1]) i++; const [a, p] = KNOTS[i - 1], [b, q] = KNOTS[i]; return a - (v - p) / (q - p) * (a - b); };
const pace = k => { if (k <= KMAX) return 1; let i = 1; while (k <= KNOTS[i][0]) i++; const f = n => (KNOTS[n - 1][0] - KNOTS[n][0]) / (KNOTS[n][1] - KNOTS[n - 1][1]); return f(i) / f(KNOTS.length - 2); };      // playing: the cursor keeps about the same speed
const stageAt = k => k < 0 ? { name: `${FU.paths[path].name} pathway`, short: 'Pathways', text: PATHS[path] + ' ' + AFTER } : STAGES.find(s => k > s.to || s.to === 0) || STAGES[STAGES.length - 1];
let stageNow = null; const seaY = k => 14 + 78 * clamp(-seriesAt(k, 'sea') / 116, -0.12, 1.06);      // the sea's surface in the time slider, % from the top
let ready = false, full = false, wanted = null; const waiting = () => wanted !== null && wanted > KMAX && !O.ready;      // before the other steps are here, a chosen time is remembered
function setTime(k) {
  k = clamp(k, -KF, KTOP); wanted = null; if ((!ready && k !== KMAX) || (k > KMAX && !O.ready)) { wanted = k; if (ready && k > KMAX) { oldFail = false; loadOld(); } k = KMAX; }
  ka = k; if (Math.abs(ka) < 2e-4) ka = 0; const fut = ka < 0, k0 = Math.max(ka, 0); if (fut) loadPath(); useSet(); const E = setOf(ka); U.uL.value = stepAt(k0); U.uKa.value = k0; U.uF.value = pathIn === path ? futLayer(ka) : 0; U.uRise.value = riseAt(ka); U.uAL.value = layerOf(E.alps.ages, ka); U.uAw.value = alpsWeight(ka); U.uNl.value = edgeLayer(E.margins.na, ka); U.uEl.value = edgeLayer(E.margins.eu, ka); U.uSl.value = southLayer(ka); dirty = true;
  const aim = waiting() ? wanted : ka; $('time').textContent = dateText(aim); $('clock').textContent = waiting() ? 'Fetching older ages…' : oldFail ? 'Older ages did not load' : calendar(ka); document.body.classList.toggle('fetching', waiting());
  const st = stageAt(ka); if (st.name !== stageNow) { stageNow = st.name; document.body.classList.toggle('future', fut); showNow(); $('stageName').textContent = st.name; $('stageText').textContent = st.text; document.querySelectorAll('.stage').forEach(b => b.classList.toggle('on', b.dataset.k === (fut ? 'future' : st.name))); }
  const p = X(aim); const c = $('col'); $('time-bar').style.setProperty('--p', p + '%'); c.setAttribute('aria-valuenow', Math.round(p * 10)); c.setAttribute('aria-valuetext', dateText(aim));
  const yr = Y0 - Math.min(ka, 0) * 1000, sea = fut ? riseAt(ka) : seriesAt(ka, 'sea'), ice = seriesAt(k0, 'ice') - (fut ? 0.3945 * (seaSince(yr, 0, path, 'gis') + seaSince(yr, 0, path, 'ais')) : 0), q0 = stepAt(ka), a = E.old ? E.times[Math.floor(q0 + 1e-6)] : Math.ceil(ka * 2 - 1e-6) / 2, b = E.old ? E.times[Math.ceil(q0 - 1e-6)] : Math.floor(ka * 2 + 1e-6) / 2;
  $('nSea').textContent = fut ? `+${Math.max(sea, 0).toFixed(sea < 0.995 ? 2 : 1)} m` : sea > 0.5 ? `+${fmt(sea)} m` : sea > -0.5 ? 'as today' : `−${fmt(-sea)} m`; $('nIce').textContent = `${ice.toFixed(fut ? 2 : 1)} M km³`; $('keyTag').textContent = fut ? 'projected' : ka < 0.01 ? 'observed' : 'reconstructed'; $('keyTag').className = 'tag ' + (fut ? 'fut' : ka < 0.01 ? 'obs' : 'mod');  $('cursor').style.setProperty('--y', (fut ? 50 : seaY(aim)) + '%');
  $('stepNote').textContent = fut ? '' : a === b ? (a ? (E.old ? 'This is one of the steps this age was put together for.' : `This is one of the model's own time steps.`) : 'Today: observed elevation and coastline.') : `In between the steps at ${fmt(a * 1000)} and ${b ? fmt(b * 1000) + ' years ago' : 'today'}: interpolated.`;
  $('nSea').parentNode.title = E.old ? (sea > 0 ? 'Published values for the high point run from about 1 to 9 m' : 'Give or take about 10 m') : ''; const G = E.old ? OLD.gmst : LAND.gmst, q = stepAt(ka), qi = Math.min(Math.floor(q), G.length - 2), dg = mix(G[qi][1], G[qi + 1][1], q - qi); const dw = fut ? futAt('t', yr) : ka < 0.0005 ? panel.now : dg; $('nTemp').textContent = `${dw < -0.05 ? '−' : dw > 0.05 ? '+' : ''}${Math.abs(dw).toFixed(1)} °C`; $('nTemp').parentNode.title = ka < 0.0005 ? 'Against 1850–1900' : 'Against the last two centuries before 1950'; $('mIce').textContent = `${$('nTemp').textContent} worldwide`;
  seaIceKey(); panel.draw(ka); antNow(); drawSites(); if (probe) drawProbe();
}
let keyed = false; function seaIceKey() { const v = ka > 109 && ka < 131 && cam.lat < -50; if (v !== keyed) { keyed = v; legend(); } }
function antNow() { if (ka < 0 && $('aMid')) { const y = yearOf(ka); $('aMid').textContent = `${seaSince(y, 0, path, 'ais').toFixed(1)} m`; $('aSpan').textContent = panel.antarctica(y).replace(/\+/g, '') + '.'; } }
function showNow() { const f = ka < 0; U.uShow.value = f ? 0 : showMode; dots.visible = dotsOn && !f; legend(); }
function setPath(p) { path = p; pref('path', p); stageNow = null; if (probe) probe.g = null; stripes(); if (ka >= 0) goTime(kaOf(2100)); else { loadPath(); setTime(ka); } }
function setPlaying(v, stop = 0) { playing = v; until = stop; glide = null; $('playIcon').innerHTML = v ? '<path d="M5 3h4v14H5zM11 3h4v14h-4z"/>' : '<path d="M5 3l12 7-12 7z"/>'; $('play').setAttribute('aria-label', v ? 'Pause' : 'Play'); }
const togglePlay = () => { if (!playing && ka <= -KF + 1e-6) setTime(0); setPlaying(!playing, -KF); };
const goTime = k => { setPlaying(false); if (k > KMAX && ready) loadOld(); glide = { a: ka, b: k, t: 0, dur: 0.5 + Math.abs(X(k) - X(ka)) * 0.037 }; };
const nudge = (d, past, fut) => { setPlaying(false); setTime(ka < 0 || (ka === 0 && d < 0) ? Math.min(ka + d * fut / 1000, 0) : Math.max(ka + d * past, 0)); };      // a step in either half stops at today
let speed = 0.5;                                                      // thousand years per second
function stepTime(dt) {
  if (waiting() && !glide) return;                                     // the older ages are on their way
  if (glide) { glide.t += dt / glide.dur; setTime(glide.t >= 1 ? glide.b : kAt(mix(X(glide.a), X(glide.b), smooth(0, 1, glide.t)))); if (glide?.t >= 1) { const f = glide.then; glide = null; f?.(); } }
  else if (playing) { setTime(ka > 0 ? Math.max(ka - dt * speed * pace(ka), Math.min(until, 0), 0) : ka - dt * 0.02); if (ka <= until + 1e-6) { setTime(until); setPlaying(false); speed = 0.5; } }
}
{ // the time slider: the sea rising from left to right, with the model's own steps marked along the bottom
  let held = null; const col = $('col'), at = e => { const r = held || col.getBoundingClientRect(); return kAt((e.clientX - r.left) / r.width * 100); };
  let d = 'M0 100'; for (let k = KTOP; k > -0.01; k -= k > KMAX ? 1 : 0.25) d += `L${X(k).toFixed(2)} ${seaY(Math.max(k, 0)).toFixed(2)}`; d += `L${P0 * 100} 100Z`;
  document.querySelectorAll('.sea path').forEach(q => q.setAttribute('d', d));
  STAGES.forEach(s => { const n = document.createElement('button'); n.type = 'button'; n.className = 'stage'; n.dataset.k = s.name; n.title = s.name; n.style.flexGrow = (X(s.to) - X(s.from)) / 100; n.innerHTML = `<span>${s.short}</span>`; n.onclick = () => goTime(s.at ?? s.from); $('stages').append(n); });
  { const n = document.createElement('button'); n.type = 'button'; n.className = 'stage'; n.dataset.k = 'future'; n.title = 'The future, on seven pathways'; n.style.flexGrow = 1 - P0; n.innerHTML = '<span>Pathways to 2300</span>'; n.onclick = () => goTime(kaOf(2100)); $('stages').append(n); }
  $('ahead').style.left = P0 * 100 + '%';
  [2100, 2200, 2300].forEach(y => { const m = document.createElement('span'); m.style.left = X(kaOf(y)) + '%'; m.textContent = y; m.className = y === Y1 ? 'keep' : ''; $('mticks').append(m); }); for (let y = 2050; y <= Y1; y += 50) { const m = document.createElement('i'); m.style.left = X(kaOf(y)) + '%'; m.className = y % 100 ? '' : 'big'; $('steps').append(m); }
  TIMES.forEach(t => { const m = document.createElement('i'); m.style.left = X(t) + '%'; m.className = t % 3 ? '' : 'big'; $('steps').append(m); });
  [21, 18, 15, 12, 9, 6, 3, 0].reverse().forEach(t => { const m = document.createElement('span'); m.style.left = X(t) + '%'; m.textContent = t ? `${t},000` : 'today'; if (t === 15 || t === 9 || !t) m.className = 'keep'; $('mticks').append(m); });
  if (OLD) { [115, 130, KTOP].forEach(t => { const m = document.createElement('span'); m.style.left = X(t) + '%'; m.textContent = `${t},000`; if (t !== 115) m.className = 'keep'; $('mticks').append(m); });
    O.times.forEach(t => { if (t === KMAX) return; const m = document.createElement('i'); m.style.left = X(t) + '%'; $('steps').append(m); }); KNOTS.slice(1, -2).forEach(([, p]) => { const m = document.createElement('i'); m.className = 'cut'; m.style.left = p * 100 + '%'; $('steps').append(m); }); }
  let on = false; const tip = $('tip'), showTip = e => { const k = at(e); if (k > KMAX && ready) loadOld(); tip.style.left = X(k) + '%'; tip.textContent = dateText(k); };
  col.addEventListener('pointerdown', e => { on = true; held = col.getBoundingClientRect();      // one drag, one scale, whatever moves around it
    capture(col, e); setPlaying(false); setTime(at(e)); col.classList.add('drag'); });
  col.addEventListener('pointermove', e => { if (on) setTime(at(e)); showTip(e); }); for (const t of ['pointerup', 'pointercancel']) col.addEventListener(t, () => { on = false; held = null; col.classList.remove('drag'); });
  col.addEventListener('keydown', e => { const d = { ArrowUp: -1, ArrowRight: -1, ArrowDown: 1, ArrowLeft: 1, PageUp: -10, PageDown: 10 }[e.key]; if (d) nudge(d, ka > KMAX || (ka === KMAX && d > 0) ? 1 : 0.1, 5); else if (e.key === 'Home') goTime(KTOP); else if (e.key === 'End') goTime(-KF); else return; e.preventDefault(); e.stopPropagation(); });
}

const stripes = () => { const n = 60; $('ahead').style.background = `linear-gradient(90deg, ${Array.from({ length: n }, (_, i) => { const c = warmth(futAt('t', Y0 + (i + .5) / n * (Y1 - Y0))); return `${c} ${i / n * 100}%, ${c} ${(i + 1) / n * 100}%`; }).join(', ')})`; };
const panel = futurePanel({ $, FU, Y0, Y1, futAt, seaSince, yearOf, get path() { return path; }, setPath, go: y => { setPlaying(false); setTime(kaOf(y)); } }); stripes();

/* ---- what happened at one place ---- */
let probe = null;
const unhalf = v => THREE.DataUtils.fromHalfFloat(v);
function groundAt(lon, lat) {                                         // from the finest elevation tile in memory
  for (let z = 5; z >= 0; z--) {
    const s = 180 / 2 ** z, x = clamp(Math.floor((lon + 180) / s), 0, 2 ** (z + 1) - 1), y = clamp(Math.floor((90 - lat) / s), 0, 2 ** z - 1), n = nodes.get(`${z}/${x}_${y}`); if (!n?.tex.h) continue;
    const d = n.tex.h.cpu, i = clamp(Math.floor((lon - n.west) / s * N), 0, N - 1) + 1, j = clamp(Math.floor((n.north - lat) / s * N), 0, N - 1) + 1, k = j * d.w + i, c = d.s ? d.s[k] : 0, lake = c > 100 && c < 201;
    let ice = 0, edge = -64; const m = z > 4 ? nodes.get(`4/${x >> 1}_${y >> 1}`) : n;
    if (m?.tex.i) { const q = m.tex.i.cpu, a = clamp(Math.floor((lon - m.west) / m.s * N), 0, N - 1) + 1, b = clamp(Math.floor((m.north - lat) / m.s * N), 0, N - 1) + 1, p = (b * q.w + a) * 4; ice = q.px ? q.px[p] * 256 + q.px[p + 1] : 0; edge = (q.px[p + 2] - 128) / 2; }
    let mapped = 0; for (let mz = z; mz >= 0; mz--) { const f = z - mz, q = nodes.get(`${mz}/${x >> f}_${y >> f}`); if (!q?.tex.m) continue; const a = clamp(Math.floor((lon - q.west) / q.s * N), 0, N - 1) + 1, b = clamp(Math.floor((q.north - lat) / q.s * N), 0, N - 1) + 1; mapped = HAS.m.has(n.k) ? q.tex.m.cpu.s[(b * q.tex.m.cpu.w + a) * 2 + 1] / 255 : 0; break; }
    return { mapped, h: unhalf(d.h[k]), lev: c === 0 ? -1e5 : c === 255 ? 1e4 : c > 200 ? 50 + 7 * (c - 201) : -150 + 2 * (c - (lake ? 101 : 1)), lake, km: s / N * 111.195, ice, edge };
  }
  return null;
}
function stateAt(g, lon, lat, k) {                                    // mirrors the shader
  const bar = k < 0 && g.h <= 0 ? (g.lev > -0.5 && g.lev < 0.5 && g.h < 0 ? 1 : Math.max(g.h || 0.25, g.lev)) : Math.max(g.h, g.lev);
  if (lat < -60) {
    const q = southAt(g, lon, lat, k); if (q.s > 0) return { is: q.fl ? 'shelf' : 'ice', H: q.H, z: q.z, dB: q.dB, loss: q.loss };
    return bar + q.dB < 0 || (q.loss && g.h + q.dB < 0) ? { is: 'sea', depth: Math.max(-(g.h + q.dB), 0), dB: q.dB } : { is: 'land', z: g.h + q.dB, dB: q.dB };
  }
  const c = coarseAt(lon, lat, k), c0 = coarseAt(lon, lat, 0), w = (1 - smooth(15, 70, Math.abs(c[2] - c0[2]))) * (1 - smooth(3, 7, k)), s = mix(c[2], g.edge, w);
  const Hc = Math.max(c[1], 0) * smooth(-20, 60, c[2]), H = mix(Hc, Math.max(g.ice + c[1] - c0[1], 0), w);
  const [ms, mw] = mappedAt(lon, lat, k), se = mix(s, ms, mw); let Hx = H, z = mix(c[3] + c[0] + Hc, g.h + c[0] + H, w); if (mw > 0) { const Hm = taper(c[1], ms); Hx = mix(H, Hm, mw); z = mix(z, c[3] + c[0] + Hm, mw); }
  if (k < 0 && inGreen(lon, lat) && g.edge > 0) {
    const L = lossAt(lon, lat, k), t = g.ice - L; if (t + 30 * (1 - smooth(0, 15, L)) > 0) return { is: 'ice', H: Math.max(t, 0), z: g.h + c[0] + Math.max(t, 0), dB: c[0], loss: L };
    return g.h + c[0] < 0 ? { is: 'sea', depth: -(g.h + c[0]), dB: c[0], loss: g.ice } : { is: 'land', z: g.h + c[0], dB: c[0], loss: g.ice };
  }
  if (se > 0 && (mw < 0.5 || alpsWeight(k) > 0.5)) return { is: 'ice', H: Hx, z, dB: c[0], map: mw > 0.5 };
  const al = alpsAt(lon, lat, k); if (al[0] > 0 && alpsWeight(k) > 0.5) return { is: 'ice', alp: true, H: al[1], z: g.h + c[0] + al[1], dB: c[0] };
  if (bar + c[0] < 0) return { is: 'sea', depth: Math.max(-(g.h + c[0]), 0), dB: c[0] };
  if (g.lake && g.h < g.lev - 5) return { is: 'lake', depth: g.lev - g.h, dB: c[0] };
  if (g.h < -12 && g.lev > 3) return { is: 'basin', z: g.h, dB: c[0] };         // below today's sea behind a barrier: Caspian, Dead Sea
  return { is: 'land', z: g.h + c[0], dB: c[0] };
}
const NAMES = { ice: 'Under ice', shelf: 'Ice shelf, afloat on the sea', sea: 'Sea', lake: 'Lake, cut off from the sea', land: 'Land', basin: 'Basin the ocean does not reach' }, COL = { ice: '#dfe9f2', shelf: '#8cc3de', sea: '#1d5b86', lake: '#5fa3b8', land: '#8a9a5b', basin: '#a08d6a' };
function setProbe(ll) { probe = ll && { lon: ll[0], lat: ll[1] }; $('probe').hidden = !probe; document.body.classList.toggle('probing', !!probe); pin.visible = !!probe; if (probe) { dirOf(probe.lon, probe.lat, pin.position); probe.g = null; drawProbe(); keepInView(); } dirty = true; }
function keepInView() {                                               // the panel must not hide the place it is about
  const q = $('probe').getBoundingClientRect(), v0 = pin.position.clone().project(camera), px = (v0.x + 1) / 2 * innerWidth, py = (1 - v0.y) / 2 * innerHeight;
  if (q.width < innerWidth * 0.7) { if (px > q.right + 20 || py < q.top - 20 || py > q.bottom + 20 || px < q.left) return; const a = { ...cam }; hold([probe.lon, probe.lat], q.right + Math.min(90, (innerWidth - q.right) / 2), py); const c = { ...cam }; Object.assign(cam, a); placeCamera(); flyTo({ lon: c.lon, lat: c.lat, head: c.head, tilt: c.tilt }, 0.5); return; }
  const v = pin.position.clone().project(camera), x = (v.x + 1) / 2 * innerWidth, y = (1 - v.y) / 2 * innerHeight, top = $('probe').getBoundingClientRect().top, head = document.querySelector('.moment').getBoundingClientRect().bottom;
  if (y < top - 24 && y > head + 24) return; const a = { ...cam }; hold([probe.lon, probe.lat], x, (top + head) / 2); const b = { ...cam }; Object.assign(cam, a); placeCamera(); flyTo({ lon: b.lon, lat: b.lat, head: b.head, tilt: b.tilt }, 0.5);
}
const GREEN = [[128.3, 121.5], [107.8, 101.8], [85.8, 80.8]];            // the green Saharas before the last one: sapropels S5, S4, S3
const inSahara = (lon, lat) => lat > 13 && lat < 32 && lon > -18 && lon < 36;
function landText(lon, lat, s) {                                      // vegetation, temperature and rain at this place and moment
  const c = climateAt(lon, lat, ka), c0 = climateAt(lon, lat, 0), now = ka < 0.01, d2 = 2 * c.sd, sign = v => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(1)}`; let o = '';
  const near = nearSites(lon, lat, ka);
  if (s.is === 'land') {
    const { b, share } = biomeAt(lon, lat, ka), W = 268, T = setOf(ka).times, at = i => i <= 0 ? 0 : i >= T.length ? W : ((X(T[i]) + X(T[i - 1])) / 2 - X(T[0])) / (X(T[T.length - 1]) - X(T[0])) * W; let bar = '', a = 0, last = null; if (probe.bio?.T !== T) probe.bio = { T, H: T.map(t => { const st = stateAt(probe.g, lon, lat, t); return st.is === 'land' ? BIO[biomeAt(lon, lat, t).b].col : COL[st.is]; }) }; const H = probe.bio.H;
    H.forEach((q, i) => { if (q !== last) { if (last) bar += `<rect x="${at(a)}" width="${at(i) - at(a) + 0.3}" height="12" fill="${last}"/>`; a = i; last = q; } }); bar += `<rect x="${at(a)}" width="${W - at(a)}" height="12" fill="${last}"/>`;
    o += `<h3 class="sub">Vegetation</h3><p><i class="sw" style="background:${BIO[b].col}"></i><b>${BIO[b].name}</b>${now ? ', where people have not cleared it' : ka > KMAX ? ', on one model alone' : !near.length ? (share > 0.6 ? ', on models alone' : ', on models alone, which disagree') : share > 0.7 ? ', fairly well supported' : share > 0.45 ? ', likely, but the evidence is mixed' : ', a guess: the evidence disagrees'}.</p><svg viewBox="0 0 ${W} 14" role="img" aria-label="Vegetation here ${ka > KMAX ? 'before 21,000 years ago' : 'through time'}">${bar}<rect x="${clamp((X(ka) - X(T[0])) / (X(T[T.length - 1]) - X(T[0])) * W - 1, 0, W - 2)}" y="-1" width="2" height="15" fill="#fff"/></svg>`;
  }
  if (near.length && s.is !== 'ice' && s.is !== 'shelf') o += `<p class="note">Pollen nearby${now ? '' : ' at that time'}: ${near.map(([q, km]) => `<i class="sw" style="background:${BIO[siteAt(q, ka) - 1].col}"></i>${esc(q[2].replaceAll('_', ' '))} (${km < 5 ? 'here' : fmt(km) + ' km'}), ${BIO[siteAt(q, ka) - 1].name.toLowerCase()}`).join('; ')}.</p>`;
  else if (s.is === 'land') o += ka > KMAX ? '<p class="note">The bar runs to 21,000 years ago. The pollen collected here is younger and cannot check it.</p>' : `<p class="note">No pollen of this age within 400 km to check it.</p>`;
  o += `<h3 class="sub">Climate</h3>`; if (d2 > 20) o += '<p>The climate model for this age covers only land without ice.</p>'; else if (!now) o += `<p>Temperature <b>${sign(c.dT)} °C</b> against the last two centuries before 1950 (give or take ${d2.toFixed(1)})${Math.abs(c.dT) < d2 ? ', too small a change to be sure of' : ''}.</p>`;
  if (s.is === 'land') { const r5 = v => fmt(v < 100 ? Math.round(v / 5) * 5 : Math.round(v / 10) * 10); o += `<p>Rain and snow about <b>${r5(c.rain)} mm</b> a year${now ? '' : `, today ${r5(c0.rain)} mm`}, from a model.${inSahara(lon, lat) && ((ka > 4 && ka < 15) || GREEN.some(([a, b]) => ka < a && ka > b)) ? ' That is too little: this model does not reproduce the green Sahara.' : ''}</p>`; }
  return o;
}
function oldText(g, lon, lat, s, inAlps) {                             // before 21,000 years ago
  const [d, w] = lat > -60 ? mappedAt(lon, lat, ka) : [0, 0], greenland = inGreen(lon, lat) && g.ice > 0, north = w > 0.5 && (d > -400 || s.is === 'ice') && !greenland; let o = `<p>Ground today <b>${m0(g.h)} m</b>, observed (ETOPO 2022). Change of ground against sea since then <b>${m0(-s.dB)} m</b>: an estimate made for this map, from sea level records and from how the ground sinks under the ice.</p>`;
  if (north) o += `<p>Edge of the ice: ${ka >= 136 ? 'the maps have a single outline for the whole of this ice age, its largest extent; how it grew and shrank follows a simulation' : ka > 116 ? 'a simulation (Scherrenberg and others 2024) at the pace of the sea level' : ka > 26 ? 'mapped for a handful of moments (Batchelor and others 2019), interpolated between them' : 'mapped (NADI-1, DATED-1)'}. Its thickness is set so that all ice together explains the sea level.</p>`;
  if (greenland) o += '<p>Greenland: in the warm time the mean of 15 simulations (a preprint, Larson and others); in the cold the mapped outline.</p>';
  if (lat < -60) o += '<p>Ice in Antarctica: one simulation out of a published set (GSM), 40 km cells, chosen because it agrees with an ice core on which part of West Antarctica was lost. Other runs lose more, or in other places.</p>';
  if (inAlps) o += ka <= 119 ? '<p>Alpine ice: modelled (Seguinot and others 2018).</p>' : '<p>Alpine ice: no simulation reaches this far back. The ice of a later time with a similar sea level stands in.</p>';
  return o + `<p>Vegetation, temperature and rain: a statistical climate model (Krapp and others 2021), every 1,000 years, land only.${inSahara(lon, lat) ? ' When the Sahara was green is known from mud layers in the Mediterranean; how it looked is borrowed from 10,000 years ago.' : ''}${ka < 131 && ka > 116 ? ' Its warm period is too cool, so one number was added everywhere.' : ''}</p><p class="note">Read the dates as good to a few thousand years.</p>`;
}
function futureText(g, lon, lat, s) {                                 // the chosen pathway at this place
  const y = yearOf(ka), up = seaSince(y), hi = seaSince(y, 2), lo = Math.max(seaSince(y, 1), 0), had = g.ice > 0 && (lat < -60 || inGreen(lon, lat)), low = !had && g.h >= 0 && g.h < 15 && Math.max(g.lev, 0) < 15 && s.is !== 'sea'; let o = '';
  if (had && s.loss !== undefined) o += `<h3 class="sub">Ice since today, middle estimate</h3><p>${pathIn !== path ? 'The ice of this pathway is still loading.' : s.is !== 'ice' && s.is !== 'shelf' ? `The <b>${m0(g.ice)} m</b> of today are gone.` : Math.abs(s.loss) < 5 ? 'Hardly any change.' : `<b>${m0(Math.abs(s.loss))} m</b> ${s.loss > 0 ? 'thinner' : 'thicker, from more snow'}, of ${m0(g.ice)} m.`}</p>`;
  o += `<h3 class="sub">Sea level in ${y}</h3><p><b>${up.toFixed(2)} m</b> higher than today worldwide; the models span ${lo.toFixed(1)} to ${hi.toFixed(1)} m.</p>`;
  if (low) o += `<p>This cell averages about <b>${m0(g.h)} m</b> above today’s sea${hi > g.h ? ', within that range' : ''}.</p>`; else if (!had && g.h < 0 && s.is !== 'sea' && g.lev > -0.5) o += '<p>This ground already lies below the sea and is dry behind a barrier.</p>';
  return o + `<h3 class="sub">How this is known</h3><p>Sea level: ${yearOf(ka) > 2100 ? 'ten' : 'thirteen'} emulators run on this CMIP7 pathway (SLEIP). ${had ? `Ice: no CMIP7 maps exist yet. The amount lost is SLEIP’s; where it goes comes from earlier runs (${lat < -60 ? 'ISMIP6, about 40 km' : 'GrISLENS and PISM'}), every 50 years. ${lat < -60 && g.h > 0 ? 'Rock laid bare in the mountains is not shown.' : ''}` : 'Elevation: ETOPO 2022, whole metres in cells of 1 km, so read single places loosely.'}</p><p class="note">Dikes, tides, storms, sinking or rising ground and regional differences of the sea are not included. There is no local climate or vegetation of the future on this map.</p>`;
}
const esc = t => t.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const m0 = x => fmt(Math.abs(x) < 0.5 ? 0 : x).replace('-', '−');
function drawProbe() {
  if (!full) { $('probeBody').innerHTML = '<p class="note">The other moments are still arriving.</p>'; return; }
  const { lon, lat } = probe, g = groundAt(lon, lat); if (!g) return; const inAlps = lon > TA.west && lon < TA.east && lat > TA.south && lat < TA.north;
  if (!probe.g || probe.g.km !== g.km || probe.g.edge !== g.edge || probe.g.mapped !== g.mapped) { probe.g = g; probe.bio = null; probe.hist = []; const add = k => probe.hist.push({ ...stateAt(g, lon, lat, k), k }); if (O.ready) for (let k = KTOP; k > KMAX; k -= 0.5) add(k); for (let k = KMAX; k > 0.01; k -= 0.1) add(k); add(0); for (let y = Y0 + 4; y <= Y1; y += 5) add(kaOf(y)); }
  const s = stateAt(probe.g, lon, lat, ka), H = probe.hist, W = 268, runs = [];
  H.forEach((q, i) => { const r = runs[runs.length - 1]; if (r && r.is === q.is) r.b = i; else runs.push({ is: q.is, a: i, b: i }); });
  const mid = i => i <= 0 ? H[0].k : (H[i].k + H[i - 1].k) / 2, x0 = X(H[0].k), px = k => (X(k) - x0) / (100 - x0) * W, when = k => k > KMAX ? `<b>${fmt(Math.round(k) * 1000)}</b> years ago` : k > 0 ? `<b>${fmt(Math.round(k * 10) * 100)}</b> years ago` : `<b>About ${Math.round(yearOf(k) / 10) * 10}</b>`;
  const ev = runs.slice(1).map((r, i) => ({ k: mid(r.a), t: `<li>${when(mid(r.a))}: ${{ ice: runs[i].is === 'shelf' ? 'the ice settled on the ground' : 'covered by ice', shelf: 'the ice comes afloat', sea: runs[i].is === 'shelf' && mid(r.a) < 0 ? 'the ice shelf is gone' : runs[i].is === 'ice' || runs[i].is === 'shelf' ? 'the ice left, the sea came in' : mid(r.a) < 0 ? 'below the sea, unless dikes hold' : 'flooded by the sea', lake: 'cut off as a lake', basin: 'cut off from the ocean', land: runs[i].is === 'ice' ? 'free of ice' : 'became dry land' }[r.is]}</li>` })), older = ev.filter(e => e.k > KMAX), evs = [...older.slice(0, 6), ...(older.length > 6 ? [{ t: `<li>${older.length - 6} more changes before 21,000 years ago</li>` }] : []), ...ev.filter(e => e.k > 0 && e.k <= KMAX).slice(0, 5), ...ev.filter(e => e.k <= 0)].map(e => e.t);
  const bar = runs.map((r, i) => { const a = px(mid(r.a)), b = i < runs.length - 1 ? px(mid(runs[i + 1].a)) : W; return `<rect x="${a.toFixed(1)}" y="0" width="${Math.max(b - a, 1).toFixed(1)}" height="12" fill="${COL[r.is]}"/>`; }).join('');
  const now = { shelf: `ice <b>${m0(s.H)} m</b> thick, afloat; its surface <b>${m0(s.z)} m</b> above the sea`, ice: `ice <b>${m0(s.H)} m</b> thick, its surface <b>${m0(s.z)} m</b> above the sea`, sea: `water <b>${m0(s.depth)} m</b> deep`, lake: `up to <b>${m0(s.depth)} m</b> deep`, land: `<b>${m0(s.z)} m</b> above the sea of the time`, basin: `its floor lies <b>${m0(-s.z)} m</b> below today’s sea level. Lakes in such basins, like the Caspian, are drawn as they are today` }[s.is];
  $('probeBody').innerHTML = `<p class="where">${Math.abs(lat).toFixed(2)}° ${lat >= 0 ? 'N' : 'S'}, ${Math.abs(lon).toFixed(2)}° ${lon >= 0 ? 'E' : 'W'}</p>
    <h3>${NAMES[s.is]}</h3><p>${dateText(ka)}: ${now}.</p>
    <svg viewBox="0 0 ${W} 26" role="img" aria-label="Land, sea and ice here through time">${bar}<rect x="${px(0) - 0.5}" y="0" width="1" height="12" fill="#0b1420"/><rect x="${clamp(px(ka) - 1, 0, W - 2)}" y="-1" width="2" height="15" fill="#fff"/><text x="0" y="24">${fmt(H[0].k * 1000)} years ago</text><text x="${px(0)}" y="24" text-anchor="middle">today</text><text x="${W}" y="24" text-anchor="end">${Y1}</text></svg>
    ${evs.length ? `<ul>${evs.join('')}</ul>` : '<p class="note">No change here between land, sea and ice in the model.</p>'}
    ${ka < 0 ? futureText(probe.g, lon, lat, s) : `${g.mapped > 0.5 ? `<p class="mapped">Inside the mapped edge of the mountain glaciers at their largest, some time between 57,000 and 14,000 years ago (GLACIMONTIS). ${inAlps ? 'The moving ice here is a simulation and does not always agree with it.' : 'No model of its melting is included, so it is not in the bar above.'}</p>` : ''}
    ${landText(lon, lat, s)}
    <h3 class="sub">How this is known</h3>
    ${ka > KMAX ? oldText(g, lon, lat, s, inAlps) : `<p>Ground today <b>${m0(g.h)} m</b>, observed (ETOPO 2022, ${g.km < 1.5 ? '1 km' : 'about ' + Math.round(g.km) + ' km at this zoom'}). Change of ground against sea since then <b>${m0(-s.dB)} m</b>, modelled (${lon > -156 && lon < -45 && lat > 38 && mappedAt(lon, lat, ka)[1] > 0.5 ? 'ICE-NADI-1, a preprint' : 'ICE-7G'}, about 110 km, every 500 years).${inAlps ? ' Alpine ice: modelled (Seguinot and others 2018, 1 km, every 1,000 years).' : ''}${lat < -60 && H.some(q => q.is === 'ice' || q.is === 'shelf') ? ` Ice in Antarctica: today’s thickness is measured (ETOPO 2022); its change is modelled (PISM, Albrecht and others 2020, 16 km, every 1,000 years) and, near dated rocks and ice cores, corrected to them. ${lon < 0 || lon > 158 ? 'Where it rested on the ground is mapped for 20,000, 15,000, 10,000 and 5,000 years ago (RAISED 2014), with straight interpolation between.' : 'How far it reached beyond today’s edge is modelled here too.'} Only today’s ice shelves are shown.` : ''}${mappedAt(lon, lat, ka)[1] > 0.5 && H.some(q => q.is === 'ice') ? ` Edge of the ice: mapped (${lon < -30 ? 'NADI-1, every 500 years' : 'DATED-1, every 1,000 years'}); its thickness: modelled.` : ''}</p>
    <p>Vegetation: today’s natural vegetation, changed where models or pollen say so. Temperature: a reanalysis of climate proxies (LGMR, 200-year steps). Rain: a climate model (Beyer 2020, 1,000-year steps).</p>
    <p class="note">Read the dates as good to several centuries at best. Erosion, sediment and tides are not included.</p>`}`}`;
}
const pin = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(3), 3)), new THREE.ShaderMaterial({ transparent: true, depthTest: false, vertexShader: `void main(){ gl_Position = projectionMatrix * modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0); gl_PointSize = 26.0; }`, fragmentShader: 'void main(){ float r = length(gl_PointCoord - 0.5) * 26.0; float a = smoothstep(1.4, 0.4, abs(r - 8.0)) + smoothstep(2.6, 1.6, r); gl_FragColor = vec4(1.0, 0.48, 0.21, a); }' })); pin.visible = false; pin.frustumCulled = false; pin.renderOrder = 5; scene.add(pin);

/* ---- pollen sites: dots in the colour of the biome in the pollen, for the nearest 500 years ---- */
let sites = [], siteStep = -1; const dots = new THREE.Points(new THREE.BufferGeometry(), new THREE.ShaderMaterial({ transparent: true, depthTest: false, uniforms: { uPal: U.uPal, uSize: { value: 8 } }, vertexShader: `uniform float uSize; uniform vec3 uPal[8]; attribute float biome; varying vec3 vC; varying float vR;
  void main() { bool on = biome > 0.5 && dot(position, cameraPosition) > 1.002; vC = uPal[int(max(biome, 1.0)) - 1]; vR = uSize; gl_PointSize = on ? uSize : 0.0; gl_Position = on ? projectionMatrix * modelViewMatrix * vec4(position, 1.0) : vec4(2.0, 2.0, 2.0, 1.0); }`, fragmentShader: `varying vec3 vC; varying float vR; void main() { float r = length(gl_PointCoord - 0.5) * vR, R = vR * 0.5; float a = smoothstep(R, R - 1.2, r); if (a < 0.02) discard; gl_FragColor = vec4(mix(vC, vec3(0.012, 0.02, 0.035), smoothstep(R * 0.72 - 0.4, R * 0.72 + 0.6, r) * 0.85), a);
  #include <colorspace_fragment>
  }` })); dots.visible = false; dots.frustumCulled = false; dots.renderOrder = 4; scene.add(dots);
const siteAt = (s, k) => k > KMAX ? 0 : +s[3][Math.round(stepAt(k))];                 // 0: no sample, else 1..8
function drawSites() { const l = ka > KMAX ? 99 : Math.round(stepAt(ka)); if (!sites.length || l === siteStep) return; siteStep = l; const a = dots.geometry.attributes.biome; sites.forEach((s, i) => { a.array[i] = +(s[3][l] || 0); }); a.needsUpdate = true; dirty = true; }
const loadSites = fetch(`data/pollen.json?v=${TL.stamp || 0}`).then(r => r.json()).then(d => {
  sites = d; const p = new Float32Array(d.length * 3), v = new THREE.Vector3(); d.forEach((s, i) => { dirOf(s[1], s[0], v).toArray(p, i * 3); s.v = v.clone(); }); dots.geometry.setAttribute('position', new THREE.BufferAttribute(p, 3)); dots.geometry.setAttribute('biome', new THREE.BufferAttribute(new Float32Array(d.length), 1)); drawSites(); if (probe) drawProbe(); dirty = true;
}).catch(e => console.warn('pollen', e.message));
function siteUnder(x, y) {                                            // the dot under the finger, if the dots are shown
  if (!dots.visible) return null; const r = canvas.getBoundingClientRect(), v = new THREE.Vector3(), cp = camera.position; let best = narrow() ? 18 : 11, hit = null;
  for (const s of sites) { if (!siteAt(s, ka) || s.v.dot(cp) < 1.002) continue; v.copy(s.v).project(camera); const d = Math.hypot((v.x + 1) / 2 * r.width + r.left - x, (1 - v.y) / 2 * r.height + r.top - y); if (d < best) { best = d; hit = s; } } return hit;
}
const nearSites = (lon, lat, k, n = 3) => { const p = dirOf(lon, lat, new THREE.Vector3()); return sites.filter(s => siteAt(s, k)).map(s => [s, Math.acos(Math.min(s.v.dot(p), 1)) * RE]).filter(q => q[1] < 400).sort((a, b) => a[1] - b[1]).slice(0, n); };

/* ---- names on the map ---- */
const labels = PLACES.map(p => { const el = document.createElement('div'); el.className = 'label ' + (p.kind || ''); el.textContent = p.kind === 'ice' ? p.name.replace(' ice', '\nice') : p.name; $('labels').append(el); return { ...p, el, v: dirOf(p.lon, p.lat), w: 0, on: false }; });
function inTime(L) {                                                   // is there such a thing at this moment?  Before 21,000 years ago the map itself is asked
  if (L.not && ka <= L.not[0] && ka >= L.not[1]) return false; if (L.only) return ka <= L.only[0] && ka >= L.only[1]; if (ka <= KMAX) return ka <= (L.from ?? 99) && ka >= (L.to || -1); if (L.from === undefined || L.asked === ka) return L.from === undefined || L.there; L.asked = ka;
  if (L.kind === 'ice') { const [d, w] = mappedAt(L.lon, L.lat, ka); return L.there = L.name.startsWith('Alp') ? alpsAt(L.lon, L.lat, ka)[0] > 0 : w > 0.5 ? d > 0 : coarseAt(L.lon, L.lat, ka)[2] > 0; }
  const s = seriesAt(ka, 'sea'); return L.there = L.kind === 'lost' ? s < -45 : s > -22 && !(mappedAt(L.lon, L.lat, ka)[0] > 0);
}
const _v = new THREE.Vector3(); let wasFar = null;
function updateLabels() {
  const W = canvas.clientWidth, H = canvas.clientHeight, km = cam.dist * RE, placed = [...covers], on = document.body.classList.contains('show-labels'), far = km > 11000;
  if (far !== wasFar) { wasFar = far; document.body.classList.toggle('far', far); for (const L of labels) L.w = 0; }      // small globe: small light names, readable over sea too
  for (const L of labels) {
    let show = on && inTime(L) && km < (L.max || 1e9) && km > (L.min || 0), x = 0, y = 0;
    if (show) { show = L.v.dot(camera.position) > (L.kind === 'ice' ? 1.04 + 0.16 * (camera.position.length() - 1) : 1.04); _v.copy(L.v).project(camera); x = (_v.x + 1) / 2 * W; y = (1 - _v.y) / 2 * H; show &&= x > 20 && x < W - 20 && y > 20 && y < H - barH; }
    if (show) { if (!L.w) { L.w = L.el.offsetWidth; L.h = L.el.offsetHeight; } const b = [x - L.w / 2 - 5, y - L.h / 2 - 1, x + L.w / 2 + 5, y + L.h / 2 + 1]; show = !placed.some(q => b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1]); if (show) { placed.push(b); L.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -50%)`; } }
    if (show !== L.on) { L.on = show; L.el.style.opacity = show ? 1 : 0; }
  }
}

/* ---- controls ---- */
{ const T = LAND.test, m = (a, b, k) => { const q = T.filter(t => t.ka >= a && t.ka <= b), v = q.map(t => k(t)); return `${Math.min(...v)} to ${Math.max(...v)}`; }, a = T.find(t => t.ka === 21), n = T.find(t => t.ka === 9);
  $('vegTest').textContent = `As a test, pollen sites were hidden from the vegetation map and then compared with it. Between 12,000 and 16,000 years ago it is right at ${m(12, 16, t => t.map[0])} percent of them, against ${m(12, 16, t => t.same)} percent if nothing had ever changed. For the last 11,000 years it does no better than that simple guess (${n.map[0]} against ${n.same} percent 9,000 years ago), except in North Africa, where it matches ${n.africa[3]} percent of ${n.africa[0]} sites and today’s map only ${n.africa[1]}. For 21,000 years ago it is right at only ${a.map[0]} percent of ${a.n} sites.`; }
const PANELS = [['futureBtn', 'future'], ['placesBtn', 'places'], ['layersBtn', 'layers'], ['aboutBtn', 'about']];
const openPanel = id => PANELS.forEach(([b, p]) => { const o = p === id && $(p).hidden; $(p).hidden = !o; $(b).setAttribute('aria-expanded', String(o)); if (o) $(p).querySelector('.p-body').scrollTop = 0; if (o && p === 'future') panel.open(); }) || (document.body.classList.toggle('panel-open', PANELS.some(([, q]) => !$(q).hidden)), resize());
const closePops = () => openPanel(null), narrow = () => innerWidth < 760;
PANELS.forEach(([b, p]) => { $(b).onclick = () => { if (narrow()) setProbe(null); openPanel(p); }; });
document.querySelectorAll('.x').forEach(b => { b.onclick = () => { b.closest('#probe') ? setProbe(null) : closePops(); }; });
canvas.addEventListener('pointerdown', () => { if (narrow()) closePops(); });
STORIES.forEach(s => { const b = document.createElement('button'); b.type = 'button'; b.className = 'item'; b.innerHTML = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 6.5v11l8.5-5.5z"/></svg><span>${s.name}<small>${fmt(s.from * 1000)} to ${fmt(s.to * 1000)} years ago</small></span>`; b.onclick = () => { if (narrow()) closePops(); setProbe(null); setPlaying(false); flyTo(s, 2.6); glide = { a: ka, b: s.from, t: 0, dur: 2.6, then: () => { speed = s.speed || 0.35; setPlaying(true, s.to); } }; }; $('storyList').append(b); });
VIEWS.forEach(s => { const b = document.createElement('button'); b.type = 'button'; b.className = 'chip'; b.textContent = s.name; b.onclick = () => { if (narrow()) closePops(); flyTo(s); }; $('viewList').append(b); });
function toggle(id, key, def, fn) { const b = $(id), set = v => { b.setAttribute('aria-pressed', String(v)); fn(v); dirty = true; }; const p = key && pref(key); set(p == null ? def : p === '1'); b.onclick = () => { const v = b.getAttribute('aria-pressed') !== 'true'; if (key) pref(key, v ? '1' : '0'); set(v); }; }
toggle('tCoast', 'coast', true, v => { U.uCoast.value = v ? 1 : 0; });
toggle('tVeg', 'veg', true, v => { U.uVeg.value = v ? 1 : 0; });
let showMode = 0, dotsOn = false; toggle('tDots', 'pollen', false, v => { dotsOn = v; showNow(); });
toggle('tThin', 'thin', true, v => { U.uThin.value = v ? 1 : 0; legend(); });
$('oldBtn').onclick = () => { openPanel('about'); $('oldAbout').scrollIntoView(); }; $('futBtn').onclick = () => { openPanel('about'); $('futAbout').scrollIntoView(); }; $('spanH').textContent = `${seaSince(Y1, 1, 'H').toFixed(1)} to ${seaSince(Y1, 2, 'H').toFixed(1)} m`;
$('pathBtn').onclick = () => { if ($('future').hidden) openPanel('future'); };
function legend() {
  const m = U.uShow.value, o = m === 1 || dots.visible; let h = '';
  if (m === 2) h += '<p>Temperature against the last two centuries before 1950</p><div class="ramp"></div><div class="rampt"><span>−25 °C</span><span>−10</span><span>−3</span><span>0</span><span>+4</span></div><p class="fine">Faint: too small a change to be sure of</p>';
  if (ka < 0 && U.uThin.value) h += '<p>Ice since today, metres</p><div class="ramp loss"></div><div class="rampt loss"><span>+250</span><span>0</span><span>−120</span><span>−400</span><span>−1,200</span></div><p class="fine"><i class="sw" style="background:#1d6ee0"></i>Land below the projected sea</p>';
  if (ka > 109 && ka < 131 && cam.lat < -50) h += '<p class="fine"><i class="sw" style="background:#8fb9cc"></i>Ice on the ground today, afloat then</p>';
  if (ka < 0) h += '<p class="mid">Drawn: the middle estimate. Antarctica adds <b id="aMid"></b> of sea level; models span <span id="aSpan"></span></p>';
  if (o) h += `<ul>${BIO.map(b => `<li><i class="sw" style="background:${b.col}"></i>${b.name}</li>`).join('')}</ul><p class="fine">${m === 1 ? 'Faint: the evidence disagrees. ' : ''}${dots.visible ? 'Dots: what the pollen shows' : ''}</p>`;
  $('legend').innerHTML = h; antNow(); $('legend').hidden = !h; headRoom(); document.querySelectorAll('#showSeg button').forEach((b, i) => b.setAttribute('aria-pressed', String(i === showMode)));
}
function headRoom() { document.documentElement.style.setProperty('--head', Math.round(document.querySelector('.moment').getBoundingClientRect().bottom) + 'px'); if (laid) layout(); }
new ResizeObserver(headRoom).observe(document.querySelector('.moment'));
const show = m => { showMode = m; showNow(); dirty = true; }; document.querySelectorAll('#showSeg button').forEach((b, i) => { b.onclick = () => show(i); }); show(0);
toggle('tMtn', 'mountains', true, v => { U.uMtn.value = v ? 1 : 0; });
toggle('tLabels', 'labels', true, v => document.body.classList.toggle('show-labels', v));
toggle('tSpin', null, true, v => { spin = v; });
$('more').onclick = () => { const o = $('stageText').hidden; $('stageText').hidden = !o; $('more').setAttribute('aria-expanded', String(o)); };
$('keyBtn').onclick = $('creditBtn').onclick = e => { const id = e.currentTarget.id === 'keyBtn' ? 'layers' : 'about'; if ($(id).hidden) openPanel(id); };
$('play').onclick = togglePlay; $('compass').onclick = () => flyTo({ lon: cam.lon, lat: cam.lat, km: cam.dist * RE }, 0.7); $('globeBtn').onclick = () => flyTo({ lon: cam.lon, lat: clamp(cam.lat, -35, 45), km: homeKm() });
const zoomBy = f => flyTo({ lon: cam.lon, lat: cam.lat, km: clamp(cam.dist * f, MIN_D, MAX_D) * RE, head: cam.head, tilt: cam.tilt }, 0.45); $('zoomIn').onclick = () => zoomBy(0.55); $('zoomOut').onclick = () => zoomBy(1.8);
const keys = new Set();
addEventListener('keydown', e => {
  if (e.metaKey || e.ctrlKey || e.altKey) return; const k = e.key.toLowerCase();
  if (k === 'escape') { closePops(); setProbe(null); return; }
  if (e.target.closest?.('button, input') && (k === ' ' || k === 'enter')) return;
  if (k === 'p' || k === ' ') { togglePlay(); e.preventDefault(); } else if (k === 'n') $('compass').click(); else if (k === 'g') $('globeBtn').click(); else if (k === '[') goTime(ka < -1e-6 ? Math.min(0, kaOf(Math.ceil(yearOf(ka) / 50 - 1.02) * 50)) : Math.min(KTOP, Math.floor(ka + 1.001))); else if (k === ']') goTime(ka < 1e-6 ? Math.max(-KF, kaOf(Math.floor(yearOf(ka) / 50 + 1.02) * 50)) : Math.max(0, Math.ceil(ka - 1.001))); else if ('wasdqerfzx'.includes(k)) { keys.add(k); fly = null; stopSpin(); }
});
addEventListener('keyup', e => keys.delete(e.key.toLowerCase())); addEventListener('blur', () => keys.clear());
function stepKeys(dt) {
  if (!keys.size) return; const d = k => keys.has(k) ? 1 : 0, a = cam.head * RAD, v = Math.min(cam.dist, 1.4) * 32 * dt, x = d('d') - d('a'), y = d('w') - d('s');
  cam.lon += v * (x * Math.cos(a) + y * Math.sin(a)) / Math.max(Math.cos(cam.lat * RAD), 0.15); cam.lat += v * (y * Math.cos(a) - x * Math.sin(a)); cam.head = wrap(cam.head + (d('e') - d('q')) * 60 * dt); cam.tilt += (d('r') - d('f')) * 40 * dt; cam.dist *= Math.exp((d('x') - d('z')) * 1.4 * dt); dirty = true;
}
/* ---- the room left for the Earth: panels stand beside it, so its centre moves over, and a globe that filled the free space goes on filling it ---- */
let barH = 150, covers = [], fit = null; const off = { x: 0, y: 0 }, offTo = { x: 0, y: 0 }, calm = matchMedia('(prefers-reduced-motion: reduce)');
let homeD = 0; const homeKm = () => homeD * RE;
function layout() {
  const W = innerWidth, H = innerHeight, box = e => e.getBoundingClientRect(), bar = box($('time-bar')), open = PANELS.map(([, p]) => $(p)).find(p => !p.hidden), p = open && box(open), sheet = p && p.width > W * 0.7, was = homeD;
  barH = H - bar.top; const head = box(document.querySelector('.moment')).bottom, right = p && !sheet ? p.x + (p.width - open.offsetWidth) / 2 : W;
  offTo.x = Math.round((W - right) / 2); offTo.y = Math.round(sheet ? H / 2 - (head + H - barH - 8 - open.offsetHeight) / 2 : barH * (W < 760 && H > W ? 0.12 : 0.42));
  if (!sheet) homeD = clamp(3.35 * Math.max(H / Math.max(H - barH * 0.9, 200), 0.8 * H / right), MIN_D, MAX_D);
  if (was && !fly && Math.abs(cam.dist / was - 1) < 0.03) fit = homeD;
  covers = [...document.querySelectorAll('.glass')].filter(e => !e.hidden).map(box).map(q => [q.left, q.top, q.right, q.bottom]); dirty = true;
}
function settleView(dt) {                                             // ease toward the new centre and size
  if (fly || pts.size) fit = null; const dx = offTo.x - off.x, dy = offTo.y - off.y, k = calm.matches || !frames ? 1 : 1 - Math.exp(-dt * 9);
  if (fit) { const q = Math.log(fit / cam.dist); cam.dist = Math.abs(q) < 0.002 ? fit : cam.dist * Math.exp(q * k); if (cam.dist === fit) fit = null; dirty = true; }
  if (dx || dy) { const end = Math.abs(dx) + Math.abs(dy) < 0.6; off.x = end ? offTo.x : off.x + dx * k; off.y = end ? offTo.y : off.y + dy * k; aim(); }
}
const aim = () => { camera.setViewOffset(innerWidth, innerHeight, off.x, off.y, innerWidth, innerHeight); dirty = true; };

/* ---- frames ---- */
let slow = 0, prMax = Math.min(devicePixelRatio || 1, 2);
let wide = 0, high = 0;
function resize() {
  const w = wide = innerWidth, h = high = innerHeight, bar = $('time-bar'); laid = true; pr = Math.min(pr || prMax, prMax); renderer.setPixelRatio(pr); renderer.setSize(w, h, false); camera.aspect = w / h;
  const tw = bar.clientWidth, low = h <= 520; bar.classList.toggle('two', tw < (low ? 420 : 760)); bar.classList.toggle('slim', tw < 700); bar.classList.toggle('tiny', tw < 480);
  layout(); document.documentElement.style.setProperty('--bar', Math.round(barH) + 'px'); layout(); aim(); labels.forEach(l => { l.w = 0; });
  document.querySelectorAll('.stage').forEach(b => { b.classList.remove('tight'); b.classList.toggle('tight', b.firstChild.offsetWidth > b.clientWidth); });
  const put = [], ticks = [...$('mticks').children].map(e => { e.classList.remove('crowd'); return e; }), room = e => { const q = e.getBoundingClientRect(), hit = put.some(p => q.left < p[1] + 7 && q.right > p[0] - 7); e.classList.toggle('crowd', hit); if (!hit) put.push([q.left, q.right]); };
  for (const e of [...ticks.filter(e => /today|2300|^21,000|191,000/.test(e.textContent)).reverse(), ...ticks.filter(e => e.classList.contains('keep')), ...ticks]) if (!put.length || !e.dataset.done) { e.dataset.done = 1; room(e); } ticks.forEach(e => delete e.dataset.done);
}
addEventListener('resize', resize); new ResizeObserver(resize).observe($('time-bar')); pr = prMax; resize(); Object.assign(off, offTo); aim();
let last = 0, frames = 0, busy = 0;
function frame(now, force) {
  const dt = clamp((now - last) / 1000, 0, 0.1); last = now;
  if (innerWidth !== wide || innerHeight !== high) resize();           // folding, unfolding or turning a device does not always send an event
  stepFly(dt); stepKeys(dt); stepTime(dt); settleView(dt);
  if (spin && !fly && !document.hidden) { cam.lon = wrap(cam.lon - dt * 1.6); dirty = true; }
  if (dirty || inFlight || force) {
    dirty = inFlight > 0; placeCamera(); selectTiles(); dots.material.uniforms.uSize.value = pr * clamp(13 - Math.log2(cam.dist * RE / 700) * 1.7, 7, 13); renderer.render(scene, camera); updateLabels(); $('compass').classList.toggle('turned', Math.abs(cam.head) > 0.5 || cam.tilt > 0.5); $('needle').setAttribute('transform', `rotate(${-cam.head} 20 20)`); frames++;
    if (dt > 0.030 && !inFlight) slow++; else slow = Math.max(0, slow - 1);
    if (slow > 40 && pr > 1) { pr = Math.max(1, pr - 0.25); prMax = pr; slow = 0; resize(); }
    if (probe && !probe.g) drawProbe(); seaIceKey();
  }
}
const loop = t => { frame(t); requestAnimationFrame(loop); };
cam.dist = homeKm() / RE; setTime(KMAX);
/* ---- as an app: iOS closes it, or takes its graphics memory, once it is out of sight; within half an hour it comes back where it was ---- */
const asApp = navigator.standalone === true || matchMedia('(display-mode: standalone)').matches;
{ let was = null, again = false; try { was = JSON.parse(pref('last') || 'null'); again = sessionStorage.getItem('earthlab.again') === '1'; sessionStorage.removeItem('earthlab.again'); } catch (_) { /* nothing kept */ }
  if (was && (asApp || again) && Date.now() - was.at < 18e5 && ['lon', 'lat', 'dist', 'head', 'tilt'].every(k => Number.isFinite(was.cam?.[k])) && Number.isFinite(was.ka)) { Object.assign(cam, was.cam); stopSpin(); setTime(was.ka); } }
const keepPlace = () => pref('last', JSON.stringify({ at: Date.now(), ka: wanted ?? ka, cam: { ...cam } }));
const again = () => { for (const n of nodes.values()) for (const k in n.state) if (n.state[k] === 'failed') delete n.state[k]; for (const t of lima.values?.() || []) t.failed = false; dirty = true; };      // what failed while offline
addEventListener('online', again);
document.addEventListener('visibilitychange', () => { if (document.hidden) keepPlace(); else { resize(); again(); } }); addEventListener('pagehide', keepPlace);
canvas.addEventListener('webglcontextlost', () => { keepPlace(); const back = () => { if (document.hidden) return; const t = +pref('lost') || 0; if (Date.now() - t < 6e4) return; pref('lost', Date.now()); try { sessionStorage.setItem('earthlab.again', '1'); } catch (_) { /* starts from the beginning then */ } location.reload(); }; back(); document.addEventListener('visibilitychange', back); });
if (!asApp && /iPhone|iPad|Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1) { $('install').hidden = false; $('install').innerHTML = '<b>As an app:</b> in Safari choose Share, then Add to Home Screen. It opens without the browser around it, and places you have visited work offline.'; }
placeCamera();
await Promise.all(['0/0_0', '0/1_0'].flatMap(k => { const n = node(0, +k[2], 0); return ['h', 'c', 'i', 'm'].filter(t => HAS[t].has(k)).map(async t => { n.tex[t] = await TEXTURE[t](urlOf(t, k)); n.state[t] = 'ready'; }); }));
frame(performance.now(), true); document.body.classList.add('on', 'fresh'); setTimeout(() => document.body.classList.remove('fresh'), 1200); performance.mark('globe'); requestAnimationFrame(loop);
await (async function whole() {                                       // the other 42 steps, behind the turning globe
  const arg = { cols: LAND.cols, rows: LAND.rows, layers: TIMES.length }, put = (T, k) => pool('sheet', `data/${k}.webp?v=${TL.stamp || 0}`, arg).then(d => { T.t.image.data = T.o = d.o; T.t.needsUpdate = true; });
  await Promise.all([pool('raw', `data/${TC.file}?v=${TL.stamp || 0}`).then(im => readCoarse(im, TC.cols, TIMES.length)).then(d => { coarse.F = d.F; coarse.tex.image.data = d.H; coarse.tex.needsUpdate = true; }),
    put(landT, 'land'), loadAlps(false).then(useSet), loadEdge('na', false).then(useSet), loadEdge('eu', false).then(useSet)]);
  ready = true; document.body.classList.add('ready'); performance.mark('moves'); setTime(wanted ?? ka); moving();
  await Promise.all([loadSouth(false).then(() => { useSet(); dirty = true; }), put(climT, 'climate'), put(bioT, 'biome')]); full = true; loadPath().catch(e => console.warn('future', e.message)); performance.mark('whole'); if (probe) { probe.g = null; drawProbe(); } dirty = true;
})();
if ('serviceWorker' in navigator && (!DEBUG || location.search.includes('sw'))) navigator.serviceWorker.register('sw.js').then(() => navigator.serviceWorker.ready).then(g => { performance.getEntriesByType('resource').forEach(e => used.add(e.name)); g.active.postMessage({ keep: [location.href.split(/[?#]/)[0], ...used].filter(u => u.startsWith('http')) }); }).catch(e => console.warn('offline copy', e.message));
if (DEBUG) window.__dbg = { off, get homeD() { return homeD; }, setPath, goTime, lossAt, yearOf, kaOf, seaSince, futAt, FU, get pathIn() { return pathIn; }, get path() { return path; }, cam, U, lima, southAt, nodes, setTime, loadOld, O, Y, X, kAt, setProbe, flyTo, frame, groundAt, stateAt, coarseAt, climateAt, biomeAt, show, dots, siteUnder, get sites() { return sites; }, loadSites, groundUnder, stopSpin, camera, renderer, placeCamera, get shown() { return shown; }, get inFlight() { return inFlight; }, get queue() { return queue.length; }, get failed() { return failed; }, get ka() { return ka; }, get playing() { return playing; }, get pr() { return pr; },
  async view(k, lon, lat, km, tilt = 0, head = 0) { stopSpin(); fly = null; setPlaying(false); setTime(k); Object.assign(cam, { lon, lat, dist: km / RE, tilt, head }); placeCamera(); return this.settle(); },
  async settle(ms = 15000) { const t0 = performance.now(); let calm = 0; while (performance.now() - t0 < ms && calm < 3) { if (waiting()) { await new Promise(r => setTimeout(r, 50)); continue; } dirty = true; frame(last + 16, true); calm = inFlight || queue.length ? 0 : calm + 1; await new Promise(r => setTimeout(r, 25)); } return { ms: Math.round(performance.now() - t0), tiles: shown.length, failed }; } };
