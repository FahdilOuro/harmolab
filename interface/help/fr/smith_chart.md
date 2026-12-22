# Lire un abaque de Smith

*[Sommaire](index.md) · [English version](../en/smith_chart.md)*

L'abaque de Smith montre sur une seule image **l'impédance de l'antenne** et **sa qualité
d'adaptation**, à chaque fréquence d'un balayage. Sa grille le fait paraître compliqué,
mais il se lit avec trois idées. Cette page ne suppose aucune connaissance préalable.

![Abaque de Smith du dipôle ruban des exemples, de 60 à 90 MHz, avec trois marqueurs et le
cercle |S11| = −10 dB](../images/smith_chart_fr.png)

*Le dipôle ruban des exemples (2 m × 20 mm), balayé de 60 à 90 MHz, Z0 = 50 Ω.*

## 1. Chaque point est une impédance

À chaque fréquence, l'antenne a une impédance Z = R + jX (voir
[Impédance d'entrée](input_impedance.md)). L'abaque ne trace pas Z elle-même mais le
**coefficient de réflexion**

> Γ = S11 = (Z − Z0) / (Z + Z0)

un nombre complexe de module au plus 1 pour une antenne. Toute impédance d'antenne tombe
donc **à l'intérieur du grand cercle**, et la courbe d'un balayage est le chemin de Z
quand la fréquence monte.

Trois points à retenir :

| Point | Impédance | Sens |
|-------|-----------|------|
| Le **centre** (marqué 1) | Z = Z0 (50 Ω) | adaptation parfaite : rien n'est réfléchi |
| L'**extrémité gauche** de l'axe horizontal | Z = 0 | un court-circuit |
| L'**extrémité droite** | Z = ∞ | un circuit ouvert |

## 2. En haut inductif, en bas capacitif

- L'**axe horizontal** porte les résistances pures (X = 0). Ses graduations 0.2, 0.5, 1,
  2, 5 sont R / Z0 : avec Z0 = 50 Ω, « 2 » vaut 100 Ω et « 0.5 » vaut 25 Ω.
- La **moitié haute** est inductive (X > 0), la **moitié basse** capacitive (X < 0).
- Les **cercles** qui touchent tous l'extrémité droite sont les cercles de résistance
  R / Z0 constante ; les **arcs** qui partent de l'extrémité droite sont les arcs de
  réactance X / Z0 constante (marqués +0.5j, −2j… sur le bord).
- Le **grand cercle** extérieur est une réactance pure (R = 0) : toute la puissance est
  réfléchie.

Pour lire l'impédance d'un point : suivez son cercle jusqu'à l'axe horizontal pour R / Z0,
et son arc jusqu'au bord pour X / Z0 ; multipliez les deux par Z0.

## 3. La distance au centre mesure la désadaptation

La distance au centre est |S11|. Les points d'un même cercle centré sur le milieu ont la
même adaptation :

| Cercle | \|S11\| | TOS | puissance réfléchie |
|--------|---------|-----|---------------------|
| rayon 0,1 | −20 dB | 1,22 | 1 % |
| rayon 0,18 | −15 dB | 1,43 | 3 % |
| rayon 0,32 | −10 dB | 1,92 | 10 % |
| rayon 0,5 | −6 dB | 3,0 | 25 % |
| le grand cercle | 0 dB | ∞ | 100 % |

Le cercle en pointillé de la figure est |S11| = −10 dB : la partie de la courbe à
l'intérieur est la bande où l'antenne est adaptée à mieux que −10 dB. Le TOS (taux d'ondes
stationnaires) est le VSWR des anglophones.

## Lecture de l'exemple

- À **60 MHz** (l'anneau, en bas à droite) Z = 41,6 − j140 Ω : en bas de l'abaque, donc
  capacitif. Le dipôle est trop court pour cette fréquence.
- Quand la fréquence monte, la courbe tourne **dans le sens des aiguilles d'une montre**,
  le cas habituel pour une antenne passive.
- Elle croise l'axe horizontal vers **71,25 MHz** : X = 0, la **résonance**, avec
  R ≈ 72 Ω, à droite du centre (R / Z0 ≈ 1,44).
- **M2** (71 MHz) est le point le plus proche du centre : Z = 71,1 − j3,0 Ω,
  |S11| = −15,1 dB, TOS 1,43. Il est dans le cercle −10 dB, mais pas au centre : R reste
  au-dessus de 50 Ω.
- À **90 MHz** (le carré, en haut à droite) Z = 188 + j247 Ω : en haut de l'abaque, donc
  inductif. Le dipôle est maintenant trop long.

Pour mieux adapter ce dipôle, il faudrait amener le point de résonance vers le centre, par
exemple avec un réseau d'adaptation ou une alimentation qui ramène R à 50 Ω.

## Utiliser l'abaque dans HarmoLab

- **Survoler la courbe** : une bulle donne la fréquence, Z et |S11| du point le plus proche.
- **Clic gauche près de la courbe** : fixe un marqueur (M1, M2…), chacun de sa couleur,
  avec ses valeurs (f, Z, |S11|, TOS) à côté de l'abaque.
- **Clic droit** :
  - *Ajouter un cercle |S11| = …* : trace un cercle de niveau (par exemple −10 dB) ; un clic
    sur le cercle change sa valeur ;
  - *Fixer un marqueur au minimum* : la fréquence la mieux adaptée ;
  - sur un marqueur : l'amener au minimum ou au maximum, taper sa fréquence, le supprimer ;
  - une case par fichier importé (un S11 de CST ou mesuré, s'il a une phase) ;
  - *Vue entière*.
- **Molette** : zoom autour du pointeur ; **glisser** : zoom sur un carré ; **double-clic**
  ou **barre d'espace** : tout l'abaque à nouveau.

Plus de détails dans [la souris sur les courbes](plot_tools.md).

## Pièges

- **Z0 fixe le centre.** La même antenne paraît différente avec Z0 = 50 Ω et 75 Ω ; Z0 se
  règle dans *Simulation > Paramètres de l'étude…*.
- **Plusieurs ports** : tous sont alimentés en même temps ; chaque courbe est le
  coefficient de réflexion actif de son port.
- **Une courbe importée en dB seulement** (l'export |S11| de CST) n'a pas de phase : elle
  ne peut pas être tracée sur l'abaque. Exportez S11 de CST en Touchstone (`.s1p`) pour la
  voir ici.

## Vocabulaire

- **Γ, S11** : coefficient de réflexion, (Z − Z0) / (Z + Z0).
- **Z0** : impédance de référence, celle de la ligne ou de l'appareil (50 Ω en général).
- **TOS** (VSWR) : taux d'ondes stationnaires, (1 + |Γ|) / (1 − |Γ|).
- **Pertes de retour** (return loss) : −|S11| en dB (des pertes de retour de 10 dB, c'est
  |S11| = −10 dB).
