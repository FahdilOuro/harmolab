"""
Far field of the RWG currents, vectorised: patterns, radiated power, directivity, cuts.

The far field is the radiation integral of the surface current J of the RWG
basis functions,

    E(r) ~ e^{-jkr} / r * F(r_hat),
    F(r_hat) = (j k eta / 4 pi) [ (r_hat . N) r_hat - N ],
    N(r_hat) = int_S J(r') e^{+j k r_hat . r'} dS'

(the e^{+j omega t} convention of the solver), computed by a Dunavant rule on
every triangle: a sum over current elements m_q = w_q A_T J(r_q) at the
quadrature points c_q (harmolab/utils/fields/dipole_parameters.py,
compute_quadrature_dipoles),

    F(r_hat) = (j k eta / 4 pi) sum_q [ (r_hat . m_q) r_hat - m_q ] e^{+j k r_hat . c_q}.

The dipole model of efield1-3 (one dipole per RWG edge, m_n = l_n I_n
(r_n^c- - r_n^c+) at the middle c_n of its two triangle centres) is the same
sum with the phase frozen over each basis function: it overestimates P_rad by
O((k d)^2) (+1 % for lambda/14 cells, +6 % for lambda/8) and stays available
(far_field_pattern(..., quadrature_order=None)) for comparison. efield2/efield3
evaluate the full dipole field at r = 100 m; here the limit r -> infinity is
taken, which is the far field proper and needs no observation sphere.

F is in volts; the radiation
intensity is U = |F|^2 / (2 eta) (W/sr), the directivity D = 4 pi U / P_rad
with P_rad the integral of U over the sphere.

    from harmolab.efield.far_field import far_field_pattern
    pattern = far_field_pattern(path)            # path: setup_save_file_paths(...)
    pattern.radiated_power, pattern.max_directivity()
    pattern.save("far_field.npz"); FarFieldPattern.load("far_field.npz")

Angles follow the IEEE / CST convention: theta from +z, phi from +x towards
+y. The three principal cuts are full circles of the planes phi = 0 (xz),
phi = 90 deg (yz) and theta = 90 deg (xy), parametrised by an angle `a` in
[0, 360) deg: from +z towards +x (xz), from +z towards +y (yz), from +x towards
+y (xy).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from harmolab.utils.fields.dipole_parameters import DEFAULT_QUADRATURE_ORDER

# Elements of a block of the direction x dipole product: bounds the memory
# (complex128: 16 bytes each, ~ 64 MB per array at 4e6).
_BLOCK_ELEMENTS = 4_000_000

# The principal cuts: key -> (unit vector at a = 0, unit vector at a = 90 deg).
CUTS = {
    "phi=0": ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),      # xz plane, a = theta from +z to +x
    "phi=90": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),     # yz plane, a = theta from +z to +y
    "theta=90": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),   # xy plane, a = phi
}

# Polarisation components of the field.
COMPONENTS = ("total", "theta", "phi", "rhcp", "lhcp")


def far_field_vectors(directions, k, eta, dipole_moment, dipole_center):
    """
    F(r_hat) = lim r e^{jkr} E(r), Cartesian, for unit `directions` (3, M).

    dipole_moment (3, N) complex and dipole_center (3, N): from
    compute_dipole_center_moment. Returns a complex array (3, M), in volts.
    """
    directions = np.asarray(directions, dtype=float).reshape(3, -1)
    moment = np.asarray(dipole_moment, dtype=complex).reshape(3, -1)
    center = np.asarray(dipole_center, dtype=float).reshape(3, -1)
    n_dirs, n_dipoles = directions.shape[1], moment.shape[1]
    result = np.empty((3, n_dirs), dtype=complex)
    block = max(1, _BLOCK_ELEMENTS // max(n_dipoles, 1))
    for start in range(0, n_dirs, block):
        r_hat = directions[:, start:start + block]                      # (3, B)
        phase = np.exp(1j * k * (r_hat.T @ center))                     # (B, N)
        a = phase @ moment.T                                            # (B, 3): sum_n m_n e^{..}
        radial = np.sum(r_hat.T * a, axis=1)                            # (B,): r_hat . a
        result[:, start:start + block] = (radial * r_hat - a.T)
    return (1j * k * eta / (4 * np.pi)) * result


def spherical_basis(theta, phi):
    """Unit vectors r_hat, theta_hat, phi_hat (each (3, ...)) at angles in radians."""
    theta, phi = np.broadcast_arrays(np.asarray(theta, float), np.asarray(phi, float))
    st, ct, sp, cp = np.sin(theta), np.cos(theta), np.sin(phi), np.cos(phi)
    r_hat = np.stack([st * cp, st * sp, ct])
    theta_hat = np.stack([ct * cp, ct * sp, -st])
    phi_hat = np.stack([-sp, cp, np.zeros_like(theta)])
    return r_hat, theta_hat, phi_hat


def angles_of(directions):
    """(theta, phi) in radians of unit vectors (3, ...): theta in [0, pi], phi in (-pi, pi]."""
    d = np.asarray(directions, dtype=float)
    return np.arccos(np.clip(d[2], -1.0, 1.0)), np.arctan2(d[1], d[0])


def far_field_components(theta, phi, k, eta, dipole_moment, dipole_center):
    """F_theta, F_phi (V) at the angles (radians, same shape), from the dipoles."""
    r_hat, theta_hat, phi_hat = spherical_basis(theta, phi)
    shape = r_hat.shape[1:]
    f = far_field_vectors(r_hat.reshape(3, -1), k, eta, dipole_moment, dipole_center)
    f_theta = np.sum(f * theta_hat.reshape(3, -1), axis=0).reshape(shape)
    f_phi = np.sum(f * phi_hat.reshape(3, -1), axis=0).reshape(shape)
    return f_theta, f_phi


def polarisation_component(f_theta, f_phi, component="total"):
    """|F_c|^2 of a polarisation `component` of COMPONENTS.

    RHCP / LHCP as in dipole_parameters.compute_circular_components (IEEE,
    e^{+j omega t}): RHCP = (F_theta + j F_phi) / sqrt 2, LHCP = (F_theta -
    j F_phi) / sqrt 2. "total" is |F_theta|^2 + |F_phi|^2, which is also
    |RHCP|^2 + |LHCP|^2.
    """
    if component == "total":
        return np.abs(f_theta) ** 2 + np.abs(f_phi) ** 2
    if component == "theta":
        return np.abs(f_theta) ** 2
    if component == "phi":
        return np.abs(f_phi) ** 2
    if component == "rhcp":
        return np.abs(f_theta + 1j * f_phi) ** 2 / 2
    if component == "lhcp":
        return np.abs(f_theta - 1j * f_phi) ** 2 / 2
    raise ValueError(f"Unknown component {component!r}; use one of {COMPONENTS}")


def integrate_over_sphere(theta, phi, values):
    """Integral of `values` (n_theta, n_phi) over the unit sphere (dOmega).

    theta: n_theta angles from 0 to pi included (uniform); phi: n_phi angles
    uniform over [0, 2 pi), 2 pi excluded (the grid of pattern_grid). The
    trapezoidal rule in theta (sin theta weight) and the periodic rectangle
    rule in phi. The trapezoid in theta is only O(h^2): 1.4e-4 on P_rad at
    2 deg; radiated_power uses Gauss-Legendre instead (power_quadrature).
    """
    theta = np.asarray(theta, float)
    values = np.asarray(values, float)
    if theta.size < 2:
        raise ValueError("at least two theta angles (0 and pi) are needed")
    weights = np.sin(theta) * (theta[1] - theta[0])
    weights[[0, -1]] *= 0.5          # trapezoid: half steps at the ends
    d_phi = 2 * np.pi / len(phi)
    return float(np.sum(weights[:, None] * values) * d_phi)


# Degree of the field above k R in power_quadrature: the far field of currents
# inside a sphere of radius R is band-limited to degree ~ k R in spherical
# harmonics, with a tail that falls faster than exponentially past it. On the
# strips of the interface runs (k R = 16 to 21): +0 leaves 4e-3, +5 leaves 4e-6,
# +10 and above agree to 1e-10 (the 2 deg trapezoid grid: 1.4e-4).
EXCESS_DEGREE = 10


def power_quadrature(k, radius, excess=EXCESS_DEGREE):
    """
    (directions (3, M), weights (M,)): a rule on the unit sphere for the
    radiated power, sum_i w_i U(r_i) = int U dOmega.

    Gauss-Legendre in u = cos(theta) with L + 1 nodes (exact for polynomials
    of degree 2 L + 1 in u) times the periodic trapezoid in phi with 2 L + 2
    points (exact for e^{j m phi}, |m| <= 2 L + 1), L = ceil(k R) + excess:
    exact for |F|^2 when F is band-limited to degree L, as is the far field of
    currents inside a sphere of radius `radius` (up to its tail past k R).
    The poles are not nodes, so the basis of theta and phi is never needed.
    """
    degree = int(np.ceil(k * radius)) + int(excess)
    u, w_u = np.polynomial.legendre.leggauss(degree + 1)
    n_phi = 2 * degree + 2
    phi = np.arange(n_phi) * (2 * np.pi / n_phi)
    directions = spherical_basis(np.arccos(u)[:, None], phi[None, :])[0].reshape(3, -1)
    weights = np.repeat(w_u * (2 * np.pi / n_phi), n_phi)
    return directions, weights


def radiated_power(k, eta, dipole_moment, dipole_center, *, excess=EXCESS_DEGREE):
    """
    P_rad (W) of a set of dipoles: the integral of U = |F|^2 / (2 eta) over the
    sphere by power_quadrature. The dipoles are first moved by their mean
    position (|F| does not change), so that R, and the number of directions,
    is the smallest.
    """
    center = np.asarray(dipole_center, dtype=float).reshape(3, -1)
    center = center - center.mean(axis=1, keepdims=True)
    radius = float(np.linalg.norm(center, axis=0).max()) if center.size else 0.0
    directions, weights = power_quadrature(k, radius, excess)
    field = far_field_vectors(directions, k, eta, dipole_moment, center)
    return float(weights @ np.sum(np.abs(field) ** 2, axis=0)) / (2 * eta)


def pattern_grid(theta_step_deg=2.0, phi_step_deg=2.0):
    """theta in [0, 180] deg included, phi in [0, 360) deg, in radians."""
    n_theta = int(round(180.0 / theta_step_deg)) + 1
    n_phi = int(round(360.0 / phi_step_deg))
    return np.linspace(0, np.pi, n_theta), np.arange(n_phi) * (2 * np.pi / n_phi)


def cut_directions(cut, angles):
    """Unit vectors (3, M) of the cut `cut` (a key of CUTS) at angles a (radians)."""
    u0, u90 = (np.asarray(v, float)[:, None] for v in CUTS[cut])
    a = np.asarray(angles, float)[None, :]
    return u0 * np.cos(a) + u90 * np.sin(a)


def cut_angles(cut, angles):
    """(theta, phi) in radians along the cut `cut` at angles a (radians).

    Given explicitly, not from the directions: at the poles (theta = 0, pi)
    phi is undefined for a direction, but the theta and phi unit vectors of a
    cut must stay those of its plane (phi = 0 or 180 deg on the xz cut, ...),
    or the two components swap at the pole.
    """
    a = np.mod(np.asarray(angles, float), 2 * np.pi)
    if cut == "theta=90":
        return np.full_like(a, np.pi / 2), a
    plane_phi = 0.0 if cut == "phi=0" else np.pi / 2
    back = a > np.pi                       # the other half of the plane: phi + 180 deg
    return np.where(back, 2 * np.pi - a, a), np.where(back, plane_phi + np.pi, plane_phi)


@dataclass
class FarFieldPattern:
    """
    The far field F_theta, F_phi on a theta-phi grid and on the principal cuts.

    theta (n_theta,), phi (n_phi,): radians; f_theta, f_phi (n_theta, n_phi),
    complex, V. cuts: key of CUTS -> (angles (M,) radians, f_theta, f_phi (M,)).
    radiated_power: W, the integral of U over the sphere (radiated_power:
    Gauss-Legendre in cos theta, exact to ~1e-10, not the display grid).
    """
    frequency: float
    eta: float
    theta: np.ndarray
    phi: np.ndarray
    f_theta: np.ndarray
    f_phi: np.ndarray
    radiated_power: float
    cuts: dict = field(default_factory=dict)

    def intensity(self, component="total"):
        """Radiation intensity U (W/sr) on the grid, of one polarisation component."""
        return polarisation_component(self.f_theta, self.f_phi, component) / (2 * self.eta)

    def cut_intensity(self, cut, component="total"):
        """(angles, U) on a principal cut."""
        angles, f_theta, f_phi = self.cuts[cut]
        return angles, polarisation_component(f_theta, f_phi, component) / (2 * self.eta)

    def directivity(self, component="total"):
        """D = 4 pi U / P_rad on the grid (linear)."""
        return 4 * np.pi * self.intensity(component) / self.radiated_power

    def max_directivity(self):
        """(D_max linear, theta, phi in radians) of the total field on the grid."""
        d = self.directivity()
        i, j = np.unravel_index(int(np.argmax(d)), d.shape)
        theta = float(self.theta[i])
        phi = float(self.phi[j]) if np.sin(theta) > 1e-9 else 0.0   # at a pole: any phi
        return float(d[i, j]), theta, phi

    def save(self, filename):
        arrays = {"frequency": self.frequency, "eta": self.eta, "theta": self.theta,
                  "phi": self.phi, "f_theta": self.f_theta, "f_phi": self.f_phi,
                  "radiated_power": self.radiated_power, "cuts": np.array(list(self.cuts))}
        for key, (angles, f_theta, f_phi) in self.cuts.items():
            arrays[f"cut:{key}:angles"] = angles
            arrays[f"cut:{key}:f_theta"] = f_theta
            arrays[f"cut:{key}:f_phi"] = f_phi
        np.savez(filename, **arrays)

    @classmethod
    def load(cls, filename):
        with np.load(filename, allow_pickle=False) as data:
            cuts = {str(key): (data[f"cut:{key}:angles"], data[f"cut:{key}:f_theta"],
                               data[f"cut:{key}:f_phi"]) for key in data["cuts"]}
            return cls(frequency=float(data["frequency"]), eta=float(data["eta"]),
                       theta=data["theta"], phi=data["phi"], f_theta=data["f_theta"],
                       f_phi=data["f_phi"], radiated_power=float(data["radiated_power"]),
                       cuts=cuts)


def far_field_from_dipoles(frequency, k, eta, dipole_moment, dipole_center, *,
                           theta_step_deg=2.0, phi_step_deg=2.0, cut_step_deg=0.5):
    """The FarFieldPattern of a set of dipoles (see far_field_pattern)."""
    theta, phi = pattern_grid(theta_step_deg, phi_step_deg)
    tt, pp = np.meshgrid(theta, phi, indexing="ij")
    f_theta, f_phi = far_field_components(tt, pp, k, eta, dipole_moment, dipole_center)
    # P_rad on its own rule (Gauss-Legendre in cos theta), not on the display grid.
    power = radiated_power(k, eta, dipole_moment, dipole_center)
    angles = np.arange(int(round(360.0 / cut_step_deg)) + 1) * np.deg2rad(cut_step_deg)
    cuts = {}
    for cut in CUTS:
        cut_theta, cut_phi = cut_angles(cut, angles)
        cuts[cut] = (angles, *far_field_components(cut_theta, cut_phi, k, eta,
                                                   dipole_moment, dipole_center))
    return FarFieldPattern(frequency=float(frequency), eta=float(eta), theta=theta, phi=phi,
                           f_theta=f_theta, f_phi=f_phi, radiated_power=power, cuts=cuts)


def far_field_pattern(path, *, theta_step_deg=2.0, phi_step_deg=2.0, cut_step_deg=0.5,
                      quadrature_order=DEFAULT_QUADRATURE_ORDER):
    """
    The far field of a solved radiation problem, from its files.

    path: the namespace of setup_save_file_paths (path.mat_mesh2 and
    path.mat_current are read). Grid steps in degrees: the grid of the
    pattern shown (2 deg) and of the cuts (0.5 deg); P_rad has its own rule
    (radiated_power, Gauss-Legendre in cos theta), exact to ~1e-10.
    quadrature_order: degree of the Dunavant rule on every triangle (the
    radiation integral of the RWG currents, compute_quadrature_dipoles); None
    for the dipole model of efield1-3 (one dipole per edge, which
    overestimates P_rad by O((k d)^2): kept for comparison).
    """
    from harmolab.rwg.rwg2 import DataManager_rwg2
    from harmolab.rwg.rwg4 import DataManager_rwg4
    from harmolab.utils.fields.dipole_parameters import (compute_dipole_center_moment,
                                                          compute_quadrature_dipoles)

    points, triangles, edges, rho = DataManager_rwg2.load_data(path.mat_mesh2)
    frequency, omega, _, _, light_speed_c, eta, _, current, *_ = DataManager_rwg4.load_data(
        path.mat_current, radiation=True)
    if quadrature_order is None:
        center, moment = compute_dipole_center_moment(triangles, edges, current)
    else:
        center, moment = compute_quadrature_dipoles(points, triangles, edges, rho, current,
                                                    order=quadrature_order)
    k = float(omega / light_speed_c)
    return far_field_from_dipoles(float(frequency), k, float(eta), moment, center,
                                  theta_step_deg=theta_step_deg, phi_step_deg=phi_step_deg,
                                  cut_step_deg=cut_step_deg)
