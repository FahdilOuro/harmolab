"""Results of a run, shown from the Results branch of the project tree.

As in the navigation tree of CST, every result of a run is an item of the
tree: selecting it shows it in the 3-D view, its values in the Properties
panel, and its display settings (colour map, scale, range...) in the Result
tool bar above the view, which appears only while a result is selected.

Each kind of result is a ResultView: a label for the tree, display settings
described as data (Choice, Toggle, Number: the window builds the tool bar from
them), the rows of the Properties panel, and a function that draws it: in the
3-D view (kind "3d": draw(plotter, ...)) or as a Matplotlib figure that takes
the place of the 3-D view while the result is shown (kind "plot": plot(figure,
...)), as CST's 1-D plots. A new result is one more ResultView in
RESULT_VIEWS; the window needs no other change.

Labels are English and shown through interface.gui.i18n.tr (the French texts
are in translations_fr.py). The settings are an application preference, one
set per kind of result, remembered by the window (QSettings).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from interface.core.simulation import CURRENT_FILENAME, FAR_FIELD_FILENAME
from interface.core.units import format_frequency, format_number
from interface.gui.fonts import plot_font_family
from interface.gui.i18n import tr
from interface.gui.mesh_view import COLORMAPS, DEFAULT_COLORMAP, colormap, to_polydata


# ------------------------------------------------------------------ settings

@dataclass(frozen=True)
class Choice:
    """One value among `options` (value -> English label): a combo box."""
    key: str
    label: str
    options: dict
    default: str
    enabled: Callable[[dict], bool] | None = None   # from the other values; None: always

    def check(self, value):
        return value if value in self.options else self.default


@dataclass(frozen=True)
class Toggle:
    """On or off: a check box."""
    key: str
    label: str
    default: bool
    enabled: Callable[[dict], bool] | None = None

    def check(self, value):
        return value if isinstance(value, bool) else self.default


@dataclass(frozen=True)
class Number:
    """A number in [minimum, maximum]: a spin box."""
    key: str
    label: str
    default: float
    minimum: float
    maximum: float
    decimals: int = 2
    suffix: str = ""
    enabled: Callable[[dict], bool] | None = None

    def check(self, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return self.default
        return float(min(max(value, self.minimum), self.maximum))


@dataclass
class DrawContext:
    """What a result view needs to draw itself, besides its settings."""
    mesh: object                 # interface.core.SurfaceMesh
    run: object                  # interface.core.simulation.Run
    colours: dict                # interface.gui.theme.view3d_colours
    show_edges: bool = True
    colour_bar: bool = True      # an exported image may leave it out
    factor: float = 1.0          # line widths and text sizes (exported images)
    scale: float = 1.0           # a length for glyphs (mesh_view.view_scale)
    references: tuple = ()       # imported curves shown (interface.core.touchstone.ReferenceCurve)
    marks: object = None         # what the user added to the plot (sweep_results.PlotMarks)
    frequency_unit: str = "MHz"  # unit the frequencies are shown in (the project's)


# ------------------------------------------------------------------ result views

@dataclass(frozen=True)
class ResultView:
    """A kind of result: subclasses give label, settings, rows and draw (or plot)."""
    key: str
    label: str
    settings: tuple = field(default_factory=tuple)
    kind: str = "3d"             # "3d": draw() in the 3-D view; "plot": plot() a figure
    help: str = "index"          # its help page (a topic of interface.gui.help.TOPICS)

    def available(self, run) -> bool:
        """True if `run` holds this result."""
        raise NotImplementedError

    def values(self, stored: dict | None = None) -> dict:
        """The settings: `stored` ones that are valid, defaults for the others."""
        stored = stored or {}
        return {s.key: s.check(stored.get(s.key, s.default)) for s in self.settings}

    def rows(self, ctx: DrawContext, point: Callable, values: dict) -> list[tuple[str, str]]:
        """Rows of the Properties panel; `point` formats a point in metres."""
        return []

    def draw(self, plotter, ctx: DrawContext, values: dict) -> None:
        raise NotImplementedError

    def plot(self, figure, ctx: DrawContext, values: dict) -> None:
        """Draw a "plot" result into a Matplotlib Figure (ctx.colours: theme)."""
        raise NotImplementedError

    def has_colour_bar(self, values: dict) -> bool:
        return False


# Scales of a magnitude: linear, or dB relative to the maximum (0 dB).
SCALES = {"linear": "Linear", "db": "dB"}
RANGES = {"auto": "Automatic", "fixed": "Fixed"}


def _is_db(values):
    return values["scale"] == "db"


def _fixed_linear(values):
    return values["scale"] == "linear" and values["range"] == "fixed"


@dataclass(frozen=True)
class SurfaceCurrentView(ResultView):
    """|J| per triangle, from surface_current.npy of the run (A/m, peak)."""
    key: str = "surface_current"
    label: str = "Surface current |J|"
    help: str = "surface_current"
    settings: tuple = (
        Choice("colormap", "Colour map", COLORMAPS, DEFAULT_COLORMAP),
        Choice("scale", "Scale", SCALES, "linear"),
        Number("dynamic_range", "Dynamic range", 40.0, 5.0, 200.0, 0, "dB", enabled=_is_db),
        Choice("range", "Range", RANGES, "auto", enabled=lambda v: not _is_db(v)),
        Number("minimum", "Min", 0.0, 0.0, 1e9, 3, "A/m", enabled=_fixed_linear),
        Number("maximum", "Max", 1.0, 0.0, 1e9, 3, "A/m", enabled=_fixed_linear),
        Toggle("smooth", "Smooth", False),
        Toggle("colour_bar", "Colour bar", True),
    )

    def available(self, run) -> bool:
        return run is not None and (run.path / CURRENT_FILENAME).is_file()

    @staticmethod
    def scalars(density: np.ndarray, values: dict) -> tuple[np.ndarray, str, tuple]:
        """What is coloured: (values per triangle, title of the colour bar,
        colour range). In dB: 20 log10(|J| / max), a field amplitude, clipped
        at minus the dynamic range."""
        density = np.asarray(density, dtype=float)
        if values["scale"] == "db":
            floor = -values["dynamic_range"]
            peak = float(np.max(density)) if density.size else 0.0
            with np.errstate(divide="ignore", invalid="ignore"):
                db = 20 * np.log10(density / peak) if peak > 0 else np.full_like(density, floor)
            return np.clip(np.nan_to_num(db, nan=floor, neginf=floor), floor, 0.0), "J (dB)", \
                (floor, 0.0)
        if values["range"] == "fixed":
            low, high = values["minimum"], values["maximum"]
            if high <= low:
                high = low + 1e-12
            return density, "J (A/m)", (low, high)
        low, high = float(np.min(density)), float(np.max(density))
        return density, "J (A/m)", (low, high if high > low else low + 1e-12)

    def rows(self, ctx, point, values):
        density = ctx.run.surface_current()
        centres = ctx.mesh.points[ctx.mesh.triangles].mean(axis=1)
        peak = int(np.argmax(density))
        return [
            (tr("Quantity"), tr("Surface current density |J| (peak), per triangle")),
            (tr("Maximum"), f"{format_number(float(density[peak]), 4)} A/m"),
            (tr("Minimum"), f"{format_number(float(np.min(density)), 4)} A/m"),
            (tr("Mean"), f"{format_number(float(np.mean(density)), 4)} A/m"),
            (tr("Location of the maximum"), point(centres[peak])),
        ]

    def draw(self, plotter, ctx, values):
        data, title, clim = self.scalars(ctx.run.surface_current(), values)
        polydata = to_polydata(ctx.mesh)
        polydata.cell_data[title] = data
        if values["smooth"]:
            polydata = polydata.cell_data_to_point_data()
        colour_bar = ctx.colour_bar and values["colour_bar"]
        plotter.add_mesh(
            polydata, scalars=title, cmap=colormap(values["colormap"]), clim=clim,
            show_edges=ctx.show_edges, edge_color=ctx.colours["edges"],
            line_width=0.5 * ctx.factor, show_scalar_bar=colour_bar,
            scalar_bar_args={"title": title, "color": ctx.colours["text"],
                             "fmt": "%.3g" if values["scale"] == "linear" else "%.0f",
                             "vertical": True,
                             "title_font_size": round(16 * ctx.factor),
                             "label_font_size": round(14 * ctx.factor),
                             "position_x": 0.86, "position_y": 0.1, "height": 0.7})

    def has_colour_bar(self, values):
        return values["colour_bar"]


# ------------------------------------------------------------------ far field

QUANTITIES = {"directivity": "Directivity", "gain": "Gain", "realized_gain": "Realized gain"}
POLARISATIONS = {"total": "Total", "theta": "Theta component", "phi": "Phi component",
                 "rhcp": "RHCP", "lhcp": "LHCP"}
# Short names for colour bars and axes (VTK's font has no Greek letters).
_SYMBOLS = {"directivity": "D", "gain": "G", "realized_gain": "Gr"}
_SUFFIXES = {"total": "", "theta": " theta", "phi": " phi", "rhcp": " RHCP", "lhcp": " LHCP"}

_pattern_cache: dict = {}


def far_field_of(run):
    """The FarFieldPattern of `run`, read once per file (kept while it is shown)."""
    file = run.path / FAR_FIELD_FILENAME
    key = (str(file), file.stat().st_mtime_ns)
    if key not in _pattern_cache:
        _pattern_cache.clear()
        _pattern_cache[key] = run.far_field_pattern()
    return _pattern_cache[key]


def reference_power(run, pattern, quantity) -> float:
    """The power the intensity is compared with: 4 pi U / P is the quantity.

    directivity: P_rad, radiated (the integral of U); gain: P_in, accepted by
    the ports (IEEE gain, which includes the losses); realized gain: the
    power available from sources of internal impedance Z0, sum of P_in /
    (1 - |S_pp|^2) over the ports (the active reflection of each port), so
    that it also counts the mismatch.
    """
    if quantity == "directivity":
        return pattern.radiated_power
    if quantity == "gain":
        return run.accepted_power
    total = 0.0
    for port in run.ports:
        transmitted = 1.0 - abs(port.s11) ** 2
        if transmitted <= 0:
            return math.nan
        total += port.power / transmitted
    return total


def pattern_title(values, db: bool) -> str:
    """D (dBi), G theta (dBi), Gr RHCP (dBic), ... for colour bars and axes."""
    name = _SYMBOLS[values["quantity"]] + _SUFFIXES[values["component"]]
    if not db:
        return name
    return f"{name} ({'dBic' if values['component'] in ('rhcp', 'lhcp') else 'dBi'})"


def to_display(linear, values):
    """(values, (low, high)) as shown: dB floored at the dynamic range below the
    maximum, or linear from 0 to the maximum."""
    linear = np.asarray(linear, dtype=float)
    top_linear = float(np.nanmax(linear)) if linear.size else 0.0
    if values["scale"] == "db":
        with np.errstate(divide="ignore", invalid="ignore"):
            db = 10 * np.log10(linear)
        top = 10 * math.log10(top_linear) if top_linear > 0 else 0.0
        floor = top - values["dynamic_range"]
        return np.clip(np.nan_to_num(db, nan=floor, neginf=floor), floor, top), (floor, top)
    return linear, (0.0, top_linear if top_linear > 0 else 1.0)


def _db(value: float) -> str:
    return f"{format_number(10 * math.log10(value), 4)} dBi" if value > 0 else "—"


def _far_field_rows(ctx) -> list[tuple[str, str]]:
    """Powers, efficiency and maxima: rows shared by the far-field results."""
    run = ctx.run
    pattern = far_field_of(run)
    p_rad, p_in = pattern.radiated_power, run.accepted_power
    d_max, theta, phi = pattern.max_directivity()
    rows = [
        (tr("Radiated power P_rad"), f"{format_number(p_rad, 4)} W"),
        (tr("Accepted power P_in"), f"{format_number(p_in, 4)} W"),
        (tr("P_rad / P_in"), f"{format_number(100 * p_rad / p_in, 4)} %" if p_in > 0 else "—"),
        (tr("Maximum directivity"), tr("{value} at θ = {theta}°, φ = {phi}°").format(
            value=_db(d_max), theta=format_number(math.degrees(theta), 3),
            phi=format_number(math.degrees(phi), 3))),
    ]
    for quantity, label in (("gain", tr("Maximum gain")),
                            ("realized_gain", tr("Maximum realized gain"))):
        reference = reference_power(run, pattern, quantity)
        value = d_max * p_rad / reference if reference > 0 else math.nan
        rows.append((label, _db(value) if math.isfinite(value) else "—"))
    return rows


def _far_field_settings(dynamic_range: float) -> tuple:
    return (
        Choice("quantity", "Quantity", QUANTITIES, "directivity"),
        Choice("component", "Polarisation", POLARISATIONS, "total"),
        Choice("scale", "Scale", SCALES, "db"),
        Number("dynamic_range", "Dynamic range", dynamic_range, 5.0, 200.0, 0, "dB",
               enabled=_is_db),
    )


@dataclass(frozen=True)
class FarField3DView(ResultView):
    """The radiation pattern as a surface around the antenna, as CST's 3-D far field:
    the distance from the centre and the colour give the quantity."""
    key: str = "far_field_3d"
    label: str = "Far-field pattern (3D)"
    help: str = "far_field"
    settings: tuple = _far_field_settings(30.0) + (
        # Viridis: saturated up to the maximum (HarmoLab's map ends near white,
        # which washes out the lobes) and without the orange of the ports.
        Choice("colormap", "Colour map", COLORMAPS, "viridis"),
        Number("size", "Size", 1.0, 0.1, 10.0, 1, "×"),
        Number("opacity", "Opacity", 0.9, 0.1, 1.0, 2),
        Toggle("antenna", "Antenna", True),
        Toggle("colour_bar", "Colour bar", True),
    )

    def available(self, run) -> bool:
        return run is not None and (run.path / FAR_FIELD_FILENAME).is_file()

    def rows(self, ctx, point, values):
        return _far_field_rows(ctx)

    def surface(self, ctx, values):
        """The pattern surface (pyvista.StructuredGrid) with its values, the
        title of its colour bar and their range."""
        import pyvista as pv
        from harmolab.efield.far_field import spherical_basis

        pattern = far_field_of(ctx.run)
        reference = reference_power(ctx.run, pattern, values["quantity"])
        linear = 4 * np.pi * pattern.intensity(values["component"]) / reference
        data, (low, high) = to_display(linear, values)
        # Close the surface: phi = 360 deg is phi = 0.
        data = np.concatenate([data, data[:, :1]], axis=1)
        phi = np.append(pattern.phi, 2 * np.pi)
        radius = (data - low) / (high - low) if high > low else np.zeros_like(data)
        lo, hi = ctx.mesh.bounding_box()
        size = values["size"] * 0.5 * float(np.linalg.norm(hi - lo))
        r_hat, *_ = spherical_basis(*np.meshgrid(pattern.theta, phi, indexing="ij"))
        x, y, z = (0.5 * (lo[i] + hi[i]) + size * radius * r_hat[i] for i in range(3))
        grid = pv.StructuredGrid(x, y, z)
        title = pattern_title(values, values["scale"] == "db")
        grid.point_data[title] = data.ravel(order="F")
        return grid, title, (low, high)

    def draw(self, plotter, ctx, values):
        if values["antenna"]:
            plotter.add_mesh(to_polydata(ctx.mesh), scalars="colour", rgb=True,
                             show_scalar_bar=False, show_edges=ctx.show_edges,
                             edge_color=ctx.colours["edges"], line_width=0.5 * ctx.factor)
        grid, title, clim = self.surface(ctx, values)
        colour_bar = ctx.colour_bar and values["colour_bar"]
        plotter.add_mesh(
            grid, scalars=title, cmap=colormap(values["colormap"]), clim=clim,
            opacity=values["opacity"], smooth_shading=True, ambient=0.25, specular=0.15,
            show_scalar_bar=colour_bar,
            scalar_bar_args={"title": title, "color": ctx.colours["text"],
                             "fmt": "%.1f" if values["scale"] == "db" else "%.3g",
                             "vertical": True,
                             "title_font_size": round(16 * ctx.factor),
                             "label_font_size": round(14 * ctx.factor),
                             "position_x": 0.86, "position_y": 0.1, "height": 0.7})

    def has_colour_bar(self, values):
        return values["colour_bar"]


# The principal cuts, in the order of the tool bar: setting key -> (cut, label).
CUT_SETTINGS = {"cut_phi0": ("phi=0", "φ = 0° (xz)"), "cut_phi90": ("phi=90", "φ = 90° (yz)"),
                "cut_theta90": ("theta=90", "θ = 90° (xy)")}
# Short names of the cuts, in the plots and the Properties panel (no words: no translation).
CUT_NAMES = {"phi=0": "φ = 0°", "phi=90": "φ = 90°", "theta=90": "θ = 90°"}


def selected_cuts(values) -> list[str]:
    """The cuts ticked in `values`, in the order of CUT_SETTINGS (phi = 0 if none)."""
    cuts = [cut for key, (cut, _) in CUT_SETTINGS.items() if values.get(key)]
    return cuts or ["phi=0"]


def _cut_toggle(key: str, label: str, default: bool) -> Toggle:
    """A cut that can be added to the plot; the last one ticked cannot be removed."""
    def enabled(values):
        return not (values[key] and sum(bool(values[k]) for k in CUT_SETTINGS) == 1)
    return Toggle(key, label, default, enabled=enabled)


def main_lobe(angles_deg, linear):
    """(maximum, its angle, -3 dB width in degrees) of a cut sampled over a full
    circle (the last sample repeats the first). The width is between the
    half-power points around the maximum, linearly interpolated; None if the
    cut never falls to half power."""
    values = np.asarray(linear, float)[:-1]
    angles = np.asarray(angles_deg, float)[:-1]
    n = values.size
    peak = int(np.argmax(values))
    half = values[peak] / 2
    step = angles[1] - angles[0]

    def crossing(direction):
        for i in range(1, n):
            j = (peak + direction * i) % n
            if values[j] < half:
                previous = values[(j - direction) % n]
                fraction = (previous - half) / (previous - values[j])
                return (i - 1 + fraction) * step
        return None

    left, right = crossing(-1), crossing(1)
    width = None if left is None or right is None else left + right
    return float(values[peak]), float(angles[peak]), width


@dataclass(frozen=True)
class Curve:
    """One curve of the polar plot: a component of the pattern on a cut."""
    cut: str
    component: str
    name: str                  # D, D theta, ... (pattern_title without unit)
    angles: np.ndarray         # degrees, over a full circle
    linear: np.ndarray         # 4 pi U / P_reference


@dataclass(frozen=True)
class PolarCutsView(ResultView):
    """Principal cuts of the pattern on polar axes, as CST's far-field cuts;
    several cuts can be drawn together (the E and H planes, ...)."""
    key: str = "polar_cuts"
    label: str = "Far-field cuts (polar)"
    help: str = "far_field"
    kind: str = "plot"
    settings: tuple = tuple(_cut_toggle(key, label, cut != "theta=90")
                            for key, (cut, label) in CUT_SETTINGS.items()) \
        + _far_field_settings(40.0) + (Toggle("components", "Theta and phi", False),
                                       Toggle("guide", "Angle guide", True))

    def available(self, run) -> bool:
        return run is not None and (run.path / FAR_FIELD_FILENAME).is_file()

    def curves(self, ctx, values) -> list[Curve]:
        """For each cut ticked: the component chosen, and with "Theta and phi"
        the two linear components."""
        pattern = far_field_of(ctx.run)
        reference = reference_power(ctx.run, pattern, values["quantity"])
        components = [values["component"]]
        if values["components"]:
            components += [c for c in ("theta", "phi") if c != values["component"]]
        result = []
        for cut in selected_cuts(values):
            for component in components:
                angles, intensity = pattern.cut_intensity(cut, component)
                result.append(Curve(cut, component,
                                    pattern_title(dict(values, component=component), False),
                                    np.degrees(angles), 4 * np.pi * intensity / reference))
        return result

    def lobes(self, ctx, values) -> list[tuple[str, float, float, float | None]]:
        """(cut, maximum, its angle, -3 dB width) of the chosen component on each cut."""
        return [(c.cut, *main_lobe(c.angles, c.linear)) for c in self.curves(ctx, values)
                if c.component == values["component"]]

    def rows(self, ctx, point, values):
        """The main lobe of each cut shown, then the powers and maxima."""
        rows = []
        for cut, peak, angle, width in self.lobes(ctx, values):
            name = CUT_NAMES[cut]
            rows += [
                (f"{tr('Main lobe')}, {name}", tr("{value} at {angle}°").format(
                    value=_db(peak), angle=_angle_text(_signed_angle(angle, cut)))),
                (f"{tr('Angular width (−3 dB)')}, {name}",
                 f"{format_number(width, 3)}°" if width else "—"),
            ]
        return rows + _far_field_rows(ctx)

    def plot(self, figure, ctx, values):
        """The cuts on polar axes, under a title, with the figures of their main
        lobes beside them (below them on a tall figure); every text in the font
        of the interface (Iosevka Aile), sizes in points. One colour per cut,
        one line style per component."""
        from matplotlib.colors import to_rgba
        from matplotlib.lines import Line2D
        from matplotlib.ticker import MaxNLocator
        from matplotlib.transforms import offset_copy

        family = plot_font_family()
        colours, factor = ctx.colours, ctx.factor
        text, background = colours["text"], colours["plot_background"]
        muted = to_rgba(text, 0.68)
        db = values["scale"] == "db"
        cuts = selected_cuts(values)
        # Theta cuts: theta from +z, clockwise, -180 to 180 (as CST); the
        # theta = 90 cut alone: phi from +x, anticlockwise. Mixed: the theta axes.
        theta_axes = cuts != ["theta=90"]

        curves = self.curves(ctx, values)
        if db:   # one floor for every curve: the dynamic range below the highest
            top = max(float(np.nanmax(c.linear)) for c in curves)
            shown = []
            for c in curves:
                data, (low, high) = to_display(np.append(c.linear, top), values)
                shown.append(data[:-1])
        else:
            low, high = 0.0, max(float(np.nanmax(c.linear)) for c in curves) or 1.0
            shown = [c.linear for c in curves]
        components = list(dict.fromkeys(c.component for c in curves))
        line_styles = [("-", 2.0), ("--", 1.6), (":", 1.8)]
        palette = colours["plot_lines"]

        def colour_of(curve):   # by cut; by component when there is one cut
            if len(cuts) > 1:
                return palette[cuts.index(curve.cut) % len(palette)]
            return palette[components.index(curve.component) % len(palette)]

        lobes = self.lobes(ctx, values)
        figure.patch.set_facecolor(background)
        ax, info, guide, wide = _polar_layout(figure, factor, len(cuts), len(components) > 1,
                                              values["guide"])

        # Title block, from the top left corner of the figure.
        corner = offset_copy(figure.transFigure, fig=figure, x=16 * factor, y=-14 * factor,
                             units="points")
        figure.text(0, 1, f"{tr(QUANTITIES[values['quantity']])} "
                          f"{_greek(pattern_title(values, db))}",
                    transform=corner, va="top", ha="left", color=text, family=family,
                    fontsize=14 * factor, fontweight="bold")
        corner = offset_copy(corner, fig=figure, y=-22 * factor, units="points")
        if not theta_axes:
            axis = tr("angle φ from +x")
        elif "theta=90" in cuts:
            axis = tr("angle θ from +z; φ from +x on θ = 90°")
        else:
            axis = tr("angle θ from +z")
        parts = [", ".join(CUT_NAMES[cut] for cut in cuts), axis]
        if ctx.run.frequency:
            parts.append(format_frequency(ctx.run.frequency))
        figure.text(0, 1, "  ·  ".join(parts), transform=corner, va="top", ha="left",
                    color=muted, family=family, fontsize=10 * factor)

        # The polar axes and the curves.
        ax.set_facecolor(background)
        ax.set_theta_zero_location("N" if theta_axes else "E")
        ax.set_theta_direction(-1 if theta_axes else 1)
        for curve, data in zip(curves, shown):
            style, width = line_styles[components.index(curve.component) % len(line_styles)]
            ax.plot(np.radians(curve.angles), data, style, linewidth=width * factor,
                    color=colour_of(curve), solid_joinstyle="round", zorder=3)
        # The main lobe of each cut, marked.
        for curve, data in zip(curves, shown):
            if curve.component == values["component"]:
                peak_index = int(np.nanargmax(curve.linear))
                ax.plot([np.radians(curve.angles[peak_index])], [data[peak_index]], "o",
                        markersize=6 * factor, color=colour_of(curve),
                        markeredgecolor=background, markeredgewidth=1.5 * factor, zorder=4)
        span = high - low
        ax.set_rlim(low, high + 0.03 * span)

        ticks = np.arange(0, 360, 30)
        axis_cut = "phi=0" if theta_axes else "theta=90"
        ax.set_thetagrids(ticks, [f"{_angle_text(_signed_angle(t, axis_cut))}°" for t in ticks],
                          family=family, fontsize=9.5 * factor, color=text)
        if db:
            step = 5.0 if span <= 20 else 10.0 if span <= 60 else 20.0
            radii = np.arange(math.ceil(low / step) * step, high + 1e-9, step)
            labels = [_minus(f"{r:g}") for r in radii]
        else:
            radii = MaxNLocator(4).tick_values(0.0, high)
            radii = radii[(radii > 0) & (radii <= high)]
            labels = [_minus(f"{r:.3g}") for r in radii]
        # The radius labels are texts of their own: Matplotlib draws those of
        # the axis under the curves, which hid them where a curve crosses.
        ax.set_rgrids(radii, [""] * len(radii))
        label_angle = np.radians(_quiet_angle([(c.angles, d) for c, d in zip(curves, shown)],
                                              high))
        for radius, label in zip(radii, labels):
            ax.text(label_angle, radius, label, ha="center", va="center", color=muted,
                    family=family, fontsize=8.5 * factor, zorder=6,
                    bbox={"boxstyle": "round,pad=0.2", "facecolor": background,
                          "edgecolor": "none", "alpha": 0.9})
        ax.tick_params(axis="x", pad=4 * factor)
        ax.grid(color=colours["plot_grid"], linewidth=0.7 * factor)
        ax.spines["polar"].set_color(colours["plot_grid"])

        # The figures of the main lobes: one column (row) per cut, in its colour.
        info.set_axis_off()
        headers = [tr("Main lobe"), tr("Direction"), tr("Angular width (−3 dB)")]
        table = []
        for cut, peak, angle, width in lobes:
            symbol = "θ" if cut != "theta=90" else "φ"
            table.append((CUT_NAMES[cut],
                          colour_of(next(c for c in curves if c.cut == cut
                                         and c.component == values["component"])),
                          [_minus(_db(peak) if db else format_number(peak, 4)),
                           f"{symbol} = {_angle_text(_signed_angle(angle, cut))}°",
                           f"{format_number(width, 3)}°" if width else "—"]))
        label_style = {"color": muted, "family": family, "fontsize": 9 * factor}
        value_style = {"color": text, "family": family, "fontsize": 11.5 * factor,
                       "fontweight": "bold"}

        def put(x, dy, anchor_y, string, style):
            info.annotate(string, (x, anchor_y), xycoords="axes fraction", xytext=(0, dy),
                          textcoords="offset points", va="top", ha="left", **style)

        if wide:   # a block per figure, the cuts side by side, centred on the height
            block, header = 36 * factor, 20 * factor
            y = (header + len(headers) * block) / 2
            for j, (name, colour, _) in enumerate(table):
                put(j / len(table), y, 0.5, name, dict(value_style, color=colour))
            y -= header
            for i, heading in enumerate(headers):
                put(0.0, y, 0.5, heading, label_style)
                for j, (_, _, figures) in enumerate(table):
                    put(j / len(table), y - 14 * factor, 0.5, figures[i], value_style)
                y -= block
        else:      # a table: the cuts in rows, the figures in columns
            columns = (0.0, 0.2, 0.47, 0.74)
            for x, heading in zip(columns[1:], headers):
                put(x, 0, 1.0, heading, label_style)
            for i, (name, colour, figures) in enumerate(table):
                dy = -(16 + 18 * i) * factor
                put(columns[0], dy, 1.0, name, dict(value_style, color=colour))
                for x, figure_text in zip(columns[1:], figures):
                    put(x, dy, 1.0, figure_text, value_style)
        if len(components) > 1:   # the line styles: which component is which
            handles = [Line2D([], [], linestyle=line_styles[i % 3][0],
                              linewidth=line_styles[i % 3][1] * factor,
                              color=text if len(cuts) > 1 else palette[i % len(palette)])
                       for i in range(len(components))]
            names = [_greek(pattern_title(dict(values, component=c), False)) for c in components]
            legend = info.legend(handles, names, loc="lower left",
                                 ncols=1 if wide else len(components), frameon=False,
                                 prop={"family": family, "size": 9.5 * factor},
                                 handlelength=2.6, borderaxespad=0)
            for item in legend.get_texts():
                item.set_color(text)
        if guide is not None:
            feeds = [feed for feed in map(_feed_point, (ctx.run.inputs or {}).get("ports", []))
                     if feed is not None]
            antenna = None if ctx.mesh is None else (ctx.mesh.points, ctx.mesh.triangles)
            _draw_angle_guide(guide, {name: colour for name, colour, _ in table}, colours,
                              family, factor, antenna=antenna, feeds=feeds)


def _feed_point(port: dict):
    """Where a port of run.json feeds the antenna: its point (one edge), the
    middle of its cut, or the centre of its gap; None if unknown."""
    if "point" in port:
        return port["point"]
    if "feed_point" in port:
        return port["feed_point"]
    if "p_start" in port and "p_end" in port:
        return [0.5 * (a + b) for a, b in zip(port["p_start"], port["p_end"])]
    return None


# Colours of the x, y, z axes, as the axes of the 3-D view (PyVista: red, green,
# blue), a little softened; readable on the light and the dark plot backgrounds.
_AXIS_COLOURS = ("#E0533D", "#2E9B50", "#3D7BE0")
# Where each cut reads 0° and 90° on the polar plot (its own angle: theta for
# the phi cuts, phi for theta = 90), as directions (x, y, z).
_GUIDE_MARKS = {"φ = 0°": (((0, 0, 1), "0°"), ((1, 0, 0), "90°")),
                "φ = 90°": (((0, 0, 1), "0°"), ((0, 1, 0), "90°")),
                "θ = 90°": (((1, 0, 0), "0°"), ((0, 1, 0), "90°"))}


def _draw_angle_guide(ax, cut_colours, colours, family, factor, antenna=None, feeds=()):
    """A small sketch of the angles for the reader: the x, y, z axes, the planes
    of the cuts shown (in the colours of their curves) and a direction r with
    its angles, theta from +z and phi from +x in the xy plane (IEEE, as CST).

    Drawn in 2-D (an orthographic view from the first octant, x towards the
    reader as in the figures of textbooks), so that it uses the font and
    colours of the plot. The direction r is in the first quadrant (theta = 50,
    phi = 60 deg): the arc of phi stops between +x and +y, before the 90° of
    the cuts.

    The antenna (`antenna`: points (N, 3), triangles (M, 3)) is drawn where it
    is, with its true orientation and proportions, scaled as a whole so that
    its farthest point from the origin (where theta and phi are measured)
    sits at 3/4 of the radius of the planes; its feeds (`feeds`: points) as
    the orange dots of the 3-D view. Its colour is neutral (a metal grey made
    from the text and background colours), so that it reads as the object,
    apart from the coloured planes and the axes.

    On the rim of each plane, the directions where its cut reads 0° and 90°
    on the polar plot, in the colour of the cut (one label for the cuts that
    share it, in the colour of the text).
    `cut_colours`: short cut name (CUT_NAMES) -> colour.
    """
    azimuth, elevation = np.radians(30.0), np.radians(20.0)
    right = np.array([-np.sin(azimuth), np.cos(azimuth), 0.0])
    up = np.array([-np.sin(elevation) * np.cos(azimuth), -np.sin(elevation) * np.sin(azimuth),
                   np.cos(elevation)])

    def screen(points):                 # (n, 3) -> x, y on the sheet
        points = np.atleast_2d(points)
        return points @ right, points @ up

    def arc(a, b, radius, n=40):        # great-circle arc from unit a to unit b
        omega = np.arccos(np.clip(np.dot(a, b), -1.0, 1.0))
        t = np.linspace(0.0, 1.0, n)[:, None]
        return radius * (np.sin((1 - t) * omega) * a + np.sin(t * omega) * b) / np.sin(omega)

    text, grid = colours["text"], colours["plot_grid"]
    circle = np.linspace(0.0, 2 * np.pi, 97)
    planes = {"φ = 0°": lambda t: np.stack([np.cos(t), 0 * t, np.sin(t)], axis=1),     # xz
              "φ = 90°": lambda t: np.stack([0 * t, np.cos(t), np.sin(t)], axis=1),    # yz
              "θ = 90°": lambda t: np.stack([np.cos(t), np.sin(t), 0 * t], axis=1)}    # xy
    for name, colour in cut_colours.items():
        x, y = screen(planes[name](circle))
        ax.fill(x, y, color=colour, alpha=0.14, linewidth=0, zorder=1)
        ax.plot(x, y, color=colour, alpha=0.75, linewidth=1.1 * factor, zorder=2)

    if antenna is not None:
        _draw_guide_antenna(ax, screen, antenna, feeds, colours, factor)

    # The axes: the negative halves faint, the positive ones as arrows.
    unit = np.eye(3)
    for axis, colour, name in zip(unit, _AXIS_COLOURS, "xyz"):
        x, y = screen(np.array([-1.0 * axis, 0 * axis]))
        ax.plot(x, y, color=grid, linewidth=0.9 * factor, zorder=2)
        (tip_x,), (tip_y,) = screen(1.3 * axis)
        ax.annotate("", xy=(tip_x, tip_y), xytext=(0, 0),
                    arrowprops={"arrowstyle": "-|>", "color": colour, "linewidth": 1.6 * factor,
                                "mutation_scale": 10 * factor, "shrinkA": 0, "shrinkB": 0},
                    annotation_clip=False, zorder=5)
        (lx,), (ly,) = screen(1.5 * axis)
        ax.text(lx, ly, name, color=colour, family=family, fontsize=10 * factor,
                fontweight="bold", ha="center", va="center", zorder=6)

    # A direction r and its angles.
    theta, phi = np.radians(50.0), np.radians(60.0)
    r = np.array([np.sin(theta) * np.cos(phi), np.sin(theta) * np.sin(phi), np.cos(theta)])
    foot = np.array([r[0], r[1], 0.0])
    x, y = screen(np.array([r, foot, [0.0, 0.0, 0.0]]))
    ax.plot(x, y, color=text, alpha=0.5, linewidth=0.9 * factor, linestyle=(0, (3, 2)),
            zorder=3)
    (tip_x,), (tip_y,) = screen(1.15 * r)
    ax.annotate("", xy=(tip_x, tip_y), xytext=(0, 0),
                arrowprops={"arrowstyle": "-|>", "color": text, "linewidth": 1.5 * factor,
                            "mutation_scale": 9 * factor, "shrinkA": 0, "shrinkB": 0},
                annotation_clip=False, zorder=5)
    (lx,), (ly,) = screen(1.32 * r)
    ax.text(lx, ly, "r", color=text, family=family, fontsize=10 * factor, fontstyle="italic",
            ha="center", va="center", zorder=6)
    for start, end, radius, symbol in ((unit[2], r, 0.5, "θ"),
                                       (unit[0], foot / np.linalg.norm(foot), 0.55, "φ")):
        x, y = screen(arc(start, end, radius))
        ax.plot(x, y, color=text, linewidth=1.2 * factor, zorder=4)
        middle = arc(start, end, radius + 0.2, n=3)[1]
        (lx,), (ly,) = screen(middle)
        ax.text(lx, ly, symbol, color=text, family=family, fontsize=10.5 * factor,
                ha="center", va="center", zorder=6)

    # 0° and 90° of each cut, on the rim of its plane, beside the axis there.
    marks: dict = {}
    for name, colour in cut_colours.items():
        for direction, label in _GUIDE_MARKS[name]:
            entries = marks.setdefault(direction, {})
            entries[label] = colour if label not in entries else text   # shared: neutral
    for direction, entries in marks.items():
        (px,), (py,) = screen(np.array(direction, float))
        ax.plot([px], [py], "o", markersize=4 * factor, color=text,
                markeredgecolor=colours["plot_background"], markeredgewidth=0.8 * factor,
                zorder=7)
        along = np.array([px, py]) / math.hypot(px, py)
        side = np.array([-along[1], along[0]])      # beside the axis, not on its arrow
        for i, (label, colour) in enumerate(entries.items()):
            dx, dy = side * (8 + 14 * i) * factor
            ax.annotate(label, (px, py), xytext=(dx, dy), textcoords="offset points",
                        ha="left" if dx > 2 else "right" if dx < -2 else "center",
                        va="bottom" if dy > 2 else "top" if dy < -2 else "center",
                        color=colour, family=family, fontsize=9 * factor,
                        fontweight="bold", zorder=7,
                        bbox={"boxstyle": "round,pad=0.15",
                              "facecolor": colours["plot_background"], "edgecolor": "none",
                              "alpha": 0.85})

    # "box": the axes shrink to keep these limits at equal aspect. With
    # "datalim", a box wider than the sketch cut the y range below the tip of
    # the z arrow, and an annotation whose point is outside the axes is not
    # drawn: the z axis disappeared.
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(-1.3, 1.3)
    ax.set_ylim(-1.15, 1.5)
    ax.set_axis_off()


def _draw_guide_antenna(ax, screen, antenna, feeds, colours, factor):
    """The antenna and its feeds in the angle guide (see _draw_angle_guide)."""
    from matplotlib.collections import PolyCollection
    from matplotlib.colors import to_rgb

    points, triangles = (np.asarray(a) for a in antenna)
    reach = float(np.linalg.norm(points, axis=1).max())
    if not np.isfinite(reach) or reach <= 0:
        return
    scale = 0.75 / reach
    x, y = screen(points * scale)
    text = np.array(to_rgb(colours["text"]))
    background = np.array(to_rgb(colours["plot_background"]))
    metal = 0.55 * text + 0.45 * background
    faces = np.stack([x[triangles], y[triangles]], axis=-1)            # (M, 3, 2)
    # Faces and their outline in the same colour: a thin strip stays visible
    # as a line of the outline's width. Over the axes (an antenna often lies
    # along one, as a strip along y): it is the object the reader looks for;
    # the arrow heads, farther out, stay visible.
    ax.add_collection(PolyCollection(faces, facecolors=[metal], edgecolors=[metal],
                                     linewidths=2.4 * factor, joinstyle="round", zorder=5.5))
    for feed in feeds:
        (fx,), (fy,) = screen(np.asarray(feed, float) * scale)
        ax.plot([fx], [fy], "o", markersize=5 * factor, color=colours["port"],
                markeredgecolor=colours["plot_background"], markeredgewidth=0.8 * factor,
                zorder=6.5)


def _polar_layout(figure, factor, n_cuts=1, legend=False, guide=False):
    """(polar axes, axes of the figures, axes of the angle guide or None, wide):
    on a wide figure the guide and the figures are beside the plot, on a tall
    one below it (the figures as a table of n_cuts rows, and a legend line;
    the guide on their right). The margins are in points (title block, angle
    labels around the circle), so that the text keeps its room at any size:
    the window draws the plot again when it is resized."""
    width, height = figure.get_size_inches() * 72.0
    wide = width >= 1.25 * height
    head, pad = 60 * factor, 26 * factor

    def fraction(points, total):
        return min(points / total, 0.4)

    top = 1 - fraction(head + pad, height)
    if wide:
        grid = figure.add_gridspec(1, 2, width_ratios=(2.4, 1.0), left=fraction(pad, width),
                                   right=1 - fraction(16 * factor, width), top=top,
                                   bottom=fraction(pad, height), wspace=0.1)
        polar = figure.add_subplot(grid[0, 0], projection="polar")
        if not guide:
            return polar, figure.add_subplot(grid[0, 1]), None, True
        column = grid[0, 1].subgridspec(2, 1, height_ratios=(1.3, 1.0), hspace=0.02)
        return polar, figure.add_subplot(column[1]), figure.add_subplot(column[0]), True
    table = (22 + 18 * n_cuts + (20 if legend else 0)) * factor      # points
    if guide:
        table = max(table, 150 * factor)
    bottom = fraction(12 * factor, height)
    available = max((top - bottom) * height - table - pad, table)
    grid = figure.add_gridspec(2, 1, height_ratios=(available, table), left=fraction(pad, width),
                               right=1 - fraction(pad, width), top=top, bottom=bottom,
                               hspace=pad / ((available + table) / 2))
    polar = figure.add_subplot(grid[0, 0], projection="polar")
    if not guide:
        return polar, figure.add_subplot(grid[1, 0]), None, False
    row = grid[1, 0].subgridspec(1, 2, width_ratios=(2.0, 1.0), wspace=0.04)
    return polar, figure.add_subplot(row[0]), figure.add_subplot(row[1]), False


def _quiet_angle(curves, high) -> float:
    """Where to write the radius labels: halfway between two angle grid lines,
    where the curves (angles in degrees, values shown) stay lowest (the labels
    then sit clear of them)."""
    best, best_level = 15.0, math.inf
    for candidate in np.arange(15.0, 360.0, 30.0):
        level = -math.inf
        for angles, data in curves:
            angles = np.asarray(angles, float) % 360
            near = np.abs((angles - candidate + 180) % 360 - 180) <= 12
            level = max(level, float(np.nanmax(data[near])) if near.any() else high)
        if level < best_level - 1e-9:
            best, best_level = candidate, level
    return best


def _angle_text(angle_deg: float) -> str:
    """An angle of a cut to its 0.5 deg step: 57, 122.5, −90 (not 57.00)."""
    return _minus(f"{round(angle_deg, 1):g}")


def _minus(text: str) -> str:
    """The typographic minus sign (U+2212) for the hyphen of negative numbers."""
    return text.replace("-", "−")


def _greek(name: str) -> str:
    """D theta -> D θ: the plots, unlike the colour bars of VTK, have Greek letters."""
    return name.replace(" theta", " θ").replace(" phi", " φ")


def _signed_angle(angle_deg: float, cut: str) -> float:
    """A theta cut is read from -180 to 180 deg (as CST); phi from 0 to 360."""
    angle = float(angle_deg) % 360
    if cut != "theta=90" and angle > 180:
        return angle - 360
    return angle


# The results of a frequency sweep (|S11|, Z_in, Smith chart) build on ResultView.
from interface.gui.sweep_results import SWEEP_VIEWS  # noqa: E402

# Every kind of result, in the order of the tree.
RESULT_VIEWS = {view.key: view for view in (SurfaceCurrentView(), FarField3DView(),
                                            PolarCutsView(), *SWEEP_VIEWS)}


def available_views(run) -> list[ResultView]:
    """The result views `run` can show, in the order of RESULT_VIEWS."""
    return [view for view in RESULT_VIEWS.values() if view.available(run)]


def english_texts() -> set[str]:
    """Every label of the result views and their settings (for the catalogue test)."""
    texts = set()
    for view in RESULT_VIEWS.values():
        texts.add(view.label)
        for setting in view.settings:
            texts.add(setting.label)
            if isinstance(setting, Choice):
                texts.update(setting.options.values())
    return texts
