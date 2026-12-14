"""
run_experiments.py - experiments, validation and figures for
"UAV Localization Using Time Difference of Arrival (TDOA) from Satellite Signals"

Usage:  python run_experiments.py
Writes every numerical result to output/results.json, tables to output/*.csv
and figures to output/*.svg (and .png). Seeded: results are reproducible.
"""
from __future__ import annotations

import csv
import itertools
import json
import time
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from tdoa_core import (C_LIGHT, WGS84_A, geodetic_to_ecef, ecef_to_enu_matrix, walker_constellation,
                       visible, pseudoranges, arrival_times, tdoa_from_pseudoranges, tdoa_covariance,
                       tdoa_model, solve_tdoa_gn, solve_pseudorange_gn, solve_toa_ignoring_bias,
                       tdoa_dop, pseudorange_dop, troposphere_delay, ionosphere_delay)

OUT = Path(__file__).resolve().parent / "output"
OUT.mkdir(exist_ok=True)

# ---------------------------------------------------------------- scenario
SEED = 2026
UAV_LAT, UAV_LON, UAV_H = 33.3152, 44.3661, 500.0     # UAV over Baghdad, 500 m above the ellipsoid
EPOCH_S = 73_200.0                                   # reference epoch (median-PDOP epoch of the day)
MASK_DEG = 10.0                                      # elevation mask
SIGMA_NOMINAL = 5.0                                  # nominal 1-sigma pseudorange noise [m]
CLOCK_BIAS_S = 1.0e-3                                # receiver clock bias used in the scenario [s]
GALILEO = dict(n_planes=3, per_plane=8, phasing=1, a=29_599_800.0, inc=np.radians(56.0), raan0_deg=15.0)

R_TRUE = geodetic_to_ecef(UAV_LAT, UAV_LON, UAV_H)
R_ENU = ecef_to_enu_matrix(UAV_LAT, UAV_LON)


def constellation(t, system="GPS"):
    gps = walker_constellation(t)
    if system == "GPS":
        return gps, np.array(["G%02d" % (k + 1) for k in range(len(gps))])
    gal = walker_constellation(t, **GALILEO)
    ids = ["G%02d" % (k + 1) for k in range(len(gps))] + ["E%02d" % (k + 1) for k in range(len(gal))]
    return np.vstack([gps, gal]), np.array(ids)


def visible_set(t, system="GPS"):
    S, ids = constellation(t, system)
    idx, az, el = visible(R_TRUE, S, UAV_LAT, UAV_LON, MASK_DEG)
    return S[idx], ids[idx], az[idx], el[idx], S, ids, el


def solve_once(sats, ref, sigma, rng, clock_bias=CLOCK_BIAS_S, weighted=True, extra=None):
    rho = pseudoranges(R_TRUE, sats, clock_bias, sigma, rng, extra)
    d, others = tdoa_from_pseudoranges(rho, ref)
    r_hat, info = solve_tdoa_gn(d, sats, ref, others, weighted=weighted)
    return r_hat, info


def enu_err(r_hat):
    return R_ENU @ (r_hat - R_TRUE)


# ---------------------------------------------------------------- style
for fp in ("C:/Windows/Fonts/bahnschrift.ttf",):
    if Path(fp).exists():
        font_manager.fontManager.addfont(fp)
INK, BLUE, MAG, SAND, GREY, LIGHT = "#17202B", "#1F4F8B", "#9B2D6B", "#B9822A", "#98A2AE", "#E4E8EE"
plt.rcParams.update({
    "font.family": ["Bahnschrift", "DejaVu Sans"], "mathtext.fontset": "stixsans",
    "font.size": 8.2, "axes.labelsize": 8.2, "axes.titlesize": 8.4, "axes.titleweight": "normal",
    "axes.edgecolor": INK, "axes.labelcolor": INK, "axes.linewidth": 0.6,
    "xtick.color": INK, "ytick.color": INK, "xtick.labelsize": 7.4, "ytick.labelsize": 7.4,
    "xtick.direction": "out", "ytick.direction": "out", "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "legend.fontsize": 7.2, "legend.frameon": False, "axes.grid": True, "grid.color": LIGHT,
    "grid.linewidth": 0.55, "axes.spines.top": False, "axes.spines.right": False,
    "svg.fonttype": "path", "savefig.bbox": "tight", "savefig.pad_inches": 0.03,
})
FULL_W = 6.77   # inches (172 mm text width)


def logfmt(axis):
    """Log-axis tick labels as 10^n rendered by the STIX math font (the body font has no U+2212)."""
    from matplotlib.ticker import FuncFormatter, LogLocator
    axis.set_major_locator(LogLocator(base=10))
    axis.set_major_formatter(FuncFormatter(lambda v, _: "1" if v == 1 else ("10" if v == 10 else f"$10^{{{int(round(np.log10(v)))}}}$")))
    axis.set_minor_formatter(FuncFormatter(lambda v, _: ""))


def save(fig, name):
    fig.savefig(OUT / f"{name}.svg")
    fig.savefig(OUT / f"{name}.png", dpi=200)
    plt.close(fig)


def skyplot(ax, az, el, labels=None, ref=None, color=BLUE, size=26):
    ax.set_theta_zero_location("N"); ax.set_theta_direction(-1)
    ax.set_rlim(90, 0); ax.set_rticks([0, 30, 60, 90]); ax.set_yticklabels(["", "30°", "60°", ""], fontsize=6.4)
    ax.set_xticks(np.radians([0, 90, 180, 270])); ax.set_xticklabels(["N", "E", "S", "W"], fontsize=7)
    ax.grid(color=LIGHT, lw=0.6)
    th = np.linspace(0, 2 * np.pi, 200)
    ax.fill_between(th, MASK_DEG, 0, color=LIGHT, alpha=0.7, lw=0)
    ax.scatter(np.radians(az), el, s=size, c=color, zorder=3, edgecolors="white", linewidths=0.6)
    if ref is not None:
        ax.scatter(np.radians(az[ref]), el[ref], s=size * 3.2, facecolors="none", edgecolors=MAG, linewidths=1.2, zorder=4)
    if labels is not None:
        for k, (a, e, l) in enumerate(zip(az, el, labels)):
            off = (4, 3) if k % 2 == 0 else (-4, -9)
            ax.annotate(l, (np.radians(a), e), xytext=off, textcoords="offset points", fontsize=6.2, color=INK,
                        ha="left" if k % 2 == 0 else "right")


# ================================================================ EXPERIMENT 1 - ideal measurements
def experiment1():
    sats, ids, az, el, *_ = visible_set(EPOCH_S)
    ref = int(np.argmax(el))
    rows = []
    rho = pseudoranges(R_TRUE, sats, CLOCK_BIAS_S)
    t_arr = arrival_times(rho)
    d, others = tdoa_from_pseudoranges(rho, ref)
    geo = np.linalg.norm(sats - R_TRUE, axis=1)
    for k in range(len(sats)):
        j = np.nonzero(others == k)[0]
        rows.append({"id": ids[k], "az_deg": float(az[k]), "el_deg": float(el[k]), "range_km": float(geo[k] / 1e3),
                     "pseudorange_km": float(rho[k] / 1e3), "arrival_ms": float(t_arr[k] * 1e3),
                     "tdoa_us": None if k == ref else float(d[j[0]] / C_LIGHT * 1e6),
                     "range_diff_km": None if k == ref else float(d[j[0]] / 1e3), "is_ref": k == ref})
    r_hat, info = solve_tdoa_gn(d, sats, ref, others)
    bias_tests = []
    d0, _ = tdoa_from_pseudoranges(pseudoranges(R_TRUE, sats, 0.0), ref)
    for b in (0.0, 1e-6, 1e-3, 1e-2):
        rb = pseudoranges(R_TRUE, sats, b)
        db, _ = tdoa_from_pseudoranges(rb, ref)
        rh, inf = solve_tdoa_gn(db, sats, ref, others)
        rw = solve_toa_ignoring_bias(rb, sats)
        bias_tests.append({"bias_s": b, "bias_m": b * C_LIGHT, "max_tdoa_change_m": float(np.max(np.abs(db - d0))),
                           "tdoa_error_m": float(np.linalg.norm(rh - R_TRUE)), "iterations": inf["iterations"],
                           "toa_ignoring_bias_error_m": float(np.linalg.norm(rw - R_TRUE))})
    # equivalence with the 4-state pseudorange solution and SciPy cross-check (noisy case)
    rng = np.random.default_rng(SEED)
    rho_n = pseudoranges(R_TRUE, sats, CLOCK_BIAS_S, SIGMA_NOMINAL, rng)
    dn, _ = tdoa_from_pseudoranges(rho_n, ref)
    r_t, _ = solve_tdoa_gn(dn, sats, ref, others)
    r_p, b_p = solve_pseudorange_gn(rho_n, sats)
    L = np.linalg.cholesky(np.linalg.inv(tdoa_covariance(len(others))))
    sp = least_squares(lambda x: L.T @ (dn - tdoa_model(x, sats, ref, others)), np.zeros(3), method="lm",
                       xtol=1e-15, ftol=1e-15, gtol=1e-15)
    return {"epoch_s": EPOCH_S, "ref_id": ids[ref], "n_visible": len(sats), "table": rows,
            "noiseless_error_m": float(np.linalg.norm(r_hat - R_TRUE)), "noiseless_iterations": info["iterations"],
            "bias_tests": bias_tests,
            "equivalence": {"tdoa_vs_pseudorange_m": float(np.linalg.norm(r_t - r_p)),
                            "pseudorange_bias_estimate_m": float(b_p), "true_bias_m": CLOCK_BIAS_S * C_LIGHT,
                            "tdoa_vs_scipy_m": float(np.linalg.norm(r_t - sp.x)),
                            "noisy_error_m": float(np.linalg.norm(r_t - R_TRUE)),
                            "pdop_tdoa": tdoa_dop(R_TRUE, sats, ref, others, UAV_LAT, UAV_LON)["PDOP"],
                            "pdop_pseudorange": pseudorange_dop(R_TRUE, sats, UAV_LAT, UAV_LON)},
            "history_error_m": [float(np.linalg.norm(h - R_TRUE)) for h in info["history"]]}


# ================================================================ EXPERIMENT 2 - noise levels
SIGMAS = [0.5, 1.0, 2.0, 5.0, 10.0, 20.0]


def experiment2(rng, trials=2000):
    sats, ids, az, el, *_ = visible_set(EPOCH_S)
    ref = int(np.argmax(el))
    others = np.array([i for i in range(len(sats)) if i != ref])
    dop = tdoa_dop(R_TRUE, sats, ref, others, UAV_LAT, UAV_LON)
    rows = []
    for s in SIGMAS:
        E = np.array([enu_err(solve_once(sats, ref, s, rng)[0]) for _ in range(trials)])
        e3 = np.linalg.norm(E, axis=1); eh = np.linalg.norm(E[:, :2], axis=1)
        rows.append({"sigma_m": s, "sigma_ns": s / C_LIGHT * 1e9, "tdoa_sigma_m": s * np.sqrt(2),
                     "mean_3d_m": float(e3.mean()), "rmse_3d_m": float(np.sqrt(np.mean(e3 ** 2))),
                     "p95_3d_m": float(np.percentile(e3, 95)),
                     "rmse_h_m": float(np.sqrt(np.mean(eh ** 2))), "rmse_v_m": float(np.sqrt(np.mean(E[:, 2] ** 2))),
                     "pred_rmse_3d_m": s * dop["PDOP"], "pred_rmse_h_m": s * dop["HDOP"], "pred_rmse_v_m": s * dop["VDOP"],
                     "mean_bias_enu_m": E.mean(axis=0).tolist(), "trials": trials})
    return {"PDOP": dop["PDOP"], "HDOP": dop["HDOP"], "VDOP": dop["VDOP"], "rows": rows}


# ================================================================ EXPERIMENT 3 - number of satellites
def experiment3(rng, trials=1500):
    sats_all, ids_all, az, el, *_ = visible_set(EPOCH_S, "GPS+Galileo")
    n_vis = len(sats_all)
    rows, box = [], {}
    for n in range(4, n_vis + 1):
        errs, pdops, bad, nonconv = [], [], 0, 0
        for _ in range(trials):
            sub = rng.choice(n_vis, size=n, replace=False)
            s = sats_all[sub]; e = el[sub]
            ref = int(np.argmax(e)); others = np.array([i for i in range(n) if i != ref])
            pd = tdoa_dop(R_TRUE, s, ref, others, UAV_LAT, UAV_LON)["PDOP"]
            r_hat, info = solve_once(s, ref, SIGMA_NOMINAL, rng)
            err = float(np.linalg.norm(r_hat - R_TRUE))
            nonconv += (not info["converged"])
            bad += err > 1000.0
            errs.append(err); pdops.append(pd)
        errs = np.array(errs); pdops = np.array(pdops)
        box[n] = errs
        rows.append({"n_sats": n, "n_tdoa": n - 1, "redundancy": n - 4, "median_pdop": float(np.median(pdops)),
                     "p90_pdop": float(np.percentile(pdops, 90)), "median_3d_m": float(np.median(errs)),
                     "p95_3d_m": float(np.percentile(errs, 95)), "frac_over_1km": bad / trials,
                     "frac_nonconverged": nonconv / trials, "trials": trials})
    return {"n_visible_pool": n_vis, "rows": rows}, box


# ================================================================ EXPERIMENT 4 - geometry and reference choice
def experiment4(rng, trials=2000, n=5):
    sats_all, ids_all, az, el, *_ = visible_set(EPOCH_S, "GPS+Galileo")
    combos = list(itertools.combinations(range(len(sats_all)), n))
    pd = []
    for c in combos:
        c = np.array(c); ref = int(np.argmax(el[c])); oth = np.array([i for i in range(n) if i != ref])
        pd.append(tdoa_dop(R_TRUE, sats_all[c], ref, oth, UAV_LAT, UAV_LON)["PDOP"])
    pd = np.array(pd); order = np.argsort(pd)
    picks = {"good": order[0], "typical": order[len(order) // 2], "poor": order[-1]}
    cases = {}
    for name, k in picks.items():
        c = np.array(combos[k]); s = sats_all[c]; e = el[c]
        ref = int(np.argmax(e)); oth = np.array([i for i in range(n) if i != ref])
        dop = tdoa_dop(R_TRUE, s, ref, oth, UAV_LAT, UAV_LON)
        E = np.array([enu_err(solve_once(s, ref, SIGMA_NOMINAL, rng)[0]) for _ in range(trials)])
        e3 = np.linalg.norm(E, axis=1)
        cases[name] = {"ids": ids_all[c].tolist(), "az": az[c].tolist(), "el": el[c].tolist(), "ref": ref,
                       "PDOP": dop["PDOP"], "HDOP": dop["HDOP"], "VDOP": dop["VDOP"],
                       "rmse_3d_m": float(np.sqrt(np.mean(e3 ** 2))), "median_3d_m": float(np.median(e3)),
                       "pred_rmse_3d_m": SIGMA_NOMINAL * dop["PDOP"], "enu": E[:600].tolist()}
    # reference-satellite selection: weighted vs ordinary least squares (GPS visible set)
    sats, ids, azg, elg, *_ = visible_set(EPOCH_S)
    refrows = []
    for ref in range(len(sats)):
        oth = np.array([i for i in range(len(sats)) if i != ref])
        ew, eo = [], []
        for _ in range(trials // 2):
            rho = pseudoranges(R_TRUE, sats, CLOCK_BIAS_S, SIGMA_NOMINAL, rng)
            d, _ = tdoa_from_pseudoranges(rho, ref)
            ew.append(np.linalg.norm(solve_tdoa_gn(d, sats, ref, oth)[0] - R_TRUE))
            eo.append(np.linalg.norm(solve_tdoa_gn(d, sats, ref, oth, weighted=False)[0] - R_TRUE))
        refrows.append({"ref_id": ids[ref], "ref_el_deg": float(elg[ref]),
                        "pdop_wls": tdoa_dop(R_TRUE, sats, ref, oth, UAV_LAT, UAV_LON)["PDOP"],
                        "pdop_ols": tdoa_dop(R_TRUE, sats, ref, oth, UAV_LAT, UAV_LON, weighted=False)["PDOP"],
                        "rmse_wls_m": float(np.sqrt(np.mean(np.square(ew)))),
                        "rmse_ols_m": float(np.sqrt(np.mean(np.square(eo))))})
    return {"n_subsets": len(combos), "subset_size": n, "pdop_min": float(pd.min()),
            "pdop_median": float(np.median(pd)), "pdop_max": float(pd.max()), "cases": cases,
            "reference": sorted(refrows, key=lambda r: -r["ref_el_deg"])}


# ================================================================ EXPERIMENT 5 - 24 h Monte Carlo
def experiment5(rng, trials=300, step=600):
    out = {}
    for system in ("GPS", "GPS+Galileo"):
        t_h, nvis, pdop, rmse, allerr = [], [], [], [], []
        for t in np.arange(0, 86400, step):
            sats, ids, az, el, *_ = visible_set(t, system)
            ref = int(np.argmax(el)); oth = np.array([i for i in range(len(sats)) if i != ref])
            pd = tdoa_dop(R_TRUE, sats, ref, oth, UAV_LAT, UAV_LON)["PDOP"]
            e = [np.linalg.norm(solve_once(sats, ref, SIGMA_NOMINAL, rng)[0] - R_TRUE) for _ in range(trials)]
            t_h.append(t / 3600); nvis.append(len(sats)); pdop.append(pd)
            rmse.append(float(np.sqrt(np.mean(np.square(e))))); allerr.extend(e)
        allerr = np.array(allerr)
        out[system] = {"t_h": t_h, "n_visible": nvis, "pdop": pdop, "rmse_3d_m": rmse,
                       "summary": {"epochs": len(t_h), "trials_per_epoch": trials, "total_solutions": int(allerr.size),
                                   "n_visible_min": int(min(nvis)), "n_visible_max": int(max(nvis)),
                                   "pdop_min": float(min(pdop)), "pdop_max": float(max(pdop)),
                                   "pdop_mean": float(np.mean(pdop)),
                                   "median_3d_m": float(np.median(allerr)), "rmse_3d_m": float(np.sqrt(np.mean(allerr ** 2))),
                                   "p95_3d_m": float(np.percentile(allerr, 95)), "max_3d_m": float(allerr.max())},
                       "cdf_x": np.sort(allerr)[:: max(1, allerr.size // 400)].tolist()}
    return out


# ================================================================ EXPERIMENT 6 - error sources (deterministic)
def experiment6():
    sats, ids, az, el, *_ = visible_set(EPOCH_S)
    ref = int(np.argmax(el)); oth = np.array([i for i in range(len(sats)) if i != ref])
    low = int(np.argmin(el))
    cases = [
        ("Receiver clock bias, 1 ms", np.zeros(len(sats)), 1e-3),
        ("Common receiver hardware delay, 10 m", np.full(len(sats), 10.0), 0.0),
        ("Tropospheric delay, uncorrected", troposphere_delay(el), 0.0),
        ("Ionospheric delay, uncorrected (5 m zenith)", ionosphere_delay(el), 0.0),
        (f"Satellite clock error, 3 m on {ids[low]}", np.where(np.arange(len(sats)) == low, 3.0, 0.0), 0.0),
        (f"Multipath, +10 m on lowest satellite {ids[low]}", np.where(np.arange(len(sats)) == low, 10.0, 0.0), 0.0),
    ]
    rows = []
    for name, delay, bias in cases:
        rho = pseudoranges(R_TRUE, sats, bias, extra_delay=delay)
        d, _ = tdoa_from_pseudoranges(rho, ref)
        r_hat, _ = solve_tdoa_gn(d, sats, ref, oth)
        e = enu_err(r_hat)
        rows.append({"source": name, "delay_min_m": float(np.min(delay)), "delay_max_m": float(np.max(delay)),
                     "east_m": float(e[0]), "north_m": float(e[1]), "up_m": float(e[2]), "err_3d_m": float(np.linalg.norm(e))})
    # orbit (ephemeris) error: receiver uses a satellite position that is 5 m off radially
    s_used = sats.copy(); s_used[low] = s_used[low] * (1 + 5.0 / np.linalg.norm(s_used[low]))
    rho = pseudoranges(R_TRUE, sats, 0.0)
    d, _ = tdoa_from_pseudoranges(rho, ref)
    e = enu_err(solve_tdoa_gn(d, s_used, ref, oth)[0])
    rows.append({"source": f"Orbit error, 5 m radial on {ids[low]}", "delay_min_m": 0.0, "delay_max_m": 5.0,
                 "east_m": float(e[0]), "north_m": float(e[1]), "up_m": float(e[2]), "err_3d_m": float(np.linalg.norm(e))})
    return {"ref_id": ids[ref], "lowest_id": ids[low], "lowest_el_deg": float(el[low]), "rows": rows}


# ================================================================ figures
def fig_constellation():
    sats, ids, az, el, S_all, ids_all, el_all = visible_set(EPOCH_S)
    fig = plt.figure(figsize=(FULL_W, 2.9))
    ax = fig.add_axes([-0.04, 0.03, 0.62, 0.97], projection="3d")
    u, v = np.mgrid[0:2 * np.pi:40j, 0:np.pi:20j]
    Re = WGS84_A / 1e6
    ax.plot_wireframe(Re * np.cos(u) * np.sin(v), Re * np.sin(u) * np.sin(v), Re * np.cos(v), color="#C9D1DB", lw=0.35)
    vis = el_all >= MASK_DEG
    P = S_all / 1e6
    ax.scatter(P[~vis, 0], P[~vis, 1], P[~vis, 2], s=7, c=GREY, depthshade=False)
    ax.scatter(P[vis, 0], P[vis, 1], P[vis, 2], s=16, c=BLUE, depthshade=False)
    r = R_TRUE / 1e6
    for p in P[vis]:
        ax.plot([r[0], p[0]], [r[1], p[1]], [r[2], p[2]], color=BLUE, lw=0.5, alpha=0.75)
    ax.scatter([r[0]], [r[1]], [r[2]], s=34, c=MAG, marker="^", depthshade=False)
    lim = 27
    ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim); ax.set_zlim(-lim, lim)
    ax.set_box_aspect((1, 1, 1)); ax.view_init(elev=24, azim=20)
    ax.set_xlabel("x [10³ km]", labelpad=-6); ax.set_ylabel("y [10³ km]", labelpad=-6); ax.set_zlabel("z [10³ km]", labelpad=-9)
    ax.tick_params(labelsize=6, pad=-2)
    for a in (ax.xaxis, ax.yaxis, ax.zaxis):
        a.pane.set_facecolor((1, 1, 1, 0)); a.pane.set_edgecolor(LIGHT)
    ax.set_title("(a) ECEF constellation and UAV lines of sight", fontsize=7.8, pad=-4)
    ax2 = fig.add_axes([0.6, 0.08, 0.36, 0.76], projection="polar")
    ref = int(np.argmax(el))
    skyplot(ax2, az, el, ids, ref)
    ax2.set_title("(b) sky plot from the UAV (mask 10°)", fontsize=7.8, pad=12)
    save(fig, "fig_constellation")


def fig_hyperbola():
    sats, ids, az, el, *_ = visible_set(EPOCH_S)
    ref = int(np.argmax(el)); oth = [i for i in range(len(sats)) if i != ref]
    rho = pseudoranges(R_TRUE, sats, 0.0)
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W, 2.75), gridspec_kw={"width_ratios": [1.05, 1]})
    # (a) the plane through s_ref, s_i and the UAV: a true hyperbola branch with foci at the satellites
    i = oth[int(np.argmin(el[oth]))]
    sr, si = sats[ref], sats[i]
    e1 = (si - sr) / np.linalg.norm(si - sr); mid = (si + sr) / 2
    w = R_TRUE - mid; e2 = w - (w @ e1) * e1; e2 /= np.linalg.norm(e2)
    X, Y = np.meshgrid(np.linspace(-42e6, 42e6, 700), np.linspace(-30e6, 38e6, 600))
    P = mid + X[..., None] * e1 + Y[..., None] * e2
    dmeas = rho[i] - rho[ref]
    F = np.linalg.norm(P - si, axis=-1) - np.linalg.norm(P - sr, axis=-1) - dmeas
    ax = axs[0]
    ax.contour(X / 1e6, Y / 1e6, F, levels=[0], colors=[MAG], linewidths=1.2)
    ax.contour(X / 1e6, Y / 1e6, F, levels=[-0.25 * abs(dmeas) - 3e6, 3e6 + 0.25 * abs(dmeas)], colors=[GREY], linewidths=0.6, linestyles="--")
    ax.plot([], [], color=MAG, lw=1.2, label="measured range difference")
    ax.plot([], [], color=GREY, lw=0.6, ls="--", label="other range differences")
    ax.legend(loc="lower right", fontsize=6.4)
    oc = -mid; ocx, ocy = oc @ e1, oc @ e2; dist = oc - ocx * e1 - ocy * e2
    rc = np.sqrt(max(WGS84_A ** 2 - dist @ dist, 0))
    ax.add_patch(plt.Circle((ocx / 1e6, ocy / 1e6), rc / 1e6, color="#DCE3EB", ec="#AEB9C6", lw=0.6))
    for p, lab in ((sr, f"{ids[ref]} (reference)"), (si, ids[i])):
        q = p - mid
        ax.plot(q @ e1 / 1e6, q @ e2 / 1e6, "o", color=BLUE, ms=5)
        ax.annotate(lab, (q @ e1 / 1e6, q @ e2 / 1e6), xytext=(5, 5), textcoords="offset points", fontsize=7)
    q = R_TRUE - mid
    ax.plot(q @ e1 / 1e6, q @ e2 / 1e6, "^", color=MAG, ms=6)
    ax.annotate("UAV", (q @ e1 / 1e6, q @ e2 / 1e6), xytext=(6, -10), textcoords="offset points", fontsize=7, color=MAG)
    ax.set_aspect("equal"); ax.set_xlim(-42, 42); ax.set_ylim(-30, 38)
    ax.set_xlabel("along foci axis [10³ km]"); ax.set_ylabel("in-plane offset [10³ km]")
    ax.set_title(f"(a) hyperbola of constant range difference, {ids[i]} − {ids[ref]}", fontsize=7.8)
    # (b) local tangent plane at the UAV altitude: every pair's surface crosses the UAV
    ax = axs[1]
    L = 400e3
    E, N = np.meshgrid(np.linspace(-L, L, 301), np.linspace(-L, L, 301))
    G = R_TRUE + E[..., None] * R_ENU[0] + N[..., None] * R_ENU[1]
    rr = np.linalg.norm(G[..., None, :] - sats, axis=-1)
    cols = [BLUE, MAG, SAND, "#4F7A5A", GREY, "#6A5ACD"]
    for k, j in enumerate(oth):
        Fj = rr[..., j] - rr[..., ref] - (rho[j] - rho[ref])
        ax.contour(E / 1e3, N / 1e3, Fj, levels=[0], colors=[cols[k % len(cols)]], linewidths=1.0)
        ax.plot([], [], color=cols[k % len(cols)], lw=1, label=f"{ids[j]} − {ids[ref]}")
    ax.plot(0, 0, "^", color=INK, ms=6)
    ax.set_aspect("equal"); ax.set_xlabel("east [km]"); ax.set_ylabel("north [km]")
    ax.legend(loc="lower left", fontsize=6.2, ncol=2, handlelength=1.4)
    ax.set_title("(b) all TDOA surfaces at the UAV altitude", fontsize=7.8)
    fig.tight_layout(w_pad=1.2)
    save(fig, "fig_hyperbola")


def fig_convergence(e1):
    rng = np.random.default_rng(SEED + 7)
    fig, ax = plt.subplots(figsize=(FULL_W * 0.48, 2.25))
    for t in np.linspace(0, 86400, 13)[:-1]:
        sats, ids, az, el, *_ = visible_set(t)
        ref = int(np.argmax(el)); oth = np.array([i for i in range(len(sats)) if i != ref])
        rho = pseudoranges(R_TRUE, sats, CLOCK_BIAS_S, SIGMA_NOMINAL, rng)
        d, _ = tdoa_from_pseudoranges(rho, ref)
        _, info = solve_tdoa_gn(d, sats, ref, oth)
        ax.semilogy([np.linalg.norm(h - R_TRUE) for h in info["history"]], color=GREY, lw=0.7, alpha=0.8)
    ax.semilogy(e1["history_error_m"], color=MAG, lw=1.5, marker="o", ms=3, label="noise-free, reference epoch")
    ax.plot([], [], color=GREY, lw=0.8, label="σ = 5 m, 12 epochs over 24 h")
    ax.set_xlabel("Gauss–Newton iteration"); ax.set_ylabel("3-D position error [m]")
    ax.set_ylim(1e-10, 1e8); ax.legend(loc="upper right"); logfmt(ax.yaxis)
    fig.tight_layout(); save(fig, "fig_convergence")


def fig_noise(e2):
    rows = e2["rows"]; s = np.array([r["sigma_m"] for r in rows])
    fig, ax = plt.subplots(figsize=(FULL_W * 0.48, 2.3))
    for key, pk, col, lab, mk in (("rmse_3d_m", "pred_rmse_3d_m", MAG, "3-D", "o"),
                                  ("rmse_v_m", "pred_rmse_v_m", BLUE, "vertical", "s"),
                                  ("rmse_h_m", "pred_rmse_h_m", SAND, "horizontal", "D")):
        ax.loglog(s, [r[pk] for r in rows], color=col, lw=0.9, ls="--")
        ax.loglog(s, [r[key] for r in rows], mk, color=col, ms=4, mfc="white", mew=1.1, label=f"{lab} RMSE")
    ax.plot([], [], color=INK, ls="--", lw=0.9, label="σ × DOP prediction")
    ax.set_xlabel("pseudorange noise σ [m]"); ax.set_ylabel("position error [m]")
    ax.legend(loc="upper left", fontsize=6.8); logfmt(ax.yaxis)
    ax.set_xticks(s); ax.set_xticklabels([f"{v:g}" for v in s])
    fig.tight_layout(); save(fig, "fig_noise")


def fig_satcount(e3, box):
    ns = sorted(box)
    fig, ax = plt.subplots(figsize=(FULL_W * 0.48, 2.3))
    bp = ax.boxplot([box[n] for n in ns], positions=ns, widths=0.55, whis=(5, 95), showfliers=False, patch_artist=True)
    for b in bp["boxes"]:
        b.set(facecolor="#E9EDF3", edgecolor=BLUE, lw=0.8)
    for k in ("whiskers", "caps"):
        for l in bp[k]:
            l.set(color=BLUE, lw=0.7)
    for m in bp["medians"]:
        m.set(color=MAG, lw=1.3)
    ax.set_yscale("log"); ax.set_xlabel("satellites used (N), GPS + Galileo pool"); ax.set_ylabel("3-D error [m]")
    ax.set_xticks(ns); logfmt(ax.yaxis)
    fig.tight_layout(); save(fig, "fig_satcount")


def fig_geometry(e4):
    fig = plt.figure(figsize=(FULL_W, 3.9))
    names = [("good", "best"), ("typical", "median"), ("poor", "worst")]
    for k, (key, word) in enumerate(names):
        c = e4["cases"][key]
        ax = fig.add_subplot(2, 3, k + 1, projection="polar")
        cols = [MAG if i.startswith("E") else BLUE for i in c["ids"]]
        skyplot(ax, np.array(c["az"]), np.array(c["el"]), c["ids"], c["ref"], color=cols, size=22)
        ax.set_title(f"{word} PDOP = {c['PDOP']:.2f}", fontsize=7.8, pad=10)
        ax2 = fig.add_subplot(2, 3, k + 4)
        E = np.array(c["enu"])
        ax2.scatter(E[:, 0], E[:, 1], s=2.5, c=BLUE, alpha=0.35, lw=0)
        lim = np.percentile(np.abs(E[:, :2]), 99.5) * 1.1
        ax2.set_xlim(-lim, lim); ax2.set_ylim(-lim, lim); ax2.set_aspect("equal")
        ax2.set_xlabel("east error [m]")
        if k == 0:
            ax2.set_ylabel("north error [m]")
        ax2.set_title(f"3-D RMSE {c['rmse_3d_m']:.1f} m", fontsize=7.6)
    fig.tight_layout(h_pad=0.6, w_pad=1.0)
    save(fig, "fig_geometry")


def fig_day(e5):
    fig, axs = plt.subplots(1, 3, figsize=(FULL_W, 2.15))
    for system, col in (("GPS", BLUE), ("GPS+Galileo", MAG)):
        d = e5[system]
        axs[0].step(d["t_h"], d["n_visible"], where="post", color=col, lw=1, label=system)
        axs[1].plot(d["t_h"], d["pdop"], color=col, lw=1)
        x = np.array(d["cdf_x"]); y = np.linspace(0, 1, x.size)
        axs[2].plot(x, y, color=col, lw=1.2, label=system)
    axs[0].set_ylabel("visible satellites"); axs[1].set_ylabel("PDOP"); axs[2].set_ylabel("cumulative fraction")
    for a in axs[:2]:
        a.set_xlabel("time of day [h]"); a.set_xticks([0, 6, 12, 18, 24]); a.set_xlim(0, 24)
    axs[2].set_xlabel("3-D error [m], σ = 5 m"); axs[2].set_xlim(0, 40); axs[2].legend(loc="lower right")
    axs[0].legend(loc="center right", fontsize=6.6)
    axs[0].set_title("(a)", loc="left", fontsize=7.8); axs[1].set_title("(b)", loc="left", fontsize=7.8); axs[2].set_title("(c)", loc="left", fontsize=7.8)
    fig.tight_layout(w_pad=1.0)
    save(fig, "fig_day")


# ================================================================ main
def main():
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    print("TDOA UAV localization - running experiments")
    e1 = experiment1(); print(f"  E1 noiseless error {e1['noiseless_error_m']:.2e} m in {e1['noiseless_iterations']} iterations")
    e2 = experiment2(rng); print(f"  E2 PDOP {e2['PDOP']:.3f}; RMSE at 5 m: {[r['rmse_3d_m'] for r in e2['rows'] if r['sigma_m']==5][0]:.2f} m")
    e3, box = experiment3(rng); print(f"  E3 pool {e3['n_visible_pool']} satellites")
    e4 = experiment4(rng); print(f"  E4 PDOP best/median/worst {e4['pdop_min']:.2f}/{e4['pdop_median']:.2f}/{e4['pdop_max']:.2f}")
    e5 = experiment5(rng); print(f"  E5 GPS 24 h RMSE {e5['GPS']['summary']['rmse_3d_m']:.2f} m, GPS+Galileo {e5['GPS+Galileo']['summary']['rmse_3d_m']:.2f} m")
    e6 = experiment6(); print("  E6 error-source table done")

    fig_constellation(); fig_hyperbola(); fig_convergence(e1); fig_noise(e2)
    fig_satcount(e3, box); fig_geometry(e4); fig_day(e5)

    results = {
        "scenario": {"uav_lat_deg": UAV_LAT, "uav_lon_deg": UAV_LON, "uav_h_m": UAV_H,
                     "uav_ecef_m": R_TRUE.tolist(), "epoch_s": EPOCH_S, "mask_deg": MASK_DEG,
                     "sigma_nominal_m": SIGMA_NOMINAL, "clock_bias_s": CLOCK_BIAS_S, "seed": SEED,
                     "gps": {"model": "Walker 24/6/1", "a_m": 26_559_700.0, "inc_deg": 55.0},
                     "galileo": {"model": "Walker 24/3/1", "a_m": GALILEO["a"], "inc_deg": 56.0},
                     "c_m_per_s": C_LIGHT},
        "exp1": e1, "exp2": e2, "exp3": e3, "exp4": e4, "exp5": e5, "exp6": e6,
        "runtime_s": time.time() - t0,
        "versions": {"numpy": np.__version__, "scipy": __import__("scipy").__version__, "matplotlib": matplotlib.__version__},
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=1))
    with open(OUT / "exp2_noise.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=[k for k in e2["rows"][0] if k != "mean_bias_enu_m"], extrasaction="ignore")
        w.writeheader(); w.writerows(e2["rows"])
    with open(OUT / "exp3_satcount.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(e3["rows"][0])); w.writeheader(); w.writerows(e3["rows"])
    with open(OUT / "exp6_error_sources.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(e6["rows"][0])); w.writeheader(); w.writerows(e6["rows"])
    print(f"  done in {time.time() - t0:.1f} s -> {OUT}")


if __name__ == "__main__":
    main()
