"""
tdoa_core.py - measurement model and estimator for
"UAV Localization Using Time Difference of Arrival (TDOA) from Satellite Signals"

System architecture (fixed by the project brief):
    satellites TRANSMIT  ->  the UAV RECEIVES  ->  the UAV estimates its own position.

Model summary
-------------
Coordinates : Earth-Centred, Earth-Fixed (ECEF), WGS-84 ellipsoid, metres.
Satellites  : Walker-delta 24/6/1 constellation, circular orbits, a = 26 559.7 km,
              i = 55 deg (a simplified stand-in for the GPS baseline constellation).
Pseudorange : rho_i = ||r - s_i|| + c*dt_r + e_i          (TOA / pseudorange model)
TDOA        : d_i1  = rho_i - rho_1 = ||r - s_i|| - ||r - s_1|| + (e_i - e_1)
              (the common receiver clock term c*dt_r cancels exactly)
Estimator   : weighted non-linear least squares (Gauss-Newton), weight W = C^-1 with
              C = sigma^2 (I + 1 1^T), the covariance of the differenced noise.

Simplifying assumptions (stated in the report, Section 7):
  * satellite positions are known exactly (ephemeris errors not modelled unless injected);
  * satellite clocks are synchronised to system time (broadcast corrections applied);
  * a single common epoch: satellite motion during signal transit and the Sagnac
    effect are neglected;
  * propagation is straight-line; atmosphere and multipath appear only where
    explicitly injected (Experiment 6) or lumped into the white noise e_i.
This is a teaching model of the positioning geometry, not an operational GNSS receiver.
"""
from __future__ import annotations

import numpy as np

# ---------------------------------------------------------------- constants
C_LIGHT = 299_792_458.0            # speed of light [m/s]
WGS84_A = 6_378_137.0              # semi-major axis [m]
WGS84_F = 1 / 298.257223563        # flattening
WGS84_E2 = WGS84_F * (2 - WGS84_F) # first eccentricity squared
OMEGA_E = 7.2921151467e-5          # Earth rotation rate [rad/s]
MU_E = 3.986005e14                 # GPS value of GM [m^3/s^2]
R_E_MEAN = 6_371_000.0

GPS_A = 26_559_700.0               # nominal GPS orbit radius [m]
GPS_INC = np.radians(55.0)


# ---------------------------------------------------------------- frames
def geodetic_to_ecef(lat_deg: float, lon_deg: float, h: float) -> np.ndarray:
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    n = WGS84_A / np.sqrt(1 - WGS84_E2 * np.sin(lat) ** 2)
    return np.array([(n + h) * np.cos(lat) * np.cos(lon),
                     (n + h) * np.cos(lat) * np.sin(lon),
                     (n * (1 - WGS84_E2) + h) * np.sin(lat)])


def ecef_to_enu_matrix(lat_deg: float, lon_deg: float) -> np.ndarray:
    """Rotation R such that  enu = R @ (ecef - ecef_ref)."""
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    sl, cl, so, co = np.sin(lat), np.cos(lat), np.sin(lon), np.cos(lon)
    return np.array([[-so, co, 0.0],
                     [-sl * co, -sl * so, cl],
                     [cl * co, cl * so, sl]])


def az_el(rx: np.ndarray, sats: np.ndarray, lat_deg: float, lon_deg: float):
    """Azimuth and elevation [deg] of each satellite seen from the receiver."""
    R = ecef_to_enu_matrix(lat_deg, lon_deg)
    enu = (sats - rx) @ R.T
    az = np.degrees(np.arctan2(enu[:, 0], enu[:, 1])) % 360
    el = np.degrees(np.arctan2(enu[:, 2], np.hypot(enu[:, 0], enu[:, 1])))
    return az, el


# ---------------------------------------------------------------- constellation
def walker_constellation(t: float, n_planes: int = 6, per_plane: int = 4, phasing: int = 1,
                         a: float = GPS_A, inc: float = GPS_INC, raan0_deg: float = 0.0,
                         u0_deg: float = 0.0) -> np.ndarray:
    """ECEF positions [m] of a Walker-delta T/P/F constellation at time t [s].

    Circular orbits; RAAN of plane k is 360k/P; in-plane spacing 360/S;
    inter-plane phase offset 360F/T.  Earth rotation converts inertial to ECEF."""
    T = n_planes * per_plane
    n_mean = np.sqrt(MU_E / a ** 3)
    pos = []
    for k in range(n_planes):
        raan = np.radians(raan0_deg + 360.0 * k / n_planes) - OMEGA_E * t
        for j in range(per_plane):
            u = np.radians(u0_deg + 360.0 * j / per_plane + 360.0 * phasing * k / T) + n_mean * t
            x_orb, y_orb = a * np.cos(u), a * np.sin(u)
            pos.append([x_orb * np.cos(raan) - y_orb * np.cos(inc) * np.sin(raan),
                        x_orb * np.sin(raan) + y_orb * np.cos(inc) * np.cos(raan),
                        y_orb * np.sin(inc)])
    return np.array(pos)


def visible(rx, sats, lat, lon, mask_deg=10.0):
    az, el = az_el(rx, sats, lat, lon)
    idx = np.nonzero(el >= mask_deg)[0]
    return idx, az, el


# ---------------------------------------------------------------- measurements
def pseudoranges(rx, sats, clock_bias_s=0.0, sigma=0.0, rng=None, extra_delay=None):
    """rho_i = ||rx - s_i|| + c*dt_r + delay_i + e_i   [m]."""
    geo = np.linalg.norm(sats - rx, axis=1)
    rho = geo + C_LIGHT * clock_bias_s
    if extra_delay is not None:
        rho = rho + extra_delay
    if sigma > 0:
        rho = rho + rng.normal(0.0, sigma, size=geo.size)
    return rho


def arrival_times(rho, t_tx=0.0):
    """Receiver-clock arrival times [s] for signals transmitted at the common epoch t_tx."""
    return t_tx + rho / C_LIGHT


def tdoa_from_pseudoranges(rho, ref: int):
    """Range differences d_i1 = rho_i - rho_ref for i != ref  [m]  (= c * Delta t_i1)."""
    others = np.array([i for i in range(rho.size) if i != ref])
    return rho[others] - rho[ref], others


def tdoa_covariance(n_diff: int, sigma: float = 1.0) -> np.ndarray:
    """Cov(e_i - e_ref) = sigma^2 (I + 1 1^T): the shared reference noise correlates every row."""
    return sigma ** 2 * (np.eye(n_diff) + np.ones((n_diff, n_diff)))


# ---------------------------------------------------------------- estimator
def tdoa_model(r, sats, ref, others):
    rng_all = np.linalg.norm(sats - r, axis=1)
    return rng_all[others] - rng_all[ref]


def tdoa_jacobian(r, sats, ref, others):
    """Row i: e_i - e_ref, with e_k = (r - s_k)/||r - s_k|| the unit line-of-sight vector."""
    diff = r - sats
    u = diff / np.linalg.norm(diff, axis=1, keepdims=True)
    return u[others] - u[ref]


def solve_tdoa_gn(d, sats, ref, others, x0=None, weighted=True, max_iter=30, tol=1e-6):
    """Gauss-Newton weighted NLLS for the 3-D receiver position from N-1 TDOAs.

    Returns (r_hat, info) with info = {iterations, converged, history, cond}."""
    r = np.zeros(3) if x0 is None else np.array(x0, float)
    W = np.linalg.inv(tdoa_covariance(len(others))) if weighted else np.eye(len(others))
    history = [r.copy()]
    converged = False
    for it in range(1, max_iter + 1):
        H = tdoa_jacobian(r, sats, ref, others)
        res = d - tdoa_model(r, sats, ref, others)
        N = H.T @ W @ H
        try:
            dx = np.linalg.solve(N, H.T @ W @ res)
        except np.linalg.LinAlgError:
            break
        r = r + dx
        history.append(r.copy())
        if np.linalg.norm(dx) < tol:
            converged = True
            break
    H = tdoa_jacobian(r, sats, ref, others)
    cond = float(np.linalg.cond(H.T @ W @ H))
    return r, {"iterations": it, "converged": converged, "history": np.array(history), "cond": cond}


def solve_pseudorange_gn(rho, sats, x0=None, max_iter=30, tol=1e-6):
    """Conventional 4-state (x, y, z, c*dt) pseudorange solution, used to check equivalence."""
    x = np.zeros(4) if x0 is None else np.array(x0, float)
    for it in range(max_iter):
        diff = x[:3] - sats
        rr = np.linalg.norm(diff, axis=1)
        H = np.hstack([diff / rr[:, None], np.ones((len(sats), 1))])
        dx = np.linalg.lstsq(H, rho - (rr + x[3]), rcond=None)[0]
        x += dx
        if np.linalg.norm(dx) < tol:
            break
    return x[:3], x[3]


def solve_toa_ignoring_bias(rho, sats, x0=None, max_iter=50, tol=1e-6):
    """Deliberately wrong: treats pseudoranges as true ranges (3 states, no clock term)."""
    r = np.zeros(3) if x0 is None else np.array(x0, float)
    for _ in range(max_iter):
        diff = r - sats
        rr = np.linalg.norm(diff, axis=1)
        H = diff / rr[:, None]
        dx = np.linalg.lstsq(H, rho - rr, rcond=None)[0]
        r += dx
        if np.linalg.norm(dx) < tol:
            break
    return r


# ---------------------------------------------------------------- geometry
def tdoa_dop(r, sats, ref, others, lat, lon, weighted=True):
    """DOP of the TDOA solution: Q = (H^T C^-1 H)^-1 with sigma = 1, rotated to ENU."""
    H = tdoa_jacobian(r, sats, ref, others)
    C = tdoa_covariance(len(others))
    if weighted:
        Q = np.linalg.inv(H.T @ np.linalg.inv(C) @ H)
    else:  # covariance of the unweighted (ordinary) LS estimate
        A = np.linalg.inv(H.T @ H) @ H.T
        Q = A @ C @ A.T
    R = ecef_to_enu_matrix(lat, lon)
    Qe = R @ Q @ R.T
    return {"PDOP": float(np.sqrt(np.trace(Qe))), "HDOP": float(np.sqrt(Qe[0, 0] + Qe[1, 1])),
            "VDOP": float(np.sqrt(Qe[2, 2])), "Q_enu": Qe}


def pseudorange_dop(r, sats, lat, lon):
    diff = r - sats
    H = np.hstack([diff / np.linalg.norm(diff, axis=1, keepdims=True), np.ones((len(sats), 1))])
    Q = np.linalg.inv(H.T @ H)[:3, :3]
    R = ecef_to_enu_matrix(lat, lon)
    Qe = R @ Q @ R.T
    return float(np.sqrt(np.trace(Qe)))


# ---------------------------------------------------------------- atmosphere (Experiment 6)
def troposphere_delay(el_deg, zenith=2.3):
    """Simple 1/sin(E) mapping of a ~2.3 m zenith delay (Saastamoinen order of magnitude)."""
    return zenith / np.sin(np.radians(el_deg))


def ionosphere_delay(el_deg, zenith=5.0, h_ion=350e3):
    """Thin-shell obliquity factor applied to a vertical ionospheric delay [m] (single-frequency, uncorrected)."""
    z = np.radians(90 - el_deg)
    return zenith / np.sqrt(1 - (R_E_MEAN * np.sin(z) / (R_E_MEAN + h_ion)) ** 2)
