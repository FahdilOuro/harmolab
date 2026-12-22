# Reading a Smith chart

*[Contents](index.md) · [Version française](../fr/smith_chart.md)*

The Smith chart shows, on one picture, **the impedance of the antenna** and **how well it
is matched**, at every frequency of a sweep. It looks complicated because of its grid, but
reading it takes three ideas. This page assumes no prior knowledge.

![Smith chart of the strip dipole of the examples, 60 to 90 MHz, with three markers and
the circle |S11| = −10 dB](../images/smith_chart_en.png)

*The strip dipole of the examples (2 m × 20 mm), swept from 60 to 90 MHz, Z0 = 50 Ω.*

## 1. Each point is an impedance

At each frequency the antenna has an impedance Z = R + jX (see
[Input impedance](input_impedance.md)). The chart does not draw Z itself but the
**reflection coefficient**

> Γ = S11 = (Z − Z0) / (Z + Z0)

a complex number of magnitude at most 1 for an antenna. So every possible antenna
impedance lands **inside the outer circle**, and the curve of a sweep is the path of Z as
the frequency rises.

Three points to remember:

| Point | Impedance | Meaning |
|-------|-----------|---------|
| The **centre** (labelled 1) | Z = Z0 (50 Ω) | perfect match: nothing reflected |
| The **left end** of the horizontal axis | Z = 0 | a short circuit |
| The **right end** | Z = ∞ | an open circuit |

## 2. Up is inductive, down is capacitive

- The **horizontal axis** holds the pure resistances (X = 0). Its labels 0.2, 0.5, 1, 2, 5
  are R / Z0: with Z0 = 50 Ω, "2" is 100 Ω, "0.5" is 25 Ω.
- The **upper half** is inductive (X > 0), the **lower half** capacitive (X < 0).
- The **circles** that all touch the right end are circles of constant resistance R / Z0;
  the **arcs** that start from the right end are arcs of constant reactance X / Z0
  (labelled +0.5j, −2j… on the rim).
- The **outer circle** is a pure reactance (R = 0): all the power is reflected.

So to read the impedance of a point: follow its circle to the horizontal axis for R / Z0,
and its arc to the rim for X / Z0; multiply both by Z0.

## 3. The distance from the centre is the mismatch

The distance from the centre is |S11|. Points on a circle around the centre have the same
match:

| Circle | \|S11\| | VSWR | reflected power |
|--------|---------|------|-----------------|
| radius 0.1 | −20 dB | 1.22 | 1 % |
| radius 0.18 | −15 dB | 1.43 | 3 % |
| radius 0.32 | −10 dB | 1.92 | 10 % |
| radius 0.5 | −6 dB | 3.0 | 25 % |
| the outer circle | 0 dB | ∞ | 100 % |

The dashed circle of the figure is |S11| = −10 dB: the part of the curve inside it is the
band where the antenna is matched to better than −10 dB.

## Reading the example

- At **60 MHz** (the ring, bottom right) Z = 41.6 − j140 Ω: low in the chart, so
  capacitive. The dipole is too short for this frequency.
- As the frequency rises the curve turns **clockwise**, the usual case for a passive
  antenna.
- It crosses the horizontal axis at about **71.25 MHz**: X = 0, the **resonance**, with
  R ≈ 72 Ω, on the right of the centre (R / Z0 ≈ 1.44).
- **M2** (71 MHz) is the point nearest the centre: Z = 71.1 − j3.0 Ω, |S11| = −15.1 dB,
  VSWR 1.43. It is inside the −10 dB circle, but not at the centre: R stays above 50 Ω.
- At **90 MHz** (the square, top right) Z = 188 + j247 Ω: high in the chart, so inductive.
  The dipole is now too long.

To match this dipole better, one would bring the resonance point towards the centre, for
example with a matching network or a feed that lowers R to 50 Ω.

## Using the chart in HarmoLab

- **Point at the curve**: a tooltip gives the frequency, Z and |S11| of the nearest point.
- **Left click near the curve**: fixes a marker (M1, M2…), each in its colour, with its
  values (f, Z, |S11|, VSWR) beside the chart.
- **Right click**:
  - *Add a circle |S11| = …*: draws a level circle (for example −10 dB); a click on the
    circle changes its value;
  - *Fix a marker at the minimum*: the best-matched frequency;
  - on a marker: move it to the minimum or maximum, type its frequency, remove it;
  - one check box per imported file (a CST or measured S11, if it has a phase);
  - *Whole view*.
- **Wheel**: zoom around the pointer; **drag**: zoom on a square; **double click** or the
  **space bar**: the whole chart again.

More in [the mouse on the curves](plot_tools.md).

## Pitfalls

- **Z0 sets the centre.** The same antenna looks different with Z0 = 50 Ω and 75 Ω; Z0 is
  in *Simulation > Study settings…*.
- **Several ports**: every port is fed at once; each curve is the active reflection
  coefficient of its port.
- **An imported curve in dB only** (CST's |S11| export) has no phase: it cannot be drawn
  on the chart. Export S11 from CST as Touchstone (`.s1p`) to see it here.

## Words

- **Γ, S11**: reflection coefficient, (Z − Z0) / (Z + Z0).
- **Z0**: reference impedance, that of the line or instrument (50 Ω usually).
- **VSWR**: voltage standing wave ratio, (1 + |Γ|) / (1 − |Γ|); TOS in French.
- **Return loss**: −|S11| in dB (a return loss of 10 dB is |S11| = −10 dB).
