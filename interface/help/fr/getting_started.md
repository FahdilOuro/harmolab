# Projet, maillage et unités

*[Sommaire](index.md) · [English version](../en/getting_started.md)*

## Le projet

*Fichier > Nouveau projet…* crée un dossier qui contient tout : `project.json` (le
maillage, les ports, l'étude), `meshes/` (une copie du maillage importé) et `runs/` (un
dossier par simulation). Un projet se déplace, se compresse ou s'envoie comme un seul
dossier.

Chaque modification est enregistrée aussitôt. *Édition > Annuler* (Ctrl+Z) et *Édition >
Rétablir* (Ctrl+Y) reviennent en arrière ou en avant dans les modifications de la séance.

## Le maillage

*Fichier > Importer un maillage…* lit un fichier Gmsh `.msh` de **triangles**, avec des
coordonnées en **mètres**. Une géométrie dessinée en millimètres dans Gmsh doit d'abord
être mise à l'échelle (×0,001), sinon l'antenne est 1000 fois trop grande.

La vue 3D l'affiche : touches 0 à 6 pour les vues standard (0 isométrique, 1 face, 2
dessus…), F pour l'ajuster à la fenêtre, O pour la projection orthographique.

Quelle finesse ? Une règle courante : des arêtes plus courtes que **λ/10** à la fréquence
la plus haute (λ = c/f : 1 m à 300 MHz). La boîte de l'étude compare la plus longue arête
à λ et prévient quand le maillage est plus grossier.

## Unités

*Simulation > Unités…* choisit les unités dans lesquelles la fenêtre **affiche** et
**reçoit** les valeurs : longueurs en m, cm, mm ou µm, fréquences en Hz, kHz, MHz ou GHz.
Elles sont enregistrées avec le projet. Les valeurs elles-mêmes restent en mètres et en
hertz : changer d'unités ne change aucun résultat.
