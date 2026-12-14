/*
 * TDOA UAV localization model: a TypeScript port of simulation/tdoa_core.py.
 *
 * Architecture: satellites transmit, the UAV receives and estimates its own position.
 *   pseudorange   rho_i = ||r - s_i|| + c*dt_r + e_i
 *   TDOA          d_i1  = rho_i - rho_ref   (the receiver clock term c*dt_r cancels)
 *   estimator     weighted Gauss-Newton NLLS, W = (I + 11^T)^-1 = I - 11^T/(m+1)
 * Same constants, constellation, elevation mask and solver settings as the Python code.
 */

export const C_LIGHT = 299_792_458;
const WGS84_A = 6_378_137;
const WGS84_F = 1 / 298.257223563;
const WGS84_E2 = WGS84_F * (2 - WGS84_F);
const OMEGA_E = 7.2921151467e-5;
const MU_E = 3.986005e14;
const R_E_MEAN = 6_371_000;
export const EARTH_R = WGS84_A;

export type Vec3 = [number, number, number];
export type Mat3 = [Vec3, Vec3, Vec3];

export interface Sat {
  id: string;
  pos: Vec3;
  az: number;
  el: number;
  system: "GPS" | "Galileo";
}

const rad = (d: number) => (d * Math.PI) / 180;
const deg = (r: number) => (r * 180) / Math.PI;
export const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const add = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const norm = (a: Vec3) => Math.hypot(a[0], a[1], a[2]);
const scale = (a: Vec3, k: number): Vec3 => [a[0] * k, a[1] * k, a[2] * k];

// ------------------------------------------------------------------ frames
export function geodeticToEcef(latDeg: number, lonDeg: number, h: number): Vec3 {
  const lat = rad(latDeg), lon = rad(lonDeg);
  const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * Math.sin(lat) ** 2);
  return [
    (n + h) * Math.cos(lat) * Math.cos(lon),
    (n + h) * Math.cos(lat) * Math.sin(lon),
    (n * (1 - WGS84_E2) + h) * Math.sin(lat),
  ];
}

export function ecefToGeodetic(p: Vec3): { lat: number; lon: number; h: number } {
  const [x, y, z] = p;
  const lon = Math.atan2(y, x);
  const pr = Math.hypot(x, y);
  let lat = Math.atan2(z, pr * (1 - WGS84_E2));
  let h = 0;
  for (let i = 0; i < 8; i++) {
    const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * Math.sin(lat) ** 2);
    h = pr / Math.cos(lat) - n;
    lat = Math.atan2(z, pr * (1 - (WGS84_E2 * n) / (n + h)));
  }
  return { lat: deg(lat), lon: deg(lon), h };
}

/** Rotation R with enu = R (ecef - ecef_ref). */
export function enuMatrix(latDeg: number, lonDeg: number): Mat3 {
  const lat = rad(latDeg), lon = rad(lonDeg);
  const sl = Math.sin(lat), cl = Math.cos(lat), so = Math.sin(lon), co = Math.cos(lon);
  return [
    [-so, co, 0],
    [-sl * co, -sl * so, cl],
    [cl * co, cl * so, sl],
  ];
}

export const matVec = (m: Mat3, v: Vec3): Vec3 => [
  m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
  m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
  m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
];

// ------------------------------------------------------------------ constellation
interface WalkerSpec {
  planes: number; perPlane: number; phasing: number; a: number; incDeg: number; raan0Deg: number;
  prefix: string; system: "GPS" | "Galileo";
}
export const GPS_SPEC: WalkerSpec = { planes: 6, perPlane: 4, phasing: 1, a: 26_559_700, incDeg: 55, raan0Deg: 0, prefix: "G", system: "GPS" };
export const GAL_SPEC: WalkerSpec = { planes: 3, perPlane: 8, phasing: 1, a: 29_599_800, incDeg: 56, raan0Deg: 15, prefix: "E", system: "Galileo" };

export function walker(t: number, s: WalkerSpec): { id: string; pos: Vec3; system: Sat["system"] }[] {
  const T = s.planes * s.perPlane;
  const n = Math.sqrt(MU_E / s.a ** 3);
  const inc = rad(s.incDeg);
  const out: { id: string; pos: Vec3; system: Sat["system"] }[] = [];
  let k = 0;
  for (let p = 0; p < s.planes; p++) {
    const raan = rad(s.raan0Deg + (360 * p) / s.planes) - OMEGA_E * t;
    for (let j = 0; j < s.perPlane; j++) {
      const u = rad((360 * j) / s.perPlane + (360 * s.phasing * p) / T) + n * t;
      const xo = s.a * Math.cos(u), yo = s.a * Math.sin(u);
      out.push({
        id: `${s.prefix}${String(++k).padStart(2, "0")}`,
        system: s.system,
        pos: [
          xo * Math.cos(raan) - yo * Math.cos(inc) * Math.sin(raan),
          xo * Math.sin(raan) + yo * Math.cos(inc) * Math.cos(raan),
          yo * Math.sin(inc),
        ],
      });
    }
  }
  return out;
}

/** Orbit-plane rings (for drawing) of a Walker constellation at time t. */
export function orbitRings(t: number, s: WalkerSpec, nPts = 120): Vec3[][] {
  const inc = rad(s.incDeg);
  const rings: Vec3[][] = [];
  for (let p = 0; p < s.planes; p++) {
    const raan = rad(s.raan0Deg + (360 * p) / s.planes) - OMEGA_E * t;
    const ring: Vec3[] = [];
    for (let k = 0; k <= nPts; k++) {
      const u = (2 * Math.PI * k) / nPts;
      const xo = s.a * Math.cos(u), yo = s.a * Math.sin(u);
      ring.push([
        xo * Math.cos(raan) - yo * Math.cos(inc) * Math.sin(raan),
        xo * Math.sin(raan) + yo * Math.cos(inc) * Math.cos(raan),
        yo * Math.sin(inc),
      ]);
    }
    rings.push(ring);
  }
  return rings;
}

export function azEl(rx: Vec3, s: Vec3, R: Mat3): { az: number; el: number } {
  const e = matVec(R, sub(s, rx));
  return { az: (deg(Math.atan2(e[0], e[1])) + 360) % 360, el: deg(Math.atan2(e[2], Math.hypot(e[0], e[1]))) };
}

export function allSatellites(t: number, galileo: boolean, rx: Vec3, R: Mat3): Sat[] {
  const raw = [...walker(t, GPS_SPEC), ...(galileo ? walker(t, GAL_SPEC) : [])];
  return raw.map((r) => ({ ...r, ...azEl(rx, r.pos, R) }));
}

// ------------------------------------------------------------------ random numbers (seeded)
export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
export function gaussian(rand: () => number) {
  let u = 0;
  while (u === 0) u = rand();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rand());
}

// ------------------------------------------------------------------ measurements
export function troposphereDelay(elDeg: number, zenith = 2.3) {
  return zenith / Math.sin(rad(elDeg));
}
export function ionosphereDelay(elDeg: number, zenith = 5.0, hIon = 350e3) {
  const z = rad(90 - elDeg);
  return zenith / Math.sqrt(1 - ((R_E_MEAN * Math.sin(z)) / (R_E_MEAN + hIon)) ** 2);
}

export interface MeasOptions {
  clockBiasS: number;
  sigma: number;
  tropo: boolean;
  rand?: () => number;
  noise?: number[]; // pre-drawn noise (to show bias cancellation with the same noise)
}

export function pseudoranges(rx: Vec3, sats: Sat[], o: MeasOptions): number[] {
  return sats.map((s, i) => {
    let rho = norm(sub(rx, s.pos)) + C_LIGHT * o.clockBiasS;
    if (o.tropo) rho += troposphereDelay(s.el);
    if (o.noise) rho += o.noise[i];
    else if (o.sigma > 0 && o.rand) rho += o.sigma * gaussian(o.rand);
    return rho;
  });
}

export function tdoa(rho: number[], ref: number): { d: number[]; others: number[] } {
  const others = rho.map((_, i) => i).filter((i) => i !== ref);
  return { d: others.map((i) => rho[i] - rho[ref]), others };
}

// ------------------------------------------------------------------ 3x3 algebra
function inv3(m: number[][]): number[][] | null {
  const [a, b, c] = m[0], [d, e, f] = m[1], [g, h, k] = m[2];
  const A = e * k - f * h, B = -(d * k - f * g), Cc = d * h - e * g;
  const det = a * A + b * B + c * Cc;
  if (!isFinite(det) || Math.abs(det) < 1e-300) return null;
  const D = -(b * k - c * h), E = a * k - c * g, F = -(a * h - b * g);
  const G = b * f - c * e, H = -(a * f - c * d), K = a * e - b * d;
  return [
    [A / det, D / det, G / det],
    [B / det, E / det, H / det],
    [Cc / det, F / det, K / det],
  ];
}

function unitLos(r: Vec3, s: Vec3): Vec3 {
  const d = sub(r, s);
  return scale(d, 1 / norm(d));
}

/** Rows of the TDOA Jacobian: u_i - u_ref with u_k = (r - s_k)/||r - s_k||. */
function jacobian(r: Vec3, pos: Vec3[], ref: number, others: number[]): Vec3[] {
  const uRef = unitLos(r, pos[ref]);
  return others.map((i) => sub(unitLos(r, pos[i]), uRef));
}

/** Normal matrix H^T W H and vector H^T W v with W = I - 11^T/(m+1) (weighted) or I. */
function normalEq(H: Vec3[], v: number[], weighted: boolean) {
  const m = H.length;
  const w = weighted ? 1 / (m + 1) : 0;
  const sH: Vec3 = [0, 0, 0];
  let sv = 0;
  for (let i = 0; i < m; i++) { sH[0] += H[i][0]; sH[1] += H[i][1]; sH[2] += H[i][2]; sv += v[i]; }
  const N = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  const b = [0, 0, 0];
  for (let p = 0; p < 3; p++) {
    for (let q = 0; q < 3; q++) {
      let s = 0;
      for (let i = 0; i < m; i++) s += H[i][p] * H[i][q];
      N[p][q] = s - w * sH[p] * sH[q];
    }
    let s = 0;
    for (let i = 0; i < m; i++) s += H[i][p] * v[i];
    b[p] = s - w * sH[p] * sv;
  }
  return { N, b };
}

export interface SolveResult {
  r: Vec3;
  iterations: number;
  converged: boolean;
  history: Vec3[];
  residuals: number[];
}

export function solveTdoa(d: number[], pos: Vec3[], ref: number, others: number[], weighted = true,
                          x0: Vec3 = [0, 0, 0], maxIter = 30, tol = 1e-6): SolveResult {
  let r: Vec3 = [...x0];
  const history: Vec3[] = [[...r]];
  let converged = false, it = 0;
  for (it = 1; it <= maxIter; it++) {
    const H = jacobian(r, pos, ref, others);
    const rr = pos.map((p) => norm(sub(r, p)));
    const res = others.map((i, k) => d[k] - (rr[i] - rr[ref]));
    const { N, b } = normalEq(H, res, weighted);
    const Ni = inv3(N);
    if (!Ni) break;
    const dx: Vec3 = [
      Ni[0][0] * b[0] + Ni[0][1] * b[1] + Ni[0][2] * b[2],
      Ni[1][0] * b[0] + Ni[1][1] * b[1] + Ni[1][2] * b[2],
      Ni[2][0] * b[0] + Ni[2][1] * b[1] + Ni[2][2] * b[2],
    ];
    r = add(r, dx);
    history.push([...r]);
    if (norm(dx) < tol) { converged = true; break; }
  }
  const rr = pos.map((p) => norm(sub(r, p)));
  const residuals = others.map((i, k) => d[k] - (rr[i] - rr[ref]));
  return { r, iterations: Math.min(it, maxIter), converged, history, residuals };
}

/** Deliberately wrong comparison: treat pseudoranges as true ranges (no clock state). */
export function solveIgnoringBias(rho: number[], pos: Vec3[], maxIter = 50): Vec3 {
  let r: Vec3 = [0, 0, 0];
  for (let it = 0; it < maxIter; it++) {
    const H = pos.map((p) => unitLos(r, p));
    const res = pos.map((p, i) => rho[i] - norm(sub(r, p)));
    const { N, b } = normalEq(H, res, false);
    const Ni = inv3(N);
    if (!Ni) break;
    const dx: Vec3 = [
      Ni[0][0] * b[0] + Ni[0][1] * b[1] + Ni[0][2] * b[2],
      Ni[1][0] * b[0] + Ni[1][1] * b[1] + Ni[1][2] * b[2],
      Ni[2][0] * b[0] + Ni[2][1] * b[1] + Ni[2][2] * b[2],
    ];
    r = add(r, dx);
    if (norm(dx) < 1e-6) break;
  }
  return r;
}

// ------------------------------------------------------------------ geometry (DOP)
export interface Dop { PDOP: number; HDOP: number; VDOP: number }

export function tdoaDop(r: Vec3, pos: Vec3[], ref: number, others: number[], R: Mat3, weighted = true): Dop | null {
  const H = jacobian(r, pos, ref, others);
  const m = H.length;
  let Q: number[][] | null;
  if (weighted) {
    Q = inv3(normalEq(H, new Array(m).fill(0), true).N);
  } else {
    // Q = A C A^T with A = (H^T H)^-1 H^T and C = I + 11^T
    const Ni = inv3(normalEq(H, new Array(m).fill(0), false).N);
    if (!Ni) return null;
    const A = [0, 1, 2].map((p) => H.map((h) => Ni[p][0] * h[0] + Ni[p][1] * h[1] + Ni[p][2] * h[2]));
    const sA = A.map((row) => row.reduce((s, x) => s + x, 0));
    Q = [0, 1, 2].map((p) => [0, 1, 2].map((q) => A[p].reduce((s, x, i) => s + x * A[q][i], 0) + sA[p] * sA[q]));
  }
  if (!Q) return null;
  // Qe = R Q R^T
  const RQ = R.map((row) => [0, 1, 2].map((q) => row[0] * Q![0][q] + row[1] * Q![1][q] + row[2] * Q![2][q]));
  const Qe = RQ.map((row) => R.map((rr) => row[0] * rr[0] + row[1] * rr[1] + row[2] * rr[2]));
  const ok = Qe[0][0] > 0 && Qe[1][1] > 0 && Qe[2][2] > 0;
  if (!ok) return null;
  return { PDOP: Math.sqrt(Qe[0][0] + Qe[1][1] + Qe[2][2]), HDOP: Math.sqrt(Qe[0][0] + Qe[1][1]), VDOP: Math.sqrt(Qe[2][2]) };
}

// ------------------------------------------------------------------ satellite subset selection
export type Strategy = "best" | "highest" | "random";

export function selectSubset(rx: Vec3, vis: Sat[], n: number, strategy: Strategy, R: Mat3, seed: number): Sat[] {
  if (n >= vis.length) return [...vis];
  if (strategy === "highest") return [...vis].sort((a, b) => b.el - a.el).slice(0, n);
  if (strategy === "random") {
    const rand = mulberry32(seed ^ 0x5bd1e995);
    const idx = vis.map((_, i) => i);
    for (let i = idx.length - 1; i > 0; i--) {
      const j = Math.floor(rand() * (i + 1));
      [idx[i], idx[j]] = [idx[j], idx[i]];
    }
    return idx.slice(0, n).sort((a, b) => a - b).map((i) => vis[i]);
  }
  // greedy removal: drop the satellite whose removal raises PDOP least
  let cur = [...vis];
  while (cur.length > n) {
    let best = -1, bestP = Infinity;
    for (let k = 0; k < cur.length; k++) {
      const cand = cur.filter((_, i) => i !== k);
      const ref = argMaxEl(cand);
      const others = cand.map((_, i) => i).filter((i) => i !== ref);
      const d = tdoaDop(rx, cand.map((s) => s.pos), ref, others, R);
      const p = d ? d.PDOP : Infinity;
      if (p < bestP) { bestP = p; best = k; }
    }
    cur = cur.filter((_, i) => i !== best);
  }
  return cur;
}

export function argMaxEl(s: Sat[]) {
  let k = 0;
  for (let i = 1; i < s.length; i++) if (s[i].el > s[k].el) k = i;
  return k;
}

// ------------------------------------------------------------------ Monte Carlo
export interface McStats {
  trials: number;
  rmse3d: number; rmseH: number; rmseV: number; median3d: number; p95: number;
  diverged: number;
  enu: Vec3[];
}

function percentile(sorted: number[], p: number) {
  if (!sorted.length) return NaN;
  const x = (p / 100) * (sorted.length - 1);
  const lo = Math.floor(x), hi = Math.ceil(x);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (x - lo);
}

export function monteCarlo(rx: Vec3, sats: Sat[], ref: number, R: Mat3, o: { sigma: number; clockBiasS: number; tropo: boolean; weighted: boolean },
                           trials: number, seed: number): McStats {
  const rand = mulberry32(seed);
  const pos = sats.map((s) => s.pos);
  const enu: Vec3[] = [];
  let diverged = 0;
  for (let t = 0; t < trials; t++) {
    const rho = pseudoranges(rx, sats, { ...o, rand });
    const { d, others } = tdoa(rho, ref);
    const sol = solveTdoa(d, pos, ref, others, o.weighted);
    const e = matVec(R, sub(sol.r, rx));
    if (!isFinite(e[0]) || norm(e) > 1e6) { diverged++; continue; }
    enu.push(e);
  }
  const e3 = enu.map((e) => norm(e)).sort((a, b) => a - b);
  const ms = (f: (e: Vec3) => number) => Math.sqrt(enu.reduce((s, e) => s + f(e), 0) / Math.max(1, enu.length));
  return {
    trials, diverged, enu,
    rmse3d: ms((e) => e[0] ** 2 + e[1] ** 2 + e[2] ** 2),
    rmseH: ms((e) => e[0] ** 2 + e[1] ** 2),
    rmseV: ms((e) => e[2] ** 2),
    median3d: percentile(e3, 50),
    p95: percentile(e3, 95),
  };
}

/** Experiment-3 style sweep: random N-subsets of the visible pool, reference = highest elevation. */
export function satCountSweep(rx: Vec3, vis: Sat[], R: Mat3, sigma: number, trials: number, seed: number) {
  const rand = mulberry32(seed + 17);
  const rows: { n: number; median3d: number; p95: number; medianPdop: number }[] = [];
  for (let n = 4; n <= vis.length; n++) {
    const errs: number[] = [], pd: number[] = [];
    for (let t = 0; t < trials; t++) {
      const idx = vis.map((_, i) => i);
      for (let i = idx.length - 1; i > 0; i--) { const j = Math.floor(rand() * (i + 1)); [idx[i], idx[j]] = [idx[j], idx[i]]; }
      const sub_ = idx.slice(0, n).map((i) => vis[i]);
      const ref = argMaxEl(sub_);
      const pos = sub_.map((s) => s.pos);
      const rho = pseudoranges(rx, sub_, { clockBiasS: 1e-3, sigma, tropo: false, rand });
      const { d, others } = tdoa(rho, ref);
      const sol = solveTdoa(d, pos, ref, others, true);
      const e = norm(sub(sol.r, rx));
      errs.push(isFinite(e) ? e : 1e9);
      const dp = tdoaDop(rx, pos, ref, others, R);
      pd.push(dp ? dp.PDOP : 1e6);
    }
    errs.sort((a, b) => a - b); pd.sort((a, b) => a - b);
    rows.push({ n, median3d: percentile(errs, 50), p95: percentile(errs, 95), medianPdop: percentile(pd, 50) });
  }
  return rows;
}
