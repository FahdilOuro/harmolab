"""Milestone 3 in the window: port and study dialogs, a run in the solver
process, the result in the tree, the properties and the 3-D view.

Runs offscreen (no window on screen); the solver process is real.
"""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_API", "pyside6")
pytest.importorskip("PySide6.QtWidgets")
pytest.importorskip("pyvistaqt")
pytest.importorskip("gmsh")

from matplotlib.text import Text  # noqa: E402
from PySide6.QtCore import QEventLoop  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox  # noqa: E402

from interface.core import (  # noqa: E402
    CutPortDef, DisplayUnits, GapPortDef, PortDef, ProjectError, StudyDef, SweepStudyDef,
    load_msh,
)
from interface.core.simulation import (  # noqa: E402
    COMPLETED, STOPPED, PortPlacementError, SolverMesh, list_runs, load_run, locate_port,
)
from interface.gui.dialogs import (  # noqa: E402
    CUSTOM_DIRECTION, PortDialog, StudyDialog, UnitsDialog, default_cut,
)

FEED = PortDef("feed", point=(0.0, 0.0, 0.0), direction=(0.0, 1.0, 0.0))


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    # Preferences (theme, colour map, last export...) go to a temporary INI
    # file, not to the user's registry.
    from PySide6.QtCore import QSettings
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      str(tmp_path_factory.mktemp("settings")))
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def locate(strip_msh):
    solver_mesh = SolverMesh(load_msh(strip_msh))
    return lambda port: locate_port(solver_mesh, port)


@pytest.fixture
def window(app, tmp_path, strip_msh):
    from interface.gui.main_window import MainWindow

    w = MainWindow()
    assert w.new_project(tmp_path / "strip", "Strip dipole")
    assert w.import_mesh(strip_msh)
    yield w
    w.close()


def wait_for_run(app, window, timeout=300):
    start = time.monotonic()
    while window.running and time.monotonic() - start < timeout:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        time.sleep(0.02)
    assert not window.running, "the run did not finish"


def properties(window) -> dict:
    table = window.properties
    return {table.item(r, 0).text(): table.item(r, 1).text() for r in range(table.rowCount())}


def ok_button(dialog):
    return dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)


# ---------------------------------------------------------------- dialogs

def test_port_dialog_values_in_mm(app, locate):
    previews = []
    dialog = PortDialog(None, locate=locate, preview=previews.append, length_unit="mm")
    dialog.point_boxes[1].setValue(300.0)   # mm
    dialog.direction_combo.setCurrentText("+y")
    port = dialog.port()
    assert port.point == (0.0, 0.3, 0.0) and port.direction == (0.0, 1.0, 0.0)
    assert ok_button(dialog).isEnabled()
    assert "Feed edge #" in dialog.placement_label.text()
    assert previews[-1] is not None and previews[-1].midpoint[1] == pytest.approx(0.3)


def test_port_dialog_refuses_taken_name_and_missing_edge(app, locate):
    dialog = PortDialog(None, locate=locate, taken_names={"feed"}, default_name="feed")
    dialog.direction_combo.setCurrentText("+y")
    assert not ok_button(dialog).isEnabled()
    assert "already named 'feed'" in dialog.placement_label.text()
    dialog.name_edit.setText("P2")
    assert ok_button(dialog).isEnabled()
    dialog.direction_combo.setCurrentText(CUSTOM_DIRECTION)
    for box, value in zip(dialog.direction_boxes, (1.0, 1.0, 0.0)):
        box.setValue(value)
    assert not ok_button(dialog).isEnabled()
    assert "No feed edge" in dialog.placement_label.text()
    for box in dialog.direction_boxes:
        box.setValue(0.0)
    assert "zero vector" in dialog.placement_label.text()


def test_port_dialog_edits_a_port(app, locate):
    port = PortDef("feed", (0.0, 0.1, 0.0), (0.0, -1.0, 0.0), 2.0, 30.0)
    dialog = PortDialog(None, locate=locate, port=port, taken_names=set())
    assert dialog.direction_combo.currentText() == "−y"
    assert dialog.port() == port


def test_default_cut_crosses_the_narrowest_extent():
    # The strip: 20 mm along x, 2 m along y, flat in z.
    start, end, direction = default_cut((-0.01, -1.0, 0.0), (0.01, 1.0, 0.0))
    assert start == (-0.01, 0.0, 0.0) and end == (0.01, 0.0, 0.0)
    assert direction == (0.0, 1.0, 0.0)


def test_port_dialog_cut(app, locate):
    previews = []
    cut = default_cut((-0.01, -1.0, 0.0), (0.01, 1.0, 0.0))
    dialog = PortDialog(None, locate=locate, preview=previews.append, length_unit="mm",
                        default_cut=cut, default_direction=cut[2])
    assert dialog.direction_combo.currentText() == "+y"
    assert dialog.form.isRowVisible(dialog.point_row)
    assert not dialog.form.isRowVisible(dialog.start_row)
    dialog.type_combo.setCurrentIndex(dialog.type_combo.findData("delta_gap_cut"))
    assert not dialog.form.isRowVisible(dialog.point_row)
    assert dialog.form.isRowVisible(dialog.start_row) and dialog.form.isRowVisible(dialog.end_row)
    port = dialog.port()
    assert isinstance(port, CutPortDef)
    assert port.p_start == (-0.01, 0.0, 0.0) and port.p_end == (0.01, 0.0, 0.0)
    assert ok_button(dialog).isEnabled()
    assert "1 feed edge(s) on the cut" in dialog.placement_label.text()
    assert previews[-1] is not None and previews[-1].n_edges == 1
    # Off a line of mesh vertices: refused with the solver's reason.
    for box in (dialog.start_boxes[1], dialog.end_boxes[1]):
        box.setValue(50.0)   # mm
    assert not ok_button(dialog).isEnabled()
    assert "No feed edge" in dialog.placement_label.text()
    # The same point twice.
    for box, value in zip(dialog.end_boxes, (b.value() for b in dialog.start_boxes)):
        box.setValue(value)
    assert "two different points" in dialog.placement_label.text()


def test_port_dialog_edits_a_cut_port(app, locate):
    port = CutPortDef("feed", (-0.01, 0.0, 0.0), (0.01, 0.0, 0.0), (0.0, -1.0, 0.0), 2.0, 30.0)
    dialog = PortDialog(None, locate=locate, port=port, taken_names=set())
    assert dialog.port_type == "delta_gap_cut"
    assert dialog.port() == port


def test_cut_port_in_the_window(window):
    port = CutPortDef("feed", (-0.01, 0.0, 0.0), (0.01, 0.0, 0.0), (0.0, 1.0, 0.0))
    window.project.add_port(port)
    window._after_model_change(select=("port", "feed"))
    placed = window._placements["feed"]
    assert placed.n_edges == 1
    rows = dict(window._port_rows("feed"))
    assert rows["Type"] == "Delta gap on a cut across the conductor"
    assert rows["Feed edges"].startswith("1 on the cut")


def test_port_dialog_enhanced_gap(app, locate):
    previews = []
    cut = default_cut((-0.01, -1.0, 0.0), (0.01, 1.0, 0.0))
    dialog = PortDialog(None, locate=locate, preview=previews.append, length_unit="mm",
                        default_cut=cut, default_direction=cut[2], default_gap_width=0.001)
    assert not dialog.form.isRowVisible(dialog.gap_width_box)
    dialog.type_combo.setCurrentIndex(dialog.type_combo.findData("enhanced_gap"))
    # Centre, current direction (as for the other ports) and width.
    assert dialog.form.isRowVisible(dialog.point_row)
    assert dialog.point_label.text() == "Gap centre x, y, z (mm)"
    assert dialog.form.isRowVisible(dialog.direction_combo)
    assert not dialog.form.isRowVisible(dialog.custom_direction)
    assert dialog.form.isRowVisible(dialog.gap_width_box)
    assert dialog.direction_combo.currentData() == "+y"      # from the default direction
    assert dialog.gap_width_box.value() == pytest.approx(1.0)   # mm
    port = dialog.port()
    assert port == GapPortDef("P1", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 0.001)
    assert ok_button(dialog).isEnabled()
    assert "RWG function(s) fed in the gap of width 1.00 mm" in dialog.placement_label.text()
    assert previews[-1] is not None and previews[-1].gap_width == pytest.approx(0.001)
    assert "⚠" not in dialog.placement_label.text()
    # Wider than the strip: the whole strip in the gap is fed, without warning.
    dialog.gap_width_box.setValue(50.0)
    assert ok_button(dialog).isEnabled()
    assert "⚠" not in dialog.placement_label.text()
    # Any direction: a free vector is kept as typed.
    dialog.direction_combo.setCurrentIndex(dialog.direction_combo.findData("custom"))
    assert dialog.form.isRowVisible(dialog.custom_direction)
    dialog.direction_boxes[0].setValue(0.1)
    assert dialog.port().direction == pytest.approx((0.1, 1.0, 0.0))
    assert ok_button(dialog).isEnabled()
    # Away from the conductor: refused with the solver's reason.
    dialog.point_boxes[0].setValue(500.0)
    assert not ok_button(dialog).isEnabled()
    assert "from the conductor" in dialog.placement_label.text()
    # Back to a delta gap: no width.
    dialog.type_combo.setCurrentIndex(dialog.type_combo.findData("delta_gap_edge"))
    assert not dialog.form.isRowVisible(dialog.gap_width_box)
    assert dialog.point_label.text() == "Point x, y, z (mm)"


def test_port_dialog_edits_a_gap_port(app, locate):
    port = GapPortDef("feed", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 0.03, 2.0, 30.0)
    dialog = PortDialog(None, locate=locate, port=port, taken_names=set())
    assert dialog.port_type == "enhanced_gap"
    assert dialog.direction_combo.currentData() == "+y"
    assert dialog.port() == port


def test_gap_port_in_the_window(window):
    import numpy as np

    from interface.gui.mesh_view import port_glyphs

    window.project.add_port(GapPortDef("feed", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 0.01))
    window._after_model_change(select=("port", "feed"))
    placed = window._placements["feed"]
    assert placed.warnings == ()                         # 10 mm < the 20 mm strip: fine now
    rows = dict(window._port_rows("feed"))
    assert rows["Type"] == "Enhanced gap"
    assert rows["Gap width W"] == "10.0 mm"
    assert rows["Current direction"] == "+y"
    assert int(rows["RWG functions fed"]) == placed.n_edges
    assert "Warning" not in rows
    lines, arrow = port_glyphs(placed, 0.1)
    # The outline of the gap on the strip: the whole width, W along y, in the plane z = 0.
    np.testing.assert_allclose(lines.bounds, [-0.01, 0.01, -0.005, 0.005, 0.0, 0.0], atol=1e-12)


def test_delete_key_removes_the_selected_port(window, monkeypatch):
    """Del on the tree removes the selected port, after the confirmation."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QMessageBox

    assert window.act_remove_port.shortcut() == QKeySequence(QKeySequence.StandardKey.Delete)
    asked = []
    answer = QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args, **kwargs: asked.append(args[2]) or answer)
    window.project.add_port(PortDef("feed", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0)))
    window._after_model_change(select=("port", "feed"))
    window.show()
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)          # shortcuts go to the active window
    window.tree.setFocus()
    QTest.keyClick(window.tree, Qt.Key.Key_Delete)      # "No": the port stays
    assert asked == ["Remove the port 'feed'?"]
    assert [p.name for p in window.project.ports] == ["feed"]
    answer = QMessageBox.StandardButton.Yes
    QTest.keyClick(window.tree, Qt.Key.Key_Delete)
    assert window.project.ports == []
    asked.clear()
    QTest.keyClick(window.tree, Qt.Key.Key_Delete)      # nothing selected: nothing asked
    assert asked == []


def test_undo_redo_of_ports_and_study(window, monkeypatch):
    """Each change is one step back (Ctrl+Z) and forward (Ctrl+Y), saved at
    once; the Edit menu names the change; nothing to undo once a new project
    is opened."""
    from PySide6.QtWidgets import QMessageBox

    from interface.core import Project

    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args, **kwargs: QMessageBox.StandardButton.Yes)
    assert window.undo_stack.count() == 1                 # the import of the mesh
    assert window.act_undo.text() == "&Undo Import mesh strip.msh"
    assert not window.act_redo.isEnabled() and window.act_redo.text() == "&Redo"

    port = PortDef("feed", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    monkeypatch.setattr(PortDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(PortDialog, "port", lambda self: port)
    assert window.add_port_dialog()
    assert window.act_undo.text() == "&Undo Add port 'feed'"
    window._after_model_change(select=("port", "feed"))
    assert window.remove_port("feed")
    assert window.project.ports == []
    assert window.act_undo.text() == "&Undo Remove port 'feed'"

    window.act_undo.trigger()                             # the port is back, saved
    assert window.project.ports == [port]
    assert Project.open(window.project.path).ports == [port]
    assert window._selected_port_name() == "feed"
    assert window.act_redo.text() == "&Redo Remove port 'feed'"
    assert "Undone: Remove port 'feed'." in window.console.toPlainText()
    window.act_undo.trigger()                             # before the port was added
    assert window.project.ports == []
    window.act_redo.trigger()
    window.act_redo.trigger()
    assert window.project.ports == [] and not window.act_redo.isEnabled()

    # A dialog accepted without a change is not a step.
    count = window.undo_stack.count()
    monkeypatch.setattr(StudyDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(StudyDialog, "study", lambda self: StudyDef(75e6, 50.0))
    assert window.study_dialog()
    assert window.undo_stack.count() == count + 1
    assert window.study_dialog()
    assert window.undo_stack.count() == count + 1

    window.set_language("fr")
    try:
        assert window.act_undo.text() == "&Annuler : Modifier les réglages de l'étude"
    finally:
        window.set_language("en")

    # Back to the import: no mesh, no port, no study.
    while window.act_undo.isEnabled():
        window.act_undo.trigger()
    assert window.mesh is None and window.project.state() == window.project.state().__class__(
        None, (), None)
    window.act_redo.trigger()                             # the mesh is read again
    assert window.mesh is not None and window.mesh.n_triangles > 0

    assert window.open_project(window.project.path)
    assert window.undo_stack.count() == 0 and not window.act_undo.isEnabled()


def test_save_rewrites_the_project_file(window, monkeypatch):
    """Ctrl+S: the project is already saved; Save writes project.json again,
    in the current format, and says so."""
    import json

    from PySide6.QtGui import QKeySequence

    from interface.core import Project
    from interface.core.project import FORMAT_VERSION

    assert window.act_save.shortcut() == QKeySequence(QKeySequence.StandardKey.Save)
    assert window.act_save.isEnabled()
    raw = json.loads(window.project.project_file.read_text(encoding="utf-8"))
    raw["format_version"] = 4                         # an older file, opened and migrated
    del raw["display_units"]                          # (since version 7)
    window.project.project_file.write_text(json.dumps(raw), encoding="utf-8")
    assert window.open_project(window.project.path)
    assert window.project.migrated_from == 4
    window.act_save.trigger()
    saved = json.loads(window.project.project_file.read_text(encoding="utf-8"))
    assert saved["format_version"] == FORMAT_VERSION
    assert Project.open(window.project.path).state() == window.project.state()
    assert "Project saved: " in window.console.toPlainText().splitlines()[-1]

    errors = []
    monkeypatch.setattr(window, "_report_error", lambda title, error: errors.append(title))
    monkeypatch.setattr(window.project, "save",
                        lambda: (_ for _ in ()).throw(ProjectError("disk full")))
    assert not window.save_project()
    assert errors == ["Save failed"]


def test_save_needs_a_project(app):
    from interface.gui.main_window import MainWindow

    w = MainWindow()
    try:
        assert not w.act_save.isEnabled() and not w.save_project()
    finally:
        w.close()


def test_undo_is_disabled_during_a_run(window, monkeypatch):
    window.project.add_port(PortDef("feed", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0)))
    monkeypatch.setattr(type(window), "running", property(lambda self: True))
    window._update_actions()
    assert window.undo_stack.canUndo() and not window.act_undo.isEnabled()


def test_failed_undo_keeps_the_project_and_drops_the_history(window, app, monkeypatch, tmp_path):
    from interface.gui import main_window

    errors = []
    monkeypatch.setattr(window, "_report_error", lambda title, error: errors.append(title))
    other = tmp_path / "other.msh"
    other.write_bytes(window.project.mesh_file.read_bytes())
    assert window.import_mesh(other)              # the same file: reused, nothing to undo
    window.project.add_port(PortDef("feed", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0)))
    before = window.project.state()
    window._record("Add port '{name}'", before, name="x")  # nothing changed: no step
    count = window.undo_stack.count()
    window.project.mesh_file.unlink()                     # the mesh of every state is gone
    with pytest.MonkeyPatch.context() as m:
        m.setattr(main_window.Project, "restore",
                  lambda self, state: (_ for _ in ()).throw(main_window.ProjectError("gone")))
        window.act_undo.trigger()
    app.processEvents()
    assert errors == ["Undo failed"]
    assert window.undo_stack.count() == 0 and count >= 1
    assert window.project.state() == before


def test_study_dialog(app):
    dialog = StudyDialog(None, study=StudyDef(75e6, 75.0), longest_edge=0.1)
    assert dialog.study() == StudyDef(75e6, 75.0)
    assert "λ/40" in dialog.hint.text()
    dialog.frequency_box.setValue(600.0)   # MHz: λ = 0.5 m, edge 0.1 m = λ/5
    assert "coarser than λ/10" in dialog.hint.text()


# ---------------------------------------------------------------- window

def test_actions_follow_the_project(window):
    assert window.act_add_port.isEnabled()
    assert not window.act_run.isEnabled()              # no port, no study
    window.project.add_port(FEED)
    window.project.set_study(StudyDef(75e6))
    window._after_model_change(select=("port", "feed"))
    assert window.act_run.isEnabled() and window.act_edit_port.isEnabled()
    rows = properties(window)
    assert rows["Feed edge"] == "#20, length 20.0 mm"
    assert rows["Current direction"] == "+y"


def test_port_without_edge_is_shown(window):
    window.project.add_port(PortDef("bad", (0.0, 0.0, 0.0), (1.0, 1.0, 0.0)))
    window._after_model_change(select=("port", "bad"))
    assert properties(window)["Feed edge"].startswith("none: ")
    labels = [window.tree_items["Ports"].child(i).text(0)
              for i in range(window.tree_items["Ports"].childCount())]
    assert labels == ["bad (no feed edge)"]


def test_run_refused_when_a_port_has_no_edge(window, monkeypatch):
    errors = []
    monkeypatch.setattr(window, "_report_error", lambda title, error: errors.append(str(error)))
    window.project.add_port(PortDef("bad", (0.0, 0.0, 0.0), (1.0, 1.0, 0.0)))
    window.project.set_study(StudyDef(75e6))
    window._after_model_change()
    assert not window.run_simulation()
    assert "no RWG edge is perpendicular" in errors[0]
    assert list_runs(window.project) == []


def test_run_and_show_the_result(app, window):
    window.project.add_port(FEED)
    window.project.set_study(StudyDef(75e6))
    window._after_model_change()
    assert window.run_simulation()
    assert window.running and not window.act_run.isEnabled() and window.act_stop.isEnabled()
    wait_for_run(app, window)

    assert window.run is not None and window.run.status == COMPLETED
    # Results > Run <id> > Surface current |J|, selected and shown at once,
    # with its tool bar.
    run_item = window.tree_items["Results"].child(0)
    assert run_item.text(0) == f"Run {window.run.id}"
    assert run_item.child(0).text(0) == "Surface current |J|"
    assert window.shown_result == "surface_current"
    assert not window.result_toolbar.isHidden() and "colormap" in window.result_controls
    rows = properties(window)
    assert rows["Maximum"].endswith("A/m") and rows["Location of the maximum"].endswith("mm")
    assert any("Z_in" in message for _, level, message in window._log_entries
               if level == "solver")
    # The port line: P_in, then P_rad and the efficiency (one port).
    port_line = [message for _, _, message in window._log_entries
                 if message.startswith("Port 'feed'")][-1]
    assert "P_in = " in port_line and ", P_rad = " in port_line
    assert port_line.endswith(" %")

    window._select(("run", None))                     # the run: values, view unchanged
    rows = properties(window)
    assert rows["State"] == "completed"
    assert rows["Z_in"].endswith("Ω") and rows["RWG unknowns"] == "39"
    assert window.shown_result == "surface_current" and window.result_toolbar.isHidden()
    window._select(("port", "feed"))                  # the model again
    assert window.shown_result is None

    # Changing the port makes the result outdated (shown, not hidden).
    window.project.replace_port("feed", PortDef("feed", (0.0, 0.1, 0.0), (0.0, 1.0, 0.0)))
    window._after_model_change(select=("run", None))
    assert properties(window)["State"].startswith("outdated")
    # The tree was rebuilt: read the new run item.
    assert window.tree_items["Results"].child(0).text(0).endswith("(outdated)")
    assert window.show_result("surface_current")      # same mesh: still shown


def test_reopened_project_shows_its_last_result(app, window, tmp_path):
    from interface.gui.main_window import MainWindow

    window.project.add_port(FEED)
    window.project.set_study(StudyDef(75e6))
    window._after_model_change()
    window.run_simulation()
    wait_for_run(app, window)
    run_id = window.run.id

    other = MainWindow()
    try:
        assert other.open_project(tmp_path / "strip")
        assert other.run is not None and other.run.id == run_id
        assert other.shown_result is None                  # opens on the model
        assert other.show_result("surface_current")
    finally:
        other.close()


def test_stop_a_run(app, window):
    window.project.add_port(FEED)
    window.project.set_study(StudyDef(75e6))
    window._after_model_change()
    window.run_simulation()
    run_dir = window._run_dir
    window.stop_simulation()
    wait_for_run(app, window)
    assert load_run(run_dir).status == STOPPED
    assert window.run is None and window.act_run.isEnabled()


def test_locate_without_solver_mesh_raises(window):
    window.mesh = None
    window._solver_mesh = None
    with pytest.raises(PortPlacementError):
        window._locate(FEED)


# ---------------------------------------------------------------- views, images

def with_result(app, window):
    window.project.add_port(FEED)
    window.project.set_study(StudyDef(75e6))
    window._after_model_change()
    window.run_simulation()
    wait_for_run(app, window)


@pytest.mark.parametrize("key", ["isometric", "front", "top", "right", "rear", "bottom", "left"])
def test_standard_views(window, key):
    import numpy as np
    from interface.gui.mesh_view import STANDARD_VIEWS

    _, digit, direction, up = STANDARD_VIEWS[key]
    action = window.view_actions[key]
    assert action.shortcut().toString() == digit
    assert len(action.shortcuts()) == 2                     # main keyboard and keypad
    action.trigger()
    camera = window.plotter.camera
    to_camera = np.subtract(camera.position, camera.focal_point)
    np.testing.assert_allclose(to_camera / np.linalg.norm(to_camera),
                               np.array(direction) / np.linalg.norm(direction), atol=1e-9)
    np.testing.assert_allclose(camera.up, up, atol=1e-9)


def test_front_view_follows_freecad(window):
    """Front looks along +y with z up: x points to the right of the screen."""
    import numpy as np

    window.set_view("front")
    camera = window.plotter.camera
    forward = np.subtract(camera.focal_point, camera.position)
    right = np.cross(forward, camera.up)
    np.testing.assert_allclose(right / np.linalg.norm(right), [1, 0, 0], atol=1e-9)


def test_orthographic_projection(window):
    window.act_orthographic.setChecked(True)
    assert window.plotter.camera.parallel_projection
    window.act_orthographic.setChecked(False)
    assert not window.plotter.camera.parallel_projection


def test_result_toolbar_settings(app, window):
    """The tool bar of |J| changes the view at once, and is remembered."""
    from PySide6.QtCore import QSettings

    from interface.gui.mesh_view import COLORMAPS, colormap

    with_result(app, window)
    controls = window.result_controls
    combo = controls["colormap"]
    assert {combo.itemData(i) for i in range(combo.count())} == set(COLORMAPS)
    combo.setCurrentIndex(combo.findData("viridis"))
    assert window.result_settings["surface_current"]["colormap"] == "viridis"
    assert colormap("harmolab").name == "harmolab"
    with pytest.raises(ValueError):
        colormap("hsv")

    # dB: the dynamic range applies, the fixed range does not.
    assert not controls["dynamic_range"].isEnabled() and controls["range"].isEnabled()
    controls["scale"].setCurrentIndex(controls["scale"].findData("db"))
    assert controls["dynamic_range"].isEnabled() and not controls["range"].isEnabled()
    assert window.plotter.scalar_bars.keys() == {"J (dB)"}
    controls["colour_bar"].setChecked(False)
    assert not window.plotter.scalar_bars
    controls["smooth"].setChecked(True)

    # Remembered for the next window, as JSON.
    stored = QSettings().value("results/surface_current", "", type=str)
    assert '"scale": "db"' in stored and '"colormap": "viridis"' in stored
    window.set_result_setting("surface_current", "scale", "nonsense")   # refused: default
    assert window.result_settings["surface_current"]["scale"] == "linear"
    for name, value in (("colormap", "harmolab"), ("colour_bar", True), ("smooth", False)):
        window.set_result_setting("surface_current", name, value)


def test_surface_current_scalars():
    import numpy as np

    from interface.gui.results import RESULT_VIEWS

    view = RESULT_VIEWS["surface_current"]
    density = np.array([0.0, 0.01, 0.1, 1.0])
    values = view.values({"scale": "db", "dynamic_range": 30.0})
    data, title, clim = view.scalars(density, values)
    np.testing.assert_allclose(data, [-30.0, -30.0, -20.0, 0.0])
    assert title == "J (dB)" and clim == (-30.0, 0.0)
    data, title, clim = view.scalars(density, view.values({"range": "fixed", "maximum": 0.5}))
    assert title == "J (A/m)" and clim == (0.0, 0.5)
    assert view.values({"dynamic_range": "x", "smooth": 1})["dynamic_range"] == 40.0


def test_export_png_scale_and_backgrounds(app, window, tmp_path):
    from PIL import Image

    with_result(app, window)
    camera = window.plotter.camera_position
    width, height = window._view_size()
    white = window.export_image(tmp_path / "white.png", scale=2, background="white")
    with Image.open(white) as image:
        assert image.size == (2 * width, 2 * height)
        assert image.convert("RGB").getpixel((2, 2)) == (255, 255, 255)
    clear = window.export_image(tmp_path / "clear.png", scale=1, background="transparent")
    with Image.open(clear) as image:
        assert image.mode == "RGBA" and image.getpixel((2, 2))[3] == 0
    assert window.plotter.camera_position == camera       # the window is not changed


def test_export_vector_formats(app, window, tmp_path):
    for suffix in (".svg", ".pdf"):
        path = window.export_image(tmp_path / f"view{suffix}", background="white")
        assert path.stat().st_size > 0


@pytest.mark.parametrize("name, options, match", [
    ("view.jpg", {}, "Unknown image format"),
    ("view.pdf", {"background": "transparent"}, "only possible in PNG"),
    ("view.png", {"background": "pink"}, "Unknown background"),
    ("view.png", {"scale": 0}, "scale must be"),
])
def test_export_refusals(window, tmp_path, name, options, match):
    with pytest.raises(ValueError, match=match):
        window.export_image(tmp_path / name, **options)


def test_export_dialog(app, tmp_path):
    from interface.gui.dialogs import ExportImageDialog

    dialog = ExportImageDialog(None, view_size=(800, 500), options={"path": str(tmp_path / "a.png")})
    assert dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
    assert dialog.size_label.text() == "2400 × 1500 px"     # default scale 3
    dialog.path_edit.setText(str(tmp_path / "a.pdf"))
    dialog.background_combo.setCurrentIndex(dialog.background_combo.findData("transparent"))
    assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
    dialog.path_edit.setText(str(tmp_path / "a.bmp"))
    assert "must end with" in dialog.problem_label.text()


def test_export_dialog_asks_before_replacing_a_file(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from interface.gui.dialogs import ExportImageDialog

    existing = tmp_path / "figure.png"
    existing.write_bytes(b"old")
    asked = []
    answer = QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args, **kwargs: asked.append(args[2]) or answer)

    dialog = ExportImageDialog(None, options={"path": str(tmp_path / "new.png")})
    dialog.accept()                                   # a new file: no question
    assert dialog.result() == dialog.DialogCode.Accepted and not asked

    dialog = ExportImageDialog(None, options={"path": str(existing)})
    dialog.accept()                                   # "No": the dialog stays open
    assert dialog.result() == dialog.DialogCode.Rejected and "figure.png" in asked[0]
    answer = QMessageBox.StandardButton.Yes
    dialog.accept()
    assert dialog.result() == dialog.DialogCode.Accepted

    dialog = ExportImageDialog(None, options={"path": str(existing)})
    dialog._confirmed = existing                      # Browse… already asked
    asked.clear()
    dialog.accept()
    assert dialog.result() == dialog.DialogCode.Accepted and not asked


def test_export_from_the_menu_remembers_the_choices(window, tmp_path, monkeypatch):
    """File > Export image: dialog, export, choices kept for the next time
    (QSettings cannot read a dict back: the choices are a JSON string)."""
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QDialog

    from interface.gui import main_window
    from interface.gui.dialogs import ExportImageDialog

    seen = []

    def accept(dialog):
        seen.append(dialog.options())
        dialog.path_edit.setText(str(tmp_path / "menu.png"))
        dialog.scale_box.setValue(1)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ExportImageDialog, "exec", accept)
    QSettings().remove(main_window._EXPORT_KEY)
    assert window.export_image_dialog()
    assert (tmp_path / "menu.png").stat().st_size > 0
    assert seen[0]["path"].endswith(".png")                  # proposed in the project folder
    assert window.export_image_dialog()
    assert seen[1]["path"] == str(tmp_path / "menu.png") and seen[1]["scale"] == 1

    QSettings().setValue(main_window._EXPORT_KEY, "not json")  # unreadable: start afresh
    assert main_window._load_export_options() == {}


# ---------------------------------------------------------------- far field

def test_far_field_results(app, window, tmp_path):
    """Results > Run > the 3-D pattern in the 3-D view, the polar cuts in place
    of it; their properties, settings and images."""
    with_result(app, window)
    run_item = window.tree_items["Results"].child(0)
    assert [run_item.child(i).text(0) for i in range(run_item.childCount())] == [
        "Surface current |J|", "Far-field pattern (3D)", "Far-field cuts (polar)"]

    assert window.show_result("far_field_3d")
    assert window.central.currentWidget() is window.plotter.interactor
    assert window.plotter.scalar_bars.keys() == {"D (dBi)"}
    rows = properties(window)
    assert rows["P_rad / P_in"].endswith("%")
    assert rows["P_rad / P_in"] == "100.0 %"                            # a PEC strip: no loss
    assert rows["Maximum directivity"].startswith("2.")                  # half-wave: 2.15 dBi
    window.result_controls["quantity"].setCurrentIndex(
        window.result_controls["quantity"].findData("realized_gain"))
    assert window.plotter.scalar_bars.keys() == {"Gr (dBi)"}
    window.set_result_setting("far_field_3d", "quantity", "directivity")

    assert window.show_result("polar_cuts")
    assert window.central.currentWidget() is window.canvas
    assert not window.view_toolbar.isEnabled()                         # no camera on a plot
    polar, figures, guide = window.figure.axes                          # plot, figures, guide
    assert polar.name == "polar" and not figures.axison and not guide.axison
    # The angle guide: the axes x, y, z and the angles theta and phi.
    assert {"x", "y", "z", "θ", "φ"} <= {t.get_text() for t in guide.texts}
    # The antenna, one face per triangle of the mesh shown.
    from matplotlib.collections import PolyCollection
    antenna = [c for c in guide.collections if isinstance(c, PolyCollection)]
    assert len(antenna) == 1 and len(antenna[0].get_paths()) == window.mesh.n_triangles
    # Where the cuts shown (phi = 0 and 90) read 0° and 90°: +z (shared), +x, +y.
    marks = [t.get_text() for t in guide.texts if t.get_text().endswith("°")]
    assert sorted(marks) == ["0°", "90°", "90°"]
    window.result_controls["guide"].setChecked(False)
    assert len(window.figure.axes) == 2
    window.result_controls["guide"].setChecked(True)
    polar = window.figure.axes[0]
    # Every text in the font of the interface (not Matplotlib's DejaVu Sans),
    # with the typographic minus sign.
    window.figure.canvas.draw()
    texts = [t for t in window.figure.findobj(Text) if t.get_text() and t.get_visible()]
    assert {t.get_fontname() for t in texts} == {"Iosevka Aile"}
    angle_labels = [t.get_text() for t in polar.xaxis.get_ticklabels()]
    assert "−30°" in angle_labels and not any("-" in label for label in angle_labels)
    # Default: the two vertical planes together, one main lobe each.
    rows = properties(window)
    assert {"Main lobe, φ = 0°", "Main lobe, φ = 90°"} <= set(rows)
    assert len(polar.lines) == 4                                        # 2 curves, 2 peaks
    width = float(rows["Angular width (−3 dB), φ = 90°"].rstrip("°"))
    assert 75 < width < 82                                               # half-wave: 78°
    # The last cut ticked cannot be removed.
    window.result_controls["cut_phi0"].setChecked(False)
    assert not window.result_controls["cut_phi90"].isEnabled()
    assert "Main lobe, φ = 0°" not in properties(window)
    # A theta cut and the theta = 90 cut on the same axes (the angle of each cut).
    window.result_controls["cut_theta90"].setChecked(True)
    assert window.result_controls["cut_phi90"].isEnabled()
    assert any("φ from +x on θ = 90°" in t.get_text() for t in window.figure.texts)
    window.result_controls["components"].setChecked(True)
    assert len(window.figure.axes[0].lines) == 8                       # 2 cuts x 3, 2 peaks
    for suffix in (".png", ".svg", ".pdf"):
        assert window.export_image(tmp_path / f"cut{suffix}", scale=2).stat().st_size > 0
    assert window.copy_image()

    window._select(("mesh", None))                                     # the model again
    assert window.central.currentWidget() is window.plotter.interactor
    assert window.view_toolbar.isEnabled()
    window.set_result_setting("polar_cuts", "cut_phi0", True)
    window.set_result_setting("polar_cuts", "cut_theta90", False)
    window.set_result_setting("polar_cuts", "components", False)


def test_rainbow_is_the_scale_of_the_plotly_patterns():
    """The Rainbow map is Plotly's (efield2's 3-D patterns), not Matplotlib's."""
    import numpy as np
    from matplotlib.colors import to_rgb
    from plotly.colors import PLOTLY_SCALES

    from interface.gui.mesh_view import colormap

    cmap = colormap("rainbow")
    for position, colour in PLOTLY_SCALES["Rainbow"]:
        expected = np.array([int(c) for c in colour[4:-1].split(",")]) / 255
        np.testing.assert_allclose(cmap(float(position))[:3], expected, atol=0.02)  # 256 levels
    assert to_rgb(cmap(1.0)) == (1.0, 0.0, 0.0)


def test_main_lobe():
    import numpy as np

    from interface.gui.results import main_lobe

    angles = np.arange(0, 360.5, 0.5)
    short_dipole = np.sin(np.radians(angles)) ** 2      # D ~ sin^2: -3 dB at 45 and 135 deg
    peak, angle, width = main_lobe(angles, short_dipole)
    assert peak == pytest.approx(1.0) and angle == pytest.approx(90.0)
    assert width == pytest.approx(90.0, abs=0.01)
    assert main_lobe(angles, np.ones_like(angles))[2] is None          # never at half power


def test_study_settings_point_to_the_run(window, monkeypatch):
    """Saving the study does not start the run: the message pane says how to."""
    window.project.add_port(FEED)
    window._after_model_change()
    monkeypatch.setattr(StudyDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    assert window.study_dialog()
    assert window.act_run.isEnabled()
    assert not window.running
    messages = [message for _, _, message in window._log_entries]
    assert messages[-1] == "Simulation > Run (F5) starts the computation."


def test_unexpected_error_shown_in_the_window(window, monkeypatch, capsys):
    """An exception in a slot is logged and shown, not only printed to stderr."""
    import sys
    from PySide6.QtWidgets import QMessageBox

    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown.append(
        (self.text(), self.detailedText())))
    monkeypatch.setattr(sys, "excepthook", sys.__excepthook__)
    window.install_error_hook()
    try:
        raise ValueError("boom")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    assert "ValueError: boom" in capsys.readouterr().err      # the terminal still has it
    errors = [message for _, level, message in window._log_entries if level == "error"]
    assert errors[-1] == "Unexpected error: ValueError: boom"
    assert len(shown) == 1
    assert "ValueError: boom" in shown[0][0] and "Traceback" in shown[0][1]

    sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)  # Ctrl+C: no dialog
    assert len(shown) == 1


# ---------------------------------------------------------------- frequency sweep

def test_study_dialog_sweep(app):
    dialog = StudyDialog(None, study=StudyDef(75e6, 75.0), longest_edge=0.1)
    assert not dialog.is_sweep and dialog.start_box.isHidden()
    dialog.type_combo.setCurrentIndex(dialog.type_combo.findData("frequency_sweep"))
    assert dialog.is_sweep and dialog.frequency_box.isHidden() and not dialog.points_box.isHidden()
    # From the frequency of the single study: 60 to 90 MHz around 75.
    assert dialog.study() == SweepStudyDef(60e6, 90e6, 101, 75.0)
    assert dialog.hint.text().startswith("Step 300.0 kHz; at the stop frequency, λ = 3.33 m")
    assert "λ/33.3" in dialog.hint.text()
    dialog.stop_box.setValue(50.0)
    assert not ok_button(dialog).isEnabled()
    assert "above the start frequency" in dialog.hint.text()
    dialog.stop_box.setValue(3000.0)    # λ = 0.1 m at the stop frequency: λ/1
    assert ok_button(dialog).isEnabled() and "coarser than λ/10" in dialog.hint.text()


def test_study_dialog_frequency_unit(app):
    dialog = StudyDialog(None, study=SweepStudyDef(60e6, 90e6, 31), frequency_unit="GHz")
    assert dialog.start_box.suffix() == " GHz" and dialog.start_box.value() == pytest.approx(0.06)
    dialog.unit_combo.setCurrentIndex(dialog.unit_combo.findData("MHz"))
    assert dialog.frequency_unit == "MHz" and dialog.stop_box.value() == pytest.approx(90.0)
    assert dialog.study() == SweepStudyDef(60e6, 90e6, 31)      # the values stay in hertz
    dialog.stop_box.setValue(2400.0)
    assert dialog.study().stop == pytest.approx(2.4e9)


def test_units_dialog(app):
    dialog = UnitsDialog(None, units=DisplayUnits("cm", "GHz"))
    assert dialog.units() == DisplayUnits("cm", "GHz")
    dialog.length_combo.setCurrentIndex(dialog.length_combo.findData("m"))
    assert dialog.units() == DisplayUnits("m", "GHz")


def test_units_of_the_project_are_shown_everywhere(window):
    window.project.add_port(FEED)
    window.project.set_study(StudyDef(75e6))
    window._after_model_change(select=("port", "feed"))
    assert properties(window)["Feed edge"].endswith(" mm")
    assert window.set_display_units(DisplayUnits("cm", "GHz"))
    assert window.project.display_units == DisplayUnits("cm", "GHz")
    assert window._log_entries[-1][2] == "Units: lengths in cm, frequencies in GHz."
    window._after_model_change(select=("port", "feed"))
    assert properties(window)["Feed edge"].endswith(" cm")
    assert "GHz" in window.tree_items["Studies"].child(0).text(0)
    assert not window.set_display_units(DisplayUnits("cm", "GHz"))   # nothing changes


def test_study_dialog_opens_on_a_sweep(app):
    dialog = StudyDialog(None, study=SweepStudyDef(60e6, 90e6, 31))
    assert dialog.is_sweep and dialog.study() == SweepStudyDef(60e6, 90e6, 31)
    dialog.type_combo.setCurrentIndex(dialog.type_combo.findData("radiation"))
    assert dialog.study() == StudyDef(75e6)              # the middle of the sweep


def test_progress_bar_follows_the_run(window):
    from interface.core.simulation import Progress, progress_line

    window._show_progress(True)
    assert window.progress_bar.isVisibleTo(window) and window.progress_bar.maximum() == 0
    window._set_progress(Progress(0, 3, "step", "Far field"))
    assert window.progress_bar.maximum() == 3 and window.progress_bar.value() == 0
    assert window.progress_label.text() == "Far field"
    assert window.progress_bar.format() == "step 1 / 3"
    window._progress_started -= 10.0                     # 10 s for 4 frequencies of 41
    window._set_progress(Progress(4, 41, "frequency", "70 MHz solved"))
    assert window.progress_bar.format() == "4 / 41 frequencies"
    assert window.progress_label.text().startswith("Solving Z I = V")
    assert "about 1 min 32 s left" in window.progress_label.text()
    # The console does not show the progress lines; the bar takes them.
    window._process = type("P", (), {"readAllStandardOutput": lambda self: (
        progress_line(Progress(5, 41, "frequency", "Assembling Z(f) for 5 frequencies"))
        + "\nStep 6/41\n").encode()})()
    window._on_run_output()
    window._process = None
    assert window.progress_bar.value() == 5
    assert window._log_entries[-1][2] == "Step 6/41"
    assert window.progress_label.text().startswith("Assembling the impedance matrices")
    window._show_progress(False)
    assert window.progress_bar.isHidden()


def test_sweep_run_in_the_window(app, window, tmp_path):
    window.project.add_port(FEED)
    window.project.set_study(SweepStudyDef(60e6, 90e6, 4))
    window._after_model_change(select=("study", None))
    assert window.tree_items["Studies"].child(0).text(0) == "Frequency sweep 60.00 MHz – 90.00 MHz"
    rows = properties(window)
    assert rows["Type"] == "Frequency sweep" and rows["Frequencies"].startswith("4 (step 10.00 MHz")
    assert window.run_simulation()
    assert window.progress_bar.isVisibleTo(window)
    wait_for_run(app, window)
    assert window.progress_bar.isHidden()

    run = window.run
    assert run is not None and run.status == COMPLETED and run.is_sweep
    run_item = window.tree_items["Results"].child(0)
    assert [run_item.child(i).text(0) for i in range(run_item.childCount())] == [
        "|S11| (dB)", "Input impedance Z_in", "Smith chart"]
    assert window.shown_result == "s11"
    assert window.central.currentWidget() is window.canvas
    assert any(m.startswith("Port 'feed': minimum |S11| = ") for _, _, m in window._log_entries)
    assert not any(m.startswith("@@harmolab-progress") for _, _, m in window._log_entries)
    assert properties(window)["Minimum of |S11|"].endswith("MHz")
    for key in ("input_impedance", "smith"):
        assert window.show_result(key)

    # Touchstone export, then the file read back as a reference curve.
    assert window.act_export_touchstone.isEnabled()
    file = tmp_path / "sweep.s1p"
    assert window.export_touchstone(file)
    assert file.read_text(encoding="utf-8").count("\n") == 4 + 3
    window.show_result("s11")
    assert window.import_reference(file)
    assert [c.name for c in window.reference_curves] == ["sweep.s1p"]
    assert window.act_clear_references.isEnabled()
    assert "sweep.s1p" in properties(window)            # named after its file
    assert window.import_reference(file)                     # the same file once
    assert len(window.reference_curves) == 1
    bad = tmp_path / "bad.s1p"
    bad.write_text("# Hz S RI R 50\n1 2\n", encoding="utf-8")
    monkey_errors = []
    window._report_error = lambda title, error: monkey_errors.append(str(error))
    assert not window.import_reference(bad) and "not a multiple" in monkey_errors[0]

    # The mouse on the plot: a line, a marker, an imported curve hidden.
    interaction = window.plot_interaction
    assert window.canvas.figure._harmolab_plot.key == "s11"
    interaction.ask_value = lambda title, label, value, decimals: -10.0
    interaction.add_line()
    assert window.plot_marks("s11").lines == [-10.0]
    assert any(k.startswith("Band below −10.00 dB") for k in properties(window))
    interaction.add_marker(interaction.extreme(0, maximum=False))
    assert properties(window)["M1"].endswith(" dB")
    window.set_curve_shown("sweep.s1p", False)
    assert "sweep.s1p" not in properties(window)
    window.set_curve_shown("sweep.s1p", True)
    assert "sweep.s1p" in properties(window)
    window.show_result("smith")
    assert window.canvas.figure._harmolab_plot.kind == "smith"
    assert window.plot_marks("smith").lines == []          # each plot its own

    # Help: F1 and the "?" of the tool bar open the page of the result shown.
    opened = []
    window._open_url = opened.append
    window.act_help.trigger()
    assert opened[-1].endswith("/interface/help/en/smith_chart.md")
    window.result_help_button.click()
    assert opened[-1].endswith("/interface/help/en/smith_chart.md")
    window.show_result("s11")
    window.result_help_button.click()
    assert opened[-1].endswith("/interface/help/en/s11.md")

    window.clear_references()
    assert window.reference_curves == [] and not window.act_clear_references.isEnabled()
    # Another project: no marks, no curves.
    assert window.new_project(tmp_path / "other", "Other")
    assert window.plot_marks("s11").lines == []


def test_help_follows_what_is_selected_and_the_language(app, window):
    from interface.gui import i18n

    opened = []
    window._open_url = opened.append
    assert window.act_help.shortcut() == QKeySequence("F1")
    window.project.add_port(FEED)
    window._after_model_change(select=("port", "feed"))
    assert window.help_topic() == "ports"
    window.act_help.trigger()
    assert opened[-1] == ("https://github.com/FahdilOuro/harmolab/blob/feature/interface/"
                          "interface/help/en/ports.md")
    window._update_tree(select=("mesh", None))
    assert window.help_topic() == "getting_started"
    window.set_language("fr")
    try:
        assert window.open_help("smith_chart").endswith("/interface/help/fr/smith_chart.md")
    finally:
        window.set_language("en")
    assert "github.com/FahdilOuro/harmolab" in window.about_text()

