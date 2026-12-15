"""Results of a frequency sweep: |S11| and Z_in against frequency, the Smith chart.

Three ResultViews of kind "plot" (see interface/gui/results.py), shown for a
run of a frequency-sweep study. Their figures follow the far-field cuts: the
interface font, the theme's plot colours (one fixed colour per port, in the
order of the ports; reference curves after them, dashed), a title block in
points, one y axis. Pointing at a curve shows its values at the nearest
frequency of the sweep (a crosshair and a tooltip).

Reference curves (a CST run, a measurement: interface.core.touchstone) come
with the DrawContext (ctx.references); a curve without phase (CST's |S11| in
dB) is drawn on the |S11| plot only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from interface.core.simulation import SWEEP_FILENAME
from interface.core.units import format_frequency, format_number
from interface.gui.fonts import plot_font_family
from interface.gui.i18n import tr
from interface.gui.results import ResultView, Number, Toggle

_cache: dict = {}


def sweep_of(run):
    """The SweepData of `run`, read once per file (kept while it is shown)."""
    file = run.path / SWEEP_FILENAME
    key = (str(file), file.stat().st_mtime_ns if file.exists() else None)
    if key not in _cache:
        _cache.clear()
        _cache[key] = run.sweep_data()
    return _cache[key]


def frequency_unit(f_max: float) -> tuple[float, str]:
    """(divisor, unit) of the frequency axis: kHz, MHz or GHz."""
    for divisor, unit in ((1e9, "GHz"), (1e6, "MHz"), (1e3, "kHz")):
        if f_max >= divisor:
            return divisor, unit
    return 1.0, "Hz"


def _minus(text: str) -> str:
    return text.replace("-", "−")


def _db_text(value: float) -> str:
    return _minus(f"{format_number(value, 4)} dB") if math.isfinite(value) else "−∞ dB"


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


def _style(ctx) -> _Style:
    from matplotlib.colors import to_rgba
    colours = ctx.colours
    return _Style(plot_font_family(), to_rgba(colours["text"]), to_rgba(colours["text"], 0.68),
                  colours["plot_background"], colours["plot_grid"], tuple(colours["plot_lines"]),
                  ctx.factor)


def _frame(figure, style: _Style, title: str, subtitle: str, square: bool = False):
    """The axes under a title block; margins in points, so that the text keeps
    its room at any size (the window draws the plot again when resized)."""
    from matplotlib.transforms import offset_copy

    f = style.factor
    figure.patch.set_facecolor(style.background)
    width, height = figure.get_size_inches() * 72.0
    left, right, top, bottom = 74 * f, 24 * f, 70 * f, 54 * f
    if square:   # the Smith chart: a circle, centred in the room left
        room_w, room_h = width - 2 * right, height - top - bottom
        side = max(min(room_w, room_h), 40.0)
        rect = ((width - side) / 2 / width, bottom / height, side / width, side / height)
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
        for label in ax.get_xticklabels() + ax.get_yticklabels():
            label.set_family(style.family)
    return ax


def _axis_labels(ax, style, x, y):
    f = style.factor
    ax.set_xlabel(x, color=style.text, family=style.family, fontsize=10.5 * f)
    ax.set_ylabel(y, color=style.text, family=style.family, fontsize=10.5 * f)
    ax.xaxis.set_major_formatter(_tick_formatter())
    ax.yaxis.set_major_formatter(_tick_formatter())
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_family(style.family)


def _tick_formatter():
    from matplotlib.ticker import FuncFormatter
    return FuncFormatter(lambda value, _pos: _minus(f"{value:g}"))


def _legend(ax, style, handles):
    """A legend for two series or more (none for one)."""
    if len(handles) < 2:
        return
    f = style.factor
    legend = ax.legend(handles=handles, loc="best", frameon=True, fontsize=9 * f,
                       prop={"family": style.family, "size": 9 * f})
    legend.get_frame().set_facecolor(style.background)
    legend.get_frame().set_edgecolor(style.grid)
    legend.get_frame().set_linewidth(0.7 * f)
    for text in legend.get_texts():
        text.set_color(style.text)


def _subtitle(ctx, data) -> str:
    f = data.frequencies
    parts = [tr("{start} to {stop}, {points} frequencies").format(
        start=format_frequency(f[0]), stop=format_frequency(f[-1]), points=len(f)),
        f"Z0 = {format_number(data.reference_impedance)} Ω"]
    if len(data.port_names) > 1:
        parts.append(tr("active impedances (every port fed)"))
    return "  ·  ".join(parts)


# ------------------------------------------------------------------ hover

def detach_hover(figure) -> None:
    """Disconnect the tooltip of the plot `figure` showed (before it is cleared)."""
    cid = getattr(figure, "_harmolab_hover", None)
    if cid is not None and figure.canvas is not None:
        figure.canvas.mpl_disconnect(cid)
    figure._harmolab_hover = None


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
                       va="bottom", ha="left", visible=False, zorder=7,
                       family=style.family, fontsize=9 * f, color=style.text,
                       bbox={"boxstyle": "round,pad=0.4", "facecolor": style.background,
                             "edgecolor": style.grid, "linewidth": 0.7 * f})

    def on_move(event):
        if event.inaxes is not ax or event.xdata is None:
            if line.get_visible():
                line.set_visible(False)
                note.set_visible(False)
                canvas.draw_idle()
            return
        k = int(np.argmin(np.abs(x_values - event.xdata)))
        line.set_xdata([x_values[k], x_values[k]])
        note.xy = (x_values[k], event.ydata)
        # Keep the tooltip inside the axes: to the left of the line on the right half.
        right_half = event.x > ax.bbox.x0 + 0.6 * ax.bbox.width
        note.set_ha("right" if right_half else "left")
        note.set_position((-10 * f if right_half else 10 * f, 10 * f))
        note.set_text("\n".join([f"{_minus(f'{x_values[k]:.6g}')} {unit}"] + rows_at(k)))
        line.set_visible(True)
        note.set_visible(True)
        canvas.draw_idle()

    figure._harmolab_hover = canvas.mpl_connect("motion_notify_event", on_move)


# ------------------------------------------------------------------ |S11|

def _references_on(ctx, values):
    return list(ctx.references or ()) if values.get("references", True) else []


@dataclass(frozen=True)
class S11View(ResultView):
    """|S11| in dB against frequency, the matching level and the band below it."""
    key: str = "s11"
    label: str = "|S11| (dB)"
    kind: str = "plot"
    settings: tuple = (
        Number("level", "Matching level", -10.0, -60.0, -0.5, 1, "dB"),
        Toggle("band", "Band", True),
        Toggle("points", "Points", False),
        Toggle("references", "Reference curves", True),
    )

    def available(self, run) -> bool:
        return run is not None and run.is_sweep and (run.path / SWEEP_FILENAME).is_file()

    def rows(self, ctx, point, values):
        data = sweep_of(ctx.run)
        rows = []
        for k, name in enumerate(data.port_names):
            prefix = f"{name}: " if len(data.port_names) > 1 else ""
            f_min, s_min = data.minimum(k)
            rows.append((f"{prefix}{tr('Minimum of |S11|')}",
                         tr("{value} at {frequency}").format(value=_db_text(s_min),
                                                              frequency=format_frequency(f_min))))
            bands = data.bands_below(k, values["level"])
            label = f"{prefix}{tr('Band below {level}').format(level=_db_text(values['level']))}"
            if not bands:
                rows.append((label, tr("none on the sweep")))
            for lo, hi in bands:
                centre = 0.5 * (lo + hi)
                rows.append((label, tr("{low} to {high} ({width}, {percent} %)").format(
                    low=format_frequency(lo), high=format_frequency(hi),
                    width=format_frequency(hi - lo),
                    percent=format_number(100 * (hi - lo) / centre, 3))))
        for reference in _references_on(ctx, values):
            k = int(np.nanargmin(reference.s11_db))
            rows.append((tr("Reference {name}").format(name=reference.name),
                         tr("minimum {value} at {frequency}").format(
                             value=_db_text(float(reference.s11_db[k])),
                             frequency=format_frequency(float(reference.frequencies[k])))))
        return rows

    def plot(self, figure, ctx, values):
        from matplotlib.lines import Line2D

        data, style = sweep_of(ctx.run), _style(ctx)
        f = style.factor
        references = _references_on(ctx, values)
        divisor, unit = frequency_unit(data.frequencies[-1])
        ax = _frame(figure, style, "|S11|", _subtitle(ctx, data))
        s11_db = data.s11_db()
        handles = []
        for k, name in enumerate(data.port_names):
            colour = style.lines[k % len(style.lines)]
            x = data.frequencies / divisor
            ax.plot(x, s11_db[:, k], "-", color=colour, linewidth=2.0 * f,
                    marker="o" if values["points"] else None, markersize=4 * f, zorder=3,
                    solid_joinstyle="round")
            handles.append(Line2D([], [], color=colour, linewidth=2.0 * f, label=name))
            if values["band"]:
                for lo, hi in data.bands_below(k, values["level"]):
                    ax.axvspan(lo / divisor, hi / divisor, color=colour, alpha=0.10, linewidth=0,
                               zorder=1)
            f_min, s_min = data.minimum(k)
            if math.isfinite(s_min):
                ax.plot([f_min / divisor], [s_min], "o", color=colour, markersize=8 * f,
                        markeredgecolor=style.background, markeredgewidth=2 * f, zorder=4)
                ax.annotate(f"{_db_text(s_min)}\n{format_frequency(f_min)}",
                            (f_min / divisor, s_min), xytext=(8 * f, -4 * f),
                            textcoords="offset points", va="top", ha="left", color=style.text,
                            family=style.family, fontsize=9 * f, zorder=6)
        n = len(data.port_names)
        for j, reference in enumerate(references):
            colour = style.lines[(n + j) % len(style.lines)]
            ax.plot(reference.frequencies / divisor, reference.s11_db, "--", color=colour,
                    linewidth=1.6 * f, zorder=2)
            handles.append(Line2D([], [], color=colour, linestyle="--", linewidth=1.6 * f,
                                  label=reference.name))
        ax.axhline(values["level"], color=style.muted, linewidth=1.0 * f, linestyle=(0, (4, 3)),
                   zorder=2)
        ax.annotate(_db_text(values["level"]), (1.0, values["level"]),
                    xycoords=("axes fraction", "data"), xytext=(-4 * f, 3 * f),
                    textcoords="offset points", ha="right", va="bottom", color=style.muted,
                    family=style.family, fontsize=8.5 * f)
        ax.set_xlim(data.frequencies[0] / divisor, data.frequencies[-1] / divisor)
        finite = s11_db[np.isfinite(s11_db)]
        low = min(float(finite.min()) if finite.size else -40.0, values["level"])
        ax.set_ylim(top=max(0.0, float(finite.max()) if finite.size else 0.0) + 1.0,
                    bottom=math.floor((low - 3.0) / 5.0) * 5.0)
        _axis_labels(ax, style, tr("Frequency ({unit})").format(unit=unit), "|S11| (dB)")
        _legend(ax, style, handles)

        def rows_at(k):
            return [f"{name}: {_db_text(s11_db[k, i])}" if n > 1 else _db_text(s11_db[k, i])
                    for i, name in enumerate(data.port_names)]
        attach_hover(figure, ax, style, data.frequencies, divisor, unit, rows_at)


# ------------------------------------------------------------------ Z_in

def resonances(frequencies, reactance) -> list[float]:
    """Frequencies where X changes sign (linear interpolation): the resonances."""
    out = []
    for k in range(len(frequencies) - 1):
        x0, x1 = reactance[k], reactance[k + 1]
        if not (math.isfinite(x0) and math.isfinite(x1)):
            continue
        if x0 == 0:
            out.append(float(frequencies[k]))
        elif x0 * x1 < 0:
            f0, f1 = frequencies[k], frequencies[k + 1]
            out.append(float(f0 - x0 * (f1 - f0) / (x1 - x0)))
    if len(reactance) and reactance[-1] == 0:
        out.append(float(frequencies[-1]))
    return out


@dataclass(frozen=True)
class InputImpedanceView(ResultView):
    """R_in and X_in against frequency, on one axis (Ω); the resonances (X = 0)."""
    key: str = "input_impedance"
    label: str = "Input impedance Z_in"
    kind: str = "plot"
    settings: tuple = (Toggle("points", "Points", False),)

    def available(self, run) -> bool:
        return run is not None and run.is_sweep and (run.path / SWEEP_FILENAME).is_file()

    def rows(self, ctx, point, values):
        data = sweep_of(ctx.run)
        rows = []
        for k, name in enumerate(data.port_names):
            prefix = f"{name}: " if len(data.port_names) > 1 else ""
            z = data.impedances[:, k]
            found = resonances(data.frequencies, z.imag)
            label = f"{prefix}{tr('Resonance (X = 0)')}"
            if not found:
                rows.append((label, tr("none on the sweep")))
            for frequency in found:
                r = float(np.interp(frequency, data.frequencies, z.real))
                rows.append((label, tr("{frequency}, R = {r} Ω").format(
                    frequency=format_frequency(frequency), r=format_number(r, 4))))
        return rows

    def plot(self, figure, ctx, values):
        from matplotlib.lines import Line2D

        data, style = sweep_of(ctx.run), _style(ctx)
        f = style.factor
        divisor, unit = frequency_unit(data.frequencies[-1])
        ax = _frame(figure, style, "Z_in = R_in + j X_in", _subtitle(ctx, data))
        x = data.frequencies / divisor
        n = len(data.port_names)
        handles = []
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
            for frequency in resonances(data.frequencies, z.imag):
                ax.plot([frequency / divisor], [0.0], "o", color=colours[1], markersize=8 * f,
                        markeredgecolor=style.background, markeredgewidth=2 * f, zorder=4)
        ax.axhline(0.0, color=style.muted, linewidth=0.9 * f, zorder=2)
        ax.set_xlim(x[0], x[-1])
        _axis_labels(ax, style, tr("Frequency ({unit})").format(unit=unit), tr("Impedance (Ω)"))
        _legend(ax, style, handles)

        def rows_at(k):
            out = []
            for i, name in enumerate(data.port_names):
                z = data.impedances[k, i]
                text = _minus(f"{format_number(z.real, 4)} {'+' if z.imag >= 0 else '-'} "
                              f"j{format_number(abs(z.imag), 4)} Ω")
                out.append(f"{name}: {text}" if n > 1 else text)
            return out
        attach_hover(figure, ax, style, data.frequencies, divisor, unit, rows_at)


# ------------------------------------------------------------------ Smith chart

_SMITH_VALUES = (0.2, 0.5, 1.0, 2.0, 5.0)


def _smith_grid(ax, style):
    """Circles of constant r and arcs of constant x, inside the unit circle."""
    f = style.factor
    t = np.linspace(0, 2 * np.pi, 361)
    grid = {"color": style.grid, "linewidth": 0.7 * f, "zorder": 1}
    ax.plot(np.cos(t), np.sin(t), color=style.muted, linewidth=1.0 * f, zorder=2)
    ax.plot([-1, 1], [0, 0], **grid)
    label = {"color": style.muted, "family": style.family, "fontsize": 8 * f, "zorder": 2}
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
            # The label where the arc meets the unit circle: Γ = (jx - 1) / (jx + 1).
            g = (1j * sign * x - 1) / (1j * sign * x + 1)
            ax.text(1.07 * g.real, 1.07 * g.imag, _minus(f"{sign * x:+g}j"),
                    ha="center", va="center", **label)
    ax.set_xlim(-1.12, 1.12)
    ax.set_ylim(-1.12, 1.12)
    ax.set_aspect("equal")
    ax.set_axis_off()


@dataclass(frozen=True)
class SmithChartView(ResultView):
    """S11 on the Smith chart (normalised to Z0); the circle |S11| = matching level."""
    key: str = "smith"
    label: str = "Smith chart"
    kind: str = "plot"
    settings: tuple = (
        Number("level", "Matching level", -10.0, -60.0, -0.5, 1, "dB"),
        Toggle("points", "Points", False),
        Toggle("references", "Reference curves", True),
    )

    def available(self, run) -> bool:
        return run is not None and run.is_sweep and (run.path / SWEEP_FILENAME).is_file()

    def rows(self, ctx, point, values):
        data = sweep_of(ctx.run)
        rows = []
        for k, name in enumerate(data.port_names):
            prefix = f"{name}: " if len(data.port_names) > 1 else ""
            for which, i in ((tr("Start"), 0), (tr("Stop"), -1)):
                z = data.impedances[i, k]
                rows.append((f"{prefix}Z_in, {which} ({format_frequency(data.frequencies[i])})",
                             _minus(f"{format_number(z.real, 4)} "
                                    f"{'+' if z.imag >= 0 else '-'} j{format_number(abs(z.imag), 4)} Ω")))
        return rows

    def plot(self, figure, ctx, values):
        from matplotlib.lines import Line2D

        data, style = sweep_of(ctx.run), _style(ctx)
        f = style.factor
        ax = _frame(figure, style, tr("Smith chart"), _subtitle(ctx, data), square=True)
        _smith_grid(ax, style)
        level = 10 ** (values["level"] / 20)
        t = np.linspace(0, 2 * np.pi, 361)
        ax.plot(level * np.cos(t), level * np.sin(t), color=style.muted, linewidth=1.0 * f,
                linestyle=(0, (4, 3)), zorder=2)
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
                ax.annotate(format_frequency(data.frequencies[i]), (g[i].real, g[i].imag),
                            xytext=(8 * f, 6 * f), textcoords="offset points", fontsize=8.5 * f,
                            color=style.text, family=style.family, zorder=6)
            handles.append(Line2D([], [], color=colour, linewidth=2.0 * f, label=name))
        for j, reference in enumerate(r for r in _references_on(ctx, values) if r.s11 is not None):
            colour = style.lines[(n + j) % len(style.lines)]
            ax.plot(reference.s11.real, reference.s11.imag, "--", color=colour,
                    linewidth=1.6 * f, zorder=2)
            handles.append(Line2D([], [], color=colour, linestyle="--", linewidth=1.6 * f,
                                  label=reference.name))
        _legend(ax, style, handles)
        _attach_smith_hover(figure, ax, style, data, s11)


def _attach_smith_hover(figure, ax, style, data, s11):
    """The tooltip of the Smith chart: the sweep point nearest the pointer."""
    canvas = figure.canvas
    if canvas is None:
        return
    previous = getattr(figure, "_harmolab_hover", None)
    if previous is not None:
        canvas.mpl_disconnect(previous)
    f = style.factor
    dot, = ax.plot([], [], "o", markersize=9 * f, markerfacecolor="none",
                   markeredgecolor=style.text, markeredgewidth=1.2 * f, zorder=5)
    note = ax.annotate("", (0, 0), xytext=(12 * f, 12 * f), textcoords="offset points",
                       visible=False, zorder=7, family=style.family, fontsize=9 * f,
                       color=style.text,
                       bbox={"boxstyle": "round,pad=0.4", "facecolor": style.background,
                             "edgecolor": style.grid, "linewidth": 0.7 * f})
    points = s11.T.reshape(-1)          # port by port
    n_f = len(data.frequencies)

    def on_move(event):
        if event.inaxes is not ax or event.xdata is None:
            if note.get_visible():
                note.set_visible(False)
                dot.set_data([], [])
                canvas.draw_idle()
            return
        here = complex(event.xdata, event.ydata)
        i = int(np.nanargmin(np.abs(points - here)))
        port, k = divmod(i, n_f)
        if abs(points[i] - here) > 0.15:
            if note.get_visible():
                note.set_visible(False)
                dot.set_data([], [])
                canvas.draw_idle()
            return
        z = data.impedances[k, port]
        lines = [format_frequency(data.frequencies[k]),
                 _minus(f"Z = {format_number(z.real, 4)} {'+' if z.imag >= 0 else '-'} "
                        f"j{format_number(abs(z.imag), 4)} Ω"),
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
