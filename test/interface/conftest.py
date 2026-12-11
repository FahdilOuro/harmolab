"""Shared fixtures of the interface tests."""

import pytest

# The strip dipole of examples/strip_dipole: 2 m x 20 mm in the plane z = 0,
# along y, one element across its width, so that the edges across the strip
# are perpendicular to y (where a delta-gap port can sit).
STRIP_LENGTH, STRIP_WIDTH, STRIP_MESH_SIZE = 2.0, 0.02, 0.1


@pytest.fixture(scope="session")
def strip_msh(tmp_path_factory):
    """A Gmsh mesh of the strip dipole (40 triangles, 39 RWG edges)."""
    gmsh = pytest.importorskip("gmsh")
    path = tmp_path_factory.mktemp("strip") / "strip.msh"
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.NumThreads", 1)  # the same mesh at every run
        gmsh.model.add("strip")
        gmsh.model.occ.addRectangle(-STRIP_WIDTH / 2, -STRIP_LENGTH / 2, 0,
                                    STRIP_WIDTH, STRIP_LENGTH)
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.MeshSizeMax", STRIP_MESH_SIZE)
        gmsh.model.mesh.generate(2)
        gmsh.write(str(path))
    finally:
        gmsh.finalize()
    return path


# A wider strip, meshed as a structured grid: 3 elements across its width (x),
# 20 along its length (y), so that a line of mesh vertices crosses it every
# 50 mm (y = 0 included) and a cut across it is made of 3 RWG edges.
WIDE_STRIP_LENGTH, WIDE_STRIP_WIDTH = 1.0, 0.06
WIDE_STRIP_ACROSS, WIDE_STRIP_ALONG = 3, 20


@pytest.fixture(scope="session")
def wide_strip_size():
    """(width in m, cells across) of wide_strip_msh. A fixture, not an import:
    `from conftest import ...` takes whichever conftest.py was loaded first
    (test/optim has one too) when the whole test/ folder runs."""
    return WIDE_STRIP_WIDTH, WIDE_STRIP_ACROSS


@pytest.fixture(scope="session")
def wide_strip_msh(tmp_path_factory):
    """A Gmsh mesh of a 1 m x 60 mm strip, 3 x 20 structured cells."""
    gmsh = pytest.importorskip("gmsh")
    path = tmp_path_factory.mktemp("wide_strip") / "wide_strip.msh"
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.NumThreads", 1)
        gmsh.model.add("wide_strip")
        surface = gmsh.model.occ.addRectangle(-WIDE_STRIP_WIDTH / 2, -WIDE_STRIP_LENGTH / 2, 0,
                                              WIDE_STRIP_WIDTH, WIDE_STRIP_LENGTH)
        gmsh.model.occ.synchronize()
        for _, curve in gmsh.model.getBoundary([(2, surface)], oriented=False):
            lo = gmsh.model.getBoundingBox(1, curve)
            along_x = abs(lo[3] - lo[0]) > abs(lo[4] - lo[1])
            gmsh.model.mesh.setTransfiniteCurve(
                curve, (WIDE_STRIP_ACROSS if along_x else WIDE_STRIP_ALONG) + 1)
        gmsh.model.mesh.setTransfiniteSurface(surface)
        gmsh.model.mesh.generate(2)
        gmsh.write(str(path))
    finally:
        gmsh.finalize()
    return path
