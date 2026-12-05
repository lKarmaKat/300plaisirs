# Écarts assumés entre maquettes et site (à tenir à jour)

- Les avis négatifs (flops) n'apparaissent que sur les pages « personne » (palmarès), pas dans la liste d'accueil ni dans « Les N recommandations » d'un épisode.
- Accueil : la maquette n'a pas de bouton ▶ sur les lignes/cartes ; le lien « Écouter » est sur les pages épisode et personne (comme la maquette).
- Les données sont réelles (counts, titres) ; les textes d'exemple de la maquette (244 recommandations, 46 mini-zodes) sont remplacés par les vrais chiffres.
- Mise en page à 3 colonnes fixes comme la maquette ; pas de version mobile pour l'instant.
- **Thème sombre (2026-12-05)** : maquettes `*-sombre.dc.html` générées par `maquettes/generer_sombre.py` depuis les maquettes claires, avec la palette de `theme.py` (même source que le site). Le site propose un bouton « ☾ Sombre / ☀ Clair » dans l'en-tête (thème du système par défaut, choix mémorisé) ; les maquettes claires n'ont pas ce bouton. En sombre, le jaune devient un ocre sombre (texte clair lisible) et les couleurs des intervenants sont désaturées. L'outil de relecture (privé) n'a pas de thème sombre.
