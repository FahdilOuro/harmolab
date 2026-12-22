# Project, mesh and units

*[Contents](index.md) · [Version française](../fr/getting_started.md)*

## The project

*File > New project…* creates a folder that holds everything: `project.json` (the mesh,
the ports, the study), `meshes/` (a copy of the imported mesh) and `runs/` (one folder per
simulation). A project can be moved, zipped or sent as one folder.

Every change is saved at once. *Edit > Undo* (Ctrl+Z) and *Edit > Redo* (Ctrl+Y) go back
and forth through the changes of the session.

## The mesh

*File > Import mesh…* reads a Gmsh `.msh` file of **triangles**, with coordinates in
**metres**. A geometry drawn in millimetres in Gmsh must be scaled first (×0.001), or the
antenna is 1000 times too large.

The 3-D view shows it: keys 0 to 6 for the standard views (0 isometric, 1 front, 2 top…),
F to fit it to the window, O for the orthographic projection.

How fine? A common rule is edges shorter than **λ/10** at the highest frequency
(λ = c/f: 1 m at 300 MHz). The study dialog compares the longest edge with λ and warns
when the mesh is coarser.

## Units

*Simulation > Units…* chooses the units the window **shows** and **takes**: lengths in m,
cm, mm or µm, frequencies in Hz, kHz, MHz or GHz. They are saved with the project. The
values themselves stay in metres and hertz: changing the units changes no result.
