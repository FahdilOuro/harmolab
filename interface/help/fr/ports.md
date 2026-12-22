# Ports

*[Sommaire](index.md) · [English version](../en/ports.md)*

Un port est l'endroit où l'antenne est alimentée : une source de tension V aux bornes d'une
petite fente du conducteur. HarmoLab calcule le courant I qui la traverse, d'où
l'impédance d'entrée Z_in = V / I.

*Simulation > Ajouter un port…* demande un nom, le type, la position du port, la
**direction** du courant qui le traverse (pour un dipôle selon y : +y) et la tension de la
source (1 V convient : l'impédance n'en dépend pas). Les arêtes que le solveur alimentera
sont surlignées dans la vue 3D pendant la saisie ; OK reste grisé tant qu'aucune n'est
trouvée, et la boîte dit pourquoi.

## Les trois types

| Type | Ce que vous donnez | Quand l'utiliser |
|------|--------------------|------------------|
| Delta gap sur une arête RWG | un point | un fil ou un ruban fin alimenté sur une arête du maillage |
| Delta gap sur une coupure du conducteur | les deux extrémités de la coupure | un ruban large alimenté sur toute sa largeur ; la coupure doit suivre des arêtes du maillage d'un bord à l'autre |
| Enhanced gap | un point, la largeur W de la fente | une vraie fente d'alimentation (environ 1 mm) : un champ uniforme V / W dans une tranche de largeur W, plus proche d'un port coaxial ou discret de CST |

Le maillage doit avoir des arêtes à l'endroit du port : pour un ruban, une ligne d'arêtes
qui le traverse au point d'alimentation. Maillez la géométrie avec cette ligne (dans Gmsh,
une ligne ou une découpe de la surface à cet endroit).

## Modifier ou supprimer un port

Double-cliquez sur un port dans l'arbre pour le modifier ; *Simulation > Supprimer le
port* ou la touche Suppr le supprime (après confirmation). Avec plusieurs ports, tous sont
alimentés en même temps : les impédances affichées sont les impédances **actives**.
