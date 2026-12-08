"""harmolab/efield/far_field.py: the far-field limit of the dipole model of efield1-3."""

import numpy as np
import pytest

from harmolab.efield.far_field import (
    CUTS, FarFieldPattern, angles_of, cut_directions, far_field_components,
    far_field_from_dipoles, far_field_vectors, integrate_over_sphere, pattern_grid,
    polarisation_component, power_quadrature, radiated_power, spherical_basis,
)
from harmolab.utils.fields.dipole_parameters import compute_e_h_field

ETA = 376.73
K = 2 * np.pi            # wavelength 1 m


@pytest.fixture
def dipoles():
    rng = np.random.default_rng(1)
    center = rng.uniform(-0.1, 0.1, (3, 25))
    moment = rng.normal(size=(3, 25)) + 1j * rng.normal(size=(3, 25))
    return moment, center


def test_limit_of_the_full_dipole_field(dipoles):
    """r e^{jkr} E(r) of efield1's dipole field tends to F(r_hat)."""
    moment, center = dipoles
    distance = 1e5
    directions = spherical_basis(np.array([0.3, 1.2, 2.5]), np.array([0.1, 2.0, -1.4]))[0]
    far = far_field_vectors(directions, K, ETA, moment, center)
    for i in range(directions.shape[1]):
        point = distance * directions[:, i]
        e_field, *_ = compute_e_h_field(point, ETA, 1j * K, moment, center)
        near = distance * np.exp(1j * K * distance) * e_field
        np.testing.assert_allclose(near, far[:, i], rtol=1e-4, atol=1e-4 * np.abs(far).max())


def test_short_dipole_directivity_and_power():
    """A z-directed Hertzian dipole: D = 1.5 sin^2 theta, P = eta k^2 |I l|^2 / (12 pi)."""
    moment = np.array([[0.0], [0.0], [2e-3 + 1e-3j]])
    pattern = far_field_from_dipoles(3e8, K, ETA, moment, np.zeros((3, 1)))
    expected_power = ETA * K ** 2 * np.abs(moment[2, 0]) ** 2 / (12 * np.pi)
    assert pattern.radiated_power == pytest.approx(expected_power, rel=1e-12)
    d_max, theta, _ = pattern.max_directivity()
    assert d_max == pytest.approx(1.5, rel=1e-3) and theta == pytest.approx(np.pi / 2)
    np.testing.assert_allclose(pattern.directivity(), 1.5 * np.sin(pattern.theta[:, None]) ** 2
                               * np.ones_like(pattern.phi), atol=2e-3)
    assert np.abs(pattern.f_phi).max() < 1e-12 * np.abs(pattern.f_theta).max()   # E_theta only


def test_circular_polarisation_on_the_axis():
    """m = x - j y radiates pure RHCP along +z (IEEE, e^{+j omega t})."""
    moment = np.array([[1.0], [-1j], [0.0]])
    f_theta, f_phi = far_field_components(np.array([0.0]), np.array([0.0]), K, ETA,
                                          moment, np.zeros((3, 1)))
    rhcp = polarisation_component(f_theta, f_phi, "rhcp")
    lhcp = polarisation_component(f_theta, f_phi, "lhcp")
    assert lhcp[0] < 1e-12 * rhcp[0]
    total = polarisation_component(f_theta, f_phi)
    assert total[0] == pytest.approx(rhcp[0] + lhcp[0])
    with pytest.raises(ValueError):
        polarisation_component(f_theta, f_phi, "x")


def test_cuts_follow_the_ieee_angles():
    for cut, (u0, u90) in CUTS.items():
        directions = cut_directions(cut, np.deg2rad([0.0, 90.0]))
        np.testing.assert_allclose(directions[:, 0], u0, atol=1e-15)
        np.testing.assert_allclose(directions[:, 1], u90, atol=1e-15)
    theta, phi = angles_of(cut_directions("phi=90", np.deg2rad([30.0])))
    assert np.rad2deg(theta[0]) == pytest.approx(30.0) and np.rad2deg(phi[0]) == pytest.approx(90.0)


def test_cut_components_keep_the_plane_basis_at_the_poles():
    """A y dipole on the yz cut radiates E_theta only, the poles included (the
    theta and phi vectors of the plane, not those of atan2(0, 0) = 0)."""
    moment = np.array([[0.0], [1.0], [0.0]])
    pattern = far_field_from_dipoles(3e8, K, ETA, moment, np.zeros((3, 1)), theta_step_deg=10,
                                     phi_step_deg=10, cut_step_deg=5)
    angles, f_theta, f_phi = pattern.cuts["phi=90"]
    assert np.abs(f_phi).max() < 1e-12 * np.abs(f_theta).max()
    assert angles[0] == 0.0 and np.abs(f_theta[0]) > 0          # the field at the pole: E_theta


def test_maximum_at_a_pole_reports_phi_zero():
    moment = np.array([[1.0], [-1j], [0.0]])                      # broadside along +-z
    pattern = far_field_from_dipoles(3e8, K, ETA, moment, np.zeros((3, 1)), theta_step_deg=10,
                                     phi_step_deg=10, cut_step_deg=5)
    _, theta, phi = pattern.max_directivity()
    assert np.sin(theta) < 1e-9 and phi == 0.0


def test_sphere_integral_of_one_is_four_pi():
    theta, phi = pattern_grid(5.0, 5.0)
    assert integrate_over_sphere(theta, phi, np.ones((theta.size, phi.size))) == \
        pytest.approx(4 * np.pi, rel=2e-3)


def analytic_power(k, eta, moment, center):
    """P_rad of dipoles in closed form: |F|^2 = (k eta / 4 pi)^2 sum_mn
    m_m^* . (I - r r) m_n e^{jk r.(c_n - c_m)}, and
    int (I - r r) e^{jk r.d} dOmega = 4 pi [(j0 - j1/x) I + j2 d d], x = k |d|."""
    from scipy.special import spherical_jn

    total = 0.0
    for m in range(moment.shape[1]):
        for n in range(moment.shape[1]):
            d = center[:, n] - center[:, m]
            x = k * np.linalg.norm(d)
            if x < 1e-12:
                kernel = (2.0 / 3.0) * np.eye(3)
            else:
                unit = d / np.linalg.norm(d)
                kernel = ((spherical_jn(0, x) - spherical_jn(1, x) / x) * np.eye(3)
                          + spherical_jn(2, x) * np.outer(unit, unit))
            total += np.real(moment[:, m].conj() @ kernel @ moment[:, n])
    return 4 * np.pi * total * (k * eta / (4 * np.pi)) ** 2 / (2 * eta)


def test_radiated_power_is_exact_for_any_dipoles(dipoles):
    """Gauss-Legendre in cos theta (power_quadrature): P_rad of 25 dipoles spread
    over 2.5 wavelengths, against the closed form, to 1e-10; the 2 deg trapezoid
    grid of the display is only good to ~1e-4."""
    moment, center = dipoles
    center = 12 * center                                   # k R ~ 15, as a long strip
    expected = analytic_power(K, ETA, moment, center)
    assert radiated_power(K, ETA, moment, center) == pytest.approx(expected, rel=1e-10)
    theta, phi = pattern_grid(2.0, 2.0)
    tt, pp = np.meshgrid(theta, phi, indexing="ij")
    grid = integrate_over_sphere(theta, phi, polarisation_component(
        *far_field_components(tt, pp, K, ETA, moment, center)) / (2 * ETA))
    assert abs(grid / expected - 1) > 1e-6                 # what the old rule left


def test_power_quadrature_weights():
    """4 pi in all; exact for a polynomial of the band (cos^2 theta: 4 pi / 3)."""
    directions, weights = power_quadrature(K, 0.0, excess=3)
    assert weights.sum() == pytest.approx(4 * np.pi, rel=1e-14)
    assert weights @ directions[2] ** 2 == pytest.approx(4 * np.pi / 3, rel=1e-14)
    assert weights @ (directions[0] ** 2 * directions[1] ** 2) == pytest.approx(
        4 * np.pi / 15, rel=1e-13)
    assert np.allclose(np.linalg.norm(directions, axis=0), 1.0)


def test_save_and_load(tmp_path, dipoles):
    moment, center = dipoles
    pattern = far_field_from_dipoles(1e9, K, ETA, moment, center, theta_step_deg=10,
                                     phi_step_deg=10, cut_step_deg=5)
    pattern.save(tmp_path / "ff.npz")
    again = FarFieldPattern.load(tmp_path / "ff.npz")
    assert again.radiated_power == pattern.radiated_power and set(again.cuts) == set(CUTS)
    np.testing.assert_array_equal(again.f_theta, pattern.f_theta)
    np.testing.assert_array_equal(again.cuts["phi=0"][2], pattern.cuts["phi=0"][2])
    angles, intensity = again.cut_intensity("theta=90", "phi")
    assert angles.shape == intensity.shape == (73,)


# ---------------------------------------------------------------- RWG currents

def solved_strip(n_cells=10, length=1.0, width=0.02, frequency=450e6):
    """A strip along x (1.5 lambda at 450 MHz) in lambda/6.7 cells, delta gap at
    x = 0: (mesh, current, k, eta, P_in)."""
    from harmolab.optim.geometries.planar import tensor_grid_mesh
    from harmolab.rwg.rwg3 import calculate_z_matrice
    from harmolab.utils.ports import excitation_vector, port_from_cut

    mesh = tensor_grid_mesh(np.linspace(-length / 2, length / 2, n_cells + 1),
                            np.array([-width / 2, width / 2]))
    omega, _, _, c, eta, z = calculate_z_matrice(mesh.points, mesh.triangles, mesh.edges,
                                                 frequency, use_gpu=False)
    port = port_from_cut(mesh.points, mesh.triangles, mesh.edges, (0.0, -width / 2, 0.0),
                         (0.0, width / 2, 0.0), (1.0, 0.0, 0.0), "feed")
    v = excitation_vector([port], mesh.edges, [1.0])
    current = np.linalg.solve(z, v)
    p_in = 0.5 * float(np.real(np.vdot(v, current)))
    return mesh, current, float(omega / c), float(eta), p_in


@pytest.fixture(scope="module")
def strip_solution():
    return solved_strip()


def test_quadrature_dipoles_carry_the_moments_of_the_basis_functions(strip_solution):
    """J is linear on each triangle: any rule integrates it exactly, so the
    moments on the two triangles of edge n add up to l_n I_n (c_n- - c_n+),
    the integral of I_n f_n (which also checks the free vertices)."""
    from harmolab.utils.fields.dipole_parameters import compute_quadrature_dipoles

    mesh, current, *_ = strip_solution
    tri = mesh.triangles
    center = tri.triangles_center
    n_tri = center.shape[1]
    edge_moment = mesh.edges.edges_length * current * (center[:, tri.triangles_minus]
                                                       - center[:, tri.triangles_plus])
    for order in (1, 3, 5, 7):
        nodes, moment = compute_quadrature_dipoles(mesh.points, tri, mesh.edges, current,
                                                   order=order)
        assert nodes.shape == moment.shape
        np.testing.assert_allclose(moment.sum(axis=1), edge_moment.sum(axis=1),
                                   atol=1e-12 * np.abs(edge_moment).sum())
        # Edge by edge: one current at a time, the moments of T+ and T- only.
        for n in (0, len(current) // 2, len(current) - 1):
            unit = np.zeros_like(current)
            unit[n] = current[n]
            _, moment = compute_quadrature_dipoles(mesh.points, tri, mesh.edges, unit, order=order)
            per_triangle = moment.reshape(3, n_tri, -1).sum(axis=2)
            np.testing.assert_allclose(per_triangle.sum(axis=1), edge_moment[:, n],
                                       atol=1e-12 * np.abs(edge_moment[:, n]).sum())
            assert np.count_nonzero(np.abs(per_triangle).sum(axis=0)) == 2
    nodes, _ = compute_quadrature_dipoles(mesh.points, tri, mesh.edges, current, order=1)
    np.testing.assert_allclose(nodes, center, atol=1e-15)


def test_radiated_power_equals_the_input_power(strip_solution):
    """A PEC strip in lambda/6.7 cells: the radiation integral of the RWG
    currents gives P_rad = P_in (to the Dunavant rule, ~1e-6). One dipole per
    edge, as in Makarov's code, gave 3.5 % too much here."""
    from harmolab.utils.fields.dipole_parameters import compute_quadrature_dipoles

    mesh, current, k, eta, p_in = strip_solution
    nodes, moment = compute_quadrature_dipoles(mesh.points, mesh.triangles, mesh.edges, current)
    exact = far_field_from_dipoles(450e6, k, eta, moment, nodes, cut_step_deg=5)
    assert exact.radiated_power / p_in == pytest.approx(1.0, abs=1e-5)


def test_pattern_converges_with_the_order(strip_solution):
    """The default degree (5) is within 1e-6 of U_max of degree 11."""
    from harmolab.utils.fields.dipole_parameters import compute_quadrature_dipoles

    mesh, current, k, eta, _ = strip_solution
    directions = spherical_basis(*np.meshgrid(np.radians(np.arange(0, 181, 5)),
                                              np.radians(np.arange(0, 360, 5)),
                                              indexing="ij"))[0].reshape(3, -1)

    def intensity(order):
        nodes, moment = compute_quadrature_dipoles(mesh.points, mesh.triangles, mesh.edges,
                                                   current, order=order)
        return np.sum(np.abs(far_field_vectors(directions, k, eta, moment, nodes)) ** 2, axis=0)

    reference = intensity(11)
    assert np.abs(intensity(5) - reference).max() < 1e-6 * reference.max()
    assert np.abs(intensity(1) - reference).max() > 1e-3 * reference.max()   # one point: not enough
