"""Dialogs of the main window: define a port, set up the study, export an image.

Lengths are typed in the display unit of the window (mm by default) and
stored in metres (interface/core/units.py); frequencies are typed in MHz and
stored in Hz. Every text goes through interface.gui.i18n.tr, so a dialog opens
in the language of the window.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from interface.core import (
    CutPortDef, DisplayUnits, GapPortDef, PortDef, StudyDef, SweepStudyDef,
)
from interface.core.project import (
    PORT_TYPE_DELTA_GAP_CUT, PORT_TYPE_DELTA_GAP_EDGE, PORT_TYPE_ENHANCED_GAP,
    STUDY_TYPE_RADIATION, STUDY_TYPE_SWEEP, SWEEP_MAX_POINTS, SWEEP_MIN_POINTS,
)
from interface.core.units import (
    FREQUENCY_UNITS, LENGTH_UNITS, format_frequency, format_length, format_number, from_metres,
    to_metres,
)
from interface.gui.i18n import tr

# Directions offered in the port dialog: label -> unit vector. The labels are
# the same in every language.
AXIS_DIRECTIONS = {
    "+x": (1.0, 0.0, 0.0), "−x": (-1.0, 0.0, 0.0),
    "+y": (0.0, 1.0, 0.0), "−y": (0.0, -1.0, 0.0),
    "+z": (0.0, 0.0, 1.0), "−z": (0.0, 0.0, -1.0),
}
CUSTOM_DIRECTION = "Other…"     # English label of the free-vector choice (key "custom")

_COORDINATE_LIMIT = 1e9   # in the display unit: no practical limit


def _spin(minimum: float, maximum: float, decimals: int, value: float = 0.0,
          suffix: str = "") -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(minimum, maximum)
    box.setDecimals(decimals)
    box.setValue(value)
    if suffix:
        box.setSuffix(f" {suffix}")
    box.setAlignment(Qt.AlignmentFlag.AlignRight)
    return box


def _row(*widgets: QWidget) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    for widget in widgets:
        layout.addWidget(widget)
    return row


def _ok_cancel(ok_text: str | None = None) -> QDialogButtonBox:
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                               | QDialogButtonBox.StandardButton.Cancel)
    if ok_text is not None:
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(ok_text)
    return buttons


def axis_label(direction) -> str | None:
    """The label of AXIS_DIRECTIONS that `direction` points along, or None."""
    v = np.asarray(direction, dtype=float)
    norm = np.linalg.norm(v)
    if norm == 0:
        return None
    for label, axis in AXIS_DIRECTIONS.items():
        if np.allclose(v / norm, axis, atol=1e-12):
            return label
    return None


# Port types offered in the dialog: type of project.json -> English label.
PORT_TYPES = {
    PORT_TYPE_DELTA_GAP_EDGE: "Delta gap on one RWG edge",
    PORT_TYPE_DELTA_GAP_CUT: "Delta gap on a cut across the conductor",
    PORT_TYPE_ENHANCED_GAP: "Enhanced gap",
}


def default_cut(lo, hi) -> tuple[tuple, tuple, tuple]:
    """A first guess of a cut port for a mesh of bounding box [lo, hi] (m):
    across the middle, along the narrowest non-flat extent (the width of a
    strip), the current along the longest one. Returns (p_start, p_end,
    direction)."""
    lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
    size = hi - lo
    order = np.argsort(size)
    flat = size <= 1e-9 * max(float(size.max()), 1e-300)
    across = next((int(i) for i in order if not flat[i]), int(order[-1]))
    along = int(order[-1]) if int(order[-1]) != across else int(order[-2])
    centre = 0.5 * (lo + hi)
    start, end = centre.copy(), centre.copy()
    start[across], end[across] = lo[across], hi[across]
    direction = np.zeros(3)
    direction[along] = 1.0
    return tuple(start), tuple(end), tuple(direction)


class PortDialog(QDialog):
    """Type, name, position and current direction of a port, and its source.

    Three types: one RWG edge (a point; the solver takes the edge across the
    direction nearest to it), a cut across the conductor (its two ends; the
    solver takes every edge lying on the segment), or an enhanced gap (a
    point on the conductor and the width W of the gap: a uniform field v / W
    along the direction, across the whole conductor).

    `locate(port)` places the port on the mesh with the solver's rule and
    returns an interface.core.simulation.PortPlacement, or raises with a
    message; it is called at every change, and the dialog shows the edges
    found. `preview(placement or None)` lets the window show them in the
    3-D view. OK stays disabled while the port finds no edge or the name is
    empty or taken.
    """

    def __init__(self, parent, *, locate: Callable, preview: Callable | None = None,
                 port: PortDef | CutPortDef | GapPortDef | None = None, taken_names=(),
                 length_unit: str = "mm", default_point=(0.0, 0.0, 0.0),
                 default_cut=None, default_direction=(1.0, 0.0, 0.0),
                 default_gap_width: float = 1e-3, default_name: str = "P1"):
        super().__init__(parent)
        self.setWindowTitle(tr("Edit port") if port else tr("Add port"))
        self._locate = locate
        self._preview = preview or (lambda placement: None)
        self._taken = set(taken_names)
        self._unit = length_unit
        self._placement = None

        is_cut = port is not None and port.type == PORT_TYPE_DELTA_GAP_CUT
        self.type_combo = QComboBox()
        for kind, label in PORT_TYPES.items():
            self.type_combo.addItem(tr(label), kind)
        self.type_combo.setCurrentIndex(self.type_combo.findData(
            port.type if port else PORT_TYPE_DELTA_GAP_EDGE))

        self.name_edit = QLineEdit(port.name if port else default_name)
        if default_cut is None:
            centre = np.asarray(default_point, dtype=float)
            default_cut = (tuple(centre), tuple(centre), default_direction)
        is_gap = port is not None and port.type == PORT_TYPE_ENHANCED_GAP
        point = port.location if port is not None else default_point
        start, end = (port.p_start, port.p_end) if is_cut else default_cut[:2]
        self.point_boxes = self._coordinate_boxes(point)
        self.start_boxes = self._coordinate_boxes(start)
        self.end_boxes = self._coordinate_boxes(end)
        width = port.gap_width if is_gap else default_gap_width
        self.gap_width_box = _spin(1e-4, _COORDINATE_LIMIT, 4, from_metres(width, length_unit),
                                   length_unit)

        # Item data: the axis label, or "custom" for a free vector.
        self.direction_combo = QComboBox()
        for label in AXIS_DIRECTIONS:
            self.direction_combo.addItem(label, label)
        self.direction_combo.addItem(tr(CUSTOM_DIRECTION), "custom")
        direction = port.direction if port else default_direction
        self.direction_boxes = [_spin(-1e6, 1e6, 4, value) for value in direction]
        self.direction_combo.setCurrentIndex(
            self.direction_combo.findData(axis_label(direction) or "custom"))
        self.custom_direction = _row(*self.direction_boxes)

        self.amplitude_box = _spin(1e-9, 1e9, 4, port.amplitude if port else 1.0, "V")
        self.phase_box = _spin(-360.0, 360.0, 2, port.phase_deg if port else 0.0, "°")

        self.placement_label = QLabel()
        self.placement_label.setWordWrap(True)
        self.placement_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.placement_label.setMinimumWidth(420)

        self.form = form = QFormLayout()
        form.addRow(tr("Type"), self.type_combo)
        form.addRow(tr("Name"), self.name_edit)
        self.point_row = _row(*self.point_boxes)
        self.start_row = _row(*self.start_boxes)
        self.end_row = _row(*self.end_boxes)
        self.point_label = QLabel()
        form.addRow(self.point_label, self.point_row)
        form.addRow(tr("Cut start x, y, z ({unit})").format(unit=length_unit), self.start_row)
        form.addRow(tr("Cut end x, y, z ({unit})").format(unit=length_unit), self.end_row)
        form.addRow(tr("Current direction"), self.direction_combo)
        form.addRow("", self.custom_direction)
        form.addRow(tr("Gap width W (along the current)"), self.gap_width_box)
        form.addRow(tr("Voltage (peak)"), self.amplitude_box)
        form.addRow(tr("Phase"), self.phase_box)
        self.hint = QLabel()
        self.hint.setWordWrap(True)

        self.buttons = _ok_cancel()
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.hint)
        layout.addWidget(self.placement_label)
        layout.addWidget(self.buttons)

        self.name_edit.textChanged.connect(self._update)
        self.type_combo.currentIndexChanged.connect(self._on_type_choice)
        self.direction_combo.currentIndexChanged.connect(self._on_direction_choice)
        for box in (*self.point_boxes, *self.start_boxes, *self.end_boxes, *self.direction_boxes,
                    self.gap_width_box):
            box.valueChanged.connect(self._update)
        self._on_type_choice()
        self._on_direction_choice()

    def _coordinate_boxes(self, values) -> list[QDoubleSpinBox]:
        return [_spin(-_COORDINATE_LIMIT, _COORDINATE_LIMIT, 4, from_metres(value, self._unit),
                      self._unit) for value in values]

    # -- values ----------------------------------------------------------------

    @property
    def port_type(self) -> str:
        return self.type_combo.currentData()

    def _direction(self) -> tuple[float, float, float]:
        choice = self.direction_combo.currentData()
        if choice in AXIS_DIRECTIONS:
            return AXIS_DIRECTIONS[choice]
        return tuple(box.value() for box in self.direction_boxes)

    def _metres(self, boxes) -> tuple[float, float, float]:
        return tuple(to_metres(box.value(), self._unit) for box in boxes)

    def port(self) -> PortDef | CutPortDef | GapPortDef:
        """The port as typed (lengths converted to metres)."""
        common = dict(name=self.name_edit.text().strip(), direction=self._direction(),
                      amplitude=self.amplitude_box.value(), phase_deg=self.phase_box.value())
        if self.port_type == PORT_TYPE_ENHANCED_GAP:
            return GapPortDef(feed_point=self._metres(self.point_boxes),
                              gap_width=to_metres(self.gap_width_box.value(), self._unit),
                              **common)
        if self.port_type == PORT_TYPE_DELTA_GAP_CUT:
            return CutPortDef(p_start=self._metres(self.start_boxes),
                              p_end=self._metres(self.end_boxes), **common)
        return PortDef(point=self._metres(self.point_boxes), **common)

    @property
    def placement(self):
        """The edges found for the current values, or None."""
        return self._placement

    # -- updates ---------------------------------------------------------------

    def _on_type_choice(self, *_):
        cut = self.port_type == PORT_TYPE_DELTA_GAP_CUT
        gap = self.port_type == PORT_TYPE_ENHANCED_GAP
        self.point_label.setText(
            (tr("Gap centre x, y, z ({unit})") if gap else tr("Point x, y, z ({unit})"))
            .format(unit=self._unit))
        self.form.setRowVisible(self.point_row, not cut)
        self.form.setRowVisible(self.start_row, cut)
        self.form.setRowVisible(self.end_row, cut)
        self.form.setRowVisible(self.gap_width_box, gap)
        if cut:
            hint = tr("The solver feeds every mesh edge lying on the segment from the start to "
                      "the end of the cut, all with the same voltage. The cut must follow mesh "
                      "edges from one side of the conductor to the other; the current crosses "
                      "it along the direction.")
        elif gap:
            hint = tr("Enhanced gap (Ding et al. 2013): a uniform field V / W along the current "
                      "direction, in a gap of width W (its length along the direction) across "
                      "the whole conductor at the point, which must be on the conductor. "
                      "Another conductor crossing the gap is not fed. As W tends to 0 the "
                      "result tends to the delta gap on the cut through the point; a real "
                      "feed gap is about 1 mm.")
        else:
            hint = tr("The solver feeds the mesh edge nearest to the point among the edges "
                      "lying across the current direction (delta gap on one RWG edge).")
        self.hint.setText(hint)
        self._update()
        self.adjustSize()

    def _on_direction_choice(self, *_):
        choice = self.direction_combo.currentData()
        custom = choice == "custom"
        if not custom:  # start "Other…" from the last axis chosen
            for box, value in zip(self.direction_boxes, AXIS_DIRECTIONS[choice]):
                box.blockSignals(True)
                box.setValue(value)
                box.blockSignals(False)
        self.form.setRowVisible(self.custom_direction, custom)
        self._update()

    def _update(self, *_):
        name = self.name_edit.text().strip()
        problems = []
        if not name:
            problems.append(tr("Give the port a name."))
        elif name in self._taken:
            problems.append(tr("Another port is already named '{name}'.").format(name=name))
        self._placement = None
        cut = self.port_type == PORT_TYPE_DELTA_GAP_CUT
        gap = self.port_type == PORT_TYPE_ENHANCED_GAP
        if not any(self._direction()):
            problems.append(tr("The current direction must not be the zero vector."))
        elif cut and self._metres(self.start_boxes) == self._metres(self.end_boxes):
            problems.append(tr("The start and the end of the cut must be two different points."))
        else:
            try:
                self._placement = self._locate(self.port())
            except Exception as error:  # the solver's message says what to change
                problems.append(tr("No feed edge: {reason}").format(reason=error))
        if self._placement is not None:
            p = self._placement
            mid = ", ".join(format_number(from_metres(x, self._unit)) for x in p.midpoint)
            if gap:
                found = tr("✓ {count} RWG function(s) fed in the gap of width {width} at "
                           "({middle}) {unit}.").format(
                    count=p.n_edges, width=format_length(p.gap_width, self._unit), middle=mid,
                    unit=self._unit)
            elif cut:
                found = tr("✓ {count} feed edge(s) on the cut: total length {length}, "
                           "middle ({middle}) {unit}.").format(
                    count=p.n_edges, length=format_length(p.length, self._unit), middle=mid,
                    unit=self._unit)
            else:
                found = tr("✓ Feed edge #{edge}: length {length}, middle ({middle}) {unit}."
                           ).format(edge=p.edge_index, length=format_length(p.length, self._unit),
                                    middle=mid, unit=self._unit)
            self.placement_label.setText("\n".join([found, *placement_warnings(p), *problems]))
        else:
            self.placement_label.setText("\n".join(f"✗ {text}" for text in problems))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not problems)
        self._preview(self._placement)


def placement_warnings(placement) -> list[str]:
    """The warnings of a port placement, one line each, ready to show."""
    return [f"⚠ {message}" for message in placement.warnings]


# Study types of the dialog: value -> English label (shown through tr).
STUDY_TYPES = {
    STUDY_TYPE_RADIATION: "Radiation at one frequency",
    STUDY_TYPE_SWEEP: "Frequency sweep",
}


class StudyDialog(QDialog):
    """The study: radiation at one frequency, or a frequency sweep (start,
    stop, number of frequencies), and the reference impedance of S11.

    Frequencies are typed in `frequency_unit` (the project's), which the unit
    box next to them changes for this dialog. `longest_edge` (m), if given, is
    used to show how the mesh compares with the wavelength at the highest
    frequency: the usual rule for RWG meshes is edges shorter than λ/10.
    """

    SPEED_OF_LIGHT = 299_792_458.0  # m/s, only for the λ shown in the dialog
    # Decimals of the frequency boxes in each unit: down to 1 Hz.
    _DECIMALS = {"Hz": 0, "kHz": 3, "MHz": 6, "GHz": 9}

    def __init__(self, parent, *, study=None, longest_edge: float | None = None,
                 length_unit: str = "mm", frequency_unit: str = "MHz"):
        super().__init__(parent)
        self.setWindowTitle(tr("Study"))
        self._longest_edge = longest_edge
        self._unit = length_unit
        self._frequency_unit = frequency_unit

        sweep = study if isinstance(study, SweepStudyDef) else None
        single = study if isinstance(study, StudyDef) else None
        # Each page starts from the other's values when it has none of its own.
        frequency = single.frequency if single else (
            0.5 * (sweep.start + sweep.stop) if sweep else 1e9)
        start, stop = (sweep.start, sweep.stop) if sweep else (0.8 * frequency, 1.2 * frequency)
        self.type_combo = QComboBox()
        for value, text in STUDY_TYPES.items():
            self.type_combo.addItem(tr(text), value)
        self.type_combo.setCurrentIndex(self.type_combo.findData(
            STUDY_TYPE_SWEEP if sweep else STUDY_TYPE_RADIATION))
        self.unit_combo = QComboBox()
        for unit in FREQUENCY_UNITS:
            self.unit_combo.addItem(unit, unit)
        self.unit_combo.setCurrentIndex(self.unit_combo.findData(frequency_unit))
        self.frequency_box = QDoubleSpinBox()
        self.start_box = QDoubleSpinBox()
        self.stop_box = QDoubleSpinBox()
        for box, value in ((self.frequency_box, frequency), (self.start_box, start),
                           (self.stop_box, stop)):
            box.setAlignment(Qt.AlignmentFlag.AlignRight)
            self._set_box(box, value)
        self.points_box = QSpinBox()
        self.points_box.setRange(SWEEP_MIN_POINTS, SWEEP_MAX_POINTS)
        self.points_box.setValue(sweep.points if sweep else 101)
        self.points_box.setAlignment(Qt.AlignmentFlag.AlignRight)
        reference = study.reference_impedance if study is not None else 50.0
        self.z0_box = _spin(1e-3, 1e6, 3, reference, "Ω")
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumWidth(380)

        self.form = QFormLayout()
        self.form.addRow(tr("Type"), self.type_combo)
        self.form.addRow(tr("Frequency unit"), self.unit_combo)
        self.form.addRow(tr("Frequency"), self.frequency_box)
        self.form.addRow(tr("Start frequency"), self.start_box)
        self.form.addRow(tr("Stop frequency"), self.stop_box)
        self.form.addRow(tr("Frequencies"), self.points_box)
        self.form.addRow(tr("Reference impedance Z0 (for S11)"), self.z0_box)
        self.buttons = _ok_cancel()
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(self.form)
        layout.addWidget(self.hint)
        layout.addWidget(self.buttons)
        for box in (self.frequency_box, self.start_box, self.stop_box):
            box.valueChanged.connect(self._update)
        self.points_box.valueChanged.connect(self._update)
        self.type_combo.currentIndexChanged.connect(self._update)
        self.unit_combo.currentIndexChanged.connect(self._on_unit_changed)
        self._update()

    @property
    def frequency_unit(self) -> str:
        return self._frequency_unit

    def _size(self) -> float:
        return FREQUENCY_UNITS[self._frequency_unit]

    def _set_box(self, box, value_hz: float):
        """Range, decimals, suffix of a frequency box in the current unit, and its value."""
        size = self._size()
        box.blockSignals(True)
        box.setDecimals(self._DECIMALS[self._frequency_unit])
        box.setRange(1.0 / size, 1e13 / size)
        box.setSuffix(f" {self._frequency_unit}")
        box.setValue(value_hz / size)
        box.blockSignals(False)

    def _hz(self, box) -> float:
        return box.value() * self._size()

    def _on_unit_changed(self, _index):
        values = [self._hz(box) for box in (self.frequency_box, self.start_box, self.stop_box)]
        self._frequency_unit = self.unit_combo.currentData()
        for box, value in zip((self.frequency_box, self.start_box, self.stop_box), values):
            self._set_box(box, value)
        self._update()

    @property
    def is_sweep(self) -> bool:
        return self.type_combo.currentData() == STUDY_TYPE_SWEEP

    def study(self):
        """The StudyDef or SweepStudyDef the fields give."""
        z0 = self.z0_box.value()
        if self.is_sweep:
            return SweepStudyDef(start=self._hz(self.start_box), stop=self._hz(self.stop_box),
                                 points=self.points_box.value(), reference_impedance=z0)
        return StudyDef(frequency=self._hz(self.frequency_box), reference_impedance=z0)

    def _update(self, *_):
        sweep = self.is_sweep
        self.form.setRowVisible(self.frequency_box, not sweep)
        for box in (self.start_box, self.stop_box, self.points_box):
            self.form.setRowVisible(box, sweep)
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if sweep and self.stop_box.value() <= self.start_box.value():
            ok.setEnabled(False)
            self.hint.setText(tr("The stop frequency must be above the start frequency."))
            return
        ok.setEnabled(True)
        highest = self._hz(self.stop_box if sweep else self.frequency_box)
        wavelength = self.SPEED_OF_LIGHT / highest
        text = f"λ = {format_length(wavelength, 'm' if wavelength >= 1 else self._unit)}"
        if sweep:
            step = (self._hz(self.stop_box) - self._hz(self.start_box)) / (self.points_box.value() - 1)
            text = tr("Step {step}; at the stop frequency, ").format(
                step=format_frequency(step)) + text   # its own prefix: a step is small
        if self._longest_edge:
            ratio = wavelength / self._longest_edge
            text += tr("; longest mesh edge = λ/{ratio}").format(ratio=format_number(ratio, 3))
            if ratio < 10:
                text += tr(" — coarser than λ/10: the result may be inaccurate, refine the mesh.")
            text += "."
        self.hint.setText(text)

    @staticmethod
    def wavelength_ratio(frequency: float, longest_edge: float) -> float:
        """λ / longest edge (the mesh is fine enough when it is >= 10)."""
        return StudyDialog.SPEED_OF_LIGHT / frequency / longest_edge if longest_edge else math.inf


class UnitsDialog(QDialog):
    """The units the project shows and takes lengths and frequencies in (as
    CST's Units dialog). The values stay in SI: only what is shown changes."""

    def __init__(self, parent, *, units: DisplayUnits | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Units"))
        units = units or DisplayUnits()
        self.length_combo = QComboBox()
        for unit in LENGTH_UNITS:
            self.length_combo.addItem(unit, unit)
        self.length_combo.setCurrentIndex(self.length_combo.findData(units.length))
        self.frequency_combo = QComboBox()
        for unit in FREQUENCY_UNITS:
            self.frequency_combo.addItem(unit, unit)
        self.frequency_combo.setCurrentIndex(self.frequency_combo.findData(units.frequency))
        form = QFormLayout()
        form.addRow(tr("Length"), self.length_combo)
        form.addRow(tr("Frequency"), self.frequency_combo)
        note = QLabel(tr("The project stores every value in SI (metres, hertz): only the "
                         "values shown and typed change."))
        note.setWordWrap(True)
        self.buttons = _ok_cancel()
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(self.buttons)

    def units(self) -> DisplayUnits:
        return DisplayUnits(length=self.length_combo.currentData(),
                            frequency=self.frequency_combo.currentData())


# Image formats of File > Export image: extension -> label (English, shown
# through tr). PNG is a raster image (its size set by the scale); SVG, PDF and
# EPS keep text, colour bar and lines as vectors, with the 3-D surfaces
# embedded as a raster (VTK's GL2PS).
EXPORT_FORMATS = {
    ".png": "PNG image",
    ".svg": "SVG (vector text and lines)",
    ".pdf": "PDF (vector text and lines)",
    ".eps": "EPS (vector text and lines)",
}
# Backgrounds: key -> label. "white" and "transparent" also draw text and
# edges with the colours of the light theme, as a figure in a paper needs.
EXPORT_BACKGROUNDS = {
    "white": "White (for a paper)",
    "window": "As in the window",
    "transparent": "Transparent (PNG only)",
}


class ExportImageDialog(QDialog):
    """File, format, size, background and content of an image of the 3-D view.

    `view_size` is the size of the 3-D view in pixels (width, height): a PNG
    is that size times the scale. `options` pre-fills the fields (the window
    remembers the last choices).
    """

    def __init__(self, parent, *, view_size=(800, 600), options: dict | None = None,
                 has_colour_bar: bool = False):
        super().__init__(parent)
        self.setWindowTitle(tr("Export image"))
        options = options or {}
        self._view_size = view_size

        self.path_edit = QLineEdit(options.get("path", ""))
        browse = QPushButton(tr("Browse…"))
        browse.clicked.connect(self._browse)
        self.format_label = QLabel()

        self.scale_box = QSpinBox()
        self.scale_box.setRange(1, 6)
        self.scale_box.setValue(int(options.get("scale", 3)))
        self.scale_box.setSuffix(" ×")
        self.size_label = QLabel()

        self.background_combo = QComboBox()
        for key, label in EXPORT_BACKGROUNDS.items():
            self.background_combo.addItem(tr(label), key)
        index = self.background_combo.findData(options.get("background", "white"))
        self.background_combo.setCurrentIndex(max(index, 0))

        self.axes_box = QCheckBox(tr("Orientation axes"))
        self.axes_box.setChecked(bool(options.get("axes", False)))
        self.colour_bar_box = QCheckBox(tr("Colour bar"))
        self.colour_bar_box.setChecked(bool(options.get("colour_bar", True)))
        self.colour_bar_box.setEnabled(has_colour_bar)
        self.labels_box = QCheckBox(tr("Port names"))
        self.labels_box.setChecked(bool(options.get("labels", True)))

        self.problem_label = QLabel()
        self.problem_label.setWordWrap(True)

        form = QFormLayout()
        form.addRow(tr("File"), _row(self.path_edit, browse))
        form.addRow(tr("Format"), self.format_label)
        form.addRow(tr("Scale (PNG)"), _row(self.scale_box, self.size_label))
        form.addRow(tr("Background"), self.background_combo)
        form.addRow(tr("Show"), _row(self.axes_box, self.colour_bar_box, self.labels_box))
        self.buttons = _ok_cancel(tr("Export"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.problem_label)
        layout.addWidget(self.buttons)
        self.setMinimumWidth(560)

        self.path_edit.textChanged.connect(self._update)
        self.scale_box.valueChanged.connect(self._update)
        self.background_combo.currentIndexChanged.connect(self._update)
        self._update()

    def _browse(self):
        filters = ";;".join(f"{tr(label)} (*{ext})" for ext, label in EXPORT_FORMATS.items())
        path, _ = QFileDialog.getSaveFileName(self, tr("Export image"), self.path_edit.text(),
                                              filters)
        if path:
            self.path_edit.setText(path)
            self._confirmed = Path(path)   # the file dialog already asked to replace it

    def accept(self):
        """Ask before replacing an existing file, unless Browse… just asked."""
        path = Path(self.options()["path"])
        if path.exists() and path != getattr(self, "_confirmed", None):
            answer = QMessageBox.question(
                self, tr("Export image"),
                tr("{file} already exists in {folder}.\nReplace it?").format(
                    file=path.name, folder=path.parent),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        super().accept()

    def options(self) -> dict:
        """The choices, as MainWindow.export_image takes them (plus "path")."""
        return {
            "path": self.path_edit.text().strip(),
            "scale": self.scale_box.value(),
            "background": self.background_combo.currentData(),
            "axes": self.axes_box.isChecked(),
            "colour_bar": self.colour_bar_box.isChecked(),
            "labels": self.labels_box.isChecked(),
        }

    def _update(self, *_):
        options = self.options()
        suffix = Path(options["path"]).suffix.lower() if options["path"] else ""
        raster = suffix in ("", ".png")
        self.format_label.setText(tr(EXPORT_FORMATS[suffix]) if suffix in EXPORT_FORMATS else "—")
        width, height = self._view_size
        scale = options["scale"]
        self.size_label.setText(f"{width * scale} × {height * scale} px" if raster
                                else tr("vector: size of the view"))
        self.scale_box.setEnabled(raster)
        problems = []
        if not options["path"]:
            problems.append(tr("Choose a file."))
        elif suffix not in EXPORT_FORMATS:
            problems.append(tr("The file must end with {suffixes}.").format(
                suffixes=", ".join(EXPORT_FORMATS)))
        if options["background"] == "transparent" and not raster:
            problems.append(tr("A transparent background is only possible in PNG."))
        self.problem_label.setText("\n".join(problems))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not problems)
