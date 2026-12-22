# La souris sur les courbes

*[Sommaire](index.md) · [English version](../en/plot_tools.md)*

Les courbes d'un balayage en fréquence ([|S11|](s11.md), [Z_in](input_impedance.md),
[abaque de Smith](smith_chart.md)) se manipulent à la souris, comme dans CST.

| Souris ou touche | Action |
|------------------|--------|
| survoler une courbe | une ligne verticale et une bulle avec les valeurs à la fréquence la plus proche |
| molette | zoom avant ou arrière autour du pointeur |
| glisser (bouton gauche) dans le vide | zoom sur le rectangle (un carré sur l'abaque) |
| double-clic, barre d'espace | toutes les courbes à nouveau |
| clic gauche sur une ligne, un cercle ou un marqueur | une boîte pour taper sa valeur |
| glisser une ligne, un cercle ou un marqueur | le déplace |
| clic gauche près de la courbe de l'abaque | y fixe un marqueur |
| clic droit | le menu ci-dessous |

## Le menu du clic droit

- **Ajouter une ligne horizontale…** (|S11|, Z_in) ou **Ajouter un cercle |S11| = …**
  (abaque) : un niveau de comparaison, par exemple −10 dB. Rien n'est tracé tant que vous
  n'en ajoutez pas.
- **Fixer un marqueur ici**, **Fixer un marqueur au minimum / maximum** (de chaque courbe) :
  un marqueur M1, M2… est une ligne verticale de sa propre couleur, avec les valeurs à sa
  fréquence dans un cadre et dans *Propriétés*.
- Sur un marqueur : **aller au minimum / maximum**, **modifier la fréquence…**,
  **supprimer**.
- Sur une ligne ou un cercle : **modifier la valeur…**, **supprimer**.
- **Supprimer tous les marqueurs et lignes**.
- **Ajouter « nom » à la courbe** : une case par fichier importé, pour l'afficher ou le
  masquer.
- **Importer une courbe (Touchstone, CST)…**
- **Vue entière**.

Lignes, marqueurs et zoom sont gardés tant que la fenêtre est ouverte, pour chaque
courbe ; ils ne sont pas enregistrés dans le projet. Une image exportée (*Fichier >
Exporter une image*) les montre.

## Comparer avec CST ou une mesure

*Fichier > Importer une courbe (Touchstone, CST)…* lit :

- un fichier **Touchstone** (`.s1p`, `.s2p`… : S11 du premier port ; données S, Z ou Y ;
  format RI, MA ou DB), tracé sur les trois courbes ;
- un **export ASCII de CST** de |S11| en dB (deux colonnes, fréquence en MHz), tracé sur
  |S11| seulement : sans phase, il ne peut pas aller sur l'abaque.

La courbe est en tirets, nommée d'après son fichier. *Fichier > Retirer les courbes
importées* les retire toutes.

## Exporter

*Fichier > Exporter en Touchstone (.s1p)…* écrit S11 d'un port (`# Hz S RI R 50`), pour
CST, ADS, un analyseur de réseau ou scikit-rf.
