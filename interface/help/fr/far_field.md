# Champ lointain

*[Sommaire](index.md) · [English version](../en/far_field.md)*

Loin de l'antenne, le champ rayonné ne dépend plus que de la direction : θ mesuré depuis
l'axe +z, φ dans le plan xy depuis +x vers +y (les angles de l'IEEE et de CST).

## Les grandeurs

| Grandeur | Définition | Se lit comme |
|----------|------------|--------------|
| Directivité D | 4π U / P_rad | la concentration de la puissance rayonnée dans une direction, par rapport à une source isotrope |
| Gain G | 4π U / P_in | la même chose, en comptant les pertes de l'antenne (G = D pour un conducteur parfait) |
| Gain réalisé | 4π U / P_disponible | la même chose, en comptant aussi la désadaptation avec Z0 (ce que donne une mesure) |

U est la puissance rayonnée par unité d'angle solide. En dBi : 0 dBi est la source
isotrope, un dipôle demi-onde donne environ 2,15 dBi.

## Les deux résultats

- **Diagramme de rayonnement (3D)** : une surface dont la distance au centre et la couleur
  donnent la grandeur dans chaque direction ; composante totale, θ, φ, RHCP ou LHCP.
- **Coupes du diagramme (polaire)** : les coupes principales φ = 0°, φ = 90° et θ = 90°,
  comme les tracés 1D de CST. La figure donne le lobe principal de chaque coupe, sa
  direction et sa largeur à −3 dB ; le **repère des angles** esquisse les axes et le plan de
  chaque coupe, dans la couleur de sa courbe.

*Propriétés* donne P_rad, P_in, P_rad / P_in (100 % pour un conducteur parfait), la
directivité et le gain maximaux et leur direction.
