"""Results of a frequency sweep: |S11| and Z_in against frequency, the Smith chart.

Three ResultViews of kind "plot" (see interface/gui/results.py), shown for a
run of a frequency-sweep study. Their figures follow the far-field cuts: the
interface font, the theme's plot colours (one fixed colour per port, in the
order of the ports; imported curves after them, dashed), a title block in
points, one y axis. Pointing at a curve shows its values at the nearest
frequency of the sweep (a crosshair and a tooltip).

What the user adds with the mouse (interface/gui/plot_interaction.py) is a
PlotMarks of the view, for the session: horizontal lines (|S11| in dB, Z_in in
Ω; on the Smith chart, circles |S11| = constant), markers fixed at a frequency
(with their values in a label), and the zoom. The drawing reads it from
ctx.marks; each plot also leaves a PlotInfo on its figure (figure._harmolab_plot)
from which the mouse handler finds the axes, the curves and their values.

Imported curves (a CST run, a measurement: interface.core.touchstone) come
with the DrawContext (ctx.references, the ones ticked); a curve without phase
(CST's |S11| in dB) is drawn on the |S11| plot only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from interface.core.simulation import SWEEP_FILENAME
from interface.core.units import FREQUENCY_UNITS, format_frequency, format_number
from interface.gui.fonts import plot_font_family
from interface.gui.i18n import tr
from interface.gui.results import ResultView, Toggle

_cache: dict = {}


def sweep_of(run):
    """The SweepData of `run`, read once per file (kept while it is shown)."""
    file = run.path / SWEEP_FILENAME
    key = (str(file), file.stat().st_mtime_ns if file.exists() else None)
    if key not in _cache:
        _cache.clear()
        _cache[key] = run.sweep_data()
    return _cache[key]


def _minus(text: str) -> str:
    return text.replace("-", "−")


def _db_text(value: float) -> str:
    return _minus(f"{format_number(value, 4)} dB") if math.isfinite(value) else "−∞ dB"


def _z_text(z: complex) -> str:
    # A part below 1e-9 |Z| is rounding residue (X at a resonance): shown as 0.
    tiny = 1e-9 * abs(z)
    z = complex(0.0 if abs(z.real) < tiny else z.real, 0.0 if abs(z.imag) < tiny else z.imag)
    return _minus(f"{format_number(z.real, 4)} {'+' if z.imag >= 0 else '-'} "
                  f"j{format_number(abs(z.imag), 4)} Ω")


# ------------------------------------------------------------------ what the user adds

@dataclass
class PlotMarks:
    """What the user added to one kind of plot, for the session."""

    lines: list = field(default_factory=list)     # |S11| (dB), Z_in (Ω), Smith: |S11| (dB)
    markers: list = field(default_factory=list)   # frequencies (Hz) of the fixed markers
    limits: tuple | None = None                   # ((x0, x1), (y0, y1)) of the zoom, or None


@dataclass
class Series:
    """A curve of the plot, for the markers: its values at each frequency."""

    label: str
    values: np.ndarray       # real values (|S11| dB, R, X) at the sweep frequencies


@dataclass
class PlotInfo:
    """What the mouse handler needs to know about the plot shown."""

    key: str                 # the ResultView
    ax: object               # Matplotlib axes of the data
    kind: str                # "xy" (frequency on x) or "smith"
    frequencies: np.ndarray  # Hz
    divisor: float           # Hz per unit of the x axis
    unit: str                # frequency unit of the x axis
    series: list             # [Series]: what "go to the minimum / maximum" looks at
    line_unit: str           # unit of a horizontal line ("dB", "Ω")
    line_default: float      # value proposed for a new line
    gamma: np.ndarray | None = None   # Smith: (n, ports) S11


def _unit_of(ctx) -> tuple[float, str]:
    unit = getattr(ctx, "frequency_unit", None) or "MHz"
    return FREQUENCY_UNITS[unit], unit


def _freq(ctx, value_hz: float) -> str:
    return format_frequency(value_hz, unit=_unit_of(ctx)[1])


def _marks(ctx) -> PlotMarks:
    return getattr(ctx, "marks", None) or PlotMarks()


def nearest_index(frequencies, value_hz: float) -> int:
    return int(np.argmin(np.abs(np.asarray(frequencies) - value_hz)))


# ------------------------------------------------------------------ figure frame

@dataclass
class _Style:
    family: str
    text: tuple
    muted: tuple
    background: str
    grid: str
    lines: tuple
    factor: float
    markers: tuple = ()      # colours of the markers M1, M2, ... in order

    def marker(self, number: int):
        """Colour of the marker M`number` (from 1): its own, repeated after the last."""
        colours = self.markers or (self.text,)
        return colours[(number - 1) % len(colours)]


def _style(ctx) -> _Style:
    from matplotlib.colors import to_rgba
    colours = ctx.colours
    return _Style(plot_font_family(), to_rgba(colours["text"]), to_rgba(colours["text"], 0.68),
                  colours["plot_background"], colours["plot_grid"], tuple(colours["plot_lines"]),
                  ctx.factor, tuple(colours.get("plot_markers", ())))


def _frame(figure, style: _Style, title: str, subtitle: str, square: bool = False,
           panel: float = 0.0):
    """The axes under a title block; margins in points, so that the text keeps
    its room at any size (the window draws the plot again when resized).

    square  the Smith chart: as large as the figure allows (no axis labels
            below it), centred with `panel` points kept on its right."""
    from matplotlib.transforms import offset_copy

    f = style.factor
    figure.patch.set_facecolor(style.background)
    width, height = figure.get_size_inches() * 72.0
    left, right, top, bottom = 74 * f, 24 * f, 70 * f, 54 * f
    if square:
        top, bottom, gap = 62 * f, 10 * f, 18 * f if panel else 0.0
        room_w, room_h = width - 2 * right - panel - gap, height - top - bottom
        side = max(min(room_w, room_h), 40.0)
        x0 = max((width - side - gap - panel) / 2, right)
        rect = (x0 / width, bottom / height, side / width, side / height)
    else:
        rect = (left / width, bottom / height, max(1 - (left + right) / width, 0.2),
                max(1 - (top + bottom) / height, 0.2))
    ax = figure.add_axes(rect)
    corner = offset_copy(figure.transFigure, fig=figure, x=16 * f, y=-14 * f, units="points")
    figure.text(0, 1, title, transform=corner, va="top", ha="left", color=style.text,
                family=style.family, fontsize=14 * f, fontweight="bold")
    corner = offset_copy(corner, fig=figure, y=-22 * f, units="points")
    figure.text(0, 1, subtitle, transform=corner, va="top", ha="left", color=style.muted,
                family=style.family, fontsize=10 * f)
    ax.set_facecolor(style.background)
    if not square:
        ax.grid(color=style.grid, linewidth=0.7 * f)
        ax.set_axisbelow(True)
        for spine in ax.spines.values():
            spine.set_color(style.grid)
        ax.tick_params(colors=style.text, labelsize=9.5 * f, length=3 * f, width=0.7 * f)
    return ax


def _axis_labels(ax, style, x, y):
    from matplotlib.ticker import FuncFormatter

    f = style.factor
    ax.set_xlabel(x, color=style.text, family=style.family, fontsize=10.5 * f)
    ax.set_ylabel(y, color=style.text, family=style.family, fontsize=10.5 * f)
    formatter = FuncFormatter(lambda value, _pos: _minus(f"{value:g}"))
    ax.xaxis.set_major_formatter(formatter)
    ax.yaxis.set_major_formatter(formatter)
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_family(style.family)


def _legend(ax, style, handles):
    """A legend for two series or more (none for one)."""
    if len(handles) < 2:
        return
    f = style.factor
    legend = ax.legend(handles=handles, loc="best", frameon=True,
                       prop={"family": style.family, "size": 9 * f})
    legend.get_frame().set_facecolor(style.background)
    legend.get_frame().set_edgecolor(style.grid)
    legend.get_frame().set_linewidth(0.7 * f)
    for text in legend.get_texts():
        text.set_color(style.text)


def _subtitle(ctx, data) -> str:
    f = data.frequencies
    parts = [tr("{start} to {stop}, {points} frequencies").format(
        start=_freq(ctx, f[0]), stop=_freq(ctx, f[-1]), points=len(f)),
        f"Z0 = {format_number(data.reference_impedance)} Ω"]
    if len(data.port_names) > 1:
        parts.append(tr("active impedances (every port fed)"))
    return "  ·  ".join(parts)


def _box(style):
    return {"boxstyle": "round,pad=0.35", "facecolor": style.background,
            "edgecolor": style.grid, "linewidth": 0.7 * style.factor}


def _marker_box(style, colour):
    """The box of a marker's values, framed in the marker's colour."""
    return {"boxstyle": "round,pad=0.4", "facecolor": style.background, "edgecolor": colour,
            "linewidth": 1.4 * style.factor}


def _apply_limits(ax, marks, default_x, default_y):
    """The zoom of `marks`, or the whole curves."""
    if marks.limits is not None:
        ax.set_xlim(*marks.limits[0])
        ax.set_ylim(*marks.limits[1])
    else:
        ax.set_xlim(*default_x)
        ax.set_ylim(*default_y)


def _draw_lines_and_markers(ax, style, ctx, info: PlotInfo, marks: PlotMarks, rows_at):
    """The horizontal lines (dashed, their value at the right) and the fixed
    markers (a vertical line, M1, M2, ... and their values in a box)."""
    f = style.factor
    for value in marks.lines:
        ax.axhline(value, color=style.muted, linewidth=1.1 * f, linestyle=(0, (4, 3)), zorder=2)
        ax.annotate(_minus(f"{format_number(value, 4)} {info.line_unit}"), (1.0, value),
                    xycoords=("axes fraction", "data"), xytext=(-4 * f, 3 * f),
                    textcoords="offset points", ha="right", va="bottom", color=style.muted,
                    family=style.family, fontsize=8.5 * f, zorder=6)
    for n, frequency in enumerate(marks.markers, start=1):
        # Each marker its colour (line, dots, frame of its box); texts in the
        # text colour.
        colour = style.marker(n)
        k = nearest_index(info.frequencies, frequency)
        x = info.frequencies[k] / info.divisor
        ax.axvline(x, color=colour, linewidth=1.5 * f, zorder=5)
        lines = [f"M{n}  {_freq(ctx, info.frequencies[k])}"] + rows_at(k)
        ax.annotate("\n".join(lines), (x, 1.0), xycoords=("data", "axes fraction"),
                    xytext=(5 * f, -5 * f - 46 * f * ((n - 1) % 3)), textcoords="offset points",
                    ha="left", va="top", color=style.text, family=style.family,
                    fontsize=8.5 * f, zorder=7, bbox=_marker_box(style, colour),
                    annotation_clip=False)
        for series in info.series:
            y = series.values[k]
            if math.isfinite(y):
                ax.plot([x], [y], "o", markersize=6 * f, color=colour,
                        markeredgecolor=style.background, markeredgewidth=1.2 * f, zorder=6)


# ------------------------------------------------------------------ hover

def detach_hover(figure) -> None:
    """Disconnect the tooltip of the plot `figure` showed (before it is cleared)."""
    cid = getattr(figure, "_harmolab_hover", None)
    if cid is not None and figure.canvas is not None:
        figure.canvas.mpl_disconnect(cid)
    figure._harmolab_hover = None
    figure._harmolab_plot = None


def attach_hover(figure, ax, style, frequencies, divisor, unit, rows_at):
    """A crosshair and a tooltip on `ax`: at the frequency of the sweep nearest
    the pointer, the texts `rows_at(k)` gives (k: index in `frequencies`)."""
    canvas = figure.canvas
    if canvas is None:
        return
    previous = getattr(figure, "_harmolab_hover", None)
    if previous is not None:
        canvas.mpl_disconnect(previous)
    f = style.factor
    x_values = np.asarray(frequencies) / divisor
    line = ax.axvline(x_values[0], color=style.muted, linewidth=0.8 * f, visible=False,
                      zorder=5)
    note = ax.annotate("", (0, 0), xytext=(10 * f, 10 * f), textcoords="offset points",
                       va="bottom", ha="left", visible=False, zorder=8,
                       family=style.family, fontsize=9 * f, color=style.text, bbox=_box(style))

    def on_move(event):
        if event.inaxes is not ax or event.xdata is None or event.button is not None:
            if line.get_visible():
                line.set_visible(False)
                note.set_visible(False)
                canvas.draw_idle()
            return
        k = int(np.argmin(np.abs(x_values - event.xdata)))
        line.set_xdata([x_values[k], x_values[k]])
        note.xy = (x_values[k], event.ydata)
        right_half = event.x > ax.bbox.x0 + 0.6 * ax.bbox.width
        note.set_ha("right" if right_half else "left")
        note.set_position((-10 * f if right_half else 10 * f, 10 * f))
        note.set_text("\n".join([f"{_minus(f'{x_values[k]:.6g}')} {unit}"] + rows_at(k)))
        line.set_visible(True)
        note.set_visible(True)
        canvas.draw_idle()

    figure._harmolab_hover = canvas.mpl_connect("motion_notify_event", on_move)


# ------------------------------------------------------------------ |S11|

def _curves_on(ctx):
    return list(getattr(ctx, "references", None) or ())


@dataclass(frozen=True)
class S11View(ResultView):
    """|S11| in dB against frequency; the lines, markers and zoom of the user."""
    key: str = "s11"
    label: str = "|S11| (dB)"
    help: str = "s11"
    kind: str = "plot"
    settings: tuple = (
        Toggle("band", "Band below the first line", True),
        Toggle("points", "Points", False),
    )

    def available(self, run) -> bool:
        return run is not None and run.is_sweep and (run.path / SWEEP_FILENAME).is_file()

    def rows(self, ctx, point, values):
        data, marks = sweep_of(ctx.run), _marks(ctx)
        s11_db = data.s11_db()
        rows = []
        several = len(data.port_names) > 1
        for k, name in enumerate(data.port_names):
            prefix = f"{name}: " if several else ""
            f_min, s_min = data.minimum(k)
            rows.append((f"{prefix}{tr('Minimum of |S11|')}",
                         tr("{value} at {frequency}").format(value=_db_text(s_min),
                                                              frequency=_freq(ctx, f_min))))
            for level in marks.lines:
                bands = data.bands_below(k, level)
                label = f"{prefix}{tr('Band below {level}').format(level=_db_text(level))}"
                if not bands:
                    rows.append((label, tr("none on the sweep")))
                for lo, hi in bands:
                    centre = 0.5 * (lo + hi)
                    rows.append((label, tr("{low} to {high} ({width}, {percent} %)").format(
                        low=_freq(ctx, lo), high=_freq(ctx, hi), width=_freq(ctx, hi - lo),
                        percent=format_number(100 * (hi - lo) / centre, 3))))
        for n, frequency in enumerate(marks.markers, start=1):
            i = nearest_index(data.frequencies, frequency)
            values_text = ", ".join(
                (f"{name} " if several else "") + _db_text(s11_db[i, k])
                for k, name in enumerate(data.port_names))
            rows.append((f"M{n}", f"{_freq(ctx, data.frequencies[i])}: {values_text}"))
        for curve in _curves_on(ctx):
            j = int(np.nanargmin(curve.s11_db))
            rows.append((curve.name, tr("minimum {value} at {frequency}").format(
                value=_db_text(float(curve.s11_db[j])),
                frequency=_freq(ctx, float(curve.frequencies[j])))))
        return rows

    def plot(self, figure, ctx, values):
        from matplotlib.lines import Line2D

        data, style, marks = sweep_of(ctx.run), _style(ctx), _marks(ctx)
        f = style.factor
        divisor, unit = _unit_of(ctx)
        ax = _frame(figure, style, "|S11|", _subtitle(ctx, data))
        s11_db = data.s11_db()
        x = data.frequencies / divisor
        n = len(data.port_names)
        handles = []
        for k, name in enumerate(data.port_names):
            colour = style.lines[k % len(style.lines)]
            ax.plot(x, s11_db[:, k], "-", color=colour, linewidth=2.0 * f,
                    marker="o" if values["points"] else None, markersize=4 * f, zorder=3,
                    solid_joinstyle="round")
            handles.append(Line2D([], [], color=colour, linewidth=2.0 * f, label=name))
            if values["band"] and marks.lines:
                for lo, hi in data.bands_below(k, marks.lines[0]):
                    ax.axvspan(lo / divisor, hi / divisor, color=colour, alpha=0.10, linewidth=0,
                               zorder=1)
            f_min, s_min = data.minimum(k)
            if math.isfinite(s_min):
                ax.plot([f_min / divisor], [s_min], "o", color=colour, markersize=8 * f,
                        markeredgecolor=style.background, markeredgewidth=2 * f, zorder=4)
                ax.annotate(f"{tr('Minimum')}\n{_db_text(s_min)}\n{_freq(ctx, f_min)}",
                            (f_min / divisor, s_min), xytext=(8 * f, -4 * f),
                            textcoords="offset points", va="top", ha="left", color=style.text,
                            family=style.family, fontsize=9 * f, zorder=6)
        for j, curve in enumerate(_curves_on(ctx)):
            colour = style.lines[(n + j) % len(style.lines)]
            ax.plot(curve.frequencies / divisor, curve.s11_db, "--", color=colour,
                    linewidth=1.6 * f, zorder=2)
            handles.append(Line2D([], [], color=colour, linestyle="--", linewidth=1.6 * f,
                                  label=curve.name))
        finite = s11_db[np.isfinite(s11_db)]
        low = min([float(finite.min()) if finite.size else -40.0] + list(marks.lines))
        top = max([float(finite.max()) if finite.size else 0.0, 0.0] + list(marks.lines))
        _apply_limits(ax, marks, (x[0], x[-1]),
                      (math.floor((low - 3.0) / 5.0) * 5.0, top + 1.0))
        _axis_labels(ax, style, tr("Frequency ({unit})").format(unit=unit), "|S11| (dB)")
        _legend(ax, style, handles)

        def rows_at(i):
            return [f"{name}: {_db_text(s11_db[i, k])}" if n > 1 else _db_text(s11_db[i, k])
                    for k, name in enumerate(data.port_names)]
        info = PlotInfo(self.key, ax, "xy", data.frequencies, divisor, unit,
                        [Series(name, s11_db[:, k]) for k, name in enumerate(data.port_names)],
                        "dB", -10.0)
        _draw_lines_and_markers(ax, style, ctx, info, marks, rows_at)
        figure._harmolab_plot = info
        attach_hover(figure, ax, style, data.frequencies, divisor, unit, rows_at)


# ------------------------------------------------------------------ Z_in

def resonances(frequencies, reactance) -> list[tuple[float, str]]:
    """Frequencies where X changes sign (linear interpolation), with their kind:
    "resonance" where X goes from − to + (series), "antiresonance" from + to −."""
    out = []
    for k in range(len(frequencies) - 1):
        x0, x1 = reactance[k], reactance[k + 1]
        if not (math.isfinite(x0) and math.isfinite(x1)) or x0 == x1:
            continue
        if x0 == 0 or x0 * x1 < 0:
            f0, f1 = frequencies[k], frequencies[k + 1]
            kind = "resonance" if x1 > x0 else "antiresonance"
            out.append((float(f0 - x0 * (f1 - f0) / (x1 - x0)), kind))
    if len(reactance) > 1 and reactance[-1] == 0:
        kind = "resonance" if reactance[-1] > reactance[-2] else "antiresonance"
        out.append((float(frequencies[-1]), kind))
    return out


_RESONANCE_LABELS = {"resonance": "Resonance (X = 0)", "antiresonance": "Antiresonance (X = 0)"}


@dataclass(frozen=True)
class InputImpedanceView(ResultView):
    """R_in and X_in against frequency, on one axis (Ω); the resonances (X = 0),
    each labelled with its frequency and R there."""
    key: str = "input_impedance"
    label: str = "Input impedance Z_in"
    help: str = "input_impedance"
    kind: str = "plot"
    settings: tuple = (Toggle("points", "Points", False),)

    def available(self, run) -> bool:
        return run is not None and run.is_sweep and (run.path / SWEEP_FILENAME).is_file()

    def rows(self, ctx, point, values):
        data, marks = sweep_of(ctx.run), _marks(ctx)
        rows = []
        several = len(data.port_names) > 1
        for k, name in enumerate(data.port_names):
            prefix = f"{name}: " if several else ""
            z = data.impedances[:, k]
            found = resonances(data.frequencies, z.imag)
            if not found:
                rows.append((f"{prefix}{tr('Resonance (X = 0)')}", tr("none on the sweep")))
            for frequency, kind in found:
                r = float(np.interp(frequency, data.frequencies, z.real))
                rows.append((f"{prefix}{tr(_RESONANCE_LABELS[kind])}",
                             tr("{frequency}, R = {r} Ω").format(
                                 frequency=_freq(ctx, frequency), r=format_number(r, 4))))
        for n, frequency in enumerate(marks.markers, start=1):
            i = nearest_index(data.frequencies, frequency)
            text = ", ".join((f"{name} " if several else "") + _z_text(data.impedances[i, k])
                             for k, name in enumerate(data.port_names))
            rows.append((f"M{n}", f"{_freq(ctx, data.frequencies[i])}: {text}"))
        return rows

    def plot(self, figure, ctx, values):
        from matplotlib.lines import Line2D

        data, style, marks = sweep_of(ctx.run), _style(ctx), _marks(ctx)
        f = style.factor
        divisor, unit = _unit_of(ctx)
        ax = _frame(figure, style, "Z_in = R_in + j X_in", _subtitle(ctx, data))
        x = data.frequencies / divisor
        n = len(data.port_names)
        handles, series = [], []
        for k, name in enumerate(data.port_names):
            z = data.impedances[:, k]
            # One port: R and X in the first two colours; several: a colour per
            # port, R solid and X dashed.
            colours = ((style.lines[0], style.lines[1]) if n == 1 else
                       (style.lines[k % len(style.lines)],) * 2)
            for part, colour, dashes, symbol in ((z.real, colours[0], "-", "R_in"),
                                                 (z.imag, colours[1], "--" if n > 1 else "-",
                                                  "X_in")):
                ax.plot(x, part, dashes, color=colour, linewidth=2.0 * f, zorder=3,
                        marker="o" if values["points"] else None, markersize=4 * f)
                label = symbol if n == 1 else f"{name}: {symbol}"
                handles.append(Line2D([], [], color=colour, linestyle=dashes,
                                      linewidth=2.0 * f, label=label))
                series.append(Series(label, np.asarray(part, dtype=float)))
            for frequency, kind in resonances(data.frequencies, z.imag):
                r = float(np.interp(frequency, data.frequencies, z.real))
                ax.plot([frequency / divisor], [0.0], "o", color=colours[1], markersize=8 * f,
                        markeredgecolor=style.background, markeredgewidth=2 * f, zorder=4)
                ax.annotate(f"{tr(_RESONANCE_LABELS[kind])}\n{_freq(ctx, frequency)}, "
                            f"R = {format_number(r, 4)} Ω",
                            (frequency / divisor, 0.0), xytext=(8 * f, -8 * f),
                            textcoords="offset points", ha="left", va="top", color=style.text,
                            family=style.family, fontsize=9 * f, zorder=6)
        ax.axhline(0.0, color=style.muted, linewidth=0.9 * f, zorder=2)
        finite = np.concatenate([s.values[np.isfinite(s.values)] for s in series] +
                                [np.asarray(marks.lines, dtype=float)])
        low, high = (float(finite.min()), float(finite.max())) if finite.size else (-1.0, 1.0)
        pad = 0.06 * (high - low or 1.0)
        _apply_limits(ax, marks, (x[0], x[-1]), (low - pad, high + pad))
        _axis_labels(ax, style, tr("Frequency ({unit})").format(unit=unit), tr("Impedance (Ω)"))
        _legend(ax, style, handles)

        def rows_at(i):
            return [f"{name}: {_z_text(data.impedances[i, k])}" if n > 1
                    else _z_text(data.impedances[i, k])
                    for k, name in enumerate(data.port_names)]
        info = PlotInfo(self.key, ax, "xy", data.frequencies, divisor, unit, series, "Ω", 50.0)
        _draw_lines_and_markers(ax, style, ctx, info, marks, rows_at)
        figure._harmolab_plot = info
        attach_hover(figure, ax, style, data.frequencies, divisor, unit, rows_at)


# ------------------------------------------------------------------ Smith chart

_SMITH_VALUES = (0.2, 0.5, 1.0, 2.0, 5.0)
_SMITH_LIMITS = ((-1.12, 1.12), (-1.12, 1.12))


def _smith_grid(ax, style):
    """Circles of constant r and arcs of constant x, inside the unit circle."""
    f = style.factor
    t = np.linspace(0, 2 * np.pi, 361)
    grid = {"color": style.grid, "linewidth": 0.7 * f, "zorder": 1}
    ax.plot(np.cos(t), np.sin(t), color=style.muted, linewidth=1.0 * f, zorder=2)
    ax.plot([-1, 1], [0, 0], **grid)
    label = {"color": style.muted, "family": style.family, "fontsize": 8 * f, "zorder": 2,
             "clip_on": True}
    for r in _SMITH_VALUES:      # centre (r/(1+r), 0), radius 1/(1+r)
        c, radius = r / (1 + r), 1 / (1 + r)
        ax.plot(c + radius * np.cos(t), radius * np.sin(t), **grid)
        ax.text(c - radius, 0.0, f"{r:g}", ha="right", va="bottom", **label)
    for x in _SMITH_VALUES:      # centre (1, ±1/x), radius 1/x, the part inside |Γ| ≤ 1
        for sign in (1, -1):
            centre = 1 + 1j * sign / x
            arc = centre + (1 / x) * np.exp(1j * t)
            arc = arc[np.abs(arc) <= 1.0 + 1e-9]
            if arc.size:
                order = np.argsort(np.angle(arc - centre))
                ax.plot(arc.real[order], arc.imag[order], **grid)
            g = (1j * sign * x - 1) / (1j * sign * x + 1)
            ax.text(1.07 * g.real, 1.07 * g.imag, _minus(f"{sign * x:+g}j"),
                    ha="center", va="center", **label)
    ax.set_aspect("equal", adjustable="box")
    ax.set_axis_off()


@dataclass(frozen=True)
class SmithChartView(ResultView):
    """S11 on the Smith chart (normalised to Z0); the circles |S11| = constant
    and the markers of the user."""
    key: str = "smith"
    label: str = "Smith chart"
    help: str = "smith_chart"
    kind: str = "plot"
    settings: tuple = (Toggle("points", "Points", False),)

    def available(self, run) -> bool:
        return run is not None and run.is_sweep and (run.path / SWEEP_FILENAME).is_file()

    def rows(self, ctx, point, values):
        data, marks = sweep_of(ctx.run), _marks(ctx)
        rows = []
        several = len(data.port_names) > 1
        for k, name in enumerate(data.port_names):
            prefix = f"{name}: " if several else ""
            for which, i in ((tr("Start"), 0), (tr("Stop"), -1)):
                rows.append((f"{prefix}Z_in, {which} ({_freq(ctx, data.frequencies[i])})",
                             _z_text(data.impedances[i, k])))
        for level in marks.lines:
            g = 10 ** (level / 20)
            rows.append((tr("Circle |S11| = {level}").format(level=_db_text(level)),
                         tr("VSWR {vswr}").format(vswr=format_number((1 + g) / (1 - g), 3))
                         if g < 1 else "—"))
        s11 = data.s11()
        for n, frequency in enumerate(marks.markers, start=1):
            i = nearest_index(data.frequencies, frequency)
            text = ", ".join((f"{name} " if several else "") + _z_text(data.impedances[i, k])
                             + f", {_db_text(20 * math.log10(max(abs(s11[i, k]), 1e-300)))}"
                             for k, name in enumerate(data.port_names))
            rows.append((f"M{n}", f"{_freq(ctx, data.frequencies[i])}: {text}"))
        return rows

    def plot(self, figure, ctx, values):
        from matplotlib.lines import Line2D

        data, style, marks = sweep_of(ctx.run), _style(ctx), _marks(ctx)
        f = style.factor
        divisor, unit = _unit_of(ctx)
        panel = 250 * f if marks.markers else 0.0      # the markers' values, on the right
        ax = _frame(figure, style, tr("Smith chart"), _subtitle(ctx, data), square=True,
                    panel=panel)
        _smith_grid(ax, style)
        t = np.linspace(0, 2 * np.pi, 361)
        for level in marks.lines:      # |S11| = level: a circle around the centre (Z = Z0)
            g = 10 ** (level / 20)
            ax.plot(g * np.cos(t), g * np.sin(t), color=style.muted, linewidth=1.1 * f,
                    linestyle=(0, (4, 3)), zorder=2)
            ax.annotate(_db_text(level), (g * math.cos(math.radians(60)),
                                          g * math.sin(math.radians(60))),
                        xytext=(3 * f, 3 * f), textcoords="offset points", color=style.muted,
                        family=style.family, fontsize=8.5 * f, zorder=6)
        s11 = data.s11()
        n = len(data.port_names)
        handles = []
        for k, name in enumerate(data.port_names):
            colour = style.lines[k % len(style.lines)]
            g = s11[:, k]
            ax.plot(g.real, g.imag, "-", color=colour, linewidth=2.0 * f, zorder=3,
                    marker="o" if values["points"] else None, markersize=3.5 * f)
            # The ends of the sweep: a ring at the start, a square at the stop.
            for i, marker in ((0, "o"), (-1, "s")):
                ax.plot([g[i].real], [g[i].imag], marker, color=colour, markersize=8 * f,
                        markerfacecolor=style.background, markeredgewidth=2 * f, zorder=4)
                ax.annotate(_freq(ctx, data.frequencies[i]), (g[i].real, g[i].imag),
                            xytext=(8 * f, 6 * f), textcoords="offset points", fontsize=8.5 * f,
                            color=style.text, family=style.family, zorder=6)
            handles.append(Line2D([], [], color=colour, linewidth=2.0 * f, label=name))
        for j, curve in enumerate(c for c in _curves_on(ctx) if c.s11 is not None):
            colour = style.lines[(n + j) % len(style.lines)]
            ax.plot(curve.s11.real, curve.s11.imag, "--", color=colour, linewidth=1.6 * f,
                    zorder=2)
            handles.append(Line2D([], [], color=colour, linestyle="--", linewidth=1.6 * f,
                                  label=curve.name))
        # The markers: a ring in its colour and its name on each port's curve;
        # their values beside the chart, one framed block per marker.
        from matplotlib.transforms import offset_copy
        y_offset = 0.0
        for number, frequency in enumerate(marks.markers, start=1):
            colour = style.marker(number)
            i = nearest_index(data.frequencies, frequency)
            for k in range(n):
                point = s11[i, k]
                ax.plot([point.real], [point.imag], "o", markersize=10 * f,
                        markerfacecolor="none", markeredgecolor=colour,
                        markeredgewidth=2.2 * f, zorder=6)
                ax.annotate(f"M{number}", (point.real, point.imag), xytext=(-8 * f, 8 * f),
                            textcoords="offset points", ha="right", va="bottom",
                            color=style.text, family=style.family, fontsize=10 * f,
                            fontweight="bold", zorder=7)
            lines = [f"M{number}   {_freq(ctx, data.frequencies[i])}"]
            for k, name in enumerate(data.port_names):
                g = abs(s11[i, k])
                if n > 1:
                    lines.append(name)
                lines += [f"Z = {_z_text(data.impedances[i, k])}",
                          f"|S11| = {_db_text(20 * math.log10(max(g, 1e-300)))}",
                          tr("VSWR {vswr}").format(vswr=format_number((1 + g) / (1 - g), 3))
                          if g < 1 else tr("VSWR {vswr}").format(vswr="∞")]
            corner = offset_copy(ax.transAxes, fig=figure, x=18 * f + 6 * f,
                                 y=-6 * f - y_offset, units="points")
            figure.text(1.0, 1.0, "\n".join(lines), transform=corner, ha="left", va="top",
                        color=style.text, family=style.family, fontsize=10.5 * f,
                        linespacing=1.45, zorder=7, bbox=_marker_box(style, colour))
            y_offset += (len(lines) * 10.5 * 1.45 + 26) * f
        _apply_limits(ax, marks, *_SMITH_LIMITS)
        _legend(ax, style, handles)
        info = PlotInfo(self.key, ax, "smith", data.frequencies, divisor, unit,
                        [Series(name, data.s11_db()[:, k])
                         for k, name in enumerate(data.port_names)],
                        "dB", -10.0, gamma=s11)
        figure._harmolab_plot = info
        _attach_smith_hover(figure, ax, style, ctx, data, s11)


def _attach_smith_hover(figure, ax, style, ctx, data, s11):
    """The tooltip of the Smith chart: the sweep point nearest the pointer."""
    canvas = figure.canvas
    if canvas is None:
        return
    previous = getattr(figure, "_harmolab_hover", None)
    if previous is not None:
        canvas.mpl_disconnect(previous)
    f = style.factor
    dot, = ax.plot([], [], "o", markersize=9 * f, markerfacecolor="none",
                   markeredgecolor=style.muted, markeredgewidth=1.2 * f, zorder=5)
    note = ax.annotate("", (0, 0), xytext=(12 * f, 12 * f), textcoords="offset points",
                       visible=False, zorder=8, family=style.family, fontsize=9 * f,
                       color=style.text, bbox=_box(style))
    points = s11.T.reshape(-1)          # port by port
    n_f = len(data.frequencies)

    def hide():
        if note.get_visible():
            note.set_visible(False)
            dot.set_data([], [])
            canvas.draw_idle()

    def on_move(event):
        if event.inaxes is not ax or event.xdata is None or event.button is not None:
            hide()
            return
        here = complex(event.xdata, event.ydata)
        i = int(np.nanargmin(np.abs(points - here)))
        port, k = divmod(i, n_f)
        if abs(points[i] - here) > 0.15 * (ax.get_xlim()[1] - ax.get_xlim()[0]) / 2.24:
            hide()
            return
        lines = [_freq(ctx, data.frequencies[k]), f"Z = {_z_text(data.impedances[k, port])}",
                 f"|S11| = {_db_text(20 * math.log10(max(abs(points[i]), 1e-300)))}"]
        if len(data.port_names) > 1:
            lines.insert(0, data.port_names[port])
        dot.set_data([points[i].real], [points[i].imag])
        note.xy = (points[i].real, points[i].imag)
        left = points[i].real > 0.3
        note.set_ha("right" if left else "left")
        note.set_position((-12 * f if left else 12 * f, 12 * f))
        note.set_text("\n".join(lines))
        note.set_visible(True)
        canvas.draw_idle()

    figure._harmolab_hover = canvas.mpl_connect("motion_notify_event", on_move)


SWEEP_VIEWS = (S11View(), InputImpedanceView(), SmithChartView())
