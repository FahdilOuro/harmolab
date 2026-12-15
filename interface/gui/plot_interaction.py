"""The mouse on the plots of a frequency sweep, as in CST.

Wheel             zoom in or out around the pointer.
Left drag         a zoom rectangle (square on the Smith chart); on a line, a
                  circle or a marker, moves it.
Left click        on a line, a circle or a marker: a box to type its value;
                  on the Smith chart, near the curve: fixes a marker there.
Double click      the whole curves again; so does the space bar (the plot takes
                  the keyboard when the pointer enters it).
Right click       a menu: add a horizontal line (a circle |S11| = constant on
                  the Smith chart), fix a marker here or at the minimum /
                  maximum of a curve, move or remove the line or marker under
                  the pointer, show or hide each imported curve, import one.

What the user adds is the PlotMarks of the view (interface/gui/sweep_results),
kept by the window for the session. The plot shown leaves a PlotInfo on its
figure (figure._harmolab_plot): its axes, frequencies and curves.

The window (`host`) gives: plot_marks(key) -> PlotMarks, plot_marks_changed()
(draw the plot and its properties again), reference_curves, curve_shown(name),
set_curve_shown(name, shown), import_reference_dialog(). Boxes go through
ask_value, which the tests replace.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QInputDialog, QMenu

from interface.gui.i18n import tr
# results first: it imports sweep_results on its last line (sweep_results
# imported first would find results half loaded).
import interface.gui.results  # noqa: E402,F401  isort: skip
from interface.gui.sweep_results import nearest_index  # noqa: E402

ZOOM_STEP = 1.25           # one notch of the wheel
PICK_PIXELS = 6            # how near a line or marker the pointer must be
CLICK_PIXELS = 4           # a press and release nearer than this: a click
SMITH_PICK = 0.15          # on the Smith chart, how near the curve a click fixes a marker


@dataclass
class _Hit:
    """What is under the pointer: a line (or circle) or a marker, by index."""
    kind: str                # "line" or "marker"
    index: int


@dataclass
class MenuEntry:
    """An item of the right-click menu (None: a separator)."""
    text: str
    action: object = None    # callable
    checked: bool | None = None
    enabled: bool = True


def _ask_value(parent, title: str, label: str, value: float, decimals: int):
    value, ok = QInputDialog.getDouble(parent, title, label, value, -1e15, 1e15, decimals)
    return value if ok else None


class PlotInteraction:
    """Mouse handling of the window's plot canvas (one per canvas)."""

    def __init__(self, canvas, host):
        self.canvas = canvas
        self.host = host
        self.ask_value = lambda title, label, value, decimals: _ask_value(
            self.canvas, title, label, value, decimals)
        self._press = None       # (x, y, hit) of the left button pressed
        self._dragged = False
        self._rectangle = None   # the zoom rectangle while it is drawn
        for name, handler in (("scroll_event", self.on_scroll),
                              ("button_press_event", self.on_press),
                              ("motion_notify_event", self.on_motion),
                              ("button_release_event", self.on_release),
                              ("key_press_event", self.on_key),
                              ("figure_enter_event", self.on_enter)):
            canvas.mpl_connect(name, handler)

    # ---------------------------------------------------------------- state

    @property
    def info(self):
        return getattr(self.canvas.figure, "_harmolab_plot", None)

    def marks(self):
        info = self.info
        return self.host.plot_marks(info.key) if info is not None else None

    def _changed(self):
        self.host.plot_marks_changed()

    # ---------------------------------------------------------------- hit tests

    def hit(self, x: float, y: float) -> _Hit | None:
        """The line, circle or marker at the pixel (x, y), if any."""
        info, marks = self.info, self.marks()
        if info is None:
            return None
        to_pixels = info.ax.transData.transform
        if info.kind == "smith":
            centre = to_pixels((0.0, 0.0))
            unit = to_pixels((1.0, 0.0))[0] - centre[0]
            radius = math.hypot(x - centre[0], y - centre[1])
            for k, frequency in enumerate(marks.markers):
                i = nearest_index(info.frequencies, frequency)
                for g in info.gamma[i]:
                    px = to_pixels((g.real, g.imag))
                    if math.hypot(x - px[0], y - px[1]) <= PICK_PIXELS + 2:
                        return _Hit("marker", k)
            for k, level in enumerate(marks.lines):
                if abs(radius - 10 ** (level / 20) * unit) <= PICK_PIXELS:
                    return _Hit("line", k)
            return None
        for k, frequency in enumerate(marks.markers):
            i = nearest_index(info.frequencies, frequency)
            px = to_pixels((info.frequencies[i] / info.divisor, 0.0))[0]
            if abs(x - px) <= PICK_PIXELS:
                return _Hit("marker", k)
        for k, value in enumerate(marks.lines):
            if abs(y - to_pixels((0.0, value))[1]) <= PICK_PIXELS:
                return _Hit("line", k)
        return None

    def frequency_at(self, xdata: float, ydata: float) -> float | None:
        """The sweep frequency at a point of the axes: the nearest on the
        frequency axis; on the Smith chart, the nearest point of a curve (None
        when the point is not near one)."""
        info = self.info
        if info.kind == "smith":
            here = complex(xdata, ydata)
            distance = np.abs(info.gamma - here)
            i, _port = np.unravel_index(int(np.nanargmin(distance)), distance.shape)
            return float(info.frequencies[i]) if distance[i, _port] <= SMITH_PICK else None
        return float(info.frequencies[nearest_index(info.frequencies, xdata * info.divisor)])

    # ---------------------------------------------------------------- actions

    def add_line(self, value: float | None = None) -> bool:
        info, marks = self.info, self.marks()
        if value is None:
            value = self._ask_line(info.line_default)
            if value is None:
                return False
        if info.kind == "smith" and value >= 0:
            return False          # |S11| below 0 dB: a circle inside the chart
        marks.lines.append(float(value))
        self._changed()
        return True

    def edit_line(self, index: int) -> bool:
        marks = self.marks()
        value = self._ask_line(marks.lines[index])
        if value is None or (self.info.kind == "smith" and value >= 0):
            return False
        marks.lines[index] = float(value)
        self._changed()
        return True

    def _ask_line(self, value):
        info = self.info
        if info.kind == "smith":
            return self.ask_value(tr("Circle |S11| = constant"), tr("|S11| (dB, below 0):"),
                                  value, 2)
        return self.ask_value(tr("Horizontal line"),
                              tr("Value ({unit}):").format(unit=info.line_unit), value, 2)

    def remove_line(self, index: int):
        del self.marks().lines[index]
        self._changed()

    def add_marker(self, frequency: float | None) -> bool:
        if frequency is None:
            return False
        self.marks().markers.append(float(frequency))
        self._changed()
        return True

    def move_marker(self, index: int, frequency: float):
        self.marks().markers[index] = float(frequency)
        self._changed()

    def edit_marker(self, index: int) -> bool:
        info, marks = self.info, self.marks()
        value = self.ask_value(tr("Marker M{n}").format(n=index + 1),
                               tr("Frequency ({unit}):").format(unit=info.unit),
                               marks.markers[index] / info.divisor, 6)
        if value is None:
            return False
        self.move_marker(index, info.frequencies[nearest_index(info.frequencies,
                                                               value * info.divisor)])
        return True

    def remove_marker(self, index: int):
        del self.marks().markers[index]
        self._changed()

    def extreme(self, series_index: int, maximum: bool) -> float:
        """Frequency of the minimum (maximum) of a curve of the plot."""
        info = self.info
        values = np.where(np.isfinite(info.series[series_index].values),
                          info.series[series_index].values, np.nan)
        i = int(np.nanargmax(values) if maximum else np.nanargmin(values))
        return float(info.frequencies[i])

    def clear(self):
        marks = self.marks()
        marks.lines.clear()
        marks.markers.clear()
        self._changed()

    def whole_view(self):
        marks = self.marks()
        if marks is not None and marks.limits is not None:
            marks.limits = None
            self._changed()

    # ---------------------------------------------------------------- menu

    def menu_entries(self, x: float, y: float, xdata, ydata) -> list:
        """The right-click menu at the pixel (x, y) (data xdata, ydata, or
        None outside the axes)."""
        info, marks = self.info, self.marks()
        entries: list = []
        hit = self.hit(x, y)
        several = len(info.series) > 1
        if hit is not None and hit.kind == "line":
            k = hit.index
            entries += [MenuEntry(tr("Edit the value of this line…") if info.kind == "xy"
                                  else tr("Edit the value of this circle…"),
                                  lambda: self.edit_line(k)),
                        MenuEntry(tr("Remove this line") if info.kind == "xy"
                                  else tr("Remove this circle"), lambda: self.remove_line(k)),
                        None]
        if hit is not None and hit.kind == "marker":
            k = hit.index
            for s, series in enumerate(info.series):
                for maximum in (False, True):
                    text = (tr("M{n}: go to the maximum") if maximum
                            else tr("M{n}: go to the minimum")).format(n=k + 1)
                    if several:
                        text += f" ({series.label})"
                    entries.append(MenuEntry(text, lambda s=s, m=maximum: self.move_marker(
                        k, self.extreme(s, m))))
            entries += [MenuEntry(tr("M{n}: edit the frequency…").format(n=k + 1),
                                  lambda: self.edit_marker(k)),
                        MenuEntry(tr("Remove the marker M{n}").format(n=k + 1),
                                  lambda: self.remove_marker(k)),
                        None]
        entries.append(MenuEntry(tr("Add a horizontal line…") if info.kind == "xy"
                                 else tr("Add a circle |S11| = …"), lambda: self.add_line()))
        frequency = self.frequency_at(xdata, ydata) if xdata is not None else None
        entries.append(MenuEntry(tr("Fix a marker here"), lambda: self.add_marker(frequency),
                                 enabled=frequency is not None))
        for s, series in enumerate(info.series):
            for maximum in (False, True):
                text = (tr("Fix a marker at the maximum") if maximum
                        else tr("Fix a marker at the minimum"))
                if several:
                    text += f" ({series.label})"
                entries.append(MenuEntry(text, lambda s=s, m=maximum: self.add_marker(
                    self.extreme(s, m))))
        if marks.lines or marks.markers:
            entries.append(MenuEntry(tr("Remove every marker and line"), self.clear))
        entries.append(None)
        for curve in self.host.reference_curves:
            name = curve.name
            entries.append(MenuEntry(
                tr("Add “{name}” to the plot").format(name=name),
                lambda shown, name=name: self.host.set_curve_shown(name, shown),
                checked=self.host.curve_shown(name),
                enabled=info.kind == "xy" or curve.s11 is not None))
        entries.append(MenuEntry(tr("Import a curve (Touchstone, CST)…"),
                                 self.host.import_reference_dialog))
        entries += [None, MenuEntry(tr("Whole view"), self.whole_view,
                                    enabled=marks.limits is not None)]
        return entries

    def show_menu(self, event):
        menu = QMenu(self.canvas)
        for entry in self.menu_entries(event.x, event.y, event.xdata, event.ydata):
            if entry is None:
                menu.addSeparator()
                continue
            action = menu.addAction(entry.text)
            action.setEnabled(entry.enabled)
            if entry.checked is not None:
                action.setCheckable(True)
                action.setChecked(entry.checked)
                action.toggled.connect(entry.action)
            else:
                action.triggered.connect(lambda _=False, run=entry.action: run())
        menu.exec(QCursor.pos())

    # ---------------------------------------------------------------- zoom

    def zoom(self, xdata: float, ydata: float, factor: float):
        """Zoom by `factor` (> 1: closer) around the point (xdata, ydata)."""
        info, marks = self.info, self.marks()
        ax = info.ax
        (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
        limits = ((xdata - (xdata - x0) / factor, xdata + (x1 - xdata) / factor),
                  (ydata - (ydata - y0) / factor, ydata + (y1 - ydata) / factor))
        self._set_limits(limits)

    def zoom_to(self, x0, y0, x1, y1):
        """Zoom on the rectangle between two points of the axes (a square
        around it on the Smith chart)."""
        (x0, x1), (y0, y1) = sorted((x0, x1)), sorted((y0, y1))
        if self.info.kind == "smith":
            side = max(x1 - x0, y1 - y0) / 2
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            x0, x1, y0, y1 = cx - side, cx + side, cy - side, cy + side
        if x1 - x0 <= 0 or y1 - y0 <= 0:
            return
        self._set_limits(((x0, x1), (y0, y1)))

    def _set_limits(self, limits):
        info, marks = self.info, self.marks()
        marks.limits = limits
        info.ax.set_xlim(*limits[0])
        info.ax.set_ylim(*limits[1])
        self.canvas.draw_idle()

    # ---------------------------------------------------------------- events

    def on_key(self, event):
        if event.key in (" ", "space") and self.info is not None:
            self.whole_view()

    def on_enter(self, _event):
        """The keyboard to the plot under the pointer (for the space bar)."""
        if hasattr(self.canvas, "setFocus"):
            self.canvas.setFocus()

    def on_scroll(self, event):
        if self.info is None or event.inaxes is not self.info.ax:
            return
        self.zoom(event.xdata, event.ydata, ZOOM_STEP if event.step > 0 else 1 / ZOOM_STEP)

    def on_press(self, event):
        info = self.info
        if info is None or event.inaxes is not info.ax:
            return
        if event.button == 3:
            self.show_menu(event)
            return
        if event.button != 1:
            return
        if event.dblclick:
            self._press = None
            self.whole_view()
            return
        self._press = (event.x, event.y, event.xdata, event.ydata, self.hit(event.x, event.y))
        self._dragged = False

    def on_motion(self, event):
        if self._press is None or self.info is None:
            return
        x, y, xdata, ydata, hit = self._press
        if not self._dragged and math.hypot(event.x - x, event.y - y) < CLICK_PIXELS:
            return
        self._dragged = True
        if event.inaxes is not self.info.ax or event.xdata is None:
            return
        if hit is None:
            self._draw_rectangle(xdata, ydata, event.xdata, event.ydata)
        elif hit.kind == "line":
            self._drag_line(hit.index, event.xdata, event.ydata)
        else:
            frequency = self.frequency_at(event.xdata, event.ydata)
            if frequency is not None and frequency != self.marks().markers[hit.index]:
                self.move_marker(hit.index, frequency)

    def on_release(self, event):
        if self._press is None or self.info is None:
            return
        x, y, xdata, ydata, hit = self._press
        self._press = None
        if self._rectangle is not None:
            self._rectangle.remove()
            self._rectangle = None
            if event.xdata is not None and event.inaxes is self.info.ax:
                self.zoom_to(xdata, ydata, event.xdata, event.ydata)
            else:
                self.canvas.draw_idle()
            return
        if self._dragged:
            return
        if hit is not None and hit.kind == "line":
            self.edit_line(hit.index)
        elif hit is not None:
            self.edit_marker(hit.index)
        elif self.info.kind == "smith":
            self.add_marker(self.frequency_at(xdata, ydata))

    def _drag_line(self, index: int, xdata: float, ydata: float):
        marks = self.marks()
        if self.info.kind == "smith":
            radius = min(math.hypot(xdata, ydata), 0.999)
            value = 20 * math.log10(max(radius, 1e-3))
        else:
            value = ydata
        marks.lines[index] = round(float(value), 2)
        self._changed()

    def _draw_rectangle(self, x0, y0, x1, y1):
        from matplotlib.patches import Rectangle

        ax = self.info.ax
        if self._rectangle is None:
            self._rectangle = Rectangle((x0, y0), 0, 0, fill=False, linestyle="--",
                                        linewidth=1.0, edgecolor=ax.xaxis.label.get_color(),
                                        zorder=9)
            ax.add_patch(self._rectangle)
        self._rectangle.set_bounds(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
        self.canvas.draw_idle()

