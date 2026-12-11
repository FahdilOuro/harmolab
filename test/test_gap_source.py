"""
Localisation of the enhanced gap source (harmolab/utils/ports/enhanced_gap.py).

Context
-------
The gap window used to test only the excitation-axis coordinate of each
triangle's centroid against the feed point (eq. 7's 1D step function,
u(z+W/2)-u(z-W/2), correct for a simple wire/strip where nothing else in
the mesh shares that axis coordinate far from the feed). At a junction
between differently-oriented surfaces sharing a feed point -- e.g. a
vertical monopole blade standing on a horizontal ground plate, fed along
the blade's axis -- this spuriously excites any triangle elsewhere in the
mesh that happens to share that one coordinate, regardless of how far away
it is on the other two axes. Confirmed on a real monopole mesh: exciting
along x with gap_width=0.6 m lit up 198 of 296 edges, spanning y from -0.91
to +0.92 m on a plate 2 m wide -- essentially the whole ground plane, not a
localised feed at the monopole's base.

A first fix replaced the 1D test with a cube of side gap_width centred on the
feed point. The gap is now the slab of width gap_width along the axis,
limited to the conductor connected to the feed point through it: geometry
that is not connected to the feed point is never fed, however wide the gap.
These tests use small hand-made meshes: one tiny triangle around each
requested centroid, not connected to each other (test_gap_source_robust.py
uses real connected meshes).
"""

from types import SimpleNamespace

import numpy as np
import pytest

from harmolab.utils.ports import GapSourceError, enhanced_gap_port, incidence_matrix

TINY = 1e-4   # half-size of the hand-made triangles (m), << every gap here


def _make_mesh(tri_centers, edge_pairs, rho_plus, rho_minus, edge_lengths=None):
    """
    tri_centers : (3, N_tri) triangle centroids; a triangle of size ~TINY is
                  built around each, in a plane z = const
    edge_pairs  : list of (T_plus, T_minus) triangle-index pairs, one per RWG edge
    rho_plus/rho_minus : (3, N_edges)
    Returns (points, triangles, edges, vecteurs_rho).
    """
    centers = np.asarray(tri_centers, dtype=float)
    n_tri = centers.shape[1]
    offsets = np.array([[-TINY, -TINY, 0.0], [TINY, -TINY, 0.0], [0.0, 2 * TINY, 0.0]])  # centroid 0
    vertices = (centers.T[:, None, :] + offsets[None, :, :]).reshape(-1, 3)          # (3 N_tri, 3)
    tri_idx = np.arange(3 * n_tri).reshape(n_tri, 3).T                               # (3, N_tri)

    n_edges = len(edge_pairs)
    triangles = SimpleNamespace(
        triangles=tri_idx,
        triangles_area=np.full(n_tri, 3 * TINY ** 2),
        triangles_plus=np.array([p for p, _ in edge_pairs]),
        triangles_minus=np.array([m for _, m in edge_pairs]),
        triangles_center=centers,
    )
    edges = SimpleNamespace(
        total_number_of_edges=n_edges,
        edges_length=np.ones(n_edges) if edge_lengths is None else np.asarray(edge_lengths, dtype=float),
    )
    vecteurs_rho = SimpleNamespace(
        vecteur_rho_plus=np.asarray(rho_plus, dtype=float),
        vecteur_rho_minus=np.asarray(rho_minus, dtype=float),
    )
    return vertices.T, triangles, edges, vecteurs_rho


# ---------------------------------------------------------------------------
# Core fix: a junction where a far-away triangle shares the excitation-axis
# coordinate with the feed point, but is nowhere near it in the other axes.
# ---------------------------------------------------------------------------

def test_excludes_far_geometry_sharing_only_the_excitation_axis_coordinate():
    """
    Mimics a monopole-on-ground-plane fed along x: a "near" edge sits right
    at the feed point, a "far" edge sits at the same x but y=5 m away
    (e.g. the far side of a wide ground plate). Only the near edge should be
    excited.
    """
    # T0,T1 near the feed point (0,0,0); T2,T3 far away in y but same x.
    tri_centers = np.array([
        [0.0,  0.05, 0.0,  0.05],   # x
        [0.0,  0.0,  5.0,  5.0 ],   # y
        [0.0,  0.0,  0.0,  0.0 ],   # z
    ])
    edge_pairs = [(0, 1), (2, 3)]   # edge 0 = near, edge 1 = far
    rho_plus  = np.array([[1.0, 1.0], [0.0, 0.0], [0.0, 0.0]])
    rho_minus = np.array([[1.0, 1.0], [0.0, 0.0], [0.0, 0.0]])
    mesh = _make_mesh(tri_centers, edge_pairs, rho_plus, rho_minus)

    port = enhanced_gap_port(*mesh, feed_point=(0.0, 0.0, 0.0), axis='x', gap_width=1.0, name="feed")
    b = port.incidence_vector(mesh[2])

    assert set(port.edge_indices.tolist()) == {0}, \
        "the far edge (same x, y=5m away) must not be excited"
    assert b[0] != 0.0
    assert b[1] == 0.0, "far edge must receive zero excitation voltage"


def test_excludes_far_geometry_even_when_the_gap_spans_it():
    """The far triangles are not connected to the feed point: a gap 12 m wide
    (it reaches them) still does not feed them (the former cube did)."""
    tri_centers = np.array([
        [0.0,  0.05, 0.0,  0.05],
        [0.0,  0.0,  5.0,  5.0 ],
        [0.0,  0.0,  0.0,  0.0 ],
    ])
    edge_pairs = [(0, 1), (2, 3)]
    rho_plus  = np.array([[1.0, 1.0], [0.0, 0.0], [0.0, 0.0]])
    rho_minus = np.array([[1.0, 1.0], [0.0, 0.0], [0.0, 0.0]])
    mesh = _make_mesh(tri_centers, edge_pairs, rho_plus, rho_minus)

    port = enhanced_gap_port(*mesh, feed_point=(0.0, 0.0, 0.0), axis='x', gap_width=12.0,
                             name="feed")   # half-width 6 m > 5 m

    assert set(port.edge_indices.tolist()) == {0}
    assert port.incidence_vector(mesh[2])[1] == 0.0


# ---------------------------------------------------------------------------
# No edge in the gap, several ports
# ---------------------------------------------------------------------------

def test_raises_when_no_edge_in_gap():
    """A port that feeds nothing must fail loudly, not silently solve with
    a zero excitation for that port (see workflow.md, "fail fast on empty
    gap")."""
    tri_centers = np.array([[10.0], [10.0], [10.0]])
    edge_pairs = [(0, 0)]
    rho_plus  = np.ones((3, 1))
    rho_minus = np.ones((3, 1))
    mesh = _make_mesh(tri_centers, edge_pairs, rho_plus, rho_minus)

    with pytest.raises(GapSourceError, match="no RWG edge found within the gap"):
        enhanced_gap_port(*mesh, feed_point=(0.0, 0.0, 0.0), axis='x', gap_width=0.1, name="feed")


def test_multi_port_independent_localisation():
    """Two ports at different locations must each excite only their own
    local edge, not each other's."""
    tri_centers = np.array([
        [0.0, 0.0, 5.0, 5.0],
        [0.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, 0.0],
    ])
    edge_pairs = [(0, 0), (2, 2)]   # edge0 near port A, edge1 near port B
    rho_plus  = np.array([[1.0, 1.0], [0.0, 0.0], [0.0, 0.0]])
    rho_minus = np.array([[1.0, 1.0], [0.0, 0.0], [0.0, 0.0]])
    mesh = _make_mesh(tri_centers, edge_pairs, rho_plus, rho_minus)

    a = enhanced_gap_port(*mesh, feed_point=(0.0, 0.0, 0.0), axis='x', gap_width=1.0, name="A")
    b = enhanced_gap_port(*mesh, feed_point=(5.0, 0.0, 0.0), axis='x', gap_width=1.0, name="B")
    assert set(a.edge_indices.tolist()) == {0}
    assert set(b.edge_indices.tolist()) == {1}
    B = incidence_matrix([a, b], mesh[2])            # independent: no shared edge
    assert B[0, 0] != 0.0 and B[1, 1] != 0.0
    assert B[1, 0] == 0.0 and B[0, 1] == 0.0
