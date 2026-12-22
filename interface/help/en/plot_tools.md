# The mouse on the curves

*[Contents](index.md) · [Version française](../fr/plot_tools.md)*

The curves of a frequency sweep ([|S11|](s11.md), [Z_in](input_impedance.md),
[Smith chart](smith_chart.md)) are handled with the mouse, as in CST.

| Mouse or key | Action |
|--------------|--------|
| point at a curve | a vertical line and a tooltip with the values at the nearest frequency |
| wheel | zoom in or out around the pointer |
| left drag on empty space | zoom on the rectangle (a square on the Smith chart) |
| double click, space bar | the whole curves again |
| left click on a line, circle or marker | a box to type its value |
| left drag on a line, circle or marker | moves it |
| left click near the Smith chart curve | fixes a marker there |
| right click | the menu below |

## The right-click menu

- **Add a horizontal line…** (|S11|, Z_in) or **Add a circle |S11| = …** (Smith chart):
  a level to compare with, for example −10 dB. Nothing is drawn until you add one.
- **Fix a marker here**, **Fix a marker at the minimum / maximum** (of each curve):
  a marker M1, M2… is a vertical line in its own colour, with the values at its frequency
  in a box and in *Properties*.
- On a marker: **go to the minimum / maximum**, **edit the frequency…**, **remove**.
- On a line or circle: **edit the value…**, **remove**.
- **Remove every marker and line**.
- **Add "name" to the plot**: one check box per imported file, to show or hide it.
- **Import a curve (Touchstone, CST)…**
- **Whole view**.

Lines, markers and zoom are kept while the window is open, for each plot; they are not
saved in the project. An exported image (*File > Export image*) shows them.

## Comparing with CST or a measurement

*File > Import a curve (Touchstone, CST)…* reads:

- a **Touchstone** file (`.s1p`, `.s2p`…: S11 of the first port; S, Z or Y data; RI, MA or
  DB format), drawn on the three plots;
- a **CST ASCII export** of |S11| in dB (two columns, frequency in MHz), drawn on |S11|
  only: without phase it cannot go on the Smith chart.

The curve is dashed, named after its file. *File > Remove the imported curves* removes
them all.

## Exporting

*File > Export Touchstone (.s1p)…* writes S11 of a port (`# Hz S RI R 50`), for CST, ADS,
a VNA or scikit-rf.
