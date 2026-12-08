"""
efield1-3 on a solved strip: the radiation integral of the RWG currents.

efield1 (fields at a point), efield2 (3-D pattern, P_rad, efficiency) and
efield3 (polar cuts) all use the current elements at the Dunavant points of
every triangle (compute_quadrature_dipoles). These tests check them against
far_field.py, which takes the same elements to r -> infinity, and the power
budget P_rad = P_in of a PEC antenna, which the former model (one dipole per
edge) missed by O((k d)^2) and efield2 hid by clipping the efficiency at 100 %.

Every file, the hollow sphere of efield2 included, is written under tmp_path.
"""

import gmsh
import numpy as np
import pytest

from harmolab.efield.far_field import far_field_vectors
from harmolab.rwg.rwg2 import DataManager_rwg2
from harmolab.utils.fields.dipole_parameters import compute_quadrature_dipoles

FREQUENCY = 1.2e9                     # the 200 mm strip is 0.8 lambda long


@pytest.fixture(scope="module")
def solved_strip(tmp_path_factory):
    """A 10 mm x 200 mm strip along y, fed at its centre, solved at 1.2 GHz;
    the working directory is a temporary folder for the whole module."""
    from harmolab.src.radiation_algorithm.radiation_algorithm import radiation_algorithm
    from harmolab.utils.file_path import setup_save_file_paths
    from harmolab.utils.mesh.gmsh_function import generate_and_save_mesh, setup_performance_config
    from harmolab.utils.ports import EnhancedGap

    folder = tmp_path_factory.mktemp("efield")
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(folder)
        path = setup_save_file_paths("strip")
        gmsh.initialize()
        gmsh.model.add("strip")
        setup_performance_config()
        gmsh.model.occ.addRectangle(-5e-3, -100e-3, 0, 10e-3, 200e-3)
        gmsh.model.occ.synchronize()
        generate_and_save_mesh(path, 12e-3)
        gmsh.finalize()
        ports = [EnhancedGap("feed", feed_point=(0, 0, 0), axis="y", gap_width=12e-3)]
        result = radiation_algorithm(path, FREQUENCY, ports, [1.0], show=False)
        yield path, result


def _far_field(path, directions):
    """F (3, M) of the solved currents, and k, eta, P_in."""
    from harmolab.rwg.rwg4 import DataManager_rwg4

    points, triangles, edges, _ = DataManager_rwg2.load_data(path.mat_mesh2)
    _, omega, _, _, c, eta, _, current, *_, feed_powers = DataManager_rwg4.load_data(
        path.mat_current, radiation=True)
    k = float(omega / c)
    center, moment = compute_quadrature_dipoles(points, triangles, edges, current)
    return far_field_vectors(directions, k, float(eta), moment, center), k, float(eta), \
        float(np.real(np.sum(feed_powers)))


def test_point_field_tends_to_the_far_field(solved_strip, capsys):
    """efield1 at 10 km: r e^{jkr} E is the far field F of far_field.py."""
    from harmolab.efield.efield1 import calculate_electric_magnetic_field_at_point

    path, _ = solved_strip
    direction = np.array([0.6, 0.0, 0.8])
    r = 1e4
    e_field, h_field = calculate_electric_magnetic_field_at_point(path, r * direction)
    capsys.readouterr()
    f, k, eta, _ = _far_field(path, direction[:, None])
    np.testing.assert_allclose(r * np.exp(1j * k * r) * e_field, f[:, 0],
                               atol=1e-4 * np.abs(f).max())
    # Plane wave: H = r_hat x E / eta
    np.testing.assert_allclose(h_field, np.cross(direction, e_field) / eta,
                               atol=1e-4 * np.abs(e_field).max() / eta)


def test_sphere_pattern_power_budget_and_cuts(solved_strip, capsys):
    """efield2: P_rad = P_in to the quadrature (no clipping of the efficiency);
    efield3: its cuts are the directivity of the far field."""
    from harmolab.efield.efield2 import (load_gain_power_data,
                                         radiation_intensity_distribution_over_sphere_surface)
    from harmolab.efield.efield3 import antenna_directivity_pattern

    path, result = solved_strip
    radiation_intensity_distribution_over_sphere_surface(path, show=False)
    total_power, gain_linear, _, efficiency = load_gain_power_data(path.mat_gain_power)

    p_in = float(np.real(np.sum([port.power for port in result.ports])))
    assert total_power / p_in == pytest.approx(1.0, abs=1e-5)
    assert efficiency == pytest.approx(total_power / p_in, rel=1e-12)

    angles, polar_yz, polar_xy = antenna_directivity_pattern(path, show=False)
    capsys.readouterr()
    yz = np.vstack([np.zeros_like(angles), np.cos(angles), np.sin(angles)])
    f, _, eta, _ = _far_field(path, yz)
    directivity = 4 * np.pi * np.sum(np.abs(f) ** 2, axis=0) / (2 * eta) / total_power
    # efield3 is at r = 100 m (2 10^3 wavelengths): the finite distance leaves ~2e-4 of D_max.
    np.testing.assert_allclose(10 ** (polar_yz / 10), directivity, rtol=0,
                               atol=1e-3 * directivity.max())
    # The strip is along y: maximum broadside (xy cut, along x), close to a half-wave dipole.
    assert 10 * np.log10(gain_linear) == pytest.approx(polar_xy.max(), abs=0.05)


def test_efficiency_is_not_clipped(capsys):
    """An efficiency above 100 % is reported as is (and flagged), never clipped."""
    from harmolab.efield.efield2 import compute_antenna_efficiency_metrics

    assert compute_antenna_efficiency_metrics(1.02, [1.0], [73.0]) == pytest.approx(1.02)
    assert "WARNING" in capsys.readouterr().out
    assert compute_antenna_efficiency_metrics(0.9, [1.0], [73.0]) == pytest.approx(0.9)
