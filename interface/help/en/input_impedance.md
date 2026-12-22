# Input impedance Z_in

*[Contents](index.md) · [Version française](../fr/input_impedance.md)*

Z_in = R_in + j X_in is the impedance the generator sees at the port, in ohms, against
frequency:

- **R_in** (resistance): the power that leaves the source — radiated, or lost in the metal.
- **X_in** (reactance): energy stored near the antenna and given back each period;
  X > 0 is inductive, X < 0 capacitive.

## Resonance and antiresonance

Where X_in = 0, the antenna is purely resistive. HarmoLab marks each of these points and
labels it with its frequency and R there:

- **Resonance**: X goes from − to + as the frequency rises (a series resonance). R is
  moderate there: about 73 Ω for a half-wave dipole, at a frequency a few percent below
  c / (2 × length).
- **Antiresonance**: X goes from + to − (a parallel resonance). R is large there (hundreds
  to thousands of ohms): around the full-wave length of a dipole.

An antenna is well matched to Z0 = 50 Ω when R_in is close to 50 Ω **and** X_in close to
0: then |S11| dips. A resonance at 72 Ω, as the strip dipole of the examples, gives at
best |S11| ≈ −15 dB with Z0 = 50 Ω.

The frequencies of X = 0 are interpolated linearly between two frequencies of the sweep:
use a finer sweep around them for a more precise value.

See also: [|S11|](s11.md), [Smith chart](smith_chart.md), [the mouse on the
curves](plot_tools.md).
