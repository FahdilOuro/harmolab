# Ports

*[Contents](index.md) · [Version française](../fr/ports.md)*

A port is where the antenna is fed: a voltage source V across a small gap of the
conductor. HarmoLab computes the current I that flows through it, hence the input
impedance Z_in = V / I.

*Simulation > Add port…* asks for a name, the type, where the port is, the **direction**
of the current through it (for a dipole along y: +y) and the source voltage (1 V is
fine: the impedance does not depend on it). The edges the solver will feed are
highlighted in the 3-D view while you type; OK stays disabled while none is found, and
the dialog says why.

## The three types

| Type | What you give | When to use it |
|------|---------------|----------------|
| Delta gap on one RWG edge | a point | a thin wire or strip fed at one mesh edge |
| Delta gap on a cut across the conductor | the two ends of the cut | a wide strip fed across its whole width; the cut must follow mesh edges from one side to the other |
| Enhanced gap | a point, the gap width W | a real feed gap (about 1 mm): a uniform field V / W in a slab of width W, closer to a coaxial or discrete port of CST |

The mesh must have edges where the port is: for a strip, a line of edges across it at the
feed point. Mesh the geometry with that line (in Gmsh, a line or a split of the surface
there).

## Changing or removing a port

Double-click a port in the tree to change it; *Simulation > Remove port* or the Del key
removes it (after a confirmation). With several ports, every port is fed at once: the
impedances shown are the **active** impedances.
