"""French texts of the interface: English text -> French text (see i18n.py).

Keys are the exact English texts given to tr(), including the "&" of the
keyboard mnemonics and the {fields} of the templates, which the French text
must keep (test/interface/test_i18n.py checks both).
"""

FRENCH = {
    # --- Menus and actions -----------------------------------------------------------
    "&File": "&Fichier",
    "&New project…": "&Nouveau projet…",
    "&Open project…": "&Ouvrir un projet…",
    "&Import mesh…": "&Importer un maillage…",
    "&Export image…": "&Exporter une image…",
    "&Copy image": "&Copier l'image",
    "&Quit": "&Quitter",
    "&Simulation": "&Simulation",
    "&Add port…": "&Ajouter un port…",
    "&Edit port…": "Modifi&er le port…",
    "&Remove port": "Supp&rimer le port",
    "&Study settings…": "Paramètres de l'é&tude…",
    "&Run": "&Lancer",
    "S&top": "Arrê&ter",
    "&View": "&Affichage",
    "Standard &views": "&Vues standard",
    "&Fit to window": "A&juster à la fenêtre",
    "&Orthographic projection": "Projection &orthographique",
    "Show mesh &edges": "Afficher les &arêtes du maillage",
    "&Theme": "&Thème",
    "&Language": "&Langue",
    "Views": "Vues",
    "Fit to window (F)": "Ajuster à la fenêtre (F)",
    "Orthographic projection (O): no perspective":
        "Projection orthographique (O) : sans perspective",
    "{view} view ({key})": "Vue : {view} ({key})",

    # Standard views (interface/gui/mesh_view.py, STANDARD_VIEWS)
    "Isometric": "Isométrique",
    "Front": "Face",
    "Top": "Dessus",
    "Right": "Droite",
    "Rear": "Arrière",
    "Bottom": "Dessous",
    "Left": "Gauche",

    # Colour maps (mesh_view.py, COLORMAPS)
    "HarmoLab": "HarmoLab",
    "Viridis": "Viridis",
    "Turbo": "Turbo",
    "Jet": "Jet",
    "Rainbow": "Rainbow",

    # Themes (theme.py, THEMES)
    "Light": "Clair",
    "Dark": "Sombre",

    # --- Panels, tree, console ---------------------------------------------------------
    "Project": "Projet",
    "Properties": "Propriétés",
    "Console": "Console",
    "Property": "Propriété",
    "Value": "Valeur",
    "Geometry": "Géométrie",
    "Mesh": "Maillage",
    "Ports": "Ports",
    "Studies": "Études",
    "Results": "Résultats",
    "Warning: ": "Attention : ",
    "Error: ": "Erreur : ",
    "{name} (no feed edge)": "{name} (aucune arête d'alimentation)",
    "Radiation at {frequency}": "Rayonnement à {frequency}",
    "Run {run}": "Calcul {run}",
    "Run {run} (outdated)": "Calcul {run} (périmé)",
    "Computed on another mesh": "Calculé sur un autre maillage",

    # --- Status bar and console messages -------------------------------------------------
    "Ready.": "Prêt.",
    "No project — File > New project… or Open project…":
        "Aucun projet — Fichier > Nouveau projet… ou Ouvrir un projet…",
    "No mesh in this project — File > Import mesh…":
        "Aucun maillage dans ce projet — Fichier > Importer un maillage…",
    "Opened with warnings — see the console": "Ouvert avec des avertissements — voir la console",
    "Language: {name}.": "Langue : {name}.",
    "Theme: {name}.": "Thème : {name}.",
    "Created project '{name}' in {path}": "Projet « {name} » créé dans {path}",
    "Opening project {path} …": "Ouverture du projet {path} …",
    "Project '{name}' ({path})": "Projet « {name} » ({path})",
    "The project is in format {version}: it will be written in the current format at the "
    "next change.":
        "Le projet est au format {version} : il sera écrit au format actuel à la prochaine "
        "modification.",
    "Importing {path} …": "Import de {path} …",
    "Mesh of the project: {path}": "Maillage du projet : {path}",
    "{file} — {triangles} triangles, {nodes} nodes": "{file} — {triangles} triangles, {nodes} nœuds",
    "Loaded {triangles} triangles, {nodes} nodes, {surfaces} surface(s).":
        "Chargé : {triangles} triangles, {nodes} nœuds, {surfaces} surface(s).",
    "Last result: run {run}.": "Dernier résultat : calcul {run}.",
    "Last result: run {run} (outdated: the project changed since).":
        "Dernier résultat : calcul {run} (périmé : le projet a changé depuis).",
    "Added port '{name}' (feed edge #{edge}).": "Port « {name} » ajouté (arête d'alimentation n° {edge}).",
    "Changed port '{name}' (feed edge #{edge}).": "Port « {name} » modifié (arête d'alimentation n° {edge}).",
    "Added port '{name}' ({count} feed edge(s) on the cut).":
        "Port « {name} » ajouté ({count} arête(s) d'alimentation sur la coupure).",
    "Changed port '{name}' ({count} feed edge(s) on the cut).":
        "Port « {name} » modifié ({count} arête(s) d'alimentation sur la coupure).",
    "Removed port '{name}'.": "Port « {name} » supprimé.",
    "Port '{name}' finds no feed edge on this mesh: {reason}":
        "Le port « {name} » ne trouve aucune arête d'alimentation sur ce maillage : {reason}",
    "Running {run} … (Simulation > Stop to cancel)":
        "Calcul {run} en cours … (Simulation > Arrêter pour l'annuler)",
    "Stopping the run …": "Arrêt du calcul …",
    "Run {run} stopped.": "Calcul {run} arrêté.",
    "Run {run} completed": "Calcul {run} terminé",
    "Port '{name}': Z_in = {z}, S11 = {s11} dB, P_in = {power} W":
        "Port « {name} » : Z_in = {z}, S11 = {s11} dB, P_in = {power} W",
    "P_rad = {power} W, efficiency = {efficiency} %":
        "P_rad = {power} W, efficacité = {efficiency} %",
    "All ports: P_in = {power} W": "Tous les ports : P_in = {power} W",
    "Image exported: {path}": "Image exportée : {path}",
    "Image of the view copied to the clipboard": "Image de la vue copiée dans le presse-papiers",
    "The solver cannot build the RWG edges of this mesh: {reason}":
        "Le solveur ne peut pas construire les arêtes RWG de ce maillage : {reason}",

    # --- Dialog titles and error messages ------------------------------------------------
    "New project — choose an empty folder (or create one)":
        "Nouveau projet — choisir un dossier vide (ou en créer un)",
    "New project": "Nouveau projet",
    "Project name:": "Nom du projet :",
    "Open project — choose its folder": "Ouvrir un projet — choisir son dossier",
    "Import mesh": "Importer un maillage",
    "Gmsh mesh (*.msh);;All files (*)": "Maillage Gmsh (*.msh);;Tous les fichiers (*)",
    "New project failed": "Échec de la création du projet",
    "Open project failed": "Échec de l'ouverture du projet",
    "A simulation is running: stop it first.": "Un calcul est en cours : arrêtez-le d'abord.",
    "Import failed": "Échec de l'import",
    "Open or create a project first.": "Ouvrez ou créez d'abord un projet.",
    "Port not saved": "Port non enregistré",
    "Port not removed": "Port non supprimé",
    "Remove port": "Supprimer le port",
    "Remove the port '{name}'?": "Supprimer le port « {name} » ?",
    "Study not saved": "Étude non enregistrée",
    "Run not started": "Calcul non lancé",
    "The RWG edges of the mesh could not be built.":
        "Les arêtes RWG du maillage n'ont pas pu être construites.",
    "the RWG edges of the mesh could not be built":
        "les arêtes RWG du maillage n'ont pas pu être construites",
    "The solver process could not start ({python}).":
        "Le processus du solveur n'a pas pu démarrer ({python}).",
    "Run failed": "Échec du calcul",
    "the solver process ended with code {code}": "le processus du solveur s'est terminé avec le code {code}",
    "Run {run}: {reason} (see {log})": "Calcul {run} : {reason} (voir {log})",
    "Export failed": "Échec de l'export",
    "Simulation running": "Calcul en cours",
    "A simulation is running. Stop it and quit?": "Un calcul est en cours. L'arrêter et quitter ?",

    # --- Properties ------------------------------------------------------------------------
    "File": "Fichier",
    "Nodes": "Nœuds",
    "Triangles": "Triangles",
    "Surfaces": "Surfaces",
    "RWG unknowns": "Inconnues RWG",
    "Size x × y × z": "Dimensions x × y × z",
    "Edge length min / max": "Longueur d'arête min / max",
    "Name": "Nom",
    "Type": "Type",
    "Delta gap on one RWG edge": "Delta gap sur une arête RWG",
    "Point": "Point",
    "Current direction": "Sens du courant",
    "Voltage": "Tension",
    "Feed edge": "Arête d'alimentation",
    "Edge middle": "Milieu de l'arête",
    "none: {reason}": "aucune : {reason}",
    "#{edge}, length {length}": "n° {edge}, longueur {length}",
    "Delta gap on a cut across the conductor": "Delta gap sur une coupure du conducteur",
    "Cut start": "Début de la coupure",
    "Cut end": "Fin de la coupure",
    "Cut middle": "Milieu de la coupure",
    "Feed edges": "Arêtes d'alimentation",
    "{count} on the cut, total length {length}": "{count} sur la coupure, longueur totale {length}",
    "Study": "Étude",
    "not set up — Simulation > Study settings…":
        "non définie — Simulation > Paramètres de l'étude…",
    "Radiation, one frequency": "Rayonnement, une fréquence",
    "Frequency": "Fréquence",
    "Wavelength λ": "Longueur d'onde λ",
    "Reference impedance Z0": "Impédance de référence Z0",
    "Longest mesh edge": "Plus longue arête du maillage",
    " (coarser than λ/10)": " (plus grossier que λ/10)",
    "Run": "Calcul",
    "State": "État",
    "completed": "terminé",
    "outdated: the mesh, ports or study changed since this run":
        "périmé : le maillage, les ports ou l'étude ont changé depuis ce calcul",
    "Duration": "Durée",
    "Solver": "Solveur",
    "(commit {commit})": "(commit {commit})",
    "(commit {commit}, with uncommitted changes)": "(commit {commit}, avec des modifications non commitées)",
    "Folder": "Dossier",

    # --- Results (interface/gui/results.py) and their tool bar -------------------------------
    "Result": "Résultat",
    "Surface current |J|": "Courant surfacique |J|",
    "Colour map": "Palette",
    "Scale": "Échelle",
    "Linear": "Linéaire",
    "dB": "dB",
    "Dynamic range": "Dynamique",
    "Range": "Plage",
    "Automatic": "Automatique",
    "Fixed": "Fixe",
    "Min": "Min",
    "Max": "Max",
    "Smooth": "Lissé",
    "Colour bar": "Barre de couleurs",
    "Quantity": "Grandeur",
    "Surface current density |J| (peak), per triangle":
        "Densité de courant surfacique |J| (crête), par triangle",
    "Maximum": "Maximum",
    "Minimum": "Minimum",
    "Mean": "Moyenne",
    "Location of the maximum": "Position du maximum",
    # Far field
    "Far-field pattern (3D)": "Diagramme de rayonnement (3D)",
    "Far-field cuts (polar)": "Coupes du diagramme (polaire)",
    "Polarisation": "Polarisation",
    "Directivity": "Directivité",
    "Gain": "Gain",
    "Realized gain": "Gain réalisé",
    "Total": "Totale",
    "Theta component": "Composante θ",
    "Phi component": "Composante φ",
    "RHCP": "RHCP",
    "LHCP": "LHCP",
    "Size": "Taille",
    "Opacity": "Opacité",
    "Antenna": "Antenne",
    "φ = 0° (xz)": "φ = 0° (xz)",
    "φ = 90° (yz)": "φ = 90° (yz)",
    "θ = 90° (xy)": "θ = 90° (xy)",
    "Theta and phi": "θ et φ",
    "Angle guide": "Repère des angles",
    "Radiated power P_rad": "Puissance rayonnée P_rad",
    "Accepted power P_in": "Puissance acceptée P_in",
    "P_rad / P_in": "P_rad / P_in",
    "Maximum directivity": "Directivité maximale",
    "{value} at θ = {theta}°, φ = {phi}°": "{value} à θ = {theta}°, φ = {phi}°",
    "Maximum gain": "Gain maximal",
    "Maximum realized gain": "Gain réalisé maximal",
    "Main lobe": "Lobe principal",
    "{value} at {angle}°": "{value} à {angle}°",
    "Angular width (−3 dB)": "Ouverture (−3 dB)",
    "Direction": "Direction",
    "angle θ from +z": "angle θ depuis +z",
    "angle φ from +x": "angle φ depuis +x",
    "angle θ from +z; φ from +x on θ = 90°": "angle θ depuis +z ; φ depuis +x sur θ = 90°",

    # --- Port dialog ---------------------------------------------------------------------
    "Add port": "Ajouter un port",
    "Edit port": "Modifier le port",
    "Point x, y, z ({unit})": "Point x, y, z ({unit})",
    "Cut start x, y, z ({unit})": "Début de la coupure x, y, z ({unit})",
    "Cut end x, y, z ({unit})": "Fin de la coupure x, y, z ({unit})",
    "The solver feeds every mesh edge lying on the segment from the start to the end of the cut, "
    "all with the same voltage. The cut must follow mesh edges from one side of the conductor to "
    "the other; the current crosses it along the direction.":
        "Le solveur alimente toutes les arêtes du maillage situées sur le segment qui va du début "
        "à la fin de la coupure, toutes avec la même tension. La coupure doit suivre des arêtes "
        "du maillage d'un bord à l'autre du conducteur ; le courant la traverse dans le sens "
        "indiqué.",
    "The start and the end of the cut must be two different points.":
        "Le début et la fin de la coupure doivent être deux points différents.",
    "✓ {count} feed edge(s) on the cut: total length {length}, middle ({middle}) {unit}.":
        "✓ {count} arête(s) d'alimentation sur la coupure : longueur totale {length}, "
        "milieu ({middle}) {unit}.",
    "Voltage (peak)": "Tension (crête)",
    "Phase": "Phase",
    "Other…": "Autre…",
    "The solver feeds the mesh edge nearest to the point among the edges lying across the "
    "current direction (delta gap on one RWG edge).":
        "Le solveur alimente l'arête du maillage la plus proche du point parmi les arêtes "
        "qui traversent le sens du courant (delta gap sur une arête RWG).",
    "Give the port a name.": "Donnez un nom au port.",
    "Another port is already named '{name}'.": "Un autre port s'appelle déjà « {name} ».",
    "The current direction must not be the zero vector.":
        "Le sens du courant ne doit pas être le vecteur nul.",
    "No feed edge: {reason}": "Aucune arête d'alimentation : {reason}",
    "✓ Feed edge #{edge}: length {length}, middle ({middle}) {unit}.":
        "✓ Arête d'alimentation n° {edge} : longueur {length}, milieu ({middle}) {unit}.",

    # --- Study dialog ----------------------------------------------------------------------
    "Reference impedance Z0 (for S11)": "Impédance de référence Z0 (pour S11)",
    "; longest mesh edge = λ/{ratio}": " ; plus longue arête du maillage = λ/{ratio}",
    " — coarser than λ/10: the result may be inaccurate, refine the mesh.":
        " — plus grossier que λ/10 : le résultat peut être imprécis, raffinez le maillage.",

    # --- Export dialog ---------------------------------------------------------------------
    "Export image": "Exporter une image",
    "Browse…": "Parcourir…",
    "Format": "Format",
    "Scale (PNG)": "Échelle (PNG)",
    "Background": "Fond",
    "Show": "Afficher",
    "Orientation axes": "Axes d'orientation",
    "Port names": "Noms des ports",
    "Export": "Exporter",
    "vector: size of the view": "vectoriel : taille de la vue",
    "Choose a file.": "Choisissez un fichier.",
    "The file must end with {suffixes}.": "Le fichier doit se terminer par {suffixes}.",
    "A transparent background is only possible in PNG.":
        "Un fond transparent n'est possible qu'en PNG.",
    "{file} already exists in {folder}.\nReplace it?":
        "{file} existe déjà dans {folder}.\nLe remplacer ?",
    # Formats and backgrounds (dialogs.py, EXPORT_FORMATS, EXPORT_BACKGROUNDS)
    "PNG image": "Image PNG",
    "SVG (vector text and lines)": "SVG (texte et traits vectoriels)",
    "PDF (vector text and lines)": "PDF (texte et traits vectoriels)",
    "EPS (vector text and lines)": "EPS (texte et traits vectoriels)",
    "White (for a paper)": "Blanc (pour un article)",
    "As in the window": "Comme dans la fenêtre",
    "Transparent (PNG only)": "Transparent (PNG uniquement)",
    "Simulation > Run (F5) starts the computation.":
        "Simulation > Lancer (F5) démarre le calcul.",
    "Unexpected error": "Erreur inattendue",
    "Unexpected error: {error}": "Erreur inattendue : {error}",
    "The action was not completed. The details are in the message pane.":
        "L'action n'a pas abouti. Le détail est dans la fenêtre des messages.",
    "Enhanced gap": "Enhanced gap",
    "Enhanced gap (Ding et al. 2013): a uniform field V / W along the current direction, in a "
    "gap of width W (its length along the direction) across the whole conductor at the point, "
    "which must be on the conductor. Another conductor crossing the gap is not fed. As W tends "
    "to 0 the result tends to the delta gap on the cut through the point; a real feed gap is "
    "about 1 mm.":
        "Enhanced gap (Ding et al. 2013) : un champ uniforme V / W selon la direction du courant, "
        "dans un gap de largeur W (sa longueur selon la direction) sur toute la section du "
        "conducteur au point, qui doit être sur le conducteur. Un autre conducteur qui traverse "
        "le gap n'est pas alimenté. Quand W tend vers 0, le résultat tend vers celui du delta gap "
        "sur la coupe passant par le point ; un vrai gap d'alimentation fait environ 1 mm.",
    "Gap width W (along the current)": "Largeur du gap W (selon le courant)",
    "Gap centre": "Centre du gap",
    "Gap centre x, y, z ({unit})": "Centre du gap x, y, z ({unit})",
    "Gap width W": "Largeur du gap W",
    "RWG functions fed": "Fonctions RWG alimentées",
    "Warning": "Avertissement",
    "✓ {count} RWG function(s) fed in the gap of width {width} at ({middle}) {unit}.":
        "✓ {count} fonction(s) RWG alimentée(s) dans le gap de largeur {width} en "
        "({middle}) {unit}.",
    "Added port '{name}' (enhanced gap, {count} RWG function(s) fed).":
        "Port « {name} » ajouté (enhanced gap, {count} fonction(s) RWG alimentée(s)).",
    "Changed port '{name}' (enhanced gap, {count} RWG function(s) fed).":
        "Port « {name} » modifié (enhanced gap, {count} fonction(s) RWG alimentée(s)).",
    # Undo / redo (main_window.py, _ProjectChange)
    "&Edit": "É&dition",
    "&Undo": "&Annuler",
    "&Redo": "&Rétablir",
    "&Undo {change}": "&Annuler : {change}",
    "&Redo {change}": "&Rétablir : {change}",
    "Undo failed": "Annulation impossible",
    "Redo failed": "Rétablissement impossible",
    "Undone: {change}.": "Annulé : {change}.",
    "Redone: {change}.": "Rétabli : {change}.",
    "Import mesh {file}": "Importer le maillage {file}",
    "Add port '{name}'": "Ajouter le port « {name} »",
    "Change port '{name}'": "Modifier le port « {name} »",
    "Remove port '{name}'": "Supprimer le port « {name} »",
    "Change study settings": "Modifier les réglages de l'étude",
    # Save (main_window.py)
    "&Save project": "&Enregistrer le projet",
    "Save failed": "Échec de l'enregistrement",
    "Project saved: {path}": "Projet enregistré : {path}",
    "Project saved": "Projet enregistré",
    # Frequency sweep (dialogs.py, main_window.py, sweep_results.py)
    "Radiation at one frequency": "Rayonnement à une fréquence",
    "Frequency sweep": "Balayage en fréquence",
    "Start frequency": "Fréquence de début",
    "Stop frequency": "Fréquence de fin",
    "Frequencies": "Fréquences",
    "The stop frequency must be above the start frequency.":
        "La fréquence de fin doit être supérieure à la fréquence de début.",
    "Step {step}; at the stop frequency, ": "Pas de {step} ; à la fréquence de fin, ",
    "Study: {study}, Z0 = {z0} Ω.": "Étude : {study}, Z0 = {z0} Ω.",
    "Run {run}: {study}, {ports} port(s), {unknowns} unknowns …":
        "Calcul {run} : {study}, {ports} port(s), {unknowns} inconnues …",
    "radiation at {frequency}": "rayonnement à {frequency}",
    "frequency sweep from {start} to {stop} ({points} frequencies)":
        "balayage en fréquence de {start} à {stop} ({points} fréquences)",
    "Frequency sweep {start} – {stop}": "Balayage {start} – {stop}",
    "{points} (step {step})": "{points} (pas de {step})",
    "Wavelength λ at the stop frequency": "Longueur d'onde λ à la fréquence de fin",
    "{start} to {stop} ({points} frequencies)": "{start} à {stop} ({points} fréquences)",
    "{start} to {stop}, {points} frequencies": "{start} à {stop}, {points} fréquences",
    "Port '{name}': minimum |S11| = {s11} dB at {frequency}; band below −10 dB: {band}":
        "Port « {name} » : |S11| minimal = {s11} dB à {frequency} ; bande sous −10 dB : {band}",
    "{low} to {high}": "{low} à {high}",
    "none": "aucune",
    "none on the sweep": "aucune sur le balayage",
    "Minimum of |S11|": "Minimum de |S11|",
    "{value} at {frequency}": "{value} à {frequency}",
    "Band below {level}": "Bande sous {level}",
    "{low} to {high} ({width}, {percent} %)": "{low} à {high} ({width}, {percent} %)",
    "minimum {value} at {frequency}": "minimum {value} à {frequency}",
    "|S11| (dB)": "|S11| (dB)",
    "Points": "Points",
    "Frequency ({unit})": "Fréquence ({unit})",
    "active impedances (every port fed)": "impédances actives (tous les ports alimentés)",
    "Input impedance Z_in": "Impédance d'entrée Z_in",
    "Impedance (Ω)": "Impédance (Ω)",
    "Resonance (X = 0)": "Résonance (X = 0)",
    "Antiresonance (X = 0)": "Antirésonance (X = 0)",
    "Band below the first line": "Bande sous la première ligne",
    "Circle |S11| = {level}": "Cercle |S11| = {level}",
    "VSWR {vswr}": "TOS {vswr}",
    "{frequency}, R = {r} Ω": "{frequency}, R = {r} Ω",
    "Smith chart": "Abaque de Smith",
    "Start": "Début",
    "Stop": "Fin",
    # Touchstone export, reference curves (main_window.py)
    "Export &Touchstone (.s1p)…": "Exporter en &Touchstone (.s1p)…",
    "Import a &curve (Touchstone, CST)…": "Importer une &courbe (Touchstone, CST)…",
    "Remove the imported curves": "Retirer les courbes importées",
    "Import a curve": "Importer une courbe",
    "Curve not read": "Courbe non lue",
    "Curve {name}: {points} frequencies, {start} to {stop}{phase}.":
        "Courbe {name} : {points} fréquences, de {start} à {stop}{phase}.",
    "Imported curves removed.": "Courbes importées retirées.",
    "Export Touchstone": "Exporter en Touchstone",
    "Port (with several ports, S11 is the active reflection coefficient):":
        "Port (avec plusieurs ports, S11 est le coefficient de réflexion actif) :",
    "Touchstone (*.s1p)": "Touchstone (*.s1p)",
    "S11 written to {path}": "S11 écrit dans {path}",
    "Touchstone or CST export (*.s1p *.s2p *.s3p *.s4p *.txt *.dat *.csv);;All files (*)":
        "Touchstone ou export CST (*.s1p *.s2p *.s3p *.s4p *.txt *.dat *.csv);;Tous les fichiers (*)",
    " (|S11| only: not on the Smith chart)": " (|S11| seul : absente de l'abaque de Smith)",
    # Progress of a run (main_window.py)
    "Starting the solver …": "Démarrage du solveur …",
    "{done} / {total} frequencies": "{done} / {total} fréquences",
    "step {step} / {total}": "étape {step} / {total}",
    "about {time} left": "environ {time} restant",
    "MoM solution: mesh, impedance matrix, currents":
        "Résolution MoM : maillage, matrice impédance, courants",
    "Far field": "Champ lointain",
    "Saving the results": "Enregistrement des résultats",
    "Preparing the mesh": "Préparation du maillage",
    "Assembling the impedance matrices Z(f)": "Assemblage des matrices impédance Z(f)",
    "Solving Z I = V": "Résolution de Z I = V",
    # Mouse on the plots of a sweep (plot_interaction.py)
    "Add a horizontal line…": "Ajouter une ligne horizontale…",
    "Add a circle |S11| = …": "Ajouter un cercle |S11| = …",
    "Edit the value of this line…": "Modifier la valeur de cette ligne…",
    "Edit the value of this circle…": "Modifier la valeur de ce cercle…",
    "Remove this line": "Supprimer cette ligne",
    "Remove this circle": "Supprimer ce cercle",
    "Horizontal line": "Ligne horizontale",
    "Value ({unit}):": "Valeur ({unit}) :",
    "Circle |S11| = constant": "Cercle |S11| = constante",
    "|S11| (dB, below 0):": "|S11| (dB, sous 0) :",
    "Fix a marker here": "Fixer un marqueur ici",
    "Fix a marker at the minimum": "Fixer un marqueur au minimum",
    "Fix a marker at the maximum": "Fixer un marqueur au maximum",
    "M{n}: go to the minimum": "M{n} : aller au minimum",
    "M{n}: go to the maximum": "M{n} : aller au maximum",
    "M{n}: edit the frequency…": "M{n} : modifier la fréquence…",
    "Remove the marker M{n}": "Supprimer le marqueur M{n}",
    "Marker M{n}": "Marqueur M{n}",
    "Frequency ({unit}):": "Fréquence ({unit}) :",
    "Remove every marker and line": "Supprimer tous les marqueurs et lignes",
    "Add “{name}” to the plot": "Ajouter « {name} » à la courbe",
    "Import a curve (Touchstone, CST)…": "Importer une courbe (Touchstone, CST)…",
    "Whole view": "Vue entière",
    # Units of the project (main_window.py, dialogs.py)
    "&Units…": "&Unités…",
    "Units": "Unités",
    "Length": "Longueur",
    "Frequency unit": "Unité de fréquence",
    "Units not saved": "Unités non enregistrées",
    "Units: lengths in {length}, frequencies in {frequency}.":
        "Unités : longueurs en {length}, fréquences en {frequency}.",
    "The project stores every value in SI (metres, hertz): only the values shown and typed change.":
        "Le projet garde toutes les valeurs en SI (mètres, hertz) : seules les valeurs affichées et saisies changent.",
    # Help (main_window.py)
    "&Help": "Ai&de",
    "HarmoLab &help": "&Aide de HarmoLab",
    "Help on what is shown or selected (F1)": "Aide sur ce qui est affiché ou sélectionné (F1)",
    "Help &contents": "Som&maire de l'aide",
    "Reading a &Smith chart": "Lire un abaque de &Smith",
    "Report a &problem on GitHub…": "Signaler un &problème sur GitHub…",
    "&About HarmoLab": "À pr&opos de HarmoLab",
    "About HarmoLab": "À propos de HarmoLab",
    "Help on this result (F1)": "Aide sur ce résultat (F1)",
    "Help opened in the browser: {url}": "Aide ouverte dans le navigateur : {url}",
    "<b>HarmoLab</b> — Method of Moments and characteristic modes for antennas.<br>Solver harmolab {version}.<br><a href=\"{repository}\">{repository}</a>":
        "<b>HarmoLab</b> — méthode des moments et modes caractéristiques pour les antennes.<br>Solveur harmolab {version}.<br><a href=\"{repository}\">{repository}</a>",
}
