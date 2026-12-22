"""The plots of a frequency sweep and the mouse on them (interface/gui/sweep_results.py,
interface/gui/plot_interaction.py).

A synthetic sweep (a series RLC, resonant at 100 MHz) stands for a run: no
solver here. The mouse events are built by hand, in pixels of the figure.
"""

import os
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyside6")
pytest.importorskip("PySide6.QtWidgets")

from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from interface.core.simulation import SWEEP_FILENAME, SweepData  # noqa: E402
from interface.core.touchstone import ReferenceCurve  # noqa: E402
from interface.gui.results import DrawContext  # noqa: E402  (before sweep_results)
from interface.gui.plot_interaction import PlotInteraction  # noqa: E402
from interface.gui.sweep_results import (  # noqa: E402
    SWEEP_VIEWS, PlotMarks, nearest_index, resonances,
)
from interface.gui.theme import view3d_colours  # noqa: E402

VIEWS = {view.key: view for view in SWEEP_VIEWS}


def rlc_sweep(points=41):
    """Z = R + j(ωL − 1/(ωC)): resonance at 100 MHz, R = 50 Ω there."""
    f = np.linspace(80e6, 120e6, points)
    w, w0, L = 2 * np.pi * f, 2 * np.pi * 100e6, 200e-9
    C = 1 / (w0 ** 2 * L)
    return SweepData(f, ("feed",), (40 + 0.1 * (f - 80e6) / 1e6 + 1j * (w * L - 1 / (w * C)))
                     [:, None], 50.0)


class FakeRun:
    def __init__(self, path, data):
        self.path = path
        self._data = data
        (path / SWEEP_FILENAME).write_bytes(b"")
        self.is_sweep = True

    def sweep_data(self):
        return self._data


class Host:
    """What the window gives the PlotInteraction, drawing into `figure`."""

    def __init__(self, run, key, unit="MHz"):
        self.run, self.key, self.unit = run, key, unit
        self.marks: dict = {}
        self.reference_curves: list = []
        self.hidden: set = set()
        self.imports = 0
        self.figure = Figure(figsize=(10, 6.2), dpi=100)
        FigureCanvasAgg(self.figure)
        self.interaction = PlotInteraction(self.figure.canvas, self)
        self.draw()

    def ctx(self):
        return DrawContext(mesh=None, run=self.run, colours=view3d_colours("Light"),
                           references=tuple(c for c in self.reference_curves
                                            if c.name not in self.hidden),
                           marks=self.plot_marks(self.key), frequency_unit=self.unit)

    def draw(self):
        view = VIEWS[self.key]
        self.figure.clear()
        view.plot(self.figure, self.ctx(), view.values())
        self.figure.canvas.draw()

    def rows(self):
        view = VIEWS[self.key]
        return dict(view.rows(self.ctx(), None, view.values()))

    # The host interface
    def plot_marks(self, key):
        return self.marks.setdefault(key, PlotMarks())

    def plot_marks_changed(self):
        self.draw()

    def curve_shown(self, name):
        return name not in self.hidden

    def set_curve_shown(self, name, shown):
        (self.hidden.discard if shown else self.hidden.add)(name)
        self.draw()

    def import_reference_dialog(self):
        self.imports += 1


@pytest.fixture
def run(tmp_path):
    return FakeRun(tmp_path, rlc_sweep())


def event(host, xdata, ydata, button=None, **extra):
    """A Matplotlib-like event at the data point (xdata, ydata) of the plot."""
    info = host.figure._harmolab_plot
    x, y = info.ax.transData.transform((xdata, ydata))
    return SimpleNamespace(x=x, y=y, xdata=xdata, ydata=ydata, inaxes=info.ax, button=button,
                           dblclick=extra.pop("dblclick", False), **extra)


def entries(host, xdata, ydata):
    e = event(host, xdata, ydata)
    return {entry.text: entry for entry in host.interaction.menu_entries(e.x, e.y, xdata, ydata)
            if entry is not None}


# ------------------------------------------------------------------ drawing

def test_resonance_and_antiresonance_are_told_apart():
    f = np.array([1.0, 2.0, 3.0, 4.0])
    assert resonances(f, np.array([-1.0, 1.0, 3.0, -1.0])) == [(1.5, "resonance"),
                                                                (3.75, "antiresonance")]
    assert resonances(f, np.array([1.0, 2.0, 3.0, 4.0])) == []


def test_no_line_by_default_and_the_band_follows_the_first_line(run):
    host = Host(run, "s11")
    rows = host.rows()
    assert "Minimum of |S11|" in rows and not any(k.startswith("Band below") for k in rows)
    host.plot_marks("s11").lines.append(-10.0)
    rows = host.rows()
    assert rows["Band below −10.00 dB"].startswith("89.20 MHz to 112.8 MHz")
    assert host.figure._harmolab_plot.line_unit == "dB"


def test_the_impedance_plot_labels_its_resonance(run):
    host = Host(run, "input_impedance")
    rows = host.rows()
    assert rows["Resonance (X = 0)"] == "100.0 MHz, R = 42.00 Ω"
    texts = [t.get_text() for t in host.figure._harmolab_plot.ax.texts]
    assert any(t.startswith("Resonance (X = 0)\n100.0 MHz") for t in texts)


def test_the_frequency_unit_of_the_project_is_used(run):
    host = Host(run, "s11", unit="GHz")
    assert host.figure._harmolab_plot.unit == "GHz"
    assert host.figure._harmolab_plot.ax.get_xlim() == pytest.approx((0.08, 0.12))
    assert host.rows()["Minimum of |S11|"].endswith("GHz")


def test_imported_curves_are_named_after_their_file(run):
    host = Host(run, "s11")
    f = np.linspace(80e6, 120e6, 5)
    host.reference_curves.append(ReferenceCurve("cst_run.txt", f, -np.ones(5)))
    host.draw()
    assert host.rows()["cst_run.txt"].startswith("minimum −1.000 dB")


# ------------------------------------------------------------------ the mouse

def test_wheel_zooms_around_the_pointer_and_double_click_shows_everything(run):
    host = Host(run, "s11")
    interaction, info = host.interaction, host.figure._harmolab_plot
    (x0, x1), (y0, y1) = info.ax.get_xlim(), info.ax.get_ylim()
    interaction.on_scroll(event(host, 100.0, -5.0, step=1))
    (u0, u1), _ = host.plot_marks("s11").limits
    assert u1 - u0 == pytest.approx((x1 - x0) / 1.25)
    assert (100.0 - u0) / (u1 - 100.0) == pytest.approx((100.0 - x0) / (x1 - 100.0))
    host.draw()                                     # the zoom stays when drawn again
    assert host.figure._harmolab_plot.ax.get_xlim() == pytest.approx((u0, u1))
    interaction.on_press(event(host, 90.0, -5.0, button=1, dblclick=True))
    assert host.plot_marks("s11").limits is None
    assert host.figure._harmolab_plot.ax.get_xlim() == pytest.approx((x0, x1))


def test_dragging_on_empty_space_zooms_on_the_rectangle(run):
    host = Host(run, "s11")
    interaction = host.interaction
    interaction.on_press(event(host, 90.0, -2.0, button=1))
    interaction.on_motion(event(host, 105.0, -8.0, button=1))
    assert interaction._rectangle is not None
    interaction.on_release(event(host, 105.0, -8.0, button=1))
    (x0, x1), (y0, y1) = host.plot_marks("s11").limits
    assert (x0, x1, y0, y1) == pytest.approx((90.0, 105.0, -8.0, -2.0))


def test_lines_are_added_edited_dragged_and_removed(run):
    host = Host(run, "s11")
    interaction = host.interaction
    answers = iter([-10.0, -6.0])
    interaction.ask_value = lambda title, label, value, decimals: next(answers)
    menu = entries(host, 90.0, -3.0)
    assert "Add a horizontal line…" in menu and "Whole view" in menu
    assert not menu["Whole view"].enabled                       # not zoomed
    menu["Add a horizontal line…"].action()
    assert host.plot_marks("s11").lines == [-10.0]
    # A click on the line: a box to type its value.
    interaction.on_press(event(host, 90.0, -10.0, button=1))
    interaction.on_release(event(host, 90.0, -10.0, button=1))
    assert host.plot_marks("s11").lines == [-6.0]
    # Dragged: it follows the pointer.
    interaction.on_press(event(host, 90.0, -6.0, button=1))
    interaction.on_motion(event(host, 90.0, -12.0, button=1))
    interaction.on_release(event(host, 90.0, -12.0, button=1))
    assert host.plot_marks("s11").lines == [-12.0]
    menu = entries(host, 90.0, -12.0)
    menu["Remove this line"].action()
    assert host.plot_marks("s11").lines == []


def test_markers_are_fixed_moved_to_the_extremes_and_edited(run):
    host = Host(run, "s11")
    interaction = host.interaction
    data = run.sweep_data()
    menu = entries(host, 90.3, -3.0)
    menu["Fix a marker here"].action()
    assert host.plot_marks("s11").markers == [90e6]             # the nearest sweep frequency
    assert host.rows()["M1"].startswith("90.00 MHz: ")
    menu = entries(host, 90.0, -3.0)                            # on the marker
    menu["M1: go to the minimum"].action()
    assert host.plot_marks("s11").markers == [data.minimum(0)[0]] == [100e6]
    menu = entries(host, 100.0, -3.0)
    menu["M1: go to the maximum"].action()
    assert host.plot_marks("s11").markers == [80e6]
    interaction.ask_value = lambda title, label, value, decimals: 111.1
    menu = entries(host, 80.0, -3.0)
    menu["M1: edit the frequency…"].action()
    assert host.plot_marks("s11").markers == [111e6]
    menu = entries(host, 111.0, -3.0)
    menu["Remove the marker M1"].action()
    assert host.plot_marks("s11").markers == []
    entries(host, 90.0, -3.0)["Fix a marker at the minimum"].action()
    assert host.plot_marks("s11").markers == [100e6]
    entries(host, 90.0, -3.0)["Remove every marker and line"].action()
    assert host.plot_marks("s11").markers == []


def test_the_impedance_menu_names_each_curve(run):
    host = Host(run, "input_impedance")
    menu = entries(host, 90.0, 0.0)
    assert "Fix a marker at the minimum (R_in)" in menu
    assert "Fix a marker at the maximum (X_in)" in menu
    menu["Fix a marker at the maximum (X_in)"].action()
    assert host.plot_marks("input_impedance").markers == [120e6]


def test_each_imported_curve_has_a_check_box(run):
    host = Host(run, "smith")
    f = np.linspace(80e6, 120e6, 5)
    host.reference_curves += [ReferenceCurve("cst.txt", f, -np.ones(5)),
                              ReferenceCurve("meas.s1p", f, -np.ones(5), s11=np.full(5, 0.5j))]
    host.draw()
    menu = entries(host, 0.0, 0.0)
    cst, meas = menu["Add “cst.txt” to the plot"], menu["Add “meas.s1p” to the plot"]
    assert cst.checked and not cst.enabled          # no phase: not on the Smith chart
    assert meas.checked and meas.enabled
    meas.action(False)
    assert host.hidden == {"meas.s1p"}
    assert not entries(host, 0.0, 0.0)["Add “meas.s1p” to the plot"].checked
    entries(host, 0.0, 0.0)["Import a curve (Touchstone, CST)…"].action()
    assert host.imports == 1


def test_smith_chart_click_fixes_a_marker_and_circles_are_edited(run):
    host = Host(run, "smith")
    interaction = host.interaction
    s11 = run.sweep_data().s11()[:, 0]
    k = nearest_index(run.sweep_data().frequencies, 90e6)
    g = s11[k]
    interaction.on_press(event(host, g.real, g.imag, button=1))
    interaction.on_release(event(host, g.real, g.imag, button=1))
    assert host.plot_marks("smith").markers == [90e6]
    assert host.rows()["M1"].startswith("90.00 MHz: ")
    # Far from the curve: nothing.
    interaction.on_press(event(host, -0.9, 0.0, button=1))
    interaction.on_release(event(host, -0.9, 0.0, button=1))
    assert host.plot_marks("smith").markers == [90e6]
    # A circle |S11| = -10 dB, from the menu; a positive level is refused.
    answers = iter([3.0, -10.0, -20.0])
    interaction.ask_value = lambda title, label, value, decimals: next(answers)
    assert not entries(host, -0.9, 0.0)["Add a circle |S11| = …"].action()
    entries(host, -0.9, 0.0)["Add a circle |S11| = …"].action()
    assert host.plot_marks("smith").lines == [-10.0]
    assert host.rows()["Circle |S11| = −10.00 dB"] == "VSWR 1.92"
    radius = 10 ** (-10 / 20)
    interaction.on_press(event(host, -radius, 0.0, button=1))      # on the circle
    interaction.on_release(event(host, -radius, 0.0, button=1))
    assert host.plot_marks("smith").lines == [-20.0]


def test_smith_rectangle_zoom_stays_square(run):
    host = Host(run, "smith")
    interaction = host.interaction
    interaction.on_press(event(host, -0.8, -0.2, button=1))
    interaction.on_motion(event(host, 0.2, 0.1, button=1))
    interaction.on_release(event(host, 0.2, 0.1, button=1))
    (x0, x1), (y0, y1) = host.plot_marks("smith").limits
    assert x1 - x0 == pytest.approx(y1 - y0) == pytest.approx(1.0)


def test_the_space_bar_shows_everything(run):
    host = Host(run, "s11")
    host.interaction.on_scroll(event(host, 100.0, -5.0, step=1))
    assert host.plot_marks("s11").limits is not None
    host.interaction.on_key(SimpleNamespace(key=" "))
    assert host.plot_marks("s11").limits is None


def test_each_marker_has_its_colour(run):
    from matplotlib.colors import to_hex

    colours = view3d_colours("Light")["plot_markers"]
    host = Host(run, "s11")
    host.plot_marks("s11").markers += [85e6, 95e6, 105e6]
    host.draw()
    ax = host.figure._harmolab_plot.ax
    vertical = [to_hex(line.get_color()) for line in ax.get_lines()
                if len(line.get_xdata()) == 2 and len(set(line.get_xdata())) == 1
                and line.get_visible()]
    assert vertical == [to_hex(c) for c in colours[:3]]
    assert to_hex(colours[0]) == "#b07000"                 # M1 amber: red is the curve


def test_smith_markers_are_listed_beside_the_chart(run):
    host = Host(run, "smith")
    empty = host.figure._harmolab_plot.ax.get_position()
    host.plot_marks("smith").markers += [90e6, 100e6]
    host.draw()
    ax = host.figure._harmolab_plot.ax
    blocks = [t for t in host.figure.texts if t.get_text().startswith("M")]
    assert [b.get_text().splitlines()[0] for b in blocks] == ["M1   90.00 MHz", "M2   100.0 MHz"]
    assert blocks[1].get_text().splitlines()[1:] == ["Z = 42.00 + j0 Ω", "|S11| = −21.21 dB",
                                                     "VSWR 1.19"]
    host.figure.canvas.draw()
    right = ax.get_window_extent().x1
    assert all(b.get_window_extent().x0 > right for b in blocks)       # beside, not on it
    assert empty.height > 0.8                                            # a large chart


def test_the_first_curve_is_red(run):
    from matplotlib.colors import to_hex

    for theme, red in (("Light", "#d32f2f"), ("Dark", "#e85a4f")):
        assert to_hex(view3d_colours(theme)["plot_lines"][0]) == red
    host = Host(run, "s11")
    curve = max(host.figure._harmolab_plot.ax.get_lines(), key=lambda line: len(line.get_xdata()))
    assert to_hex(curve.get_color()) == "#d32f2f"

