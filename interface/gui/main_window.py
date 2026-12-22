"""Main window: model tree, properties and console docked around a 3-D view.

Milestone 1: display a .msh file. Milestone 2: projects — create, open, and
import a mesh into the open project (interface/README.md). Milestone 3: define
delta-gap ports and the study (one frequency), run the solver, show Z_in, S11,
the input power and the surface current |J|; standard views (keys 0-6), images
of the view for a paper (File > Export image), English or French (View > Language).
Milestone 5: frequency sweep (|S11|, Z_in, Smith chart, Touchstone export,
imported curves) and the progress of a run in the status bar.

Every action that changes the project saves it at once (Project.import_mesh,
add_port, ..., call Project.save), so there is no "unsaved changes" state and
no Save menu.

The solver runs in another process (interface/core/run_worker.py) started with
QProcess: the window stays responsive, prints the solver's messages in its
console as they come, and can stop the run.

Every text goes through interface.gui.i18n.tr. The fixed texts (menus,
actions, panels) are registered with `_translated`, so that a change of
language rewrites them at once; the others (tree, properties, dialogs) are
made again when they are shown.
"""

import html
import json
import os
import sys
import time
import traceback
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import numpy as np
import shiboken6
from PySide6.QtCore import (
    QKeyCombination, QProcess, QProcessEnvironment, QSettings, Qt, QTimer, QUrl,
)
from PySide6.QtGui import (
    QAction, QActionGroup, QDesktopServices, QFont, QImage, QKeySequence, QUndoCommand,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDockWidget,
    QDoubleSpinBox, QFileDialog, QHeaderView, QInputDialog, QLabel, QMainWindow, QMenu,
    QMessageBox, QPlainTextEdit, QProgressBar, QStackedWidget, QTableWidget, QTableWidgetItem,
    QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from pyvistaqt import QtInteractor

import interface
from interface.core import Project, ProjectError, SurfaceMesh, SweepStudyDef
from interface.core.project import PORT_TYPE_DELTA_GAP_CUT, PORT_TYPE_ENHANCED_GAP
from interface.core.simulation import (
    COMPLETED, PortPlacementError, SimulationError, SolverMesh, check_ports, latest_completed_run,
    load_run, locate_port, mark_stopped, parse_progress, prepare_run,
)
from interface.core.touchstone import ReferenceError, read_reference, write_touchstone
from interface.core.units import (
    format_complex, format_frequency, format_length, format_number, from_metres,
)
from interface.gui import i18n
from interface.gui.dialogs import (
    EXPORT_FORMATS, ExportImageDialog, PortDialog, StudyDialog, UnitsDialog, axis_label,
    default_cut, placement_warnings,
)
from interface.gui import help as help_pages
from interface.gui.i18n import tr
from interface.gui.mesh_view import (
    DEFAULT_VIEW, STANDARD_VIEWS, port_glyphs, set_standard_view, to_polydata, view_scale,
)
from interface.gui.results import (
    RESULT_VIEWS, Choice, DrawContext, Toggle, available_views,
)
from interface.gui.plot_interaction import PlotInteraction
from interface.gui.sweep_results import PlotMarks, detach_hover
from interface.gui.theme import THEMES, apply_theme, view3d_colours


APP_TITLE = "HarmoLab"

# Console message levels: the prefix keeps the level readable without colour.
_LOG_PREFIX = {"info": "", "solver": "", "warning": "Warning: ", "error": "Error: "}
_LOG_COLOUR_KEY = {"solver": "LogMuted", "warning": "LogWarning", "error": "LogError"}

# QSettings key of the folder shown by File > Import mesh (application
# preference, like the theme: not part of the project).
_IMPORT_MESH_DIR_KEY = "dialogs/import_mesh_dir"

# Data stored on the tree items (Qt.UserRole): what the item stands for.
_ROLE = Qt.ItemDataRole.UserRole
# RUN: a run of the Results branch; RESULT: one of its results (name: the key
# of interface.gui.results.RESULT_VIEWS).
MESH, PORT, STUDY, RUN, RESULT = "mesh", "port", "study", "run", "result"

# Top-level items of the tree: key -> English label.
_TREE_ROOTS = {"Geometry": "Geometry", "Mesh": "Mesh", "Ports": "Ports", "Studies": "Studies",
               "Results": "Results"}

# Root of the repository: the solver process imports `interface` from there.
_REPO_ROOT = Path(interface.__file__).resolve().parent.parent

# QSettings keys of the view preferences (application, not project).
_ORTHOGRAPHIC_KEY = "view/orthographic"
_RESULT_SETTINGS_KEY = "results/{key}"   # display settings of each kind of result (JSON)
_EXPORT_KEY = "dialogs/export_image"   # last choices of File > Export image
_REFERENCE_DIR_KEY = "dialogs/reference_dir"   # folder of the last imported curve


def _last_dir(key: str) -> str:
    """Folder remembered under `key`, or "" (Qt's default) if none or gone."""
    folder = QSettings().value(key, "", type=str)
    return folder if folder and Path(folder).is_dir() else ""


def _remember_dir(key: str, folder) -> None:
    QSettings().setValue(key, str(folder))


def _load_json_setting(key: str) -> dict:
    """A dict stored under `key`, or {} if none or unreadable.

    Stored as one JSON string: PySide6's QSettings.value cannot return a
    dict, and a string reads back the same on every platform.
    """
    text = QSettings().value(key, "", type=str)
    try:
        value = json.loads(text) if text else {}
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _save_json_setting(key: str, value: dict) -> None:
    QSettings().setValue(key, json.dumps(value))


def _load_export_options() -> dict:
    """Last choices of File > Export image, or {}."""
    return _load_json_setting(_EXPORT_KEY)


def _save_export_options(options: dict) -> None:
    _save_json_setting(_EXPORT_KEY, options)


@contextmanager
def _busy():
    """Wait cursor for the duration of a block, restored even on error."""
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


class _ProjectChange(QUndoCommand):
    """One change of the project in the undo stack of the window.

    It keeps the project's state (mesh, ports, study) before and after the
    change: undo restores the first, redo the second. It is pushed once the
    change is made and saved, so the redo that QUndoStack.push() runs at once
    does nothing. `label` is English, translated when shown (the language may
    change); `select` is the tree item to select after undo / redo.
    """

    def __init__(self, window, label: str, args: dict, before, after,
                 select_before=None, select_after=None):
        super().__init__()
        self._window = window
        self.label, self.args = label, args
        self._states = {"undo": (before, select_before), "redo": (after, select_after)}
        self._pushed = False

    def text_now(self) -> str:
        """The change, in the current language."""
        return tr(self.label).format(**self.args)

    def undo(self):
        self._window._restore_state(self, "undo")

    def redo(self):
        if not self._pushed:   # push(): the change is already made
            self._pushed = True
            return
        self._window._restore_state(self, "redo")


class MainWindow(QMainWindow):

    def __init__(self, view3d_theme: dict | None = None, theme_name: str = "Light",
                 console_font: QFont | None = None):
        """view3d_theme: colours of the 3-D view, as returned by
        interface.gui.theme.apply_theme.
        theme_name: name of the theme already applied (a key of THEMES),
        checked in View > Theme.
        console_font: fixed-width font of the console, as returned by
        interface.gui.fonts.apply_fonts (None: the application font).
        The language is the one set with interface.gui.i18n.set_language."""
        super().__init__()
        self._console_font = console_font
        self.setWindowTitle(APP_TITLE)
        self.resize(1400, 850)

        self.project: Project | None = None
        self.mesh: SurfaceMesh | None = None
        # The mesh as the solver sees it (RWG edges), built when first needed.
        self._solver_mesh: SolverMesh | None = None
        # Where each port is placed: name -> PortPlacement, or the error text.
        self._placements: dict = {}
        self._showing_error = False
        self._preview = None            # placement shown while a port dialog is open
        self._editing_port = None       # name of the port that dialog edits (hidden meanwhile)
        self.run = None                 # interface.core.simulation.Run shown, or None
        # Result shown in the 3-D view (a key of RESULT_VIEWS), or None: the model.
        self.shown_result: str | None = None
        # Display settings of each kind of result (application preference).
        self.result_settings = {
            key: view.values(_load_json_setting(_RESULT_SETTINGS_KEY.format(key=key)))
            for key, view in RESULT_VIEWS.items()}
        self.result_controls: dict = {}     # setting key -> widget of the Result tool bar
        self._process: QProcess | None = None
        self._run_dir: Path | None = None
        self._stopping = False
        self._output_buffer = ""
        self._progress_started = 0.0     # time.monotonic() of the first progress line
        # Curves imported (CST, measurement) to draw over the sweep results, and
        # the names of those the user hid; what the user added to each plot
        # (lines, markers, zoom: view key -> PlotMarks). For the session,
        # emptied when another project is opened.
        self.reference_curves: list = []
        self.hidden_curves: set[str] = set()
        self._plot_marks: dict[str, PlotMarks] = {}
        # Fixed texts: (setter, function giving the text), re-applied when the
        # language changes (see _translated).
        self._texts: list = []

        self._show_edges = True
        self._orthographic = QSettings().value(_ORTHOGRAPHIC_KEY, False, type=bool)
        self.theme_name = theme_name
        self.view3d_theme = view3d_theme or view3d_colours(theme_name)
        # Console history (time, level, message): kept so that the console can
        # be redrawn with the colours of a new theme.
        self._log_entries: list[tuple[datetime, str, str]] = []

        # Central widget: the 3-D view (a VTK render window inside Qt).
        self.plotter = QtInteractor(self)
        self._apply_view3d_background()
        self.plotter.add_axes()
        # Results of kind "plot" (polar cuts, ...) are a Matplotlib figure shown
        # in place of the 3-D view: both are pages of one stacked widget.
        self.figure = Figure()
        self.canvas = FigureCanvasQTAgg(self.figure)
        # The layout of a plot depends on its size (margins in points, the
        # figures beside or below the plot): drawn again when it changes.
        self.canvas.mpl_connect("resize_event", lambda event: self._on_plot_resized())
        # Zoom, lines, markers and the right-click menu of the plots.
        self.canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)   # the space bar
        self.plot_interaction = PlotInteraction(self.canvas, self)
        self.central = QStackedWidget()
        self.central.addWidget(self.plotter.interactor)
        self.central.addWidget(self.canvas)
        self.setCentralWidget(self.central)

        if self._orthographic:
            self.plotter.enable_parallel_projection()

        # Undo / redo of the changes to the project (ports, study, mesh), for
        # the session: emptied when another project is opened or created.
        self.undo_stack = QUndoStack(self)
        self.undo_stack.indexChanged.connect(self._on_undo_index_changed)

        self._build_docks()
        self._build_menus()
        self._build_progress()
        self.resizeDocks([self.dock_tree], [380], Qt.Orientation.Horizontal)
        self.resizeDocks([self.dock_console], [170], Qt.Orientation.Vertical)
        self.statusBar().showMessage(tr("No project — File > New project… or Open project…"))
        self._update_actions()
        self.log(tr("Ready."))

    # ------------------------------------------------------------------ units

    @property
    def length_unit(self) -> str:
        """Unit used to *show* and take lengths (a key of LENGTH_UNITS): the
        project's display unit. Values stay in metres everywhere else."""
        return self.project.display_units.length if self.project is not None else "mm"

    @property
    def frequency_unit(self) -> str:
        """Unit used to show and take frequencies (a key of FREQUENCY_UNITS)."""
        return self.project.display_units.frequency if self.project is not None else "MHz"

    def _freq(self, value_hz: float, digits: int = 4) -> str:
        """A frequency in the project's display unit."""
        return format_frequency(value_hz, digits, unit=self.frequency_unit)

    def units_dialog(self) -> bool:
        """Simulation > Units: the units the project shows lengths and frequencies in."""
        if self.project is None:
            return False
        dialog = UnitsDialog(self, units=self.project.display_units)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        return self.set_display_units(dialog.units())

    def set_display_units(self, units) -> bool:
        if self.project is None or units == self.project.display_units:
            return False
        try:
            self.project.set_display_units(units)
        except ProjectError as error:
            self._report_error(tr("Units not saved"), error)
            return False
        self.log(tr("Units: lengths in {length}, frequencies in {frequency}.").format(
            length=units.length, frequency=units.frequency))
        self._update_tree(select=self._selected_key())
        self._refresh_shown_result()
        return True

    # ------------------------------------------------------------------ progress

    def _build_progress(self):
        """The progress of a run, at the right of the status bar: what is being
        computed, a bar, the time left (for a sweep) and a button to stop."""
        self.progress_label = QLabel()
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(220)
        self.progress_bar.setTextVisible(True)
        self.progress_stop = QToolButton()
        self.progress_stop.setDefaultAction(self.act_stop)
        for widget in (self.progress_label, self.progress_bar, self.progress_stop):
            self.statusBar().addPermanentWidget(widget)
            widget.setVisible(False)

    def _show_progress(self, visible: bool):
        for widget in (self.progress_label, self.progress_bar, self.progress_stop):
            widget.setVisible(visible)
        if visible:            # busy until the run says how far it is
            self.progress_bar.setRange(0, 0)
            self.progress_label.setText(tr("Starting the solver …"))
            self._progress_started = 0.0

    def _set_progress(self, progress):
        """Show a Progress (interface.core.simulation) of the run."""
        if self._progress_started == 0.0:
            self._progress_started = time.monotonic()
        self.progress_bar.setRange(0, max(progress.total, 1))
        self.progress_bar.setValue(min(progress.done, progress.total))
        if progress.unit == "frequency":
            self.progress_bar.setFormat(tr("{done} / {total} frequencies").format(
                done=progress.done, total=progress.total))
        else:
            self.progress_bar.setFormat(tr("step {step} / {total}").format(
                step=min(progress.done + 1, progress.total), total=progress.total))
        text = self._progress_text(progress)
        left = self._time_left(progress)
        if left is not None:
            text += "  ·  " + tr("about {time} left").format(time=left)
        self.progress_label.setText(text)

    # The texts of the run's steps (interface.core.simulation._solve), for the catalogue.
    _STEP_TEXTS = ("MoM solution: mesh, impedance matrix, currents", "Far field",
                   "Saving the results", "Preparing the mesh")

    @staticmethod
    def _progress_text(progress) -> str:
        """What the run computes now, in the language of the window: the steps
        of a run are fixed texts; frequency_sweep says "Assembling Z(f) ..."
        or "<f> MHz solved"."""
        if progress.text in MainWindow._STEP_TEXTS:
            return tr(progress.text)
        if progress.text.startswith("Assembling"):
            return tr("Assembling the impedance matrices Z(f)")
        return tr("Solving Z I = V")

    def _time_left(self, progress) -> str | None:
        """The time left of a sweep, from the pace so far (None for steps or at the start)."""
        if progress.unit != "frequency" or progress.done <= 0 or progress.done >= progress.total:
            return None
        elapsed = time.monotonic() - self._progress_started
        seconds = elapsed / progress.done * (progress.total - progress.done)
        if seconds < 60:
            return f"{max(round(seconds), 1)} s"
        if seconds < 3600:
            return f"{int(seconds // 60)} min {int(seconds % 60):02d} s"
        return f"{int(seconds // 3600)} h {int(seconds % 3600 // 60):02d} min"

    # ------------------------------------------------------------------ language

    def _translated(self, setter, make):
        """Call setter(make()) now, and again each time the language changes."""
        self._texts.append((setter, make))
        setter(make())

    def set_language(self, code: str):
        """Show the window in language `code` ("en" or "fr") and remember it.

        The menus, panels, tree, properties and status bar change at once; the
        messages already in the console stay as they were written.
        """
        app = QApplication.instance()
        i18n.set_language(code, app)
        QSettings().setValue(i18n.SETTINGS_KEY, code)
        for action in self.language_group.actions():
            action.setChecked(action.data() == code)
        for setter, make in self._texts:
            setter(make())
        self._update_tree()           # also rewrites the properties
        self.statusBar().clearMessage()
        self._redraw_console()        # the "Warning: " / "Error: " prefixes
        self.log(tr("Language: {name}.").format(name=i18n.LANGUAGES[code]))

    def _on_language_selected(self, action):
        if action.data() != i18n.language():
            self.set_language(action.data())

    # ------------------------------------------------------------------ layout

    def _build_docks(self):
        # Model tree (left, top). "Geometry" waits for a later milestone.
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_tree_menu)
        self.tree.itemSelectionChanged.connect(self._on_tree_selection)
        self.tree.itemDoubleClicked.connect(self._on_tree_double_click)
        self.tree_items = {}
        for key, label in _TREE_ROOTS.items():
            item = QTreeWidgetItem([""])
            self._translated(lambda text, item=item: item.setText(0, text),
                             lambda label=label: tr(label))
            item.setDisabled(key == "Geometry")  # placeholder for a later milestone
            self.tree.addTopLevelItem(item)
            self.tree_items[key] = item
        self.tree_items["Ports"].setData(0, _ROLE, (PORT, None))
        self.tree_items["Studies"].setData(0, _ROLE, (STUDY, None))
        self.dock_tree = self._add_dock("Project", self.tree, Qt.DockWidgetArea.LeftDockWidgetArea)

        # Properties (left, below the tree): read-only two-column table.
        self.properties = QTableWidget(0, 2)
        self._translated(self.properties.setHorizontalHeaderLabels,
                         lambda: [tr("Property"), tr("Value")])
        self.properties.verticalHeader().setVisible(False)
        self.properties.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.properties.setAlternatingRowColors(True)  # AlternateBase of the theme
        header = self.properties.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.dock_properties = self._add_dock("Properties", self.properties, Qt.DockWidgetArea.LeftDockWidgetArea)

        # Console (bottom): messages of the application and of the solver.
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        if self._console_font is not None:
            self.console.setFont(self._console_font)
        self.dock_console = self._add_dock("Console", self.console, Qt.DockWidgetArea.BottomDockWidgetArea)

    def _add_dock(self, title, widget, area) -> QDockWidget:
        """A dock; `title` (English) is also its object name, the same in every language."""
        dock = QDockWidget(self)
        dock.setObjectName(title)  # needed later to save/restore the layout
        self._translated(dock.setWindowTitle, lambda: tr(title))
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _action(self, text, slot, shortcut=None, **kwargs) -> QAction:
        """An action whose `text` (English) follows the language."""
        action = QAction(self, **kwargs)
        self._translated(action.setText, lambda: tr(text))
        if shortcut is not None:
            action.setShortcut(shortcut)
        action.triggered.connect(slot)
        return action

    def _menu(self, parent, title):
        menu = parent.addMenu("")
        self._translated(menu.setTitle, lambda: tr(title))
        return menu

    def _build_menus(self):
        bar = self.menuBar()
        file_menu = self._menu(bar, "&File")
        self.act_new = self._action("&New project…", self._on_new_project, QKeySequence.StandardKey.New)
        self.act_open = self._action("&Open project…", self._on_open_project, QKeySequence.StandardKey.Open)
        # Every change is already saved when it is made: Save writes project.json
        # again (and an older format in the current one), to be sure.
        self.act_save = self._action("&Save project", self.save_project, QKeySequence.StandardKey.Save)
        # A mesh always lives in a project: disabled until one is open.
        self.act_import = self._action("&Import mesh…", self._on_import_mesh, QKeySequence("Ctrl+I"))
        # Images of the 3-D view (a figure for a paper, a slide, ...).
        self.act_export_image = self._action("&Export image…", self.export_image_dialog,
                                             QKeySequence("Ctrl+E"))
        self.act_copy_image = self._action("&Copy image", self.copy_image,
                                           QKeySequence("Ctrl+Shift+C"))
        # A frequency sweep: S11 to a Touchstone file; a curve imported (CST,
        # a measurement) to draw over its results.
        self.act_export_touchstone = self._action("Export &Touchstone (.s1p)…",
                                                  self.export_touchstone_dialog)
        self.act_import_reference = self._action("Import a &curve (Touchstone, CST)…",
                                                 self.import_reference_dialog)
        self.act_clear_references = self._action("Remove the imported curves",
                                                 self.clear_references)
        act_quit = self._action("&Quit", self.close, QKeySequence.StandardKey.Quit)
        for action in (self.act_new, self.act_open, self.act_save, None, self.act_import, None,
                       self.act_export_image, self.act_copy_image, None,
                       self.act_export_touchstone, self.act_import_reference,
                       self.act_clear_references, None, act_quit):
            file_menu.addSeparator() if action is None else file_menu.addAction(action)

        edit_menu = self._menu(bar, "&Edit")
        self.act_undo = self._action("&Undo", self.undo_stack.undo, QKeySequence.StandardKey.Undo)
        self.act_redo = self._action("&Redo", self.undo_stack.redo)
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        # Their text names the change ("Undo Remove port 'P1'"), in the current language.
        self._translated(self.act_undo.setText, lambda: self._undo_redo_text("undo"))
        self._translated(self.act_redo.setText, lambda: self._undo_redo_text("redo"))
        edit_menu.addAction(self.act_undo)
        edit_menu.addAction(self.act_redo)

        sim_menu = self._menu(bar, "&Simulation")
        self.act_add_port = self._action("&Add port…", self.add_port_dialog, QKeySequence("Ctrl+P"))
        self.act_edit_port = self._action("&Edit port…", self._on_edit_selected_port)
        # Del: the port selected in the tree (after a confirmation). A text field
        # with the focus keeps the key for itself (Qt's shortcut override).
        self.act_remove_port = self._action("&Remove port", self._on_remove_selected_port,
                                            QKeySequence.StandardKey.Delete)
        self.act_study = self._action("&Study settings…", self.study_dialog, QKeySequence("Ctrl+F"))
        self.act_units = self._action("&Units…", self.units_dialog)
        self.act_run = self._action("&Run", self.run_simulation, QKeySequence("F5"))
        self.act_stop = self._action("S&top", self.stop_simulation, QKeySequence("Shift+F5"))
        for action in (self.act_add_port, self.act_edit_port, self.act_remove_port, None,
                       self.act_units, self.act_study, None, self.act_run, self.act_stop):
            sim_menu.addSeparator() if action is None else sim_menu.addAction(action)

        view_menu = self._menu(bar, "&View")
        # Standard views: FreeCAD's keys, 0 to 6, on the main keyboard and the keypad.
        views_menu = self._menu(view_menu, "Standard &views")
        self.view_actions = {}
        for key, (label, digit, _, _) in STANDARD_VIEWS.items():
            action = self._action(label, lambda _=False, key=key: self.set_view(key))
            keypad = QKeyCombination(Qt.KeyboardModifier.KeypadModifier, Qt.Key(ord(digit)))
            action.setShortcuts([QKeySequence(digit), QKeySequence(keypad)])
            self._translated(action.setToolTip,
                             lambda label=label, digit=digit:
                             tr("{view} view ({key})").format(view=tr(label), key=digit))
            views_menu.addAction(action)
            self.view_actions[key] = action
        self.act_fit = self._action("&Fit to window", self.plotter.reset_camera, QKeySequence("F"))
        self._translated(self.act_fit.setToolTip, lambda: tr("Fit to window (F)"))
        view_menu.addAction(self.act_fit)
        self.act_orthographic = self._action("&Orthographic projection",
                                             lambda: None, checkable=True,
                                             checked=self._orthographic)
        self.act_orthographic.setShortcut(QKeySequence("O"))
        self._translated(self.act_orthographic.setToolTip,
                         lambda: tr("Orthographic projection (O): no perspective"))
        self.act_orthographic.toggled.connect(self._on_toggle_orthographic)
        view_menu.addAction(self.act_orthographic)
        act_edges = self._action("Show mesh &edges", lambda: None, checkable=True,
                                 checked=self._show_edges)
        act_edges.toggled.connect(self._on_toggle_edges)
        view_menu.addAction(act_edges)

        # Theme sub-menu: one checkable action per theme, only one checked at
        # a time (the group is exclusive). The group's `triggered` fires once
        # per click with the chosen action; `toggled` would fire twice.
        theme_menu = self._menu(view_menu, "&Theme")
        self.theme_group = QActionGroup(self)  # parent keeps it alive
        for name in THEMES:
            action = self._action(name, lambda: None, checkable=True,
                                  checked=(name == self.theme_name))
            action.setData(name)  # the THEMES key, independent of the label
            self.theme_group.addAction(action)
            theme_menu.addAction(action)
        self.theme_group.triggered.connect(self._on_theme_selected)

        # Language sub-menu: each language under its own name.
        language_menu = self._menu(view_menu, "&Language")
        self.language_group = QActionGroup(self)
        for code, name in i18n.LANGUAGES.items():
            action = QAction(name, self, checkable=True, checked=(code == i18n.language()))
            action.setData(code)
            self.language_group.addAction(action)
            language_menu.addAction(action)
        self.language_group.triggered.connect(self._on_language_selected)

        view_menu.addSeparator()
        for dock in (self.dock_tree, self.dock_properties, self.dock_console):
            view_menu.addAction(dock.toggleViewAction())  # show/hide each panel

        # Help: pages on GitHub (interface/help/), the one of what is shown on F1.
        help_menu = self._menu(bar, "&Help")
        self.act_help = self._action("HarmoLab &help", lambda: self.open_help(),
                                     QKeySequence(Qt.Key.Key_F1))
        self._translated(self.act_help.setToolTip,
                         lambda: tr("Help on what is shown or selected (F1)"))
        act_contents = self._action("Help &contents",
                                    lambda: self.open_help("index"))
        act_smith = self._action("Reading a &Smith chart",
                                 lambda: self.open_help("smith_chart"))
        act_issue = self._action("Report a &problem on GitHub…",
                                 lambda: self._open_url(help_pages.issues_url()))
        act_about = self._action("&About HarmoLab", self.about)
        for action in (self.act_help, act_contents, act_smith, None, act_issue, None, act_about):
            help_menu.addSeparator() if action is None else help_menu.addAction(action)

        # Tool bar above the 3-D view: the standard views, fit, projection.
        self.view_toolbar = QToolBar(self)
        self.view_toolbar.setObjectName("Views")
        self._translated(self.view_toolbar.setWindowTitle, lambda: tr("Views"))
        self.view_toolbar.setMovable(False)
        self.view_toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        for action in self.view_actions.values():
            self.view_toolbar.addAction(action)
        self.view_toolbar.addSeparator()
        self.view_toolbar.addAction(self.act_fit)
        self.view_toolbar.addAction(self.act_orthographic)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.view_toolbar)
        view_menu.addAction(self.view_toolbar.toggleViewAction())

        # Result tool bar: the display settings of the result selected in the
        # tree (as CST's contextual tab), filled by _show_result_toolbar;
        # hidden while no result is selected.
        self.result_toolbar = QToolBar(self)
        self.result_toolbar.setObjectName("Result")
        self._translated(self.result_toolbar.setWindowTitle, lambda: tr("Result"))
        self.result_toolbar.setMovable(False)
        self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)   # its own row: room for its settings
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.result_toolbar)
        self.result_toolbar.setVisible(False)
        self.result_toolbar.toggleViewAction().setVisible(False)   # follows the selection

    @property
    def running(self) -> bool:
        return self._process is not None

    def _update_actions(self):
        """Enable each action when it can be used."""
        has_project = self.project is not None
        has_mesh = has_project and self.mesh is not None
        idle = not self.running
        port = self._selected_port_name()
        self.act_new.setEnabled(idle)
        self.act_open.setEnabled(idle)
        self.act_save.setEnabled(has_project)
        self.act_import.setEnabled(has_project and idle)
        self.act_add_port.setEnabled(has_mesh and idle)
        self.act_edit_port.setEnabled(has_mesh and idle and port is not None)
        self.act_remove_port.setEnabled(has_project and idle and port is not None)
        self.act_study.setEnabled(has_project and idle)
        self.act_units.setEnabled(has_project)
        self.act_run.setEnabled(has_mesh and idle and bool(self.project.ports)
                                and self.project.study is not None)
        self.act_stop.setEnabled(self.running)
        self.act_export_image.setEnabled(has_mesh)
        self.act_copy_image.setEnabled(has_mesh)
        sweep = self.run is not None and self.run.is_sweep
        self.act_export_touchstone.setEnabled(sweep)
        self.act_import_reference.setEnabled(sweep)
        self.act_clear_references.setEnabled(bool(self.reference_curves))
        # Not during a run: it uses the project's settings.
        self.act_undo.setEnabled(has_project and idle and self.undo_stack.canUndo())
        self.act_redo.setEnabled(has_project and idle and self.undo_stack.canRedo())
        self.act_undo.setText(self._undo_redo_text("undo"))
        self.act_redo.setText(self._undo_redo_text("redo"))

    # ------------------------------------------------------------------- undo / redo

    def _on_undo_index_changed(self, _index: int):
        # The stack, deleted with the window, empties itself (and says so) on the way.
        if shiboken6.isValid(self.undo_stack):
            self._update_actions()

    def _undo_redo_text(self, which: str) -> str:
        """ "Undo <change>" / "Redo <change>", or "Undo" / "Redo" if there is none."""
        stack = getattr(self, "undo_stack", None)
        index = None
        if stack is not None:
            index = stack.index() - 1 if which == "undo" else stack.index()
        command = stack.command(index) if stack is not None and 0 <= index < stack.count() else None
        if command is None:
            return tr("&Undo") if which == "undo" else tr("&Redo")
        text = tr("&Undo {change}") if which == "undo" else tr("&Redo {change}")
        return text.format(change=command.text_now())

    def _record(self, label: str, before, select_before=None, select_after=None, **args):
        """Push the change just made (project state `before` -> now) on the undo
        stack, unless it changed nothing."""
        after = self.project.state()
        if after != before:
            self.undo_stack.push(_ProjectChange(self, label, args, before, after,
                                                select_before, select_after))

    def _restore_state(self, command: _ProjectChange, which: str):
        """Undo ("undo") or redo ("redo") `command`: put back its state."""
        state, select = command._states[which]
        try:
            with _busy():   # reading a mesh may take a few seconds
                mesh_changed = self.project.restore(state)
        except ProjectError as error:
            self._report_error(tr("Undo failed") if which == "undo" else tr("Redo failed"), error)
            # The project is as before, but no longer where the history says:
            # the history is dropped (after this command has returned).
            QTimer.singleShot(0, self.undo_stack.clear)
            return
        message = tr("Undone: {change}.") if which == "undo" else tr("Redone: {change}.")
        self.log(message.format(change=command.text_now()))
        if mesh_changed:
            if self.project.surface_mesh is None:
                self._clear_mesh()
            else:
                self._show_mesh(self.project.surface_mesh)
            for warning in self.project.warnings:
                self.log(warning, "warning")
        else:
            self._after_model_change(select=select)

    # ------------------------------------------------------------ project actions

    def _on_new_project(self):
        directory = QFileDialog.getExistingDirectory(
            self, tr("New project — choose an empty folder (or create one)"))
        if not directory:
            return
        name, ok = QInputDialog.getText(
            self, tr("New project"), tr("Project name:"), text=Path(directory).name)
        if not ok:
            return
        self.new_project(directory, name)

    def new_project(self, directory, name) -> bool:
        """Create a project in `directory` and make it the open project."""
        try:
            with _busy():
                project = Project.create(directory, name)
        except ProjectError as error:
            self._report_error(tr("New project failed"), error)
            return False
        self.log(tr("Created project '{name}' in {path}").format(name=project.name,
                                                                path=project.path))
        self._set_project(project)
        return True

    def _on_open_project(self):
        directory = QFileDialog.getExistingDirectory(self, tr("Open project — choose its folder"))
        if directory:
            self.open_project(directory)

    def open_project(self, directory) -> bool:
        """Open the project in `directory` and show its mesh, if it has one."""
        if self.running:
            self._report_error(tr("Open project failed"),
                               tr("A simulation is running: stop it first."))
            return False
        self.log(tr("Opening project {path} …").format(path=directory))
        try:
            with _busy():  # reads the mesh and computes its SHA-256
                project = Project.open(directory)
        except ProjectError as error:
            self._report_error(tr("Open project failed"), error)
            return False
        self._set_project(project)
        if project.migrated_from is not None:
            self.log(tr("The project is in format {version}: it will be written in the current "
                        "format at the next change.").format(version=project.migrated_from))
        for warning in project.warnings:
            self.log(warning, "warning")
        if project.warnings:
            self.statusBar().showMessage(tr("Opened with warnings — see the console"))
        return True

    def save_project(self) -> bool:
        """Write project.json now. Each change is saved when it is made, so this
        only rewrites the file (in the current format, for a project of an
        older one)."""
        if self.project is None:
            return False
        try:
            self.project.save()
        except ProjectError as error:
            self._report_error(tr("Save failed"), error)
            return False
        self.log(tr("Project saved: {path}").format(path=self.project.project_file))
        self.statusBar().showMessage(tr("Project saved"), 5000)
        return True

    def _on_import_mesh(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, tr("Import mesh"), _last_dir(_IMPORT_MESH_DIR_KEY),
            tr("Gmsh mesh (*.msh);;All files (*)"))
        if filename:
            # Remembered even if the import then fails: the user navigated there.
            _remember_dir(_IMPORT_MESH_DIR_KEY, Path(filename).parent)
            self.import_mesh(filename)

    def import_mesh(self, filename) -> bool:
        """Copy a .msh file into the open project and display it."""
        if self.project is None:  # the menu is disabled, but the method is public
            self._report_error(tr("Import failed"), tr("Open or create a project first."))
            return False
        self.log(tr("Importing {path} …").format(path=filename))
        before = self.project.state()
        try:
            with _busy():
                mesh = self.project.import_mesh(filename)
        except ProjectError as error:
            self._report_error(tr("Import failed"), error)
            return False
        self.log(tr("Mesh of the project: {path}").format(path=self.project.data.mesh.path))
        self._show_mesh(mesh)
        self._record("Import mesh {file}", before, file=Path(filename).name)
        return True

    def _set_project(self, project: Project):
        """Make `project` the open one: title, menus, mesh, ports, last result."""
        self.project = project
        self.undo_stack.clear()        # the history belongs to the previous project
        self.setWindowTitle(f"{project.name} — {APP_TITLE}")
        self.log(tr("Project '{name}' ({path})").format(name=project.name, path=project.path))
        self.run = latest_completed_run(project)
        self.shown_result = None
        self.reference_curves = []
        self.hidden_curves = set()
        self._plot_marks = {}
        if project.surface_mesh is not None:
            self._show_mesh(project.surface_mesh)
        else:
            self._clear_mesh()
        if self.run is not None:
            if self.run.matches(project):
                self.log(tr("Last result: run {run}.").format(run=self.run.id))
            else:
                self.log(tr("Last result: run {run} (outdated: the project changed since).")
                         .format(run=self.run.id))

    def _report_error(self, title: str, error):
        self.log(str(error), "error")
        QMessageBox.critical(self, title, str(error))

    # -------------------------------------------------------------- ports, study

    def _ensure_solver_mesh(self) -> SolverMesh | None:
        """The RWG edges of the mesh, built once per mesh (None if impossible)."""
        if self._solver_mesh is None and self.mesh is not None:
            try:
                with _busy():
                    self._solver_mesh = SolverMesh(self.mesh)
            except Exception as error:  # the solver cannot build the RWG mesh
                self.log(tr("The solver cannot build the RWG edges of this mesh: {reason}")
                         .format(reason=error), "error")
                return None
        return self._solver_mesh

    def _locate(self, port):
        solver_mesh = self._ensure_solver_mesh()
        if solver_mesh is None:
            raise PortPlacementError(tr("the RWG edges of the mesh could not be built"))
        return locate_port(solver_mesh, port)

    def _place_ports(self):
        """Place every port of the project (for the view and the properties)."""
        self._placements = {}
        if self.project is None or self.mesh is None:
            return
        for port in self.project.ports:
            try:
                self._placements[port.name] = self._locate(port)
            except PortPlacementError as error:
                self._placements[port.name] = str(error)

    def _port_dialog(self, port=None) -> bool:
        taken = {p.name for p in self.project.ports} - ({port.name} if port else set())
        lo, hi = self.mesh.bounding_box()
        n = 1
        while f"P{n}" in taken:
            n += 1
        self._editing_port = port.name if port else None
        cut = default_cut(lo, hi)   # across the middle of the narrowest extent
        # Enhanced gap: a real feed gap (1 mm), narrower than half the shortest
        # mesh edge on fine meshes so that it stays a gap and not a band.
        width = min(1e-3, 0.5 * self.mesh.edge_length_range()[0]) or 1e-3
        dialog = PortDialog(self, locate=self._locate, preview=self._set_preview, port=port,
                            taken_names=taken, length_unit=self.length_unit,
                            default_point=tuple(0.5 * (lo + hi)), default_cut=cut,
                            default_direction=cut[2], default_gap_width=width,
                            default_name=f"P{n}")
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            self._editing_port = None
            self._set_preview(None)
        if not accepted:
            return False
        new = dialog.port()
        before = self.project.state()
        try:
            if port is None:
                self.project.add_port(new)
            else:
                self.project.replace_port(port.name, new)
        except ProjectError as error:
            self._report_error(tr("Port not saved"), error)
            return False
        placed = dialog.placement
        if new.type == PORT_TYPE_ENHANCED_GAP:
            message = (tr("Added port '{name}' (enhanced gap, {count} RWG function(s) fed).")
                       if port is None else
                       tr("Changed port '{name}' (enhanced gap, {count} RWG function(s) fed)."))
        elif new.type == PORT_TYPE_DELTA_GAP_CUT:
            message = (tr("Added port '{name}' ({count} feed edge(s) on the cut).") if port is None
                       else tr("Changed port '{name}' ({count} feed edge(s) on the cut)."))
        else:
            message = (tr("Added port '{name}' (feed edge #{edge}).") if port is None
                       else tr("Changed port '{name}' (feed edge #{edge})."))
        self.log(message.format(name=new.name, edge=placed.edge_index, count=placed.n_edges))
        for line in placement_warnings(placed):
            self.log(line, "warning")
        self._after_model_change(select=(PORT, new.name))
        if port is None:
            self._record("Add port '{name}'", before, (PORT, None), (PORT, new.name),
                         name=new.name)
        else:
            self._record("Change port '{name}'", before, (PORT, port.name), (PORT, new.name),
                         name=new.name)
        return True

    def add_port_dialog(self) -> bool:
        if self.project is None or self.mesh is None:
            return False
        return self._port_dialog()

    def edit_port_dialog(self, name: str) -> bool:
        return self._port_dialog(self.project.port(name))

    def remove_port(self, name: str) -> bool:
        before = self.project.state()
        try:
            self.project.remove_port(name)
        except ProjectError as error:
            self._report_error(tr("Port not removed"), error)
            return False
        self.log(tr("Removed port '{name}'.").format(name=name))
        self._after_model_change(select=(PORT, None))
        self._record("Remove port '{name}'", before, (PORT, name), (PORT, None), name=name)
        return True

    def _on_edit_selected_port(self):
        name = self._selected_port_name()
        if name is not None:
            self.edit_port_dialog(name)

    def _on_remove_selected_port(self):
        name = self._selected_port_name()
        if name is None:
            return
        answer = QMessageBox.question(self, tr("Remove port"),
                                      tr("Remove the port '{name}'?").format(name=name))
        if answer == QMessageBox.StandardButton.Yes:
            self.remove_port(name)

    def study_dialog(self) -> bool:
        if self.project is None:
            return False
        longest = self.mesh.edge_length_range()[1] if self.mesh is not None else None
        dialog = StudyDialog(self, study=self.project.study, longest_edge=longest,
                             length_unit=self.length_unit, frequency_unit=self.frequency_unit)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        study = dialog.study()
        before = self.project.state()
        try:
            self.project.set_study(study)
        except ProjectError as error:
            self._report_error(tr("Study not saved"), error)
            return False
        self.log(tr("Study: {study}, Z0 = {z0} Ω.").format(
            study=self._study_text(study), z0=format_number(study.reference_impedance)))
        self._after_model_change(select=(STUDY, None))
        self._record("Change study settings", before, (STUDY, None), (STUDY, None))
        if self.act_run.isEnabled():  # the settings are saved; the run is a separate step
            self.log(tr("Simulation > Run (F5) starts the computation."))
        return True

    def _study_text(self, study) -> str:
        """ "radiation at 75 MHz" / "frequency sweep from 60 MHz to 90 MHz (31 frequencies)"."""
        if isinstance(study, SweepStudyDef):
            return tr("frequency sweep from {start} to {stop} ({points} frequencies)").format(
                start=self._freq(study.start), stop=self._freq(study.stop),
                points=study.points)
        return tr("radiation at {frequency}").format(frequency=self._freq(study.frequency))

    def _after_model_change(self, select=None):
        """Ports or study changed: placements, view, tree, actions."""
        self._place_ports()
        self._redraw_scene(keep_camera=True)
        self._update_tree(select=select)
        self._update_actions()

    # ------------------------------------------------------------------- running

    def run_simulation(self) -> bool:
        """Start the solver on the project in another process."""
        if self.project is None or self.running:
            return False
        solver_mesh = self._ensure_solver_mesh()
        if solver_mesh is None:
            self._report_error(tr("Run not started"),
                               tr("The RWG edges of the mesh could not be built."))
            return False
        try:
            check_ports(solver_mesh, self.project.ports)
            run_dir = prepare_run(self.project)
        except SimulationError as error:
            self._report_error(tr("Run not started"), error)
            return False

        study = self.project.study
        self.log(tr("Run {run}: {study}, {ports} port(s), {unknowns} unknowns …")
                 .format(run=run_dir.name, study=self._study_text(study),
                         ports=len(self.project.ports), unknowns=solver_mesh.n_unknowns))
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUNBUFFERED", "1")       # messages arrive as they are printed
        env.insert("PYTHONIOENCODING", "utf-8")   # λ, Ω, ... whatever the console code page
        python_path = env.value("PYTHONPATH", "")
        env.insert("PYTHONPATH", os.pathsep.join(filter(None, [str(_REPO_ROOT), python_path])))
        process.setProcessEnvironment(env)
        # Any file the solver writes in its current folder lands in the run folder.
        process.setWorkingDirectory(str(run_dir))
        process.readyReadStandardOutput.connect(self._on_run_output)
        process.finished.connect(self._on_run_finished)
        process.errorOccurred.connect(self._on_run_error)
        self._process, self._run_dir = process, run_dir
        self._stopping, self._output_buffer = False, ""
        process.start(sys.executable, ["-m", "interface.core.run_worker", str(run_dir)])
        self.statusBar().showMessage(
            tr("Running {run} … (Simulation > Stop to cancel)").format(run=run_dir.name))
        self._show_progress(True)
        self._update_actions()
        return True

    def stop_simulation(self):
        if self._process is not None:
            self._stopping = True
            self.log(tr("Stopping the run …"), "warning")
            self._process.kill()

    def _on_run_output(self):
        data = bytes(self._process.readAllStandardOutput()).decode("utf-8", "replace")
        self._output_buffer += data.replace("\r\n", "\n")
        *lines, self._output_buffer = self._output_buffer.split("\n")
        for line in lines:
            progress = parse_progress(line)
            if progress is not None:
                self._set_progress(progress)
            elif line.strip():
                self.log(line, "solver")

    def _on_run_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            process, run_dir = self._process, self._run_dir
            self._process = None
            if run_dir is not None:
                try:
                    mark_stopped(run_dir, f"The solver process could not start: {sys.executable}")
                except SimulationError:
                    pass
            self._report_error(tr("Run not started"),
                               tr("The solver process could not start ({python}).")
                               .format(python=sys.executable))
            if process is not None:
                process.deleteLater()
            self.statusBar().clearMessage()
            self._show_progress(False)
            self._update_actions()

    def _on_run_finished(self, exit_code, exit_status):
        if self._process is None:  # already handled by _on_run_error
            return
        self._on_run_output()
        if self._output_buffer.strip() and parse_progress(self._output_buffer) is None:
            self.log(self._output_buffer, "solver")
        self._output_buffer = ""
        self._show_progress(False)
        process, run_dir = self._process, self._run_dir
        self._process = None
        process.deleteLater()
        self.statusBar().clearMessage()

        if self._stopping:
            try:
                mark_stopped(run_dir)
            except SimulationError:
                pass
            self.log(tr("Run {run} stopped.").format(run=run_dir.name), "warning")
            self._update_actions()
            return
        try:
            run = load_run(run_dir)
        except SimulationError as error:
            self._report_error(tr("Run failed"), error)
            self._update_actions()
            return
        if run.status != COMPLETED:
            reason = run.error or tr("the solver process ended with code {code}").format(
                code=exit_code)
            self._report_error(tr("Run failed"), tr("Run {run}: {reason} (see {log})").format(
                run=run.id, reason=reason, log=run.path / "solver.log"))
            self._update_actions()
            return
        self.run = run
        for marks in self._plot_marks.values():   # a new run: its whole curves
            marks.limits = None
        self._log_port_results(run)
        # Select the first result: it is shown at once (the surface current).
        views = available_views(run) if self._result_fits_mesh() else []
        self._update_tree(select=(RESULT, views[0].key) if views else (RUN, None))
        self._update_actions()
        self.statusBar().showMessage(tr("Run {run} completed").format(run=run.id))

    def _log_port_results(self, run) -> None:
        """One line per port; P_rad and the efficiency P_rad / P_in follow P_in
        on that line for one port, on a total line for several. For a sweep:
        the minimum of |S11| and the band below -10 dB of each port."""
        if run.is_sweep:
            for port in (run.sweep or {}).get("ports", []):
                bands = port.get("bands_below_10_db") or []
                band = (", ".join(tr("{low} to {high}").format(low=self._freq(lo),
                                                               high=self._freq(hi))
                                  for lo, hi in bands) or tr("none"))
                minimum = port.get("min_s11_db")
                self.log(tr("Port '{name}': minimum |S11| = {s11} dB at {frequency}; "
                            "band below −10 dB: {band}").format(
                    name=port["name"], band=band,
                    s11=format_number(minimum, 4) if minimum is not None else "−∞",
                    frequency=self._freq(port["frequency_of_min_s11"])))
            return
        radiation = ""
        if run.far_field and run.accepted_power > 0:
            p_rad = run.far_field["radiated_power"]
            radiation = tr("P_rad = {power} W, efficiency = {efficiency} %").format(
                power=format_number(p_rad, 4),
                efficiency=format_number(100 * p_rad / run.accepted_power, 4))
        for port in run.ports:
            line = tr("Port '{name}': Z_in = {z}, S11 = {s11} dB, P_in = {power} W").format(
                name=port.name, z=format_complex(port.impedance, "Ω"),
                s11=format_number(port.s11_db, 4), power=format_number(port.power, 4))
            self.log(f"{line}, {radiation}" if radiation and len(run.ports) == 1 else line)
        if radiation and len(run.ports) > 1:
            self.log(tr("All ports: P_in = {power} W").format(
                power=format_number(run.accepted_power, 4)) + f", {radiation}")

    def _result_fits_mesh(self) -> bool:
        """True if the shown result was computed on the mesh now displayed."""
        if self.run is None or self.mesh is None or self.project is None:
            return False
        mesh = self.project.data.mesh
        inputs = self.run.inputs.get("mesh") or {}
        return (mesh is not None and inputs.get("sha256") == mesh.sha256
                and self.run.n_triangles == self.mesh.n_triangles)

    # ---------------------------------------------------------------- tree

    def _update_tree(self, select=None):
        """Rebuild the children of Mesh, Ports, Studies and Results; select `select`."""
        if select is None:
            select = self._selected_key()
        self.tree.blockSignals(True)
        for name in ("Mesh", "Ports", "Studies", "Results"):
            self.tree_items[name].takeChildren()
        if self.mesh is not None:
            item = QTreeWidgetItem([self.mesh.source.name])
            item.setData(0, _ROLE, (MESH, None))
            self.tree_items["Mesh"].addChild(item)
        self.tree_items["Mesh"].setData(0, _ROLE, (MESH, None))
        if self.project is not None:
            for port in self.project.ports:
                placed = self._placements.get(port.name)
                label = (port.name if not isinstance(placed, str)
                         else tr("{name} (no feed edge)").format(name=port.name))
                item = QTreeWidgetItem([label])
                item.setData(0, _ROLE, (PORT, port.name))
                if isinstance(placed, str):
                    item.setToolTip(0, placed)
                self.tree_items["Ports"].addChild(item)
            study = self.project.study
            if study is not None:
                if isinstance(study, SweepStudyDef):
                    label = tr("Frequency sweep {start} – {stop}").format(
                        start=self._freq(study.start), stop=self._freq(study.stop))
                else:
                    label = tr("Radiation at {frequency}").format(
                        frequency=self._freq(study.frequency))
                study_item = QTreeWidgetItem([label])
                study_item.setData(0, _ROLE, (STUDY, None))
                self.tree_items["Studies"].addChild(study_item)
            if self.run is not None:
                # Results > the run > one item per result it holds (as CST's tree).
                text = (tr("Run {run}") if self.run.matches(self.project)
                        else tr("Run {run} (outdated)"))
                run_item = QTreeWidgetItem([text.format(run=self.run.id)])
                run_item.setData(0, _ROLE, (RUN, None))
                self.tree_items["Results"].addChild(run_item)
                fits = self._result_fits_mesh()
                for view in available_views(self.run):
                    item = QTreeWidgetItem([tr(view.label)])
                    item.setData(0, _ROLE, (RESULT, view.key))
                    if not fits:   # computed on another mesh: listed, not shown
                        item.setDisabled(True)
                        item.setToolTip(0, tr("Computed on another mesh"))
                    run_item.addChild(item)
                run_item.setExpanded(True)
        self.tree_items["Results"].setDisabled(self.run is None)
        for item in self.tree_items.values():
            item.setExpanded(True)
        self.tree.blockSignals(False)
        self._select(select)

    def _iter_items(self):
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop(0)
            yield item
            stack[0:0] = [item.child(i) for i in range(item.childCount())]

    @staticmethod
    def _key(item):
        """What a tree item stands for: (kind, name or None), or None."""
        data = item.data(0, _ROLE) if item is not None else None
        return tuple(data) if data else None  # Qt may give a list back

    def _select(self, key):
        """Select the item that stands for `key` (or nothing), and fill the properties.

        "Mesh" and its file, or "Studies" and the study, share a key: the
        child is chosen."""
        matches = [item for item in self._iter_items() if key and self._key(item) == tuple(key)]
        target = next((item for item in matches if item.parent() is not None),
                      matches[0] if matches else None)
        self.tree.blockSignals(True)
        self.tree.clearSelection()
        if target is not None:
            target.setSelected(True)
            self.tree.setCurrentItem(target)
        self.tree.blockSignals(False)
        self._on_tree_selection()

    def _selected_key(self):
        items = self.tree.selectedItems()
        return self._key(items[0]) if items else None

    def _selected_port_name(self):
        key = self._selected_key()
        return key[1] if key and key[0] == PORT else None

    def _on_tree_selection(self):
        """Fill the properties of the selected item and choose what the view shows.

        A result is shown while it is selected, with its tool bar; selecting
        its run keeps the view as it is; anything else shows the model."""
        key = self._selected_key()
        kind = key[0] if key else MESH
        shown = self.shown_result if kind == RUN else None
        if kind == PORT and key[1] is not None:
            rows = self._port_rows(key[1])
        elif kind == PORT:
            rows = [(tr("Ports"), str(len(self.project.ports)) if self.project else "0")]
        elif kind == STUDY:
            rows = self._study_rows()
        elif kind == RUN:
            rows = self._run_rows()
        elif kind == RESULT:
            if key[1] in RESULT_VIEWS and self._result_fits_mesh():
                shown = key[1]
            rows = self._result_view_rows(key[1])
        else:
            rows = self._mesh_rows()
        self._fill_properties(rows)
        self._show_result_toolbar(key[1] if kind == RESULT and shown == key[1] else None)
        if shown != self.shown_result:
            self.shown_result = shown
            if self.mesh is not None:
                self._redraw_scene(keep_camera=True)
        self._update_actions()

    def show_result(self, key: str) -> bool:
        """Select the result `key` of RESULT_VIEWS in the tree, which shows it."""
        self._select((RESULT, key))
        return self.shown_result == key

    # -------------------------------------------------------------- result tool bar

    def _shown_view(self):
        """The ResultView shown in the 3-D view, or None (the model)."""
        if self.shown_result is None or not self._result_fits_mesh():
            return None
        return RESULT_VIEWS.get(self.shown_result)

    def _show_result_toolbar(self, key: str | None):
        """Fill the Result tool bar with the settings of result `key`, or hide it."""
        self.result_toolbar.clear()
        self.result_controls = {}
        if key is None:
            self.result_toolbar.setVisible(False)
            return
        view, values = RESULT_VIEWS[key], self.result_settings[key]
        title = QLabel(f"<b>{html.escape(tr(view.label))}</b>")
        title.setContentsMargins(6, 0, 4, 0)
        self.result_toolbar.addWidget(title)
        # "?": the help page of this result (as F1 while it is shown).
        self.result_help_button = QToolButton()
        self.result_help_button.setText("?")
        self.result_help_button.setToolTip(tr("Help on this result (F1)"))
        self.result_help_button.setAutoRaise(True)
        self.result_help_button.clicked.connect(lambda: self.open_help(view.help))
        self.result_toolbar.addWidget(self.result_help_button)
        for setting in view.settings:
            if isinstance(setting, Toggle):
                widget = QCheckBox(tr(setting.label))
                widget.setContentsMargins(10, 0, 0, 0)
                widget.setChecked(values[setting.key])
                widget.toggled.connect(
                    lambda checked, s=setting: self.set_result_setting(key, s.key, checked))
            else:
                label = QLabel(tr(setting.label))
                label.setContentsMargins(8, 0, 4, 0)
                self.result_toolbar.addWidget(label)
                if isinstance(setting, Choice):
                    widget = QComboBox()
                    for value, text in setting.options.items():
                        widget.addItem(tr(text), value)
                    widget.setCurrentIndex(widget.findData(values[setting.key]))
                    widget.currentIndexChanged.connect(
                        lambda _i, w=widget, s=setting:
                        self.set_result_setting(key, s.key, w.currentData()))
                else:  # Number
                    widget = QDoubleSpinBox()
                    widget.setRange(setting.minimum, setting.maximum)
                    widget.setDecimals(setting.decimals)
                    if setting.suffix:
                        widget.setSuffix(f" {setting.suffix}")
                    widget.setValue(values[setting.key])
                    widget.setKeyboardTracking(False)   # redraw once the value is typed
                    # Sized for usual values, not for the range's extremes.
                    widget.setMaximumWidth(widget.fontMetrics().horizontalAdvance(
                        f"000.{'0' * setting.decimals} {setting.suffix}") + 30)
                    widget.valueChanged.connect(
                        lambda value, s=setting: self.set_result_setting(key, s.key, value))
                widget.setProperty("setting_label", label)
            self.result_toolbar.addWidget(widget)
            self.result_controls[setting.key] = widget
        self._update_result_controls(key)
        self.result_toolbar.setVisible(True)

    def _update_result_controls(self, key):
        """Enable each control of the tool bar when its setting applies."""
        values = self.result_settings[key]
        for setting in RESULT_VIEWS[key].settings:
            enabled = setting.enabled is None or setting.enabled(values)
            widget = self.result_controls.get(setting.key)
            if widget is None:
                continue
            widget.setEnabled(enabled)
            label = widget.property("setting_label")
            if label is not None:
                label.setEnabled(enabled)

    def set_result_setting(self, key: str, name: str, value):
        """Change one display setting of result `key`, remember it, redraw."""
        view = RESULT_VIEWS[key]
        setting = next(s for s in view.settings if s.key == name)
        values = self.result_settings[key]
        values[name] = setting.check(value)
        _save_json_setting(_RESULT_SETTINGS_KEY.format(key=key), values)
        if self.result_controls:
            self._update_result_controls(key)
        if self.shown_result == key and self.mesh is not None:
            self._redraw_scene(keep_camera=True)
        if self._selected_key() == (RESULT, key):     # values that depend on the settings
            self._fill_properties(self._result_view_rows(key))

    def _on_tree_double_click(self, item, _column):
        key = self._key(item)
        if not key or self.running or self.project is None:
            return
        if key[0] == PORT and key[1] is not None and self.mesh is not None:
            self.edit_port_dialog(key[1])
        elif key[0] == PORT and self.mesh is not None:
            self.add_port_dialog()
        elif key[0] == STUDY:
            self.study_dialog()

    def _on_tree_menu(self, position):
        item = self.tree.itemAt(position)
        key = self._key(item)
        if not key:
            return
        if item is not None:
            item.setSelected(True)
            self.tree.setCurrentItem(item)
        menu = QMenu(self)
        if key[0] == PORT:
            menu.addAction(self.act_add_port)
            if key[1] is not None:
                menu.addAction(self.act_edit_port)
                menu.addAction(self.act_remove_port)
        elif key[0] in (STUDY, RUN, RESULT):
            menu.addAction(self.act_study)
            menu.addAction(self.act_run)
            if key[0] == RESULT:
                menu.addSeparator()
                menu.addAction(self.act_export_image)
                menu.addAction(self.act_copy_image)
            if key[0] in (RUN, RESULT) and self.run is not None and self.run.is_sweep:
                menu.addSeparator()
                menu.addAction(self.act_export_touchstone)
                menu.addAction(self.act_import_reference)
                if self.reference_curves:
                    menu.addAction(self.act_clear_references)
        else:
            return
        menu.exec(self.tree.viewport().mapToGlobal(position))

    # ---------------------------------------------------------------- properties

    def _length(self, value_m: float) -> str:
        """A length in metres, shown in the display unit of the window."""
        return format_length(value_m, self.length_unit)

    def _point(self, point) -> str:
        values = ", ".join(format_number(from_metres(x, self.length_unit)) for x in point)
        return f"({values}) {self.length_unit}"

    def _fill_properties(self, rows):
        self.properties.setRowCount(len(rows))
        for row, (name, value) in enumerate(rows):
            self.properties.setItem(row, 0, QTableWidgetItem(name))
            item = QTableWidgetItem(value)
            item.setToolTip(value)
            self.properties.setItem(row, 1, item)

    def _mesh_rows(self):
        m = self.mesh
        if m is None:
            return []
        lo, hi = m.bounding_box()
        size = hi - lo
        shortest, longest = m.edge_length_range()
        length = self._length
        unknowns = (f"{self._solver_mesh.n_unknowns}" if self._solver_mesh is not None
                    else f"≈ {m.n_shared_edges()}")
        return [
            (tr("File"), m.source.name),
            (tr("Nodes"), f"{m.n_points}"),
            (tr("Triangles"), f"{m.n_triangles}"),
            (tr("Surfaces"), f"{m.n_surfaces}"),
            (tr("RWG unknowns"), unknowns),
            (tr("Size x × y × z"), f"{length(size[0])} × {length(size[1])} × {length(size[2])}"),
            (tr("Edge length min / max"), f"{length(shortest)} / {length(longest)}"),
        ]

    def _port_rows(self, name):
        try:
            port = self.project.port(name)
        except KeyError:
            return []
        direction = axis_label(port.direction) or ", ".join(format_number(x) for x in port.direction)
        cut = port.type == PORT_TYPE_DELTA_GAP_CUT
        gap = port.type == PORT_TYPE_ENHANCED_GAP
        rows = [(tr("Name"), port.name)]
        if gap:
            rows += [(tr("Type"), tr("Enhanced gap")),
                     (tr("Gap centre"), self._point(port.feed_point)),
                     (tr("Gap width W"), self._length(port.gap_width))]
        elif cut:
            rows += [(tr("Type"), tr("Delta gap on a cut across the conductor")),
                     (tr("Cut start"), self._point(port.p_start)),
                     (tr("Cut end"), self._point(port.p_end))]
        else:
            rows += [(tr("Type"), tr("Delta gap on one RWG edge")),
                     (tr("Point"), self._point(port.point))]
        rows += [
            (tr("Current direction"), direction),
            (tr("Voltage"), f"{format_number(port.amplitude)} V ∠ {format_number(port.phase_deg)}°"),
        ]
        placed = self._placements.get(name)
        if isinstance(placed, str):
            rows.append((tr("RWG functions fed") if gap else tr("Feed edges") if cut
                         else tr("Feed edge"), tr("none: {reason}").format(reason=placed)))
        elif placed is not None and gap:
            rows.append((tr("RWG functions fed"), f"{placed.n_edges}"))
        elif placed is not None and cut:
            rows.append((tr("Feed edges"), tr("{count} on the cut, total length {length}").format(
                count=placed.n_edges, length=self._length(placed.length))))
            rows.append((tr("Cut middle"), self._point(placed.midpoint)))
        elif placed is not None:
            rows.append((tr("Feed edge"), tr("#{edge}, length {length}").format(
                edge=placed.edge_index, length=self._length(placed.length))))
            rows.append((tr("Edge middle"), self._point(placed.midpoint)))
        if placed is not None and not isinstance(placed, str):
            rows += [(tr("Warning"), line.removeprefix("⚠ "))
                     for line in placement_warnings(placed)]
        return rows

    def _study_rows(self):
        study = self.project.study if self.project else None
        if study is None:
            return [(tr("Study"), tr("not set up — Simulation > Study settings…"))]
        highest = study.highest_frequency
        wavelength = StudyDialog.SPEED_OF_LIGHT / highest
        lambda_text = format_length(wavelength, "m" if wavelength >= 1 else self.length_unit)
        if isinstance(study, SweepStudyDef):
            step = (study.stop - study.start) / (study.points - 1)
            rows = [
                (tr("Type"), tr("Frequency sweep")),
                (tr("Start frequency"), self._freq(study.start)),
                (tr("Stop frequency"), self._freq(study.stop)),
                (tr("Frequencies"), tr("{points} (step {step})").format(
                    points=study.points, step=self._freq(step))),
                (tr("Wavelength λ at the stop frequency"), lambda_text),
            ]
        else:
            rows = [
                (tr("Type"), tr("Radiation, one frequency")),
                (tr("Frequency"), self._freq(study.frequency)),
                (tr("Wavelength λ"), lambda_text),
            ]
        rows.append((tr("Reference impedance Z0"), f"{format_number(study.reference_impedance)} Ω"))
        if self.mesh is not None:
            longest = self.mesh.edge_length_range()[1]
            ratio = StudyDialog.wavelength_ratio(highest, longest)
            value = f"λ/{format_number(ratio, 3)}"
            if ratio < 10:
                value += tr(" (coarser than λ/10)")
            rows.append((tr("Longest mesh edge"), value))
        return rows

    def _draw_context(self, plotter_colours=None, *, colour_bar=True, factor=1.0, key=None):
        return DrawContext(mesh=self.mesh, run=self.run,
                           colours=plotter_colours or self.view3d_theme,
                           show_edges=self._show_edges, colour_bar=colour_bar, factor=factor,
                           scale=view_scale(self.mesh) if self.mesh is not None else 1.0,
                           references=tuple(c for c in self.reference_curves
                                            if c.name not in self.hidden_curves),
                           marks=self.plot_marks(key) if key else None,
                           frequency_unit=self.frequency_unit)

    def _result_view_rows(self, key):
        view = RESULT_VIEWS.get(key)
        if view is None or self.run is None:
            return []
        rows = [(tr("Run"), self.run.id)]
        if not self._result_fits_mesh():
            return rows + [(tr("State"), tr("Computed on another mesh"))]
        try:
            return rows + view.rows(self._draw_context(key=key), self._point,
                                    self.result_settings[key])
        except SimulationError as error:
            self.log(str(error), "error")
            return rows

    def _sweep_range_text(self, run) -> str:
        sweep = run.sweep or {}
        if not sweep:
            return "?"
        return tr("{start} to {stop} ({points} frequencies)").format(
            start=self._freq(sweep["start"]), stop=self._freq(sweep["stop"]),
            points=sweep["points"])

    def _run_rows(self):
        run = self.run
        if run is None:
            return []
        state = (tr("completed") if run.matches(self.project)
                 else tr("outdated: the mesh, ports or study changed since this run"))
        solver = run.solver or {}
        version = f"{solver.get('package', 'harmolab')} {solver.get('version') or '?'}"
        if solver.get("git_commit"):
            commit = solver["git_commit"][:7]
            version += " " + (tr("(commit {commit}, with uncommitted changes)") if solver.get("git_dirty")
                              else tr("(commit {commit})")).format(commit=commit)
        rows = [
            (tr("Run"), run.id),
            (tr("State"), state),
            (tr("Frequency"), self._freq(run.frequency) if run.frequency else
             self._sweep_range_text(run)),
            (tr("RWG unknowns"), f"{run.n_unknowns}"),
            (tr("Duration"), f"{format_number(run.duration_s, 3)} s" if run.duration_s else "?"),
            (tr("Solver"), version),
        ]
        z0 = (run.inputs.get("study") or {}).get("reference_impedance")
        for port in run.ports:
            prefix = f"{port.name}: " if len(run.ports) > 1 else ""
            rows += [
                (f"{prefix}Z_in", format_complex(port.impedance, "Ω")),
                (f"{prefix}S11 (Z0 = {format_number(z0)} Ω)" if z0 else f"{prefix}S11",
                 f"{format_number(port.s11_db, 4)} dB"),
                (f"{prefix}P_in", f"{format_number(port.power, 4)} W"),
                (f"{prefix}I_port", format_complex(port.current, "A")),
            ]
        sweep_ports = (run.sweep or {}).get("ports", [])
        for port in sweep_ports:
            prefix = f"{port['name']}: " if len(sweep_ports) > 1 else ""
            minimum = port.get("min_s11_db")
            rows.append((f"{prefix}{tr('Minimum of |S11|')}", tr("{value} at {frequency}").format(
                value=f"{format_number(minimum, 4)} dB" if minimum is not None else "−∞ dB",
                frequency=self._freq(port["frequency_of_min_s11"]))))
        rows.append((tr("Folder"), str(run.path)))
        return rows

    # ----------------------------------------------------------------- display

    def _show_mesh(self, mesh: SurfaceMesh):
        """Make `mesh` the displayed one: 3-D view, ports, tree, properties."""
        self.mesh = mesh
        self._solver_mesh = None
        if self.project is not None and self.project.ports:
            self._ensure_solver_mesh()
        self._place_ports()
        self._update_actions()
        self._redraw_scene()
        self._update_tree(select=(MESH, None))
        self.statusBar().showMessage(tr("{file} — {triangles} triangles, {nodes} nodes").format(
            file=mesh.source.name, triangles=mesh.n_triangles, nodes=mesh.n_points))
        self.log(tr("Loaded {triangles} triangles, {nodes} nodes, {surfaces} surface(s).").format(
            triangles=mesh.n_triangles, nodes=mesh.n_points, surfaces=mesh.n_surfaces))
        for name, placed in self._placements.items():
            if isinstance(placed, str):
                self.log(tr("Port '{name}' finds no feed edge on this mesh: {reason}").format(
                    name=name, reason=placed), "warning")

    def _clear_mesh(self):
        """Show no mesh (a project without one, or before any project)."""
        self.mesh = None
        self._solver_mesh = None
        self._placements = {}
        self._update_actions()
        self._redraw_scene()
        self._update_tree(select=None)
        self.statusBar().showMessage(tr("No mesh in this project — File > Import mesh…"))

    def _apply_view3d_background(self):
        """Vertical gradient of the theme behind the 3-D view."""
        self.plotter.set_background(self.view3d_theme["background"],
                                    top=self.view3d_theme["background_top"])

    def _set_preview(self, placement):
        """Show (or, with None, hide) the edge a port dialog has found."""
        self._preview = placement
        if self.mesh is not None:
            self._redraw_scene(keep_camera=True)

    def _redraw_scene(self, keep_camera=False):
        """Draw the mesh (or the result shown), the ports and the preview; or,
        for a result of kind "plot", its figure in place of the 3-D view."""
        view = self._shown_view()
        plot = view is not None and view.kind == "plot"
        self.central.setCurrentWidget(self.canvas if plot else self.plotter.interactor)
        self.view_toolbar.setEnabled(not plot)
        if plot:
            self._draw_plot(self.figure, view, self.view3d_theme)
            self.canvas.draw_idle()
            return
        camera = self.plotter.camera_position if keep_camera else None
        for title in list(self.plotter.scalar_bars.keys()):
            self.plotter.remove_scalar_bar(title)
        self.plotter.clear_actors()
        if self.mesh is None:
            self.plotter.render()
            return
        self._draw_scene(self.plotter, self.view3d_theme, preview=True)
        if camera is not None:
            self.plotter.camera_position = camera
        else:
            set_standard_view(self.plotter, DEFAULT_VIEW)  # a new mesh: the default view

    def _on_plot_resized(self):
        view = self._shown_view()
        if view is not None and view.kind == "plot" and self.central.currentWidget() is self.canvas:
            self._draw_plot(self.figure, view, self.view3d_theme)

    def _draw_plot(self, figure, view, colours, factor=1.0):
        """Draw a result of kind "plot" into a Matplotlib `figure`."""
        detach_hover(figure)
        figure.clear()
        try:
            view.plot(figure, self._draw_context(colours, factor=factor, key=view.key),
                      self.result_settings[view.key])
        except SimulationError as error:
            self.log(str(error), "error")

    def _draw_result(self, plotter, colours, *, colour_bar, factor) -> bool:
        """Draw the shown 3-D result into `plotter`; False if there is none or it fails."""
        view = self._shown_view()
        if view is None or view.kind != "3d":
            return False
        try:
            view.draw(plotter, self._draw_context(colours, colour_bar=colour_bar, factor=factor),
                      self.result_settings[view.key])
        except SimulationError as error:   # a result file that cannot be read
            self.log(str(error), "error")
            return False
        return True

    def _draw_scene(self, plotter, colours, *, preview=False, colour_bar=True, labels=True,
                    factor=1.0):
        """Add the mesh (or the result shown) and the ports to `plotter`, with
        the `colours` of a theme (interface.gui.theme.view3d_colours).

        The window's view and an exported image are drawn by this one function,
        so an image is what the window shows. `factor` multiplies line widths
        and text sizes: an image rendered 3 times larger looks the same, finer.
        preview: also the edge a port dialog is placing (window only).
        """
        if not self._draw_result(plotter, colours, colour_bar=colour_bar, factor=factor):
            plotter.add_mesh(
                to_polydata(self.mesh),
                scalars="colour",           # one colour per Gmsh surface
                rgb=True,
                show_scalar_bar=False,
                show_edges=self._show_edges,
                edge_color=colours["edges"],
                line_width=0.5 * factor,
            )
        scale = view_scale(self.mesh)
        for name, placed in self._placements.items():
            if isinstance(placed, str) or (preview and name == self._editing_port):
                continue  # no feed edge; or being edited: the preview shows it
            self._draw_port(plotter, placed, scale, colours["port"], colours["text"],
                            name if labels else None, factor)
        if preview and self._preview is not None:
            self._draw_port(plotter, self._preview, scale, colours["port_preview"],
                            colours["text"], None, factor)

    @staticmethod
    def _draw_port(plotter, placement, scale, colour, text_colour, label, factor=1.0):
        edge, arrow = port_glyphs(placement, scale)
        plotter.add_mesh(edge, color=colour, line_width=6 * factor, render_lines_as_tubes=True)
        plotter.add_mesh(arrow, color=colour)
        if label:
            plotter.add_point_labels(
                [placement.midpoint + 0.55 * scale * placement.direction], [label],
                text_color=text_colour, font_size=round(14 * factor), shape=None,
                show_points=False, always_visible=True)

    # ------------------------------------------------------------ views, images

    def set_view(self, key: str):
        """Look at the scene along a standard view (STANDARD_VIEWS) and fit it."""
        set_standard_view(self.plotter, key)

    def _on_toggle_orthographic(self, checked):
        self._orthographic = checked
        QSettings().setValue(_ORTHOGRAPHIC_KEY, checked)
        if checked:
            self.plotter.enable_parallel_projection()
        else:
            self.plotter.disable_parallel_projection()

    def _view_size(self) -> tuple[int, int]:
        size = self.plotter.interactor.size()
        return size.width(), size.height()

    # ------------------------------------------------------------- sweep files

    def export_touchstone_dialog(self) -> bool:
        """Write S11 of the sweep shown to a Touchstone file (one per port)."""
        if self.run is None or not self.run.is_sweep:
            return False
        try:
            data = self.run.sweep_data()
        except SimulationError as error:
            self._report_error(tr("Export failed"), error)
            return False
        port = 0
        if len(data.port_names) > 1:
            name, ok = QInputDialog.getItem(
                self, tr("Export Touchstone"),
                tr("Port (with several ports, S11 is the active reflection coefficient):"),
                list(data.port_names), 0, False)
            if not ok:
                return False
            port = data.port_index(name)
        suffix = "" if len(data.port_names) == 1 else f"_{data.port_names[port]}"
        default = self.project.path / f"{self.project.name}_{self.run.id}{suffix}.s1p"
        path, _ = QFileDialog.getSaveFileName(self, tr("Export Touchstone"), str(default),
                                              tr("Touchstone (*.s1p)"))
        if not path:
            return False
        return self.export_touchstone(Path(path), port)

    def export_touchstone(self, path: Path, port: int = 0) -> bool:
        data = self.run.sweep_data()
        comments = (f"HarmoLab {self.project.name}, run {self.run.id}",
                    f"port '{data.port_names[port]}'"
                    + (" (active reflection coefficient, every port fed)"
                       if len(data.port_names) > 1 else ""))
        try:
            write_touchstone(path, data.frequencies, data.s11()[:, port],
                             data.reference_impedance, comments)
        except ReferenceError as error:
            self._report_error(tr("Export failed"), error)
            return False
        self.log(tr("S11 written to {path}").format(path=path))
        return True

    def import_reference_dialog(self) -> bool:
        """Read a curve (Touchstone .sNp, CST ASCII export) to draw over the sweep."""
        folder = QSettings().value(_REFERENCE_DIR_KEY, str(self.project.path if self.project
                                                          else Path.home()))
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Import a curve"), folder,
            tr("Touchstone or CST export (*.s1p *.s2p *.s3p *.s4p *.txt *.dat *.csv);;"
               "All files (*)"))
        if not path:
            return False
        QSettings().setValue(_REFERENCE_DIR_KEY, str(Path(path).parent))
        return self.import_reference(Path(path))

    def import_reference(self, path: Path) -> bool:
        """Read the curve of `path` and show it (named after the file)."""
        try:
            curve = read_reference(path)
        except ReferenceError as error:
            self._report_error(tr("Curve not read"), error)
            return False
        self.reference_curves = [c for c in self.reference_curves if c.name != curve.name]
        self.reference_curves.append(curve)
        self.hidden_curves.discard(curve.name)
        self.log(tr("Curve {name}: {points} frequencies, {start} to {stop}{phase}.").format(
            name=curve.name, points=curve.frequencies.size,
            start=self._freq(curve.frequencies[0]),
            stop=self._freq(curve.frequencies[-1]),
            phase="" if curve.s11 is not None else tr(" (|S11| only: not on the Smith chart)")))
        self._refresh_shown_result()
        return True

    def clear_references(self):
        self.reference_curves = []
        self.hidden_curves = set()
        self.log(tr("Imported curves removed."))
        self._refresh_shown_result()

    # Host of the PlotInteraction: what the user adds to the plots.

    def plot_marks(self, key: str) -> PlotMarks:
        """Lines, markers and zoom the user gave the plot `key` (session)."""
        return self._plot_marks.setdefault(key, PlotMarks())

    def plot_marks_changed(self):
        self._refresh_shown_result()

    def curve_shown(self, name: str) -> bool:
        return name not in self.hidden_curves

    def set_curve_shown(self, name: str, shown: bool):
        """Show or hide the imported curve `name` (right-click on a plot)."""
        if shown:
            self.hidden_curves.discard(name)
        else:
            self.hidden_curves.add(name)
        self._refresh_shown_result()

    def _refresh_shown_result(self):
        """Draw the shown result and its properties again (its inputs changed)."""
        if self.shown_result is not None and self.mesh is not None:
            self._redraw_scene(keep_camera=True)
        key = self._selected_key()
        if key and key[0] == RESULT:
            self._fill_properties(self._result_view_rows(key[1]))
        self._update_actions()

    # ------------------------------------------------------------------ help

    def help_topic(self) -> str:
        """The help page of what is shown or selected: the result on screen,
        else the kind of item selected in the tree."""
        view = self._shown_view()
        if view is not None:
            return view.help
        if self.project is None:
            return "getting_started"
        key = self._selected_key()
        kind = key[0] if key else None
        return {MESH: "getting_started", PORT: "ports", STUDY: "study"}.get(kind, "index")

    def open_help(self, topic: str | None = None) -> str:
        """Open the help page `topic` (that of what is shown, by default) in the
        language of the interface, in the browser; its address."""
        url = help_pages.help_url(topic or self.help_topic(), i18n.language())
        self._open_url(url)
        self.statusBar().showMessage(tr("Help opened in the browser: {url}").format(url=url), 8000)
        return url

    def _open_url(self, url: str):
        """The browser (replaced by the tests)."""
        QDesktopServices.openUrl(QUrl(url))

    def about_text(self) -> str:
        try:
            from importlib.metadata import version
            solver = version("harmolab")
        except Exception:   # not installed: running from the source tree
            solver = "?"
        return tr("<b>HarmoLab</b> — Method of Moments and characteristic modes for antennas."
                  "<br>Solver harmolab {version}.<br>"
                  "<a href=\"{repository}\">{repository}</a>").format(
            version=solver, repository=help_pages.REPOSITORY)

    def about(self):
        QMessageBox.about(self, tr("About HarmoLab"), self.about_text())

    def export_image_dialog(self) -> bool:
        if self.mesh is None:
            return False
        options = _load_export_options()
        if not options.get("path") and self.project is not None:
            options["path"] = str(self.project.path / f"{self.project.path.name}.png")
        view = self._shown_view()
        has_colour_bar = view is not None and view.has_colour_bar(self.result_settings[view.key])
        dialog = ExportImageDialog(self, view_size=self._view_size(), options=options,
                                   has_colour_bar=has_colour_bar)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        options = dialog.options()
        _save_export_options(options)
        path = options.pop("path")
        try:
            with _busy():
                written = self.export_image(path, **options)
        except (OSError, ValueError, RuntimeError) as error:
            self._report_error(tr("Export failed"), error)
            return False
        message = tr("Image exported: {path}").format(path=written)
        self.log(message)
        self.statusBar().showMessage(message)
        return True

    def export_image(self, path, *, scale: int = 3, background: str = "white",
                     axes: bool = False, colour_bar: bool = True, labels: bool = True) -> Path:
        """Write the 3-D view, as it is framed now, to `path` (.png, .svg, .pdf, .eps);
        or, when a result of kind "plot" is shown, its figure (Matplotlib).

        The scene is drawn again in an off-screen render window of the final
        size (the view's size times `scale` for a PNG), with the same camera,
        and with line widths and text sizes multiplied by `scale`: the image
        is the window's view, finer. (Enlarging a screenshot by tiles, VTK's
        usual way, loses the port names and misplaces the colour bar's text.)

        scale       PNG only: 3 gives about 300 dpi at the width of a journal column.
        background  "white" or "transparent" (PNG): text and edges in the
                    colours of the light theme, as a figure in a paper needs;
                    "window": as on screen.
        axes, colour_bar, labels   show the orientation axes, the colour bar
                    of |J| and the port names.
        The window itself is not changed.
        """
        import pyvista as pv

        path = Path(path)
        suffix = path.suffix.lower()
        if suffix not in EXPORT_FORMATS:
            raise ValueError(f"Unknown image format {suffix!r}; use {', '.join(EXPORT_FORMATS)}")
        if background not in ("white", "window", "transparent"):
            raise ValueError(f"Unknown background {background!r}")
        if background == "transparent" and suffix != ".png":
            raise ValueError("A transparent background is only possible in PNG.")
        if self.mesh is None:
            raise ValueError("There is no mesh to show.")
        factor = int(scale) if suffix == ".png" else 1
        if factor < 1:
            raise ValueError(f"scale must be >= 1, got {scale!r}")

        width, height = self._view_size()
        colours = self.view3d_theme if background == "window" else view3d_colours("Light")
        view = self._shown_view()
        if view is not None and view.kind == "plot":
            # A plot: Matplotlib writes every format, vector ones included.
            figure = Figure(figsize=(width / 100, height / 100), dpi=100)
            self._draw_plot(figure, view, colours)
            figure.savefig(str(path), dpi=100 * factor, facecolor=colours["plot_background"],
                           transparent=(background == "transparent"))
            return path
        plotter = pv.Plotter(off_screen=True, window_size=(width * factor, height * factor))
        try:
            if background == "window":
                plotter.set_background(colours["background"], top=colours["background_top"])
            else:
                plotter.set_background("white")
            self._draw_scene(plotter, colours, colour_bar=colour_bar, labels=labels,
                             factor=factor)
            if axes:
                plotter.add_axes(line_width=2 * factor)
            camera, source = plotter.camera, self.plotter.camera
            plotter.camera_position = self.plotter.camera_position
            camera.view_angle = source.view_angle
            camera.parallel_projection = source.parallel_projection
            camera.parallel_scale = source.parallel_scale
            camera.clipping_range = source.clipping_range
            if suffix == ".png":
                plotter.screenshot(str(path), transparent_background=(background == "transparent"),
                                   return_img=False)
            else:
                plotter.save_graphic(str(path), title="HarmoLab", raster=True, painter=True)
        finally:
            plotter.close()
        return path

    def copy_image(self) -> bool:
        """Copy the 3-D view, as on screen, to the clipboard (to paste in slides)."""
        if self.mesh is None:
            return False
        if self.central.currentWidget() is self.canvas:
            QApplication.clipboard().setImage(self.canvas.grab().toImage())
            self.statusBar().showMessage(tr("Image of the view copied to the clipboard"))
            return True
        pixels = np.ascontiguousarray(self.plotter.screenshot(None, return_img=True))
        height, width = pixels.shape[:2]
        image = QImage(pixels.data, width, height, 3 * width, QImage.Format.Format_RGB888).copy()
        QApplication.clipboard().setImage(image)
        self.statusBar().showMessage(tr("Image of the view copied to the clipboard"))
        return True

    def _on_toggle_edges(self, checked):
        self._show_edges = checked
        if self.mesh is not None:
            self._redraw_scene(keep_camera=True)

    def _on_theme_selected(self, action):
        """Apply the chosen theme at once: Qt palette, 3-D view, console."""
        name = action.data()
        if name == self.theme_name:
            return
        self.theme_name = name
        QSettings().setValue("theme", name)  # read back at the next start (__main__.py)
        # Update view3d_theme first: _redraw_scene reads its colours.
        self.view3d_theme = apply_theme(QApplication.instance(), name)
        self._apply_view3d_background()
        self._redraw_scene(keep_camera=True)
        self._redraw_console()  # message colours belong to the theme
        self.log(tr("Theme: {name}.").format(name=tr(name)))

    # ----------------------------------------------------------------- console

    def install_error_hook(self) -> None:
        """Show unexpected errors in the window, not only in the terminal.

        An exception raised in a slot (a menu action, a click) does not stop a
        Qt application: Python prints it to stderr and the action just does
        nothing, which looks like a silent failure when the window was started
        without a visible terminal. The hook keeps that printout and adds the
        error to the message pane and in a dialog with the traceback.
        """
        previous = sys.excepthook

        def hook(exc_type, exc, tb):
            previous(exc_type, exc, tb)
            if issubclass(exc_type, KeyboardInterrupt):
                return
            try:
                self.report_unexpected_error(exc_type, exc, tb)
            except Exception:  # never fail inside the hook
                pass

        sys.excepthook = hook

    def report_unexpected_error(self, exc_type, exc, tb) -> None:
        summary = "".join(traceback.format_exception_only(exc_type, exc)).strip()
        self.log(tr("Unexpected error: {error}").format(error=summary), "error")
        for line in "".join(traceback.format_exception(exc_type, exc, tb)).splitlines():
            if line.strip():
                self.log(line, "solver")
        if self._showing_error:  # an error raised while the dialog is open
            return
        self._showing_error = True
        try:
            box = QMessageBox(QMessageBox.Icon.Critical, tr("Unexpected error"),
                              tr("Unexpected error: {error}").format(error=summary)
                              + "\n\n" + tr("The action was not completed. The details are "
                                            "in the message pane."), parent=self)
            box.setDetailedText("".join(traceback.format_exception(exc_type, exc, tb)))
            box.exec()
        finally:
            self._showing_error = False

    def log(self, message: str, level: str = "info"):
        """Write a message in the console.

        level: "info", "solver" (a line printed by the solver), "warning" or "error".
        """
        if level not in _LOG_PREFIX:
            raise ValueError(f"Unknown log level {level!r}")
        entry = (datetime.now(), level, message)
        self._log_entries.append(entry)
        self.console.appendHtml(self._log_html(entry))

    def _log_html(self, entry) -> str:
        """One console line: muted time stamp, message coloured by level."""
        time, level, message = entry
        colours = THEMES[self.theme_name]
        stamp = f'<span style="color:{colours["LogMuted"]}">[{time:%H:%M:%S}]</span>'
        prefix = tr(_LOG_PREFIX[level]) if _LOG_PREFIX[level] else ""
        text = html.escape(prefix + message)  # paths may contain < > &
        if level in _LOG_COLOUR_KEY:
            text = f'<span style="color:{colours[_LOG_COLOUR_KEY[level]]}">{text}</span>'
        return f"{stamp} {text}"

    def _redraw_console(self):
        """Rewrite the whole console with the colours of the current theme."""
        self.console.clear()
        for entry in self._log_entries:
            self.console.appendHtml(self._log_html(entry))

    def closeEvent(self, event):
        if self.running:
            answer = QMessageBox.question(
                self, tr("Simulation running"), tr("A simulation is running. Stop it and quit?"))
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            process, run_dir = self._process, self._run_dir
            self._process = None
            process.kill()
            process.waitForFinished(5000)
            try:
                mark_stopped(run_dir)
            except SimulationError:
                pass
        self.plotter.close()  # release the VTK render window cleanly
        super().closeEvent(event)
