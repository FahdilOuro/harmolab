"""The angle guide beside the polar cuts: every axis arrow is drawn, whatever
the shape of the box it gets (the z arrow vanished in boxes wider than the
sketch)."""

import matplotlib
import pytest

matplotlib.use("Agg")

from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from interface.gui.results import _draw_angle_guide  # noqa: E402

COLOURS = {"text": "#1b2a4a", "plot_grid": "#c8ccd4", "plot_background": "#ffffff",
           "port": "#f08a24"}
STRIP = ([[0.0, -1.0, 0.0], [0.03, -1.0, 0.0], [0.03, 1.0, 0.0], [0.0, 1.0, 0.0]],
         [[0, 1, 2], [0, 2, 3]])


@pytest.mark.parametrize("size", [(5.0, 4.0), (5.0, 6.5), (3.0, 3.0), (8.0, 3.0)])
def test_every_arrow_of_the_guide_is_drawn(size):
    figure = Figure(figsize=size)
    FigureCanvasAgg(figure)
    ax = figure.add_axes((0, 0, 1, 1))
    _draw_angle_guide(ax, {"θ = 90°": "#3a8fbf"}, COLOURS, "DejaVu Sans", 1.0,
                      antenna=STRIP)
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    arrows = [a for a in ax.texts if getattr(a, "arrowprops", None)]
    assert len(arrows) == 4                                    # x, y, z and r
    assert all(a._check_xy(renderer) for a in arrows)
    assert ax.get_ylim() == pytest.approx((-1.15, 1.5))        # the limits are kept
    assert ax.get_xlim() == pytest.approx((-1.3, 1.3))
