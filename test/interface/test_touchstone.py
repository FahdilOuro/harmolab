"""interface/core/touchstone.py: Touchstone export, reference curves (Touchstone, CST)."""

from pathlib import Path

import numpy as np
import pytest

from interface.core.touchstone import ReferenceError, read_reference, write_touchstone

REPO = Path(__file__).resolve().parents[2]
F = np.array([60e6, 70e6, 80e6])
S11 = np.array([0.5 + 0.2j, -0.1 + 0.05j, 0.3 - 0.4j])


def test_write_then_read_round_trip(tmp_path):
    file = tmp_path / "run.s1p"
    write_touchstone(file, F, S11, 50.0, comments=("HarmoLab run x", "port feed"))
    text = file.read_text(encoding="utf-8")
    assert text.startswith("! HarmoLab run x\n! port feed\n# Hz S RI R 50\n")
    curve = read_reference(file)
    assert curve.name == "run.s1p" and curve.reference_impedance == 50.0
    np.testing.assert_allclose(curve.frequencies, F, rtol=1e-12)
    np.testing.assert_allclose(curve.s11, S11, rtol=1e-11)
    np.testing.assert_allclose(curve.s11_db, 20 * np.log10(np.abs(S11)), rtol=1e-11)


@pytest.mark.parametrize("option, rows", [
    ("# MHz S MA R 50", ["60 0.5 30", "70 0.25 -90"]),
    ("# mhz s db r 50", [f"60 {20 * np.log10(0.5)} 30", f"70 {20 * np.log10(0.25)} -90"]),
])
def test_touchstone_formats(tmp_path, option, rows):
    file = tmp_path / "a.s1p"
    file.write_text("! comment\n" + option + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    curve = read_reference(file)
    np.testing.assert_allclose(curve.frequencies, [60e6, 70e6])
    np.testing.assert_allclose(curve.s11, [0.5 * np.exp(1j * np.pi / 6), -0.25j], atol=1e-12)


def test_touchstone_z_parameters_become_s11(tmp_path):
    file = tmp_path / "z.s1p"
    file.write_text("# GHz Z RI R 50\n1 2 0\n2 1 1\n", encoding="utf-8")   # z = Z / 50
    curve = read_reference(file)
    np.testing.assert_allclose(curve.frequencies, [1e9, 2e9])
    z = np.array([100, 50 + 50j])
    np.testing.assert_allclose(curve.s11, (z - 50) / (z + 50), atol=1e-12)


def test_touchstone_y_parameters_become_s11(tmp_path):
    file = tmp_path / "y.s1p"
    file.write_text("# Hz Y RI R 50\n1e6 0.5 0\n2e6 2 0\n", encoding="utf-8")   # y = Y * 50
    z = 50 / np.array([0.5, 2.0])
    np.testing.assert_allclose(read_reference(file).s11, (z - 50) / (z + 50), atol=1e-12)


def test_two_port_file_gives_s11(tmp_path):
    file = tmp_path / "two.s2p"
    file.write_text("# Hz S RI R 50\n"
                    "1e6 0.1 0.2 0.9 0 0.9 0 0.3 0\n"
                    "2e6 0.2 0.1 0.8 0 0.8 0 0.3 0\n", encoding="utf-8")
    np.testing.assert_allclose(read_reference(file).s11, [0.1 + 0.2j, 0.2 + 0.1j])


def test_cst_ascii_export_of_the_strip_dipole():
    curve = read_reference(REPO / "examples" / "strip_dipole" / "cst_s11_strip.txt")
    assert curve.s11 is None and curve.frequencies.size == 1001
    assert curve.frequencies[0] == pytest.approx(60e6)
    assert curve.s11_db[0] == pytest.approx(-1.7801787635060)


def test_cst_ascii_in_ghz(tmp_path):
    file = tmp_path / "s11.txt"
    file.write_text('#"Frequency / GHz"\t"S1,1 [Magnitude / dB]"\n#----\n2.4\t-12\n2.5\t-8\n',
                    encoding="utf-8")
    curve = read_reference(file)
    np.testing.assert_allclose(curve.frequencies, [2.4e9, 2.5e9])
    np.testing.assert_allclose(curve.s11_db, [-12, -8])


def test_rows_are_sorted_by_frequency(tmp_path):
    file = tmp_path / "s.s1p"
    file.write_text("# Hz S RI R 50\n2e6 0.2 0\n1e6 0.1 0\n", encoding="utf-8")
    np.testing.assert_allclose(read_reference(file).s11, [0.1, 0.2])


@pytest.mark.parametrize("name, content, match", [
    ("a.s1p", "# Hz S RI R 50\n1e6 0.1\n", "not a multiple of 3"),
    ("a.s1p", "# Hz H RI R 50\n1e6 0.1 0\n2e6 0.1 0\n", "H parameters are not read"),
    ("a.s2p", "# Hz Z RI R 50\n" + "1e6 1 0 0 0 0 0 1 0\n2e6 1 0 0 0 0 0 1 0\n", "export S"),
    ("a.s1p", "[Version] 2.0\n# Hz S RI R 50\n", "version 2"),
    ("a.s1p", "# Hz S RI R 50\n1e6 x 0\n", "not a number"),
    ("a.s1p", "# Hz S RI R 50\n1e6 0.1 0\n", "fewer than two frequencies"),
    ("a.txt", '#"Frequency / MHz"\t"S1,1 [Phase / Degrees]"\n60\t10\n70\t20\n', "in dB"),
    ("a.txt", "60\n70\n", "two columns"),
    ("a.txt", "# nothing\n", "no data"),
])
def test_unreadable_files_say_why(tmp_path, name, content, match):
    file = tmp_path / name
    file.write_text(content, encoding="utf-8")
    with pytest.raises(ReferenceError, match=match):
        read_reference(file)


def test_missing_file(tmp_path):
    with pytest.raises(ReferenceError, match="Cannot read"):
        read_reference(tmp_path / "none.s1p")
