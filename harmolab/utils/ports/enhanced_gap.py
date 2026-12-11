"""
Enhanced gap source (Ding et al., 2013, eq. 7): a uniform field V/W along a
direction e_hat in a gap of width W (its length along e_hat) across the
conductor at the feed point, feeding every RWG function that has a triangle,
or part of one, in the gap.

enhanced_gap_port(...) -> EnhancedGapPort gives the port as a real vector b_p
on the RWG edges, like the delta-gap Port (core.py): V = b_p v_p and the port
current i_p = b_p^T I. Eq. (7) is linear in the gap voltage, which is why one
vector describes the port. The high-level solvers take the specification
EnhancedGap (specs.py), resolved with this function once the mesh exists.

The gap: a slab across the conductor connected to the feed point
----------------------------------------------------------------
The gap is the region between two terminals: the incident field
E = (v / W) e_hat fills the slab |(r - r_0) . e_hat| <= W/2, so every path
along e_hat across the gap sees the voltage v, at every point of the
conductor's width (the two sides of a gap are equipotential). Across e_hat
the slab is limited by the conductor itself: the triangles fed are those with
a part in the slab that are connected to the feed point through the slab
(two triangles sharing an edge that meets the slab). Hence

- the whole cross-section of the conductor at the feed is fed, whatever its
  width and its shape (strip, wide plate, bow-tie, tube), with the same voltage
  across it; W is only the length of the gap;
- the feed point has to be on the conductor (within W/2 of it), not centred
  across it;
- e_hat is any direction ('x', 'y', 'z' or a 3-vector);
- another conductor crossing the slab (a second strip, the other arm of a
  folded antenna, a shorting pin) is not fed: it is not connected to the feed
  point through the slab.

Surfaces perpendicular to e_hat (a ground plane under a monopole fed along
its axis) carry no current across the gap (rho . e_hat = 0 on them): they are
left out, so they neither get a weight nor connect the feed to other
conductors through the slab (the shorting pin of an IFA fed at the ground
plane stays unfed).

Until 2026-12 the gap was a cube of side W centred on the feed point, on the
axes x, y, z only: the same W was the length of the gap and the part of the
conductor's width that was fed, so a conductor wider than W was fed only in
part (GapSourceWarning, wrong input impedance), the feed point had to be
centred across the conductor, and any other surface inside the cube was fed.
For a conductor narrower than W, centred on the feed point and alone in the
cube, the two regions are the same and so are the results.

Partial triangles (exact integration)
-------------------------------------
E^i = (V/W) e_hat inside the gap, so eq. (7) is
    V_m = (V/W) e_hat . integral over (T_m^+- inside the gap) of f_m dS.
f_m is linear on each triangle, so the integral over the clipped part of a
triangle (area A_c, centroid r_cc) is exact with one point:
    integral = (l_m / 2A) A_c (r_cc - v^+)      on T^+,
               (l_m / 2A) A_c (v^- - r_cc)      on T^-.
For a triangle entirely inside, A_c = A and r_cc is its centroid: the
centroid rule of the paper. The two differ only on triangles cut by the
planes of the gap. The centroid rule fed such a triangle wholly or not at all
depending on where its centroid fell, so the applied voltage jumped from one
mesh to the next: on a gmsh dipole whose gap edges were not mesh lines, the
input resistance ranged from 63 to 182 Ohm instead of 72 Ohm (documentation,
user guide "Choosing the mesh size").

When W tends to 0 on a line of mesh edges, the weights tend to the edge
lengths l_m: the delta gap on that cut (delta_gap.port_from_cut).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from harmolab.utils.ports.core import PortDefinitionError

_AXES = {'x': 0, 'y': 1, 'z': 2}

# A triangle whose unit normal n has |n . e_hat| above this is perpendicular to
# the gap direction (within 0.8 degree): no current crosses the gap on it.
_PERPENDICULAR = 0.9999
# Weights below this fraction of the largest one are rounding noise (dropped).
_ZERO_WEIGHT = 1e-12


class GapSourceError(PortDefinitionError):
    """Raised when a gap-source excitation finds no RWG edge to feed.

    A PortDefinitionError (hence a ValueError): one exception type covers every
    port model.
    """


class GapSourceWarning(UserWarning):
    """Kept for compatibility: it was emitted when the conductor crossed the cube
    of the former gap outside it. The gap now takes the whole cross-section of
    the conductor, so it is no longer emitted."""


def axis_direction(axis, name="feed") -> np.ndarray:
    """The unit vector of `axis`: 'x', 'y', 'z' or a non-zero 3-vector."""
    if isinstance(axis, str):
        if axis not in _AXES:
            raise PortDefinitionError(
                f"Port '{name}': axis must be 'x', 'y', 'z' or a 3-vector, got {axis!r}.")
        e = np.zeros(3)
        e[_AXES[axis]] = 1.0
        return e
    try:
        v = np.asarray(axis, dtype=float).reshape(-1)
    except (TypeError, ValueError):
        raise PortDefinitionError(
            f"Port '{name}': axis must be 'x', 'y', 'z' or a 3-vector, got {axis!r}.") from None
    norm = float(np.linalg.norm(v)) if v.shape == (3,) else 0.0
    if v.shape != (3,) or not np.isfinite(norm) or norm == 0.0:
        raise PortDefinitionError(
            f"Port '{name}': axis must be 'x', 'y', 'z' or a non-zero finite 3-vector, got {axis!r}.")
    return v / norm


def _clip_polygon_to_slab(polygon, normal, lower, upper):
    """
    Sutherland-Hodgman clipping of a planar polygon (list of (3,) points) by the
    slab lower <= r . normal <= upper. Returns the clipped polygon (possibly empty).
    """
    poly = list(polygon)
    for bound, keep_above in ((lower, True), (upper, False)):
        if not poly:
            return poly
        out = []
        n = len(poly)
        for k in range(n):
            a, b = poly[k], poly[(k + 1) % n]
            da = (a @ normal - bound) if keep_above else (bound - a @ normal)
            db = (b @ normal - bound) if keep_above else (bound - b @ normal)
            if da >= 0:
                out.append(a)
            if (da >= 0) != (db >= 0):
                t = da / (da - db)
                out.append(a + t * (b - a))
        poly = out
    return poly


def _polygon_area_centroid(polygon):
    """Area and centroid of a planar polygon in 3D (fan triangulation from its first vertex)."""
    if len(polygon) < 3:
        return 0.0, None
    p0 = polygon[0]
    area = 0.0
    moment = np.zeros(3)
    for k in range(1, len(polygon) - 1):
        a = 0.5 * np.linalg.norm(np.cross(polygon[k] - p0, polygon[k + 1] - p0))
        area += a
        moment += a * (p0 + polygon[k] + polygon[k + 1]) / 3.0
    if area <= 0.0:
        return 0.0, None
    return area, moment / area


def _slab_fractions(tri_vertices, tri_area, centroids, e_hat, lower, upper):
    """
    For every triangle: the fraction of its area in the slab
    lower <= r . e_hat <= upper, and the centroid of that part (the triangle
    centroid when it is entirely inside). Only triangles that cross a plane of
    the slab are clipped.

    tri_vertices : (N_tri, 3, 3) vertex coordinates, [triangle, vertex, xyz]
    """
    s = tri_vertices @ e_hat                                   # (N_tri, 3)
    smin, smax = s.min(axis=1), s.max(axis=1)
    fraction = np.zeros(tri_vertices.shape[0])
    part_centroid = centroids.T.copy()                         # (N_tri, 3)
    inside = (smin >= lower) & (smax <= upper)
    fraction[inside] = 1.0
    crossing = (smax > lower) & (smin < upper) & ~inside
    for t in np.flatnonzero(crossing):
        area, centroid = _polygon_area_centroid(
            _clip_polygon_to_slab([tri_vertices[t, k] for k in range(3)], e_hat, lower, upper))
        if area > 0.0:
            fraction[t] = min(area / tri_area[t], 1.0)
            part_centroid[t] = centroid
    return fraction, part_centroid


def _point_triangle_distance(p, a, b, c):
    """Distance from the point p to the triangle (a, b, c) (closest point by
    Voronoi regions, Ericson, Real-Time Collision Detection, 5.1.5)."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = ab @ ap, ac @ ap
    if d1 <= 0 and d2 <= 0:
        return float(np.linalg.norm(ap))
    bp = p - b
    d3, d4 = ab @ bp, ac @ bp
    if d3 >= 0 and d4 <= d3:
        return float(np.linalg.norm(bp))
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        return float(np.linalg.norm(p - (a + d1 / (d1 - d3) * ab)))
    cp = p - c
    d5, d6 = ab @ cp, ac @ cp
    if d6 >= 0 and d5 <= d6:
        return float(np.linalg.norm(cp))
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        return float(np.linalg.norm(p - (a + d2 / (d2 - d6) * ac)))
    va = d3 * d6 - d5 * d4
    if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        return float(np.linalg.norm(p - (b + w * (c - b))))
    denom = 1.0 / (va + vb + vc)
    return float(np.linalg.norm(p - (a + ab * (vb * denom) + ac * (vc * denom))))


def _connected_through_slab(candidates, tri_index, tri_vertices, e_hat, lower, upper, seed):
    """The candidate triangles reached from `seed` through edges that meet the
    slab (two triangles sharing two vertices)."""
    owners: dict[tuple[int, int], list[int]] = {}
    sides: dict[int, list[tuple[int, int]]] = {}
    for t in candidates:
        v = tri_index[t]
        crossing_sides = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            key = (int(min(v[i], v[j])), int(max(v[i], v[j])))
            owners.setdefault(key, []).append(t)
            si, sj = tri_vertices[t, i] @ e_hat, tri_vertices[t, j] @ e_hat
            if max(si, sj) > lower and min(si, sj) < upper:   # this side meets the slab
                crossing_sides.append(key)
        sides[t] = crossing_sides
    reached = {seed}
    queue = deque([seed])
    while queue:
        t = queue.popleft()
        for key in sides[t]:
            for u in owners[key]:
                if u not in reached:
                    reached.add(u)
                    queue.append(u)
    return reached


def _triangle_vertices(points, triangles):
    """(num_triangles, 3 vertices, 3 xyz) vertex coordinates and the triangle areas."""
    pts = np.asarray(points.points if hasattr(points, "points") else points, dtype=float)
    tri_idx = np.asarray(triangles.triangles)[:3].astype(int)          # (3, num_triangles)
    tri_vertices = np.transpose(pts[:, tri_idx], (2, 1, 0))            # (num_triangles, 3 vertices, 3 xyz)
    tri_area = np.asarray(triangles.triangles_area, dtype=float)
    return tri_vertices, tri_area


def _gap_triangles(name, feed_pt, e_hat, gap_width, triangles, tri_vertices, tri_area):
    """
    (fraction, part_centroid, (lower, upper)) of every triangle in the gap of
    port `name`: fraction = 0 outside the gap and on the triangles not
    connected to the feed point through it (see the module docstring).
    """
    centre = float(feed_pt @ e_hat)
    lower, upper = centre - gap_width / 2.0, centre + gap_width / 2.0
    fraction, part_centroid = _slab_fractions(tri_vertices, tri_area, triangles.triangles_center,
                                              e_hat, lower, upper)
    normals = np.cross(tri_vertices[:, 1] - tri_vertices[:, 0], tri_vertices[:, 2] - tri_vertices[:, 0])
    norm = np.linalg.norm(normals, axis=1)
    cosine = np.abs(normals @ e_hat) / np.where(norm > 0, norm, 1.0)
    candidates = np.flatnonzero((fraction > 0) & (cosine < _PERPENDICULAR))
    if candidates.size == 0:
        raise GapSourceError(_no_edge_message(name, feed_pt, e_hat, gap_width))

    # The conductor to feed: the one nearest to the feed point.
    distances = np.array([_point_triangle_distance(feed_pt, *tri_vertices[t]) for t in candidates])
    nearest = int(np.argmin(distances))
    if distances[nearest] > gap_width / 2.0:
        raise PortDefinitionError(
            f"Port '{name}': feed_point={feed_pt} is {distances[nearest]:.4g} m from the conductor, "
            f"more than half the gap width ({gap_width / 2.0:.4g} m). Put the feed point on the "
            f"conductor, where the gap is.")
    tri_index = np.asarray(triangles.triangles)[:3].astype(int).T     # (N_tri, 3)
    reached = _connected_through_slab(candidates, tri_index, tri_vertices, e_hat, lower, upper,
                                      int(candidates[nearest]))
    keep = np.zeros(fraction.shape, dtype=bool)
    keep[sorted(reached)] = True
    return np.where(keep, fraction, 0.0), part_centroid, (lower, upper)


def _gap_region(tri_vertices, fraction, e_hat, bounds):
    """The gap on the conductor: the part of every triangle fed, as polygons."""
    region = []
    for t in np.flatnonzero(fraction > 0):
        if fraction[t] == 1.0:
            polygon = tri_vertices[t].copy()
        else:
            polygon = np.array(_clip_polygon_to_slab([tri_vertices[t, k] for k in range(3)],
                                                     e_hat, *bounds))
        polygon.setflags(write=False)
        region.append(polygon)
    return tuple(region)


def _no_edge_message(name, feed_pt, e_hat, gap_width):
    return (
        f"Port '{name}' (feed_point={feed_pt}, axis={e_hat}, gap_width={gap_width:.4g}): "
        f"no RWG edge found within the gap. Check that feed_point lies on the conductor and "
        f"that the axis is the direction the current flows at the feed (the conductor must "
        f"not be perpendicular to it)."
    )


@dataclass(frozen=True, eq=False)
class EnhancedGapPort:
    """
    One enhanced gap source, as a port: the real vector b_p on the RWG edges.

    Attributes
    ----------
    name         : str          label used in results
    edge_indices : (n_p,) int   RWG edges fed (non-zero weight; the "feeding edges")
    weights      : (n_p,) float b_p on those edges:  l_m / (2W) [chi+ (rho+ . e + shift+)
                                                     + chi- (rho- . e + shift-)]
    feed_point   : (3,) float   a point of the gap on the conductor (m)
    axis         : 'x' | 'y' | 'z' or (3,) float   excitation direction e_hat
    gap_width    : float        W, length of the gap along e_hat (m)
    region       : tuple of (k, 3) float   the gap on the conductor: the part of
                                every triangle fed, as polygons (m), for drawing
                                (empty for a port built by hand)

    V = b_p v_p (eq. 7 for a gap voltage v_p) and i_p = b_p^T I.
    """
    name: str
    edge_indices: np.ndarray
    weights: np.ndarray
    feed_point: np.ndarray
    axis: object
    gap_width: float
    region: tuple = ()

    def __post_init__(self):
        idx = np.array(self.edge_indices, dtype=np.int64).reshape(-1)
        w = np.array(self.weights, dtype=np.float64).reshape(-1)
        p = np.array(self.feed_point, dtype=np.float64).reshape(-1)
        if idx.size == 0:
            raise PortDefinitionError(f"Port '{self.name}' has no edge.")
        if w.shape != idx.shape:
            raise PortDefinitionError(
                f"Port '{self.name}': {idx.size} edge indices but {w.size} weights.")
        if not np.all(np.isfinite(w)):
            raise PortDefinitionError(f"Port '{self.name}': non-finite weight in {w}.")
        if np.any(idx < 0) or np.unique(idx).size != idx.size:
            raise PortDefinitionError(
                f"Port '{self.name}': edge indices must be distinct and >= 0, got {idx}.")
        if p.shape != (3,) or not np.all(np.isfinite(p)):
            raise PortDefinitionError(f"Port '{self.name}': feed_point must be a finite 3-vector.")
        direction = axis_direction(self.axis, self.name)
        axis = self.axis if isinstance(self.axis, str) else tuple(float(x) for x in direction)
        if not (np.isfinite(self.gap_width) and self.gap_width > 0):
            raise PortDefinitionError(
                f"Port '{self.name}': gap_width must be > 0, got {self.gap_width!r}.")
        for arr in (idx, w, p):
            arr.setflags(write=False)
        object.__setattr__(self, "edge_indices", idx)
        object.__setattr__(self, "weights", w)
        object.__setattr__(self, "feed_point", p)
        object.__setattr__(self, "axis", axis)
        object.__setattr__(self, "gap_width", float(self.gap_width))

    @property
    def direction(self) -> np.ndarray:
        """Unit vector e_hat of the axis: the direction of positive current."""
        return axis_direction(self.axis, self.name)

    @property
    def n_edges(self) -> int:
        return int(self.edge_indices.size)

    def incidence_vector(self, edges) -> np.ndarray:
        """b_p, shape (N,): the weights on the feeding edges, 0 elsewhere."""
        n_total = int(edges.total_number_of_edges)
        if self.edge_indices.max() >= n_total:
            raise PortDefinitionError(
                f"Port '{self.name}' refers to edge {int(self.edge_indices.max())} but the mesh "
                f"has only {n_total} RWG edges. Was the port built on a different mesh?")
        b = np.zeros(n_total, dtype=np.float64)
        b[self.edge_indices] = self.weights
        return b


def enhanced_gap_port(points, triangles, edges, vecteurs_rho, feed_point, axis, gap_width,
                      name) -> EnhancedGapPort:
    """
    Enhanced gap source at `feed_point` as a port (see EnhancedGapPort).

    The gap: the slab of width `gap_width` along `axis` ('x', 'y', 'z' or a
    3-vector) centred on `feed_point`, across the conductor connected to the
    feed point; eq. (7) integrated exactly over the part of each triangle in
    it. For a gap voltage v the excitation is V = v * port.incidence_vector(edges).

    Raises PortDefinitionError for an invalid axis, gap_width or feed_point, or
    a feed point farther than gap_width / 2 from the conductor; GapSourceError
    (a PortDefinitionError) if no RWG edge is in the gap.
    """
    e_hat = axis_direction(axis, name)
    gap_width = float(gap_width)
    if not (np.isfinite(gap_width) and gap_width > 0):
        raise PortDefinitionError(f"Port '{name}': gap_width must be > 0, got {gap_width!r}.")
    feed_pt = np.asarray(feed_point, dtype=float).reshape(-1)
    if feed_pt.shape != (3,) or not np.all(np.isfinite(feed_pt)):
        raise PortDefinitionError(f"Port '{name}': feed_point must be a finite 3-vector.")

    tri_vertices, tri_area = _triangle_vertices(points, triangles)
    fraction, part_centroid, bounds = _gap_triangles(name, feed_pt, e_hat, gap_width, triangles,
                                                     tri_vertices, tri_area)

    # eq. (7) with v = 1, rho taken at the centroid of the part in the gap.
    plus = np.asarray(triangles.triangles_plus).astype(int)
    minus = np.asarray(triangles.triangles_minus).astype(int)
    offset = (part_centroid - np.asarray(triangles.triangles_center).T) @ e_hat    # (r_cc - r_c) . e
    rho_p = e_hat @ vecteurs_rho.vecteur_rho_plus
    rho_n = e_hat @ vecteurs_rho.vecteur_rho_minus
    b = (np.asarray(edges.edges_length, dtype=float) / (2.0 * gap_width)) * (
        fraction[plus] * (rho_p + offset[plus]) + fraction[minus] * (rho_n - offset[minus]))
    largest = float(np.max(np.abs(b))) if b.size else 0.0
    if largest == 0.0:
        raise GapSourceError(_no_edge_message(name, feed_pt, e_hat, gap_width))
    fed = np.flatnonzero(np.abs(b) > _ZERO_WEIGHT * largest)
    return EnhancedGapPort(name=name, edge_indices=fed, weights=b[fed], feed_point=feed_pt,
                           axis=axis, gap_width=gap_width,
                           region=_gap_region(tri_vertices, fraction, e_hat, bounds))
