# Aide de HarmoLab

*[English version](../en/index.md)*

HarmoLab calcule comment une antenne métallique rayonne, par la méthode des moments
(MoM) : il découpe la surface de l'antenne en petits triangles, trouve le courant sur
chacun, et en déduit l'impédance d'entrée, le coefficient de réflexion S11 et le
diagramme de rayonnement.

**Dans l'application**, appuyez sur **F1** (ou *Aide > Aide de HarmoLab*) pour ouvrir la
page de ce qui est à l'écran : l'abaque de Smith s'il est affiché, les ports si un port est
sélectionné, etc. Chaque résultat a aussi un bouton **?** dans sa barre d'outils.

## Premiers pas

1. [Projet, maillage et unités](getting_started.md) : créer un projet, importer l'antenne.
2. [Ports](ports.md) : dire où l'antenne est alimentée.
3. [Étude](study.md) : une fréquence, ou un balayage en fréquence.
4. *Simulation > Lancer* (F5), puis ouvrir les résultats sous *Résultats* dans l'arbre.

## Résultats

| Étude | Résultat | Page |
|-------|----------|------|
| Une fréquence | Courant surfacique \|J\| | [Courant surfacique](surface_current.md) |
| Une fréquence | Diagramme de rayonnement (3D), coupes du diagramme (polaire) | [Champ lointain](far_field.md) |
| Balayage en fréquence | \|S11\| (dB) | [\|S11\| en fonction de la fréquence](s11.md) |
| Balayage en fréquence | Impédance d'entrée Z_in | [Impédance d'entrée](input_impedance.md) |
| Balayage en fréquence | Abaque de Smith | [Lire un abaque de Smith](smith_chart.md) — pour débuter |

[La souris sur les courbes](plot_tools.md) : zoom, marqueurs, lignes, courbes CST
importées, export Touchstone.

## Un problème ?

Signalez-le sur [GitHub](https://github.com/FahdilOuro/harmolab/issues) (*Aide > Signaler
un problème sur GitHub…*), avec les messages de la console et, si possible, le dossier du
projet.
