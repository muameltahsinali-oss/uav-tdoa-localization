{{COVER}}

::: {.abstract}
## Abstract {.unnumbered}

This report studies how an unmanned aerial vehicle (UAV) can determine its three-dimensional position from navigation-satellite signals by using time differences of arrival (TDOA). The satellites transmit and the UAV only receives. The receiver measures one pseudorange per satellite, a time of arrival scaled by the speed of light, and every pseudorange contains the same unknown receiver-clock offset. Differencing the pseudoranges against a reference satellite cancels that offset and leaves range differences that confine the UAV to hyperboloids. A weighted Gauss–Newton nonlinear least-squares (NLLS) estimator, which accounts for the correlation introduced by the shared reference, then solves for position. A Python simulation with a GPS-like constellation in the Earth-centred, Earth-fixed (ECEF) frame and a UAV 500 m above Baghdad shows that a 1 ms clock bias, about 300 km of range, leaves every TDOA unchanged to floating-point precision, and that the solver converges from the Earth's centre in {{E1['noiseless_iterations']}} iterations. With 5 m of pseudorange noise the 3-D root-mean-square error (RMSE) is {{row2(5)['rmse_3d_m']|.1f}} m, against {{row2(5)['pred_rmse_3d_m']|.1f}} m predicted from the position dilution of precision (PDOP). Over 24 hours, adding Galileo-like satellites lowers the RMSE from {{E5['GPS']['summary']['rmse_3d_m']|.1f}} m to {{E5['GPS+Galileo']['summary']['rmse_3d_m']|.1f}} m, while a poor five-satellite geometry inflates it to {{E4['cases']['poor']['rmse_3d_m']|,.0f}} m. An interactive web application implements the same model.

**Keywords:** GNSS, pseudorange, TDOA, hyperbolic positioning, nonlinear least squares, dilution of precision, UAV navigation.
:::

# Introduction

## Background and motivation

Unmanned aerial vehicles are now routine tools for mapping, crop monitoring, infrastructure inspection, delivery and search and rescue. All of these tasks need the vehicle's absolute position, and the standard source of it is a global navigation satellite system (GNSS) receiver, usually fused with inertial sensors that bridge short signal outages [@wendel2006]. For a space technology engineer, the interesting part is how a position emerges from one-way radio signals: the satellites broadcast modulated carriers that reach the UAV far below the thermal noise floor, and the timing information carried by those signals is the only link between the satellites and the receiver. This connects the topic directly to analog communications, because the quality of the timing measurement is set by the received signal-to-noise ratio and the signal bandwidth.

## Research problem

The UAV's receiver keeps time with an inexpensive crystal oscillator. Its offset from GNSS system time is unknown and can be large: an offset of 1 ms corresponds to almost 300 km of apparent range. The research problem is therefore: *how can a UAV estimate an accurate 3-D position from one-way satellite signals when its own clock is not synchronised to the satellites, and how do measurement noise, the number of satellites and their geometry limit the accuracy of that estimate?*

## Objectives

1. Derive the TDOA measurement model from the pseudorange model and show why the receiver clock bias cancels.
2. Formulate and implement a weighted NLLS (Gauss–Newton) estimator for the 3-D position.
3. Quantify accuracy against noise level, number of satellites and satellite geometry with seeded Monte Carlo simulation.
4. Provide an interactive demonstration built on the same model.

The study is a simplified, educational model of the positioning geometry and estimator. It is not an operational GNSS receiver: signal acquisition, tracking and navigation-message decoding are outside its scope.

# Satellite Navigation Fundamentals

## GNSS overview: GPS and Galileo

GPS is operated by the United States. Its baseline constellation has 24 slots in six orbital planes inclined at 55°, at about 20 200 km altitude [@sps2020]; the civil L1 C/A signal is a 1.023 Mchip/s pseudorandom code on a 1575.42 MHz carrier [@isgps200]. Galileo is the European Union's system: its nominal constellation is a Walker 24/3/1 pattern at 23 222 km altitude and 56° inclination [@teunissen2017; @walker1984], and its E1 Open Service signal shares the 1575.42 MHz carrier frequency [@galileoicd]. Each satellite carries atomic clocks and broadcasts a navigation message with its orbit (ephemeris) and clock-correction parameters.

## One-way architecture: satellites transmit, the UAV receives

GNSS is a one-way, passive system. The satellites transmit continuously; the UAV transmits nothing. The receiver correlates the incoming signal with local code replicas, measures when each signal arrives on its own clock, and reads from the message when that signal was transmitted and where the satellite was [@misra2006; @kaplan2017]. Because the user never transmits, any number of UAVs can use the same signals. This is the architecture used throughout this report; the reverse arrangement, in which satellites or ground stations locate an emitter by the times its signal arrives, is a different problem and is not studied here.

## Time of arrival and pseudorange

The basic GNSS observable is a time-of-arrival (TOA) measurement converted to a *pseudorange*: the speed of light $c$ times the difference between the receive time on the receiver clock and the transmit time on the satellite clock. It equals the geometric range plus the receiver and satellite clock offsets, the ionospheric and tropospheric delays, multipath and noise [@misra2006]. After the broadcast satellite-clock correction and atmospheric models are applied, the residual model used here is

$$\rho_i = \lVert \mathbf r - \mathbf s_i \rVert + c\,\delta t_r + \varepsilon_i, \qquad i = 1,\dots,N. \tag{1}$$

The *carrier phase* is a separate and far more precise observable, but it contains an unknown integer number of cycles; it is not used in this study. A conventional receiver solves Eq. (1) for four unknowns, the three position coordinates and $c\,\delta t_r$, from at least four pseudoranges, iteratively or in closed form [@bancroft1985].

## Relationship between GNSS and TDOA

Conventional GPS and Galileo receivers therefore work with pseudoranges (TOA-type measurements); they do not use a separate, standalone TDOA architecture. A TDOA formulation is obtained by *differencing* the pseudoranges of two satellites at the same epoch. The common receiver-clock term disappears and only three unknowns remain. Each difference has the form of the classic hyperbolic-navigation measurement used by terrestrial systems such as LORAN-C [@groves2013], and it can be handled with the estimation theory developed for TDOA localisation [@foy1976; @torrieri1984; @chan1994; @gustafsson2003]. Correctly weighted, the TDOA solution is identical to the four-state pseudorange solution (Section 3.4).

![(a) Simplified GPS-like constellation in the ECEF frame at the reference epoch, with lines of sight to the satellites the UAV receives. (b) Sky plot at the UAV; the reference satellite (highest elevation) is ringed.](FIG:fig_constellation){#fig:constellation .w80}

# TDOA Mathematical Model

## Symbols and frames

All positions are Cartesian ECEF coordinates on the WGS-84 ellipsoid [@wgs84]; errors are reported in the local east–north–up (ENU) frame at the true UAV position. Table 1 lists the symbols.

| Symbol | Meaning | Unit |
|:--|:--|:--|
| $\mathbf r = (x,y,z)^{\mathsf T}$ | UAV (receiver antenna) position, ECEF | m |
| $\mathbf s_i$ | position of satellite $i$ at the common transmit epoch, ECEF | m |
| $N$ | number of satellites received; satellite 1 is the reference | — |
| $c$ | speed of light, 299 792 458 | m/s |
| $\delta t_r$ | receiver clock bias relative to system time | s |
| $t_i$ | arrival time of the signal from satellite $i$ on the receiver clock | s |
| $\rho_i$ | pseudorange to satellite $i$ | m |
| $\Delta t_{i1},\ d_{i1}$ | time difference of arrival and range difference $c\,\Delta t_{i1}$ | s, m |
| $\varepsilon_i,\ \sigma$ | pseudorange error and its standard deviation | m |

Table: Symbols, definitions and units.

## Derivation

If every satellite transmits at the same system epoch $t_\mathrm{tx}$, the arrival time read on the receiver clock is $t_i = t_\mathrm{tx} + \rho_i/c$. Subtracting the reference arrival time gives the TDOA and the range difference

$$\Delta t_{i1} = t_i - t_1, \qquad c\,\Delta t_{i1} = \rho_i - \rho_1 = \lVert \mathbf r - \mathbf s_i \rVert - \lVert \mathbf r - \mathbf s_1 \rVert + (\varepsilon_i - \varepsilon_1), \tag{2}$$

for $i = 2,\dots,N$. The term $c\,\delta t_r$ appears identically in $\rho_i$ and $\rho_1$ and cancels exactly; so does the unknown $t_\mathrm{tx}$. Only the geometry and the noise difference remain.

## Correlated noise

Cancelling the clock has a price. The reference error $\varepsilon_1$ appears in every difference, so for independent errors of variance $\sigma^2$ the $N-1$ differences $\mathbf d$ have covariance

$$\boldsymbol\Sigma = \sigma^2\left(\mathbf I + \mathbf 1\mathbf 1^{\mathsf T}\right), \qquad \mathbf W = \boldsymbol\Sigma^{-1} \propto \mathbf I - \tfrac{1}{N}\mathbf 1\mathbf 1^{\mathsf T}. \tag{3}$$

Each difference has variance $2\sigma^2$ and every pair is correlated with coefficient 0.5.

## Choice of reference satellite

Any satellite may serve as the reference. Differencing is a full-rank linear transformation that removes only the clock parameter, so when the correlated weight of Eq. (3) is used the estimate is the same whichever satellite is chosen, and it equals the four-state pseudorange solution. If the correlation is ignored (ordinary least squares), the result depends on the reference: an error on the reference satellite enters every equation. A practical rule is therefore to reference the highest-elevation satellite, which normally suffers least from multipath and atmospheric delay. Both cases are tested in Section 7.4.

## Hyperbolic geometry

A constant range difference $d_{i1}$, with $|d_{i1}| < \lVert \mathbf s_i - \mathbf s_1 \rVert$, defines the set of points whose distances to two fixed foci differ by a constant: one sheet of a hyperboloid of revolution with foci $\mathbf s_i$ and $\mathbf s_1$. Every additional satellite adds a sheet, and the UAV lies at their common intersection (Fig. 2). Because the satellites are about 20 000 km away and far apart, the sheets are only slightly curved near the Earth's surface and cross the UAV at well-separated angles when the geometry is good.

![(a) Plane through the reference satellite, a second satellite and the UAV: the measured range difference defines a hyperbola with the two satellites as foci, passing through the UAV. (b) All six TDOA surfaces cut by the horizontal plane at the UAV's altitude meet at a single point.](FIG:fig_hyperbola){#fig:hyperbola .w88}

# UAV Localization Algorithm

## Architecture and workflow

The processing chain inside the UAV is:

1. Receive the signals of all satellites above the elevation mask and measure their arrival times $t_i$ (pseudoranges $\rho_i$).
2. Compute satellite positions $\mathbf s_i$ from the broadcast ephemeris and apply clock and atmospheric corrections.
3. Select a reference satellite (here the highest one) and form $d_{i1} = \rho_i - \rho_1$, Eq. (2).
4. Starting from an initial guess, iterate the weighted Gauss–Newton update below until the step is negligible.
5. Convert the ECEF estimate to latitude, longitude and height, and assess its quality through DOP and the residuals.

## Linearisation and Gauss–Newton iteration

The model $f_i(\mathbf r) = \lVert \mathbf r - \mathbf s_i \rVert - \lVert \mathbf r - \mathbf s_1 \rVert$ is nonlinear in $\mathbf r$. Linearising it about the current estimate gives a Jacobian whose rows are differences of unit line-of-sight vectors,

$$\mathbf h_i^{\mathsf T} = \frac{(\mathbf r - \mathbf s_i)^{\mathsf T}}{\lVert \mathbf r - \mathbf s_i \rVert} - \frac{(\mathbf r - \mathbf s_1)^{\mathsf T}}{\lVert \mathbf r - \mathbf s_1 \rVert}, \tag{4}$$

and the weighted least-squares correction [@foy1976; @kaplan2017]

$$\Delta\mathbf r = \left(\mathbf H^{\mathsf T}\mathbf W\mathbf H\right)^{-1}\mathbf H^{\mathsf T}\mathbf W\,[\mathbf d - \mathbf f(\mathbf r)], \qquad \mathbf r \leftarrow \mathbf r + \Delta\mathbf r. \tag{5}$$

The iteration starts at the Earth's centre, the usual choice when no prior position is available, and stops when $\lVert\Delta\mathbf r\rVert < 1\ \mu\text{m}$ (at most 30 iterations). Fig. 3 shows that convergence is quadratic once the estimate is within a few kilometres: about {{E1['noiseless_iterations']}} iterations are enough.

## Accuracy and dilution of precision

Near the solution, the estimate's covariance is $\sigma^2 (\mathbf H^{\mathsf T}(\mathbf I + \mathbf 1\mathbf 1^{\mathsf T})^{-1}\mathbf H)^{-1}$. Rotating it into ENU and taking square roots of the diagonal sums gives the dilution-of-precision factors [@langley1999]:

$$\mathrm{PDOP} = \sqrt{\operatorname{tr}\left[\mathbf H^{\mathsf T}(\mathbf I+\mathbf 1\mathbf 1^{\mathsf T})^{-1}\mathbf H\right]^{-1}}, \qquad \mathrm{RMSE}_{3\mathrm D} \approx \sigma\cdot\mathrm{PDOP}. \tag{6}$$

At the reference epoch the TDOA PDOP is {{E1['equivalence']['pdop_tdoa']|.4f}}, equal to the conventional pseudorange PDOP ({{E1['equivalence']['pdop_pseudorange']|.4f}}).

## How many satellites are needed

![Error of the Gauss–Newton iterate, started at the Earth's centre, against iteration number. With noise, the error levels off at the noise-limited value.](FIG:fig_convergence){#fig:convergence .side}

Three unknown coordinates need at least three independent differences, that is, at least four satellites. Four is the minimum, but it does not guarantee a unique and accurate fix:

* with exactly four satellites the equations can have two solutions (two intersection points of the hyperboloid sheets) [@bancroft1985], and the iteration may converge to the wrong one or not at all;
* with no redundancy the residuals are zero, so an erroneous measurement cannot be detected;
* if the satellites are clustered or nearly coplanar, $\mathbf H^{\mathsf T}\mathbf W\mathbf H$ is close to singular and PDOP becomes very large.

More satellites add redundancy, average the noise and improve the geometry. This is why GNSS receivers track every satellite in view and why multi-constellation reception helps (Section 7).


# Error Sources and Channel Analysis

## Receiver noise and the AWGN channel

The minimum specified received power of the GPS L1 C/A signal is −158.5 dBW [@isgps200], well below the thermal noise in its bandwidth; the receiver recovers it by correlation (despreading). In an additive white Gaussian noise (AWGN) channel, any unbiased time-delay estimator is bounded below by
$\sigma_\tau \ge 1/(2\pi\beta\sqrt{2E/N_0})$, where $\beta$ is the RMS signal bandwidth and $E/N_0$ the energy-to-noise-density ratio of the observation [@torrieri1984]. This is the analog-communications core of satellite ranging: wider bandwidth and higher signal-to-noise ratio give sharper correlation peaks and finer timing [@haykin2007]. A timing error of 1 ns is 0.30 m of range. The simulation models this receiver noise as independent zero-mean Gaussian errors $\varepsilon_i$ with $\sigma$ from 0.5 m to 20 m (1.7 ns to 67 ns).

## Multipath

Reflections from the ground and the airframe reach the antenna later than the direct signal and distort the correlation peak. The resulting range errors, up to several metres for code measurements, are largest at low elevation [@kaplan2017]. They differ from satellite to satellite, so differencing does not remove them.

## Atmospheric delays

The ionosphere is dispersive and delays the code by a few metres to tens of metres; the single-frequency broadcast model removes roughly half of the delay [@klobuchar1987]. The troposphere adds about 2.3 m at the zenith, growing roughly as $1/\sin E$ at elevation $E$, and is well modelled from surface meteorology [@saastamoinen1972]. Both delays depend on elevation, so they survive differencing.

## Satellite clock and orbit errors

The broadcast clock and ephemeris parameters predict satellite clock offsets and orbits imperfectly; the residual signal-in-space range error is of the order of a metre [@sps2020]. An orbit error enters through its projection on the line of sight.

## Synchronisation assumptions

TDOA removes only an error that is *common* to all channels. This requires the satellite clocks to be referred to one system time through the broadcast corrections, and all arrival times to be taken at the same epoch with the same receiver oscillator. Receiver hardware delays that are the same in every channel cancel; inter-channel biases and clock drift within the measurement epoch do not.

## Impact on accuracy

Experiment 6 injects each error alone, without noise, into the reference scenario (Table 2). Common-mode errors vanish exactly. The atmospheric delays mainly bias the height: they grow smoothly as elevation falls, a pattern the solution can only absorb by shifting the estimate vertically. Errors on one low satellite are spread through the geometry into all three components.

{{TABLE exp6}}

# Python Simulation Implementation

## Architecture

The simulation has two modules. `tdoa_core.py` contains the physics and the estimator: WGS-84 and ENU conversions, the Walker constellation, pseudorange and TDOA generation, the Gauss–Newton solver, DOP and the atmospheric delay models. `run_experiments.py` defines the scenario, runs the experiments, validates the results and writes every number to `results.json` and every figure to SVG/PNG. Everything uses NumPy [@harris2020], SciPy [@virtanen2020] and Matplotlib [@hunter2007]. A single seeded generator (`numpy.random.default_rng({{S['seed']}})`) makes every run reproducible; the full run takes about {{R['runtime_s']|.0f}} s.

## Scenario and measurement generation

*Satellite geometry.* A GPS-like Walker 24/6/1 constellation (circular orbits, radius 26 559.7 km, 55°) and, where stated, a Galileo-like Walker 24/3/1 constellation (29 599.8 km, 56°) are propagated in inertial space and rotated into ECEF with the Earth's rotation rate. Satellites above a 10° elevation mask are visible.

*True UAV position.* The UAV is at 33.3152° N, 44.3661° E, 500 m ellipsoidal height (Baghdad), ECEF ({{xyz}}) km. The reference epoch is $t$ = {{S['epoch_s']|.0f}} s, chosen because its PDOP is the median of the day.

*Pseudoranges, reference and TDOA.* Pseudoranges follow Eq. (1) with a receiver clock bias of {{S['clock_bias_s']*1e3|.0f}} ms and configurable Gaussian noise; the highest satellite is the reference, and the TDOAs follow Eq. (2). The core of the estimator is:

```python
for it in range(1, max_iter + 1):
    H   = tdoa_jacobian(r, sats, ref, others)              # Eq. (4)
    res = d - tdoa_model(r, sats, ref, others)             # d - f(r)
    dx  = np.linalg.solve(H.T @ W @ H, H.T @ W @ res)      # Eq. (5)
    r   = r + dx
    if np.linalg.norm(dx) < tol:                           # 1 µm
        break
```

## Validation checks

Before any statistics were collected, the implementation was checked against independent references (Table 3).

{{TABLE validation}}

## Experiment design

{{TABLE design}}

# Simulation Results

## Experiment 1: ideal measurements and clock-bias cancellation

Table 5 lists the noise-free measurements at the reference epoch: seven GPS satellites are visible, between {{min_el|.1f}}° and {{max_el|.1f}}° elevation. Every pseudorange is {{S['clock_bias_s']*c/1e3|.1f}} km longer than the true range because of the 1 ms clock bias, yet the TDOAs, of the order of 3–12 ms, contain no trace of it.

{{TABLE exp1}}

Table 6 varies the bias from zero to 10 ms. The largest change in any range difference is at the level of floating-point rounding, and the TDOA solution is identical in every case. A deliberately wrong solver that treats the pseudoranges as true ranges is wrong by hundreds of metres for a 1 µs bias and thousands of kilometres for 10 ms.

{{TABLE bias}}

## Experiment 2: effect of noise level

{{TABLE exp2}}

Each noise level was simulated with {{E2['rows'][0]['trials']}} independent trials on the fixed geometry (PDOP {{E2['PDOP']|.2f}}, HDOP {{E2['HDOP']|.2f}}, VDOP {{E2['VDOP']|.2f}}). The error grows linearly with $\sigma$ and agrees with $\sigma\cdot$DOP to within a few per cent (Table 7, Fig. 4). The vertical error is about 1.7 times the horizontal error because all satellites lie above the UAV.

![Simulated RMSE (markers) against the $\sigma\cdot$DOP prediction (dashed) for 3-D, vertical and horizontal error.](FIG:fig_noise){#fig:noise .half}

![Distribution of 3-D error against the number of satellites used ($\sigma$ = 5 m, random subsets of the GPS + Galileo satellites in view; boxes 25–75 %, whiskers 5–95 %).](FIG:fig_satcount){#fig:satcount .half}

## Experiment 3: number of satellites

Random subsets of the {{E3['n_visible_pool']}} GPS and Galileo satellites in view were drawn ({{E3['rows'][0]['trials']}} trials per size). With only four satellites the median error is {{row3(4)['median_3d_m']|.1f}} m, but the distribution has a long tail: {{row3(4)['frac_over_1km']*100|.1f}} % of fixes are off by more than 1 km and {{row3(4)['frac_nonconverged']*100|.1f}} % did not converge, which confirms that four satellites are necessary but not sufficient. One redundant satellite cuts the 95th percentile from {{row3(4)['p95_3d_m']|.0f}} m to {{row3(5)['p95_3d_m']|.0f}} m; from eight satellites on, the gains are gradual (Table 8, Fig. 5).

{{TABLE exp3}}

## Experiment 4: geometry and reference selection

All {{E4['n_subsets']}} five-satellite subsets of the GPS + Galileo set were ranked by PDOP, which spans {{E4['pdop_min']|.2f}} to {{E4['pdop_max']|.1f}}. Fig. 6 compares the best, median and worst subsets: the same 5 m noise produces 3-D RMSEs of {{E4['cases']['good']['rmse_3d_m']|.1f}} m, {{E4['cases']['typical']['rmse_3d_m']|.1f}} m and {{E4['cases']['poor']['rmse_3d_m']|,.0f}} m, each within 2 % of $\sigma\cdot$PDOP. In the worst subset the satellites lie almost in one plane, and the error stretches along a single direction.

Table 9 repeats the seven-satellite GPS case with each satellite in turn as the reference. With the correct weighting, PDOP is the same ({{E4['reference'][0]['pdop_wls']|.3f}}) for every reference, as predicted in Section 3.4. With ordinary least squares, PDOP varies between {{min_ols|.2f}} and {{max_ols|.2f}} and is always worse.

{{TABLE ref}}

![Best, median and worst five-satellite geometries (top: sky plots, Galileo in magenta, reference ringed; bottom: horizontal error of 600 noisy fixes). Note the different scales.](FIG:fig_geometry){#fig:geometry .w80}


## Experiment 5: Monte Carlo over 24 hours

The reference scenario was repeated every 10 minutes for 24 hours, with {{E5['GPS']['summary']['trials_per_epoch']}} trials per epoch ({{E5['GPS']['summary']['total_solutions']|,}} fixes per constellation). With GPS alone, 6 to 8 satellites are visible; adding Galileo raises this to 12–16, lowers the mean PDOP from {{E5['GPS']['summary']['pdop_mean']|.2f}} to {{E5['GPS+Galileo']['summary']['pdop_mean']|.2f}} and cuts the 95th-percentile error from {{E5['GPS']['summary']['p95_3d_m']|.1f}} m to {{E5['GPS+Galileo']['summary']['p95_3d_m']|.1f}} m (Fig. 7, Table 10). No fix in either set exceeded {{E5['GPS']['summary']['max_3d_m']|.0f}} m.

![(a) Visible satellites, (b) PDOP over the day and (c) cumulative distribution of 3-D error for GPS alone and GPS + Galileo ($\sigma$ = 5 m).](FIG:fig_day){#fig:day}

{{TABLE exp5}}

# Discussion and Conclusion

## Interpretation

The results confirm the model at every step. Differencing removes the receiver clock bias exactly, whatever its size, so the UAV needs no synchronised clock. The estimator is unbiased and efficient in the simulated conditions: its errors match the $\sigma\cdot$DOP prediction, which in turn equals that of the conventional four-state receiver. Accuracy is the product of two independent factors, the ranging quality ($\sigma$, an analog-communications quantity governed by bandwidth and signal-to-noise ratio) and the geometry (DOP).

## Advantages and limitations

The TDOA formulation removes the clock unknown and leaves a purely geometric 3-unknown problem with a clear hyperbolic interpretation. It does not add information, however: it is equivalent to, not better than, the pseudorange solution, and it needs the correlation of Eq. (3) to reach that accuracy. Its limitations are those of the simplified model: satellite orbits and clocks were assumed known exactly, propagation was a straight line through a vacuum (except in Experiment 6), and satellite motion during signal transit, the Sagnac effect and relativity were neglected. Elevation-dependent errors (atmosphere, multipath) do not cancel and dominate real single-frequency error budgets.

## Applications and future improvements

The same mathematics underlies UAV navigation with GNSS and inertial fusion [@wendel2006; @groves2013], between-satellite differencing in precise positioning [@teunissen2017] and hyperbolic emitter location [@chan1994]. Natural extensions are dual-frequency ionosphere removal, a Kalman filter that propagates the UAV state between epochs, carrier-phase differencing for centimetre-level positioning, residual-based fault detection, and real broadcast ephemerides instead of idealised orbits.

## Conclusion

A UAV can determine its 3-D position from satellite signals it only receives. Pseudoranges differenced against a reference satellite cancel the receiver clock bias exactly, and a weighted Gauss–Newton solution of the resulting hyperbolic equations converges from the Earth's centre in about six iterations. With 5 m pseudorange noise the 3-D RMSE was {{row2(5)['rmse_3d_m']|.1f}} m with GPS alone and {{E5['GPS+Galileo']['summary']['rmse_3d_m']|.1f}} m with GPS + Galileo over a full day. Four satellites are the minimum but not a guarantee; redundancy and good geometry decide the accuracy.

# References {.unnumbered}

{{REFERENCES}}

{{DEMO}}
