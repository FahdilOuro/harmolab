"""Ports, study and the format migrations of interface/core/project.py
(interface/README.md: "Ports", "Study", "Versioning")."""

import json
import math

import pytest

from interface.core import project as project_module
from interface.core.project import (
    FORMAT_VERSION, CutPortDef, GapPortDef, PortDef, Project, ProjectError, StudyDef,
    SweepStudyDef,
)

FEED = PortDef("feed", point=(0.0, 0.0, 0.0), direction=(0.0, 1.0, 0.0))


def port_entry(**changes):
    """A valid port of project.json; `key=...` removes a key."""
    entry = {"name": "feed", "type": "delta_gap_edge", "point": [0.0, 0.0, 0.0],
             "direction": [0.0, 1.0, 0.0], "amplitude": 1.0, "phase_deg": 0.0}
    for key, value in changes.items():
        if value is ...:
            entry.pop(key)
        else:
            entry[key] = value
    return entry


def study_entry(**changes):
    entry = {"type": "radiation", "frequency": 75e6, "reference_impedance": 50.0}
    for key, value in changes.items():
        if value is ...:
            entry.pop(key)
        else:
            entry[key] = value
    return entry


def project_dict(version=FORMAT_VERSION, **changes):
    data = {
        "format_version": version,
        "name": "Test",
        "created": "2026-11-17T14:32:11+01:00",
        "modified": "2026-11-17T15:07:42+01:00",
        "units": "SI",
        "mesh": None,
    }
    if version >= 7:
        data["display_units"] = {"length": "mm", "frequency": "MHz"}
    if version >= 2:
        data |= {"ports": [], "study": None}
    data |= changes
    return data


def write(directory, content, text=None):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "meshes").mkdir(exist_ok=True)
    (directory / "project.json").write_text(text if text is not None else json.dumps(content),
                                            encoding="utf-8")
    return directory


# ---------------------------------------------------------------- migration

def test_format_1_opens_as_current_format_without_writing(tmp_path):
    write(tmp_path, project_dict(version=1))
    before = (tmp_path / "project.json").read_bytes()
    p = Project.open(tmp_path)
    assert p.migrated_from == 1
    assert p.data.format_version == FORMAT_VERSION
    assert p.ports == [] and p.study is None
    assert (tmp_path / "project.json").read_bytes() == before  # opening never writes


def test_format_1_is_written_in_current_format_at_the_next_change(tmp_path):
    write(tmp_path, project_dict(version=1))
    p = Project.open(tmp_path)
    p.set_study(StudyDef(1e9))
    raw = json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))
    assert raw["format_version"] == FORMAT_VERSION
    assert list(raw)[-2:] == ["ports", "study"]
    assert Project.open(tmp_path).migrated_from is None


@pytest.mark.parametrize("key", ["ports", "study"])
def test_format_1_with_a_key_of_format_2_is_refused(tmp_path, key):
    write(tmp_path, project_dict(version=1, **{key: None}))
    with pytest.raises(ProjectError, match=f"unknown field.*{key}.*format version 1"):
        Project.open(tmp_path)


def test_current_format_has_no_migration(tmp_path):
    write(tmp_path, project_dict())
    assert Project.open(tmp_path).migrated_from is None


# ---------------------------------------------------------------- reading

def test_ports_and_study_are_read(tmp_path):
    second = port_entry(name="P2", point=[0, 0.5, 0], direction=[0, -2, 0],
                        amplitude=2, phase_deg=-90)
    write(tmp_path, project_dict(ports=[port_entry(), second], study=study_entry()))
    p = Project.open(tmp_path)
    assert p.ports == [FEED, PortDef("P2", (0.0, 0.5, 0.0), (0.0, -2.0, 0.0), 2.0, -90.0)]
    assert all(isinstance(x, float) for x in p.port("P2").point)  # JSON 0 -> 0.0
    assert p.study == StudyDef(75e6, 50.0)


@pytest.mark.parametrize("ports, match", [
    ("feed", "ports must be a list"),
    (["feed"], r"ports\[0\] must be an object"),
    ([port_entry(name=...)], r"ports\[0\]: missing.*name"),
    ([port_entry(gap=1)], r"ports\[0\]: unknown field.*gap"),
    ([port_entry(name="")], "name"),
    ([port_entry(name=" feed")], "surrounding spaces"),
    ([port_entry(name=3)], "name"),
    ([port_entry(), port_entry()], "Two ports are named 'feed'"),
    ([port_entry(type="coaxial")],
     "type must be one of 'delta_gap_edge', 'delta_gap_cut', 'enhanced_gap'"),
    ([port_entry(point=[0, 0])], r"point must be a list of 3"),
    ([port_entry(point=[0, True, 0])], r"point must be a list of 3"),
    ([port_entry(point=[0, "0", 0])], r"point must be a list of 3"),
    ([port_entry(direction=[0, 0, 0])], "zero vector"),
    ([port_entry(amplitude=0)], "amplitude must be a finite number > 0"),
    ([port_entry(amplitude=-1)], "amplitude"),
    ([port_entry(phase_deg="0")], "phase_deg"),
])
def test_bad_ports_are_refused(tmp_path, ports, match):
    write(tmp_path, project_dict(ports=ports))
    with pytest.raises(ProjectError, match=match):
        Project.open(tmp_path)


@pytest.mark.parametrize("study, match", [
    ("75 MHz", "study must be an object or null"),
    (study_entry(frequency=...), "study: missing.*frequency"),
    (study_entry(mode=1), "study: unknown field.*mode"),
    (study_entry(type="scattering"), "study.type must be one of 'radiation', 'frequency_sweep'"),
    (study_entry(frequency=0), "study.frequency"),
    (study_entry(frequency=-1e6), "study.frequency"),
    (study_entry(reference_impedance=0), "study.reference_impedance"),
])
def test_bad_study_is_refused(tmp_path, study, match):
    write(tmp_path, project_dict(study=study))
    with pytest.raises(ProjectError, match=match):
        Project.open(tmp_path)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_numbers_are_refused(tmp_path, value):
    """json.loads accepts NaN and Infinity, which are not JSON."""
    text = json.dumps(project_dict(study=study_entry())).replace("75000000.0", value)
    write(tmp_path, None, text=text)
    with pytest.raises(ProjectError, match="study.frequency"):
        Project.open(tmp_path)


# ---------------------------------------------------------------- editing

def test_port_edits_are_saved_and_read_back(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    p.add_port(FEED)
    p.add_port(PortDef("P2", (0.0, 0.5, 0.0), (0.0, 1.0, 0.0)))
    p.replace_port("feed", PortDef("centre", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), 2.0, 45.0))
    again = Project.open(tmp_path / "p")
    assert [port.name for port in again.ports] == ["centre", "P2"]  # same position
    assert again.port("centre").amplitude == 2.0
    p.remove_port("P2")
    assert [port.name for port in Project.open(tmp_path / "p").ports] == ["centre"]


def test_study_is_saved_and_removed(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    p.set_study(StudyDef(2.4e9, 75.0))
    assert Project.open(tmp_path / "p").study == StudyDef(2.4e9, 75.0)
    p.set_study(None)
    assert Project.open(tmp_path / "p").study is None


@pytest.mark.parametrize("edit, match", [
    (lambda p: p.add_port(FEED), "Two ports are named 'feed'"),
    (lambda p: p.add_port(PortDef("x", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))), "zero vector"),
    (lambda p: p.add_port(PortDef("x", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), amplitude=0.0)),
     "amplitude"),
    (lambda p: p.add_port(PortDef("x", (0.0, math.nan, 0.0), (1.0, 0.0, 0.0))), "point"),
    (lambda p: p.replace_port("nothing", FEED), "No port named 'nothing'"),
    (lambda p: p.replace_port("feed", PortDef("P2", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0))),
     "Two ports are named 'P2'"),
    (lambda p: p.remove_port("nothing"), "No port named 'nothing'"),
    (lambda p: p.set_study(StudyDef(0.0)), "study.frequency"),
])
def test_refused_edit_changes_nothing(tmp_path, edit, match):
    p = Project.create(tmp_path / "p", "P")
    p.add_port(FEED)
    p.add_port(PortDef("P2", (0.0, 0.5, 0.0), (0.0, 1.0, 0.0)))
    before, ports_before = p.project_file.read_bytes(), p.ports
    with pytest.raises(ProjectError, match=match):
        edit(p)
    assert p.ports == ports_before
    assert p.project_file.read_bytes() == before
    assert Project.open(tmp_path / "p").ports == p.ports


def test_failed_save_restores_memory(tmp_path, monkeypatch):
    p = Project.create(tmp_path / "p", "P")
    before = p.project_file.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(project_module.os, "replace", fail)
    with pytest.raises(ProjectError, match="disk full"):
        p.add_port(FEED)
    assert p.ports == [] and p.project_file.read_bytes() == before


def test_ports_property_is_a_copy(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    p.ports.append(FEED)
    assert p.ports == []


@pytest.mark.parametrize("amplitude, phase, expected", [
    (1.0, 0.0, 1 + 0j),
    (2.0, 90.0, 2j),
    (1.0, 180.0, -1 + 0j),
])
def test_port_voltage(amplitude, phase, expected):
    port = PortDef("p", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), amplitude, phase)
    assert port.voltage == pytest.approx(expected, abs=1e-15)


# ---------------------------------------------------------------- cut ports (format 3)

CUT = CutPortDef("cut", p_start=(-0.01, 0.0, 0.0), p_end=(0.01, 0.0, 0.0),
                 direction=(0.0, 1.0, 0.0), amplitude=2.0, phase_deg=45.0)


def cut_entry(**changes):
    """A valid cut port of project.json; `key=...` removes a key."""
    entry = {"name": "cut", "type": "delta_gap_cut", "p_start": [-0.01, 0.0, 0.0],
             "p_end": [0.01, 0.0, 0.0], "direction": [0.0, 1.0, 0.0], "amplitude": 2.0,
             "phase_deg": 45.0}
    for key, value in changes.items():
        if value is ...:
            entry.pop(key)
        else:
            entry[key] = value
    return entry


def test_cut_port_is_read(tmp_path):
    write(tmp_path, project_dict(ports=[port_entry(), cut_entry()]))
    p = Project.open(tmp_path)
    assert p.ports == [FEED, CUT]
    assert p.port("cut").location == (0.0, 0.0, 0.0)
    assert p.port("cut").voltage == pytest.approx(2.0 * complex(math.cos(math.pi / 4),
                                                                math.sin(math.pi / 4)))


def test_cut_port_is_written_with_its_keys_in_order(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    p.add_port(CUT)
    raw = json.loads((tmp_path / "p" / "project.json").read_text(encoding="utf-8"))
    assert raw["format_version"] == FORMAT_VERSION
    assert list(raw["ports"][0]) == ["name", "type", "p_start", "p_end", "direction",
                                     "amplitude", "phase_deg"]
    assert Project.open(tmp_path / "p").ports == [CUT]


@pytest.mark.parametrize("entry, match", [
    (cut_entry(p_end=...), r"ports\[0\]: missing.*p_end"),
    (cut_entry(point=[0, 0, 0]), r"ports\[0\]: unknown field.*point"),
    (port_entry(p_start=[0, 0, 0]), r"ports\[0\]: unknown field.*p_start"),
    (cut_entry(type=...), r"ports\[0\]: missing.*type"),
    (cut_entry(p_end=[-0.01, 0.0, 0.0]), "two different points"),
    (cut_entry(p_start=[0, 0]), r"p_start must be a list of 3"),
    (cut_entry(direction=[0, 0, 0]), "zero vector"),
])
def test_bad_cut_ports_are_refused(tmp_path, entry, match):
    write(tmp_path, project_dict(ports=[entry]))
    with pytest.raises(ProjectError, match=match):
        Project.open(tmp_path)


def test_a_refused_cut_port_is_not_saved(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    with pytest.raises(ProjectError, match="two different points"):
        p.add_port(CutPortDef("c", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 1.0, 0.0)))
    assert p.ports == [] and Project.open(tmp_path / "p").ports == []


def test_format_2_opens_as_current_format_without_writing(tmp_path):
    write(tmp_path, project_dict(version=2, ports=[port_entry()]))
    before = (tmp_path / "project.json").read_bytes()
    p = Project.open(tmp_path)
    assert p.migrated_from == 2 and p.data.format_version == FORMAT_VERSION
    assert p.ports == [FEED]
    assert (tmp_path / "project.json").read_bytes() == before


def test_format_2_with_a_cut_port_is_refused(tmp_path):
    write(tmp_path, project_dict(version=2, ports=[cut_entry()]))
    with pytest.raises(ProjectError, match="not part of format version 2"):
        Project.open(tmp_path)


# ---------------------------------------------------------------- enhanced gap (format 5)

GAP = GapPortDef("gap", feed_point=(0.0, 0.0, 0.0), direction=(0.0, 1.0, 0.0), gap_width=0.01,
                 amplitude=2.0, phase_deg=45.0)


def gap_entry(**changes):
    """A valid enhanced gap port of project.json; `key=...` removes a key."""
    entry = {"name": "gap", "type": "enhanced_gap", "feed_point": [0.0, 0.0, 0.0],
             "direction": [0.0, 1.0, 0.0], "gap_width": 0.01, "amplitude": 2.0,
             "phase_deg": 45.0}
    for key, value in changes.items():
        if value is ...:
            entry.pop(key)
        else:
            entry[key] = value
    return entry


def v4_gap_entry(**changes):
    """An enhanced gap port of a format 4 file: an axis "x", "y" or "z"."""
    entry = gap_entry(direction=..., **changes)
    entry = {key: entry[key] for key in ("name", "type", "feed_point")} | \
        {"axis": changes.get("axis", "y")} | \
        {key: value for key, value in entry.items() if key not in ("name", "type", "feed_point",
                                                                   "axis")}
    return entry


def test_gap_port_is_read(tmp_path):
    write(tmp_path, project_dict(ports=[port_entry(), cut_entry(), gap_entry()]))
    p = Project.open(tmp_path)
    assert p.ports == [FEED, CUT, GAP]
    assert p.port("gap").location == (0.0, 0.0, 0.0)
    assert p.port("gap").direction == (0.0, 1.0, 0.0)
    assert p.port("gap").voltage == pytest.approx(CUT.voltage)


def test_gap_port_takes_any_direction(tmp_path):
    write(tmp_path, project_dict(ports=[gap_entry(direction=[1.0, 1.0, 0.0])]))
    assert Project.open(tmp_path).port("gap").direction == (1.0, 1.0, 0.0)


def test_gap_port_is_written_with_its_keys_in_order(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    p.add_port(GAP)
    raw = json.loads((tmp_path / "p" / "project.json").read_text(encoding="utf-8"))
    assert raw["format_version"] == FORMAT_VERSION == 7
    assert raw["ports"][0] == gap_entry()
    assert list(raw["ports"][0]) == ["name", "type", "feed_point", "direction", "gap_width",
                                     "amplitude", "phase_deg"]
    assert Project.open(tmp_path / "p").ports == [GAP]


@pytest.mark.parametrize("entry, match", [
    (gap_entry(gap_width=...), r"ports\[0\]: missing.*gap_width"),
    (gap_entry(direction=...), r"ports\[0\]: missing.*direction"),
    (gap_entry(axis="y"), r"ports\[0\]: unknown field.*axis"),
    (gap_entry(point=[0, 0, 0]), r"ports\[0\]: unknown field.*point"),
    (gap_entry(direction=[0, 0, 0]), r"direction must not be the zero vector"),
    (gap_entry(direction="y"), r"direction must be a list of 3"),
    (gap_entry(gap_width=0), r"gap_width must be a finite number > 0"),
    (gap_entry(gap_width=-0.01), r"gap_width"),
    (gap_entry(feed_point=[0, 0]), r"feed_point must be a list of 3"),
    (gap_entry(amplitude=0), "amplitude"),
])
def test_bad_gap_ports_are_refused(tmp_path, entry, match):
    write(tmp_path, project_dict(ports=[entry]))
    with pytest.raises(ProjectError, match=match):
        Project.open(tmp_path)


def test_a_refused_gap_port_is_not_saved(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    with pytest.raises(ProjectError, match="gap_width"):
        p.add_port(GapPortDef("g", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0))
    assert p.ports == [] and Project.open(tmp_path / "p").ports == []


def test_format_3_opens_as_format_7_without_writing(tmp_path):
    write(tmp_path, project_dict(version=3, ports=[port_entry(), cut_entry()]))
    before = (tmp_path / "project.json").read_bytes()
    p = Project.open(tmp_path)
    assert p.migrated_from == 3 and p.data.format_version == 7
    assert p.ports == [FEED, CUT]
    assert (tmp_path / "project.json").read_bytes() == before
    p.add_port(GAP)                                  # written in format 7 at the next change
    raw = json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))
    assert raw["format_version"] == 7


@pytest.mark.parametrize("axis, direction", [
    ("x", (1.0, 0.0, 0.0)), ("y", (0.0, 1.0, 0.0)), ("z", (0.0, 0.0, 1.0))])
def test_format_4_gap_axis_becomes_its_direction(tmp_path, axis, direction):
    write(tmp_path, project_dict(version=4, ports=[port_entry(), v4_gap_entry(axis=axis)]))
    before = (tmp_path / "project.json").read_bytes()
    p = Project.open(tmp_path)
    assert p.migrated_from == 4 and p.data.format_version == 7
    assert p.ports == [FEED, GapPortDef("gap", (0.0, 0.0, 0.0), direction, 0.01, 2.0, 45.0)]
    assert (tmp_path / "project.json").read_bytes() == before
    p.add_port(CUT)                                  # written in format 7 at the next change
    raw = json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))
    assert raw["format_version"] == 7
    assert raw["ports"][1] == gap_entry(direction=list(direction))


@pytest.mark.parametrize("entry, match", [
    (v4_gap_entry(axis="-y"), r"ports\[0\]\.axis must be one of 'x', 'y', 'z'"),
    (v4_gap_entry(axis=1), r"axis must be one of"),
    (gap_entry(), r"ports\[0\]: missing required field\(s\): axis"),
    (v4_gap_entry(gap_width=...), r"ports\[0\]: missing.*gap_width"),
])
def test_bad_format_4_gap_ports_are_refused(tmp_path, entry, match):
    write(tmp_path, project_dict(version=4, ports=[entry]))
    with pytest.raises(ProjectError, match=match):
        Project.open(tmp_path)


@pytest.mark.parametrize("version", [2, 3])
def test_older_format_with_a_gap_port_is_refused(tmp_path, version):
    write(tmp_path, project_dict(version=version, ports=[v4_gap_entry()]))
    with pytest.raises(ProjectError, match=f"'enhanced_gap' is not part of format version {version}"):
        Project.open(tmp_path)



# ---------------------------------------------------------------- frequency sweep (format 6)

def sweep_entry(**changes):
    entry = {"type": "frequency_sweep", "start": 60e6, "stop": 90e6, "points": 31,
             "reference_impedance": 50.0}
    for key, value in changes.items():
        if value is ...:
            entry.pop(key)
        else:
            entry[key] = value
    return entry


SWEEP = SweepStudyDef(60e6, 90e6, 31, 50.0)


def test_sweep_study_is_read(tmp_path):
    write(tmp_path, project_dict(study=sweep_entry()))
    study = Project.open(tmp_path).study
    assert study == SWEEP
    assert study.highest_frequency == 90e6
    assert study.frequencies()[[0, 1, -1]].tolist() == [60e6, 61e6, 90e6]


def test_sweep_study_is_written_with_its_keys_in_order(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    p.set_study(SWEEP)
    raw = json.loads((tmp_path / "p" / "project.json").read_text(encoding="utf-8"))
    assert raw["format_version"] == FORMAT_VERSION == 7
    assert raw["study"] == sweep_entry()
    assert list(raw["study"]) == ["type", "start", "stop", "points", "reference_impedance"]
    assert Project.open(tmp_path / "p").study == SWEEP


@pytest.mark.parametrize("study, match", [
    (sweep_entry(stop=...), "study: missing.*stop"),
    (sweep_entry(frequency=75e6), "study: unknown field.*frequency"),
    (sweep_entry(start=0), "study.start must be a finite number > 0"),
    (sweep_entry(stop=60e6), "study.stop must be greater than study.start"),
    (sweep_entry(stop=50e6), "study.stop must be greater than study.start"),
    (sweep_entry(points=1), "study.points must be an integer from 2 to 10001"),
    (sweep_entry(points=10002), "study.points"),
    (sweep_entry(points=31.0), "study.points"),
    (sweep_entry(points=True), "study.points"),
    (sweep_entry(reference_impedance=-50), "study.reference_impedance"),
    (study_entry(start=60e6), "study: unknown field.*start"),
])
def test_bad_sweep_study_is_refused(tmp_path, study, match):
    write(tmp_path, project_dict(study=study))
    with pytest.raises(ProjectError, match=match):
        Project.open(tmp_path)


def test_a_refused_sweep_is_not_saved(tmp_path):
    p = Project.create(tmp_path / "p", "P")
    with pytest.raises(ProjectError, match="study.stop"):
        p.set_study(SweepStudyDef(90e6, 60e6, 31))
    assert p.study is None and Project.open(tmp_path / "p").study is None


def test_format_5_opens_as_format_7_without_writing(tmp_path):
    write(tmp_path, project_dict(version=5, ports=[gap_entry()], study=study_entry()))
    before = (tmp_path / "project.json").read_bytes()
    p = Project.open(tmp_path)
    assert p.migrated_from == 5 and p.data.format_version == 7
    assert p.ports == [GAP] and p.study == StudyDef(75e6, 50.0)
    assert (tmp_path / "project.json").read_bytes() == before
    p.set_study(SWEEP)                               # written in format 7 at the next change
    raw = json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))
    assert raw["format_version"] == 7 and raw["study"] == sweep_entry()


def test_format_5_with_a_sweep_is_refused(tmp_path):
    write(tmp_path, project_dict(version=5, study=sweep_entry()))
    with pytest.raises(ProjectError, match="'frequency_sweep' is not part of format version 5"):
        Project.open(tmp_path)



# ---------------------------------------------------------------- display units (format 7)

def test_display_units_default_and_saved(tmp_path):
    from interface.core import DisplayUnits
    p = Project.create(tmp_path / "p", "P")
    assert p.display_units == DisplayUnits("mm", "MHz")
    p.set_display_units(DisplayUnits("cm", "GHz"))
    raw = json.loads((tmp_path / "p" / "project.json").read_text(encoding="utf-8"))
    assert raw["display_units"] == {"length": "cm", "frequency": "GHz"}
    assert list(raw)[:7] == ["format_version", "name", "created", "modified", "units",
                             "display_units", "mesh"]
    assert Project.open(tmp_path / "p").display_units == DisplayUnits("cm", "GHz")


@pytest.mark.parametrize("units, match", [
    ({"length": "km", "frequency": "MHz"}, "display_units.length must be one of"),
    ({"length": "mm", "frequency": "THz"}, "display_units.frequency must be one of"),
    ({"length": ["mm"], "frequency": "MHz"}, "display_units.length"),
    ({"length": "mm"}, "display_units: missing.*frequency"),
    ("mm", "display_units must be an object"),
])
def test_bad_display_units_are_refused(tmp_path, units, match):
    write(tmp_path, project_dict(display_units=units))
    with pytest.raises(ProjectError, match=match):
        Project.open(tmp_path)


def test_format_6_opens_in_millimetres_and_megahertz(tmp_path):
    from interface.core import DisplayUnits
    write(tmp_path, project_dict(version=6, study=sweep_entry()))
    before = (tmp_path / "project.json").read_bytes()
    p = Project.open(tmp_path)
    assert p.migrated_from == 6 and p.display_units == DisplayUnits("mm", "MHz")
    assert p.study == SWEEP and (tmp_path / "project.json").read_bytes() == before


def test_format_6_with_display_units_is_refused(tmp_path):
    data = project_dict(version=6)
    data["display_units"] = {"length": "mm", "frequency": "MHz"}
    write(tmp_path, data)
    with pytest.raises(ProjectError, match="unknown field.*display_units.*format version 6"):
        Project.open(tmp_path)
