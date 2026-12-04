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


# ------------------------------------------------------------------ result views

@dataclass(frozen=True)
class ResultView:
    """A kind of result: subclasses give label, settings, rows and draw (or plot)."""
    key: str
    label: str
    settings: tuple = field(default_factory=tuple)
    kind: str = "3d"             # "3d": draw() in the 3-D view; "plot": plot() a figure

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


CUT_LABELS = {"phi=0": "φ = 0° (xz plane)", "phi=90": "φ = 90° (yz plane)",
              "theta=90": "θ = 90° (xy plane)"}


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
class PolarCutsView(ResultView):
    """A principal cut of the pattern on polar axes, as CST's far-field cuts."""
    key: str = "polar_cuts"
    label: str = "Far-field cuts (polar)"
    kind: str = "plot"
    settings: tuple = (Choice("cut", "Cut", CUT_LABELS, "phi=0"),) + _far_field_settings(40.0) \
        + (Toggle("components", "Theta and phi", False),)

    def available(self, run) -> bool:
        return run is not None and (run.path / FAR_FIELD_FILENAME).is_file()

    def curves(self, ctx, values):
        """[(label, angles in degrees, linear values)]: the component chosen,
        and with "Theta and phi" the two linear components."""
        pattern = far_field_of(ctx.run)
        reference = reference_power(ctx.run, pattern, values["quantity"])
        components = [values["component"]]
        if values["components"]:
            components += [c for c in ("theta", "phi") if c != values["component"]]
        result = []
        for component in components:
            angles, intensity = pattern.cut_intensity(values["cut"], component)
            result.append((pattern_title(dict(values, component=component), False),
                           np.degrees(angles), 4 * np.pi * intensity / reference))
        return result

    def rows(self, ctx, point, values):
        """The main lobe of the cut shown, then the powers and maxima."""
        name, angles, linear = self.curves(ctx, values)[0]
        peak, angle, width = main_lobe(angles, linear)
        return [
            (tr("Cut"), tr(CUT_LABELS[values["cut"]])),
            (tr("Main lobe"), tr("{value} at {angle}°").format(
                value=_db(peak), angle=format_number(_signed_angle(angle, values["cut"]), 4))),
            (tr("Angular width (−3 dB)"), f"{format_number(width, 4)}°" if width else "—"),
        ] + _far_field_rows(ctx)

    def plot(self, figure, ctx, values):
        """The cut on polar axes, under a title, with the figures of its main
        lobe beside it (below it on a tall figure); every text in the font of
        the interface (Iosevka Aile), sizes in points."""
        from matplotlib.colors import to_rgba
        from matplotlib.ticker import MaxNLocator
        from matplotlib.transforms import offset_copy

        family = plot_font_family()
        colours, factor = ctx.colours, ctx.factor
        text, background = colours["text"], colours["plot_background"]
        muted = to_rgba(text, 0.68)
        cut, db = values["cut"], values["scale"] == "db"
        theta_cut = cut != "theta=90"

        curves = self.curves(ctx, values)
        if db:   # one floor for every curve: the dynamic range below the highest
            top = max(float(np.nanmax(linear)) for _, _, linear in curves)
            shown = []
            for name, angles, linear in curves:
                data, (low, high) = to_display(np.append(linear, top), values)
                shown.append((name, angles, data[:-1]))
        else:
            low, high = 0.0, max(float(np.nanmax(linear)) for _, _, linear in curves) or 1.0
            shown = curves

        figure.patch.set_facecolor(background)
        ax, info, wide = _polar_layout(figure, factor)

        # Title block, from the top left corner of the figure.
        corner = offset_copy(figure.transFigure, fig=figure, x=16 * factor, y=-14 * factor,
                             units="points")
        figure.text(0, 1, f"{tr(QUANTITIES[values['quantity']])} "
                          f"{_greek(pattern_title(values, db))}",
                    transform=corner, va="top", ha="left", color=text, family=family,
                    fontsize=14 * factor, fontweight="bold")
        corner = offset_copy(corner, fig=figure, y=-22 * factor, units="points")
        axis = tr("angle θ from +z") if theta_cut else tr("angle φ from +x")
        figure.text(0, 1, f"{tr(CUT_LABELS[cut])}  ·  {axis}", transform=corner, va="top",
                    ha="left", color=muted, family=family, fontsize=10 * factor)

        # The polar axes: theta cuts from +z clockwise (as CST), phi from +x.
        ax.set_facecolor(background)
        ax.set_theta_zero_location("N" if theta_cut else "E")
        ax.set_theta_direction(-1 if theta_cut else 1)
        styles = [("-", 2.0, colours["plot_lines"][0]), ("--", 1.6, colours["plot_lines"][1]),
                  (":", 1.8, colours["plot_lines"][2])]
        for (name, angles, data), (style, width, colour) in zip(shown, styles):
            ax.plot(np.radians(angles), data, style, linewidth=width * factor, color=colour,
                    label=_greek(name), solid_joinstyle="round", zorder=3)
        # The main lobe of the first curve, marked.
        name, angles, data = shown[0]
        peak_index = int(np.nanargmax(data))
        ax.plot([np.radians(angles[peak_index])], [data[peak_index]], "o",
                markersize=6 * factor, color=colours["plot_lines"][0],
                markeredgecolor=background, markeredgewidth=1.5 * factor, zorder=4)
        span = high - low
        ax.set_rlim(low, high + 0.03 * span)

        ticks = np.arange(0, 360, 30)
        ax.set_thetagrids(ticks, [_minus(f"{_signed_angle(t, cut):g}°") for t in ticks],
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
        label_angle = np.radians(_quiet_angle(angles, data, high))
        for radius, label in zip(radii, labels):
            ax.text(label_angle, radius, label, ha="center", va="center", color=muted,
                    family=family, fontsize=8.5 * factor, zorder=6,
                    bbox={"boxstyle": "round,pad=0.2", "facecolor": background,
                          "edgecolor": "none", "alpha": 0.9})
        ax.tick_params(axis="x", pad=4 * factor)
        ax.grid(color=colours["plot_grid"], linewidth=0.7 * factor)
        ax.spines["polar"].set_color(colours["plot_grid"])

        # The figures of the main lobe: label (muted) over value.
        name, angles, linear = curves[0]
        peak, angle, width = main_lobe(angles, linear)
        symbol = "θ" if theta_cut else "φ"
        rows = [(tr("Main lobe"), _db(peak) if db else format_number(peak, 4)),
                # Angles to the 0.5 deg step of the cut: 57°, 122.5° (not 57.00°).
                (tr("Direction"), f"{symbol} = {round(_signed_angle(angle, cut), 1):g}°"),
                (tr("Angular width (−3 dB)"), f"{format_number(width, 3)}°" if width else "—")]
        if ctx.run.frequency:
            rows.insert(0, (tr("Frequency"), format_frequency(ctx.run.frequency)))
        info.set_axis_off()
        row_height = 38 * factor
        for i, (label, value) in enumerate(rows):
            if wide:   # one column, centred on the height of the plot
                anchor, dy = (0.0, 0.5), (len(rows) / 2 - i) * row_height
            else:      # one row of columns
                anchor, dy = (i / len(rows), 1.0), 0.0
            info.annotate(label, anchor, xycoords="axes fraction", xytext=(0, dy),
                          textcoords="offset points", va="top", ha="left", color=muted,
                          family=family, fontsize=9 * factor)
            info.annotate(_minus(value), anchor, xycoords="axes fraction", xytext=(0, dy - 14 * factor),
                          textcoords="offset points", va="top", ha="left", color=text,
                          family=family, fontsize=12 * factor, fontweight="bold")
        if len(shown) > 1:
            legend = info.legend(*ax.get_legend_handles_labels(), loc="lower left",
                                 ncols=1 if wide else len(shown), frameon=False,
                                 prop={"family": family, "size": 9.5 * factor},
                                 handlelength=2.6, borderaxespad=0)
            for item in legend.get_texts():
                item.set_color(text)


def _polar_layout(figure, factor):
    """(polar axes, axes of the figures, wide): on a wide figure the figures
    are beside the plot, on a tall one below it. The margins are in points
    (title block, angle labels around the circle), so that the text keeps its
    room at any size: the window draws the plot again when it is resized."""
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
        return (figure.add_subplot(grid[0, 0], projection="polar"),
                figure.add_subplot(grid[0, 1]), True)
    grid = figure.add_gridspec(2, 1, height_ratios=(4.0, 1.0), left=fraction(pad, width),
                               right=1 - fraction(pad, width), top=top,
                               bottom=fraction(12 * factor, height), hspace=0.22)
    return (figure.add_subplot(grid[0, 0], projection="polar"),
            figure.add_subplot(grid[1, 0]), False)


def _quiet_angle(angles_deg, data, high) -> float:
    """Where to write the radius labels: halfway between two angle grid lines,
    where the curve stays lowest (the labels then sit clear of it)."""
    angles = np.asarray(angles_deg, float) % 360
    best, best_level = 15.0, math.inf
    for candidate in np.arange(15.0, 360.0, 30.0):
        near = np.abs((angles - candidate + 180) % 360 - 180) <= 12
        level = float(np.nanmax(data[near])) if near.any() else high
        if level < best_level - 1e-9:
            best, best_level = candidate, level
    return best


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


# Every kind of result, in the order of the tree.
RESULT_VIEWS = {view.key: view for view in (SurfaceCurrentView(), FarField3DView(),
                                            PolarCutsView())}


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
