"use client";

import { useMemo, useState } from "react";
import {
  CartesianGrid, ComposedChart, Bar, Legend, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart,
  Tooltip, XAxis, YAxis, ZAxis, ReferenceLine,
} from "recharts";
import Globe3D from "./Globe3D";
import SkyPlot from "./SkyPlot";
import {
  C_LIGHT, allSatellites, argMaxEl, ecefToGeodetic, enuMatrix, gaussian, geodeticToEcef, matVec, monteCarlo,
  mulberry32, norm, pseudoranges, satCountSweep, selectSubset, solveIgnoringBias, solveTdoa, sub, tdoa, tdoaDop,
  type Sat, type Strategy,
} from "@/lib/tdoa";

// ---------------------------------------------------------------- scenario (same as the Python code)
const UAV = { lat: 33.3152, lon: 44.3661, h: 500 };
const RX = geodeticToEcef(UAV.lat, UAV.lon, UAV.h);
const RENU = enuMatrix(UAV.lat, UAV.lon);
const MASK = 10;
const SIGMA_SWEEP = [0.5, 1, 2, 5, 10, 20];

interface Settings {
  galileo: boolean;
  hour: number;
  nSats: number;
  strategy: Strategy;
  refId: string; // "auto" or a satellite id
  sigma: number;
  biasMs: number;
  weighted: boolean;
  tropo: boolean;
  seed: number;
  trials: number;
}

const DEFAULTS: Settings = {
  galileo: false, hour: 20 + 20 / 60, nSats: 7, strategy: "best", refId: "auto",
  sigma: 5, biasMs: 1, weighted: true, tropo: false, seed: 2026, trials: 1000,
};

function geometry(s: Settings) {
  const t = s.hour * 3600;
  const all = allSatellites(t, s.galileo, RX, RENU);
  const vis = all.filter((x) => x.el >= MASK);
  const n = Math.max(4, Math.min(s.nSats, vis.length));
  const used = selectSubset(RX, vis, n, s.strategy, RENU, s.seed);
  let ref = used.findIndex((x) => x.id === s.refId);
  if (ref < 0) ref = argMaxEl(used);
  return { t, all, vis, used, ref, n };
}

function compute(s: Settings) {
  const g = geometry(s);
  const { used, ref } = g;
  const pos = used.map((x) => x.pos);
  const bias = s.biasMs / 1000;
  const rand = mulberry32(s.seed);
  const noise = used.map(() => s.sigma * gaussian(rand));
  const rho = pseudoranges(RX, used, { clockBiasS: bias, sigma: s.sigma, tropo: s.tropo, noise });
  const rho0 = pseudoranges(RX, used, { clockBiasS: 0, sigma: s.sigma, tropo: s.tropo, noise });
  const { d, others } = tdoa(rho, ref);
  const d0 = tdoa(rho0, ref).d;
  const biasChange = Math.max(...d.map((v, i) => Math.abs(v - d0[i])));
  const sol = solveTdoa(d, pos, ref, others, s.weighted);
  const enu = matVec(RENU, sub(sol.r, RX));
  const est = ecefToGeodetic(sol.r);
  const naive = solveIgnoringBias(rho, pos);
  const dop = tdoaDop(RX, pos, ref, others, RENU, s.weighted);
  const dopW = tdoaDop(RX, pos, ref, others, RENU, true);
  const opts = { sigma: s.sigma, clockBiasS: bias, tropo: s.tropo, weighted: s.weighted };
  const mc = monteCarlo(RX, used, ref, RENU, opts, s.trials, s.seed + 1);
  const sweep = SIGMA_SWEEP.map((sg, i) => {
    const m = monteCarlo(RX, used, ref, RENU, { ...opts, tropo: false, sigma: sg }, 300, s.seed + 100 + i);
    return { sigma: sg, sim: m.rmse3d, pred: dop ? sg * dop.PDOP : NaN };
  });
  const countSweep = satCountSweep(RX, g.vis, RENU, s.sigma > 0 ? s.sigma : 5, 150, s.seed);
  const rows = used.map((x, i) => {
    const k = others.indexOf(i);
    const rr = norm(sub(RX, x.pos));
    return {
      sat: x, isRef: i === ref, rho: rho[i], tArr: rho[i] / C_LIGHT,
      dt: k >= 0 ? d[k] / C_LIGHT : null, dRange: k >= 0 ? d[k] : null,
      resid: k >= 0 ? sol.residuals[k] : null, geo: rr,
    };
  });
  return {
    g, sol, enu, est, naiveErr: norm(sub(naive, RX)), err3d: norm(sub(sol.r, RX)), biasChange, dop, dopW, mc, sweep,
    countSweep, rows, settings: s,
  };
}

// ---------------------------------------------------------------- formatting
const SUP: Record<string, string> = { "-": "⁻", "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹" };
const pow10 = (v: number) => "10" + String(Math.round(Math.log10(v))).split("").map((c) => SUP[c] ?? c).join("");
function fmtLen(m: number) {
  const a = Math.abs(m);
  if (a >= 1e5) return `${(m / 1e3).toFixed(1)} km`;
  if (a >= 1e3) return `${(m / 1e3).toFixed(3)} km`;
  if (a >= 1) return `${m.toFixed(2)} m`;
  if (a >= 1e-3) return `${(m * 1e3).toFixed(2)} mm`;
  return `${m.toExponential(1)} m`;
}
function niceStep(x: number) {
  const p = 10 ** Math.floor(Math.log10(x)), m = x / p;
  return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
}
const f = (v: number, d = 2) => (isFinite(v) ? v.toFixed(d) : "n/a");

const NAV = "#1f4f8b", AIR = "#9b2d6b", OCHRE = "#a9741f", GRID = "#e3e8ee", INK3 = "#6f7a87";
const axisProps = { stroke: "#16202c", tick: { fontSize: 12, fill: "#16202c" }, tickLine: { stroke: "#16202c" } } as const;

// ---------------------------------------------------------------- small UI parts
function Field({ label, value, children, hint }: { label: string; value?: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="border-t border-rule py-2.5 first:border-t-0">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-[14px] font-medium">{label}</span>
        {value && <span className="text-[14px] text-nav">{value}</span>}
      </div>
      <div className="mt-1.5">{children}</div>
      {hint && <p className="mt-1 text-[12.5px] leading-snug text-ink-3">{hint}</p>}
    </div>
  );
}

function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="grid auto-cols-fr grid-flow-col border border-rule">
      {options.map(([v, l]) => (
        <button
          key={v}
          role="radio"
          aria-checked={value === v}
          onClick={() => onChange(v)}
          className={`px-2 py-1.5 text-[13.5px] ${value === v ? "bg-nav text-white" : "bg-panel text-ink hover:bg-nav-soft"}`}
        >
          {l}
        </button>
      ))}
    </div>
  );
}

function Section({ id, title, children, note }: { id: string; title: string; children: React.ReactNode; note?: React.ReactNode }) {
  return (
    <section id={id} className="border-t border-ink pt-5 pb-10" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`} className="text-[24px] font-semibold leading-tight tracking-[-0.005em]">{title}</h2>
      {note && <div className="prose-serif mt-2 text-ink-2">{note}</div>}
      <div className="mt-5">{children}</div>
    </section>
  );
}

function Stat({ label, value, sub: subText, strong }: { label: string; value: string; sub?: string; strong?: boolean }) {
  return (
    <div>
      <div className="text-[13px] text-ink-2">{label}</div>
      <div className={strong ? "text-[34px] font-semibold leading-none text-air" : "text-[20px] font-medium leading-tight"}>{value}</div>
      {subText && <div className="mt-0.5 text-[12.5px] text-ink-3">{subText}</div>}
    </div>
  );
}

// ---------------------------------------------------------------- main component
export default function Workbench() {
  const [s, setS] = useState<Settings>(DEFAULTS);
  const [runS, setRunS] = useState<Settings>(DEFAULTS);
  const res = useMemo(() => compute(runS), [runS]);
  const live = useMemo(() => geometry(s), [s]);
  const stale = JSON.stringify(s) !== JSON.stringify(runS);
  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setS((p) => ({ ...p, [k]: v }));

  const usedIds = useMemo(() => new Set(live.used.map((x) => x.id)), [live]);
  const liveRef = live.used[live.ref]?.id ?? null;
  const liveDop = useMemo(() => {
    const others = live.used.map((_, i) => i).filter((i) => i !== live.ref);
    return tdoaDop(RX, live.used.map((x) => x.pos), live.ref, others, RENU, s.weighted);
  }, [live, s.weighted]);

  const run = () => { const next = { ...s, nSats: live.n }; setS(next); setRunS(next); };

  const scatter = res.mc.enu.map((e) => ({ e: e[0], n: e[1] }));
  const raw = Math.max(1, ...scatter.map((p) => Math.max(Math.abs(p.e), Math.abs(p.n))).sort((a, b) => a - b).slice(0, Math.ceil(scatter.length * 0.99)));
  const step = niceStep(raw / 2.5);
  const lim = Math.ceil(raw / step) * step;
  const sTicks = Array.from({ length: Math.round((2 * lim) / step) + 1 }, (_, i) => -lim + i * step);
  const conv = res.sol.history.map((h, i) => ({ it: i, err: Math.max(1e-10, norm(sub(h, RX))) }));

  return (
    <div className="grid gap-8 lg:grid-cols-[320px_minmax(0,1fr)]">
      {/* ------------------------------------------------ controls */}
      <aside className="lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:self-start lg:overflow-y-auto" aria-label="Simulation settings">
        <div className="border border-rule bg-panel px-4 pb-4 pt-2">
          <Field label="Constellation">
            <Segmented label="Constellation" value={s.galileo ? "gal" : "gps"} options={[["gps", "GPS"], ["gal", "GPS + Galileo"]]}
              onChange={(v) => setS((p) => ({ ...p, galileo: v === "gal", nSats: v === "gal" ? Math.max(p.nSats, 10) : Math.min(p.nSats, 7), refId: "auto" }))} />
          </Field>
          <Field label="Time of day" value={`${String(Math.floor(s.hour)).padStart(2, "0")}:${String(Math.round((s.hour % 1) * 60)).padStart(2, "0")}`}
            hint="Satellites move; geometry changes through the day.">
            <input type="range" min={0} max={23.75} step={0.25} value={s.hour} aria-label="Time of day in hours"
              onChange={(e) => setS((p) => ({ ...p, hour: +e.target.value, refId: "auto" }))} />
          </Field>
          <Field label="Satellites used" value={`${live.n} of ${live.vis.length} visible`}>
            <input type="range" min={4} max={live.vis.length} step={1} value={live.n} aria-label="Number of satellites used"
              onChange={(e) => setS((p) => ({ ...p, nSats: +e.target.value }))} />
            <div className="mt-2">
              <Segmented label="Subset choice" value={s.strategy} options={[["best", "Lowest PDOP"], ["highest", "Highest"], ["random", "Random"]]}
                onChange={(v) => set("strategy", v)} />
            </div>
          </Field>
          <Field label="Reference satellite" hint="Or select a satellite in the sky plot.">
            <select value={usedIds.has(s.refId) ? s.refId : "auto"} onChange={(e) => set("refId", e.target.value)}
              className="w-full border border-rule bg-panel px-2 py-1.5 text-[14px]" aria-label="Reference satellite">
              <option value="auto">Highest elevation ({live.used[argMaxEl(live.used)]?.id})</option>
              {live.used.map((x) => <option key={x.id} value={x.id}>{x.id}, elevation {x.el.toFixed(1)}°</option>)}
            </select>
          </Field>
          <Field label="Pseudorange noise σ" value={`${s.sigma.toFixed(1)} m`} hint={`${(s.sigma / C_LIGHT * 1e9).toFixed(1)} ns of timing noise per satellite`}>
            <input type="range" min={0} max={30} step={0.5} value={s.sigma} aria-label="Pseudorange noise standard deviation in metres"
              onChange={(e) => set("sigma", +e.target.value)} />
          </Field>
          <Field label="Receiver clock bias" value={`${s.biasMs.toFixed(2)} ms`} hint={`c·δt = ${(s.biasMs / 1000 * C_LIGHT / 1e3).toFixed(1)} km added to every pseudorange`}>
            <input type="range" min={-10} max={10} step={0.05} value={s.biasMs} aria-label="Receiver clock bias in milliseconds"
              onChange={(e) => set("biasMs", +e.target.value)} />
          </Field>
          <Field label="Least-squares weighting" hint="Weighted uses the correlation that the shared reference introduces.">
            <Segmented label="Weighting" value={s.weighted ? "w" : "o"} options={[["w", "Weighted"], ["o", "Unweighted"]]}
              onChange={(v) => set("weighted", v === "w")} />
          </Field>
          <Field label="Error sources">
            <label className="flex items-center gap-2 text-[14px]">
              <input type="checkbox" checked={s.tropo} onChange={(e) => set("tropo", e.target.checked)} className="accent-nav" />
              Uncorrected troposphere (2.3 m zenith)
            </label>
          </Field>
          <Field label="Monte Carlo trials and seed">
            <div className="flex gap-2">
              <select value={s.trials} onChange={(e) => set("trials", +e.target.value)} className="flex-1 border border-rule bg-panel px-2 py-1.5 text-[14px]" aria-label="Monte Carlo trials">
                {[200, 500, 1000, 2000].map((n) => <option key={n} value={n}>{n} trials</option>)}
              </select>
              <input type="number" value={s.seed} onChange={(e) => set("seed", Math.max(0, Math.floor(+e.target.value || 0)))}
                className="w-24 border border-rule bg-panel px-2 py-1.5 text-[14px]" aria-label="Random seed" />
            </div>
          </Field>
          <button onClick={run} className="mt-2 w-full bg-air py-2.5 text-[16px] font-semibold text-white hover:bg-[#82245a]">
            Run simulation
          </button>
          <p className="mt-2 min-h-[2.4em] text-[12.5px] leading-snug text-ink-3" aria-live="polite">
            {stale ? "Settings changed. Run the simulation to update the results." : `Results for seed ${runS.seed}, ${runS.trials} Monte Carlo trials.`}
          </p>
          <button onClick={() => { setS(DEFAULTS); setRunS(DEFAULTS); }} className="text-[13px] text-nav underline underline-offset-2">Reset to the report scenario</button>
        </div>
      </aside>

      {/* ------------------------------------------------ results */}
      <div className="min-w-0">
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
          <figure className="border border-rule bg-panel">
            <Globe3D sats={live.all} usedIds={usedIds} refId={liveRef} rx={RX} t={live.t} galileo={s.galileo} lat={UAV.lat} lon={UAV.lon} />
            <figcaption className="border-t border-rule px-3 py-2 text-[13px] text-ink-2">
              Earth-centred, Earth-fixed frame. Filled: satellites in use. Open: visible but unused. Grey: below the 10° mask or behind the Earth.
              Magenta: reference satellite. Circles are GPS, diamonds Galileo.
            </figcaption>
          </figure>
          <div className="flex flex-col gap-4">
            <figure className="border border-rule bg-panel p-3">
              <SkyPlot sats={live.vis} usedIds={usedIds} refId={liveRef} mask={MASK} onPickRef={(id) => set("refId", id)} />
              <figcaption className="mt-1 text-[13px] text-ink-2">Sky seen from the UAV. Centre is overhead; the shaded ring is below the mask.</figcaption>
            </figure>
            <div className="border border-rule bg-panel p-3 text-[14px]">
              <div className="text-ink-2">Geometry of the selection</div>
              <div className="mt-1 grid grid-cols-3 gap-2">
                <Stat label="PDOP" value={liveDop ? f(liveDop.PDOP) : "n/a"} />
                <Stat label="HDOP" value={liveDop ? f(liveDop.HDOP) : "n/a"} />
                <Stat label="VDOP" value={liveDop ? f(liveDop.VDOP) : "n/a"} />
              </div>
              <p className="mt-2 text-[12.5px] leading-snug text-ink-3">
                {live.n} satellites give {live.n - 1} TDOAs for 3 unknowns ({live.n - 4} redundant).
              </p>
            </div>
          </div>
        </div>

        {/* position fix */}
        <div className={`mt-6 border border-rule bg-panel p-4 transition-opacity ${stale ? "opacity-60" : ""}`}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-[20px] font-semibold">Single position fix</h2>
            <span className="text-[13px] text-ink-3">
              {res.g.n} satellites, reference {res.g.used[res.g.ref].id}, σ = {res.settings.sigma} m, {res.settings.weighted ? "weighted" : "unweighted"} least squares
            </span>
          </div>
          <div className="mt-4 grid gap-6 sm:grid-cols-2 xl:grid-cols-4">
            <Stat strong label="3-D position error" value={fmtLen(res.err3d)} sub={res.dop ? `expected RMS σ·PDOP = ${fmtLen(res.settings.sigma * res.dop.PDOP)}` : undefined} />
            <Stat label="Error east, north, up" value={`${f(res.enu[0], 1)}, ${f(res.enu[1], 1)}, ${f(res.enu[2], 1)} m`} />
            <div>
              <div className="text-[13px] text-ink-2">True position</div>
              <div className="text-[16px] leading-snug">{UAV.lat.toFixed(5)}° N, {UAV.lon.toFixed(5)}° E<br />{UAV.h.toFixed(1)} m ellipsoidal height</div>
            </div>
            <div>
              <div className="text-[13px] text-ink-2">Estimated position</div>
              <div className="text-[16px] leading-snug">{res.est.lat.toFixed(5)}° N, {res.est.lon.toFixed(5)}° E<br />{res.est.h.toFixed(1)} m ellipsoidal height</div>
            </div>
          </div>
          <div className="mt-5 grid gap-4 border-t border-rule pt-4 text-[14px] md:grid-cols-3">
            <p><span className="font-medium">Clock bias.</span> c·δt = {fmtLen(res.settings.biasMs / 1000 * C_LIGHT)} sits in every pseudorange.
              Removing it changes no TDOA by more than {res.biasChange < 1e-6 ? "1 µm (floating-point level)" : fmtLen(res.biasChange)}.</p>
            <p><span className="font-medium">Without differencing.</span> Treating the pseudoranges as true ranges, with no clock state, misplaces the UAV by <span className="text-air">{fmtLen(res.naiveErr)}</span>.</p>
            <p><span className="font-medium">Solver.</span> Gauss–Newton from the Earth&rsquo;s centre {res.sol.converged ? `converged in ${res.sol.iterations} iterations` : `did not converge in ${res.sol.iterations} iterations`}.
              Largest post-fit residual {fmtLen(Math.max(...res.sol.residuals.map(Math.abs)))}.</p>
          </div>
        </div>

        <div className="mt-10" />
        <Section id="measurements" title="Measurements at the UAV"
          note={<p>Arrival times are counted on the UAV&rsquo;s own clock from the common transmit epoch, so each one carries the same clock offset. Differences against the reference satellite remove it.</p>}>
          <div className="overflow-x-auto border border-rule bg-panel">
            <table className="w-full min-w-[760px] text-right text-[14px]">
              <thead className="border-b border-ink text-[13px] text-ink-2">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">Satellite</th>
                  <th className="px-3 py-2 font-medium">Azimuth</th>
                  <th className="px-3 py-2 font-medium">Elevation</th>
                  <th className="px-3 py-2 font-medium">Pseudorange ρ<sub>i</sub></th>
                  <th className="px-3 py-2 font-medium">Arrival t<sub>i</sub></th>
                  <th className="px-3 py-2 font-medium">Δt<sub>i,ref</sub></th>
                  <th className="px-3 py-2 font-medium">cΔt<sub>i,ref</sub></th>
                  <th className="px-3 py-2 font-medium">Post-fit residual</th>
                </tr>
              </thead>
              <tbody>
                {res.rows.map((r) => (
                  <tr key={r.sat.id} className={`border-b border-grid last:border-b-0 ${r.isRef ? "bg-air-soft" : ""}`}>
                    <td className="px-3 py-1.5 text-left font-medium">{r.sat.id}{r.isRef && <span className="ml-2 text-[12.5px] font-normal text-air">reference</span>}</td>
                    <td className="px-3 py-1.5">{r.sat.az.toFixed(1)}°</td>
                    <td className="px-3 py-1.5">{r.sat.el.toFixed(1)}°</td>
                    <td className="px-3 py-1.5">{(r.rho / 1e3).toFixed(3)} km</td>
                    <td className="px-3 py-1.5">{(r.tArr * 1e3).toFixed(6)} ms</td>
                    <td className="px-3 py-1.5">{r.dt === null ? "0" : `${(r.dt * 1e6).toFixed(4)} µs`}</td>
                    <td className="px-3 py-1.5">{r.dRange === null ? "0" : `${(r.dRange / 1e3).toFixed(3)} km`}</td>
                    <td className="px-3 py-1.5">{r.resid === null ? "" : `${(Math.abs(r.resid) < 0.005 ? 0 : r.resid).toFixed(2)} m`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>

        <Section id="estimation" title="Estimation and Monte Carlo statistics"
          note={<p>Left: how fast Gauss–Newton closes on the solution. Right: {res.mc.enu.length} independent noisy fixes of the same scenario, with the truth at the origin. The magenta point is the single fix above.</p>}>
          <div className="grid gap-6 lg:grid-cols-2">
            <figure className="border border-rule bg-panel p-3">
              <figcaption className="mb-2 text-[14px] font-medium">3-D error after each Gauss–Newton iteration</figcaption>
              <ResponsiveContainer width="100%" height={270}>
                <LineChart data={conv} margin={{ top: 8, right: 16, bottom: 22, left: 8 }}>
                  <CartesianGrid stroke={GRID} />
                  <XAxis dataKey="it" {...axisProps} label={{ value: "iteration", position: "insideBottom", offset: -12, fontSize: 13 }} />
                  <YAxis scale="log" domain={[1e-10, 1e8]} ticks={[1e-9, 1e-6, 1e-3, 1, 1e3, 1e6]} tickFormatter={pow10} allowDataOverflow {...axisProps}
                    label={{ value: "error [m]", angle: -90, position: "insideLeft", fontSize: 13 }} />
                  <Tooltip formatter={(v) => fmtLen(Number(v))} labelFormatter={(l) => `iteration ${l}`} />
                  <Line dataKey="err" stroke={AIR} strokeWidth={2} dot={{ r: 3, fill: AIR }} isAnimationActive={false} name="3-D error" />
                </LineChart>
              </ResponsiveContainer>
            </figure>
            <figure className="border border-rule bg-panel p-3">
              <figcaption className="mb-2 text-[14px] font-medium">Horizontal error of each Monte Carlo fix</figcaption>
              <ResponsiveContainer width="100%" height={270}>
                <ScatterChart margin={{ top: 8, right: 16, bottom: 22, left: 8 }}>
                  <CartesianGrid stroke={GRID} />
                  <XAxis type="number" dataKey="e" domain={[-lim, lim]} ticks={sTicks} tickFormatter={(v) => String(+Number(v).toPrecision(6))} allowDataOverflow {...axisProps}
                    label={{ value: "east error [m]", position: "insideBottom", offset: -12, fontSize: 13 }} />
                  <YAxis type="number" dataKey="n" domain={[-lim, lim]} ticks={sTicks} tickFormatter={(v) => String(+Number(v).toPrecision(6))} allowDataOverflow {...axisProps}
                    label={{ value: "north error [m]", angle: -90, position: "insideLeft", fontSize: 13 }} />
                  <ZAxis range={[8, 8]} />
                  <ReferenceLine x={0} stroke={INK3} />
                  <ReferenceLine y={0} stroke={INK3} />
                  <Scatter data={scatter} fill={NAV} fillOpacity={0.35} isAnimationActive={false} name="Monte Carlo fixes" />
                  <Scatter data={[{ e: res.enu[0], n: res.enu[1] }]} fill={AIR} shape="diamond" isAnimationActive={false} name="single fix" />
                </ScatterChart>
              </ResponsiveContainer>
            </figure>
          </div>
          <div className="mt-4 grid gap-6 border border-rule bg-panel p-4 sm:grid-cols-3 xl:grid-cols-6">
            <Stat label="3-D RMSE" value={fmtLen(res.mc.rmse3d)} sub={res.dop ? `σ·PDOP = ${fmtLen(res.settings.sigma * res.dop.PDOP)}` : undefined} />
            <Stat label="Horizontal RMSE" value={fmtLen(res.mc.rmseH)} sub={res.dop ? `σ·HDOP = ${fmtLen(res.settings.sigma * res.dop.HDOP)}` : undefined} />
            <Stat label="Vertical RMSE" value={fmtLen(res.mc.rmseV)} sub={res.dop ? `σ·VDOP = ${fmtLen(res.settings.sigma * res.dop.VDOP)}` : undefined} />
            <Stat label="Median 3-D error" value={fmtLen(res.mc.median3d)} />
            <Stat label="95th percentile" value={fmtLen(res.mc.p95)} />
            <Stat label="Failed fixes" value={`${res.mc.diverged} of ${res.mc.trials}`} />
          </div>
          {res.settings.tropo && <p className="prose-serif mt-3 text-ink-2">The uncorrected troposphere is a bias, not noise: it differs from satellite to satellite, so differencing does not remove it, and the RMSE therefore exceeds the σ·DOP prediction, mainly in the vertical.</p>}
          {!res.settings.weighted && res.dopW && res.dop && <p className="prose-serif mt-3 text-ink-2">Unweighted least squares ignores the correlation introduced by the shared reference: PDOP {f(res.dop.PDOP)} against {f(res.dopW.PDOP)} for the weighted solution. With weighting, the choice of reference satellite no longer matters.</p>}
        </Section>

        <Section id="comparison" title="Comparison across conditions"
          note={<p>Both sweeps reuse the current scenario. Left: the selected geometry at six noise levels, 300 trials each. Right: random subsets of the {res.g.vis.length} visible satellites, 150 trials per count, the method of Experiment 3 in the report.</p>}>
          <div className="grid gap-6 lg:grid-cols-2">
            <figure className="border border-rule bg-panel p-3">
              <figcaption className="mb-2 text-[14px] font-medium">3-D RMSE against pseudorange noise</figcaption>
              <ResponsiveContainer width="100%" height={270}>
                <LineChart data={res.sweep} margin={{ top: 8, right: 16, bottom: 22, left: 8 }}>
                  <CartesianGrid stroke={GRID} />
                  <XAxis dataKey="sigma" type="number" domain={[0, 20]} ticks={[0, 5, 10, 15, 20]} {...axisProps}
                    label={{ value: "σ [m]", position: "insideBottom", offset: -12, fontSize: 13 }} />
                  <YAxis {...axisProps} label={{ value: "3-D RMSE [m]", angle: -90, position: "insideLeft", fontSize: 13 }} />
                  <Tooltip formatter={(v) => fmtLen(Number(v))} labelFormatter={(l) => `σ = ${l} m`} />
                  <Legend verticalAlign="top" height={26} iconType="plainline" wrapperStyle={{ fontSize: 13 }} />
                  <Line dataKey="pred" name="σ × PDOP" stroke={INK3} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
                  <Line dataKey="sim" name="simulated" stroke={AIR} strokeWidth={2} dot={{ r: 3.5, fill: "#fff", strokeWidth: 1.6 }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </figure>
            <figure className="border border-rule bg-panel p-3">
              <figcaption className="mb-2 text-[14px] font-medium">Effect of the number of satellites (σ = {res.settings.sigma > 0 ? res.settings.sigma : 5} m)</figcaption>
              <ResponsiveContainer width="100%" height={270}>
                <ComposedChart data={res.countSweep} margin={{ top: 8, right: 8, bottom: 22, left: 8 }}>
                  <CartesianGrid stroke={GRID} />
                  <XAxis dataKey="n" {...axisProps} label={{ value: "satellites used", position: "insideBottom", offset: -12, fontSize: 13 }} />
                  <YAxis yAxisId="e" {...axisProps} label={{ value: "median 3-D error [m]", angle: -90, position: "insideLeft", fontSize: 13 }} />
                  <YAxis yAxisId="p" orientation="right" {...axisProps} label={{ value: "median PDOP", angle: 90, position: "insideRight", fontSize: 13 }} />
                  <Tooltip formatter={(v, name) => (name === "median PDOP" ? f(Number(v)) : fmtLen(Number(v)))} labelFormatter={(l) => `${l} satellites`} />
                  <Legend verticalAlign="top" height={26} wrapperStyle={{ fontSize: 13 }} />
                  <Bar yAxisId="e" dataKey="median3d" name="median 3-D error" fill={NAV} fillOpacity={0.85} isAnimationActive={false} />
                  <Line yAxisId="p" dataKey="medianPdop" name="median PDOP" stroke={OCHRE} strokeWidth={2} dot={{ r: 3, fill: OCHRE }} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </figure>
          </div>
        </Section>
      </div>
    </div>
  );
}
