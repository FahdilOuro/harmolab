# Étude

*[Sommaire](index.md) · [English version](../en/study.md)*

*Simulation > Paramètres de l'étude…* dit ce qu'il faut calculer.

| Type | Ce qu'elle donne | Durée |
|------|------------------|-------|
| Rayonnement à une fréquence | Z_in, S11, puissance d'entrée, courant surfacique \|J\| et champ lointain | une résolution |
| Balayage en fréquence | Z_in et S11 à chaque fréquence : \|S11\|, Z_in et l'abaque de Smith | une résolution par fréquence |

Pour un balayage : les fréquences de début et de fin et le nombre de fréquences (les deux
bouts compris ; 31 fréquences de 60 à 90 MHz donnent un pas de 1 MHz). La case d'unité à
côté des fréquences passe de Hz à kHz, MHz ou GHz pour cette boîte (l'unité par défaut
vient de *Simulation > Unités…*).

**Impédance de référence Z0** (50 Ω par défaut) : l'impédance de la ligne ou de l'appareil
auquel l'antenne est branchée. S11 compare l'antenne à elle :
S11 = (Z_in − Z0) / (Z_in + Z0). Changez-la et S11, |S11| et
l'[abaque de Smith](smith_chart.md) changent ; Z_in, non.

Le texte sous les champs donne la longueur d'onde λ à la fréquence la plus haute et la
compare à la plus longue arête du maillage (plus fin que λ/10 : la règle habituelle).

Ensuite *Simulation > Lancer* (F5). Le calcul tourne dans un autre processus : la fenêtre
reste utilisable, la barre d'état montre l'avancement et le temps restant, et *Simulation
> Arrêter* (Maj+F5) l'interrompt. Un résultat dont le maillage, les ports ou l'étude ont
changé depuis est marqué **périmé**.
