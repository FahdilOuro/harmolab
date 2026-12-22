# Impédance d'entrée Z_in

*[Sommaire](index.md) · [English version](../en/input_impedance.md)*

Z_in = R_in + j X_in est l'impédance que voit le générateur au port, en ohms, en fonction
de la fréquence :

- **R_in** (résistance) : la puissance qui quitte la source — rayonnée, ou perdue dans le
  métal.
- **X_in** (réactance) : de l'énergie stockée près de l'antenne et rendue à chaque
  période ; X > 0 est inductif, X < 0 capacitif.

## Résonance et antirésonance

Là où X_in = 0, l'antenne est purement résistive. HarmoLab marque chacun de ces points et
le légende avec sa fréquence et la valeur de R :

- **Résonance** : X passe de − à + quand la fréquence monte (résonance série). R y est
  modérée : environ 73 Ω pour un dipôle demi-onde, à une fréquence quelques pour cent
  sous c / (2 × longueur).
- **Antirésonance** : X passe de + à − (résonance parallèle). R y est grande (des centaines
  à des milliers d'ohms) : autour de la longueur d'onde entière pour un dipôle.

Une antenne est bien adaptée à Z0 = 50 Ω quand R_in est proche de 50 Ω **et** X_in proche
de 0 : alors |S11| se creuse. Une résonance à 72 Ω, comme le dipôle ruban des exemples,
donne au mieux |S11| ≈ −15 dB avec Z0 = 50 Ω.

Les fréquences où X = 0 sont interpolées linéairement entre deux fréquences du balayage :
resserrez le balayage autour d'elles pour une valeur plus précise.

Voir aussi : [|S11|](s11.md), [Abaque de Smith](smith_chart.md), [la souris sur les
courbes](plot_tools.md).
