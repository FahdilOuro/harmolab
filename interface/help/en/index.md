# HarmoLab help

*[Version française](../fr/index.md)*

HarmoLab computes how a metal antenna radiates, with the Method of Moments (MoM): it
cuts the surface of the antenna into small triangles, finds the current on each of them,
and deduces from it the input impedance, the reflection coefficient S11 and the radiation
pattern.

**In the application**, press **F1** (or *Help > HarmoLab help*) to open the page of what
is on screen: the Smith chart when it is shown, the ports when a port is selected, and so
on. Each result also has a **?** button in its tool bar.

## First steps

1. [Project, mesh and units](getting_started.md): create a project, import the antenna.
2. [Ports](ports.md): say where the antenna is fed.
3. [Study](study.md): one frequency, or a frequency sweep.
4. *Simulation > Run* (F5), then open the results under *Results* in the tree.

## Results

| Study | Result | Page |
|-------|--------|------|
| One frequency | Surface current \|J\| | [Surface current](surface_current.md) |
| One frequency | Far-field pattern (3D), far-field cuts (polar) | [Far field](far_field.md) |
| Frequency sweep | \|S11\| (dB) | [\|S11\| against frequency](s11.md) |
| Frequency sweep | Input impedance Z_in | [Input impedance](input_impedance.md) |
| Frequency sweep | Smith chart | [Reading a Smith chart](smith_chart.md) — for beginners |

[The mouse on the curves](plot_tools.md): zoom, markers, lines, imported CST curves,
Touchstone export.

## A problem?

Report it on [GitHub](https://github.com/FahdilOuro/harmolab/issues) (*Help > Report a
problem on GitHub…*), with the console messages and, if possible, the project folder.
