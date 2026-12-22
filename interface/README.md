# interface/ — front end

This folder holds the **front end** (user interface) of HarmoLab, run with
`python -m interface.gui [project_folder]` from the repository root.

- Milestone 1: a main window (`gui/`) that imports a Gmsh `.msh` file (`core/`) and shows it in
  a 3-D view, with a light/dark theme.
- Milestone 2: projects (format below).
- Milestone 3: delta-gap ports, the study (radiation at one frequency), a run of the solver, and
  its result: Z_in, S11, input power, and the surface current |J| on the mesh; standard views,
  images for papers, English or French.
- Milestone 4: results in the project tree with a contextual tool bar (as CST), the far field:
  3-D pattern and polar cuts (directivity, gain, realized gain; components; main lobe).
- Milestone 5: frequency sweep (project format 6): |S11| against frequency with the band below
  a matching level, Z_in = R + jX with the resonances, the Smith chart; Touchstone export and
  curves imported (CST, measurement) drawn over them; a progress bar for every run.
- Units of the project (format 7), and the mouse on the sweep plots as in CST: zoom, horizontal
  lines, markers with *go to the minimum / maximum*, imported curves shown or hidden one by one.
- Help: pages in English and French ([`help/en/index.md`](help/en/index.md),
  [`help/fr/index.md`](help/fr/index.md)), among them a beginner's guide to the Smith chart,
  opened in the browser by *Help* (F1: the page of what is shown) and the **?** of each result.

The electromagnetic solver itself (MoM / RWG pipeline, characteristic modes, optimisation tools)
lives in [`../harmolab/`](../harmolab/); the front end calls the solver and does not reimplement any of
its physics. A port is placed by `harmolab.utils.ports.DeltaGapEdge` (one edge) or `DeltaGapCut`
(every edge of a cut across the conductor) and a run is one call to
`harmolab.src.radiation_algorithm.radiation_algorithm` (one frequency) or of
`harmolab.utils.frequency_sweep.frequency_sweep` (a sweep), the functions the notebooks use: the
result is the one a notebook gives on the same mesh (checked by
`test/interface/test_simulation.py`).

Code layout:

```
interface/
├── help/            ← help pages (Markdown, read on GitHub): en/, fr/, images/
├── core/            ← no Qt: usable from a notebook or a test
│   ├── mesh_model.py    read a .msh file (SurfaceMesh)
│   ├── project.py       project.json: create, open, import a mesh, ports, study, save
│   ├── simulation.py    port placement, runs (prepare, execute, read back)
│   ├── run_worker.py    the process in which the window runs the solver
│   ├── touchstone.py    S11 to a Touchstone file; curves imported (Touchstone, CST export)
│   └── units.py         display units (lengths, frequencies, complex values)
└── gui/             ← Qt (PySide6) and PyVista
    ├── main_window.py   tree, properties, console, 3-D view, menus, image export
    ├── dialogs.py       port, study, units and image-export dialogs
    ├── results.py       the results of a run (|J|, 3-D pattern, polar cuts): tree items, settings, drawing
    ├── sweep_results.py the results of a sweep (|S11|, Z_in, Smith chart), their tooltips
    ├── plot_interaction.py  the mouse on those plots: zoom, lines, markers, right-click menu
    ├── help.py          addresses of the help pages on GitHub (HELP_BRANCH), their topics
    ├── mesh_view.py     meshes and port glyphs as PyVista objects; standard views; colour maps
    ├── i18n.py          languages: tr(), English (default) and French
    ├── translations_fr.py   the French texts
    ├── brand.py, theme.py, fonts.py   identity (brand kit v2, brand/), themes, fonts
    ├── startup.py       start-up screen: the logo on a blurred outline of the window
    └── __main__.py      start-up: language, theme, fonts, start-up screen, main window
```

The window opens at once, **maximized**, as MATLAB does: a blurred, dimmed outline of the
interface with the HarmoLab logo in the middle (`brand/harmolab-loading-*.svg`), while Matplotlib,
VTK, the solver and the main window are loaded behind it (about 2 s, more at the first start
after an installation). The main window then takes its place, maximized and already drawn.
`__main__.py` imports only light modules before the screen is up (checked by
`test/interface/test_startup.py`).

# Using the interface (milestone 3)

1. *File > New project…*, then *File > Import mesh…* (a `.msh` file in metres).
2. *Simulation > Add port…*: the type, a name, where the port is, the direction of the current
   at the port, and the source voltage. Three types:
   - *Delta gap on one RWG edge*: a point; the solver feeds the edge across the direction
     nearest to it.
   - *Delta gap on a cut across the conductor*: the start and the end of the cut; the solver
     feeds every edge lying on that segment, all with the same voltage. The cut must follow a
     line of mesh edges from one side of the conductor to the other (to 1 µm). For a new port
     the dialog proposes the cut across the middle of the mesh's narrowest extent (the width
     of a strip), the current along its longest one.
   - *Enhanced gap* (Ding et al. 2013): a point on the conductor, the current direction (any
     vector, as for the other ports) and the gap width W, its length along the direction. The
     solver applies a uniform field V / W along the direction in the slab of width W centred
     on the point, on the conductor reached from the point through the slab: the whole
     cross-section of a strip, whatever its width, but not another conductor crossing the slab
     (a parallel strip, or a ground plane perpendicular to the direction). Every RWG function
     with a triangle, or part of one, in the gap is fed, the parts of triangles exactly. As
     W → 0 on a line of mesh edges the port tends to the delta gap on that cut; a real feed
     gap is about 1 mm, the default (half the shortest mesh edge if that is smaller). A point
     farther than W/2 from the conductor is refused.

   The dialog shows at once the mesh edges the solver will feed (highlighted in the 3-D view);
   OK stays disabled while the port finds no edge, with the solver's reason. The geometry must
   provide such edges: for a strip, a line across it at the feed. A port selected in the tree
   is changed by a double click and removed by *Simulation > Remove port* or the Del key
   (after a confirmation).

   Every change is saved in `project.json` as soon as it is made. *File > Save project*
   (Ctrl+S) writes it again, to be sure; a project of an older format is then written in the
   current one at once.

   *Edit > Undo* (Ctrl+Z) and *Edit > Redo* (Ctrl+Y or Ctrl+Shift+Z) go back and forth
   through the changes of the session: add, change or remove a port, change the study, import
   a mesh. The menu names the change ("Undo Remove port 'P1'"). Each step restores the mesh,
   ports and study as they were (`Project.state()` / `Project.restore()`) and saves at once;
   an earlier mesh is read again from `meshes/`, where an import never deletes the previous
   file. Runs are not changes: undo never deletes or restores a run (a result computed
   with other settings shows as outdated). Not available during a run; the history is
   emptied when a project is opened or created. If a step cannot be restored (an earlier
   mesh deleted by hand), the project is left as it is, the error is shown and the history
   is emptied.
3. *Simulation > Study settings…*: *Radiation at one frequency* (the frequency) or *Frequency
   sweep* (start and stop frequencies, number of frequencies, both ends included), and Z0 (for
   S11). The dialog compares the longest mesh edge with λ at the highest frequency (rule of
   thumb: shorter than λ/10) and gives the step of a sweep.
4. *Simulation > Run* (F5). The solver runs in another process: its messages appear in the
   console, the window stays usable, and *Simulation > Stop* (Shift+F5) ends the run. The
   right of the status bar shows its **progress**: what is computed now, a bar (the 3 steps of
   a run at one frequency; the frequencies solved of a sweep, with the time left estimated from
   the pace so far) and a stop button.
5. The results are under *Results* in the tree, as in CST's navigation tree: *Results > Run
   <id>* gives Z_in, S11, P_in and the port current in *Properties* (the console also prints, per
   port, Z_in, S11 and P_in, then P_rad and the efficiency P_rad / P_in); under it, each result of
   the run (today *Surface current |J|*) is shown in the 3-D view while it is selected, its values
   in *Properties*, and its display settings in the **Result** tool bar, which appears above the
   view only then. Selecting the mesh, a port or the study shows the model again. The run is
   marked **outdated** as soon as the mesh, a port or the study changes, and the next run
   replaces it.

**Results and their settings.** The tool bar of *Surface current |J|*: colour map (HarmoLab's
blue-to-cyan by default, which has no orange so that the ports stay visible; Viridis, Turbo,
Jet, Rainbow — the scale of the Plotly patterns of efield2), linear scale (automatic or fixed range, in A/m) or dB (20 log10 |J|/max, with a dynamic
range), smooth shading (values averaged at the nodes, for figures), colour bar. The settings are
remembered per kind of result (application preference) and exported images use them. Each kind
of result is a `ResultView` of `gui/results.py`: its label, its settings described as data (the
tool bar is built from them), its *Properties* rows and its drawing; a new result is one more
class in `RESULT_VIEWS`.

**Frequency sweep.** A sweep is one call to `frequency_sweep`: Z(f) is assembled for a block
of frequencies at a time, reusing the frequency-independent geometry within a block. A block
holds as many frequencies as fit in 1 GiB of impedance matrices (16 N² bytes each) and at most
a tenth of the sweep, so that the progress bar moves during the assembly; each block redoes the
precompute (about 2 s for N = 107, CPU or GPU). Only the port quantities are kept (no |J|, no far
field: a run at one frequency gives them). Its results:

- *|S11| (dB)*: one curve per port, the minimum marked and labelled; the band below the first
  horizontal line the user added is shaded (a setting); *Properties* gives the minimum and,
  for each line, the bands below it (ends interpolated linearly in dB between two frequencies,
  width, fractional bandwidth).
- *Input impedance Z_in*: R_in and X_in on one axis (Ω); each point where X = 0 (interpolated)
  is marked and labelled with its kind, frequency and R there: *resonance* where X goes from
  − to + (series), *antiresonance* where it goes from + to − (parallel). *Properties* gives them.
- *Smith chart*: S11 normalised to Z0 (its centre is Z = Z0, S11 = 0), a ring at the start
  frequency and a square at the stop frequency. A circle |S11| = L (dB) around the centre is
  where VSWR = (1 + 10^(L/20)) / (1 − 10^(L/20)): −10 dB gives VSWR 1.92; inside it the
  match is better.

Pointing at a curve shows its values at the nearest frequency of the sweep (a vertical line
and a tooltip). The mouse, as in CST (`gui/plot_interaction.py`):

| Mouse | Action |
|-------|--------|
| wheel | zoom in or out around the pointer |
| left drag | zoom on the rectangle (square on the Smith chart); on a line, a circle or a marker: moves it |
| left click | on a line, a circle or a marker: a box to type its value; on the Smith chart near the curve: fixes a marker |
| double click, space bar | the whole curves again (the plot takes the keyboard when the pointer enters it) |
| right click | add a horizontal line (on the Smith chart, a circle \|S11\| = constant); fix a marker here, or at the minimum / maximum of a curve; on a marker, move it to the minimum / maximum, edit its frequency, remove it; on a line, edit or remove it; remove every marker and line; one check box per imported file, *Add “name” to the plot*; import a curve; whole view |

Nothing is drawn by default (no −10 dB line). The first curve is red, the next ones (other
ports, imported files, X_in) blue and green (cyan and violet in the dark theme; `PlotLine1-3`).
Markers M1, M2, … each have their colour (amber, violet, teal; amber, pink, green in the dark
theme; then the text colour; `PlotMarker1-3`; both checked with the dataviz palette validator) and show their values in a box framed in that colour (on the Smith chart, one
block per marker beside the chart: f, Z, |S11|, VSWR) and in *Properties*. The Smith chart takes
the whole height of the figure. Lines, markers
and the zoom belong to each plot for the session (not saved; emptied when another project is
opened; the zoom is reset by a new run); an exported image shows them.

With several ports every port is fed at once: Z_in and S11 are the active values (the S matrix
comes later). *File > Export Touchstone (.s1p)* writes S11 of a port (`# Hz S RI R <Z0>`);
*File > Import a curve (Touchstone, CST)* reads a Touchstone file (S11 of a `.sNp`; S, Z or Y;
RI, MA or DB; version 1) or CST's ASCII export (frequency and `S1,1 [Magnitude / dB]`) and draws
it dashed over the sweep, named after its file, for the session (a curve without phase is not
drawn on the Smith chart).

**Units.** *Simulation > Units…* (as CST's Units dialog): lengths in m, cm, mm or µm,
frequencies in Hz, kHz, MHz or GHz, saved in the project (`display_units`). Dialogs, *Properties*,
the tree and the axes of the plots use them; the study dialog also has a unit box next to its
frequencies, for that dialog. The project keeps every value in SI.

**Far field.** Every run at one frequency also computes the far field of its currents
(`harmolab/efield/far_field.py`: the radiation integral of the RWG currents, by a Dunavant rule
of degree 5 on every triangle, taken at r → ∞, on a θ-φ grid of 2° and the three principal cuts
at 0.5°), with the IEEE / CST angles (θ from +z, φ from +x towards +y). Runs made before
2026-12-08 used one dipole per RWG edge (Makarov's model, since removed from the whole solver:
efield1-3, CMA and the far field now all integrate the currents the same way), which
overestimates P_rad (+1 % to +6 % on coarse meshes): run them again. Two results show it:

- *Far-field pattern (3D)*: a surface around the antenna whose distance from the centre and
  colour give the quantity — directivity (4πU/P_rad), gain (4πU/P_in, IEEE) or realized gain
  (4πU over the power available from Z0 sources, which also counts the mismatch); total, θ, φ,
  RHCP or LHCP component; dB with a dynamic range, or linear; size, opacity, the antenna or not.
- *Far-field cuts (polar)*: the principal cuts ticked (φ = 0°, φ = 90°, θ = 90°; several on the
  same axes, one colour per cut, φ = 0° and 90° by default) on polar axes,
  in place of the 3-D view (as CST's 1-D plots); θ cuts read from −180° to 180° with 0° at the
  top, the θ = 90° cut alone by φ with 0° on the right (with θ cuts: on their axes, by φ); the
  θ and φ components can be added. The figure gives the main lobe of each cut, its direction and
  −3 dB width (beside the plot, or below it on a tall figure), as *Properties*. An **angle guide**
  (on by default, a check box to hide it for a paper) sketches the x, y, z axes in the colours of
  the 3-D view, the plane of each cut shown in the colour of its curve, with the directions where
  that cut reads 0° and 90° on the polar plot, a direction r with θ (from +z) and φ (from +x
  in the xy plane), and the antenna where it is relative to the origin (true orientation and
  proportions, in a neutral grey over the axes) with its feeds in orange. Its texts use the interface font (Iosevka Aile, registered with Matplotlib by
  `gui/fonts.py`).

Their *Properties*: P_rad, P_in, P_rad/P_in (100 % for a PEC antenna: P_rad is integrated by
Gauss-Legendre in cos θ on its own rule, not on the 2° grid of the display, to ~1e-6),
the maximum directivity and its direction, the maximum gain and realized gain. *File > Export
image* writes the cuts with Matplotlib (PNG, or SVG/PDF/EPS fully vector).

Ports are drawn in the orange of the logo's arrow (the excitation), the feed edges (an enhanced
gap: the outline of the gap on the conductor) and an arrow along the current; the port being placed in the dialog is yellow.

**Views.** *View > Standard views* and the tool bar above the view, with FreeCAD's keys, on the
main keyboard or the keypad:

| Key | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|-----|---|---|---|---|---|---|---|
| View | isometric (default) | front | top | right | rear | bottom | left |

z is up; the front view looks along +y (the camera is on the −y side). F fits the scene to the
window, O switches the orthographic projection (no perspective).

**Images for a paper.** *File > Export image* (Ctrl+E) writes the view as it is framed: PNG at 1 to
6 times the size of the view (3 gives about 300 dpi at the width of a journal column), or SVG, PDF,
EPS (text, colour bar and lines as vectors, the surfaces as an embedded image); white background
(dark text, for a paper), the window's, or transparent (PNG); with or without the axes, the colour
bar and the port names. Replacing an existing file is asked first. The scene is drawn again off screen at the final size, so the image is the
view, finer. *File > Copy image* (Ctrl+Shift+C) copies the view as on screen, for slides.

**Help.** *Help > HarmoLab help* (F1) opens in the browser the page of what is shown or
selected (the result on screen, else the mesh, a port or the study), in the language of the
interface; the **?** button of the Result tool bar opens the page of that result; *Help >
Help contents*, *Reading a Smith chart*, *Report a problem on GitHub…*, *About HarmoLab*.
The pages are `help/<en|fr>/<topic>.md`, one per topic of `gui/help.py` (`TOPICS`; each
`ResultView` names its own in `help`), read on GitHub at the branch `HELP_BRANCH`
(`feature/interface` until the interface is merged, then `main`): they must be pushed there.
`test/interface/test_help.py` checks that every topic has its two pages and that every link
of a page leads to a file. The Smith chart image comes from a fresh sweep of the strip dipole
of the examples.

**Language.** *View > Language*: English (default) or Français, applied at once and remembered
(application preference, not part of the project). The texts of the interface and of Qt's standard
dialogs are translated; what the solver prints and the error messages of the solver and of
`interface/core` stay in English. Input fields show numbers with the decimal separator of the
system (`0,5` on a French Windows).

# Project format — `project.json`

Every "project" is a **directory** on disk:

```
my_project/
├── project.json   ← metadata describing the project
├── meshes/        ← copies of the imported mesh files
└── runs/          ← one folder per simulation run (see "Runs")
```

`project.json` is the **single source of truth** describing what is in the project.
The application must be able to reconstruct the full editing state of the project from
this file plus the files it references, with no other hidden state.

This concerns the *project* only. Preferences of the application (theme, recent
projects, window layout) are stored with `QSettings`, outside the project, and are
not part of the format. Results are not editing state: they are in `runs/`, each run
described by its own `run.json`.

The directory may also contain a `.project.lock` or other runtime artifacts; the
format does **not** prescribe them.

---

## Schema — version 7

A project with a mesh, one port and the study:

```json
{
  "format_version": 7,
  "name": "Strip dipole",
  "created": "2026-12-01T14:32:11+01:00",
  "modified": "2026-12-01T15:07:42+01:00",
  "units": "SI",
  "display_units": {"length": "mm", "frequency": "MHz"},
  "mesh": {
    "path": "meshes/strip.msh",
    "size": 3127,
    "sha256": "42794fe01c7ef01df40ff96cf084a6a61b74223884de20778550dc37e5a78a68"
  },
  "ports": [
    {
      "name": "feed",
      "type": "delta_gap_edge",
      "point": [0.0, 0.0, 0.0],
      "direction": [0.0, 1.0, 0.0],
      "amplitude": 1.0,
      "phase_deg": 0.0
    }
  ],
  "study": {
    "type": "radiation",
    "frequency": 75000000.0,
    "reference_impedance": 50.0
  }
}
```

A project just created:

```json
{
  "format_version": 7,
  "name": "New project",
  "created": "2026-12-01T14:32:11+01:00",
  "modified": "2026-12-01T14:32:11+01:00",
  "units": "SI",
  "display_units": {"length": "mm", "frequency": "MHz"},
  "mesh": null,
  "ports": [],
  "study": null
}
```

### Fields

All keys are **required** (a key is never omitted; "no mesh" is `null`, not a missing key).
A *number* is a JSON integer or decimal number, finite (`NaN` and `Infinity` are refused), never
`true`/`false`.

| Field | Type | Rule |
|-------|------|------|
| `format_version` | integer | `7` for this schema (`1` to `6` are read and converted, see [Versioning](#versioning)). JSON `true`/`false` and `7.0` are not accepted. |
| `name` | string | Display name, not empty (after removing surrounding spaces). Free text, accents allowed. Independent of the directory name: renaming or moving the directory does not change it, and the two may differ. |
| `created` | string | Date and time of creation, ISO 8601 **with UTC offset**, to the second (`2026-11-17T14:32:11+01:00`). Written once, never changed. |
| `modified` | string | Same format. Set to the current time on **every save**. |
| `units` | string | Only `"SI"` (see [Units](#units)). |
| `display_units` | object | The units the window shows and takes values in (since version 7): exactly `length` (`"m"`, `"cm"`, `"mm"` or `"µm"`) and `frequency` (`"Hz"`, `"kHz"`, `"MHz"` or `"GHz"`). They change no stored value. |
| `mesh` | object or `null` | The mesh of the project, or `null` if none has been imported yet. |
| `mesh.path` | string | Path of the copied file, see [Mesh path](#mesh-path). |
| `mesh.size` | integer | Size of that file in bytes, ≥ 0. |
| `mesh.sha256` | string | SHA-256 of that file: 64 characters, lowercase hexadecimal. |
| `ports` | list | The ports, in order (see [Ports](#ports)); `[]` if none. |
| `study` | object or `null` | What to compute (see [Study](#study)), or `null` if not set up. |

### Ports

Each entry of `ports` is an object whose keys depend on its `type`, exactly these:

| `type` | Port | Keys |
|--------|------|------|
| `"delta_gap_edge"` | delta gap on one RWG edge (`harmolab.utils.ports.DeltaGapEdge`) | `name`, `type`, `point`, `direction`, `amplitude`, `phase_deg` |
| `"delta_gap_cut"` (since version 3) | delta gap on every RWG edge of a cut across the conductor (`harmolab.utils.ports.DeltaGapCut`) | `name`, `type`, `p_start`, `p_end`, `direction`, `amplitude`, `phase_deg` |
| `"enhanced_gap"` (since version 4) | enhanced gap of Ding et al. 2013 (`harmolab.utils.ports.EnhancedGap`) | `name`, `type`, `feed_point`, `direction`, `gap_width`, `amplitude`, `phase_deg` |

| Field | Type | Rule |
|-------|------|------|
| `name` | string | Not empty, no space at the start or end, **unique** among the ports. |
| `type` | string | One of the types above. |
| `point` | list of 3 numbers | One edge: point near the feed, in metres. |
| `p_start`, `p_end` | lists of 3 numbers | Cut: its two ends, in metres, two different points. |
| `feed_point` | list of 3 numbers | Enhanced gap: centre of the gap, on the conductor (within W/2), in metres. |
| `gap_width` | number | Enhanced gap: W, the length of the gap along `direction`, in metres, > 0. |
| `direction` | list of 3 numbers | One edge, cut: direction of positive current through the port, not the zero vector; its length does not matter. |
| `amplitude` | number | Source voltage, peak value in volts (the solver's convention: P = ½ Re(v i*)), > 0. |
| `phase_deg` | number | Phase of the source, in degrees. |

The edges are chosen by the solver, never stored, so a port follows the mesh: after a new mesh
is imported, the same port is placed on the new mesh, or reported as having no feed edge.

- One edge: among the mesh edges lying across `direction` (|e · u| < 10⁻³ for the unit vectors e
  of the edge and u of the direction), the one whose middle is nearest to `point`.
- Cut: every mesh edge whose two ends lie within 1 µm of the segment [`p_start`, `p_end`]
  (`interface/core/simulation.py`, `CUT_TOLERANCE`); the edges found must cover the segment to
  1 µm, so the cut goes exactly from one side of the conductor to the other, along mesh edges.
  Each edge is oriented by `direction`, which must cross the cut (not run along it). All the
  edges carry the same voltage; the port current is the total current through the cut.
- Enhanced gap: the slab |(r − `feed_point`)·u| ≤ `gap_width`/2 (u the unit vector of
  `direction`), on the triangles connected to the one nearest to `feed_point` through the slab
  (two triangles sharing a side that meets the slab); surfaces perpendicular to u are not fed
  and do not connect. Every RWG function with a triangle, or part of one, in it is weighted by
  eq. (7) of Ding et al. (2013) integrated exactly over that part
  (`harmolab/utils/ports/enhanced_gap.py`). The port current is the weighted sum of these
  currents (V = b v, i = bᵀ I).
- Two ports never share an edge (a run is refused otherwise).

### Study

| Field | Type | Rule |
|-------|------|------|
The keys depend on `type`, in this order:

| `type` | Keys |
|--------|------|
| `"radiation"` | `type`, `frequency`, `reference_impedance` |
| `"frequency_sweep"` | `type`, `start`, `stop`, `points`, `reference_impedance` |

| Field | Type | Rule |
|-------|------|------|
| `type` | string | `"radiation"`: the transmitting problem at one frequency, every port driven by its source; `"frequency_sweep"`: the same problem at `points` frequencies evenly spaced from `start` to `stop`, both included (since version 6). |
| `frequency` | number | In hertz, > 0. |
| `start`, `stop` | number | In hertz, 0 < `start` < `stop`. |
| `points` | integer | From 2 to 10001. |
| `reference_impedance` | number | Z0 in ohms, > 0, for the reflection coefficient S11 = (Z_in − Z0)/(Z_in + Z0). |

```json
"study": {"type": "frequency_sweep", "start": 60000000.0, "stop": 90000000.0, "points": 31,
          "reference_impedance": 50.0}
```

### Units

`"SI"` means every quantity of the project is in SI units, with no conversion. For the
mesh, the coordinates of the `.msh` file are read as **metres** (this is what
`interface/core/mesh_model.py` assumes). A geometry drawn in millimetres in Gmsh must
be scaled before import, otherwise the antenna is 1000 times too large. A scale or
unit field for the mesh would be a new format version. The window *shows* and *takes*
lengths and frequencies in `display_units` (millimetres and MHz for a new project); it converts
them at that moment only.

### Mesh path

- Relative to the project directory, never absolute (no `/` at the start, no drive letter such as `C:`).
- Separator `/`, also on Windows, so the project opens on every system.
- Stays inside the project: no `..`, `.` or empty segment (`a//b`), no `\`.
- Points to an existing file under `meshes/`.

---

## Behaviour

### Creating a project

- The user picks a directory that is empty or does not exist yet. A directory that
  already contains a `project.json` is refused (that would overwrite another project).
- The application creates the directory, `meshes/`, `runs/`, and `project.json` with
  `"mesh": null`, `"ports": []`, `"study": null` and `created` = `modified` = now.

### Importing a mesh into a project

- The source file is read first (`load_msh`). If it is not a valid mesh, nothing is
  copied and the project is unchanged.
- The file is **copied** into `meshes/`, keeping its name. The project never refers to
  a file outside its directory, so it can be moved, zipped or sent as one folder.
- Name collision in `meshes/`: if the file there has the same SHA-256, it is reused;
  otherwise the copy gets a suffix (`plate_2.msh`, `plate_3.msh`, …). An existing
  file is never overwritten.
- A project has one mesh: importing another one replaces the `mesh` entry. The previous
  file stays in `meshes/` (nothing is deleted), it is simply no longer referenced. Ports
  and study are kept.
- `size` and `sha256` are computed from the copy, at import time only.

### Editing ports and the study

- Adding, changing or removing a port, and setting the study, save the project at once.
- The new content is checked with the same rules as when a file is opened (above) before
  it is written: a project the application saves can always be opened again. A refused
  change (a name already taken, a zero direction, …) leaves the project as it was, in
  memory and on disk. So does a failed save.

### Opening a project

Opening **never writes** `project.json`. The checks below are made in this order.

**Refused** (the project is not opened, the message says why):

1. `project.json` is missing, is not UTF-8, or is not valid JSON, or its top level is not an object.
2. `format_version` is missing or not an integer.
3. `format_version` > 7: "created by a newer version of the application". The file
   is not modified, so the newer version can still open it.
4. `format_version` < 1: invalid.
5. A required key is missing, or a key is **unknown** (at the top level, in `mesh`, in a
   port or in `study`). Since every new field means a new format version, an unknown key
   means the file is damaged. Ignoring it would also lose it silently at the next save.
   A version 1 file is checked against the keys of version 1 (so `ports` in a version 1
   file is refused), then converted; a file of version 2 or 3 with a port type of a later
   version is refused; an enhanced gap of a version 4 file is checked against the keys of
   version 4 (`axis`, not `direction`).
6. A value has the wrong type or breaks its rule (tables above), including `units` other
   than `"SI"` and two ports with the same name.
7. `mesh.path` breaks the [path rules](#mesh-path) or the file does not exist.
8. The mesh file exists but is not a valid mesh (`load_msh` fails).

**Warning, then opened** (`Project.open()` returns the message in `project.warnings`;
the main window prints it in its console):

- The mesh file's size or SHA-256 differs from `mesh.size` / `mesh.sha256`: the file
  was changed outside the application. The size is compared first (fast); the SHA-256
  is computed only if the size matches. The stored values are **not** updated: to
  accept the new file, the user imports it again. The warning therefore comes back at
  each opening until then.

A port that finds no feed edge on the mesh does not prevent opening: the window marks it
in the tree, and a run is refused until the port is changed.

### Saving a project

- Encoding UTF-8, accents written as they are (`ensure_ascii=False`), 2-space
  indentation, keys in the order of the schema, newline at the end of the file.
- `modified` is set to the current time; the other fields are written as they are in memory.
- Atomic write: the content goes to a temporary file in the project directory
  (`project.json.<random>.tmp`, so two saves never collide), then replaces
  `project.json` in one operation. A crash during the save leaves the previous file intact.

---

## Runs

A run is one computation of the study. It is a folder `runs/<date>_<time>/` (for example
`runs/2026-12-01_14-39-47/`; `_2`, `_3`, … if two runs start in the same second):

```
runs/2026-12-01_14-39-47/
├── run.json             ← what was computed, from what, by which solver, and the results
├── solver.log           ← everything the solver printed (and the traceback of a failure)
├── surface_current.npy  ← |J| per triangle (A/m), in the order of the mesh triangles
├── far_field.npz        ← far field F_θ, F_φ (V) on a θ-φ grid (2°) and on the three principal
│                          cuts (0.5°): harmolab.efield.far_field.FarFieldPattern.load
├── sweep.npz            ← a sweep, instead of the two files above: `frequencies` (Hz),
│                          `port_names`, `impedances` (frequencies × ports, Ω), `reference_impedance`
└── mesh.mat, mesh_mesh1.mat, mesh_mesh2.mat, mesh_impedance.mat, mesh_current.mat
                         ← the solver's intermediate files (radiation_algorithm; a sweep adds
                           mesh_freq_sweep.mat and keeps Z and I of its last frequency)
```

The impedance matrix file grows as N² (N = RWG unknowns): about 16 MB for N = 1000.
Runs are never deleted by the application.

### run.json

```json
{
  "run_format_version": 1,
  "status": "completed",
  "started": "2026-12-01T14:39:47+01:00",
  "finished": "2026-12-01T14:39:54+01:00",
  "duration_s": 6.58,
  "solver": {"package": "harmolab", "version": "0.0.1",
             "git_commit": "3bbac1e…", "git_dirty": false},
  "inputs": {"mesh": {"path": "…", "size": 3127, "sha256": "…"},
             "ports": [ … as in project.json … ],
             "study": { … as in project.json … }},
  "error": null,
  "results": {
    "frequency": 75000000.0,
    "n_unknowns": 39,
    "n_triangles": 40,
    "ports": [{"name": "feed",
               "voltage": {"re": 1.0, "im": 0.0},
               "current": {"re": 0.00909, "im": -0.00484},
               "impedance": {"re": 85.70, "im": 45.59},
               "power": 0.004547, "reactive_power": 0.002419,
               "s11": {"re": 0.338, "im": 0.222}}],
    "far_field": {"radiated_power": 0.004548, "max_directivity": 1.65,
                  "theta_max_deg": 38.0, "phi_max_deg": 0.0}
  }
}
```

- `status`: `running` (written when the run is prepared), then `completed`, `failed` (with
  `error`) or `stopped` (stopped by the user, or the window closed during the run).
- `inputs` is a **copy** of the `mesh`, `ports` and `study` entries of `project.json`, taken
  when the run starts: the run computes that copy, whatever is changed in the project while
  it runs. A result is shown as *outdated* when `inputs` differs from the project's current
  entries.
- `solver` records the code that computed the result: the version of `harmolab`, and, when it
  runs from a git clone (`pip install -e .`), the commit and whether `harmolab/` had
  uncommitted changes.
- Per port: Z_in = v/i (with several ports driven together, the active impedance), the
  power P = ½ Re(v i*) and Q = ½ Im(v i*), S11 with the study's Z0. Complex values are
  `{"re": …, "im": …}`; a value that is not finite (Z_in when i = 0) is written `null`.
- `far_field`: P_rad (W, the integral of the radiation intensity over the sphere) and the
  maximum directivity (linear) with its direction on the 2° grid. Runs made before the far
  field was computed have neither this entry nor `far_field.npz`: their pattern is not offered.
- A sweep has `"frequency": null`, no `ports` values and no `far_field`, but
  `"sweep": {"start", "stop", "points", "block_size", "ports": [{"name", "min_s11_db",
  "frequency_of_min_s11", "bands_below_10_db": [[low, high], …]}]}` (a summary: the curves are
  in `sweep.npz`).
- `run_format_version` changes, like `format_version`, with any change of the fields
  (an added, optional entry such as `far_field` or `sweep` keeps it).

### How the window runs the solver

`prepare_run` (interface/core/simulation.py) checks the project and creates the folder with
`status: "running"`; the window then starts `python -m interface.core.run_worker <run folder>`
(working directory: the run folder), which calls `execute_run`. The solver's output is read
line by line into the console. Stopping kills that process and records `stopped`.

The progress comes on the same output, one line at a time, not in `solver.log`:
`@@harmolab-progress {"done": 4, "total": 31, "unit": "frequency", "text": "70 MHz solved"}`
(`unit` `"step"` for the 3 steps of a run at one frequency). The window takes these lines for
its progress bar (`parse_progress`) and shows the others in the console.

---

## Versioning

- Adding, removing or renaming a field, or changing the meaning of a value, means
  `format_version` + 1.
- A newer application converts older files when it opens them (a migration function
  per version step); it writes the new version only when the user saves (in practice, at
  the next change, since every change is saved).
- An application never opens, and never writes, a file whose version is higher than
  the one it knows.

| Version | Change |
|---------|--------|
| 1 | `name`, `created`, `modified`, `units`, `mesh` (milestone 2). |
| 2 | Adds `ports` and `study` (milestone 3). A version 1 file is read as `"ports": []`, `"study": null`. |
| 3 | Adds the port type `"delta_gap_cut"` (`p_start`, `p_end` instead of `point`). A version 2 file is read as it is (its ports are all `"delta_gap_edge"`; a `"delta_gap_cut"` in a version 2 file is refused). An application of version 2 refuses a version 3 file. |
| 4 | Adds the port type `"enhanced_gap"` (`feed_point`, `axis`, `gap_width`, no `direction`). A version 3 file is read as it is (an `"enhanced_gap"` in a version 2 or 3 file is refused). An application of version 3 refuses a version 4 file. |
| 5 | The enhanced gap takes a `direction` (any vector, as the other ports) instead of `axis`, and feeds the whole cross-section of the conductor connected to `feed_point` in the gap (a slab of width `gap_width`) instead of a cube of side `gap_width`. A version 4 file is converted: `"axis": "y"` becomes `"direction": [0.0, 1.0, 0.0]`; where the cube took the whole cross-section the gap is the same. An application of version 4 refuses a version 5 file. |
| 6 | Adds the study type `"frequency_sweep"` (`start`, `stop`, `points`, `reference_impedance`). A version 5 file is read as it is (a `"frequency_sweep"` in a version 5 file is refused). An application of version 5 refuses a version 6 file. |
| 7 | Adds `display_units` (`length`, `frequency`), after `units`. A version 6 file is read with `{"length": "mm", "frequency": "MHz"}`, what the window showed until then (a `display_units` in a version 6 file is refused). An application of version 6 refuses a version 7 file. |

## Not in version 7

- Lumped loads, lossy conductors: `type` values or fields of a later version.
- Several studies, scattering (plane wave), characteristic modes, the S matrix of several
  ports, field monitors in a sweep: later milestones, later versions.
- Several meshes: `mesh` would become a list, which is a new format version.
