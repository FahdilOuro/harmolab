"""
The enhanced gap in every case (harmolab/utils/ports/enhanced_gap.py): the gap
is the slab of width W along any direction, across the whole conductor
connected to the feed point.

- W -> 0 on a line of mesh edges gives the delta gap on that cut (port_from_cut);
- the whole width of a conductor wider than W is fed, wherever the feed
  point is across it;
- any direction, and the same weights for a rotated antenna;
- another conductor crossing the slab is not fed (parallel strips), and a
  ground plane perpendicular to the axis neither gets a weight nor connects
  the feed to a shorting pin;
- a feed point off the conductor, or an axis along which no current can
  cross the gap, is refused with a message.
"""

import warnings
from types import SimpleNamespace

import numpy as np
import pytest

from harmolab.optim.geometries.planar import parallel_strips, strip_dipole
from harmolab.rwg.rwg1 import Points, Triangles, filter_complexes_jonctions
from harmolab.rwg.rwg2 import Vecteurs_Rho
from harmolab.utils.ports import (
    EnhancedGap, GapSourceError, PortDefinitionError, enhanced_gap_port,
)

pytestmark = pytest.mark.filterwarnings("error::UserWarning")   # no GapSourceWarning any more


def build(p, t):
    """Mesh (as tensor_grid_mesh builds it) from points (3, N) and triangles (3, M)."""
    points = Points(np.asarray(p, dtype=float))
    triangles = Triangles(np.vstack([t, np.ones((1, t.shape[1]), dtype=int)]))
    triangles.calculate_triangles_area_and_center(points)
    edges = triangles.get_edges()
    edges.compute_edges_length(points)
    filter_complexes_jonctions(points, triangles, edges)
    rho = Vecteurs_Rho()
    rho.calculate_vecteurs_rho(points, triangles, edges)
    return SimpleNamespace(points=points, triangles=triangles, edges=edges, vecteurs_rho=rho,
                           n_edges=int(edges.total_number_of_edges))


def grid(u, v, origin, du, dv):
    """The (u x v) grid on the plane origin + u du + v dv: points (3, N), triangles (3, M)."""
    U, V = np.meshgrid(u, v, indexing="ij")
    pts = (np.asarray(origin, float)[:, None] + np.outer(du, U.ravel()) + np.outer(dv, V.ravel()))
    idx = np.arange(len(u) * len(v)).reshape(len(u), len(v))
    tri = []
    for i in range(len(u) - 1):
        for j in range(len(v) - 1):
            a, b, c, d = idx[i, j], idx[i + 1, j], idx[i + 1, j + 1], idx[i, j + 1]
            tri += [(a, b, c), (a, c, d)]
    return pts, np.array(tri, dtype=int).T


def merge(*parts):
    """One mesh from several grids; vertices at the same place are merged."""
    points, tris, offset = [], [], 0
    for p, t in parts:
        points.append(p.T)
        tris.append(t + offset)
        offset += p.shape[1]
    allp, allt = np.vstack(points), np.hstack(tris)
    _, first, inverse = np.unique(np.round(allp, 12), axis=0, return_index=True,
                                  return_inverse=True)
    return build(allp[first].T, inverse.reshape(-1)[allt])


def weights(mesh, feed, axis, width, name="feed"):
    port = enhanced_gap_port(mesh.points, mesh.triangles, mesh.edges, mesh.vecteurs_rho, feed,
                             axis, width, name)
    return port.incidence_vector(mesh.edges), port


def edge_middles(mesh):
    """(N_edges, 3): middle of each RWG edge (between the centroids of T+ and T-)."""
    c = mesh.triangles.triangles_center
    return 0.5 * (c[:, mesh.triangles.triangles_plus] + c[:, mesh.triangles.triangles_minus]).T


@pytest.fixture(scope="module")
def wide():
    """1 m x 60 mm strip along x, 20 x 3 cells, feed cut x = 0 (as wide_strip.msh)."""
    return strip_dipole(1.0, 0.06, 20, 3)


# ---------------------------------------------------------------- the delta gap as a limit

def test_a_short_gap_is_the_delta_gap_on_the_cut(wide):
    """W -> 0 on the line of edges x = 0: the weights tend to the edge lengths
    with the signs of the delta gap (port_from_cut), to O(W / cell)."""
    b, _ = weights(wide, (0.0, 0.0, 0.0), "x", 1e-7)
    a = wide.port("feed").incidence_vector(wide.edges)
    np.testing.assert_allclose(b, a, atol=1e-5 * np.max(np.abs(a)))


# ---------------------------------------------------------------- the whole cross-section

def test_the_feed_point_may_be_anywhere_across_the_conductor(wide):
    """The gap is the same wherever the feed point is across the 60 mm width."""
    centred, _ = weights(wide, (0.0, 0.0, 0.0), "x", 0.01)
    for y in (-0.03, 0.012, 0.025):
        off, _ = weights(wide, (0.0, y, 0.0), "x", 0.01)
        np.testing.assert_array_equal(off, centred)


def test_every_cell_across_the_width_is_fed(wide):
    b, port = weights(wide, (0.0, 0.0, 0.0), "x", 0.01)
    on_cut = np.abs(edge_middles(wide)[:, 0]) < 1e-12           # the edges of the line x = 0
    assert np.count_nonzero(b[on_cut]) == 3
    np.testing.assert_allclose(b[on_cut], b[on_cut][0], rtol=1e-12)


# ---------------------------------------------------------------- any direction

def rotation(axis, angle):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


@pytest.mark.parametrize("gap", [0.01, 0.06])
def test_a_rotated_antenna_gets_the_same_weights(wide, gap):
    """The strip turned by 37 degrees about (1, 2, 3) and moved: the gap along
    the turned axis feeds the same functions with the same weights."""
    R = rotation((1.0, 2.0, 3.0), np.radians(37.0))
    shift = np.array([0.3, -0.2, 0.5])
    p = R @ wide.points.points + shift[:, None]
    turned = build(p, np.asarray(wide.triangles.triangles)[:3])
    ref, _ = weights(wide, (0.0, 0.01, 0.0), "x", gap)
    b, port = weights(turned, R @ np.array([0.0, 0.01, 0.0]) + shift, R @ np.array([1.0, 0, 0]), gap)
    np.testing.assert_allclose(b, ref, atol=1e-12 * np.max(np.abs(ref)))
    np.testing.assert_allclose(port.direction, R[:, 0])


def test_the_spec_takes_a_vector_axis():
    spec = EnhancedGap("feed", (0.0, 0.0, 0.0), (2.0, 0.0, 0.0), 0.01)
    assert spec.axis == (1.0, 0.0, 0.0)
    hash(spec)                                         # still a frozen, hashable spec
    np.testing.assert_allclose(spec.direction, [1.0, 0.0, 0.0])
    with pytest.raises(PortDefinitionError, match="axis"):
        EnhancedGap("feed", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.01)
    with pytest.raises(PortDefinitionError, match="axis"):
        EnhancedGap("feed", (0.0, 0.0, 0.0), "w", 0.01)


# ---------------------------------------------------------------- only the conductor at the feed

def test_a_parallel_strip_in_the_gap_is_not_fed():
    """Two strips 60 mm apart: a gap of 0.5 m (its slab crosses both) on the
    first one feeds only the first one."""
    m = parallel_strips(1.0, 0.02, 0.06, 20, 2)
    b, _ = weights(m, (0.0, -0.03, 0.0), "x", 0.5)
    middles = edge_middles(m)
    assert np.all(middles[np.flatnonzero(b), 1] < 0)             # the strip at y = -0.03
    assert np.count_nonzero(b) > 0


@pytest.fixture(scope="module")
def ifa_base():
    """A 200 x 100 mm ground plane (z = 0) with two 20 mm wide vertical strips
    in the plane y = 0, 100 mm high: the feed at x = -50 mm, a shorting pin at
    x = +50 mm."""
    xs = np.array([-0.1, -0.08, -0.06, -0.05, -0.04, -0.02, 0.0, 0.02, 0.04, 0.05, 0.06, 0.08, 0.1])
    ys = np.linspace(-0.05, 0.05, 5)
    zs = np.linspace(0.0, 0.1, 11)
    ground = grid(xs, ys, (0, 0, 0), (1, 0, 0), (0, 1, 0))
    feed = grid(np.array([-0.06, -0.05, -0.04]), zs, (0, 0, 0), (1, 0, 0), (0, 0, 1))
    pin = grid(np.array([0.04, 0.05, 0.06]), zs, (0, 0, 0), (1, 0, 0), (0, 0, 1))
    return merge(ground, feed, pin)


@pytest.mark.parametrize("z", [0.0, 0.004])
def test_the_ground_plane_does_not_connect_the_feed_to_the_pin(ifa_base, z):
    """Fed along z at the base of the feed strip: the ground plane is in the
    gap but perpendicular to it (no weight), and the pin, connected to the feed
    only through it, is not fed."""
    b, _ = weights(ifa_base, (-0.05, 0.0, z), "z", 0.01)
    fed = edge_middles(ifa_base)[np.flatnonzero(b)]
    assert len(fed) > 0
    assert np.all(np.abs(fed[:, 0] + 0.05) <= 0.01 + 1e-12)      # on the feed strip
    assert np.all(fed[:, 2] > 0)                                 # not on the ground plane


# ---------------------------------------------------------------- refusals

def test_a_feed_point_off_the_conductor_is_refused(wide):
    with pytest.raises(PortDefinitionError, match="from the conductor"):
        weights(wide, (0.0, 0.0, 0.02), "x", 0.01)
    # Within half the gap width of it: the same gap as on the conductor.
    near, _ = weights(wide, (0.0, 0.0, 0.004), "x", 0.01)
    on, _ = weights(wide, (0.0, 0.0, 0.0), "x", 0.01)
    np.testing.assert_array_equal(near, on)


def test_an_axis_across_the_conductor_is_refused(wide):
    """The strip lies in z = 0: no current crosses a gap along z."""
    with pytest.raises(GapSourceError, match="no RWG edge found within the gap"):
        weights(wide, (0.0, 0.0, 0.0), "z", 0.01)


def test_no_triangle_in_the_gap(wide):
    with pytest.raises(GapSourceError, match="no RWG edge found within the gap"):
        weights(wide, (2.0, 0.0, 0.0), "x", 0.01)


def test_no_warning_is_emitted(wide):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        weights(wide, (0.0, 0.0, 0.0), "x", 0.005)


def test_the_region_is_the_gap_across_the_conductor(wide):
    """The polygons of the gap: 10 mm along x, the whole 60 mm width."""
    _, port = weights(wide, (0.0, 0.0, 0.0), "x", 0.01)
    corners = np.vstack(port.region)
    np.testing.assert_allclose([corners[:, 0].min(), corners[:, 0].max()], [-0.005, 0.005])
    np.testing.assert_allclose([corners[:, 1].min(), corners[:, 1].max()], [-0.03, 0.03])
    area = sum(0.5 * np.linalg.norm(np.cross(poly[1:-1] - poly[0], poly[2:] - poly[0]), axis=1).sum()
               for poly in port.region)
    assert area == pytest.approx(0.01 * 0.06, rel=1e-12)
