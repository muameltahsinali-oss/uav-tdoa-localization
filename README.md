# UAV Localization Using Time Difference of Arrival (TDOA) from Satellite Signals

Course report, Python simulation and interactive web demonstration for **Analog Communications**,
Department of Space Technology Engineering, Electrical Engineering Technical College, Middle Technical University.
Prepared by Muamel Tahsin Ali and Ghasaq Firas Nooruldeen (Stage 3).

**Architecture:** the satellites transmit and the UAV receives. The UAV measures one pseudorange per satellite.
Differencing them against a reference satellite cancels the receiver clock bias, and weighted nonlinear least squares
(Gauss–Newton) estimates the 3-D position. This is an educational model, not an operational GNSS receiver.

## Contents

```
tdoa-uav-localization/
├── UAV_TDOA_Localization_Report.pdf     final report (PDF)
├── UAV_TDOA_Localization_Report.docx    editable report (Word, native equations)
├── simulation/
│   ├── tdoa_core.py                     model: WGS-84/ECEF, Walker constellation, pseudoranges, TDOA, Gauss–Newton, DOP
│   ├── run_experiments.py               Experiments 1–6, validation, figures, results.json
│   ├── requirements.txt
│   └── output/                          results.json, CSV tables, figures (SVG + PNG)
├── report/
│   ├── report.md                        single report source (Pandoc Markdown, placeholders filled from results.json)
│   ├── report.css                       print design for the PDF
│   ├── build_report.py                  report.md -> build/report.html + DOCX
│   ├── render_math.mjs                  server-side KaTeX rendering
│   ├── print_pdf.py                     headless Chrome -> PDF
│   ├── make_qr.py                       verifies the live URL, then generates and decodes the QR code
│   └── assets/                          QR code (created only after the URL is verified)
└── web/                                 Next.js + TypeScript + Tailwind + Recharts demonstration
    ├── lib/tdoa.ts                      TypeScript port of tdoa_core.py (same constants and solver)
    ├── components/                      Workbench (controls, results, charts), Globe3D (canvas), SkyPlot (SVG)
    └── app/                             page with equations (KaTeX, rendered at build time)
```

## 1. Simulation (Python 3.10+)

```powershell
cd simulation
py -m pip install -r requirements.txt
py run_experiments.py
```

The run takes about a minute. It is fully reproducible (seed 2026) and writes `output/results.json`, the CSV tables
and the seven figures. Every number in the report comes from `results.json`.

| Experiment | What it shows |
|---|---|
| 1 Ideal | noise-free TDOA table; bias cancellation for 0–10 ms clock bias; comparison with a solver that ignores the bias |
| 2 Noise | 3-D, horizontal and vertical RMSE for σ = 0.5–20 m against σ·DOP |
| 3 Satellite count | N = 4…16, random GPS + Galileo subsets; tail of failures at N = 4 |
| 4 Geometry | best, median and worst of all five-satellite subsets; reference choice with weighted and unweighted least squares |
| 5 Monte Carlo | 24 h, every 10 min, GPS vs GPS + Galileo |
| 6 Error sources | clock bias, common hardware delay, troposphere, ionosphere, satellite clock, multipath, orbit error |

Built-in checks: bias cancellation, convergence from the Earth's centre, equivalence with the four-state pseudorange
solution, agreement with `scipy.optimize.least_squares`, and equal TDOA and pseudorange PDOP.

## 2. Report (PDF and DOCX)

Requirements: Python packages in `report/requirements.txt`, Node.js 18+ and Google Chrome.

```powershell
cd report
py -m pip install -r requirements.txt
npm install
py build_report.py
```

`build_report.py` writes `build/report.html` and `UAV_TDOA_Localization_Report.docx`. To print the PDF, serve the
folder that contains `tdoa-uav-localization/` over HTTP: headless Chrome does not load the web fonts from `file://`.

```powershell
py -m http.server 8766
```

Then, in a second terminal inside `report/`:

```powershell
py print_pdf.py
```

## 3. Web demonstration

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:3000. `npm run build` produces a static site in `web/out/`.

The browser code (`lib/tdoa.ts`) uses the same constants, constellation, elevation mask, UAV position, reference rule and
Gauss–Newton settings as the Python code. Deterministic results match Python exactly (for example PDOP 2.28088 at the
reference epoch). Noisy results agree statistically but not draw-for-draw, because the random generators differ.

## 4. Deployment to Vercel

**Live demonstration:** https://uav-tdoa-localization.vercel.app/

The site is deployed as the Vercel project `uav-tdoa-localization` under the srrrs29 account (Vercel user
`muameltaqnia`, team "muameltaqnia's projects"). It was verified after deployment: HTTP 200, the simulation runs (RMSE
11.39 m at σ = 5 m, the same as the local build), and there are no console errors.

To publish a new version after changing the app, run these from the `web` folder while signed in to that account:

```powershell
vercel login
```

```powershell
vercel link --yes --project uav-tdoa-localization --scope muameltaqnias-projects
```

```powershell
vercel deploy --prod --yes --scope muameltaqnias-projects
```

`vercel link` creates `.env.local` containing a `VERCEL_OIDC_TOKEN`. Delete it and never share it; `.gitignore` and
`.vercelignore` already exclude `.env*` and `.vercel`. No environment variables are needed: the site is a static
Next.js export (`next.config.ts`).

## 5. QR code for the report

Only run this after opening the production URL and checking that the page works:

```powershell
cd report
py make_qr.py https://<your-project>.vercel.app
py build_report.py
py print_pdf.py
```

`make_qr.py` refuses to write anything unless the URL returns HTTP 200 and serves this demonstration. It then decodes
the generated PNG to confirm that it points to that exact address. The report shows the QR code and a clickable link
on its last page.

## Model assumptions

- Satellite positions are known exactly, and satellite clocks are corrected to system time.
- Orbits are idealised circular Walker constellations: GPS-like 24/6/1 and Galileo-like 24/3/1.
- Every satellite transmits at one common epoch. Transit-time satellite motion, the Sagnac effect and relativity are neglected.
- Propagation is a straight line. Ionosphere, troposphere, multipath, satellite clock and orbit errors appear only where they are injected (Experiment 6); otherwise they are lumped into white Gaussian noise σ.
- The receiver clock bias is constant over the epoch and identical across channels.
