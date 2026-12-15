"""Reflection coefficients in files: Touchstone (.sNp) and CST's ASCII export.

A frequency sweep is exported as a one-port Touchstone file (version 1:
`# Hz S RI R <Z0>`), which CST, ADS, scikit-rf and MATLAB's RF Toolbox read.
A reference curve (a CST run, a measurement) is read back from a Touchstone
file (S11 of an N-port file; S, Z or Y parameters; RI, MA or DB) or from the
two-column text CST exports (`Frequency / MHz`, `S1,1 [Magnitude / dB]`),
which holds |S11| only: such a curve has no phase, so it is not drawn on the
Smith chart.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Frequency units of Touchstone and of CST's column headers.
_UNITS = {"hz": 1.0, "khz": 1e3, "mhz": 1e6, "ghz": 1e9, "thz": 1e12}
_TOUCHSTONE_SUFFIX = re.compile(r"\.s(\d+)p$", re.IGNORECASE)


class ReferenceError(Exception):
    """A reference file cannot be read (the message says why)."""


@dataclass(frozen=True)
class ReferenceCurve:
    """|S11| (and S11 itself, when the file has its phase) against frequency."""

    name: str                       # shown in the legend: the file name
    frequencies: np.ndarray         # (n,) Hz, increasing
    s11_db: np.ndarray              # (n,) dB
    s11: np.ndarray | None = None   # (n,) complex, or None (magnitude only)
    reference_impedance: float | None = None   # Ohm, Z0 of the file when it says so


def read_reference(path: Path | str) -> ReferenceCurve:
    """Read a Touchstone file (.s1p, .s2p, ...) or a CST ASCII export (.txt, ...)."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as error:
        raise ReferenceError(f"Cannot read {path}: {error}") from error
    match = _TOUCHSTONE_SUFFIX.search(path.name)
    if match:
        curve = _read_touchstone(text, int(match.group(1)), path.name)
    else:
        curve = _read_cst_ascii(text, path.name)
    if curve.frequencies.size < 2:
        raise ReferenceError(f"{path.name}: fewer than two frequencies")
    order = np.argsort(curve.frequencies, kind="stable")
    if np.any(order != np.arange(order.size)):
        curve = ReferenceCurve(curve.name, curve.frequencies[order], curve.s11_db[order],
                               None if curve.s11 is None else curve.s11[order],
                               curve.reference_impedance)
    return curve


def write_touchstone(path: Path | str, frequencies, s11, reference_impedance: float,
                     comments: tuple[str, ...] = ()) -> None:
    """Write a one-port Touchstone file: `# Hz S RI R <Z0>`, one line per frequency."""
    frequencies = np.asarray(frequencies, dtype=float)
    s11 = np.asarray(s11, dtype=complex)
    lines = [f"! {line}" for line in comments]
    lines.append(f"# Hz S RI R {reference_impedance:.12g}")
    for f, s in zip(frequencies, s11):
        lines.append(f"{f:.12e} {s.real: .12e} {s.imag: .12e}")
    try:
        Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    except OSError as error:
        raise ReferenceError(f"Cannot write {path}: {error}") from error


# ---------------------------------------------------------------- Touchstone

def _read_touchstone(text: str, n_ports: int, name: str) -> ReferenceCurve:
    unit, parameter, fmt, z0 = 1e9, "S", "MA", 50.0      # defaults of the standard
    numbers: list[float] = []
    option_seen = False
    for raw_line in text.splitlines():
        line = raw_line.split("!", 1)[0].strip()
        if not line:
            continue
        if line.startswith("#"):
            if option_seen:
                continue                                   # only the first one counts
            option_seen = True
            words = line[1:].upper().split()
            i = 0
            while i < len(words):
                word = words[i]
                if word.lower() in _UNITS:
                    unit = _UNITS[word.lower()]
                elif word in ("S", "Y", "Z", "H", "G"):
                    parameter = word
                elif word in ("MA", "DB", "RI"):
                    fmt = word
                elif word == "R" and i + 1 < len(words):
                    z0 = _number(words[i + 1], name)
                    i += 1
                i += 1
            continue
        if line.startswith("["):                           # version 2 keywords
            raise ReferenceError(f"{name}: Touchstone version 2 files are not read; "
                                 f"export version 1 (the usual .sNp)")
        numbers += [_number(word, name) for word in line.split()]

    if parameter not in ("S", "Y", "Z"):
        raise ReferenceError(f"{name}: {parameter} parameters are not read (S, Z or Y only)")
    per_frequency = 1 + 2 * n_ports * n_ports
    if not numbers or len(numbers) % per_frequency:
        raise ReferenceError(f"{name}: {len(numbers)} numbers, not a multiple of "
                             f"{per_frequency} (1 + 2 x {n_ports}^2 per frequency)")
    table = np.array(numbers).reshape(-1, per_frequency)
    frequencies = table[:, 0] * unit
    a, b = table[:, 1], table[:, 2]                         # the first parameter: X11
    if fmt == "RI":
        value = a + 1j * b
    elif fmt == "MA":
        value = a * np.exp(1j * np.radians(b))
    else:                                                   # DB
        value = 10 ** (a / 20) * np.exp(1j * np.radians(b))
    if parameter == "Z":                                    # normalised to R in version 1
        z = value * z0
        s11 = (z - z0) / (z + z0)
    elif parameter == "Y":
        y = value / z0
        s11 = (1 - z0 * y) / (1 + z0 * y)
    else:
        s11 = value
    if n_ports > 1 and parameter != "S":
        raise ReferenceError(f"{name}: {parameter}11 of a {n_ports}-port file is not S11 "
                             f"(the other ports are not matched): export S parameters")
    with np.errstate(divide="ignore"):
        s11_db = 20 * np.log10(np.abs(s11))
    return ReferenceCurve(name, frequencies, s11_db, s11, z0)


# ---------------------------------------------------------------- CST ASCII

def _read_cst_ascii(text: str, name: str) -> ReferenceCurve:
    """Two columns: frequency (unit in the header, MHz if none) and |S11| in dB."""
    unit = None
    rows = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#") or line.startswith("!"):
            found = re.search(r"frequency\s*/\s*([a-z]+)", line, re.IGNORECASE)
            if found and found.group(1).lower() in _UNITS:
                unit = _UNITS[found.group(1).lower()]
            if re.search(r"(phase|real|imag|linear)", line, re.IGNORECASE) and \
                    "magnitude / db" not in line.lower():
                raise ReferenceError(f"{name}: the second column must be |S11| in dB "
                                     f"(CST: S1,1 [Magnitude / dB])")
            continue
        words = line.replace(",", " ").split()
        try:
            values = [float(word) for word in words]
        except ValueError as error:
            raise ReferenceError(f"{name}: not a number in line {raw_line!r}") from error
        if len(values) < 2:
            raise ReferenceError(f"{name}: two columns expected in line {raw_line!r}")
        rows.append(values[:2])
    if not rows:
        raise ReferenceError(f"{name}: no data")
    table = np.array(rows, dtype=float)
    return ReferenceCurve(name, table[:, 0] * (unit or 1e6), table[:, 1])


def _number(word: str, name: str) -> float:
    try:
        value = float(word)
    except ValueError as error:
        raise ReferenceError(f"{name}: not a number: {word!r}") from error
    if not math.isfinite(value):
        raise ReferenceError(f"{name}: not a finite number: {word!r}")
    return value
