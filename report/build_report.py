"""
build_report.py - builds the report from one source (report.md) and the simulation results.

  report.md + ../simulation/output/results.json
      -> build/report.html  (KaTeX rendered server-side; printed to PDF by print_pdf.py)
      -> UAV_TDOA_Localization_Report.docx  (native Word equations)

Every number in the report is filled in here from results.json; nothing is typed by hand.
Citations [@key] are numbered in order of first appearance (IEEE style).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pypandoc

HERE = Path(__file__).resolve().parent
SIM_OUT = HERE.parent / "simulation" / "output"
BUILD = HERE / "build"
R = json.loads((SIM_OUT / "results.json").read_text())
C = R["scenario"]["c_m_per_s"]
DEPLOY_FILE = HERE / "deploy_url.txt"          # written only after the live URL has been verified
QR_SVG = HERE / "assets" / "qr_live_demo.svg"

# ------------------------------------------------------------------ references (verified, IEEE style)
REFS = {
    "isgps200": 'U.S. Space Force, "NAVSTAR GPS Space Segment/Navigation User Segment Interfaces," Interface Specification IS-GPS-200, Rev. N, Aug. 2022.',
    "sps2020": 'U.S. Department of Defense, "Global Positioning System Standard Positioning Service Performance Standard," 5th ed., Apr. 2020.',
    "galileoicd": 'European Union, "European GNSS (Galileo) Open Service Signal-in-Space Interface Control Document," Issue 2.0, Jan. 2021.',
    "misra2006": 'P. Misra and P. Enge, *Global Positioning System: Signals, Measurements, and Performance*, 2nd ed. Lincoln, MA, USA: Ganga-Jamuna Press, 2006.',
    "kaplan2017": 'E. D. Kaplan and C. J. Hegarty, Eds., *Understanding GPS/GNSS: Principles and Applications*, 3rd ed. Norwood, MA, USA: Artech House, 2017.',
    "teunissen2017": 'P. J. G. Teunissen and O. Montenbruck, Eds., *Springer Handbook of Global Navigation Satellite Systems*. Cham, Switzerland: Springer, 2017.',
    "groves2013": 'P. D. Groves, *Principles of GNSS, Inertial, and Multisensor Integrated Navigation Systems*, 2nd ed. Boston, MA, USA: Artech House, 2013.',
    "bancroft1985": 'S. Bancroft, "An algebraic solution of the GPS equations," *IEEE Trans. Aerosp. Electron. Syst.*, vol. AES-21, no. 1, pp. 56–59, Jan. 1985.',
    "foy1976": 'W. H. Foy, "Position-location solutions by Taylor-series estimation," *IEEE Trans. Aerosp. Electron. Syst.*, vol. AES-12, no. 2, pp. 187–194, Mar. 1976.',
    "torrieri1984": 'D. J. Torrieri, "Statistical theory of passive location systems," *IEEE Trans. Aerosp. Electron. Syst.*, vol. AES-20, no. 2, pp. 183–198, Mar. 1984.',
    "chan1994": 'Y. T. Chan and K. C. Ho, "A simple and efficient estimator for hyperbolic location," *IEEE Trans. Signal Process.*, vol. 42, no. 8, pp. 1905–1915, Aug. 1994.',
    "gustafsson2003": 'F. Gustafsson and F. Gunnarsson, "Positioning using time-difference of arrival measurements," in *Proc. IEEE Int. Conf. Acoust., Speech, Signal Process. (ICASSP)*, Hong Kong, Apr. 2003, vol. 6, doi: 10.1109/ICASSP.2003.1201741.',
    "langley1999": 'R. B. Langley, "Dilution of precision," *GPS World*, vol. 10, no. 5, pp. 52–59, May 1999.',
    "klobuchar1987": 'J. A. Klobuchar, "Ionospheric time-delay algorithm for single-frequency GPS users," *IEEE Trans. Aerosp. Electron. Syst.*, vol. AES-23, no. 3, pp. 325–331, May 1987.',
    "saastamoinen1972": 'J. Saastamoinen, "Atmospheric correction for the troposphere and stratosphere in radio ranging of satellites," in *The Use of Artificial Satellites for Geodesy*, Geophys. Monogr. Ser., vol. 15, S. W. Henriksen, A. Mancini, and B. H. Chovitz, Eds. Washington, DC, USA: AGU, 1972, pp. 247–251.',
    "wgs84": 'National Imagery and Mapping Agency, "Department of Defense World Geodetic System 1984: Its definition and relationships with local geodetic systems," NIMA TR8350.2, 3rd ed., Jan. 2000.',
    "walker1984": 'J. G. Walker, "Satellite constellations," *J. Br. Interplanet. Soc.*, vol. 37, Dec. 1984, ADS Bibcode 1984JBIS...37..559W.',
    "wendel2006": 'J. Wendel, O. Meister, C. Schlaile, and G. F. Trommer, "An integrated GPS/MEMS-IMU navigation system for an autonomous helicopter," *Aerosp. Sci. Technol.*, vol. 10, no. 6, pp. 527–533, 2006.',
    "haykin2007": 'S. Haykin and M. Moher, *Introduction to Analog and Digital Communications*, 2nd ed. Hoboken, NJ, USA: Wiley, 2007.',
    "harris2020": 'C. R. Harris *et al.*, "Array programming with NumPy," *Nature*, vol. 585, pp. 357–362, 2020.',
    "virtanen2020": 'P. Virtanen *et al.*, "SciPy 1.0: Fundamental algorithms for scientific computing in Python," *Nature Methods*, vol. 17, pp. 261–272, 2020.',
    "hunter2007": 'J. D. Hunter, "Matplotlib: A 2D graphics environment," *Comput. Sci. Eng.*, vol. 9, no. 3, pp. 90–95, 2007.',
}


# ------------------------------------------------------------------ helpers for the template
def row2(sigma):
    return next(r for r in R["exp2"]["rows"] if r["sigma_m"] == sigma)


def row3(n):
    return next(r for r in R["exp3"]["rows"] if r["n_sats"] == n)


E1, E2, E3, E4, E5, E6, S = (R[k] for k in ("exp1", "exp2", "exp3", "exp4", "exp5", "exp6", "scenario"))
NS = dict(R=R, E1=E1, E2=E2, E3=E3, E4=E4, E5=E5, E6=E6, S=S, c=C, row2=row2, row3=row3,
          min_el=min(t["el_deg"] for t in E1["table"]), max_el=max(t["el_deg"] for t in E1["table"]),
          min_ols=min(r["pdop_ols"] for r in E4["reference"]), max_ols=max(r["pdop_ols"] for r in E4["reference"]),
          xyz=", ".join(f"{v / 1e3:.3f}" for v in S["uav_ecef_m"]))


def fill(expr_fmt: str) -> str:
    expr, _, fmt = expr_fmt.partition("|")
    val = eval(expr, {}, NS)  # noqa: S307 - our own template
    if fmt:
        out = format(val, fmt)
        return out.replace(",", " ")  # thin thousands separator, no commas inside numbers
    return str(val)


def sci(v, digits=1):
    """Scientific notation as LaTeX, e.g. 2.7\\times10^{-9}."""
    if v == 0:
        return "0"
    m, e = f"{v:.{digits}e}".split("e")
    return f"${m}\\times10^{{{int(e)}}}$"


def table(header, rows, caption, align=None):
    align = align or ["-:"] * len(header)
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(a.replace("-", "--") for a in align) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + f"\n\nTable: {caption}\n"


def km(v):
    return f"{v:.3f}"


TABLES = {}
TABLES["exp6"] = table(
    ["Injected error", "Delay [m]", "East [m]", "North [m]", "Up [m]", "3-D [m]"],
    [[r["source"], "—" if r["delay_max_m"] == 0 else (f"{r['delay_min_m']:.1f}–{r['delay_max_m']:.1f}" if r["delay_min_m"] != r["delay_max_m"] else f"{r['delay_max_m']:.1f}"),
      *(("0.00" if abs(r[k]) < 5e-3 else f"{r[k]:.2f}") for k in ("east_m", "north_m", "up_m", "err_3d_m"))] for r in E6["rows"]],
    f"Experiment 6: position error caused by each error source alone (no noise, seven GPS satellites, reference {E6['ref_id']}). Errors below 5 mm are shown as 0.00.",
    [":-", "-:", "-:", "-:", "-:", "-:"])
eq = E1["equivalence"]
TABLES["validation"] = table(
    ["Check", "Result", "Expected"],
    [["Change of any TDOA when the clock bias is varied from 0 to 10 ms", sci(max(b['max_tdoa_change_m'] for b in E1['bias_tests'])) + " m", "0 (rounding only)"],
     ["Noise-free TDOA solution, start at the Earth's centre", f"{sci(E1['noiseless_error_m'])} m after {E1['noiseless_iterations']} iterations", "0"],
     ["Weighted TDOA vs. four-state pseudorange solution, σ = 5 m", sci(eq['tdoa_vs_pseudorange_m']) + " m", "identical"],
     ["Receiver bias recovered by the four-state solution", f"{eq['pseudorange_bias_estimate_m']:.1f} m (true {eq['true_bias_m']:.1f} m)", "≈ cδt"],
     ["Gauss–Newton vs. SciPy `least_squares` (Levenberg–Marquardt)", sci(eq['tdoa_vs_scipy_m']) + " m", "identical"],
     ["TDOA PDOP vs. pseudorange PDOP", f"{eq['pdop_tdoa']:.6f} / {eq['pdop_pseudorange']:.6f}", "equal"],
     ["Monte Carlo 3-D RMSE vs. σ·PDOP, σ = 5 m", f"{row2(5)['rmse_3d_m']:.2f} m / {row2(5)['pred_rmse_3d_m']:.2f} m", "≈ equal"]],
    "Validation of the implementation (reference epoch, seven GPS satellites).", [":-", "-:", "-:"])
TABLES["design"] = table(
    ["Experiment", "Varied", "Fixed", "Trials"],
    [["1 Ideal measurements", "clock bias 0–10 ms", "σ = 0, 7 GPS satellites", "1 per case"],
     ["2 Noise level", "σ = 0.5, 1, 2, 5, 10, 20 m", "7 GPS satellites", f"{E2['rows'][0]['trials']} per level"],
     ["3 Number of satellites", f"N = 4 … {E3['n_visible_pool']} (random subsets)", "GPS + Galileo, σ = 5 m", f"{E3['rows'][0]['trials']} per N"],
     ["4 Geometry, reference", f"{E4['n_subsets']} five-satellite subsets; each reference", "σ = 5 m", "2000 / 1000"],
     ["5 Monte Carlo, 24 h", "144 epochs, two constellations", "σ = 5 m", f"{E5['GPS']['summary']['trials_per_epoch']} per epoch"],
     ["6 Error sources", "one injected error at a time", "σ = 0", "1 per case"]],
    f"Experiments. All use clock bias {S['clock_bias_s'] * 1e3:.0f} ms, a 10° mask and seed {S['seed']}.", [":-", ":-", ":-", "-:"])
TABLES["exp1"] = table(
    ["Sat.", "Az. [°]", "El. [°]", "Range [km]", "$\\rho_i$ [km]", "$t_i$ [ms]", "$\\Delta t_{i1}$ [µs]", "$d_{i1}$ [km]"],
    [[t["id"] + (" (ref.)" if t["is_ref"] else ""), f"{t['az_deg']:.1f}", f"{t['el_deg']:.1f}", km(t["range_km"]), km(t["pseudorange_km"]),
      f"{t['arrival_ms']:.4f}", "0" if t["is_ref"] else f"{t['tdoa_us']:.3f}", "0" if t["is_ref"] else km(t["range_diff_km"])]
     for t in sorted(E1["table"], key=lambda t: -t["el_deg"])],
    "Experiment 1: noise-free measurements at the reference epoch with a 1 ms receiver clock bias.",
    [":-"] + ["-:"] * 7)
TABLES["bias"] = table(
    ["$\\delta t_r$", "$c\\,\\delta t_r$ [km]", "Max. change of $d_{i1}$ [m]", "TDOA error [m]", "Error if bias ignored"],
    [[{0: "0", 1e-6: "1 µs", 1e-3: "1 ms", 1e-2: "10 ms"}[b["bias_s"]], f"{b['bias_m'] / 1e3:.3f}", sci(b["max_tdoa_change_m"]) if b["max_tdoa_change_m"] else "0",
      sci(b["tdoa_error_m"]), sci(b["toa_ignoring_bias_error_m"]) + " m" if b["toa_ignoring_bias_error_m"] < 1 else (f"{b['toa_ignoring_bias_error_m']:.0f} m" if b["toa_ignoring_bias_error_m"] < 1e3 else f"{b['toa_ignoring_bias_error_m'] / 1e3:.0f} km")]
     for b in E1["bias_tests"]],
    "Clock-bias cancellation. The last column solves the pseudoranges as if they were true ranges (no clock state).",
    [":-", "-:", "-:", "-:", "-:"])
TABLES["exp2"] = table(
    ["σ [m]", "σ [ns]", "3-D RMSE [m]", "σ·PDOP [m]", "Horiz. RMSE [m]", "Vert. RMSE [m]", "95 % [m]"],
    [[f"{r['sigma_m']:g}", f"{r['sigma_ns']:.1f}", f"{r['rmse_3d_m']:.2f}", f"{r['pred_rmse_3d_m']:.2f}", f"{r['rmse_h_m']:.2f}", f"{r['rmse_v_m']:.2f}", f"{r['p95_3d_m']:.2f}"] for r in E2["rows"]],
    f"Experiment 2: error against pseudorange noise ({E2['rows'][0]['trials']} trials per level).")
TABLES["exp3"] = table(
    ["N", "TDOAs", "Median PDOP", "Median 3-D [m]", "95 % [m]", "> 1 km [%]"],
    [[r["n_sats"], r["n_tdoa"], f"{r['median_pdop']:.2f}", f"{r['median_3d_m']:.1f}", f"{r['p95_3d_m']:.1f}", f"{r['frac_over_1km'] * 100:.1f}"]
     for r in E3["rows"] if r["n_sats"] in (4, 5, 6, 8, 12, 16)],
    "Experiment 3: accuracy against number of satellites (σ = 5 m).")
TABLES["ref"] = table(
    ["Reference", "Elevation [°]", "PDOP weighted", "PDOP unweighted", "RMSE weighted [m]", "RMSE unweighted [m]"],
    [[r["ref_id"], f"{r['ref_el_deg']:.1f}", f"{r['pdop_wls']:.3f}", f"{r['pdop_ols']:.3f}", f"{r['rmse_wls_m']:.2f}", f"{r['rmse_ols_m']:.2f}"] for r in E4["reference"]],
    "Experiment 4b: effect of the reference satellite (seven GPS satellites, σ = 5 m, 1000 trials each).", [":-"] + ["-:"] * 5)
g, ga = E5["GPS"]["summary"], E5["GPS+Galileo"]["summary"]
TABLES["exp5"] = table(
    ["Over 24 h", "GPS", "GPS + Galileo"],
    [["Visible satellites", f"{g['n_visible_min']}–{g['n_visible_max']}", f"{ga['n_visible_min']}–{ga['n_visible_max']}"],
     ["PDOP mean (min–max)", f"{g['pdop_mean']:.2f} ({g['pdop_min']:.2f}–{g['pdop_max']:.2f})", f"{ga['pdop_mean']:.2f} ({ga['pdop_min']:.2f}–{ga['pdop_max']:.2f})"],
     ["Median 3-D error [m]", f"{g['median_3d_m']:.2f}", f"{ga['median_3d_m']:.2f}"],
     ["3-D RMSE [m]", f"{g['rmse_3d_m']:.2f}", f"{ga['rmse_3d_m']:.2f}"],
     ["95th percentile [m]", f"{g['p95_3d_m']:.2f}", f"{ga['p95_3d_m']:.2f}"],
     ["Largest error [m]", f"{g['max_3d_m']:.2f}", f"{ga['max_3d_m']:.2f}"]],
    f"Experiment 5: 24-hour Monte Carlo summary ({g['total_solutions']:,} fixes per constellation, σ = 5 m).".replace(",", " "), [":-", "-:", "-:"])

# ------------------------------------------------------------------ cover, demo block
TITLE = "UAV Localization Using Time Difference of Arrival (TDOA) from Satellite Signals"
AUTHORS = ["Muamel Tahsin Ali", "Ghasaq Firas Nooruldeen"]

COVER_HTML = f"""
```{{=html}}
<section class="cover">
  <div class="cover-inst">
    <p class="inst-en">Middle Technical University<br>Electrical Engineering Technical College<br>Department of Space Technology Engineering</p>
    <p class="inst-ar" lang="ar" dir="rtl">الجامعة التقنية الوسطى<br>الكلية التقنية الهندسية الكهربائية<br>قسم هندسة تكنولوجيا الفضاء</p>
  </div>
  <svg class="cover-art" viewBox="0 0 600 190" aria-hidden="true">COVER_ART</svg>
  <p class="cover-kind">Course report</p>
  <h1 class="cover-title">{TITLE}</h1>
  <p class="cover-sub">Pseudorange differencing, hyperbolic geometry and nonlinear least-squares estimation, with a Python simulation and an interactive demonstration</p>
  <dl class="cover-meta">
    <dt>Course</dt><dd>Analog Communications</dd>
    <dt>Prepared by</dt><dd>{AUTHORS[0]}<br>{AUTHORS[1]}</dd>
    <dt>Stage</dt><dd>Third year (Stage 3)</dd>
    <dt>Supervisor</dt><dd class="blank">&nbsp;</dd>
    <dt>Submitted</dt><dd>December 2026</dd>
  </dl>
</section>
```
"""

COVER_DOCX = f"""
::: {{custom-style="Title"}}
{TITLE}
:::

Middle Technical University \\
Electrical Engineering Technical College \\
Department of Space Technology Engineering

**Course:** Analog Communications \\
**Prepared by:** {AUTHORS[0]}, {AUTHORS[1]} \\
**Stage:** Third year (Stage 3) \\
**Supervisor:** ______________________ \\
**Submitted:** December 2026

```{{=openxml}}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```
"""


def cover_art():
    """Family of confocal hyperbolas (the TDOA loci) drawn as a quiet cover motif; foci = two satellites."""
    import numpy as np
    fx, cy, a_list = 150.0, 95.0, [20, 55, 90, 120]
    paths = []
    for a in a_list:
        b = np.sqrt(fx ** 2 - a ** 2)
        t = np.linspace(-1.25, 1.25, 80)
        for sgn in (1, -1):
            x = 300 + sgn * a * np.cosh(t)
            y = cy + b * np.sinh(t)
            pts = " ".join(f"{xx:.1f},{yy:.1f}" for xx, yy in zip(x, y))
            paths.append(f'<polyline points="{pts}" fill="none" stroke="#1f4f8b" stroke-opacity="0.55" stroke-width="1"/>')
    a = 55; b = np.sqrt(fx ** 2 - a ** 2)
    t = np.linspace(-1.25, 1.25, 80)
    x = 300 + a * np.cosh(t); y = cy + b * np.sinh(t)
    paths.append(f'<polyline points="{" ".join(f"{xx:.1f},{yy:.1f}" for xx, yy in zip(x, y))}" fill="none" stroke="#9b2d6b" stroke-width="2"/>')
    t0 = -0.45
    ux, uy = 300 + a * np.cosh(t0), cy + b * np.sinh(t0)
    paths.append(f'<circle cx="{300 - fx}" cy="{cy}" r="5" fill="#1f4f8b"/><circle cx="{300 + fx}" cy="{cy}" r="5" fill="#1f4f8b"/>')
    paths.append(f'<path d="M{ux:.1f},{uy - 7:.1f} l6,11 h-12 z" fill="#9b2d6b"/>')
    return "".join(paths)


def demo_block(target):
    url = DEPLOY_FILE.read_text().strip() if DEPLOY_FILE.exists() else ""
    head = "# Interactive Demonstration {.unnumbered}\n\n"
    body = ("The web application implements the model of Sections 3 and 4 with the same constellation, scenario, elevation mask and solver as the Python code. "
            "It lets the reader choose GPS or GPS + Galileo, the time of day, the number of satellites and how they are selected, the reference satellite, "
            "the noise level, the receiver clock bias and the least-squares weighting, then run a single fix and a Monte Carlo batch. It shows the 3-D constellation, "
            "the sky plot, the measurement and TDOA table, the true and estimated positions, the error in metres, the solver convergence and comparisons across noise levels and satellite counts.\n\n")
    if not url:
        return head + body + "*The live address will be added here once the deployment has been verified.*\n"
    if target == "html":
        qr = QR_SVG.read_text()
        qr = qr[qr.find("<svg"):]
        return head + f"```{{=html}}\n<div class=\"demo\"><div class=\"qr\">{qr}</div><div class=\"demo-text\">\n```\n\n" + body + \
            f"**Live demonstration:** [{url}]({url})\n\nScan the code or open the link in any modern browser; no installation is needed.\n\n```{{=html}}\n</div></div>\n```\n"
    return head + body + f"![QR code linking to the live demonstration](report/assets/qr_live_demo.png){{width=1.6in}}\n\n**Live demonstration:** [{url}]({url})\n"


# ------------------------------------------------------------------ preprocessing
def cite(md: str) -> tuple[str, list[str]]:
    order: list[str] = []

    def rep(m):
        keys = [k.strip().lstrip("@") for k in m.group(1).split(";")]
        nums = []
        for k in keys:
            if k not in REFS:
                sys.exit(f"unknown reference {k}")
            if k not in order:
                order.append(k)
            nums.append(order.index(k) + 1)
        return "[" + ", ".join(str(n) for n in sorted(nums)) + "]"

    md = re.sub(r"\[(@[\w]+(?:\s*;\s*@[\w]+)*)\]", rep, md)
    unused = set(REFS) - set(order)
    if unused:
        sys.exit(f"references never cited: {sorted(unused)}")
    return md, order


def preprocess(target: str) -> str:
    md = (HERE / "report.md").read_text(encoding="utf-8")
    md = re.sub(r"\{\{TABLE (\w+)\}\}", lambda m: TABLES[m.group(1)], md)
    md, order = cite(md)
    refs_md = "\n".join(f"[{i + 1}]{{.refnum}} {REFS[k]}\n" for i, k in enumerate(order)) if target == "html" else \
        "\n".join(f"[{i + 1}] {REFS[k]}\n" for i, k in enumerate(order))
    if target == "html":
        refs_md = "::: {.references}\n" + refs_md + "\n:::"
    md = md.replace("{{REFERENCES}}", lambda_safe(refs_md))
    md = md.replace("{{COVER}}", COVER_HTML.replace("COVER_ART", cover_art()) if target == "html" else COVER_DOCX)
    md = md.replace("{{DEMO}}", demo_block(target))
    md = re.sub(r"\{\{(.+?)\}\}", lambda m: fill(m.group(1)), md)

    # number figures and tables in order of appearance
    fig_n = [0]

    def fig(m):
        fig_n[0] += 1
        cap, name, attrs = m.group(1), m.group(2), m.group(3) or ""
        ext = "svg" if target == "html" else "png"
        # DOCX paths are relative to the project root (see --resource-path) so no local path is embedded
        path = f"figures/{name}.{ext}" if target == "html" else f"simulation/output/{name}.png"
        if target == "docx":
            width = "width=3.4in" if (".half" in attrs or ".side" in attrs) else "width=6.3in"
            return f"![Fig. {fig_n[0]}. {cap}]({path}){{{width}}}"
        cls = "side" if ".side" in attrs else ("half" if ".half" in attrs else "full")
        if ".w" in attrs:
            cls += " ." + re.search(r"\.(w\d+)", attrs).group(1)
        return f"![Fig. {fig_n[0]}. {cap}]({path}){{.{cls}}}"

    md = re.sub(r"!\[(.+?)\]\(FIG:(\w+)\)(\{[^}]*\})?", fig, md)
    tab_n = [0]

    def tab(m):
        tab_n[0] += 1
        return f"Table: Table {tab_n[0]}. {m.group(1)}"

    md = re.sub(r"^Table: (.+)$", tab, md, flags=re.M)
    if target == "docx":
        md = re.sub(r"\\tag\{(\d+)\}", r"\\qquad (\1)", md)
    return md


def lambda_safe(s):
    return s


# ------------------------------------------------------------------ outputs
CSS_LINKS = """
<link rel="stylesheet" href="../node_modules/katex/dist/katex.min.css">
<link rel="stylesheet" href="../node_modules/@fontsource/source-serif-4/400.css">
<link rel="stylesheet" href="../node_modules/@fontsource/source-serif-4/400-italic.css">
<link rel="stylesheet" href="../node_modules/@fontsource/source-serif-4/600.css">
<link rel="stylesheet" href="../node_modules/@fontsource/barlow-semi-condensed/400.css">
<link rel="stylesheet" href="../node_modules/@fontsource/barlow-semi-condensed/500.css">
<link rel="stylesheet" href="../node_modules/@fontsource/barlow-semi-condensed/600.css">
<link rel="stylesheet" href="../node_modules/@fontsource/noto-naskh-arabic/400.css">
<link rel="stylesheet" href="../report.css">
"""


def build_html():
    BUILD.mkdir(exist_ok=True)
    (BUILD / "figures").mkdir(exist_ok=True)
    for f in SIM_OUT.glob("fig_*.svg"):
        shutil.copy(f, BUILD / "figures" / f.name)
    md = preprocess("html")
    (BUILD / "report_html.md").write_text(md, encoding="utf-8")
    body = pypandoc.convert_text(md, "html5", format="markdown", extra_args=["--mathjax", "--number-sections", "--section-divs", "--syntax-highlighting=none", "--wrap=none"])
    body = body.replace("\r\n", "\n")
    (BUILD / "body.html").write_text(body, encoding="utf-8", newline="\n")
    subprocess.run(["node", str(HERE / "render_math.mjs"), str(BUILD / "body.html")], check=True)
    body = (BUILD / "body.html").read_text(encoding="utf-8")
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{TITLE}</title>{CSS_LINKS}</head>
<body>{body}</body></html>"""
    (BUILD / "report.html").write_text(html, encoding="utf-8")
    print("HTML:", BUILD / "report.html")


def build_docx():
    md = preprocess("docx")
    (BUILD / "report_docx.md").write_text(md, encoding="utf-8")
    out = HERE / "UAV_TDOA_Localization_Report.docx"
    ref = HERE / "assets" / "reference.docx"
    args = ["--number-sections", "--syntax-highlighting=none", f"--resource-path={HERE.parent}"]
    if ref.exists():
        args.append(f"--reference-doc={ref}")
    pypandoc.convert_text(md, "docx", format="markdown", outputfile=str(out), extra_args=args)
    print("DOCX:", out)


if __name__ == "__main__":
    build_html()
    build_docx()
